from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import uuid

from database import db
from helpers.permissions import verify_permission
from helpers.session_auth import current_actor, require_admin

router = APIRouter(prefix="/api", tags=["Profile Update Requests"])


def _me(request: Request) -> str:
    me = str(current_actor(request).get("employee_id") or "")
    if not me:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return me


async def _can_review(request: Request) -> bool:
    """HR / admins, Employees → Edit holders, or the portal's Profile Approvals page."""
    if await verify_permission(_me(request), "employees", "update"):
        return True
    try:
        await require_admin(request, "profile-approvals")
        return True
    except HTTPException:
        return False


class ProfileUpdateRequest(BaseModel):
    employee_id: str
    employee_name: str = ""
    changes: dict  # {"field_name": "new_value", ...}


class ProfileUpdateAction(BaseModel):
    action: str  # "approve" or "reject"
    reviewed_by: str = ""
    rejection_reason: str = ""


@router.post("/profile-update-requests")
async def submit_profile_update(req: ProfileUpdateRequest, request: Request):
    """Employee submits a request to update their profile."""
    if str(req.employee_id) != _me(request):
        raise HTTPException(status_code=403, detail="You can only ask for changes to your own profile")
    # Validate employee exists
    emp = await db.users.find_one({"employee_id": req.employee_id}, {"_id": 0, "name": 1, "department": 1, "branch_id": 1})
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Server-side validation
    import re
    changes = req.changes
    
    # Enforce UPPERCASE for all text fields except email (lowercase) and profile_picture (base64)
    TEXT_FIELDS_TO_UPPER = {'name', 'first_name', 'middle_name', 'last_name', 'emergency_contact', 
                           'emergency_contact_name', 'emergency_contact_relationship',
                           'nationality', 'religion', 'mother_tongue', 
                           'blood_group', 'address', 'passport_name', 'passport_number',
                           'visa_number', 'emirates_id', 'designation', 'department',
                           'marital_status', 'bank_name', 'bank_branch'}
    for field in TEXT_FIELDS_TO_UPPER:
        if field in changes and isinstance(changes[field], str):
            changes[field] = changes[field].strip().upper()
    if 'email' in changes and isinstance(changes['email'], str):
        changes['email'] = changes['email'].strip().lower()
    for _ef in ('work_email', 'personal_email'):
        if _ef in changes and isinstance(changes[_ef], str):
            changes[_ef] = changes[_ef].strip().lower()
    # Hobbies array - uppercase each item
    if 'hobbies' in changes and isinstance(changes['hobbies'], list):
        changes['hobbies'] = [h.strip().upper() for h in changes['hobbies'] if isinstance(h, str)]
    
    if "email" in changes and changes["email"]:
        if not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', changes["email"]):
            raise HTTPException(status_code=400, detail="Invalid email format - must contain @")
    if "phone" in changes and changes["phone"]:
        cleaned = re.sub(r'[\s-]', '', changes["phone"])
        if not re.match(r'^\+\d{7,15}$', cleaned):
            raise HTTPException(status_code=400, detail="Phone must start with + followed by 7-15 digits")
    if "emergency_phone" in changes and changes["emergency_phone"]:
        cleaned = re.sub(r'[\s-]', '', changes["emergency_phone"])
        if not re.match(r'^\+\d{7,15}$', cleaned):
            raise HTTPException(status_code=400, detail="Emergency phone must start with + followed by 7-15 digits")
    if "name" in changes and changes["name"]:
        if not re.match(r"^[A-Za-z\s.'-]+$", changes["name"]):
            raise HTTPException(status_code=400, detail="Name must contain only letters")
    if "emergency_contact" in changes and changes["emergency_contact"]:
        if not re.match(r"^[A-Za-z\s.'-]+$", changes["emergency_contact"]):
            raise HTTPException(status_code=400, detail="Contact name must contain only letters")

    # Check for pending request
    pending = await db.profile_update_requests.find_one({
        "employee_id": req.employee_id,
        "status": "pending"
    })
    if pending:
        raise HTTPException(status_code=400, detail="You already have a pending profile update request. Please wait for it to be reviewed.")

    request_doc = {
        "request_id": str(uuid.uuid4())[:8],
        "employee_id": req.employee_id,
        "employee_name": req.employee_name or emp.get("name", ""),
        "department": emp.get("department", ""),
        "branch_id": emp.get("branch_id", ""),
        "changes": req.changes,
        "status": "pending",
        "reviewed_by": "",
        "reviewed_at": "",
        "rejection_reason": "",
        "created_at": datetime.utcnow().isoformat(),
    }
    await db.profile_update_requests.insert_one(request_doc)

    # Notify HR (110) and superadmin
    for approver_id in ["110", "superadmin"]:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_employee_id": approver_id,
            "type": "profile_update",
            "title": "Profile Update Request",
            "message": f"{req.employee_name or emp.get('name', '')} has requested profile changes",
            "is_read": False,
            "created_at": datetime.utcnow().isoformat(),
        })

    return {"success": True, "message": "Profile update request submitted. HR will review your changes."}


@router.get("/profile-update-requests")
async def get_profile_update_requests(request: Request, status: str = None, employee_id: str = None):
    """Get profile update requests. HR/SuperAdmin sees all, employees see their own."""
    if not await _can_review(request):
        employee_id = _me(request)
    query = {}
    if status:
        query["status"] = status
    if employee_id:
        query["employee_id"] = employee_id
    requests = await db.profile_update_requests.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)
    return requests


@router.delete("/profile-update-requests/{request_id}")
async def cancel_profile_update(request_id: str, request: Request):
    """Employee cancels their own pending profile update request."""
    req = await db.profile_update_requests.find_one({"request_id": request_id}, {"_id": 0})
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if str(req.get("employee_id")) != _me(request) and not await _can_review(request):
        raise HTTPException(status_code=403, detail="You can only cancel your own request")
    if req["status"] != "pending":
        raise HTTPException(status_code=400, detail="Only pending requests can be cancelled")
    await db.profile_update_requests.delete_one({"request_id": request_id})
    return {"success": True, "message": "Profile update request cancelled"}



@router.put("/profile-update-requests/{request_id}")
async def review_profile_update(request_id: str, action: ProfileUpdateAction, request: Request):
    """HR/SuperAdmin approves or rejects a profile update request."""
    if not await _can_review(request):
        raise HTTPException(status_code=403, detail="Only HR can approve or reject profile changes")
    if action.action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="action must be approve or reject")
    action.reviewed_by = _me(request)
    req = await db.profile_update_requests.find_one({"request_id": request_id}, {"_id": 0})
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if str(req.get("employee_id")) == action.reviewed_by:
        raise HTTPException(status_code=403, detail="You cannot approve or reject your own profile change — another reviewer has to")
    if req["status"] != "pending":
        raise HTTPException(status_code=400, detail="Request already reviewed")

    update_fields = {
        "status": "approved" if action.action == "approve" else "rejected",
        "reviewed_by": action.reviewed_by,
        "reviewed_at": datetime.utcnow().isoformat(),
    }
    if action.action == "reject":
        update_fields["rejection_reason"] = action.rejection_reason

    await db.profile_update_requests.update_one(
        {"request_id": request_id},
        {"$set": update_fields}
    )

    # If approved, apply changes to user document
    if action.action == "approve":
        changes = req.get("changes", {})
        allowed_fields = ["name", "first_name", "middle_name", "last_name", "email", "work_email", "personal_email",
                         "phone", "address",
                         "emergency_contact", "emergency_phone", "emergency_contact_name",
                         "emergency_contact_relationship", "nationality", "date_of_birth",
                         "religion", "mother_tongue", "hobbies", "profile_picture",
                         "marital_status", "blood_group", "bank_name", "bank_branch", "iban",
                         "passport_number", "passport_name", "passport_issue_date", "passport_expiry",
                         "visa_number", "visa_issue_date", "visa_expiry", "emirates_id"]
        safe_changes = {k: v for k, v in changes.items() if k in allowed_fields and v}
        if safe_changes.get("work_email"):
            safe_changes["email"] = str(safe_changes["work_email"]).strip().lower()
        if safe_changes:
            safe_changes["updated_at"] = datetime.utcnow()
            await db.users.update_one(
                {"employee_id": req["employee_id"]},
                {"$set": safe_changes}
            )

    # Notify the employee
    status_text = "approved" if action.action == "approve" else "rejected"
    msg = f"Your profile update has been {status_text}."
    if action.action == "reject" and action.rejection_reason:
        msg += f" Reason: {action.rejection_reason}"

    await db.notifications.insert_one({
        "notification_id": str(uuid.uuid4()),
        "recipient_employee_id": req["employee_id"],
        "type": "profile_update_result",
        "title": f"Profile Update {status_text.title()}",
        "message": msg,
        "is_read": False,
        "created_at": datetime.utcnow().isoformat(),
    })

    return {"success": True, "message": f"Request {status_text}"}
