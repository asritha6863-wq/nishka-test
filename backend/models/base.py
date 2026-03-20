# Base Models - Core Pydantic Models for the application
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid


# ============ Branch Models ============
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


# ============ Department Models ============
class DepartmentCreate(BaseModel):
    name: str

class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None

class Department(BaseModel):
    id: Optional[str] = None
    department_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    is_active: bool = True
    created_by: str = "system"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_by: Optional[str] = None
    updated_at: Optional[datetime] = None


# ============ Audit Log Models ============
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
