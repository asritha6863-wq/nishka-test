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

router = APIRouter(prefix="/api", tags=["Designations"])

DESIGNATIONS = [
    "Trainee", "Sales Trainee", "Sales Executive", "Executive",
    "Senior Sales Executive", "Assistant Sales Manager", "Assistant Manager",
    "Senior Manager", "Store Manager", "Management Trainee",
    "Assistant Store Head", "Store Head", "Cluster Head", "Zonal Head",
    "Regional Head", "National Head", "Guest Relations Executive",
    "Cashier", "Inventory Controller", "Security Officer",
    "Visual Merchandiser", "Customer Service Representative",
    "Showroom Supervisor", "Area Manager",
]

class DesignationCreate(BaseModel):
    name: str
    
class DesignationResponse(BaseModel):
    designations: List[str]
    custom_designations: List[dict]


@router.get("/designations")
async def get_designations():
    """Get list of all designations (default + custom)"""
    # Get custom designations from database
    custom_docs = await db.designations.find({}, {"_id": 0}).to_list(100)
    custom_names = [d["name"] for d in custom_docs if d.get("name")]
    
    # Combine default + custom, remove duplicates
    all_designations = list(set(DESIGNATIONS + custom_names))
    all_designations.sort()
    
    return {
        "designations": all_designations,
        "default_designations": DESIGNATIONS,
        "custom_designations": custom_docs
    }

@router.post("/designations")
async def create_designation(designation: DesignationCreate, created_by: str = "system"):
    """Add a new custom designation"""
    name = designation.name.strip()
    
    if not name:
        raise HTTPException(status_code=400, detail="Designation name cannot be empty")
    
    # Check if already exists in default or custom
    if name in DESIGNATIONS:
        raise HTTPException(status_code=400, detail="This designation already exists in default list")
    
    existing = await db.designations.find_one({"name": name})
    if existing:
        raise HTTPException(status_code=400, detail="This custom designation already exists")
    
    doc = {
        "designation_id": str(uuid.uuid4()),
        "name": name,
        "created_by": created_by,
        "created_at": datetime.utcnow(),
        "is_active": True
    }
    await db.designations.insert_one(doc)
    doc.pop("_id", None)
    
    return {"message": f"Designation '{name}' created successfully", "designation": doc}

@router.delete("/designations/{designation_name}")
async def delete_designation(designation_name: str, deleted_by: str = "system"):
    """Delete a custom designation (cannot delete default ones)"""
    if designation_name in DESIGNATIONS:
        raise HTTPException(status_code=400, detail="Cannot delete default designations")
    
    # Check if any SOP uses this designation
    sop_using = await db.sops.find_one({"designations_applicable": designation_name})
    if sop_using:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot delete - designation is used by SOP: {sop_using.get('title', sop_using.get('sop_code'))}"
        )
    
    result = await db.designations.delete_one({"name": designation_name})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Custom designation not found")
    
    return {"message": f"Designation '{designation_name}' deleted successfully"}

# Form Models
