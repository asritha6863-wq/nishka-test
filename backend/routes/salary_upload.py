"""pt.592 — Upload salaries (Excel / CSV) into Employee Management.
Reads the owner's sheet ("Employee Id · Basic · HRA · Transportation Allowance · Other Allowance · Special Allowance · Gross Pay")
or the portal's own Salary Sheet export. Preview first (what changes, who is not found, gross checks); Apply writes the
salary fields + gross_salary and keeps a before / after copy per employee in salary_history.
Allowed: SuperAdmin, HR / COO / Chairman / MD, or the Finance HOD (same people as the Salary Sheet export)."""
import csv
import io
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from database import db
from helpers.audit import log_audit
from helpers.session_auth import current_actor, invalidate_user_cache

router = APIRouter(prefix="/api", tags=["salary-upload"])

FIELDS = ("basic_salary", "housing_allowance", "transport_allowance", "food_allowance", "phone_allowance", "other_allowances", "special_allowance")
LABELS = {"basic_salary": "Basic", "housing_allowance": "Housing (HRA)", "transport_allowance": "Transport", "food_allowance": "Food",
          "phone_allowance": "Phone", "other_allowances": "Other", "special_allowance": "Special"}
HEADERS = {   # normalised header → field
    "basic": "basic_salary", "basicsalary": "basic_salary", "basicpay": "basic_salary",
    "hra": "housing_allowance", "housing": "housing_allowance", "housingallowance": "housing_allowance",
    "transport": "transport_allowance", "transportation": "transport_allowance", "transportallowance": "transport_allowance", "transportationallowance": "transport_allowance",
    "food": "food_allowance", "foodallowance": "food_allowance",
    "phone": "phone_allowance", "phoneallowance": "phone_allowance", "mobileallowance": "phone_allowance",
    "other": "other_allowances", "otherallowance": "other_allowances", "otherallowances": "other_allowances",
    "special": "special_allowance", "specialallowance": "special_allowance",
    "grosspay": "gross", "gross": "gross", "grosssalary": "gross", "grosstotal": "gross", "totalsalary": "gross", "total": "gross",
    "employeeid": "eid", "empid": "eid", "employeecode": "eid", "employeeno": "eid", "id": "eid",
    "employeename": "name", "name": "name",
}
MAX_ROWS = 3000


def _norm(h) -> str:
    return re.sub(r"[^a-z]", "", str(h or "").lower())


def _num(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        n = round(float(str(v).replace(",", "").replace("AED", "").strip()), 2)
    except ValueError:
        raise ValueError(f"'{v}' is not a number")
    if n < 0:
        raise ValueError(f"'{v}' is negative")
    return n


def _eid(v) -> str:
    s = str(v or "").strip()
    if re.fullmatch(r"\d+(\.0+)?", s):
        s = str(int(float(s))).zfill(3)
    return s


async def _allowed(request: Request) -> dict:
    from routes.users import _can_salary_sheet
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not await _can_salary_sheet(actor):
        raise HTTPException(status_code=403, detail="Only HR, the COO / MD / Chairman, the Finance HOD or the SuperAdmin can upload salaries")
    return actor


def _rows(name: str, raw: bytes) -> list:
    if name.lower().endswith(".csv"):
        return list(csv.reader(io.StringIO(raw.decode("utf-8-sig", errors="replace"))))
    import openpyxl
    try:
        ws = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True).active
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the file — upload the Excel (.xlsx) or a .csv")
    return [list(r) for r in ws.iter_rows(values_only=True)]


async def _plan(name: str, raw: bytes) -> dict:
    rows = _rows(name, raw)
    head_i = next((i for i, r in enumerate(rows[:15]) if any(HEADERS.get(_norm(c)) == "eid" for c in r)), None)
    if head_i is None:
        raise HTTPException(status_code=400, detail="No 'Employee Id' column found in the first 15 rows")
    cols = {}
    for j, c in enumerate(rows[head_i]):
        f = HEADERS.get(_norm(c))
        if f and f not in cols:
            cols[f] = j
    money = [f for f in FIELDS if f in cols]
    if not money:
        raise HTTPException(status_code=400, detail="No salary columns found (Basic, HRA, Transport, Food, Phone, Other, Special)")
    body = [r for r in rows[head_i + 1:] if r and cols["eid"] < len(r) and str(r[cols["eid"]] or "").strip()]
    if len(body) > MAX_ROWS:
        raise HTTPException(status_code=400, detail=f"At most {MAX_ROWS} rows in one upload")
    ids = [_eid(r[cols["eid"]]) for r in body]
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1, "gross_salary": 1, **{f: 1 for f in FIELDS}})}
    out, seen = [], set()
    for r, eid in zip(body, ids):
        cell = lambda f: r[cols[f]] if f in cols and cols[f] < len(r) else None  # noqa: E731
        row = {"employee_id": eid, "file_name": str(cell("name") or "").strip(), "issues": []}
        if eid in seen:
            row.update(status="skip", issues=["Listed twice in the file — only the first row is used"])
            out.append(row)
            continue
        seen.add(eid)
        u = users.get(eid)
        if not u:
            row.update(status="not_found", issues=["No employee with this ID"])
            out.append(row)
            continue
        row["name"] = u.get("name")
        if row["file_name"] and row["file_name"].upper().split()[:1] != (u.get("name") or "").upper().split()[:1]:
            row["issues"].append(f"Name on file '{row['file_name']}' differs")
        try:
            new = {f: _num(cell(f)) for f in money}
            gross_file = _num(cell("gross"))
        except ValueError as e:
            row.update(status="error", issues=row["issues"] + [str(e)])
            out.append(row)
            continue
        after = {f: (new[f] if new.get(f) is not None else u.get(f)) for f in FIELDS}
        gross = round(sum(float(after[f] or 0) for f in FIELDS), 2)
        old_gross = round(sum(float(u.get(f) or 0) for f in FIELDS if isinstance(u.get(f), (int, float))), 2)
        changes = {f: [u.get(f), new[f]] for f in money if new[f] is not None and float(u.get(f) or 0) != new[f]}   # blank / None and 0 are the same
        if not changes and abs(float(u.get("gross_salary") or 0) - gross) > 0.01:
            changes["gross_salary"] = [u.get("gross_salary"), gross]   # parts unchanged, only the stored gross was off
        if gross_file is not None and abs(gross_file - gross) > 0.01:
            row["issues"].append(f"Gross on file {gross_file:,.2f} ≠ the components {gross:,.2f} — the components are used")
        if u.get("is_active") is False:
            row["issues"].append("Employee is disabled / resigned")
        row.update(status="change" if changes else "same", changes=changes, gross_old=old_gross, gross_new=gross, gross_file=gross_file,
                   set={f: new[f] for f in money if new[f] is not None and f in changes})
        out.append(row)
    count = lambda st: sum(1 for x in out if x["status"] == st)  # noqa: E731
    return {"columns": [LABELS[f] for f in money] + (["Gross (check)"] if "gross" in cols else []), "rows": out,
            "summary": {"rows": len(out), "change": count("change"), "same": count("same"), "not_found": count("not_found"),
                        "error": count("error") + count("skip"), "warnings": sum(1 for x in out if x["status"] in ("change", "same") and x["issues"])}}


@router.post("/employees/salary-upload")
async def salary_upload(request: Request, file: UploadFile = File(...), apply: bool = False):
    actor = await _allowed(request)
    raw = await file.read()
    if len(raw) > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="The file is larger than 3 MB")
    plan = await _plan(file.filename or "", raw)
    if not apply:
        return {**plan, "applied": False}
    now = datetime.now(timezone.utc)
    by = {"employee_id": actor.get("employee_id"), "name": actor.get("name")}
    batch, hist = str(uuid.uuid4())[:8], []
    for r in plan["rows"]:
        if r["status"] != "change":
            continue
        u = await db.users.find_one({"employee_id": r["employee_id"]}, {"_id": 0, **{f: 1 for f in FIELDS}, "gross_salary": 1}) or {}
        sets = {**r["set"], "gross_salary": r["gross_new"], "salary_updated_at": now.isoformat(), "salary_updated_by": by}
        await db.users.update_one({"employee_id": r["employee_id"]}, {"$set": sets})
        invalidate_user_cache(r["employee_id"])
        hist.append({"employee_id": r["employee_id"], "at": now.isoformat(), "by": by, "source": "upload", "file": file.filename, "batch": batch,
                     "before": {**{f: u.get(f) for f in FIELDS}, "gross_salary": u.get("gross_salary")}, "after": {**r["set"], "gross_salary": r["gross_new"]}})
    if hist:
        await db.salary_history.insert_many(hist)
    await log_audit(employee_id=str(actor.get("employee_id") or ""), action="salary_upload",
                    details=f"Salaries uploaded from {file.filename}: {len(hist)} employee(s) updated (batch {batch})")
    return {**plan, "applied": True, "updated": len(hist), "batch": batch,
            "message": f"{len(hist)} employee salary record(s) updated" + (f" · {plan['summary']['not_found']} ID(s) not found" if plan["summary"]["not_found"] else "")}
