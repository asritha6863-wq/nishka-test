"""Special Duty Tracker — Phase 3 of the 08/05/2026 Nishka incentive policy.

When a store salesperson is assigned to Accounts / IT / SCM / HR / Admin work
they lose sales-time. The policy compensates them at AED 40/day (rate is
configurable on the active incentive setting). This module exposes a thin CRUD
+ monthly-total endpoint that HR uses to log the days and the mobile My
Performance card reads to add 'Special Duty' on top of the normal incentive.

Collection: special_duty_log
Schema:
  - employee_id (str)
  - year (int), month (int)
  - days (float)  — total special-duty days that month
  - assigned_to (str)  — 'Accounts' | 'IT' | 'SCM' | 'HR' | 'Admin' | 'Other'
  - notes (str | None)
  - approved_by (str)
  - created_at / updated_at (ISO)
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
from database import db

router = APIRouter(prefix="/api/special-duty", tags=["Special Duty"])
COLLECTION = "special_duty_log"


class SpecialDutyCreate(BaseModel):
    employee_id: str
    year: int = Field(..., ge=2020, le=2100)
    month: int = Field(..., ge=1, le=12)
    days: float = Field(..., ge=0, le=31)
    assigned_to: str = Field(default="Other")
    notes: Optional[str] = None
    approved_by: str


class SpecialDutyUpdate(BaseModel):
    days: Optional[float] = Field(None, ge=0, le=31)
    assigned_to: Optional[str] = None
    notes: Optional[str] = None


def _now():
    return datetime.now(timezone.utc).isoformat()


@router.post("")
async def create_entry(body: SpecialDutyCreate):
    """Log special duty days for an employee/month. Idempotent — a second
    insert for the same (employee_id, year, month) UPSERTS over the prior
    entry rather than stacking duplicate rows."""
    existing = await db[COLLECTION].find_one({
        "employee_id": body.employee_id, "year": body.year, "month": body.month,
    }, {"_id": 0})
    payload = body.dict()
    payload["updated_at"] = _now()
    payload["approved_by"] = body.approved_by
    if existing:
        await db[COLLECTION].update_one(
            {"employee_id": body.employee_id, "year": body.year, "month": body.month},
            {"$set": payload},
        )
        return {"message": "Special duty entry updated", "employee_id": body.employee_id}
    payload["created_at"] = _now()
    await db[COLLECTION].insert_one(payload)
    return {"message": "Special duty entry created", "employee_id": body.employee_id}


@router.get("")
async def list_entries(
    employee_id: Optional[str] = None,
    year: Optional[int] = None,
    month: Optional[int] = None,
):
    q = {}
    if employee_id: q["employee_id"] = employee_id
    if year: q["year"] = year
    if month: q["month"] = month
    rows: List[dict] = []
    async for r in db[COLLECTION].find(q, {"_id": 0}).sort("updated_at", -1):
        rows.append(r)
    return {"entries": rows, "count": len(rows)}


@router.get("/monthly-total/{employee_id}")
async def monthly_total(
    employee_id: str,
    year: int = Query(..., ge=2020, le=2100),
    month: int = Query(..., ge=1, le=12),
):
    """Return the total special-duty days + the AED compensation owed for the
    given month. The AED rate is sourced from the active incentive setting
    (`special_duty_aed_per_day`)."""
    entry = await db[COLLECTION].find_one(
        {"employee_id": employee_id, "year": year, "month": month}, {"_id": 0},
    )
    days = (entry or {}).get("days", 0) or 0
    setting = await db["incentive_settings"].find_one(
        {"is_active": True}, {"_id": 0, "special_duty_aed_per_day": 1},
    )
    rate = (setting or {}).get("special_duty_aed_per_day") or 0
    return {
        "employee_id": employee_id,
        "year": year,
        "month": month,
        "days": days,
        "aed_per_day": rate,
        "total_aed": round(days * rate, 2),
        "entry": entry,
    }


@router.put("/{entry_id}")
async def update_entry(
    employee_id: str = Query(...),
    year: int = Query(...),
    month: int = Query(...),
    body: SpecialDutyUpdate = None,
):
    """Patch an existing entry (matched by employee_id + year + month)."""
    update_data = {k: v for k, v in (body.dict() if body else {}).items() if v is not None}
    if not update_data:
        return {"message": "Nothing to update"}
    update_data["updated_at"] = _now()
    result = await db[COLLECTION].update_one(
        {"employee_id": employee_id, "year": year, "month": month},
        {"$set": update_data},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"message": "Special duty entry updated"}


@router.delete("")
async def delete_entry(
    employee_id: str = Query(...),
    year: int = Query(...),
    month: int = Query(...),
):
    result = await db[COLLECTION].delete_one({
        "employee_id": employee_id, "year": year, "month": month,
    })
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"message": "Special duty entry deleted"}
