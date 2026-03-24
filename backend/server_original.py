from fastapi import FastAPI, APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Union
from datetime import datetime, timedelta
from bson import ObjectId
import bcrypt
import uuid

# Optional: emergentintegrations only available in Emergent environment
try:
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    EMERGENT_AVAILABLE = True
except ImportError:
    EMERGENT_AVAILABLE = False
    LlmChat = None
    UserMessage = None

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection with error handling for production
mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
db_name = os.environ.get('DB_NAME', 'test_database')

try:
    client = AsyncIOMotorClient(mongo_url, serverSelectionTimeoutMS=5000)
    db = client[db_name]
except Exception as e:
    logging.error(f"Failed to connect to MongoDB: {e}")
    raise

# Get LLM Key
EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY')

# Create the main app
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Health check endpoint for Kubernetes
@api_router.get("/health")
async def health_check():
    """Health check endpoint for deployment readiness"""
    try:
        # Test MongoDB connection
        await client.admin.command('ping')
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": "disconnected", "error": str(e)}

# ============ Pydantic Models ============

# Branch Models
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


# Department Models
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

# User Models
class UserCreate(BaseModel):
    """Basic user creation - for backward compatibility"""
    employee_id: str
    name: str
    email: str
    password: str
    role: str  # "superadmin", "hr", "chairman", "coo", "director", "manager", "hod", "employee"
    designation: Optional[str] = None
    branch_id: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    hod_id: Optional[str] = None
    department: Optional[str] = None
    profile_picture: Optional[str] = None
    reviewer_1: Optional[str] = None
    reviewer_2: Optional[str] = None
    reviewer_3: Optional[str] = None

# Comprehensive Employee Model with all fields
class EmployeeCreateFull(BaseModel):
    """Full employee creation with all personal, employment, and salary details"""
    # === BASIC INFO ===
    employee_id: str
    password: str
    
    # === PERSONAL INFORMATION ===
    first_name: str
    middle_name: Optional[str] = None
    last_name: str
    personal_email: Optional[str] = None
    work_email: str
    mobile_number: str
    alternate_phone: Optional[str] = None
    date_of_birth: Optional[str] = None  # ISO date string
    gender: Optional[str] = None  # Male, Female, Other
    nationality: Optional[str] = None
    blood_group: Optional[str] = None
    marital_status: Optional[str] = None  # Single, Married, Divorced, Widowed
    religion: Optional[str] = None
    profile_picture: Optional[str] = None  # Base64 or URL
    
    # === ADDRESS DETAILS ===
    current_address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    permanent_address: Optional[str] = None
    home_country_address: Optional[str] = None
    
    # === IDENTITY DOCUMENTS (UAE) ===
    passport_number: Optional[str] = None
    passport_expiry: Optional[str] = None
    passport_issue_country: Optional[str] = None
    emirates_id: Optional[str] = None
    emirates_id_expiry: Optional[str] = None
    visa_number: Optional[str] = None
    visa_type: Optional[str] = None  # Employment, Visit, Residence
    visa_expiry: Optional[str] = None
    labour_card_number: Optional[str] = None
    labour_card_expiry: Optional[str] = None
    
    # === EMPLOYMENT INFORMATION ===
    branch_id: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    role: str  # System role for access
    date_of_joining: Optional[str] = None
    employment_type: Optional[str] = "full_time"  # full_time, part_time, contract, intern
    probation_months: Optional[int] = None
    probation_end_date: Optional[str] = None
    confirmed_date: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    hod_id: Optional[str] = None
    shift: Optional[str] = None
    work_schedule: Optional[str] = None  # 5-day, 6-day, rotational
    reviewer_1: Optional[str] = None
    reviewer_2: Optional[str] = None
    reviewer_3: Optional[str] = None
    
    # === SALARY & COMPENSATION ===
    basic_salary: Optional[float] = None
    housing_allowance: Optional[float] = None
    transport_allowance: Optional[float] = None
    food_allowance: Optional[float] = None
    phone_allowance: Optional[float] = None
    other_allowances: Optional[float] = None
    payment_mode: Optional[str] = None  # bank_transfer, cash, wps
    pay_frequency: Optional[str] = "monthly"  # monthly, weekly, bi-weekly
    
    # === BANK DETAILS ===
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    iban: Optional[str] = None
    bank_branch: Optional[str] = None
    swift_code: Optional[str] = None
    wps_person_id: Optional[str] = None  # UAE WPS
    
    # === EMERGENCY CONTACT ===
    emergency_contact_name: Optional[str] = None
    emergency_contact_relationship: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    emergency_contact_email: Optional[str] = None
    emergency_contact_address: Optional[str] = None
    
    # === FAMILY DETAILS ===
    spouse_name: Optional[str] = None
    spouse_contact: Optional[str] = None
    number_of_dependents: Optional[int] = None
    children_details: Optional[List[dict]] = None  # [{name, dob, gender}]
    
    # === INSURANCE ===
    medical_insurance_number: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_card_expiry: Optional[str] = None
    coverage_type: Optional[str] = None  # basic, enhanced, premium
    dependents_covered: Optional[int] = None
    
    # === ASSETS ===
    company_laptop: Optional[str] = None  # Serial number
    company_phone: Optional[str] = None  # IMEI
    company_vehicle: Optional[str] = None  # Plate number
    locker_number: Optional[str] = None
    uniform_size: Optional[str] = None
    access_card_number: Optional[str] = None
    biometric_id: Optional[str] = None
    
    # === DOCUMENTS (Base64 or URLs) ===
    passport_copy: Optional[str] = None
    emirates_id_copy: Optional[str] = None
    visa_copy: Optional[str] = None
    education_certificates: Optional[List[str]] = None
    experience_letters: Optional[List[str]] = None
    other_documents: Optional[List[dict]] = None  # [{name, url}]
    
    # === SKILLS & TRAINING ===
    skills: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    certifications: Optional[List[dict]] = None  # [{name, issuer, date, expiry}]
    training_records: Optional[List[dict]] = None  # [{name, date, provider}]

class User(BaseModel):
    id: Optional[str] = None
    employee_id: str
    name: str
    email: str
    role: str
    designation: Optional[str] = None  # Job title
    branch_id: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    hod_id: Optional[str] = None
    department: Optional[str] = None
    profile_picture: Optional[str] = None  # Base64 encoded image
    reviewer_1: Optional[str] = None  # First level approver employee_id
    reviewer_2: Optional[str] = None  # Second level approver employee_id
    reviewer_3: Optional[str] = None  # Third level approver employee_id (optional)
    created_at: datetime = Field(default_factory=datetime.utcnow)

class UserLogin(BaseModel):
    employee_id: str
    password: str

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    designation: Optional[str] = None  # Job title
    branch_id: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    hod_id: Optional[str] = None
    department: Optional[str] = None
    profile_picture: Optional[str] = None  # Base64 encoded image (< 500KB)
    reviewer_1: Optional[str] = None  # First level approver employee_id
    reviewer_2: Optional[str] = None  # Second level approver employee_id
    reviewer_3: Optional[str] = None  # Third level approver employee_id (optional)

# List of valid designations
DESIGNATIONS = [
    "Trainee",
    "Sales Trainee",
    "Sales Executive",
    "Executive",
    "Senior Sales Executive",
    "Assistant Sales Manager",
    "Assistant Manager",
    "Senior Manager",
    "Store Manager",
    "Management Trainee",
    "Assistant Store Head",
    "Store Head",
    "Cluster Head",
    "Zonal Head",
    "Regional Head",
    "National Head",
    "Guest Relations Executive",
    "Cashier",
    "Inventory Controller",
    "Security Officer",
    "Visual Merchandiser",
    "Customer Service Representative",
    "Showroom Supervisor",
    "Area Manager",
]

# Pydantic models for Designation management
class DesignationCreate(BaseModel):
    name: str
    
class DesignationResponse(BaseModel):
    designations: List[str]
    custom_designations: List[dict]

@api_router.get("/designations")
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

@api_router.post("/designations")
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

@api_router.delete("/designations/{designation_name}")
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
class Question(BaseModel):
    question_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    question_text: str
    question_type: str  # "text", "rating", "scoring", "multiple_choice", "sales_target", "expense_target", "gp_target"
    max_marks: float
    weightage: float
    question_category: Optional[str] = "quantitative"  # "quantitative" or "qualitative"
    product_category: Optional[str] = None
    custom_options: Optional[List[dict]] = None  # [{label: "Option A", marks: 10}, ...]  # "gold", "diamond", "precia", "uncut", "platinum", "silver", "scheme", "leads", "google_reviews"
    measurement_unit: Optional[str] = None  # "grams", "aed", "numbers"
    options: Optional[List[str]] = None  # for multiple_choice
    rating_scale: Optional[int] = None  # e.g., 5 for 1-5, 10 for 1-10
    is_mandatory: bool = True
    order_index: int = 0
    # Scoring configuration
    cap_percentage: Optional[float] = 120.0  # For sales targets (default 120%)
    optimal_min: Optional[float] = 90.0  # For expense targets (default 90%)
    optimal_max: Optional[float] = 100.0  # For expense targets (default 100%)
    overspend_max: Optional[float] = 150.0  # For expense targets (default 150%)
    overspend_marks_percentage: Optional[float] = 75.0  # Marks for overspend (default 75%)

class FormCreate(BaseModel):
    title: str
    description: str
    form_type: str  # "monthly", "quarterly", "annual"
    department: Optional[str] = None  # if department-specific
    quantitative_weightage: Optional[float] = 70.0  # % for quantitative questions
    qualitative_weightage: Optional[float] = 30.0  # % for qualitative questions
    questions: List[Question]
    quarter: Optional[str] = None  # Q1, Q2, Q3, Q4 for quarterly forms
    year: Optional[int] = None  # Year for quarterly forms

class Form(BaseModel):
    id: Optional[str] = None
    form_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    form_type: str
    department: Optional[str] = None
    quantitative_weightage: Optional[float] = 70.0
    qualitative_weightage: Optional[float] = 30.0
    created_by: str  # HR employee_id
    status: str = "draft"  # draft, pending_approval, approved, rejected, published, recalled, archived
    approval_status: Optional[str] = None  # pending, approved, rejected
    approved_by: Optional[str] = None  # COO employee_id
    approval_date: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    questions: List[Question]
    created_at: datetime = Field(default_factory=datetime.utcnow)
    published_at: Optional[datetime] = None
    recalled_at: Optional[datetime] = None
    recalled_by: Optional[str] = None
    quarter: Optional[str] = None  # Q1, Q2, Q3, Q4 for quarterly forms
    year: Optional[int] = None  # Year for quarterly forms

class FormUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    quantitative_weightage: Optional[float] = None
    qualitative_weightage: Optional[float] = None
    questions: Optional[List[Question]] = None

class FormApprovalRequest(BaseModel):
    action: str  # approve, reject
    reason: Optional[str] = None  # Required for rejection

class FormRecallRequest(BaseModel):
    reason: Optional[str] = None

# Form Assignment Models
class FormAssignmentCreate(BaseModel):
    form_id: str
    assigned_to: Union[List[str], str]  # List of employee_ids or "all"
    start_date: datetime
    end_date: datetime

class FormAssignment(BaseModel):
    id: Optional[str] = None
    assignment_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    form_id: str
    assigned_to: List[str]  # List of employee_ids
    start_date: datetime
    end_date: datetime
    status: str = "active"  # active, expired, completed
    assigned_by: str  # HR employee_id
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Target Models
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
class ScoreResult(BaseModel):
    question_id: str
    question_text: str
    target_value: float
    achieved_value: float
    achievement_percentage: float
    capped_percentage: float
    weightage: float
    score: float
    max_possible_score: float

# Response Models
class Answer(BaseModel):
    question_id: str
    answer: Any  # Can be string, number, or selected option
    target_value: Optional[float] = None  # For target-based questions
    achieved_value: Optional[float] = None  # Employee's achievement
    achievement_percentage: Optional[float] = None  # Auto-calculated
    calculated_marks: Optional[float] = None  # Auto-calculated based on percentage

class ResponseCreate(BaseModel):
    form_id: str
    assignment_id: str
    employee_id: str  # Person being assessed
    answers: List[Answer]

class Response(BaseModel):
    id: Optional[str] = None
    response_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    form_id: str
    assignment_id: str
    employee_id: str  # Person being assessed
    responder_id: str  # Person filling the form
    responder_role: str  # employee, manager, director, hod, coo, chairman
    answers: List[Answer]
    status: str = "draft"  # draft, submitted
    submitted_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Sales Achievement Models (ERP Integration)
class SalesAchievement(BaseModel):
    id: Optional[str] = None
    employee_id: str
    branch_id: str
    date: datetime
    sales_amount: float
    category: str  # gold, diamond, platinum, silver, studded, investment, etc.
    incentive_earned: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Product Categories (synced from ERP or manually added)
class ProductCategory(BaseModel):
    id: Optional[str] = None
    category_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str  # Gold, Diamond, Platinum, Silver, etc.
    display_name: str
    color: str = "#D4AF37"  # For UI display
    is_active: bool = True
    sort_order: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Additional Metrics (Google Reviews, Leads, etc. - entered by HR)
class AdditionalMetric(BaseModel):
    id: Optional[str] = None
    metric_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    employee_id: str
    branch_id: Optional[str] = None
    metric_type: str  # "google_review", "lead", "customer_feedback", etc.
    value: float  # Rating for reviews, count for leads
    details: Optional[str] = None  # Additional notes
    date: datetime
    entered_by: str  # HR employee_id who entered this
    created_at: datetime = Field(default_factory=datetime.utcnow)

class AdditionalMetricCreate(BaseModel):
    employee_id: str
    branch_id: Optional[str] = None
    metric_type: str
    value: float
    details: Optional[str] = None
    date: datetime

# Notification Models
class Notification(BaseModel):
    id: Optional[str] = None
    notification_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    recipient_employee_id: str
    recipient_role: Optional[str] = None  # Target specific role (e.g., all HRs)
    title: str
    message: str
    notification_type: str  # form_published, form_approved, form_rejected, assessment_assigned, etc.
    reference_type: Optional[str] = None  # form, assessment, user
    reference_id: Optional[str] = None
    is_read: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

class NotificationCreate(BaseModel):
    recipient_employee_id: Optional[str] = None  # Specific user
    recipient_role: Optional[str] = None  # Target role (e.g., 'hr', 'coo')
    title: str
    message: str
    notification_type: str
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None

# Module Permission Models
class ModulePermission(BaseModel):
    role: str  # employee, manager, director, hr, hod, coo, chairman
    modules: Dict[str, bool]  # {module_key: enabled}
    updated_by: Optional[str] = None
    updated_at: Optional[datetime] = None

class ModulePermissionUpdate(BaseModel):
    modules: Dict[str, bool]  # {module_key: enabled}

# Default module permissions per role
# Note: hr_team, sop, tickets are set to True for all roles by default
DEFAULT_MODULE_PERMISSIONS = {
    "employee": {
        "sales": False,
        "forms": False,
        "hr_team": False,
        "sop": True,
        "incentives": False,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": False,
        "quarterly": False,
        "workflows": False,
        "reports": False,
        "incidents": False,
        "branch-performance": False,
    },
    "manager": {
        "sales": True,
        "forms": True,
        "hr_team": True,  # HR Hub accessible to all
        "sop": True,  # SOP Hub accessible to all
        "incentives": True,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": False,
        "quarterly": False,
        "workflows": False,
        "reports": False,
        "incidents": True,
    },
    "director": {
        "sales": True,
        "forms": True,
        "hr_team": True,  # HR Hub accessible to all
        "sop": True,  # SOP Hub accessible to all
        "incentives": True,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": True,
        "quarterly": True,
        "workflows": False,
        "reports": True,
        "incidents": True,
    },
    "hr": {
        "sales": True,
        "forms": True,
        "hr_team": True,
        "sop": True,
        "incentives": True,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": True,
        "quarterly": True,
        "workflows": True,
        "reports": True,
        "incidents": True,
    },
    "hod": {
        "sales": True,
        "forms": True,
        "hr_team": True,  # HR Hub accessible to all
        "sop": True,  # SOP Hub accessible to all
        "incentives": True,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": True,
        "quarterly": True,
        "workflows": False,
        "reports": True,
        "incidents": True,
    },
    "coo": {
        "sales": True,
        "forms": True,
        "hr_team": True,
        "sop": True,
        "incentives": True,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": True,
        "quarterly": True,
        "workflows": True,
        "reports": True,
        "incidents": True,
    },
    "chairman": {
        "sales": True,
        "forms": True,
        "hr_team": True,
        "sop": True,
        "incentives": True,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": True,
        "quarterly": True,
        "workflows": False,
        "reports": True,
        "incidents": True,
    },
    "superadmin": {
        "sales": True,
        "forms": True,
        "hr_team": True,
        "sop": True,
        "incentives": True,
        "attendance": True,
        "tasks": True,
        "tickets": True,
        "appraisals": True,
        "quarterly": True,
        "workflows": True,
        "reports": True,
        "incidents": True,
    },
}

# ============ Helper Functions ============

def serialize_doc(doc: Dict) -> Dict:
    """Convert MongoDB document to JSON-serializable format by converting ObjectId to string"""
    if doc is None:
        return None
    result = {}
    for key, value in doc.items():
        if key == "_id":
            result["id"] = str(value)
        elif isinstance(value, ObjectId):
            result[key] = str(value)
        elif isinstance(value, datetime):
            result[key] = value.isoformat()
        elif isinstance(value, dict):
            result[key] = serialize_doc(value)
        elif isinstance(value, list):
            result[key] = [serialize_doc(item) if isinstance(item, dict) else item for item in value]
        else:
            result[key] = value
    return result

# ============ Score Calculation Settings ============

# Default score weights configuration
DEFAULT_SCORE_WEIGHTS = {
    "employee": {
        "self": 0.20,      # 20% weight for self-assessment
        "reviewer_1": 0.30, # 30% weight for manager
        "reviewer_2": 0.50  # 50% weight for director (final)
    },
    "manager": {
        "self": 0.20,      # 20% weight for self-assessment
        "reviewer_1": 0.40, # 40% weight for director
        "reviewer_2": 0.40  # 40% weight for COO (final)
    },
    "director": {
        "self": 0.20,      # 20% weight for self-assessment
        "reviewer_1": 0.40, # 40% weight for COO
        "reviewer_2": 0.40  # 40% weight for Chairman (final)
    },
    "hod": {
        "self": 0.20,
        "reviewer_1": 0.40,
        "reviewer_2": 0.40
    }
}

class ScoreWeightsUpdate(BaseModel):
    employee: Optional[Dict[str, float]] = None
    manager: Optional[Dict[str, float]] = None
    director: Optional[Dict[str, float]] = None
    hod: Optional[Dict[str, float]] = None


async def get_score_weights() -> Dict:
    """Get score calculation weights from database or return defaults"""
    settings = await db.settings.find_one({"setting_type": "score_weights"})
    if settings:
        weights = settings.get("weights", {})
        # Merge with defaults to ensure all roles have weights
        for role in DEFAULT_SCORE_WEIGHTS:
            if role not in weights:
                weights[role] = DEFAULT_SCORE_WEIGHTS[role]
        return weights
    return DEFAULT_SCORE_WEIGHTS


async def calculate_weighted_final_score(
    self_score: float,
    reviewer_1_score: Optional[float],
    reviewer_2_score: Optional[float],
    employee_role: str
) -> float:
    """
    Calculate weighted final score based on configurable weights.
    
    For Employee: Self (20%) + Manager (30%) + Director (50%)
    For Manager: Self (20%) + Director (40%) + COO (40%)
    For Director: Self (20%) + COO (40%) + Chairman (40%)
    """
    weights = await get_score_weights()
    role_weights = weights.get(employee_role.lower(), DEFAULT_SCORE_WEIGHTS.get("employee"))
    
    total_weight = 0
    weighted_sum = 0
    
    # Self score
    if self_score is not None:
        weighted_sum += self_score * role_weights.get("self", 0.20)
        total_weight += role_weights.get("self", 0.20)
    
    # Reviewer 1 score (Manager for employee, Director for manager, etc.)
    if reviewer_1_score is not None:
        weighted_sum += reviewer_1_score * role_weights.get("reviewer_1", 0.30)
        total_weight += role_weights.get("reviewer_1", 0.30)
    
    # Reviewer 2 score (Director for employee, COO for manager, etc.)
    if reviewer_2_score is not None:
        weighted_sum += reviewer_2_score * role_weights.get("reviewer_2", 0.50)
        total_weight += role_weights.get("reviewer_2", 0.50)
    
    # Normalize if not all reviewers have reviewed yet
    if total_weight > 0:
        return round(weighted_sum / total_weight * (role_weights.get("self", 0.20) + role_weights.get("reviewer_1", 0.30) + role_weights.get("reviewer_2", 0.50)), 2)
    
    return self_score or 0


# ============ Scheme Incentive Models ============

class SchemeIncentiveRecord(BaseModel):
    employee_id: str
    employee_name: str
    store_branch: Optional[str] = None
    customer_name: str
    scheme_type: str  # "Golden Bonanza" or "Golden Future"
    scheme_id: str  # Unique identifier
    invoice_number: str
    invoice_date: str  # YYYY-MM-DD
    first_installment_amount: float
    total_scheme_value: Optional[float] = None
    installments_paid: int = 1
    scheme_status: str = "Active"  # Active, Closed, Completed
    closure_date: Optional[str] = None
    last_installment_date: Optional[str] = None
    week_number: Optional[int] = None
    year: Optional[int] = None

class SchemeIncentiveUpload(BaseModel):
    records: List[SchemeIncentiveRecord]
    uploaded_by: str

class SchemePaymentRecord(BaseModel):
    employee_id: str
    amount: float
    payment_date: str
    payment_reference: Optional[str] = None
    paid_by: str
    notes: Optional[str] = None
    incentive_type: Optional[str] = "scheme"  # "scheme", "sales", "bonus", "manual", "other"

# Scheme Target Models
class SchemeTargetCreate(BaseModel):
    branch_id: str
    employee_id: Optional[str] = None  # If None, it's a branch-level target
    scheme_type: str  # "Golden Bonanza", "Golden Future", "All"
    target_count: int  # Number of schemes to achieve
    target_amount: float  # Total scheme value target
    period_type: str  # "weekly", "monthly", "yearly"
    period_start: str  # YYYY-MM-DD
    period_end: str  # YYYY-MM-DD
    set_by: str  # Director/HR employee_id

class SchemePayoutBatch(BaseModel):
    payout_date: str  # YYYY-MM-DD
    period_start: str  # Start of period being paid
    period_end: str  # End of period being paid
    processed_by: str  # HR employee_id
    notes: Optional[str] = None

# ===========================================
# SOP (Standard Operating Procedure) Models
# ===========================================

class SOPStep(BaseModel):
    step_no: int
    step_title: str
    step_description: str
    attachment_url: Optional[str] = None

class SOPCreate(BaseModel):
    sop_code: str
    title: str
    category: str  # store_operations, sales, inventory, security, finance, hr, customer_service
    department: str
    country_scope: str = "Global"  # UAE, India, Global
    description: str
    steps: List[SOPStep] = []
    roles_applicable: List[str] = []
    status: str = "draft"  # draft, pending_approval, approved, rejected, active, archived
    version: str = "1.0"
    requires_daily_checklist: bool = False  # HR can enable this for daily task tracking
    # Enhanced assignment fields
    designations_applicable: List[str] = []  # e.g., ["Store Manager", "Guest Relations Executive"]
    assigned_employees: List[str] = []  # Individual employee_ids for specific assignment
    seniority_filter: str = "all"  # "all", "senior", "junior" - filters by designation prefix
    # Approval workflow fields
    approver_id: Optional[str] = None  # COO, Chairman, or Director employee_id
    created_by: Optional[str] = None  # HR employee_id who created
    submitted_for_approval: bool = False
    approval_comments: Optional[str] = None
    rejection_reason: Optional[str] = None

class SOPUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    department: Optional[str] = None
    country_scope: Optional[str] = None
    description: Optional[str] = None
    steps: Optional[List[SOPStep]] = None
    roles_applicable: Optional[List[str]] = None
    status: Optional[str] = None
    version: Optional[str] = None
    requires_daily_checklist: Optional[bool] = None
    # Enhanced assignment fields
    designations_applicable: Optional[List[str]] = None
    assigned_employees: Optional[List[str]] = None
    seniority_filter: Optional[str] = None
    # Approval workflow fields
    approver_id: Optional[str] = None
    approval_comments: Optional[str] = None
    rejection_reason: Optional[str] = None

class SOPSubmitForApproval(BaseModel):
    sop_code: str
    approver_id: str  # COO, Chairman, or Director employee_id
    submitted_by: str  # HR employee_id

class SOPApprovalAction(BaseModel):
    sop_code: str
    action: str  # "approve" or "reject"
    approver_id: str
    comments: Optional[str] = None

class SOPAcknowledge(BaseModel):
    employee_id: str
    sop_code: str

class DailyTaskComplete(BaseModel):
    employee_id: str
    sop_code: str
    step_no: int
    notes: Optional[str] = None

# ==================== MANUAL TASK MODELS ====================

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    assigned_to: List[str]  # List of employee_ids
    assigned_by: str  # employee_id of assigner
    due_date: Optional[str] = None  # ISO date string
    priority: str = "medium"  # low, medium, high, urgent
    category: str = "general"  # general, inventory, sales, hr, compliance, other
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None  # daily, weekly, monthly
    branch_id: Optional[str] = None  # Optional branch assignment

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    assigned_to: Optional[List[str]] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    status: Optional[str] = None  # pending, in_progress, completed, cancelled

class TaskCompleteRequest(BaseModel):
    employee_id: str
    notes: Optional[str] = None

# Scheme Incentive calculation constants
SCHEME_INCENTIVE_PERCENTAGE = 0.05  # 5%
MIN_FIRST_INSTALLMENT = 100  # Minimum 100 AED
MIN_INSTALLMENTS_REQUIRED = 3
MIN_DAYS_REQUIRED = 90

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

import re
import secrets
import string

def validate_password_strength(password: str) -> dict:
    """
    Validate password strength - Strong requirements:
    - Minimum 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 number
    - At least 1 special character (!@#$%^&*()_+-=[]{}|;:,.<>?)
    """
    errors = []
    
    if len(password) < 8:
        errors.append("Password must be at least 8 characters long")
    if not re.search(r'[A-Z]', password):
        errors.append("Password must contain at least 1 uppercase letter")
    if not re.search(r'[a-z]', password):
        errors.append("Password must contain at least 1 lowercase letter")
    if not re.search(r'\d', password):
        errors.append("Password must contain at least 1 number")
    if not re.search(r'[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]', password):
        errors.append("Password must contain at least 1 special character (!@#$%^&*()_+-=[]{}|;:,.<>?)")
    
    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "strength": "strong" if len(errors) == 0 else ("medium" if len(errors) <= 2 else "weak")
    }

def generate_temporary_password() -> str:
    """Generate a secure temporary password that meets all requirements"""
    # Ensure at least one of each required character type
    uppercase = secrets.choice(string.ascii_uppercase)
    lowercase = secrets.choice(string.ascii_lowercase)
    digit = secrets.choice(string.digits)
    special = secrets.choice('!@#$%^&*()_+-=')
    
    # Fill remaining with random characters
    remaining_length = 8  # Total 12 characters
    all_chars = string.ascii_letters + string.digits + '!@#$%^&*()_+-='
    remaining = ''.join(secrets.choice(all_chars) for _ in range(remaining_length))
    
    # Combine and shuffle
    password_list = list(uppercase + lowercase + digit + special + remaining)
    secrets.SystemRandom().shuffle(password_list)
    
    return ''.join(password_list)

def calculate_advanced_score(question: Dict, target_value: float, achieved_value: float) -> Dict:
    """
    Calculate score based on question type and scoring rules
    
    For Sales Targets:
    - Achievement < 100%: Proportionate marks (50% = 50% marks)
    - Achievement = 100%: Full marks (100%)
    - Achievement > 100%: Capped at 120% (150% achieved = 120% marks)
    
    For Expense Targets:
    - 90-100% spend: 100% marks (optimal)
    - 100-150% spend: 75% marks (overspend penalty)
    - < 90% spend: Proportionate marks (60% spend = 60% marks)
    """
    
    if target_value == 0:
        return {
            "achievement_percentage": 0,
            "calculated_marks": 0,
            "explanation": "Target is zero"
        }
    
    achievement_percentage = (achieved_value / target_value) * 100
    max_marks = question.get("max_marks", 0)
    question_type = question.get("question_type", "")
    
    if question_type == "sales_target" or question_type == "gp_target":
        # Sales/GP Target Scoring
        cap_percentage = question.get("cap_percentage", 120.0)
        
        if achievement_percentage <= 100:
            # Proportionate scoring
            marks_percentage = achievement_percentage
        else:
            # Cap at maximum (default 120%)
            marks_percentage = min(achievement_percentage, cap_percentage)
        
        calculated_marks = (marks_percentage / 100) * max_marks
        
        return {
            "achievement_percentage": round(achievement_percentage, 2),
            "calculated_marks": round(calculated_marks, 2),
            "marks_percentage": round(marks_percentage, 2),
            "explanation": f"Achieved {achievement_percentage:.1f}% (capped at {cap_percentage}%)"
        }
    
    elif question_type == "expense_target":
        # Expense Target Scoring
        optimal_min = question.get("optimal_min", 90.0)
        optimal_max = question.get("optimal_max", 100.0)
        overspend_max = question.get("overspend_max", 150.0)
        overspend_marks = question.get("overspend_marks_percentage", 75.0)
        
        spend_percentage = achievement_percentage
        
        if optimal_min <= spend_percentage <= optimal_max:
            # Optimal range - full marks
            marks_percentage = 100.0
            explanation = f"Optimal spend {spend_percentage:.1f}% (within {optimal_min}-{optimal_max}%)"
        elif spend_percentage > optimal_max:
            # Overspend
            if spend_percentage <= overspend_max:
                marks_percentage = overspend_marks
                explanation = f"Overspend {spend_percentage:.1f}% (penalty applied: {overspend_marks}% marks)"
            else:
                # Excessive overspend - even more penalty
                marks_percentage = overspend_marks * 0.5
                explanation = f"Excessive overspend {spend_percentage:.1f}% (severe penalty)"
        else:
            # Underspend - proportionate marks
            marks_percentage = spend_percentage
            explanation = f"Underspend {spend_percentage:.1f}% (proportionate marks)"
        
        calculated_marks = (marks_percentage / 100) * max_marks
        
        return {
            "achievement_percentage": round(achievement_percentage, 2),
            "calculated_marks": round(calculated_marks, 2),
            "marks_percentage": round(marks_percentage, 2),
            "explanation": explanation
        }
    
    else:
        # Default proportionate scoring
        marks_percentage = min(achievement_percentage, 100)
        calculated_marks = (marks_percentage / 100) * max_marks
        
        return {
            "achievement_percentage": round(achievement_percentage, 2),
            "calculated_marks": round(calculated_marks, 2),
            "marks_percentage": round(marks_percentage, 2),
            "explanation": f"Achieved {achievement_percentage:.1f}%"
        }

async def generate_ai_summary(form_data: Dict, responses: List[Response]) -> str:
    """Generate AI summary for annual reports"""
    # Check if Emergent integrations are available
    if not EMERGENT_AVAILABLE or LlmChat is None:
        return "AI summary is only available in Emergent environment."
    
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"annual_summary_{uuid.uuid4()}",
            system_message="You are an expert HR analyst for a jewelry retail company in UAE. Analyze employee performance data and provide comprehensive insights."
        ).with_model("openai", "gpt-5.2")
        
        prompt = f"""
Analyze the following performance data and provide a comprehensive summary:

Form: {form_data.get('title')}
Period: {form_data.get('form_type')}
Total Responses: {len(responses)}

Provide a brief analysis (2-3 paragraphs) covering:
1. Overall performance patterns
2. Key observations across the team
3. Recommendations for improvement
"""
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        return response
    except Exception as e:
        logging.error(f"Error generating AI summary: {str(e)}")
        return "AI summary unavailable at this time."

# ============ Notification Helper Functions ============

async def create_notification(
    title: str,
    message: str,
    notification_type: str,
    recipient_employee_id: Optional[str] = None,
    recipient_role: Optional[str] = None,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None
) -> Dict:
    """Create a notification for a specific user or all users with a specific role"""
    notification_dict = {
        "notification_id": str(uuid.uuid4()),
        "title": title,
        "message": message,
        "notification_type": notification_type,
        "reference_type": reference_type,
        "reference_id": reference_id,
        "is_read": False,
        "created_at": datetime.utcnow()
    }
    
    if recipient_employee_id:
        # Single user notification
        notification_dict["recipient_employee_id"] = recipient_employee_id
        await db.notifications.insert_one(notification_dict.copy())
    elif recipient_role:
        # Role-based notification - create for all users with that role
        users = await db.users.find({"role": recipient_role}).to_list(1000)
        for user in users:
            notif = notification_dict.copy()
            notif["notification_id"] = str(uuid.uuid4())
            notif["recipient_employee_id"] = user["employee_id"]
            await db.notifications.insert_one(notif)
    
    return notification_dict

async def create_bulk_notifications(
    employee_ids: List[str],
    title: str,
    message: str,
    notification_type: str,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None
) -> int:
    """Create notifications for multiple specific users"""
    count = 0
    for emp_id in employee_ids:
        notification_dict = {
            "notification_id": str(uuid.uuid4()),
            "recipient_employee_id": emp_id,
            "title": title,
            "message": message,
            "notification_type": notification_type,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "is_read": False,
            "created_at": datetime.utcnow()
        }
        await db.notifications.insert_one(notification_dict)
        count += 1
    return count

# ============ Audit Log ============
import httpx

async def resolve_ip_location(ip_address: str) -> dict:
    """Resolve IP address to city/country using free IP geolocation"""
    if not ip_address or ip_address in ("127.0.0.1", "localhost", ""):
        return {"city": "Local", "country": "Local", "region": "", "lat": None, "lon": None}
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            res = await client.get(f"http://ip-api.com/json/{ip_address}?fields=status,city,regionName,country,lat,lon")
            data = res.json()
            if data.get("status") == "success":
                return {
                    "city": data.get("city", ""),
                    "country": data.get("country", ""),
                    "region": data.get("regionName", ""),
                    "lat": data.get("lat"),
                    "lon": data.get("lon"),
                }
    except Exception:
        pass
    return {"city": "Unknown", "country": "Unknown", "region": "", "lat": None, "lon": None}

async def log_audit(employee_id: str, action: str, details: str = "", latitude: float = None, longitude: float = None, ip_address: str = ""):
    """Log all user actions with IP-based location resolution"""
    location = await resolve_ip_location(ip_address)
    await db.audit_log.insert_one({
        "employee_id": employee_id,
        "action": action,
        "details": details,
        "ip_address": ip_address,
        "city": location.get("city", ""),
        "country": location.get("country", ""),
        "region": location.get("region", ""),
        "latitude": location.get("lat") or latitude,
        "longitude": location.get("lon") or longitude,
        "timestamp": datetime.utcnow(),
    })

@api_router.post("/audit-log")
async def create_audit_log(request: Request):
    """Frontend sends audit events with location"""
    data = await request.json()
    await log_audit(
        employee_id=data.get("employee_id", ""),
        action=data.get("action", ""),
        details=data.get("details", ""),
        latitude=data.get("latitude"),
        longitude=data.get("longitude"),
        ip_address=request.client.host if request.client else "",
    )
    return {"success": True}

@api_router.get("/audit-log")
async def get_audit_log(employee_id: str = None, action: str = None, limit: int = 100):
    """Retrieve audit logs for admin review"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if action:
        query["action"] = action
    logs = await db.audit_log.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    return logs

@api_router.post("/audit-log/screenshot-attempt")
async def report_screenshot_attempt(request: Request):
    """Log when a user attempts to take a screenshot (reported from mobile app)"""
    data = await request.json()
    real_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    await log_audit(
        employee_id=data.get("employee_id", "unknown"),
        action="screenshot_attempt",
        details=data.get("details", "User attempted to capture screen"),
        ip_address=real_ip,
    )
    return {"success": True}

@api_router.get("/audit-log/login-report")
async def get_login_report(days: int = 30):
    """Get aggregated login report for the admin portal"""
    from_date = datetime.utcnow() - timedelta(days=days)
    logs = await db.audit_log.find(
        {"action": {"$in": ["login", "login_failed"]}, "timestamp": {"$gte": from_date}},
        {"_id": 0}
    ).sort("timestamp", -1).to_list(5000)
    
    # Aggregate per employee
    employee_stats = {}
    for log in logs:
        eid = log.get("employee_id", "unknown")
        if eid not in employee_stats:
            employee_stats[eid] = {"logins": 0, "failed": 0, "last_login": None, "ips": set(), "last_city": "", "last_country": ""}
        if log["action"] == "login":
            employee_stats[eid]["logins"] += 1
            if not employee_stats[eid]["last_login"]:
                employee_stats[eid]["last_login"] = log.get("timestamp")
                employee_stats[eid]["last_city"] = log.get("city", "")
                employee_stats[eid]["last_country"] = log.get("country", "")
        else:
            employee_stats[eid]["failed"] += 1
        if log.get("ip_address"):
            employee_stats[eid]["ips"].add(log["ip_address"])
    
    # Convert sets to lists for JSON
    for eid in employee_stats:
        employee_stats[eid]["ips"] = list(employee_stats[eid]["ips"])
        if employee_stats[eid]["last_login"]:
            employee_stats[eid]["last_login"] = str(employee_stats[eid]["last_login"])
    
    # Get screenshot attempts
    screenshots = await db.audit_log.find(
        {"action": "screenshot_attempt", "timestamp": {"$gte": from_date}},
        {"_id": 0}
    ).sort("timestamp", -1).to_list(500)
    
    return {
        "period_days": days,
        "total_logins": sum(s["logins"] for s in employee_stats.values()),
        "total_failed": sum(s["failed"] for s in employee_stats.values()),
        "total_screenshot_attempts": len(screenshots),
        "employee_stats": employee_stats,
        "recent_logs": logs[:50],
        "screenshot_attempts": screenshots[:50],
    }

# ============ API Routes ============

# Auth Routes
@api_router.post("/login")
async def login(credentials: UserLogin, request: Request = None):
    # Get real IP from proxy headers
    real_ip = ""
    if request:
        real_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    
    user = await db.users.find_one({"employee_id": credentials.employee_id})
    if not user or not verify_password(credentials.password, user["password"]):
        # Log failed login attempt
        await log_audit(
            employee_id=credentials.employee_id,
            action="login_failed",
            details="Invalid credentials",
            ip_address=real_ip,
        )
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    # Block deactivated users
    if user.get("is_active") == False:
        await log_audit(
            employee_id=credentials.employee_id,
            action="login_blocked",
            details="Account is disabled",
            ip_address=real_ip,
        )
        raise HTTPException(status_code=403, detail="Your account has been disabled. Please contact your administrator.")
    
    user["id"] = str(user["_id"])
    user.pop("_id")
    user.pop("password")
    
    # Log successful login
    await log_audit(
        employee_id=credentials.employee_id,
        action="login",
        details=f"Login successful - {user.get('name', '')} ({user.get('role', '')})",
        ip_address=real_ip,
    )
    
    # Include must_change_password flag in response
    must_change = user.get("must_change_password", False)
    
    return {
        "user": user, 
        "message": "Login successful",
        "must_change_password": must_change
    }

# ============ Module Permission Routes ============

@api_router.get("/module-permissions")
async def get_all_module_permissions():
    """Get module permissions for all roles (HR/COO/SuperAdmin only)"""
    permissions = await db.module_permissions.find({}).to_list(100)
    
    # Build result with defaults for any missing roles
    result = {}
    for role in DEFAULT_MODULE_PERMISSIONS.keys():
        # Find saved permission for this role
        saved = next((p for p in permissions if p.get("role") == role), None)
        if saved:
            result[role] = {
                "modules": saved.get("modules", DEFAULT_MODULE_PERMISSIONS[role]),
                "updated_by": saved.get("updated_by"),
                "updated_at": saved.get("updated_at")
            }
        else:
            result[role] = {
                "modules": DEFAULT_MODULE_PERMISSIONS[role],
                "updated_by": None,
                "updated_at": None
            }
    
    return result

@api_router.get("/module-permissions/{role}")
async def get_role_module_permissions(role: str):
    """Get module permissions for a specific role"""
    if role not in DEFAULT_MODULE_PERMISSIONS and role != "superadmin":
        raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return {"role": role, "modules": DEFAULT_MODULE_PERMISSIONS["superadmin"]}
    
    permission = await db.module_permissions.find_one({"role": role})
    if permission:
        return {
            "role": role,
            "modules": permission.get("modules", DEFAULT_MODULE_PERMISSIONS.get(role, {})),
            "updated_by": permission.get("updated_by"),
            "updated_at": permission.get("updated_at")
        }
    
    # Return defaults if no custom permission set
    return {
        "role": role,
        "modules": DEFAULT_MODULE_PERMISSIONS.get(role, {}),
        "updated_by": None,
        "updated_at": None
    }

@api_router.put("/module-permissions/{role}")
async def update_role_module_permissions(role: str, update: ModulePermissionUpdate, updated_by: str = "system"):
    """Update module permissions for a role (HR/COO/SuperAdmin only)"""
    if role not in DEFAULT_MODULE_PERMISSIONS:
        raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
    
    # SuperAdmin permissions cannot be modified
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be modified")
    
    update_data = {
        "role": role,
        "modules": update.modules,
        "updated_by": updated_by,
        "updated_at": datetime.utcnow()
    }
    
    result = await db.module_permissions.update_one(
        {"role": role},
        {"$set": update_data},
        upsert=True
    )
    
    return {
        "message": f"Permissions updated for role: {role}",
        "role": role,
        "modules": update.modules,
        "updated_by": updated_by
    }

@api_router.get("/my-modules/{employee_id}")
async def get_my_modules(employee_id: str):
    """Get accessible modules for the current user based on their role"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return {
            "employee_id": employee_id,
            "role": role,
            "modules": DEFAULT_MODULE_PERMISSIONS["superadmin"]
        }
    
    # Start with module permissions (true/false visibility)
    permission = await db.module_permissions.find_one({"role": role})
    if permission:
        modules = dict(permission.get("modules", DEFAULT_MODULE_PERMISSIONS.get(role, {})))
    else:
        modules = dict(DEFAULT_MODULE_PERMISSIONS.get(role, {}))
    
    # Also check RBAC permissions - if a module has no "view" in RBAC, hide it
    rbac_saved = await db.rbac_permissions.find_one({"role": role})
    if rbac_saved and rbac_saved.get("permissions"):
        rbac_perms = rbac_saved["permissions"]
        # Map RBAC keys to module keys
        rbac_to_module = {
            "forms": "forms",
            "employees": "hr_team",
            "attendance": "attendance",
            "sales_dashboard": "sales",
            "scheme_incentives": "incentives",
            "sop": "sop",
            "helpdesk": "tickets",
            "appraisals": "appraisals",
        }
        for rbac_key, module_key in rbac_to_module.items():
            if rbac_key in rbac_perms:
                actions = rbac_perms[rbac_key]
                # If no actions or "view" not in actions, hide the module
                if not actions or "view" not in actions:
                    modules[module_key] = False
            else:
                # Module not in RBAC at all = no access
                modules[module_key] = False
    
    return {
        "employee_id": employee_id,
        "role": role,
        "modules": modules
    }

@api_router.post("/module-permissions/reset/{role}")
async def reset_role_module_permissions(role: str, reset_by: str = "system"):
    """Reset module permissions for a role to defaults (HR/COO/SuperAdmin only)"""
    if role not in DEFAULT_MODULE_PERMISSIONS:
        raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
    
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be reset")
    
    # Delete custom permissions, will fall back to defaults
    await db.module_permissions.delete_one({"role": role})
    
    return {
        "message": f"Permissions reset to defaults for role: {role}",
        "role": role,
        "modules": DEFAULT_MODULE_PERMISSIONS[role]
    }

# ============ RBAC Roles & Permissions (Module-Level CRUD) ============

# System roles that cannot be deleted
SYSTEM_ROLES = ['superadmin', 'hr', 'coo', 'director', 'manager', 'employee', 'chairman', 'hod']

# Default CRUD permissions per role for each module
DEFAULT_RBAC_PERMISSIONS = {
    "superadmin": {
        "user_management": ["view", "add", "update", "delete"],
        "roles_permissions": ["view", "add", "update", "delete"],
        "employees": ["view", "add", "update", "delete"],
        "departments": ["view", "add", "update", "delete"],
        "branches": ["view", "add", "update", "delete"],
        "attendance": ["view", "add", "update"],
        "forms": ["view", "add", "update", "delete", "publish"],
        "form_assignments": ["view", "add", "update", "delete"],
        "responses": ["view", "export"],
        "appraisals": ["view", "add", "update", "approve"],
        "scheme_incentives": ["view", "add", "update", "approve"],
        "incentive_reports": ["view", "export"],
        "helpdesk": ["view", "add", "update", "assign"],
        "sop": ["view", "add", "update", "delete"],
        "sales_dashboard": ["view"],
        "sales_reports": ["view", "export"],
    },
    "hr": {
        "user_management": ["view", "add", "update"],
        "roles_permissions": ["view"],
        "employees": ["view", "add", "update", "delete"],
        "departments": ["view", "add", "update"],
        "branches": ["view"],
        "attendance": ["view", "add", "update"],
        "forms": ["view", "add", "update", "delete"],
        "form_assignments": ["view", "add", "update", "delete"],
        "responses": ["view", "export"],
        "appraisals": ["view", "add", "update"],
        "scheme_incentives": ["view", "add", "update"],
        "incentive_reports": ["view", "export"],
        "helpdesk": ["view", "add", "update"],
        "sop": ["view"],
        "sales_dashboard": [],
        "sales_reports": [],
    },
    "coo": {
        "user_management": ["view"],
        "roles_permissions": ["view"],
        "employees": ["view"],
        "departments": ["view"],
        "branches": ["view"],
        "attendance": ["view"],
        "forms": ["view", "approve"],
        "form_assignments": ["view"],
        "responses": ["view", "export"],
        "appraisals": ["view", "approve"],
        "scheme_incentives": ["view", "approve"],
        "incentive_reports": ["view", "export"],
        "helpdesk": ["view"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
        "sales_reports": ["view", "export"],
    },
    "chairman": {
        "user_management": ["view"],
        "roles_permissions": ["view"],
        "employees": ["view"],
        "departments": ["view"],
        "branches": ["view"],
        "attendance": ["view"],
        "forms": ["view", "approve"],
        "form_assignments": ["view"],
        "responses": ["view", "export"],
        "appraisals": ["view", "approve"],
        "scheme_incentives": ["view", "approve"],
        "incentive_reports": ["view", "export"],
        "helpdesk": ["view"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
        "sales_reports": ["view", "export"],
    },
    "hod": {
        "user_management": ["view"],
        "employees": ["view"],
        "departments": ["view"],
        "branches": ["view"],
        "attendance": ["view"],
        "forms": ["view"],
        "form_assignments": ["view"],
        "responses": ["view"],
        "appraisals": ["view"],
        "scheme_incentives": ["view"],
        "incentive_reports": ["view"],
        "helpdesk": ["view", "add"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
        "sales_reports": ["view"],
    },
    "director": {
        "employees": ["view"],
        "forms": ["view"],
        "responses": ["view"],
        "appraisals": ["view"],
        "scheme_incentives": ["view"],
        "incentive_reports": ["view"],
        "helpdesk": ["view", "add"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
        "sales_reports": ["view"],
    },
    "manager": {
        "employees": ["view"],
        "forms": ["view"],
        "responses": ["view"],
        "helpdesk": ["view", "add"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
    },
    "employee": {
        "helpdesk": ["view", "add"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
    },
}

class RoleCreate(BaseModel):
    role_id: str
    name: str
    description: Optional[str] = None

class RoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

class PermissionsUpdate(BaseModel):
    permissions: Dict[str, Dict[str, List[str]]]  # {role: {module: [permissions]}}

@api_router.get("/roles")
async def get_all_roles():
    """Get all roles including system and custom roles"""
    # Get saved custom roles from DB
    saved_roles = await db.custom_roles.find({}).to_list(100)
    saved_roles_clean = [{k: v for k, v in role.items() if k != "_id"} for role in saved_roles]
    
    # Build list with system roles first
    all_roles = []
    for role_id in SYSTEM_ROLES:
        # Check if there's saved metadata for this system role
        saved = next((r for r in saved_roles_clean if r.get("role_id") == role_id), None)
        all_roles.append({
            "role_id": role_id,
            "name": saved.get("name") if saved else role_id.replace("_", " ").title(),
            "description": saved.get("description") if saved else f"System role: {role_id}",
            "is_system": True,
            "is_active": saved.get("is_active", True) if saved else True
        })
    
    # Add any custom roles
    for role in saved_roles_clean:
        if role.get("role_id") not in SYSTEM_ROLES:
            all_roles.append({
                "role_id": role.get("role_id"),
                "name": role.get("name", role.get("role_id", "").replace("_", " ").title()),
                "description": role.get("description", ""),
                "is_system": False,
                "is_active": role.get("is_active", True)
            })
    
    return all_roles

@api_router.post("/roles")
async def create_custom_role(role: RoleCreate):
    """Create a new custom role"""
    # Check if role already exists
    existing = await db.custom_roles.find_one({"role_id": role.role_id})
    if existing or role.role_id in SYSTEM_ROLES:
        raise HTTPException(status_code=400, detail="Role ID already exists")
    
    role_doc = {
        "role_id": role.role_id,
        "name": role.name,
        "description": role.description or "",
        "is_system": False,
        "is_active": True,
        "created_at": datetime.utcnow().isoformat()
    }
    
    await db.custom_roles.insert_one(role_doc)
    
    # Initialize empty permissions for this role
    await db.rbac_permissions.update_one(
        {"role": role.role_id},
        {"$set": {"role": role.role_id, "permissions": {}, "updated_at": datetime.utcnow().isoformat()}},
        upsert=True
    )
    
    return {k: v for k, v in role_doc.items() if k != "_id"}

@api_router.put("/roles/{role_id}")
async def update_role(role_id: str, update: RoleUpdate):
    """Update role metadata (name, description, active status)"""
    update_data = {k: v for k, v in update.dict().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No update data provided")
    
    update_data["updated_at"] = datetime.utcnow().isoformat()
    
    result = await db.custom_roles.update_one(
        {"role_id": role_id},
        {"$set": update_data},
        upsert=True  # Create entry if doesn't exist (for system roles)
    )
    
    return {"message": "Role updated successfully", "role_id": role_id}

@api_router.delete("/roles/{role_id}")
async def delete_role(role_id: str):
    """Delete a custom role (system roles cannot be deleted)"""
    if role_id in SYSTEM_ROLES:
        raise HTTPException(status_code=403, detail="System roles cannot be deleted")
    
    # Delete role
    result = await db.custom_roles.delete_one({"role_id": role_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Role not found")
    
    # Delete associated permissions
    await db.rbac_permissions.delete_one({"role": role_id})
    
    return {"message": "Role deleted successfully", "role_id": role_id}

@api_router.get("/permissions")
async def get_all_permissions():
    """Get all RBAC permissions for all roles"""
    # Get saved permissions from DB
    saved_perms = await db.rbac_permissions.find({}).to_list(100)
    
    # Build result with defaults for any missing roles
    result = {}
    all_role_ids = list(SYSTEM_ROLES)
    
    # Add custom roles
    custom_roles = await db.custom_roles.find({"role_id": {"$nin": SYSTEM_ROLES}}).to_list(100)
    all_role_ids.extend([r.get("role_id") for r in custom_roles if r.get("role_id")])
    
    for role_id in all_role_ids:
        saved = next((p for p in saved_perms if p.get("role") == role_id), None)
        if saved and saved.get("permissions"):
            result[role_id] = saved.get("permissions")
        else:
            # Use default if available, otherwise empty
            result[role_id] = DEFAULT_RBAC_PERMISSIONS.get(role_id, {})
    
    return result

@api_router.get("/permissions/{role}")
async def get_role_permissions(role: str):
    """Get RBAC permissions for a specific role"""
    # Check if role exists
    if role not in SYSTEM_ROLES:
        custom = await db.custom_roles.find_one({"role_id": role})
        if not custom:
            raise HTTPException(status_code=404, detail=f"Role not found: {role}")
    
    # Get saved permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        return {"role": role, "permissions": saved.get("permissions")}
    else:
        # Return default permissions
        return {"role": role, "permissions": DEFAULT_RBAC_PERMISSIONS.get(role, {})}

@api_router.post("/permissions")
async def save_all_permissions(data: PermissionsUpdate):
    """Save RBAC permissions for all roles at once"""
    saved_count = 0
    
    for role, perms in data.permissions.items():
        await db.rbac_permissions.update_one(
            {"role": role},
            {"$set": {
                "role": role,
                "permissions": perms,
                "updated_at": datetime.utcnow().isoformat()
            }},
            upsert=True
        )
        saved_count += 1
    
    return {"message": f"Permissions saved for {saved_count} roles", "saved_count": saved_count}

@api_router.put("/permissions/{role}")
async def update_role_permissions(role: str, permissions: Dict[str, List[str]]):
    """Update RBAC permissions for a specific role"""
    # SuperAdmin permissions cannot be modified (they always have full access)
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be modified")
    
    await db.rbac_permissions.update_one(
        {"role": role},
        {"$set": {
            "role": role,
            "permissions": permissions,
            "updated_at": datetime.utcnow().isoformat()
        }},
        upsert=True
    )
    
    return {"message": f"Permissions updated for role: {role}", "role": role, "permissions": permissions}

@api_router.post("/permissions/reset/{role}")
async def reset_role_permissions(role: str):
    """Reset a role's RBAC permissions to defaults"""
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be reset")
    
    # Delete saved permissions (will fall back to defaults)
    await db.rbac_permissions.delete_one({"role": role})
    
    default_perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    return {
        "message": f"Permissions reset to defaults for role: {role}",
        "role": role,
        "permissions": default_perms
    }

@api_router.get("/check-permission/{employee_id}/{module}/{action}")
async def check_permission(employee_id: str, module: str, action: str):
    """Check if an employee has a specific permission on a module"""
    # Get user's role
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return {"has_permission": True, "role": role, "module": module, "action": action}
    
    # Get role's permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        perms = saved.get("permissions")
    else:
        perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    module_perms = perms.get(module, [])
    has_permission = action in module_perms
    
    return {
        "has_permission": has_permission,
        "role": role,
        "module": module,
        "action": action,
        "allowed_actions": module_perms
    }

# ============ Permission Enforcement Helper ============

async def verify_permission(employee_id: str, module: str, action: str) -> bool:
    """
    Verify if an employee has permission to perform an action on a module.
    Returns True if permitted, raises HTTPException if not.
    Used as a helper function in endpoints that need permission enforcement.
    """
    # Get user's role
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    role = user.get("role", "employee")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return True
    
    # Get role's permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        perms = saved.get("permissions")
    else:
        perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    module_perms = perms.get(module, [])
    has_permission = action in module_perms
    
    if not has_permission:
        raise HTTPException(
            status_code=403, 
            detail=f"Permission denied: {role} cannot {action} {module}"
        )
    
    return True

async def get_user_permissions(employee_id: str, module: str) -> list:
    """Get list of allowed actions for a user on a specific module"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        return []
    
    role = user.get("role", "employee")
    
    # SuperAdmin has all permissions
    if role == "superadmin":
        return ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]
    
    # Get role's permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        perms = saved.get("permissions")
    else:
        perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    return perms.get(module, [])

# ============ Scheme Incentive Routes ============

def calculate_scheme_incentive_status(record: dict) -> dict:
    """Calculate incentive status and amount for a scheme record"""
    first_installment = record.get("first_installment_amount", 0)
    installments_paid = record.get("installments_paid", 0)
    invoice_date_str = record.get("invoice_date")
    scheme_status = record.get("scheme_status", "Active")
    
    # Calculate incentive amount (5% of first installment if >= 100 AED)
    incentive_amount = 0
    if first_installment >= MIN_FIRST_INSTALLMENT:
        incentive_amount = first_installment * SCHEME_INCENTIVE_PERCENTAGE
    
    # Calculate days since invoice
    days_elapsed = 0
    if invoice_date_str:
        try:
            invoice_date = datetime.strptime(invoice_date_str, "%Y-%m-%d")
            days_elapsed = (datetime.utcnow() - invoice_date).days
        except:
            pass
    
    # Determine eligibility status
    conditions_met = installments_paid >= MIN_INSTALLMENTS_REQUIRED and days_elapsed >= MIN_DAYS_REQUIRED
    
    if scheme_status == "Closed" and not conditions_met:
        # Customer closed early without meeting conditions - negative incentive
        status = "Negative"
        net_amount = -incentive_amount
    elif scheme_status == "Completed" or conditions_met:
        # Eligible for payout - either completed OR conditions met (regardless of Active/Closed status)
        status = "Eligible"
        net_amount = incentive_amount
    else:
        # Still pending - conditions not yet met
        status = "Pending"
        net_amount = incentive_amount  # Will be payable once conditions met
    
    return {
        "incentive_amount": round(incentive_amount, 2),
        "net_amount": round(net_amount, 2),
        "status": status,
        "days_elapsed": days_elapsed,
        "conditions_met": conditions_met,
        "installments_met": installments_paid >= MIN_INSTALLMENTS_REQUIRED,
        "days_met": days_elapsed >= MIN_DAYS_REQUIRED
    }

@api_router.get("/scheme-incentives")
async def get_all_scheme_incentives(
    employee_id: Optional[str] = None,
    status: Optional[str] = None,
    scheme_type: Optional[str] = None,
    year: Optional[int] = None,
    week: Optional[int] = None
):
    """Get all scheme incentive records with filters"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if scheme_type:
        query["scheme_type"] = scheme_type
    if year:
        query["year"] = year
    if week:
        query["week_number"] = week
    
    records = await db.scheme_incentives.find(query).sort("invoice_date", -1).to_list(1000)
    
    # Calculate incentive status for each record
    result = []
    for record in records:
        incentive_calc = calculate_scheme_incentive_status(record)
        serialized = serialize_doc(record)
        serialized.update(incentive_calc)
        
        # Filter by status if provided
        if status and incentive_calc["status"] != status:
            continue
        
        result.append(serialized)
    
    return result

@api_router.get("/scheme-incentives/summary/{employee_id}")
async def get_employee_scheme_summary(employee_id: str):
    """Get scheme incentive summary for an employee"""
    records = await db.scheme_incentives.find({"employee_id": employee_id}).to_list(1000)
    payments = await db.scheme_incentive_payments.find({"employee_id": employee_id}).to_list(1000)
    
    total_schemes = len(records)
    total_first_installments = 0
    gross_incentive = 0
    pending_amount = 0
    eligible_amount = 0
    negative_amount = 0
    
    schemes_by_status = {"Active": 0, "Closed": 0, "Completed": 0}
    schemes_by_type = {"Golden Bonanza": 0, "Golden Future": 0}
    
    for record in records:
        first_installment = record.get("first_installment_amount", 0)
        total_first_installments += first_installment
        
        # Count by status and type
        scheme_status = record.get("scheme_status", "Active")
        scheme_type = record.get("scheme_type", "Unknown")
        schemes_by_status[scheme_status] = schemes_by_status.get(scheme_status, 0) + 1
        schemes_by_type[scheme_type] = schemes_by_type.get(scheme_type, 0) + 1
        
        # Calculate incentive
        incentive_calc = calculate_scheme_incentive_status(record)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            gross_incentive += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            pending_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Eligible":
            eligible_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            negative_amount += abs(incentive_calc["net_amount"])
    
    # Calculate total paid
    total_paid = sum(p.get("amount", 0) for p in payments)
    
    # Net payable = eligible - negative - already paid
    net_payable = eligible_amount - negative_amount
    balance_to_pay = max(0, net_payable - total_paid)
    
    return {
        "employee_id": employee_id,
        "total_schemes_enrolled": total_schemes,
        "schemes_by_status": schemes_by_status,
        "schemes_by_type": schemes_by_type,
        "total_first_installments": round(total_first_installments, 2),
        "gross_incentive_earned": round(gross_incentive, 2),
        "pending_amount": round(pending_amount, 2),
        "eligible_amount": round(eligible_amount, 2),
        "negative_deductions": round(negative_amount, 2),
        "net_payable": round(net_payable, 2),
        "total_paid": round(total_paid, 2),
        "balance_to_pay": round(balance_to_pay, 2)
    }

@api_router.get("/scheme-incentives/dashboard")
async def get_scheme_incentives_dashboard():
    """Get overall scheme incentives dashboard for HR"""
    records = await db.scheme_incentives.find({}).to_list(5000)
    payments = await db.scheme_incentive_payments.find({}).to_list(5000)
    
    # Group by employee
    employee_summaries = {}
    
    for record in records:
        emp_id = record.get("employee_id")
        if emp_id not in employee_summaries:
            employee_summaries[emp_id] = {
                "employee_id": emp_id,
                "employee_name": record.get("employee_name", "Unknown"),
                "store_branch": record.get("store_branch", "-"),
                "total_schemes": 0,
                "total_first_installments": 0,
                "gross_incentive": 0,
                "pending": 0,
                "eligible": 0,
                "negative": 0,
                "paid": 0
            }
        
        summary = employee_summaries[emp_id]
        summary["total_schemes"] += 1
        
        first_installment = record.get("first_installment_amount", 0)
        summary["total_first_installments"] += first_installment
        
        incentive_calc = calculate_scheme_incentive_status(record)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            summary["gross_incentive"] += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            summary["pending"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Eligible":
            summary["eligible"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            summary["negative"] += abs(incentive_calc["net_amount"])
    
    # Add payment info
    for payment in payments:
        emp_id = payment.get("employee_id")
        if emp_id in employee_summaries:
            employee_summaries[emp_id]["paid"] += payment.get("amount", 0)
    
    # Calculate balance for each
    result = []
    for emp_id, summary in employee_summaries.items():
        summary["net_payable"] = round(summary["eligible"] - summary["negative"], 2)
        summary["balance_to_pay"] = round(max(0, summary["net_payable"] - summary["paid"]), 2)
        # Round all values
        for key in ["total_first_installments", "gross_incentive", "pending", "eligible", "negative", "paid"]:
            summary[key] = round(summary[key], 2)
        result.append(summary)
    
    # Sort by balance_to_pay descending
    result.sort(key=lambda x: x["balance_to_pay"], reverse=True)
    
    # Calculate totals
    totals = {
        "total_employees": len(result),
        "total_schemes": sum(r["total_schemes"] for r in result),
        "total_first_installments": round(sum(r["total_first_installments"] for r in result), 2),
        "total_gross_incentive": round(sum(r["gross_incentive"] for r in result), 2),
        "total_pending": round(sum(r["pending"] for r in result), 2),
        "total_eligible": round(sum(r["eligible"] for r in result), 2),
        "total_negative": round(sum(r["negative"] for r in result), 2),
        "total_paid": round(sum(r["paid"] for r in result), 2),
        "total_balance": round(sum(r["balance_to_pay"] for r in result), 2)
    }
    
    return {
        "employees": result,
        "totals": totals
    }

# ============ Comprehensive Scheme Performance APIs ============

@api_router.get("/scheme-incentives/employee-performance/{employee_id}")
async def get_employee_scheme_performance(
    employee_id: str,
    period: str = "monthly",  # weekly, monthly, yearly
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None
):
    """Get comprehensive scheme performance for an employee"""
    from datetime import datetime
    
    now = datetime.utcnow()
    if not year:
        year = now.year
    if not month:
        month = now.month
    
    # Build date range based on period
    if period == "weekly":
        # Get current week's data
        start_of_week = now - timedelta(days=now.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        date_query = {
            "invoice_date": {
                "$gte": start_of_week.strftime("%Y-%m-%d"),
                "$lte": end_of_week.strftime("%Y-%m-%d")
            }
        }
    elif period == "monthly":
        # Get current month's data
        date_query = {
            "invoice_date": {
                "$gte": f"{year}-{month:02d}-01",
                "$lte": f"{year}-{month:02d}-31"
            }
        }
    else:  # yearly
        date_query = {
            "invoice_date": {
                "$gte": f"{year}-01-01",
                "$lte": f"{year}-12-31"
            }
        }
    
    # Get all schemes for this employee in the period
    query = {"employee_id": employee_id, **date_query}
    records = await db.scheme_incentives.find(query).to_list(1000)
    
    # Get all payments for this employee
    payments = await db.scheme_incentive_payments.find({"employee_id": employee_id}).to_list(500)
    total_paid = sum(p.get("amount", 0) for p in payments)
    
    # Get scheme targets for this employee
    target_query = {"employee_id": employee_id, "year": year}
    if period == "monthly":
        target_query["month"] = month
    targets = await db.scheme_targets.find(target_query).to_list(10)
    
    # Calculate performance metrics
    total_schemes = len(records)
    total_first_installments = sum(r.get("first_installment_amount", 0) for r in records)
    
    # Calculate incentive breakdown
    gross_incentive = 0
    pending_incentive = 0
    eligible_incentive = 0
    deducted_incentive = 0
    
    golden_bonanza_count = 0
    golden_future_count = 0
    golden_bonanza_value = 0
    golden_future_value = 0
    
    for record in records:
        incentive_calc = calculate_scheme_incentive_status(record)
        gross_incentive += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            pending_incentive += incentive_calc["incentive_amount"]
        elif incentive_calc["status"] == "Eligible":
            eligible_incentive += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            deducted_incentive += abs(incentive_calc["net_amount"])
        
        # Count by scheme type
        scheme_type = record.get("scheme_type", "")
        if "Bonanza" in scheme_type:
            golden_bonanza_count += 1
            golden_bonanza_value += record.get("first_installment_amount", 0)
        elif "Future" in scheme_type:
            golden_future_count += 1
            golden_future_value += record.get("first_installment_amount", 0)
    
    # Get target info
    target_count = 0
    target_amount = 0
    for t in targets:
        target_count += t.get("target_count", 0)
        target_amount += t.get("target_amount", 0)
    
    # Calculate net and balance
    net_earned = eligible_incentive - deducted_incentive
    balance_pending = max(0, net_earned - total_paid)
    
    return {
        "employee_id": employee_id,
        "period": period,
        "year": year,
        "month": month if period == "monthly" else None,
        
        # Targets
        "target": {
            "scheme_count": target_count,
            "scheme_amount": round(target_amount, 2)
        },
        
        # Achieved
        "achieved": {
            "total_schemes": total_schemes,
            "total_amount": round(total_first_installments, 2),
            "achievement_percentage": round((total_schemes / target_count * 100) if target_count > 0 else 0, 1)
        },
        
        # By Scheme Type
        "by_scheme_type": {
            "golden_bonanza": {
                "count": golden_bonanza_count,
                "value": round(golden_bonanza_value, 2)
            },
            "golden_future": {
                "count": golden_future_count,
                "value": round(golden_future_value, 2)
            }
        },
        
        # Incentive Breakdown
        "incentives": {
            "gross_earned": round(gross_incentive, 2),
            "pending": round(pending_incentive, 2),
            "eligible": round(eligible_incentive, 2),
            "deducted_early_close": round(deducted_incentive, 2),
            "net_earned": round(net_earned, 2)
        },
        
        # Payout Status
        "payout": {
            "total_received": round(total_paid, 2),
            "balance_pending": round(balance_pending, 2)
        }
    }

@api_router.get("/scheme-incentives/branch-performance/{branch_id}")
async def get_branch_scheme_performance(
    branch_id: str,
    period: str = "monthly",
    year: Optional[int] = None,
    month: Optional[int] = None
):
    """Get scheme performance summary for a branch"""
    now = datetime.utcnow()
    if not year:
        year = now.year
    if not month:
        month = now.month
    
    # Build date range
    if period == "monthly":
        date_query = {
            "invoice_date": {
                "$gte": f"{year}-{month:02d}-01",
                "$lte": f"{year}-{month:02d}-31"
            }
        }
    else:  # yearly
        date_query = {
            "invoice_date": {
                "$gte": f"{year}-01-01",
                "$lte": f"{year}-12-31"
            }
        }
    
    # Get all schemes for this branch
    query = {"store_branch": branch_id, **date_query}
    records = await db.scheme_incentives.find(query).to_list(2000)
    
    # Group by employee
    employee_performance = {}
    for record in records:
        emp_id = record.get("employee_id")
        if emp_id not in employee_performance:
            employee_performance[emp_id] = {
                "employee_id": emp_id,
                "employee_name": record.get("employee_name", "Unknown"),
                "total_schemes": 0,
                "total_value": 0,
                "gross_incentive": 0,
                "eligible": 0,
                "pending": 0,
                "deducted": 0
            }
        
        emp = employee_performance[emp_id]
        emp["total_schemes"] += 1
        emp["total_value"] += record.get("first_installment_amount", 0)
        
        incentive_calc = calculate_scheme_incentive_status(record)
        emp["gross_incentive"] += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Eligible":
            emp["eligible"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Pending":
            emp["pending"] += incentive_calc["incentive_amount"]
        elif incentive_calc["status"] == "Negative":
            emp["deducted"] += abs(incentive_calc["net_amount"])
    
    # Convert to list and sort by total schemes
    employees = list(employee_performance.values())
    employees.sort(key=lambda x: x["total_schemes"], reverse=True)
    
    # Round values
    for emp in employees:
        emp["total_value"] = round(emp["total_value"], 2)
        emp["gross_incentive"] = round(emp["gross_incentive"], 2)
        emp["eligible"] = round(emp["eligible"], 2)
        emp["pending"] = round(emp["pending"], 2)
        emp["deducted"] = round(emp["deducted"], 2)
        emp["net_earned"] = round(emp["eligible"] - emp["deducted"], 2)
    
    # Branch totals
    totals = {
        "total_schemes": sum(e["total_schemes"] for e in employees),
        "total_value": round(sum(e["total_value"] for e in employees), 2),
        "gross_incentive": round(sum(e["gross_incentive"] for e in employees), 2),
        "eligible": round(sum(e["eligible"] for e in employees), 2),
        "pending": round(sum(e["pending"] for e in employees), 2),
        "deducted": round(sum(e["deducted"] for e in employees), 2),
        "net_earned": round(sum(e["net_earned"] for e in employees), 2)
    }
    
    return {
        "branch_id": branch_id,
        "period": period,
        "year": year,
        "month": month if period == "monthly" else None,
        "employees": employees,
        "totals": totals
    }

@api_router.post("/scheme-targets")
async def create_scheme_target(target: SchemeTargetCreate):
    """Create scheme target for branch or employee"""
    target_data = target.dict()
    target_data["target_id"] = str(uuid.uuid4())
    target_data["created_at"] = datetime.utcnow()
    
    await db.scheme_targets.insert_one(target_data)
    target_data.pop("_id", None)
    return target_data

@api_router.get("/scheme-targets")
async def get_scheme_targets(
    branch_id: Optional[str] = None,
    employee_id: Optional[str] = None,
    year: Optional[int] = None,
    month: Optional[int] = None
):
    """Get scheme targets with filters"""
    query = {}
    if branch_id:
        query["branch_id"] = branch_id
    if employee_id:
        query["employee_id"] = employee_id
    if year:
        query["year"] = year
    if month:
        query["month"] = month
    
    targets = await db.scheme_targets.find(query, {"_id": 0}).to_list(100)
    return targets

@api_router.post("/scheme-incentives/process-payout")
async def process_scheme_payout(payout: SchemePayoutBatch):
    """Process payout for a batch of scheme incentives"""
    # Get all eligible schemes in the period
    records = await db.scheme_incentives.find({
        "invoice_date": {
            "$gte": payout.period_start,
            "$lte": payout.period_end
        }
    }).to_list(5000)
    
    # Calculate eligible amounts per employee
    employee_payouts = {}
    for record in records:
        incentive_calc = calculate_scheme_incentive_status(record)
        if incentive_calc["status"] == "Eligible":
            emp_id = record.get("employee_id")
            if emp_id not in employee_payouts:
                employee_payouts[emp_id] = {
                    "employee_id": emp_id,
                    "employee_name": record.get("employee_name", "Unknown"),
                    "amount": 0,
                    "scheme_count": 0
                }
            employee_payouts[emp_id]["amount"] += incentive_calc["net_amount"]
            employee_payouts[emp_id]["scheme_count"] += 1
    
    # Create payment records
    payments_created = []
    for emp_id, payout_info in employee_payouts.items():
        if payout_info["amount"] > 0:
            payment_record = {
                "payment_id": str(uuid.uuid4()),
                "employee_id": emp_id,
                "amount": round(payout_info["amount"], 2),
                "payment_date": payout.payout_date,
                "period_start": payout.period_start,
                "period_end": payout.period_end,
                "paid_by": payout.processed_by,
                "notes": payout.notes,
                "incentive_type": "scheme",
                "created_at": datetime.utcnow()
            }
            await db.scheme_incentive_payments.insert_one(payment_record)
            payment_record.pop("_id", None)
            payments_created.append(payment_record)
    
    return {
        "message": f"Payout processed for {len(payments_created)} employees",
        "total_amount": round(sum(p["amount"] for p in payments_created), 2),
        "payments": payments_created
    }
async def upload_scheme_incentives(file: UploadFile = File(...), uploaded_by: str = "system"):
    """Upload scheme incentives from Excel file - also handles payment data if present"""
    import io
    from openpyxl import load_workbook
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Please upload an Excel file (.xlsx or .xls)")
    
    try:
        contents = await file.read()
        workbook = load_workbook(io.BytesIO(contents))
        sheet = workbook.active
        
        # Get headers from first row
        headers = [cell.value.lower().replace(" ", "_") if cell.value else f"col_{i}" 
                   for i, cell in enumerate(sheet[1])]
        
        records_added = 0
        records_updated = 0
        payments_recorded = 0
        errors = []
        
        for row_idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
            try:
                # Create record dict from row
                record_data = dict(zip(headers, row))
                
                # Skip empty rows
                if not record_data.get("employee_id") or not record_data.get("invoice_number"):
                    continue
                
                # Parse and validate data
                invoice_date = record_data.get("invoice_date")
                if isinstance(invoice_date, datetime):
                    invoice_date = invoice_date.strftime("%Y-%m-%d")
                elif invoice_date:
                    invoice_date = str(invoice_date)[:10]
                
                closure_date = record_data.get("closure_date")
                if isinstance(closure_date, datetime):
                    closure_date = closure_date.strftime("%Y-%m-%d")
                elif closure_date:
                    closure_date = str(closure_date)[:10]
                
                last_installment_date = record_data.get("last_installment_date")
                if isinstance(last_installment_date, datetime):
                    last_installment_date = last_installment_date.strftime("%Y-%m-%d")
                elif last_installment_date:
                    last_installment_date = str(last_installment_date)[:10]
                
                # Calculate week number and year from invoice date
                week_number = None
                year = None
                if invoice_date:
                    try:
                        inv_dt = datetime.strptime(invoice_date, "%Y-%m-%d")
                        week_number = inv_dt.isocalendar()[1]
                        year = inv_dt.year
                    except:
                        pass
                
                # Generate scheme_id if not provided
                scheme_id = record_data.get("scheme_id") or f"SCH-{record_data.get('invoice_number')}"
                
                document = {
                    "employee_id": str(record_data.get("employee_id", "")).strip(),
                    "employee_name": str(record_data.get("employee_name", "")).strip(),
                    "store_branch": str(record_data.get("store_branch", "")).strip() if record_data.get("store_branch") else None,
                    "customer_name": str(record_data.get("customer_name", "")).strip(),
                    "scheme_type": str(record_data.get("scheme_type", "")).strip(),
                    "scheme_id": scheme_id,
                    "invoice_number": str(record_data.get("invoice_number", "")).strip(),
                    "invoice_date": invoice_date,
                    "first_installment_amount": float(record_data.get("first_installment_amount", 0) or 0),
                    "total_scheme_value": float(record_data.get("total_scheme_value", 0) or 0) if record_data.get("total_scheme_value") else None,
                    "installments_paid": int(record_data.get("installments_paid", 1) or 1),
                    "scheme_status": str(record_data.get("scheme_status", "Active")).strip(),
                    "closure_date": closure_date if closure_date else None,
                    "last_installment_date": last_installment_date if last_installment_date else None,
                    "week_number": week_number,
                    "year": year,
                    "uploaded_by": uploaded_by,
                    "uploaded_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }
                
                # Upsert based on invoice_number
                result = await db.scheme_incentives.update_one(
                    {"invoice_number": document["invoice_number"]},
                    {"$set": document},
                    upsert=True
                )
                
                if result.upserted_id:
                    records_added += 1
                else:
                    records_updated += 1
                
                # Check if payment data is present in this row
                payment_amount = record_data.get("payment_amount") or record_data.get("paid_amount")
                if payment_amount and float(payment_amount) > 0:
                    payment_date = record_data.get("payment_date")
                    if isinstance(payment_date, datetime):
                        payment_date = payment_date.strftime("%Y-%m-%d")
                    elif payment_date:
                        payment_date = str(payment_date)[:10]
                    else:
                        payment_date = datetime.utcnow().strftime("%Y-%m-%d")
                    
                    payment_reference = record_data.get("payment_reference") or record_data.get("reference_number") or f"UPLOAD-{datetime.utcnow().strftime('%Y%m%d')}"
                    
                    payment_doc = {
                        "employee_id": document["employee_id"],
                        "amount": float(payment_amount),
                        "payment_date": payment_date,
                        "reference_number": str(payment_reference).strip(),
                        "payment_method": str(record_data.get("payment_method", "Bank Transfer")).strip(),
                        "notes": f"Payment via Excel upload - Invoice: {document['invoice_number']}",
                        "recorded_by": uploaded_by,
                        "created_at": datetime.utcnow()
                    }
                    
                    # Check for duplicate payment (same employee, same reference)
                    existing_payment = await db.scheme_incentive_payments.find_one({
                        "employee_id": payment_doc["employee_id"],
                        "reference_number": payment_doc["reference_number"]
                    })
                    
                    if not existing_payment:
                        await db.scheme_incentive_payments.insert_one(payment_doc)
                        payments_recorded += 1
                    
            except Exception as e:
                errors.append(f"Row {row_idx}: {str(e)}")
        
        return {
            "success": True,
            "records_added": records_added,
            "records_updated": records_updated,
            "payments_recorded": payments_recorded,
            "total_processed": records_added + records_updated,
            "errors": errors[:10] if errors else []  # Return first 10 errors
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")

@api_router.post("/scheme-incentives/payment")
async def record_scheme_payment(payment: SchemePaymentRecord):
    """Record a payment made to an employee for scheme incentives"""
    payment_doc = {
        "employee_id": payment.employee_id,
        "amount": payment.amount,
        "payment_date": payment.payment_date,
        "payment_reference": payment.payment_reference,
        "paid_by": payment.paid_by,
        "notes": payment.notes,
        "incentive_type": payment.incentive_type or "scheme",
        "created_at": datetime.utcnow()
    }
    
    result = await db.scheme_incentive_payments.insert_one(payment_doc)
    
    return {
        "success": True,
        "payment_id": str(result.inserted_id),
        "message": f"Payment of {payment.amount} AED recorded for {payment.employee_id}"
    }

@api_router.get("/scheme-incentives/payments/{employee_id}")
async def get_employee_payments(employee_id: str):
    """Get all payments made to an employee"""
    payments = await db.scheme_incentive_payments.find(
        {"employee_id": employee_id}
    ).sort("payment_date", -1).to_list(100)
    
    return [serialize_doc(p) for p in payments]

@api_router.get("/scheme-incentives/template")
async def download_scheme_template():
    """Download Excel template for scheme incentive upload"""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Scheme Incentives"
    
    # Define headers
    headers = [
        "employee_id", "employee_name", "store_branch", "customer_name",
        "scheme_type", "invoice_number", "invoice_date", "first_installment_amount",
        "total_scheme_value", "installments_paid", "scheme_status", 
        "closure_date", "last_installment_date"
    ]
    
    # Style definitions
    header_fill = PatternFill(start_color="C04365", end_color="C04365", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    # Write headers
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border
    
    # Add sample data
    sample_data = [
        ["EMP001", "Ahmed Ali", "Dubai Mall", "John Doe", "Golden Bonanza", 
         "INV-2024-001", "2024-01-15", 500, 5000, 4, "Active", "", "2024-04-15"],
        ["EMP002", "Sara Khan", "Marina Mall", "Jane Smith", "Golden Future",
         "INV-2024-002", "2024-02-01", 1000, 10000, 2, "Active", "", "2024-03-01"],
        ["EMP001", "Ahmed Ali", "Dubai Mall", "Bob Wilson", "Golden Bonanza",
         "INV-2024-003", "2023-10-01", 200, 2000, 5, "Completed", "", "2024-02-01"],
        ["EMP003", "Mohammed Hassan", "City Center", "Alice Brown", "Golden Future",
         "INV-2024-004", "2024-01-20", 150, 1500, 1, "Closed", "2024-02-15", "2024-01-20"],
    ]
    
    for row_idx, row_data in enumerate(sample_data, 2):
        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = thin_border
    
    # Adjust column widths
    column_widths = [12, 18, 15, 18, 15, 18, 12, 22, 18, 16, 14, 12, 20]
    for col, width in enumerate(column_widths, 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = width
    
    # Add instructions sheet
    instructions = wb.create_sheet("Instructions")
    instructions_content = [
        ["Scheme Incentive Upload Instructions"],
        [""],
        ["Column Descriptions:"],
        ["employee_id", "Employee ID (required) - Must match system employee ID"],
        ["employee_name", "Employee Name (required)"],
        ["store_branch", "Store/Branch name (optional)"],
        ["customer_name", "Customer Name (required)"],
        ["scheme_type", "Scheme Type (required) - 'Golden Bonanza' or 'Golden Future'"],
        ["invoice_number", "Invoice Number (required) - Unique identifier"],
        ["invoice_date", "Invoice/Enrollment Date (required) - Format: YYYY-MM-DD"],
        ["first_installment_amount", "First Installment Amount in AED (required)"],
        ["total_scheme_value", "Total Scheme Value in AED (optional)"],
        ["installments_paid", "Number of installments paid so far (default: 1)"],
        ["scheme_status", "Status: Active, Closed, or Completed (default: Active)"],
        ["closure_date", "Date customer closed (if applicable) - Format: YYYY-MM-DD"],
        ["last_installment_date", "Last installment payment date - Format: YYYY-MM-DD"],
        [""],
        ["Incentive Rules:"],
        ["- 5% of first installment (if >= 100 AED)"],
        ["- Conditions: Minimum 3 installments AND 90 days from invoice date"],
        ["- If customer closes before conditions met: Negative incentive (deducted)"],
    ]
    
    for row_idx, content in enumerate(instructions_content, 1):
        if isinstance(content, list):
            for col_idx, value in enumerate(content, 1):
                instructions.cell(row=row_idx, column=col_idx, value=value)
        else:
            instructions.cell(row=row_idx, column=1, value=content)
    
    instructions.column_dimensions['A'].width = 25
    instructions.column_dimensions['B'].width = 60
    
    # Save to bytes
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=scheme_incentive_template.xlsx"}
    )

# ===================== BULK PAYMENT APIS =====================

class BulkPaymentItem(BaseModel):
    employee_id: str
    amount: float
    
class BulkPaymentRequest(BaseModel):
    payments: List[BulkPaymentItem]
    payment_date: str
    reference_number: str
    payment_method: str = "Bank Transfer"
    notes: Optional[str] = None
    recorded_by: str

@api_router.get("/scheme-incentives/pending-by-branch")
async def get_pending_payments_by_branch(branch_id: Optional[str] = None):
    """Get all employees with pending scheme incentive balance, grouped by branch"""
    # Get all scheme incentive records
    records = await db.scheme_incentives.find({}).to_list(5000)
    payments = await db.scheme_incentive_payments.find({}).to_list(5000)
    
    # Group payments by employee
    payments_by_employee = {}
    for p in payments:
        emp_id = p.get("employee_id")
        if emp_id not in payments_by_employee:
            payments_by_employee[emp_id] = 0
        payments_by_employee[emp_id] += p.get("amount", 0)
    
    # Calculate balance for each employee
    employee_balances = {}
    for record in records:
        emp_id = record.get("employee_id")
        branch = record.get("store_branch")
        emp_name = record.get("employee_name")
        
        if emp_id not in employee_balances:
            employee_balances[emp_id] = {
                "employee_id": emp_id,
                "employee_name": emp_name,
                "branch": branch,
                "gross_incentive": 0,
                "eligible_amount": 0,
                "pending_amount": 0,
                "negative_amount": 0,
                "scheme_count": 0
            }
        
        incentive_calc = calculate_scheme_incentive_status(record)
        first_installment = record.get("first_installment_amount", 0)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            employee_balances[emp_id]["gross_incentive"] += incentive_calc["incentive_amount"]
        
        employee_balances[emp_id]["scheme_count"] += 1
        
        if incentive_calc["status"] == "Eligible":
            employee_balances[emp_id]["eligible_amount"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Pending":
            employee_balances[emp_id]["pending_amount"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            employee_balances[emp_id]["negative_amount"] += abs(incentive_calc["net_amount"])
    
    # Calculate balance to pay
    result_by_branch = {}
    for emp_id, data in employee_balances.items():
        total_paid = payments_by_employee.get(emp_id, 0)
        net_payable = data["eligible_amount"] - data["negative_amount"]
        balance = max(0, net_payable - total_paid)
        
        if balance > 0:  # Only include employees with pending balance
            branch = data["branch"] or "Unknown"
            
            # Filter by branch if specified
            if branch_id and branch != branch_id:
                continue
            
            if branch not in result_by_branch:
                result_by_branch[branch] = {
                    "branch": branch,
                    "employees": [],
                    "total_balance": 0
                }
            
            employee_data = {
                "employee_id": emp_id,
                "employee_name": data["employee_name"],
                "scheme_count": data["scheme_count"],
                "gross_incentive": round(data["gross_incentive"], 2),
                "eligible_amount": round(data["eligible_amount"], 2),
                "total_paid": round(total_paid, 2),
                "balance_to_pay": round(balance, 2)
            }
            
            result_by_branch[branch]["employees"].append(employee_data)
            result_by_branch[branch]["total_balance"] += balance
    
    # Sort employees within each branch by balance
    for branch in result_by_branch.values():
        branch["employees"].sort(key=lambda x: x["balance_to_pay"], reverse=True)
        branch["total_balance"] = round(branch["total_balance"], 2)
        branch["employee_count"] = len(branch["employees"])
    
    # Sort branches by total balance
    branches = sorted(result_by_branch.values(), key=lambda x: x["total_balance"], reverse=True)
    
    # Calculate grand totals
    grand_total = sum(b["total_balance"] for b in branches)
    total_employees = sum(b["employee_count"] for b in branches)
    
    return {
        "branches": branches,
        "summary": {
            "total_branches": len(branches),
            "total_employees_with_balance": total_employees,
            "grand_total_balance": round(grand_total, 2)
        }
    }

@api_router.post("/scheme-incentives/bulk-payment")
async def process_bulk_payment(request: BulkPaymentRequest):
    """Process bulk payment for multiple employees at once"""
    if not request.payments:
        raise HTTPException(status_code=400, detail="No payments provided")
    
    successful = 0
    failed = []
    total_amount = 0
    
    for payment in request.payments:
        try:
            payment_doc = {
                "employee_id": payment.employee_id,
                "amount": payment.amount,
                "payment_date": request.payment_date,
                "reference_number": request.reference_number,
                "payment_method": request.payment_method,
                "notes": request.notes or f"Bulk payment - {len(request.payments)} employees",
                "recorded_by": request.recorded_by,
                "bulk_payment": True,
                "created_at": datetime.utcnow()
            }
            
            await db.scheme_incentive_payments.insert_one(payment_doc)
            successful += 1
            total_amount += payment.amount
            
        except Exception as e:
            failed.append({
                "employee_id": payment.employee_id,
                "error": str(e)
            })
    
    return {
        "success": True,
        "payments_processed": successful,
        "payments_failed": len(failed),
        "total_amount_paid": round(total_amount, 2),
        "reference_number": request.reference_number,
        "failed_payments": failed[:10] if failed else []
    }

@api_router.get("/scheme-incentives/payment-template")
async def download_payment_template(branch_id: Optional[str] = None):
    """Download Excel template with pending balances for bulk payment"""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    # Get pending balances
    pending_data = await get_pending_payments_by_branch(branch_id)
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Pending Payments"
    
    # Headers
    headers = ["Employee ID", "Employee Name", "Branch", "Eligible Amount", "Already Paid", 
               "Balance Due", "Payment Amount", "Payment Reference", "Payment Method", "Notes"]
    
    header_fill = PatternFill(start_color="C04365", end_color="C04365", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border
    
    # Data rows
    row_idx = 2
    for branch in pending_data["branches"]:
        for emp in branch["employees"]:
            ws.cell(row=row_idx, column=1, value=emp["employee_id"]).border = thin_border
            ws.cell(row=row_idx, column=2, value=emp["employee_name"]).border = thin_border
            ws.cell(row=row_idx, column=3, value=branch["branch"]).border = thin_border
            ws.cell(row=row_idx, column=4, value=emp["eligible_amount"]).border = thin_border
            ws.cell(row=row_idx, column=5, value=emp["total_paid"]).border = thin_border
            ws.cell(row=row_idx, column=6, value=emp["balance_to_pay"]).border = thin_border
            # Payment amount - default to balance due
            ws.cell(row=row_idx, column=7, value=emp["balance_to_pay"]).border = thin_border
            ws.cell(row=row_idx, column=8, value="").border = thin_border  # Reference
            ws.cell(row=row_idx, column=9, value="Bank Transfer").border = thin_border  # Method
            ws.cell(row=row_idx, column=10, value="").border = thin_border  # Notes
            row_idx += 1
    
    # Adjust column widths
    widths = [12, 20, 15, 15, 12, 12, 15, 18, 15, 25]
    for col, width in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = width
    
    # Summary at bottom
    row_idx += 1
    ws.cell(row=row_idx, column=5, value="TOTAL:").font = Font(bold=True)
    ws.cell(row=row_idx, column=6, value=pending_data["summary"]["grand_total_balance"]).font = Font(bold=True)
    
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    filename = f"payment_template_{branch_id or 'all_branches'}_{datetime.utcnow().strftime('%Y%m%d')}.xlsx"
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@api_router.post("/scheme-incentives/upload-payments")
async def upload_bulk_payments(file: UploadFile = File(...), recorded_by: str = "system"):
    """Upload bulk payments from Excel file"""
    import io
    from openpyxl import load_workbook
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Please upload an Excel file")
    
    try:
        contents = await file.read()
        workbook = load_workbook(io.BytesIO(contents))
        sheet = workbook.active
        
        headers = [cell.value.lower().replace(" ", "_") if cell.value else f"col_{i}" 
                   for i, cell in enumerate(sheet[1])]
        
        payments_recorded = 0
        skipped = 0
        errors = []
        total_amount = 0
        
        for row_idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
            try:
                data = dict(zip(headers, row))
                
                employee_id = data.get("employee_id")
                payment_amount = data.get("payment_amount") or data.get("amount")
                
                if not employee_id or not payment_amount or float(payment_amount) <= 0:
                    skipped += 1
                    continue
                
                payment_date = data.get("payment_date")
                if isinstance(payment_date, datetime):
                    payment_date = payment_date.strftime("%Y-%m-%d")
                else:
                    payment_date = datetime.utcnow().strftime("%Y-%m-%d")
                
                payment_doc = {
                    "employee_id": str(employee_id).strip(),
                    "amount": float(payment_amount),
                    "payment_date": payment_date,
                    "reference_number": str(data.get("payment_reference", "") or data.get("reference_number", "")).strip() or f"UPLOAD-{datetime.utcnow().strftime('%Y%m%d%H%M')}",
                    "payment_method": str(data.get("payment_method", "Bank Transfer")).strip(),
                    "notes": str(data.get("notes", "")).strip() or "Uploaded via Excel",
                    "recorded_by": recorded_by,
                    "uploaded": True,
                    "created_at": datetime.utcnow()
                }
                
                await db.scheme_incentive_payments.insert_one(payment_doc)
                payments_recorded += 1
                total_amount += payment_doc["amount"]
                
            except Exception as e:
                errors.append(f"Row {row_idx}: {str(e)}")
        
        return {
            "success": True,
            "payments_recorded": payments_recorded,
            "rows_skipped": skipped,
            "total_amount": round(total_amount, 2),
            "errors": errors[:10] if errors else []
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")

@api_router.get("/scheme-incentives/payment-history")
async def get_payment_history(
    branch_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 100
):
    """Get payment history with filters"""
    query = {}
    
    if start_date:
        query["payment_date"] = {"$gte": start_date}
    if end_date:
        if "payment_date" in query:
            query["payment_date"]["$lte"] = end_date
        else:
            query["payment_date"] = {"$lte": end_date}
    
    payments = await db.scheme_incentive_payments.find(query).sort("created_at", -1).to_list(limit)
    
    # Get employee info for branch filtering
    if branch_id:
        # Get employees from this branch
        branch_employees = await db.scheme_incentives.find(
            {"store_branch": branch_id}
        ).distinct("employee_id")
        
        payments = [p for p in payments if p.get("employee_id") in branch_employees]
    
    return {
        "payments": [serialize_doc(p) for p in payments],
        "total_count": len(payments),
        "total_amount": round(sum(p.get("amount", 0) for p in payments), 2)
    }

@api_router.delete("/scheme-incentives/payment/{payment_id}")
async def delete_payment(payment_id: str):
    """Delete a payment record (for corrections)"""
    from bson import ObjectId
    try:
        result = await db.scheme_incentive_payments.delete_one({"_id": ObjectId(payment_id)})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Payment not found")
        return {"success": True, "message": "Payment deleted"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# ===================== END BULK PAYMENT APIS =====================

@api_router.delete("/scheme-incentives/{invoice_number}")
async def delete_scheme_record(invoice_number: str):
    """Delete a scheme incentive record"""
    result = await db.scheme_incentives.delete_one({"invoice_number": invoice_number})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"success": True, "message": f"Record {invoice_number} deleted"}

@api_router.put("/scheme-incentives/{invoice_number}")
async def update_scheme_record(invoice_number: str, updates: dict):
    """Update a scheme incentive record"""
    updates["updated_at"] = datetime.utcnow()
    result = await db.scheme_incentives.update_one(
        {"invoice_number": invoice_number},
        {"$set": updates}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"success": True, "message": f"Record {invoice_number} updated"}

@api_router.get("/scheme-incentives/employee-report/{employee_id}")
async def get_employee_scheme_report(employee_id: str):
    """Get detailed scheme incentive report for an employee (for HR view)"""
    records = await db.scheme_incentives.find({"employee_id": employee_id}).sort("invoice_date", -1).to_list(1000)
    payments = await db.scheme_incentive_payments.find({"employee_id": employee_id}).sort("payment_date", -1).to_list(100)
    
    if not records:
        return {
            "employee_id": employee_id,
            "employee_name": "Unknown",
            "summary": {
                "total_schemes": 0,
                "active_schemes": 0,
                "completed_schemes": 0,
                "early_closures": 0,
                "total_first_installments": 0,
                "gross_incentive": 0,
                "pending_amount": 0,
                "eligible_amount": 0,
                "negative_deductions": 0,
                "total_paid": 0,
                "balance_to_pay": 0,
                "running_balance": 0
            },
            "schemes_by_type": {},
            "schemes_by_month": [],
            "records": [],
            "payments": []
        }
    
    employee_name = records[0].get("employee_name", "Unknown")
    store_branch = records[0].get("store_branch", "-")
    
    # Calculate statistics
    total_schemes = len(records)
    active_schemes = 0
    completed_schemes = 0
    early_closures = 0
    total_first_installments = 0
    gross_incentive = 0
    pending_amount = 0
    eligible_amount = 0
    negative_deductions = 0
    
    schemes_by_type = {"Golden Bonanza": 0, "Golden Future": 0}
    schemes_by_month = {}
    
    processed_records = []
    
    for record in records:
        scheme_status = record.get("scheme_status", "Active")
        scheme_type = record.get("scheme_type", "Unknown")
        first_installment = record.get("first_installment_amount", 0)
        invoice_date = record.get("invoice_date", "")
        
        # Count by status
        if scheme_status == "Active":
            active_schemes += 1
        elif scheme_status == "Completed":
            completed_schemes += 1
        elif scheme_status == "Closed":
            # Check if it was early closure
            incentive_calc = calculate_scheme_incentive_status(record)
            if not incentive_calc["conditions_met"]:
                early_closures += 1
        
        # Count by type
        if scheme_type in schemes_by_type:
            schemes_by_type[scheme_type] += 1
        
        # Count by month
        if invoice_date:
            month_key = invoice_date[:7]  # YYYY-MM
            if month_key not in schemes_by_month:
                schemes_by_month[month_key] = {"month": month_key, "count": 0, "first_installments": 0, "incentive": 0}
            schemes_by_month[month_key]["count"] += 1
            schemes_by_month[month_key]["first_installments"] += first_installment
        
        total_first_installments += first_installment
        
        # Calculate incentive
        incentive_calc = calculate_scheme_incentive_status(record)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            gross_incentive += incentive_calc["incentive_amount"]
            if invoice_date:
                month_key = invoice_date[:7]
                if month_key in schemes_by_month:
                    schemes_by_month[month_key]["incentive"] += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            pending_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Eligible":
            eligible_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            negative_deductions += abs(incentive_calc["net_amount"])
        
        # Add to processed records
        serialized = serialize_doc(record)
        serialized.update(incentive_calc)
        processed_records.append(serialized)
    
    # Calculate totals
    total_paid = sum(p.get("amount", 0) for p in payments)
    net_payable = eligible_amount - negative_deductions
    balance_to_pay = max(0, net_payable - total_paid)
    
    # Running balance includes pending amounts that will become eligible
    running_balance = balance_to_pay + pending_amount - negative_deductions
    
    # Sort schemes by month
    sorted_months = sorted(schemes_by_month.values(), key=lambda x: x["month"], reverse=True)
    
    return {
        "employee_id": employee_id,
        "employee_name": employee_name,
        "store_branch": store_branch,
        "summary": {
            "total_schemes": total_schemes,
            "active_schemes": active_schemes,
            "completed_schemes": completed_schemes,
            "early_closures": early_closures,
            "total_first_installments": round(total_first_installments, 2),
            "gross_incentive": round(gross_incentive, 2),
            "pending_amount": round(pending_amount, 2),
            "eligible_amount": round(eligible_amount, 2),
            "negative_deductions": round(negative_deductions, 2),
            "total_paid": round(total_paid, 2),
            "balance_to_pay": round(balance_to_pay, 2),
            "running_balance": round(running_balance, 2)
        },
        "schemes_by_type": schemes_by_type,
        "schemes_by_month": sorted_months,
        "records": processed_records,
        "payments": [serialize_doc(p) for p in payments]
    }

@api_router.get("/scheme-incentives/branch-summary")
async def get_branch_scheme_summary():
    """Get scheme incentive summary by branch for HR dashboard"""
    records = await db.scheme_incentives.find({}).to_list(5000)
    
    branch_data = {}
    
    for record in records:
        branch = record.get("store_branch") or "Unknown"
        if branch not in branch_data:
            branch_data[branch] = {
                "branch": branch,
                "total_schemes": 0,
                "total_first_installments": 0,
                "gross_incentive": 0,
                "early_closures": 0,
                "employees": set()
            }
        
        branch_data[branch]["total_schemes"] += 1
        branch_data[branch]["total_first_installments"] += record.get("first_installment_amount", 0)
        branch_data[branch]["employees"].add(record.get("employee_id"))
        
        if record.get("scheme_status") == "Closed":
            incentive_calc = calculate_scheme_incentive_status(record)
            if not incentive_calc["conditions_met"]:
                branch_data[branch]["early_closures"] += 1
        
        if record.get("first_installment_amount", 0) >= MIN_FIRST_INSTALLMENT:
            branch_data[branch]["gross_incentive"] += record.get("first_installment_amount", 0) * SCHEME_INCENTIVE_PERCENTAGE
    
    # Convert sets to counts and round values
    result = []
    for branch, data in branch_data.items():
        result.append({
            "branch": branch,
            "total_schemes": data["total_schemes"],
            "total_employees": len(data["employees"]),
            "total_first_installments": round(data["total_first_installments"], 2),
            "gross_incentive": round(data["gross_incentive"], 2),
            "early_closures": data["early_closures"]
        })
    
    result.sort(key=lambda x: x["total_schemes"], reverse=True)
    return result

# Notification Routes
@api_router.get("/notifications/{employee_id}")
async def get_notifications(employee_id: str, limit: int = 50, unread_only: bool = False):
    """Get notifications for a specific employee"""
    query = {"recipient_employee_id": employee_id}
    if unread_only:
        query["is_read"] = False
    
    notifications = await db.notifications.find(query).sort("created_at", -1).limit(limit).to_list(limit)
    
    # Get unread count
    unread_count = await db.notifications.count_documents({
        "recipient_employee_id": employee_id,
        "is_read": False
    })
    
    return {
        "notifications": [serialize_doc(n) for n in notifications],
        "unread_count": unread_count
    }

@api_router.post("/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str):
    """Mark a notification as read"""
    result = await db.notifications.update_one(
        {"notification_id": notification_id},
        {"$set": {"is_read": True}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Notification marked as read"}

@api_router.post("/notifications/{employee_id}/read-all")
async def mark_all_notifications_read(employee_id: str):
    """Mark all notifications as read for an employee"""
    result = await db.notifications.update_many(
        {"recipient_employee_id": employee_id, "is_read": False},
        {"$set": {"is_read": True}}
    )
    return {"message": f"Marked {result.modified_count} notifications as read"}

@api_router.delete("/notifications/{notification_id}")
async def delete_notification(notification_id: str):
    """Delete a notification"""
    result = await db.notifications.delete_one({"notification_id": notification_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Notification deleted"}

# Branch Routes
@api_router.post("/branches", response_model=Branch)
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

@api_router.get("/departments", response_model=List[Department])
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
    
    result: List[Department] = []
    for d in docs:
        d["id"] = str(d["_id"])
        d.pop("_id")
        # Add employee count - match by department name
        d["employee_count"] = dept_counts.get(d["name"], 0)
        result.append(Department(**d))
    return result

@api_router.post("/departments", response_model=Department)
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
            return Department(**updated)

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

    return Department(**doc)

@api_router.put("/departments/{department_id}", response_model=Department)
async def update_department(department_id: str, data: DepartmentUpdate, updated_by: str):
    # Only HR can manage departments
    hr_user = await db.users.find_one({"employee_id": updated_by})
    if not hr_user or hr_user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can manage departments")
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

    if not update:
        raise HTTPException(status_code=400, detail="No changes provided")

    update["updated_by"] = updated_by
    update["updated_at"] = datetime.utcnow()

    await db.departments.update_one({"department_id": department_id}, {"$set": update})
    updated = await db.departments.find_one({"department_id": department_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")

    await _create_audit_log(
        actor_employee_id=updated_by,
        actor_role="hr",
        action="update",
        entity_type="department",
        entity_id=department_id,
        details=update,
    )

    return Department(**updated)

@api_router.post("/departments/{department_id}/deactivate", response_model=Department)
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

    return Department(**updated)

@api_router.get("/audit-logs", response_model=List[AuditLog])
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


@api_router.get("/branches", response_model=List[Branch])
async def get_branches():
    branches = await db.branches.find().to_list(1000)
    for branch in branches:
        branch["id"] = str(branch["_id"])
        branch.pop("_id")
    return [Branch(**branch) for branch in branches]

@api_router.put("/branches/{branch_id}")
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

@api_router.delete("/branches/{branch_id}")
async def delete_branch(branch_id: str):
    result = await db.branches.delete_one({"branch_id": branch_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Branch not found")
    return {"message": "Branch deleted successfully"}


HEAD_OFFICE_BRANCH_ID = "HEADOFFICE"
RETAIL_DEPARTMENT_NAME = "Retail Sales"

def _is_head_office_user(user_dict: Dict[str, Any]) -> bool:
    branch = (user_dict.get("branch_id") or "").strip().upper()
    # Only HEAD_OFFICE branch users are considered Head Office users
    return branch == HEAD_OFFICE_BRANCH_ID.upper()

async def _validate_user_hierarchy(user_dict: Dict[str, Any]):
    """Validate hierarchy based on department/branch.

    Retail:
      director_id required for manager/employee.
      manager_id required for employee.

    Head Office:
      - role=hod: no hod_id required
      - role=manager: hod_id required
      - role=employee: hod_id + manager_id required
    """

    role = user_dict.get("role")
    is_ho = _is_head_office_user(user_dict)

    # Ensure Head Office users are consistently tagged to HEAD_OFFICE branch
    if is_ho:
        user_dict["branch_id"] = HEAD_OFFICE_BRANCH_ID

    if not is_ho:
        # Retail rules (existing behavior but with extra validation)
        if role in {"director"}:
            return
        if role == "manager":
            if not user_dict.get("director_id"):
                raise HTTPException(status_code=400, detail="Retail manager must have director_id")
            return
        if role == "employee":
            if not user_dict.get("director_id"):
                raise HTTPException(status_code=400, detail="Retail employee must have director_id")
            if not user_dict.get("manager_id"):
                raise HTTPException(status_code=400, detail="Employee must have manager_id")
            return
        return

    # Head Office rules
    if role == "hod":
        # HOD reports to COO implicitly
        user_dict.pop("director_id", None)
        return

    if role == "manager":
        user_dict.pop("director_id", None)
        if not user_dict.get("hod_id"):
            raise HTTPException(status_code=400, detail="Head Office manager must have hod_id")
        return

    if role == "employee":
        user_dict.pop("director_id", None)
        if not user_dict.get("hod_id"):
            raise HTTPException(status_code=400, detail="Head Office employee must have hod_id")
        if not user_dict.get("manager_id"):
            raise HTTPException(status_code=400, detail="Employee must have manager_id")
        return

# User Routes
@api_router.post("/users", response_model=User)
async def create_user(user_data: UserCreate, requested_by: Optional[str] = None):
    # Enforce RBAC permission if requested_by is provided
    if requested_by:
        await verify_permission(requested_by, "employees", "add")
    
    existing_user = await db.users.find_one({"employee_id": user_data.employee_id})
    if existing_user:
        raise HTTPException(status_code=400, detail="Employee ID already exists")

    user_dict = user_data.dict()

    # Validate hierarchy rules for Retail vs Head Office
    await _validate_user_hierarchy(user_dict)

    user_dict["password"] = hash_password(user_data.password)
    user_dict["created_at"] = datetime.utcnow()

    result = await db.users.insert_one(user_dict)
    user_dict["id"] = str(result.inserted_id)
    user_dict.pop("_id", None)
    user_dict.pop("password")

    return User(**user_dict)

@api_router.post("/employees/full")
async def create_employee_full(employee_data: EmployeeCreateFull, requested_by: Optional[str] = None):
    """Create an employee with full personal, employment, and salary details"""
    # Enforce RBAC permission if requested_by is provided
    if requested_by:
        await verify_permission(requested_by, "employees", "add")
    
    existing_user = await db.users.find_one({"employee_id": employee_data.employee_id})
    if existing_user:
        raise HTTPException(status_code=400, detail="Employee ID already exists")
    
    employee_dict = employee_data.dict()
    
    # Combine first, middle, last name into display name
    name_parts = [employee_data.first_name]
    if employee_data.middle_name:
        name_parts.append(employee_data.middle_name)
    name_parts.append(employee_data.last_name)
    employee_dict["name"] = " ".join(name_parts)
    employee_dict["email"] = employee_data.work_email
    
    # Calculate gross salary
    basic = employee_data.basic_salary or 0
    housing = employee_data.housing_allowance or 0
    transport = employee_data.transport_allowance or 0
    food = employee_data.food_allowance or 0
    phone = employee_data.phone_allowance or 0
    other = employee_data.other_allowances or 0
    employee_dict["gross_salary"] = basic + housing + transport + food + phone + other
    
    # Hash password
    employee_dict["password"] = hash_password(employee_data.password)
    employee_dict["created_at"] = datetime.utcnow().isoformat()
    employee_dict["updated_at"] = datetime.utcnow().isoformat()
    employee_dict["status"] = "active"
    
    # Calculate document expiry alerts with configurable days
    expiry_alerts = []
    today = datetime.utcnow().date()
    
    def check_expiry(date_str, doc_name, alert_days):
        if date_str:
            try:
                exp_date = datetime.fromisoformat(date_str.replace('Z', '')).date()
                days_until = (exp_date - today).days
                if days_until <= alert_days:
                    expiry_alerts.append({
                        "document": doc_name,
                        "expiry_date": date_str,
                        "days_until_expiry": days_until,
                        "alert_threshold_days": alert_days,
                        "status": "expired" if days_until < 0 else "critical" if days_until <= 30 else "warning"
                    })
            except:
                pass
    
    # Different alert thresholds: Passport=120 days, Emirates ID=60, Visa=60, Labour Card=60, Insurance=60
    check_expiry(employee_data.passport_expiry, "Passport", 120)
    check_expiry(employee_data.emirates_id_expiry, "Emirates ID", 60)
    check_expiry(employee_data.visa_expiry, "Visa", 60)
    check_expiry(employee_data.labour_card_expiry, "Labour Card", 60)
    check_expiry(employee_data.insurance_card_expiry, "Medical Insurance", 60)
    
    employee_dict["document_expiry_alerts"] = expiry_alerts
    
    result = await db.users.insert_one(employee_dict)
    
    # Return response without sensitive data
    employee_dict["id"] = str(result.inserted_id)
    employee_dict.pop("_id", None)
    employee_dict.pop("password", None)
    
    return {
        "success": True,
        "message": "Employee created successfully",
        "employee_id": employee_data.employee_id,
        "name": employee_dict["name"],
        "document_alerts": expiry_alerts if expiry_alerts else None
    }

@api_router.get("/employees/next-id/{prefix}")
async def get_next_employee_id(prefix: str = "EMP"):
    """Get next sequential employee ID based on prefix (EMP, MGR, DIR, HR, HOD)"""
    # Find highest existing ID with this prefix
    pattern = f"^{prefix}\\d+"
    existing = await db.users.find(
        {"employee_id": {"$regex": pattern}},
        {"employee_id": 1}
    ).sort("employee_id", -1).limit(10).to_list(10)
    
    max_num = 0
    for emp in existing:
        try:
            emp_id = emp.get("employee_id", "")
            num_part = emp_id[len(prefix):]
            num = int(num_part)
            if num > max_num:
                max_num = num
        except:
            continue
    
    next_num = max_num + 1
    next_id = f"{prefix}{str(next_num).zfill(3)}"  # Zero-padded to 3 digits
    
    return {
        "prefix": prefix,
        "next_number": next_num,
        "next_id": next_id
    }

@api_router.get("/employees/generate-password-from-dob")
async def generate_password_from_dob(dob: str):
    """Generate password from date of birth in MMDDYYYY format"""
    try:
        # Parse date - supports formats: YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY
        date_obj = None
        for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y"]:
            try:
                date_obj = datetime.strptime(dob, fmt)
                break
            except:
                continue
        
        if not date_obj:
            raise ValueError("Could not parse date")
        
        # Format as MMDDYYYY
        password = date_obj.strftime("%m%d%Y")
        return {"password": password, "format": "MMDDYYYY"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {str(e)}")

@api_router.get("/celebrations/today")
async def get_today_celebrations():
    """Get today's birthdays, wedding anniversaries, and work anniversaries"""
    today = datetime.utcnow()
    today_month = today.month
    today_day = today.day
    
    celebrations = {
        "birthdays": [],
        "wedding_anniversaries": [],
        "work_anniversaries": []
    }
    
    # Get all active employees
    employees = await db.users.find(
        {"status": {"$ne": "inactive"}},
        {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "last_name": 1,
         "date_of_birth": 1, "wedding_anniversary": 1, "date_of_joining": 1,
         "branch_id": 1, "department": 1, "designation": 1}
    ).to_list(1000)
    
    for emp in employees:
        emp_name = emp.get("name") or f"{emp.get('first_name', '')} {emp.get('last_name', '')}".strip()
        
        # Check birthday
        dob = emp.get("date_of_birth")
        if dob:
            try:
                dob_date = datetime.fromisoformat(dob.replace('Z', ''))
                if dob_date.month == today_month and dob_date.day == today_day:
                    age = today.year - dob_date.year
                    celebrations["birthdays"].append({
                        "employee_id": emp.get("employee_id"),
                        "name": emp_name,
                        "department": emp.get("department"),
                        "designation": emp.get("designation"),
                        "type": "birthday",
                        "years": age,
                        "message": f"Happy {age}th Birthday!"
                    })
            except:
                pass
        
        # Check wedding anniversary
        wedding_date = emp.get("wedding_anniversary")
        if wedding_date:
            try:
                wed_date = datetime.fromisoformat(wedding_date.replace('Z', ''))
                if wed_date.month == today_month and wed_date.day == today_day:
                    years = today.year - wed_date.year
                    celebrations["wedding_anniversaries"].append({
                        "employee_id": emp.get("employee_id"),
                        "name": emp_name,
                        "department": emp.get("department"),
                        "designation": emp.get("designation"),
                        "type": "wedding_anniversary",
                        "years": years,
                        "message": f"Happy {years} Year Wedding Anniversary!"
                    })
            except:
                pass
        
        # Check work anniversary
        joining_date = emp.get("date_of_joining")
        if joining_date:
            try:
                join_date = datetime.fromisoformat(joining_date.replace('Z', ''))
                if join_date.month == today_month and join_date.day == today_day and join_date.year != today.year:
                    years = today.year - join_date.year
                    celebrations["work_anniversaries"].append({
                        "employee_id": emp.get("employee_id"),
                        "name": emp_name,
                        "department": emp.get("department"),
                        "designation": emp.get("designation"),
                        "type": "work_anniversary",
                        "years": years,
                        "message": f"Congratulations on completing {years} years with us!"
                    })
            except:
                pass
    
    # Count totals
    celebrations["total_celebrations"] = (
        len(celebrations["birthdays"]) +
        len(celebrations["wedding_anniversaries"]) +
        len(celebrations["work_anniversaries"])
    )
    celebrations["date"] = today.strftime("%Y-%m-%d")
    
    return celebrations

@api_router.get("/documents/expiring")
async def get_expiring_documents():
    """Get all documents expiring soon across all employees"""
    today = datetime.utcnow().date()
    
    # Threshold days for each document type
    thresholds = {
        "passport_expiry": {"name": "Passport", "days": 120},
        "emirates_id_expiry": {"name": "Emirates ID", "days": 60},
        "visa_expiry": {"name": "Visa", "days": 60},
        "labour_card_expiry": {"name": "Labour Card", "days": 60},
        "insurance_card_expiry": {"name": "Medical Insurance", "days": 60}
    }
    
    employees = await db.users.find(
        {"status": {"$ne": "inactive"}},
        {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "last_name": 1,
         "branch_id": 1, "department": 1,
         "passport_expiry": 1, "emirates_id_expiry": 1, "visa_expiry": 1,
         "labour_card_expiry": 1, "insurance_card_expiry": 1}
    ).to_list(1000)
    
    expiring_docs = []
    
    for emp in employees:
        emp_name = emp.get("name") or f"{emp.get('first_name', '')} {emp.get('last_name', '')}".strip()
        
        for field, info in thresholds.items():
            date_str = emp.get(field)
            if date_str:
                try:
                    exp_date = datetime.fromisoformat(date_str.replace('Z', '')).date()
                    days_until = (exp_date - today).days
                    if days_until <= info["days"]:
                        expiring_docs.append({
                            "employee_id": emp.get("employee_id"),
                            "employee_name": emp_name,
                            "branch": emp.get("branch_id"),
                            "department": emp.get("department"),
                            "document_type": info["name"],
                            "expiry_date": date_str,
                            "days_until_expiry": days_until,
                            "status": "expired" if days_until < 0 else "critical" if days_until <= 30 else "warning",
                            "threshold_days": info["days"]
                        })
                except:
                    pass
    
    # Sort by days until expiry
    expiring_docs.sort(key=lambda x: x["days_until_expiry"])
    
    # Group by status
    expired = [d for d in expiring_docs if d["status"] == "expired"]
    critical = [d for d in expiring_docs if d["status"] == "critical"]
    warning = [d for d in expiring_docs if d["status"] == "warning"]
    
    return {
        "summary": {
            "total_expiring": len(expiring_docs),
            "expired": len(expired),
            "critical": len(critical),
            "warning": len(warning)
        },
        "documents": expiring_docs,
        "by_status": {
            "expired": expired,
            "critical": critical,
            "warning": warning
        }
    }

@api_router.get("/employees/{employee_id}/full")
async def get_employee_full(employee_id: str):
    """Get complete employee details"""
    employee = await db.users.find_one({"employee_id": employee_id})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    employee["id"] = str(employee["_id"])
    employee.pop("_id", None)
    employee.pop("password", None)
    
    # Recalculate document expiry alerts
    expiry_alerts = []
    today = datetime.utcnow().date()
    
    def check_expiry(date_str, doc_name):
        if date_str:
            try:
                exp_date = datetime.fromisoformat(date_str.replace('Z', '')).date()
                days_until = (exp_date - today).days
                if days_until <= 90:
                    expiry_alerts.append({
                        "document": doc_name,
                        "expiry_date": date_str,
                        "days_until_expiry": days_until,
                        "status": "expired" if days_until < 0 else "critical" if days_until <= 30 else "warning"
                    })
            except:
                pass
    
    check_expiry(employee.get("passport_expiry"), "Passport")
    check_expiry(employee.get("emirates_id_expiry"), "Emirates ID")
    check_expiry(employee.get("visa_expiry"), "Visa")
    check_expiry(employee.get("labour_card_expiry"), "Labour Card")
    check_expiry(employee.get("insurance_card_expiry"), "Medical Insurance")
    
    employee["document_expiry_alerts"] = expiry_alerts
    
    return employee

@api_router.put("/employees/{employee_id}/full")
async def update_employee_full(employee_id: str, update_data: dict):
    """Update employee with full details"""
    existing = await db.users.find_one({"employee_id": employee_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Don't allow password update through this endpoint
    update_data.pop("password", None)
    update_data.pop("_id", None)
    
    # Recalculate name if name parts are updated
    if any(k in update_data for k in ["first_name", "middle_name", "last_name"]):
        first = update_data.get("first_name", existing.get("first_name", ""))
        middle = update_data.get("middle_name", existing.get("middle_name", ""))
        last = update_data.get("last_name", existing.get("last_name", ""))
        name_parts = [first]
        if middle:
            name_parts.append(middle)
        name_parts.append(last)
        update_data["name"] = " ".join(name_parts)
    
    # Recalculate gross salary if any salary component changes
    salary_fields = ["basic_salary", "housing_allowance", "transport_allowance", 
                     "food_allowance", "phone_allowance", "other_allowances"]
    if any(k in update_data for k in salary_fields):
        basic = update_data.get("basic_salary", existing.get("basic_salary", 0)) or 0
        housing = update_data.get("housing_allowance", existing.get("housing_allowance", 0)) or 0
        transport = update_data.get("transport_allowance", existing.get("transport_allowance", 0)) or 0
        food = update_data.get("food_allowance", existing.get("food_allowance", 0)) or 0
        phone = update_data.get("phone_allowance", existing.get("phone_allowance", 0)) or 0
        other = update_data.get("other_allowances", existing.get("other_allowances", 0)) or 0
        update_data["gross_salary"] = basic + housing + transport + food + phone + other
    
    update_data["updated_at"] = datetime.utcnow().isoformat()
    
    await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": update_data}
    )
    
    return {"success": True, "message": "Employee updated successfully"}

@api_router.get("/employees/expiring-documents")
async def get_expiring_documents(days: int = 90):
    """Get list of employees with expiring documents"""
    employees = await db.users.find({"status": {"$ne": "inactive"}}).to_list(1000)
    
    expiring = []
    today = datetime.utcnow().date()
    
    for emp in employees:
        alerts = []
        
        def check_expiry(date_str, doc_name):
            if date_str:
                try:
                    exp_date = datetime.fromisoformat(date_str.replace('Z', '')).date()
                    days_until = (exp_date - today).days
                    if days_until <= days:
                        alerts.append({
                            "document": doc_name,
                            "expiry_date": date_str,
                            "days_until_expiry": days_until,
                            "status": "expired" if days_until < 0 else "critical" if days_until <= 30 else "warning"
                        })
                except:
                    pass
        
        check_expiry(emp.get("passport_expiry"), "Passport")
        check_expiry(emp.get("emirates_id_expiry"), "Emirates ID")
        check_expiry(emp.get("visa_expiry"), "Visa")
        check_expiry(emp.get("labour_card_expiry"), "Labour Card")
        check_expiry(emp.get("insurance_card_expiry"), "Medical Insurance")
        
        if alerts:
            expiring.append({
                "employee_id": emp.get("employee_id"),
                "name": emp.get("name"),
                "branch_id": emp.get("branch_id"),
                "alerts": alerts
            })
    
    # Sort by most critical first
    expiring.sort(key=lambda x: min(a["days_until_expiry"] for a in x["alerts"]))
    
    return {
        "total_employees_with_expiring_docs": len(expiring),
        "employees": expiring
    }

@api_router.get("/users", response_model=List[User])
async def get_all_users(role: Optional[str] = None, branch_id: Optional[str] = None):
    query = {}
    if role:
        query["role"] = role
    if branch_id:
        query["branch_id"] = branch_id
    
    users = await db.users.find(query).to_list(1000)
    for user in users:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return [User(**user) for user in users]

@api_router.get("/users/{employee_id}", response_model=User)
async def get_user(employee_id: str):
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user["id"] = str(user["_id"])
    user.pop("_id")
    user.pop("password", None)
    return User(**user)

@api_router.put("/users/{employee_id}")
async def update_user(employee_id: str, update_data: UserUpdate, requested_by: Optional[str] = None):
    # Enforce RBAC permission if requested_by is provided
    if requested_by:
        await verify_permission(requested_by, "employees", "update")
    
    update_dict = {k: v for k, v in update_data.dict().items() if v is not None}

    existing = await db.users.find_one({"employee_id": employee_id})
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")

    # Validate hierarchy rules when hierarchy-related fields change
    merged = {**existing, **update_dict}
    # remove Mongo _id and password before validation
    merged.pop("_id", None)
    merged.pop("password", None)
    await _validate_user_hierarchy(merged)

    # Ensure we persist any normalization changes from validation (e.g., HO branch_id)
    update_dict = {k: merged.get(k) for k in merged.keys() if k in {"branch_id", "director_id", "hod_id", "manager_id", "department"}} | {
        k: v for k, v in update_dict.items() if k not in {"branch_id", "director_id", "hod_id", "manager_id", "department"}
    }

    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": update_dict}
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")

    updated = await db.users.find_one({"employee_id": employee_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    updated.pop("password", None)
    return User(**updated)

@api_router.delete("/users/{employee_id}")
async def deactivate_user(employee_id: str, requested_by: Optional[str] = None):
    """Deactivate a user (soft delete - sets is_active to false)"""
    # Enforce RBAC permission if requested_by is provided
    if requested_by:
        await verify_permission(requested_by, "employees", "update")  # Changed from delete to update
    
    # Soft delete - set is_active to false instead of deleting
    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"is_active": False, "deactivated_at": datetime.utcnow().isoformat()}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deactivated successfully"}

@api_router.post("/users/{employee_id}/reactivate")
async def reactivate_user(employee_id: str, requested_by: Optional[str] = None):
    """Reactivate a previously deactivated user"""
    # Enforce RBAC permission if requested_by is provided
    if requested_by:
        await verify_permission(requested_by, "employees", "update")
    
    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"is_active": True}, "$unset": {"deactivated_at": ""}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User reactivated successfully"}

# ============ Password Management APIs ============

class PasswordResetRequest(BaseModel):
    employee_id: str
    reset_by: str  # Employee ID of admin performing reset

class PasswordChangeRequest(BaseModel):
    employee_id: str
    current_password: Optional[str] = None  # Optional for forced reset
    new_password: str

class PasswordValidateRequest(BaseModel):
    password: str

@api_router.post("/password/validate")
async def validate_password(request: PasswordValidateRequest):
    """Validate password strength without saving"""
    result = validate_password_strength(request.password)
    return result

@api_router.post("/password/reset")
async def reset_user_password(request: PasswordResetRequest):
    """Admin resets a user's password - generates temporary password"""
    # Verify the user exists
    user = await db.users.find_one({"employee_id": request.employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Verify the admin has permission (hr, coo, superadmin)
    admin = await db.users.find_one({"employee_id": request.reset_by})
    if not admin or admin.get("role") not in ["hr", "coo", "superadmin"]:
        raise HTTPException(status_code=403, detail="Only HR, COO, or SuperAdmin can reset passwords")
    
    # Generate temporary password
    temp_password = generate_temporary_password()
    
    # Update user with new password and force change flag
    await db.users.update_one(
        {"employee_id": request.employee_id},
        {
            "$set": {
                "password": hash_password(temp_password),
                "must_change_password": True,
                "password_reset_at": datetime.utcnow(),
                "password_reset_by": request.reset_by
            }
        }
    )
    
    # Create mock email record (for future Outlook integration)
    email_record = {
        "type": "password_reset",
        "to_email": user.get("email"),
        "to_name": user.get("name"),
        "to_employee_id": request.employee_id,
        "subject": "Nishka One - Your Password Has Been Reset",
        "body": f"""
Dear {user.get('name')},

Your password for Nishka One has been reset by {admin.get('name')} ({admin.get('role').upper()}).

Your temporary password is: {temp_password}

Please log in using this temporary password. You will be required to create a new password upon login.

Password Requirements:
- At least 8 characters
- At least 1 uppercase letter (A-Z)
- At least 1 lowercase letter (a-z)
- At least 1 number (0-9)
- At least 1 special character (!@#$%^&*)

If you did not request this reset, please contact HR immediately.

Best regards,
Nishka One System
        """.strip(),
        "status": "pending",  # pending, sent, failed
        "created_at": datetime.utcnow(),
        "created_by": request.reset_by,
        "mock_email": True  # Flag indicating this is a mock email
    }
    await db.email_queue.insert_one(email_record)
    
    return {
        "success": True,
        "message": f"Password reset for {request.employee_id}",
        "temporary_password": temp_password,
        "note": "User must change password on next login",
        "email_queued": True,
        "email_to": user.get("email")
    }

@api_router.post("/password/change")
async def change_password(request: PasswordChangeRequest):
    """User changes their own password"""
    user = await db.users.find_one({"employee_id": request.employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # If not a forced reset, verify current password
    must_change = user.get("must_change_password", False)
    if not must_change:
        if not request.current_password:
            raise HTTPException(status_code=400, detail="Current password is required")
        if not verify_password(request.current_password, user["password"]):
            raise HTTPException(status_code=401, detail="Current password is incorrect")
    
    # Validate new password strength
    validation = validate_password_strength(request.new_password)
    if not validation["is_valid"]:
        raise HTTPException(
            status_code=400, 
            detail={"message": "Password does not meet requirements", "errors": validation["errors"]}
        )
    
    # Update password and clear the force change flag
    await db.users.update_one(
        {"employee_id": request.employee_id},
        {
            "$set": {
                "password": hash_password(request.new_password),
                "must_change_password": False,
                "password_changed_at": datetime.utcnow()
            }
        }
    )
    
    return {
        "success": True,
        "message": "Password changed successfully"
    }

@api_router.get("/users/branch/{branch_id}")
async def get_branch_users(branch_id: str):
    users = await db.users.find({"branch_id": branch_id}).to_list(1000)
    for user in users:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return [User(**user) for user in users]

@api_router.get("/users/manager/{manager_id}/team")
async def get_manager_team(manager_id: str):
    team = await db.users.find({"manager_id": manager_id}).to_list(1000)
    for user in team:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return [User(**user) for user in team]

@api_router.get("/users/director/{director_id}/team")
async def get_director_team(director_id: str):
    # Get director's branch
    director = await db.users.find_one({"employee_id": director_id, "role": "director"})
    if not director:
        raise HTTPException(status_code=404, detail="Director not found")
    
    # Get all users in the same branch
    team = await db.users.find({"branch_id": director["branch_id"], "role": {"$ne": "hr"}}).to_list(1000)
    for user in team:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return [User(**user) for user in team]

# Form Routes
@api_router.post("/forms", response_model=Form)
async def create_form(form_data: FormCreate, created_by: str):
    # Enforce RBAC permission
    await verify_permission(created_by, "forms", "add")
    
    form_dict = form_data.dict()
    form_dict["form_id"] = str(uuid.uuid4())
    form_dict["created_by"] = created_by
    form_dict["status"] = "draft"
    form_dict["created_at"] = datetime.utcnow()
    
    result = await db.forms.insert_one(form_dict)
    form_dict["id"] = str(result.inserted_id)
    form_dict.pop("_id", None)
    
    return Form(**form_dict)

@api_router.get("/forms", response_model=List[Form])
async def get_forms(status: Optional[str] = None, form_type: Optional[str] = None, year: Optional[int] = None):
    query = {}
    if status:
        query["status"] = status
    if form_type:
        query["form_type"] = form_type
    if year:
        query["year"] = year
    
    forms = await db.forms.find(query).sort("created_at", -1).to_list(1000)
    result = []
    for form in forms:
        form["id"] = str(form["_id"])
        form.pop("_id")
        form_id = form.get("form_id", "")
        
        # Check for questions in the form document first
        questions_in_form = form.get("questions", [])
        
        # If no questions in form doc, check the separate questions collection
        if not questions_in_form and form_id:
            questions_from_collection = await db.questions.find({"form_id": form_id}).to_list(100)
            if questions_from_collection:
                # Clean up and add questions from collection
                for q in questions_from_collection:
                    if "_id" in q:
                        q.pop("_id")
                questions_in_form = questions_from_collection
        
        form["questions"] = questions_in_form
        form.setdefault("description", "")
        form.setdefault("form_type", "assessment")
        form.setdefault("created_by", "system")
        form.setdefault("status", "draft")
        result.append(Form(**form))
    return result

# Get forms pending COO approval (MUST be before /forms/{form_id})
@api_router.get("/forms/pending-approval")
async def get_forms_pending_approval(coo_id: str):
    """Get all forms pending COO approval"""
    # Verify user is COO
    user = await db.users.find_one({"employee_id": coo_id})
    if not user or user.get("role") != "coo":
        raise HTTPException(status_code=403, detail="Only COO can view pending approvals")
    
    forms = await db.forms.find({"status": "pending_approval"}).to_list(1000)
    for form in forms:
        form["id"] = str(form["_id"])
        form.pop("_id")
    return forms

@api_router.get("/forms/{form_id}", response_model=Form)
async def get_form(form_id: str):
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    form["id"] = str(form["_id"])
    form.pop("_id")
    return Form(**form)

@api_router.put("/forms/{form_id}")
async def update_form(form_id: str, update_data: FormUpdate, updated_by: Optional[str] = None):
    # Enforce RBAC permission if updated_by is provided
    if updated_by:
        await verify_permission(updated_by, "forms", "update")
    
    # Check if form exists and get its status
    existing_form = await db.forms.find_one({"form_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Block editing of published forms that have responses
    if existing_form.get("status") == "published":
        response_count = await db.responses.count_documents({"form_id": form_id})
        if response_count > 0:
            raise HTTPException(
                status_code=400, 
                detail=f"Cannot edit published form with {response_count} response(s). This would corrupt existing data."
            )
    
    update_dict = {k: v for k, v in update_data.dict().items() if v is not None}
    
    # Validate custom_choice options must total 100%
    if 'questions' in update_dict:
        for q in update_dict['questions']:
            if q.get('question_type') == 'custom_choice' and q.get('custom_options'):
                total = sum(float(opt.get('marks', 0)) for opt in q['custom_options'])
                if abs(total - 100) > 0.1:
                    raise HTTPException(
                        status_code=400, 
                        detail=f"Question '{q.get('question_text', 'Unknown')}': Custom options must total 100% (currently {total:.1f}%)"
                    )
    
    result = await db.forms.update_one(
        {"form_id": form_id},
        {"$set": update_dict}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Form not found")
    
    updated = await db.forms.find_one({"form_id": form_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    return Form(**updated)

@api_router.delete("/forms/{form_id}")
async def delete_form(form_id: str, deleted_by: Optional[str] = None):
    # Enforce RBAC permission if deleted_by is provided
    if deleted_by:
        await verify_permission(deleted_by, "forms", "delete")
    
    # Delete the form
    result = await db.forms.delete_one({"form_id": form_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Delete all related data
    # Get response_ids first for review cleanup
    responses = await db.responses.find({"form_id": form_id}, {"response_id": 1}).to_list(1000)
    response_ids = [r.get("response_id") for r in responses if r.get("response_id")]
    
    # Delete reviews for these responses
    if response_ids:
        await db.reviews.delete_many({"response_id": {"$in": response_ids}})
    
    # Delete responses
    await db.responses.delete_many({"form_id": form_id})
    
    # Delete assignments
    await db.form_assignments.delete_many({"form_id": form_id})
    
    # Delete questions
    await db.questions.delete_many({"form_id": form_id})
    
    return {"message": "Form and all related data deleted successfully"}

@api_router.get("/forms/{form_id}/questions")
async def get_form_questions(form_id: str):
    """Get all questions for a specific form"""
    # First try to get from questions collection
    questions = await db.questions.find({"form_id": form_id}).to_list(100)
    
    # If no questions in separate collection, get from form document
    if not questions:
        form = await db.forms.find_one({"form_id": form_id})
        if form and form.get("questions"):
            questions = form.get("questions", [])
            # Ensure each question has a question_id
            for i, q in enumerate(questions):
                if not q.get("question_id"):
                    q["question_id"] = f"{form_id}_q{i}"
            return questions
    
    result = []
    for q in questions:
        if "_id" in q:
            q["id"] = str(q["_id"])
            q.pop("_id")
        result.append(q)
    return result

@api_router.get("/responses/employee/{employee_id}")
async def get_employee_responses(employee_id: str):
    """Get all responses submitted by an employee"""
    responses = await db.responses.find({"employee_id": employee_id}).to_list(100)
    result = []
    for r in responses:
        r["id"] = str(r["_id"])
        r.pop("_id")
        result.append(r)
    return result

@api_router.get("/forms/assigned/{employee_id}")
async def get_assigned_forms(employee_id: str):
    """Get all forms assigned to a specific employee that they need to fill"""
    current_time = datetime.utcnow()
    
    # Get user info
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user_role = user.get("role", "employee")
    user_department = user.get("department", "")
    user_branch = user.get("branch_id", "")
    
    # Find all active assignments that include this employee
    assignments = await db.form_assignments.find({
        "status": "active"
    }).to_list(1000)
    
    assigned_forms = []
    
    for assignment in assignments:
        assigned_to = assignment.get("assigned_to", [])
        target_departments = assignment.get("target_departments", [])
        
        # Check if user is in the assigned list
        is_assigned = False
        
        if isinstance(assigned_to, list):
            if employee_id in assigned_to or "all" in assigned_to:
                is_assigned = True
        elif assigned_to == "all" or assigned_to == employee_id:
            is_assigned = True
        
        # Also check by department if target_departments is specified
        if target_departments and user_department:
            if user_department in target_departments:
                is_assigned = True
        
        if not is_assigned:
            continue
        
        # Get form details
        form = await db.forms.find_one({"form_id": assignment["form_id"]})
        if not form:
            continue
        
        # Check if user has already submitted a response
        existing_response = await db.responses.find_one({
            "form_id": assignment["form_id"],
            "assignment_id": assignment["assignment_id"],
            "employee_id": employee_id,
            "responder_role": "employee"
        })
        
        status = "pending"
        if existing_response:
            status = existing_response.get("status", "completed")
        
        assigned_forms.append({
            "form_id": form["form_id"],
            "assignment_id": assignment["assignment_id"],
            "title": form.get("title", "Assessment Form"),
            "form_title": form.get("title", "Assessment Form"),
            "description": form.get("description", ""),
            "period": f"{assignment.get('start_date', '').strftime('%b %Y') if assignment.get('start_date') else 'Current'}",
            "start_date": assignment.get("start_date"),
            "end_date": assignment.get("end_date"),
            "due_date": assignment.get("end_date"),
            "status": status,
            "response_id": str(existing_response["_id"]) if existing_response else None
        })
    
    return assigned_forms

@api_router.post("/forms/{form_id}/publish")
async def publish_form(form_id: str, assignment_data: FormAssignmentCreate, assigned_by: str):
    # Check if form exists
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Check if form is approved by COO (only approved forms can be published)
    if form.get("status") != "approved":
        if form.get("status") == "draft":
            raise HTTPException(status_code=400, detail="Form must be approved by COO before publishing. Please submit for approval first.")
        elif form.get("status") == "pending_approval":
            raise HTTPException(status_code=400, detail="Form is pending COO approval. Please wait for approval.")
        elif form.get("status") == "rejected":
            raise HTTPException(status_code=400, detail="Form was rejected by COO. Please edit and resubmit.")
        elif form.get("status") == "recalled":
            raise HTTPException(status_code=400, detail="Form was recalled. Please resubmit for approval.")
        elif form.get("status") == "published":
            raise HTTPException(status_code=400, detail="Form is already published")
        else:
            raise HTTPException(status_code=400, detail=f"Form cannot be published. Current status: {form.get('status')}")
    
    # Update form status to published
    await db.forms.update_one(
        {"form_id": form_id},
        {"$set": {"status": "published", "published_at": datetime.utcnow()}}
    )
    
    # Get employee list
    if assignment_data.assigned_to == "all":
        users = await db.users.find({"role": "employee"}).to_list(1000)
        employee_ids = [u["employee_id"] for u in users]
    else:
        employee_ids = assignment_data.assigned_to if isinstance(assignment_data.assigned_to, list) else [assignment_data.assigned_to]
    
    # Create assignment
    assignment_dict = {
        "assignment_id": str(uuid.uuid4()),
        "form_id": form_id,
        "assigned_to": employee_ids,
        "start_date": assignment_data.start_date,
        "end_date": assignment_data.end_date,
        "status": "active",
        "assigned_by": assigned_by,
        "created_at": datetime.utcnow()
    }
    
    result = await db.form_assignments.insert_one(assignment_dict)
    assignment_dict["id"] = str(result.inserted_id)
    assignment_dict.pop("_id", None)
    
    # Send notifications to all assigned employees
    form_title = form.get("title", "Assessment Form")
    await create_bulk_notifications(
        employee_ids=employee_ids,
        title="New Assessment Published",
        message=f"A new assessment form '{form_title}' has been published. Please complete it before the deadline.",
        notification_type="form_published",
        reference_type="form",
        reference_id=form_id
    )
    
    return FormAssignment(**assignment_dict)

@api_router.get("/forms/{form_id}/assignments")
async def get_form_assignments(form_id: str):
    assignments = await db.form_assignments.find({"form_id": form_id}).to_list(1000)
    for assignment in assignments:
        assignment["id"] = str(assignment["_id"])
        assignment.pop("_id")
    return [FormAssignment(**assignment) for assignment in assignments]

# Form Submission for Approval (HR submits form for COO approval)
@api_router.post("/forms/{form_id}/submit-for-approval")
async def submit_form_for_approval(form_id: str, submitted_by: str):
    """HR submits a draft form for COO approval"""
    # Verify user is HR
    user = await db.users.find_one({"employee_id": submitted_by})
    if not user or user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can submit forms for approval")
    
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    if form.get("status") not in ["draft", "rejected"]:
        raise HTTPException(status_code=400, detail="Only draft or rejected forms can be submitted for approval")
    
    await db.forms.update_one(
        {"form_id": form_id},
        {"$set": {
            "status": "pending_approval",
            "approval_status": "pending",
            "rejection_reason": None
        }}
    )
    
    # Notify COO about new form pending approval
    form_title = form.get("title", "Assessment Form")
    await create_notification(
        recipient_role="coo",
        title="Form Pending Approval",
        message=f"A new form '{form_title}' is pending your approval.",
        notification_type="form_pending_approval",
        reference_type="form",
        reference_id=form_id
    )
    
    return {"message": "Form submitted for approval", "status": "pending_approval"}

# COO Approves or Rejects Form
@api_router.post("/forms/{form_id}/approval")
async def approve_or_reject_form(form_id: str, coo_id: str, request: FormApprovalRequest):
    """COO approves or rejects a form"""
    # Verify user is COO
    user = await db.users.find_one({"employee_id": coo_id})
    if not user or user.get("role") != "coo":
        raise HTTPException(status_code=403, detail="Only COO can approve/reject forms")
    
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    if form.get("status") != "pending_approval":
        raise HTTPException(status_code=400, detail="Form is not pending approval")
    
    form_title = form.get("title", "Assessment Form")
    created_by = form.get("created_by", "")
    
    if request.action == "approve":
        await db.forms.update_one(
            {"form_id": form_id},
            {"$set": {
                "status": "approved",
                "approval_status": "approved",
                "approved_by": coo_id,
                "approval_date": datetime.utcnow(),
                "rejection_reason": None
            }}
        )
        # Notify HR that form was approved
        if created_by:
            await create_notification(
                recipient_employee_id=created_by,
                title="Form Approved",
                message=f"Your form '{form_title}' has been approved by COO. You can now publish it to employees.",
                notification_type="form_approved",
                reference_type="form",
                reference_id=form_id
            )
        return {"message": "Form approved successfully", "status": "approved"}
    
    elif request.action == "reject":
        if not request.reason:
            raise HTTPException(status_code=400, detail="Rejection reason is required")
        
        await db.forms.update_one(
            {"form_id": form_id},
            {"$set": {
                "status": "rejected",
                "approval_status": "rejected",
                "approved_by": coo_id,
                "approval_date": datetime.utcnow(),
                "rejection_reason": request.reason
            }}
        )
        # Notify HR that form was rejected
        if created_by:
            await create_notification(
                recipient_employee_id=created_by,
                title="Form Rejected",
                message=f"Your form '{form_title}' was rejected. Reason: {request.reason}",
                notification_type="form_rejected",
                reference_type="form",
                reference_id=form_id
            )
        return {"message": "Form rejected", "status": "rejected", "reason": request.reason}
    
    else:
        raise HTTPException(status_code=400, detail="Invalid action. Use 'approve' or 'reject'")

# COO Recalls a Published Form (deletes all submissions)
@api_router.post("/forms/{form_id}/recall")
async def recall_form(form_id: str, coo_id: str, request: FormRecallRequest):
    """COO recalls a published form - deletes all submissions and assignments"""
    # Verify user is COO
    user = await db.users.find_one({"employee_id": coo_id})
    if not user or user.get("role") != "coo":
        raise HTTPException(status_code=403, detail="Only COO can recall forms")
    
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    if form.get("status") != "published":
        raise HTTPException(status_code=400, detail="Only published forms can be recalled")
    
    # Delete all form responses/submissions
    deleted_responses = await db.responses.delete_many({"form_id": form_id})
    
    # Delete all form assignments
    deleted_assignments = await db.form_assignments.delete_many({"form_id": form_id})
    
    # Update form status to recalled
    await db.forms.update_one(
        {"form_id": form_id},
        {"$set": {
            "status": "recalled",
            "recalled_at": datetime.utcnow(),
            "recalled_by": coo_id,
            "published_at": None
        }}
    )
    
    return {
        "message": "Form recalled successfully",
        "status": "recalled",
        "deleted_responses": deleted_responses.deleted_count,
        "deleted_assignments": deleted_assignments.deleted_count,
        "reason": request.reason
    }

# Resubmit recalled form for approval
@api_router.post("/forms/{form_id}/resubmit")
async def resubmit_form(form_id: str, submitted_by: str):
    """HR resubmits a recalled or rejected form for approval"""
    # Verify user is HR
    user = await db.users.find_one({"employee_id": submitted_by})
    if not user or user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Only HR can resubmit forms")
    
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    if form.get("status") not in ["recalled", "rejected"]:
        raise HTTPException(status_code=400, detail="Only recalled or rejected forms can be resubmitted")
    
    await db.forms.update_one(
        {"form_id": form_id},
        {"$set": {
            "status": "pending_approval",
            "approval_status": "pending",
            "recalled_at": None,
            "recalled_by": None,
            "rejection_reason": None
        }}
    )
    
    return {"message": "Form resubmitted for approval", "status": "pending_approval"}

# Response Routes
@api_router.get("/responses/my-forms")
async def get_my_forms(employee_id: str, role: str):
    """Get forms assigned to user based on their role"""
    current_time = datetime.utcnow()
    
    # For ALL roles, get forms directly assigned to this employee
    assignments = await db.form_assignments.find({
        "assigned_to": employee_id,
        "status": "active",
        "$or": [
            {"start_date": {"$lte": current_time}, "end_date": {"$gte": current_time}},
            {"start_date": None},
            {"end_date": None}
        ]
    }).to_list(1000)
    
    # Get form details and response status - BATCH FETCH to avoid N+1
    result = []
    if assignments:
        # Extract all unique form IDs
        form_ids = list(set(a["form_id"] for a in assignments))
        
        # Batch fetch all forms
        forms = await db.forms.find({"form_id": {"$in": form_ids}}).to_list(1000)
        forms_dict = {f["form_id"]: f for f in forms}
        
        for assignment in assignments:
            assignment["id"] = str(assignment["_id"])
            assignment.pop("_id")
            
            form = forms_dict.get(assignment["form_id"])
            if form:
                form["id"] = str(form["_id"])
                form.pop("_id")
                
                # Check if user has already responded for their role
                response = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "employee_id": employee_id
                })
                
                result.append({
                    "form": form,
                    "assignment": assignment,
                    "has_responded": response is not None,
                    "response_status": response.get("status") if response else None,
                    "response_id": response.get("response_id") if response else None,
                    "submitted_at": str(response.get("submitted_at")) if response and response.get("submitted_at") else None
                })
    
    return result

@api_router.post("/responses/submit")
async def submit_response(response_data: ResponseCreate, responder_id: str, responder_role: str):
    # Validate responder role to avoid invalid workflow states
    allowed_roles = {"employee", "manager", "director", "hod", "coo", "chairman", "hr"}
    if responder_role not in allowed_roles:
        raise HTTPException(status_code=400, detail="Invalid responder_role")
    # Check if already submitted
    existing = await db.responses.find_one({
        "form_id": response_data.form_id,
        "assignment_id": response_data.assignment_id,
        "employee_id": response_data.employee_id,
        "responder_role": responder_role
    })
    
    if existing and existing.get("status") == "submitted":
        raise HTTPException(status_code=400, detail=f"{responder_role.title()} has already submitted response for this form")
    
    response_dict = response_data.dict()
    response_dict["response_id"] = str(uuid.uuid4())
    response_dict["responder_id"] = responder_id
    response_dict["responder_role"] = responder_role
    response_dict["status"] = "submitted"
    response_dict["submitted_at"] = datetime.utcnow()
    response_dict["created_at"] = datetime.utcnow()
    
    if existing:
        # Update existing draft
        await db.responses.update_one(
            {"_id": existing["_id"]},
            {"$set": response_dict}
        )
        response_dict["id"] = str(existing["_id"])
    else:
        result = await db.responses.insert_one(response_dict)
        response_dict["id"] = str(result.inserted_id)
        response_dict.pop("_id", None)
    
    return Response(**response_dict)

@api_router.post("/responses")
async def create_response(response_data: dict):
    """Create a new assessment response from employee"""
    # Determine initial status based on employee's role
    employee = await db.users.find_one({"employee_id": response_data.get("employee_id")})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    response_dict = {
        "response_id": str(uuid.uuid4()),
        "form_id": response_data.get("form_id"),
        "assignment_id": response_data.get("assignment_id"),
        "employee_id": response_data.get("employee_id"),
        "employee_name": employee.get("name", ""),
        "responder_role": "employee",
        "answers": response_data.get("answers", []),
        "comments": response_data.get("comments", ""),
        "total_score": response_data.get("total_score", 0),
        "status": response_data.get("status", "pending_manager_review"),
        # Copy reviewer chain from employee for proper workflow
        "reviewer_1": employee.get("reviewer_1") or employee.get("manager_id"),
        "reviewer_2": employee.get("reviewer_2") or employee.get("director_id"),
        "reviewer_3": employee.get("reviewer_3"),
        "submitted_at": datetime.utcnow(),
        "created_at": datetime.utcnow()
    }
    
    # Check if already exists
    existing = await db.responses.find_one({
        "form_id": response_dict["form_id"],
        "assignment_id": response_dict["assignment_id"],
        "employee_id": response_dict["employee_id"],
        "responder_role": "employee"
    })
    
    if existing:
        # Update existing
        await db.responses.update_one(
            {"_id": existing["_id"]},
            {"$set": response_dict}
        )
        response_dict["id"] = str(existing["_id"])
    else:
        result = await db.responses.insert_one(response_dict)
        response_dict["id"] = str(result.inserted_id)
    
    response_dict.pop("_id", None)
    return response_dict

@api_router.get("/responses/{response_id}")
async def get_response(response_id: str):
    """Get a specific response by ID"""
    # Try to find by response_id field first
    response = await db.responses.find_one({"response_id": response_id})
    
    # If not found, try by _id
    if not response:
        try:
            from bson import ObjectId
            response = await db.responses.find_one({"_id": ObjectId(response_id)})
        except:
            pass
    
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")
    
    response["id"] = str(response["_id"])
    response.pop("_id")
    return response

@api_router.post("/responses/fix-reviewers/{employee_id}")
async def fix_response_reviewers(employee_id: str):
    """Fix reviewer fields for existing responses (utility endpoint)"""
    employee = await db.users.find_one({"employee_id": employee_id})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    reviewer_1 = employee.get("reviewer_1") or employee.get("manager_id")
    reviewer_2 = employee.get("reviewer_2") or employee.get("director_id")
    reviewer_3 = employee.get("reviewer_3")
    
    result = await db.responses.update_many(
        {"employee_id": employee_id},
        {"$set": {
            "reviewer_1": reviewer_1,
            "reviewer_2": reviewer_2,
            "reviewer_3": reviewer_3
        }}
    )
    
    return {"message": f"Updated {result.modified_count} responses", "reviewer_1": reviewer_1, "reviewer_2": reviewer_2, "reviewer_3": reviewer_3}

@api_router.post("/responses/{response_id}/review")
async def submit_review(response_id: str, review_data: dict):
    """Submit a review for an assessment response - updates status for next reviewer"""
    # Find the original response
    response = await db.responses.find_one({"response_id": response_id})
    if not response:
        try:
            from bson import ObjectId
            response = await db.responses.find_one({"_id": ObjectId(response_id)})
        except:
            pass
    
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")
    
    # Store reviewer's review data
    review_record = {
        "review_id": str(uuid.uuid4()),
        "response_id": response_id,
        "reviewer_id": review_data.get("reviewer_id"),
        "reviewer_role": review_data.get("reviewer_role"),
        "reviewer_answers": review_data.get("reviewer_answers", []),
        "reviewer_comments": review_data.get("reviewer_comments", ""),
        "reviewer_total_score": review_data.get("reviewer_total_score", 0),
        "reviewed_at": datetime.utcnow()
    }
    
    # Save review to reviews collection
    await db.reviews.insert_one(review_record)
    
    # Calculate next status based on workflow (backend determines, not frontend)
    assessed_user = await db.users.find_one({"employee_id": response.get("employee_id")})
    reviewer_role = review_data.get("reviewer_role", "").lower()
    
    # Determine next status based on assessed user's role and current reviewer's role
    assessed_role = assessed_user.get("role", "employee") if assessed_user else "employee"
    
    # Check custom reviewers first
    reviewer_1 = assessed_user.get("reviewer_1") if assessed_user else None
    reviewer_2 = assessed_user.get("reviewer_2") if assessed_user else None
    reviewer_3 = assessed_user.get("reviewer_3") if assessed_user else None
    
    current_reviewer_id = review_data.get("reviewer_id")
    
    if reviewer_1 or reviewer_2 or reviewer_3:
        # Custom reviewer workflow
        if current_reviewer_id == reviewer_1 and reviewer_2:
            next_status = "pending_director_review"  # Go to reviewer_2
        elif current_reviewer_id == reviewer_2 and reviewer_3:
            next_status = "pending_coo_review"  # Go to reviewer_3
        else:
            next_status = "approved"  # Final reviewer done
    else:
        # Default role-based workflow
        if assessed_role == "employee":
            # Employee: manager -> director -> DONE
            if reviewer_role == "manager":
                next_status = "pending_director_review"
            else:
                next_status = "approved"
        elif assessed_role == "manager":
            # Manager: director -> coo -> DONE
            if reviewer_role == "director":
                next_status = "pending_coo_review"
            else:
                next_status = "approved"
        elif assessed_role in ["director", "hod", "hr"]:
            # Director/HOD/HR: coo -> chairman -> DONE
            if reviewer_role == "coo":
                next_status = "pending_chairman_review"
            else:
                next_status = "approved"
        elif assessed_role == "coo":
            # COO: chairman -> DONE
            next_status = "approved"
        else:
            next_status = "approved"
    
    update_data = {
        "status": next_status,
        "last_reviewed_by": review_data.get("reviewer_id"),
        "last_reviewed_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    
    # If final approval, calculate weighted final score
    if next_status == "approved":
        update_data["approved_at"] = datetime.utcnow()
        update_data["approved_by"] = review_data.get("reviewer_id")
        
        # Get all reviews for this response
        all_reviews = await db.reviews.find({"response_id": response_id}).to_list(10)
        
        # Get employee role
        employee = await db.users.find_one({"employee_id": response.get("employee_id")})
        employee_role = employee.get("role", "employee") if employee else "employee"
        
        # Extract scores
        self_score = response.get("total_score", 0)
        reviewer_1_score = None
        reviewer_2_score = None
        
        for rev in all_reviews:
            if rev.get("reviewer_role") == "manager":
                reviewer_1_score = rev.get("reviewer_total_score")
            elif rev.get("reviewer_role") == "director":
                if employee_role == "employee":
                    reviewer_2_score = rev.get("reviewer_total_score")
                else:
                    reviewer_1_score = rev.get("reviewer_total_score")
            elif rev.get("reviewer_role") == "coo":
                if employee_role in ["manager", "director"]:
                    reviewer_2_score = rev.get("reviewer_total_score")
                else:
                    reviewer_1_score = rev.get("reviewer_total_score")
            elif rev.get("reviewer_role") == "chairman":
                reviewer_2_score = rev.get("reviewer_total_score")
        
        # Calculate weighted final score
        final_score = await calculate_weighted_final_score(
            self_score=self_score,
            reviewer_1_score=reviewer_1_score,
            reviewer_2_score=reviewer_2_score,
            employee_role=employee_role
        )
        
        update_data["final_score"] = final_score
        update_data["score_breakdown"] = {
            "self_score": self_score,
            "reviewer_1_score": reviewer_1_score,
            "reviewer_2_score": reviewer_2_score,
            "calculation_method": "weighted_average"
        }
    
    await db.responses.update_one(
        {"_id": response["_id"]},
        {"$set": update_data}
    )
    
    return {"message": "Review submitted successfully", "next_status": next_status}


@api_router.get("/responses/{response_id}/reviews")
async def get_response_reviews(response_id: str):
    """Get all reviews for a response"""
    reviews = await db.reviews.find({"response_id": response_id}).to_list(20)
    result = []
    for r in reviews:
        r["id"] = str(r["_id"])
        r.pop("_id")
        result.append(r)
    return result


# ============ Score Calculation Settings API ============

@api_router.get("/settings/score-weights")
async def get_score_weights_settings():
    """Get current score calculation weights"""
    weights = await get_score_weights()
    return {
        "weights": weights,
        "description": {
            "employee": "Employee workflow: Self -> Manager -> Director",
            "manager": "Manager workflow: Self -> Director -> COO",
            "director": "Director workflow: Self -> COO -> Chairman",
            "hod": "HOD workflow: Self -> COO -> Chairman"
        },
        "explanation": {
            "self": "Weight for employee's self-assessment score",
            "reviewer_1": "Weight for first reviewer's score (Manager for employees)",
            "reviewer_2": "Weight for final reviewer's score (Director for employees)"
        }
    }


@api_router.put("/settings/score-weights")
async def update_score_weights_settings(weights_update: ScoreWeightsUpdate):
    """
    Update score calculation weights.
    
    Example payload:
    {
        "employee": {"self": 0.20, "reviewer_1": 0.30, "reviewer_2": 0.50},
        "manager": {"self": 0.20, "reviewer_1": 0.40, "reviewer_2": 0.40}
    }
    
    Weights must sum to 1.0 for each role.
    """
    update_dict = weights_update.dict(exclude_none=True)
    
    # Validate weights sum to 1.0
    for role, role_weights in update_dict.items():
        total = sum(role_weights.values())
        if abs(total - 1.0) > 0.01:  # Allow small floating point error
            raise HTTPException(status_code=400, detail=f"Weights for {role} must sum to 1.0, got {total}")
    
    # Get existing settings or create new
    existing = await db.settings.find_one({"setting_type": "score_weights"})
    
    if existing:
        # Merge with existing weights
        current_weights = existing.get("weights", DEFAULT_SCORE_WEIGHTS)
        for role, role_weights in update_dict.items():
            current_weights[role] = role_weights
        
        await db.settings.update_one(
            {"setting_type": "score_weights"},
            {"$set": {"weights": current_weights, "updated_at": datetime.utcnow()}}
        )
    else:
        # Create new settings with defaults merged
        new_weights = DEFAULT_SCORE_WEIGHTS.copy()
        for role, role_weights in update_dict.items():
            new_weights[role] = role_weights
        
        await db.settings.insert_one({
            "setting_type": "score_weights",
            "weights": new_weights,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        })
    
    return {"message": "Score weights updated successfully", "weights": await get_score_weights()}


@api_router.post("/settings/score-weights/reset")
async def reset_score_weights():
    """Reset score weights to default values"""
    await db.settings.delete_one({"setting_type": "score_weights"})
    return {"message": "Score weights reset to defaults", "weights": DEFAULT_SCORE_WEIGHTS}


# ============ SLA Settings APIs ============

# Default SLA configuration
DEFAULT_SLA_SETTINGS = {
    "priorities": {
        "critical": {"response_hours": 0.5, "resolution_hours": 2, "escalation_days": 1},
        "high": {"response_hours": 1, "resolution_hours": 6, "escalation_days": 2},
        "medium": {"response_hours": 4, "resolution_hours": 24, "escalation_days": 5},
        "low": {"response_hours": 8, "resolution_hours": 48, "escalation_days": 10}
    },
    "escalation_enabled": True,
    "require_store_confirmation": True,  # Store must confirm before IT can close
    "auto_escalate_to_director_days": 3,  # Days before escalating to department director
    "auto_escalate_to_coo_days": 7,  # Days before escalating to COO
    "notify_on_sla_breach": True,
    "notify_on_escalation": True
}

@api_router.get("/settings/sla")
async def get_sla_settings():
    """Get current SLA settings"""
    settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    if settings:
        return settings.get("config", DEFAULT_SLA_SETTINGS)
    return DEFAULT_SLA_SETTINGS

@api_router.put("/settings/sla")
async def update_sla_settings(config: dict):
    """Update SLA settings"""
    await db.settings.update_one(
        {"setting_type": "sla_settings"},
        {"$set": {"setting_type": "sla_settings", "config": config, "updated_at": datetime.utcnow()}},
        upsert=True
    )
    return {"message": "SLA settings updated successfully", "config": config}

@api_router.post("/settings/sla/reset")
async def reset_sla_settings():
    """Reset SLA settings to defaults"""
    await db.settings.delete_one({"setting_type": "sla_settings"})
    return {"message": "SLA settings reset to defaults", "config": DEFAULT_SLA_SETTINGS}

@api_router.get("/tickets/overdue")
async def get_overdue_tickets():
    """Get all tickets that have breached SLA"""
    now = datetime.utcnow()
    
    # Get SLA settings
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS
    
    overdue_tickets = []
    
    # Find all open tickets
    tickets = await db.tickets.find({
        "status": {"$nin": ["closed", "resolved", "rejected"]}
    }).to_list(1000)
    
    for ticket in tickets:
        created_at = ticket.get("created_at")
        if not created_at:
            continue
            
        priority = ticket.get("priority", "medium")
        priority_config = sla_config["priorities"].get(priority, {"resolution_hours": 24})
        sla_hours = priority_config.get("resolution_hours", 24)
        
        # Calculate SLA deadline
        sla_deadline = created_at + timedelta(hours=sla_hours)
        
        if now > sla_deadline:
            hours_overdue = (now - sla_deadline).total_seconds() / 3600
            ticket["_id"] = str(ticket["_id"])
            ticket["hours_overdue"] = round(hours_overdue, 1)
            ticket["sla_deadline"] = sla_deadline.isoformat()
            overdue_tickets.append(ticket)
    
    return {"overdue_count": len(overdue_tickets), "tickets": overdue_tickets}

@api_router.get("/tickets/escalations")
async def get_tickets_for_escalation():
    """Get tickets that need escalation based on SLA settings"""
    now = datetime.utcnow()
    
    # Get SLA settings
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS
    
    if not sla_config.get("escalation_enabled", True):
        return {"escalation_enabled": False, "tickets": []}
    
    escalate_to_director = []
    escalate_to_coo = []
    
    # Find all unresolved tickets
    tickets = await db.tickets.find({
        "status": {"$nin": ["closed", "resolved", "rejected"]}
    }).to_list(1000)
    
    director_days = sla_config.get("auto_escalate_to_director_days", 3)
    coo_days = sla_config.get("auto_escalate_to_coo_days", 7)
    
    for ticket in tickets:
        created_at = ticket.get("created_at")
        if not created_at:
            continue
            
        days_open = (now - created_at).days
        ticket["_id"] = str(ticket["_id"])
        ticket["days_open"] = days_open
        
        if days_open >= coo_days:
            escalate_to_coo.append(ticket)
        elif days_open >= director_days:
            escalate_to_director.append(ticket)
    
    return {
        "escalation_enabled": True,
        "escalate_to_director": escalate_to_director,
        "escalate_to_coo": escalate_to_coo,
        "thresholds": {
            "director_days": director_days,
            "coo_days": coo_days
        }
    }


# ============ Notifications System ============

class NotificationCreate(BaseModel):
    recipient_id: str  # employee_id of the recipient
    title: str
    message: str
    type: str  # sla_breach, escalation, ticket_update, approval_required, etc.
    reference_type: Optional[str] = None  # ticket, form, response, etc.
    reference_id: Optional[str] = None
    priority: str = "normal"  # low, normal, high, urgent

@api_router.get("/notifications/{employee_id}")
async def get_notifications(employee_id: str, unread_only: bool = False, limit: int = 50):
    """Get notifications for an employee"""
    query = {"recipient_id": employee_id}
    if unread_only:
        query["is_read"] = False
    
    notifications = await db.notifications.find(query, {"_id": 0}).sort("created_at", -1).to_list(limit)
    unread_count = await db.notifications.count_documents({"recipient_id": employee_id, "is_read": False})
    
    return {"notifications": notifications, "unread_count": unread_count}

@api_router.post("/notifications")
async def create_notification(notification: NotificationCreate):
    """Create a new notification"""
    doc = {
        "notification_id": str(uuid.uuid4()),
        "recipient_id": notification.recipient_id,
        "title": notification.title,
        "message": notification.message,
        "type": notification.type,
        "reference_type": notification.reference_type,
        "reference_id": notification.reference_id,
        "priority": notification.priority,
        "is_read": False,
        "created_at": datetime.utcnow()
    }
    await db.notifications.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api_router.put("/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str):
    """Mark a notification as read"""
    await db.notifications.update_one(
        {"notification_id": notification_id},
        {"$set": {"is_read": True, "read_at": datetime.utcnow()}}
    )
    return {"message": "Notification marked as read"}

@api_router.put("/notifications/{employee_id}/read-all")
async def mark_all_notifications_read(employee_id: str):
    """Mark all notifications as read for an employee"""
    result = await db.notifications.update_many(
        {"recipient_id": employee_id, "is_read": False},
        {"$set": {"is_read": True, "read_at": datetime.utcnow()}}
    )
    return {"message": f"Marked {result.modified_count} notifications as read"}

@api_router.delete("/notifications/{notification_id}")
async def delete_notification(notification_id: str):
    """Delete a notification"""
    await db.notifications.delete_one({"notification_id": notification_id})
    return {"message": "Notification deleted"}

@api_router.post("/notifications/run-sla-check")
async def run_sla_check_job():
    """
    Background job to check for SLA breaches and escalations.
    This should be called periodically (e.g., every hour via cron or scheduler).
    """
    now = datetime.utcnow()
    notifications_created = 0
    
    # Get SLA settings
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS
    
    if not sla_config.get("escalation_enabled", True):
        return {"message": "Escalation is disabled", "notifications_created": 0}
    
    director_days = sla_config.get("auto_escalate_to_director_days", 3)
    coo_days = sla_config.get("auto_escalate_to_coo_days", 7)
    notify_on_breach = sla_config.get("notify_on_sla_breach", True)
    notify_on_escalation = sla_config.get("notify_on_escalation", True)
    
    # Find all open tickets
    tickets = await db.tickets.find({
        "status": {"$nin": ["closed", "resolved", "rejected"]}
    }).to_list(1000)
    
    for ticket in tickets:
        created_at = ticket.get("created_at")
        ticket_id = ticket.get("ticket_id")
        if not created_at or not ticket_id:
            continue
        
        # Check if we already sent notification for this ticket today
        existing_notification = await db.notifications.find_one({
            "reference_id": ticket_id,
            "created_at": {"$gte": now - timedelta(hours=24)}
        })
        if existing_notification:
            continue
        
        priority = ticket.get("priority", "medium")
        priority_config = sla_config["priorities"].get(priority, {"resolution_hours": 24})
        sla_hours = priority_config.get("resolution_hours", 24)
        
        # Calculate SLA deadline
        sla_deadline = created_at + timedelta(hours=sla_hours)
        days_open = (now - created_at).days
        
        # Check for SLA breach
        if now > sla_deadline and notify_on_breach:
            hours_overdue = (now - sla_deadline).total_seconds() / 3600
            
            # Notify the assigned person
            assigned_to = ticket.get("assigned_to")
            if assigned_to:
                await db.notifications.insert_one({
                    "notification_id": str(uuid.uuid4()),
                    "recipient_id": assigned_to,
                    "title": "SLA Breach Alert",
                    "message": f"Ticket #{ticket_id} has breached SLA by {round(hours_overdue, 1)} hours. Priority: {priority.upper()}",
                    "type": "sla_breach",
                    "reference_type": "ticket",
                    "reference_id": ticket_id,
                    "priority": "urgent" if priority == "critical" else "high",
                    "is_read": False,
                    "created_at": now
                })
                notifications_created += 1
        
        # Check for escalation to Director
        if days_open >= director_days and days_open < coo_days and notify_on_escalation:
            # Get the department based on ticket category
            category = ticket.get("category", "")
            routing = TICKET_DEPARTMENT_ROUTING.get(category, "General Support")
            store_name = ticket.get("store_name", "Unknown Store")
            
            # Map category to department head role
            # Each department has a specific head/manager
            department_head_mapping = {
                "it_hardware": ["it_manager", "it_director"],  # IT tickets → IT Manager/Director
                "operations": ["operations_manager", "hod"],    # Operations → Ops Manager/HOD
                "maintenance": ["maintenance_manager", "hod"],  # Maintenance → Maintenance Manager
                "inventory": ["inventory_manager", "hod"],      # Inventory → Inventory Manager
                "hr_admin": ["hr", "hr_manager"],               # HR tickets → HR Manager
                "finance": ["finance_manager", "cfo"],          # Finance → Finance Manager/CFO
                "marketing": ["marketing_manager", "hod"],      # Marketing → Marketing Manager
                "investment": ["investment_manager", "hod"],    # Investment → Investment Manager
                "general": ["hod", "manager"],                  # General → HOD/Manager
            }
            
            target_roles = department_head_mapping.get(category, ["hod", "manager"])
            
            # Find the department head for this category
            dept_heads = await db.users.find({
                "role": {"$in": target_roles}
            }).to_list(10)
            
            # If no specific department head found, fall back to directors
            if not dept_heads:
                dept_heads = await db.users.find({"role": "director"}).to_list(10)
            
            for dept_head in dept_heads:
                await db.notifications.insert_one({
                    "notification_id": str(uuid.uuid4()),
                    "recipient_id": dept_head.get("employee_id"),
                    "title": f"Ticket Escalation - {routing}",
                    "message": f"Ticket #{ticket_id} from {store_name} is unresolved for {days_open} days. Category: {category.replace('_', ' ').title()}",
                    "type": "escalation",
                    "reference_type": "ticket",
                    "reference_id": ticket_id,
                    "priority": "high",
                    "is_read": False,
                    "created_at": now
                })
                notifications_created += 1
        
        # Check for escalation to COO
        if days_open >= coo_days and notify_on_escalation:
            # Notify COO and Chairman
            coo_users = await db.users.find({"role": {"$in": ["coo", "chairman"]}}).to_list(10)
            for coo in coo_users:
                await db.notifications.insert_one({
                    "notification_id": str(uuid.uuid4()),
                    "recipient_id": coo.get("employee_id"),
                    "title": "Critical Escalation - COO Review Required",
                    "message": f"Ticket #{ticket_id} is unresolved for {days_open} days. Immediate action required.",
                    "type": "escalation_coo",
                    "reference_type": "ticket",
                    "reference_id": ticket_id,
                    "priority": "urgent",
                    "is_read": False,
                    "created_at": now
                })
                notifications_created += 1
    
    return {
        "message": "SLA check completed",
        "notifications_created": notifications_created,
        "tickets_checked": len(tickets)
    }

@api_router.get("/notifications/summary/{employee_id}")
async def get_notification_summary(employee_id: str):
    """Get notification summary by type"""
    pipeline = [
        {"$match": {"recipient_id": employee_id, "is_read": False}},
        {"$group": {"_id": "$type", "count": {"$sum": 1}}},
    ]
    result = await db.notifications.aggregate(pipeline).to_list(20)
    
    summary = {item["_id"]: item["count"] for item in result}
    total = sum(summary.values())
    
    return {"summary": summary, "total_unread": total}


# ============ Assessment Routing Helpers ============


@api_router.get("/next-approver/{employee_id}")
async def get_next_approver(employee_id: str):
    """Get the next approver name and designation for an employee"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        return {"name": "Unknown", "role": "unknown", "employee_id": ""}
    
    # First check if custom reviewers are defined
    reviewer_1 = user.get("reviewer_1")
    if reviewer_1:
        reviewer = await db.users.find_one({"employee_id": reviewer_1}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if reviewer:
            return {"name": reviewer["name"], "role": reviewer["role"].title(), "employee_id": reviewer["employee_id"]}
    
    # Fallback to role-based logic
    role = user.get("role", "")
    
    if role == "employee":
        # Employee -> Manager
        mgr_id = user.get("manager_id")
        if mgr_id:
            mgr = await db.users.find_one({"employee_id": mgr_id}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
            if mgr:
                return {"name": mgr["name"], "role": "Manager", "employee_id": mgr["employee_id"]}
        return {"name": "Manager", "role": "Manager", "employee_id": ""}
    
    elif role == "manager":
        # Manager -> Director
        branch = user.get("branch_id")
        director = await db.users.find_one({"branch_id": branch, "role": "director"}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if director:
            return {"name": director["name"], "role": "Director", "employee_id": director["employee_id"]}
        return {"name": "Director", "role": "Director", "employee_id": ""}
    
    elif role == "director":
        # Director -> COO
        coo = await db.users.find_one({"role": "coo"}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if coo:
            return {"name": coo["name"], "role": "COO", "employee_id": coo["employee_id"]}
        return {"name": "COO", "role": "COO", "employee_id": ""}
    
    elif role == "coo":
        chairman = await db.users.find_one({"role": "chairman"}, {"_id": 0, "name": 1, "role": 1, "employee_id": 1})
        if chairman:
            return {"name": chairman["name"], "role": "Chairman", "employee_id": chairman["employee_id"]}
        return {"name": "Chairman", "role": "Chairman", "employee_id": ""}
    
    return {"name": "Admin", "role": "HR", "employee_id": ""}


def _get_next_reviewer_roles_for_assessed_user(assessed_user: Dict[str, Any]) -> List[str]:
    """Returns ordered reviewer employee_ids from custom reviewer fields.

    New flexible approval chain using reviewer_1, reviewer_2, reviewer_3 fields.
    If custom reviewers are not set, falls back to role-based defaults.
    """

    # Check if custom reviewers are set
    reviewer_1 = assessed_user.get("reviewer_1")
    reviewer_2 = assessed_user.get("reviewer_2")
    reviewer_3 = assessed_user.get("reviewer_3")
    
    # If custom reviewers are defined, return them as a special marker
    # The actual lookup will be done in the calling function
    if reviewer_1:
        return ["_custom_reviewer"]  # Signal to use custom reviewers
    
    # Fallback to role-based defaults if no custom reviewers set
    role = assessed_user.get("role")

    if role == "employee":
        return ["manager", "director"]

    if role == "manager":
        return ["director", "coo"]

    if role == "director":
        return ["coo", "chairman"]

    if role == "hod":
        return ["coo", "chairman"]

    if role == "hr":
        return ["coo", "chairman"]

    if role == "coo":
        return ["chairman"]

    return []


def _get_custom_reviewers_for_user(user: Dict[str, Any]) -> List[str]:
    """Returns list of custom reviewer employee_ids for a user."""
    reviewers = []
    if user.get("reviewer_1"):
        reviewers.append(user.get("reviewer_1"))
    if user.get("reviewer_2"):
        reviewers.append(user.get("reviewer_2"))
    if user.get("reviewer_3"):
        reviewers.append(user.get("reviewer_3"))
    return reviewers


@api_router.get("/responses/form/{form_id}")
async def get_form_responses(form_id: str):
    """Get all responses for a specific form - for HR/Admin to see all submissions"""
    responses = await db.responses.find({"form_id": form_id}).to_list(500)
    
    result = []
    for r in responses:
        if "_id" in r:
            del r["_id"]
        # Get employee details
        emp = await db.users.find_one({"employee_id": r.get("employee_id")}, {"_id": 0})
        r["employee_name"] = emp.get("name", "Unknown") if emp else "Unknown"
        r["branch_id"] = emp.get("branch_id", "") if emp else ""
        r["department"] = emp.get("department", "") if emp else ""
        # Calculate score
        r["score"] = r.get("final_score") or r.get("total_score") or 0
        r["max_score"] = 100  # Will be calculated from questions if needed
        result.append(r)
    
    return result


@api_router.get("/responses/form/{form_id}/employee/{employee_id}")
async def get_employee_responses(form_id: str, employee_id: str):
    """Get all responses (employee, manager, director) for a specific employee's form"""
    responses = await db.responses.find({
        "form_id": form_id,
        "employee_id": employee_id
    }).to_list(10)
    
    for response in responses:
        response["id"] = str(response["_id"])
        response.pop("_id")
    
    return [Response(**response) for response in responses]

@api_router.get("/responses/pending/{employee_id}")
async def get_pending_responses(employee_id: str):
    """Get forms pending for manager/director to review"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    pending = []
    
    if user["role"] == "manager":
        # Get team members (employees who report to this manager)
        team = await db.users.find({"manager_id": employee_id, "role": "employee"}).to_list(1000)
        employee_ids = [u["employee_id"] for u in team]
        
        # ALSO check reviewer_1 field for employees assigned to this manager
        reviewer_team = await db.users.find({"reviewer_1": employee_id}).to_list(1000)
        for u in reviewer_team:
            if u["employee_id"] not in employee_ids:
                employee_ids.append(u["employee_id"])

        # Get responses pending manager review from team members
        for emp_id in employee_ids:
            # Find responses with status pending_manager_review
            emp_responses = await db.responses.find({
                "employee_id": emp_id,
                "status": {"$in": ["submitted", "pending_manager_review"]}
            }).to_list(100)
            
            for emp_response in emp_responses:
                # Check if THIS manager has already submitted a review
                mgr_review = await db.reviews.find_one({
                    "response_id": emp_response.get("response_id"),
                    "reviewer_id": employee_id,
                    "reviewer_role": "manager"
                })
                
                # Only show if manager hasn't reviewed yet
                if not mgr_review:
                    form = await db.forms.find_one({"form_id": emp_response.get("form_id")})
                    employee = await db.users.find_one({"employee_id": emp_id})
                    if form and employee:
                        pending.append({
                            "form": {k: v for k, v in form.items() if k != "_id"},
                            "employee": {"employee_id": emp_id, "name": employee.get("name", emp_id)},
                            "response_id": emp_response.get("response_id"),
                            "employee_response": {
                                "response_id": emp_response.get("response_id"),
                                "answers": emp_response.get("answers", []),
                                "comments": emp_response.get("comments"),
                                "total_score": emp_response.get("total_score"),
                                "submitted_at": str(emp_response.get("submitted_at", ""))
                            }
                        })
    
    elif user["role"] == "director":
        # Director: See forms where employees/managers have submitted and need director review
        # Get employees who have this director as reviewer_2
        team = await db.users.find({"reviewer_2": employee_id}).to_list(1000)
        # Also get by director_id field
        team2 = await db.users.find({"director_id": employee_id}).to_list(1000)
        
        # Combine and dedupe
        all_people = {u["employee_id"]: u for u in team + team2}
        
        for emp_id, emp_user in all_people.items():
            # Find responses with status pending_director_review
            emp_responses = await db.responses.find({
                "employee_id": emp_id,
                "status": "pending_director_review"
            }).to_list(100)
            
            for emp_response in emp_responses:
                # Check if director has already reviewed
                dir_review = await db.reviews.find_one({
                    "response_id": emp_response.get("response_id"),
                    "reviewer_id": employee_id,
                    "reviewer_role": "director"
                })
                
                if dir_review:
                    continue  # Already reviewed by director
                
                form = await db.forms.find_one({"form_id": emp_response.get("form_id")})
                employee = await db.users.find_one({"employee_id": emp_id})
                if form and employee:
                    pending.append({
                        "form": {k: v for k, v in form.items() if k != "_id"},
                        "employee": {"employee_id": emp_id, "name": employee.get("name", emp_id)},
                        "response_id": emp_response.get("response_id"),
                        "employee_response": {
                            "response_id": emp_response.get("response_id"),
                            "answers": emp_response.get("answers", []),
                            "comments": emp_response.get("comments"),
                            "total_score": emp_response.get("total_score"),
                            "submitted_at": str(emp_response.get("submitted_at", ""))
                        }
                    })
    elif user["role"] == "hod":
        # Head Office HOD: pending for their managers and employees
        team_managers = await db.users.find({"hod_id": employee_id, "role": "manager"}).to_list(1000)
        team_employees = await db.users.find({"hod_id": employee_id, "role": "employee"}).to_list(1000)

        # Managers: self -> HOD pending (then COO later)
        for mgr in team_managers:
            assignments = await db.form_assignments.find({"assigned_to": mgr["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                mgr_self = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": mgr["employee_id"],
                    "responder_role": "manager",
                    "status": "submitted",
                })
                hod_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": mgr["employee_id"],
                    "responder_role": "hod",
                })

                if mgr_self and not hod_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": mgr["employee_id"], "name": mgr["name"]},
                        "assignment": assignment,
                        "employee_response": mgr_self,
                    })

        # Employees: self + manager -> HOD pending (final)
        for emp in team_employees:
            assignments = await db.form_assignments.find({"assigned_to": emp["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                emp_self = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": emp["employee_id"],
                    "responder_role": "employee",
                    "status": "submitted",
                })
                mgr_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": emp["employee_id"],
                    "responder_role": "manager",
                    "status": "submitted",
                })
                hod_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": emp["employee_id"],
                    "responder_role": "hod",
                })

                if emp_self and mgr_resp and not hod_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": emp["employee_id"], "name": emp["name"]},
                        "assignment": assignment,
                        "employee_response": emp_self,
                        "manager_response": mgr_resp,
                    })

    elif user["role"] == "coo":
        # COO: See ALL forms where director has reviewed but COO hasn't
        all_responses = await db.responses.find({
            "status": "pending_coo_review"
        }).to_list(1000)
        
        for resp in all_responses:
            emp_id = resp.get("employee_id")
            resp_id = resp.get("response_id")
            
            # Check COO hasn't already reviewed
            coo_review = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "coo"})
            if coo_review:
                continue
            
            # Get director review
            dir_review = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "director"})
            mgr_review = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "manager"})
            
            form = await db.forms.find_one({"form_id": resp.get("form_id")})
            employee = await db.users.find_one({"employee_id": emp_id})
            
            item = {
                "form": form,
                "employee": {"employee_id": emp_id, "name": employee["name"] if employee else emp_id},
                "assignment": {"form_id": resp.get("form_id"), "assignment_id": resp.get("assignment_id")},
                "response_id": resp_id,
                "employee_response": {
                    "response_id": resp_id,
                    "answers": resp.get("answers", []),
                    "comments": resp.get("comments"),
                    "total_score": resp.get("total_score"),
                    "submitted_at": str(resp.get("submitted_at", ""))
                },
            }
            if mgr_review:
                item["manager_review"] = {
                    "reviewer_id": mgr_review.get("reviewer_id"),
                    "reviewer_answers": mgr_review.get("reviewer_answers", []),
                    "reviewer_total_score": mgr_review.get("reviewer_total_score"),
                    "reviewer_comments": mgr_review.get("reviewer_comments"),
                }
            if dir_review:
                item["director_review"] = {
                    "reviewer_id": dir_review.get("reviewer_id"),
                    "reviewer_answers": dir_review.get("reviewer_answers", []),
                    "reviewer_total_score": dir_review.get("reviewer_total_score"),
                    "reviewer_comments": dir_review.get("reviewer_comments"),
                }
            pending.append(item)
    elif user["role"] == "chairman":
        # Chairman/MD pending:
        # 1) HODs: COO submitted -> Chairman pending
        hods = await db.users.find({"role": "hod"}).to_list(1000)
        for h in hods:
            assignments = await db.form_assignments.find({"assigned_to": h["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                coo_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": h["employee_id"],
                    "responder_role": "coo",
                    "status": "submitted",
                })
                md_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": h["employee_id"],
                    "responder_role": "chairman",
                })
                if coo_resp and not md_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": h["employee_id"], "name": h["name"]},
                        "assignment": assignment,
                        "employee_response": coo_resp,
                    })

        # 2) Directors: COO submitted -> Chairman pending
        directors = await db.users.find({"role": "director"}).to_list(1000)
        for d in directors:
            assignments = await db.form_assignments.find({"assigned_to": d["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                coo_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": d["employee_id"],
                    "responder_role": "coo",
                    "status": "submitted",
                })
                md_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": d["employee_id"],
                    "responder_role": "chairman",
                })
                if coo_resp and not md_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": d["employee_id"], "name": d["name"]},
                        "assignment": assignment,
                        "employee_response": coo_resp,
                    })

        # 3) COO: self submitted -> Chairman pending
        coo = await db.users.find_one({"role": "coo"})
        if coo:
            assignments = await db.form_assignments.find({"assigned_to": coo["employee_id"], "status": "active"}).to_list(100)
            for assignment in assignments:
                coo_self = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": coo["employee_id"],
                    "responder_role": "coo",
                    "status": "submitted",
                })
                md_resp = await db.responses.find_one({
                    "form_id": assignment["form_id"],
                    "assignment_id": assignment["assignment_id"],
                    "employee_id": coo["employee_id"],
                    "responder_role": "chairman",
                })
                if coo_self and not md_resp:
                    form = await db.forms.find_one({"form_id": assignment["form_id"]})
                    pending.append({
                        "form": form,
                        "employee": {"employee_id": coo["employee_id"], "name": coo["name"]},
                        "assignment": assignment,
                        "employee_response": coo_self,
                    })

        # NOTE: Chairman has no branch-level pending items.
    
    # Serialize all pending items to convert ObjectId to string
    # Also enrich with manager/previous reviews from reviews collection
    serialized_pending = []
    for item in pending:
        serialized_item = {}
        if item.get("form"):
            serialized_item["form"] = serialize_doc(item["form"])
        if item.get("employee"):
            serialized_item["employee"] = serialize_doc(item["employee"]) if isinstance(item["employee"], dict) else item["employee"]
        if item.get("assignment"):
            serialized_item["assignment"] = serialize_doc(item["assignment"])
        if item.get("response_id"):
            serialized_item["response_id"] = item["response_id"]
        if item.get("employee_response"):
            serialized_item["employee_response"] = serialize_doc(item["employee_response"])
        if item.get("manager_response"):
            serialized_item["manager_response"] = serialize_doc(item["manager_response"])
        
        # Enrich with manager review from reviews collection (for director/COO/chairman)
        if item.get("manager_review"):
            serialized_item["manager_review"] = serialize_doc(item["manager_review"])
        elif item.get("response_id") or (item.get("employee_response") and item["employee_response"].get("response_id")):
            resp_id = item.get("response_id") or item["employee_response"].get("response_id")
            mgr_rev = await db.reviews.find_one({"response_id": resp_id, "reviewer_role": "manager"})
            if mgr_rev:
                serialized_item["manager_review"] = serialize_doc(mgr_rev)
        
        serialized_pending.append(serialized_item)
    
    return serialized_pending

# Dashboard Routes
@api_router.get("/dashboard/hr")
async def get_hr_dashboard():
    # Count by role
    total_employees = await db.users.count_documents({"role": "employee"})
    total_managers = await db.users.count_documents({"role": "manager"})
    total_directors = await db.users.count_documents({"role": "director"})
    total_hod = await db.users.count_documents({"role": "hod"})
    total_hr = await db.users.count_documents({"role": "hr"})
    total_coo = await db.users.count_documents({"role": "coo"})
    
    # Organization stats
    total_branches = await db.branches.count_documents({})
    total_departments = await db.departments.count_documents({"is_active": True})
    
    # Assessment stats
    total_forms = await db.forms.count_documents({})
    published_forms = await db.forms.count_documents({"status": "published"})
    pending_approval_forms = await db.forms.count_documents({"status": "pending_approval"})
    total_responses = await db.responses.count_documents({})
    pending_responses = await db.responses.count_documents({"status": {"$in": ["pending_manager_review", "pending_director_review", "pending_coo_review"]}})
    
    # Grand total of all users
    grand_total = total_employees + total_managers + total_directors + total_hod + total_hr + total_coo
    
    return {
        "employee_stats": {
            "total": grand_total,
            "by_role": {
                "employee": total_employees,
                "manager": total_managers,
                "director": total_directors,
                "hod": total_hod,
                "hr": total_hr,
                "coo": total_coo
            }
        },
        "organization": {
            "branches": total_branches,
            "departments": total_departments
        },
        "assessment_stats": {
            "total_forms": total_forms,
            "published_forms": published_forms,
            "pending_approval": pending_approval_forms,
            "total_responses": total_responses,
            "pending_assessments": pending_responses,
            "pending_reviews": pending_responses
        }
    }

@api_router.get("/dashboard/employee/{employee_id}")
async def get_employee_dashboard(employee_id: str):
    # Get assigned forms count
    assignments = await db.form_assignments.find({"assigned_to": employee_id}).to_list(1000)
    
    # Get submitted responses
    submitted = await db.responses.count_documents({
        "employee_id": employee_id,
        "responder_role": "employee",
        "status": "submitted"
    })
    
    # Get pending forms
    pending = len(assignments) - submitted
    
    return {
        "total_assigned": len(assignments),
        "submitted": submitted,
        "pending": pending
    }

# Target Management Routes
@api_router.post("/targets")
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

@api_router.get("/targets/employee/{employee_id}")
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

@api_router.put("/targets/{target_id}")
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

@api_router.delete("/targets/{target_id}")
async def delete_target(target_id: str):
    """Delete target"""
    result = await db.targets.delete_one({"target_id": target_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Target not found")
    return {"message": "Target deleted successfully"}

@api_router.post("/targets/bulk")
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

@api_router.post("/store-targets")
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

@api_router.post("/store-targets/bulk")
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

@api_router.get("/store-targets/form/{form_id}")
async def get_form_store_targets(form_id: str, month: Optional[int] = None, year: Optional[int] = None):
    """Get all store targets for a form"""
    query = {"form_id": form_id}
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    
    targets = await db.store_targets.find(query).to_list(5000)
    return [serialize_doc(t) for t in targets]

@api_router.get("/store-targets/branch/{branch_id}")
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

@api_router.delete("/store-targets/{store_target_id}")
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

@api_router.post("/employee-targets/distribute")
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

@api_router.get("/employee-targets/branch/{branch_id}")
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

@api_router.get("/employee-targets/employee/{employee_id}")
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

@api_router.get("/store-targets/{store_target_id}/distribution-summary")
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

# ============ Score Calculation APIs ============

@api_router.post("/scores/calculate")
async def calculate_employee_scores(form_id: str, employee_id: str, month: int, year: int):
    """Calculate scores for an employee based on targets and achievements.
    Formula: Score = (Achievement / Target) * Weightage, capped at 120%"""
    
    # Get form with questions
    form = await db.forms.find_one({"form_id": form_id})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Get employee targets for this form
    emp_targets = await db.employee_targets.find({
        "employee_id": employee_id,
        "form_id": form_id,
        "month": month,
        "year": year
    }).to_list(500)
    
    targets_by_question = {t["question_id"]: t["target_value"] for t in emp_targets}
    
    # Get employee's response/achievements
    response = await db.responses.find_one({
        "form_id": form_id,
        "employee_id": employee_id,
        "responder_role": "employee"
    })
    
    achievements_by_question = {}
    if response:
        for ans in response.get("answers", []):
            if isinstance(ans, dict) and ans.get("achieved_value") is not None:
                achievements_by_question[ans["question_id"]] = ans["achieved_value"]
    
    # Calculate scores per question
    scores = []
    total_score = 0
    total_max_score = 0
    
    for q in form.get("questions", []):
        qid = q.get("question_id", "")
        weightage = q.get("weightage", 0)
        target = targets_by_question.get(qid, 0)
        achieved = achievements_by_question.get(qid, 0)
        cap = q.get("cap_percentage", 120.0)
        
        if target > 0 and weightage > 0:
            achievement_pct = (achieved / target) * 100
            capped_pct = min(achievement_pct, cap)
            score = (capped_pct / 100) * weightage
            max_score = (cap / 100) * weightage
        else:
            achievement_pct = 0
            capped_pct = 0
            score = 0
            max_score = (cap / 100) * weightage if weightage > 0 else 0
        
        scores.append({
            "question_id": qid,
            "question_text": q.get("question_text", ""),
            "product_category": q.get("product_category", ""),
            "measurement_unit": q.get("measurement_unit", ""),
            "target_value": target,
            "achieved_value": achieved,
            "achievement_percentage": round(achievement_pct, 2),
            "capped_percentage": round(capped_pct, 2),
            "weightage": weightage,
            "score": round(score, 2),
            "max_possible_score": round(max_score, 2)
        })
        total_score += score
        total_max_score += max_score
    
    return {
        "employee_id": employee_id,
        "form_id": form_id,
        "month": month,
        "year": year,
        "scores": scores,
        "total_score": round(total_score, 2),
        "total_max_score": round(total_max_score, 2),
        "overall_percentage": round((total_score / total_max_score * 100) if total_max_score > 0 else 0, 2)
    }

@api_router.get("/scores/store-summary/{branch_id}")
async def get_store_score_summary(branch_id: str, form_id: str, month: int, year: int):
    """Get score summary for all employees in a store"""
    # Get all employees in the branch
    employees = await db.users.find({"branch_id": branch_id, "role": "employee"}).to_list(500)
    
    results = []
    for emp in employees:
        emp_id = emp["employee_id"]
        
        # Get targets
        emp_targets = await db.employee_targets.find({
            "employee_id": emp_id,
            "form_id": form_id,
            "month": month,
            "year": year
        }).to_list(500)
        
        has_targets = len(emp_targets) > 0
        
        # Get form for questions
        form = await db.forms.find_one({"form_id": form_id})
        questions = form.get("questions", []) if form else []
        
        # Get response
        response = await db.responses.find_one({
            "form_id": form_id,
            "employee_id": emp_id,
            "responder_role": "employee"
        })
        
        total_score = 0
        total_max = 0
        targets_by_q = {t["question_id"]: t["target_value"] for t in emp_targets}
        
        for q in questions:
            qid = q.get("question_id", "")
            weightage = q.get("weightage", 0)
            target = targets_by_q.get(qid, 0)
            cap = q.get("cap_percentage", 120.0)
            achieved = 0
            
            if response:
                for ans in response.get("answers", []):
                    if isinstance(ans, dict) and ans.get("question_id") == qid:
                        achieved = ans.get("achieved_value", 0) or 0
            
            if target > 0 and weightage > 0:
                pct = min((achieved / target) * 100, cap)
                total_score += (pct / 100) * weightage
            total_max += (cap / 100) * weightage if weightage > 0 else 0
        
        results.append({
            "employee_id": emp_id,
            "employee_name": emp["name"],
            "has_targets": has_targets,
            "has_response": response is not None,
            "total_score": round(total_score, 2),
            "total_max_score": round(total_max, 2),
            "percentage": round((total_score / total_max * 100) if total_max > 0 else 0, 2)
        })
    
    results.sort(key=lambda x: x["total_score"], reverse=True)
    return results


@api_router.get("/scores/form-submissions/{branch_id}")
async def get_form_submissions_scores(branch_id: str, form_id: str = None, month: int = None, year: int = None):
    """Get all approved form submissions with reviewer scores for a branch"""
    # Build query for responses
    query = {"status": {"$in": ["approved", "completed", "pending_director_review", "pending_coo_review"]}}
    
    # Get employees in the branch
    emp_query = {"branch_id": branch_id}
    if branch_id == "ALL":
        emp_query = {}
    employees = await db.users.find(emp_query).to_list(500)
    emp_ids = [e["employee_id"] for e in employees]
    emp_map = {e["employee_id"]: e for e in employees}
    
    query["employee_id"] = {"$in": emp_ids}
    
    if form_id:
        query["form_id"] = form_id
    
    # Filter by month/year based on submitted_at
    if month and year:
        start_date = datetime(year, month, 1)
        if month == 12:
            end_date = datetime(year + 1, 1, 1)
        else:
            end_date = datetime(year, month + 1, 1)
        query["submitted_at"] = {"$gte": start_date, "$lt": end_date}
    
    responses = await db.responses.find(query).to_list(500)
    
    results = []
    for resp in responses:
        emp_id = resp.get("employee_id")
        emp = emp_map.get(emp_id, {})
        resp_id = resp.get("response_id")
        
        # Get form info
        form = await db.forms.find_one({"form_id": resp.get("form_id")}, {"_id": 0, "form_id": 1, "title": 1})
        
        # Get all reviews
        reviews = await db.reviews.find({"response_id": resp_id}).to_list(10)
        mgr_review = next((r for r in reviews if r.get("reviewer_role") == "manager"), None)
        dir_review = next((r for r in reviews if r.get("reviewer_role") == "director"), None)
        
        # Calculate max possible score from form questions
        form_doc = await db.forms.find_one({"form_id": resp.get("form_id")})
        questions = form_doc.get("questions", []) if form_doc else []
        max_score = sum(q.get("max_marks", 10) for q in questions) if questions else 240
        
        results.append({
            "response_id": resp_id,
            "employee_id": emp_id,
            "employee_name": emp.get("name", "Unknown"),
            "employee_role": emp.get("role", ""),
            "branch_id": emp.get("branch_id", ""),
            "department": emp.get("department", ""),
            "form_id": resp.get("form_id"),
            "form_title": form.get("title", "") if form else "",
            "status": resp.get("status"),
            "self_score": resp.get("total_score", 0),
            "manager_score": mgr_review.get("reviewer_total_score") if mgr_review else None,
            "director_score": dir_review.get("reviewer_total_score") if dir_review else None,
            "final_score": resp.get("final_score") or resp.get("total_score", 0),
            "max_score": max_score,
            "percentage": round((resp.get("final_score") or resp.get("total_score", 0)) / max_score * 100, 1) if max_score > 0 else 0,
            "submitted_at": str(resp.get("submitted_at", "")),
            "approved_at": str(resp.get("approved_at", "")),
        })
    
    # Sort by final_score descending
    results.sort(key=lambda x: x.get("final_score") or 0, reverse=True)
    return results


# ============ Sales Achievement & Dashboard APIs ============

@api_router.get("/incentive/employee/{employee_id}")
async def get_employee_incentive(employee_id: str, month: int = None, year: int = None):
    """Get incentive data for an employee from uploaded Excel data"""
    now = datetime.utcnow()
    m = month or now.month
    y = year or now.year
    incentives = await db.incentive_data.find(
        {"employee_id": employee_id, "month": m, "year": y}, {"_id": 0}
    ).to_list(100)
    total = sum(i.get("incentive_amount", 0) for i in incentives)
    return {"employee_id": employee_id, "month": m, "year": y, "total_incentive": total, "breakdown": incentives}



@api_router.post("/sales/record")
async def record_sales(sales_data: dict):
    """Record daily sales from ERP integration"""
    sales_record = {
        "employee_id": sales_data.get("employee_id"),
        "branch_id": sales_data.get("branch_id"),
        "date": datetime.fromisoformat(sales_data.get("date")) if sales_data.get("date") else datetime.utcnow(),
        "sales_amount": float(sales_data.get("sales_amount", 0)),
        "category": sales_data.get("category", "general"),
        "incentive_earned": float(sales_data.get("incentive_earned", 0)),
        "created_at": datetime.utcnow()
    }
    
    result = await db.sales_achievements.insert_one(sales_record)
    sales_record["id"] = str(result.inserted_id)
    return sales_record

@api_router.get("/sales/employee/{employee_id}")
async def get_employee_sales(employee_id: str, month: int = None, year: int = None, period: str = "month"):
    """Get sales data for an employee - supports day/month/year views"""
    query = {"employee_id": employee_id}
    
    now = datetime.utcnow()
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now
    elif period == "month":
        month = month or now.month
        year = year or now.year
        start_date = datetime(year, month, 1)
        if month == 12:
            end_date = datetime(year + 1, 1, 1)
        else:
            end_date = datetime(year, month + 1, 1)
    elif period == "year":
        year = year or now.year
        start_date = datetime(year, 1, 1)
        end_date = datetime(year + 1, 1, 1)
    else:
        start_date = datetime(now.year, now.month, 1)
        end_date = now
    
    query["date"] = {"$gte": start_date, "$lt": end_date}
    
    sales = await db.sales_achievements.find(query).sort("date", 1).to_list(1000)
    
    total_sales = sum(s.get("sales_amount", 0) for s in sales)
    total_incentive = sum(s.get("incentive_earned", 0) for s in sales)
    
    # Get targets for comparison
    targets = await db.targets.find({
        "employee_id": employee_id,
        "month": month or now.month,
        "year": year or now.year
    }).to_list(10)
    
    total_target = sum(t.get("target_value", 0) for t in targets)
    achievement_percentage = (total_sales / total_target * 100) if total_target > 0 else 0
    
    # Daily breakdown for graphs
    daily_data = {}
    for s in sales:
        day_key = s["date"].strftime("%Y-%m-%d")
        if day_key not in daily_data:
            daily_data[day_key] = {"date": day_key, "sales": 0, "incentive": 0}
        daily_data[day_key]["sales"] += s.get("sales_amount", 0)
        daily_data[day_key]["incentive"] += s.get("incentive_earned", 0)
    
    return {
        "employee_id": employee_id,
        "period": period,
        "total_sales": total_sales,
        "total_target": total_target,
        "achievement_percentage": round(achievement_percentage, 2),
        "total_incentive": total_incentive,
        "daily_breakdown": list(daily_data.values()),
        "sales_count": len(sales)
    }

@api_router.get("/sales/team-ranking/{employee_id}")
async def get_team_ranking(employee_id: str):
    """Get employee's ranking within their team"""
    # Get employee's branch/manager
    employee = await db.users.find_one({"employee_id": employee_id})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    branch_id = employee.get("branch_id")
    now = datetime.utcnow()
    
    # Get all team members in same branch
    team_members = await db.users.find({
        "branch_id": branch_id,
        "role": "employee"
    }).to_list(100)
    
    # Calculate total sales for each team member this month
    rankings = []
    for member in team_members:
        sales = await db.sales_achievements.find({
            "employee_id": member["employee_id"],
            "date": {
                "$gte": datetime(now.year, now.month, 1),
                "$lt": datetime(now.year, now.month + 1, 1) if now.month < 12 else datetime(now.year + 1, 1, 1)
            }
        }).to_list(1000)
        
        total_sales = sum(s.get("sales_amount", 0) for s in sales)
        rankings.append({
            "employee_id": member["employee_id"],
            "name": member.get("name"),
            "total_sales": total_sales
        })
    
    # Sort by sales descending
    rankings.sort(key=lambda x: x["total_sales"], reverse=True)
    
    # Find employee's rank
    employee_rank = next((i + 1 for i, r in enumerate(rankings) if r["employee_id"] == employee_id), 0)
    
    return {
        "employee_id": employee_id,
        "rank": employee_rank,
        "total_team_members": len(rankings),
        "team_rankings": rankings[:10]  # Top 10
    }

@api_router.get("/sales/store/{branch_id}")
async def get_store_sales(branch_id: str, period: str = "month", month: int = None, year: int = None):
    """Get total store sales - for Store Directors"""
    now = datetime.utcnow()
    
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now
    elif period == "month":
        month = month or now.month
        year = year or now.year
        start_date = datetime(year, month, 1)
        end_date = datetime(year, month + 1, 1) if month < 12 else datetime(year + 1, 1, 1)
    elif period == "year":
        year = year or now.year
        start_date = datetime(year, 1, 1)
        end_date = datetime(year + 1, 1, 1)
    else:
        start_date = datetime(now.year, now.month, 1)
        end_date = now
    
    # Get all employees in this branch
    employees = await db.users.find({"branch_id": branch_id}).to_list(100)
    employee_ids = [e["employee_id"] for e in employees]
    
    # Get all sales for this branch
    sales = await db.sales_achievements.find({
        "branch_id": branch_id,
        "date": {"$gte": start_date, "$lt": end_date}
    }).to_list(10000)
    
    total_sales = sum(s.get("sales_amount", 0) for s in sales)
    total_incentive = sum(s.get("incentive_earned", 0) for s in sales)
    
    # Employee breakdown
    employee_sales = {}
    for s in sales:
        emp_id = s.get("employee_id")
        if emp_id not in employee_sales:
            emp = next((e for e in employees if e["employee_id"] == emp_id), {})
            employee_sales[emp_id] = {
                "employee_id": emp_id,
                "name": emp.get("name", "Unknown"),
                "profile_picture": emp.get("profile_picture"),  # Include profile picture
                "sales": 0,
                "incentive": 0
            }
        employee_sales[emp_id]["sales"] += s.get("sales_amount", 0)
        employee_sales[emp_id]["incentive"] += s.get("incentive_earned", 0)
    
    # Get store target
    branch = await db.branches.find_one({"branch_id": branch_id})
    store_target = branch.get("monthly_target", 0) if branch else 0
    
    # Daily breakdown
    daily_data = {}
    for s in sales:
        day_key = s["date"].strftime("%Y-%m-%d")
        if day_key not in daily_data:
            daily_data[day_key] = {"date": day_key, "sales": 0}
        daily_data[day_key]["sales"] += s.get("sales_amount", 0)
    
    return {
        "branch_id": branch_id,
        "branch_name": branch.get("name") if branch else branch_id,
        "period": period,
        "total_sales": total_sales,
        "store_target": store_target,
        "achievement_percentage": round((total_sales / store_target * 100) if store_target > 0 else 0, 2),
        "total_incentive": total_incentive,
        "employee_breakdown": list(employee_sales.values()),
        "daily_breakdown": list(daily_data.values())
    }

@api_router.get("/sales/total-retail")
async def get_total_retail_sales(period: str = "month", month: int = None, year: int = None):
    """Get total retail sales across all stores - for COO/HOD/Chairman"""
    now = datetime.utcnow()
    
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now
    elif period == "month":
        month = month or now.month
        year = year or now.year
        start_date = datetime(year, month, 1)
        end_date = datetime(year, month + 1, 1) if month < 12 else datetime(year + 1, 1, 1)
    elif period == "year":
        year = year or now.year
        start_date = datetime(year, 1, 1)
        end_date = datetime(year + 1, 1, 1)
    else:
        start_date = datetime(now.year, now.month, 1)
        end_date = now
    
    # Get all sales
    sales = await db.sales_achievements.find({
        "date": {"$gte": start_date, "$lt": end_date}
    }).to_list(100000)
    
    total_sales = sum(s.get("sales_amount", 0) for s in sales)
    total_incentive = sum(s.get("incentive_earned", 0) for s in sales)
    
    # Store breakdown
    store_sales = {}
    branches = await db.branches.find().to_list(100)
    branch_map = {b["branch_id"]: b.get("name", b["branch_id"]) for b in branches}
    
    for s in sales:
        branch_id = s.get("branch_id")
        if branch_id not in store_sales:
            store_sales[branch_id] = {
                "branch_id": branch_id,
                "branch_name": branch_map.get(branch_id, branch_id),
                "sales": 0,
                "incentive": 0
            }
        store_sales[branch_id]["sales"] += s.get("sales_amount", 0)
        store_sales[branch_id]["incentive"] += s.get("incentive_earned", 0)
    
    # Monthly breakdown (for year view)
    monthly_data = {}
    for s in sales:
        month_key = s["date"].strftime("%Y-%m")
        if month_key not in monthly_data:
            monthly_data[month_key] = {"month": month_key, "sales": 0}
        monthly_data[month_key]["sales"] += s.get("sales_amount", 0)
    
    # Daily breakdown (for month view)
    daily_data = {}
    for s in sales:
        day_key = s["date"].strftime("%Y-%m-%d")
        if day_key not in daily_data:
            daily_data[day_key] = {"date": day_key, "sales": 0}
        daily_data[day_key]["sales"] += s.get("sales_amount", 0)
    
    return {
        "period": period,
        "total_sales": total_sales,
        "total_incentive": total_incentive,
        "store_breakdown": sorted(list(store_sales.values()), key=lambda x: x["sales"], reverse=True),
        "monthly_breakdown": list(monthly_data.values()),
        "daily_breakdown": list(daily_data.values())
    }

# ========== HR DASHBOARD (detailed) ==========
@app.get("/api/dashboard/hr-detailed")
async def get_hr_dashboard_detailed():
    """Get HR dashboard detailed statistics - employee counts, department stats, pending assessments"""
    
    # Total employees by role
    users = await db.users.find().to_list(1000)
    role_counts = {}
    dept_counts = {}
    
    for u in users:
        role = u.get("role", "unknown")
        dept = u.get("department", "Unassigned")
        
        role_counts[role] = role_counts.get(role, 0) + 1
        dept_counts[dept] = dept_counts.get(dept, 0) + 1
    
    # Pending assessments (forms assigned but not submitted)
    total_targets = await db.targets.count_documents({})
    completed_responses = await db.responses.count_documents({"status": {"$in": ["submitted", "approved"]}})
    pending_assessments = total_targets - completed_responses if total_targets > completed_responses else 0
    
    # Recent responses pending review
    pending_reviews = await db.responses.count_documents({"status": "pending_review"})
    
    # Forms count
    total_forms = await db.forms.count_documents({})
    published_forms = await db.forms.count_documents({"status": "published"})
    
    # Branches count  
    total_branches = await db.branches.count_documents({})
    
    # Departments count
    total_departments = await db.departments.count_documents({"is_active": True})
    
    # Recent activity - last 5 responses
    recent_responses = await db.responses.find().sort("submitted_at", -1).limit(5).to_list(5)
    recent_activity = []
    for r in recent_responses:
        user = await db.users.find_one({"employee_id": r.get("employee_id")})
        form = await db.forms.find_one({"form_id": r.get("form_id")})
        recent_activity.append({
            "type": "assessment",
            "employee_name": user.get("name") if user else "Unknown",
            "form_name": form.get("name") if form else "Unknown Form",
            "status": r.get("status"),
            "date": r.get("submitted_at").isoformat() if r.get("submitted_at") else None
        })
    
    return {
        "employee_stats": {
            "total": len(users),
            "by_role": role_counts,
            "by_department": dept_counts
        },
        "assessment_stats": {
            "total_forms": total_forms,
            "published_forms": published_forms,
            "pending_assessments": pending_assessments,
            "pending_reviews": pending_reviews
        },
        "organization": {
            "branches": total_branches,
            "departments": total_departments
        },
        "recent_activity": recent_activity
    }

# ========== PRODUCT CATEGORIES ==========
@app.get("/api/categories")
async def get_categories():
    """Get all product categories"""
    categories = await db.product_categories.find().sort("sort_order", 1).to_list(100)
    return [serialize_doc(c) for c in categories]

@app.post("/api/categories")
async def create_category(name: str, display_name: str, color: str = "#D4AF37"):
    """Create a new product category (HR only)"""
    category = {
        "category_id": str(uuid.uuid4()),
        "name": name.lower(),
        "display_name": display_name,
        "color": color,
        "is_active": True,
        "sort_order": await db.product_categories.count_documents({}) + 1,
        "created_at": datetime.utcnow()
    }
    result = await db.product_categories.insert_one(category)
    category["id"] = str(result.inserted_id)
    return category

# ========== ADDITIONAL METRICS (Google Reviews, Leads) ==========
@app.get("/api/metrics")
async def get_metrics(employee_id: Optional[str] = None, branch_id: Optional[str] = None, metric_type: Optional[str] = None):
    """Get additional metrics with optional filters"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if branch_id:
        query["branch_id"] = branch_id
    if metric_type:
        query["metric_type"] = metric_type
    
    metrics = await db.additional_metrics.find(query).sort("date", -1).to_list(500)
    return [serialize_doc(m) for m in metrics]

@app.post("/api/metrics")
async def create_metric(metric: AdditionalMetricCreate, entered_by: str):
    """Create a new additional metric (HR entry)"""
    metric_doc = {
        "metric_id": str(uuid.uuid4()),
        "employee_id": metric.employee_id,
        "branch_id": metric.branch_id,
        "metric_type": metric.metric_type,
        "value": metric.value,
        "details": metric.details,
        "date": metric.date,
        "entered_by": entered_by,
        "created_at": datetime.utcnow()
    }
    result = await db.additional_metrics.insert_one(metric_doc)
    metric_doc["id"] = str(result.inserted_id)
    return serialize_doc(metric_doc)

@app.get("/api/metrics/summary/{employee_id}")
async def get_employee_metrics_summary(employee_id: str):
    """Get metrics summary for an employee (reviews, leads, etc.)"""
    # Google Reviews
    reviews = await db.additional_metrics.find({
        "employee_id": employee_id,
        "metric_type": "google_review"
    }).to_list(500)
    
    avg_rating = sum(r.get("value", 0) for r in reviews) / len(reviews) if reviews else 0
    
    # Leads
    leads = await db.additional_metrics.find({
        "employee_id": employee_id,
        "metric_type": "lead"
    }).to_list(500)
    
    total_leads = sum(l.get("value", 0) for l in leads)
    
    return {
        "google_reviews": {
            "count": len(reviews),
            "average_rating": round(avg_rating, 2)
        },
        "leads": {
            "total": int(total_leads)
        }
    }

# ========== SALES BY CATEGORY ==========
@app.get("/api/sales/by-category")
async def get_sales_by_category(employee_id: Optional[str] = None, branch_id: Optional[str] = None, period: str = "month"):
    """Get sales breakdown by product category"""
    # Build date filter
    now = datetime.utcnow()
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "month":
        start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif period == "year":
        start_date = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    # Build query
    query = {"date": {"$gte": start_date}}
    if employee_id:
        query["employee_id"] = employee_id
    if branch_id:
        query["branch_id"] = branch_id
    
    # Get sales
    sales = await db.sales_achievements.find(query).to_list(10000)
    
    # Get categories
    categories = await db.product_categories.find({"is_active": True}).sort("sort_order", 1).to_list(100)
    category_colors = {c["name"]: c.get("color", "#D4AF37") for c in categories}
    
    # Aggregate by category
    category_sales = {}
    total_sales = 0
    
    for s in sales:
        cat = s.get("category", "other").lower()
        if cat not in category_sales:
            category_sales[cat] = {
                "category": cat,
                "display_name": cat.title(),
                "sales": 0,
                "count": 0,
                "color": category_colors.get(cat, "#888888")
            }
        category_sales[cat]["sales"] += s.get("sales_amount", 0)
        category_sales[cat]["count"] += 1
        total_sales += s.get("sales_amount", 0)
    
    # Calculate percentages
    breakdown = []
    for cat_data in sorted(category_sales.values(), key=lambda x: x["sales"], reverse=True):
        cat_data["percentage"] = round((cat_data["sales"] / total_sales * 100) if total_sales > 0 else 0, 1)
        breakdown.append(cat_data)
    
    return {
        "period": period,
        "total_sales": total_sales,
        "breakdown": breakdown
    }

# ============ Admin Endpoints ============

@api_router.get("/admin/stats")
async def get_admin_stats():
    """Get dashboard statistics for admin portal"""
    total_users = await db.users.count_documents({})
    total_forms = await db.forms.count_documents({})
    pending_approvals = await db.forms.count_documents({"status": "pending_approval"})
    published_forms = await db.forms.count_documents({"status": "published"})
    total_responses = await db.responses.count_documents({})
    branches = await db.branches.count_documents({})
    
    return {
        "totalUsers": total_users,
        "totalForms": total_forms,
        "pendingApprovals": pending_approvals,
        "publishedForms": published_forms,
        "totalResponses": total_responses,
        "branches": branches
    }

@api_router.post("/admin/clear-forms")
async def clear_all_forms():
    """Clear all forms, assignments, and responses from the database"""
    await db.forms.delete_many({})
    await db.form_assignments.delete_many({})
    await db.responses.delete_many({})
    await db.targets.delete_many({})
    await db.store_targets.delete_many({})
    await db.employee_targets.delete_many({})
    await db.notifications.delete_many({})
    
    return {"message": "All forms and related data cleared successfully"}

@api_router.post("/admin/reset-database")
async def reset_database():
    """Reset entire database except users"""
    collections_to_keep = ['users', 'branches', 'departments']
    all_collections = await db.list_collection_names()
    
    for coll in all_collections:
        if coll not in collections_to_keep:
            await db[coll].delete_many({})
    
    return {"message": "Database reset successfully. Users preserved."}


# ============ Excel Upload APIs ============
import io
from openpyxl import Workbook, load_workbook

@api_router.post("/excel/upload-targets")
async def upload_targets_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload targets from Excel. Columns: employee_id, branch_id, category, target_amount"""
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        headers = [cell.value.lower().strip() if cell.value else '' for cell in ws[1]]
        rows_processed = 0
        errors = []
        
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_data = dict(zip(headers, row))
            emp_id = str(row_data.get('employee_id', '')).strip()
            branch_id = str(row_data.get('branch_id', '')).strip()
            category = str(row_data.get('category', '')).strip().lower()
            target = float(row_data.get('target_amount', 0) or 0)
            
            if not emp_id or not target:
                errors.append(f"Row {row_idx}: Missing employee_id or target_amount")
                continue
            
            await db.sales_targets.update_one(
                {"employee_id": emp_id, "category": category, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": branch_id,
                    "category": category,
                    "target_amount": target,
                    "month": month,
                    "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        
        return {"message": f"Targets uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")

@api_router.post("/excel/upload-sales")
async def upload_sales_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload sales data from Excel. Columns: employee_id, branch_id, category, sales_amount, date"""
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents))
        ws = wb.active
        
        headers = [cell.value.lower().strip() if cell.value else '' for cell in ws[1]]
        rows_processed = 0
        errors = []
        
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_data = dict(zip(headers, row))
            emp_id = str(row_data.get('employee_id', '')).strip()
            branch_id = str(row_data.get('branch_id', '')).strip()
            category = str(row_data.get('category', '')).strip().lower()
            sales = float(row_data.get('sales_amount', 0) or 0)
            
            if not emp_id or not sales:
                errors.append(f"Row {row_idx}: Missing employee_id or sales_amount")
                continue
            
            await db.sales_data.update_one(
                {"employee_id": emp_id, "category": category, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": branch_id,
                    "category": category,
                    "sales_amount": sales,
                    "month": month,
                    "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        
        return {"message": f"Sales uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")

@api_router.get("/excel/template/{template_type}")
async def download_template(template_type: str):
    """Download Excel template for targets or sales"""
    wb = Workbook()
    ws = wb.active
    
    if template_type == "targets":
        ws.title = "Targets"
        ws.append(["employee_id", "branch_id", "category", "target_amount"])
        ws.append(["EMP001", "BR001", "gold", 500000])
        ws.append(["EMP001", "BR001", "diamond", 300000])
        ws.append(["EMP002", "BR001", "gold", 400000])
    elif template_type == "sales":
        ws.title = "Sales"
        ws.append(["employee_id", "branch_id", "category", "sales_amount"])
        ws.append(["EMP001", "BR001", "gold", 450000])
        ws.append(["EMP001", "BR001", "diamond", 280000])
        ws.append(["EMP002", "BR001", "gold", 380000])
    elif template_type == "attendance":
        ws.title = "Attendance"
        ws.append(["employee_id", "branch_id", "days_present", "days_absent", "late_days"])
        ws.append(["EMP001", "BR001", 26, 2, 1])
        ws.append(["EMP002", "BR001", 24, 4, 3])
    elif template_type == "incentive":
        ws.title = "Incentive"
        ws.append(["employee_id", "branch_id", "category", "incentive_amount", "incentive_type"])
        ws.append(["EMP001", "BR001", "gold", 5000, "sales"])
        ws.append(["EMP001", "BR001", "diamond", 3000, "sales"])
        ws.append(["EMP002", "BR001", "gold", 4000, "sales"])
        ws.append(["MGR001", "BR001", "", 2000, "performance"])
    else:
        raise HTTPException(status_code=400, detail="Invalid template type. Use 'targets', 'sales', 'attendance', or 'incentive'")
    
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={template_type}_template.xlsx"}
    )

@api_router.get("/excel/uploaded-data")
async def get_uploaded_data(data_type: str = "targets", month: int = 1, year: int = 2026):
    """Get uploaded targets or sales data"""
    if data_type == "targets":
        collection = db.sales_targets
    elif data_type == "attendance":
        collection = db.attendance_data
    elif data_type == "incentive":
        collection = db.incentive_data
    else:
        collection = db.sales_data
    data = await collection.find({"month": month, "year": year}, {"_id": 0}).to_list(1000)
    return data

@api_router.post("/excel/upload-attendance")
async def upload_attendance_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload attendance from Excel. Columns: employee_id, branch_id, days_present, days_absent, late_days"""
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents))
        ws = wb.active
        headers = [cell.value.lower().strip() if cell.value else '' for cell in ws[1]]
        rows_processed = 0
        errors = []
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_data = dict(zip(headers, row))
            emp_id = str(row_data.get('employee_id', '')).strip()
            if not emp_id:
                errors.append(f"Row {row_idx}: Missing employee_id")
                continue
            await db.attendance_data.update_one(
                {"employee_id": emp_id, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": str(row_data.get('branch_id', '')).strip(),
                    "days_present": int(row_data.get('days_present', 0) or 0),
                    "days_absent": int(row_data.get('days_absent', 0) or 0),
                    "late_days": int(row_data.get('late_days', 0) or 0),
                    "month": month, "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        return {"message": f"Attendance uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")


@api_router.post("/excel/upload-incentive")
async def upload_incentive_excel(file: UploadFile = File(...), month: int = 1, year: int = 2026):
    """Upload incentive data from Excel. Columns: employee_id, branch_id, category, incentive_amount, incentive_type"""
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents))
        ws = wb.active
        headers = [cell.value.lower().strip() if cell.value else '' for cell in ws[1]]
        rows_processed = 0
        errors = []
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            row_data = dict(zip(headers, row))
            emp_id = str(row_data.get('employee_id', '')).strip()
            if not emp_id:
                errors.append(f"Row {row_idx}: Missing employee_id")
                continue
            category = str(row_data.get('category', '')).strip().lower()
            incentive_type = str(row_data.get('incentive_type', 'sales')).strip().lower()
            await db.incentive_data.update_one(
                {"employee_id": emp_id, "category": category, "incentive_type": incentive_type, "month": month, "year": year},
                {"$set": {
                    "employee_id": emp_id,
                    "branch_id": str(row_data.get('branch_id', '')).strip(),
                    "category": category,
                    "incentive_amount": float(row_data.get('incentive_amount', 0) or 0),
                    "incentive_type": incentive_type,
                    "month": month, "year": year,
                    "updated_at": datetime.utcnow()
                }},
                upsert=True
            )
            rows_processed += 1
        return {"message": f"Incentive uploaded: {rows_processed} rows processed", "errors": errors}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")



@api_router.get("/reports/consolidated")
async def get_consolidated_report(form_id: str = None):
    """Get consolidated report - all submissions with employee, manager, director scores"""
    query = {}
    if form_id:
        query["form_id"] = form_id
    
    responses = await db.responses.find(query).to_list(1000)
    report = []
    
    for resp in responses:
        resp_id = resp.get("response_id")
        emp_id = resp.get("employee_id")
        
        # Get employee info
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "department": 1})
        
        # Get form info
        form = await db.forms.find_one({"form_id": resp.get("form_id")}, {"_id": 0, "form_id": 1, "title": 1, "form_type": 1})
        
        # Get all reviews for this response
        reviews = await db.reviews.find({"response_id": resp_id}).to_list(10)
        
        mgr_review = next((r for r in reviews if r.get("reviewer_role") == "manager"), None)
        dir_review = next((r for r in reviews if r.get("reviewer_role") == "director"), None)
        coo_review = next((r for r in reviews if r.get("reviewer_role") == "coo"), None)
        
        report.append({
            "response_id": resp_id,
            "employee_id": emp_id,
            "employee_name": emp.get("name", "") if emp else "",
            "employee_role": emp.get("role", "") if emp else "",
            "branch_id": emp.get("branch_id", "") if emp else "",
            "department": emp.get("department", "") if emp else "",
            "form_id": resp.get("form_id"),
            "form_title": form.get("title", "") if form else "",
            "form_type": form.get("form_type", "") if form else "",
            "status": resp.get("status"),
            "self_score": resp.get("total_score", 0),
            "manager_score": mgr_review.get("reviewer_total_score", 0) if mgr_review else None,
            "manager_id": mgr_review.get("reviewer_id", "") if mgr_review else None,
            "director_score": dir_review.get("reviewer_total_score", 0) if dir_review else None,
            "director_id": dir_review.get("reviewer_id", "") if dir_review else None,
            "coo_score": coo_review.get("reviewer_total_score", 0) if coo_review else None,
            "final_score": resp.get("final_score"),
            "submitted_at": str(resp.get("submitted_at", "")),
            "approved_at": str(resp.get("approved_at", "")),
        })
    
    return report



@api_router.get("/reports/submission-status/{form_id}")
async def get_submission_status(form_id: str):
    """Get who submitted and who is pending for a published form"""
    # Get all assignments for this form
    assignments = await db.form_assignments.find({"form_id": form_id}).to_list(1000)
    
    # Collect all assigned employee IDs (assigned_to can be a list or string)
    all_assigned = set()
    for a in assignments:
        assigned = a.get("assigned_to", [])
        if isinstance(assigned, list):
            all_assigned.update(assigned)
        else:
            all_assigned.add(assigned)
    
    submitted = []
    pending = []
    
    for emp_id in all_assigned:
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "department": 1})
        if not emp:
            continue
        
        response = await db.responses.find_one({
            "form_id": form_id,
            "employee_id": emp_id,
            "responder_role": "employee"
        })
        
        if response:
            submitted.append({
                "employee_id": emp_id,
                "name": emp.get("name", ""),
                "role": emp.get("role", ""),
                "branch_id": emp.get("branch_id", ""),
                "department": emp.get("department", ""),
                "status": response.get("status", "submitted"),
                "total_score": response.get("total_score", 0),
                "submitted_at": str(response.get("submitted_at", "")),
            })
        else:
            pending.append({
                "employee_id": emp_id,
                "name": emp.get("name", ""),
                "role": emp.get("role", ""),
                "branch_id": emp.get("branch_id", ""),
                "department": emp.get("department", ""),
            })
    
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0, "form_id": 1, "title": 1})
    
    return {
        "form_id": form_id,
        "form_title": form.get("title", "") if form else "",
        "total_assigned": len(all_assigned),
        "total_submitted": len(submitted),
        "total_pending": len(pending),
        "submitted": submitted,
        "pending": pending,
    }



@api_router.get("/reports/download-submissions/{form_id}")
async def download_submissions_excel(form_id: str):
    """Download all submissions for a form as Excel - with Employee, Manager, Director scores"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    
    # Get all assignments
    assignments = await db.form_assignments.find({"form_id": form_id}).to_list(1000)
    all_assigned = set()
    for a in assignments:
        assigned = a.get("assigned_to", [])
        if isinstance(assigned, list):
            all_assigned.update(assigned)
        else:
            all_assigned.add(assigned)
    
    questions = form.get("questions", [])
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Submissions"
    
    # Header styles
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="C04365", end_color="C04365", fill_type="solid")
    green_fill = PatternFill(start_color="4CAF50", end_color="4CAF50", fill_type="solid")
    orange_fill = PatternFill(start_color="FF9800", end_color="FF9800", fill_type="solid")
    
    # Build headers
    headers = ["#", "Employee ID", "Employee Name", "Branch", "Department", "Status"]
    for q in questions:
        headers.append(f"Q: {q.get('question_text', '')[:30]}")
    headers.extend(["Self Score", "Manager Score", "Director Score", "Final Score", "Employee Remarks", "Manager Remarks", "Director Remarks"])
    
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    
    row_num = 2
    for emp_id in sorted(all_assigned):
        emp = await db.users.find_one({"employee_id": emp_id}, {"_id": 0})
        if not emp:
            continue
        
        response = await db.responses.find_one({
            "form_id": form_id, "employee_id": emp_id, "responder_role": "employee"
        })
        
        reviews = []
        mgr_score = None
        dir_score = None
        mgr_comments = ""
        dir_comments = ""
        if response:
            reviews = await db.reviews.find({"response_id": response.get("response_id")}).to_list(10)
            mgr_rev = next((r for r in reviews if r.get("reviewer_role") == "manager"), None)
            dir_rev = next((r for r in reviews if r.get("reviewer_role") == "director"), None)
            mgr_score = mgr_rev.get("reviewer_total_score") if mgr_rev else None
            mgr_comments = mgr_rev.get("reviewer_comments", "") if mgr_rev else ""
            dir_score = dir_rev.get("reviewer_total_score") if dir_rev else None
            dir_comments = dir_rev.get("reviewer_comments", "") if dir_rev else ""
        
        status = response.get("status", "PENDING") if response else "PENDING"
        emp_comments = response.get("comments", "") if response else ""
        
        row_data = [
            row_num - 1,
            emp_id,
            emp.get("name", ""),
            emp.get("branch_id", ""),
            emp.get("department", ""),
            status.upper().replace("_", " "),
        ]
        
        # Add answer for each question
        answers = response.get("answers", []) if response else []
        for q in questions:
            ans = next((a for a in answers if a.get("question_id") == q.get("question_id")), None)
            row_data.append(ans.get("value", "") if ans else "")
        
        row_data.extend([
            response.get("total_score", "") if response else "",
            mgr_score if mgr_score is not None else "",
            dir_score if dir_score is not None else "",
            response.get("final_score", "") if response else "",
            emp_comments,
            mgr_comments,
            dir_comments,
        ])
        
        for col, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_num, column=col, value=val)
        
        # Color the status cell
        status_cell = ws.cell(row=row_num, column=6)
        if "APPROVED" in str(status).upper():
            status_cell.fill = green_fill
            status_cell.font = Font(color="FFFFFF", bold=True)
        elif "PENDING" in str(status).upper():
            status_cell.fill = orange_fill
            status_cell.font = Font(color="FFFFFF", bold=True)
        
        row_num += 1
    
    # Auto-width columns
    for col in ws.columns:
        max_length = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_length + 2, 30)
    
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    
    safe_title = form.get("title", "form").replace(" ", "_")[:30]
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={safe_title}_submissions.xlsx"}
    )



@api_router.get("/reports/store-ranking")
async def get_store_ranking():
    """Get all stores ranked by average employee score"""
    branches = await db.branches.find({}, {"_id": 0}).to_list(100)
    ranking = []
    for branch in branches:
        bid = branch.get("branch_id")
        # Get all responses for this branch's employees
        employees = await db.users.find({"branch_id": bid, "role": {"$in": ["employee", "manager"]}}, {"_id": 0, "employee_id": 1}).to_list(500)
        emp_ids = [e["employee_id"] for e in employees]
        if not emp_ids:
            continue
        responses = await db.responses.find({"employee_id": {"$in": emp_ids}, "status": {"$in": ["approved", "pending_director_review", "pending_coo_review"]}}).to_list(1000)
        scores = [r.get("total_score", 0) for r in responses if r.get("total_score")]
        avg_score = sum(scores) / len(scores) if scores else 0
        # Get director
        director = await db.users.find_one({"branch_id": bid, "role": "director"}, {"_id": 0, "name": 1, "employee_id": 1})
        ranking.append({
            "branch_id": bid,
            "branch_name": branch.get("name", bid),
            "director_name": director.get("name", "") if director else "",
            "director_id": director.get("employee_id", "") if director else "",
            "total_employees": len(emp_ids),
            "submissions": len(responses),
            "avg_score": round(avg_score, 1),
            "total_score": sum(scores),
        })
    ranking.sort(key=lambda x: x["avg_score"], reverse=True)
    for i, r in enumerate(ranking):
        r["rank"] = i + 1
    return ranking

@api_router.get("/reports/employee-positions/{branch_id}")
async def get_employee_positions(branch_id: str):
    """Get employee positions/ranking within a store"""
    employees = await db.users.find({"branch_id": branch_id, "role": {"$in": ["employee", "manager"]}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1}).to_list(500)
    positions = []
    for emp in employees:
        eid = emp["employee_id"]
        responses = await db.responses.find({"employee_id": eid}).to_list(100)
        scores = [r.get("total_score", 0) for r in responses if r.get("total_score")]
        avg = sum(scores) / len(scores) if scores else 0
        positions.append({
            "employee_id": eid,
            "name": emp.get("name", ""),
            "role": emp.get("role", ""),
            "department": emp.get("department", ""),
            "submissions": len(responses),
            "avg_score": round(avg, 1),
        })
    positions.sort(key=lambda x: x["avg_score"], reverse=True)
    for i, p in enumerate(positions):
        p["rank"] = i + 1
    return positions

@api_router.get("/reports/hr-completed")
async def get_hr_completed_reviews():
    """Get all completed/approved reviews for HR report"""
    responses = await db.responses.find({"status": "approved"}).to_list(1000)
    results = []
    for r in responses:
        emp = await db.users.find_one({"employee_id": r.get("employee_id")}, {"_id": 0, "name": 1, "role": 1, "branch_id": 1, "department": 1})
        reviews = await db.reviews.find({"response_id": r.get("response_id")}).to_list(10)
        mgr_rev = next((rv for rv in reviews if rv.get("reviewer_role") == "manager"), None)
        dir_rev = next((rv for rv in reviews if rv.get("reviewer_role") == "director"), None)
        form = await db.forms.find_one({"form_id": r.get("form_id")}, {"_id": 0, "title": 1})
        results.append({
            "employee_id": r.get("employee_id"),
            "employee_name": emp.get("name", "") if emp else "",
            "branch_id": emp.get("branch_id", "") if emp else "",
            "form_title": form.get("title", "") if form else "",
            "self_score": r.get("total_score", 0),
            "manager_score": mgr_rev.get("reviewer_total_score") if mgr_rev else None,
            "director_score": dir_rev.get("reviewer_total_score") if dir_rev else None,
            "final_score": r.get("final_score"),
            "approved_at": str(r.get("approved_at", "")),
        })
    return results


@api_router.get("/reports/annual-summary")
async def get_annual_summary(year: int = None):
    """Get annual performance summary for all employees"""
    if year is None:
        year = datetime.now().year
    
    # Get all completed/approved responses for the year
    all_responses = await db.responses.find({
        "status": {"$in": ["approved", "completed"]}
    }).to_list(5000)
    
    # Filter by year based on created_at
    year_responses = []
    for r in all_responses:
        created = r.get("created_at")
        if created:
            try:
                if isinstance(created, str):
                    created_date = datetime.fromisoformat(created.replace('Z', '+00:00'))
                else:
                    created_date = created
                if created_date.year == year:
                    year_responses.append(r)
            except:
                pass
    
    # Group by employee
    employee_data = {}
    for resp in year_responses:
        emp_id = resp.get("employee_id")
        if not emp_id:
            continue
        
        if emp_id not in employee_data:
            emp = await db.users.find_one(
                {"employee_id": emp_id}, 
                {"_id": 0, "name": 1, "role": 1, "department": 1, "branch_id": 1}
            )
            branch = await db.branches.find_one(
                {"branch_id": emp.get("branch_id") if emp else None},
                {"_id": 0, "name": 1}
            )
            employee_data[emp_id] = {
                "employee_id": emp_id,
                "name": emp.get("name", "Unknown") if emp else "Unknown",
                "role": emp.get("role", "") if emp else "",
                "department": emp.get("department", "") if emp else "",
                "branch_name": branch.get("name", "") if branch else "",
                "total_reviews": 0,
                "total_score": 0,
                "reviews": []
            }
        
        form = await db.forms.find_one(
            {"form_id": resp.get("form_id")}, 
            {"_id": 0, "title": 1, "form_type": 1}
        )
        
        score = resp.get("final_score") or resp.get("total_score") or 0
        
        employee_data[emp_id]["total_reviews"] += 1
        employee_data[emp_id]["total_score"] += score
        employee_data[emp_id]["reviews"].append({
            "form_title": form.get("title", "") if form else "",
            "form_type": form.get("form_type", "") if form else "",
            "score": score,
            "completed_date": str(resp.get("approved_at") or resp.get("created_at") or "")[:10]
        })
    
    # Calculate averages
    summaries = []
    for emp_id, data in employee_data.items():
        data["avg_score"] = data["total_score"] / data["total_reviews"] if data["total_reviews"] > 0 else 0
        del data["total_score"]
        summaries.append(data)
    
    # Sort by avg_score descending
    summaries.sort(key=lambda x: x["avg_score"], reverse=True)
    
    return summaries


# ===========================================
# SOP (Standard Operating Procedure) Endpoints
# ===========================================

# Sample SOPs for jewelry retail
SAMPLE_SOPS = [
    # Store Operations
    {
        "sop_code": "SOP-STORE-001",
        "title": "Store Opening Procedure",
        "category": "store_operations",
        "department": "Retail",
        "country_scope": "Global",
        "description": "Standard procedure for opening the jewelry store each day, including security checks, display setup, and system initialization.",
        "steps": [
            {"step_no": 1, "step_title": "Security Check", "step_description": "Verify alarm system status and check for any signs of tampering."},
            {"step_no": 2, "step_title": "Vault Opening", "step_description": "Open vault using dual-key system with authorized personnel present."},
            {"step_no": 3, "step_title": "Display Setup", "step_description": "Arrange jewelry displays according to merchandising guidelines."},
            {"step_no": 4, "step_title": "System Login", "step_description": "Initialize POS system and verify cash float."},
            {"step_no": 5, "step_title": "Staff Briefing", "step_description": "Brief team on daily targets and any special promotions."}
        ],
        "roles_applicable": ["manager", "employee"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-STORE-002",
        "title": "Store Closing Procedure",
        "category": "store_operations",
        "department": "Retail",
        "country_scope": "Global",
        "description": "Standard procedure for closing the jewelry store, including cash reconciliation, vault securing, and security activation.",
        "steps": [
            {"step_no": 1, "step_title": "Customer Exit", "step_description": "Ensure all customers have left and lock entrance doors."},
            {"step_no": 2, "step_title": "Cash Reconciliation", "step_description": "Count cash and reconcile with POS system."},
            {"step_no": 3, "step_title": "Jewelry Count", "step_description": "Verify all display pieces against inventory list."},
            {"step_no": 4, "step_title": "Vault Securing", "step_description": "Return all jewelry to vault and secure with dual-key system."},
            {"step_no": 5, "step_title": "Alarm Activation", "step_description": "Activate security alarm and verify all entry points are secure."}
        ],
        "roles_applicable": ["manager", "employee"],
        "status": "active",
        "version": "1.0"
    },
    # Sales
    {
        "sop_code": "SOP-SALES-001",
        "title": "Customer Greeting Protocol",
        "category": "sales",
        "department": "Sales",
        "country_scope": "Global",
        "description": "Standard procedure for greeting and welcoming customers to create a positive first impression.",
        "steps": [
            {"step_no": 1, "step_title": "Initial Greeting", "step_description": "Greet customer within 30 seconds of entry with warm smile and eye contact."},
            {"step_no": 2, "step_title": "Offer Assistance", "step_description": "Ask if they need help or prefer to browse independently."},
            {"step_no": 3, "step_title": "Identify Occasion", "step_description": "Politely inquire about the occasion or purpose of their visit."},
            {"step_no": 4, "step_title": "Guide to Collection", "step_description": "Direct customer to appropriate collection based on their needs."}
        ],
        "roles_applicable": ["employee", "manager"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-SALES-002",
        "title": "High Value Sale Authorization",
        "category": "sales",
        "department": "Sales",
        "country_scope": "Global",
        "description": "Procedure for processing high-value jewelry sales requiring manager approval.",
        "steps": [
            {"step_no": 1, "step_title": "Verify Customer", "step_description": "Collect and verify customer identification documents."},
            {"step_no": 2, "step_title": "Manager Approval", "step_description": "Request manager authorization for sales above AED 50,000."},
            {"step_no": 3, "step_title": "Payment Verification", "step_description": "Verify payment method and complete transaction."},
            {"step_no": 4, "step_title": "Documentation", "step_description": "Complete all required documentation including KYC forms."}
        ],
        "roles_applicable": ["manager", "director"],
        "status": "active",
        "version": "1.0"
    },
    # Inventory
    {
        "sop_code": "SOP-INV-001",
        "title": "Daily Inventory Count",
        "category": "inventory",
        "department": "Inventory",
        "country_scope": "Global",
        "description": "Daily procedure for counting and verifying jewelry inventory against system records.",
        "steps": [
            {"step_no": 1, "step_title": "Prepare Count Sheet", "step_description": "Generate inventory count sheet from system."},
            {"step_no": 2, "step_title": "Physical Count", "step_description": "Count all display and vault items by category."},
            {"step_no": 3, "step_title": "Record Discrepancies", "step_description": "Note any discrepancies between physical and system count."},
            {"step_no": 4, "step_title": "Report Submission", "step_description": "Submit count report to inventory manager."}
        ],
        "roles_applicable": ["employee", "manager"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-INV-002",
        "title": "Gold Receiving Procedure",
        "category": "inventory",
        "department": "Inventory",
        "country_scope": "Global",
        "description": "Procedure for receiving gold jewelry shipments from suppliers.",
        "steps": [
            {"step_no": 1, "step_title": "Document Verification", "step_description": "Verify delivery documents and invoice match order."},
            {"step_no": 2, "step_title": "Weight Verification", "step_description": "Weigh each piece and verify against invoice weight."},
            {"step_no": 3, "step_title": "Quality Check", "step_description": "Inspect hallmark and quality standards compliance."},
            {"step_no": 4, "step_title": "System Entry", "step_description": "Enter received items into inventory system with SKU."},
            {"step_no": 5, "step_title": "Storage", "step_description": "Store items in designated vault location."}
        ],
        "roles_applicable": ["manager"],
        "status": "active",
        "version": "1.0"
    },
    # Security
    {
        "sop_code": "SOP-SEC-001",
        "title": "Vault Access Control",
        "category": "security",
        "department": "Security",
        "country_scope": "Global",
        "description": "Procedure for controlling and documenting access to the jewelry vault.",
        "steps": [
            {"step_no": 1, "step_title": "Authorization Check", "step_description": "Verify that person has vault access authorization."},
            {"step_no": 2, "step_title": "Dual Key Protocol", "step_description": "Use dual-key system with two authorized personnel."},
            {"step_no": 3, "step_title": "Log Entry", "step_description": "Record entry in vault access log with date, time, and purpose."},
            {"step_no": 4, "step_title": "CCTV Verification", "step_description": "Ensure CCTV is recording before vault access."}
        ],
        "roles_applicable": ["manager", "director"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-SEC-002",
        "title": "Theft Incident Reporting",
        "category": "security",
        "department": "Security",
        "country_scope": "Global",
        "description": "Procedure for reporting and documenting theft or suspicious activity.",
        "steps": [
            {"step_no": 1, "step_title": "Immediate Action", "step_description": "Secure the area and prevent suspect from leaving if safe."},
            {"step_no": 2, "step_title": "Alert Management", "step_description": "Immediately notify store manager and security."},
            {"step_no": 3, "step_title": "Police Report", "step_description": "Contact local police and file official report."},
            {"step_no": 4, "step_title": "Evidence Collection", "step_description": "Preserve CCTV footage and witness statements."},
            {"step_no": 5, "step_title": "Document Incident", "step_description": "Complete incident report form with all details."}
        ],
        "roles_applicable": ["employee", "manager", "director"],
        "status": "active",
        "version": "1.0"
    },
    # Finance
    {
        "sop_code": "SOP-FIN-001",
        "title": "Cash Handling Procedure",
        "category": "finance",
        "department": "Finance",
        "country_scope": "Global",
        "description": "Standard procedure for handling cash transactions and maintaining cash security.",
        "steps": [
            {"step_no": 1, "step_title": "Count Receipt", "step_description": "Count cash in front of customer and confirm amount."},
            {"step_no": 2, "step_title": "Verify Authenticity", "step_description": "Check for counterfeit notes using UV light."},
            {"step_no": 3, "step_title": "Process Transaction", "step_description": "Enter transaction in POS and provide receipt."},
            {"step_no": 4, "step_title": "Secure Cash", "step_description": "Store large amounts in safe immediately."}
        ],
        "roles_applicable": ["employee", "manager"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-FIN-002",
        "title": "VAT Compliance Procedure (UAE)",
        "category": "finance",
        "department": "Finance",
        "country_scope": "UAE",
        "description": "Procedure for ensuring VAT compliance on all sales transactions in UAE.",
        "steps": [
            {"step_no": 1, "step_title": "VAT Calculation", "step_description": "Apply 5% VAT on all taxable goods and services."},
            {"step_no": 2, "step_title": "Tax Invoice", "step_description": "Issue tax invoice with TRN and VAT breakdown."},
            {"step_no": 3, "step_title": "Record Keeping", "step_description": "Maintain records for minimum 5 years."},
            {"step_no": 4, "step_title": "Monthly Filing", "step_description": "Submit VAT returns by 28th of following month."}
        ],
        "roles_applicable": ["manager", "hr"],
        "status": "active",
        "version": "1.0"
    },
    # HR
    {
        "sop_code": "SOP-HR-001",
        "title": "Employee Onboarding",
        "category": "hr",
        "department": "HR",
        "country_scope": "Global",
        "description": "Standard procedure for onboarding new employees.",
        "steps": [
            {"step_no": 1, "step_title": "Document Collection", "step_description": "Collect all required documents (ID, visa, certificates)."},
            {"step_no": 2, "step_title": "System Setup", "step_description": "Create employee profile in HR and POS systems."},
            {"step_no": 3, "step_title": "Orientation", "step_description": "Conduct company orientation and store tour."},
            {"step_no": 4, "step_title": "Training Assignment", "step_description": "Assign mandatory training modules and SOPs."},
            {"step_no": 5, "step_title": "Buddy Assignment", "step_description": "Assign experienced buddy for first month."}
        ],
        "roles_applicable": ["hr"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-HR-002",
        "title": "Staff Grooming Standards",
        "category": "hr",
        "department": "HR",
        "country_scope": "Global",
        "description": "Guidelines for staff appearance and grooming standards.",
        "steps": [
            {"step_no": 1, "step_title": "Uniform", "step_description": "Wear clean, pressed company uniform daily."},
            {"step_no": 2, "step_title": "Personal Hygiene", "step_description": "Maintain high standards of personal hygiene."},
            {"step_no": 3, "step_title": "Jewelry Guidelines", "step_description": "Wear minimal personal jewelry; company pieces allowed."},
            {"step_no": 4, "step_title": "Name Badge", "step_description": "Wear visible name badge at all times."}
        ],
        "roles_applicable": ["employee", "manager"],
        "status": "active",
        "version": "1.0"
    },
    # Customer Service
    {
        "sop_code": "SOP-CUST-001",
        "title": "Customer Complaint Handling",
        "category": "customer_service",
        "department": "Customer Service",
        "country_scope": "Global",
        "description": "Procedure for handling and resolving customer complaints professionally.",
        "steps": [
            {"step_no": 1, "step_title": "Listen Actively", "step_description": "Listen to customer concern without interruption."},
            {"step_no": 2, "step_title": "Apologize", "step_description": "Apologize for inconvenience regardless of fault."},
            {"step_no": 3, "step_title": "Document Issue", "step_description": "Record complaint details in customer service system."},
            {"step_no": 4, "step_title": "Resolve", "step_description": "Offer appropriate solution within authority level."},
            {"step_no": 5, "step_title": "Escalate if Needed", "step_description": "Escalate to manager if beyond resolution authority."},
            {"step_no": 6, "step_title": "Follow Up", "step_description": "Follow up within 24 hours to ensure satisfaction."}
        ],
        "roles_applicable": ["employee", "manager"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-CUST-002",
        "title": "Jewelry Return & Exchange",
        "category": "customer_service",
        "department": "Customer Service",
        "country_scope": "Global",
        "description": "Procedure for processing jewelry returns and exchanges.",
        "steps": [
            {"step_no": 1, "step_title": "Verify Purchase", "step_description": "Check original receipt and purchase date (within 7 days)."},
            {"step_no": 2, "step_title": "Inspect Item", "step_description": "Inspect item for damage or alterations."},
            {"step_no": 3, "step_title": "Confirm Eligibility", "step_description": "Verify item meets return policy criteria."},
            {"step_no": 4, "step_title": "Process Return", "step_description": "Process refund/exchange in POS system."},
            {"step_no": 5, "step_title": "Update Inventory", "step_description": "Return item to inventory or mark for inspection."}
        ],
        "roles_applicable": ["employee", "manager"],
        "status": "active",
        "version": "1.0"
    },
    {
        "sop_code": "SOP-CUST-003",
        "title": "Bridal Consultation Process",
        "category": "customer_service",
        "department": "Sales",
        "country_scope": "Global",
        "description": "Procedure for conducting bridal jewelry consultations.",
        "steps": [
            {"step_no": 1, "step_title": "Appointment Booking", "step_description": "Schedule 60-90 minute appointment for bride."},
            {"step_no": 2, "step_title": "Preparation", "step_description": "Prepare private viewing area with refreshments."},
            {"step_no": 3, "step_title": "Needs Assessment", "step_description": "Understand wedding theme, outfit colors, and budget."},
            {"step_no": 4, "step_title": "Collection Presentation", "step_description": "Present curated selection based on preferences."},
            {"step_no": 5, "step_title": "Try-On", "step_description": "Allow try-on with proper lighting and mirror."},
            {"step_no": 6, "step_title": "Follow Up", "step_description": "Send thank you message and images of selected pieces."}
        ],
        "roles_applicable": ["employee", "manager"],
        "status": "active",
        "version": "1.0"
    }
]

@api_router.get("/sops")
async def get_all_sops():
    """Get all SOPs"""
    sops = await db.sops.find({}, {"_id": 0}).to_list(1000)
    
    # Seed sample SOPs if none exist
    if not sops:
        for sop_data in SAMPLE_SOPS:
            sop_data["created_at"] = datetime.utcnow()
            sop_data["updated_at"] = datetime.utcnow()
            await db.sops.insert_one(sop_data)
        sops = await db.sops.find({}, {"_id": 0}).to_list(1000)
    
    # Ensure defaults for all SOPs
    for sop in sops:
        if "roles_applicable" not in sop or sop["roles_applicable"] is None:
            sop["roles_applicable"] = ["all"]
        if "designations_applicable" not in sop or sop["designations_applicable"] is None:
            sop["designations_applicable"] = []
        if "requires_daily_checklist" not in sop:
            sop["requires_daily_checklist"] = False
    
    return sops

@api_router.get("/sops/with-daily-checklist")
async def get_sops_with_daily_checklist_route():
    """Get all SOPs that have daily checklist enabled (for HR to manage)"""
    sops = await db.sops.find(
        {"requires_daily_checklist": True},
        {"_id": 0, "sop_code": 1, "title": 1, "category": 1, "roles_applicable": 1}
    ).to_list(100)
    return sops

@api_router.get("/sops/assignment-matrix")
async def get_sop_assignment_matrix():
    """Get SOP assignment matrix data for HR admin view"""
    # Get all SOPs
    sops = await db.sops.find({}, {"_id": 0}).to_list(1000)
    
    # Get all designations
    custom_designations = await db.designations.find().to_list(100)
    custom_names = [d["name"] for d in custom_designations]
    all_designations = list(set(DESIGNATIONS + custom_names))
    all_designations.sort()
    
    # Get all employees for individual assignment dropdown
    employees = await db.users.find(
        {}, 
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "role": 1}
    ).to_list(500)
    
    roles = ["employee", "manager", "director", "hr", "coo", "hod", "chairman"]
    
    return {
        "sops": sops,
        "designations": all_designations,
        "employees": employees,
        "roles": roles,
        "seniority_options": ["all", "senior", "junior"]
    }

class SOPAssignmentUpdate(BaseModel):
    designations_applicable: Optional[List[str]] = None
    assigned_employees: Optional[List[str]] = None
    roles_applicable: Optional[List[str]] = None
    seniority_filter: Optional[str] = None

@api_router.put("/sops/{sop_code}/assignments")
async def update_sop_assignments(sop_code: str, assignments: SOPAssignmentUpdate):
    """Update SOP assignments (designations, individual employees, roles)"""
    # Find the SOP
    existing = await db.sops.find_one({"sop_code": sop_code})
    if not existing:
        raise HTTPException(status_code=404, detail="SOP not found")
    
    # Build update dict with only provided fields
    update_data = {"updated_at": datetime.utcnow()}
    
    if assignments.designations_applicable is not None:
        update_data["designations_applicable"] = assignments.designations_applicable
    
    if assignments.assigned_employees is not None:
        update_data["assigned_employees"] = assignments.assigned_employees
    
    if assignments.roles_applicable is not None:
        update_data["roles_applicable"] = assignments.roles_applicable
    
    if assignments.seniority_filter is not None:
        update_data["seniority_filter"] = assignments.seniority_filter
    
    # Update the SOP
    await db.sops.update_one(
        {"sop_code": sop_code},
        {"$set": update_data}
    )
    
    # Get updated SOP
    updated_sop = await db.sops.find_one({"sop_code": sop_code}, {"_id": 0})
    
    return {
        "success": True,
        "message": "SOP assignments updated successfully",
        "sop": updated_sop
    }

@api_router.get("/sops/for-employee/{employee_id}")
async def get_sops_for_employee(employee_id: str):
    """Get all SOPs applicable to a specific employee based on role, designation, or individual assignment"""
    # Get employee info
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    user_role = employee.get("role", "employee")
    user_designation = employee.get("designation", "")
    
    # Check seniority (Senior, Junior, etc.)
    is_senior = "senior" in user_designation.lower()
    
    # Build query: SOPs where user matches ANY of these criteria:
    # 1. Role is in roles_applicable
    # 2. Designation is in designations_applicable  
    # 3. Employee ID is in assigned_employees (individual assignment)
    query = {
        "status": "active",
        "$or": [
            {"roles_applicable": {"$in": [user_role, "all"]}},
            {"designations_applicable": user_designation},
            {"assigned_employees": employee_id}
        ]
    }
    
    sops = await db.sops.find(query, {"_id": 0}).to_list(1000)
    
    # Filter by seniority if specified in SOP
    filtered_sops = []
    for sop in sops:
        seniority_filter = sop.get("seniority_filter", "all")
        if seniority_filter == "all":
            filtered_sops.append(sop)
        elif seniority_filter == "senior" and is_senior:
            filtered_sops.append(sop)
        elif seniority_filter == "junior" and not is_senior:
            filtered_sops.append(sop)
    
    return {
        "employee_id": employee_id,
        "employee_name": employee.get("name", ""),
        "role": user_role,
        "designation": user_designation,
        "total_sops": len(filtered_sops),
        "sops": filtered_sops
    }

@api_router.get("/sops/{sop_code}")
async def get_sop_by_code(sop_code: str):
    """Get a specific SOP by code"""
    sop = await db.sops.find_one({"sop_code": sop_code}, {"_id": 0})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")
    return sop

@api_router.post("/sops")
async def create_sop(sop: SOPCreate):
    """Create a new SOP (HR/Admin only)"""
    # Check if SOP code already exists
    existing = await db.sops.find_one({"sop_code": sop.sop_code})
    if existing:
        raise HTTPException(status_code=400, detail="SOP code already exists")
    
    sop_data = sop.dict()
    sop_data["created_at"] = datetime.utcnow()
    sop_data["updated_at"] = datetime.utcnow()
    
    await db.sops.insert_one(sop_data)
    
    return {**sop_data, "_id": None}

@api_router.put("/sops/{sop_code}")
async def update_sop(sop_code: str, sop: SOPUpdate):
    """Update an existing SOP"""
    existing = await db.sops.find_one({"sop_code": sop_code})
    if not existing:
        raise HTTPException(status_code=404, detail="SOP not found")
    
    update_data = {k: v for k, v in sop.dict().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()
    
    await db.sops.update_one(
        {"sop_code": sop_code},
        {"$set": update_data}
    )
    
    updated = await db.sops.find_one({"sop_code": sop_code}, {"_id": 0})
    return updated

@api_router.delete("/sops/{sop_code}")
async def delete_sop(sop_code: str):
    """Delete an SOP"""
    result = await db.sops.delete_one({"sop_code": sop_code})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="SOP not found")
    return {"message": "SOP deleted successfully"}

# ============ SOP Approval Workflow APIs ============

@api_router.post("/sops/submit-for-approval")
async def submit_sop_for_approval(data: SOPSubmitForApproval):
    """Submit an SOP for approval - HR sends to COO/Chairman/Director"""
    # Validate SOP exists
    sop = await db.sops.find_one({"sop_code": data.sop_code})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")
    
    # Validate approver exists and has right role
    approver = await db.users.find_one({"employee_id": data.approver_id})
    if not approver:
        raise HTTPException(status_code=404, detail="Approver not found")
    if approver.get("role") not in ["coo", "chairman", "director"]:
        raise HTTPException(status_code=400, detail="Approver must be COO, Chairman, or Director")
    
    # Update SOP status
    await db.sops.update_one(
        {"sop_code": data.sop_code},
        {"$set": {
            "status": "pending_approval",
            "approver_id": data.approver_id,
            "submitted_by": data.submitted_by,
            "submitted_at": datetime.utcnow(),
            "submitted_for_approval": True,
            "updated_at": datetime.utcnow()
        }}
    )
    
    # Create notification for approver
    await db.notifications.insert_one({
        "employee_id": data.approver_id,
        "type": "sop_approval_request",
        "title": "SOP Approval Required",
        "message": f"SOP '{sop.get('title')}' ({data.sop_code}) requires your approval",
        "data": {"sop_code": data.sop_code},
        "read": False,
        "created_at": datetime.utcnow()
    })
    
    return {"message": "SOP submitted for approval", "approver_id": data.approver_id}

@api_router.post("/sops/approval-action")
async def process_sop_approval(data: SOPApprovalAction):
    """Approve or reject an SOP"""
    # Validate SOP exists
    sop = await db.sops.find_one({"sop_code": data.sop_code})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")
    
    # Validate this is the assigned approver
    if sop.get("approver_id") != data.approver_id:
        raise HTTPException(status_code=403, detail="You are not the assigned approver for this SOP")
    
    if sop.get("status") != "pending_approval":
        raise HTTPException(status_code=400, detail="SOP is not pending approval")
    
    if data.action == "approve":
        new_status = "active"
        update_data = {
            "status": new_status,
            "approved_at": datetime.utcnow(),
            "approved_by": data.approver_id,
            "approval_comments": data.comments,
            "updated_at": datetime.utcnow()
        }
        message = f"SOP '{sop.get('title')}' has been approved"
    elif data.action == "reject":
        new_status = "rejected"
        update_data = {
            "status": new_status,
            "rejected_at": datetime.utcnow(),
            "rejected_by": data.approver_id,
            "rejection_reason": data.comments,
            "updated_at": datetime.utcnow()
        }
        message = f"SOP '{sop.get('title')}' has been rejected"
    else:
        raise HTTPException(status_code=400, detail="Invalid action. Use 'approve' or 'reject'")
    
    await db.sops.update_one(
        {"sop_code": data.sop_code},
        {"$set": update_data}
    )
    
    # Notify the creator
    if sop.get("created_by") or sop.get("submitted_by"):
        notify_id = sop.get("created_by") or sop.get("submitted_by")
        await db.notifications.insert_one({
            "employee_id": notify_id,
            "type": "sop_approval_result",
            "title": f"SOP {data.action.capitalize()}d",
            "message": message + (f". Reason: {data.comments}" if data.comments and data.action == "reject" else ""),
            "data": {"sop_code": data.sop_code, "action": data.action},
            "read": False,
            "created_at": datetime.utcnow()
        })
    
    return {"message": message, "status": new_status}

@api_router.get("/sops/pending-approvals/{approver_id}")
async def get_pending_sop_approvals(approver_id: str):
    """Get all SOPs pending approval for a specific approver"""
    pending = await db.sops.find(
        {"approver_id": approver_id, "status": "pending_approval"},
        {"_id": 0}
    ).to_list(100)
    return pending

@api_router.get("/sops/my-drafts/{creator_id}")
async def get_my_draft_sops(creator_id: str):
    """Get all draft/rejected SOPs created by a specific user"""
    drafts = await db.sops.find(
        {
            "$or": [
                {"created_by": creator_id},
                {"submitted_by": creator_id}
            ],
            "status": {"$in": ["draft", "rejected"]}
        },
        {"_id": 0}
    ).to_list(100)
    return drafts

@api_router.post("/sops/acknowledge")
async def acknowledge_sop(data: SOPAcknowledge):
    """Mark an SOP as acknowledged by an employee"""
    ack_data = {
        "employee_id": data.employee_id,
        "sop_code": data.sop_code,
        "acknowledged_at": datetime.utcnow()
    }
    
    # Upsert acknowledgment
    await db.sop_acknowledgments.update_one(
        {"employee_id": data.employee_id, "sop_code": data.sop_code},
        {"$set": ack_data},
        upsert=True
    )
    
    return {"message": "SOP acknowledged successfully"}

@api_router.get("/sops/{sop_code}/acknowledgment-report")
async def get_sop_acknowledgment_report(sop_code: str):
    """Get acknowledgment report for a specific SOP - who acknowledged and who's pending"""
    # Get the SOP
    sop = await db.sops.find_one({"sop_code": sop_code}, {"_id": 0})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")
    
    # Get all users who should acknowledge this SOP (based on roles_applicable)
    roles_applicable = sop.get("roles_applicable", [])
    
    # Get all users with these roles
    applicable_users = await db.users.find(
        {"role": {"$in": roles_applicable}},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1}
    ).to_list(1000)
    
    # Get all acknowledgments for this SOP
    acknowledgments = await db.sop_acknowledgments.find(
        {"sop_code": sop_code},
        {"_id": 0, "employee_id": 1, "acknowledged_at": 1}
    ).to_list(1000)
    
    ack_map = {ack["employee_id"]: ack["acknowledged_at"] for ack in acknowledgments}
    
    # Build the report
    acknowledged_users = []
    pending_users = []
    
    for user in applicable_users:
        emp_id = user["employee_id"]
        if emp_id in ack_map:
            acknowledged_users.append({
                "employee_id": emp_id,
                "name": user.get("name", emp_id),
                "role": user.get("role", ""),
                "branch_id": user.get("branch_id"),
                "acknowledged_at": ack_map[emp_id].isoformat() if ack_map[emp_id] else None
            })
        else:
            pending_users.append({
                "employee_id": emp_id,
                "name": user.get("name", emp_id),
                "role": user.get("role", ""),
                "branch_id": user.get("branch_id")
            })
    
    total = len(applicable_users)
    acknowledged_count = len(acknowledged_users)
    
    return {
        "sop_code": sop_code,
        "sop_title": sop.get("title", ""),
        "total_applicable": total,
        "acknowledged_count": acknowledged_count,
        "pending_count": total - acknowledged_count,
        "completion_percentage": round((acknowledged_count / total * 100) if total > 0 else 0),
        "acknowledged_users": acknowledged_users,
        "pending_users": pending_users
    }

@api_router.get("/sops/acknowledgments/{employee_id}")
async def get_employee_acknowledgments(employee_id: str):
    """Get all SOP acknowledgments for an employee"""
    acks = await db.sop_acknowledgments.find(
        {"employee_id": employee_id},
        {"_id": 0}
    ).to_list(1000)
    return acks

@api_router.get("/sops/completion-status/{employee_id}")
async def get_sop_completion_status(employee_id: str):
    """Get SOP completion status for an employee's dashboard"""
    # Get employee info to determine their role
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    user_role = employee.get("role", "employee")
    
    # Get all active SOPs applicable to this user's role
    applicable_sops = await db.sops.find(
        {
            "status": "active",
            "roles_applicable": {"$in": [user_role, "all"]}
        },
        {"_id": 0, "sop_code": 1, "title": 1, "category": 1}
    ).to_list(1000)
    
    # Get employee's acknowledgments
    acks = await db.sop_acknowledgments.find(
        {"employee_id": employee_id},
        {"_id": 0, "sop_code": 1, "acknowledged_at": 1}
    ).to_list(1000)
    acknowledged_codes = {ack["sop_code"] for ack in acks}
    
    # Calculate stats
    total_applicable = len(applicable_sops)
    total_acknowledged = len([sop for sop in applicable_sops if sop["sop_code"] in acknowledged_codes])
    pending = total_applicable - total_acknowledged
    
    # Get pending SOPs details (limit to 5 for dashboard)
    pending_sops = [
        {"sop_code": sop["sop_code"], "title": sop["title"], "category": sop["category"]}
        for sop in applicable_sops 
        if sop["sop_code"] not in acknowledged_codes
    ][:5]
    
    completion_percentage = round((total_acknowledged / total_applicable * 100) if total_applicable > 0 else 0)
    
    return {
        "total_applicable": total_applicable,
        "total_acknowledged": total_acknowledged,
        "pending": pending,
        "completion_percentage": completion_percentage,
        "pending_sops": pending_sops,
        "is_complete": pending == 0 and total_applicable > 0
    }

@api_router.get("/sops/stats/dashboard")
async def get_sop_dashboard_stats():
    """Get SOP dashboard statistics for admin"""
    total_sops = await db.sops.count_documents({})
    active_sops = await db.sops.count_documents({"status": "active"})
    
    # SOPs by category
    pipeline = [
        {"$group": {"_id": "$category", "count": {"$sum": 1}}}
    ]
    by_category = await db.sops.aggregate(pipeline).to_list(100)
    
    # Total acknowledgments
    total_acks = await db.sop_acknowledgments.count_documents({})
    
    return {
        "total_sops": total_sops,
        "active_sops": active_sops,
        "total_acknowledgments": total_acks,
        "by_category": {item["_id"]: item["count"] for item in by_category}
    }


# ==================== DAILY SOP TASKS SYSTEM ====================

@api_router.get("/sops/daily-tasks/{employee_id}")
async def get_daily_tasks(employee_id: str):
    """Get today's daily tasks for an employee based on acknowledged SOPs with daily checklist enabled.
    Tasks reset daily at 2 AM UAE time (UTC+4).
    """
    # Get employee info
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "branch_id": 1})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    user_role = employee.get("role", "employee")
    
    # Calculate UAE "business day" start (2 AM UAE = 10 PM UTC previous day)
    # UAE is UTC+4, so 2 AM UAE = 22:00 UTC previous day
    now_utc = datetime.utcnow()
    uae_hour = (now_utc.hour + 4) % 24  # Approximate UAE hour
    
    # If it's before 2 AM UAE (before 22:00 UTC if same day, or anytime after midnight UTC)
    # we consider it still "yesterday's" business day
    if now_utc.hour < 22:  # Before 10 PM UTC (2 AM UAE next day)
        # Same calendar day, reset at 10 PM UTC previous day
        today_reset = now_utc.replace(hour=22, minute=0, second=0, microsecond=0) - timedelta(days=1)
    else:
        # After 10 PM UTC, new business day
        today_reset = now_utc.replace(hour=22, minute=0, second=0, microsecond=0)
    
    # Get SOPs that:
    # 1. Have daily checklist enabled
    # 2. Are active
    # 3. Are applicable to this user's role
    # 4. User has acknowledged
    acknowledged_sops = await db.sop_acknowledgments.find(
        {"employee_id": employee_id},
        {"_id": 0, "sop_code": 1}
    ).to_list(1000)
    acknowledged_codes = [ack["sop_code"] for ack in acknowledged_sops]
    
    daily_sops = await db.sops.find(
        {
            "sop_code": {"$in": acknowledged_codes},
            "status": "active",
            "requires_daily_checklist": True,
            "roles_applicable": {"$in": [user_role, "all"]}
        },
        {"_id": 0}
    ).to_list(100)
    
    # Get today's completions for this employee (since 2 AM UAE reset)
    completions = await db.sop_daily_completions.find(
        {
            "employee_id": employee_id,
            "completed_date": {"$gte": today_reset}
        },
        {"_id": 0}
    ).to_list(1000)
    
    completion_keys = {f"{c['sop_code']}_{c['step_no']}" for c in completions}
    
    # Build task list
    tasks = []
    for sop in daily_sops:
        for step in sop.get("steps", []):
            task_key = f"{sop['sop_code']}_{step['step_no']}"
            completion = next((c for c in completions if f"{c['sop_code']}_{c['step_no']}" == task_key), None)
            tasks.append({
                "sop_code": sop["sop_code"],
                "sop_title": sop["title"],
                "step_no": step["step_no"],
                "step_title": step["step_title"],
                "step_description": step["step_description"],
                "is_completed": task_key in completion_keys,
                "completed_at": completion["completed_at"].isoformat() if completion else None,
                "completed_by": completion["employee_id"] if completion else None,
                "notes": completion.get("notes") if completion else None
            })
    
    return {
        "date": today_reset.isoformat(),
        "reset_time": "2:00 AM UAE",
        "employee_id": employee_id,
        "tasks": tasks,
        "total_tasks": len(tasks),
        "completed_tasks": len([t for t in tasks if t["is_completed"]])
    }

@api_router.post("/sops/daily-tasks/complete")
async def complete_daily_task(data: DailyTaskComplete):
    """Mark a daily task as complete"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Check if already completed today
    existing = await db.sop_daily_completions.find_one({
        "employee_id": data.employee_id,
        "sop_code": data.sop_code,
        "step_no": data.step_no,
        "completed_date": {"$gte": today}
    })
    
    if existing:
        return {"message": "Task already completed today", "already_completed": True}
    
    # Record completion
    completion = {
        "employee_id": data.employee_id,
        "sop_code": data.sop_code,
        "step_no": data.step_no,
        "notes": data.notes,
        "completed_at": datetime.utcnow(),
        "completed_date": today
    }
    await db.sop_daily_completions.insert_one(completion)
    
    return {"message": "Task completed successfully", "completed_at": completion["completed_at"].isoformat()}

@api_router.delete("/sops/daily-tasks/uncomplete")
async def uncomplete_daily_task(employee_id: str, sop_code: str, step_no: int):
    """Undo a daily task completion (uncheck)"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    result = await db.sop_daily_completions.delete_one({
        "employee_id": employee_id,
        "sop_code": sop_code,
        "step_no": step_no,
        "completed_date": {"$gte": today}
    })
    
    if result.deleted_count == 0:
        return {"message": "Task was not completed", "was_completed": False}
    
    return {"message": "Task uncompleted successfully"}

@api_router.get("/sops/daily-tasks/stats/{employee_id}")
async def get_daily_task_stats(employee_id: str):
    """Get today's task completion stats for dashboard pie chart"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Get employee info
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not employee:
        return {"total_tasks": 0, "completed_tasks": 0, "completion_percentage": 0}
    
    user_role = employee.get("role", "employee")
    
    # Get acknowledged SOPs with daily checklist
    acknowledged_sops = await db.sop_acknowledgments.find(
        {"employee_id": employee_id},
        {"_id": 0, "sop_code": 1}
    ).to_list(1000)
    acknowledged_codes = [ack["sop_code"] for ack in acknowledged_sops]
    
    daily_sops = await db.sops.find(
        {
            "sop_code": {"$in": acknowledged_codes},
            "status": "active",
            "requires_daily_checklist": True,
            "roles_applicable": {"$in": [user_role, "all"]}
        },
        {"_id": 0, "sop_code": 1, "steps": 1}
    ).to_list(100)
    
    # Count total tasks
    total_tasks = sum(len(sop.get("steps", [])) for sop in daily_sops)
    
    # Count today's completions
    completed_tasks = await db.sop_daily_completions.count_documents({
        "employee_id": employee_id,
        "completed_date": {"$gte": today}
    })
    
    completion_percentage = round((completed_tasks / total_tasks * 100) if total_tasks > 0 else 0)
    
    return {
        "date": today.isoformat(),
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "pending_tasks": total_tasks - completed_tasks,
        "completion_percentage": completion_percentage,
        "is_complete": completed_tasks >= total_tasks and total_tasks > 0
    }

@api_router.get("/sops/daily-tasks/report")
async def get_daily_tasks_report(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    employee_id: Optional[str] = None,
    branch_id: Optional[str] = None
):
    """Get daily tasks completion report for HR/Admin - monthly view"""
    # Default to current month if no dates provided
    if not start_date:
        today = datetime.utcnow()
        start_date = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    if not end_date:
        today = datetime.utcnow()
        # Last day of current month
        next_month = today.replace(day=28) + timedelta(days=4)
        end_date = (next_month - timedelta(days=next_month.day)).replace(hour=23, minute=59, second=59).isoformat()
    
    start = datetime.fromisoformat(start_date.replace('Z', '+00:00').replace('+00:00', ''))
    end = datetime.fromisoformat(end_date.replace('Z', '+00:00').replace('+00:00', ''))
    
    # Build query for completions
    query = {
        "completed_date": {"$gte": start, "$lte": end}
    }
    if employee_id:
        query["employee_id"] = employee_id
    
    # Get all completions in date range
    completions = await db.sop_daily_completions.find(query, {"_id": 0}).to_list(10000)
    
    # Get users for filtering by branch
    users_query = {}
    if branch_id:
        users_query["branch_id"] = branch_id
    users = await db.users.find(users_query, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1}).to_list(1000)
    user_map = {u["employee_id"]: u for u in users}
    
    if branch_id:
        valid_employees = set(user_map.keys())
        completions = [c for c in completions if c["employee_id"] in valid_employees]
    
    # Aggregate by date and employee
    daily_stats = {}
    for comp in completions:
        date_key = comp["completed_date"].strftime("%Y-%m-%d")
        emp_id = comp["employee_id"]
        
        if date_key not in daily_stats:
            daily_stats[date_key] = {}
        if emp_id not in daily_stats[date_key]:
            daily_stats[date_key][emp_id] = {"completed": 0, "user": user_map.get(emp_id, {"name": emp_id})}
        
        daily_stats[date_key][emp_id]["completed"] += 1
    
    # Format report
    report = []
    for date_key in sorted(daily_stats.keys(), reverse=True):
        day_data = {
            "date": date_key,
            "employees": []
        }
        for emp_id, data in daily_stats[date_key].items():
            day_data["employees"].append({
                "employee_id": emp_id,
                "name": data["user"].get("name", emp_id),
                "role": data["user"].get("role", ""),
                "branch_id": data["user"].get("branch_id", ""),
                "tasks_completed": data["completed"]
            })
        report.append(day_data)
    
    return {
        "start_date": start_date,
        "end_date": end_date,
        "total_completions": len(completions),
        "report": report
    }

@api_router.put("/sops/{sop_code}/toggle-daily-checklist")
async def toggle_daily_checklist(sop_code: str, enable: bool = True):
    """Enable or disable daily checklist for an SOP (HR/Admin only)"""
    result = await db.sops.update_one(
        {"sop_code": sop_code},
        {"$set": {"requires_daily_checklist": enable, "updated_at": datetime.utcnow()}}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="SOP not found")
    
    return {"message": f"Daily checklist {'enabled' if enable else 'disabled'} for {sop_code}"}


# ==================== AI-POWERED PDF TO SOP ====================

@api_router.post("/sops/generate-from-pdf")
async def generate_sop_from_pdf(
    file: UploadFile = File(...),
    category: str = "store_operations",
    department: str = "Operations",
    created_by: str = "HR001"
):
    """
    Upload a PDF document and generate an SOP using AI.
    The AI will extract and structure the content into a proper SOP format.
    """
    import pdfplumber
    import io
    from openai import OpenAI
    
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")
    
    # Read PDF content
    try:
        content = await file.read()
        pdf_file = io.BytesIO(content)
        
        # Extract text from PDF
        text_content = ""
        with pdfplumber.open(pdf_file) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_content += page_text + "\n\n"
        
        if not text_content.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from PDF. The file may be image-based or empty.")
        
        # Limit text length to avoid token limits
        if len(text_content) > 12000:
            text_content = text_content[:12000] + "\n\n[Content truncated due to length...]"
        
    except Exception as e:
        logging.error(f"PDF extraction error: {str(e)}")
        raise HTTPException(status_code=400, detail=f"Error reading PDF: {str(e)}")
    
    # Use Emergent AI integration or fallback
    try:
        # First try emergentintegrations (works in Emergent environment)
        if EMERGENT_AVAILABLE and LlmChat is not None:
            chat = LlmChat(
                api_key=EMERGENT_LLM_KEY,
                session_id=f"sop_gen_{uuid.uuid4()}",
                system_message="You are an expert at creating Standard Operating Procedures (SOPs). Respond ONLY with valid JSON, no markdown, no explanation."
            ).with_model("openai", "gpt-4o-mini")
            
            prompt = f"""Analyze the following document content and create a structured SOP.

DOCUMENT CONTENT:
{text_content}

Create a JSON response with this exact structure:
{{
    "title": "Clear, concise title for the SOP",
    "description": "Brief description of the procedure (2-3 sentences)",
    "steps": [
        {{"step_no": 1, "step_title": "Step title", "step_description": "Detailed description of this step"}},
        {{"step_no": 2, "step_title": "Step title", "step_description": "Detailed description of this step"}}
    ],
    "suggested_roles": ["employee", "manager"],
    "key_points": ["Important point 1", "Important point 2"],
    "estimated_time": "15 minutes"
}}

Guidelines:
- Create 3-10 clear, actionable steps
- Each step should be specific and measurable
- Use professional language
- Suggest appropriate roles (employee, manager, director, hr)

Respond with ONLY the JSON object, nothing else."""

            user_message = UserMessage(text=prompt)
            ai_response = await chat.send_message(user_message)
        else:
            # Fallback: Return extracted text for manual SOP creation
            return {
                "success": False,
                "message": "AI service not available in this environment. Text extracted for manual SOP creation.",
                "extracted_text": text_content,
                "sop_draft": None
            }
        
        # Parse AI response
        import json
        
        # Clean the response - remove any markdown formatting
        clean_response = ai_response
        if clean_response.startswith("```json"):
            clean_response = clean_response[7:]
        if clean_response.startswith("```"):
            clean_response = clean_response[3:]
        if clean_response.endswith("```"):
            clean_response = clean_response[:-3]
        clean_response = clean_response.strip()
        
        try:
            sop_data = json.loads(clean_response)
        except json.JSONDecodeError as e:
            logging.error(f"JSON parse error: {str(e)}, Response: {clean_response[:500]}")
            return {
                "success": False,
                "message": "AI generated invalid format. Please try again.",
                "extracted_text": text_content[:2000],
                "ai_response": clean_response[:1000],
                "sop_draft": None
            }
        
        # Generate SOP code
        category_prefix = {
            "store_operations": "STORE",
            "sales": "SALES",
            "inventory": "INV",
            "security": "SEC",
            "finance": "FIN",
            "hr": "HR",
            "customer_service": "CUST"
        }.get(category, "GEN")
        
        sop_code = f"SOP-{category_prefix}-{uuid.uuid4().hex[:4].upper()}"
        
        # Create SOP draft
        sop_draft = {
            "sop_code": sop_code,
            "title": sop_data.get("title", "Untitled SOP"),
            "category": category,
            "department": department,
            "country_scope": "Global",
            "description": sop_data.get("description", ""),
            "steps": sop_data.get("steps", []),
            "roles_applicable": sop_data.get("suggested_roles", ["employee", "manager"]),
            "status": "draft",
            "version": "1.0",
            "requires_daily_checklist": False,
            "created_by": created_by,
            "generated_from_pdf": file.filename,
            "key_points": sop_data.get("key_points", []),
            "estimated_time": sop_data.get("estimated_time", "")
        }
        
        return {
            "success": True,
            "message": "SOP generated successfully from PDF",
            "sop_draft": sop_draft,
            "extracted_text_preview": text_content[:500] + "..." if len(text_content) > 500 else text_content
        }
        
    except Exception as e:
        logging.error(f"AI processing error: {str(e)}")
        return {
            "success": False,
            "message": f"AI processing error: {str(e)}",
            "extracted_text": text_content[:2000],
            "sop_draft": None
        }

@api_router.post("/sops/save-generated")
async def save_generated_sop(sop_data: dict):
    """Save an AI-generated SOP draft to the database"""
    # Validate required fields
    required_fields = ["sop_code", "title", "category", "department", "description", "steps"]
    for field in required_fields:
        if field not in sop_data:
            raise HTTPException(status_code=400, detail=f"Missing required field: {field}")
    
    # Check if SOP code already exists
    existing = await db.sops.find_one({"sop_code": sop_data["sop_code"]})
    if existing:
        # Generate new code
        sop_data["sop_code"] = f"{sop_data['sop_code']}-{uuid.uuid4().hex[:4].upper()}"
    
    # Add metadata
    sop_data["created_at"] = datetime.utcnow()
    sop_data["updated_at"] = datetime.utcnow()
    
    # Remove extra fields not in SOP schema
    sop_data.pop("key_points", None)
    sop_data.pop("estimated_time", None)
    sop_data.pop("generated_from_pdf", None)
    
    # Insert into database
    await db.sops.insert_one(sop_data)
    sop_data.pop("_id", None)
    
    return {
        "success": True,
        "message": "SOP saved successfully",
        "sop": sop_data
    }


# ==================== MANUAL TASK MANAGEMENT ====================

@api_router.post("/tasks")
async def create_task(task: TaskCreate):
    """Create a new task and assign to employees (Manager/HR only)"""
    import uuid
    
    task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
    
    task_data = {
        "task_id": task_id,
        "title": task.title,
        "description": task.description,
        "assigned_to": task.assigned_to,
        "assigned_by": task.assigned_by,
        "due_date": task.due_date,
        "priority": task.priority,
        "category": task.category,
        "is_recurring": task.is_recurring,
        "recurrence_pattern": task.recurrence_pattern,
        "branch_id": task.branch_id,
        "status": "pending",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "completions": []  # Track who completed and when
    }
    
    await db.tasks.insert_one(task_data)
    task_data["_id"] = None
    
    return task_data

@api_router.get("/tasks/my-tasks/{employee_id}")
async def get_my_tasks(employee_id: str, include_completed: bool = False):
    """Get all tasks assigned to an employee"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    query = {"assigned_to": employee_id}
    if not include_completed:
        query["status"] = {"$in": ["pending", "in_progress"]}
    
    tasks = await db.tasks.find(query, {"_id": 0}).to_list(100)
    
    # Check if employee has completed each task today (for recurring)
    for task in tasks:
        task["is_completed_today"] = any(
            c["employee_id"] == employee_id and 
            datetime.fromisoformat(c["completed_at"].replace('Z', '')) >= today
            for c in task.get("completions", [])
            if isinstance(c.get("completed_at"), str)
        ) if task.get("is_recurring") else task.get("status") == "completed"
        
        # Get completion info for this employee
        my_completion = next(
            (c for c in task.get("completions", []) if c["employee_id"] == employee_id),
            None
        )
        task["my_completion"] = my_completion
    
    return tasks

@api_router.get("/tasks/assigned-by/{manager_id}")
async def get_tasks_assigned_by(manager_id: str):
    """Get all tasks assigned by a manager"""
    tasks = await db.tasks.find(
        {"assigned_by": manager_id},
        {"_id": 0}
    ).to_list(100)
    return tasks

@api_router.get("/tasks/{task_id}")
async def get_task(task_id: str):
    """Get a specific task by ID"""
    task = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task

@api_router.put("/tasks/{task_id}")
async def update_task(task_id: str, task: TaskUpdate):
    """Update a task"""
    update_data = {k: v for k, v in task.dict().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()
    
    result = await db.tasks.update_one(
        {"task_id": task_id},
        {"$set": update_data}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    
    updated = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    return updated

@api_router.post("/tasks/{task_id}/complete")
async def complete_task(task_id: str, data: TaskCompleteRequest):
    """Mark a task as complete by an employee"""
    task = await db.tasks.find_one({"task_id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    if data.employee_id not in task.get("assigned_to", []):
        raise HTTPException(status_code=403, detail="Task not assigned to this employee")
    
    completion = {
        "employee_id": data.employee_id,
        "completed_at": datetime.utcnow().isoformat(),
        "notes": data.notes
    }
    
    # For recurring tasks, add to completions array
    # For one-time tasks, mark as completed
    if task.get("is_recurring"):
        await db.tasks.update_one(
            {"task_id": task_id},
            {
                "$push": {"completions": completion},
                "$set": {"updated_at": datetime.utcnow()}
            }
        )
    else:
        # Check if all assigned employees have completed
        existing_completions = task.get("completions", [])
        completed_by = {c["employee_id"] for c in existing_completions}
        completed_by.add(data.employee_id)
        
        all_completed = len(completed_by) >= len(task.get("assigned_to", []))
        
        await db.tasks.update_one(
            {"task_id": task_id},
            {
                "$push": {"completions": completion},
                "$set": {
                    "status": "completed" if all_completed else "in_progress",
                    "updated_at": datetime.utcnow()
                }
            }
        )
    
    return {"message": "Task completed successfully", "completed_at": completion["completed_at"]}

@api_router.delete("/tasks/{task_id}")
async def delete_task(task_id: str):
    """Delete a task"""
    result = await db.tasks.delete_one({"task_id": task_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted successfully"}

@api_router.get("/tasks/unified/{employee_id}")
async def get_unified_tasks(employee_id: str):
    """Get all tasks for an employee - both SOP daily tasks and manual tasks"""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Get employee info
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not employee:
        return {"sop_tasks": [], "manual_tasks": [], "stats": {"total": 0, "completed": 0, "percentage": 0}}
    
    user_role = employee.get("role", "employee")
    
    # ===== SOP DAILY TASKS =====
    acknowledged_sops = await db.sop_acknowledgments.find(
        {"employee_id": employee_id},
        {"_id": 0, "sop_code": 1}
    ).to_list(1000)
    acknowledged_codes = [ack["sop_code"] for ack in acknowledged_sops]
    
    daily_sops = await db.sops.find(
        {
            "sop_code": {"$in": acknowledged_codes},
            "status": "active",
            "requires_daily_checklist": True,
            "roles_applicable": {"$in": [user_role, "all"]}
        },
        {"_id": 0}
    ).to_list(100)
    
    # Get today's SOP completions
    sop_completions = await db.sop_daily_completions.find(
        {"employee_id": employee_id, "completed_date": {"$gte": today}},
        {"_id": 0}
    ).to_list(1000)
    sop_completion_keys = {f"{c['sop_code']}_{c['step_no']}" for c in sop_completions}
    
    sop_tasks = []
    for sop in daily_sops:
        for step in sop.get("steps", []):
            task_key = f"{sop['sop_code']}_{step['step_no']}"
            completion = next((c for c in sop_completions if f"{c['sop_code']}_{c['step_no']}" == task_key), None)
            sop_tasks.append({
                "type": "sop",
                "sop_code": sop["sop_code"],
                "sop_title": sop["title"],
                "step_no": step["step_no"],
                "title": step["step_title"],
                "description": step["step_description"],
                "is_completed": task_key in sop_completion_keys,
                "completed_at": completion["completed_at"].isoformat() if completion else None,
                "priority": "medium",
                "category": sop.get("category", "store_operations")
            })
    
    # ===== MANUAL TASKS =====
    manual_tasks_raw = await db.tasks.find(
        {"assigned_to": employee_id, "status": {"$in": ["pending", "in_progress"]}},
        {"_id": 0}
    ).to_list(100)
    
    manual_tasks = []
    for task in manual_tasks_raw:
        # Check if completed today for recurring, or overall completion
        is_completed = False
        completed_at = None
        
        if task.get("is_recurring"):
            for c in task.get("completions", []):
                if c["employee_id"] == employee_id:
                    try:
                        comp_date = datetime.fromisoformat(c["completed_at"].replace('Z', ''))
                        if comp_date >= today:
                            is_completed = True
                            completed_at = c["completed_at"]
                            break
                    except:
                        pass
        else:
            my_completion = next(
                (c for c in task.get("completions", []) if c["employee_id"] == employee_id),
                None
            )
            if my_completion:
                is_completed = True
                completed_at = my_completion.get("completed_at")
        
        manual_tasks.append({
            "type": "manual",
            "task_id": task["task_id"],
            "title": task["title"],
            "description": task.get("description"),
            "is_completed": is_completed,
            "completed_at": completed_at,
            "due_date": task.get("due_date"),
            "priority": task.get("priority", "medium"),
            "category": task.get("category", "general"),
            "assigned_by": task.get("assigned_by"),
            "is_recurring": task.get("is_recurring", False)
        })
    
    # ===== STATS =====
    total_sop = len(sop_tasks)
    completed_sop = len([t for t in sop_tasks if t["is_completed"]])
    total_manual = len(manual_tasks)
    completed_manual = len([t for t in manual_tasks if t["is_completed"]])
    
    total = total_sop + total_manual
    completed = completed_sop + completed_manual
    percentage = round((completed / total * 100) if total > 0 else 0)
    
    return {
        "sop_tasks": sop_tasks,
        "manual_tasks": manual_tasks,
        "stats": {
            "total": total,
            "completed": completed,
            "pending": total - completed,
            "percentage": percentage,
            "sop_total": total_sop,
            "sop_completed": completed_sop,
            "manual_total": total_manual,
            "manual_completed": completed_manual
        }
    }


# Serve the web portal
@api_router.get("/portal", response_class=HTMLResponse)
async def serve_portal():
    """Serve the data management web portal"""
    with open(os.path.join(os.path.dirname(__file__), "static", "portal.html"), "r") as f:
        return HTMLResponse(content=f.read())


# ==================== SUPPORT TICKETS MODULE ====================

# Ticket Categories and Types
TICKET_CATEGORIES = {
    "it_hardware": {
        "name": "IT & Hardware",
        "icon": "hardware-chip-outline",
        "color": "#2196F3",
        "description": "POS, Network, Printers, ERP, Software issues",
        "routes_to": "it",
        "types": [
            {"code": "ITH001", "name": "POS not starting", "priority": "critical", "sla_hours": 2},
            {"code": "ITH002", "name": "POS login/slowdown issue", "priority": "high", "sla_hours": 6},
            {"code": "ITH003", "name": "Invoice/Receipt printing error", "priority": "high", "sla_hours": 6},
            {"code": "ITH004", "name": "Barcode scanner failure", "priority": "high", "sla_hours": 6},
            {"code": "ITH005", "name": "Payment terminal/Card error", "priority": "critical", "sla_hours": 2},
            {"code": "ITH006", "name": "Printer/Scanner hardware issue", "priority": "high", "sla_hours": 6},
            {"code": "ITH007", "name": "CCTV offline", "priority": "critical", "sla_hours": 2},
            {"code": "ITH008", "name": "Network/Internet down", "priority": "critical", "sla_hours": 2},
            {"code": "ITH009", "name": "Computer/Laptop issue", "priority": "medium", "sla_hours": 24},
            {"code": "ITH010", "name": "ERP login/access issue", "priority": "high", "sla_hours": 6},
            {"code": "ITH011", "name": "Software installation/update", "priority": "low", "sla_hours": 48},
            {"code": "ITH012", "name": "Email/Communication issue", "priority": "medium", "sla_hours": 24},
            {"code": "ITH013", "name": "Password reset/Account setup", "priority": "high", "sla_hours": 6},
            {"code": "ITH999", "name": "Other IT issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "operations": {
        "name": "Store Operations",
        "icon": "storefront-outline",
        "color": "#4CAF50",
        "description": "Store daily operations, security issues",
        "routes_to": "operations",
        "types": [
            {"code": "OPS001", "name": "Display/Lighting issue", "priority": "medium", "sla_hours": 24},
            {"code": "OPS002", "name": "Security system issue", "priority": "critical", "sla_hours": 2},
            {"code": "OPS003", "name": "Safe/Vault issue", "priority": "critical", "sla_hours": 2},
            {"code": "OPS004", "name": "Biometric machine issue", "priority": "medium", "sla_hours": 24},
            {"code": "OPS005", "name": "Cleaning/Housekeeping", "priority": "low", "sla_hours": 48},
            {"code": "OPS006", "name": "Store opening/closing issue", "priority": "high", "sla_hours": 6},
            {"code": "OPS999", "name": "Other operations issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "maintenance": {
        "name": "Maintenance",
        "icon": "construct-outline",
        "color": "#795548",
        "description": "AC, Electrical, Furniture, Glass, Shutter, Alarm, Civil Defence",
        "routes_to": "maintenance",
        "types": [
            {"code": "MNT001", "name": "AC/HVAC issue", "priority": "medium", "sla_hours": 24},
            {"code": "MNT002", "name": "Electrical issue", "priority": "high", "sla_hours": 6},
            {"code": "MNT003", "name": "Furniture damage/repair", "priority": "low", "sla_hours": 48},
            {"code": "MNT004", "name": "Glass door damage", "priority": "high", "sla_hours": 6},
            {"code": "MNT005", "name": "Shutter problem", "priority": "high", "sla_hours": 6},
            {"code": "MNT006", "name": "Fire alarm issue", "priority": "critical", "sla_hours": 2},
            {"code": "MNT007", "name": "Civil defence issue", "priority": "critical", "sla_hours": 2},
            {"code": "MNT008", "name": "Plumbing issue", "priority": "medium", "sla_hours": 24},
            {"code": "MNT009", "name": "Painting/Wall repair", "priority": "low", "sla_hours": 48},
            {"code": "MNT010", "name": "Ceiling/Floor repair", "priority": "medium", "sla_hours": 24},
            {"code": "MNT011", "name": "Signage repair", "priority": "medium", "sla_hours": 24},
            {"code": "MNT999", "name": "Other maintenance issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "inventory": {
        "name": "Inventory",
        "icon": "cube-outline",
        "color": "#FF9800",
        "description": "Stock, Requirements, Transfer, Tagging issues",
        "routes_to": "inventory",
        "types": [
            {"code": "INV001", "name": "Stock correction request", "priority": "medium", "sla_hours": 24},
            {"code": "INV002", "name": "Item tagging/Barcode issue", "priority": "medium", "sla_hours": 24},
            {"code": "INV003", "name": "Transfer mismatch", "priority": "high", "sla_hours": 6},
            {"code": "INV004", "name": "Physical stock discrepancy", "priority": "high", "sla_hours": 6},
            {"code": "INV005", "name": "Item not found in system", "priority": "medium", "sla_hours": 24},
            {"code": "INV006", "name": "New item requirement", "priority": "medium", "sla_hours": 24},
            {"code": "INV007", "name": "Stock replenishment request", "priority": "medium", "sla_hours": 24},
            {"code": "INV008", "name": "Weighing scale issue", "priority": "high", "sla_hours": 6},
            {"code": "INV999", "name": "Other inventory issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "hr_admin": {
        "name": "HR & Admin",
        "icon": "people-outline",
        "color": "#E91E63",
        "description": "Leave, Salary, Documents, Training, Grievances",
        "routes_to": "hr",
        "types": [
            {"code": "HR001", "name": "Leave application issue", "priority": "medium", "sla_hours": 24},
            {"code": "HR002", "name": "Salary/Payslip query", "priority": "high", "sla_hours": 6},
            {"code": "HR003", "name": "Document request (letter/NOC)", "priority": "medium", "sla_hours": 24},
            {"code": "HR004", "name": "ID card/Access card issue", "priority": "medium", "sla_hours": 24},
            {"code": "HR005", "name": "Insurance/Medical claim", "priority": "medium", "sla_hours": 24},
            {"code": "HR006", "name": "Visa/Labor card query", "priority": "high", "sla_hours": 6},
            {"code": "HR007", "name": "Training request", "priority": "low", "sla_hours": 48},
            {"code": "HR008", "name": "Grievance/Complaint", "priority": "high", "sla_hours": 6},
            {"code": "HR009", "name": "Attendance correction", "priority": "medium", "sla_hours": 24},
            {"code": "HR999", "name": "Other HR issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "finance": {
        "name": "Finance",
        "icon": "cash-outline",
        "color": "#9C27B0",
        "description": "VAT, Invoices, Payments, Card swiping issues",
        "routes_to": "finance",
        "types": [
            {"code": "FIN001", "name": "VAT invoice correction", "priority": "high", "sla_hours": 6},
            {"code": "FIN002", "name": "Credit note request", "priority": "medium", "sla_hours": 24},
            {"code": "FIN003", "name": "Invoice editing request", "priority": "medium", "sla_hours": 24},
            {"code": "FIN004", "name": "Payment gateway issue", "priority": "critical", "sla_hours": 2},
            {"code": "FIN005", "name": "Card swiping machine error", "priority": "critical", "sla_hours": 2},
            {"code": "FIN006", "name": "Bank reconciliation error", "priority": "medium", "sla_hours": 24},
            {"code": "FIN007", "name": "Tax calculation error", "priority": "high", "sla_hours": 6},
            {"code": "FIN008", "name": "Petty cash request", "priority": "medium", "sla_hours": 24},
            {"code": "FIN999", "name": "Other finance issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "marketing": {
        "name": "Marketing",
        "icon": "megaphone-outline",
        "color": "#FF5722",
        "description": "Promotions, Standee, Flex, Creative requirements, Events",
        "routes_to": "marketing",
        "types": [
            {"code": "MKT001", "name": "Promotion/Offer setup", "priority": "high", "sla_hours": 6},
            {"code": "MKT002", "name": "Standee/Banner request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT003", "name": "Flex/Signage change", "priority": "medium", "sla_hours": 24},
            {"code": "MKT004", "name": "Creative design requirement", "priority": "medium", "sla_hours": 24},
            {"code": "MKT005", "name": "Social media content request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT006", "name": "Website update request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT007", "name": "Event/Campaign support", "priority": "high", "sla_hours": 6},
            {"code": "MKT008", "name": "Photography/Video request", "priority": "medium", "sla_hours": 24},
            {"code": "MKT999", "name": "Other marketing request (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "investment": {
        "name": "Investment Support",
        "icon": "briefcase-outline",
        "color": "#00BCD4",
        "description": "Agreements, Legal, Documentation",
        "routes_to": "investment",
        "types": [
            {"code": "INS001", "name": "Agreement preparation", "priority": "medium", "sla_hours": 24},
            {"code": "INS002", "name": "Agreement renewal", "priority": "high", "sla_hours": 6},
            {"code": "INS003", "name": "Legal documentation", "priority": "medium", "sla_hours": 24},
            {"code": "INS004", "name": "Investor query", "priority": "high", "sla_hours": 6},
            {"code": "INS005", "name": "Scheme/Plan clarification", "priority": "medium", "sla_hours": 24},
            {"code": "INS006", "name": "Payout/Settlement query", "priority": "high", "sla_hours": 6},
            {"code": "INS999", "name": "Other investment issue (specify)", "priority": "medium", "sla_hours": 24}
        ]
    },
    "general": {
        "name": "General",
        "icon": "help-circle-outline",
        "color": "#607D8B",
        "description": "Feedback, Suggestions, Other issues",
        "routes_to": "general",
        "types": [
            {"code": "GEN001", "name": "Customer feedback/complaint", "priority": "high", "sla_hours": 6},
            {"code": "GEN002", "name": "Suggestion/Improvement idea", "priority": "low", "sla_hours": 48},
            {"code": "GEN003", "name": "Inter-department request", "priority": "medium", "sla_hours": 24},
            {"code": "GEN004", "name": "Stationery/Supplies request", "priority": "low", "sla_hours": 48},
            {"code": "GEN999", "name": "Other request (specify)", "priority": "medium", "sla_hours": 24}
        ]
    }
}

# Priority configuration
TICKET_PRIORITIES = {
    "critical": {"label": "Critical", "color": "#EF4444", "response_hours": 0.5, "resolution_hours": 2},
    "high": {"label": "High", "color": "#F97316", "response_hours": 1, "resolution_hours": 6},
    "medium": {"label": "Medium", "color": "#EAB308", "response_hours": 4, "resolution_hours": 24},
    "low": {"label": "Low", "color": "#3B82F6", "response_hours": 8, "resolution_hours": 48}
}

# Department routing based on ticket category
TICKET_DEPARTMENT_ROUTING = {
    "it_hardware": "IT Department",
    "operations": "Operations Department",
    "maintenance": "Maintenance Department",
    "inventory": "Inventory Department",
    "hr_admin": "HR Department",
    "finance": "Finance Department",
    "marketing": "Marketing Department",
    "investment": "Investment Department",
    "general": "General Support",
}

# Status configuration
TICKET_STATUSES = {
    "open": {"label": "Open", "color": "#6B7280"},
    "pending_approval": {"label": "Pending Approval", "color": "#F59E0B"},
    "approved": {"label": "Approved", "color": "#10B981"},
    "rejected": {"label": "Rejected", "color": "#EF4444"},
    "assigned": {"label": "Assigned", "color": "#3B82F6"},
    "in_progress": {"label": "In Progress", "color": "#8B5CF6"},
    "waiting_user": {"label": "Waiting on User", "color": "#F59E0B"},
    "pending_confirmation": {"label": "Awaiting Store Confirmation", "color": "#F97316"},
    "resolved": {"label": "Resolved", "color": "#22C55E"},
    "closed": {"label": "Closed", "color": "#6B7280"},
    "escalated": {"label": "Escalated", "color": "#EF4444"}
}

# Pydantic models for tickets
class TicketCreate(BaseModel):
    title: str
    description: str
    category: str
    type_code: str
    priority: Optional[str] = None  # Will be auto-set from type if not provided
    store_id: str
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    attachments: Optional[List[dict]] = []

class TicketUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None
    root_cause: Optional[str] = None

class TicketComment(BaseModel):
    comment: str
    is_internal: bool = False
    attachments: Optional[List[dict]] = []

# Generate unique ticket number
async def generate_ticket_number():
    year = datetime.utcnow().year
    # Get count of tickets this year
    count = await db.tickets.count_documents({"ticket_id": {"$regex": f"^TKT-{year}"}})
    return f"TKT-{year}-{str(count + 1).zfill(5)}"

@api_router.get("/ticket-categories")
async def get_ticket_categories():
    """Get all ticket categories with their types"""
    return TICKET_CATEGORIES

@api_router.get("/ticket-types")
async def get_ticket_types(category: Optional[str] = None):
    """Get ticket types, optionally filtered by category"""
    if category and category in TICKET_CATEGORIES:
        return TICKET_CATEGORIES[category]["types"]
    
    # Return all types flattened
    all_types = []
    for cat_key, cat_data in TICKET_CATEGORIES.items():
        for t in cat_data["types"]:
            all_types.append({**t, "category": cat_key, "category_name": cat_data["name"]})
    return all_types

@api_router.get("/ticket-priorities")
async def get_ticket_priorities():
    """Get priority levels"""
    return TICKET_PRIORITIES

@api_router.get("/ticket-statuses")
async def get_ticket_statuses():
    """Get all possible statuses"""
    return TICKET_STATUSES

@api_router.post("/tickets")
async def create_ticket(ticket: TicketCreate, created_by: str = ""):
    """Create a new support ticket"""
    if not created_by:
        raise HTTPException(status_code=400, detail="created_by is required")
    
    # Get creator info
    creator = await db.users.find_one({"employee_id": created_by}, {"_id": 0})
    if not creator:
        raise HTTPException(status_code=404, detail="Creator not found")
    
    # Get store info
    store = await db.branches.find_one({"branch_id": ticket.store_id}, {"_id": 0})
    store_name = store.get("name", ticket.store_id) if store else ticket.store_id
    
    # Get type info
    type_info = None
    for cat_key, cat_data in TICKET_CATEGORIES.items():
        for t in cat_data["types"]:
            if t["code"] == ticket.type_code:
                type_info = t
                break
        if type_info:
            break
    
    if not type_info:
        raise HTTPException(status_code=400, detail="Invalid ticket type code")
    
    # Set priority from type if not provided
    priority = ticket.priority or type_info.get("priority", "medium")
    sla_hours = type_info.get("sla_hours", TICKET_PRIORITIES[priority]["resolution_hours"])
    
    ticket_number = await generate_ticket_number()
    now = datetime.utcnow()
    
    # Get department routing based on category
    routed_department = TICKET_DEPARTMENT_ROUTING.get(ticket.category, "General Support")
    
    ticket_doc = {
        "ticket_id": ticket_number,
        "ticket_number": ticket_number,
        "title": ticket.title,
        "description": ticket.description,
        "category": ticket.category,
        "type_code": ticket.type_code,
        "type_name": type_info["name"],
        "priority": priority,
        "status": "pending_approval",  # Needs director approval
        
        # Department Routing
        "routed_to_department": routed_department,
        
        # Location
        "store_id": ticket.store_id,
        "store_name": store_name,
        
        # Device
        "device_id": ticket.device_id,
        "device_name": ticket.device_name,
        
        # People
        "created_by": created_by,
        "created_by_name": creator.get("name", created_by),
        "approved_by": None,
        "approved_by_name": None,
        "approved_at": None,
        "assigned_to": None,
        "assigned_to_name": None,
        "assigned_by": None,
        "assigned_at": None,
        
        # SLA
        "sla_response_due": now + timedelta(hours=TICKET_PRIORITIES[priority]["response_hours"]),
        "sla_resolution_due": now + timedelta(hours=sla_hours),
        "sla_breached": False,
        "escalation_level": 0,
        
        # Timestamps
        "created_at": now,
        "updated_at": now,
        "first_response_at": None,
        "resolved_at": None,
        "closed_at": None,
        
        # Resolution
        "resolution_notes": None,
        "root_cause": None,
        "store_confirmed": False,
        "store_confirmed_at": None,
        "store_feedback": None,
        "store_rating": None,
        
        # Attachments
        "attachments": ticket.attachments or [],
        
        # Tags
        "tags": []
    }
    
    await db.tickets.insert_one(ticket_doc)
    ticket_doc.pop("_id", None)
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_number,
        "action": "created",
        "old_value": None,
        "new_value": "pending_approval",
        "performed_by": created_by,
        "performed_by_name": creator.get("name", created_by),
        "details": f"Ticket created: {ticket.title}",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket created successfully", "ticket": ticket_doc}

@api_router.get("/tickets")
async def get_tickets(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    category: Optional[str] = None,
    store_id: Optional[str] = None,
    assigned_to: Optional[str] = None,
    created_by: Optional[str] = None,
    routed_to_department: Optional[str] = None,
    limit: int = 50,
    skip: int = 0
):
    """Get tickets with filters"""
    query = {}
    
    if status:
        query["status"] = status
    if priority:
        query["priority"] = priority
    if category:
        query["category"] = category
    if store_id:
        query["store_id"] = store_id
    if assigned_to:
        query["assigned_to"] = assigned_to
    if created_by:
        query["created_by"] = created_by
    if routed_to_department:
        query["routed_to_department"] = routed_to_department
    
    tickets = await db.tickets.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.tickets.count_documents(query)
    
    return {"tickets": tickets, "total": total, "limit": limit, "skip": skip}

@api_router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: str):
    """Get single ticket details"""
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Get comments
    comments = await db.ticket_comments.find({"ticket_id": ticket_id}, {"_id": 0}).sort("created_at", 1).to_list(100)
    
    # Get activity log
    activity = await db.ticket_activity.find({"ticket_id": ticket_id}, {"_id": 0}).sort("created_at", -1).to_list(50)
    
    return {"ticket": ticket, "comments": comments, "activity": activity}

@api_router.get("/tickets/tab-counts/{employee_id}")
async def get_ticket_tab_counts(employee_id: str, role: str = "employee"):
    """Get counts for each ticket tab for badge display"""
    counts = {}
    
    # My Tickets - tickets created by user or assigned to user
    my_query = {"$or": [
        {"created_by": employee_id},
        {"assigned_to": employee_id}
    ]}
    # Count only open/active tickets
    my_query["status"] = {"$nin": ["closed", "resolved", "rejected"]}
    counts["my-tickets"] = await db.tickets.count_documents(my_query)
    
    # Pending Approval - for directors/managers
    if role in ["director", "coo", "chairman", "superadmin"]:
        counts["pending"] = await db.tickets.count_documents({"status": "pending_approval"})
    
    # IT Queue - approved tickets waiting for IT
    if role in ["it_engineer", "it_manager", "hr", "coo", "superadmin"]:
        counts["it-queue"] = await db.tickets.count_documents({
            "status": {"$in": ["approved", "assigned", "in_progress"]}
        })
    
    # All Tickets - total open tickets
    if role in ["it_manager", "hr", "coo", "chairman", "superadmin"]:
        counts["all"] = await db.tickets.count_documents({
            "status": {"$nin": ["closed", "resolved", "rejected"]}
        })
    
    return counts

@api_router.post("/tickets/{ticket_id}/approve")
async def approve_ticket(ticket_id: str, approved_by: str = ""):
    """Store Director approves the ticket"""
    if not approved_by:
        raise HTTPException(status_code=400, detail="approved_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] != "pending_approval":
        raise HTTPException(status_code=400, detail="Ticket is not pending approval")
    
    approver = await db.users.find_one({"employee_id": approved_by}, {"_id": 0})
    now = datetime.utcnow()
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "approved",
            "approved_by": approved_by,
            "approved_by_name": approver.get("name", approved_by) if approver else approved_by,
            "approved_at": now,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "approved",
        "old_value": "pending_approval",
        "new_value": "approved",
        "performed_by": approved_by,
        "performed_by_name": approver.get("name", approved_by) if approver else approved_by,
        "details": "Ticket approved",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket approved"}

@api_router.post("/tickets/{ticket_id}/reject")
async def reject_ticket(ticket_id: str, rejected_by: str = "", reason: str = ""):
    """Store Director rejects the ticket"""
    if not rejected_by:
        raise HTTPException(status_code=400, detail="rejected_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] != "pending_approval":
        raise HTTPException(status_code=400, detail="Ticket is not pending approval")
    
    rejecter = await db.users.find_one({"employee_id": rejected_by}, {"_id": 0})
    now = datetime.utcnow()
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "rejected",
            "approved_by": rejected_by,
            "approved_by_name": rejecter.get("name", rejected_by) if rejecter else rejected_by,
            "approved_at": now,
            "resolution_notes": reason,
            "updated_at": now,
            "closed_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "rejected",
        "old_value": "pending_approval",
        "new_value": "rejected",
        "performed_by": rejected_by,
        "performed_by_name": rejecter.get("name", rejected_by) if rejecter else rejected_by,
        "details": f"Ticket rejected: {reason}",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket rejected"}

@api_router.post("/tickets/{ticket_id}/assign")
async def assign_ticket(ticket_id: str, assigned_to: str = "", assigned_by: str = ""):
    """IT Manager assigns ticket to an engineer"""
    if not assigned_to or not assigned_by:
        raise HTTPException(status_code=400, detail="assigned_to and assigned_by are required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["approved", "assigned", "escalated"]:
        raise HTTPException(status_code=400, detail="Ticket cannot be assigned in current status")
    
    assignee = await db.users.find_one({"employee_id": assigned_to}, {"_id": 0})
    assigner = await db.users.find_one({"employee_id": assigned_by}, {"_id": 0})
    now = datetime.utcnow()
    
    old_assignee = ticket.get("assigned_to")
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "assigned",
            "assigned_to": assigned_to,
            "assigned_to_name": assignee.get("name", assigned_to) if assignee else assigned_to,
            "assigned_by": assigned_by,
            "assigned_at": now,
            "updated_at": now,
            "first_response_at": now if not ticket.get("first_response_at") else ticket.get("first_response_at")
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "assigned",
        "old_value": old_assignee,
        "new_value": assigned_to,
        "performed_by": assigned_by,
        "performed_by_name": assigner.get("name", assigned_by) if assigner else assigned_by,
        "details": f"Assigned to {assignee.get('name', assigned_to) if assignee else assigned_to}",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket assigned"}

@api_router.post("/tickets/{ticket_id}/start")
async def start_ticket(ticket_id: str, started_by: str = ""):
    """IT Engineer starts working on the ticket"""
    if not started_by:
        raise HTTPException(status_code=400, detail="started_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] != "assigned":
        raise HTTPException(status_code=400, detail="Ticket must be assigned first")
    
    if ticket.get("assigned_to") != started_by:
        raise HTTPException(status_code=403, detail="Only assigned engineer can start the ticket")
    
    engineer = await db.users.find_one({"employee_id": started_by}, {"_id": 0})
    now = datetime.utcnow()
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "in_progress",
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "status_changed",
        "old_value": "assigned",
        "new_value": "in_progress",
        "performed_by": started_by,
        "performed_by_name": engineer.get("name", started_by) if engineer else started_by,
        "details": "Started working on ticket",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket work started"}

@api_router.post("/tickets/{ticket_id}/resolve")
async def resolve_ticket(ticket_id: str, resolved_by: str = "", resolution_notes: str = "", root_cause: str = ""):
    """IT Engineer resolves the ticket - sends to store for confirmation"""
    if not resolved_by:
        raise HTTPException(status_code=400, detail="resolved_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["in_progress", "waiting_user", "assigned", "approved"]:
        raise HTTPException(status_code=400, detail="Ticket cannot be resolved in current status")
    
    engineer = await db.users.find_one({"employee_id": resolved_by}, {"_id": 0})
    now = datetime.utcnow()
    
    # Check SLA settings for store confirmation requirement
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    require_confirmation = True
    if sla_settings and sla_settings.get("config"):
        require_confirmation = sla_settings["config"].get("require_store_confirmation", True)
    
    # Set status based on whether store confirmation is required
    new_status = "pending_confirmation" if require_confirmation else "resolved"
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": new_status,
            "resolution_notes": resolution_notes,
            "root_cause": root_cause,
            "resolved_at": now,
            "resolved_by": resolved_by,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "resolved" if not require_confirmation else "sent_for_confirmation",
        "old_value": ticket["status"],
        "new_value": new_status,
        "performed_by": resolved_by,
        "performed_by_name": engineer.get("name", resolved_by) if engineer else resolved_by,
        "details": f"Resolution: {resolution_notes[:100] if resolution_notes else 'No notes'}",
        "created_at": now
    })
    
    # Send notification to store employee who raised the ticket
    if require_confirmation:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_id": ticket.get("created_by"),
            "title": "Ticket Ready for Confirmation",
            "message": f"Ticket #{ticket_id} has been worked on. Please confirm if the issue is resolved.",
            "type": "confirmation_required",
            "reference_type": "ticket",
            "reference_id": ticket_id,
            "priority": "high",
            "is_read": False,
            "created_at": now
        })
    
    return {"success": True, "message": "Ticket sent for store confirmation" if require_confirmation else "Ticket resolved"}

@api_router.post("/tickets/{ticket_id}/confirm")
async def confirm_ticket(ticket_id: str, confirmed_by: str = "", feedback: str = "", rating: int = 5):
    """Store employee confirms the issue is resolved"""
    if not confirmed_by:
        raise HTTPException(status_code=400, detail="confirmed_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["resolved", "pending_confirmation"]:
        raise HTTPException(status_code=400, detail="Ticket must be in pending confirmation or resolved status")
    
    confirmer = await db.users.find_one({"employee_id": confirmed_by}, {"_id": 0})
    now = datetime.utcnow()
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "closed",
            "store_confirmed": True,
            "store_confirmed_at": now,
            "store_confirmed_by": confirmed_by,
            "store_feedback": feedback,
            "store_rating": rating,
            "closed_at": now,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "confirmed_and_closed",
        "old_value": ticket["status"],
        "new_value": "closed",
        "performed_by": confirmed_by,
        "performed_by_name": confirmer.get("name", confirmed_by) if confirmer else confirmed_by,
        "details": f"Store confirmed: Issue is resolved. Rating: {rating}/5. Feedback: {feedback[:100] if feedback else 'None'}",
        "created_at": now
    })
    
    # Notify the IT person who resolved the ticket
    resolved_by = ticket.get("resolved_by") or ticket.get("assigned_to")
    if resolved_by:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_id": resolved_by,
            "title": "Ticket Closed - Confirmed by Store",
            "message": f"Ticket #{ticket_id} has been confirmed as resolved by the store. Rating: {rating}/5",
            "type": "ticket_closed",
            "reference_type": "ticket",
            "reference_id": ticket_id,
            "priority": "normal",
            "is_read": False,
            "created_at": now
        })
    
    return {"success": True, "message": "Issue confirmed as resolved. Ticket closed."}

@api_router.post("/tickets/{ticket_id}/reject-resolution")
async def reject_resolution(ticket_id: str, rejected_by: str = "", reason: str = ""):
    """Store employee rejects the resolution - issue not fixed"""
    if not rejected_by:
        raise HTTPException(status_code=400, detail="rejected_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["resolved", "pending_confirmation"]:
        raise HTTPException(status_code=400, detail="Ticket must be in pending confirmation or resolved status")
    
    rejecter = await db.users.find_one({"employee_id": rejected_by}, {"_id": 0})
    now = datetime.utcnow()
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "in_progress",  # Reopen for IT to work on again
            "store_confirmed": False,
            "resolution_rejected_at": now,
            "resolution_rejected_by": rejected_by,
            "resolution_rejection_reason": reason,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "resolution_rejected",
        "old_value": ticket["status"],
        "new_value": "in_progress",
        "performed_by": rejected_by,
        "performed_by_name": rejecter.get("name", rejected_by) if rejecter else rejected_by,
        "details": f"Store rejected resolution: {reason[:200] if reason else 'Issue not fixed'}",
        "created_at": now
    })
    
    # Notify the IT person who resolved the ticket
    resolved_by = ticket.get("resolved_by") or ticket.get("assigned_to")
    if resolved_by:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_id": resolved_by,
            "title": "Resolution Rejected - Issue Not Fixed",
            "message": f"Ticket #{ticket_id} resolution was rejected by store. Reason: {reason[:100] if reason else 'Issue not fixed'}. Please re-work on this ticket.",
            "type": "resolution_rejected",
            "reference_type": "ticket",
            "reference_id": ticket_id,
            "priority": "urgent",
            "is_read": False,
            "created_at": now
        })
    
    return {"success": True, "message": "Resolution rejected. Ticket reopened for further work."}

@api_router.post("/tickets/{ticket_id}/reopen")
async def reopen_ticket(ticket_id: str, reopened_by: str = "", reason: str = ""):
    """Store Manager reopens a resolved/closed ticket"""
    if not reopened_by:
        raise HTTPException(status_code=400, detail="reopened_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    if ticket["status"] not in ["resolved", "closed"]:
        raise HTTPException(status_code=400, detail="Only resolved or closed tickets can be reopened")
    
    user = await db.users.find_one({"employee_id": reopened_by}, {"_id": 0})
    now = datetime.utcnow()
    
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {
            "status": "in_progress" if ticket.get("assigned_to") else "approved",
            "store_confirmed": False,
            "resolved_at": None,
            "closed_at": None,
            "updated_at": now
        }}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "reopened",
        "old_value": ticket["status"],
        "new_value": "in_progress" if ticket.get("assigned_to") else "approved",
        "performed_by": reopened_by,
        "performed_by_name": user.get("name", reopened_by) if user else reopened_by,
        "details": f"Ticket reopened: {reason}",
        "created_at": now
    })
    
    return {"success": True, "message": "Ticket reopened"}

@api_router.post("/tickets/{ticket_id}/comments")
async def add_ticket_comment(ticket_id: str, comment: TicketComment, created_by: str = ""):
    """Add a comment to a ticket"""
    if not created_by:
        raise HTTPException(status_code=400, detail="created_by is required")
    
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    user = await db.users.find_one({"employee_id": created_by}, {"_id": 0})
    now = datetime.utcnow()
    
    comment_doc = {
        "comment_id": f"CMT-{str(uuid.uuid4())[:8]}",
        "ticket_id": ticket_id,
        "comment": comment.comment,
        "comment_type": "update",
        "created_by": created_by,
        "created_by_name": user.get("name", created_by) if user else created_by,
        "created_by_role": user.get("role", "") if user else "",
        "is_internal": comment.is_internal,
        "attachments": comment.attachments or [],
        "created_at": now
    }
    
    await db.ticket_comments.insert_one(comment_doc)
    comment_doc.pop("_id", None)
    
    # Update ticket timestamp
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$set": {"updated_at": now}}
    )
    
    # Log activity
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()),
        "ticket_id": ticket_id,
        "action": "commented",
        "old_value": None,
        "new_value": None,
        "performed_by": created_by,
        "performed_by_name": user.get("name", created_by) if user else created_by,
        "details": f"Added {'internal ' if comment.is_internal else ''}comment",
        "created_at": now
    })
    
    return {"success": True, "comment": comment_doc}

@api_router.get("/tickets/{ticket_id}/comments")
async def get_ticket_comments(ticket_id: str, include_internal: bool = False):
    """Get all comments for a ticket"""
    query = {"ticket_id": ticket_id}
    if not include_internal:
        query["is_internal"] = {"$ne": True}
    
    comments = await db.ticket_comments.find(query, {"_id": 0}).sort("created_at", 1).to_list(100)
    return comments

@api_router.get("/tickets/{ticket_id}/activity")
async def get_ticket_activity(ticket_id: str):
    """Get activity log for a ticket"""
    activity = await db.ticket_activity.find({"ticket_id": ticket_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return activity

# Dashboard endpoints
@api_router.get("/tickets/dashboard/store/{store_id}")
async def get_store_ticket_dashboard(store_id: str):
    """Get ticket dashboard for a store"""
    pipeline = [
        {"$match": {"store_id": store_id}},
        {"$group": {
            "_id": "$status",
            "count": {"$sum": 1}
        }}
    ]
    
    status_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(pipeline).to_list(20)}
    
    # Get recent tickets
    recent = await db.tickets.find(
        {"store_id": store_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(10).to_list(10)
    
    # Get SLA breaches
    now = datetime.utcnow()
    sla_breached = await db.tickets.count_documents({
        "store_id": store_id,
        "status": {"$nin": ["closed", "resolved", "rejected"]},
        "sla_resolution_due": {"$lt": now}
    })
    
    return {
        "status_counts": status_counts,
        "total_open": sum(status_counts.get(s, 0) for s in ["open", "pending_approval", "approved", "assigned", "in_progress", "waiting_user", "escalated"]),
        "total_closed": status_counts.get("closed", 0) + status_counts.get("resolved", 0),
        "sla_breached": sla_breached,
        "recent_tickets": recent
    }

@api_router.get("/tickets/dashboard/it")
async def get_it_ticket_dashboard():
    """Get ticket dashboard for IT team"""
    # Status counts
    pipeline = [
        {"$group": {
            "_id": "$status",
            "count": {"$sum": 1}
        }}
    ]
    status_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(pipeline).to_list(20)}
    
    # Priority counts for open tickets
    priority_pipeline = [
        {"$match": {"status": {"$nin": ["closed", "resolved", "rejected"]}}},
        {"$group": {
            "_id": "$priority",
            "count": {"$sum": 1}
        }}
    ]
    priority_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(priority_pipeline).to_list(10)}
    
    # Category counts
    category_pipeline = [
        {"$match": {"status": {"$nin": ["closed", "resolved", "rejected"]}}},
        {"$group": {
            "_id": "$category",
            "count": {"$sum": 1}
        }}
    ]
    category_counts = {item["_id"]: item["count"] for item in await db.tickets.aggregate(category_pipeline).to_list(20)}
    
    # Unassigned approved tickets
    unassigned = await db.tickets.count_documents({"status": "approved", "assigned_to": None})
    
    # SLA breaches
    now = datetime.utcnow()
    sla_breached = await db.tickets.count_documents({
        "status": {"$nin": ["closed", "resolved", "rejected"]},
        "sla_resolution_due": {"$lt": now}
    })
    
    # Get critical tickets
    critical = await db.tickets.find(
        {"priority": "critical", "status": {"$nin": ["closed", "resolved", "rejected"]}},
        {"_id": 0}
    ).sort("created_at", -1).limit(10).to_list(10)
    
    return {
        "status_counts": status_counts,
        "priority_counts": priority_counts,
        "category_counts": category_counts,
        "unassigned": unassigned,
        "sla_breached": sla_breached,
        "critical_tickets": critical,
        "total_open": sum(status_counts.get(s, 0) for s in ["open", "pending_approval", "approved", "assigned", "in_progress", "waiting_user", "escalated"])
    }

@api_router.get("/tickets/my-tickets/{employee_id}")
async def get_my_tickets(employee_id: str, role: str = "employee"):
    """Get tickets relevant to a user based on their role"""
    query = {}
    
    if role in ["manager", "employee"]:
        # Store Manager sees tickets they created
        query["created_by"] = employee_id
    elif role == "director":
        # Store Director sees pending approval tickets for their store
        user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
        if user and user.get("branch_id"):
            query["$or"] = [
                {"store_id": user.get("branch_id"), "status": "pending_approval"},
                {"approved_by": employee_id}
            ]
    elif role in ["it_engineer"]:
        # IT Engineer sees assigned tickets
        query["assigned_to"] = employee_id
    elif role in ["it_manager", "hr", "coo", "chairman", "superadmin"]:
        # IT Manager and above see all
        pass
    
    tickets = await db.tickets.find(query, {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    return tickets

@api_router.get("/it-engineers")
async def get_it_engineers():
    """Get list of IT engineers"""
    # Get users with IT-related roles/designations
    engineers = await db.users.find(
        {"$or": [
            {"role": "it_engineer"},
            {"designation": {"$regex": "IT", "$options": "i"}}
        ]},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "role": 1, "branch_id": 1}
    ).to_list(50)
    
    # Get their current workload
    for eng in engineers:
        eng["current_tickets"] = await db.tickets.count_documents({
            "assigned_to": eng["employee_id"],
            "status": {"$in": ["assigned", "in_progress", "waiting_user"]}
        })
    
    return engineers

# File upload directory
UPLOAD_DIR = Path("/tmp/ticket_attachments")
UPLOAD_DIR.mkdir(exist_ok=True)

class Base64AttachmentUpload(BaseModel):
    filename: str
    content_type: str
    base64_data: str

@api_router.post("/tickets/{ticket_id}/attachments/base64")
async def upload_ticket_attachment_base64(
    ticket_id: str,
    uploaded_by: str,
    attachment: Base64AttachmentUpload
):
    """Upload an attachment to a ticket using base64 encoding (for web compatibility)"""
    import base64
    
    # Verify ticket exists
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Validate file type
    allowed_types = [
        "image/jpeg", "image/png", "image/gif", "image/webp",
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ]
    
    if attachment.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"File type {attachment.content_type} not allowed")
    
    # Decode base64
    try:
        # Remove data URL prefix if present
        base64_data = attachment.base64_data
        if ',' in base64_data:
            base64_data = base64_data.split(',')[1]
        content = base64.b64decode(base64_data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid base64 data: {str(e)}")
    
    # Generate unique filename
    file_ext = attachment.filename.split('.')[-1] if '.' in attachment.filename else 'bin'
    unique_filename = f"{ticket_id}_{uuid.uuid4().hex[:8]}.{file_ext}"
    file_path = UPLOAD_DIR / unique_filename
    
    # Save file
    try:
        with open(file_path, "wb") as f:
            f.write(content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    # Create attachment record
    att_record = {
        "attachment_id": f"ATT-{uuid.uuid4().hex[:8].upper()}",
        "filename": attachment.filename,
        "file_path": str(file_path),
        "content_type": attachment.content_type,
        "size": len(content),
        "uploaded_by": uploaded_by,
        "uploaded_at": datetime.utcnow().isoformat()
    }
    
    # Update ticket with new attachment
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$push": {"attachments": att_record}}
    )
    
    # Add activity log
    await db.ticket_activity.insert_one({
        "log_id": f"LOG-{uuid.uuid4().hex[:8].upper()}",
        "ticket_id": ticket_id,
        "action": "attachment_added",
        "details": f"Attached file: {attachment.filename}",
        "performed_by": uploaded_by,
        "created_at": datetime.utcnow().isoformat()
    })
    
    return {
        "success": True,
        "message": "Attachment uploaded successfully",
        "attachment": {
            "attachment_id": att_record["attachment_id"],
            "filename": att_record["filename"],
            "content_type": att_record["content_type"],
            "size": att_record["size"]
        }
    }

@api_router.post("/tickets/{ticket_id}/attachments")
async def upload_ticket_attachment(
    ticket_id: str,
    uploaded_by: str,
    file: UploadFile = File(...)
):
    """Upload an attachment to a ticket"""
    # Verify ticket exists
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Validate file type
    allowed_types = [
        "image/jpeg", "image/png", "image/gif", "image/webp",
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ]
    
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"File type {file.content_type} not allowed")
    
    # Generate unique filename
    file_ext = file.filename.split('.')[-1] if '.' in file.filename else 'bin'
    unique_filename = f"{ticket_id}_{uuid.uuid4().hex[:8]}.{file_ext}"
    file_path = UPLOAD_DIR / unique_filename
    
    # Save file
    try:
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    # Create attachment record
    attachment = {
        "attachment_id": f"ATT-{uuid.uuid4().hex[:8].upper()}",
        "filename": file.filename,
        "file_path": str(file_path),
        "content_type": file.content_type,
        "size": len(content),
        "uploaded_by": uploaded_by,
        "uploaded_at": datetime.utcnow().isoformat()
    }
    
    # Update ticket with new attachment
    await db.tickets.update_one(
        {"ticket_id": ticket_id},
        {"$push": {"attachments": attachment}}
    )
    
    # Add activity log
    await db.ticket_activity.insert_one({
        "log_id": f"LOG-{uuid.uuid4().hex[:8].upper()}",
        "ticket_id": ticket_id,
        "action": "attachment_added",
        "details": f"Attached file: {file.filename}",
        "performed_by": uploaded_by,
        "created_at": datetime.utcnow().isoformat()
    })
    
    return {
        "success": True,
        "message": "Attachment uploaded successfully",
        "attachment": {
            "attachment_id": attachment["attachment_id"],
            "filename": attachment["filename"],
            "content_type": attachment["content_type"],
            "size": attachment["size"]
        }
    }

@api_router.get("/tickets/{ticket_id}/attachments/{attachment_id}")
async def get_ticket_attachment(ticket_id: str, attachment_id: str):
    """Download a ticket attachment"""
    ticket = await db.tickets.find_one({"ticket_id": ticket_id})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    
    # Find the attachment
    attachment = None
    for att in (ticket.get("attachments") or []):
        if att.get("attachment_id") == attachment_id:
            attachment = att
            break
    
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")
    
    file_path = Path(attachment["file_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Attachment file not found")
    
    def iter_file():
        with open(file_path, "rb") as f:
            yield from f
    
    return StreamingResponse(
        iter_file(),
        media_type=attachment["content_type"],
        headers={"Content-Disposition": f'attachment; filename="{attachment["filename"]}"'}
    )


# ============ Sales Targets API ============

class SalesTargetItem(BaseModel):
    branch_id: str
    branch_name: str
    category: str  # gold, diamond, silver, scheme, new_customers, repairs
    target: float
    month: int
    year: int

class SalesTargetsCreate(BaseModel):
    month: int
    year: int
    targets: List[SalesTargetItem]

@api_router.get("/sales-targets")
async def get_sales_targets(month: int, year: int):
    """Get sales targets for a specific month/year"""
    targets = await db.sales_targets.find(
        {"month": month, "year": year},
        {"_id": 0}
    ).to_list(500)
    
    return {"month": month, "year": year, "targets": targets}

@api_router.post("/sales-targets")
async def save_sales_targets(data: SalesTargetsCreate):
    """Save sales targets for a month/year (overwrites existing)"""
    # Delete existing targets for this month/year
    await db.sales_targets.delete_many({"month": data.month, "year": data.year})
    
    # Insert new targets
    if data.targets:
        targets_docs = []
        for t in data.targets:
            targets_docs.append({
                "branch_id": t.branch_id,
                "branch_name": t.branch_name,
                "category": t.category,
                "target": t.target,
                "month": data.month,
                "year": data.year,
                "created_at": datetime.utcnow().isoformat()
            })
        await db.sales_targets.insert_many(targets_docs)
    
    return {"message": f"Saved {len(data.targets)} targets for {data.month}/{data.year}"}

@api_router.get("/sales-targets/summary")
async def get_sales_targets_summary(branch_id: Optional[str] = None, year: Optional[int] = None):
    """Get summary of sales targets vs achieved"""
    current_year = year or datetime.utcnow().year
    
    query = {"year": current_year}
    if branch_id:
        query["branch_id"] = branch_id
    
    targets = await db.sales_targets.find(query, {"_id": 0}).to_list(500)
    
    # Group by category
    summary = {}
    for t in targets:
        cat = t.get("category")
        if cat not in summary:
            summary[cat] = {"target": 0, "achieved": 0}
        summary[cat]["target"] += t.get("target", 0)
        summary[cat]["achieved"] += t.get("achieved", 0)
    
    return {"year": current_year, "branch_id": branch_id, "summary": summary}


# Include the router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_db_client():
    """Verify MongoDB connection on startup"""
    try:
        await client.admin.command('ping')
        logger.info("MongoDB connection established successfully")
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB on startup: {e}")
        # Don't raise - allow app to start and handle connection issues per-request

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
