from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.notifications import create_notification

router = APIRouter(prefix="/api", tags=["Targets"])

class Target(BaseModel):
    id: Optional[str] = None
    target_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    employee_id: str
    question_id: str  # Which question this target is for
    form_id: str
    target_value: float
    month: int
    year: int
    created_by: str  # HR employee_id
    created_at: datetime = Field(default_factory=datetime.utcnow)

class TargetCreate(BaseModel):
    employee_id: str
    question_id: str
    form_id: str
    target_value: float
    month: int
    year: int

# Store Target Models (HR sets these per store/branch)
class StoreTarget(BaseModel):
    id: Optional[str] = None
    store_target_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    form_id: str
    question_id: str
    branch_id: str
    target_value: float
    month: int
    year: int
    created_by: str  # HR employee_id
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None

class StoreTargetCreate(BaseModel):
    form_id: str
    question_id: str
    branch_id: str
    target_value: float
    month: int
    year: int

class StoreTargetBulkCreate(BaseModel):
    form_id: str
    month: int
    year: int
    targets: List[Dict[str, Any]]  # [{question_id, branch_id, target_value}]

# Employee Target Models (Director distributes store targets to employees)
class EmployeeTarget(BaseModel):
    id: Optional[str] = None
    employee_target_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    form_id: str
    question_id: str
    branch_id: str
    employee_id: str
    target_value: float
    store_target_id: str  # Reference to the parent store target
    month: int
    year: int
    assigned_by: str  # Director employee_id
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None

class EmployeeTargetAssign(BaseModel):
    form_id: str
    question_id: str
    branch_id: str
    store_target_id: str
    month: int
    year: int
    distributions: List[Dict[str, Any]]  # [{employee_id, target_value}]

# Score Calculation Model

@router.post("/targets")
async def create_target(target_data: TargetCreate, created_by: str):
    """HR sets targets for employees"""
    target_dict = target_data.dict()
    target_dict["target_id"] = str(uuid.uuid4())
    target_dict["created_by"] = created_by
    target_dict["created_at"] = datetime.utcnow()
    
    result = await db.targets.insert_one(target_dict)
    target_dict["id"] = str(result.inserted_id)
    target_dict.pop("_id", None)
    
    return Target(**target_dict)

@router.get("/targets/employee/{employee_id}")
async def get_employee_targets(employee_id: str, form_id: Optional[str] = None):
    """Get targets for an employee"""
    query = {"employee_id": employee_id}
    if form_id:
        query["form_id"] = form_id
    
    targets = await db.targets.find(query).to_list(1000)
    for target in targets:
        target["id"] = str(target["_id"])
        target.pop("_id")
    return [Target(**target) for target in targets]

@router.put("/targets/{target_id}")
async def update_target(target_id: str, target_value: float):
    """Update target value"""
    result = await db.targets.update_one(
        {"target_id": target_id},
        {"$set": {"target_value": target_value}}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Target not found")
    
    updated = await db.targets.find_one({"target_id": target_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    return Target(**updated)

@router.delete("/targets/{target_id}")
async def delete_target(target_id: str):
    """Delete target"""
    result = await db.targets.delete_one({"target_id": target_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Target not found")
    return {"message": "Target deleted successfully"}

@router.post("/targets/bulk")
async def create_bulk_targets(targets: List[TargetCreate], created_by: str):
    """Create multiple targets at once"""
    target_docs = []
    for target_data in targets:
        target_dict = target_data.dict()
        target_dict["target_id"] = str(uuid.uuid4())
        target_dict["created_by"] = created_by
        target_dict["created_at"] = datetime.utcnow()
        target_docs.append(target_dict)
    
    if target_docs:
        await db.targets.insert_many(target_docs)
    
    return {"message": f"Created {len(target_docs)} targets successfully"}

# ============ Store Target APIs (HR sets store-level targets) ============

@router.post("/store-targets")
async def create_store_target(data: StoreTargetCreate, created_by: str):
    """HR sets a target for a specific store/branch for a question in a form"""
    user = await db.users.find_one({"employee_id": created_by})
    if not user or user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can set store targets")
    
    # Upsert: update if exists, create if not
    existing = await db.store_targets.find_one({
        "form_id": data.form_id,
        "question_id": data.question_id,
        "branch_id": data.branch_id,
        "month": data.month,
        "year": data.year
    })
    
    if existing:
        await db.store_targets.update_one(
            {"_id": existing["_id"]},
            {"$set": {"target_value": data.target_value, "updated_at": datetime.utcnow()}}
        )
        updated = await db.store_targets.find_one({"_id": existing["_id"]})
        return serialize_doc(updated)
    
    doc = {
        "store_target_id": str(uuid.uuid4()),
        "form_id": data.form_id,
        "question_id": data.question_id,
        "branch_id": data.branch_id,
        "target_value": data.target_value,
        "month": data.month,
        "year": data.year,
        "created_by": created_by,
        "created_at": datetime.utcnow()
    }
    result = await db.store_targets.insert_one(doc)
    doc["id"] = str(result.inserted_id)
    doc.pop("_id", None)
    return doc

@router.post("/store-targets/bulk")
async def create_bulk_store_targets(data: StoreTargetBulkCreate, created_by: str):
    """HR sets targets for multiple stores/questions at once"""
    user = await db.users.find_one({"employee_id": created_by})
    if not user or user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can set store targets")
    
    created = 0
    updated = 0
    for t in data.targets:
        existing = await db.store_targets.find_one({
            "form_id": data.form_id,
            "question_id": t["question_id"],
            "branch_id": t["branch_id"],
            "month": data.month,
            "year": data.year
        })
        
        if existing:
            await db.store_targets.update_one(
                {"_id": existing["_id"]},
                {"$set": {"target_value": t["target_value"], "updated_at": datetime.utcnow()}}
            )
            updated += 1
        else:
            doc = {
                "store_target_id": str(uuid.uuid4()),
                "form_id": data.form_id,
                "question_id": t["question_id"],
                "branch_id": t["branch_id"],
                "target_value": t["target_value"],
                "month": data.month,
                "year": data.year,
                "created_by": created_by,
                "created_at": datetime.utcnow()
            }
            await db.store_targets.insert_one(doc)
            created += 1
    
    # Notify directors of the relevant branches
    branch_ids = list(set(t["branch_id"] for t in data.targets))
    for branch_id in branch_ids:
        directors = await db.users.find({"branch_id": branch_id, "role": "director"}).to_list(100)
        for director in directors:
            await create_notification(
                recipient_employee_id=director["employee_id"],
                title="New Store Targets Set",
                message=f"HR has set new targets for your store. Please distribute them to your team.",
                notification_type="store_targets_set",
                reference_type="form",
                reference_id=data.form_id
            )
    
    return {"message": f"Created {created}, updated {updated} store targets"}

@router.get("/store-targets/form/{form_id}")
async def get_form_store_targets(form_id: str, month: Optional[int] = None, year: Optional[int] = None):
    """Get all store targets for a form"""
    query = {"form_id": form_id}
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    
    targets = await db.store_targets.find(query).to_list(5000)
    return [serialize_doc(t) for t in targets]

@router.get("/store-targets/branch/{branch_id}")
async def get_branch_store_targets(branch_id: str, form_id: Optional[str] = None, month: Optional[int] = None, year: Optional[int] = None):
    """Get store targets for a specific branch"""
    query = {"branch_id": branch_id}
    if form_id:
        query["form_id"] = form_id
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    
    targets = await db.store_targets.find(query).to_list(5000)
    return [serialize_doc(t) for t in targets]

@router.delete("/store-targets/{store_target_id}")
async def delete_store_target(store_target_id: str, deleted_by: str):
    """HR deletes a store target"""
    user = await db.users.find_one({"employee_id": deleted_by})
    if not user or user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can delete store targets")
    
    result = await db.store_targets.delete_one({"store_target_id": store_target_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Store target not found")
    
    # Also delete any employee distributions based on this
    await db.employee_targets.delete_many({"store_target_id": store_target_id})
    
    return {"message": "Store target and related distributions deleted"}

# ============ Employee Target Distribution APIs (Director assigns) ============

@router.post("/employee-targets/distribute")
async def distribute_targets(data: EmployeeTargetAssign, assigned_by: str):
    """Director distributes store-level targets to individual employees"""
    user = await db.users.find_one({"employee_id": assigned_by})
    if not user or user.get("role") not in ("director", "hr", "coo"):
        raise HTTPException(status_code=403, detail="Only Director/HR/COO can distribute targets")
    
    # Validate store target exists
    store_target = await db.store_targets.find_one({"store_target_id": data.store_target_id})
    if not store_target:
        raise HTTPException(status_code=404, detail="Store target not found")
    
    # Validate total distribution doesn't exceed store target
    total_distributed = sum(d["target_value"] for d in data.distributions)
    if total_distributed > store_target["target_value"] * 1.001:  # small tolerance for float
        raise HTTPException(
            status_code=400, 
            detail=f"Total distributed ({total_distributed}) exceeds store target ({store_target['target_value']})"
        )
    
    # Delete existing distributions for this store target
    await db.employee_targets.delete_many({
        "store_target_id": data.store_target_id,
        "form_id": data.form_id,
        "question_id": data.question_id
    })
    
    # Create new distributions
    created = 0
    for dist in data.distributions:
        if dist["target_value"] <= 0:
            continue
        doc = {
            "employee_target_id": str(uuid.uuid4()),
            "form_id": data.form_id,
            "question_id": data.question_id,
            "branch_id": data.branch_id,
            "employee_id": dist["employee_id"],
            "target_value": dist["target_value"],
            "store_target_id": data.store_target_id,
            "month": data.month,
            "year": data.year,
            "assigned_by": assigned_by,
            "created_at": datetime.utcnow()
        }
        await db.employee_targets.insert_one(doc)
        created += 1
    
    # Notify employees
    for dist in data.distributions:
        if dist["target_value"] > 0:
            await create_notification(
                recipient_employee_id=dist["employee_id"],
                title="Target Assigned",
                message=f"Your director has assigned you a target of {dist['target_value']}. Check your assessments for details.",
                notification_type="target_assigned",
                reference_type="form",
                reference_id=data.form_id
            )
    
    return {"message": f"Distributed targets to {created} employees"}

@router.get("/employee-targets/branch/{branch_id}")
async def get_branch_employee_targets(branch_id: str, form_id: Optional[str] = None, month: Optional[int] = None, year: Optional[int] = None):
    """Get all employee target distributions for a branch"""
    query = {"branch_id": branch_id}
    if form_id:
        query["form_id"] = form_id
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    
    targets = await db.employee_targets.find(query).to_list(5000)
    return [serialize_doc(t) for t in targets]

@router.get("/employee-targets/employee/{employee_id}")
async def get_employee_individual_targets(employee_id: str, form_id: Optional[str] = None, month: Optional[int] = None, year: Optional[int] = None):
    """Get targets assigned to a specific employee"""
    query = {"employee_id": employee_id}
    if form_id:
        query["form_id"] = form_id
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    
    targets = await db.employee_targets.find(query).to_list(5000)
    return [serialize_doc(t) for t in targets]

@router.get("/store-targets/{store_target_id}/distribution-summary")
async def get_distribution_summary(store_target_id: str):
    """Get distribution summary for a store target - shows how much is distributed vs total"""
    store_target = await db.store_targets.find_one({"store_target_id": store_target_id})
    if not store_target:
        raise HTTPException(status_code=404, detail="Store target not found")
    
    distributions = await db.employee_targets.find({"store_target_id": store_target_id}).to_list(500)
    total_distributed = sum(d.get("target_value", 0) for d in distributions)
    
    # Get employee names
    employee_distributions = []
    for d in distributions:
        emp = await db.users.find_one({"employee_id": d["employee_id"]})
        employee_distributions.append({
            "employee_id": d["employee_id"],
            "employee_name": emp["name"] if emp else "Unknown",
            "target_value": d["target_value"],
            "employee_target_id": d["employee_target_id"]
        })
    
    return {
        "store_target_id": store_target_id,
        "store_target_value": store_target["target_value"],
        "total_distributed": total_distributed,
        "remaining": store_target["target_value"] - total_distributed,
        "is_fully_distributed": abs(total_distributed - store_target["target_value"]) < 0.01,
        "distributions": employee_distributions
    }

