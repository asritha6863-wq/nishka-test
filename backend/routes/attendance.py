"""
Attendance & Leave Management Routes
Handles employee check-in/out, leave requests, and approvals
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime, timezone, timedelta
from database import db
import uuid

router = APIRouter(prefix="/api", tags=["Attendance"])

# ============ PYDANTIC MODELS ============

class CheckInRequest(BaseModel):
    employee_id: str
    location: Optional[str] = None
    notes: Optional[str] = None

class CheckOutRequest(BaseModel):
    employee_id: str
    notes: Optional[str] = None

class LeaveRequest(BaseModel):
    employee_id: str
    leave_type: Literal["annual", "sick", "emergency", "unpaid"]
    start_date: str  # YYYY-MM-DD
    end_date: str    # YYYY-MM-DD
    reason: str
    contact_number: Optional[str] = None

class LeaveActionRequest(BaseModel):
    action: Literal["approve", "reject"]
    reason: Optional[str] = None

# ============ ATTENDANCE ENDPOINTS ============

@router.post("/attendance/check-in")
async def check_in(request: CheckInRequest):
    """Employee check-in for the day"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # Check if already checked in today
    existing = await db.attendance.find_one({
        "employee_id": request.employee_id,
        "date": today
    })
    
    if existing and existing.get("check_in_time"):
        raise HTTPException(status_code=400, detail="Already checked in today")
    
    check_in_time = datetime.now(timezone.utc)
    
    if existing:
        # Update existing record (rare edge case)
        await db.attendance.update_one(
            {"_id": existing["_id"]},
            {"$set": {
                "check_in_time": check_in_time,
                "location": request.location,
                "notes": request.notes,
                "updated_at": check_in_time
            }}
        )
        attendance_id = str(existing.get("attendance_id", existing["_id"]))
    else:
        # Create new attendance record
        attendance_id = f"ATT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        attendance_record = {
            "attendance_id": attendance_id,
            "employee_id": request.employee_id,
            "date": today,
            "check_in_time": check_in_time,
            "check_out_time": None,
            "location": request.location,
            "notes": request.notes,
            "status": "present",
            "working_hours": None,
            "created_at": check_in_time,
            "updated_at": check_in_time
        }
        await db.attendance.insert_one(attendance_record)
    
    return {
        "message": "Check-in successful",
        "attendance_id": attendance_id,
        "check_in_time": check_in_time.isoformat(),
        "date": today
    }


@router.post("/attendance/check-out")
async def check_out(request: CheckOutRequest):
    """Employee check-out for the day"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # Find today's attendance record
    existing = await db.attendance.find_one({
        "employee_id": request.employee_id,
        "date": today
    })
    
    if not existing:
        raise HTTPException(status_code=400, detail="No check-in found for today. Please check-in first.")
    
    if existing.get("check_out_time"):
        raise HTTPException(status_code=400, detail="Already checked out today")
    
    check_out_time = datetime.now(timezone.utc)
    check_in_time = existing.get("check_in_time")
    
    # Calculate working hours
    working_hours = None
    if check_in_time:
        # Ensure check_in_time is timezone-aware for subtraction
        if check_in_time.tzinfo is None:
            check_in_time = check_in_time.replace(tzinfo=timezone.utc)
        delta = check_out_time - check_in_time
        working_hours = round(delta.total_seconds() / 3600, 2)  # Hours with 2 decimal places
    
    await db.attendance.update_one(
        {"_id": existing["_id"]},
        {"$set": {
            "check_out_time": check_out_time,
            "working_hours": working_hours,
            "notes": request.notes if request.notes else existing.get("notes"),
            "updated_at": check_out_time
        }}
    )
    
    return {
        "message": "Check-out successful",
        "attendance_id": existing.get("attendance_id"),
        "check_out_time": check_out_time.isoformat(),
        "working_hours": working_hours,
        "date": today
    }


@router.get("/attendance/today/{employee_id}")
async def get_today_attendance(employee_id: str):
    """Get today's attendance status for an employee"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    record = await db.attendance.find_one(
        {"employee_id": employee_id, "date": today},
        {"_id": 0}
    )
    
    if not record:
        return {
            "employee_id": employee_id,
            "date": today,
            "status": "not_checked_in",
            "check_in_time": None,
            "check_out_time": None,
            "working_hours": None
        }
    
    # Convert datetime objects to ISO strings
    if record.get("check_in_time"):
        record["check_in_time"] = record["check_in_time"].isoformat()
    if record.get("check_out_time"):
        record["check_out_time"] = record["check_out_time"].isoformat()
    if record.get("created_at"):
        record["created_at"] = record["created_at"].isoformat()
    if record.get("updated_at"):
        record["updated_at"] = record["updated_at"].isoformat()
    
    return record


@router.get("/attendance/history/{employee_id}")
async def get_attendance_history(
    employee_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None,
    limit: int = Query(default=30, le=100)
):
    """Get attendance history for an employee"""
    now = datetime.now(timezone.utc)
    target_month = month or now.month
    target_year = year or now.year
    
    # Build date range for the month
    start_date = f"{target_year}-{target_month:02d}-01"
    if target_month == 12:
        end_date = f"{target_year + 1}-01-01"
    else:
        end_date = f"{target_year}-{target_month + 1:02d}-01"
    
    cursor = db.attendance.find(
        {
            "employee_id": employee_id,
            "date": {"$gte": start_date, "$lt": end_date}
        },
        {"_id": 0}
    ).sort("date", -1).limit(limit)
    
    records = []
    async for record in cursor:
        # Convert datetime objects
        if record.get("check_in_time"):
            record["check_in_time"] = record["check_in_time"].isoformat()
        if record.get("check_out_time"):
            record["check_out_time"] = record["check_out_time"].isoformat()
        if record.get("created_at"):
            record["created_at"] = record["created_at"].isoformat()
        if record.get("updated_at"):
            record["updated_at"] = record["updated_at"].isoformat()
        records.append(record)
    
    # Calculate summary stats
    total_days = len(records)
    total_hours = sum(r.get("working_hours") or 0 for r in records)
    avg_hours = round(total_hours / total_days, 2) if total_days > 0 else 0
    
    return {
        "employee_id": employee_id,
        "month": target_month,
        "year": target_year,
        "records": records,
        "summary": {
            "total_days_present": total_days,
            "total_working_hours": round(total_hours, 2),
            "average_hours_per_day": avg_hours
        }
    }


@router.get("/attendance/team/{manager_id}")
async def get_team_attendance(manager_id: str):
    """Get today's attendance for all team members under a manager"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # Get team members
    team_cursor = db.users.find(
        {"$or": [
            {"manager_id": manager_id},
            {"director_id": manager_id},
            {"hod_id": manager_id}
        ]},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "profile_picture": 1}
    )
    
    team_members = []
    async for member in team_cursor:
        # Get today's attendance
        attendance = await db.attendance.find_one(
            {"employee_id": member["employee_id"], "date": today},
            {"_id": 0}
        )
        
        status = "absent"
        check_in_time = None
        check_out_time = None
        working_hours = None
        
        if attendance:
            status = "present" if attendance.get("check_in_time") else "absent"
            if attendance.get("check_in_time"):
                check_in_time = attendance["check_in_time"].isoformat()
            if attendance.get("check_out_time"):
                check_out_time = attendance["check_out_time"].isoformat()
            working_hours = attendance.get("working_hours")
        
        team_members.append({
            **member,
            "status": status,
            "check_in_time": check_in_time,
            "check_out_time": check_out_time,
            "working_hours": working_hours
        })
    
    # Sort: present first, then by check-in time
    team_members.sort(key=lambda x: (x["status"] != "present", x["check_in_time"] or ""))
    
    present_count = sum(1 for m in team_members if m["status"] == "present")
    absent_count = len(team_members) - present_count
    
    return {
        "date": today,
        "team_count": len(team_members),
        "present_count": present_count,
        "absent_count": absent_count,
        "team_members": team_members
    }


# ============ LEAVE MANAGEMENT ENDPOINTS ============

@router.post("/leave/request")
async def create_leave_request(request: LeaveRequest):
    """Submit a new leave request"""
    # Validate dates
    try:
        start = datetime.strptime(request.start_date, "%Y-%m-%d")
        end = datetime.strptime(request.end_date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")
    
    if end < start:
        raise HTTPException(status_code=400, detail="End date cannot be before start date")
    
    # Calculate number of days
    days_count = (end - start).days + 1
    
    # Check for overlapping leave requests
    existing = await db.leave_requests.find_one({
        "employee_id": request.employee_id,
        "status": {"$in": ["pending", "approved"]},
        "$or": [
            {"start_date": {"$lte": request.end_date}, "end_date": {"$gte": request.start_date}}
        ]
    })
    
    if existing:
        raise HTTPException(status_code=400, detail="You already have a leave request for overlapping dates")
    
    # Get employee details for approval routing
    employee = await db.users.find_one(
        {"employee_id": request.employee_id},
        {"_id": 0, "name": 1, "manager_id": 1, "director_id": 1, "branch_id": 1, "department": 1}
    )
    
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Determine approver (manager first, then director)
    approver_id = employee.get("manager_id") or employee.get("director_id")
    
    leave_id = f"LV-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    now = datetime.now(timezone.utc)
    
    leave_record = {
        "leave_id": leave_id,
        "employee_id": request.employee_id,
        "employee_name": employee.get("name"),
        "branch_id": employee.get("branch_id"),
        "department": employee.get("department"),
        "leave_type": request.leave_type,
        "start_date": request.start_date,
        "end_date": request.end_date,
        "days_count": days_count,
        "reason": request.reason,
        "contact_number": request.contact_number,
        "status": "pending",
        "approver_id": approver_id,
        "approved_by": None,
        "approved_at": None,
        "rejection_reason": None,
        "created_at": now,
        "updated_at": now
    }
    
    await db.leave_requests.insert_one(leave_record)
    
    return {
        "message": "Leave request submitted successfully",
        "leave_id": leave_id,
        "status": "pending",
        "days_count": days_count,
        "approver_id": approver_id
    }


@router.get("/leave/my-requests/{employee_id}")
async def get_my_leave_requests(
    employee_id: str,
    status: Optional[str] = None,
    year: Optional[int] = None
):
    """Get all leave requests for an employee"""
    query = {"employee_id": employee_id}
    
    if status:
        query["status"] = status
    
    if year:
        query["start_date"] = {"$regex": f"^{year}"}
    
    cursor = db.leave_requests.find(query, {"_id": 0}).sort("created_at", -1)
    
    requests = []
    async for req in cursor:
        if req.get("created_at"):
            req["created_at"] = req["created_at"].isoformat()
        if req.get("updated_at"):
            req["updated_at"] = req["updated_at"].isoformat()
        if req.get("approved_at"):
            req["approved_at"] = req["approved_at"].isoformat()
        requests.append(req)
    
    # Calculate leave balance summary using accrual rules
    current_year = datetime.now(timezone.utc).year
    current_month = datetime.now(timezone.utc).month
    approved_leaves = await db.leave_requests.find({
        "employee_id": employee_id,
        "status": "approved",
        "start_date": {"$regex": f"^{current_year}"}
    }).to_list(length=100)
    
    # Get active accrual rules
    accrual_rules = await db.leave_accrual_rules.find({"is_active": True}, {"_id": 0}).to_list(50)
    
    # Calculate total accrued days per leave type (months elapsed * accrual per month)
    leave_summary = {
        "annual": {"used": 0, "total": 0, "accrual_per_month": 2.5},
        "sick": {"used": 0, "total": 0, "accrual_per_month": 2.5},
        "emergency": {"used": 0, "total": 0, "accrual_per_month": 2.5},
        "unpaid": {"used": 0, "total": 999}
    }
    
    for rule in accrual_rules:
        lt = rule.get("leave_type")
        if lt in leave_summary and lt != "unpaid":
            accrual_days = rule.get("accrual_days", 2.5)
            leave_summary[lt]["accrual_per_month"] = accrual_days
            leave_summary[lt]["total"] = round(accrual_days * current_month, 1)
    
    # If no accrual rules exist, use defaults
    if not accrual_rules:
        leave_summary["annual"]["total"] = round(2.5 * current_month, 1)
        leave_summary["sick"]["total"] = round(2.5 * current_month, 1)
        leave_summary["emergency"]["total"] = round(2.5 * current_month, 1)
    
    for leave in approved_leaves:
        leave_type = leave.get("leave_type", "annual")
        days = leave.get("days_count", 0)
        if leave_type in leave_summary:
            leave_summary[leave_type]["used"] += days
    
    return {
        "employee_id": employee_id,
        "requests": requests,
        "leave_balance": leave_summary,
        "year": year or current_year
    }


@router.get("/leave/pending-approvals/{approver_id}")
async def get_pending_approvals(approver_id: str):
    """Get all leave requests pending approval for a manager/director"""
    # Also check for HR role who can approve all
    approver = await db.users.find_one(
        {"employee_id": approver_id},
        {"_id": 0, "role": 1}
    )
    
    query = {"status": "pending"}
    
    # HR and above can see all pending requests
    if approver and approver.get("role") in ["hr", "coo", "superadmin", "chairman"]:
        pass  # No additional filter
    else:
        # Regular managers only see their team's requests
        query["approver_id"] = approver_id
    
    cursor = db.leave_requests.find(query, {"_id": 0}).sort("created_at", -1)
    
    requests = []
    async for req in cursor:
        if req.get("created_at"):
            req["created_at"] = req["created_at"].isoformat()
        if req.get("updated_at"):
            req["updated_at"] = req["updated_at"].isoformat()
        requests.append(req)
    
    return {
        "approver_id": approver_id,
        "pending_count": len(requests),
        "requests": requests
    }


@router.post("/leave/{leave_id}/action")
async def process_leave_action(
    leave_id: str,
    action_by: str = Query(..., description="Employee ID of the approver"),
    request: LeaveActionRequest = None
):
    """Approve or reject a leave request"""
    if request is None:
        raise HTTPException(status_code=400, detail="Request body is required")
    
    leave = await db.leave_requests.find_one({"leave_id": leave_id})
    
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found")
    
    if leave.get("status") != "pending":
        raise HTTPException(status_code=400, detail=f"Leave request is already {leave.get('status')}")
    
    now = datetime.now(timezone.utc)
    
    update_data = {
        "status": "approved" if request.action == "approve" else "rejected",
        "approved_by": action_by,
        "approved_at": now,
        "updated_at": now
    }
    
    if request.action == "reject" and request.reason:
        update_data["rejection_reason"] = request.reason
    
    await db.leave_requests.update_one(
        {"leave_id": leave_id},
        {"$set": update_data}
    )
    
    # If approved, mark those dates in attendance as "on_leave"
    if request.action == "approve":
        start = datetime.strptime(leave["start_date"], "%Y-%m-%d")
        end = datetime.strptime(leave["end_date"], "%Y-%m-%d")
        
        current = start
        while current <= end:
            date_str = current.strftime("%Y-%m-%d")
            # Create or update attendance record
            await db.attendance.update_one(
                {"employee_id": leave["employee_id"], "date": date_str},
                {"$set": {
                    "employee_id": leave["employee_id"],
                    "date": date_str,
                    "status": "on_leave",
                    "leave_type": leave["leave_type"],
                    "leave_id": leave_id,
                    "updated_at": now
                }},
                upsert=True
            )
            current += timedelta(days=1)
    
    return {
        "message": f"Leave request {request.action}d successfully",
        "leave_id": leave_id,
        "status": update_data["status"],
        "processed_by": action_by
    }


@router.delete("/leave/{leave_id}/cancel")
async def cancel_leave_request(
    leave_id: str,
    cancelled_by: str = Query(..., description="Employee ID cancelling the request")
):
    """Cancel a pending leave request"""
    leave = await db.leave_requests.find_one({"leave_id": leave_id})
    
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found")
    
    # Only allow cancellation of pending requests by the employee themselves
    if leave.get("status") != "pending":
        raise HTTPException(status_code=400, detail="Only pending requests can be cancelled")
    
    if leave.get("employee_id") != cancelled_by:
        raise HTTPException(status_code=403, detail="You can only cancel your own leave requests")
    
    await db.leave_requests.update_one(
        {"leave_id": leave_id},
        {"$set": {
            "status": "cancelled",
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    
    return {
        "message": "Leave request cancelled successfully",
        "leave_id": leave_id
    }


@router.get("/leave/team-calendar/{manager_id}")
async def get_team_leave_calendar(
    manager_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None
):
    """Get approved leaves for team members for calendar view"""
    now = datetime.now(timezone.utc)
    target_month = month or now.month
    target_year = year or now.year
    
    # Build date range
    start_date = f"{target_year}-{target_month:02d}-01"
    if target_month == 12:
        end_date = f"{target_year + 1}-01-01"
    else:
        end_date = f"{target_year}-{target_month + 1:02d}-01"
    
    # Get team members
    team_ids = []
    team_cursor = db.users.find(
        {"$or": [
            {"manager_id": manager_id},
            {"director_id": manager_id},
            {"hod_id": manager_id}
        ]},
        {"_id": 0, "employee_id": 1}
    )
    async for member in team_cursor:
        team_ids.append(member["employee_id"])
    
    # Get approved leaves in the date range
    cursor = db.leave_requests.find(
        {
            "employee_id": {"$in": team_ids},
            "status": "approved",
            "$or": [
                {"start_date": {"$gte": start_date, "$lt": end_date}},
                {"end_date": {"$gte": start_date, "$lt": end_date}},
                {"start_date": {"$lte": start_date}, "end_date": {"$gte": end_date}}
            ]
        },
        {"_id": 0}
    )
    
    leaves = []
    async for leave in cursor:
        if leave.get("created_at"):
            leave["created_at"] = leave["created_at"].isoformat()
        if leave.get("approved_at"):
            leave["approved_at"] = leave["approved_at"].isoformat()
        leaves.append(leave)
    
    return {
        "month": target_month,
        "year": target_year,
        "team_count": len(team_ids),
        "leaves": leaves
    }


@router.get("/attendance/summary/{employee_id}")
async def get_attendance_summary(
    employee_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None
):
    """Get attendance summary with leave balance for an employee"""
    now = datetime.now(timezone.utc)
    target_month = month or now.month
    target_year = year or now.year
    
    # Build date range
    start_date = f"{target_year}-{target_month:02d}-01"
    if target_month == 12:
        end_date = f"{target_year + 1}-01-01"
    else:
        end_date = f"{target_year}-{target_month + 1:02d}-01"
    
    # Get attendance records
    attendance_cursor = db.attendance.find(
        {
            "employee_id": employee_id,
            "date": {"$gte": start_date, "$lt": end_date}
        },
        {"_id": 0}
    )
    
    present_days = 0
    leave_days = 0
    total_hours = 0
    
    async for record in attendance_cursor:
        if record.get("status") == "present":
            present_days += 1
            total_hours += record.get("working_hours") or 0
        elif record.get("status") == "on_leave":
            leave_days += 1
    
    # Get leave balance using accrual rules
    current_year = target_year
    current_month_now = datetime.now(timezone.utc).month
    approved_leaves = await db.leave_requests.find({
        "employee_id": employee_id,
        "status": "approved",
        "start_date": {"$regex": f"^{current_year}"}
    }).to_list(length=100)
    
    # Get active accrual rules
    accrual_rules = await db.leave_accrual_rules.find({"is_active": True}, {"_id": 0}).to_list(50)
    
    leave_balance = {
        "annual": {"used": 0, "total": 0, "accrual_per_month": 2.5},
        "sick": {"used": 0, "total": 0, "accrual_per_month": 2.5},
        "emergency": {"used": 0, "total": 0, "accrual_per_month": 2.5},
        "unpaid": {"used": 0, "total": 999}
    }
    
    for rule in accrual_rules:
        lt = rule.get("leave_type")
        if lt in leave_balance and lt != "unpaid":
            accrual_days = rule.get("accrual_days", 2.5)
            leave_balance[lt]["accrual_per_month"] = accrual_days
            leave_balance[lt]["total"] = round(accrual_days * current_month_now, 1)
    
    if not accrual_rules:
        leave_balance["annual"]["total"] = round(2.5 * current_month_now, 1)
        leave_balance["sick"]["total"] = round(2.5 * current_month_now, 1)
        leave_balance["emergency"]["total"] = round(2.5 * current_month_now, 1)
    
    for leave in approved_leaves:
        leave_type = leave.get("leave_type", "annual")
        days = leave.get("days_count", 0)
        if leave_type in leave_balance:
            leave_balance[leave_type]["used"] += days
    
    return {
        "employee_id": employee_id,
        "month": target_month,
        "year": target_year,
        "attendance_summary": {
            "present_days": present_days,
            "leave_days": leave_days,
            "total_working_hours": round(total_hours, 2),
            "average_hours": round(total_hours / present_days, 2) if present_days > 0 else 0
        },
        "leave_balance": leave_balance
    }
