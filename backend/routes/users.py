from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Request, Body
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
from bson import ObjectId
import uuid
import logging
import re

logger = logging.getLogger(__name__)

from database import db
from helpers.serialize import serialize_doc
from helpers.auth import hash_password, verify_password, default_password_from_dob, derive_initial_password
from helpers.permissions import verify_permission, is_full_access, can_download
from helpers.audit import log_audit
from helpers.session_auth import current_actor, actor_id, actor_rank, actor_outranks, require_actor_permission, get_user_cached, bump_session_epoch, invalidate_user_cache

# Fields only an employees-admin may set on someone else's record.
_PRIVILEGED_EMPLOYEE_FIELDS = {
    "is_admin", "role", "portal_access", "portal_branches", "crm_view_all", "crm_branches",
    "password", "employee_id", "must_change_password", "is_active", "salesperson_codes",
    "assigned_branches", "always_include_in_targets", "exclude_from_targets", "attendance_exempt",
}
_PII_VIEW_ROLES = {"hr", "coo", "chairman", "md"}


async def _gate_employee_write(request: Request, target_id: str, fields: dict) -> None:
    """Employees-admins (RBAC employees.update / is_admin / full access) may edit
    anyone. Management may edit a subordinate they outrank, but never the
    privileged fields. Everyone else: 403."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) >= 1000 or await verify_permission(actor["employee_id"], "employees", "update"):
        return
    target = await get_user_cached(target_id)
    if target is not None and actor_outranks(actor, target):
        touched = _PRIVILEGED_EMPLOYEE_FIELDS.intersection(fields.keys())
        if touched:
            raise HTTPException(status_code=403, detail=f"Only an employees administrator can change: {', '.join(sorted(touched))}")
        return
    raise HTTPException(status_code=403, detail="You do not have permission to edit this employee")


async def _gate_employee_pii_view(request: Request, target_id: str) -> None:
    """pt.288 — full records open only for the owner allow-list (007, JIJI 110),
    SuperAdmin, or the employee themself. Everyone else gets the directory view."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not await can_view_full_profile_async(actor, target_id):
        raise HTTPException(status_code=403, detail="You do not have permission to view this employee's full record")


async def _directory_view(request: Request, users: list) -> list:
    """Strip private fields for callers outside the profile allow-list (own record stays intact)."""
    actor = current_actor(request)
    if await can_view_full_profile_async(actor):
        return users
    me = str(actor.get("employee_id") or "")
    return [u if u.get("employee_id") == me else scrub_profile(u) for u in users]


async def _own_team_only(request: Request, owner_id: str) -> None:
    """A team list belongs to the person it is built for — or to someone senior to them (HR / admins: anyone's)."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if str(actor.get("employee_id")) == str(owner_id) or actor_rank(actor) >= 999:
        return
    if not actor_outranks(actor, await get_user_cached(str(owner_id))):
        raise HTTPException(status_code=403, detail="You can only open your own team")
from helpers.notifications import create_notification
from helpers.branch_scope import normalize_branch
from helpers.transfers import SENIOR_ROLES, fill_blank_heads
from helpers.privacy import can_view_full_profile, can_view_full_profile_async, scrub_profile

router = APIRouter(prefix="/api", tags=["Users"])

import time as _time
# Short-TTL in-memory cache for the /users list. The full employee list (up to
# ~1000 docs, ~270KB) is re-fetched + re-serialized on every call; under
# concurrent preview load these reads queued behind CPU-bound aggregations and
# occasionally hit the ingress timeout. Repeat/concurrent identical reads now
# return instantly from memory. Any employee WRITE calls _bump_users_cache() so
# edits are reflected at once; the TTL self-heals any missed invalidation.
_USERS_CACHE: Dict[tuple, tuple] = {}
_USERS_TTL = 90.0


def _bump_users_cache():
    _USERS_CACHE.clear()


# pt.190 — Photo Size Guard. Avatars are auto-downscaled, but this is the
# belt-and-suspenders check on every write path so a single oversized/mislabeled
# blob can never be persisted and slow reads for everyone again.
MAX_AVATAR_STORED_BYTES = 300 * 1024  # ~300KB (a downscaled JPEG is ~10-45KB)


def _guard_avatar(value):
    """Return a safe-to-store avatar value: downscale base64 images, keep short
    URLs as-is, and reject anything still too large with a friendly message."""
    if not isinstance(value, str) or not value:
        return value
    looks_base64 = value.startswith("data:image") or (
        len(value) > 1024 and re.match(r'^[A-Za-z0-9+/=\s]+$', value[:120]) is not None
    )
    if looks_base64:
        from helpers.avatar import downscale_data_uri
        try:
            return downscale_data_uri(value)
        except Exception:
            if len(value) > MAX_AVATAR_STORED_BYTES:
                raise HTTPException(
                    status_code=400,
                    detail="That photo couldn't be processed and is too large to store. Please upload a standard JPG or PNG image.",
                )
            return value
    # Plain URL or short string
    if len(value) > MAX_AVATAR_STORED_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Profile photo data is too large. Please upload a standard image (it will be optimized automatically).",
        )
    return value



# Phone validation - UAE 9 digits, India 10, etc.
PHONE_RULES = {
    '+971': {'name': 'UAE', 'digits': 9},
    '+91': {'name': 'India', 'digits': 10},
    '+966': {'name': 'Saudi', 'digits': 9},
    '+968': {'name': 'Oman', 'digits': 8},
    '+973': {'name': 'Bahrain', 'digits': 8},
    '+974': {'name': 'Qatar', 'digits': 8},
    '+965': {'name': 'Kuwait', 'digits': 8},
    '+44': {'name': 'UK', 'digits': 10},
    '+1': {'name': 'US/CA', 'digits': 10},
    '+63': {'name': 'Philippines', 'digits': 10},
    '+92': {'name': 'Pakistan', 'digits': 10},
    '+880': {'name': 'Bangladesh', 'digits': 10},
    '+977': {'name': 'Nepal', 'digits': 10},
    '+94': {'name': 'Sri Lanka', 'digits': 9},
    '+62': {'name': 'Indonesia', 'digits': 12},
    '+20': {'name': 'Egypt', 'digits': 10},
    '+86': {'name': 'China', 'digits': 11},
    '+962': {'name': 'Jordan', 'digits': 9},
    '+961': {'name': 'Lebanon', 'digits': 8},
}

def validate_phone(phone: str, field_name: str = "Phone") -> str:
    """Validate phone number format. Returns error message or empty string if valid."""
    if not phone:
        return ""
    cleaned = re.sub(r'[\s\-]', '', phone.strip())
    if not cleaned.startswith('+'):
        return f"{field_name}: Must start with country code (e.g. +971)"
    
    # Find matching country code (longest match first)
    matched_code = None
    for code in sorted(PHONE_RULES.keys(), key=len, reverse=True):
        if cleaned.startswith(code):
            matched_code = code
            break
    
    if not matched_code:
        return f"{field_name}: Unrecognized country code"
    
    digits = cleaned[len(matched_code):]
    rule = PHONE_RULES[matched_code]
    
    if not digits.isdigit():
        return f"{field_name}: Only digits allowed after country code"
    
    if len(digits) != rule['digits']:
        return f"{field_name}: {matched_code} ({rule['name']}) requires exactly {rule['digits']} digits, got {len(digits)}"
    
    return ""


def validate_all_phones(data: dict) -> list:
    """Validate all phone fields in user data. Returns list of error messages."""
    errors = []
    phone_fields = {
        'mobile_number': 'Mobile Number',
        'official_mobile': 'Official Mobile',
        'personal_mobile': 'Personal Mobile',
        'alternate_phone': 'Alternate Phone',
        'emergency_contact_phone': 'Emergency Contact Phone',
        'emergency_contact_number': 'Emergency Contact Number',
        'phone': 'Phone',
        'work_phone': 'Work Phone',
    }
    for field, label in phone_fields.items():
        val = data.get(field)
        if val and isinstance(val, str) and val.strip():
            err = validate_phone(val, label)
            if err:
                errors.append(err)
    return errors


def validate_email(email: str, field_name: str = "Email") -> str:
    """Validate email format. Returns error message or empty string if valid."""
    if not email:
        return ""
    email = email.strip()
    if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
        return f"{field_name}: Invalid email format"
    from helpers.security_alerts import email_typo_suggestion  # pt.264 — "@gamil.com" bounces
    sug = email_typo_suggestion(email)
    if sug:
        return f"{field_name}: '{email.rsplit('@', 1)[-1]}' looks like a typo — did you mean @{sug}?"
    return ""


def validate_all_emails(data: dict) -> list:
    """Validate all email fields in user data. Returns list of error messages."""
    errors = []
    email_fields = {
        'email': 'Email',
        'work_email': 'Work Email',
        'personal_email': 'Personal Email',
    }
    for field, label in email_fields.items():
        val = data.get(field)
        if val and isinstance(val, str) and val.strip():
            err = validate_email(val, label)
            if err:
                errors.append(err)
    # pt.174/pt.210 — the Official (Work) Email must be a company-group domain
    # (nishkajewellery.com or morickapgroup.com — see helpers.email_settings).
    from helpers.email_settings import is_official_email, COMPANY_EMAIL_DOMAINS
    wk = (data.get("work_email") or "").strip().lower()
    if wk and not is_official_email(wk):
        allowed = " or ".join("@" + d for d in COMPANY_EMAIL_DOMAINS)
        errors.append(f"Work Email (Official) must be a company address ({allowed})")
    return errors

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
    last_name: Optional[str] = None   # pt.614 — some employees have a single name
    personal_email: Optional[str] = None
    work_email: Optional[str] = None
    mobile_number: Optional[str] = None
    official_mobile: Optional[str] = None
    personal_mobile: Optional[str] = None
    alternate_phone: Optional[str] = None
    mobile_country_code: Optional[str] = None
    alternate_country_code: Optional[str] = None
    emergency_country_code: Optional[str] = None
    hobbies: Optional[List[str]] = None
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
    # Structured address fields (frontend sends these as dicts)
    uae_address: Optional[dict] = None  # {house_no, building, street, area, emirate, landmark, postal_code}
    home_address: Optional[dict] = None  # {address_line1, address_line2, city, state, country, postal_code}
    
    # === IDENTITY DOCUMENTS (UAE) ===
    passport_number: Optional[str] = None
    passport_issue_date: Optional[str] = None
    passport_expiry: Optional[str] = None
    passport_issue_country: Optional[str] = None
    emirates_id: Optional[str] = None
    emirates_id_issue_date: Optional[str] = None
    emirates_id_expiry: Optional[str] = None
    visa_number: Optional[str] = None
    visa_type: Optional[str] = None  # Employment, Visit, Residence
    visa_issue_date: Optional[str] = None
    visa_expiry: Optional[str] = None
    labour_card_number: Optional[str] = None
    labour_card_expiry: Optional[str] = None
    
    # === EMPLOYMENT INFORMATION ===
    branch_id: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    role: str  # System role for access
    date_of_joining: Optional[str] = None
    raise_joiner_kit: Optional[bool] = True  # pt.340 — HR may untick "raise the kit automatically on save"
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
    other_allowance: Optional[float] = None
    other_allowances: Optional[float] = None
    special_allowance: Optional[float] = None   # pt.592
    gross_pay: Optional[float] = None
    monthly_ctc: Optional[float] = None
    yearly_ctc: Optional[float] = None
    salary_structure: Optional[str] = None
    payment_mode: Optional[str] = None  # bank_transfer, cash, wps
    pay_frequency: Optional[str] = "monthly"  # monthly, weekly, bi-weekly
    
    # === ADDITIONAL PERSONAL ===
    division: Optional[str] = None
    section: Optional[str] = None
    grade: Optional[str] = None
    religion: Optional[str] = None
    blood_group: Optional[str] = None
    mother_tongue: Optional[str] = None
    payroll_group: Optional[str] = None
    employment_category: Optional[str] = None
    country: Optional[str] = None
    work_phone: Optional[str] = None
    visa_company: Optional[str] = None
    years_of_service: Optional[str] = None
    age: Optional[str] = None
    
    # === LABOUR CARD ===
    labour_id: Optional[str] = None
    labour_card_issue_date: Optional[str] = None
    labour_card_expiry: Optional[str] = None
    mol_number: Optional[str] = None
    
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
    attendance_exempt: Optional[bool] = None  # pt.524 — "No punch needed"
    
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
    model_config = ConfigDict(extra="ignore")
    id: Optional[str] = None
    employee_id: str
    name: str
    email: Optional[str] = None
    work_email: Optional[str] = None
    personal_email: Optional[str] = None
    role: str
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
    is_admin: Optional[bool] = False
    # Per-user portal module whitelist. Empty list = use is_admin gating
    # (existing behaviour). Non-empty = user can only see / use the listed
    # portal modules — used by the Accounts team to access Sales Analysis
    # + Sales Dashboard without granting full admin.
    portal_access: Optional[list[str]] = None
    # Optional branch-scope for portal users. Empty/null = unrestricted
    # (see all branches). Non-empty = the user can only view data for
    # the listed branches via the Sales Dashboard / Reports. Designed for
    # per-branch accountants who upload + audit only their own branch.
    portal_branches: Optional[list[str]] = None
    is_active: Optional[bool] = True
    status: Optional[str] = "active"
    created_at: datetime = Field(default_factory=datetime.utcnow)

class UserLogin(BaseModel):
    employee_id: str
    password: str

class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = None
    email: Optional[str] = None
    work_email: Optional[str] = None
    personal_email: Optional[str] = None
    role: Optional[str] = None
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
    # Personal details
    mobile_number: Optional[str] = None
    official_mobile: Optional[str] = None
    personal_mobile: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    nationality: Optional[str] = None
    blood_group: Optional[str] = None
    address: Optional[str] = None
    # Emergency contact
    emergency_contact_name: Optional[str] = None
    emergency_contact_number: Optional[str] = None
    # Documents
    passport_number: Optional[str] = None
    passport_issue_date: Optional[str] = None
    passport_expiry: Optional[str] = None
    visa_number: Optional[str] = None
    visa_issue_date: Optional[str] = None
    visa_expiry: Optional[str] = None
    emirates_id: Optional[str] = None
    emirates_id_issue_date: Optional[str] = None
    emirates_id_expiry: Optional[str] = None
    date_of_joining: Optional[str] = None
    # pt.403 — sales-visibility scope (Permission Center → Employee Branch Assignments). These were silently DROPPED by
    # `extra="ignore"` before, so "Save Assignments" answered 200 but never saved.
    assigned_branches: Optional[List[str]] = None
    can_view_all_branches: Optional[bool] = None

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


HEAD_OFFICE_BRANCH_ID = "HEAD_OFFICE"

def _is_head_office_user(user_dict: Dict[str, Any]) -> bool:
    branch = (user_dict.get("branch_id") or "").strip().upper()
    # Only HEAD_OFFICE branch users are considered Head Office users
    return branch == HEAD_OFFICE_BRANCH_ID.upper()

async def _validate_user_hierarchy(user_dict: Dict[str, Any], is_update: bool = False):
    """Validate hierarchy based on department/branch.

    Retail:
      director_id required for manager/employee.
      manager_id required for employee.

    Head Office:
      - role=hod: no hod_id required
      - role=manager: hod_id required
      - role=employee: hod_id + manager_id required
    
    When is_update=True, missing hierarchy fields are allowed (admin can set them later).
    """

    role = user_dict.get("role")
    # pt.451 — one spelling per store: 'Al Quoz' / 'QUOZ' / 'Meenabazar' are stored as the store's canonical name
    if user_dict.get("branch_id") and str(user_dict["branch_id"]).strip().upper() != HEAD_OFFICE_BRANCH_ID:
        user_dict["branch_id"] = normalize_branch(user_dict["branch_id"]) or user_dict["branch_id"]
    is_ho = _is_head_office_user(user_dict)

    # Ensure Head Office users are consistently tagged to HEAD_OFFICE branch
    if is_ho:
        user_dict["branch_id"] = HEAD_OFFICE_BRANCH_ID

    # Skip strict hierarchy checks during updates - admin can assign later
    if is_update:
        return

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


@router.post("/users", response_model=User)
async def create_user(user_data: UserCreate, request: Request, requested_by: Optional[str] = None):
    await require_actor_permission(request, "employees", "add")
    
    existing_user = await db.users.find_one({"employee_id": user_data.employee_id})
    if existing_user:
        raise HTTPException(status_code=400, detail="Employee ID already exists")

    user_dict = user_data.dict()
    # v213.93 — canonical role is always lowercase (role checks are case-sensitive).
    if user_dict.get("role"):
        user_dict["role"] = str(user_dict["role"]).strip().lower()

    # pt.190 — Photo Size Guard: downscale inline base64 avatar; reject oversized.
    if user_dict.get("profile_picture"):
        user_dict["profile_picture"] = _guard_avatar(user_dict["profile_picture"])

    # Validate hierarchy rules for Retail vs Head Office
    await _validate_user_hierarchy(user_dict)

    user_dict["password"] = hash_password(user_data.password)
    user_dict["created_at"] = datetime.utcnow()

    result = await db.users.insert_one(user_dict)
    _bump_users_cache()
    for _f in await fill_blank_heads([user_dict.get("employee_id")]):
        user_dict.update({k: _f[k] for k in ("director_id", "manager_id") if k in _f})
    user_dict["id"] = str(result.inserted_id)
    user_dict.pop("_id", None)
    user_dict.pop("password")

    return user_dict


# ── Branch-director inheritance (pt.104) ─────────────────────────────────────
# Every retail staff member should sit under their branch's configured director
# (Branch Management → Store Director) WITHOUT anyone hand-assigning them one by
# one. These helpers resolve a branch's director from the branch master and are
# wired into employee create + update so a new hire / transfer auto-inherits it.
_NON_INHERIT_DIRECTOR_ROLES = SENIOR_ROLES


async def drop_unticked_director_heads(employee_id: str, before: list, after: list, heads_shown: Optional[list] = None) -> list:
    """pt.489 — unticking a store in Assigned Branches also removes the person as that store's Branch-Management
    director. `heads_shown` = the head stores the portal form showed ticked, so one missing from `after` was unticked."""
    def _n(b):
        return normalize_branch(b) if b else None
    after_set = {x for x in (_n(b) for b in (after or [])) if x}
    shown = {x for x in (_n(b) for b in (heads_shown or [])) if x}
    removed = ({x for x in (_n(b) for b in (before or [])) if x} | shown) - after_set
    cleared = []
    async for m in db.masters.find({"master_type": "branch", "metadata.director_id": employee_id}, {"_id": 0, "item_id": 1, "value": 1, "metadata.branch_id": 1}):
        names = {x for x in (_n(m.get("value")), _n((m.get("metadata") or {}).get("branch_id"))) if x}
        if names & removed:
            await db.masters.update_one({"item_id": m["item_id"]}, {"$set": {"metadata.director_id": ""}})
            cleared.append(str(m.get("value") or ""))
    if cleared:
        from helpers.branch_sync import sync_branches_from_masters
        await sync_branches_from_masters()
        from routes.branches import _bump_branches_cache
        _bump_branches_cache()
        await log_audit(employee_id=employee_id, action="store_director_removed",
                        details=f"{employee_id} unticked {', '.join(cleared)} in Assigned Branches → no longer Branch-Management director there")
    return cleared


async def resolve_branch_director(branch_id: str) -> Optional[str]:
    """employee_id of the director configured on this branch's master
    (metadata.director_id), or None. Matches any branch spelling variant."""
    if not branch_id:
        return None
    want = normalize_branch(branch_id)
    if not want:
        return None
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = m.get("metadata") or {}
        cand = normalize_branch(meta.get("branch_id") or m.get("value") or "")
        if cand and cand == want:
            did = str(meta.get("director_id") or "").strip()
            return did or None
    return None


async def auto_fill_branch_director(doc: dict) -> None:
    """When `doc` is a retail staff member (non-senior role) with no explicit
    director_id, stamp the branch's configured director in-place."""
    role = (doc.get("role") or "").lower()
    if role in _NON_INHERIT_DIRECTOR_ROLES:
        return
    if str(doc.get("director_id") or "").strip():
        return  # an explicit assignment always wins
    did = await resolve_branch_director(doc.get("branch_id") or "")
    if did and did != doc.get("employee_id"):
        doc["director_id"] = did


# pt.260 — Visit-visa & employment-status rules (shared by create + update)
EMPLOYMENT_STATUSES = ["VISIT VISA", "PROBATION", "CONFIRMED", "NOTICE PERIOD"]
_DMY_RE = re.compile(r'^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$')


def _iso_or_none(v):
    if not v or not isinstance(v, str):
        return None
    m = _DMY_RE.match(v.strip())
    if m:
        return f"{m.group(3)}-{m.group(2).zfill(2)}-{m.group(1).zfill(2)}"
    return v.strip()[:10] if re.match(r'^\d{4}-\d{2}-\d{2}', v.strip()) else None


def _doj_plus_6_months(doj_iso: str) -> str:
    """YYYY-MM-DD + 6 calendar months (day clamped to month end)."""
    import calendar
    d0 = datetime.strptime(doj_iso, "%Y-%m-%d")
    m = d0.month + 6
    y = d0.year + (m - 1) // 12
    m = (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}-{min(d0.day, calendar.monthrange(y, m)[1]):02d}"


def _apply_visa_status_rules(data: dict, existing: Optional[dict] = None) -> None:
    """Mutates `data` in place. Rules:
    • Employment Type = VISIT VISA → Visa Expiry is mandatory (60/90/100-day visas
      must be tracked) and Employment Status is forced to VISIT VISA.
    • Employment Status (employment_category) must be one of EMPLOYMENT_STATUSES
      (legacy master values TEMPORARY/RESIGNED/TERMINATED stay allowed).
    • Status PROBATION with no end date → default = Date of Joining + 6 months."""
    ex = existing or {}
    etype = str((data.get("employment_type") if "employment_type" in data else ex.get("employment_type")) or "").strip().upper()
    if "employment_category" in data and isinstance(data["employment_category"], str):
        data["employment_category"] = data["employment_category"].strip().upper() or None
    status = data.get("employment_category") if "employment_category" in data else ex.get("employment_category")
    status = (status or "").upper() or None
    if etype == "VISIT VISA":
        vexp = _iso_or_none(data.get("visa_expiry")) if "visa_expiry" in data else _iso_or_none(ex.get("visa_expiry"))
        if not vexp:
            raise HTTPException(status_code=400, detail="Visa Expiry date is required when Employment Type is VISIT VISA (visit visas run 60–100 days and must be tracked)")
        if status != "VISIT VISA":
            data["employment_category"] = "VISIT VISA"
            status = "VISIT VISA"
    elif status == "VISIT VISA" and etype:
        raise HTTPException(status_code=400, detail="Employment Status 'Visit Visa' only applies when Employment Type is VISIT VISA — choose Probation or Confirmed")
    allowed = set(EMPLOYMENT_STATUSES) | {"TEMPORARY", "RESIGNED", "TERMINATED"}
    if status and status not in allowed:
        raise HTTPException(status_code=400, detail=f"Employment Status must be one of: {', '.join(EMPLOYMENT_STATUSES)}")
    if status == "PROBATION":
        pend = data.get("probation_end_date") if "probation_end_date" in data else ex.get("probation_end_date")
        if not pend:
            doj = _iso_or_none(data.get("date_of_joining") if "date_of_joining" in data else ex.get("date_of_joining"))
            if doj:
                try:
                    data["probation_end_date"] = _doj_plus_6_months(doj)
                except ValueError:
                    pass
    elif status == "CONFIRMED" and "employment_category" in data and not (data.get("confirmed_date") or ex.get("confirmed_date")):
        data["confirmed_date"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")


_MOBILE_KEYS = ("official_mobile", "personal_mobile", "mobile_number")


def _required_profile_gaps(data: dict, existing: Optional[dict] = None) -> list:
    """Mandatory profile fields: First Name, Date of Birth, at least one mobile (pt.614 — the last name is optional).
    On create every field is checked; on update only the keys sent are checked
    (mobiles are merged with the stored record so blanking one of two is fine)."""
    partial = existing is not None

    def _val(src, k):
        v = (src or {}).get(k)
        return str(v).strip() if v is not None else ""

    gaps = []
    for key, label in (("first_name", "First Name"), ("date_of_birth", "Date of Birth")):
        if (not partial or key in data) and not _val(data, key):
            gaps.append(label)
    if not partial or any(k in data for k in _MOBILE_KEYS):
        merged = {k: (_val(data, k) if k in data else _val(existing, k)) for k in _MOBILE_KEYS}
        if not any(merged.values()):
            gaps.append("Mobile (Official or Personal)")
    return gaps


@router.post("/employees/full")
async def create_employee_full(employee_data: EmployeeCreateFull, request: Request, requested_by: Optional[str] = None):
    """Create an employee with full personal, employment, and salary details"""
    import re
    # Validate employee_id: must be 3-4 digits
    if not re.match(r'^\d{3,4}$', employee_data.employee_id):
        raise HTTPException(status_code=400, detail="Employee ID must be 3 to 4 digits (numbers only)")
    
    await require_actor_permission(request, "employees", "add")
    
    existing_user = await db.users.find_one({"employee_id": employee_data.employee_id})
    if existing_user:
        raise HTTPException(status_code=400, detail="Employee ID already exists")
    if getattr(employee_data, "biometric_id", None):  # pt.504 — Punch ID (BioTime machine number) is one per person
        from routes.biotime_attendance import check_punch_id
        try:
            employee_data.biometric_id = await check_punch_id(employee_data.biometric_id, employee_data.employee_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    
    employee_dict = employee_data.dict()
    _raise_kit = employee_dict.pop("raise_joiner_kit", True)
    if _raise_kit is None:
        _raise_kit = True
    # v213.93 — canonical role is always lowercase (role checks are case-sensitive).
    if employee_dict.get("role"):
        employee_dict["role"] = str(employee_dict["role"]).strip().lower()
    
    # Validate phone numbers
    phone_errors = validate_all_phones(employee_dict)
    if phone_errors:
        raise HTTPException(status_code=400, detail="; ".join(phone_errors))
    
    # Validate email addresses
    email_errors = validate_all_emails(employee_dict)
    if email_errors:
        raise HTTPException(status_code=400, detail="; ".join(email_errors))

    _gaps = _required_profile_gaps(employee_dict)
    if _gaps:
        raise HTTPException(status_code=400, detail="Please fill required fields: " + ", ".join(_gaps))
    
    # Enforce UPPERCASE for all text fields except email (lowercase)
    TEXT_FIELDS_UPPER_CREATE = {"name", "first_name", "middle_name", "last_name", "nationality", "religion",
                         "mother_tongue", "blood_group", "address", "passport_name", "designation",
                         "department", "emergency_contact", "emergency_contact_name",
                         "emergency_contact_relationship", "passport_number", "visa_number",
                         "emirates_id", "labour_id", "bank_name", "bank_branch",
                         "marital_status", "gender", "employment_type", "grade", "section",
                         "insurance_provider", "coverage_type", "uniform_size",
                         "iban", "swift_code", "wps_person_id"}
    for field in TEXT_FIELDS_UPPER_CREATE:
        if field in employee_dict and isinstance(employee_dict[field], str):
            employee_dict[field] = employee_dict[field].strip().upper()
    # Normalize date fields: convert DD/MM/YYYY (or DD-MM-YYYY) to ISO YYYY-MM-DD
    _dmy_date_fields = ['date_of_birth','date_of_joining','passport_issue_date','passport_expiry',
                        'emirates_id_issue_date','emirates_id_expiry','visa_issue_date','visa_expiry',
                        'labour_card_expiry','insurance_card_expiry','probation_end_date','confirmed_date']
    for _df in _dmy_date_fields:
        _v = employee_dict.get(_df)
        if _v and isinstance(_v, str):
            _m = re.match(r'^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$', _v.strip())
            if _m:
                employee_dict[_df] = f"{_m.group(3)}-{_m.group(2).zfill(2)}-{_m.group(1).zfill(2)}"
    _apply_visa_status_rules(employee_dict)  # pt.260
    # Strip numbers from name fields
    NAME_FIELDS = {"name", "first_name", "middle_name", "last_name", "emergency_contact_name"}
    for field in NAME_FIELDS:
        if field in employee_dict and isinstance(employee_dict[field], str):
            employee_dict[field] = " ".join(re.sub(r'[0-9]', '', employee_dict[field]).split())   # pt.621 — single spaces only
    if "work_email" in employee_dict and isinstance(employee_dict["work_email"], str):
        employee_dict["work_email"] = employee_dict["work_email"].strip().lower()
    if "personal_email" in employee_dict and isinstance(employee_dict["personal_email"], str):
        employee_dict["personal_email"] = employee_dict["personal_email"].strip().lower()
    
    # Combine first, middle, last name into display name
    name_parts = [employee_data.first_name]
    if employee_data.middle_name:
        name_parts.append(employee_data.middle_name)
    if (employee_data.last_name or "").strip():
        name_parts.append(employee_data.last_name)
    employee_dict["name"] = " ".join(" ".join(name_parts).split())   # pt.621 — single spaces only (targets attach by this name)
    employee_dict["email"] = (employee_data.work_email or "").strip().lower() or None
    # Legacy `mobile_number` is kept only as a hidden fallback for notifications/OTP
    # (official → personal). The UI now collects just Official + Personal.
    if not employee_dict.get("mobile_number"):
        employee_dict["mobile_number"] = employee_dict.get("official_mobile") or employee_dict.get("personal_mobile")
    
    # Calculate gross salary
    basic = employee_data.basic_salary or 0
    housing = employee_data.housing_allowance or 0
    transport = employee_data.transport_allowance or 0
    food = employee_data.food_allowance or 0
    phone = employee_data.phone_allowance or 0
    other = employee_data.other_allowances or 0
    special = employee_data.special_allowance or 0
    employee_dict["gross_salary"] = basic + housing + transport + food + phone + other + special
    
    # Normalize assigned_branches via the canonical alias map so
    # typos like "MUSSAFAH" auto-correct to "MUSAFFAH" before save.
    # Also dedupes (set→list).
    if "assigned_branches" in employee_dict and isinstance(employee_dict["assigned_branches"], list):
        _normed = []
        _seen = set()
        for b in employee_dict["assigned_branches"]:
            if not b:
                continue
            n = normalize_branch(b)
            if n and n not in _seen:
                _seen.add(n)
                _normed.append(n)
        employee_dict["assigned_branches"] = _normed
    
    # Hash password — apply the standard default policy: Date of Birth as
    # DDMMYYYY when on record, otherwise the supplied password (fallback '1').
    # By line 557 date_of_birth is already normalised to ISO YYYY-MM-DD.
    employee_dict["password"] = hash_password(
        derive_initial_password(employee_dict.get("date_of_birth"), employee_data.password)
    )
    employee_dict["created_at"] = datetime.utcnow().isoformat()
    employee_dict["updated_at"] = datetime.utcnow().isoformat()
    employee_dict["status"] = "active"
    
    # Calculate document expiry alerts with configurable days from settings
    expiry_alerts = []
    today = datetime.utcnow().date()
    
    # Fetch dynamic expiry settings
    doc_expiry_settings = await db.settings.find_one({"setting_type": "document_expiry"}, {"_id": 0})
    doc_thresholds = doc_expiry_settings.get("config", {}) if doc_expiry_settings else {}
    
    def check_expiry(date_str, doc_name, doc_key):
        alert_days = doc_thresholds.get(doc_key, {}).get("due_days", 60)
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
            except Exception:
                pass
    
    check_expiry(employee_data.passport_expiry, "Passport", "passport")
    check_expiry(employee_data.emirates_id_expiry, "Emirates ID", "emirates_id")
    check_expiry(employee_data.visa_expiry, "Visa", "visa")
    check_expiry(employee_data.labour_card_expiry, "Labour Card", "labour_card")
    check_expiry(employee_data.insurance_card_expiry, "Medical Insurance", "insurance")
    
    employee_dict["document_expiry_alerts"] = expiry_alerts
    
    # pt.104 — auto-inherit the branch's configured director for retail staff
    # so a new hire lands on that director's Set-Targets grid automatically.
    await auto_fill_branch_director(employee_dict)
    
    result = await db.users.insert_one(employee_dict)
    try:  # pt.504 — machine punches already waiting for this person (same number / Punch ID) move to them
        from routes.biotime_attendance import remap_soon
        remap_soon()
    except Exception:  # noqa: BLE001
        pass
    _bump_users_cache()
    await fill_blank_heads([employee_dict.get("employee_id")])
    # pt.335 — joiner automation: kit requisition / IT setup ticket from the designation's role profile (fire-and-forget)
    try:
        from helpers.session_auth import current_actor
        from routes import procurement_alerts as _pa
        from routes.procurement_joiner import auto_raise_for_new_employee
        _act = dict(current_actor(request) or {})
        _me = await db.users.find_one({"employee_id": str(_act.get("employee_id") or "")}, {"_id": 0, "name": 1}) or {}
        _act["name"] = _act.get("name") or _me.get("name") or _act.get("employee_id")
        _pa.kick(auto_raise_for_new_employee({k: v for k, v in employee_dict.items() if k not in ("_id", "password")}, _act, raise_kit=bool(_raise_kit)))
    except Exception as _je:  # noqa: BLE001
        logging.getLogger(__name__).warning("[employees] joiner automation not started: %s", _je)
    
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


@router.get("/employees/next-id")
async def get_next_numeric_employee_id():
    """Get next sequential numeric employee ID (e.g., if max is 164, returns 165)"""
    all_users = await db.users.find({"is_test_account": {"$ne": True}}, {"employee_id": 1, "_id": 0}).to_list(None)
    max_num = 0
    for emp in all_users:
        try:
            num = int(emp.get("employee_id", ""))
            if num > max_num:
                max_num = num
        except (ValueError, TypeError):
            continue
    next_num = max_num + 1
    return {
        "next_number": next_num,
        "next_id": str(next_num)
    }

@router.get("/employees/next-id/{prefix}")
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
        except Exception:
            continue
    
    next_num = max_num + 1
    next_id = f"{prefix}{str(next_num).zfill(3)}"  # Zero-padded to 3 digits
    
    return {
        "prefix": prefix,
        "next_number": next_num,
        "next_id": next_id
    }

@router.get("/employees/generate-password-from-dob")
async def generate_password_from_dob(dob: str):
    """Generate the default password from date of birth as DDMMYYYY — the
    SINGLE source of truth used everywhere (account creation, import, admin
    reset-to-default). Falls back to '1' when the DOB is missing/unparseable."""
    return {"password": default_password_from_dob(dob), "format": "DDMMYYYY"}

@router.get("/celebrations/today")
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
            except Exception:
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
            except Exception:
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
            except Exception:
                pass
    
    # Count totals
    celebrations["total_celebrations"] = (
        len(celebrations["birthdays"]) +
        len(celebrations["wedding_anniversaries"]) +
        len(celebrations["work_anniversaries"])
    )
    celebrations["date"] = today.strftime("%Y-%m-%d")
    
    return celebrations

@router.get("/documents/expiring")
async def get_expiring_documents():
    """Get all documents expiring soon across all employees"""
    today = datetime.utcnow().date()
    
    # Fetch dynamic expiry settings from DB
    doc_expiry_settings = await db.settings.find_one({"setting_type": "document_expiry"}, {"_id": 0})
    doc_config = doc_expiry_settings.get("config", {}) if doc_expiry_settings else {}
    
    # Threshold days for each document type (from settings or defaults)
    thresholds = {
        "passport_expiry": {"name": "Passport", "days": doc_config.get("passport", {}).get("due_days", 180)},
        "emirates_id_expiry": {"name": "Emirates ID", "days": doc_config.get("emirates_id", {}).get("due_days", 60)},
        "visa_expiry": {"name": "Visa", "days": doc_config.get("visa", {}).get("due_days", 60)},
        "labour_card_expiry": {"name": "Labour Card", "days": doc_config.get("labour_card", {}).get("due_days", 60)},
        "insurance_card_expiry": {"name": "Medical Insurance", "days": doc_config.get("insurance", {}).get("due_days", 60)}
    }
    
    employees = await db.users.find(
        {"status": {"$ne": "inactive"}, "is_active": {"$ne": False}, "is_test_account": {"$ne": True}},  # pt.260 — resigned staff excluded · pt.528 QA accounts out
        {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "last_name": 1,
         "branch_id": 1, "department": 1,
         "passport_expiry": 1, "emirates_id_expiry": 1, "visa_expiry": 1,
         "labour_card_expiry": 1, "insurance_card_expiry": 1,
         "employment_type": 1, "employment_category": 1, "probation_end_date": 1}
    ).to_list(1000)
    
    expiring_docs = []
    
    for emp in employees:
        emp_name = emp.get("name") or f"{emp.get('first_name', '')} {emp.get('last_name', '')}".strip()
        # pt.260 — Visit visa with NO expiry recorded → flag so HR fills it in
        if (emp.get("employment_type") or "").upper() == "VISIT VISA" and not emp.get("visa_expiry"):
            expiring_docs.append({
                "employee_id": emp.get("employee_id"), "employee_name": emp_name,
                "branch_id": emp.get("branch_id"), "department": emp.get("department"),
                "document_type": "Visit Visa — expiry missing", "document_field": "visa_expiry",
                "expiry_date": None, "expiry_date_ddmm": "—", "days_until_expiry": None, "status": "critical",
            })
        # pt.260 — probation ending within 30 days
        if (emp.get("employment_category") or "").upper() == "PROBATION" and emp.get("probation_end_date"):
            try:
                pe = datetime.fromisoformat(str(emp["probation_end_date"]).replace('Z', '')).date()
                du = (pe - today).days
                if du <= 30:
                    expiring_docs.append({
                        "employee_id": emp.get("employee_id"), "employee_name": emp_name,
                        "branch_id": emp.get("branch_id"), "department": emp.get("department"),
                        "document_type": "Probation ends", "document_field": "probation_end_date",
                        "expiry_date": emp["probation_end_date"], "expiry_date_ddmm": pe.strftime("%d/%m/%Y"),  # date-fmt-ok
                        "days_until_expiry": du, "status": "expired" if du < 0 else "critical" if du <= 7 else "warning",
                    })
            except (ValueError, TypeError):
                pass
        
        for field, info in thresholds.items():
            date_str = emp.get(field)
            if date_str:
                try:
                    exp_date = datetime.fromisoformat(date_str.replace('Z', '')).date()
                    # Skip placeholder/invalid dates (before year 2000)
                    if exp_date.year < 2000:
                        continue
                    days_until = (exp_date - today).days
                    if days_until <= info["days"]:
                        # v213.66 — Emit DD/MM/YYYY alongside the raw
                        # ISO date so the portal can render the
                        # user-friendly format directly without each
                        # caller having to re-parse.
                        expiring_docs.append({
                            "employee_id": emp.get("employee_id"),
                            "employee_name": emp_name,
                            "branch": emp.get("branch_id"),
                            "department": emp.get("department"),
                            "document_type": info["name"],
                            "document_field": field,
                            "expiry_date": date_str,
                            "expiry_date_ddmm": exp_date.strftime("%d/%m/%Y"),
                            "days_until_expiry": days_until,
                            "status": "expired" if days_until < 0 else "critical" if days_until <= 30 else "warning",
                            "threshold_days": info["days"]
                        })
                except Exception:
                    pass
    
    # Sort by days until expiry
    expiring_docs.sort(key=lambda x: (x.get("days_until_expiry") if x.get("days_until_expiry") is not None else 999999))
    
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

# pt.225 — Renewal Tracker: update a single document's expiry date (renew-and-clear).
ALLOWED_DOC_FIELDS = {"passport_expiry", "emirates_id_expiry", "visa_expiry",
                      "labour_card_expiry", "insurance_card_expiry"}


@router.post("/documents/renew")
async def renew_document(payload: dict):
    """Renew one document's expiry date so it clears from the expiring list."""
    eid = payload.get("employee_id")
    field = payload.get("field")
    new_date = (payload.get("new_expiry") or "").strip()
    if not eid or field not in ALLOWED_DOC_FIELDS:
        raise HTTPException(status_code=400, detail="employee_id and a valid document field are required")
    # Accept ISO (YYYY-MM-DD) or DD/MM/YYYY
    d = None
    try:
        if "/" in new_date:
            dd, mm, yy = new_date.split("/")
            d = datetime(int(yy), int(mm), int(dd)).date()
        else:
            d = datetime.fromisoformat(new_date.replace("Z", "")).date()
    except Exception:
        raise HTTPException(status_code=400, detail="new_expiry must be YYYY-MM-DD or DD/MM/YYYY")
    if d.year < 2000:
        raise HTTPException(status_code=400, detail="new_expiry looks invalid (before year 2000)")
    res = await db.users.update_one({"employee_id": eid}, {"$set": {field: d.isoformat()}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found")
    days = (d - datetime.utcnow().date()).days
    return {"success": True, "employee_id": eid, "field": field,
            "new_expiry": d.isoformat(), "new_expiry_ddmm": d.strftime("%d/%m/%Y"),
            "days_until_expiry": days}


@router.get("/employees/{employee_id}/full")
async def get_employee_full(employee_id: str, request: Request):
    """Get complete employee details"""
    await _gate_employee_pii_view(request, employee_id)
    employee = await db.users.find_one({"employee_id": employee_id})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    employee["id"] = str(employee["_id"])
    employee.pop("_id", None)
    employee.pop("password", None)
    
    # Recalculate document expiry alerts with dynamic settings
    expiry_alerts = []
    today = datetime.utcnow().date()
    
    # Fetch dynamic expiry settings
    doc_expiry_settings = await db.settings.find_one({"setting_type": "document_expiry"}, {"_id": 0})
    doc_config = doc_expiry_settings.get("config", {}) if doc_expiry_settings else {}
    
    def check_expiry(date_str, doc_name, doc_key):
        default_days = 180 if doc_key == "passport" else 60
        alert_days = doc_config.get(doc_key, {}).get("due_days", default_days)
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
            except Exception:
                pass
    
    check_expiry(employee.get("passport_expiry"), "Passport", "passport")
    check_expiry(employee.get("emirates_id_expiry"), "Emirates ID", "emirates_id")
    check_expiry(employee.get("visa_expiry"), "Visa", "visa")
    check_expiry(employee.get("labour_card_expiry"), "Labour Card", "labour_card")
    check_expiry(employee.get("insurance_card_expiry"), "Medical Insurance", "insurance")
    
    employee["document_expiry_alerts"] = expiry_alerts
    
    # Add ISO-format date fields for HTML date inputs (YYYY-MM-DD)
    def to_iso(date_str):
        if not date_str:
            return ''
        s = str(date_str).strip()
        # Already ISO YYYY-MM-DD
        if len(s) >= 10 and s[4] == '-' and s[7] == '-':
            y = s[:4]
            if y.isdigit() and 1900 <= int(y) <= 2100:
                return s[:10]
        # DD/MM/YYYY
        parts = s.split('/')
        if len(parts) == 3:
            d, m, y = parts[0].strip(), parts[1].strip(), parts[2].strip()
            if y.isdigit() and len(y) == 4 and 1900 <= int(y) <= 2100:
                return f'{y}-{m.zfill(2)}-{d.zfill(2)}'
        # DD-MM-YYYY
        parts = s.split('-')
        if len(parts) == 3:
            d, m, y = parts[0].strip(), parts[1].strip(), parts[2].strip()
            if y.isdigit() and len(y) == 4 and 1900 <= int(y) <= 2100:
                return f'{y}-{m.zfill(2)}-{d.zfill(2)}'
        return ''
    
    date_fields = ['date_of_birth','date_of_joining','passport_issue_date','passport_expiry',
                   'emirates_id_issue_date','emirates_id_expiry','visa_issue_date','visa_expiry',
                   'labour_card_expiry','insurance_card_expiry','probation_end_date','confirmed_date']
    for df in date_fields:
        employee[df + '_iso'] = to_iso(employee.get(df, ''))
    
    return employee

# ---------------------------------------------------------------------------
# pt.244 — Change Employee Code (re-key the primary identifier + login username)
# ---------------------------------------------------------------------------
# The employee code (employee_id) is BOTH the login username AND the foreign key
# that dozens of collections reference. Changing it therefore means:
#   1) re-key the user doc IN PLACE  -> preserves bcrypt password, _id,
#      must_change_password AND salesperson_codes (so sales attribution, which
#      runs off salesperson_codes/name aliases, follows the person automatically)
#   2) cascade the code across EVERY collection/field that stores it as an FK
#   3) the old code no longer exists -> the person is forced to log in again
#      under the new code (password unchanged).
# Restricted to SuperAdmin + Admins. Verified against a live DB field scan.
#
# (collection, [scalar fields], [array fields]) — one declarative map so nothing
# is silently orphaned. Filtered updates (field == old_code) only touch this
# employee's records.
EMP_CODE_FK_MAP = [
    ("users", ["reviewer_1", "reviewer_2", "reviewer_3", "manager_id", "hod_id", "director_id"], []),
    ("branches", ["director_id", "manager_id"], []),
    ("attendance", ["employee_id"], []),
    ("attendance_data", ["employee_id"], []),
    ("audit_log", ["employee_id"], []),
    ("security_events", ["employee_id"], []),
    ("additional_metrics", ["employee_id"], []),
    ("ai_chat_sessions", ["employee_id"], []),
    ("ai_search_log", ["employee_id"], []),
    ("employee_module_overrides", ["employee_id"], []),
    ("employee_sales_targets", ["employee_id"], []),
    ("sales_targets", ["employee_id"], []),
    ("sales_data", ["employee_id"], []),
    ("sales_entries", ["employee_id", "created_by"], []),
    ("export_jobs", ["employee_id"], []),
    ("export_scope_presets", ["employee_id"], []),
    ("face_registrations", ["employee_id", "approved_by"], []),
    ("feedback", ["from_employee_id", "to_employee_id"], []),
    ("form_assignments", ["assigned_to"], []),
    ("incentive_nudge_log", ["employee_id"], []),
    ("incentive_settlements", ["employee_id"], []),
    ("incentive_topup_notifications", ["employee_id"], []),
    ("incentive_data", ["employee_id"], []),
    ("incentive_settings", ["created_by"], []),
    ("scheme_incentives", ["employee_id", "uploaded_by"], []),
    ("profile_update_requests", ["employee_id"], []),
    ("salesperson_alias_events", ["employee_id"], []),
    ("salesperson_aliases", ["employee_id"], []),
    ("sop_acknowledgments", ["employee_id"], []),
    ("sops", ["approved_by", "created_by"], []),
    ("special_duty_log", ["employee_id", "assigned_to", "approved_by"], []),
    ("stock_daily_snapshots", ["uploaded_by"], []),
    ("stock_scrap_snapshots", ["uploaded_by"], []),
    ("stock_upload_audit", ["employee_id"], []),
    ("task_reads", ["employee_id"], []),
    ("tasks", ["assigned_to"], []),
    ("ticket_comments", ["created_by"], []),
    ("ticket_visibility_settings", ["employee_id"], []),
    ("tickets", ["created_by", "approved_by", "assigned_to"], []),
    ("trusted_devices", ["employee_id"], []),
    ("user_rbac_overrides", ["employee_id"], []),
    ("velocity_radar_saved_views", ["employee_id"], []),
    ("walk_in_live_entries", ["employee_id"], []),
    ("walk_outs", ["salesperson_id", "created_by"], []),
    ("crm_contacts", ["created_by"], []),
    ("sales_report_publish", ["requested_by"], []),
    ("user_avatars_backup", ["employee_id"], []),
    ("designations", ["created_by"], []),
    ("erp_config", ["created_by"], []),
    ("excel_uploads", ["created_by"], []),
    ("publishing_templates", ["created_by"], []),
    ("workflow_definitions", ["created_by"], []),
    ("workflow_requests", ["assignee"], []),
    ("app_settings", [], ["employee_ids"]),
    ("settings", [], ["employee_ids"]),
]


class ChangeCodeRequest(BaseModel):
    new_code: str
    requested_by: Optional[str] = None
    reason: Optional[str] = ""


async def _gate_code_change(requested_by: Optional[str]):
    """Only SuperAdmin / full-access roles / Admins may change an employee code."""
    rid = (requested_by or "").strip()
    if not rid:
        raise HTTPException(status_code=403, detail="Missing requester identity")
    ru = await db.users.find_one({"employee_id": rid}, {"_id": 0, "role": 1, "is_admin": 1})
    if not ru:
        raise HTTPException(status_code=403, detail="Unknown requester")
    if not (is_full_access(rid, ru.get("role", "")) or ru.get("is_admin")):
        raise HTTPException(status_code=403, detail="Only SuperAdmin or Admin can change an employee code")


def _validate_new_code(new_code: str) -> str:
    nc = (new_code or "").strip()
    if not nc:
        raise HTTPException(status_code=400, detail="New code is required")
    # Must match the login rule in auth.py (^\d{3,4}$) AND the Add-Employee form,
    # otherwise the person could not log in with the new code.
    if not re.fullmatch(r"\d{3,4}", nc):
        raise HTTPException(status_code=400, detail="Code must be 3 to 4 digits (numbers only)")
    return nc


async def _count_code_references(old_code: str) -> dict:
    """Dry-run: how many docs reference old_code, per collection (for the confirm dialog).
    Counts run with BOUNDED concurrency (semaphore) — serial round-trips to a
    shared Atlas tier were slow (~10s) and unbounded parallel thrashed it (~50s);
    8-at-a-time keeps the preview ~1-2s without overloading the cluster."""
    import asyncio
    pairs = [(coll, f) for coll, scalars, arrays in EMP_CODE_FK_MAP for f in (scalars + arrays)]
    sem = asyncio.Semaphore(8)

    async def _one(coll, f):
        async with sem:
            try:
                return coll, await db[coll].count_documents({f: old_code})
            except Exception:
                return coll, 0

    results = await asyncio.gather(*[_one(c, f) for c, f in pairs])
    breakdown = {}
    for coll, n in results:
        if n:
            breakdown[coll] = breakdown.get(coll, 0) + n
    return breakdown


async def _cascade_code_field(coll_name: str, field: str, old_code: str, new_code: str) -> int:
    """Replace old_code -> new_code for one field, handling scalar OR array element."""
    coll = db[coll_name]
    sample = await coll.find_one({field: old_code}, {field: 1})
    if not sample:
        return 0
    try:
        if isinstance(sample.get(field), list):
            res = await coll.update_many(
                {field: old_code},
                {"$set": {f"{field}.$[e]": new_code}},
                array_filters=[{"e": old_code}],
            )
        else:
            res = await coll.update_many({field: old_code}, {"$set": {field: new_code}})
        return res.modified_count or 0
    except Exception:
        return 0

# ── pt.300 — Rename Guard ───────────────────────────────────────────────────────
# Sales rows are keyed by POS spelling, targets by employee_id (pt.299). An HR
# rename is therefore safe for targets — but a POS spelling that equalled the OLD
# HR name resolved by *exact match*; after the rename it would fall to the
# heuristics. `_rename_impact` tells HR what is linked; `_on_employee_renamed`
# pins the old spelling as an alias so every past and future bill keeps resolving.
async def _rename_impact(employee_id: str, current_name: str) -> dict:
    from helpers.salesperson_match import resolve_salesperson_codes, normalize_person_name
    from routes.sales_dashboard.core import EMP_TARGETS_COL
    sales_names = []
    try:
        _names = [n for n in await db.sales_invoices.distinct("sales_person") if n]
        _res = await resolve_salesperson_codes(db, _names)
        _mine = [n for n in _names if (_res.get(n) or {}).get("code") == employee_id]
        if _mine:
            _agg = await db.sales_invoices.aggregate([
                {"$match": {"sales_person": {"$in": _mine}}},
                {"$group": {"_id": "$sales_person", "bills": {"$sum": 1}, "last_date": {"$max": "$date"}, "first_date": {"$min": "$date"}}},
                {"$sort": {"bills": -1}},
            ]).to_list(None)
            sales_names = [{"sales_name": a["_id"], "bills": a["bills"], "first_date": a.get("first_date"), "last_date": a.get("last_date"),
                            "rule": (_res.get(a["_id"]) or {}).get("rule")} for a in _agg]
    except Exception as _e:  # noqa: BLE001
        logger.warning(f"rename-impact: sales scan failed for {employee_id}: {_e}")
    aliases = await db.salesperson_aliases.find({"employee_id": employee_id}, {"_id": 0, "sales_name": 1, "match_type": 1, "auto_linked": 1}).to_list(None)
    t_rows = await db[EMP_TARGETS_COL].find({"employee_id": employee_id}, {"_id": 0, "year": 1, "month": 1}).to_list(None)
    t_months = sorted({(int(t.get("year") or 0), int(t.get("month") or 0)) for t in t_rows if t.get("year")}, reverse=True)
    norm_cur = normalize_person_name(current_name or "")
    exact_dependent = [x["sales_name"] for x in sales_names if normalize_person_name(x["sales_name"]) == norm_cur]
    return {
        "employee_id": employee_id,
        "current_name": current_name,
        "sales_names": sales_names,
        "total_bills": sum(x["bills"] for x in sales_names),
        "aliases": aliases,
        "target_months": [f"{m:02d}/{y}" for (y, m) in t_months],
        "target_month_count": len(t_months),
        "exact_dependent_sales_names": exact_dependent,
        "has_links": bool(sales_names or aliases or t_months),
    }


async def _on_employee_renamed(employee_id: str, old_name: str, new_name: str, actor: str = None) -> dict:
    """Pin the OLD official name as a salesperson alias + audit the rename. Idempotent."""
    from helpers.salesperson_match import normalize_person_name, clear_salesperson_match_cache
    old_norm = normalize_person_name(old_name or "")
    new_norm = normalize_person_name(new_name or "")
    out = {"renamed": False}
    if not old_norm or old_norm == new_norm:
        return out
    now = datetime.now(timezone.utc).isoformat()
    pinned = False
    # Pin when the OLD spelling appears in sales data — checked directly (the user doc
    # already carries the NEW name, so exact-match resolution of the old spelling is gone).
    _old_pat = r"^\s*" + r"\s+".join(re.escape(t) for t in old_norm.split()) + r"\s*$"
    _old_in_sales = await db.sales_invoices.count_documents(
        {"sales_person": {"$regex": _old_pat, "$options": "i"}}, limit=1) > 0
    if _old_in_sales:
        _exists = await db.salesperson_aliases.find_one({"sales_name_norm": old_norm}, {"_id": 0, "employee_id": 1})
        if not _exists:
            await db.salesperson_aliases.insert_one({
                "sales_name": (old_name or "").strip().upper(), "sales_name_norm": old_norm,
                "employee_id": employee_id, "employee_name": (new_name or "").strip().upper(),
                "match_type": "rename", "auto_linked": True, "auto_linked_at": now,
                "auto_linked_by": actor or "system", "auto_linked_by_name": "Rename Guard",
                "note": f"HR renamed {old_name} -> {new_name} on {now[:10]}", "updated_at": now,
            })
            pinned = True
    clear_salesperson_match_cache()
    try:
        from routes.sales_dashboard.targets import _PR_CACHE
        _PR_CACHE.clear()
    except Exception:  # noqa: BLE001
        pass
    impact = await _rename_impact(employee_id, new_name)  # after the pin → counts include the old spelling
    await db.employee_rename_log.insert_one({
        "employee_id": employee_id, "old_name": old_name, "new_name": new_name,
        "by": actor, "at": now, "alias_pinned": pinned,
        "sales_names": [x["sales_name"] for x in impact["sales_names"]],
        "total_bills": impact["total_bills"], "target_months": impact["target_months"],
    })
    out.update({"renamed": True, "old_name": old_name, "new_name": new_name, "alias_pinned": pinned,
                "linked_sales_names": len(impact["sales_names"]), "linked_bills": impact["total_bills"],
                "target_month_count": impact["target_month_count"]})
    logger.info(f"[rename-guard] {employee_id}: '{old_name}' -> '{new_name}' alias_pinned={pinned} "
                f"sales_names={len(impact['sales_names'])} target_months={impact['target_month_count']}")
    return out


@router.get("/employees/{employee_id}/rename-impact")
async def employee_rename_impact(employee_id: str, request: Request, new_name: Optional[str] = None):
    """pt.300 — what is linked to this employee's name (sales spellings, aliases, target months)
    so HR gets a clear warning before renaming. Read-only."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Login required")
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    impact = await _rename_impact(employee_id, u.get("name") or "")
    from helpers.salesperson_match import normalize_person_name
    impact["new_name"] = new_name
    impact["name_changes"] = bool(new_name) and normalize_person_name(new_name) != normalize_person_name(u.get("name") or "")
    msgs = []
    if impact["sales_names"]:
        msgs.append(f"{len(impact['sales_names'])} sales spelling(s) / {impact['total_bills']:,} bill(s) are linked to this employee: "
                    + ", ".join(x["sales_name"] for x in impact["sales_names"][:6]) + (" …" if len(impact["sales_names"]) > 6 else ""))
    if impact["target_month_count"]:
        msgs.append(f"Sales targets exist for {impact['target_month_count']} month(s) (latest {impact['target_months'][0]}).")
    if impact["exact_dependent_sales_names"]:
        msgs.append("The current name is itself used as a sales spelling — it will be pinned as an alias so those bills keep resolving.")
    if msgs:
        msgs.append("Links are kept by employee code, so targets, incentives and Performance Review history stay intact after the rename.")
    impact["messages"] = msgs
    return impact


@router.get("/employees/hierarchy-audit")
async def employee_hierarchy_audit(request: Request):
    """pt.303 — Reporting-hierarchy check for HR (007 / 110 / SuperAdmin): active staff
    whose Director (users.director_id) is not their store's Branch-Management Director,
    points to an inactive / unknown person, or is a global role (COO/MD/Chairman/HR)
    while they work at a store. HO staff → the HO Branch-Management director is correct.
    pt.452 — also their Manager (store staff only; HO reporting is department-based): not the store's
    Branch-Management Manager, missing, inactive or unknown. One row per person, `issues` lists both."""
    actor = current_actor(request)
    if not actor or not can_view_full_profile(actor):
        raise HTTPException(status_code=403, detail="Only 007, JIJI (110) and SuperAdmin can run the hierarchy check")
    from helpers.alert_routing import branch_leaders, GLOBAL_ALERT_ROLES
    leaders = await branch_leaders(fresh=True)
    users = await db.users.find(
        {}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "branch_id": 1,
             "director_id": 1, "manager_id": 1, "is_active": 1, "status": 1},
    ).to_list(None)
    by_id = {str(u.get("employee_id") or ""): u for u in users}

    def _active(u):
        return u is not None and u.get("is_active") is not False and (u.get("status") or "") != "inactive"

    rows = []
    for u in users:
        if not _active(u):
            continue
        role = (u.get("role") or "").lower()
        if role in _NON_INHERIT_DIRECTOR_ROLES:
            continue
        branch = normalize_branch(u.get("branch_id") or "")
        expected = (leaders.get(branch) or {}).get("director") or None
        if expected == u.get("employee_id"):
            expected = None
        did = str(u.get("director_id") or "").strip()
        d = by_id.get(did) if did else None
        issue = None
        if not did:
            if expected and branch != "HO":  # HO staff need no director for sales targets
                issue = "missing"
        elif d is None:
            issue = "unknown"
        elif not _active(d):
            issue = "inactive"
        elif expected and did != expected:
            if (d.get("role") or "").lower() in GLOBAL_ALERT_ROLES and branch and branch != "HO":
                issue = "global_role"
            elif branch == "HO" and (d.get("role") or "").lower() in (GLOBAL_ALERT_ROLES | _NON_INHERIT_DIRECTOR_ROLES):
                issue = None  # pt.452 — HO staff reporting to a COO / HOD / director is the HO structure, not a mismatch
            else:
                issue = "mismatch"
        # manager (store staff only)
        m_issue = None
        expected_m = None
        mid = str(u.get("manager_id") or "").strip()
        m = by_id.get(mid) if mid else None
        if branch and branch != "HO" and branch in leaders:
            expected_m = (leaders.get(branch) or {}).get("manager") or None
            if expected_m == u.get("employee_id"):
                expected_m = None
            if not mid:
                if expected_m:
                    m_issue = "manager_missing"
            elif m is None:
                m_issue = "manager_unknown"
            elif not _active(m):
                m_issue = "manager_inactive"
            elif expected_m and mid != expected_m:
                m_issue = "manager_mismatch"
        if not issue and not m_issue:
            continue
        rows.append({
            "employee_id": u.get("employee_id"), "name": u.get("name"), "role": u.get("role"),
            "designation": u.get("designation") or "", "branch": branch,
            "director_id": did or None, "director_name": (d or {}).get("name"),
            "director_role": (d or {}).get("role"), "issue": issue,
            "expected_director_id": expected,
            "expected_director_name": (by_id.get(expected) or {}).get("name") if expected else None,
            "manager_id": mid or None, "manager_name": (m or {}).get("name"), "manager_issue": m_issue,
            "expected_manager_id": expected_m,
            "expected_manager_name": (by_id.get(expected_m) or {}).get("name") if expected_m else None,
            "issues": [x for x in (issue, m_issue) if x],
            "fix_available": bool((issue and expected) or (m_issue and expected_m)),
        })
    order = {"global_role": 0, "mismatch": 1, "manager_mismatch": 1, "inactive": 2, "manager_inactive": 2,
             "unknown": 3, "manager_unknown": 3, "missing": 4, "manager_missing": 4}
    rows.sort(key=lambda r: (min(order.get(x, 9) for x in r["issues"]), r["branch"], r["name"] or ""))
    return {"count": len(rows), "fixable": sum(1 for r in rows if r["fix_available"]), "rows": rows,
            "leaders": {b: l for b, l in leaders.items()}}


@router.post("/employees/hierarchy-audit/fix")
async def employee_hierarchy_audit_fix(request: Request, body: dict = Body(default={})):
    """pt.303 — set director_id = the store's Branch-Management Director for the given
    employees (`employee_ids`) or for every fixable row (`all: true`). Audited.
    pt.452 — also manager_id = the store's Branch-Management Manager when that is what is wrong."""
    actor = current_actor(request)
    if not actor or not can_view_full_profile(actor):
        raise HTTPException(status_code=403, detail="Only 007, JIJI (110) and SuperAdmin can fix the hierarchy")
    audit = await employee_hierarchy_audit(request)
    want = {str(x) for x in (body.get("employee_ids") or [])}
    rows = [r for r in audit["rows"] if r["fix_available"] and (body.get("all") or r["employee_id"] in want)]
    fixed = []
    now = datetime.now(timezone.utc).isoformat()
    for r in rows:
        upd = {}
        if r["issue"] and r["expected_director_id"]:
            upd["director_id"] = r["expected_director_id"]
            upd["director_updated_at"] = now
        if r.get("manager_issue") and r.get("expected_manager_id"):
            upd["manager_id"] = r["expected_manager_id"]
            upd["manager_updated_at"] = now
        if not upd:
            continue
        res = await db.users.update_one({"employee_id": r["employee_id"]}, {"$set": upd})
        if res.matched_count:
            fixed.append({"employee_id": r["employee_id"], "name": r["name"], "branch": r["branch"],
                          "from": r["director_id"], "to": upd.get("director_id"), "to_name": r["expected_director_name"] if "director_id" in upd else None,
                          "manager_from": r.get("manager_id"), "manager_to": upd.get("manager_id"),
                          "manager_to_name": r.get("expected_manager_name") if "manager_id" in upd else None})
    if fixed:
        _bump_users_cache()
        await log_audit(employee_id=str(actor.get("employee_id") or ""), action="hierarchy_fix",
                        details="Reporting hierarchy fixed: " + "; ".join(
                            f"{f['name']} ({f['employee_id']}, {f['branch']})"
                            + (f" director {f['from'] or '—'} → {f['to']}" if f.get('to') else "")
                            + (f" manager {f['manager_from'] or '—'} → {f['manager_to']}" if f.get('manager_to') else "")
                            for f in fixed))
        try:
            from routes.sales_dashboard.targets import _PR_CACHE
            _PR_CACHE.clear()
        except Exception:  # noqa: BLE001
            pass
    return {"fixed": len(fixed), "changes": fixed}


@router.get("/employees/{employee_id}/rename-history")
async def employee_rename_history(employee_id: str, request: Request):
    """pt.301 — Name history for the employee profile: every official-name change
    recorded by the Rename Guard (`employee_rename_log`) plus legacy renames inferred
    from Salesperson-Linking snapshots (alias.employee_name ≠ current HR name)."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Login required")
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "created_at": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    cur = (u.get("name") or "").strip()
    history = []
    async for r in db.employee_rename_log.find({"employee_id": employee_id}, {"_id": 0}).sort("at", -1):
        by_name = None
        if r.get("by"):
            _b = await db.users.find_one({"employee_id": str(r["by"])}, {"_id": 0, "name": 1})
            by_name = (_b or {}).get("name")
        history.append({
            "old_name": r.get("old_name"), "new_name": r.get("new_name"), "at": r.get("at"),
            "by": r.get("by"), "by_name": by_name or (r.get("by") or None),
            "alias_pinned": bool(r.get("alias_pinned")), "linked_bills": r.get("total_bills") or 0,
            "target_months": r.get("target_months") or [], "source": "rename",
        })
    logged_old = {(h["old_name"] or "").strip().upper() for h in history}
    from helpers.salesperson_match import normalize_person_name
    seen = set()
    async for a in db.salesperson_aliases.find({"employee_id": employee_id}, {"_id": 0, "employee_name": 1, "updated_at": 1, "auto_linked_at": 1}):
        old = (a.get("employee_name") or "").strip()
        key = normalize_person_name(old)
        if not old or key == normalize_person_name(cur) or key in seen or old.upper() in logged_old:
            continue
        seen.add(key)
        history.append({
            "old_name": old, "new_name": cur, "at": a.get("updated_at") or a.get("auto_linked_at"),
            "by": None, "by_name": None, "alias_pinned": True, "linked_bills": None, "target_months": [],
            "source": "inferred",   # recorded from the Salesperson Linking snapshot — date = when the link was made
        })
    history.sort(key=lambda h: str(h.get("at") or ""), reverse=True)
    return {"employee_id": employee_id, "current_name": cur, "created_at": u.get("created_at"), "history": history}


@router.get("/employees/{employee_id}/code-change-preview")
async def preview_employee_code_change(employee_id: str, new_code: str, requested_by: Optional[str] = None):
    """Dry-run for the 'Change code' confirm dialog: validate + count what will move."""
    await _gate_code_change(requested_by)
    existing = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    if not existing:
        raise HTTPException(status_code=404, detail="Employee not found")
    nc = _validate_new_code(new_code)
    available, conflict_name = True, None
    if nc != employee_id:
        clash = await db.users.find_one({"employee_id": nc}, {"_id": 0, "name": 1})
        if clash:
            available, conflict_name = False, clash.get("name")
    breakdown = await _count_code_references(employee_id)
    reports = await db.users.count_documents({"$or": [
        {"reviewer_1": employee_id}, {"reviewer_2": employee_id}, {"reviewer_3": employee_id},
        {"manager_id": employee_id}, {"hod_id": employee_id}, {"director_id": employee_id},
    ]})
    return {
        "employee_id": employee_id,
        "name": existing.get("name"),
        "new_code": nc,
        "available": available,
        "conflict_name": conflict_name,
        "reports_repointed": reports,
        "total_records": sum(breakdown.values()),
        "breakdown": breakdown,
    }


@router.post("/employees/{employee_id}/change-code")
async def change_employee_code(employee_id: str, req: ChangeCodeRequest):
    """Re-key an employee's code across the whole system (SuperAdmin/Admin only)."""
    await _gate_code_change(req.requested_by)
    existing = await db.users.find_one({"employee_id": employee_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Employee not found")
    nc = _validate_new_code(req.new_code)
    if nc == employee_id:
        raise HTTPException(status_code=400, detail="New code is the same as the current code")
    if await db.users.find_one({"employee_id": nc}, {"_id": 0}):
        raise HTTPException(status_code=409, detail=f"Code {nc} is already used by another employee")

    now_iso = datetime.now(timezone.utc).isoformat()
    # 1) Re-key the user doc IN PLACE (password / _id / flags / salesperson_codes preserved)
    await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"employee_id": nc, "code_changed_at": now_iso, "code_changed_from": employee_id},
         "$push": {"code_history": {"kind": "change", "from": employee_id, "to": nc, "at": now_iso,
                                    "by": req.requested_by or "", "reason": req.reason or ""}}},
    )

    # 2) Cascade every FK reference old -> new across all collections
    moved = {}
    for coll, scalars, arrays in EMP_CODE_FK_MAP:
        c = 0
        for f in scalars + arrays:
            c += await _cascade_code_field(coll, f, employee_id, nc)
        if c:
            moved[coll] = c

    # 3) Audit trail
    try:
        from helpers.audit import log_audit
        await log_audit(
            employee_id=req.requested_by or "",
            action="employee_code_changed",
            details=(f"Changed employee code {employee_id} -> {nc} ({existing.get('name','')}). "
                     f"Cascaded {sum(moved.values())} linked records. Reason: {req.reason or '-'}"),
        )
    except Exception:
        pass

    _bump_users_cache()
    return {
        "success": True,
        "old_code": employee_id,
        "new_code": nc,
        "name": existing.get("name"),
        "records_moved": sum(moved.values()),
        "moved": moved,
        "message": f"Employee code changed to {nc}. The employee must log in again using the new code (password unchanged).",
    }


# ---------------------------------------------------------------------------
# pt.272 — Merge Duplicate Employee. Folds a duplicate code into the record we
# keep: every FK that pointed at the duplicate is cascaded to the kept code via
# the same EMP_CODE_FK_MAP engine, salesperson_codes are unioned so sales
# attribution follows, blank fields on the kept record are filled from the
# duplicate, and the duplicate doc is archived (users_merged_archive) then
# removed so its code is freed. SuperAdmin/Admin only (same gate as change-code).
# ---------------------------------------------------------------------------
class MergeEmployeeRequest(BaseModel):
    duplicate_id: str
    requested_by: Optional[str] = None
    reason: Optional[str] = None
    fill_blanks: bool = True

# Fields that are never copied from the duplicate onto the kept record.
_MERGE_SKIP_FIELDS = {
    "_id", "employee_id", "password", "must_change_password", "is_active", "role",
    "created_at", "updated_at", "code_changed_at", "code_changed_from", "code_history",
    "salesperson_codes", "merged_from", "last_login", "session_version", "session_id",
    "biometric_token", "push_tokens", "device_id", "permissions_override", "employee_permissions",
}
_SELF_REF_FIELDS = ("manager_id", "hod_id", "director_id", "reviewer_1", "reviewer_2", "reviewer_3")


def _merge_fillable(keep: dict, dup: dict) -> dict:
    """Return the dup fields that would fill blanks on keep."""
    fill = {}
    for k, v in (dup or {}).items():
        if k in _MERGE_SKIP_FIELDS or v in (None, "", [], {}):
            continue
        if keep.get(k) in (None, "", [], {}):
            fill[k] = v
    return fill


@router.get("/employees/{employee_id}/merge-preview")
async def preview_employee_merge(employee_id: str, duplicate_id: str, requested_by: Optional[str] = None):
    """Dry-run for the Merge Duplicate dialog: validate + count what moves + which blanks get filled."""
    await _gate_code_change(requested_by)
    dup_id = (duplicate_id or "").strip().upper()
    if dup_id == employee_id:
        raise HTTPException(status_code=400, detail="Pick a different employee to merge into this one")
    keep = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "password": 0})
    dup = await db.users.find_one({"employee_id": dup_id}, {"_id": 0, "password": 0})
    if not keep:
        raise HTTPException(status_code=404, detail="Employee not found")
    if not dup:
        raise HTTPException(status_code=404, detail=f"Duplicate employee {dup_id} not found")
    breakdown = await _count_code_references(dup_id)
    reports = await db.users.count_documents({"$or": [{f: dup_id} for f in _SELF_REF_FIELDS]})
    fill = _merge_fillable(keep, dup)
    sp_keep = set(keep.get("salesperson_codes") or [])
    sp_new = [c for c in (dup.get("salesperson_codes") or []) if c not in sp_keep]
    return {
        "keep": {"employee_id": employee_id, "name": keep.get("name"), "role": keep.get("role"),
                 "branch_id": keep.get("branch_id"), "is_active": keep.get("is_active", True)},
        "duplicate": {"employee_id": dup_id, "name": dup.get("name"), "role": dup.get("role"),
                      "branch_id": dup.get("branch_id"), "is_active": dup.get("is_active", True)},
        "same_name": (keep.get("name") or "").strip().upper() == (dup.get("name") or "").strip().upper(),
        "reports_repointed": reports,
        "total_records": sum(breakdown.values()),
        "breakdown": breakdown,
        "fill_fields": sorted(fill.keys()),
        "salesperson_codes_added": sp_new + ([dup_id] if dup_id not in sp_keep else []),
    }


@router.post("/employees/{employee_id}/merge")
async def merge_duplicate_employee(employee_id: str, req: MergeEmployeeRequest):
    """Fold duplicate `req.duplicate_id` into `employee_id` (the record we keep)."""
    await _gate_code_change(req.requested_by)
    dup_id = (req.duplicate_id or "").strip().upper()
    if dup_id == employee_id:
        raise HTTPException(status_code=400, detail="Pick a different employee to merge into this one")
    keep = await db.users.find_one({"employee_id": employee_id})
    dup = await db.users.find_one({"employee_id": dup_id})
    if not keep:
        raise HTTPException(status_code=404, detail="Employee not found")
    if not dup:
        raise HTTPException(status_code=404, detail=f"Duplicate employee {dup_id} not found")
    if dup.get("role") == "superadmin":
        raise HTTPException(status_code=400, detail="A SuperAdmin account cannot be merged away")

    now_iso = datetime.now(timezone.utc).isoformat()

    # 1) Archive the duplicate (full doc incl. password hash) so the merge is recoverable.
    archive = dict(dup)
    archive.pop("_id", None)
    archive.update({"merged_into": employee_id, "merged_at": now_iso, "merged_by": req.requested_by or "",
                    "merge_reason": req.reason or ""})
    await db.users_merged_archive.insert_one(archive)

    # 2) Remove the duplicate doc FIRST so cascading users.* FKs never hits it.
    await db.users.delete_one({"employee_id": dup_id})

    # 3) Cascade every FK reference dup -> keep across all collections.
    moved = {}
    for coll, scalars, arrays in EMP_CODE_FK_MAP:
        c = 0
        for f in scalars + arrays:
            c += await _cascade_code_field(coll, f, dup_id, employee_id)
        if c:
            moved[coll] = c

    # 4) Kept record: union salesperson codes (dup code itself becomes an alias),
    #    fill blanks, drop any self-reference the cascade may have created.
    sp_codes = list(dict.fromkeys((keep.get("salesperson_codes") or []) + (dup.get("salesperson_codes") or []) + [dup_id]))
    sp_codes = [c for c in sp_codes if c]
    fill = _merge_fillable(keep, dup) if req.fill_blanks else {}
    set_doc = {**fill, "salesperson_codes": sp_codes, "updated_at": now_iso}
    unset_doc = {}
    fresh = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, **{f: 1 for f in _SELF_REF_FIELDS}}) or {}
    for f in _SELF_REF_FIELDS:
        if fresh.get(f) == employee_id or set_doc.get(f) == employee_id:
            set_doc.pop(f, None)
            unset_doc[f] = ""
    update = {
        "$set": set_doc,
        "$push": {
            "merged_from": {"employee_id": dup_id, "name": dup.get("name"), "at": now_iso,
                            "by": req.requested_by or "", "records_moved": sum(moved.values())},
            "code_history": {"kind": "merge", "from": dup_id, "to": employee_id, "at": now_iso,
                             "by": req.requested_by or "", "reason": req.reason or ""},
        },
    }
    if unset_doc:
        update["$unset"] = unset_doc
    await db.users.update_one({"employee_id": employee_id}, update)
    _bump_users_cache()

    try:
        from helpers.audit import log_audit
        await log_audit(
            employee_id=req.requested_by or "",
            action="employee_merged",
            details=(f"Merged duplicate {dup_id} ({dup.get('name','')}) into {employee_id} ({keep.get('name','')}). "
                     f"Cascaded {sum(moved.values())} linked records; filled {len(fill)} blank field(s). "
                     f"Reason: {req.reason or '-'}"),
        )
    except Exception:
        pass

    return {
        "success": True,
        "kept_code": employee_id,
        "merged_code": dup_id,
        "name": keep.get("name"),
        "records_moved": sum(moved.values()),
        "moved": moved,
        "filled_fields": sorted(fill.keys()),
        "salesperson_codes": sp_codes,
        "message": f"{dup_id} merged into {employee_id}. Code {dup_id} is now free; its sales history stays attributed via salesperson codes.",
    }


# ---------------------------------------------------------------------------
# pt.245 — Employee export (Excel .xlsx + PDF), FRESH & COMPLETE.
# ---------------------------------------------------------------------------
# The old export was a browser-side CSV built from the on-screen (light) list,
# so it (a) went stale after edits / code-changes and (b) was missing columns
# (Emirates ID, Visa, Gender, allowances, bank, full reporting chain). This
# reads live from `users` at request time and emits every HR field the user
# asked for, in both Excel and PDF.
def _emp_export_columns(bmap: dict, namemap: dict):
    def _d(v):  # date-fmt-ok  ISO YYYY-MM-DD -> DD/MM/YYYY
        if not v:
            return ""
        s = str(v)[:10]
        p = s.split("-")
        if len(p) == 3 and len(p[0]) == 4:
            return f"{p[2]}/{p[1]}/{p[0]}"  # date-fmt-ok
        return str(v)

    def _person(code):
        if not code:
            return ""
        nm = namemap.get(str(code))
        return f"{nm} ({code})" if nm else str(code)

    def _n(v):
        return v if isinstance(v, (int, float)) else (v or "")

    def _total(u):
        t = sum(x for x in [u.get("basic_salary"), u.get("housing_allowance"), u.get("transport_allowance"),
                            u.get("food_allowance"), u.get("phone_allowance"), u.get("other_allowances"), u.get("special_allowance")] if isinstance(x, (int, float)))
        return t or ""

    def _other(u):
        o = sum(x for x in [u.get("food_allowance"), u.get("phone_allowance"), u.get("other_allowances"), u.get("special_allowance")] if isinstance(x, (int, float)))
        return o or ""

    return [
        ("Employee ID", lambda u: u.get("employee_id", "")),
        ("Name", lambda u: u.get("name", "")),
        ("Gender", lambda u: u.get("gender", "")),
        ("Official Email", lambda u: u.get("work_email") or u.get("email") or ""),
        ("Personal Email", lambda u: u.get("personal_email", "")),
        ("Role", lambda u: u.get("role", "")),
        ("Designation", lambda u: u.get("designation", "")),
        ("Department", lambda u: u.get("department", "")),
        ("Branch", lambda u: bmap.get(u.get("branch_id")) or u.get("branch_id") or ""),
        ("Status", lambda u: "Active" if u.get("is_active", True) is not False else "Resigned / Disabled"),
        ("Employment Type", lambda u: u.get("employment_type", "")),
        ("Employment Status", lambda u: u.get("employment_category", "")),
        ("Probation Ends", lambda u: _d(u.get("probation_end_date")) if (u.get("employment_category") or "").upper() == "PROBATION" else ""),
        ("Passport No", lambda u: u.get("passport_number", "")),
        ("Passport Expiry", lambda u: _d(u.get("passport_expiry"))),
        ("Emirates ID", lambda u: u.get("emirates_id", "")),
        ("Emirates ID Expiry", lambda u: _d(u.get("emirates_id_expiry"))),
        ("Visa No", lambda u: u.get("visa_number", "")),
        ("Visa Expiry", lambda u: _d(u.get("visa_expiry"))),
        ("Nationality", lambda u: u.get("nationality", "")),
        ("Date of Birth", lambda u: _d(u.get("date_of_birth"))),
        ("Date of Joining", lambda u: _d(u.get("date_of_joining"))),
        ("Official Mobile", lambda u: u.get("official_mobile") or u.get("mobile_number") or ""),
        ("Personal Mobile", lambda u: u.get("personal_mobile", "")),
        ("Basic Salary", lambda u: _n(u.get("basic_salary"))),
        ("Housing Allowance", lambda u: _n(u.get("housing_allowance"))),
        ("Transport Allowance", lambda u: _n(u.get("transport_allowance"))),
        ("Other Allowances", lambda u: _other(u)),
        ("Total Salary", lambda u: _total(u)),
        ("Bank Name", lambda u: u.get("bank_name", "")),
        ("IBAN", lambda u: u.get("iban", "")),
        ("Manager", lambda u: _person(u.get("manager_id"))),
        ("Director", lambda u: _person(u.get("director_id"))),
        ("HOD", lambda u: _person(u.get("hod_id"))),
        ("Reviewer 1", lambda u: _person(u.get("reviewer_1"))),
        ("Reviewer 2", lambda u: _person(u.get("reviewer_2"))),
        ("Reviewer 3", lambda u: _person(u.get("reviewer_3"))),
    ]


def _export_employees_xlsx(users, columns, resigned=None, sheet_title="Employees", totals=None, fname_prefix="Nishka_Employees", fname_suffix=""):
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    headers = [c[0] for c in columns]
    totals = set(totals or [])

    def _fill_sheet(ws, rows, color):
        ws.append(headers)
        fill = PatternFill("solid", fgColor=color)
        hfont = Font(bold=True, color="FFFFFF", size=10)
        for ci in range(1, len(headers) + 1):
            c = ws.cell(row=1, column=ci)
            c.fill = fill
            c.font = hfont
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for u in rows:
            ws.append([fn(u) for _, fn in columns])
        if totals and rows:  # pt.261 — salary sheet: bold TOTAL row for Finance
            trow = []
            for name, _ in columns:
                if name in totals:
                    ci = headers.index(name) + 1
                    trow.append(sum(ws.cell(row=r, column=ci).value or 0 for r in range(2, ws.max_row + 1)
                                    if isinstance(ws.cell(row=r, column=ci).value, (int, float))))
                else:
                    trow.append("TOTAL" if name == headers[0] else "")
            ws.append(trow)
            for ci in range(1, len(headers) + 1):
                c = ws.cell(row=ws.max_row, column=ci)
                c.font = Font(bold=True)
                c.fill = PatternFill("solid", fgColor="FDF2F5")
        for ci, (name, _) in enumerate(columns, 1):
            if name in totals:
                for r in range(2, ws.max_row + 1):
                    ws.cell(row=r, column=ci).number_format = "#,##0.00"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(headers)).column_letter}{max(2, ws.max_row - (1 if totals and rows else 0))}"
        for ci, (name, _) in enumerate(columns, 1):
            letter = ws.cell(row=1, column=ci).column_letter
            maxlen = len(str(name))
            for r in range(2, min(ws.max_row, 80) + 1):
                v = ws.cell(row=r, column=ci).value
                if v is not None:
                    maxlen = max(maxlen, len(str(v)))
            ws.column_dimensions[letter].width = min(max(maxlen + 2, 10), 42)
        ws.row_dimensions[1].height = 30

    ws = wb.active
    ws.title = sheet_title
    _fill_sheet(ws, users, "7A1E38")
    if resigned:  # pt.260 — resigned/disabled staff on their own sheet, never mixed in
        _fill_sheet(wb.create_sheet("Resigned"), resigned, "4B5563")
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"{fname_prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d')}{fname_suffix}.xlsx"  # date-fmt-ok
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# pt.261 — payroll-only column set (Finance): salary, allowances, bank / IBAN.
SALARY_MONEY_COLS = ["Basic Salary", "Housing Allowance", "Transport Allowance", "Food Allowance",
                     "Phone Allowance", "Other Allowances", "Special Allowance", "Gross Total"]


def _emp_salary_columns(bmap: dict):
    def _d(v):  # date-fmt-ok  ISO YYYY-MM-DD -> DD/MM/YYYY
        if not v:
            return ""
        s = str(v)[:10]
        p = s.split("-")
        return f"{p[2]}/{p[1]}/{p[0]}" if len(p) == 3 and len(p[0]) == 4 else str(v)  # date-fmt-ok

    def _n(v):
        return v if isinstance(v, (int, float)) else (v or "")

    def _total(u):
        t = sum(x for x in [u.get("basic_salary"), u.get("housing_allowance"), u.get("transport_allowance"),
                            u.get("food_allowance"), u.get("phone_allowance"), u.get("other_allowances"), u.get("special_allowance")]
                if isinstance(x, (int, float)))
        return t or ""

    return [
        ("Employee ID", lambda u: u.get("employee_id", "")),
        ("Name", lambda u: u.get("name", "")),
        ("Branch", lambda u: bmap.get(u.get("branch_id")) or u.get("branch_id") or ""),
        ("Department", lambda u: u.get("department", "")),
        ("Designation", lambda u: u.get("designation", "")),
        ("Employment Status", lambda u: u.get("employment_category", "")),
        ("Date of Joining", lambda u: _d(u.get("date_of_joining"))),
        ("Basic Salary", lambda u: _n(u.get("basic_salary"))),
        ("Housing Allowance", lambda u: _n(u.get("housing_allowance"))),
        ("Transport Allowance", lambda u: _n(u.get("transport_allowance"))),
        ("Food Allowance", lambda u: _n(u.get("food_allowance"))),
        ("Phone Allowance", lambda u: _n(u.get("phone_allowance"))),
        ("Other Allowances", lambda u: _n(u.get("other_allowances"))),
        ("Special Allowance", lambda u: _n(u.get("special_allowance"))),   # pt.592
        ("Gross Total", lambda u: _total(u)),
        ("Payment Mode", lambda u: u.get("payment_mode", "")),
        ("Bank Name", lambda u: u.get("bank_name", "")),
        ("Account No", lambda u: u.get("bank_account_number", "")),
        ("IBAN", lambda u: u.get("iban", "")),
        ("Bank Branch", lambda u: u.get("bank_branch", "")),
        ("SWIFT", lambda u: u.get("swift_code", "")),
        ("WPS Person ID", lambda u: u.get("wps_person_id", "")),
        ("Labour ID", lambda u: u.get("labour_id", "")),
    ]


def _export_salary_pdf(users, resigned, columns, subtitle="", fname_suffix=""):
    """Landscape payroll table (active first, resigned as a trailing section)."""
    import io
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=9 * mm, rightMargin=9 * mm,
                            topMargin=10 * mm, bottomMargin=9 * mm, title="Nishka Salary Sheet")
    styles = getSampleStyleSheet()
    t_style = ParagraphStyle("slT", parent=styles["Normal"], fontSize=15, leading=17, fontName="Helvetica-Bold", textColor=colors.HexColor("#7A1E38"))
    sub_style = ParagraphStyle("slS", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#6B7280"))
    cell = ParagraphStyle("slC", parent=styles["Normal"], fontSize=6.0, leading=7.2)
    hdr = ParagraphStyle("slH", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)
    cell_r = ParagraphStyle("slCR", parent=cell, alignment=2)
    money = set(SALARY_MONEY_COLS)
    skip = {"Bank Branch", "SWIFT", "Payment Mode", "Account No", "Labour ID"}  # sparse on file — keeps the landscape table legible
    short = {"Employee ID": "ID", "Department": "Dept", "Employment Status": "Status", "Date of Joining": "DOJ",
             "Basic Salary": "Basic", "Housing Allowance": "Housing", "Transport Allowance": "Transport",
             "Food Allowance": "Food", "Phone Allowance": "Phone", "Other Allowances": "Other", "Special Allowance": "Special", "Gross Total": "Gross",
             "Bank Name": "Bank", "WPS Person ID": "WPS ID"}
    cols = [(n, fn) for n, fn in columns if n not in skip]

    def _fmt(n, v):
        if n in money:
            return f"{v:,.2f}" if isinstance(v, (int, float)) else ""
        return "" if v is None else str(v)

    def _table(rows, label, color):
        data = [[Paragraph(short.get(n, n), hdr) for n, _ in cols]]
        tot = {n: 0.0 for n in money}
        for u in rows:
            line = []
            for n, fn in cols:
                v = fn(u)
                if n in money and isinstance(v, (int, float)):
                    tot[n] += v
                line.append(Paragraph(_fmt(n, v), cell_r if n in money else cell))
            data.append(line)
        data.append([Paragraph(f"<b>{_fmt(n, tot[n]) if n in money else ('TOTAL' if i == 0 else '')}</b>", cell_r if n in money else cell) for i, (n, _) in enumerate(cols)])
        w = doc.width
        weights = {"Employee ID": 0.7, "Name": 2.6, "Branch": 1.0, "Department": 1.6, "Designation": 1.8, "Employment Status": 1.15,
                   "Date of Joining": 1.0, "Basic Salary": 0.95, "Housing Allowance": 0.95, "Transport Allowance": 0.95,
                   "Food Allowance": 0.8, "Phone Allowance": 0.8, "Other Allowances": 0.85, "Special Allowance": 0.85, "Gross Total": 1.0,
                   "Bank Name": 1.1, "IBAN": 2.4, "WPS Person ID": 0.9}
        tw = [weights.get(n, 1.0) for n, _ in cols]
        s = sum(tw)
        t = Table(data, colWidths=[w * x / s for x in tw], repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(color)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E5E7EB")),
              ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#FAFAFA")]),
              ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FDF2F5")),
              ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
              ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]
        for i, (n, _) in enumerate(cols):
            if n in money:
                st.append(("ALIGN", (i, 1), (i, -1), "RIGHT"))
        t.setStyle(TableStyle(st))
        return [Paragraph(f"{label} — {len(rows)} staff", sub_style), Spacer(1, 3), t]

    story = [Paragraph("Nishka \u2014 Salary Sheet", t_style),
             Paragraph(f"{subtitle + ' · ' if subtitle else ''}generated {datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M')} UTC · amounts in AED", sub_style),  # date-fmt-ok
             Spacer(1, 6)]
    story += _table(users, "Active employees", "#7A1E38")
    if resigned:
        story += [PageBreak()] + _table(resigned, "Resigned / disabled", "#4B5563")
    doc.build(story)
    buf.seek(0)
    fname = f"Nishka_Salary_Sheet_{datetime.now(timezone.utc).strftime('%Y%m%d')}{fname_suffix}.pdf"  # date-fmt-ok
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


def _export_employees_pdf(users, columns, fname_suffix=""):
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, KeepTogether
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=13 * mm, rightMargin=13 * mm,
                            topMargin=13 * mm, bottomMargin=11 * mm, title="Nishka Employee Directory")
    styles = getSampleStyleSheet()
    t_style = ParagraphStyle("emT", parent=styles["Normal"], fontSize=16, leading=18, fontName="Helvetica-Bold", textColor=colors.HexColor("#7A1E38"))
    h_style = ParagraphStyle("emH", parent=styles["Normal"], fontSize=10.5, leading=13, fontName="Helvetica-Bold", textColor=colors.HexColor("#7A1E38"))
    sub_style = ParagraphStyle("emSub", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#6B7280"))
    lbl = ParagraphStyle("emL", parent=styles["Normal"], fontSize=6.5, leading=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#9CA3AF"))
    val = ParagraphStyle("emV", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#111827"))
    cols = {name: fn for name, fn in columns}

    def g(u, name):
        fn = cols.get(name)
        v = "" if fn is None else fn(u)
        return "" if v is None else str(v)

    story = [
        Paragraph("Nishka \u2014 Employee Directory", t_style),
        Paragraph(f"{len(users)} employees \u00b7 generated {datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M')} UTC", sub_style),  # date-fmt-ok
        Spacer(1, 8),
    ]
    skip = {"Employee ID", "Name", "Status", "Role", "Designation", "Department", "Branch"}
    detail = [n for n, _ in columns if n not in skip]
    for u in users:
        head = Paragraph(f"{g(u,'Employee ID')} &nbsp;&mdash;&nbsp; {g(u,'Name')} &nbsp;<font size=7 color='#059669'>[{g(u,'Status')}]</font>", h_style)
        sub = Paragraph(" \u00b7 ".join([x for x in [g(u, 'Role'), g(u, 'Designation'), g(u, 'Department'), g(u, 'Branch')] if x]), sub_style)
        pairs = [(n, g(u, n)) for n in detail]
        grid = []
        for i in range(0, len(pairs), 2):
            l = pairs[i]
            r = pairs[i + 1] if i + 1 < len(pairs) else ("", "")
            grid.append([
                Paragraph(l[0], lbl), Paragraph(l[1] or "\u2014", val),
                Paragraph(r[0], lbl) if r[0] else Paragraph("", val), Paragraph(r[1] or ("\u2014" if r[0] else ""), val),
            ])
        t = Table(grid, colWidths=[30 * mm, 60 * mm, 30 * mm, 60 * mm])
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#F3F4F6")),
        ]))
        story.append(KeepTogether([head, sub, Spacer(1, 3), t, Spacer(1, 11)]))
    doc.build(story)
    buf.seek(0)
    fname = f"Nishka_Employees_{datetime.now(timezone.utc).strftime('%Y%m%d')}{fname_suffix}.pdf"  # date-fmt-ok
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.get("/employees/export")
async def export_employees(request: Request, fmt: str = "xlsx", requested_by: Optional[str] = None, include_inactive: bool = False,
                           branch: Optional[str] = None, department: Optional[str] = None, status: Optional[str] = None,
                           sheet: str = "full"):
    """Fresh, complete employee export (fmt=xlsx|pdf). HR / admins / leadership,
    or anyone explicitly granted the employees 'export' permission; reads live
    from `users` so edits/code-changes reflect.
    pt.261 — optional filters `branch` / `department` / `status` (employment
    status) and `sheet=salary` (payroll-only columns; Finance HOD + HR + leadership)."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    is_salary = (sheet or "").lower() == "salary"
    if is_salary:
        if not await _can_salary_sheet(actor):
            raise HTTPException(status_code=403, detail="Only the Finance HOD, HR, leadership or administrators can download the Salary Sheet")
    else:
        # pt.289 — the full export carries contacts/DOB/documents: profile allow-list only.
        if not can_view_full_profile(actor):
            raise HTTPException(status_code=403, detail="Employee exports with personal details are limited to HR (JIJI), 007 and SuperAdmin")
    # pt.260 — resigned/disabled staff are EXCLUDED by default; with
    # include_inactive=true they go on a separate "Resigned" sheet (xlsx) /
    # trailing section (pdf) instead of being mixed into the active list.
    all_users = await db.users.find({}, {"_id": 0, "password": 0, "profile_picture": 0}).sort("employee_id", 1).to_list(3000)
    _b = (branch or "").strip().upper()
    _dp = (department or "").strip().upper()
    _st = (status or "").strip().upper()

    def _match(u):
        if _b and (u.get("branch_id") or "").strip().upper() != _b:
            return False
        if _dp and (u.get("department") or "").strip().upper() != _dp:
            return False
        if _st and (u.get("employment_category") or "").strip().upper() != _st:
            return False
        return True

    all_users = [u for u in all_users if _match(u)]
    users = [u for u in all_users if u.get("is_active", True) is not False]
    resigned = [u for u in all_users if u.get("is_active", True) is False] if include_inactive else []
    branches = await db.branches.find({}, {"_id": 0, "branch_id": 1, "name": 1}).to_list(1000)
    bmap = {b.get("branch_id"): b.get("name") for b in branches}
    suffix = "".join("_" + re.sub(r"[^A-Za-z0-9]+", "-", x).strip("-") for x in (_b, _dp, _st) if x)
    subtitle = " · ".join(x for x in (_b, _dp, _st) if x)
    if is_salary:
        columns = _emp_salary_columns(bmap)
        if (fmt or "").lower() == "pdf":
            return _export_salary_pdf(users, resigned, columns, subtitle=subtitle, fname_suffix=suffix)
        return _export_employees_xlsx(users, columns, resigned=resigned, sheet_title="Salary Sheet", totals=SALARY_MONEY_COLS,
                                      fname_prefix="Nishka_Salary_Sheet", fname_suffix=suffix)
    namemap = {}
    async for nu in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1}):
        namemap[str(nu.get("employee_id"))] = nu.get("name")
    columns = _emp_export_columns(bmap, namemap)
    if (fmt or "").lower() == "pdf":
        return _export_employees_pdf(users + resigned, columns, fname_suffix=suffix)
    return _export_employees_xlsx(users, columns, resigned=resigned, fname_suffix=suffix)


async def _can_salary_sheet(actor: dict) -> bool:
    """pt.261 — SuperAdmin-equivalents, HR / COO / Chairman / MD, or the Finance HOD."""
    if actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() in _PII_VIEW_ROLES:
        return True
    eid = actor.get("employee_id") or ""
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "department": 1}) or {}
    dept = (u.get("department") or "").strip().upper()
    if "FINANCE" in dept:
        from helpers.org import get_department_head
        return await get_department_head(dept) == eid
    return False


@router.get("/employees/export/permissions")
async def export_permissions(request: Request):
    """pt.261 — lets the portal show/hide the export + Salary Sheet buttons."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    can_export = can_view_full_profile(actor)
    can_hr_write = (
        actor_rank(actor) >= 1000
        or (actor.get("role") or "").lower() in _PII_VIEW_ROLES
        or await verify_permission(actor["employee_id"], "employees", "update")
    )
    return {"can_export": bool(can_export), "can_salary": await _can_salary_sheet(actor), "can_reassign": bool(can_hr_write)}


# ── pt.264 — Fill Visa Dates: visit-visa staff with no visa expiry recorded ──
_VISIT_Q = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "$or": [{"employment_type": {"$regex": "^\\s*visit\\s*visa\\s*$", "$options": "i"}},
                                                   {"employment_category": {"$regex": "^\\s*visit\\s*visa\\s*$", "$options": "i"}}]}
_MISSING_VISA_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "department": 1, "designation": 1,
                      "employment_type": 1, "employment_category": 1, "date_of_joining": 1, "visa_expiry": 1, "passport_expiry": 1}


async def _can_fill_visa(request: Request) -> dict:
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() in _PII_VIEW_ROLES \
            or await verify_permission(actor["employee_id"], "employees", "update"):
        return actor
    raise HTTPException(status_code=403, detail="Only HR / employees administrators can fill visa dates")


@router.get("/employees/missing-visa-expiry")
async def missing_visa_expiry(request: Request):
    """Active visit-visa staff whose visa_expiry is blank/unparseable — one list for HR to fill in."""
    await _can_fill_visa(request)
    rows = []
    async for u in db.users.find(_VISIT_Q, _MISSING_VISA_PROJ).sort("employee_id", 1):
        if _iso_or_none(u.get("visa_expiry") or ""):
            continue
        rows.append({**u, "date_of_joining": _iso_or_none(u.get("date_of_joining") or "") or ""})
    return {"rows": rows, "count": len(rows)}


@router.post("/employees/bulk-visa-expiry")
async def bulk_visa_expiry(request: Request, body: dict = Body(...)):
    """{items:[{employee_id, visa_expiry (DD/MM/YYYY or ISO)}]} → sets each visa
    expiry through the normal visa/status rules; per-row errors never abort the batch."""
    actor = await _can_fill_visa(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=400, detail="items[] is required")
    if len(items) > 200:
        raise HTTPException(status_code=400, detail="At most 200 employees per batch")
    updated, errors = [], []
    now_iso = datetime.now(timezone.utc).isoformat()
    for it in items:
        eid = str((it or {}).get("employee_id") or "").strip()
        raw = str((it or {}).get("visa_expiry") or "").strip()
        iso = _iso_or_none(raw)
        if not eid or not iso:
            errors.append({"employee_id": eid, "error": "Enter a real date as DD/MM/YYYY"})
            continue
        try:
            datetime.strptime(iso, "%Y-%m-%d")
        except ValueError:
            errors.append({"employee_id": eid, "error": f"'{raw}' is not a valid date"})
            continue
        existing = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password": 0, "profile_picture": 0})
        if not existing:
            errors.append({"employee_id": eid, "error": "Employee not found"})
            continue
        try:
            await _gate_employee_write(request, eid, {"visa_expiry": iso})
            data = {"visa_expiry": iso}
            _apply_visa_status_rules(data, existing)
        except HTTPException as he:
            errors.append({"employee_id": eid, "error": str(he.detail)})
            continue
        data["updated_at"] = now_iso
        await db.users.update_one({"employee_id": eid}, {"$set": data})
        invalidate_user_cache(eid)
        await log_audit(employee_id=actor.get("employee_id", ""), action="visa_expiry_filled",
                        details=f"{eid} ({existing.get('name', '')}): visa expiry set to {iso[8:10]}/{iso[5:7]}/{iso[0:4]}"  # date-fmt-ok
                                + (f" · status → {data['employment_category']}" if data.get("employment_category") and data.get("employment_category") != existing.get("employment_category") else ""))
        updated.append({"employee_id": eid, "name": existing.get("name", ""), "visa_expiry": iso,
                        "employment_category": data.get("employment_category") or existing.get("employment_category")})
    remaining = len((await missing_visa_expiry(request))["rows"])
    return {"updated": len(updated), "rows": updated, "errors": errors, "remaining": remaining}


# ── pt.265 — HR data-quality strip: typo e-mails + probation end dates (+ missing visa) ──
_EMAIL_FIELDS = (("work_email", "Official e-mail"), ("personal_email", "Personal e-mail"), ("email", "E-mail"))
_PROBATION_Q = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "employment_category": {"$regex": "^\s*probation\s*$", "$options": "i"},
                "$or": [{"probation_end_date": None}, {"probation_end_date": ""}, {"probation_end_date": {"$exists": False}}]}
_DQ_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "department": 1, "designation": 1,
            "work_email": 1, "personal_email": 1, "email": 1, "date_of_joining": 1, "employment_category": 1}


async def _typo_email_rows() -> list:
    from helpers.security_alerts import email_typo_suggestion
    rows = []
    async for u in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, _DQ_PROJ).sort("employee_id", 1):
        for field, label in _EMAIL_FIELDS:
            addr = (u.get(field) or "").strip()
            sug = email_typo_suggestion(addr) if addr else ""
            if not sug:
                continue
            if field == "email" and addr.lower() == (u.get("work_email") or "").strip().lower():
                continue  # legacy mirror of the official address — fixed together with work_email
            rows.append({"employee_id": u["employee_id"], "name": u.get("name", ""), "branch_id": u.get("branch_id", ""),
                         "field": field, "field_label": label, "email": addr,
                         "suggested": addr.rsplit("@", 1)[0] + "@" + sug})
    return rows


async def _probation_missing_rows() -> list:
    rows = []
    async for u in db.users.find(_PROBATION_Q, _DQ_PROJ).sort("employee_id", 1):
        doj = _iso_or_none(u.get("date_of_joining") or "")
        proposed = ""
        if doj:
            try:
                proposed = _doj_plus_6_months(doj)
            except ValueError:
                proposed = ""
        rows.append({"employee_id": u["employee_id"], "name": u.get("name", ""), "branch_id": u.get("branch_id", ""),
                     "designation": u.get("designation", ""), "date_of_joining": doj or "", "proposed_end": proposed})
    return rows


@router.get("/employees/data-quality")
async def employee_data_quality(request: Request):
    """One call for the Employee Management strip: missing visa dates, typo e-mails, probation without end date,
    pt.458 — active staff with no Date of Birth (their default password cannot be their birthday)."""
    await _can_fill_visa(request)
    visa = (await missing_visa_expiry(request))["rows"]
    typo = await _typo_email_rows()
    prob = await _probation_missing_rows()
    overdue = await _probation_overdue_rows()
    dob = await _missing_dob_rows()
    return {"missing_visa": {"count": len(visa), "rows": visa}, "typo_emails": {"count": len(typo), "rows": typo},
            "probation_missing": {"count": len(prob), "rows": prob,
                                  "fillable": len([r for r in prob if r["proposed_end"]])},
            "probation_overdue": {"count": len(overdue), "rows": overdue},
            "missing_dob": {"count": len(dob), "rows": dob}}


# ── pt.458 — Date of Birth gap list (the DOB is the default / reset password) ──
_DOB_Q = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}
_DOB_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "department": 1, "designation": 1, "date_of_joining": 1, "date_of_birth": 1, "nationality": 1}


async def _missing_dob_rows() -> list:
    rows = []
    async for u in db.users.find(_DOB_Q, _DOB_PROJ).sort("employee_id", 1):
        if _iso_or_none(str(u.get("date_of_birth") or "")):
            continue
        rows.append({"employee_id": u["employee_id"], "name": u.get("name", ""), "branch_id": u.get("branch_id", ""), "department": u.get("department", ""),
                     "designation": u.get("designation", ""), "nationality": u.get("nationality", ""), "date_of_joining": _iso_or_none(str(u.get("date_of_joining") or "")) or ""})
    return rows


@router.get("/employees/missing-dob")
async def missing_dob(request: Request):
    await _can_fill_visa(request)
    rows = await _missing_dob_rows()
    return {"rows": rows, "count": len(rows)}


@router.post("/employees/bulk-dob")
async def bulk_dob(request: Request, body: dict = Body(...)):
    """{items:[{employee_id, date_of_birth (DD/MM/YYYY or ISO)}]} → fills the Date of Birth; per-row errors never abort the batch.
    The DOB only becomes the password when an admin resets it — nothing changes for a signed-in employee."""
    actor = await _can_fill_visa(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=400, detail="items[] is required")
    if len(items) > 200:
        raise HTTPException(status_code=400, detail="At most 200 employees per batch")
    updated, errors = [], []
    now_iso = datetime.now(timezone.utc).isoformat()
    today = datetime.now(timezone.utc).date()
    for it in items:
        eid = str((it or {}).get("employee_id") or "").strip()
        raw = str((it or {}).get("date_of_birth") or "").strip()
        iso = _iso_or_none(raw)
        if not eid or not iso:
            errors.append({"employee_id": eid, "error": "Enter a real date as DD/MM/YYYY"})
            continue
        try:
            d = datetime.strptime(iso, "%Y-%m-%d").date()
        except ValueError:
            errors.append({"employee_id": eid, "error": f"'{raw}' is not a valid date"})
            continue
        age = (today - d).days // 365
        if age < 16 or age > 80:
            errors.append({"employee_id": eid, "error": f"{raw} gives an age of {age} — check the year"})
            continue
        existing = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "date_of_birth": 1})
        if not existing:
            errors.append({"employee_id": eid, "error": "Employee not found"})
            continue
        try:
            await _gate_employee_write(request, eid, {"date_of_birth": iso})
        except HTTPException as he:
            errors.append({"employee_id": eid, "error": str(he.detail)})
            continue
        await db.users.update_one({"employee_id": eid}, {"$set": {"date_of_birth": iso, "updated_at": now_iso}})
        invalidate_user_cache(eid)
        await log_audit(employee_id=actor.get("employee_id", ""), action="dob_filled",
                        details=f"{eid} ({existing.get('name', '')}): date of birth set to {iso[8:10]}/{iso[5:7]}/{iso[0:4]}")  # date-fmt-ok
        updated.append({"employee_id": eid, "name": existing.get("name", ""), "date_of_birth": iso})
    return {"updated": len(updated), "rows": updated, "errors": errors, "remaining": len(await _missing_dob_rows())}


@router.post("/employees/fix-typo-emails")
async def fix_typo_emails(request: Request, body: dict = Body(...)):
    """{items:[{employee_id, field, email}]} → replaces a typo address with the corrected one."""
    actor = await _can_fill_visa(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=400, detail="items[] is required")
    allowed_fields = {f for f, _ in _EMAIL_FIELDS}
    updated, errors = [], []
    now_iso = datetime.now(timezone.utc).isoformat()
    for it in items:
        eid = str((it or {}).get("employee_id") or "").strip()
        field = str((it or {}).get("field") or "").strip()
        new = str((it or {}).get("email") or "").strip().lower()
        if not eid or field not in allowed_fields:
            errors.append({"employee_id": eid, "field": field, "error": "employee_id and a valid field are required"})
            continue
        err = validate_email(new, dict(_EMAIL_FIELDS)[field])
        if not new or err:
            errors.append({"employee_id": eid, "field": field, "error": err or "Enter the corrected e-mail address"})
            continue
        existing = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "work_email": 1, "email": 1, "personal_email": 1})
        if not existing:
            errors.append({"employee_id": eid, "field": field, "error": "Employee not found"})
            continue
        try:
            await _gate_employee_write(request, eid, {field: new})
        except HTTPException as he:
            errors.append({"employee_id": eid, "field": field, "error": str(he.detail)})
            continue
        old = (existing.get(field) or "").strip()
        upd = {field: new, "updated_at": now_iso}
        if field == "work_email" and (existing.get("email") or "").strip().lower() == old.lower():
            upd["email"] = new  # keep the legacy mirror in step
        await db.users.update_one({"employee_id": eid}, {"$set": upd})
        invalidate_user_cache(eid)
        await log_audit(employee_id=actor.get("employee_id", ""), action="email_typo_fixed",
                        details=f"{eid} ({existing.get('name', '')}): {field} {old or '—'} → {new}")
        updated.append({"employee_id": eid, "field": field, "email": new})
    return {"updated": len(updated), "rows": updated, "errors": errors, "remaining": len(await _typo_email_rows())}


@router.post("/employees/backfill-probation")
async def backfill_probation(request: Request, body: dict = Body(default={})):
    """Probation staff with no end date → Date of Joining + 6 months. {dry_run:true} previews only."""
    actor = await _can_fill_visa(request)
    dry_run = bool((body or {}).get("dry_run"))
    rows = await _probation_missing_rows()
    fillable = [r for r in rows if r["proposed_end"]]
    skipped = [r for r in rows if not r["proposed_end"]]
    if dry_run:
        return {"dry_run": True, "would_update": len(fillable), "rows": fillable, "skipped": skipped}
    now_iso = datetime.now(timezone.utc).isoformat()
    updated = []
    for r in fillable:
        try:
            await _gate_employee_write(request, r["employee_id"], {"probation_end_date": r["proposed_end"]})
        except HTTPException as he:
            skipped.append({**r, "error": str(he.detail)})
            continue
        res = await db.users.update_one({"employee_id": r["employee_id"], **{"$or": _PROBATION_Q["$or"]}},
                                        {"$set": {"probation_end_date": r["proposed_end"], "updated_at": now_iso}})
        if not res.modified_count:
            continue
        invalidate_user_cache(r["employee_id"])
        p = r["proposed_end"]
        await log_audit(employee_id=actor.get("employee_id", ""), action="probation_end_backfilled",
                        details=f"{r['employee_id']} ({r['name']}): probation end set to {p[8:10]}/{p[5:7]}/{p[0:4]} (joining + 6 months)")  # date-fmt-ok
        updated.append(r)
    return {"dry_run": False, "updated": len(updated), "rows": updated, "skipped": skipped, "remaining": len(await _probation_missing_rows())}


# ── pt.267 — Overdue probations (Confirm / Extend) + Bulk reassign manager ──
async def _probation_overdue_rows() -> list:
    today = datetime.now(timezone.utc).date()
    rows = []
    q = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "employment_category": {"$regex": "^\\s*probation\\s*$", "$options": "i"},
         "probation_end_date": {"$nin": [None, ""]}}
    async for u in db.users.find(q, {**_DQ_PROJ, "probation_end_date": 1}).sort("probation_end_date", 1):
        end = _iso_or_none(u.get("probation_end_date") or "")
        if not end:
            continue
        try:
            d = datetime.strptime(end, "%Y-%m-%d").date()
        except ValueError:
            continue
        if d >= today:
            continue
        rows.append({"employee_id": u["employee_id"], "name": u.get("name", ""), "branch_id": u.get("branch_id", ""),
                     "designation": u.get("designation", ""), "department": u.get("department", ""),
                     "date_of_joining": _iso_or_none(u.get("date_of_joining") or "") or "", "probation_end_date": end,
                     "days_overdue": (today - d).days})
    return rows


@router.post("/employees/probation-decision")
async def probation_decision(request: Request, body: dict = Body(...)):
    """{items:[{employee_id, action:'confirm'|'extend', confirmed_date?, new_end_date?}]}.
    confirm → status CONFIRMED + confirmed_date (default = the probation end date);
    extend  → new probation_end_date (must be after the current one)."""
    actor = await _can_fill_visa(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=400, detail="items[] is required")
    updated, errors = [], []
    now_iso = datetime.now(timezone.utc).isoformat()
    for it in items:
        eid = str((it or {}).get("employee_id") or "").strip()
        action = str((it or {}).get("action") or "").strip().lower()
        if not eid or action not in ("confirm", "extend"):
            errors.append({"employee_id": eid, "error": "action must be 'confirm' or 'extend'"})
            continue
        existing = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password": 0, "profile_picture": 0})
        if not existing:
            errors.append({"employee_id": eid, "error": "Employee not found"})
            continue
        cur_end = _iso_or_none(existing.get("probation_end_date") or "") or ""
        if action == "confirm":
            cd = _iso_or_none(str((it or {}).get("confirmed_date") or "")) or cur_end or datetime.now(timezone.utc).strftime("%Y-%m-%d")
            try:
                datetime.strptime(cd, "%Y-%m-%d")
            except ValueError:
                errors.append({"employee_id": eid, "error": "confirmed_date must be a real date (DD/MM/YYYY)"})
                continue
            data = {"employment_category": "CONFIRMED", "confirmed_date": cd}
            detail = f"{eid} ({existing.get('name', '')}): probation CONFIRMED, confirmed on {cd[8:10]}/{cd[5:7]}/{cd[0:4]}"  # date-fmt-ok
            act_name = "probation_confirmed"
        else:
            ne = _iso_or_none(str((it or {}).get("new_end_date") or ""))
            if not ne:
                errors.append({"employee_id": eid, "error": "new_end_date is required to extend (DD/MM/YYYY)"})
                continue
            try:
                datetime.strptime(ne, "%Y-%m-%d")
            except ValueError:
                errors.append({"employee_id": eid, "error": f"'{it.get('new_end_date')}' is not a valid date"})
                continue
            if cur_end and ne <= cur_end:
                errors.append({"employee_id": eid, "error": f"New end date must be after the current one ({cur_end[8:10]}/{cur_end[5:7]}/{cur_end[0:4]})"})  # date-fmt-ok
                continue
            data = {"probation_end_date": ne, "employment_category": "PROBATION"}
            detail = f"{eid} ({existing.get('name', '')}): probation EXTENDED {cur_end or '—'} → {ne[8:10]}/{ne[5:7]}/{ne[0:4]}"  # date-fmt-ok
            act_name = "probation_extended"
        try:
            await _gate_employee_write(request, eid, data)
            _apply_visa_status_rules(data, existing)
        except HTTPException as he:
            errors.append({"employee_id": eid, "error": str(he.detail)})
            continue
        data["updated_at"] = now_iso
        await db.users.update_one({"employee_id": eid}, {"$set": data})
        invalidate_user_cache(eid)
        await log_audit(employee_id=actor.get("employee_id", ""), action=act_name, details=detail)
        updated.append({"employee_id": eid, "name": existing.get("name", ""), "action": action,
                        "employment_category": data.get("employment_category"), "confirmed_date": data.get("confirmed_date"),
                        "probation_end_date": data.get("probation_end_date", cur_end)})
    return {"updated": len(updated), "rows": updated, "errors": errors, "remaining": len(await _probation_overdue_rows())}


@router.get("/employees/managers-summary")
async def managers_summary(request: Request):
    """Every manager_id in use among active staff with their team size (for the bulk-reassign picker)."""
    await _can_fill_visa(request)
    counts: dict = {}
    async for u in db.users.find({"is_active": {"$ne": False}, "manager_id": {"$nin": [None, ""]}}, {"_id": 0, "manager_id": 1}):
        counts[u["manager_id"]] = counts.get(u["manager_id"], 0) + 1
    people = {}
    async for u in db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "branch_id": 1}):
        people[u["employee_id"]] = u
    managers = []
    for mid, n in counts.items():
        p = people.get(mid) or {}
        managers.append({"employee_id": mid, "name": p.get("name") or f"(inactive / unknown {mid})", "role": p.get("role", ""),
                         "designation": p.get("designation", ""), "branch_id": p.get("branch_id", ""), "team_size": n,
                         "active": bool(p)})
    managers.sort(key=lambda m: (-m["team_size"], m["name"]))
    return {"managers": managers, "unassigned": await db.users.count_documents({"is_active": {"$ne": False}, "$or": [{"manager_id": None}, {"manager_id": ""}, {"manager_id": {"$exists": False}}]})}


@router.post("/employees/bulk-reassign-manager")
async def bulk_reassign_manager(request: Request, body: dict = Body(...)):
    """{new_manager_id, from_manager_id?, employee_ids?, dry_run?} → moves the whole team
    of `from_manager_id` (and/or the listed employees) under `new_manager_id`."""
    actor = await _can_fill_visa(request)
    new_mgr = str(body.get("new_manager_id") or "").strip()
    from_mgr = str(body.get("from_manager_id") or "").strip()
    ids = body.get("employee_ids") if isinstance(body.get("employee_ids"), list) else []
    ids = [str(x).strip() for x in ids if str(x).strip()]
    dry_run = bool(body.get("dry_run"))
    if not new_mgr:
        raise HTTPException(status_code=400, detail="new_manager_id is required")
    if not from_mgr and not ids:
        raise HTTPException(status_code=400, detail="Give a from_manager_id (whole team) and/or employee_ids")
    mgr = await db.users.find_one({"employee_id": new_mgr}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1, "role": 1})
    if not mgr or mgr.get("is_active") is False:
        raise HTTPException(status_code=400, detail=f"New manager {new_mgr} is not an active employee")
    q: dict = {"is_active": {"$ne": False}}
    ors = []
    if from_mgr:
        ors.append({"manager_id": from_mgr})
    if ids:
        ors.append({"employee_id": {"$in": ids}})
    q["$or"] = ors
    team = await db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1, "manager_id": 1}).sort("employee_id", 1).to_list(2000)
    team = [t for t in team if t["employee_id"] != new_mgr]  # nobody manages themselves
    already = [t for t in team if t.get("manager_id") == new_mgr]
    to_move = [t for t in team if t.get("manager_id") != new_mgr]
    if dry_run:
        return {"dry_run": True, "new_manager": mgr, "would_update": len(to_move), "rows": to_move, "already_under_new_manager": len(already)}
    now_iso = datetime.now(timezone.utc).isoformat()
    moved, errors = [], []
    for t in to_move:
        try:
            await _gate_employee_write(request, t["employee_id"], {"manager_id": new_mgr})
        except HTTPException as he:
            errors.append({"employee_id": t["employee_id"], "error": str(he.detail)})
            continue
        await db.users.update_one({"employee_id": t["employee_id"]}, {"$set": {"manager_id": new_mgr, "updated_at": now_iso}})
        invalidate_user_cache(t["employee_id"])
        moved.append({**t, "old_manager_id": t.get("manager_id"), "manager_id": new_mgr})
    if moved:
        await log_audit(employee_id=actor.get("employee_id", ""), action="bulk_manager_reassigned",
                        details=f"{len(moved)} employee(s) moved to manager {new_mgr} ({mgr.get('name', '')})"
                                + (f" from {from_mgr}" if from_mgr else "") + ": " + ", ".join(m["employee_id"] for m in moved[:60]) + (" …" if len(moved) > 60 else ""))
    return {"dry_run": False, "updated": len(moved), "rows": moved, "errors": errors, "new_manager": mgr}


@router.put("/employees/{employee_id}/full")
async def update_employee_full(employee_id: str, update_data: dict, request: Request):
    """Update employee with full details"""
    existing = await db.users.find_one({"employee_id": employee_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Don't allow password update through this endpoint
    update_data.pop("password", None)
    update_data.pop("_id", None)
    update_data.pop("employee_id", None)
    update_data.pop("session_epoch", None)
    await _gate_employee_write(request, employee_id, update_data)
    _left_now = False
    if update_data.get("is_active") is False or str(update_data.get("status") or "").lower() in ("inactive", "resigned", "terminated"):
        if existing.get("is_active") is not False:  # pt.524 — safety lock, max 5 switched off a day
            from helpers.deactivation_guard import guard_deactivations
            await guard_deactivations([employee_id])
            update_data.setdefault("deactivated_at", datetime.utcnow().isoformat())
            _left_now = True

    # v213.148 — "Always include in targets" HR override → store a real boolean.
    if "always_include_in_targets" in update_data:
        _v = update_data["always_include_in_targets"]
        update_data["always_include_in_targets"] = (
            _v is True or str(_v).strip().lower() in ("true", "1", "yes", "on")
        )
    # pt.302 — "Exclude from Sales Targets" (inverse override; wins over include).
    if "exclude_from_targets" in update_data:
        _v = update_data["exclude_from_targets"]
        update_data["exclude_from_targets"] = (
            _v is True or str(_v).strip().lower() in ("true", "1", "yes", "on")
        )
        if update_data["exclude_from_targets"]:
            update_data["always_include_in_targets"] = False
    if "attendance_exempt" in update_data:  # pt.524 — "No punch needed" (owners / partners): days count as present
        _v = update_data["attendance_exempt"]
        update_data["attendance_exempt"] = _v is True or str(_v).strip().lower() in ("true", "1", "yes", "on")
    
    # Validate phone numbers
    phone_errors = validate_all_phones(update_data)
    if phone_errors:
        raise HTTPException(status_code=400, detail="; ".join(phone_errors))
    
    # Validate email addresses
    email_errors = validate_all_emails(update_data)
    if email_errors:
        raise HTTPException(status_code=400, detail="; ".join(email_errors))

    _gaps = _required_profile_gaps(update_data, existing)
    if _gaps:
        raise HTTPException(status_code=400, detail="Please fill required fields: " + ", ".join(_gaps))
    
    # Enforce UPPERCASE for all text fields except email (lowercase)
    TEXT_FIELDS_UPPER = {"name", "first_name", "middle_name", "last_name", "nationality", "religion",
                         "mother_tongue", "blood_group", "address", "passport_name", "designation",
                         "department", "emergency_contact", "emergency_contact_name", 
                         "emergency_contact_relationship", "passport_number", "visa_number",
                         "emirates_id", "labour_id", "bank_name", "bank_branch",
                         "marital_status", "gender", "employment_type", "grade", "section",
                         "insurance_provider", "coverage_type", "uniform_size",
                         "iban", "swift_code", "wps_person_id"}
    for field in TEXT_FIELDS_UPPER:
        if field in update_data and isinstance(update_data[field], str):
            update_data[field] = update_data[field].strip().upper()
    # Strip numbers from name fields
    NAME_FIELDS_UPDATE = {"name", "first_name", "middle_name", "last_name", "emergency_contact_name"}
    for field in NAME_FIELDS_UPDATE:
        if field in update_data and isinstance(update_data[field], str):
            update_data[field] = " ".join(re.sub(r'[0-9]', '', update_data[field]).split())   # pt.621 — single spaces only
    if "email" in update_data and isinstance(update_data["email"], str):
        update_data["email"] = update_data["email"].strip().lower()
    if "hobbies" in update_data and isinstance(update_data["hobbies"], list):
        update_data["hobbies"] = [h.strip().upper() for h in update_data["hobbies"] if isinstance(h, str)]
    # Normalize date fields: convert DD/MM/YYYY (or DD-MM-YYYY) to ISO YYYY-MM-DD
    _dmy_date_fields = ['date_of_birth','date_of_joining','passport_issue_date','passport_expiry',
                        'emirates_id_issue_date','emirates_id_expiry','visa_issue_date','visa_expiry',
                        'labour_card_expiry','insurance_card_expiry','probation_end_date','confirmed_date']
    for _df in _dmy_date_fields:
        _v = update_data.get(_df)
        if _v and isinstance(_v, str):
            _m = re.match(r'^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$', _v.strip())
            if _m:
                update_data[_df] = f"{_m.group(3)}-{_m.group(2).zfill(2)}-{_m.group(1).zfill(2)}"
    if any(k in update_data for k in ("employment_type", "employment_category", "visa_expiry", "probation_end_date", "date_of_joining")):
        _apply_visa_status_rules(update_data, existing)  # pt.260
    
    # Recalculate name if name parts are updated
    if any(k in update_data for k in ["first_name", "middle_name", "last_name"]):
        first = update_data.get("first_name", existing.get("first_name", ""))
        middle = update_data.get("middle_name", existing.get("middle_name", ""))
        last = update_data.get("last_name", existing.get("last_name", ""))
        name_parts = [first]
        if middle:
            name_parts.append(middle)
        name_parts.append(last)
        update_data["name"] = " ".join(" ".join(p for p in name_parts if p).split())   # pt.621
    else:
        # Never allow direct name override without changing name parts
        update_data.pop("name", None)
    _rename_old = existing.get("name") or ""
    _rename_new = update_data.get("name")
    
    # Recalculate gross salary if any salary component changes
    salary_fields = ["basic_salary", "housing_allowance", "transport_allowance", 
                     "food_allowance", "phone_allowance", "other_allowances", "special_allowance"]
    if any(k in update_data for k in salary_fields):
        basic = update_data.get("basic_salary", existing.get("basic_salary", 0)) or 0
        housing = update_data.get("housing_allowance", existing.get("housing_allowance", 0)) or 0
        transport = update_data.get("transport_allowance", existing.get("transport_allowance", 0)) or 0
        food = update_data.get("food_allowance", existing.get("food_allowance", 0)) or 0
        phone = update_data.get("phone_allowance", existing.get("phone_allowance", 0)) or 0
        other = update_data.get("other_allowances", existing.get("other_allowances", 0)) or 0
        special = update_data.get("special_allowance", existing.get("special_allowance", 0)) or 0
        update_data["gross_salary"] = basic + housing + transport + food + phone + other + special
    
    # Normalize assigned_branches via the canonical alias map so typos
    # like "MUSSAFAH" auto-correct to "MUSAFFAH" before save.
    if "assigned_branches" in update_data and isinstance(update_data["assigned_branches"], list):
        _normed = []
        _seen = set()
        for b in update_data["assigned_branches"]:
            if not b:
                continue
            n = normalize_branch(b)
            if n and n not in _seen:
                _seen.add(n)
                _normed.append(n)
        update_data["assigned_branches"] = _normed
    _heads_shown = update_data.pop("assigned_branches_heads_shown", None)
    if isinstance(update_data.get("assigned_branches"), list):
        await drop_unticked_director_heads(employee_id, existing.get("assigned_branches") or [], update_data["assigned_branches"],
                                           _heads_shown if isinstance(_heads_shown, list) else None)
    
    # pt.104 — a branch change re-inherits that branch's configured director
    # (unless the caller explicitly set director_id in this same update).
    if "branch_id" in update_data and "director_id" not in update_data:
        _role = (update_data.get("role") or existing.get("role") or "").lower()
        if _role not in _NON_INHERIT_DIRECTOR_ROLES:
            _did = await resolve_branch_director(update_data.get("branch_id") or "")
            if _did and _did != employee_id:
                update_data["director_id"] = _did
    
    # Keep legacy `email`/`mobile_number` in sync as hidden fallbacks so older
    # display + notification paths still work after the official/personal split.
    # IMPORTANT: clearing the Official Email must ALSO clear the legacy `email`
    # mirror, otherwise the list view keeps showing the stale value.
    if "work_email" in update_data:
        _we = (str(update_data["work_email"]).strip().lower()
               if update_data.get("work_email") else None)
        update_data["work_email"] = _we
        update_data["email"] = _we
    if ("official_mobile" in update_data) or ("personal_mobile" in update_data):
        _off = update_data.get("official_mobile") or existing.get("official_mobile")
        _per = update_data.get("personal_mobile") or existing.get("personal_mobile")
        _legacy = _off or _per
        if _legacy:
            update_data["mobile_number"] = _legacy

    _pid_changed = False
    if "biometric_id" in update_data:  # pt.504 — Punch ID (BioTime machine number), one per person
        from routes.biotime_attendance import check_punch_id, norm_pid
        try:
            update_data["biometric_id"] = await check_punch_id(update_data.get("biometric_id"), employee_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        _pid_changed = norm_pid(existing.get("biometric_id")) != norm_pid(update_data["biometric_id"])

    update_data["updated_at"] = datetime.utcnow().isoformat()
    
    await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": update_data}
    )
    _bump_users_cache()
    if _pid_changed:
        from routes.biotime_attendance import remap_soon
        remap_soon()

    # pt.278 — audit the "Always include in Sales Targets" override: it silently puts a
    # person onto every Set-Targets roster (Shanbacker/IT was left ON by a test session
    # with no trace), so record who flipped it and when.
    roster_warning = None
    if "always_include_in_targets" in update_data and bool(existing.get("always_include_in_targets")) != update_data["always_include_in_targets"]:
        _actor = current_actor(request) or {}
        await log_audit(employee_id=str(_actor.get("employee_id") or ""), action="always_include_in_targets_changed",
                        details=f"{existing.get('name')} ({employee_id}): Always include in Sales Targets → {'ON' if update_data['always_include_in_targets'] else 'OFF'}")
        # pt.279 — roster sanity: warn HR when the override is the ONLY reason this person
        # lands on a Set-Targets roster (HO / IT / Finance / Marketing / Store Director).
        if update_data["always_include_in_targets"]:
            from routes.sales_dashboard.core import roster_override_reason
            from helpers.roster_sanity import alert_roster_override
            _merged = {**existing, **update_data, "employee_id": employee_id}
            _why = roster_override_reason(_merged)
            if _why:
                try:
                    _alert = await alert_roster_override(_merged, _actor, _why)
                    roster_warning = {"reason": _why, "hr_notified": [r["name"] for r in _alert.get("recipients", [])]}
                except Exception as _e:  # noqa: BLE001
                    logging.getLogger(__name__).warning("[roster-sanity] alert failed for %s: %s", employee_id, _e)
                    roster_warning = {"reason": _why, "hr_notified": []}

    # 2026-06 — Branch-transfer cleanup (history-preserving, per user pt.122):
    # when a staffer moves branches we KEEP every historical AND current-month
    # target/sales row exactly as-is under its original period+branch (full
    # history is never destroyed). We only clear FUTURE (not-yet-started)
    # month target rows still sitting under the OLD branch, so stale forward
    # figures don't linger under the previous store head.
    stale_cleared = 0
    _new_branch_raw = update_data.get("branch_id")
    if _new_branch_raw:
        _new_branch = normalize_branch(_new_branch_raw)
        _old_branch = normalize_branch(existing.get("branch_id") or "")
        if _new_branch and _new_branch != _old_branch:
            _now = datetime.utcnow()
            _cy, _cm = _now.year, _now.month
            # Strictly-future months only (current month is in-progress → kept).
            _rows = await db.employee_sales_targets.find(
                {"employee_id": employee_id,
                 "$or": [{"year": {"$gt": _cy}}, {"year": _cy, "month": {"$gt": _cm}}]},
                {"_id": 1, "branch": 1}
            ).to_list(1000)
            _stale_ids = [r["_id"] for r in _rows
                          if normalize_branch(r.get("branch") or "") != _new_branch]
            if _stale_ids:
                _res = await db.employee_sales_targets.delete_many({"_id": {"$in": _stale_ids}})
                stale_cleared = _res.deleted_count

    if "exclude_from_targets" in update_data and bool(existing.get("exclude_from_targets")) != update_data["exclude_from_targets"]:
        _actor_x = current_actor(request) or {}
        await log_audit(employee_id=str(_actor_x.get("employee_id") or ""), action="exclude_from_targets_changed",
                        details=f"{existing.get('name')} ({employee_id}): Exclude from Sales Targets → {'ON' if update_data['exclude_from_targets'] else 'OFF'}")

    # pt.300 — Rename Guard: pin the old spelling as an alias + audit.
    rename_guard = None
    if _rename_new and (_rename_new or "").strip().upper() != (_rename_old or "").strip().upper():
        try:
            _ra = current_actor(request)
            rename_guard = await _on_employee_renamed(employee_id, _rename_old, _rename_new, actor=str((_ra or {}).get("employee_id") or ""))
        except Exception as _rge:  # noqa: BLE001
            logger.warning(f"rename-guard failed for {employee_id}: {_rge}")

    await fill_blank_heads([employee_id])
    if _left_now:   # pt.620 — a store's Director / Manager has left: HR and 007 are told
        from helpers import head_left
        head_left.kick([employee_id], current_actor(request))
    return {"success": True, "message": "Employee updated successfully", "stale_targets_cleared": stale_cleared,
            "roster_warning": roster_warning, "rename_guard": rename_guard}

@router.get("/employees/expiring-documents")
async def get_expiring_documents_list(days: int = None):
    """Get list of employees with expiring documents (uses settings-based thresholds)"""
    employees = await db.users.find({"status": {"$ne": "inactive"}}).to_list(1000)
    
    # Fetch dynamic expiry settings
    doc_expiry_settings = await db.settings.find_one({"setting_type": "document_expiry"}, {"_id": 0})
    doc_config = doc_expiry_settings.get("config", {}) if doc_expiry_settings else {}
    
    expiring = []
    today = datetime.utcnow().date()
    
    for emp in employees:
        alerts = []
        
        def check_expiry(date_str, doc_name, doc_key):
            default_days = 180 if doc_key == "passport" else 60
            threshold = days if days else doc_config.get(doc_key, {}).get("due_days", default_days)
            if date_str:
                try:
                    exp_date = datetime.fromisoformat(date_str.replace('Z', '')).date()
                    days_until = (exp_date - today).days
                    if days_until <= threshold:
                        alerts.append({
                            "document": doc_name,
                            "expiry_date": date_str,
                            "days_until_expiry": days_until,
                            "threshold_days": threshold,
                            "status": "expired" if days_until < 0 else "critical" if days_until <= 30 else "warning"
                        })
                except Exception:
                    pass
        
        check_expiry(emp.get("passport_expiry"), "Passport", "passport")
        check_expiry(emp.get("emirates_id_expiry"), "Emirates ID", "emirates_id")
        check_expiry(emp.get("visa_expiry"), "Visa", "visa")
        check_expiry(emp.get("labour_card_expiry"), "Labour Card", "labour_card")
        check_expiry(emp.get("insurance_card_expiry"), "Medical Insurance", "insurance")
        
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

@router.get("/users")
async def get_all_users(request: Request, role: Optional[str] = None, branch_id: Optional[str] = None, department: Optional[str] = None, include_inactive: bool = False, light: bool = False):
    _ck = (role, branch_id, department, bool(include_inactive), bool(light))
    _now = _time.time()
    _hit = _USERS_CACHE.get(_ck)
    if _hit and (_now - _hit[0]) < _USERS_TTL:
        return await _directory_view(request, _hit[1])
    query = {}
    if not include_inactive:
        # Resigned / inactive employees are hidden everywhere by default.
        # Pass include_inactive=true only from explicit admin tooling.
        query["is_active"] = {"$ne": False}
    if role:
        query["role"] = role
    if branch_id:
        query["branch_id"] = branch_id
    if department:
        query["department"] = department

    # pt.187 — `light=true` drops the heavy base64 `profile_picture` (one doc can
    # be ~1.6MB) for list/table screens that never render avatars → much faster.
    _proj = {"_id": 0, "password": 0}
    if light:
        _proj["profile_picture"] = 0
    users = await db.users.find(query, _proj).sort("employee_id", 1).to_list(1000)
    # Populate email and ensure required fields have non-null defaults
    for u in users:
        if not u.get("email"):
            # Official email only — never leak the personal email into this slot.
            u["email"] = u.get("work_email") or None
        # Use 'or' instead of setdefault to also handle explicit null values
        u["employee_id"] = u.get("employee_id") or ""
        u["name"] = u.get("name") or u.get("first_name") or "Unknown"
        u["role"] = u.get("role") or "employee"
        u["designation"] = u.get("designation") or ""
        u["department"] = u.get("department") or ""
        u["branch_id"] = u.get("branch_id") or ""
        if u.get("is_admin") is None:
            u["is_admin"] = False
        if u.get("is_active") is None:
            u["is_active"] = True
    _USERS_CACHE[_ck] = (_now, users)
    return await _directory_view(request, users)

@router.get("/users/count")
async def get_users_count():
    """pt.187 — lightweight active/total user counts for the Dashboard, so it no
    longer pulls every user doc (incl. base64 profile_picture) just to count."""
    total = await db.users.count_documents({})
    active = await db.users.count_documents({"is_active": {"$ne": False}})
    return {"total": total, "active": active}


@router.get("/users/team-assignments")
async def get_team_assignments(branch_id: Optional[str] = None):
    """Active employees with manager/director/hod resolved LIVE from Branch
    Management + Department Heads (resigned/inactive excluded)."""
    from helpers.org import resolve_team_assignments
    return await resolve_team_assignments(branch_id)

@router.get("/users/managers-list")
async def get_managers_list():
    """Get all users who can be managers/directors/HODs"""
    mgr_roles = ["manager", "director", "cluster_director", "zonal_director", "hod", "coo", "chairman", "superadmin", "hr"]
    users = await db.users.find(
        {"role": {"$in": mgr_roles}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "designation": 1}
    ).to_list(500)
    return users

@router.get("/users/oversized")
async def get_oversized_user_records(threshold_kb: int = 200):
    """Photo Size Guard health check: list users whose stored profile_picture is
    unusually large (a bloated avatar slows EVERY read of that user's record —
    this is exactly what caused the app-wide slowness). Size is computed
    server-side via $strLenBytes, so this does NOT transfer the base64 payloads.
    NOTE: defined BEFORE /users/{employee_id} so it isn't swallowed by that
    dynamic route."""
    threshold = max(1, int(threshold_kb)) * 1024
    pipeline = [
        {"$addFields": {"_pp_bytes": {"$strLenBytes": {"$ifNull": ["$profile_picture", ""]}}}},
        {"$match": {"_pp_bytes": {"$gt": threshold}}},
        {"$project": {
            "_id": 0, "employee_id": 1, "name": 1,
            "avatar_kb": {"$round": [{"$divide": ["$_pp_bytes", 1024]}, 1]},
        }},
        {"$sort": {"avatar_kb": -1}},
    ]
    rows = await db.users.aggregate(pipeline).to_list(None)
    if rows:
        msg = f"{len(rows)} user record(s) have an oversized photo (over {threshold_kb}KB). Re-uploading their photo will auto-optimize it."
    else:
        msg = f"All good — no user photo exceeds {threshold_kb}KB."
    return {"threshold_kb": threshold_kb, "count": len(rows), "message": msg, "records": rows}



@router.get("/users/{employee_id}")
async def get_user(employee_id: str, request: Request):
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "password": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    # Populate email from the official (work) email only if not set — never the personal one.
    if not user.get("email"):
        user["email"] = user.get("work_email") or None
    # Ensure required fields are non-null
    user["name"] = user.get("name") or user.get("first_name") or "Unknown"
    user["role"] = user.get("role") or "employee"
    user["employee_id"] = user.get("employee_id") or employee_id
    if not await can_view_full_profile_async(current_actor(request), employee_id):
        return scrub_profile(user)
    return user

class BulkAssignRequest(BaseModel):
    field: str  # "manager_id", "director_id", "hod_id"
    value: str  # employee_id of the manager/director/hod
    employee_ids: List[str]  # list of employee_ids to assign

@router.put("/users/bulk-assign")
async def bulk_assign_reporting(req: BulkAssignRequest, request: Request):
    """Bulk assign manager_id / director_id / hod_id to multiple employees"""
    await require_actor_permission(request, "employees", "update")
    allowed_fields = {"manager_id", "director_id", "hod_id", "reviewer_1", "reviewer_2", "reviewer_3"}
    if req.field not in allowed_fields:
        raise HTTPException(status_code=400, detail=f"Field must be one of: {', '.join(allowed_fields)}")
    
    if not req.employee_ids:
        raise HTTPException(status_code=400, detail="employee_ids list is empty")
    
    # Verify the target user exists
    if req.value:
        target = await db.users.find_one({"employee_id": req.value}, {"_id": 0, "name": 1})
        if not target:
            raise HTTPException(status_code=404, detail=f"User {req.value} not found")
    
    result = await db.users.update_many(
        {"employee_id": {"$in": req.employee_ids}},
        {"$set": {req.field: req.value, "updated_at": datetime.utcnow().isoformat()}}
    )
    _bump_users_cache()
    
    return {"message": f"Updated {result.modified_count} employees", "modified_count": result.modified_count}

@router.put("/users/clear-assign")
async def clear_assign_reporting(req: BulkAssignRequest, request: Request):
    """Clear (unset) manager_id / director_id / hod_id for multiple employees"""
    await require_actor_permission(request, "employees", "update")
    allowed_fields = {"manager_id", "director_id", "hod_id", "reviewer_1", "reviewer_2", "reviewer_3"}
    if req.field not in allowed_fields:
        raise HTTPException(status_code=400, detail=f"Field must be one of: {', '.join(allowed_fields)}")
    
    result = await db.users.update_many(
        {"employee_id": {"$in": req.employee_ids}},
        {"$set": {req.field: "", "updated_at": datetime.utcnow().isoformat()}}
    )
    _bump_users_cache()
    
    return {"message": f"Cleared {req.field} for {result.modified_count} employees", "modified_count": result.modified_count}


# v213.62 — Bulk branch assignment (director + manager) with dry-run.
# Resolves names → employee_ids and lets the caller stage assignments per
# branch with safe defaults: directors apply only to unassigned staff,
# managers apply to ALL staff in the branch.

class BranchAssignmentItem(BaseModel):
    """One per branch the caller wants to mutate."""
    branch: str  # branch_id (UPPER, e.g. "KARAMA", "BARSHA")
    director: Optional[str] = None  # employee_id OR first-name match
    manager: Optional[str] = None   # employee_id OR first-name match
    director_unassigned_only: bool = True  # only fill empty director_id
    manager_unassigned_only: bool = False  # default: overwrite all manager_id


class BulkAssignByBranchRequest(BaseModel):
    items: List[BranchAssignmentItem]
    commit: bool = False  # default: dry-run preview


def _canon_branch_key(s: str) -> str:
    """Strip non-alnum + uppercase. "AL BARSHA" -> "ALBARSHA"."""
    return "".join(ch for ch in (s or "").upper() if ch.isalnum())


# Branch aliases used for matching staff to a branch (mirrors the canonical
# map in sales_dashboard.py).
_BRANCH_ALIAS_GROUPS = [
    {"KARAMA", "ALKARAMA"},
    {"BARSHA", "ALBARSHA"},
    {"HAMDAN"},
    {"MUSAFFAH", "MUSSAFAH", "MUSSAFFAH"},
    {"MEENABAZAR", "MEENABAZAAR"},
    {"HO", "HEADOFFICE"},
    {"SAFARIMALLSHARJAH", "SAFARIMALL", "SHARJAH"},
]


def _branch_match_keys(target_branch: str) -> set:
    """Return the set of all canonical branch tokens that should be
    considered equivalent to `target_branch` when matching user records."""
    key = _canon_branch_key(target_branch)
    for group in _BRANCH_ALIAS_GROUPS:
        if key in group:
            return set(group)
    return {key}


async def _resolve_employee(token: str, target_branch_keys: set) -> Optional[dict]:
    """Resolve a name OR employee_id token to a user document.

    Resolution order:
      1. Exact employee_id match.
      2. Case-insensitive `name` regex (first-name match preferred when the
         token is a single word and the target branch is known — this is
         critical so "Sameer" returns Sameer-of-Karama not a Sameer in
         another branch).
      3. Falls back to any case-insensitive name contains-match.
    """
    if not token:
        return None
    token = str(token).strip()
    if not token:
        return None

    # 1. Exact employee_id (case-insensitive)
    direct = await db.users.find_one(
        {"employee_id": {"$regex": f"^{re.escape(token)}$", "$options": "i"}},
        {"_id": 0, "password": 0},
    )
    if direct:
        return direct

    # 2. Name regex (escape user input to prevent regex injection)
    pattern = re.escape(token)
    candidates = await db.users.find(
        {"name": {"$regex": pattern, "$options": "i"}},
        {"_id": 0, "password": 0},
    ).to_list(50)
    if not candidates:
        return None

    # Prefer a candidate whose branch matches the target branch, then prefer
    # candidates whose role is a director/manager-tier role.
    def _branch_key(u):
        return _canon_branch_key(u.get("branch_id") or u.get("branch") or "")

    def _score(u):
        s = 0
        if _branch_key(u) in target_branch_keys:
            s += 10
        role = (u.get("role") or "").lower()
        if role in {"director", "cluster_director", "zonal_director", "manager", "hod", "coo", "md", "chairman"}:
            s += 5
        # Slight boost for exact first-name match
        first = (u.get("name") or "").split()[0].upper()
        if first == token.upper():
            s += 3
        return s

    candidates.sort(key=_score, reverse=True)
    return candidates[0]


@router.post("/users/bulk-assign-by-branch")
async def bulk_assign_by_branch(req: BulkAssignByBranchRequest, request: Request):
    """Stage (or commit) bulk director + reporting-manager assignments
    across one or more branches.

    Dry-run by default — returns the resolved director/manager per branch
    and a preview of every employee that would be touched, with no DB
    mutation. Call again with `commit=true` to actually apply.
    """
    await require_actor_permission(request, "employees", "update")
    if not req.items:
        raise HTTPException(status_code=400, detail="items list is empty")

    # Fetch every staff member once — the per-branch filter is in-memory.
    all_users = await db.users.find(
        {"$or": [
            {"branch_id": {"$exists": True}},
            {"branch": {"$exists": True}},
        ]},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "branch": 1,
         "director_id": 1, "manager_id": 1, "role": 1, "status": 1},
    ).to_list(10000)

    preview = []
    director_updates: Dict[str, List[str]] = {}  # director_eid -> [employee_ids]
    manager_updates: Dict[str, List[str]] = {}

    for item in req.items:
        branch_keys = _branch_match_keys(item.branch)
        director_doc = await _resolve_employee(item.director, branch_keys) if item.director else None
        manager_doc = await _resolve_employee(item.manager, branch_keys) if item.manager else None

        branch_staff = [
            u for u in all_users
            if _canon_branch_key(u.get("branch_id") or u.get("branch") or "") in branch_keys
        ]

        # Skip directors/HQ leadership from being assigned UNDER themselves.
        def _is_assignable(u):
            role = (u.get("role") or "").lower()
            # Don't overwrite hierarchy on senior roles
            return role not in {"director", "cluster_director", "zonal_director",
                                "coo", "md", "chairman", "hr", "superadmin", "hod"}

        affected_director = []
        affected_manager = []

        if director_doc:
            for u in branch_staff:
                if not _is_assignable(u):
                    continue
                # Don't self-assign (director can't be their own director)
                if u.get("employee_id") == director_doc.get("employee_id"):
                    continue
                if item.director_unassigned_only and (u.get("director_id") or "").strip():
                    continue
                affected_director.append(u.get("employee_id"))

        if manager_doc:
            for u in branch_staff:
                if not _is_assignable(u):
                    continue
                if u.get("employee_id") == manager_doc.get("employee_id"):
                    continue
                if item.manager_unassigned_only and (u.get("manager_id") or "").strip():
                    continue
                affected_manager.append(u.get("employee_id"))

        if director_doc and affected_director:
            director_updates.setdefault(director_doc["employee_id"], []).extend(affected_director)
        if manager_doc and affected_manager:
            manager_updates.setdefault(manager_doc["employee_id"], []).extend(affected_manager)

        preview.append({
            "branch": item.branch,
            "branch_staff_count": len(branch_staff),
            "director_token": item.director,
            "director_resolved": (
                {"employee_id": director_doc["employee_id"], "name": director_doc.get("name"),
                 "branch_id": director_doc.get("branch_id")}
                if director_doc else None
            ),
            "director_will_assign": len(affected_director),
            "director_unassigned_only": item.director_unassigned_only,
            "manager_token": item.manager,
            "manager_resolved": (
                {"employee_id": manager_doc["employee_id"], "name": manager_doc.get("name"),
                 "branch_id": manager_doc.get("branch_id")}
                if manager_doc else None
            ),
            "manager_will_assign": len(affected_manager),
            "manager_unassigned_only": item.manager_unassigned_only,
            "director_lookup_failed": (item.director and not director_doc),
            "manager_lookup_failed": (item.manager and not manager_doc),
        })

    applied = {"director_modified": 0, "manager_modified": 0}
    if req.commit:
        now_iso = datetime.utcnow().isoformat()
        for director_eid, emp_ids in director_updates.items():
            if not emp_ids:
                continue
            r = await db.users.update_many(
                {"employee_id": {"$in": emp_ids}},
                {"$set": {"director_id": director_eid, "updated_at": now_iso}},
            )
            applied["director_modified"] += r.modified_count
        for manager_eid, emp_ids in manager_updates.items():
            if not emp_ids:
                continue
            r = await db.users.update_many(
                {"employee_id": {"$in": emp_ids}},
                {"$set": {"manager_id": manager_eid, "updated_at": now_iso}},
            )
            applied["manager_modified"] += r.modified_count

    if req.commit and (director_updates or manager_updates):
        _bump_users_cache()
    return {
        "committed": req.commit,
        "applied": applied,
        "preview": preview,
    }

@router.put("/users/{employee_id}")
async def update_user(employee_id: str, update_data: UserUpdate, request: Request, requested_by: Optional[str] = None):
    update_dict = {k: v for k, v in update_data.dict().items() if v is not None}
    await _gate_employee_write(request, employee_id, update_dict)
    _left_now = False
    if update_dict.get("is_active") is False:  # pt.524 — safety lock, max 5 switched off a day
        if await db.users.find_one({"employee_id": employee_id, "is_active": {"$ne": False}}, {"_id": 1}):
            from helpers.deactivation_guard import guard_deactivations
            await guard_deactivations([employee_id])
            update_dict.setdefault("deactivated_at", datetime.utcnow().isoformat())
            _left_now = True

    # pt.403 — normalise branch codes (alias map) and de-duplicate, same as /employees/{id}/full
    if isinstance(update_dict.get("assigned_branches"), list):
        _normed, _seen = [], set()
        for b in update_dict["assigned_branches"]:
            n = normalize_branch(b) if b else None
            if n and n not in _seen:
                _seen.add(n)
                _normed.append(n)
        update_dict["assigned_branches"] = _normed

    # pt.190 — Photo Size Guard: downscale inline base64 avatar; reject oversized.
    if update_dict.get("profile_picture"):
        update_dict["profile_picture"] = _guard_avatar(update_dict["profile_picture"])

    # Normalize role to lowercase to prevent case-mismatch issues
    if "role" in update_dict and isinstance(update_dict["role"], str):
        update_dict["role"] = update_dict["role"].lower()

    # Validate phone numbers
    phone_errors = validate_all_phones(update_dict)
    if phone_errors:
        raise HTTPException(status_code=400, detail="; ".join(phone_errors))

    # Validate email addresses
    email_errors = validate_all_emails(update_dict)
    if email_errors:
        raise HTTPException(status_code=400, detail="; ".join(email_errors))

    # Normalize date fields: convert DD/MM/YYYY to ISO if needed
    date_fields = ['date_of_birth', 'date_of_joining', 'passport_expiry', 'passport_issue_date',
                   'visa_expiry', 'visa_issue_date', 'emirates_id_expiry', 'emirates_id_issue_date']
    for field in date_fields:
        val = update_dict.get(field)
        if val and isinstance(val, str):
            import re
            m = re.match(r'^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$', val)
            if m:
                day, month, year = m.group(1), m.group(2), m.group(3)
                update_dict[field] = f"{year}-{month.zfill(2)}-{day.zfill(2)}"

    existing = await db.users.find_one({"employee_id": employee_id})
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    if isinstance(update_dict.get("assigned_branches"), list):  # pt.489 — unticked store → no longer its director
        await drop_unticked_director_heads(employee_id, existing.get("assigned_branches") or [], update_dict["assigned_branches"])

    # Protect official name: always compute from name parts, never allow direct override
    if "name" in update_dict:
        # If name is sent directly, treat it as display_name intent - ignore for official name
        update_dict.pop("name", None)
    # Auto-compute official name if any name part changes
    _rename_old_u = existing.get("name") or ""
    if any(k in update_dict for k in ("first_name", "middle_name", "last_name")):
        first = update_dict.get("first_name", existing.get("first_name", ""))
        middle = update_dict.get("middle_name", existing.get("middle_name", ""))
        last = update_dict.get("last_name", existing.get("last_name", ""))
        parts = [first]
        if middle:
            parts.append(middle)
        parts.append(last)
        update_dict["name"] = " ".join(" ".join(p for p in parts if p).split())   # pt.621

    # Validate hierarchy rules when hierarchy-related fields change
    merged = {**existing, **update_dict}
    # remove Mongo _id and password before validation
    merged.pop("_id", None)
    merged.pop("password", None)
    await _validate_user_hierarchy(merged, is_update=True)

    # pt.452 — transfer: the store changed → the NEW store's Manager / Director (a head deliberately picked in this
    # same save wins; a store without a head leaves the field blank and the hierarchy check flags it)
    _transfer = None
    if "branch_id" in update_dict:
        from helpers.transfers import plan_transfer
        _transfer = await plan_transfer(existing, merged.get("branch_id"), update_data.dict(exclude_unset=True))
        if _transfer:
            merged.update(_transfer["set"])

    # Ensure we persist any normalization changes from validation (e.g., HO branch_id)
    update_dict = {k: merged.get(k) for k in merged.keys() if k in {"branch_id", "director_id", "hod_id", "manager_id", "department"}} | {
        k: v for k, v in update_dict.items() if k not in {"branch_id", "director_id", "hod_id", "manager_id", "department"}
    }

    # Keep legacy `email`/`mobile_number` in sync as hidden fallbacks (official → personal).
    # Clearing the Official Email must also null the legacy `email` mirror. The client
    # may clear it as "" (mobile) or explicit null (web) — handle both, since the
    # dict() filter above drops None values.
    _sent = update_data.dict(exclude_unset=True)
    if "work_email" not in update_dict and "work_email" in _sent:
        update_dict["work_email"] = _sent["work_email"]
    if "work_email" in update_dict:
        _we = (str(update_dict["work_email"]).strip().lower()
               if update_dict.get("work_email") else None)
        update_dict["work_email"] = _we
        update_dict["email"] = _we
    if ("official_mobile" in update_dict) or ("personal_mobile" in update_dict):
        _off = update_dict.get("official_mobile") or existing.get("official_mobile")
        _per = update_dict.get("personal_mobile") or existing.get("personal_mobile")
        _legacy = _off or _per
        if _legacy:
            update_dict["mobile_number"] = _legacy

    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": update_dict}
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")

    _bump_users_cache()
    if _transfer:
        try:
            from helpers.transfers import announce_transfer
            _ta = current_actor(request)
            await announce_transfer(_transfer, actor=str((_ta or {}).get("employee_id") or requested_by or ""), source="employee edit")
        except Exception as _te:  # noqa: BLE001
            logger.warning(f"transfer announce failed for {employee_id}: {_te}")
    # pt.300 — Rename Guard (official name changed via name parts)
    _rename_new_u = update_dict.get("name")
    if _rename_new_u and (_rename_new_u or "").strip().upper() != (_rename_old_u or "").strip().upper():
        try:
            _ra = current_actor(request)
            await _on_employee_renamed(employee_id, _rename_old_u, _rename_new_u, actor=str((_ra or {}).get("employee_id") or requested_by or ""))
        except Exception as _rge:  # noqa: BLE001
            logger.warning(f"rename-guard failed for {employee_id}: {_rge}")
    await fill_blank_heads([employee_id])
    if _left_now:   # pt.620 — a store's Director / Manager has left: HR and 007 are told
        from helpers import head_left
        head_left.kick([employee_id], current_actor(request))
    updated = await db.users.find_one({"employee_id": employee_id})
    updated["id"] = str(updated["_id"])
    updated.pop("_id")
    updated.pop("password", None)
    return updated


@router.post("/users/{employee_id}/profile-picture")
async def upload_profile_picture(employee_id: str, file: UploadFile = File(...)):
    """Upload profile picture for an employee. Downscaled to a compact JPEG and
    stored as base64 in MongoDB (pt.190 — keeps user docs small so reads stay
    fast; a full-res inline avatar previously made reads take ~18s)."""
    from helpers.avatar import downscale_avatar_bytes
    exists = await db.users.find_one({"employee_id": employee_id}, {"_id": 1})
    if not exists:
        raise HTTPException(status_code=404, detail="User not found")

    # Validate file type
    content_type = file.content_type or ""
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed")

    # Read (cap raw upload at 8MB — it gets downscaled to ~30KB anyway)
    contents = await file.read()
    if len(contents) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 8MB)")

    try:
        data_uri = downscale_avatar_bytes(contents)
    except ValueError:
        raise HTTPException(status_code=400, detail="Could not read the image. Please try a different photo.")

    await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"profile_picture": data_uri, "updated_at": datetime.utcnow()}}
    )
    _bump_users_cache()

    return {"success": True, "profile_picture": data_uri}


# ───────────── pt.342 — signature image printed on purchase orders ─────────────
SIGNATURE_MAX_BYTES = 2 * 1024 * 1024


async def _can_touch_signature(request: Request, employee_id: str) -> dict:
    actor = current_actor(request) or {}
    eid = str(actor.get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if eid == str(employee_id):
        return actor
    from routes.procurement_po_docs import can_sign_for_others  # pt.346 — admins / 007 / HR / Procurement team may sign on behalf
    if await can_sign_for_others(actor):
        return actor
    raise HTTPException(status_code=403, detail="Only the person themself, an admin, HR or the Procurement team can change a signature")


def _signature_png(contents: bytes) -> tuple:
    """Normalise to a trimmed, transparent PNG ≤ 900px wide (white / near-white background becomes transparent)."""
    from io import BytesIO
    from PIL import Image, ImageChops
    im = Image.open(BytesIO(contents)).convert("RGBA")
    if im.width > 1200:  # shrink first — the per-pixel pass below must stay fast
        im = im.resize((1200, max(1, int(im.height * 1200 / im.width))), Image.LANCZOS)
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a and r > 235 and g > 235 and b > 235:
                px[x, y] = (255, 255, 255, 0)
    bbox = ImageChops.difference(im, Image.new("RGBA", im.size, (0, 0, 0, 0))).getbbox() if w * h else None
    if bbox:
        im = im.crop(bbox)
    if im.width > 900:
        im = im.resize((900, max(1, int(im.height * 900 / im.width))), Image.LANCZOS)
    out = BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue(), im.width, im.height


@router.post("/users/{employee_id}/signature")
async def upload_signature(employee_id: str, request: Request, file: UploadFile = File(...), po_id: Optional[str] = Form(None)):
    """PNG / JPG / WEBP of the handwritten signature → object storage; printed in the person's box on the PO PDF. po_id (optional) logs it on that PO."""
    from fastapi.concurrency import run_in_threadpool
    from helpers import object_storage
    from routes.procurement_po_docs import note_signature_set
    actor = await _can_touch_signature(request, employee_id)
    if not await db.users.find_one({"employee_id": employee_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="User not found")
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed (PNG, JPG or WEBP)")
    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(contents) > SIGNATURE_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 2 MB)")
    try:
        png, w, h = await run_in_threadpool(_signature_png, contents)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="Could not read the image. Please try a PNG or JPG.")
    path = f"{object_storage.APP_NAME}/signatures/{employee_id}/{uuid.uuid4().hex}.png"
    stored = await run_in_threadpool(object_storage.put_object, path, png, "image/png")
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable right now — please try again shortly")
    sig = {"path": stored.get("path") or path, "w": w, "h": h, "size": len(png), "at": datetime.now(timezone.utc).isoformat(), "by": str(actor.get("employee_id") or "")}
    await db.users.update_one({"employee_id": employee_id}, {"$set": {"signature": sig, "updated_at": datetime.now(timezone.utc)}})
    invalidate_user_cache(employee_id)
    po_sig = await note_signature_set(actor, employee_id, po_id, "uploaded")
    return {"success": True, "signature": sig, "po_signatures": po_sig}


class SignatureStrokes(BaseModel):
    strokes: list
    width: float
    height: float
    sign_token: Optional[str] = None  # pt.346 — one-tap link from a reminder
    po_id: Optional[str] = None       # pt.346 — signed from a PO page (logs it on the PO; on-behalf when actor ≠ signer)


PEN_BASE = 3.2


def _render_strokes(strokes: list, width: float, height: float) -> bytes:
    """pt.345/346 — finger / stylus strokes from the signature pad → anti-aliased PNG (3× supersampled, round caps). Each point may carry `w` (pen width in px: pressure / speed)."""
    from io import BytesIO
    from PIL import Image, ImageDraw
    scale = 3
    w, h = max(1, int(width * scale)), max(1, int(height * scale))
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    ink = (20, 20, 40, 255)

    def pen(p) -> float:
        try:
            v = float(p.get("w", PEN_BASE))
        except (TypeError, ValueError):
            v = PEN_BASE
        return max(0.6, min(14.0, v if v > 0 else PEN_BASE)) * scale

    def dot(x, y, dia):
        d.ellipse([x - dia / 2, y - dia / 2, x + dia / 2, y + dia / 2], fill=ink)
    for stroke in strokes:
        pts = [(float(p["x"]) * scale, float(p["y"]) * scale, pen(p)) for p in stroke if isinstance(p, dict) and "x" in p and "y" in p]
        if not pts:
            continue
        dot(pts[0][0], pts[0][1], pts[0][2])
        for (x1, y1, w1), (x2, y2, w2) in zip(pts, pts[1:]):
            d.line([(x1, y1), (x2, y2)], fill=ink, width=max(1, int(round((w1 + w2) / 2))))
            dot(x2, y2, w2)
    im = im.resize((max(1, w // scale), max(1, h // scale)), Image.LANCZOS)
    out = BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


@router.post("/users/{employee_id}/signature/draw")
async def draw_signature(employee_id: str, body: SignatureStrokes, request: Request):
    """Signature drawn on the phone screen (app) or a canvas (portal) → same storage and PO printing as an upload."""
    from fastapi.concurrency import run_in_threadpool
    from helpers import object_storage
    from routes.procurement_po_docs import consume_sign_token, note_signature_set
    actor = await _can_touch_signature(request, employee_id)
    if not await db.users.find_one({"employee_id": employee_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="User not found")
    strokes = [s for s in (body.strokes or []) if isinstance(s, list) and s]
    if not strokes or sum(len(s) for s in strokes) < 6:
        raise HTTPException(status_code=400, detail="Please draw your signature first")
    if not (50 <= body.width <= 4000 and 30 <= body.height <= 4000) or sum(len(s) for s in strokes) > 20000:
        raise HTTPException(status_code=400, detail="Signature pad data is out of range")
    try:
        png, w, h = await run_in_threadpool(lambda: _signature_png(_render_strokes(strokes, body.width, body.height)))
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="Could not render the signature. Please try again.")
    path = f"{object_storage.APP_NAME}/signatures/{employee_id}/{uuid.uuid4().hex}.png"
    stored = await run_in_threadpool(object_storage.put_object, path, png, "image/png")
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable right now — please try again shortly")
    sig = {"path": stored.get("path") or path, "w": w, "h": h, "size": len(png), "at": datetime.now(timezone.utc).isoformat(), "by": str(actor.get("employee_id") or ""), "source": "drawn"}
    await db.users.update_one({"employee_id": employee_id}, {"$set": {"signature": sig, "updated_at": datetime.now(timezone.utc)}})
    invalidate_user_cache(employee_id)
    po_id = body.po_id
    if body.sign_token:
        tok = await db.proc_sign_tokens.find_one({"token": body.sign_token}, {"_id": 0, "po_id": 1})
        po_id = po_id or (tok or {}).get("po_id")
        await consume_sign_token(body.sign_token, employee_id)
    po_sig = await note_signature_set(actor, employee_id, po_id, "drawn")
    return {"success": True, "signature": sig, "po_signatures": po_sig}


@router.get("/users/{employee_id}/signature")
async def get_signature(employee_id: str, request: Request):
    """The signature PNG — the person, admins, HR and anyone on the procurement side (it is printed on every PO they can open)."""
    from fastapi.concurrency import run_in_threadpool
    from fastapi.responses import Response
    from helpers import object_storage
    actor = current_actor(request) or {}
    eid = str(actor.get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "signature": 1})
    if not u or not (u.get("signature") or {}).get("path"):
        raise HTTPException(status_code=404, detail="No signature uploaded")
    res = await run_in_threadpool(object_storage.get_object, u["signature"]["path"])
    if not res:
        raise HTTPException(status_code=404, detail="Signature is not available in storage")
    return Response(content=res[0], media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.post("/users/{employee_id}/signature/remove")
@router.delete("/users/{employee_id}/signature")
async def delete_signature(employee_id: str, request: Request):
    await _can_touch_signature(request, employee_id)
    await db.users.update_one({"employee_id": employee_id}, {"$set": {"signature": None, "updated_at": datetime.now(timezone.utc)}})
    invalidate_user_cache(employee_id)
    return {"success": True}


class DisplayNameUpdate(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=50)

@router.put("/users/{employee_id}/display-name")
async def update_display_name(employee_id: str, body: DisplayNameUpdate):
    """Employee sets a custom display name (cosmetic only, does not change official name)."""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    old_display = user.get("display_name", user.get("name", ""))
    await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"display_name": body.display_name.strip(), "updated_at": datetime.utcnow()}}
    )
    _bump_users_cache()
    
    # Audit log
    from routes.audit import log_audit
    await log_audit(
        employee_id=employee_id,
        action="display_name_changed",
        details=f"Display name changed from '{old_display}' to '{body.display_name.strip()}'",
    )
    
    return {"success": True, "display_name": body.display_name.strip()}




@router.put("/users/{employee_id}/profile-direct")
async def direct_profile_update(employee_id: str, changes: dict):
    """SuperAdmin: directly update user profile without approval workflow."""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    allowed_fields = ["first_name", "middle_name", "last_name", "email", "work_email", "personal_email", "phone", "address",
                     "emergency_contact", "emergency_phone", "nationality", "date_of_birth",
                     "religion", "mother_tongue", "hobbies"]
    safe_changes = {k: v for k, v in changes.items() if k in allowed_fields and v}
    if safe_changes.get("work_email"):
        safe_changes["email"] = str(safe_changes["work_email"]).strip().lower()
    if not safe_changes:
        raise HTTPException(status_code=400, detail="No valid fields to update")
    
    # Auto-compute official name from name parts
    if any(k in safe_changes for k in ("first_name", "middle_name", "last_name")):
        first = safe_changes.get("first_name", user.get("first_name", ""))
        middle = safe_changes.get("middle_name", user.get("middle_name", ""))
        last = safe_changes.get("last_name", user.get("last_name", ""))
        parts = [first]
        if middle:
            parts.append(middle)
        parts.append(last)
        safe_changes["name"] = " ".join(" ".join(p for p in parts if p).split())   # pt.621
    
    # Validate phone numbers
    phone_errors = validate_all_phones(safe_changes)
    if phone_errors:
        raise HTTPException(status_code=400, detail="; ".join(phone_errors))
    
    # Validate email addresses
    email_errors = validate_all_emails(safe_changes)
    if email_errors:
        raise HTTPException(status_code=400, detail="; ".join(email_errors))
    
    safe_changes["updated_at"] = datetime.utcnow()
    await db.users.update_one({"employee_id": employee_id}, {"$set": safe_changes})
    _bump_users_cache()
    return {"success": True, "message": "Profile updated successfully"}


@router.delete("/users/{employee_id}")
async def deactivate_user(employee_id: str, request: Request, requested_by: Optional[str] = None):
    """Deactivate a user (soft delete - sets is_active to false)"""
    await require_actor_permission(request, "employees", "update")
    from helpers.deactivation_guard import guard_deactivations  # pt.524 — max 5 switched off a day
    _left_now = bool(await db.users.find_one({"employee_id": employee_id, "is_active": {"$ne": False}}, {"_id": 1}))
    if _left_now:
        await guard_deactivations([employee_id])
    
    # Soft delete - set is_active to false instead of deleting
    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"is_active": False, "deactivated_at": datetime.utcnow().isoformat()}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    _bump_users_cache()
    invalidate_user_cache(employee_id)
    if _left_now:   # pt.620 — a store's Director / Manager has left: HR and 007 are told
        from helpers import head_left
        head_left.kick([employee_id], current_actor(request))
    # Cascade: shed current/future GP targets so the user disappears from
    # Target vs Actual and target-setting screens (past months kept for history).
    from helpers.target_cleanup import remove_current_future_targets
    targets_removed = await remove_current_future_targets(db, employee_id)
    return {"message": "User deactivated successfully", "targets_removed": targets_removed}

@router.post("/users/{employee_id}/reactivate")
async def reactivate_user(employee_id: str, request: Request, requested_by: Optional[str] = None):
    """Reactivate a previously deactivated user"""
    await require_actor_permission(request, "employees", "update")
    
    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"is_active": True}, "$unset": {"deactivated_at": ""}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    _bump_users_cache()
    invalidate_user_cache(employee_id)


@router.put("/users/{employee_id}/toggle-admin")
async def toggle_admin(employee_id: str, body: dict, request: Request = None):
    """Toggle is_admin flag for a user. Only superadmin can do this."""
    actor = current_actor(request)
    if actor_rank(actor) < 1000:
        raise HTTPException(status_code=403, detail="Only a SuperAdmin can grant or revoke admin access")
    is_admin = body.get("is_admin", False)
    performed_by = actor.get("employee_id") or body.get("performed_by", "superadmin")
    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": {"is_admin": is_admin}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    _bump_users_cache()
    invalidate_user_cache(employee_id)
    
    # Log to audit trail
    from helpers.audit import log_audit
    ip = request.client.host if request and request.client else ""
    action = "admin_granted" if is_admin else "admin_revoked"
    target_user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    target_name = target_user.get("name", employee_id) if target_user else employee_id
    await log_audit(
        employee_id=performed_by,
        action=action,
        details=f"{'Granted' if is_admin else 'Revoked'} admin access for {employee_id} ({target_name})",
        ip_address=ip
    )
    
    return {"message": f"Admin access {'granted' if is_admin else 'revoked'} for {employee_id}", "is_admin": is_admin}


# Pre-defined module bundles for common roles. Used by both the manual
# "Set portal access" endpoint and the auto-assignment when role=accounts
# is selected on user create / edit.
PORTAL_ACCESS_BUNDLES: dict[str, list[str]] = {
    "accounts": [
        "sales-analysis",
        "sales-dashboard",
        "incentive-calculator",
        "scheduled-reports",
        "payroll-analytics",
    ],
}

# Whitelist of module keys the portal recognises. Used to validate
# incoming portal_access arrays — silently filters out unknown keys so a
# typo can't break the user's sidebar.
VALID_PORTAL_MODULES: set[str] = {
    # Sales
    "sales-analysis", "sales-dashboard", "scheduled-reports", "incentive-calculator", "incentive-settings",
    "salesperson-linking", "incentive-pool", "incentive-exemptions", "target-audit", "stock-turn", "audit-signoffs",
    # Payroll
    "payroll-analytics", "payroll-settings", "salary-grades", "employee-salary", "advances", "payroll-process", "payslips", "attendance-sheet", "late-rules",
    # HR
    "dashboard", "users", "scores", "store-ranking", "employee-positions", "hr-completed", "employee-feedback",
    # Attendance
    "shift-master", "weekly-off-rules", "leave-accrual-rules", "leave-documents", "holiday-master",
    "roster-management", "leave-accrual-run", "branch-locations", "face-approvals",
    "biotime-dashboard", "mobile-checkin-config",
    # Masters / Branches
    "master-settings", "categories", "branches-admin", "licence-calendar", "category-remap",
    # CRM / Scheme Customers / Walk-in / Tickets / Tasks
    "crm-customers", "crm-admin", "scheme-customers", "walkins-admin",
    "helpdesk-settings", "ticket-visibility", "ticket-categories-mgmt", "ticket-dashboard", "ticket-routing", "escalation-board",
    "task-management", "task-compliance",
    # Travel / Security (pt.397 — curated so a save from the Portal Access picker can never strip them)
    "travel", "security-log",
    # Procurement ERP (pt.274 — embedded React app, one key gates the whole group)
    "procurement",
    # IT Assets (pt.310 — register, valuation, digest, settings, management)
    "it-assets",
    # Settings / Admin
    "settings", "admin-management", "team-assignment", "login-audit", "audit-log", "trusted-devices-admin",
    "notification-center", "notification-report", "email-settings", "hr-scheduler", "performance-reports",
    "analytics-dashboard", "alert-config", "sop-management",
    "permission-center", "password-mgmt", "profile-approvals", "db-backup", "data-migration",
    # ERP / API
    "api-config", "api-docs", "erp-integration",
    # Forms / Reports
    "upload", "reports", "forms",
}


async def _require_employees_perm(requester_id: str, action: str):
    """Authorize a caller for an employees-management action, mirroring the
    RBAC pattern used across the backend (see incentive_exemptions._verify).
    Full-access roles / is_admin pass; otherwise the caller must hold the
    'employees' permission for `action`. A missing/unknown caller -> 403."""
    requester = (requester_id or "").strip()
    if not requester:
        raise HTTPException(status_code=403, detail="Missing requester identity")
    ru = await db.users.find_one(
        {"employee_id": requester}, {"_id": 0, "role": 1, "is_admin": 1}
    )
    if not ru:
        raise HTTPException(status_code=403, detail="Unknown requester")
    role = (ru.get("role") or "").lower()
    if is_full_access(requester, role) or ru.get("is_admin"):
        return
    if not await verify_permission(requester, "employees", action):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to manage portal access",
        )



@router.get("/employees/access-summary")
async def employees_access_summary(request: Request):
    """pt.367 — one call for the Employee Management row badges: special roles per employee
    (travel desk / Accounts, procurement chain, store manager / director, HOD, stock targets, IT head, CRM)."""
    await _require_employees_perm(actor_id(request), "view")
    roles: Dict[str, list] = {}

    def add(eid, group: str, label: str):
        eid = str(eid or "").strip()
        if eid and not any(r["label"] == label for r in roles.setdefault(eid, [])):
            roles[eid].append({"group": group, "label": label})

    from routes.travel import get_settings as _travel_settings
    ts = await _travel_settings()
    for k, label in (("operations_head_ids", "Travel · Ops Head"), ("travel_desk_ids", "Travel desk"), ("accounts_ids", "Travel · Accounts"), ("finance_head_ids", "Travel · Finance head")):
        for eid in ts.get(k) or []:
            add(eid, "travel", label)
    proc = await db.proc_settings.find_one({"key": "main"}, {"_id": 0}) or {}
    for k, label in (("procurement_ids", "Procurement team"), ("budget_ids", "Budget controller"), ("finance_ids", "PR · Finance approver"), ("operations_ids", "PR · Operations"), ("md_ids", "PR · MD approval")):
        for eid in proc.get(k) or []:
            add(eid, "procurement", label)
    async for b in db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1, "manager_id": 1, "director_id": 1}):
        add(b.get("manager_id"), "store", f"Store manager · {b.get('branch_id')}")
        add(b.get("director_id"), "store", f"Store director · {b.get('branch_id')}")
    async for m in db.masters.find({"master_type": "department", "metadata.hod_id": {"$nin": [None, ""]}}, {"_id": 0, "value": 1, "metadata.hod_id": 1}):
        dept = " ".join(w if len(w) <= 3 or "&" in w else w.title() for w in str(m.get("value") or "").split())
        add((m.get("metadata") or {}).get("hod_id"), "hod", f"HOD · {dept}")
    async for o in db.user_rbac_overrides.find({"permissions.stock_turn": {"$in": ["set_targets", "view_all"]}}, {"_id": 0, "employee_id": 1, "permissions.stock_turn": 1}):
        perms = (o.get("permissions") or {}).get("stock_turn") or []
        if "set_targets" in perms:
            add(o["employee_id"], "stock", "Sets stock targets")
        if "view_all" in perms:
            add(o["employee_id"], "stock", "Stock · all stores")
    cat = await db.proc_categories.find_one({"category_id": "it"}, {"_id": 0, "owner_ids": 1}) or {}
    routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0, "level_1": 1, "level_1_more": 1, "level_2": 1}) or {}
    for eid in cat.get("owner_ids") or []:
        add(eid, "it", "IT head")
    add((routing.get("level_2") or {}).get("employee_id"), "it", "IT head")
    for p in [routing.get("level_1") or {}, *(routing.get("level_1_more") or [])]:
        add(p.get("employee_id"), "it", "IT helpdesk · Level 1")
    async for u in db.users.find({"crm_view_all": True}, {"_id": 0, "employee_id": 1}):
        add(u["employee_id"], "crm", "CRM · all branches")
    return {"roles": roles, "groups": ["travel", "procurement", "store", "hod", "stock", "it", "crm"]}


@router.put("/users/{employee_id}/portal-access")
async def set_portal_access(employee_id: str, body: dict, request: Request = None):
    """Set the list of portal modules a user can see/use in the sidebar.

    Used by the Accounts team workflow: superadmin clicks "Portal Access"
    on an employee row, ticks Sales Analysis + Sales Dashboard +
    Incentive Calculator + Scheduled Reports + Payroll Analytics, and the
    user can log into the portal and see only those five modules.

    Pass `bundle: "accounts"` instead of `modules` to auto-apply the
    pre-defined Accounts bundle.

    Optionally pass `branches: ["KARAMA","HAMDAN"]` to also restrict the
    user's data view to those branches in the Sales Dashboard. Empty
    list / null = unrestricted (see all branches).

    Empty modules list / null = revert to is_admin gating.
    """
    bundle = (body.get("bundle") or "").strip().lower() or None
    modules = body.get("modules")
    branches = body.get("branches")
    performed_by = actor_id(request) or (body.get("performed_by") or "").strip()
    # RBAC caller-check: only admins / full-access / users with the
    # 'employees' update permission may change someone's portal access.
    await _require_employees_perm(performed_by, "update")

    if bundle:
        if bundle not in PORTAL_ACCESS_BUNDLES:
            raise HTTPException(status_code=400, detail=f"Unknown bundle '{bundle}'. Known: {list(PORTAL_ACCESS_BUNDLES.keys())}")
        modules = PORTAL_ACCESS_BUNDLES[bundle]
    if not isinstance(modules, list):
        modules = []
    # Only touch portal_branches when the caller EXPLICITLY sends a
    # `branches` list. A modules-only update (e.g. granting one extra
    # module) must NOT silently wipe the user's existing branch scope —
    # that regression once zeroed a Finance director's Sales Dashboard.
    branches_provided = isinstance(branches, list)
    if not branches_provided:
        branches = []
    # Silently drop unknown module keys; preserves input order otherwise.
    # Allowed set = curated whitelist ∪ modules discovered from the portal nav
    # (portal.html CMD_MODULES) so newly-added portal modules can be granted
    # without editing VALID_PORTAL_MODULES.
    from helpers.module_registry import get_portal_module_keys
    _allowed_portal = set(get_portal_module_keys(VALID_PORTAL_MODULES))
    clean_modules = list(dict.fromkeys(m for m in modules if m in _allowed_portal))
    # Normalise branch names via the canonical alias map ("MUSSAFAH"
    # auto-corrects to "MUSAFFAH" etc.), then validate against the
    # actual sales_invoices `branch` distinct list so a typo never
    # silently grants no access.
    clean_branches: list[str] = []
    if branches:
        from database import db as _db
        valid_branches = {normalize_branch(b) for b in await _db["sales_invoices"].distinct("branch") if b}
        for b in branches:
            bn = normalize_branch(b)
            if bn and bn in valid_branches and bn not in clean_branches:
                clean_branches.append(bn)

    update_set = {"portal_access": clean_modules}
    if branches_provided:
        update_set["portal_branches"] = clean_branches
    result = await db.users.update_one(
        {"employee_id": employee_id},
        {"$set": update_set},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    _bump_users_cache()

    # pt.412 — self-serve action grants from the Portal Access card: {"employees": ["update","add"]} is written into the
    # user's Permission Center override (merge, lock state untouched) so the portal's Edit / Add / Reset / Disable
    # buttons AND the API gates (employees.update / employees.add) follow the same tick.
    actions_saved = None
    actions = body.get("actions")
    if isinstance(actions, dict):
        actions_saved = {}
        for mod, acts in actions.items():
            if mod not in _PORTAL_ACTION_MODULES or not isinstance(acts, list):
                continue
            clean = [a for a in _PORTAL_ACTION_MODULES[mod]["actions"] if a in acts]
            if _PORTAL_ACTION_MODULES[mod].get("sensitive") and _PORTAL_ACTION_MODULES[mod]["portal_key"] not in clean_modules:
                clean = []
            if "view" not in clean and (clean or _PORTAL_ACTION_MODULES[mod]["portal_key"] in clean_modules):
                clean.insert(0, "view")
            actions_saved[mod] = clean
        if actions_saved:
            await _write_override_actions(employee_id, actions_saved, performed_by)

    from helpers.audit import log_audit
    ip = request.client.host if request and request.client else ""
    target_user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    target_name = (target_user or {}).get("name", employee_id)
    await log_audit(
        employee_id=performed_by,
        action="portal_access_set",
        details=(
            f"Set portal_access for {employee_id} ({target_name}) to "
            f"{'(none)' if not clean_modules else ', '.join(clean_modules)}"
            + (f" via bundle={bundle}" if bundle else "")
            + (" | branches: (unchanged)" if not branches_provided
               else (f" | branches: {', '.join(clean_branches)}" if clean_branches else " | branches: ALL"))
            + (" | actions: " + "; ".join(f"{m}={','.join(a) or 'none'}" for m, a in actions_saved.items()) if actions_saved else "")
        ),
        ip_address=ip,
    )
    saved_branches = clean_branches if branches_provided else (target_user or {}).get("portal_branches")
    if saved_branches is None:
        _fresh = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "portal_branches": 1})
        saved_branches = (_fresh or {}).get("portal_branches", [])
    return {
        "message": f"Portal access updated for {employee_id}",
        "portal_access": clean_modules,
        "portal_branches": saved_branches,
        "bundle": bundle,
        "employees_actions": await _held_actions(employee_id, "employees"),
    }


# pt.412 — portal modules whose Portal Access card offers action ticks (label → RBAC action).
_PORTAL_ACTION_MODULES = {
    "employees": {"portal_key": "users", "actions": ["view", "update", "add"],
                  "labels": {"update": "Edit details & branch (also Reset password, Disable / Enable)", "add": "Add new employees"}},
    # pt.526 — sensitive pages: unticking the module removes the right altogether (not "view only")
    "payroll_salary": {"portal_key": "employee-salary", "actions": ["view", "update", "export"], "sensitive": True,
                       "labels": {"update": "Upload / change salaries", "export": "Download the salary sheet"}},
    "attendance_sheet": {"portal_key": "attendance-sheet", "actions": ["view", "update", "export", "approve"], "sensitive": True,
                         "labels": {"update": "Change days, late rules & 'no punch needed'", "export": "Download to Excel", "approve": "Lock the month (salary done)"}},
    # pt.635 — every leave request with its medical certificates / tickets
    "leave_documents": {"portal_key": "leave-documents", "actions": ["view", "export"], "sensitive": True,
                        "labels": {"export": "Download the documents (ZIP) and the Excel list"}},
}


async def _held_actions(employee_id: str, module: str) -> list:
    acts = _PORTAL_ACTION_MODULES.get(module, {}).get("actions", [])
    return [a for a in acts if await verify_permission(employee_id, module, a)]


async def _write_override_actions(employee_id: str, actions: dict, performed_by: str) -> None:
    """Replace only the actions the Portal Access card manages; anything else ticked in Permission Center survives."""
    now = datetime.utcnow().isoformat()
    existing = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0, "permissions": 1}) or {}
    sets = {}
    for m, acts in actions.items():
        managed = set(_PORTAL_ACTION_MODULES[m]["actions"])
        keep = [a for a in ((existing.get("permissions") or {}).get(m) or []) if a not in managed]
        sets[f"permissions.{m}"] = keep + [a for a in acts if a not in keep]
    sets.update({"employee_id": employee_id, "updated_by": performed_by, "updated_at": now})
    await db.user_rbac_overrides.update_one({"employee_id": employee_id}, {"$set": sets, "$setOnInsert": {"locked": False}}, upsert=True)
    try:
        from helpers.session_auth import invalidate_user_cache as _inv
        _inv(employee_id)
    except Exception:  # noqa: BLE001
        pass


# Senior roles with an EMPTY portal_access whitelist already see every module
# (portal.html canSeeModule). Writing a one-module list onto them would make the
# list authoritative and hide everything else — so the bulk grant skips them.
_PORTAL_SEES_ALL_ROLES = {"superadmin", "hr", "coo", "chairman", "md", "it"}


@router.post("/portal-access/bulk-grant")
async def bulk_grant_portal_access(body: dict, request: Request):
    """pt.275 — grant ONE portal module to a whole group in one action.
    {module:'procurement', target:'store_managers' | 'role:<role>' | 'ids', employee_ids?:[], dry_run?:bool}
    `store_managers` = active users with role manager ∪ managers named on an active
    branch (Branch Management → manager_id). Existing modules are kept (add-only)."""
    performed_by = actor_id(request) or (body.get("performed_by") or "").strip()
    await _require_employees_perm(performed_by, "update")
    module = str(body.get("module") or "").strip()
    from helpers.module_registry import get_portal_module_keys
    if module not in set(get_portal_module_keys(VALID_PORTAL_MODULES)):
        raise HTTPException(status_code=400, detail=f"Unknown portal module '{module}'")
    target = str(body.get("target") or "store_managers").strip().lower()
    dry_run = bool(body.get("dry_run", True))
    proj = {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "role": 1, "is_admin": 1, "is_active": 1, "portal_access": 1}
    if target == "store_managers":
        mgr_ids = {str(b.get("manager_id")) async for b in db.branches.find({"manager_id": {"$nin": [None, ""]}, "status": {"$ne": "inactive"}}, {"_id": 0, "manager_id": 1})}
        q = {"is_active": {"$ne": False}, "$or": [{"role": "manager"}, {"employee_id": {"$in": sorted(mgr_ids)}}]}
    elif target.startswith("role:"):
        q = {"is_active": {"$ne": False}, "role": target.split(":", 1)[1].strip()}
    elif target == "ids":
        ids = [str(x).strip() for x in (body.get("employee_ids") or []) if str(x).strip()]
        if not ids:
            raise HTTPException(status_code=400, detail="employee_ids is required for target 'ids'")
        q = {"employee_id": {"$in": ids}}
    else:
        raise HTTPException(status_code=400, detail="target must be 'store_managers', 'role:<role>' or 'ids'")
    users = await db.users.find(q, proj).sort("name", 1).to_list(2000)
    rows, to_update = [], []
    for u in users:
        current = u.get("portal_access") if isinstance(u.get("portal_access"), list) else []
        role = (u.get("role") or "").lower()
        if module in current:
            state, reason = "already", "already granted"
        elif not current and (u.get("is_admin") or role in _PORTAL_SEES_ALL_ROLES):
            state, reason = "skipped", "sees every module already (no whitelist)"
        else:
            state, reason = "grant", ""
            to_update.append(u["employee_id"])
        rows.append({"employee_id": u["employee_id"], "name": u.get("name"), "branch_id": u.get("branch_id"), "role": u.get("role"),
                     "current": current, "state": state, "reason": reason})
    out = {"module": module, "target": target, "dry_run": dry_run, "total": len(rows), "would_update": len(to_update),
           "already": sum(1 for r in rows if r["state"] == "already"), "skipped": sum(1 for r in rows if r["state"] == "skipped"), "rows": rows}
    if dry_run or not to_update:
        out["updated"] = 0
        return out
    r1 = await db.users.update_many({"employee_id": {"$in": to_update}, "portal_access": {"$type": "array"}}, {"$addToSet": {"portal_access": module}})
    r2 = await db.users.update_many({"employee_id": {"$in": to_update}, "portal_access": {"$not": {"$type": "array"}}}, {"$set": {"portal_access": [module]}})
    _bump_users_cache()
    from helpers.audit import log_audit
    ip = request.client.host if request and request.client else ""
    await log_audit(employee_id=performed_by, action="portal_access_bulk_granted",
                    details=f"Granted portal module '{module}' to {len(to_update)} user(s) [{target}]: " + ", ".join(to_update[:60]) + (" …" if len(to_update) > 60 else ""),
                    ip_address=ip)
    out["updated"] = int(r1.modified_count + r2.modified_count)
    return out


@router.get("/portal-access/bundles")
async def list_portal_access_bundles(requester_id: Optional[str] = None):
    """Returns the pre-defined module bundles + the full module
    whitelist. Powers the Portal Access modal in the Employee Management
    page."""
    await _require_employees_perm(requester_id, "view")
    # Dynamic discovery: union the curated whitelist with modules found in the
    # portal nav registry (portal.html) so new portal modules auto-surface in
    # the Portal Access screen with no manual backend registration.
    from helpers.module_registry import get_portal_module_keys, get_portal_modules_meta
    all_modules = get_portal_module_keys(VALID_PORTAL_MODULES)
    return {
        "bundles": PORTAL_ACCESS_BUNDLES,
        "all_modules": all_modules,
        "all_modules_meta": get_portal_modules_meta(all_modules),
    }


@router.get("/branches/canonical-names")
async def get_canonical_branch_names(requester_id: Optional[str] = None):
    """Returns the canonical branch list + every known typo / alias.
    Powers the "Did you mean MUSAFFAH?" suggestion on Employee Edit
    forms in the portal — and any future autocomplete dropdown that
    wants to validate a free-text branch name before save.

    Shape:
        {
          "canonical": ["BARSHA", "HAMDAN", "HO", "KARAMA", "MUSAFFAH"],
          "aliases": {
            "BARSHA":   ["AL BARSHA", "BARSHA"],
            "MUSAFFAH": ["AL MUSAFFAH", "AL MUSSAFAH", "MUSAFAH", "MUSAFFAH", "MUSSAFAH", ...],
            ...
          },
          "valid_in_sales": ["BARSHA","HAMDAN","KARAMA","MUSAFFAH"]
            // = sales_invoices distinct branch — branches with real data
        }
    """
    await _require_employees_perm(requester_id, "view")
    from helpers.branch_scope import _BRANCH_ALIAS_MAP
    canonical_set = set(_BRANCH_ALIAS_MAP.values())
    aliases: dict[str, list[str]] = {}
    for variant, canonical in _BRANCH_ALIAS_MAP.items():
        aliases.setdefault(canonical, []).append(variant)
    # pt.446 — stores added in Branch Management (and their aliases) are canonical too; inactive ones drop out
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        v = (m.get("value") or "").strip().upper()
        meta = m.get("metadata") or {}
        if not v:
            continue
        if meta.get("is_active") is False:
            canonical_set.discard(v)
            continue
        canonical_set.add(v)
        aliases.setdefault(v, []).extend([v] + [str(a).strip().upper() for a in (meta.get("aliases") or []) if str(a).strip()])
    for k in aliases:
        aliases[k] = sorted(set(aliases[k]))
    valid_in_sales = sorted(
        {(b or "").upper() for b in await db["sales_invoices"].distinct("branch") if b}
    )
    return {
        "canonical": sorted(canonical_set),
        "aliases": aliases,
        "valid_in_sales": valid_in_sales,
    }



async def _payroll_access(employee_id: str) -> bool:
    from routes.payroll_flow import can_open
    return await can_open(employee_id)


@router.get("/users/{employee_id}/portal-access")
async def get_portal_access(employee_id: str, requester_id: Optional[str] = None, request: Request = None):
    """Read a user's current portal_access list + branch scope. Empty
    portal_access = no portal access at all (unless is_admin / role is in
    the existing portal allow-list, in which case they fall back to
    seeing everything). Empty portal_branches = unrestricted view.

    RBAC caller-check: a user may always read their OWN access (the portal
    hydrates the logged-in user's sidebar this way); reading ANOTHER user's
    access requires admin / full-access / the 'employees' view permission.
    Cross-reads (admin viewing someone else) are written to the audit log."""
    requester = (requester_id or "").strip()
    if not requester:
        raise HTTPException(status_code=403, detail="Missing requester identity")
    is_cross_read = requester != str(employee_id)
    if is_cross_read:
        await _require_employees_perm(requester, "view")
    u = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "portal_access": 1, "portal_branches": 1, "is_admin": 1, "role": 1, "name": 1, "department": 1,
         "can_view_all_branches": 1, "assigned_branches": 1},
    )
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    # Compliance trail: record WHO viewed WHOSE access. Self-reads (the
    # portal's 45s sidebar re-sync) are intentionally NOT logged — they'd
    # flood the log with noise.
    if is_cross_read:
        from helpers.audit import log_audit
        ip = request.client.host if request and request.client else ""
        await log_audit(
            employee_id=requester,
            action="portal_access_viewed",
            details=f"Viewed portal access of {employee_id} ({u.get('name') or employee_id})",
            ip_address=ip,
        )
    return {
        "employee_id": employee_id,
        "portal_access": u.get("portal_access") or [],
        "portal_branches": u.get("portal_branches") or [],
        # pt.454 — what Permission Center already grants, so the modal can explain that a store list here cannot
        # narrow a user who has "All branches" (or a leadership role) there
        "can_view_all_branches": bool(u.get("can_view_all_branches")),
        "assigned_branches": [str(b).upper() for b in (u.get("assigned_branches") or []) if b],
        "is_admin": bool(u.get("is_admin")),
        "role": u.get("role"),
        "employees_actions": await _held_actions(employee_id, "employees"),
        "held_actions": {m: await _held_actions(employee_id, m) for m in _PORTAL_ACTION_MODULES},  # pt.526
        "payroll_access": await _payroll_access(employee_id),  # pt.543 — Payroll Processing / Payslips: HR, Super Admin, 007 (+ personal grants)
        "can_download": can_download(u),  # pt.576
        "action_modules": {m: {"portal_key": v["portal_key"], "actions": [a for a in v["actions"] if a != "view"], "labels": v["labels"],
                               "sensitive": bool(v.get("sensitive"))} for m, v in _PORTAL_ACTION_MODULES.items()},
    }


@router.get("/portal-access/branches")
async def list_branches_for_portal_access(requester_id: Optional[str] = None):
    """Return the list of stores available on the platform — used to populate the branch-multiselect on the
    Portal Access modal. pt.454 — every ACTIVE store from Branch Management (canonical CAPITAL names), not the raw
    spellings that happen to have invoices (which hid AL QUOZ / MEENA BAZAR and showed misspellings)."""
    await _require_employees_perm(requester_id, "view")
    masters = await db["masters"].find(
        {"master_type": "branch", "$or": [{"metadata.is_active": {"$exists": False}}, {"metadata.is_active": True}]},
        {"_id": 0, "value": 1, "metadata.branch_id": 1},
    ).to_list(500)
    names = {str(m.get("value") or (m.get("metadata") or {}).get("branch_id") or "").strip().upper() for m in masters}
    return {"branches": sorted(n for n in names if n and n != "HO")}



@router.get("/users/my-team/{employee_id}")
async def get_my_team(employee_id: str, request: Request):
    """Get team members visible to this employee based on role + assigned branches.
    - Directors/cluster_director/zonal_director: see employees from ALL their assigned branches
    - Managers: see employees from their branch
    - Senior roles (superadmin, chairman, md, coo, hr): see all
    - Staff/employees: see their branch colleagues
    """
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    await _own_team_only(request, employee_id)
    role = user.get("role", "employee")
    my_branch = user.get("branch_id")
    
    if role in ("superadmin", "chairman", "md", "coo", "hr"):
        # Senior leadership + HR sees all employees
        team = await db.users.find(
            {"employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
            {"_id": 0, "password": 0}
        ).to_list(2000)
    elif role in ("director", "cluster_director", "zonal_director"):
        # Get ALL branches this director is assigned to
        assigned_branches = set()
        # 1. Their own branch
        if my_branch:
            assigned_branches.add(my_branch)
        # 2. Branches where they are listed as director
        dir_branches = await db.branches.find({"director_id": employee_id}).to_list(100)
        for b in dir_branches:
            assigned_branches.add(b["branch_id"])
        # 3. Explicit assigned_branches array on user
        for b in user.get("assigned_branches", []):
            assigned_branches.add(b)
        
        if assigned_branches:
            team = await db.users.find(
                {"branch_id": {"$in": list(assigned_branches)}, "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
                {"_id": 0, "password": 0}
            ).to_list(2000)
        else:
            team = []
    elif role == "manager":
        # Managers see their branch employees + direct reports, but NOT senior roles
        senior_roles = {"director", "cluster_director", "zonal_director", "coo", "md", "chairman", "hr", "superadmin"}
        if my_branch:
            team = await db.users.find(
                {
                    "is_active": {"$ne": False},
                    "$or": [
                        # Same branch, excluding senior roles
                        {"branch_id": my_branch, "employee_id": {"$ne": employee_id}, "role": {"$nin": list(senior_roles)}},
                        # Direct reports (manager_id points to me) regardless of branch
                        {"manager_id": employee_id, "employee_id": {"$ne": employee_id}},
                        # Reviewer chain (reviewer_1 points to me)
                        {"reviewer_1": employee_id, "employee_id": {"$ne": employee_id}},
                    ]
                },
                {"_id": 0, "password": 0}
            ).to_list(2000)
            # Deduplicate by employee_id
            seen = set()
            unique_team = []
            for t in team:
                if t["employee_id"] not in seen:
                    seen.add(t["employee_id"])
                    unique_team.append(t)
            team = unique_team
        else:
            team = []
    elif role == "hod":
        # HODs see their department
        dept = user.get("department")
        team = await db.users.find(
            {"department": dept, "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
            {"_id": 0, "password": 0}
        ).to_list(2000) if dept else []
    else:
        # Staff/employees see their branch colleagues
        team = await db.users.find(
            {"branch_id": my_branch, "employee_id": {"$ne": employee_id}, "is_active": {"$ne": False}},
            {"_id": 0, "password": 0}
        ).to_list(2000) if my_branch else []
    
    return await _directory_view(request, team)


@router.get("/users/branch/{branch_id}")
async def get_branch_users(branch_id: str, request: Request):
    users = await db.users.find({"branch_id": branch_id, "is_active": {"$ne": False}}).to_list(1000)
    for user in users:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return await _directory_view(request, [{k:v for k,v in u.items() if k not in ("_id","password")} for u in users])

@router.get("/users/manager/{manager_id}/team")
async def get_manager_team(manager_id: str, request: Request):
    await _own_team_only(request, manager_id)
    team = await db.users.find({"manager_id": manager_id, "is_active": {"$ne": False}, "status": {"$ne": "inactive"}}).to_list(1000)
    for user in team:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return await _directory_view(request, [{k:v for k,v in u.items() if k not in ("_id","password")} for u in team])

@router.get("/users/director/{director_id}/team")
async def get_director_team(director_id: str, request: Request):
    await _own_team_only(request, director_id)
    # Get director's branch
    director = await db.users.find_one({"employee_id": director_id, "role": "director"})
    if not director:
        raise HTTPException(status_code=404, detail="Director not found")
    
    # Get all users in the same branch
    team = await db.users.find({"branch_id": director["branch_id"], "role": {"$ne": "hr"}, "is_active": {"$ne": False}}).to_list(1000)
    for user in team:
        user["id"] = str(user["_id"])
        user.pop("_id")
        user.pop("password", None)
    return await _directory_view(request, [{k:v for k,v in u.items() if k not in ("_id","password")} for u in team])



BRANCH_STANDARDIZE_MAP = {
    'AL Karama': 'KARAMA', 'Al Karama': 'KARAMA', 'AL KARAMA': 'KARAMA', 'Karama': 'KARAMA',
    'Al Barsha': 'BARSHA', 'AL Barsha': 'BARSHA', 'AL BARSHA': 'BARSHA', 'Barsha': 'BARSHA',
    'Mussafah': 'MUSAFFAH', 'MUSSAFAH': 'MUSAFFAH', 'Musaffah': 'MUSAFFAH',
    'Hamdan': 'HAMDAN', 'hamdan': 'HAMDAN',
    'Meena Bazar': 'MEENA BAZAR', 'meena bazar': 'MEENA BAZAR',
    'SAFARI MALL-SHARJAH': 'SAFARI MALL', 'SAFARI MALL': 'SAFARI MALL', 'Safari Mall': 'SAFARI MALL',
    'HO': 'HO', 'ho': 'HO',
}

@router.post("/admin/standardize-branches")
async def standardize_branches():
    """One-time migration: standardize all branch names across the system."""
    results = {}

    # 1. branches collection — only when it's still a real collection. Once
    # db.branches is a view, db.masters (below) is the source and the mirror
    # refreshes from it automatically. v213.145
    from helpers.branch_sync import branches_is_view, sync_branches_from_masters
    br_updated = 0
    if not await branches_is_view():
        branches = await db.branches.find({}).to_list(100)
        for b in branches:
            old_id = b.get('branch_id', '')
            new_id = BRANCH_STANDARDIZE_MAP.get(old_id, old_id)
            if old_id != new_id:
                await db.branches.update_one({'_id': b['_id']}, {'$set': {'branch_id': new_id, 'name': new_id}})
                br_updated += 1
    results['branches_updated'] = br_updated

    # 1b. masters collection (branch records)
    masters = await db.masters.find({'master_type': 'branch'}).to_list(100)
    m_updated = 0
    for m in masters:
        old_id = m.get('metadata', {}).get('branch_id', '')
        new_id = BRANCH_STANDARDIZE_MAP.get(old_id, old_id)
        if old_id != new_id:
            await db.masters.update_one({'_id': m['_id']}, {'$set': {'metadata.branch_id': new_id, 'value': new_id}})
            m_updated += 1
    results['masters_updated'] = m_updated
    # Re-derive the legacy mirror from the now-standardized masters source.
    await sync_branches_from_masters()

    # 2. users.branch_id and assigned_branches
    users = await db.users.find({}).to_list(10000)
    u_count = 0
    for u in users:
        updates = {}
        old_br = u.get('branch_id', '')
        if old_br and old_br in BRANCH_STANDARDIZE_MAP:
            new_br = BRANCH_STANDARDIZE_MAP[old_br]
            if old_br != new_br:
                updates['branch_id'] = new_br
        old_ab = u.get('assigned_branches', [])
        if old_ab:
            new_ab = list(set([BRANCH_STANDARDIZE_MAP.get(b, b) for b in old_ab]))
            if sorted(new_ab) != sorted(old_ab):
                updates['assigned_branches'] = new_ab
        if updates:
            await db.users.update_one({'_id': u['_id']}, {'$set': updates})
            u_count += 1
    results['users_updated'] = u_count

    # 3. branch_sales_targets
    for old, new in BRANCH_STANDARDIZE_MAP.items():
        if old != new:
            r = await db.branch_sales_targets.update_many({'branch': old}, {'$set': {'branch': new}})
            if r.modified_count:
                results[f'branch_sales_targets_{old}'] = r.modified_count

    # 4. employee_sales_targets
    for old, new in BRANCH_STANDARDIZE_MAP.items():
        if old != new:
            r = await db.employee_sales_targets.update_many({'branch': old}, {'$set': {'branch': new}})
            if r.modified_count:
                results[f'employee_sales_targets_{old}'] = r.modified_count

    # 5. leave_requests, attendance, tickets
    for col_name in ['leave_requests', 'attendance', 'tickets']:
        for old, new in BRANCH_STANDARDIZE_MAP.items():
            if old != new:
                r = await db[col_name].update_many({'branch_id': old}, {'$set': {'branch_id': new}})
                if r.modified_count:
                    results[f'{col_name}_{old}'] = r.modified_count

    # Verify
    final_branches = [b['branch_id'] for b in await db.branches.find({}, {'_id': 0, 'branch_id': 1}).to_list(100)]
    final_user_branches = await db.users.distinct('branch_id')

    return {
        "success": True,
        "changes": results,
        "final_branches": final_branches,
        "final_user_branches": final_user_branches
    }
