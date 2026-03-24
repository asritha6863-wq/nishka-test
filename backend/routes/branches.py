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

router = APIRouter(prefix="/api", tags=["Branches"])

class Branch(BaseModel):
    id: Optional[str] = None
    branch_id: str
    name: str
    location: str
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class BranchCreate(BaseModel):
    branch_id: str
    name: str
    location: str
    manager_id: Optional[str] = None
    director_id: Optional[str] = None

class BranchUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None


@router.post("/branches", response_model=Branch)
async def create_branch(branch_data: BranchCreate):
    existing = await db.branches.find_one({"branch_id": branch_data.branch_id})
    if existing:
        raise HTTPException(status_code=400, detail="Branch ID already exists")
    
    branch_dict = branch_data.dict()
    branch_dict["created_at"] = datetime.utcnow()
    
    result = await db.branches.insert_one(branch_dict)
    branch_dict["id"] = str(result.inserted_id)
    branch_dict.pop("_id", None)
    
    return Branch(**branch_dict)

@router.get("/branches", response_model=List[Branch])
async def get_branches():
    branches = await db.branches.find().to_list(1000)
    for branch in branches:
        branch["id"] = str(branch["_id"])
        branch.pop("_id")
    return [Branch(**branch) for branch in branches]

@router.put("/branches/{branch_id}")
async def update_branch(branch_id: str, update_data: Dict):
    result = await db.branches.update_one(
        {"branch_id": branch_id},
        {"$set": update_data}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    updated = await db.branches.find_one({"branch_id": branch_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    return Branch(**updated)

@router.delete("/branches/{branch_id}")
async def delete_branch(branch_id: str):
    result = await db.branches.delete_one({"branch_id": branch_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Branch not found")
    return {"message": "Branch deleted successfully"}


HEAD_OFFICE_BRANCH_ID = "HEADOFFICE"
RETAIL_DEPARTMENT_NAME = "Retail Sales"

