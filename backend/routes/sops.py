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
from database import EMERGENT_LLM_KEY, EMERGENT_AVAILABLE, LlmChat, UserMessage

router = APIRouter(prefix="/api", tags=["SOPs"])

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

class SOPTimeWindowConfig(BaseModel):
    sop_code: str
    step_no: int
    start_time: str  # HH:MM format (24h, UAE time)
    end_time: str    # HH:MM format (24h, UAE time)
    is_strict: bool = True  # If strict, task is flagged if completed outside window

class SOPTimeWindowBulk(BaseModel):
    sop_code: str
    time_windows: List[Dict[str, Any]]  # [{step_no, start_time, end_time, is_strict}]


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

@router.get("/sops")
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

@router.get("/sops/with-daily-checklist")
async def get_sops_with_daily_checklist_route():
    """Get all SOPs that have daily checklist enabled (for HR to manage)"""
    sops = await db.sops.find(
        {"requires_daily_checklist": True},
        {"_id": 0, "sop_code": 1, "title": 1, "category": 1, "roles_applicable": 1}
    ).to_list(100)
    return sops

@router.get("/sops/assignment-matrix")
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

@router.put("/sops/{sop_code}/assignments")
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

@router.get("/sops/for-employee/{employee_id}")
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

@router.get("/sops/{sop_code}")
async def get_sop_by_code(sop_code: str):
    """Get a specific SOP by code"""
    sop = await db.sops.find_one({"sop_code": sop_code}, {"_id": 0})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")
    return sop

@router.post("/sops")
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

@router.put("/sops/{sop_code}")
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

@router.delete("/sops/{sop_code}")
async def delete_sop(sop_code: str):
    """Delete an SOP"""
    result = await db.sops.delete_one({"sop_code": sop_code})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="SOP not found")
    return {"message": "SOP deleted successfully"}

# ============ SOP Approval Workflow APIs ============

@router.post("/sops/submit-for-approval")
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

@router.post("/sops/approval-action")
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

@router.get("/sops/pending-approvals/{approver_id}")
async def get_pending_sop_approvals(approver_id: str):
    """Get all SOPs pending approval for a specific approver"""
    pending = await db.sops.find(
        {"approver_id": approver_id, "status": "pending_approval"},
        {"_id": 0}
    ).to_list(100)
    return pending

@router.get("/sops/my-drafts/{creator_id}")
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

@router.post("/sops/acknowledge")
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

@router.get("/sops/{sop_code}/acknowledgment-report")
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

@router.get("/sops/acknowledgments/{employee_id}")
async def get_employee_acknowledgments(employee_id: str):
    """Get all SOP acknowledgments for an employee"""
    acks = await db.sop_acknowledgments.find(
        {"employee_id": employee_id},
        {"_id": 0}
    ).to_list(1000)
    return acks

@router.get("/sops/completion-status/{employee_id}")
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

@router.get("/sops/stats/dashboard")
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

@router.get("/sops/daily-tasks/{employee_id}")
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
    
    # Get time windows for all daily SOPs
    sop_codes = [sop["sop_code"] for sop in daily_sops]
    time_windows = await db.sop_time_windows.find(
        {"sop_code": {"$in": sop_codes}},
        {"_id": 0}
    ).to_list(500)
    tw_map = {f"{tw['sop_code']}_{tw['step_no']}": tw for tw in time_windows}
    
    # Current UAE time for window status calculation
    now_utc = datetime.utcnow()
    uae_now_minutes = ((now_utc.hour + 4) % 24) * 60 + now_utc.minute
    
    # Build task list
    tasks = []
    for sop in daily_sops:
        for step in sop.get("steps", []):
            task_key = f"{sop['sop_code']}_{step['step_no']}"
            completion = next((c for c in completions if f"{c['sop_code']}_{c['step_no']}" == task_key), None)
            
            # Time window info
            tw = tw_map.get(task_key)
            time_window = None
            window_status = "no_window"
            if tw:
                start_parts = tw["start_time"].split(":")
                end_parts = tw["end_time"].split(":")
                start_minutes = int(start_parts[0]) * 60 + int(start_parts[1])
                end_minutes = int(end_parts[0]) * 60 + int(end_parts[1])
                
                if task_key in completion_keys:
                    # Check if completed within window
                    if completion and completion.get("completed_at"):
                        comp_utc = completion["completed_at"]
                        comp_uae_minutes = ((comp_utc.hour + 4) % 24) * 60 + comp_utc.minute
                        if start_minutes <= comp_uae_minutes <= end_minutes:
                            window_status = "on_time"
                        else:
                            window_status = "late"
                    else:
                        window_status = "completed"
                else:
                    if uae_now_minutes < start_minutes:
                        window_status = "upcoming"
                    elif start_minutes <= uae_now_minutes <= end_minutes:
                        window_status = "active"
                    else:
                        window_status = "overdue"
                
                time_window = {
                    "start_time": tw["start_time"],
                    "end_time": tw["end_time"],
                    "is_strict": tw.get("is_strict", True),
                    "status": window_status
                }
            
            tasks.append({
                "sop_code": sop["sop_code"],
                "sop_title": sop["title"],
                "step_no": step["step_no"],
                "step_title": step["step_title"],
                "step_description": step["step_description"],
                "is_completed": task_key in completion_keys,
                "completed_at": completion["completed_at"].isoformat() if completion else None,
                "completed_by": completion["employee_id"] if completion else None,
                "notes": completion.get("notes") if completion else None,
                "time_window": time_window
            })
    
    return {
        "date": today_reset.isoformat(),
        "reset_time": "2:00 AM UAE",
        "employee_id": employee_id,
        "tasks": tasks,
        "total_tasks": len(tasks),
        "completed_tasks": len([t for t in tasks if t["is_completed"]])
    }

@router.post("/sops/daily-tasks/complete")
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

@router.delete("/sops/daily-tasks/uncomplete")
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

@router.get("/sops/daily-tasks/stats/{employee_id}")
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

@router.get("/sops/daily-tasks/report")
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

@router.put("/sops/{sop_code}/toggle-daily-checklist")
async def toggle_daily_checklist(sop_code: str, enable: bool = True):
    """Enable or disable daily checklist for an SOP (HR/Admin only)"""
    result = await db.sops.update_one(
        {"sop_code": sop_code},
        {"$set": {"requires_daily_checklist": enable, "updated_at": datetime.utcnow()}}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="SOP not found")
    
    return {"message": f"Daily checklist {'enabled' if enable else 'disabled'} for {sop_code}"}


# ==================== DAILY TASK COMPLIANCE DASHBOARD ====================

@router.get("/reports/task-compliance")
async def get_compliance_dashboard(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    branch_id: Optional[str] = None
):
    """Get daily task compliance heatmap data — on_time vs late vs missed by employee and branch."""
    now = datetime.utcnow()
    if not start_date:
        start = now - timedelta(days=7)
    else:
        start = datetime.fromisoformat(start_date.replace('Z', ''))
    if not end_date:
        end = now
    else:
        end = datetime.fromisoformat(end_date.replace('Z', ''))
        end = end.replace(hour=23, minute=59, second=59)

    # Get all users (optionally filter by branch)
    user_query = {"role": {"$nin": ["superadmin"]}}
    if branch_id:
        user_query["branch_id"] = branch_id
    users = await db.users.find(user_query, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "role": 1}).to_list(500)
    user_map = {u["employee_id"]: u for u in users}
    emp_ids = list(user_map.keys())

    # Get all daily SOPs
    daily_sops = await db.sops.find(
        {"status": "active", "requires_daily_checklist": True},
        {"_id": 0, "sop_code": 1, "title": 1, "steps": 1, "roles_applicable": 1}
    ).to_list(100)

    # Get all time windows
    all_tw = await db.sop_time_windows.find({}, {"_id": 0}).to_list(500)
    tw_map = {f"{tw['sop_code']}_{tw['step_no']}": tw for tw in all_tw}

    # Get completions in range
    completions = await db.sop_daily_completions.find(
        {"completed_date": {"$gte": start, "$lte": end}, "employee_id": {"$in": emp_ids}},
        {"_id": 0}
    ).to_list(50000)

    # Build compliance data per employee
    employee_compliance = {}
    branch_compliance = {}

    # Count total daily tasks per employee (based on role match + acknowledged SOPs)
    ack_cursor = db.sop_acknowledgments.find(
        {"employee_id": {"$in": emp_ids}},
        {"_id": 0, "employee_id": 1, "sop_code": 1}
    )
    ack_list = await ack_cursor.to_list(10000)
    ack_map = {}
    for a in ack_list:
        ack_map.setdefault(a["employee_id"], set()).add(a["sop_code"])

    # Calculate number of business days in range
    days_count = max((end - start).days + 1, 1)

    for emp_id, user_info in user_map.items():
        role = user_info.get("role", "employee")
        branch = user_info.get("branch_id", "Unknown")
        emp_acks = ack_map.get(emp_id, set())

        total_steps = 0
        for sop in daily_sops:
            if sop["sop_code"] in emp_acks:
                roles = sop.get("roles_applicable", [])
                if role in roles or "all" in roles:
                    total_steps += len(sop.get("steps", []))

        if total_steps == 0:
            continue

        # Get this employee's completions
        emp_completions = [c for c in completions if c["employee_id"] == emp_id]

        on_time = 0
        late = 0
        completed_no_window = 0
        for comp in emp_completions:
            task_key = f"{comp['sop_code']}_{comp['step_no']}"
            tw = tw_map.get(task_key)
            if tw:
                comp_time = comp.get("completed_at", comp.get("completed_date"))
                if comp_time:
                    comp_uae_minutes = ((comp_time.hour + 4) % 24) * 60 + comp_time.minute
                    start_parts = tw["start_time"].split(":")
                    end_parts = tw["end_time"].split(":")
                    tw_start = int(start_parts[0]) * 60 + int(start_parts[1])
                    tw_end = int(end_parts[0]) * 60 + int(end_parts[1])
                    if tw_start <= comp_uae_minutes <= tw_end:
                        on_time += 1
                    else:
                        late += 1
                else:
                    completed_no_window += 1
            else:
                completed_no_window += 1

        total_expected = total_steps * days_count
        total_completed = len(emp_completions)
        missed = max(total_expected - total_completed, 0)
        compliance_pct = round((on_time / max(total_expected, 1)) * 100, 1)

        emp_data = {
            "employee_id": emp_id,
            "name": user_info.get("name", emp_id),
            "branch_id": branch,
            "role": role,
            "total_expected": total_expected,
            "total_completed": total_completed,
            "on_time": on_time,
            "late": late,
            "completed_no_window": completed_no_window,
            "missed": missed,
            "compliance_pct": compliance_pct
        }
        employee_compliance[emp_id] = emp_data

        # Aggregate by branch
        if branch not in branch_compliance:
            branch_compliance[branch] = {
                "branch_id": branch,
                "total_expected": 0, "total_completed": 0,
                "on_time": 0, "late": 0, "missed": 0, "employees": 0
            }
        bc = branch_compliance[branch]
        bc["total_expected"] += total_expected
        bc["total_completed"] += total_completed
        bc["on_time"] += on_time
        bc["late"] += late
        bc["missed"] += missed
        bc["employees"] += 1

    # Calculate branch compliance percentages
    for bid, bc in branch_compliance.items():
        bc["compliance_pct"] = round((bc["on_time"] / max(bc["total_expected"], 1)) * 100, 1)

    # Sort employees by compliance (worst first)
    sorted_employees = sorted(employee_compliance.values(), key=lambda x: x["compliance_pct"])
    sorted_branches = sorted(branch_compliance.values(), key=lambda x: x["compliance_pct"])

    # Get branches info
    branches = await db.branches.find({"branch_id": {"$ne": "HO"}}, {"_id": 0, "branch_id": 1, "name": 1}).to_list(100)
    branch_names = {b["branch_id"]: b.get("name", b["branch_id"]) for b in branches}
    for emp in sorted_employees:
        emp["branch_name"] = branch_names.get(emp["branch_id"], emp["branch_id"])
    for bc in sorted_branches:
        bc["branch_name"] = branch_names.get(bc["branch_id"], bc["branch_id"])

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat(), "days": days_count},
        "summary": {
            "total_employees_tracked": len(employee_compliance),
            "total_branches": len(branch_compliance),
            "overall_on_time": sum(e["on_time"] for e in employee_compliance.values()),
            "overall_late": sum(e["late"] for e in employee_compliance.values()),
            "overall_missed": sum(e["missed"] for e in employee_compliance.values()),
            "overall_compliance_pct": round(
                (sum(e["on_time"] for e in employee_compliance.values()) /
                 max(sum(e["total_expected"] for e in employee_compliance.values()), 1)) * 100, 1
            )
        },
        "by_branch": sorted_branches,
        "by_employee": sorted_employees
    }


# ==================== SOP TIME WINDOWS ====================

@router.post("/sops/time-windows")
async def set_time_window(config: SOPTimeWindowConfig):
    """Set a time window for a specific SOP step"""
    # Validate SOP exists
    sop = await db.sops.find_one({"sop_code": config.sop_code})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")

    # Validate time format
    for t in [config.start_time, config.end_time]:
        try:
            parts = t.split(":")
            h, m = int(parts[0]), int(parts[1])
            if not (0 <= h <= 23 and 0 <= m <= 59):
                raise ValueError
        except (ValueError, IndexError):
            raise HTTPException(status_code=400, detail=f"Invalid time format: {t}. Use HH:MM (24h)")

    # Upsert time window
    await db.sop_time_windows.update_one(
        {"sop_code": config.sop_code, "step_no": config.step_no},
        {"$set": {
            "sop_code": config.sop_code,
            "step_no": config.step_no,
            "start_time": config.start_time,
            "end_time": config.end_time,
            "is_strict": config.is_strict,
            "updated_at": datetime.utcnow()
        }},
        upsert=True
    )

    return {"message": "Time window configured", "sop_code": config.sop_code, "step_no": config.step_no}

@router.post("/sops/time-windows/bulk")
async def set_time_windows_bulk(data: SOPTimeWindowBulk):
    """Set time windows for multiple steps of an SOP at once"""
    sop = await db.sops.find_one({"sop_code": data.sop_code})
    if not sop:
        raise HTTPException(status_code=404, detail="SOP not found")

    updated = 0
    for tw in data.time_windows:
        step_no = tw.get("step_no")
        start_time = tw.get("start_time", "")
        end_time = tw.get("end_time", "")
        is_strict = tw.get("is_strict", True)

        if not start_time or not end_time:
            # Remove time window if times are empty
            await db.sop_time_windows.delete_one({"sop_code": data.sop_code, "step_no": step_no})
            updated += 1
            continue

        await db.sop_time_windows.update_one(
            {"sop_code": data.sop_code, "step_no": step_no},
            {"$set": {
                "sop_code": data.sop_code,
                "step_no": step_no,
                "start_time": start_time,
                "end_time": end_time,
                "is_strict": is_strict,
                "updated_at": datetime.utcnow()
            }},
            upsert=True
        )
        updated += 1

    return {"message": f"Updated {updated} time windows for {data.sop_code}", "count": updated}

@router.get("/sops/{sop_code}/time-windows")
async def get_time_windows(sop_code: str):
    """Get all time windows configured for an SOP"""
    windows = await db.sop_time_windows.find(
        {"sop_code": sop_code},
        {"_id": 0}
    ).to_list(100)
    return {"sop_code": sop_code, "time_windows": windows}

@router.delete("/sops/{sop_code}/time-windows/{step_no}")
async def delete_time_window(sop_code: str, step_no: int):
    """Remove a time window for a specific SOP step"""
    result = await db.sop_time_windows.delete_one({"sop_code": sop_code, "step_no": step_no})
    if result.deleted_count == 0:
        return {"message": "No time window found", "deleted": False}
    return {"message": "Time window removed", "deleted": True}

@router.get("/sops/time-windows/all")
async def get_all_time_windows():
    """Get all configured time windows across all SOPs"""
    windows = await db.sop_time_windows.find({}, {"_id": 0}).to_list(1000)
    # Group by sop_code
    grouped = {}
    for w in windows:
        code = w["sop_code"]
        if code not in grouped:
            grouped[code] = []
        grouped[code].append(w)
    return {"time_windows": grouped, "total": len(windows)}


# ==================== AI-POWERED PDF TO SOP ====================

@router.post("/sops/generate-from-pdf")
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
    try:
        from openai import OpenAI
    except ImportError:
        OpenAI = None
    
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
            ).with_model("openai", "gpt-5.2")
            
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

@router.post("/sops/save-generated")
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


# ==================== AI SOP GENERATOR (Text Prompt) ====================

class AISopRequest(BaseModel):
    topic: str = Field(..., min_length=5, description="SOP topic or description")
    category: str = Field(default="store_operations")
    department: str = Field(default="General")
    detail_level: str = Field(default="standard", description="brief, standard, or detailed")
    created_by: str = Field(default="SYSTEM")

@router.post("/sops/ai-generate-from-text")
async def ai_generate_sop_from_text(req: AISopRequest):
    """
    Generate a complete SOP from a text topic/description using AI (GPT-5.2).
    Access: Admin and COO only.
    """
    if not EMERGENT_AVAILABLE or LlmChat is None:
        raise HTTPException(status_code=503, detail="AI service not available. Please check Emergent LLM configuration.")

    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"sop_gen_{uuid.uuid4()}",
            system_message="You are an expert SOP writer for Nishka Jewellery, a luxury jewellery retail chain in UAE. Create professional, actionable Standard Operating Procedures. Respond ONLY with valid JSON."
        ).with_model("openai", "gpt-5.2")

        step_count = "3-5" if req.detail_level == "brief" else "5-10" if req.detail_level == "standard" else "8-15"

        prompt = f"""Generate a complete Standard Operating Procedure (SOP) for the following topic:

TOPIC: {req.topic}
CATEGORY: {req.category}
DEPARTMENT: {req.department}
DETAIL LEVEL: {req.detail_level}

Create a JSON response with this exact structure:
{{
    "title": "Clear professional title for the SOP",
    "description": "2-3 sentence description of the procedure's purpose and scope",
    "steps": [
        {{"step_no": 1, "step_title": "Step title", "step_description": "Detailed description of what to do, including any specific measurements, timings, or quality standards"}},
        {{"step_no": 2, "step_title": "Step title", "step_description": "Detailed description"}}
    ],
    "suggested_roles": ["employee", "manager"],
    "key_points": ["Important point 1", "Important point 2"],
    "estimated_time": "15 minutes",
    "safety_notes": ["Any safety or compliance notes"],
    "quality_checks": ["Quality checkpoint 1"]
}}

Guidelines:
- Create {step_count} clear, actionable steps appropriate for jewellery retail
- Each step should be specific, measurable, and include standards
- Use professional language suitable for UAE luxury retail
- Suggest roles from: employee, manager, director, hr, coo, chairman
- Include relevant safety and quality checks for jewellery operations
- Consider UAE regulations and cultural norms where applicable

Respond with ONLY the JSON object, nothing else."""

        user_message = UserMessage(text=prompt)
        ai_response = await chat.send_message(user_message)

        # Parse AI response
        import json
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
        except json.JSONDecodeError:
            return {
                "success": False,
                "message": "AI generated invalid format. Please try again.",
                "ai_response": clean_response[:1000],
                "sop_draft": None
            }

        # Generate SOP code
        cat_prefix = {
            "store_operations": "STORE", "sales": "SALES", "inventory": "INV",
            "security": "SEC", "finance": "FIN", "hr": "HR",
            "customer_service": "CUST", "quality": "QC", "maintenance": "MAINT"
        }.get(req.category, "GEN")

        sop_code = f"SOP-{cat_prefix}-{uuid.uuid4().hex[:4].upper()}"

        # Create SOP document
        now = datetime.now()
        sop_doc = {
            "sop_code": sop_code,
            "title": sop_data.get("title", req.topic),
            "category": req.category,
            "department": req.department,
            "country_scope": "Global",
            "description": sop_data.get("description", ""),
            "steps": sop_data.get("steps", []),
            "roles_applicable": sop_data.get("suggested_roles", ["employee", "manager"]),
            "status": "draft",
            "version": "1.0",
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "requires_daily_checklist": False,
            "ai_generated": True,
            "ai_metadata": {
                "topic": req.topic,
                "detail_level": req.detail_level,
                "model": "gpt-5.2",
                "key_points": sop_data.get("key_points", []),
                "estimated_time": sop_data.get("estimated_time", ""),
                "safety_notes": sop_data.get("safety_notes", []),
                "quality_checks": sop_data.get("quality_checks", [])
            }
        }

        return {
            "success": True,
            "message": "SOP generated successfully. Review and save when ready.",
            "sop_draft": sop_doc
        }

    except Exception as e:
        logging.error(f"AI SOP generation error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"AI generation failed: {str(e)}")


@router.post("/sops/ai-save")
async def save_ai_generated_sop(sop_data: Dict[str, Any]):
    """Save an AI-generated SOP to the database (after review/edit)."""
    required = ["sop_code", "title", "steps"]
    for f in required:
        if f not in sop_data:
            raise HTTPException(status_code=400, detail=f"Missing required field: {f}")

    sop_data["status"] = sop_data.get("status", "draft")
    sop_data["updated_at"] = datetime.now().isoformat()
    if "created_at" not in sop_data:
        sop_data["created_at"] = datetime.now().isoformat()

    await db.sops.insert_one(sop_data)
    sop_data.pop("_id", None)

    return {"success": True, "message": "SOP saved", "sop": sop_data}
