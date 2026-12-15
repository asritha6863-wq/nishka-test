r"""Internal Controller: the books (accounts imported from the accounting software) and the reports built from them.
Read only for everybody: the accounting software (Tally, Zoho, QuickBooks ...) stays the place where entries are made.
The IC imports two files, Excel (.xlsx) or CSV:
  Chart of accounts  Code, Name, Type (Asset / Liability / Equity / Income / Expense) or a Tally group, Group, opening balance
                     (Opening Debit + Opening Credit, or one Opening Balance column with Dr / Cr). Opening balances are "as at" the books' opening date.
                     Importing again updates accounts with the same code (or name, when the file has no codes).
  Ledger entries     Date, Voucher No, Voucher Type, Account (code or name), Debit, Credit, Narration, Cost Centre / Department.
                     Every voucher (same date + number) must balance; a voucher already imported is refused; nothing is saved when any row is wrong.
                     An import can be undone (its entries are switched off, never deleted).
Reports  trial balance, ledger of one account, profit & loss, balance sheet, budget vs actual (expense accounts by cost centre against the approved budget).
Money is whole fils (AED x 100) everywhere; a balance is debit minus credit."""
import re
import uuid
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Dict, List, Optional, Tuple
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from database import db
from helpers.hr_access import load_actor, norm_dept, now_iso, today_uae
from helpers.sheet_import import SheetError, read_rows, xlsx_base64
from routes.ic_budget import _approved, _full_viewer, _working, is_accountant, is_ic

router = APIRouter(prefix="/api/ic/books", tags=["Internal Controller · Books and reports"])
TYPES = ("asset", "liability", "equity", "income", "expense")
TYPE_LABEL = {"asset": "Assets", "liability": "Liabilities", "equity": "Equity", "income": "Income", "expense": "Expenses"}
MAX_FILS = 99_999_999_999_99
_indexed = False


def _bad(msg, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)


async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.ic_accounts.create_index("code", unique=True)
    await db.ic_gl.create_index([("active", 1), ("date", 1)])
    await db.ic_gl.create_index([("code", 1), ("date", 1)])
    await db.ic_gl.create_index("batch_id")
    await db.ic_gl_batches.create_index("batch_id", unique=True)
    _indexed = True


async def _viewer(request: Request) -> dict:
    u = await load_actor(request)
    if not (_full_viewer(u) or is_accountant(u)):
        _bad("Only the Internal Controller, Accounts, Chairman, MD, Finance Director, Senior Internal Auditor or Admin can see the books.", 403)
    await _ensure()
    return u


async def _importer(request: Request) -> dict:
    u = await _viewer(request)
    if not is_ic(u):
        _bad("Only the Internal Controller can import into the books.", 403)
    return u


# ------------------------------------------------------------------ parsing
def sa(f: int) -> str:
    """signed fils -> '1234.50' / '-1234.50'"""
    s = "-" if f < 0 else ""
    f = abs(f)
    return f"{s}{f // 100}.{f % 100:02d}"


def _num(v: str) -> Optional[int]:
    """'1,234.50' / '(100)' / '' -> fils (signed), None when not a number."""
    t = (v or "").replace(",", "").replace("AED", "").replace("\u00a0", "").strip()
    if not t:
        return 0
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    if not d.is_finite():
        return None
    f = int((d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) * 100)
    if abs(f) > MAX_FILS:
        return None
    return -f if neg else f


def _drcr(v: str) -> Optional[int]:
    """'1,000.00 Dr' -> +100000, '250 Cr' -> -25000, '-250' -> -25000."""
    t = (v or "").strip()
    m = re.match(r"^(.*?)\s*(dr|cr)\.?$", t, re.I)
    if m:
        n = _num(m.group(1))
        return None if n is None else (abs(n) if m.group(2).lower() == "dr" else -abs(n))
    return _num(t)


_MON = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def _date(v: str) -> Optional[str]:
    t = (v or "").strip()
    if not t:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t[:10]):
            return date.fromisoformat(t[:10]).isoformat()
        m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", t)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return date(y + 2000 if y < 100 else y, mo, d).isoformat()
        m = re.fullmatch(r"(\d{1,2})[\s\-/]([A-Za-z]{3})[A-Za-z]*[\s\-/,]*(\d{2,4})", t)
        if m and m.group(2).lower() in _MON:
            y = int(m.group(3))
            return date(y + 2000 if y < 100 else y, _MON[m.group(2).lower()], int(m.group(1))).isoformat()
        if re.fullmatch(r"\d{5}(\.0+)?", t):   # an Excel day number
            return (date(1899, 12, 30) + timedelta(days=int(float(t)))).isoformat()
    except ValueError:
        return None
    return None


def _key(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (h or "").lower())


ACC_COLS = {
    "code": {"code", "accountcode", "ledgercode", "acno", "accountno", "accountnumber", "glcode"},
    "name": {"name", "accountname", "ledger", "ledgername", "account", "particulars"},
    "type": {"type", "accounttype", "nature", "category"},
    "group": {"group", "accountgroup", "under", "parent", "primarygroup", "parentgroup", "subgroup"},
    "op_dr": {"openingdebit", "openingdr", "opdr", "debitopening", "openingbalancedebit", "openingbalancedr"},
    "op_cr": {"openingcredit", "openingcr", "opcr", "creditopening", "openingbalancecredit", "openingbalancecr"},
    "opening": {"openingbalance", "opening", "openingbal", "balance"},
}
ENT_COLS = {
    "date": {"date", "voucherdate", "vchdate", "txndate", "transactiondate", "postingdate", "entrydate"},
    "voucher_no": {"voucherno", "vouchernumber", "voucher", "vchno", "vouchernum", "refno", "reference", "entryno", "journalno", "documentno", "docno"},
    "voucher_type": {"vouchertype", "vchtype", "type", "source", "transactiontype"},
    "code": {"accountcode", "code", "ledgercode", "glcode", "acno"},
    "account": {"account", "accountname", "ledger", "ledgername", "particulars"},
    "debit": {"debit", "dr", "debitamount", "debitaed", "debitamt"},
    "credit": {"credit", "cr", "creditamount", "creditaed", "creditamt"},
    "narration": {"narration", "description", "memo", "remarks", "details", "notes"},
    "cost_centre": {"costcentre", "costcenter", "department", "dept", "costcentrename", "division"},
}

# Tally / common group names -> account type (used when the file has no Type column)
GROUP_TYPE = [
    ("asset", ("current assets", "fixed assets", "bank accounts", "cash-in-hand", "cash in hand", "cash", "bank", "sundry debtors", "debtors",
               "stock-in-hand", "stock in hand", "inventory", "investments", "loans & advances (asset)", "loans and advances", "deposits (asset)",
               "deposits", "receivable", "accounts receivable", "prepaid", "misc. expenses (asset)")),
    ("liability", ("current liabilities", "sundry creditors", "creditors", "duties & taxes", "duties and taxes", "provisions", "loans (liability)",
                   "secured loans", "unsecured loans", "bank od a/c", "bank od", "payable", "accounts payable", "vat payable")),
    ("equity", ("capital account", "capital", "reserves & surplus", "reserves and surplus", "equity", "retained earnings", "owner's equity", "drawings")),
    ("income", ("sales accounts", "sales", "direct incomes", "indirect incomes", "income", "revenue", "other income")),
    ("expense", ("purchase accounts", "purchases", "direct expenses", "indirect expenses", "expenses", "expense", "cost of sales", "cost of goods sold",
                 "salaries", "rent")),
]
TYPE_WORDS = {"asset": "asset", "assets": "asset", "liability": "liability", "liabilities": "liability", "equity": "equity", "capital": "equity",
              "income": "income", "revenue": "income", "sales": "income", "expense": "expense", "expenses": "expense", "cost": "expense"}


def _type_of(t: str, group: str) -> Optional[str]:
    k = (t or "").strip().lower()
    if k in TYPE_WORDS:
        return TYPE_WORDS[k]
    if k in TYPES:
        return k
    g = (group or t or "").strip().lower()
    for ty, names in GROUP_TYPE:
        if g in names:
            return ty
    for ty, names in GROUP_TYPE:   # "Indirect Expenses - Admin" style
        if any(g.startswith(n) for n in names):
            return ty
    return None


def _find_header(rows: List[List[str]], cols: Dict[str, set], need: Tuple[str, ...]) -> Tuple[int, Dict[str, int]]:
    """The header can sit below a title block (accounting exports): look at the first 15 rows."""
    for i, r in enumerate(rows[:15]):
        keys = [_key(c) for c in r]
        found: Dict[str, int] = {}
        for field, names in cols.items():
            for j, k in enumerate(keys):
                if k in names and j not in found.values():
                    found[field] = j
                    break
        if all(any(f in found for f in n.split("|")) for n in need):
            return i, found
    want = ", ".join(n.replace("|", " or ") for n in need)
    _bad(f"Could not find the header row. The file needs the columns: {want}. Download the template to see the layout.")


def _rows_or_bad(body) -> List[List[str]]:
    if not body.content_base64:
        _bad("Choose the file to import (Excel or CSV).")
    try:
        rows = read_rows(body.filename or "", body.content_base64)
    except SheetError as e:
        _bad(str(e))
    if not rows:
        _bad("The file is empty.")
    return rows


def _fail(errors: List[dict]):
    raise HTTPException(status_code=422, detail={"message": f"{len(errors)} problem(s) found. Nothing was saved.", "errors": errors[:200]})


# ------------------------------------------------------------------ settings and summary
async def _settings() -> dict:
    return await db.ic_books_settings.find_one({"key": "books"}, {"_id": 0}) or {}


async def _accounts() -> Dict[str, dict]:
    return {a["code"]: a async for a in db.ic_accounts.find({}, {"_id": 0})}


@router.get("/summary")
async def summary(request: Request):
    u = await _viewer(request)
    await sync_purchases()
    st = await _settings()
    n_acc = await db.ic_accounts.count_documents({})
    n_ent = await db.ic_gl.count_documents({"active": True})
    first = await db.ic_gl.find_one({"active": True}, {"_id": 0, "date": 1}, sort=[("date", 1)])
    last = await db.ic_gl.find_one({"active": True}, {"_id": 0, "date": 1}, sort=[("date", -1)])
    batches = await db.ic_gl_batches.find({}, {"_id": 0}).sort("at", -1).to_list(50)
    years = await db.ic_fin_years.find({}, {"_id": 0, "fy_id": 1, "name": 1, "start": 1, "end": 1}).sort("start", -1).to_list(50)
    return {"opening_date": st.get("opening_date"), "accounts": n_acc, "entries": n_ent, "first_date": (first or {}).get("date"), "last_date": (last or {}).get("date"),
            "batches": batches, "years": years, "can_import": is_ic(u), "can_journal": is_accountant(u), "today": today_uae().isoformat(),
            "closed_until": st.get("closed_until"), "close_history": (st.get("close_history") or [])[-10:][::-1], "can_close": is_ic(u)}


@router.get("/accounts")
async def list_accounts(request: Request):
    await _viewer(request)
    rows = await db.ic_accounts.find({}, {"_id": 0}).sort("code", 1).to_list(20000)
    return {"accounts": [{"code": a["code"], "name": a["name"], "type": a["type"], "group": a.get("group") or "", "opening": sa(a.get("opening", 0))} for a in rows]}


# ------------------------------------------------------------------ templates
@router.get("/template/{kind}")
async def template(kind: str, request: Request):
    await _importer(request)
    if kind == "accounts":
        sheet = {"title": "Chart of accounts", "headers": ["Code", "Name", "Type", "Group", "Opening Debit", "Opening Credit"],
                 "note": "Type: Asset, Liability, Equity, Income or Expense (or leave it empty and give a Tally group such as Sundry Debtors). Opening balances are as at the opening date.",
                 "rows": [["1001", "Cash in hand", "Asset", "Cash-in-Hand", 5000, 0], ["1100", "Emirates NBD current account", "Asset", "Bank Accounts", 120000, 0],
                          ["2001", "Trade creditors", "Liability", "Sundry Creditors", 0, 25000], ["3001", "Capital", "Equity", "Capital Account", 0, 100000],
                          ["4001", "Sales", "Income", "Sales Accounts", 0, 0], ["5001", "Rent", "Expense", "Indirect Expenses", 0, 0]],
                 "widths": [10, 32, 12, 22, 15, 15]}
    elif kind == "entries":
        sheet = {"title": "Ledger entries", "headers": ["Date", "Voucher No", "Voucher Type", "Account", "Debit", "Credit", "Narration", "Cost Centre"],
                 "note": "One row per account line. Every voucher (same date + voucher no.) must have equal debit and credit. Account = the code or the exact name. Cost Centre = the department (for budget vs actual).",
                 "rows": [["2026-04-01", "JV-0001", "Journal", "5001", 8000, 0, "April rent", "ADMIN"], ["2026-04-01", "JV-0001", "Journal", "1100", 0, 8000, "April rent", ""],
                          ["2026-04-02", "SV-0001", "Sales", "1001", 3000, 0, "Cash sale", ""], ["2026-04-02", "SV-0001", "Sales", "4001", 0, 3000, "Cash sale", ""]],
                 "widths": [12, 12, 12, 30, 12, 12, 30, 14]}
    else:
        _bad("Unknown template.", 404)
    return {"filename": f"books_template_{kind}.xlsx", "content_base64": xlsx_base64([sheet])}


# ------------------------------------------------------------------ import: chart of accounts
class FileIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    filename: Optional[str] = None
    content_base64: Optional[str] = None
    opening_date: Optional[str] = None


@router.post("/import/accounts")
async def import_accounts(body: FileIn, request: Request):
    """Checked first. Any problem: nothing is saved and every problem is listed with its row number."""
    u = await _importer(request)
    st = await _settings()
    od = _date(body.opening_date or "") or st.get("opening_date")
    if not od:
        _bad("Enter the opening date: the date the opening balances are as at (usually the first day of the financial year).")
    first = await db.ic_gl.find_one({"active": True}, {"_id": 0, "date": 1}, sort=[("date", 1)])
    if first and first["date"] < od:
        _bad(f"Entries from {first['date']} are already imported, so the opening date cannot be later than that.")
    rows = _rows_or_bad(body)
    h, col = _find_header(rows, ACC_COLS, ("name|code",))
    g = lambda r, f: (r[col[f]] if f in col and col[f] < len(r) else "").strip()
    known = await _accounts()
    by_name = {a["name"].strip().lower(): c for c, a in known.items()}
    errors, seen, good = [], set(), []
    for i, r in enumerate(rows[h + 1:], start=h + 2):
        if not any(c.strip() for c in r):
            continue
        name, code = g(r, "name"), g(r, "code").upper()
        if not name and not code:
            errors.append({"row": i, "error": "Name is empty."}); continue
        if not code:   # no codes in the file: the name is the key
            code = by_name.get(name.lower()) or name.upper()[:60]
        name = name or (known.get(code) or {}).get("name") or code
        if len(code) > 60 or len(name) > 150:
            errors.append({"row": i, "error": f"{name[:40]}: code or name too long."}); continue
        if code in seen:
            errors.append({"row": i, "error": f"{code} appears more than once."}); continue
        seen.add(code)
        ty = _type_of(g(r, "type"), g(r, "group")) or (known.get(code) or {}).get("type")
        if not ty:
            errors.append({"row": i, "error": f"{name}: say if it is Asset, Liability, Equity, Income or Expense (Type column)."}); continue
        if "op_dr" in col or "op_cr" in col:
            dr, cr = _num(g(r, "op_dr")), _num(g(r, "op_cr"))
            if dr is None or cr is None or dr < 0 or cr < 0:
                errors.append({"row": i, "error": f"{name}: opening debit / credit must be numbers, not negative."}); continue
            opening = dr - cr
        elif "opening" in col:
            opening = _drcr(g(r, "opening"))
            if opening is None:
                errors.append({"row": i, "error": f"{name}: opening balance must be a number, with Dr or Cr if needed."}); continue
        else:
            opening = (known.get(code) or {}).get("opening", 0)
        good.append({"code": code, "name": name, "type": ty, "group": g(r, "group")[:80], "opening": opening})
    if not good and not errors:
        _bad("The file has no account rows.")
    if errors:
        _fail(errors)
    if st.get("closed_until"):
        moved = [a["code"] for a in good if a["opening"] != (known.get(a["code"]) or {}).get("opening", 0)]
        if moved:
            _bad(f"The books are closed up to {st['closed_until']}: opening balances cannot change ({', '.join(moved[:5])}). Reopen the books first.")
    merged = {**{c: a.get("opening", 0) for c, a in known.items()}, **{a["code"]: a["opening"] for a in good}}
    diff = sum(merged.values())
    if diff:
        _fail([{"row": 0, "error": f"Opening balances do not agree: debits are {'more' if diff > 0 else 'less'} than credits by {sa(abs(diff))}. Check the opening columns."}])
    batch = {"batch_id": f"ACC-{uuid.uuid4().hex[:10].upper()}", "kind": "accounts", "filename": (body.filename or "")[:120], "rows": len(good),
             "new": sum(1 for a in good if a["code"] not in known), "status": "active", "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso()}
    for a in good:
        await db.ic_accounts.update_one({"code": a["code"]}, {"$set": {**a, "updated_at": batch["at"], "batch_id": batch["batch_id"]}}, upsert=True)
    await db.ic_books_settings.update_one({"key": "books"}, {"$set": {"key": "books", "opening_date": od, "updated_by": u["employee_id"], "updated_at": batch["at"]}}, upsert=True)
    await db.ic_gl_batches.insert_one(dict(batch))
    return {"saved": len(good), "new": batch["new"], "opening_date": od, "batch_id": batch["batch_id"]}


# ------------------------------------------------------------------ import: ledger entries
@router.post("/import/entries")
async def import_entries(body: FileIn, request: Request):
    u = await _importer(request)
    st = await _settings()
    od = st.get("opening_date")
    known = await _accounts()
    if not od or not known:
        _bad("Import the chart of accounts first (it sets the accounts and the opening date).")
    rows = _rows_or_bad(body)
    h, col = _find_header(rows, ENT_COLS, ("date", "voucher_no", "code|account", "debit", "credit"))
    g = lambda r, f: (r[col[f]] if f in col and col[f] < len(r) else "").strip()
    by_name = {a["name"].strip().lower(): c for c, a in known.items()}
    errors, lines = [], []
    for i, r in enumerate(rows[h + 1:], start=h + 2):
        if not any(c.strip() for c in r):
            continue
        d = _date(g(r, "date"))
        if not d:
            errors.append({"row": i, "error": f"Date '{g(r, 'date')}' is not a date (use YYYY-MM-DD or DD/MM/YYYY)."}); continue
        if d < od:
            errors.append({"row": i, "error": f"{d} is before the opening date {od}."}); continue
        if st.get("closed_until") and d <= st["closed_until"]:
            errors.append({"row": i, "error": f"{d} is in a closed period (books closed up to {st['closed_until']})."}); continue
        vno = g(r, "voucher_no")[:60]
        if not vno:
            errors.append({"row": i, "error": "Voucher no. is empty."}); continue
        ref = g(r, "code").upper() or g(r, "account")
        code = ref.upper() if ref.upper() in known else by_name.get(ref.lower()) or (by_name.get(g(r, "account").lower()) if g(r, "account") else None)
        if not code:
            errors.append({"row": i, "error": f"Account '{ref}' is not in the chart of accounts."}); continue
        dr, cr = _num(g(r, "debit")), _num(g(r, "credit"))
        if dr is None or cr is None:
            errors.append({"row": i, "error": "Debit and credit must be numbers."}); continue
        if dr < 0:   # a negative debit is a credit, a negative credit a debit (some exports)
            dr, cr = 0, cr - dr
        if cr < 0:
            dr, cr = dr - cr, 0
        if (dr > 0) == (cr > 0):
            errors.append({"row": i, "error": "Give either a debit or a credit on each row (not both, not neither)."}); continue
        cc = norm_dept(g(r, "cost_centre")) if g(r, "cost_centre") else ""
        lines.append({"row": i, "date": d, "voucher_no": vno, "voucher_type": g(r, "voucher_type")[:40], "code": code, "dr": dr, "cr": cr,
                      "narration": g(r, "narration")[:300], "cost_centre": cc})
    vouchers: Dict[Tuple[str, str], List[dict]] = {}
    for ln in lines:
        vouchers.setdefault((ln["date"], ln["voucher_no"]), []).append(ln)
    for (d, v), ls in vouchers.items():
        diff = sum(x["dr"] - x["cr"] for x in ls)
        if diff:
            errors.append({"row": ls[0]["row"], "error": f"Voucher {v} of {d} does not balance (difference {sa(abs(diff))})."})
    if vouchers:
        dates = [d for d, _ in vouchers]
        have = {(x["date"], x["voucher_no"]) async for x in db.ic_gl.find({"active": True, "date": {"$gte": min(dates), "$lte": max(dates)}}, {"_id": 0, "date": 1, "voucher_no": 1})}
        for key in sorted(set(vouchers) & have)[:50]:
            errors.append({"row": vouchers[key][0]["row"], "error": f"Voucher {key[1]} of {key[0]} is already in the books."})
    if not lines and not errors:
        _bad("The file has no entry rows.")
    if errors:
        _fail(sorted(errors, key=lambda e: e["row"]))
    bid = f"GL-{uuid.uuid4().hex[:10].upper()}"
    at = now_iso()
    docs = [{"entry_id": f"{bid}-{n}", "batch_id": bid, "active": True, **{k: v for k, v in ln.items() if k != "row"}} for n, ln in enumerate(lines, start=1)]
    for k in range(0, len(docs), 1000):
        await db.ic_gl.insert_many([dict(x) for x in docs[k:k + 1000]])
    total = sum(x["dr"] for x in lines)
    batch = {"batch_id": bid, "kind": "entries", "filename": (body.filename or "")[:120], "rows": len(lines), "vouchers": len(vouchers), "total": sa(total),
             "from": min(x["date"] for x in lines), "to": max(x["date"] for x in lines), "status": "active", "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": at}
    await db.ic_gl_batches.insert_one(dict(batch))
    return {"saved": len(lines), "vouchers": len(vouchers), "total": sa(total), "batch_id": bid, "from": batch["from"], "to": batch["to"]}


@router.post("/batches/{batch_id}/undo")
async def undo_batch(batch_id: str, request: Request):
    """Switch an entries import off (kept, never deleted). It can be imported again after fixing the file."""
    u = await _importer(request)
    b = await db.ic_gl_batches.find_one({"batch_id": batch_id}, {"_id": 0})
    if not b:
        _bad("Import not found.", 404)
    if b["kind"] == "journal":
        _bad("A journal entry is not undone: reverse it (Journal entry → Reverse), so both entries stay in the books.")
    if b["kind"] != "entries":
        _bad("A chart of accounts import cannot be undone; import the corrected file again.")
    if b["status"] != "active":
        _bad("This import is already undone.")
    cu = (await _settings()).get("closed_until")
    if cu and str(b.get("from") or "") <= cu:
        _bad(f"This import has entries in a closed period (books closed up to {cu}). Reopen the books first.")
    await db.ic_gl.update_many({"batch_id": batch_id}, {"$set": {"active": False}})
    await db.ic_gl_batches.update_one({"batch_id": batch_id}, {"$set": {"status": "undone", "undone_by": u["employee_id"], "undone_by_name": u.get("name"), "undone_at": now_iso()}})
    return {"ok": True}


# ------------------------------------------------------------------ the numbers
async def _net(lo: Optional[str] = None, hi: Optional[str] = None, lo_incl: bool = True) -> Dict[str, Tuple[int, int]]:
    """code -> (debit, credit) of active entries with lo <= date <= hi (lo exclusive when lo_incl is False)."""
    rng = {}
    if lo:
        rng["$gte" if lo_incl else "$gt"] = lo
    if hi:
        rng["$lte"] = hi
    match = {"active": True, **({"date": rng} if rng else {})}
    out = {}
    async for x in db.ic_gl.aggregate([{"$match": match}, {"$group": {"_id": "$code", "dr": {"$sum": "$dr"}, "cr": {"$sum": "$cr"}}}]):
        out[x["_id"]] = (int(x["dr"]), int(x["cr"]))
    return out


def _day_before(d: str) -> str:
    return (date.fromisoformat(d) - timedelta(days=1)).isoformat()


async def _range(frm: Optional[str], to: Optional[str]) -> Tuple[str, str, str]:
    od = await _opening_or_default()
    f, t = _date(frm or "") or od, _date(to or "") or today_uae().isoformat()
    if f < od:
        f = od
    if t < f:
        _bad("The 'to' date is before the 'from' date.")
    return od, f, t


async def trial_balance(frm, to):
    od, f, t = await _range(frm, to)
    acc = await _accounts()
    before = await _net(hi=_day_before(f)) if f > od else {}
    period = await _net(f, t)
    rows, tot = [], dict(odr=0, ocr=0, dr=0, cr=0, cdr=0, ccr=0)
    for code in sorted(acc):
        a = acc[code]
        b0 = a.get("opening", 0) + (lambda p: p[0] - p[1])(before.get(code, (0, 0)))
        dr, cr = period.get(code, (0, 0))
        close = b0 + dr - cr
        if not (b0 or dr or cr):
            continue
        r = {"code": code, "name": a["name"], "type": a["type"], "group": a.get("group") or "", "open_dr": max(b0, 0), "open_cr": max(-b0, 0),
             "dr": dr, "cr": cr, "close_dr": max(close, 0), "close_cr": max(-close, 0)}
        for k, kk in (("odr", "open_dr"), ("ocr", "open_cr"), ("dr", "dr"), ("cr", "cr"), ("cdr", "close_dr"), ("ccr", "close_cr")):
            tot[k] += r[kk]
        rows.append(r)
    return {"from": f, "to": t, "opening_date": od, "rows": rows, "totals": tot, "balanced": tot["cdr"] == tot["ccr"] and tot["dr"] == tot["cr"]}


async def profit_loss(frm, to):
    od, f, t = await _range(frm, to)
    acc = await _accounts()
    period = await _net(f, t)
    sec = {"income": {}, "expense": {}}
    for code, a in acc.items():
        if a["type"] not in sec:
            continue
        dr, cr = period.get(code, (0, 0))
        bal = dr - cr + (a.get("opening", 0) if f <= od else 0)
        amt = -bal if a["type"] == "income" else bal
        if amt:
            sec[a["type"]].setdefault(a.get("group") or TYPE_LABEL[a["type"]], []).append({"code": code, "name": a["name"], "amount": amt})
    def pack(d):
        groups = [{"group": g, "accounts": sorted(v, key=lambda x: x["code"]), "total": sum(x["amount"] for x in v)} for g, v in sorted(d.items())]
        return groups, sum(x["total"] for x in groups)
    inc, ti = pack(sec["income"])
    exp, te = pack(sec["expense"])
    return {"from": f, "to": t, "income": inc, "expenses": exp, "total_income": ti, "total_expenses": te, "net_profit": ti - te}


async def balance_sheet(as_at):
    od, _, t = await _range(None, as_at)
    acc = await _accounts()
    upto = await _net(hi=t)
    sec = {"asset": {}, "liability": {}, "equity": {}}
    profit = 0
    for code, a in acc.items():
        dr, cr = upto.get(code, (0, 0))
        bal = a.get("opening", 0) + dr - cr
        if a["type"] in ("income", "expense"):
            profit -= bal
            continue
        amt = bal if a["type"] == "asset" else -bal
        if amt:
            sec[a["type"]].setdefault(a.get("group") or TYPE_LABEL[a["type"]], []).append({"code": code, "name": a["name"], "amount": amt})
    def pack(d):
        groups = [{"group": g, "accounts": sorted(v, key=lambda x: x["code"]), "total": sum(x["amount"] for x in v)} for g, v in sorted(d.items())]
        return groups, sum(x["total"] for x in groups)
    assets, ta = pack(sec["asset"])
    liabs, tl = pack(sec["liability"])
    eq, teq = pack(sec["equity"])
    return {"as_at": t, "opening_date": od, "assets": assets, "liabilities": liabs, "equity": eq, "profit_to_date": profit,
            "total_assets": ta, "total_liabilities": tl, "total_equity": teq + profit, "difference": ta - (tl + teq + profit)}


async def ledger(code, frm, to, limit: int = 5000):
    od, f, t = await _range(frm, to)
    acc = await _accounts()
    code = (code or "").upper()
    a = acc.get(code)
    if not a:
        _bad("Choose an account.", 404)
    q = {"active": True, "code": code}
    before = 0
    if f > od:
        async for x in db.ic_gl.aggregate([{"$match": {**q, "date": {"$lt": f}}}, {"$group": {"_id": None, "dr": {"$sum": "$dr"}, "cr": {"$sum": "$cr"}}}]):
            before = int(x["dr"]) - int(x["cr"])
    opening = a.get("opening", 0) + before
    rows, bal, tdr, tcr = [], opening, 0, 0
    cur = db.ic_gl.find({**q, "date": {"$gte": f, "$lte": t}}, {"_id": 0}).sort([("date", 1), ("voucher_no", 1), ("entry_id", 1)])
    n = 0
    async for e in cur:
        bal += e["dr"] - e["cr"]
        tdr += e["dr"]; tcr += e["cr"]
        n += 1
        if n <= limit:
            rows.append({"date": e["date"], "voucher_no": e["voucher_no"], "voucher_type": e.get("voucher_type", ""), "narration": e.get("narration", ""),
                         "cost_centre": e.get("cost_centre", ""), "dr": e["dr"], "cr": e["cr"], "balance": bal})
    return {"account": {"code": code, "name": a["name"], "type": a["type"], "group": a.get("group") or ""}, "from": f, "to": t, "opening": opening,
            "rows": rows, "total_dr": tdr, "total_cr": tcr, "closing": bal, "count": n, "truncated": n > limit}


async def budget_vs_actual(fy_id):
    fy = await db.ic_fin_years.find_one({"fy_id": fy_id}, {"_id": 0}) if fy_id else None
    if not fy:
        t = today_uae().isoformat()
        fy = await db.ic_fin_years.find_one({"start": {"$lte": t}, "end": {"$gte": t}}, {"_id": 0}) or await db.ic_fin_years.find_one({}, {"_id": 0}, sort=[("start", -1)])
    if not fy:
        _bad("No financial year is set up yet (Financial year & budget).", 404)
    v = _approved(fy)
    basis = "approved"
    if not v:
        v, basis = _working(fy), "not approved (working version)"
    budgets = (v or {}).get("budgets") or {}
    months = fy["months"]
    acc = await _accounts()
    exp_codes = [c for c, a in acc.items() if a["type"] == "expense"]
    actual: Dict[str, List[int]] = {}
    pipe = [{"$match": {"active": True, "code": {"$in": exp_codes}, "date": {"$gte": fy["start"], "$lte": fy["end"]}}},
            {"$group": {"_id": {"cc": "$cost_centre", "m": {"$substr": ["$date", 0, 7]}}, "dr": {"$sum": "$dr"}, "cr": {"$sum": "$cr"}}}]
    async for x in db.ic_gl.aggregate(pipe):
        cc = x["_id"]["cc"] or ""
        m = x["_id"]["m"]
        if m in months:
            actual.setdefault(cc, [0] * len(months))[months.index(m)] += int(x["dr"]) - int(x["cr"])
    rows = []
    for d in sorted(set(budgets) | set(actual)):
        b = budgets.get(d) or [0] * len(months)
        a = actual.get(d) or [0] * len(months)
        tb, tact = sum(b), sum(a)
        rows.append({"department": d or "No department", "budget": tb, "actual": tact, "variance": tb - tact, "used_pct": round(tact * 100 / tb, 1) if tb else None,
                     "months": [{"month": m, "budget": b[i], "actual": a[i]} for i, m in enumerate(months)]})
    tb, tact = sum(r["budget"] for r in rows), sum(r["actual"] for r in rows)
    return {"fy": {"fy_id": fy["fy_id"], "name": fy["name"], "start": fy["start"], "end": fy["end"]}, "basis": basis, "months": months, "rows": rows,
            "total_budget": tb, "total_actual": tact, "total_variance": tb - tact}


# ------------------------------------------------------------------ report endpoints (JSON or Excel)
def _money_fields(obj):
    """fils -> '1234.50' strings for the screen (keys listed below), recursively."""
    MONEY = {"open_dr", "open_cr", "dr", "cr", "close_dr", "close_cr", "odr", "ocr", "cdr", "ccr", "amount", "total", "total_income", "total_expenses", "net_profit",
             "profit_to_date", "total_assets", "total_liabilities", "total_equity", "difference", "opening", "closing", "balance", "total_dr", "total_cr",
             "budget", "actual", "variance", "total_budget", "total_actual", "total_variance"}
    if isinstance(obj, list):
        return [_money_fields(x) for x in obj]
    if isinstance(obj, dict):
        return {k: (sa(v) if k in MONEY and isinstance(v, int) and not isinstance(v, bool) else _money_fields(v)) for k, v in obj.items()}
    return obj


A = lambda f: float(sa(f))


def _xlsx(kind: str, d: dict) -> dict:
    if kind == "trial-balance":
        rows = [[r["code"], r["name"], TYPE_LABEL[r["type"]], A(r["open_dr"]), A(r["open_cr"]), A(r["dr"]), A(r["cr"]), A(r["close_dr"]), A(r["close_cr"])] for r in d["rows"]]
        t = d["totals"]
        rows.append(["", "TOTAL", "", A(t["odr"]), A(t["ocr"]), A(t["dr"]), A(t["cr"]), A(t["cdr"]), A(t["ccr"])])
        sh = {"title": "Trial balance", "note": f"Trial balance {d['from']} to {d['to']}", "headers": ["Code", "Account", "Type", "Opening Dr", "Opening Cr", "Debit", "Credit", "Closing Dr", "Closing Cr"],
              "rows": rows, "widths": [10, 34, 12, 14, 14, 14, 14, 14, 14]}
    elif kind in ("profit-loss", "balance-sheet"):
        rows = []
        parts = [("Income", d["income"], d["total_income"]), ("Expenses", d["expenses"], d["total_expenses"])] if kind == "profit-loss" else \
                [("Assets", d["assets"], d["total_assets"]), ("Liabilities", d["liabilities"], d["total_liabilities"]), ("Equity", d["equity"], None)]
        for title, groups, total in parts:
            rows.append([title.upper(), "", ""])
            for g in groups:
                rows.append(["", g["group"], ""])
                rows.extend([[a["code"], "   " + a["name"], A(a["amount"])] for a in g["accounts"]])
                rows.append(["", f"Total {g['group']}", A(g["total"])])
            if kind == "balance-sheet" and title == "Equity":
                rows.append(["", "Profit / loss to date", A(d["profit_to_date"])])
                total = d["total_equity"]
            rows.append(["", f"TOTAL {title.upper()}", A(total)])
            rows.append(["", "", ""])
        if kind == "profit-loss":
            rows.append(["", "NET PROFIT" if d["net_profit"] >= 0 else "NET LOSS", A(d["net_profit"])])
            note = f"Profit & loss {d['from']} to {d['to']}"
        else:
            rows.append(["", "LIABILITIES + EQUITY", A(d["total_liabilities"] + d["total_equity"])])
            note = f"Balance sheet as at {d['as_at']}"
        sh = {"title": "Profit and loss" if kind == "profit-loss" else "Balance sheet", "note": note, "headers": ["Code", "Account", "Amount (AED)"], "rows": rows, "widths": [10, 44, 16]}
    elif kind == "ledger":
        rows = [["", "Opening balance", "", "", "", "", "", A(d["opening"])]]
        rows += [[r["date"], r["voucher_no"], r["voucher_type"], r["narration"], r["cost_centre"], A(r["dr"]), A(r["cr"]), A(r["balance"])] for r in d["rows"]]
        rows.append(["", "Closing balance", "", "", "", A(d["total_dr"]), A(d["total_cr"]), A(d["closing"])])
        sh = {"title": "Ledger", "note": f"Ledger: {d['account']['code']} {d['account']['name']}, {d['from']} to {d['to']} (balance: debit positive)",
              "headers": ["Date", "Voucher", "Type", "Narration", "Cost centre", "Debit", "Credit", "Balance"], "rows": rows, "widths": [12, 14, 12, 40, 14, 14, 14, 16]}
    else:   # budget-vs-actual
        rows = [[r["department"], A(r["budget"]), A(r["actual"]), A(r["variance"]), r["used_pct"]] + [A(m["actual"]) for m in r["months"]] for r in d["rows"]]
        rows.append(["TOTAL", A(d["total_budget"]), A(d["total_actual"]), A(d["total_variance"]), None] + [None] * len(d["months"]))
        sh = {"title": "Budget vs actual", "note": f"{d['fy']['name']}: budget ({d['basis']}) against expense accounts by cost centre",
              "headers": ["Department", "Budget", "Actual", "Left (budget - actual)", "Used %"] + [f"Actual {m}" for m in d["months"]], "rows": rows, "widths": [22, 14, 14, 18, 9]}
    return {"filename": f"{kind}_{today_uae().isoformat()}.xlsx", "content_base64": xlsx_base64([sh])}


async def _report(kind: str, q: dict) -> dict:
    if kind == "trial-balance":
        return await trial_balance(q.get("from"), q.get("to"))
    if kind == "profit-loss":
        return await profit_loss(q.get("from"), q.get("to"))
    if kind == "balance-sheet":
        return await balance_sheet(q.get("as_at") or q.get("to"))
    if kind == "ledger":
        return await ledger(q.get("code"), q.get("from"), q.get("to"))
    if kind == "budget-vs-actual":
        return await budget_vs_actual(q.get("fy_id"))
    _bad("Unknown report.", 404)


@router.get("/reports/{kind}")
async def report(kind: str, request: Request):
    await _viewer(request)
    await sync_purchases()
    q = dict(request.query_params)
    d = await _report(kind, q)
    d["books_empty"] = not await db.ic_accounts.count_documents({})
    if q.get("format") == "xlsx":
        return _xlsx(kind, d)
    return _money_fields(d)


# ------------------------------------------------------------------ journal entry (Accounts)
class JLine(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: str
    debit: Optional[str] = "0"
    credit: Optional[str] = "0"
    narration: Optional[str] = ""
    cost_centre: Optional[str] = ""


class JournalIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    date: str
    voucher_no: Optional[str] = ""
    narration: Optional[str] = ""
    lines: List[JLine]


async def _accountant(request: Request) -> dict:
    u = await _viewer(request)
    if not is_accountant(u):
        _bad("Only Accounts (Finance), the Internal Controller or the Admin can post journal entries.", 403)
    return u


async def _next_jv(day: str) -> str:
    y = day[:4]
    doc = await db.ic_books_settings.find_one_and_update({"key": f"jv-counter-{y}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    return f"JV-{y}-{int(doc['seq']):04d}"


async def _post(u: dict, day: str, vno: str, vtype: str, narration: str, lines: List[dict], extra: Optional[dict] = None) -> dict:
    bid = f"JV-{uuid.uuid4().hex[:10].upper()}"
    at = now_iso()
    docs = [{"entry_id": f"{bid}-{n}", "batch_id": bid, "active": True, "date": day, "voucher_no": vno, "voucher_type": vtype, "code": ln["code"], "dr": ln["dr"], "cr": ln["cr"],
             "narration": (ln.get("narration") or narration)[:300], "cost_centre": ln.get("cost_centre") or "", "entered_by": u["employee_id"]} for n, ln in enumerate(lines, start=1)]
    await db.ic_gl.insert_many([dict(x) for x in docs])
    total = sum(x["dr"] for x in lines)
    batch = {"batch_id": bid, "kind": "journal", "filename": "", "voucher_no": vno, "date": day, "narration": narration[:300], "rows": len(lines), "vouchers": 1,
             "total": sa(total), "from": day, "to": day, "status": "active", "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": at, **(extra or {})}
    await db.ic_gl_batches.insert_one(dict(batch))
    return batch


@router.post("/journal")
async def post_journal(body: JournalIn, request: Request):
    """One balanced voucher: pick the ledgers (accounts), a debit or a credit on each line. Debits must equal credits. Never edited later: reverse it instead."""
    u = await _accountant(request)
    st = await _settings()
    od = st.get("opening_date")
    acc = await _accounts()
    if not od or not acc:
        _bad("Import the chart of accounts first (Books import).")
    day = _date(body.date)
    if not day:
        _bad("Enter the date as YYYY-MM-DD or DD/MM/YYYY.")
    if day < od:
        _bad(f"{day} is before the books' opening date {od}.")
    if day > today_uae().isoformat():
        _bad("A journal entry cannot be dated in the future.")
    if st.get("closed_until") and day <= st["closed_until"]:
        _bad(f"The books are closed up to {st['closed_until']}. Date the entry after that, or ask the Internal Controller to reopen.")
    narration = (body.narration or "").strip()
    if len(narration) < 3:
        _bad("Write what the entry is for (narration).")
    lines, errors = [], []
    for i, ln in enumerate(body.lines, start=1):
        code = (ln.code or "").strip().upper()
        dr, cr = _num(ln.debit or "0"), _num(ln.credit or "0")
        if not code and not dr and not cr:
            continue
        if code not in acc:
            errors.append({"row": i, "error": f"Line {i}: choose a ledger from the chart of accounts."}); continue
        if dr is None or cr is None or dr < 0 or cr < 0:
            errors.append({"row": i, "error": f"Line {i}: debit and credit must be positive numbers."}); continue
        if (dr > 0) == (cr > 0):
            errors.append({"row": i, "error": f"Line {i}: give either a debit or a credit."}); continue
        lines.append({"code": code, "dr": dr, "cr": cr, "narration": (ln.narration or "").strip()[:300], "cost_centre": norm_dept(ln.cost_centre) if (ln.cost_centre or "").strip() else ""})
    if errors:
        _fail(errors)
    if len(lines) < 2:
        _bad("A journal entry needs at least two lines (one debit and one credit).")
    diff = sum(x["dr"] - x["cr"] for x in lines)
    if diff:
        _bad(f"Debits and credits do not agree: debits are {'more' if diff > 0 else 'less'} by {sa(abs(diff))}.")
    vno = (body.voucher_no or "").strip().upper()[:40] or await _next_jv(day)
    if await db.ic_gl.find_one({"active": True, "date": day, "voucher_no": vno}, {"_id": 1}):
        _bad(f"Voucher {vno} of {day} is already in the books. Use another number or leave it empty.", 409)
    b = await _post(u, day, vno, "Journal", narration, lines)
    return {"saved": True, "batch_id": b["batch_id"], "voucher_no": vno, "date": day, "total": b["total"], "lines": len(lines)}


@router.get("/journals")
async def list_journals(request: Request, limit: int = 30):
    await _viewer(request)
    acc = await _accounts()
    batches = await db.ic_gl_batches.find({"kind": "journal"}, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 200)))
    ids = [b["batch_id"] for b in batches]
    by = {}
    async for e in db.ic_gl.find({"batch_id": {"$in": ids}}, {"_id": 0}).sort("entry_id", 1):
        by.setdefault(e["batch_id"], []).append({"code": e["code"], "name": (acc.get(e["code"]) or {}).get("name", e["code"]), "dr": sa(e["dr"]), "cr": sa(e["cr"]),
                                                  "narration": e.get("narration", ""), "cost_centre": e.get("cost_centre", "")})
    return {"journals": [{**b, "lines": by.get(b["batch_id"], [])} for b in batches]}


class ReverseIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    date: Optional[str] = None
    note: Optional[str] = ""


@router.post("/journals/{batch_id}/reverse")
async def reverse_journal(batch_id: str, body: ReverseIn, request: Request):
    """Cancel a wrong journal entry the accounting way: a new entry with debits and credits swapped. Both stay in the books."""
    u = await _accountant(request)
    b = await db.ic_gl_batches.find_one({"batch_id": batch_id, "kind": "journal"}, {"_id": 0})
    if not b:
        _bad("Journal entry not found.", 404)
    if b.get("reversed_by_batch") or b.get("reverses"):
        _bad("This entry is already reversed (or is itself a reversal).")
    day = _date(body.date or "") or today_uae().isoformat()
    if day < b["date"]:
        _bad("The reversal cannot be dated before the entry it reverses.")
    cu = (await _settings()).get("closed_until")
    if cu and day <= cu:
        _bad(f"The books are closed up to {cu}. Date the reversal after that.")
    lines = [{"code": e["code"], "dr": e["cr"], "cr": e["dr"], "narration": e.get("narration", ""), "cost_centre": e.get("cost_centre", "")}
             async for e in db.ic_gl.find({"batch_id": batch_id, "active": True}, {"_id": 0})]
    if not lines:
        _bad("This entry has no active lines.")
    note = (body.note or "").strip()
    rv = await _post(u, day, f"REV-{b['voucher_no']}"[:40], "Reversal", f"Reversal of {b['voucher_no']}" + (f": {note}" if note else ""), lines, {"reverses": batch_id})
    await db.ic_gl_batches.update_one({"batch_id": batch_id}, {"$set": {"reversed_by_batch": rv["batch_id"], "reversed_at": rv["at"], "reversed_by_name": rv["by_name"]}})
    return {"reversed": True, "batch_id": rv["batch_id"], "voucher_no": rv["voucher_no"]}


# ------------------------------------------------------------------ month closing (Internal Controller)
class CloseIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    until: Optional[str] = None     # close the books up to and including this date; empty = reopen everything
    reason: Optional[str] = ""


@router.post("/close")
async def close_books(body: CloseIn, request: Request):
    """Close the books up to a date (usually a month end). Closed dates take no new journal, import, undo or reversal.
    Moving the date back (reopening) needs a reason. Every change is kept in the history."""
    u = await _importer(request)
    st = await _settings()
    od = st.get("opening_date")
    if not od:
        _bad("Import the chart of accounts first.")
    cur = st.get("closed_until")
    until = _date(body.until or "") if (body.until or "").strip() else None
    if (body.until or "").strip() and not until:
        _bad("Enter the date as YYYY-MM-DD or DD/MM/YYYY.")
    if until and until < od:
        _bad(f"The date is before the books' opening date {od}.")
    if until and until >= today_uae().isoformat():
        _bad("You can close the books up to yesterday at the latest.")
    if until == cur:
        _bad("The books are already closed up to that date.")
    reason = (body.reason or "").strip()
    reopening = cur and (until is None or until < cur)
    if reopening and len(reason) < 10:
        _bad("Reopening a closed period needs a reason (10 characters at least).")
    row = {"action": "reopened" if reopening else "closed", "from": cur, "to": until, "reason": reason[:300], "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso()}
    await db.ic_books_settings.update_one({"key": "books"}, {"$set": {"closed_until": until}, "$push": {"close_history": row}})
    return {"closed_until": until, "action": row["action"]}


# ------------------------------------------------------------------ empty books: default opening date + standard chart of accounts
async def _opening_or_default() -> str:
    """The books' opening date; before anything is set up: the start of the current financial year (else 1 January)."""
    od = (await _settings()).get("opening_date")
    if od:
        return od
    t = today_uae().isoformat()
    fy = await db.ic_fin_years.find_one({"start": {"$lte": t}, "end": {"$gte": t}}, {"_id": 0, "start": 1})
    return (fy or {}).get("start") or f"{t[:4]}-01-01"


STANDARD_CHART = [   # code, name, type, group  (a UAE jewellery retailer; edit or import your own later)
    ("1000", "Cash in hand", "asset", "Cash-in-Hand"), ("1010", "Petty cash", "asset", "Cash-in-Hand"),
    ("1100", "Bank - current account", "asset", "Bank Accounts"), ("1110", "Card settlements receivable", "asset", "Current Assets"), ("1120", "Sales receipts to allocate (cash / card)", "asset", "Current Assets"),
    ("1200", "Trade debtors", "asset", "Sundry Debtors"), ("1300", "Stock - gold", "asset", "Stock-in-Hand"), ("1310", "Stock - diamond & studded", "asset", "Stock-in-Hand"),
    ("1320", "Stock - other", "asset", "Stock-in-Hand"), ("1400", "VAT input (recoverable)", "asset", "Current Assets"), ("1450", "Prepaid expenses & deposits", "asset", "Current Assets"),
    ("1500", "Furniture, fixtures & equipment", "asset", "Fixed Assets"), ("1510", "Accumulated depreciation", "asset", "Fixed Assets"),
    ("2000", "Trade creditors", "liability", "Sundry Creditors"), ("2100", "VAT output (payable)", "liability", "Duties & Taxes"), ("2200", "Accrued expenses", "liability", "Current Liabilities"),
    ("2300", "Salaries payable", "liability", "Current Liabilities"), ("2400", "End-of-service provision", "liability", "Provisions"), ("2500", "Bank loan", "liability", "Loans (Liability)"),
    ("3000", "Capital", "equity", "Capital Account"), ("3100", "Retained earnings", "equity", "Reserves & Surplus"), ("3200", "Drawings", "equity", "Capital Account"),
    ("4000", "Sales - gold", "income", "Sales Accounts"), ("4010", "Sales - diamond & studded", "income", "Sales Accounts"), ("4020", "Sales - other", "income", "Sales Accounts"),
    ("4100", "Making charges income", "income", "Direct Incomes"), ("4900", "Other income", "income", "Indirect Incomes"),
    ("5000", "Purchases / cost of sales", "expense", "Purchase Accounts"), ("5100", "Salaries & wages", "expense", "Indirect Expenses"), ("5110", "Commission & incentives", "expense", "Indirect Expenses"),
    ("5200", "Rent", "expense", "Indirect Expenses"), ("5210", "Utilities", "expense", "Indirect Expenses"), ("5300", "Marketing & advertising", "expense", "Indirect Expenses"),
    ("5400", "Office & stationery", "expense", "Indirect Expenses"), ("5410", "IT & software", "expense", "Indirect Expenses"), ("5420", "Repairs & maintenance", "expense", "Indirect Expenses"),
    ("5500", "Travel", "expense", "Indirect Expenses"), ("5600", "Bank & card charges", "expense", "Indirect Expenses"), ("5700", "Depreciation", "expense", "Indirect Expenses"),
    ("5900", "Other expenses", "expense", "Indirect Expenses"),
]


@router.post("/setup-standard")
async def setup_standard(request: Request):
    """Start the books without a file: the standard chart of accounts (zero opening balances), opening date = start of this financial year.
    Only when the books have no accounts yet. Accounts can then post journal entries at once; more accounts can be imported later."""
    u = await _viewer(request)
    if not (is_ic(u) or is_accountant(u)):
        _bad("Only the Internal Controller or Accounts can set up the books.", 403)
    if await db.ic_accounts.count_documents({}):
        _bad("The books already have a chart of accounts. Import a file to add or change accounts.", 409)
    od = await _opening_or_default()
    at = now_iso()
    bid = f"ACC-{uuid.uuid4().hex[:10].upper()}"
    await db.ic_accounts.insert_many([{"code": c, "name": n, "type": t, "group": g, "opening": 0, "updated_at": at, "batch_id": bid} for c, n, t, g in STANDARD_CHART])
    await db.ic_books_settings.update_one({"key": "books"}, {"$set": {"key": "books", "opening_date": od, "updated_by": u["employee_id"], "updated_at": at}}, upsert=True)
    await db.ic_gl_batches.insert_one({"batch_id": bid, "kind": "accounts", "filename": "Standard chart of accounts", "rows": len(STANDARD_CHART), "new": len(STANDARD_CHART),
                                       "status": "active", "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": at})
    return {"saved": len(STANDARD_CHART), "opening_date": od}


# ------------------------------------------------------------------ purchases post to the books by themselves
# A supplier invoice approved by Finance:  Dr expense (by category) + Dr VAT input  /  Cr Trade creditors
# The same invoice paid:                    Dr Trade creditors  /  Cr Bank
# Posted once each (batch "source" key), AED, department = the purchase's department (so Budget vs actual sees it).
# A date in a closed period moves to the first open day. Missing standard ledgers are added (zero opening).
CATEGORY_LEDGER = {"it": "5410", "marketing": "5300", "maintenance": "5420", "stationery": "5400", "cleaning": "5900", "packaging": "5900", "uniforms": "5900",
                   "services": "5900", "furniture": "1500", "gold_stock": "1300", "diamond_stock": "1310", "other": "5900"}
LEDGER_NAME = {c: (n, t, g) for c, n, t, g in STANDARD_CHART}
_sync_at = 0.0


async def _ensure_ledgers(codes) -> None:
    have = {a["code"] async for a in db.ic_accounts.find({"code": {"$in": list(codes)}}, {"_id": 0, "code": 1})}
    for c in set(codes) - have:
        n, t, g = LEDGER_NAME[c]
        await db.ic_accounts.update_one({"code": c}, {"$setOnInsert": {"code": c, "name": n, "type": t, "group": g, "opening": 0, "updated_at": now_iso(), "batch_id": "AUTO"}}, upsert=True)


def _fils_aed(v) -> int:
    v = _num(str(v if v is not None else 0))
    return v or 0


async def _post_auto(source: str, day: str, vno: str, vtype: str, narration: str, lines: List[dict], od: str, closed: Optional[str], kind: str = "purchase") -> bool:
    note = ""
    if day < od:
        day, note = od, f" (dated {day}, before the books' opening: posted on {od})"
    if closed and day <= closed:
        nd = (date.fromisoformat(closed) + timedelta(days=1)).isoformat()
        day, note = nd, f" (dated in a closed period: posted on {nd})"
    if day > today_uae().isoformat():
        day = today_uae().isoformat()
    lines = [x for x in lines if x["dr"] or x["cr"]]
    if not lines or sum(x["dr"] - x["cr"] for x in lines):
        return False
    from pymongo.errors import DuplicateKeyError
    bid = f"AP-{uuid.uuid4().hex[:10].upper()}"
    try:   # claim first: two syncs at once never post twice
        await db.ic_gl_batches.insert_one({"batch_id": bid, "kind": kind, "source": source, "voucher_no": vno, "date": day, "narration": (narration + note)[:300],
                                           "rows": len(lines), "vouchers": 1, "total": sa(sum(x["dr"] for x in lines)), "from": day, "to": day, "status": "active",
                                           "by": "system", "by_name": "Nishka One (from Sales)" if kind == "sales" else "Nishka One (from Procurement)", "at": now_iso()})
    except DuplicateKeyError:
        return False
    await db.ic_gl.insert_many([{"entry_id": f"{bid}-{n}", "batch_id": bid, "active": True, "date": day, "voucher_no": vno, "voucher_type": vtype, "code": x["code"],
                                 "dr": x["dr"], "cr": x["cr"], "narration": (narration + note)[:300], "cost_centre": x.get("cost_centre", ""), "entered_by": "system"}
                                for n, x in enumerate(lines, start=1)])
    return True


async def sync_purchases(force: bool = False) -> dict:
    """Post every approved / paid supplier invoice not posted yet. Cheap when nothing is new; at most once a minute unless forced."""
    global _sync_at
    import time
    if not force and time.monotonic() - _sync_at < 60:
        return {"skipped": True}
    _sync_at = time.monotonic()
    st = await _settings()
    od = st.get("opening_date")
    if not od or not await db.ic_accounts.count_documents({}):
        return {"posted": 0, "paid": 0, "note": "no books yet"}
    await db.ic_gl_batches.create_index("source", unique=True, sparse=True)
    closed = st.get("closed_until")
    done = {b["source"] async for b in db.ic_gl_batches.find({"source": {"$exists": True}}, {"_id": 0, "source": 1})}
    from routes.ic_budget import budget_dept
    posted = paid = 0
    async for inv in db.proc_invoices.find({"status": {"$in": ["approved", "paid"]}}, {"_id": 0, "history": 0}):
        k_inv, k_pay = f"inv:{inv['inv_id']}", f"pay:{inv['inv_id']}"
        if k_inv in done and (inv["status"] != "paid" or k_pay in done):
            continue
        pr = None
        if inv.get("pr_id"):
            pr = await db.proc_requisitions.find_one({"pr_id": inv["pr_id"]}, {"_id": 0, "for_department": 1, "department": 1, "category_id": 1, "budget_category_id": 1, "number": 1})
        if not pr and inv.get("po_id"):
            po = await db.proc_purchase_orders.find_one({"po_id": inv["po_id"]}, {"_id": 0, "pr_id": 1})
            if po and po.get("pr_id"):
                pr = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0, "for_department": 1, "department": 1, "category_id": 1, "budget_category_id": 1, "number": 1})
        pr = pr or {}
        cat = str(inv.get("category_id") or pr.get("budget_category_id") or pr.get("category_id") or "other").lower()
        exp = CATEGORY_LEDGER.get(cat, "5900")
        dept = budget_dept({**pr, "for_department": inv.get("for_department") or pr.get("for_department")}) if (pr or inv.get("for_department")) else ""
        dept = "" if dept == "UNASSIGNED" else dept
        rate = float(inv.get("fx_per_aed") or 1) or 1
        total = _fils_aed(inv.get("total_aed") if inv.get("total_aed") is not None else inv.get("total"))
        vat = _fils_aed(round(float(inv.get("vat_amount") or 0) / (rate if (inv.get("currency") or "AED") != "AED" else 1), 2))
        vat = min(max(vat, 0), total)
        who = inv.get("supplier_name") or "supplier"
        ref = " · ".join(x for x in (inv.get("number"), inv.get("supplier_invoice_no"), pr.get("number") or inv.get("pr_number")) if x)
        await _ensure_ledgers({exp, "1400", "2000", "1100"})
        if k_inv not in done:
            day = str(inv.get("invoice_date") or inv.get("approved_at") or inv.get("created_at") or today_uae().isoformat())[:10]
            ok_ = await _post_auto(k_inv, _date(day) or today_uae().isoformat(), str(inv.get("number") or "SINV")[:40], "Purchase invoice", f"{who}: {ref}",
                                   [{"code": exp, "dr": total - vat, "cr": 0, "cost_centre": dept}, {"code": "1400", "dr": vat, "cr": 0}, {"code": "2000", "dr": 0, "cr": total}], od, closed)
            posted += ok_
        if inv["status"] == "paid" and k_pay not in done:
            day = str(inv.get("paid_at") or today_uae().isoformat())[:10]
            ok_ = await _post_auto(k_pay, _date(day) or today_uae().isoformat(), f"PAY-{inv.get('number') or ''}"[:40], "Supplier payment", f"Paid {who}: {ref}" + (f" ({inv['payment_ref']})" if inv.get("payment_ref") else ""),
                                   [{"code": "2000", "dr": total, "cr": 0}, {"code": "1100", "dr": 0, "cr": total}], od, closed)
            paid += ok_
    sales = await _sync_sales(od, closed)
    return {"posted": posted, "paid": paid, "sales_days": sales}


@router.post("/sync-purchases")
async def sync_now(request: Request):
    u = await _viewer(request)
    if not (is_ic(u) or is_accountant(u)):
        _bad("Only the Internal Controller or Accounts can do this.", 403)
    return await sync_purchases(force=True)


# ------------------------------------------------------------------ sales post to the books by themselves
# One entry per day per store from the uploaded sales (sales_invoices, net after discount, returns included as minus):
#   Dr 1120 Sales receipts to allocate (cash / card)   /   Cr 4000 gold · 4010 diamond & studded · 4020 other
# The sales file has no VAT column and no cost, so VAT and cost of sales are not posted (Accounts posts them by journal).
# A day uploaded again with other figures gets an adjustment entry for the difference only.
SALES_SEGMENT = [("4000", ["GJW", "GCGB"]), ("4010", ["DJW", "PRJW", "UDJW", "PTJW"])]   # the rest -> 4020


async def _sync_sales(od: str, closed: Optional[str]) -> int:
    seg = {"$switch": {"branches": [{"case": {"$in": ["$article_type", codes]}, "then": code} for code, codes in SALES_SEGMENT], "default": "4020"}}
    rows = db.sales_invoices.aggregate([
        {"$match": {"date": {"$gte": od, "$lte": today_uae().isoformat()}, "branch": {"$nin": ["HO", "", None]}}},
        {"$group": {"_id": {"d": "$date", "b": "$branch", "s": seg}, "v": {"$sum": {"$ifNull": ["$net_amount", 0]}}}}])
    days: Dict[Tuple[str, str], Dict[str, int]] = {}
    async for r in rows:
        k = (str(r["_id"]["d"])[:10], str(r["_id"]["b"]).upper())
        days.setdefault(k, {})[r["_id"]["s"]] = days.get(k, {}).get(r["_id"]["s"], 0) + _fils_aed(round(float(r["v"] or 0), 2))
    if not days:
        return 0
    await _ensure_ledgers({"1120", "4000", "4010", "4020"})
    await db.ic_sales_posted.create_index("key", unique=True)
    posted = {x["key"]: x for x in [d async for d in db.ic_sales_posted.find({"key": {"$in": [f"sale:{d}:{b}" for d, b in days]}}, {"_id": 0})]}
    n = 0
    for (d, b), amounts in sorted(days.items()):
        key = f"sale:{d}:{b}"
        before = (posted.get(key) or {}).get("amounts") or {}
        diff = {c: amounts.get(c, 0) - before.get(c, 0) for c in set(amounts) | set(before)}
        diff = {c: v for c, v in diff.items() if v}
        if not diff:
            continue
        ver = int((posted.get(key) or {}).get("version") or 0) + 1
        lines = []
        for c, v in sorted(diff.items()):   # sales: credit (a return / lower re-upload: debit)
            lines.append({"code": c, "dr": max(-v, 0), "cr": max(v, 0)})
        tot = sum(diff.values())
        lines.append({"code": "1120", "dr": max(tot, 0), "cr": max(-tot, 0)})
        what = "Sales" if ver == 1 else f"Sales adjustment {ver - 1} (day uploaded again)"
        ok_ = await _post_auto(f"{key}:v{ver}", d, f"SAL-{d.replace('-', '')}-{b}"[:40], "Sales", f"{what} {b} {d}, net after discount (VAT and cost of sales not in the sales file)", lines, od, closed, kind="sales")
        if ok_:
            await db.ic_sales_posted.update_one({"key": key}, {"$set": {"key": key, "amounts": amounts, "version": ver, "at": now_iso()}}, upsert=True)
            n += 1
    return n
