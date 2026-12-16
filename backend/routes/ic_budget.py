r"""Internal Controller module, section 2: Financial Year & Budget (department budgets per year, set by the IC, approved by the Chairman).
Money is stored as whole fils (AED x 100, integers) and shown with two decimals: no floating point anywhere.
Year        name, start, end. Years never overlap and are at most 18 months. The year whose dates include today (Asia/Dubai) is the current year.
Version     every year has versions: the original, then Revision 1, 2 ... Each version holds the monthly budget of every department.
            Draft / returned: the IC edits. Submitted: waits for the Chairman. Approved: locked and used by every report.
            An approved year keeps using its approved figures while a revision waits for the Chairman. All versions are kept.
Who         IC (or Admin) writes and submits. Only the Chairman approves or returns, and never his own submission.
            Chairman, MD, Finance Director, Senior Internal Auditor, Admin and the IC can read everything. A Department Head reads only his own department.
Spending    purchase requests and bills of the department (proc_requisitions): committed = approved / PO created, spent = invoiced / closed,
            counted by approved date inside the year.
Everything is checked here on the server."""
import base64
import csv
import io
import logging
import re
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from database import db
from helpers.hr_access import clean_text, departments_headed, has_cap, is_admin, is_chairman, load_actor, norm_dept, notify, now_iso, role_of, today_uae, users_with
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ic", tags=["Internal Controller · Budget"])
MAX_FILS = 99_999_999_999_99               # numeric(14,2)
MAX_MONTHS = 18
_indexed = False
async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.ic_fin_years.create_index("fy_id", unique=True)
    await db.ic_fin_years.create_index("name", unique=True)
    await db.ic_reminder_log.create_index("key", unique=True)
    _indexed = True
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
# ------------------------------------------------------------------ money
def to_fils(v, label: str = "amount") -> int:
    try:
        d = Decimal(str(v).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        _bad(f"{label}: enter a number.")
    if not d.is_finite():
        _bad(f"{label}: enter a number.")
    if d < 0:
        _bad(f"{label}: cannot be negative.")
    d = d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    f = int(d * 100)
    if f > MAX_FILS:
        _bad(f"{label}: too large.")
    return f
def aed(f: int) -> str:
    return f"{f // 100}.{f % 100:02d}"
def spread(total: int, n: int) -> List[int]:
    base, rem = divmod(total, n)
    return [base + (1 if i < rem else 0) for i in range(n)]
def scale_months(m: List[int], pct: Decimal) -> List[int]:
    """Scale the TOTAL by the percent, then keep the months in the same proportion; the months always add up to the new total exactly."""
    total, new = sum(m), scale(sum(m), pct)
    if total == 0:
        return [0] * len(m)
    out = [x * new // total for x in m]
    for i in range(new - sum(out)):
        out[i % len(out)] += 1
    return out


def scale(f: int, pct: Decimal) -> int:
    return int((Decimal(f) * (Decimal(100) + pct) / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
# ------------------------------------------------------------------ access
def is_ic(u: dict) -> bool:
    return is_admin(u) or has_cap(u, "internal_controller")
ACCOUNTS_DEPTS = {"FINANCE", "ACCOUNTS", "FINANCE & ACCOUNTS", "FINANCE AND ACCOUNTS", "ACCOUNTING"}


def is_accountant(u: dict) -> bool:
    """Accounts staff: post journal entries and read the books. The IC, the Admin, the Finance Director, finance roles and the Finance / Accounts department."""
    return is_ic(u) or has_cap(u, "finance_director") or role_of(u) in ("finance", "accountant", "accounts") or norm_dept(u.get("department") or "") in ACCOUNTS_DEPTS


def _full_viewer(u: dict) -> bool:
    return is_ic(u) or role_of(u) in ("chairman", "md") or has_cap(u, "finance_director") or has_cap(u, "senior_internal_auditor")
async def _actor(request: Request) -> dict:
    u = await load_actor(request)
    await _ensure()
    return u
async def _reader(request: Request):
    """(user, departments the user may read, or None for all)."""
    u = await _actor(request)
    if _full_viewer(u):
        return u, None
    heads = await departments_headed(u)
    if not heads:
        _bad("You cannot see the budget.", 403)
    return u, set(heads)
async def _ic_only(request: Request) -> dict:
    u = await _actor(request)
    if not is_ic(u):
        _bad("Only the Internal Controller can do this.", 403)
    return u
def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}
# ------------------------------------------------------------------ years
def _day(s, label):
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        _bad(f"Enter {label} as YYYY-MM-DD.")
def months_between(start: date, end: date) -> List[str]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f"{y}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out
async def _departments() -> List[str]:
    rows = await db.masters.find({"master_type": "department"}, {"_id": 0, "value": 1, "is_active": 1}).to_list(500)
    return sorted({norm_dept(r["value"]) for r in rows if r.get("value") and r.get("is_active") is not False})
async def _fy(fy_id: str) -> dict:
    fy = await db.ic_fin_years.find_one({"fy_id": fy_id}, {"_id": 0})
    if not fy:
        _bad("Financial year not found.", 404)
    return fy
def _working(fy: dict) -> Optional[dict]:
    v = fy["versions"][-1] if fy["versions"] else None
    return v if v and v["status"] in ("draft", "returned", "submitted") else None
def _approved(fy: dict) -> Optional[dict]:
    n = fy.get("approved_version")
    return next((v for v in fy["versions"] if v["no"] == n), None) if n is not None else None
def _status(fy: dict) -> str:
    w, a = _working(fy), _approved(fy)
    if w and not a:
        return w["status"]
    return "approved" if a else "draft"
async def _save(fy: dict, rev: int):
    r = await db.ic_fin_years.update_one({"fy_id": fy["fy_id"], "rev": rev}, {"$set": {**{k: v for k, v in fy.items() if k != "rev"}, "rev": rev + 1}})
    if r.modified_count != 1:
        _bad("Somebody else changed this year at the same time. Reload and try again.", 409)
    fy["rev"] = rev + 1
async def current_fy(today: Optional[date] = None) -> Optional[dict]:
    t = (today or today_uae()).isoformat()
    return await db.ic_fin_years.find_one({"start": {"$lte": t}, "end": {"$gte": t}}, {"_id": 0})
def _version_view(v: Optional[dict], months: List[str], depts: Optional[set]) -> Optional[dict]:
    if not v:
        return None
    rows = {d: m for d, m in v["budgets"].items() if depts is None or d in depts}
    return {"no": v["no"], "kind": v["kind"], "reason": v.get("reason", ""), "status": v["status"], "note": v.get("note", ""), "created_by_name": v.get("created_by_name"),
            "submitted_at": v.get("submitted_at"), "decided_at": v.get("decided_at"), "decided_by_name": v.get("decided_by_name"),
            "rows": [{"department": d, "yearly": aed(sum(m)), "months": [aed(x) for x in m]} for d, m in sorted(rows.items())],
            "total": aed(sum(sum(m) for m in rows.values()))}
def _fy_view(fy: dict, u: dict, depts: Optional[set]) -> dict:
    a, w = _approved(fy), _working(fy)
    show_working = depts is None
    return {"fy_id": fy["fy_id"], "name": fy["name"], "start": fy["start"], "end": fy["end"], "months": fy["months"], "status": _status(fy), "approved_version": fy.get("approved_version"),
            "approved": _version_view(a, fy["months"], depts), "working": _version_view(w, fy["months"], depts) if show_working else None,
            "versions": [{"no": v["no"], "kind": v["kind"], "status": v["status"], "reason": v.get("reason", "")} for v in fy["versions"]] if show_working else [],
            "history": fy["history"] if show_working else [], "can_edit": is_ic(u) and bool(w) and w["status"] in ("draft", "returned"),
            "can_submit": is_ic(u) and bool(w) and w["status"] in ("draft", "returned"), "can_decide": is_chairman(u) and bool(w) and w["status"] == "submitted" and w.get("submitted_by") != u["employee_id"],
            "can_revise": is_ic(u) and not w and bool(a)}
class FyIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
@router.get("/access/me")
async def access_me(request: Request):
    u = await _actor(request)
    heads = await departments_headed(u)
    return {"is_ic": is_ic(u), "is_chairman": is_chairman(u), "is_viewer": _full_viewer(u), "departments_headed": heads, "can_see_budget": _full_viewer(u) or bool(heads)}
@router.get("/fy")
async def list_years(request: Request):
    u, depts = await _reader(request)
    rows = await db.ic_fin_years.find({}, {"_id": 0}).sort("start", -1).to_list(100)
    cur = await current_fy()
    return [{"fy_id": r["fy_id"], "name": r["name"], "start": r["start"], "end": r["end"], "status": _status(r), "approved_version": r.get("approved_version"),
             "is_current": bool(cur and cur["fy_id"] == r["fy_id"])} for r in rows]
@router.get("/fy/current")
async def current(request: Request):
    u, depts = await _reader(request)
    fy = await current_fy()
    if not fy:
        return {"fy": None, "state": "no_year"}
    return {"fy": _fy_view(fy, u, depts), "state": "approved" if fy.get("approved_version") is not None else "not_approved"}
@router.post("/fy")
async def create_year(body: FyIn, request: Request):
    u = await _ic_only(request)
    today = today_uae()
    start = _day(body.start or f"{today.year + (1 if today.month >= 7 else 0)}-01-01", "the start date")
    end = _day(body.end or f"{start.year}-12-31", "the end date")
    name = clean_text(body.name, 60) or f"FY {start.year}"
    if end <= start:
        _bad("The end date must be after the start date.")
    months = months_between(start, end)
    if len(months) > MAX_MONTHS or (end - start).days > 549:
        _bad("A financial year can be 18 months at most.")
    for o in await db.ic_fin_years.find({}, {"_id": 0, "name": 1, "start": 1, "end": 1}).to_list(200):
        if o["start"] <= end.isoformat() and start.isoformat() <= o["end"]:
            _bad(f"These dates overlap {o['name']} ({o['start']} to {o['end']}).", 409)
        if o["name"].lower() == name.lower():
            _bad("A year with this name already exists.", 409)
    depts = await _departments()
    fy = {"fy_id": f"FY-{start.isoformat()}", "name": name, "start": start.isoformat(), "end": end.isoformat(), "months": months, "approved_version": None, "rev": 0,
          "versions": [{"no": 0, "kind": "original", "reason": "", "status": "draft", "budgets": {d: [0] * len(months) for d in depts}, "created_by": u["employee_id"], "created_by_name": u.get("name"), "created_at": now_iso()}],
          "history": [_hist(u, "year created", f"{name} {start} to {end}")], "created_at": now_iso()}
    await db.ic_fin_years.insert_one(dict(fy))
    return _fy_view(fy, u, None)
@router.get("/fy/{fy_id}")
async def get_year(fy_id: str, request: Request):
    u, depts = await _reader(request)
    return _fy_view(await _fy(fy_id), u, depts)
# ------------------------------------------------------------------ editing
async def _editable(fy_id: str, request: Request):
    u = await _ic_only(request)
    fy = await _fy(fy_id)
    w = _working(fy)
    if not w or w["status"] not in ("draft", "returned"):
        _bad("This year cannot be edited now. Start a revision if it is approved.", 409)
    return u, fy, w
class BudgetIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    department: str
    yearly: Optional[str] = None
    months: Optional[List[str]] = None
@router.put("/fy/{fy_id}/budget")
async def set_budget(fy_id: str, body: BudgetIn, request: Request):
    u, fy, w = await _editable(fy_id, request)
    d = norm_dept(body.department)
    if d not in await _departments():
        _bad("Choose a department from the list.")
    n = len(fy["months"])
    if body.months is not None:
        if len(body.months) != n:
            _bad(f"This year has {n} months. Enter exactly {n} amounts.")
        vals = [to_fils(x, f"Month {i + 1}") for i, x in enumerate(body.months)]
    elif body.yearly is not None:
        vals = spread(to_fils(body.yearly, "Yearly amount"), n)
    else:
        _bad("Enter the yearly amount or the months.")
    w["budgets"][d] = vals
    fy["history"].append(_hist(u, "budget edited", f"{d}: {aed(sum(vals))}"))
    await _save(fy, fy["rev"])
    return _fy_view(fy, u, None)
class CopyIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    from_fy: str
    percent: str = "0"
@router.post("/fy/{fy_id}/copy")
async def copy_from(fy_id: str, body: CopyIn, request: Request):
    u, fy, w = await _editable(fy_id, request)
    src = await _fy(body.from_fy)
    a = _approved(src)
    if not a:
        _bad("That year has no approved budget to copy.", 409)
    try:
        pct = Decimal(str(body.percent).strip() or "0")
    except InvalidOperation:
        _bad("Enter the percent as a number, for example 10 or -5.")
    if not pct.is_finite() or pct < -100 or pct > 1000:
        _bad("The percent must be between -100 and 1000.")
    n = len(fy["months"])
    for d, m in a["budgets"].items():
        w["budgets"][d] = scale_months(m, pct) if len(m) == n else spread(scale(sum(m), pct), n)
    fy["history"].append(_hist(u, "copied", f"{src['name']} {pct:+}%"))
    await _save(fy, fy["rev"])
    return _fy_view(fy, u, None)
@router.get("/fy/{fy_id}/template")
async def template(fy_id: str, request: Request, format: str = "csv"):
    """The budget sheet to fill in: one row per department, one column per month. format=xlsx gives an Excel file."""
    u = await _ic_only(request)
    fy = await _fy(fy_id)
    w = _working(fy) or _approved(fy)
    rows = [[d] + [aed(x) for x in (w["budgets"].get(d) if w else None) or [0] * len(fy["months"])] for d in await _departments()]
    base = f"budget_template_{fy['name'].replace(' ', '_')}"
    if format == "xlsx":
        from helpers.sheet_import import xlsx_base64
        return {"filename": base + ".xlsx", "content_base64": xlsx_base64([{"title": "Budget", "headers": ["Department"] + fy["months"],
                                                                          "rows": [[r[0]] + [float(x) for x in r[1:]] for r in rows], "widths": [22] + [12] * len(fy["months"])}])}
    out = io.StringIO()
    wr = csv.writer(out)
    wr.writerow(["Department"] + fy["months"])
    wr.writerows(rows)
    return {"filename": base + ".csv", "csv": out.getvalue()}
class UploadIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    csv: Optional[str] = None              # CSV text, or
    content_base64: Optional[str] = None   # an Excel (.xlsx) or CSV file
    filename: Optional[str] = None
@router.post("/fy/{fy_id}/upload")
async def upload(fy_id: str, body: UploadIn, request: Request):
    """Checked first. Any problem: nothing is saved and every problem is listed with its row number (the header is row 1)."""
    u, fy, w = await _editable(fy_id, request)
    from helpers.sheet_import import SheetError, read_rows
    if body.csv is None and not body.content_base64:
        _bad("Choose the filled budget file (Excel or CSV).")
    if body.csv is not None and len(body.csv) > 1_000_000:
        _bad("The file is too large.")
    n = len(fy["months"])
    known = set(await _departments())
    try:
        rows = read_rows(body.filename or "", body.content_base64, body.csv)
    except SheetError as e:
        _bad(str(e))
    if not rows or not rows[0] or rows[0][0].strip().lower() != "department":
        _bad("The first column of the first row must be 'Department'.")
    errors, seen, good = [], set(), {}
    for i, r in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in r):
            continue
        d = norm_dept(r[0])
        if not d:
            errors.append({"row": i, "error": "Department is empty."})
            continue
        if d not in known:
            errors.append({"row": i, "error": f"Unknown department {r[0].strip()}."})
            continue
        if d in seen:
            errors.append({"row": i, "error": f"{d} appears more than once."})
            continue
        seen.add(d)
        cells = [c for c in r[1:]]
        while cells and not cells[-1].strip() and len(cells) > n:
            cells.pop()
        if len(cells) != n:
            errors.append({"row": i, "error": f"{d}: expected {n} months, found {len(cells)}."})
            continue
        vals, bad = [], False
        for j, c in enumerate(cells):
            try:
                vals.append(to_fils(c or "0", f"month {j + 1}"))
            except HTTPException as e:
                errors.append({"row": i, "error": f"{d}: {e.detail}"})
                bad = True
                break
        if not bad:
            good[d] = vals
    if not good and not errors:
        _bad("The file has no department rows.")
    if errors:
        raise HTTPException(status_code=422, detail={"message": f"{len(errors)} problem(s) found. Nothing was saved.", "errors": errors[:200]})
    w["budgets"].update(good)
    fy["history"].append(_hist(u, "uploaded", f"{len(good)} departments"))
    await _save(fy, fy["rev"])
    return {"saved": len(good), "fy": _fy_view(fy, u, None)}
# ------------------------------------------------------------------ submit, decide, revise
@router.post("/fy/{fy_id}/submit")
async def submit(fy_id: str, request: Request):
    u, fy, w = await _editable(fy_id, request)
    if not any(sum(m) > 0 for m in w["budgets"].values()):
        _bad("Enter a budget for at least one department first.")
    w["status"], w["submitted_at"], w["submitted_by"] = "submitted", now_iso(), u["employee_id"]
    fy["history"].append(_hist(u, "submitted", f"{'Revision ' + str(w['no']) if w['no'] else 'Original budget'}"))
    await _save(fy, fy["rev"])
    ids = [x["employee_id"] for x in await users_with(role="chairman") if x["employee_id"] != u["employee_id"]]
    if ids:
        await notify(ids, "Budget waiting for your approval", f"{fy['name']} budget is submitted by {u.get('name')}.", ref_type="ic_budget", ref_id=fy["fy_id"], path="/ic/budget")
    return _fy_view(fy, u, None)
class DecideIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    approve: bool
    note: Optional[str] = None
@router.post("/fy/{fy_id}/decide")
async def decide(fy_id: str, body: DecideIn, request: Request):
    u = await _actor(request)
    if not is_chairman(u):
        _bad("Only the Chairman approves the budget.", 403)
    fy = await _fy(fy_id)
    w = _working(fy)
    if not w or w["status"] != "submitted":
        _bad("There is no budget waiting for approval.", 409)
    if w.get("submitted_by") == u["employee_id"]:
        _bad("You cannot approve what you submitted yourself.", 403)
    note = clean_text(body.note, 1000)
    if not body.approve and not note:
        _bad("Write why the budget is returned.")
    w["decided_by"], w["decided_by_name"], w["decided_at"], w["note"] = u["employee_id"], u.get("name"), now_iso(), note
    if body.approve:
        for v in fy["versions"]:
            if v["status"] == "approved":
                v["status"] = "superseded"
        w["status"] = "approved"
        fy["approved_version"] = w["no"]
    else:
        w["status"] = "returned"
    fy["history"].append(_hist(u, "approved" if body.approve else "returned", note))
    await _save(fy, fy["rev"])
    await notify([w["submitted_by"]], "Budget " + ("approved" if body.approve else "returned"), f"{fy['name']}: {note or 'approved by the Chairman'}", ref_type="ic_budget", ref_id=fy["fy_id"], path="/ic/budget")
    return _fy_view(fy, u, None)
class ReviseIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reason: str
@router.post("/fy/{fy_id}/revision")
async def revise(fy_id: str, body: ReviseIn, request: Request):
    u = await _ic_only(request)
    fy = await _fy(fy_id)
    a = _approved(fy)
    if not a:
        _bad("Only an approved year can be revised.", 409)
    if _working(fy):
        _bad("There is already a revision in progress.", 409)
    reason = clean_text(body.reason, 1000)
    if len(reason) < 3:
        _bad("Write why the budget is revised.")
    fy["versions"].append({"no": max(v["no"] for v in fy["versions"]) + 1, "kind": "revision", "reason": reason, "status": "draft", "budgets": {d: list(m) for d, m in a["budgets"].items()},
                           "created_by": u["employee_id"], "created_by_name": u.get("name"), "created_at": now_iso()})
    fy["history"].append(_hist(u, "revision started", reason))
    await _save(fy, fy["rev"])
    return _fy_view(fy, u, None)
# ------------------------------------------------------------------ reports
# Where a purchase / bill stands against its department's budget (owner, Dec 2026: "each purchase spends the department budget"):
#   in approval  submitted, not yet approved                          -> shown, not yet counted as used
#   committed    approved, PO raised, goods received                   -> PO amount once a PO exists, else the estimate
#   actual       invoice submitted, bill cleared, invoice created, closed -> the supplier invoice amount when it was entered
# The department is the request's "for department", else the requester's own department.
IN_APPROVAL = ("pending_line_manager", "pending_store_head", "pending_cluster_head", "pending_tech_validation", "pending_category_head",
               "pending_budget", "pending_operations", "pending_finance", "pending_md", "pending_chairman")
COMMITTED = ("approved", "po_created", "goods_received")
SPENT = ("invoice_submitted", "bill_cleared", "invoice_created", "closed")
BUCKET_LABEL = {"in_approval": "In approval", "committed": "Committed", "actual": "Actual"}


def budget_dept(pr: dict) -> str:
    return norm_dept(pr.get("for_department") or pr.get("department") or "") or "UNASSIGNED"


def _f(v) -> int:
    try:
        return int((Decimal(str(v or 0)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        return 0


def _bucket(status: str) -> Optional[str]:
    return "actual" if status in SPENT else "committed" if status in COMMITTED else "in_approval" if status in IN_APPROVAL else None


def pr_amount(pr: dict, po_total_aed: Optional[float] = None) -> int:
    """fils in AED: the supplier invoice once it is in, else the PO, else the request's estimate (bills: the bill amount)."""
    from helpers import proc_fx as fx
    cur, rate = pr.get("currency") or "AED", pr.get("fx_per_aed")
    inv = (pr.get("supplier_invoice") or {}).get("amount")
    if pr.get("status") in SPENT and inv:
        return _f(fx.to_aed(inv, cur, rate))
    if po_total_aed:
        return _f(po_total_aed)
    ext = (pr.get("external_po") or {}).get("total")
    if ext:
        return _f(fx.to_aed(ext, cur, rate))
    return _f(pr.get("est_total"))


_SPEND_FIELDS = {"_id": 0, "pr_id": 1, "number": 1, "for_department": 1, "department": 1, "est_total": 1, "status": 1, "approved_at": 1, "submitted_at": 1,
                 "request_type": 1, "po_id": 1, "po_number": 1, "supplier_invoice": 1, "external_po": 1, "currency": 1, "fx_per_aed": 1, "requested_by": 1,
                 "category_name": 1, "branch": 1, "over_budget_reason": 1, "lines.description": 1}


async def _spending(fy: dict) -> list:
    """Every purchase / bill of the year with its bucket, department and AED amount (fils)."""
    end = (date.fromisoformat(fy["end"]) + timedelta(days=1)).isoformat()
    q = {"request_type": {"$in": ["purchase", "bill"]}, "$or": [
        {"status": {"$in": list(COMMITTED + SPENT)}, "approved_at": {"$gte": fy["start"], "$lt": end}},
        {"status": {"$in": list(IN_APPROVAL)}, "submitted_at": {"$gte": fy["start"], "$lt": end}}]}
    rows = await db.proc_requisitions.find(q, _SPEND_FIELDS).to_list(100000)
    po_ids = [r["po_id"] for r in rows if r.get("po_id")]
    pos = {p["po_id"]: p.get("total_aed") for p in await db.proc_purchase_orders.find({"po_id": {"$in": po_ids}}, {"_id": 0, "po_id": 1, "total_aed": 1}).to_list(100000)} if po_ids else {}
    out = []
    for r in rows:
        bk = _bucket(r.get("status"))
        if not bk:
            continue
        out.append({**r, "bucket": bk, "dept": budget_dept(r), "amount": pr_amount(r, pos.get(r.get("po_id"))),
                    "month": str(r.get("approved_at") or r.get("submitted_at") or "")[:7]})
    return out


def _pct(spent_committed: int, budget: int) -> Optional[float]:
    return round(spent_committed * 100 / budget, 1) if budget else None


async def build_report(fy: dict, depts: Optional[set]) -> dict:
    a = _approved(fy)
    state = "approved" if a else ("not_approved" if fy["start"] <= today_uae().isoformat() else "future")
    budgets = {d: m for d, m in (a["budgets"].items() if a else [])}
    sums: dict = {}
    by_month: dict = {}
    for r in await _spending(fy):
        d = r["dept"]
        t = sums.setdefault(d, {"in_approval": 0, "committed": 0, "actual": 0})
        t[r["bucket"]] += r["amount"]
        if r["bucket"] != "in_approval":
            by_month.setdefault(d, {})
            by_month[d][r["month"]] = by_month[d].get(r["month"], 0) + r["amount"]
    names = sorted({d for d, m in budgets.items() if sum(m)} | {d for d, t in sums.items() if t["committed"] or t["actual"] or t["in_approval"]})
    rows = []
    for d in names:
        if depts is not None and d not in depts:
            continue
        t = sums.get(d, {"in_approval": 0, "committed": 0, "actual": 0})
        b, s, c, w = sum(budgets.get(d, [0])), t["actual"], t["committed"], t["in_approval"]
        used = s + c
        rows.append({"department": d, "budget": aed(b), "spent": aed(s), "actual": aed(s), "committed": aed(c), "in_approval": aed(w),
                     "remaining": aed(max(b - used, 0)), "over_by": aed(max(used - b, 0)), "pct_used": _pct(used, b),
                     "flag": "no_budget" if used and not b else ("over" if b and used > b else ("warn" if b and used * 100 >= b * 80 else "ok"))})
    months = []
    for i, mk in enumerate(fy["months"]):
        mb = sum((budgets.get(d, [0] * len(fy["months"]))[i] if d in budgets else 0) for d in names if depts is None or d in depts)
        ms = sum(by_month.get(d, {}).get(mk, 0) for d in names if depts is None or d in depts)
        months.append({"month": mk, "budget": aed(mb), "spent": aed(ms)})
    tb = sum(sum(budgets.get(r["department"], [0])) for r in rows)
    return {"fy": {"fy_id": fy["fy_id"], "name": fy["name"], "start": fy["start"], "end": fy["end"]}, "state": state, "note": "Budget not approved" if state == "not_approved" else "",
            "rows": rows, "months": months, "total_budget": aed(tb), "unbudgeted": [r["department"] for r in rows if r["flag"] == "no_budget"]}


@router.get("/reports/budget/purchases")
async def budget_purchases(request: Request, department: str, fy: Optional[str] = None):
    """The purchases behind one department's numbers (in approval / committed / actual)."""
    u, depts = await _reader(request)
    d = norm_dept(department) or "UNASSIGNED"
    if depts is not None and d not in depts:
        _bad("You can see only your own department's budget.", 403)
    y = await _fy(fy) if fy else await current_fy()
    if not y:
        return {"department": d, "items": []}
    items = [r for r in await _spending(y) if r["dept"] == d]
    items.sort(key=lambda r: (["in_approval", "committed", "actual"].index(r["bucket"]), str(r.get("approved_at") or r.get("submitted_at") or "")), reverse=False)
    return {"department": d, "fy": y["name"], "items": [{
        "pr_id": r["pr_id"], "number": r.get("number"), "bucket": r["bucket"], "bucket_label": BUCKET_LABEL[r["bucket"]], "status": r.get("status"), "amount": aed(r["amount"]),
        "estimate": aed(_f(r.get("est_total"))), "po_number": r.get("po_number"), "invoice_no": (r.get("supplier_invoice") or {}).get("no"),
        "date": str(r.get("approved_at") or r.get("submitted_at") or "")[:10], "requested_by": (r.get("requested_by") or {}).get("name"),
        "category": r.get("category_name"), "what": ", ".join(str(ln.get("description") or "") for ln in (r.get("lines") or [])[:3])[:120],
        "over_budget_reason": r.get("over_budget_reason")} for r in items]}


@router.get("/reports/budget")
async def report(request: Request, fy: Optional[str] = None):
    u, depts = await _reader(request)
    y = await _fy(fy) if fy else await current_fy()
    if not y:
        return {"fy": None, "state": "no_year", "rows": [], "months": [], "note": "No financial year is set for today."}
    return await build_report(y, depts)
@router.get("/reports/budget/export")
async def export(request: Request, fy: Optional[str] = None, kind: str = "xlsx"):
    u, depts = await _reader(request)
    y = await _fy(fy) if fy else await current_fy()
    if not y:
        _bad("No financial year to export.", 404)
    rep = await build_report(y, depts)
    head = ["Department", "Budget", "Spent", "Committed", "Remaining", "% used", "Flag"]
    lines = [[r["department"], r["budget"], r["spent"], r["committed"], r["remaining"], "" if r["pct_used"] is None else r["pct_used"], r["flag"]] for r in rep["rows"]]
    if kind == "pdf":
        from helpers.pdf_table import generate_table_pdf
        data = generate_table_pdf(f"Budget report {y['name']}", head, [[str(c) for c in l] for l in lines], period_label=f"{y['start']} to {y['end']}", note=rep["note"] or None)
        return {"filename": f"budget_{y['name'].replace(' ', '_')}.pdf", "content_base64": base64.b64encode(data).decode()}
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(head)
    for l in lines:
        ws.append([l[0]] + [float(x) if re.fullmatch(r"\d+\.\d\d", str(x)) else x for x in l[1:]])
    ws2 = wb.create_sheet("Months")
    ws2.append(["Month", "Budget", "Spent"])
    for m in rep["months"]:
        ws2.append([m["month"], float(m["budget"]), float(m["spent"])])
    buf = io.BytesIO()
    wb.save(buf)
    return {"filename": f"budget_{y['name'].replace(' ', '_')}.xlsx", "content_base64": base64.b64encode(buf.getvalue()).decode()}
# ------------------------------------------------------------------ reminders (called every minute by the scheduler; once per day per kind)
async def _once(key: str) -> bool:
    try:
        await db.ic_reminder_log.insert_one({"key": key, "at": now_iso()})
        return True
    except Exception:                                   # noqa: BLE001  (duplicate key = already sent today)
        return False
async def tick(now: Optional[datetime] = None) -> list:
    await _ensure()
    today = ((now or datetime.now(timezone.utc)) + timedelta(hours=4)).date()
    sent = []
    cur = await current_fy(today)
    if cur:
        left = (date.fromisoformat(cur["end"]) - today).days
        if 0 <= left <= 30:
            later = [y for y in await db.ic_fin_years.find({"start": {"$gt": cur["end"]}}, {"_id": 0}).sort("start", 1).to_list(5)]
            if not (later and later[0].get("approved_version") is not None) and await _once(f"ic-next-year:{cur['fy_id']}:{today}"):
                ids = [x["employee_id"] for x in await users_with(cap="internal_controller")]
                if ids:
                    await notify(ids, "Next year's budget is missing", f"{cur['name']} ends in {left} days and next year has no approved budget.", ref_type="ic_budget", ref_id=cur["fy_id"], path="/ic/budget")
                sent.append("ic")
        if 0 <= left <= 16:
            waiting = [y for y in await db.ic_fin_years.find({}, {"_id": 0}).to_list(100) if (_working(y) or {}).get("status") == "submitted"]
            if waiting and await _once(f"ic-chairman:{today}"):
                ids = [x["employee_id"] for x in await users_with(role="chairman")]
                if ids:
                    await notify(ids, "Budget waiting for approval", f"{waiting[0]['name']} budget is waiting for you.", ref_type="ic_budget", ref_id=waiting[0]["fy_id"], path="/ic/budget")
                sent.append("chairman")
    try:
        sent += await budget_alerts(today)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ic] department budget alerts failed: %s", e)
    return sent


async def dept_position(dept: str, exclude_pr_id: Optional[str] = None, today: Optional[date] = None) -> dict:
    """Budget picture of one department for the current year (purchase review, request form, submit check): fils as integers."""
    fy = await current_fy(today)
    if not fy:
        return {"state": "no_year", "fy": None, "budget": 0, "spent": 0, "committed": 0, "in_approval": 0}
    a = _approved(fy)
    d = norm_dept(dept) or "UNASSIGNED"
    t = {"in_approval": 0, "committed": 0, "actual": 0}
    for r in await _spending(fy):
        if r["dept"] == d and r.get("pr_id") != exclude_pr_id:
            t[r["bucket"]] += r["amount"]
    return {"state": "approved" if a else "not_approved", "fy": {"fy_id": fy["fy_id"], "name": fy["name"]}, "department": d,
            "budget": sum((a or {}).get("budgets", {}).get(d, [0])), "spent": t["actual"], "committed": t["committed"], "in_approval": t["in_approval"]}


async def budget_check(pr: dict) -> dict:
    """Would this purchase / bill take its department over the APPROVED yearly budget? Used at submit (Chairman step) and by the form.
    Counted as used: committed + actual of the other requests. Requests still in approval are shown, not counted."""
    d = budget_dept(pr)
    pos = await dept_position(d, exclude_pr_id=pr.get("pr_id"))
    amt = _f(pr.get("est_total"))
    base = {"department": d, "state": pos["state"], "fy": (pos.get("fy") or {}).get("name"), "this_request": aed(amt), "checked_at": now_iso()}
    if pos["state"] != "approved":
        return {**base, "enforced": False, "over": False,
                "headline": "No financial year is set for today, so the department budget is not checked." if pos["state"] == "no_year" else f"The {base['fy']} budget is not approved yet, so the department budget is not checked."}
    b, used = pos["budget"], pos["spent"] + pos["committed"]
    after = used + amt
    over = after > b
    head = (f"Over the {d} budget: AED {aed(after)} of AED {aed(b)} after this request (+AED {aed(after - b)})" if over and b else
            f"{d} has no budget in {base['fy']}" if over else
            f"Within the {d} budget: AED {aed(after)} of AED {aed(b)} after this request ({round(after * 100 / b, 1)}% used)")
    return {**base, "enforced": True, "budget": aed(b), "actual": aed(pos["spent"]), "committed": aed(pos["committed"]), "in_approval": aed(pos["in_approval"]),
            "left": aed(max(b - used, 0)), "left_after": aed(max(b - after, 0)), "over": over, "over_by": aed(max(after - b, 0)),
            "pct_after": round(after * 100 / b, 1) if b else None, "warn": (not over) and b > 0 and after * 100 >= b * 80, "headline": head}


async def budget_alerts(today: Optional[date] = None) -> list:
    """80% and 100% of a department's approved budget used: the Department Head and the Internal Controller(s) are told once per level."""
    fy = await current_fy(today)
    if not fy or not _approved(fy):
        return []
    from helpers.org import get_department_head
    sent = []
    rep = await build_report(fy, None)
    ics = [x["employee_id"] for x in await users_with(cap="internal_controller")]
    for r in rep["rows"]:
        pct = r["pct_used"]
        if pct is None or pct < 80:
            continue
        level = 100 if pct >= 100 else 80
        if not await _once(f"ic-dept-budget:{fy['fy_id']}:{r['department']}:{level}"):
            continue
        head = await get_department_head(r["department"])
        ids = list(dict.fromkeys(([str(head)] if head else []) + ics))
        if ids:
            title = f"{r['department']} budget {'used up' if level == 100 else '80% used'}"
            await notify(ids, title, f"{r['department']}: AED {r['committed']} committed + AED {r['actual']} actual of AED {r['budget']} ({pct}% of {fy['name']}).",
                         ref_type="ic_budget", ref_id=fy["fy_id"], path="/ic/budget")
        sent.append(f"{r['department']}:{level}")
    return sent


@router.get("/my-budget")
async def my_budget(request: Request):
    """Home card of a Department Head: the budget of each department they head (this year), what is spent, committed, in approval and available."""
    u = await _actor(request)
    heads = await departments_headed(u)
    out = {"is_head": bool(heads), "is_accountant": is_accountant(u), "departments": [], "fy": None, "state": None}
    if not heads:
        return out
    fy = await current_fy()
    if not fy:
        return {**out, "state": "no_year", "note": "No financial year is set for today."}
    rep = await build_report(fy, set(heads))
    rows = {r["department"]: r for r in rep["rows"]}
    zero = {"budget": "0.00", "spent": "0.00", "actual": "0.00", "committed": "0.00", "in_approval": "0.00", "remaining": "0.00", "over_by": "0.00", "pct_used": None, "flag": "no_budget"}
    out.update({"fy": {"fy_id": fy["fy_id"], "name": fy["name"]}, "state": rep["state"], "note": rep["note"],
                "departments": [{"department": d, **{k: v for k, v in rows.get(d, zero).items() if k != "department"}} for d in heads]})
    return out


@router.get("/budgets/overview")
async def budgets_overview(request: Request):
    """Both budgets side by side: the Internal Controller's yearly DEPARTMENT budget (approved by the Chairman) and Finance's monthly
    CATEGORY budget (Procurement settings, this month). A Department Head sees only their departments; categories are for full viewers."""
    u, depts = await _reader(request)
    fy = await current_fy()
    dept = await build_report(fy, depts) if fy else {"rows": [], "state": "no_year", "note": "No financial year is set for today."}
    cats = []
    month = today_uae().isoformat()[:7]
    if depts is None:
        try:
            from routes.procurement import get_settings
            from routes import procurement_budget as pb
            from routes import procurement_catalog as catalog
            settings = await get_settings()
            b, spent = await pb.budgets_for(settings, month), await pb.spent_matrix(month)
            names = {c["category_id"]: c["name"] for c in await catalog.list_categories(include_inactive=True)}
            for cid, x in sorted(b.items()):
                if not x.get("amount"):
                    continue
                s = float((spent.get(cid) or {}).get("company") or 0)
                cats.append({"category": names.get(cid, cid), "budget": f"{x['amount']:.2f}", "spent": f"{s:.2f}", "left": f"{max(x['amount'] - s, 0):.2f}",
                             "pct_used": round(s * 100 / x["amount"], 1) if x["amount"] else None})
        except Exception as e:  # noqa: BLE001
            logger.warning("[ic] category budgets unavailable: %s", e)
    return {"fy": (dept.get("fy") or {}).get("name") if fy else None, "state": dept.get("state"), "month": month, "departments": dept.get("rows", []), "categories": cats,
            "how": {"department": "Yearly, per department. Set by the Internal Controller, approved by the Chairman. A purchase over it needs a reason and the Chairman.",
                    "category": "Monthly, per category (IT, Marketing...). Set by Finance in Procurement settings. A request over it goes to the Budget Controller."}}
