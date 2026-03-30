"""
Branches API - Now backed by the masters collection (master_type='branch').
Keeps the same API contract for backward compatibility.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import uuid

from database import db

router = APIRouter(prefix="/api", tags=["Branches"])


class BranchCreate(BaseModel):
    branch_id: str
    name: str
    location: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None


class BranchUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None


def _master_to_branch(m: dict) -> dict:
    """Convert a masters document to legacy branch format."""
    meta = m.get("metadata") or {}
    return {
        "branch_id": meta.get("branch_id", ""),
        "name": m.get("value", ""),
        "location": meta.get("location", ""),
        "city": meta.get("city", ""),
        "country": meta.get("country", ""),
        "manager_id": meta.get("manager_id"),
        "director_id": meta.get("director_id"),
        "is_active": meta.get("is_active", True),
        "created_at": m.get("created_at", ""),
        "item_id": m.get("item_id", ""),
    }


@router.get("/branches")
async def get_branches():
    items = await db.masters.find({"master_type": "branch"}, {"_id": 0}).sort("value", 1).to_list(1000)
    return [_master_to_branch(m) for m in items]


@router.post("/branches")
async def create_branch(branch_data: BranchCreate):
    upper_name = branch_data.name.strip().upper()
    branch_id_upper = branch_data.branch_id.strip().upper()

    existing = await db.masters.find_one({
        "master_type": "branch",
        "$or": [
            {"value": upper_name},
            {"metadata.branch_id": branch_id_upper}
        ]
    })
    if existing:
        raise HTTPException(status_code=400, detail="Branch name or ID already exists")

    doc = {
        "item_id": str(uuid.uuid4()),
        "master_type": "branch",
        "value": upper_name,
        "metadata": {
            "branch_id": branch_id_upper,
            "location": (branch_data.location or "").strip().upper(),
            "city": "",
            "country": "",
            "manager_id": branch_data.manager_id or "",
            "director_id": branch_data.director_id or "",
            "is_active": True,
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.masters.insert_one(doc)
    doc.pop("_id", None)
    return _master_to_branch(doc)


@router.put("/branches/{branch_id}")
async def update_branch(branch_id: str, update_data: Dict):
    existing = await db.masters.find_one({"master_type": "branch", "metadata.branch_id": branch_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Branch not found")

    set_fields = {}
    if "name" in update_data and update_data["name"]:
        set_fields["value"] = update_data["name"].strip().upper()
    if "location" in update_data:
        set_fields["metadata.location"] = (update_data["location"] or "").strip().upper()
    if "manager_id" in update_data:
        set_fields["metadata.manager_id"] = update_data["manager_id"] or ""
    if "director_id" in update_data:
        set_fields["metadata.director_id"] = update_data["director_id"] or ""
    if "is_active" in update_data:
        set_fields["metadata.is_active"] = update_data["is_active"]

    if set_fields:
        await db.masters.update_one({"item_id": existing["item_id"]}, {"$set": set_fields})

    updated = await db.masters.find_one({"item_id": existing["item_id"]}, {"_id": 0})
    return _master_to_branch(updated)


@router.delete("/branches/{branch_id}")
async def delete_branch(branch_id: str):
    result = await db.masters.delete_one({"master_type": "branch", "metadata.branch_id": branch_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Branch not found")
    return {"message": "Branch deleted successfully"}


HEAD_OFFICE_BRANCH_ID = "HEADOFFICE"
RETAIL_DEPARTMENT_NAME = "Retail Sales"
