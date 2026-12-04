"""
Payroll Module - Complete payroll processing system.
Salary Grades, Employee Salary, Advances/Loans, Payroll Processing, Payslips.
Workflow (pt.527): HR prepares → approval steps set by 007 in Payroll Settings (default Finance → HR final) — see payroll_flow.py.
"""
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Dict, Any
from datetime import datetime, timezone
from database import db
import uuid
import calendar
import io
from routes.salary_sheet import need as _salary_need  # pt.526 — salaries: Permission Center 'Employee Salaries'
from helpers.session_auth import actor_id as _actor_id
from routes import payroll_flow as _flow  # pt.527 — approval steps, payslip hold, salary-amount access

router = APIRouter(prefix="/api/payroll", tags=["Payroll"])


# ============ PYDANTIC MODELS ============

class SalaryComponentDef(BaseModel):
    name: str
    component_type: Literal["earning", "deduction"] = "earning"
    is_default: bool = False

class SalaryGradeCreate(BaseModel):
    name: str
    description: Optional[str] = None
    components: List[Dict[str, Any]]  # [{"name": "Basic", "min": 3000, "max": 5000, "default": 4000}]
    is_active: bool = True

class SalaryGradeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    components: Optional[List[Dict[str, Any]]] = None
    is_active: Optional[bool] = None

class EmployeeSalaryAssign(BaseModel):
    employee_id: str
    grade_id: Optional[str] = None
    components: List[Dict[str, Any]]  # [{"name": "Basic", "amount": 4000}, ...]
    effective_from: str  # YYYY-MM-DD
    assigned_by: str

class AdvanceCreate(BaseModel):
    employee_id: str
    amount: float
    monthly_installment: float
    reason: Optional[str] = None
    approved_by: str

class AdvancePayment(BaseModel):
    advance_id: str
    amount: float
    paid_by: str
    note: Optional[str] = None

class PayrollSettingsUpdate(BaseModel):
    overtime_rate: Optional[float] = None  # multiplier e.g. 1.5
    holiday_pay_rate: Optional[float] = None  # multiplier e.g. 2
    working_days_per_month: Optional[int] = None
    currency: Optional[str] = None

class PayrollGenerate(BaseModel):
    month: int
    year: int
    generated_by: str

# ============ PAYROLL SETTINGS ============

def _owner_only(request: Request) -> None:
    """pt.527 — owner's rule: only 007 (and Super Admin) change payroll settings."""
    from helpers.session_auth import current_actor
    if not _flow.is_owner(current_actor(request) or {}):
        raise HTTPException(status_code=403, detail="Only 007 can change payroll settings")


@router.get("/settings")
async def get_payroll_settings():
    """Get payroll settings"""
    settings = await db.payroll_settings.find_one({"settings_id": "PAYROLL_GLOBAL"}, {"_id": 0})
    if not settings:
        # Return defaults
        settings = {
            "settings_id": "PAYROLL_GLOBAL",
            "overtime_rate": 1.5,
            "holiday_pay_rate": 2.0,
            "working_days_per_month": 30,
            "currency": "AED",
            "default_components": [
                {"name": "Basic Salary", "type": "earning", "is_default": True},
                {"name": "HRA", "type": "earning", "is_default": True},
                {"name": "Transport Allowance", "type": "earning", "is_default": True},
                {"name": "Other Allowances", "type": "earning", "is_default": True}
            ]
        }
        await db.payroll_settings.insert_one(settings)
        settings.pop("_id", None)
    return settings


@router.put("/settings")
async def update_payroll_settings(data: PayrollSettingsUpdate, request: Request):
    """Update payroll settings"""
    _owner_only(request)
    update = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            update[field] = value
    update["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.payroll_settings.update_one(
        {"settings_id": "PAYROLL_GLOBAL"},
        {"$set": update},
        upsert=True
    )
    return await db.payroll_settings.find_one({"settings_id": "PAYROLL_GLOBAL"}, {"_id": 0})


@router.post("/settings/components")
async def add_salary_component(data: SalaryComponentDef, request: Request):
    """Add a new salary component to the global component list"""
    _owner_only(request)
    settings = await get_payroll_settings()
    components = settings.get("default_components", [])

    # Check duplicate
    if any(c["name"].lower() == data.name.lower() for c in components):
        raise HTTPException(status_code=400, detail=f"Component '{data.name}' already exists")

    components.append({"name": data.name, "type": data.component_type, "is_default": data.is_default})
    await db.payroll_settings.update_one(
        {"settings_id": "PAYROLL_GLOBAL"},
        {"$set": {"default_components": components, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return {"success": True, "message": f"Component '{data.name}' added", "components": components}


@router.delete("/settings/components/{component_name}")
async def remove_salary_component(component_name: str, request: Request):
    """Remove a salary component"""
    _owner_only(request)
    settings = await get_payroll_settings()
    components = settings.get("default_components", [])
    original_len = len(components)
    components = [c for c in components if c["name"].lower() != component_name.lower()]
    if len(components) == original_len:
        raise HTTPException(status_code=404, detail="Component not found")

    await db.payroll_settings.update_one(
        {"settings_id": "PAYROLL_GLOBAL"},
        {"$set": {"default_components": components, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return {"success": True, "message": f"Component '{component_name}' removed"}


# ============ SALARY GRADES ============

@router.get("/grades")
async def list_salary_grades(is_active: Optional[bool] = None):
    """List all salary grades"""
    query = {}
    if is_active is not None:
        query["is_active"] = is_active
    grades = await db.salary_grades.find(query, {"_id": 0}).sort("name", 1).to_list(100)
    return grades


@router.get("/grades/{grade_id}")
async def get_salary_grade(grade_id: str):
    """Get a single salary grade"""
    grade = await db.salary_grades.find_one({"grade_id": grade_id}, {"_id": 0})
    if not grade:
        raise HTTPException(status_code=404, detail="Grade not found")
    return grade


@router.post("/grades")
async def create_salary_grade(data: SalaryGradeCreate):
    """Create a new salary grade"""
    now = datetime.now(timezone.utc)
    grade = {
        "grade_id": f"GRD-{uuid.uuid4().hex[:8].upper()}",
        "name": data.name.strip().upper(),
        "description": data.description,
        "components": data.components,
        "is_active": data.is_active,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat()
    }
    await db.salary_grades.insert_one(grade)
    grade.pop("_id", None)
    return grade


@router.put("/grades/{grade_id}")
async def update_salary_grade(grade_id: str, data: SalaryGradeUpdate):
    """Update a salary grade"""
    existing = await db.salary_grades.find_one({"grade_id": grade_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Grade not found")

    update = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            if field == "name":
                update[field] = value.strip().upper()
            else:
                update[field] = value
    update["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.salary_grades.update_one({"grade_id": grade_id}, {"$set": update})
    return await db.salary_grades.find_one({"grade_id": grade_id}, {"_id": 0})


@router.delete("/grades/{grade_id}")
async def delete_salary_grade(grade_id: str):
    """Delete a salary grade"""
    result = await db.salary_grades.delete_one({"grade_id": grade_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Grade not found")
    return {"success": True, "message": "Grade deleted"}


# ============ EMPLOYEE SALARY ============

@router.get("/employee-salary")
async def list_employee_salaries(request: Request, employee_id: Optional[str] = None):
    await _salary_need(request, "view")
    """List employee salary assignments"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    salaries = await db.employee_salaries.find(query, {"_id": 0}).sort("employee_id", 1).to_list(500)

    # Enrich with employee info
    for sal in salaries:
        emp = await db.users.find_one({"employee_id": sal["employee_id"]}, {"_id": 0, "name": 1, "designation": 1, "branch_id": 1})
        if emp:
            sal["employee_name"] = emp.get("name", "")
            sal["designation"] = emp.get("designation", "")
            sal["branch_id"] = emp.get("branch_id", "")
        # Calculate gross
        sal["gross_salary"] = sum(c.get("amount", 0) for c in sal.get("components", []))

    return salaries


@router.get("/employee-salary/{employee_id}")
async def get_employee_salary(employee_id: str, request: Request):
    """Get salary for a specific employee"""
    if _actor_id(request) != str(employee_id):
        await _salary_need(request, "view")
    sal = await db.employee_salaries.find_one({"employee_id": employee_id}, {"_id": 0})
    if not sal:
        raise HTTPException(status_code=404, detail="Salary not assigned for this employee")
    sal["gross_salary"] = sum(c.get("amount", 0) for c in sal.get("components", []))
    return sal


@router.post("/employee-salary")
async def assign_employee_salary(data: EmployeeSalaryAssign, request: Request):
    """Assign or update salary for an employee"""
    await _salary_need(request, "update")
    emp = await db.users.find_one({"employee_id": data.employee_id}, {"_id": 0})
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    now = datetime.now(timezone.utc)
    salary_doc = {
        "employee_id": data.employee_id,
        "grade_id": data.grade_id,
        "components": data.components,
        "effective_from": data.effective_from,
        "assigned_by": data.assigned_by,
        "updated_at": now.isoformat()
    }

    existing = await db.employee_salaries.find_one({"employee_id": data.employee_id})
    if existing:
        # Save history
        history_entry = {**existing, "archived_at": now.isoformat()}
        history_entry.pop("_id", None)
        await db.salary_history.insert_one(history_entry)
        await db.employee_salaries.update_one({"employee_id": data.employee_id}, {"$set": salary_doc})
    else:
        salary_doc["created_at"] = now.isoformat()
        await db.employee_salaries.insert_one(salary_doc)

    salary_doc.pop("_id", None)
    return {"success": True, "message": "Salary assigned", **salary_doc}


# ============ ADVANCES / LOANS ============

async def _advances_need(request: Request, action: str) -> dict:
    """Advances / loans: the 'Employee Salaries' right, or the admin portal's Advances page (same people the menu shows it to)."""
    try:
        return await _salary_need(request, action)
    except HTTPException:
        from helpers.session_auth import require_admin
        return await require_admin(request, "advances")


@router.get("/advances")
async def list_advances(
    request: Request,
    employee_id: Optional[str] = None,
    status: Optional[str] = None
):
    """List advances/loans"""
    await _advances_need(request, "view")
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if status:
        query["status"] = status
    advances = await db.advances.find(query, {"_id": 0}).sort("created_at", -1).to_list(500)

    for adv in advances:
        emp = await db.users.find_one({"employee_id": adv["employee_id"]}, {"_id": 0, "name": 1})
        if emp:
            adv["employee_name"] = emp.get("name", "")

    return advances


@router.post("/advances")
async def create_advance(data: AdvanceCreate, request: Request):
    """Record a new advance/loan for an employee"""
    await _advances_need(request, "update")
    data.approved_by = _actor_id(request)   # the signed-in person, never the name the client sent
    if not (data.amount > 0) or data.monthly_installment < 0:
        raise HTTPException(status_code=400, detail="Enter an amount above zero")
    emp = await db.users.find_one({"employee_id": data.employee_id}, {"_id": 0})
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    now = datetime.now(timezone.utc)
    advance = {
        "advance_id": f"ADV-{uuid.uuid4().hex[:8].upper()}",
        "employee_id": data.employee_id,
        "amount": data.amount,
        "monthly_installment": data.monthly_installment,
        "remaining_balance": data.amount,
        "total_paid": 0,
        "reason": data.reason,
        "approved_by": data.approved_by,
        "status": "active",
        "payments": [],
        "created_at": now.isoformat(),
        "updated_at": now.isoformat()
    }
    await db.advances.insert_one(advance)
    advance.pop("_id", None)
    return advance


@router.post("/advances/payment")
async def record_advance_payment(data: AdvancePayment, request: Request):
    """Record a payment against an advance"""
    await _advances_need(request, "update")
    data.paid_by = _actor_id(request)
    if not (data.amount > 0):
        raise HTTPException(status_code=400, detail="Enter an amount above zero")
    advance = await db.advances.find_one({"advance_id": data.advance_id})
    if not advance:
        raise HTTPException(status_code=404, detail="Advance not found")

    if advance["status"] == "paid":
        raise HTTPException(status_code=400, detail="Advance already fully paid")

    now = datetime.now(timezone.utc)
    payment = {
        "amount": data.amount,
        "paid_by": data.paid_by,
        "note": data.note,
        "date": now.isoformat()
    }

    new_total = advance["total_paid"] + data.amount
    new_remaining = advance["amount"] - new_total
    new_status = "paid" if new_remaining <= 0 else "active"

    await db.advances.update_one(
        {"advance_id": data.advance_id},
        {
            "$push": {"payments": payment},
            "$set": {
                "total_paid": new_total,
                "remaining_balance": max(0, new_remaining),
                "status": new_status,
                "updated_at": now.isoformat()
            }
        }
    )
    return {"success": True, "remaining": max(0, new_remaining), "status": new_status}


# ============ PAYROLL PROCESSING ============

@router.get("/runs")
async def list_payroll_runs(request: Request, year: Optional[int] = None, status: Optional[str] = None):
    """List all payroll runs"""
    r = await _flow.need_view(request)
    query = {}
    if year:
        query["year"] = year
    if status:
        query["status"] = status
    if not r["view"]:  # pt.527 — an approver only sees runs sent for approval
        query["status"] = {"$ne": "draft"} if not status or status == "draft" else status
    runs = await db.payroll_runs.find(query, {"_id": 0}).sort([("year", -1), ("month", -1)]).to_list(100)
    return runs


@router.get("/runs/{run_id}")
async def get_payroll_run(run_id: str, request: Request):
    """Get a single payroll run with summary"""
    run = await db.payroll_runs.find_one({"run_id": run_id}, {"_id": 0})
    if not run:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    await _flow.need_view(request, run)
    return run


@router.post("/generate")
async def generate_payroll(data: PayrollGenerate, request: Request):
    """Generate payroll for a given month. Auto-calculates all earnings and deductions."""
    data.generated_by = _flow._eid((await _flow.need_update(request))["actor"]) or data.generated_by
    month = data.month
    year = data.year
    run_key = f"PAY-{year}{month:02d}"

    # Check if already exists
    existing = await db.payroll_runs.find_one({"run_key": run_key})
    if existing and existing.get("status") in ("pending",) + _flow.FINAL:
        raise HTTPException(status_code=400, detail="Payroll for this month is with the approvers or already final — it can be prepared again only after it is sent back")

    # If exists as draft, delete old payslips and regenerate
    if existing:
        await db.payslips.delete_many({"run_id": existing["run_id"]})
        await db.payroll_runs.delete_one({"run_key": run_key})

    # Get settings
    settings = await get_payroll_settings()
    overtime_rate = settings.get("overtime_rate", 1.5)
    holiday_pay_rate = settings.get("holiday_pay_rate", 2.0)
    working_days = settings.get("working_days_per_month", 30)
    currency = settings.get("currency", "AED")

    # Get holidays in this month
    month_start = f"{year}-{month:02d}-01"
    days_in_month = calendar.monthrange(year, month)[1]
    month_end = f"{year}-{month:02d}-{days_in_month}"
    holidays = await db.holidays.find(
        {"date": {"$gte": month_start, "$lte": month_end}, "is_active": True},
        {"_id": 0}
    ).to_list(50)
    holiday_dates = {h["date"] for h in holidays}

    # Get all employees with salary
    employee_salaries = await db.employee_salaries.find({}, {"_id": 0}).to_list(5000)
    from routes.attendance_sheet import month_totals
    sheet = await month_totals(year, month)  # pt.523 / pt.527 — attendance sheet over the pay period (26th → 25th cut-off)
    warnings = []
    from routes.attendance_sheet import late_settings as _late_settings, halves as _halves
    rule_names = {r["id"]: r.get("name") or r["id"] for r in (await _late_settings()).get("late_rules") or []}
    on_al: Dict[str, list] = {}  # pt.527 — still on annual leave at month end (back next month) → salary held, paid together when back
    async for lr in db.leave_requests.find({"status": "approved", "leave_type": {"$regex": "^annual$", "$options": "i"}, "start_date": {"$lte": month_end},
                                            "end_date": {"$gte": month_end}}, {"_id": 0, "employee_id": 1, "start_date": 1, "end_date": 1}):
        on_al.setdefault(lr["employee_id"], []).append(f"{str(lr['start_date'])[8:10]}/{str(lr['start_date'])[5:7]}–{str(lr['end_date'])[8:10]}/{str(lr['end_date'])[5:7]}")
    held_before = await _flow.held_before(year, month)  # earlier final months held for annual leave → paid with this salary once back

    now = datetime.now(timezone.utc)
    run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
    payslips = []
    total_gross = 0
    total_deductions = 0
    total_net = 0

    for emp_sal in employee_salaries:
        emp_id = emp_sal["employee_id"]
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0, "name": 1, "designation": 1, "branch_id": 1})
        if not emp:
            continue

        components = emp_sal.get("components", [])
        gross = sum(c.get("amount", 0) for c in components)
        daily_rate = gross / working_days if working_days > 0 else 0
        hourly_rate = daily_rate / 8 if daily_rate > 0 else 0

        # Count attendance for the month
        if month == 12:
            att_end = f"{year + 1}-01-01"
        else:
            att_end = f"{year}-{month + 1:02d}-01"

        attendance_records = await db.attendance.find({
            "employee_id": emp_id,
            "date": {"$gte": month_start, "$lt": att_end}
        }, {"_id": 0}).to_list(50)

        present_days = sum(1 for a in attendance_records if a.get("status") == "present")
        leave_days = sum(1 for a in attendance_records if a.get("status") == "on_leave")

        # Count holidays worked
        holidays_worked = 0
        for att in attendance_records:
            if att.get("date") in holiday_dates and att.get("status") == "present":
                holidays_worked += 1

        # Get holiday compensation overrides
        holiday_comps = await db.holiday_compensations.find(
            {"employee_id": emp_id},
            {"_id": 0}
        ).to_list(50)
        payment_holiday_count = 0
        for hc in holiday_comps:
            if hc.get("holiday_date") in holiday_dates and hc.get("compensation_type") == "payment":
                payment_holiday_count += 1
        # For holidays worked without specific override, use default
        for h in holidays:
            if h["date"] in {a.get("date") for a in attendance_records if a.get("status") == "present"}:
                has_override = any(hc.get("holiday_date") == h["date"] for hc in holiday_comps)
                if not has_override and h.get("compensation") == "payment":
                    payment_holiday_count += 1

        # Calculate overtime hours
        total_overtime_hours = 0
        roster = await db.roster.find_one({"employee_id": emp_id, "year": year, "month": month})
        if roster:
            shift = await db.shifts.find_one({"shift_id": roster.get("shift_id")}, {"_id": 0})
            if shift:
                shift_hours = 0
                for slot in shift.get("slots", []):
                    try:
                        s_h, s_m = map(int, slot["start"].split(":"))
                        e_h, e_m = map(int, slot["end"].split(":"))
                        shift_hours += (e_h * 60 + e_m - s_h * 60 - s_m) / 60
                    except (ValueError, KeyError):
                        pass
                shift_hours -= (shift.get("break_minutes", 0) / 60)

                for att in attendance_records:
                    wh = att.get("working_hours")
                    if wh and wh > shift_hours:
                        total_overtime_hours += (wh - shift_hours)

        # Calculate unpaid leave
        unpaid_leaves = await db.leave_requests.find({
            "employee_id": emp_id,
            "leave_type": "unpaid",
            "status": "approved",
            "start_date": {"$gte": month_start, "$lte": month_end}
        }, {"_id": 0}).to_list(50)
        unpaid_days = sum(l.get("days_count", 0) for l in unpaid_leaves)
        t = sheet.get(emp_id)
        if t:  # pt.523 — the attendance sheet (punches + leave + week offs + HR edits) replaces the raw counts
            present_days = t["P"] + 0.5 * t["HD"]
            leave_days = t["AL"] + t["SL"] + t["OL"]
            unpaid_days = t["unpaid_days"] + t["not_employed"]  # days before joining are not paid either
            if t["A"] >= 3 or not (t["P"] or t["HD"]):
                warnings.append({"employee_id": emp_id, "name": emp.get("name", ""), "absent": t["A"], "present": t["P"]})

        # Get active advances
        active_advances = await db.advances.find({
            "employee_id": emp_id,
            "status": "active"
        }, {"_id": 0}).to_list(50)
        advance_deduction = sum(a.get("monthly_installment", 0) for a in active_advances)

        # ---- CALCULATIONS ----
        earnings = []
        for comp in components:
            earnings.append({"name": comp["name"], "amount": comp.get("amount", 0)})

        # Overtime earning
        overtime_pay = round(hourly_rate * overtime_rate * total_overtime_hours, 2)
        if overtime_pay > 0:
            earnings.append({"name": "Overtime", "amount": overtime_pay})

        # Holiday pay
        holiday_pay = round(daily_rate * holiday_pay_rate * payment_holiday_count, 2)
        if holiday_pay > 0:
            earnings.append({"name": "Holiday Pay", "amount": holiday_pay})

        total_earnings = sum(e["amount"] for e in earnings)

        # Deductions
        deductions = []
        # Unpaid leave deduction
        late_days_cut = 0.5 * t.get("late_hd", 0) if t else 0  # pt.527 — one line per late rule that cut
        for rid, n in ((t or {}).get("late_by_rule") or {}).items():
            deductions.append({"name": f"Late arrivals — {rule_names.get(rid, rid)} ({t['late_min']} min, {t['late_days']} lates → {_halves(n)})",
                               "days": 0.5 * n, "amount": round(daily_rate * 0.5 * n, 2)})
        unpaid_deduction = round(daily_rate * (unpaid_days - late_days_cut), 2)
        if unpaid_deduction > 0:
            carried = f" (incl. {t['carried_unpaid']:g} day{'s' if t['carried_unpaid'] != 1 else ''} unpaid leave from {t['window']['carried_from'][8:10]}/{t['window']['carried_from'][5:7]} onwards)" if t and t.get("carried_unpaid") else ""
            deductions.append({"name": ("Absent / unpaid leave / before joining" + carried) if t else "Unpaid Leave Deduction", "days": unpaid_days - late_days_cut, "amount": unpaid_deduction})

        # Advance/Loan deduction
        if advance_deduction > 0:
            deductions.append({"name": "Advance/Loan Installment", "amount": advance_deduction})

        total_deduction = sum(d["amount"] for d in deductions)
        net_pay = round(total_earnings - total_deduction, 2)

        payslip = {
            "payslip_id": f"PS-{uuid.uuid4().hex[:8].upper()}",
            "run_id": run_id,
            "employee_id": emp_id,
            "employee_name": emp.get("name", ""),
            "designation": emp.get("designation", ""),
            "branch_id": emp.get("branch_id", ""),
            "grade_id": emp_sal.get("grade_id"),
            "month": month,
            "year": year,
            "currency": currency,
            "working_days_in_month": working_days,
            "present_days": present_days,
            "leave_days": leave_days,
            "unpaid_leave_days": unpaid_days,
            "attendance_sheet": ({**{k: t[k] for k in ("P", "HD", "A", "WO", "H", "AL", "SL", "UL", "OL", "paid_days", "unpaid_days", "not_employed", "late_days", "late_min",
                                                      "late_counted", "late_hd", "late_by_rule", "assumed_present", "carried_unpaid", "carried_excused")}, "window": t["window"]} if t else None),
            "hold": ({"on": True, "reason": f"Annual leave {', '.join(on_al[emp_id])} — paid when back", "held_by": "system", "held_at": now.isoformat()} if emp_id in on_al else None),
            "held_release": [] if emp_id in on_al else held_before.get(emp_id, []),
            "holidays_worked": holidays_worked,
            "overtime_hours": round(total_overtime_hours, 2),
            "earnings": earnings,
            "deductions": deductions,
            "gross_salary": gross,
            "total_earnings": round(total_earnings, 2),
            "total_deductions": round(total_deduction, 2),
            "net_pay": net_pay,
            "created_at": now.isoformat()
        }
        payslip["release_net"] = round(sum(h["net_pay"] for h in payslip["held_release"]), 2)
        payslips.append(payslip)
        total_gross += gross
        total_deductions += total_deduction
        total_net += net_pay

    # Insert payslips
    if payslips:
        await db.payslips.insert_many(payslips)

    # Create payroll run
    run = {
        "run_id": run_id,
        "run_key": run_key,
        "month": month,
        "year": year,
        "status": "draft",
        "step": None,
        "held_count": sum(1 for p in payslips if p.get("hold")),
        "held_net": round(sum(p["net_pay"] for p in payslips if p.get("hold")), 2),
        "release_count": sum(1 for p in payslips if p["held_release"]),
        "release_net": round(sum(p["release_net"] for p in payslips), 2),
        "window": next((p["attendance_sheet"]["window"] for p in payslips if p.get("attendance_sheet")), None),
        "employee_count": len(payslips),
        "total_gross": round(total_gross, 2),
        "total_deductions": round(total_deductions, 2),
        "total_net": round(total_net, 2),
        "currency": currency,
        "generated_by": data.generated_by,
        "generated_at": now.isoformat(),
        "history": [{"action": "prepared", "by": data.generated_by, "at": now.isoformat()}],
        "created_at": now.isoformat()
    }
    run["total_to_pay"] = round(total_net - run["held_net"] + run["release_net"], 2)
    await db.payroll_runs.insert_one(run)
    run.pop("_id", None)

    return {
        "success": True,
        "message": f"Payroll generated for {calendar.month_name[month]} {year}",
        "run": run,
        "attendance_warnings": warnings,  # pt.523 — 3+ absences or no punches on the attendance sheet: HR should review before approving
    }


# ============ PAYSLIPS ============

@router.get("/payslips")
async def list_payslips(
    request: Request,
    run_id: Optional[str] = None,
    employee_id: Optional[str] = None,
    month: Optional[int] = None,
    year: Optional[int] = None
):
    """List payslips with optional filters"""
    run = await db.payroll_runs.find_one({"run_id": run_id}, {"_id": 0, "status": 1}) if run_id else None
    r = await _flow.need_view(request, run or ({"status": "draft"} if run_id else None))
    query = {}
    if run_id:
        query["run_id"] = run_id
    elif not r["view"]:
        query["run_id"] = {"$in": await db.payroll_runs.distinct("run_id", {"status": {"$ne": "draft"}})}
    if employee_id:
        query["employee_id"] = employee_id
    if month:
        query["month"] = month
    if year:
        query["year"] = year
    payslips = await db.payslips.find(query, {"_id": 0}).sort([("year", -1), ("month", -1)]).to_list(500)
    return payslips


async def _payslip_for(payslip_id: str, request: Request) -> dict:
    """pt.527 — your own payslip once the payroll is final; otherwise salary-amount rights (or the run's approvers)."""
    ps = await db.payslips.find_one({"payslip_id": payslip_id}, {"_id": 0})
    if not ps:
        raise HTTPException(status_code=404, detail="Payslip not found")
    run = await db.payroll_runs.find_one({"run_id": ps.get("run_id")}, {"_id": 0, "status": 1}) or {"status": "draft"}
    if not (_actor_id(request) == ps["employee_id"] and run["status"] in _flow.FINAL):
        await _flow.need_view(request, run)
    return ps


@router.get("/payslips/{payslip_id}")
async def get_payslip(payslip_id: str, request: Request):
    """Get a single payslip"""
    return await _payslip_for(payslip_id, request)



@router.get("/my-payslips/{employee_id}")
async def get_my_payslips(employee_id: str, request: Request, year: Optional[int] = None):
    """Get all payslips for an employee (only finalized ones visible)"""
    if _actor_id(request) != str(employee_id):
        await _flow.need_view(request)
    query = {"employee_id": employee_id}
    if year:
        query["year"] = year

    # Only show payslips from COO-approved runs
    approved_runs = await db.payroll_runs.find({"status": {"$in": list(_flow.FINAL)}}, {"_id": 0, "run_id": 1}).to_list(100)
    approved_run_ids = {r["run_id"] for r in approved_runs}

    payslips = await db.payslips.find(query, {"_id": 0}).sort([("year", -1), ("month", -1)]).to_list(100)
    # Filter to only approved runs
    visible_payslips = [ps for ps in payslips if ps.get("run_id") in approved_run_ids]
    return visible_payslips


@router.get("/payslips/{payslip_id}/pdf")
async def download_payslip_pdf(payslip_id: str, request: Request):
    """Generate and download payslip as PDF"""
    ps = await _payslip_for(payslip_id, request)

    # Generate simple text-based PDF-like content (HTML for now, can be upgraded to actual PDF)
    month_name = calendar.month_name[ps["month"]]
    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Payslip - {ps['employee_name']}</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 40px; color: #333; }}
.header {{ text-align: center; border-bottom: 2px solid #1a365d; padding-bottom: 16px; margin-bottom: 24px; }}
.header h1 {{ color: #1a365d; margin: 0; font-size: 22px; }}
.header p {{ margin: 4px 0; color: #666; font-size: 13px; }}
.info-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 24px; }}
.info-item {{ font-size: 13px; }}
.info-item label {{ color: #999; display: block; font-size: 11px; }}
.info-item span {{ font-weight: 600; }}
table {{ width: 100%; border-collapse: collapse; margin-bottom: 16px; }}
th, td {{ padding: 8px 12px; text-align: left; border-bottom: 1px solid #E2E8F0; font-size: 13px; }}
th {{ background: #F7FAFC; font-weight: 600; color: #4A5568; }}
.total-row td {{ font-weight: 700; border-top: 2px solid #1a365d; }}
.net-pay {{ text-align: center; background: #EBF8FF; padding: 16px; border-radius: 8px; margin-top: 16px; }}
.net-pay h2 {{ margin: 0; color: #1a365d; }}
.footer {{ text-align: center; margin-top: 32px; font-size: 11px; color: #999; }}
@media print {{ body {{ margin: 20px; }} }}
</style></head><body>
<div class="header">
<h1>NISHKA JEWELLERY</h1>
<p>Payslip for {month_name} {ps['year']}</p>
</div>
<div class="info-grid">
<div class="info-item"><label>Employee ID</label><span>{ps['employee_id']}</span></div>
<div class="info-item"><label>Name</label><span>{ps['employee_name']}</span></div>
<div class="info-item"><label>Designation</label><span>{ps.get('designation', '-')}</span></div>
<div class="info-item"><label>Branch</label><span>{ps.get('branch_id', '-')}</span></div>
<div class="info-item"><label>Days Present</label><span>{ps['present_days']}</span></div>
<div class="info-item"><label>Leave Days</label><span>{ps['leave_days']}</span></div>
<div class="info-item"><label>Overtime Hours</label><span>{ps.get('overtime_hours', 0)}</span></div>
<div class="info-item"><label>Holidays Worked</label><span>{ps.get('holidays_worked', 0)}</span></div>
</div>
<h3 style="color:#2D3748">Earnings</h3>
<table>
<tr><th>Component</th><th style="text-align:right">Amount ({ps['currency']})</th></tr>"""
    for e in ps.get("earnings", []):
        html += f'<tr><td>{e["name"]}</td><td style="text-align:right">{e["amount"]:,.2f}</td></tr>'
    html += f'<tr class="total-row"><td>Total Earnings</td><td style="text-align:right">{ps["total_earnings"]:,.2f}</td></tr></table>'

    if ps.get("deductions"):
        html += '<h3 style="color:#2D3748">Deductions</h3><table><tr><th>Description</th><th style="text-align:right">Amount ({0})</th></tr>'.format(ps['currency'])
        for d in ps["deductions"]:
            extra = f' ({d["days"]} days)' if "days" in d else ""
            html += f'<tr><td>{d["name"]}{extra}</td><td style="text-align:right">{d["amount"]:,.2f}</td></tr>'
        html += f'<tr class="total-row"><td>Total Deductions</td><td style="text-align:right">{ps["total_deductions"]:,.2f}</td></tr></table>'

    html += f"""
<div class="net-pay">
<h2>Net Pay: {ps['currency']} {ps['net_pay']:,.2f}</h2>
{('<p style="color:#B45309;margin:6px 0 0">On hold — ' + (ps.get('hold') or {}).get('reason', '') + '</p>') if (ps.get('hold') or {}).get('on') else ''}
{''.join(f'<p style="color:#2E7D32;margin:6px 0 0">+ Held salary of {calendar.month_name[h["month"]]} {h["year"]} paid with this salary: {ps["currency"]} {h["net_pay"]:,.2f}</p>' for h in ps.get('held_release') or [])}
</div>
<div class="footer">
<p>This is a system-generated payslip. | Payslip ID: {ps['payslip_id']}</p>
</div>
</body></html>"""

    return StreamingResponse(
        io.BytesIO(html.encode('utf-8')),
        media_type="text/html",
        headers={"Content-Disposition": f"attachment; filename=payslip_{ps['employee_id']}_{ps['month']:02d}_{ps['year']}.html"}
    )


# ============ PAYROLL DASHBOARD STATS ============

@router.get("/dashboard")
async def payroll_dashboard(request: Request, year: Optional[int] = None):
    """Get payroll dashboard statistics"""
    await _salary_need(request, "view")
    yr = year or datetime.now(timezone.utc).year

    runs = await db.payroll_runs.find({"year": yr}, {"_id": 0}).sort("month", 1).to_list(12)
    total_salary_count = await db.employee_salaries.count_documents({})
    active_advances = await db.advances.count_documents({"status": "active"})
    total_advance_balance = 0
    advs = await db.advances.find({"status": "active"}, {"_id": 0, "remaining_balance": 1}).to_list(500)
    total_advance_balance = sum(a.get("remaining_balance", 0) for a in advs)

    return {
        "year": yr,
        "payroll_runs": runs,
        "employees_with_salary": total_salary_count,
        "active_advances": active_advances,
        "total_outstanding_advances": round(total_advance_balance, 2)
    }


# ============ PAYROLL ANALYTICS ============

@router.get("/analytics")
async def payroll_analytics(request: Request, year: Optional[int] = None):
    """
    Comprehensive payroll analytics for dashboard charts:
    - Monthly salary trends (gross, deductions, net per month)
    - Department/branch-wise cost breakdown
    - Overtime patterns per month
    """
    await _salary_need(request, "view")
    yr = year or datetime.now(timezone.utc).year

    # 1. Monthly salary trends from payroll_runs
    runs = await db.payroll_runs.find({"year": yr}, {"_id": 0}).sort("month", 1).to_list(12)
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    monthly_trends = []
    for m in range(1, 13):
        run = next((r for r in runs if r.get("month") == m), None)
        monthly_trends.append({
            "month": m,
            "month_name": month_names[m - 1],
            "total_gross": round(run.get("total_gross", 0), 2) if run else 0,
            "total_deductions": round(run.get("total_deductions", 0), 2) if run else 0,
            "total_net": round(run.get("total_net", 0), 2) if run else 0,
            "employee_count": run.get("employee_count", 0) if run else 0,
            "status": run.get("status", "not_generated") if run else "not_generated"
        })

    # 2. Department/branch-wise cost breakdown from payslips
    all_payslips = await db.payslips.find({"year": yr}, {"_id": 0}).to_list(10000)
    branch_costs = {}
    for ps in all_payslips:
        branch = ps.get("branch_id") or "Unassigned"
        if branch not in branch_costs:
            branch_costs[branch] = {"gross": 0, "net": 0, "count": 0, "overtime_cost": 0}
        branch_costs[branch]["gross"] += ps.get("gross_salary", 0)
        branch_costs[branch]["net"] += ps.get("net_pay", 0)
        branch_costs[branch]["count"] += 1
        for e in ps.get("earnings", []):
            if e.get("name") == "Overtime":
                branch_costs[branch]["overtime_cost"] += e.get("amount", 0)

    department_breakdown = []
    for branch, data in sorted(branch_costs.items()):
        department_breakdown.append({
            "branch": branch,
            "total_gross": round(data["gross"], 2),
            "total_net": round(data["net"], 2),
            "employee_payslips": data["count"],
            "overtime_cost": round(data["overtime_cost"], 2)
        })

    # 3. Overtime patterns per month
    overtime_patterns = []
    for m in range(1, 13):
        month_payslips = [ps for ps in all_payslips if ps.get("month") == m]
        total_ot_hours = sum(ps.get("overtime_hours", 0) for ps in month_payslips)
        total_ot_cost = 0
        for ps in month_payslips:
            for e in ps.get("earnings", []):
                if e.get("name") == "Overtime":
                    total_ot_cost += e.get("amount", 0)
        employees_with_ot = sum(1 for ps in month_payslips if ps.get("overtime_hours", 0) > 0)
        overtime_patterns.append({
            "month": m,
            "month_name": month_names[m - 1],
            "total_hours": round(total_ot_hours, 2),
            "total_cost": round(total_ot_cost, 2),
            "employees_with_overtime": employees_with_ot
        })

    # 4. Summary stats
    total_annual_gross = sum(t["total_gross"] for t in monthly_trends)
    total_annual_net = sum(t["total_net"] for t in monthly_trends)
    total_annual_deductions = sum(t["total_deductions"] for t in monthly_trends)
    months_processed = sum(1 for t in monthly_trends if t["status"] != "not_generated")
    avg_monthly_cost = round(total_annual_net / months_processed, 2) if months_processed > 0 else 0

    # 5. Year-over-year comparison
    prev_year = yr - 1
    prev_runs = await db.payroll_runs.find({"year": prev_year}, {"_id": 0}).to_list(12)
    prev_total_net = sum(r.get("total_net", 0) for r in prev_runs)
    yoy_change = round(((total_annual_net - prev_total_net) / prev_total_net * 100), 1) if prev_total_net > 0 else 0

    return {
        "year": yr,
        "summary": {
            "total_annual_gross": round(total_annual_gross, 2),
            "total_annual_net": round(total_annual_net, 2),
            "total_annual_deductions": round(total_annual_deductions, 2),
            "months_processed": months_processed,
            "avg_monthly_cost": avg_monthly_cost,
            "yoy_change_pct": yoy_change,
            "prev_year_total": round(prev_total_net, 2)
        },
        "monthly_trends": monthly_trends,
        "department_breakdown": department_breakdown,
        "overtime_patterns": overtime_patterns
    }


# ============ PAYROLL REMINDERS & NOTIFICATIONS ============

@router.get("/reminders")
async def get_payroll_reminders(request: Request):
    """
    Check and return payroll reminders/escalations:
    - 25th+ of month: Remind HR to generate payroll if not done
    - Draft payroll pending >2 days: Escalate to Finance
    - Finance-approved pending >2 days: Escalate to COO
    """
    await _salary_need(request, "view")
    now = datetime.now(timezone.utc)
    current_month = now.month
    current_year = now.year
    current_day = now.day
    run_key = f"PAY-{current_year}{current_month:02d}"
    month_name = calendar.month_name[current_month]

    reminders = []

    # Check current month payroll status
    current_run = await db.payroll_runs.find_one({"run_key": run_key}, {"_id": 0})

    # 1. HR Reminder: 25th+ and no payroll generated
    if current_day >= 25 and not current_run:
        salary_count = await db.employee_salaries.count_documents({})
        if salary_count > 0:
            reminders.append({
                "type": "hr_generate",
                "severity": "high" if current_day >= 28 else "medium",
                "target_role": "hr",
                "title": f"Generate {month_name} Payroll",
                "message": f"Payroll for {month_name} {current_year} has not been generated yet. {salary_count} employees are awaiting salary processing.",
                "action": "Navigate to Payroll Processing and generate payroll.",
                "days_overdue": current_day - 25
            })

    # 2. pt.527 — waiting at an approval step for 2+ days
    if current_run and current_run.get("status") == "pending":
        try:
            since = (current_run.get("history") or [{}])[-1].get("at") or current_run.get("submitted_at") or ""
            days_pending = (now - datetime.fromisoformat(since.replace('Z', '+00:00'))).days
        except (ValueError, TypeError):
            days_pending = 0
        if days_pending >= 2:
            reminders.append({"type": "approval_pending", "severity": "high" if days_pending >= 4 else "medium", "target_role": "approver",
                              "title": f"Approve {month_name} Payroll", "message": f"Payroll for {month_name} {current_year} has been waiting {days_pending} days for {current_run.get('step_label')}.",
                              "action": "Navigate to Payroll Processing and approve.", "days_pending": days_pending, "run_id": current_run.get("run_id")})

    # 4. Also check previous month if still not finalized
    prev_month = current_month - 1
    prev_year = current_year
    if prev_month == 0:
        prev_month = 12
        prev_year -= 1
    prev_key = f"PAY-{prev_year}{prev_month:02d}"
    prev_run = await db.payroll_runs.find_one({"run_key": prev_key}, {"_id": 0})
    prev_month_name = calendar.month_name[prev_month]

    if prev_run and prev_run.get("status") not in list(_flow.FINAL) + [None]:
        reminders.append({
            "type": "overdue",
            "severity": "critical",
            "target_role": "all",
            "title": f"{prev_month_name} Payroll Still Pending!",
            "message": f"Previous month ({prev_month_name} {prev_year}) payroll is still in '{prev_run.get('status')}' status. This needs immediate attention.",
            "action": "Complete the approval workflow immediately.",
            "run_id": prev_run.get("run_id")
        })
    elif not prev_run and current_day >= 5:
        salary_count = await db.employee_salaries.count_documents({})
        if salary_count > 0:
            reminders.append({
                "type": "overdue",
                "severity": "critical",
                "target_role": "hr",
                "title": f"{prev_month_name} Payroll Missing!",
                "message": f"Payroll for {prev_month_name} {prev_year} was never generated. {salary_count} employees may not have received salary.",
                "action": "Generate and process the payroll immediately."
            })

    # 5. Advance installment reminders
    active_advances = await db.advances.count_documents({"status": "active"})
    if active_advances > 0 and current_run and current_run.get("status") in _flow.FINAL:
        pass  # Already deducted when the payroll became final
    elif active_advances > 0 and not current_run:
        total_installments = 0
        advs = await db.advances.find({"status": "active"}, {"_id": 0, "monthly_installment": 1}).to_list(500)
        total_installments = sum(a.get("monthly_installment", 0) for a in advs)
        if total_installments > 0:
            reminders.append({
                "type": "advance_reminder",
                "severity": "low",
                "target_role": "hr",
                "title": "Pending Advance Deductions",
                "message": f"{active_advances} active advance(s) with total monthly installment of AED {total_installments:,.0f} will be auto-deducted when payroll is generated.",
                "action": "Ensure payroll is generated to process advance deductions."
            })

    # Current month payroll status summary
    status_info = None
    if current_run:
        status_info = {
            "run_id": current_run.get("run_id"),
            "status": current_run.get("status"),
            "employee_count": current_run.get("employee_count"),
            "total_net": current_run.get("total_net"),
            "currency": current_run.get("currency", "AED")
        }

    return {
        "month": current_month,
        "year": current_year,
        "month_name": month_name,
        "reminders": reminders,
        "reminder_count": len(reminders),
        "current_payroll": status_info
    }
