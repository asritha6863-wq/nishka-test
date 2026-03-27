from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.permissions import verify_permission

router = APIRouter(prefix="/api", tags=["Departments"])

class DepartmentCreate(BaseModel):
    name: str

class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    hod_id: Optional[str] = None

class Department(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: Optional[str] = None
    department_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    hod_id: Optional[str] = None
    hod_name: Optional[str] = None
    is_active: bool = True
    created_by: str = "system"  # employee_id
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime] = None
    employee_count: int = 0  # Count of employees in this department

# Audit Log Models (for COO notifications)
class AuditLog(BaseModel):
    id: Optional[str] = None
    log_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    actor_employee_id: str
    actor_role: str
    action: str  # create/update/deactivate
    entity_type: str  # department
    entity_id: str
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ============ Departments Master Routes ============

async def _create_audit_log(
    actor_employee_id: str,
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str,
    details: Optional[Dict[str, Any]] = None,
):
    log = {
        "log_id": str(uuid.uuid4()),
        "actor_employee_id": actor_employee_id,
        "actor_role": actor_role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "details": details or {},
        "created_at": datetime.utcnow(),
    }
    await db.audit_logs.insert_one(log)

@router.get("/departments", response_model=List[Department])
async def list_departments(include_inactive: bool = False):
    query: Dict[str, Any] = {}
    if not include_inactive:
        query["is_active"] = True

    docs = await db.departments.find(query).sort("name", 1).to_list(2000)
    
    # Get employee counts per department
    pipeline = [
        {"$match": {"department": {"$exists": True, "$ne": None, "$ne": ""}}},
        {"$group": {"_id": "$department", "count": {"$sum": 1}}}
    ]
    dept_counts_cursor = await db.users.aggregate(pipeline).to_list(1000)
    dept_counts = {item["_id"]: item["count"] for item in dept_counts_cursor}
    
    # Resolve HOD names
    hod_ids = [d.get("hod_id") for d in docs if d.get("hod_id")]
    hod_map = {}
    if hod_ids:
        hod_users = await db.users.find(
            {"employee_id": {"$in": hod_ids}},
            {"_id": 0, "employee_id": 1, "name": 1}
        ).to_list(100)
        hod_map = {u["employee_id"]: u["name"] for u in hod_users}
    
    result: List[Department] = []
    for d in docs:
        d["id"] = str(d["_id"])
        d.pop("_id")
        # Add employee count - match by department name
        d["employee_count"] = dept_counts.get(d["name"], 0)
        # Resolve HOD name
        d["hod_name"] = hod_map.get(d.get("hod_id", ""), None)
        d.pop("_id", None); result.append(d)
    return result

@router.post("/departments", response_model=Department)
async def create_department(data: DepartmentCreate, created_by: str):
    # Use RBAC permission system
    await verify_permission(created_by, "departments", "add")
    
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Department name is required")

    existing = await db.departments.find_one({"name": {"$regex": f"^{name}$", "$options": "i"}})
    if existing:
        # If it exists but inactive, reactivate it.
        if not existing.get("is_active", True):
            await db.departments.update_one(
                {"_id": existing["_id"]},
                {
                    "$set": {
                        "is_active": True,
                        "updated_by": created_by,
                        "updated_at": datetime.utcnow(),
                    }
                },
            )
            updated = await db.departments.find_one({"_id": existing["_id"]})
            updated["id"] = str(updated["_id"])
            updated.pop("_id")

            await _create_audit_log(
                actor_employee_id=created_by,
                actor_role="hr",
                action="reactivate",
                entity_type="department",
                entity_id=updated["department_id"],
                details={"name": updated["name"]},
            )
            updated.pop("_id", None); return updated

        raise HTTPException(status_code=400, detail="Department already exists")

    doc = {
        "department_id": str(uuid.uuid4()),
        "name": name,
        "is_active": True,
        "created_by": created_by,
        "created_at": datetime.utcnow(),
    }
    res = await db.departments.insert_one(doc)
    doc["id"] = str(res.inserted_id)

    await _create_audit_log(
        actor_employee_id=created_by,
        actor_role="hr",
        action="create",
        entity_type="department",
        entity_id=doc["department_id"],
        details={"name": name},
    )

    doc.pop("_id", None); return doc

@router.put("/departments/{department_id}", response_model=Department)
async def update_department(department_id: str, data: DepartmentUpdate, updated_by: str):
    # Allow HR, COO, SuperAdmin to manage departments
    updater = await db.users.find_one({"employee_id": updated_by})
    if not updater or updater.get("role") not in ["hr", "coo", "superadmin", "chairman", "md"]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    existing = await db.departments.find_one({"department_id": department_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Department not found")

    update: Dict[str, Any] = {}
    if data.name is not None:
        name = data.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="Department name cannot be empty")

        dup = await db.departments.find_one(
            {"department_id": {"$ne": department_id}, "name": {"$regex": f"^{name}$", "$options": "i"}}
        )
        if dup:
            raise HTTPException(status_code=400, detail="Another department with same name exists")

        update["name"] = name

    if data.is_active is not None:
        update["is_active"] = data.is_active
    
    if data.hod_id is not None:
        # Allow setting HOD to empty string to clear
        update["hod_id"] = data.hod_id if data.hod_id else None

    if not update:
        raise HTTPException(status_code=400, detail="No changes provided")

    update["updated_by"] = updated_by
    update["updated_at"] = datetime.utcnow()

    await db.departments.update_one({"department_id": department_id}, {"$set": update})
    updated = await db.departments.find_one({"department_id": department_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    
    # Resolve HOD name
    hod_id = updated.get("hod_id")
    if hod_id:
        hod_user = await db.users.find_one({"employee_id": hod_id}, {"_id": 0, "name": 1})
        updated["hod_name"] = hod_user.get("name") if hod_user else None
    else:
        updated["hod_name"] = None

    await _create_audit_log(
        actor_employee_id=updated_by,
        actor_role="hr",
        action="update",
        entity_type="department",
        entity_id=department_id,
        details=update,
    )

    updated.pop("_id", None); return updated

@router.post("/departments/{department_id}/deactivate", response_model=Department)
async def deactivate_department(department_id: str, updated_by: str):
    # Only HR can manage departments
    hr_user = await db.users.find_one({"employee_id": updated_by})
    if not hr_user or hr_user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can manage departments")
    existing = await db.departments.find_one({"department_id": department_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Department not found")

    await db.departments.update_one(
        {"department_id": department_id},
        {"$set": {"is_active": False, "updated_by": updated_by, "updated_at": datetime.utcnow()}},
    )

    updated = await db.departments.find_one({"department_id": department_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")

    await _create_audit_log(
        actor_employee_id=updated_by,
        actor_role="hr",
        action="deactivate",
        entity_type="department",
        entity_id=department_id,
        details={"name": updated["name"]},
    )

    updated.pop("_id", None); return updated

@router.get("/audit-logs", response_model=List[AuditLog])
async def list_audit_logs(entity_type: Optional[str] = None, limit: int = 50):
    query: Dict[str, Any] = {}
    if entity_type:
        query["entity_type"] = entity_type

    docs = await db.audit_logs.find(query).sort("created_at", -1).to_list(max(1, min(limit, 200)))
    result: List[AuditLog] = []
    for d in docs:
        d["id"] = str(d["_id"])
        d.pop("_id")
        result.append(AuditLog(**d))
    return result


