"""
Attendance & Leave Management Routes
Handles employee check-in/out, leave requests, approvals,
geo-attendance (GPS), and facial recognition
"""
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from typing import Optional, List, Literal
from datetime import datetime, timezone, timedelta
from database import db
import uuid
import math
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Attendance"])

# UAE timezone (UTC+4)
UAE_TZ = timezone(timedelta(hours=4))

FACE_MATCH_THRESHOLD = 0.6  # Euclidean distance threshold for face match
# pt.432 — labels for the geofence outcome stored on each mobile punch (see routes/mobile_punch.py)
from routes.mobile_punch import GEO_LABEL as GEO_LABEL_PT432  # noqa: E402 — one label table (pt.502 adds the approval states)


async def _week_off_balance(employee_id: str) -> dict:
    """pt.502 — week offs earned by working a full week without an off (duty-roster comp-off ledger). Kept until taken, but only
    within the calendar year — anything unused lapses on 31/12."""
    year = str(datetime.now(UAE_TZ).year)
    out = {"used": 0, "total": 0, "kind": "week_off", "lapses_on": f"31/12/{year}"}
    try:
        from routes.duty_roster import role_of, _staff, _comp_ledger
        from helpers.branch_scope import normalize_branch
        b = normalize_branch((await role_of(employee_id))["branch"] or "")
        me = next((x for x in await _staff(b) if x["employee_id"] == employee_id), None) if b else None
        if not me:
            return out
        items = [x for x in ((await _comp_ledger(b, [me])).get(employee_id) or {}).get("items", []) if str(x.get("owed_date") or "")[:4] == year]
        out.update(total=len(items), used=sum(1 for x in items if x["status"] != "open"))
    except Exception as e:  # noqa: BLE001
        logger.warning("[leave] week-off balance for %s failed: %s", employee_id, e)
    return out


async def _shown_balance(employee_id: str, full: dict) -> dict:
    """pt.502 — staff see only Annual Leave and Week Off (sick / emergency / unpaid stay on the request form)."""
    return {"annual": full["annual"], "week_off": await _week_off_balance(employee_id)}


async def _resolve_employee_contacts(employee_id: str) -> dict:
    """Resolve an employee's name + email + best-effort WhatsApp number."""
    from helpers.email_settings import normalize_phone_intl
    u = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "name": 1, "email": 1, "work_email": 1, "mobile_number": 1},
    )
    if not u:
        return {"name": None, "emails": [], "phones": []}
    em = (u.get("work_email") or u.get("email") or "").strip()
    ph = normalize_phone_intl(u.get("mobile_number"))
    return {
        "name": u.get("name"),
        "emails": [em] if "@" in em else [],
        "phones": [ph] if ph else [],
    }


async def _safe_send_leave_notification(event_type: str, target_employee_id: str, data: dict):
    """Fire a leave notification (email + WhatsApp + push) to a target
    employee. Never raises — notification failure must not break the
    leave workflow."""
    try:
        from routes.notification_center import send_notification
        contacts = await _resolve_employee_contacts(target_employee_id)
        recipients = {
            "email": contacts["emails"],
            "whatsapp": contacts["phones"],
            "push_employee_ids": [target_employee_id],
        }
        await send_notification(event_type, recipients, data)
    except Exception as e:
        logger.warning(f"[leave-notify] {event_type} -> {target_employee_id} failed: {e}")

def _to_uae_iso(val):
    """Convert a datetime value to UAE timezone ISO string."""
    if not val:
        return None
    if val.tzinfo is None:
        val = val.replace(tzinfo=timezone.utc)
    return val.astimezone(UAE_TZ).isoformat()

def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate distance in meters between two GPS coordinates."""
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

def face_descriptor_distance(d1, d2):
    """Euclidean distance between two 128-d face descriptors."""
    if not d1 or not d2 or len(d1) != len(d2):
        return float('inf')
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(d1, d2)))

# ============ PYDANTIC MODELS ============

class CheckInRequest(BaseModel):
    employee_id: str
    location: Optional[str] = None
    notes: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    face_descriptor: Optional[List[float]] = None
    selfie_image: Optional[str] = None

class CheckOutRequest(BaseModel):
    employee_id: str
    notes: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

class BranchLocationInput(BaseModel):
    branch_name: str
    latitude: float
    longitude: float
    radius_meters: float = 200

class FaceRegisterInput(BaseModel):
    employee_id: str
    face_descriptor: List[float]
    reference_image: str  # base64

class FaceApprovalInput(BaseModel):
    employee_id: str
    approved: bool
    notes: Optional[str] = None

class OutPassRequest(BaseModel):
    employee_id: str
    reason: Optional[str] = None

class LocationHeartbeatRequest(BaseModel):
    employee_id: str
    latitude: float
    longitude: float

class LeaveRequest(BaseModel):
    employee_id: str
    leave_type: Literal["annual", "sick", "emergency", "unpaid"]
    start_date: str  # YYYY-MM-DD
    end_date: str    # YYYY-MM-DD
    reason: str
    contact_number: Optional[str] = None
    attachment_ids: Optional[List[str]] = None   # pt.634 — medical certificate / ticket uploaded on the form

class LeaveActionRequest(BaseModel):
    action: Literal["approve", "reject"]
    reason: Optional[str] = None
    ticket_ack: bool = False   # pt.637 — the approver confirmed 'Approve anyway' on the ticket date warning

# ============ ATTENDANCE ENDPOINTS ============

@router.post("/attendance/check-in")
async def check_in(request: CheckInRequest):
    """Employee check-in with MANDATORY GPS validation and face verification.
    Mobile check-in requires allow_mobile_checkin=True on the user record.
    BioTime machine check-ins are synced separately."""
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    
    # pt.432 — who may punch from the phone is decided by the mobile punch-in settings (all staff / per-person / scope)
    from routes.mobile_punch import get_settings as _mp_settings, may_punch, evaluate_geo, selfie_gate
    user_doc = await db.users.find_one(
        {"employee_id": request.employee_id},
        {"_id": 0, "password": 0}
    )
    if not user_doc:
        raise HTTPException(status_code=404, detail="Employee not found")
    _mp = await _mp_settings()
    _ok, _why = await may_punch(user_doc, _mp)
    if not _ok:
        raise HTTPException(status_code=403, detail=_why)
    
    # Check if already checked in today
    existing = await db.attendance.find_one({
        "employee_id": request.employee_id,
        "date": today
    })
    if existing and existing.get("check_in_time") and not existing.get("auto_checked_out"):
        raise HTTPException(status_code=400, detail="Already checked in today")
    
    # --- GPS IS MANDATORY ---
    if request.latitude is None or request.longitude is None:
        raise HTTPException(status_code=400, detail="Location access is required for check-in. Please enable GPS.")
    
    # pt.432 — geofence per settings: own store circle → within_range; other pinned store → other_store;
    # outside → refused (strict) or flagged (flag); store without a pin → flagged or blocked (missing_pin rule)
    geo = await evaluate_geo(user_doc, request.latitude, request.longitude, _mp)
    if not geo["ok"]:
        raise HTTPException(status_code=400, detail=geo["detail"])
    _selfie_err = await selfie_gate(request.employee_id, request.face_descriptor, _mp)
    if _selfie_err:
        raise HTTPException(status_code=400, detail=_selfie_err)
    matched_branch = {"branch_name": geo["branch"]}
    geo_distance = geo["distance_m"]
    geo_status = geo["geo_status"]
    
    # --- FACE VERIFICATION ---
    face_match = None
    face_distance_val = None
    if request.face_descriptor:
        face_reg = await db.face_registrations.find_one(
            {"employee_id": request.employee_id, "status": "approved"},
            {"_id": 0, "face_descriptor": 1}
        )
        if face_reg and face_reg.get("face_descriptor"):
            dist = face_descriptor_distance(request.face_descriptor, face_reg["face_descriptor"])
            face_distance_val = round(dist, 4)
            face_match = dist < FACE_MATCH_THRESHOLD
    
    check_in_time = datetime.now(UAE_TZ)
    
    attendance_data = {
        "check_in_time": check_in_time,
        "location": matched_branch["branch_name"],
        "notes": request.notes,
        "updated_at": check_in_time,
        "geo_lat": request.latitude,
        "geo_lng": request.longitude,
        "geo_status": geo_status,
        "geo_distance_m": geo_distance,
        "geo_branch": matched_branch["branch_name"],
        "face_match": face_match,
        "face_distance": face_distance_val,
        "selfie_image": request.selfie_image,
        "auto_checked_out": False,
        "source": "mobile",
        "punch_approval": None,
    }
    
    if existing:
        attendance_data["status"] = "present"
        attendance_data["check_out_time"] = None
        attendance_data["working_hours"] = None
        await db.attendance.update_one({"_id": existing["_id"]}, {"$set": attendance_data})
        attendance_id = str(existing.get("attendance_id", existing["_id"]))
    else:
        attendance_id = f"ATT-{datetime.now(UAE_TZ).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        attendance_data.update({
            "attendance_id": attendance_id,
            "employee_id": request.employee_id,
            "date": today,
            "check_out_time": None,
            "status": "present",
            "working_hours": None,
            "created_at": check_in_time,
        })
        await db.attendance.insert_one(attendance_data)
    
    # pt.502 — at a store outside their punch-in places: accepted, their own manager approves on WhatsApp
    if geo_status == "pending_approval":
        from routes.punch_approval import request_approval
        _pa = await request_approval(user_doc, attendance_id, matched_branch["branch_name"], check_in_time.strftime("%d/%m/%Y %H:%M"))
        if _pa:
            attendance_data["punch_approval"] = _pa
            await db.attendance.update_one({"attendance_id": attendance_id}, {"$set": {"punch_approval": _pa}})
        else:  # nobody to ask → flagged for HR like before
            geo_status = attendance_data["geo_status"] = "other_store"
            await db.attendance.update_one({"attendance_id": attendance_id}, {"$set": {"geo_status": geo_status}})
    
    # pt.433 — late vs rostered shift / flagged location / face mismatch → WhatsApp + bell to the store manager(s), now
    _alert = {}
    try:
        from routes.mobile_punch import punch_alert
        _alert = await punch_alert(user_doc, {**attendance_data, "employee_id": request.employee_id}, _mp)
        await db.attendance.update_one({"attendance_id": attendance_id}, {"$set": {"late_min": _alert.get("late_min", 0), "shift_start": _alert.get("shift_start"),
                                                                              "manager_alerted": _alert.get("alerted") or [], "alerts": _alert.get("alerts") or []}})
    except Exception as _ae:  # noqa: BLE001 — never fail the punch because of the alert
        logger.warning(f"[punch-alert] skipped: {_ae}")
    
    return {
        "message": "Check-in successful",
        "attendance_id": attendance_id,
        "check_in_time": check_in_time.isoformat(),
        "date": today,
        "geo_status": geo_status,
        "geo_label": GEO_LABEL_PT432.get(geo_status, geo_status),
        "geo_distance_m": geo_distance,
        "geo_branch": matched_branch["branch_name"],
        "face_match": face_match,
        "punch_approval": attendance_data.get("punch_approval"),
        "late_min": _alert.get("late_min", 0),
        "shift_start": _alert.get("shift_start"),
        "manager_alerted": bool(_alert.get("alerted")),
    }


@router.post("/attendance/check-out")
async def check_out(request: CheckOutRequest):
    """Employee check-out for the day"""
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    
    # Find today's attendance record
    existing = await db.attendance.find_one({
        "employee_id": request.employee_id,
        "date": today
    })
    
    if not existing:
        raise HTTPException(status_code=400, detail="No check-in found for today. Please check-in first.")
    
    if existing.get("check_out_time"):
        raise HTTPException(status_code=400, detail="Already checked out today")
    
    check_out_time = datetime.now(UAE_TZ)
    check_in_time = existing.get("check_in_time")
    
    # Calculate working hours
    working_hours = None
    if check_in_time:
        # Ensure both times are timezone-aware for correct subtraction
        if check_in_time.tzinfo is None:
            # Old records stored as UTC naive — treat as UTC
            check_in_time = check_in_time.replace(tzinfo=timezone.utc)
        # Convert both to UTC for accurate delta
        ci_utc = check_in_time.astimezone(timezone.utc)
        co_utc = check_out_time.astimezone(timezone.utc)
        delta = co_utc - ci_utc
        working_hours = round(delta.total_seconds() / 3600, 2)
    
    await db.attendance.update_one(
        {"_id": existing["_id"]},
        {"$set": {
            "check_out_time": check_out_time,
            "working_hours": working_hours,
            "notes": request.notes if request.notes else existing.get("notes"),
            "updated_at": check_out_time,
            "checkout_geo_lat": request.latitude,
            "checkout_geo_lng": request.longitude,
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
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    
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
    
    # Convert datetime objects to ISO strings in UAE timezone
    for field in ("check_in_time", "check_out_time", "created_at", "updated_at", "machine_in", "machine_out", "app_in", "app_out",
                  "merged_in", "merged_out", "machine_synced_at"):
        if field in record:
            record[field] = _to_uae_iso(record.get(field))
    
    return record


@router.get("/attendance/history/{employee_id}")
async def get_attendance_history(
    employee_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None,
    limit: int = Query(default=30, le=100)
):
    """Get attendance history for an employee"""
    now = datetime.now(UAE_TZ)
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
        # Convert datetime objects to UAE timezone
        for field in ("check_in_time", "check_out_time", "created_at", "updated_at"):
            record[field] = _to_uae_iso(record.get(field))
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
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    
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
            check_in_time = _to_uae_iso(attendance.get("check_in_time"))
            check_out_time = _to_uae_iso(attendance.get("check_out_time"))
            working_hours = attendance.get("working_hours")
        
        _gs = (attendance or {}).get("geo_status")
        team_members.append({
            **member,
            "status": status,
            "check_in_time": check_in_time,
            "check_out_time": check_out_time,
            "working_hours": working_hours,
            "source": (attendance or {}).get("source"),
            "geo_status": _gs,
            "geo_label": GEO_LABEL_PT432.get(_gs) if _gs else None,
            "geo_flag": bool(_gs and _gs != "within_range"),
            "geo_distance_m": (attendance or {}).get("geo_distance_m"),
            "face_match": (attendance or {}).get("face_match"),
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



# ============ BRANCH LOCATIONS (GEO-ATTENDANCE) ============

@router.get("/admin/branch-locations")
async def get_branch_locations():
    """Get all branch GPS locations"""
    locations = []
    async for loc in db.branch_locations.find({}, {"_id": 0}):
        locations.append(loc)
    return {"locations": locations}

@router.post("/admin/branch-locations")
async def upsert_branch_location(data: BranchLocationInput, request: Request):
    """Create or update branch GPS location. pt.433 — HR / admin / owner only; radius clamped to 20–500 m."""
    await _require_pin_editor(request)
    now = datetime.now(UAE_TZ)
    radius = max(20.0, min(float(data.radius_meters or 50), 500.0))
    await db.branch_locations.update_one(
        {"branch_name": data.branch_name.upper()},
        {"$set": {
            "branch_name": data.branch_name.upper(),
            "latitude": data.latitude,
            "longitude": data.longitude,
            "radius_meters": radius,
            "updated_at": now.isoformat(),
            "updated_by": (getattr(request.state, "auth_user", None) or {}).get("employee_id"),
        }},
        upsert=True
    )
    return {"message": f"Branch location for {data.branch_name.upper()} saved", "branch_name": data.branch_name.upper(), "radius_meters": radius}

@router.delete("/admin/branch-locations/{branch_name}")
async def delete_branch_location(branch_name: str, request: Request):
    """Delete a branch GPS location"""
    await _require_pin_editor(request)
    result = await db.branch_locations.delete_one({"branch_name": branch_name.upper()})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Branch location not found")
    return {"message": f"Branch location {branch_name.upper()} deleted"}


async def _require_pin_editor(request: Request):
    u = getattr(request.state, "auth_user", None) or {}
    from routes.mobile_punch import can_edit
    if not u.get("employee_id") or not await can_edit(str(u["employee_id"])):
        raise HTTPException(status_code=403, detail="Only HR, admins or the owner can change store GPS pins")


# ============ FACE REGISTRATION & VERIFICATION ============

@router.post("/attendance/face-register")
async def face_register(data: FaceRegisterInput):
    """Submit face registration (video liveness passed on client side)"""
    now = datetime.now(UAE_TZ)
    existing = await db.face_registrations.find_one({"employee_id": data.employee_id})
    
    reg_data = {
        "employee_id": data.employee_id,
        "face_descriptor": data.face_descriptor,
        "reference_image": data.reference_image,
        "status": "pending",
        "submitted_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    
    if existing:
        await db.face_registrations.update_one(
            {"employee_id": data.employee_id},
            {"$set": reg_data}
        )
    else:
        await db.face_registrations.insert_one(reg_data)
    
    return {"message": "Face registration submitted for approval", "status": "pending"}

@router.get("/attendance/face-status/{employee_id}")
async def get_face_status(employee_id: str):
    """Check face registration status for an employee"""
    reg = await db.face_registrations.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "face_descriptor": 0}  # Don't return descriptor in status check
    )
    if not reg:
        return {"status": "not_registered", "employee_id": employee_id}
    return {
        "status": reg.get("status", "pending"),
        "employee_id": employee_id,
        "submitted_at": reg.get("submitted_at"),
        "approved_at": reg.get("approved_at"),
        "approved_by": reg.get("approved_by"),
        "notes": reg.get("notes"),
        "has_reference_image": bool(reg.get("reference_image")),
    }

@router.get("/admin/face-registrations")
async def list_face_registrations(status: Optional[str] = None):
    """List face registrations for HR approval"""
    query = {}
    if status:
        query["status"] = status
    
    registrations = []
    async for reg in db.face_registrations.find(query, {"_id": 0, "face_descriptor": 0}):
        # Get employee name
        user = await db.users.find_one({"employee_id": reg["employee_id"]}, {"_id": 0, "name": 1})
        reg["employee_name"] = (user or {}).get("name", reg["employee_id"])
        registrations.append(reg)
    
    return {"registrations": registrations}

@router.post("/admin/face-approve")
async def approve_face_registration(data: FaceApprovalInput):
    """HR approves or rejects face registration"""
    now = datetime.now(UAE_TZ)
    reg = await db.face_registrations.find_one({"employee_id": data.employee_id})
    if not reg:
        raise HTTPException(status_code=404, detail="No face registration found")
    
    new_status = "approved" if data.approved else "rejected"
    update = {
        "status": new_status,
        "notes": data.notes,
        "updated_at": now.isoformat(),
    }
    if data.approved:
        update["approved_at"] = now.isoformat()
        update["approved_by"] = "HR"
    
    await db.face_registrations.update_one(
        {"employee_id": data.employee_id},
        {"$set": update}
    )
    return {"message": f"Face registration {new_status}", "employee_id": data.employee_id, "status": new_status}

@router.get("/attendance/geo-settings")
async def get_geo_settings():
    """Get geo-attendance and face settings for frontend"""
    locations = []
    async for loc in db.branch_locations.find({}, {"_id": 0}):
        locations.append(loc)
    return {
        "geo_enabled": len(locations) > 0,
        "face_enabled": True,
        "branch_locations": locations,
        "face_match_threshold": FACE_MATCH_THRESHOLD,
    }



# ============ OUT PASS (GOING OUT) ============

@router.post("/attendance/out-pass")
async def create_out_pass(request: OutPassRequest):
    """Employee requests to go out of geofence. Auto-approved. Creates audit trail."""
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    now = datetime.now(UAE_TZ)
    
    # Must be checked in
    attendance = await db.attendance.find_one({
        "employee_id": request.employee_id,
        "date": today,
        "check_in_time": {"$ne": None},
        "check_out_time": None,
    })
    if not attendance:
        raise HTTPException(status_code=400, detail="You must be checked in to request an out-pass")
    
    # Check if already has active out-pass
    active_pass = await db.out_passes.find_one({
        "employee_id": request.employee_id,
        "date": today,
        "status": "active",
    })
    if active_pass:
        raise HTTPException(status_code=400, detail="You already have an active out-pass")
    
    out_pass = {
        "pass_id": f"OP-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        "employee_id": request.employee_id,
        "date": today,
        "out_time": now,
        "in_time": None,
        "reason": request.reason or "Going out",
        "status": "active",
        "duration_minutes": None,
        "created_at": now,
    }
    await db.out_passes.insert_one(out_pass)
    
    # Update attendance record to track out-pass
    await db.attendance.update_one(
        {"_id": attendance["_id"]},
        {"$set": {"has_active_out_pass": True, "updated_at": now}}
    )
    
    return {
        "message": "Out-pass approved. You may leave the premises.",
        "pass_id": out_pass["pass_id"],
        "out_time": now.isoformat(),
        "status": "active",
    }

@router.post("/attendance/out-pass/return")
async def return_from_out_pass(request: CheckInRequest):
    """Employee returns from out-pass. Must be within geofence to return."""
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    now = datetime.now(UAE_TZ)
    
    # Find active out-pass
    active_pass = await db.out_passes.find_one({
        "employee_id": request.employee_id,
        "date": today,
        "status": "active",
    })
    if not active_pass:
        raise HTTPException(status_code=400, detail="No active out-pass found")
    
    # GPS validation for return
    if request.latitude is None or request.longitude is None:
        raise HTTPException(status_code=400, detail="Location access required to confirm return")
    
    # Validate within geofence
    user = await db.users.find_one({"employee_id": request.employee_id}, {"_id": 0, "assigned_branches": 1})
    assigned = (user or {}).get("assigned_branches", [])
    nearest_dist = float('inf')
    matched_branch = None
    branch_query = {"branch_name": {"$in": [b.upper() for b in assigned]}} if assigned else {}
    async for br_loc in db.branch_locations.find(branch_query, {"_id": 0}):
        dist = haversine_distance(request.latitude, request.longitude, br_loc["latitude"], br_loc["longitude"])
        if dist < nearest_dist:
            nearest_dist = dist
            matched_branch = br_loc
    
    radius = matched_branch.get("radius_meters", 50) if matched_branch else 50
    if not matched_branch or nearest_dist > radius:
        dist_display = round(nearest_dist, 1) if matched_branch else "?"
        raise HTTPException(status_code=400, detail=f"You are {dist_display}m away. Must be within {radius}m to confirm return.")
    
    # Close the out-pass
    out_time = active_pass["out_time"]
    if out_time.tzinfo is None:
        # MongoDB stores in UTC internally, so mark as UTC
        out_time = out_time.replace(tzinfo=timezone.utc)
    duration = round((now - out_time).total_seconds() / 60, 1)
    
    await db.out_passes.update_one(
        {"_id": active_pass["_id"]},
        {"$set": {"in_time": now, "status": "completed", "duration_minutes": duration}}
    )
    
    # Update attendance
    attendance = await db.attendance.find_one({
        "employee_id": request.employee_id, "date": today
    })
    if attendance:
        await db.attendance.update_one(
            {"_id": attendance["_id"]},
            {"$set": {"has_active_out_pass": False, "updated_at": now}}
        )
    
    return {
        "message": f"Welcome back! Out-pass closed ({duration} minutes).",
        "duration_minutes": duration,
        "status": "completed",
    }

@router.get("/attendance/out-passes/{employee_id}")
async def get_out_passes(employee_id: str, date: Optional[str] = None):
    """Get out-pass history for an employee"""
    query = {"employee_id": employee_id}
    if date:
        query["date"] = date
    else:
        query["date"] = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    
    passes = []
    async for p in db.out_passes.find(query, {"_id": 0}).sort("out_time", -1):
        for field in ("out_time", "in_time", "created_at"):
            p[field] = _to_uae_iso(p.get(field))
        passes.append(p)
    return {"passes": passes}


# ============ LOCATION HEARTBEAT & AUTO CHECK-OUT ============

@router.post("/attendance/heartbeat")
async def location_heartbeat(request: LocationHeartbeatRequest, http: Request):
    """Frontend sends GPS heartbeat every 5-10 minutes while checked in.
    If out of geofence for >1 hour (without out-pass), auto check-out."""
    from helpers.session_auth import actor_id
    me = actor_id(http)
    if me and me != str(request.employee_id):  # pt.503 — only your own phone can report your location
        raise HTTPException(status_code=403, detail="You can only send your own location")
    today = datetime.now(UAE_TZ).strftime("%Y-%m-%d")
    now = datetime.now(UAE_TZ)
    
    attendance = await db.attendance.find_one({
        "employee_id": request.employee_id,
        "date": today,
        "check_in_time": {"$ne": None},
        "check_out_time": None,
    })
    if not attendance:
        return {"status": "not_checked_in"}
    if attendance.get("source") != "mobile":  # pt.503 — a punch-machine day is never closed by the phone's location
        return {"status": "ok", "geofence": "machine_punch"}
    
    # Check if has active out-pass (skip geofence check)
    if attendance.get("has_active_out_pass"):
        return {"status": "out_pass_active", "geofence": "skipped"}
    
    # Check geofence — pt.503: against the person's own punch-in places (home store + ticked / assigned stores) AND the store
    # they actually punched in at today (it used to look at the assigned stores only, so HO staff always looked "away")
    from routes.mobile_punch import punch_places, _bkey
    user = await db.users.find_one({"employee_id": request.employee_id}, {"_id": 0, "branch_id": 1, "branch": 1, "assigned_branches": 1, "punch_stores": 1})
    places = {_bkey(b) for b in punch_places(user or {})}
    if attendance.get("geo_branch"):
        places.add(_bkey(attendance["geo_branch"]))
    nearest_dist = float('inf')
    matched_branch = None
    async for br_loc in db.branch_locations.find({}, {"_id": 0}):
        if _bkey(br_loc.get("branch_name")) not in places:
            continue
        dist = haversine_distance(request.latitude, request.longitude, br_loc["latitude"], br_loc["longitude"])
        if dist < nearest_dist:
            nearest_dist = dist
            matched_branch = br_loc
    if not matched_branch:  # none of their stores has a GPS pin — nothing to check against, never auto punch-out
        return {"status": "ok", "geofence": "no_pin"}
    
    radius = matched_branch.get("radius_meters", 50) if matched_branch else 50
    within = matched_branch and nearest_dist <= radius
    
    # Store heartbeat
    await db.attendance.update_one(
        {"_id": attendance["_id"]},
        {"$set": {
            "last_heartbeat": now,
            "last_heartbeat_lat": request.latitude,
            "last_heartbeat_lng": request.longitude,
            "last_heartbeat_within": within,
            "last_heartbeat_distance": round(nearest_dist, 1) if matched_branch else None,
        }}
    )
    
    if not within:
        # Track when they first went out of range
        first_out = attendance.get("first_out_of_range")
        if not first_out:
            await db.attendance.update_one(
                {"_id": attendance["_id"]},
                {"$set": {"first_out_of_range": now}}
            )
            return {"status": "warning", "geofence": "out_of_range", "message": "You are outside the geofence. Return within 1 hour or you will be auto checked-out."}
        else:
            # Check if out for >1 hour — pt.503: Mongo hands back UTC without a zone (it was read as UAE time → 4 h too long)
            if first_out.tzinfo is None:
                first_out = first_out.replace(tzinfo=timezone.utc)
            minutes_out = (now - first_out).total_seconds() / 60
            if minutes_out >= 60:
                # AUTO CHECK-OUT
                check_in_time = attendance.get("check_in_time")
                if check_in_time and check_in_time.tzinfo is None:
                    check_in_time = check_in_time.replace(tzinfo=timezone.utc)
                working_hours = round((now.astimezone(timezone.utc) - check_in_time.astimezone(timezone.utc)).total_seconds() / 3600, 2) if check_in_time else None
                
                await db.attendance.update_one(
                    {"_id": attendance["_id"]},
                    {"$set": {
                        "check_out_time": now,
                        "working_hours": working_hours,
                        "auto_checked_out": True,
                        "auto_checkout_reason": f"Outside geofence for {round(minutes_out)}+ minutes",
                        "updated_at": now,
                        "first_out_of_range": None,
                    }}
                )
                return {"status": "auto_checked_out", "message": f"Auto checked-out: outside geofence for {round(minutes_out)} minutes."}
            else:
                remaining = round(60 - minutes_out)
                return {"status": "warning", "geofence": "out_of_range", "minutes_remaining": remaining, "message": f"Outside geofence. Auto check-out in {remaining} minutes."}
    else:
        # Within range — clear the out-of-range timer
        if attendance.get("first_out_of_range"):
            await db.attendance.update_one(
                {"_id": attendance["_id"]},
                {"$set": {"first_out_of_range": None}}
            )
        return {"status": "ok", "geofence": "within_range"}



# ============ LEAVE MANAGEMENT ENDPOINTS ============

@router.post("/leave/request")
async def create_leave_request(request: LeaveRequest, http_request: Request = None):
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

    # pt.634 — sick leave needs the medical certificate, annual leave the ticket: no document, no request
    from routes import leave_documents as LD
    from helpers.session_auth import actor_id as _actor_id
    doc_files = await LD.staged(request.attachment_ids, {str(request.employee_id), _actor_id(http_request)} - {""})
    doc_state = await LD.check_send(request.leave_type, doc_files)
    
    # Determine approver (manager first, then director)
    approver_id = employee.get("manager_id") or employee.get("director_id")
    
    leave_id = f"LV-{datetime.now(UAE_TZ).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    now = datetime.now(UAE_TZ)
    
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
    await LD.link(leave_record, doc_files)

    if request.leave_type == "sick":  # pt.535 — a sick-note photo is due within 48 h, otherwise the day turns unpaid (pt.634: already there when attached)
        try:
            from routes.duty_roster_cover import request_sick_note
            await request_sick_note(request.employee_id, employee.get("branch_id") or "", request.start_date, leave_id, request.end_date, leave_id,
                                    file=LD.note_meta(doc_files[0]) if doc_files else None)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[leave] sick note request failed: {e}")

    # Notify the approver (pt.508 — WhatsApp once with one-tap links, e-mail with Approve / Reject buttons, e-mail reminders every 48 h)
    if approver_id:
        try:
            from routes import approval_engine
            nm = employee.get("name") or request.employee_id
            await approval_engine.request("leave", leave_id, str(approver_id), head=f"🌴 Leave request · {nm} · {request.start_date} → {request.end_date}",
                                          lead=f"{nm} asks for {days_count} day(s) of {str(request.leave_type).replace('_', ' ')} leave" + (f": {request.reason}" if request.reason else ".")
                                          + (f" {doc_state['label']} attached ({len(doc_files)} file{'s' if len(doc_files) != 1 else ''})." if doc_files
                                             else f" No {doc_state['label'].lower()} yet — it cannot be approved until it is uploaded." if doc_state["missing"] else ""),
                                          notif_type="leave_approval_needed", reference_type="leave", reference_id=leave_id)
        except Exception as e:  # noqa: BLE001 — never fail the request because of the alert
            logger.warning(f"[leave-notify] approver alert failed: {e}")

    return {
        "message": "Leave request submitted successfully",
        "leave_id": leave_id,
        "status": "pending",
        "days_count": days_count,
        "approver_id": approver_id,
        "document": doc_state,
        "attachments": [LD._public(f) for f in doc_files],
    }


@router.get("/leave/my-requests/{employee_id}")
async def get_my_leave_requests(
    employee_id: str,
    status: Optional[str] = None,
    year: Optional[int] = None,
    http_request: Request = None,
):
    """Get all leave requests for an employee"""
    if http_request is not None:   # pt.634 — own leaves only (they now carry the documents); HR / admins and the person's manager too
        from helpers.session_auth import current_actor as _who, actor_rank as _rank
        _me = _who(http_request)
        if not _me:
            raise HTTPException(status_code=401, detail="Please sign in to continue")
        if str(_me.get("employee_id")) != str(employee_id) and _rank(_me) < 999:
            _emp = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
            if str(_me.get("employee_id")) not in (str(_emp.get("manager_id") or ""), str(_emp.get("director_id") or "")):
                raise HTTPException(status_code=403, detail="You can only open your own leave requests")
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
    from routes import leave_documents as LD   # pt.634 — the documents on each request, and whether one is still missing
    from helpers.session_auth import current_actor as _cur
    await LD.decorate(requests, _cur(http_request) or {"employee_id": employee_id})
    
    # Calculate leave balance summary using accrual rules
    current_year = datetime.now(UAE_TZ).year
    current_month = datetime.now(UAE_TZ).month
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
        "leave_balance": await _shown_balance(employee_id, leave_summary),
        "year": year or current_year
    }


@router.get("/leave/pending-approvals/{approver_id}")
async def get_pending_approvals(approver_id: str, http_request: Request):
    """Get all leave requests pending approval for a manager/director"""
    from helpers.session_auth import require_self
    require_self(http_request, approver_id)   # your own approval list (HR / admins: anyone's)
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
    from routes import leave_documents as LD   # pt.634
    from helpers.session_auth import current_actor as _cur
    await LD.decorate(requests, _cur(http_request))
    from routes import leave_ticket_check as TC   # pt.637 — the approver sees the ticket date warning HR sees
    await TC.for_approver(requests)
    
    return {
        "approver_id": approver_id,
        "pending_count": len(requests),
        "requests": requests
    }


_LEAVE_DECIDER_ROLES = {"hr", "coo", "superadmin", "chairman"}


def _leave_decider(http_request: Request, leave: dict) -> str:
    """The signed-in person, and only if they are this leave's approver or HR / leadership — never the person on leave."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(http_request)
    me = str(actor.get("employee_id") or "")
    if not me:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if me == str(leave.get("employee_id") or ""):
        raise HTTPException(status_code=403, detail="You cannot approve or reject your own leave request")
    if me == str(leave.get("approver_id") or "") or actor_rank(actor) >= 999 or (actor.get("role") or "").strip().lower() in _LEAVE_DECIDER_ROLES:
        return me
    raise HTTPException(status_code=403, detail="Only this employee's approver or HR can decide this leave request")


@router.post("/leave/{leave_id}/action")
async def process_leave_action(
    leave_id: str,
    action_by: str = Query(None, description="Ignored for app calls — the signed-in person decides"),
    request: LeaveActionRequest = None,
    http_request: Request = None,
):
    """Approve or reject a leave request"""
    if request is None:
        raise HTTPException(status_code=400, detail="Request body is required")
    
    leave = await db.leave_requests.find_one({"leave_id": leave_id})
    
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if http_request is not None:   # in-process callers (one-tap approval links) pass the approver they already verified
        action_by = _leave_decider(http_request, leave)
    if not action_by:
        raise HTTPException(status_code=400, detail="action_by is required")
    
    if leave.get("status") != "pending":
        raise HTTPException(status_code=400, detail=f"Leave request is already {leave.get('status')}")
    ticket_warning = None
    if request.action == "approve":   # pt.634 — no medical certificate / ticket, no approval (app, e-mail and WhatsApp one-tap alike)
        from routes import leave_documents as LD
        await LD.require_for_approval(leave)
        from routes import leave_ticket_check as TC   # pt.637 — approved although the ticket dates differ: kept for HR (never blocks)
        ticket_warning = await TC.at_approval(leave, action_by, request.ticket_ack, "app" if http_request is not None else "link")
    
    now = datetime.now(UAE_TZ)
    
    update_data = {
        "status": "approved" if request.action == "approve" else "rejected",
        "approved_by": action_by,
        "approved_at": now,
        "updated_at": now
    }
    
    if request.action == "reject" and request.reason:
        update_data["rejection_reason"] = request.reason
    if ticket_warning:
        update_data["ticket_warning"] = ticket_warning
    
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
        # pt.417 — approved leave lands as LEAVE on any planned / published duty roster
        try:
            from routes.duty_roster import apply_leave_to_rosters
            await apply_leave_to_rosters(leave["employee_id"], leave["start_date"], leave["end_date"], leave.get("leave_type") or "", leave_id)
        except Exception as _e:  # noqa: BLE001
            logger.warning("[leave] duty roster sync failed: %s", _e)
    try:  # pt.535 — sick leave: a note is asked for (if not already); rejected → the request for a note is withdrawn
        from routes import duty_roster_cover as _cover
        if leave.get("leave_type") == "sick" and request.action == "approve":
            from routes import leave_documents as _LD   # pt.634 — the certificate on the request is the sick note
            _files = _LD.doc_files((await _LD.files_of([leave_id])).get(leave_id) or [])
            await _cover.request_sick_note(leave["employee_id"], leave.get("branch_id") or "", leave["start_date"], leave_id, leave["end_date"], leave_id,
                                           file=_LD.note_meta(_files[0]) if _files else None)
        elif request.action != "approve":
            await _cover.cancel_for_leave(leave_id)
    except Exception as _e:  # noqa: BLE001
        logger.warning("[leave] sick note sync failed: %s", _e)
    
    # Notify the employee of the decision (email + WhatsApp + push) — non-blocking
    event = "leave_approved" if request.action == "approve" else "leave_rejected"
    approver = await db.users.find_one({"employee_id": action_by}, {"_id": 0, "name": 1})
    await _safe_send_leave_notification(event, leave["employee_id"], {
        "employee_name": leave.get("employee_name") or leave.get("employee_id"),
        "leave_type": leave.get("leave_type"),
        "from_date": leave.get("start_date"),
        "to_date": leave.get("end_date"),
        "days": str(leave.get("days_count")),
        "approved_by": (approver or {}).get("name") or action_by,
        "rejection_reason": update_data.get("rejection_reason") or "—",
    })

    return {
        "message": f"Leave request {request.action}d successfully",
        "leave_id": leave_id,
        "status": update_data["status"],
        "processed_by": action_by
    }


@router.delete("/leave/{leave_id}/cancel")
async def cancel_leave_request(
    leave_id: str,
    http_request: Request,
    cancelled_by: str = Query(None, description="Ignored — the signed-in person cancels")
):
    """Cancel a pending leave request"""
    from helpers.session_auth import actor_id
    cancelled_by = actor_id(http_request)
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
            "updated_at": datetime.now(UAE_TZ)
        }}
    )
    try:  # pt.535 — withdrawn sick leave needs no sick note
        from routes.duty_roster_cover import cancel_for_leave
        await cancel_for_leave(leave_id)
    except Exception as _e:  # noqa: BLE001
        logger.warning("[leave] sick note cancel failed: %s", _e)
    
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
    now = datetime.now(UAE_TZ)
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
    now = datetime.now(UAE_TZ)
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
    current_month_now = datetime.now(UAE_TZ).month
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
        "leave_balance": await _shown_balance(employee_id, leave_balance)
    }
