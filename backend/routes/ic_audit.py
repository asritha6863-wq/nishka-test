r"""Internal Controller module, sections 5 and 6 (the parts the app did not have): the IC dashboard, units under the IC, the employee activity view
(read only) and the Excel backup of the IC's data.
Already in the app and only linked from the IC screens: purchase orders, GRN, invoices, payments and statements (Procurement), attendance and leave screens,
tasks, Nishka AI.
Units      the Admin names the departments an IC oversees (users.ic_units). The Senior Internal Auditor and the Admin see every department.
Everything here is read only and checked on the server."""
import base64
import io
import logging
from datetime import date
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from database import db
from helpers.hr_access import has_cap, is_admin, load_actor, norm_dept, now_iso, role_of, today_uae
from routes.ic_budget import _approved, _status, _working, aed, current_fy, is_ic
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ic", tags=["Internal Controller · Audit and tools"])
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
def _is_auditor(u: dict) -> bool:
    return has_cap(u, "senior_internal_auditor")
async def _ic_or_auditor(request: Request) -> dict:
    u = await load_actor(request)
    if not (is_ic(u) or _is_auditor(u)):
        _bad("Only the Internal Controller or the Senior Internal Auditor can see this.", 403)
    return u
async def _all_departments() -> List[str]:
    rows = await db.masters.find({"master_type": "department"}, {"_id": 0, "value": 1, "is_active": 1}).to_list(500)
    return sorted({norm_dept(r["value"]) for r in rows if r.get("value") and r.get("is_active") is not False})
async def my_units(u: dict) -> List[str]:
    """Admin and the Senior Internal Auditor: every department. An IC: the departments the Admin named."""
    if is_admin(u) or _is_auditor(u):
        return await _all_departments()
    return sorted({norm_dept(x) for x in (u.get("ic_units") or []) if x})
# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
async def dashboard(request: Request):
    u = await _ic_or_auditor(request)
    me = u["employee_id"]
    purchases = await db.proc_requisitions.count_documents({"status": "pending_budget"})
    po_waiting = 0
    for po in await db.proc_purchase_orders.find({"approval.status": "pending"}, {"_id": 0, "approval": 1}).to_list(2000):
        ap = po.get("approval") or {}
        i = ap.get("current")
        if i is not None and i < len(ap.get("steps") or []) and str(ap["steps"][i].get("employee_id")) == str(me):
            po_waiting += 1
    vacancies = await db.hr_vacancies.count_documents({"status": "ic_review"})
    fy = await current_fy()
    if not fy:
        budget = {"state": "no_year", "label": "No financial year is set for today"}
    elif _approved(fy):
        w = _working(fy)
        budget = {"state": "approved", "label": f"{fy['name']} approved" + (f" · revision waiting ({_status(fy)})" if w and w["status"] == "submitted" else ""), "year": fy["name"], "fy_id": fy["fy_id"]}
    else:
        budget = {"state": "not_approved", "label": f"{fy['name']}: Budget not approved", "year": fy["name"], "fy_id": fy["fy_id"]}
    waiting_budget = [y["name"] for y in await db.ic_fin_years.find({}, {"_id": 0}).to_list(100) if (_working(y) or {}).get("status") == "submitted"]
    return {"counts": {"purchases_waiting": purchases, "po_checks_waiting": po_waiting, "vacancies_waiting": vacancies}, "budget": budget,
            "budget_waiting_for_chairman": waiting_budget, "units": await my_units(u), "can_approve": is_ic(u)}
# ------------------------------------------------------------------ units
class UnitsIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    units: List[str]
@router.get("/units/me")
async def units_me(request: Request):
    u = await _ic_or_auditor(request)
    return {"units": await my_units(u), "note": "" if await my_units(u) else "No unit is assigned to you yet. Ask the Admin."}
@router.put("/units/{employee_id}")
async def set_units(employee_id: str, body: UnitsIn, request: Request):
    u = await load_actor(request)
    if not is_admin(u):
        _bad("Only the Admin can assign units.", 403)
    target = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "hr_roles": 1, "employee_id": 1})
    if target is None:
        _bad("User not found.", 404)
    if "internal_controller" not in (target.get("hr_roles") or []):
        _bad("This person is not an Internal Controller.", 409)
    known = set(await _all_departments())
    units = sorted({norm_dept(x) for x in body.units if x})
    bad = [x for x in units if x not in known]
    if bad:
        _bad(f"Unknown department: {', '.join(bad)}.")
    await db.users.update_one({"employee_id": employee_id}, {"$set": {"ic_units": units}})
    return {"employee_id": employee_id, "units": units}
async def _unit_check(u: dict, dept: str) -> str:
    d = norm_dept(dept)
    if d not in await my_units(u):
        _bad("This unit is not under you.", 404)
    return d
@router.get("/units/{dept}/employees")
async def unit_employees(dept: str, request: Request):
    u = await _ic_or_auditor(request)
    d = await _unit_check(u, dept)
    rows = await db.users.find({"department": {"$in": [d, d.title(), d.lower()]}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1}).to_list(1000)
    return [r for r in rows if norm_dept(r.get("department")) == d]
@router.get("/employees/{eid}/activity")
async def activity(eid: str, request: Request, month: Optional[str] = None):
    u = await _ic_or_auditor(request)
    emp = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "designation": 1})
    if not emp:
        _bad("Employee not found.", 404)
    await _unit_check(u, emp.get("department") or "")
    m = month or today_uae().isoformat()[:7]
    try:
        date.fromisoformat(m + "-01")
    except ValueError:
        _bad("Enter the month as YYYY-MM.")
    prs = await db.proc_requisitions.find({"requested_by.employee_id": eid, "created_at": {"$regex": f"^{m}"}}, {"_id": 0, "number": 1, "status": 1, "est_total": 1}).to_list(500)
    return {"employee": emp, "month": m,
            "purchase_requests": {"count": len(prs), "total": aed(sum(int(round(float(p.get("est_total") or 0) * 100)) for p in prs)), "rejected": sum(1 for p in prs if p.get("status") == "rejected")}}   # no attendance (HR) and no projects (module removed)
# ------------------------------------------------------------------ Excel backup
@router.get("/backup/export")
async def backup_export(request: Request):
    """The IC's own data as one Excel file: budgets, purchase approvals done by the IC, vacancies handled."""
    u = await _ic_or_auditor(request)
    me = u["employee_id"]
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budgets"
    ws.append(["Year", "Version", "Kind", "Status", "Department", "Yearly (AED)"] + [f"M{i + 1}" for i in range(18)])
    for y in await db.ic_fin_years.find({}, {"_id": 0}).sort("start", 1).to_list(100):
        for v in y["versions"]:
            for d, mths in sorted(v["budgets"].items()):
                if sum(mths):
                    ws.append([y["name"], v["no"], v["kind"], v["status"], d, float(aed(sum(mths)))] + [float(aed(x)) for x in mths])
    w2 = wb.create_sheet("Purchase approvals")
    w2.append(["Number", "Department", "Requested by", "Estimate (AED)", "Status", "My action", "When", "Note"])
    for r in await db.proc_requisitions.find({"approvals.by.employee_id": me} if not is_admin(u) else {"approvals.0": {"$exists": True}}, {"_id": 0}).sort("created_at", -1).to_list(5000):
        mine = [a for a in r.get("approvals") or [] if (a.get("by") or {}).get("employee_id") == me] or (r.get("approvals") or [])[-1:]
        a = mine[-1] if mine else {}
        w2.append([r.get("number"), norm_dept(r.get("for_department")), (r.get("requested_by") or {}).get("name"), float(r.get("est_total") or 0), r.get("status"), a.get("action"), str(a.get("at") or "")[:19], a.get("note")])
    w5 = wb.create_sheet("Vacancy requests")
    w5.append(["Code", "Title", "Department", "Status", "Action", "When", "Note"])
    for v in await db.hr_vacancies.find({}, {"_id": 0}).sort("created_at", -1).to_list(5000):
        mine = [h for h in v.get("history") or [] if h.get("by") == me]
        if mine or is_admin(u):
            h = mine[-1] if mine else (v.get("history") or [{}])[-1]
            w5.append([v.get("code") or v.get("vacancy_id"), v.get("title"), v.get("department"), v.get("status"), h.get("action"), str(h.get("at") or "")[:19], h.get("note")])
    buf = io.BytesIO()
    wb.save(buf)
    return {"filename": f"ic_backup_{today_uae().isoformat()}.xlsx", "content_base64": base64.b64encode(buf.getvalue()).decode(), "generated_at": now_iso()}
