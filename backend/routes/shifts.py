"""
Shift Master, Weekly Off Rules, Holiday Master, Leave Accrual Rules, and Roster Management.
All configurable via admin portal (Rule Master pattern).
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List, Literal, Dict, Any
from datetime import datetime, timezone, timedelta
from database import db
import uuid
import calendar

router = APIRouter(prefix="/api", tags=["Shifts & Roster"])


# ============ PYDANTIC MODELS ============

class ShiftCreate(BaseModel):
    name: str
    shift_type: Literal["split", "continuous", "direct"]
    slots: List[Dict[str, str]]  # [{"start": "10:00", "end": "14:00"}, {"start": "17:00", "end": "23:00"}]
    break_minutes: int = 0
    description: Optional[str] = None
    is_active: bool = True
    stores: List[str] = []   # pt.560 — empty = every store without its own shift list
    order: int = 0

class ShiftUpdate(BaseModel):
    name: Optional[str] = None
    shift_type: Optional[str] = None
    slots: Optional[List[Dict[str, str]]] = None
    break_minutes: Optional[int] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    stores: Optional[List[str]] = None
    order: Optional[int] = None

class WeeklyOffRuleCreate(BaseModel):
    name: str
    applies_to: Literal["ho", "retail", "custom"]
    fixed_day: Optional[str] = None  # e.g. "sunday" for HO
    rotating: bool = False  # True for retail (1 day/week via roster)
    description: Optional[str] = None
    is_active: bool = True

class WeeklyOffRuleUpdate(BaseModel):
    name: Optional[str] = None
    applies_to: Optional[str] = None
    fixed_day: Optional[str] = None
    rotating: Optional[bool] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

class LeaveAccrualRuleCreate(BaseModel):
    name: str
    leave_type: Literal["annual", "sick", "emergency"]
    accrual_days: float = 2.5  # days per month
    min_working_days: int = 24  # minimum days for full accrual
    proportional: bool = True  # proportional if less than min_working_days
    credit_timing: Literal["start", "end"] = "start"  # credited at start or end of month
    description: Optional[str] = None
    is_active: bool = True

class LeaveAccrualRuleUpdate(BaseModel):
    name: Optional[str] = None
    leave_type: Optional[str] = None
    accrual_days: Optional[float] = None
    min_working_days: Optional[int] = None
    proportional: Optional[bool] = None
    credit_timing: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

class HolidayCreate(BaseModel):
    name: str
    date: str  # YYYY-MM-DD
    holiday_type: Literal["national", "public", "religious", "company"]
    compensation: Literal["leave", "payment"] = "leave"  # default compensation
    description: Optional[str] = None
    is_active: bool = True

class HolidayUpdate(BaseModel):
    name: Optional[str] = None
    date: Optional[str] = None
    holiday_type: Optional[str] = None
    compensation: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

class RosterAssignment(BaseModel):
    employee_id: str
    year: int
    month: int
    shift_id: str
    weekly_off_day: Optional[str] = None  # "sunday", "monday", etc.
    assigned_by: str
    notes: Optional[str] = None

class BulkRosterAssignment(BaseModel):
    employee_ids: List[str]
    year: int
    month: int
    shift_id: str
    weekly_off_day: Optional[str] = None
    assigned_by: str

class HolidayCompensationUpdate(BaseModel):
    employee_id: str
    holiday_id: str
    compensation_type: Literal["leave", "payment"]
    updated_by: str


# ============ SHIFT MASTER ENDPOINTS ============

@router.get("/shifts")
async def list_shifts(is_active: Optional[bool] = None):
    """List all shifts"""
    query = {}
    if is_active is not None:
        query["is_active"] = is_active
    shifts = await db.shifts.find(query, {"_id": 0}).sort("name", 1).to_list(100)
    return shifts


@router.get("/shifts/stores")
async def shift_stores():
    """pt.560 — the duty-roster stores (for the store picker on the Shift Master)."""
    from routes.duty_roster import _all_stores, get_settings as _settings
    return {"stores": await _all_stores(await _settings())}


def _clean_stores(stores: Optional[List[str]]) -> List[str]:
    from helpers.branch_scope import normalize_branch
    return sorted({normalize_branch(s) for s in stores or [] if str(s or "").strip()})


@router.get("/shifts/{shift_id}")
async def get_shift(shift_id: str):
    """Get a single shift by ID"""
    shift = await db.shifts.find_one({"shift_id": shift_id}, {"_id": 0})
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")
    return shift


@router.post("/shifts")
async def create_shift(data: ShiftCreate):
    """Create a new shift"""
    import re
    existing = await db.shifts.find_one({"name": {"$regex": f"^{re.escape(data.name.strip())}$", "$options": "i"}})
    if existing:
        raise HTTPException(status_code=400, detail=f"Shift '{data.name}' already exists")

    now = datetime.now(timezone.utc)
    shift = {
        "shift_id": f"SH-{uuid.uuid4().hex[:8].upper()}",
        "name": data.name.strip().upper(),
        "shift_type": data.shift_type,
        "slots": data.slots,
        "break_minutes": data.break_minutes,
        "description": data.description,
        "is_active": data.is_active,
        "stores": _clean_stores(data.stores),
        "order": data.order,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat()
    }
    await db.shifts.insert_one(shift)
    shift.pop("_id", None)
    return shift


@router.put("/shifts/{shift_id}")
async def update_shift(shift_id: str, data: ShiftUpdate):
    """Update a shift"""
    existing = await db.shifts.find_one({"shift_id": shift_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Shift not found")

    update = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            if field == "name":
                update[field] = value.strip().upper()
            elif field == "stores":   # pt.560
                update[field] = _clean_stores(value)
            else:
                update[field] = value
    update["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.shifts.update_one({"shift_id": shift_id}, {"$set": update})
    updated = await db.shifts.find_one({"shift_id": shift_id}, {"_id": 0})
    return updated


@router.delete("/shifts/{shift_id}")
async def delete_shift(shift_id: str):
    """Delete a shift"""
    result = await db.shifts.delete_one({"shift_id": shift_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Shift not found")
    return {"success": True, "message": "Shift deleted"}


# ============ WEEKLY OFF RULES ENDPOINTS ============

@router.get("/weekly-off-rules")
async def list_weekly_off_rules(is_active: Optional[bool] = None):
    """List all weekly off rules"""
    query = {}
    if is_active is not None:
        query["is_active"] = is_active
    rules = await db.weekly_off_rules.find(query, {"_id": 0}).sort("name", 1).to_list(100)
    return rules


@router.post("/weekly-off-rules")
async def create_weekly_off_rule(data: WeeklyOffRuleCreate):
    """Create a weekly off rule"""
    now = datetime.now(timezone.utc)
    rule = {
        "rule_id": f"WOR-{uuid.uuid4().hex[:8].upper()}",
        "name": data.name.strip().upper(),
        "applies_to": data.applies_to,
        "fixed_day": data.fixed_day.lower() if data.fixed_day else None,
        "rotating": data.rotating,
        "description": data.description,
        "is_active": data.is_active,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat()
    }
    await db.weekly_off_rules.insert_one(rule)
    rule.pop("_id", None)
    return rule


@router.put("/weekly-off-rules/{rule_id}")
async def update_weekly_off_rule(rule_id: str, data: WeeklyOffRuleUpdate):
    """Update a weekly off rule"""
    existing = await db.weekly_off_rules.find_one({"rule_id": rule_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Rule not found")

    update = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            if field == "name":
                update[field] = value.strip().upper()
            elif field == "fixed_day":
                update[field] = value.lower()
            else:
                update[field] = value
    update["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.weekly_off_rules.update_one({"rule_id": rule_id}, {"$set": update})
    updated = await db.weekly_off_rules.find_one({"rule_id": rule_id}, {"_id": 0})
    return updated


@router.delete("/weekly-off-rules/{rule_id}")
async def delete_weekly_off_rule(rule_id: str):
    """Delete a weekly off rule"""
    result = await db.weekly_off_rules.delete_one({"rule_id": rule_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"success": True, "message": "Weekly off rule deleted"}


# ============ LEAVE ACCRUAL RULES ENDPOINTS ============

@router.get("/leave-accrual-rules")
async def list_leave_accrual_rules(is_active: Optional[bool] = None):
    """List all leave accrual rules"""
    query = {}
    if is_active is not None:
        query["is_active"] = is_active
    rules = await db.leave_accrual_rules.find(query, {"_id": 0}).sort("leave_type", 1).to_list(100)
    return rules


@router.post("/leave-accrual-rules")
async def create_leave_accrual_rule(data: LeaveAccrualRuleCreate):
    """Create a leave accrual rule"""
    now = datetime.now(timezone.utc)
    rule = {
        "rule_id": f"LAR-{uuid.uuid4().hex[:8].upper()}",
        "name": data.name.strip().upper(),
        "leave_type": data.leave_type,
        "accrual_days": data.accrual_days,
        "min_working_days": data.min_working_days,
        "proportional": data.proportional,
        "credit_timing": data.credit_timing,
        "description": data.description,
        "is_active": data.is_active,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat()
    }
    await db.leave_accrual_rules.insert_one(rule)
    rule.pop("_id", None)
    return rule


@router.put("/leave-accrual-rules/{rule_id}")
async def update_leave_accrual_rule(rule_id: str, data: LeaveAccrualRuleUpdate):
    """Update a leave accrual rule"""
    existing = await db.leave_accrual_rules.find_one({"rule_id": rule_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Rule not found")

    update = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            if field == "name":
                update[field] = value.strip().upper()
            else:
                update[field] = value
    update["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.leave_accrual_rules.update_one({"rule_id": rule_id}, {"$set": update})
    updated = await db.leave_accrual_rules.find_one({"rule_id": rule_id}, {"_id": 0})
    return updated


@router.delete("/leave-accrual-rules/{rule_id}")
async def delete_leave_accrual_rule(rule_id: str):
    """Delete a leave accrual rule"""
    result = await db.leave_accrual_rules.delete_one({"rule_id": rule_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"success": True, "message": "Leave accrual rule deleted"}


# ============ HOLIDAY MASTER ENDPOINTS ============

@router.get("/holidays")
async def list_holidays(year: Optional[int] = None, is_active: Optional[bool] = None):
    """List all holidays, optionally filtered by year"""
    query = {}
    if is_active is not None:
        query["is_active"] = is_active
    if year:
        query["date"] = {"$regex": f"^{year}"}
    holidays = await db.holidays.find(query, {"_id": 0}).sort("date", 1).to_list(200)
    return holidays


@router.post("/holidays")
async def create_holiday(data: HolidayCreate):
    """Create a new holiday"""
    # Validate date
    try:
        datetime.strptime(data.date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

    existing = await db.holidays.find_one({"date": data.date, "name": {"$regex": f"^{data.name}$", "$options": "i"}})
    if existing:
        raise HTTPException(status_code=400, detail=f"Holiday '{data.name}' already exists for {data.date}")

    now = datetime.now(timezone.utc)
    holiday = {
        "holiday_id": f"HOL-{uuid.uuid4().hex[:8].upper()}",
        "name": data.name.strip().upper(),
        "date": data.date,
        "holiday_type": data.holiday_type,
        "compensation": data.compensation,
        "description": data.description,
        "is_active": data.is_active,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat()
    }
    await db.holidays.insert_one(holiday)
    holiday.pop("_id", None)
    return holiday


@router.put("/holidays/{holiday_id}")
async def update_holiday(holiday_id: str, data: HolidayUpdate):
    """Update a holiday"""
    existing = await db.holidays.find_one({"holiday_id": holiday_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Holiday not found")

    update = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            if field == "name":
                update[field] = value.strip().upper()
            else:
                update[field] = value
    update["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.holidays.update_one({"holiday_id": holiday_id}, {"$set": update})
    updated = await db.holidays.find_one({"holiday_id": holiday_id}, {"_id": 0})
    return updated


@router.delete("/holidays/{holiday_id}")
async def delete_holiday(holiday_id: str):
    """Delete a holiday"""
    result = await db.holidays.delete_one({"holiday_id": holiday_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Holiday not found")
    return {"success": True, "message": "Holiday deleted"}


# ============ ROSTER MANAGEMENT ENDPOINTS ============

@router.get("/roster")
async def list_roster(
    year: int = Query(...),
    month: int = Query(...),
    branch_id: Optional[str] = None,
    employee_id: Optional[str] = None
):
    """Get roster for a month. Optionally filter by branch or employee."""
    query = {"year": year, "month": month}
    if branch_id:
        query["branch_id"] = branch_id
    if employee_id:
        query["employee_id"] = employee_id

    roster = await db.roster.find(query, {"_id": 0}).sort("employee_id", 1).to_list(500)

    # Enrich with employee name and shift name
    for entry in roster:
        emp = await db.users.find_one({"employee_id": entry["employee_id"]}, {"_id": 0, "name": 1, "designation": 1, "branch_id": 1})
        if emp:
            entry["employee_name"] = emp.get("name", "")
            entry["designation"] = emp.get("designation", "")
            entry["branch_id"] = emp.get("branch_id", entry.get("branch_id", ""))
        shift = await db.shifts.find_one({"shift_id": entry["shift_id"]}, {"_id": 0, "name": 1, "shift_type": 1})
        if shift:
            entry["shift_name"] = shift.get("name", "")
            entry["shift_type"] = shift.get("shift_type", "")

    return roster


@router.post("/roster")
async def assign_roster(data: RosterAssignment):
    """Assign or update a roster entry for an employee"""
    now = datetime.now(timezone.utc)

    # Verify employee exists
    emp = await db.users.find_one({"employee_id": data.employee_id}, {"_id": 0, "branch_id": 1})
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Verify shift exists
    shift = await db.shifts.find_one({"shift_id": data.shift_id})
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")

    # Upsert roster entry
    roster_id = f"RST-{data.year}{data.month:02d}-{data.employee_id}"
    entry = {
        "roster_id": roster_id,
        "employee_id": data.employee_id,
        "branch_id": emp.get("branch_id", ""),
        "year": data.year,
        "month": data.month,
        "shift_id": data.shift_id,
        "weekly_off_day": data.weekly_off_day.lower() if data.weekly_off_day else None,
        "assigned_by": data.assigned_by,
        "notes": data.notes,
        "updated_at": now.isoformat()
    }

    existing = await db.roster.find_one({"roster_id": roster_id})
    if existing:
        await db.roster.update_one({"roster_id": roster_id}, {"$set": entry})
    else:
        entry["created_at"] = now.isoformat()
        await db.roster.insert_one(entry)
        entry.pop("_id", None)

    return {"message": "Roster assigned successfully", "roster_id": roster_id}


@router.post("/roster/bulk")
async def bulk_assign_roster(data: BulkRosterAssignment):
    """Assign shift and weekly off to multiple employees at once"""
    now = datetime.now(timezone.utc)

    # Verify shift exists
    shift = await db.shifts.find_one({"shift_id": data.shift_id})
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")

    assigned_count = 0
    for emp_id in data.employee_ids:
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0, "branch_id": 1})
        if not emp:
            continue

        roster_id = f"RST-{data.year}{data.month:02d}-{emp_id}"
        entry = {
            "roster_id": roster_id,
            "employee_id": emp_id,
            "branch_id": emp.get("branch_id", ""),
            "year": data.year,
            "month": data.month,
            "shift_id": data.shift_id,
            "weekly_off_day": data.weekly_off_day.lower() if data.weekly_off_day else None,
            "assigned_by": data.assigned_by,
            "updated_at": now.isoformat()
        }

        existing = await db.roster.find_one({"roster_id": roster_id})
        if existing:
            await db.roster.update_one({"roster_id": roster_id}, {"$set": entry})
        else:
            entry["created_at"] = now.isoformat()
            await db.roster.insert_one(entry)

        assigned_count += 1

    return {"message": f"Roster assigned to {assigned_count} employees", "count": assigned_count}


@router.delete("/roster/{roster_id}")
async def delete_roster(roster_id: str):
    """Delete a roster entry"""
    result = await db.roster.delete_one({"roster_id": roster_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Roster entry not found")
    return {"success": True, "message": "Roster entry deleted"}


# ============ HOLIDAY COMPENSATION TRACKING ============

@router.post("/holiday-compensation")
async def update_holiday_compensation(data: HolidayCompensationUpdate):
    """HR can override default holiday compensation (leave vs payment) for an employee"""
    # Verify holiday exists
    holiday = await db.holidays.find_one({"holiday_id": data.holiday_id})
    if not holiday:
        raise HTTPException(status_code=404, detail="Holiday not found")

    now = datetime.now(timezone.utc)
    comp_id = f"HC-{data.holiday_id}-{data.employee_id}"

    entry = {
        "comp_id": comp_id,
        "employee_id": data.employee_id,
        "holiday_id": data.holiday_id,
        "holiday_date": holiday.get("date"),
        "holiday_name": holiday.get("name"),
        "compensation_type": data.compensation_type,
        "updated_by": data.updated_by,
        "updated_at": now.isoformat()
    }

    existing = await db.holiday_compensations.find_one({"comp_id": comp_id})
    if existing:
        await db.holiday_compensations.update_one({"comp_id": comp_id}, {"$set": entry})
    else:
        entry["created_at"] = now.isoformat()
        await db.holiday_compensations.insert_one(entry)

    entry.pop("_id", None)
    return {"message": "Compensation updated", **entry}


@router.get("/holiday-compensation")
async def list_holiday_compensations(
    employee_id: Optional[str] = None,
    holiday_id: Optional[str] = None
):
    """List holiday compensation overrides"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if holiday_id:
        query["holiday_id"] = holiday_id
    results = await db.holiday_compensations.find(query, {"_id": 0}).to_list(500)
    return results


# ============ DIRECT SHIFT BONUS RULE ============

@router.get("/direct-shift-bonus/{employee_id}")
async def check_direct_shift_bonus(employee_id: str, month: int = Query(...), year: int = Query(...)):
    """Check if employee qualifies for direct shift bonus (2+ direct days = 1 extra leave)"""
    # Get roster for the month
    roster = await db.roster.find_one({
        "employee_id": employee_id,
        "year": year,
        "month": month
    })

    if not roster:
        return {"eligible": False, "direct_shift_days": 0, "message": "No roster found"}

    shift = await db.shifts.find_one({"shift_id": roster.get("shift_id")}, {"_id": 0})

    # Count attendance days where employee worked a direct shift
    # For simplicity, if assigned to a direct shift for the month, count attendance days
    if not shift or shift.get("shift_type") != "direct":
        return {"eligible": False, "direct_shift_days": 0, "message": "Not on direct shift"}

    # Count present days for that month
    start_date = f"{year}-{month:02d}-01"
    if month == 12:
        end_date = f"{year + 1}-01-01"
    else:
        end_date = f"{year}-{month + 1:02d}-01"

    count = await db.attendance.count_documents({
        "employee_id": employee_id,
        "date": {"$gte": start_date, "$lt": end_date},
        "status": "present"
    })

    eligible = count >= 2
    return {
        "eligible": eligible,
        "direct_shift_days": count,
        "bonus_leave_days": 1 if eligible else 0,
        "message": f"{'Eligible' if eligible else 'Not eligible'} - {count} direct shift day(s) worked"
    }


# ============ LEAVE ACCRUAL CALCULATION ============

@router.get("/leave-accrual/calculate/{employee_id}")
async def calculate_leave_accrual(employee_id: str, month: int = Query(...), year: int = Query(...)):
    """Calculate leave accrual for an employee for a given month based on active rules"""
    # Get active accrual rules
    rules = await db.leave_accrual_rules.find({"is_active": True}, {"_id": 0}).to_list(50)

    if not rules:
        return {"employee_id": employee_id, "month": month, "year": year, "accruals": [], "message": "No active accrual rules"}

    # Count working days in the month
    start_date = f"{year}-{month:02d}-01"
    if month == 12:
        end_date = f"{year + 1}-01-01"
    else:
        end_date = f"{year}-{month + 1:02d}-01"

    present_days = await db.attendance.count_documents({
        "employee_id": employee_id,
        "date": {"$gte": start_date, "$lt": end_date},
        "status": "present"
    })

    accruals = []
    for rule in rules:
        min_days = rule.get("min_working_days", 24)
        accrual_days = rule.get("accrual_days", 2.5)
        proportional = rule.get("proportional", True)

        if present_days >= min_days:
            earned = accrual_days
        elif proportional and min_days > 0:
            earned = round((present_days / min_days) * accrual_days, 2)
        else:
            earned = 0

        accruals.append({
            "leave_type": rule.get("leave_type"),
            "rule_name": rule.get("name"),
            "accrual_days": accrual_days,
            "earned_days": earned,
            "working_days": present_days,
            "min_required": min_days,
            "proportional": proportional
        })

    # Check direct shift bonus
    roster = await db.roster.find_one({"employee_id": employee_id, "year": year, "month": month})
    direct_bonus = 0
    if roster:
        shift = await db.shifts.find_one({"shift_id": roster.get("shift_id")}, {"_id": 0})
        if shift and shift.get("shift_type") == "direct" and present_days >= 2:
            direct_bonus = 1

    return {
        "employee_id": employee_id,
        "month": month,
        "year": year,
        "working_days": present_days,
        "accruals": accruals,
        "direct_shift_bonus": direct_bonus,
        "total_bonus_days": direct_bonus
    }


# ============ SEED DEFAULT DATA ============

@router.post("/shifts/seed")
async def seed_shift_data():
    """Seed default shifts, weekly off rules, and leave accrual rules"""
    now = datetime.now(timezone.utc).isoformat()
    seeded = {"shifts": 0, "weekly_off_rules": 0, "leave_accrual_rules": 0}

    # Default shifts
    default_shifts = [
        {
            "shift_id": "SH-MORNING",
            "name": "MORNING SPLIT SHIFT",
            "shift_type": "split",
            "slots": [{"start": "10:00", "end": "14:00"}, {"start": "17:00", "end": "23:00"}],
            "break_minutes": 180,
            "description": "Split shift: 10AM-2PM then 5PM-11PM with 3hr break",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        },
        {
            "shift_id": "SH-AFTERNOON",
            "name": "AFTERNOON SHIFT",
            "shift_type": "continuous",
            "slots": [{"start": "14:00", "end": "23:00"}],
            "break_minutes": 0,
            "description": "Continuous shift: 2PM-11PM",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        },
        {
            "shift_id": "SH-DIRECT",
            "name": "DIRECT FULL DAY SHIFT",
            "shift_type": "direct",
            "slots": [{"start": "10:00", "end": "23:00"}],
            "break_minutes": 60,
            "description": "Full day: 10AM-11PM with 1hr lunch. 2+ days/month = 1 extra leave day",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }
    ]

    for shift in default_shifts:
        existing = await db.shifts.find_one({"shift_id": shift["shift_id"]})
        if not existing:
            await db.shifts.insert_one(shift)
            seeded["shifts"] += 1

    # Default weekly off rules
    default_rules = [
        {
            "rule_id": "WOR-HO",
            "name": "HO WEEKLY OFF",
            "applies_to": "ho",
            "fixed_day": "sunday",
            "rotating": False,
            "description": "Head Office team: Sunday is fixed weekly off",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        },
        {
            "rule_id": "WOR-RETAIL",
            "name": "RETAIL WEEKLY OFF",
            "applies_to": "retail",
            "fixed_day": None,
            "rotating": True,
            "description": "Retail employees: 1 day off per week assigned via roster",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }
    ]

    for rule in default_rules:
        existing = await db.weekly_off_rules.find_one({"rule_id": rule["rule_id"]})
        if not existing:
            await db.weekly_off_rules.insert_one(rule)
            seeded["weekly_off_rules"] += 1

    # Default leave accrual rules
    default_accrual = [
        {
            "rule_id": "LAR-ANNUAL",
            "name": "ANNUAL LEAVE ACCRUAL",
            "leave_type": "annual",
            "accrual_days": 2.5,
            "min_working_days": 24,
            "proportional": True,
            "credit_timing": "start",
            "description": "2.5 days/month credited at start. Proportional if <24 working days.",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        },
        {
            "rule_id": "LAR-SICK",
            "name": "SICK LEAVE ACCRUAL",
            "leave_type": "sick",
            "accrual_days": 2.5,
            "min_working_days": 24,
            "proportional": True,
            "credit_timing": "start",
            "description": "2.5 days/month credited at start. Proportional if <24 working days.",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        },
        {
            "rule_id": "LAR-EMERGENCY",
            "name": "EMERGENCY LEAVE ACCRUAL",
            "leave_type": "emergency",
            "accrual_days": 2.5,
            "min_working_days": 24,
            "proportional": True,
            "credit_timing": "start",
            "description": "2.5 days/month credited at start. Proportional if <24 working days.",
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }
    ]

    for rule in default_accrual:
        existing = await db.leave_accrual_rules.find_one({"rule_id": rule["rule_id"]})
        if not existing:
            await db.leave_accrual_rules.insert_one(rule)
            seeded["leave_accrual_rules"] += 1

    return {"success": True, "message": "Default data seeded", "seeded": seeded}


# ============ MONTHLY LEAVE ACCRUAL AUTO-RUN ============

@router.post("/leave-accrual/run-monthly")
async def run_monthly_accrual(
    target_month: Optional[int] = None,
    target_year: Optional[int] = None,
    triggered_by: str = "system"
):
    """
    Run monthly leave accrual for ALL active employees.
    Credits leave balances based on active accrual rules.
    Idempotent: won't double-credit for same month.
    """
    now = datetime.now(timezone.utc)
    month = target_month or now.month
    year = target_year or now.year

    # Get active accrual rules
    rules = await db.leave_accrual_rules.find({"is_active": True}, {"_id": 0}).to_list(50)
    if not rules:
        return {"success": False, "message": "No active accrual rules found", "processed": 0}

    # Get all active employees
    employees = await db.users.find(
        {"status": {"$ne": "inactive"}},
        {"_id": 0, "employee_id": 1, "name": 1}
    ).to_list(5000)

    processed = 0
    skipped = 0
    credited = []

    for emp in employees:
        emp_id = emp["employee_id"]
        accrual_key = f"ACCR-{year}{month:02d}-{emp_id}"

        # Check if already processed (idempotent)
        existing = await db.leave_accrual_log.find_one({"accrual_key": accrual_key})
        if existing:
            skipped += 1
            continue

        # Count working days for the month
        start_date = f"{year}-{month:02d}-01"
        if month == 12:
            end_date = f"{year + 1}-01-01"
        else:
            end_date = f"{year}-{month + 1:02d}-01"

        present_days = await db.attendance.count_documents({
            "employee_id": emp_id,
            "date": {"$gte": start_date, "$lt": end_date},
            "status": "present"
        })

        emp_accruals = []
        for rule in rules:
            min_days = rule.get("min_working_days", 24)
            accrual_days = rule.get("accrual_days", 2.5)
            proportional = rule.get("proportional", True)

            if present_days >= min_days:
                earned = accrual_days
            elif proportional and min_days > 0:
                earned = round((present_days / min_days) * accrual_days, 2)
            else:
                earned = 0

            emp_accruals.append({
                "leave_type": rule.get("leave_type"),
                "earned_days": earned,
                "rule_id": rule.get("rule_id")
            })

        # Check direct shift bonus
        direct_bonus = 0
        roster = await db.roster.find_one({"employee_id": emp_id, "year": year, "month": month})
        if roster:
            shift = await db.shifts.find_one({"shift_id": roster.get("shift_id")}, {"_id": 0})
            if shift and shift.get("shift_type") == "direct" and present_days >= 2:
                direct_bonus = 1

        # Save accrual log
        log_entry = {
            "accrual_key": accrual_key,
            "employee_id": emp_id,
            "employee_name": emp.get("name", ""),
            "year": year,
            "month": month,
            "working_days": present_days,
            "accruals": emp_accruals,
            "direct_shift_bonus": direct_bonus,
            "triggered_by": triggered_by,
            "created_at": now.isoformat()
        }
        await db.leave_accrual_log.insert_one(log_entry)
        processed += 1
        credited.append({
            "employee_id": emp_id,
            "working_days": present_days,
            "accruals": emp_accruals,
            "direct_bonus": direct_bonus
        })

    return {
        "success": True,
        "message": f"Accrual run completed for {calendar.month_name[month]} {year}",
        "month": month,
        "year": year,
        "processed": processed,
        "skipped": skipped,
        "total_employees": len(employees),
        "sample": credited[:5]
    }


@router.get("/leave-accrual/log")
async def get_accrual_log(
    year: Optional[int] = None,
    month: Optional[int] = None,
    employee_id: Optional[str] = None
):
    """Get leave accrual run logs"""
    query = {}
    if year:
        query["year"] = year
    if month:
        query["month"] = month
    if employee_id:
        query["employee_id"] = employee_id
    logs = await db.leave_accrual_log.find(query, {"_id": 0}).sort("created_at", -1).to_list(500)
    return logs
