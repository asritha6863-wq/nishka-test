"""pt.526 — Employee salaries from one Excel sheet (portal Payroll → Employee Salary and the app's Employee Salaries screen).
HR downloads the sheet (every active employee, current amounts filled in), fills Basic / Housing / Transport / Other, uploads it,
checks the preview and saves. Permission Center 'Employee Salaries' (payroll_salary): view · update (upload) · export (download);
default HR, Super Admin and 007 only."""
import io
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse

from database import db
from helpers.permissions import verify_permission
from helpers.session_auth import current_actor
from routes.attendance_sheet import employees

router = APIRouter(prefix="/api/payroll/salary-sheet", tags=["Payroll salary sheet"])
UAE = timezone(timedelta(hours=4))
# Excel column → component name used by Payroll Settings (and the manual "Assign Salary" form)
PARTS = [("basic", "Basic", "Basic Salary"), ("housing", "Housing", "HRA"), ("transport", "Transport", "Transport Allowance"), ("other", "Other", "Other Allowances")]
ALIASES = {"basic": {"basic", "basic salary", "basic pay"}, "housing": {"housing", "hra", "housing allowance"},
           "transport": {"transport", "transport allowance"}, "other": {"other", "other allowance", "other allowances"}}
MAX_AMOUNT = 1_000_000


async def need(request: Request, action: str) -> dict:
    actor = current_actor(request) or {}
    eid = str(actor.get("employee_id") or "")
    if not eid or not await verify_permission(eid, "payroll_salary", action):
        raise HTTPException(status_code=403, detail="Only HR, Super Admin and 007 (or people given 'Employee Salaries' in the Permission Center) can do this")
    return actor


def split(components: List[dict]) -> Dict[str, float]:
    out = {k: 0.0 for k, _, _ in PARTS}
    for c in components or []:
        name = str(c.get("name") or "").strip().lower()
        key = next((k for k, names in ALIASES.items() if name in names), "other")
        out[key] += float(c.get("amount") or 0)
    return out


def _first_of_month() -> str:
    return datetime.now(UAE).date().replace(day=1).isoformat()


async def _salaries() -> Dict[str, dict]:
    return {s["employee_id"]: s async for s in db.employee_salaries.find({}, {"_id": 0})}


@router.get("")
async def list_salaries(request: Request, q: str = ""):
    actor = await need(request, "view")
    eid = str(actor.get("employee_id"))
    sal, rows = await _salaries(), []
    for e in await employees():
        s = sal.get(e["employee_id"])
        p = split((s or {}).get("components"))
        row = {"employee_id": e["employee_id"], "name": e["name"], "branch": e["branch"], "designation": e["designation"], **p,
               "gross": round(sum(p.values()), 2), "has_salary": bool(s), "effective_from": (s or {}).get("effective_from"), "updated_at": (s or {}).get("updated_at")}
        if not q or q.strip().lower() in f'{row["employee_id"]} {row["name"]} {row["branch"]}'.lower():
            rows.append(row)
    done = [r for r in rows if r["has_salary"]]
    return {"rows": rows, "summary": {"employees": len(rows), "with_salary": len(done), "missing": len(rows) - len(done),
                                      "monthly_total": round(sum(r["gross"] for r in done), 2)},
            "can_update": await verify_permission(eid, "payroll_salary", "update"), "can_export": await verify_permission(eid, "payroll_salary", "export")}


@router.get("/template")
async def download_sheet(request: Request):
    await need(request, "export")
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    sal = await _salaries()
    wb = Workbook()
    ws = wb.active
    ws.title = "Salaries"
    head = ["Employee ID", "Name", "Branch", "Designation"] + [label for _, label, _ in PARTS] + ["Total", "Effective From (DD/MM/YYYY)"]
    ws.append(head)
    for c in ws[1]:
        c.font, c.alignment = Font(bold=True, color="FFFFFF"), Alignment(horizontal="center", wrap_text=True)
        c.fill = PatternFill("solid", fgColor="C04365")
    for e in await employees():
        s = sal.get(e["employee_id"])
        p = split((s or {}).get("components")) if s else {}
        r = ws.max_row + 1
        eff = (s or {}).get("effective_from")
        ws.append([e["employee_id"], e["name"], e["branch"], e["designation"]] + [p.get(k) or None for k, _, _ in PARTS]
                  + [f"=SUM(E{r}:H{r})", date.fromisoformat(eff[:10]) if eff else None])
        ws.cell(row=r, column=1).number_format = "@"
        for col in range(5, 10):
            ws.cell(row=r, column=col).number_format = "#,##0.00"
        ws.cell(row=r, column=10).number_format = "DD/MM/YYYY"
    ws.freeze_panes = "E2"
    for col, w in zip("ABCDEFGHIJ", [12, 32, 14, 24, 12, 12, 12, 12, 13, 16]):
        ws.column_dimensions[col].width = w
    info = wb.create_sheet("How to fill")
    for line in ["Fill the monthly amounts in AED: Basic, Housing, Transport, Other. Total adds itself up.",
                 "Leave all four amounts empty to keep that person's salary as it is.",
                 "Effective From: the date the salary starts (DD/MM/YYYY). Empty = 1st of this month.",
                 "Do not change the Employee ID column. Rows for people not in the system are listed as problems and skipped.",
                 "Upload the file on Payroll → Employee Salary (portal) or Employee Salaries (app), check the preview, then Save."]:
        info.append([line])
    info.column_dimensions["A"].width = 110
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"Nishka_Salaries_{datetime.now(UAE).strftime('%Y-%m-%d')}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _amount(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, None
    try:
        n = float(str(v).replace(",", "").replace("AED", "").strip()) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None, f"'{v}' is not a number"
    if n < 0 or n > MAX_AMOUNT:
        return None, f"{n:,.2f} looks wrong (must be 0 – {MAX_AMOUNT:,})"
    return round(n, 2), None


def _date(v) -> Optional[str]:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(v).strip()[:10], fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"'{v}' is not a date (use DD/MM/YYYY)")


def _eid(v, known: set) -> str:
    s = str(v).strip() if v is not None else ""
    if isinstance(v, float) and v.is_integer():
        s = str(int(v))
    if s.endswith(".0"):
        s = s[:-2]
    return s if s in known or not s.isdigit() else next((x for x in (s.zfill(3), s.zfill(4)) if x in known), s)


def _columns(header: list) -> Dict[str, int]:
    cols = {}
    for i, h in enumerate(header):
        t = str(h or "").strip().lower()
        if t in ("employee id", "emp id", "employee code", "id"):
            cols.setdefault("eid", i)
        elif t.startswith("effective"):
            cols.setdefault("eff", i)
        else:
            for k, names in ALIASES.items():
                if t in names:
                    cols.setdefault(k, i)
    if "eid" not in cols or not any(k in cols for k, _, _ in PARTS):
        raise HTTPException(status_code=400, detail="Use the downloaded salary sheet — it needs 'Employee ID' and Basic / Housing / Transport / Other columns")
    return cols


@router.post("/import")
async def import_sheet(request: Request, file: UploadFile = File(...), dry_run: bool = Query(True)):
    actor = await need(request, "update")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(await file.read()), data_only=True, read_only=True)
    except Exception:  # noqa: BLE001 — any unreadable upload
        raise HTTPException(status_code=400, detail="Could not read the file — upload the .xlsx salary sheet")
    ws = wb["Salaries"] if "Salaries" in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="The sheet is empty")
    cols = _columns(list(rows[0]))
    staff = {e["employee_id"]: e for e in await employees()}
    sal, seen, out = await _salaries(), {}, []
    for n, r in enumerate(rows[1:], start=2):
        cell = lambda k: r[cols[k]] if k in cols and cols[k] < len(r) else None  # noqa: E731
        raw = cell("eid")
        if raw is None or not str(raw).strip():
            continue
        eid = _eid(raw, set(staff))
        item = {"row": n, "employee_id": eid, "name": (staff.get(eid) or {}).get("name", ""), "errors": []}
        amounts = {}
        for k, label, _ in PARTS:
            amounts[k], err = _amount(cell(k))
            if err:
                item["errors"].append(f"{label}: {err}")
        try:
            eff = _date(cell("eff"))
        except ValueError as e:
            eff, _ = None, item["errors"].append(str(e))
        if eid not in staff:
            item["errors"].append(f"Employee ID '{eid}' is not an active employee")
        if eid in seen:
            item["errors"].append(f"Listed twice (also row {seen[eid]})")
        seen.setdefault(eid, n)
        old = split((sal.get(eid) or {}).get("components")) if eid in sal else None
        new = {k: amounts[k] or 0.0 for k, _, _ in PARTS}
        item.update({"new": new, "old": old, "gross": round(sum(new.values()), 2), "effective_from": eff or (sal.get(eid) or {}).get("effective_from") or _first_of_month()})
        if item["errors"]:
            item["action"] = "error"
        elif all(amounts[k] is None for k, _, _ in PARTS) or not item["gross"]:
            item["action"] = "skip"
        elif old is not None and all(abs(old[k] - new[k]) < 0.005 for k in new) and (not eff or eff == (sal.get(eid) or {}).get("effective_from")):
            item["action"] = "same"
        else:
            item["action"] = "update" if old is not None else "new"
        out.append(item)
    counts = {a: sum(1 for i in out if i["action"] == a) for a in ("new", "update", "same", "skip", "error")}
    if not dry_run:
        now = datetime.now(timezone.utc).isoformat()
        by = str(actor.get("employee_id"))
        for i in out:
            if i["action"] not in ("new", "update"):
                continue
            doc = {"employee_id": i["employee_id"], "grade_id": (sal.get(i["employee_id"]) or {}).get("grade_id"),
                   "components": [{"name": comp, "amount": i["new"][k]} for k, _, comp in PARTS if i["new"][k]],
                   "effective_from": i["effective_from"], "assigned_by": by, "source": "excel", "updated_at": now}
            if i["action"] == "update":
                await db.salary_history.insert_one({**sal[i["employee_id"]], "archived_at": now})
                await db.employee_salaries.update_one({"employee_id": i["employee_id"]}, {"$set": doc})
            else:
                await db.employee_salaries.insert_one({**doc, "created_at": now})
        await db.audit_log.insert_one({"action": "salary_sheet_import", "by": by, "by_name": actor.get("name") or by, "file": file.filename,
                                       "counts": counts, "at": now})
    order = {"error": 0, "new": 1, "update": 2, "skip": 3, "same": 4}
    out.sort(key=lambda i: (order[i["action"]], i["row"]))
    return {"dry_run": dry_run, "counts": counts, "rows": out}
