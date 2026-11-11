"""
Departments API - Now backed by the masters collection (master_type='department').
Keeps the same API contract for backward compatibility.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import re
import uuid

from database import db
from helpers.permissions import verify_permission

router = APIRouter(prefix="/api", tags=["Departments"])


class DepartmentCreate(BaseModel):
    name: str


class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    hod_id: Optional[str] = None
    director_id: Optional[str] = None  # pt.498 — '' clears; HO staff with a blank Director follow it
    manager_id: Optional[str] = None


class Department(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: Optional[str] = None
    department_id: str = ""
    name: str = ""
    hod_id: Optional[str] = None
    hod_name: Optional[str] = None
    is_active: bool = True
    created_by: str = "system"
    created_at: Optional[Any] = None
    updated_by: Optional[str] = None
    updated_at: Optional[Any] = None
    employee_count: int = 0


class AuditLog(BaseModel):
    id: Optional[str] = None
    log_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    actor_employee_id: str = ""
    actor_role: str = ""
    action: str = ""
    entity_type: str = ""
    entity_id: str = ""
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[Any] = None


def _master_to_dept(m: dict) -> dict:
    """Convert a masters document to legacy department format."""
    meta = m.get("metadata") or {}
    return {
        "id": m.get("item_id", ""),
        "department_id": meta.get("department_id", m.get("item_id", "")),
        "name": m.get("value", ""),
        "hod_id": meta.get("hod_id"),
        "director_id": meta.get("director_id"),
        "manager_id": meta.get("manager_id"),
        "hod_name": None,
        "is_active": meta.get("is_active", True),
        "created_by": meta.get("created_by", "system"),
        "created_at": m.get("created_at", ""),
        "updated_by": meta.get("updated_by"),
        "updated_at": meta.get("updated_at"),
        "employee_count": 0,
    }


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
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.audit_logs.insert_one(log)


@router.get("/departments")
async def list_departments(include_inactive: bool = False):
    query: Dict[str, Any] = {"master_type": "department"}
    if not include_inactive:
        query["$or"] = [
            {"metadata.is_active": True},
            {"metadata.is_active": {"$exists": False}},
        ]

    docs = await db.masters.find(query, {"_id": 0}).sort("value", 1).to_list(2000)

    # Employee counts per department name (case-insensitive)
    pipeline = [
        {"$match": {"department": {"$exists": True, "$nin": [None, ""]}}},
        {"$group": {"_id": {"$toUpper": "$department"}, "count": {"$sum": 1}}}
    ]
    dept_counts_cursor = await db.users.aggregate(pipeline).to_list(1000)
    dept_counts = {item["_id"]: item["count"] for item in dept_counts_cursor}

    # Resolve HOD names
    hod_ids = [d.get("metadata", {}).get("hod_id") for d in docs if d.get("metadata", {}).get("hod_id")]
    hod_map = {}
    if hod_ids:
        hod_users = await db.users.find(
            {"employee_id": {"$in": hod_ids}},
            {"_id": 0, "employee_id": 1, "name": 1}
        ).to_list(100)
        hod_map = {u["employee_id"]: u["name"] for u in hod_users}

    result = []
    for d in docs:
        dept = _master_to_dept(d)
        dept["employee_count"] = dept_counts.get(dept["name"].upper(), 0)
        dept["hod_name"] = hod_map.get(dept.get("hod_id") or "", None)
        result.append(dept)
    return result


@router.post("/departments")
async def create_department(data: DepartmentCreate, created_by: str):
    await verify_permission(created_by, "departments", "add")

    name = data.name.strip().upper()
    if not name:
        raise HTTPException(status_code=400, detail="Department name is required")

    existing = await db.masters.find_one({"master_type": "department", "value": {"$regex": f"^{name}$", "$options": "i"}})
    if existing:
        meta = existing.get("metadata") or {}
        if not meta.get("is_active", True):
            # Reactivate
            await db.masters.update_one(
                {"item_id": existing["item_id"]},
                {"$set": {
                    "metadata.is_active": True,
                    "metadata.updated_by": created_by,
                    "metadata.updated_at": datetime.now(timezone.utc).isoformat(),
                }}
            )
            updated = await db.masters.find_one({"item_id": existing["item_id"]}, {"_id": 0})
            dept = _master_to_dept(updated)

            await _create_audit_log(
                actor_employee_id=created_by,
                actor_role="hr",
                action="reactivate",
                entity_type="department",
                entity_id=dept["department_id"],
                details={"name": dept["name"]},
            )
            return dept

        raise HTTPException(status_code=400, detail="Department already exists")

    dept_id = str(uuid.uuid4())
    doc = {
        "item_id": str(uuid.uuid4()),
        "master_type": "department",
        "value": name,
        "metadata": {
            "department_id": dept_id,
            "hod_id": None,
            "is_active": True,
            "created_by": created_by,
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.masters.insert_one(doc)
    doc.pop("_id", None)
    dept = _master_to_dept(doc)

    await _create_audit_log(
        actor_employee_id=created_by,
        actor_role="hr",
        action="create",
        entity_type="department",
        entity_id=dept_id,
        details={"name": name},
    )
    return dept


@router.put("/departments/{department_id}")
async def update_department(department_id: str, data: DepartmentUpdate, updated_by: str):
    updater = await db.users.find_one({"employee_id": updated_by})
    if not updater or updater.get("role") not in ["hr", "coo", "superadmin", "chairman", "md"]:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    existing = await db.masters.find_one({
        "master_type": "department",
        "metadata.department_id": department_id
    })
    if not existing:
        raise HTTPException(status_code=404, detail="Department not found")

    set_fields: Dict[str, Any] = {}
    if data.name is not None:
        name = data.name.strip().upper()
        if not name:
            raise HTTPException(status_code=400, detail="Department name cannot be empty")
        dup = await db.masters.find_one({
            "master_type": "department",
            "metadata.department_id": {"$ne": department_id},
            "value": {"$regex": f"^{name}$", "$options": "i"}
        })
        if dup:
            raise HTTPException(status_code=400, detail="Another department with same name exists")
        set_fields["value"] = name

    if data.is_active is not None:
        set_fields["metadata.is_active"] = data.is_active
    if data.hod_id is not None:
        set_fields["metadata.hod_id"] = data.hod_id if data.hod_id else None
    for _k in ("director_id", "manager_id"):
        _v = getattr(data, _k)
        if _v is not None:
            if _v and not await db.users.find_one({"employee_id": _v, "is_active": {"$ne": False}}, {"_id": 1}):
                raise HTTPException(status_code=400, detail=f"Employee {_v} not found or inactive")
            set_fields[f"metadata.{_k}"] = _v or None

    if not set_fields:
        raise HTTPException(status_code=400, detail="No changes provided")

    set_fields["metadata.updated_by"] = updated_by
    set_fields["metadata.updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.masters.update_one({"item_id": existing["item_id"]}, {"$set": set_fields})
    updated = await db.masters.find_one({"item_id": existing["item_id"]}, {"_id": 0})
    dept = _master_to_dept(updated)

    # Resolve HOD name
    hod_id = (updated.get("metadata") or {}).get("hod_id")
    if hod_id:
        hod_user = await db.users.find_one({"employee_id": hod_id}, {"_id": 0, "name": 1})
        dept["hod_name"] = hod_user.get("name") if hod_user else None

    await _create_audit_log(
        actor_employee_id=updated_by,
        actor_role="hr",
        action="update",
        entity_type="department",
        entity_id=department_id,
        details=set_fields,
    )
    # pt.498 — only blank Director / Manager on this department's Head Office staff are filled; assigned staff keep theirs
    if any(k in set_fields for k in ("metadata.hod_id", "metadata.director_id", "metadata.manager_id", "value")):
        from helpers.transfers import fill_blank_heads
        _rx = {"$regex": rf"^\s*{re.escape(dept['name'])}\s*$", "$options": "i"}
        _ids = [u["employee_id"] async for u in db.users.find({"department": _rx}, {"_id": 0, "employee_id": 1})]
        dept["heads_filled"] = len(await fill_blank_heads(_ids)) if _ids else 0
    return dept


@router.post("/departments/{department_id}/deactivate")
async def deactivate_department(department_id: str, updated_by: str):
    hr_user = await db.users.find_one({"employee_id": updated_by})
    if not hr_user or hr_user.get("role") not in ["hr", "superadmin"]:
        raise HTTPException(status_code=403, detail="Only HR can manage departments")

    existing = await db.masters.find_one({
        "master_type": "department",
        "metadata.department_id": department_id
    })
    if not existing:
        raise HTTPException(status_code=404, detail="Department not found")

    await db.masters.update_one(
        {"item_id": existing["item_id"]},
        {"$set": {
            "metadata.is_active": False,
            "metadata.updated_by": updated_by,
            "metadata.updated_at": datetime.now(timezone.utc).isoformat(),
        }}
    )
    updated = await db.masters.find_one({"item_id": existing["item_id"]}, {"_id": 0})
    dept = _master_to_dept(updated)

    await _create_audit_log(
        actor_employee_id=updated_by,
        actor_role="hr",
        action="deactivate",
        entity_type="department",
        entity_id=department_id,
        details={"name": dept["name"]},
    )
    return dept


@router.get("/audit-logs")
async def list_audit_logs(entity_type: Optional[str] = None, limit: int = 50):
    query: Dict[str, Any] = {}
    if entity_type:
        query["entity_type"] = entity_type
    docs = await db.audit_logs.find(query).sort("created_at", -1).to_list(max(1, min(limit, 200)))
    result = []
    for d in docs:
        d["id"] = str(d["_id"])
        d.pop("_id")
        result.append(d)
    return result
