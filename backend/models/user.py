# User Models - Pydantic Models for Users and Employees
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid


# ============ Basic User Models ============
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


# ============ Comprehensive Employee Model ============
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
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    nationality: Optional[str] = None
    passport_number: Optional[str] = None
    passport_expiry: Optional[str] = None
    emirates_id: Optional[str] = None
    emirates_id_expiry: Optional[str] = None
    visa_status: Optional[str] = None
    visa_expiry: Optional[str] = None
    
    # === ADDRESS ===
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = "UAE"
    postal_code: Optional[str] = None
    
    # === EMERGENCY CONTACT ===
    emergency_contact_name: Optional[str] = None
    emergency_contact_relation: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    
    # === EMPLOYMENT DETAILS ===
    designation: Optional[str] = None
    role: str = "employee"
    department: Optional[str] = None
    branch_id: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    hod_id: Optional[str] = None
    employment_type: Optional[str] = "full-time"
    date_of_joining: Optional[str] = None
    probation_end_date: Optional[str] = None
    employment_status: Optional[str] = "active"
    
    # === SALARY & BENEFITS ===
    basic_salary: Optional[float] = None
    housing_allowance: Optional[float] = None
    transport_allowance: Optional[float] = None
    other_allowances: Optional[float] = None
    total_salary: Optional[float] = None
    payment_mode: Optional[str] = "bank_transfer"
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    iban: Optional[str] = None
    
    # === REVIEW CHAIN ===
    reviewer_1: Optional[str] = None
    reviewer_2: Optional[str] = None
    reviewer_3: Optional[str] = None
    
    # === MODULE ACCESS ===
    modules: Optional[Dict[str, bool]] = None


class EmployeeUpdateFull(BaseModel):
    """Full employee update - all fields optional"""
    first_name: Optional[str] = None
    middle_name: Optional[str] = None
    last_name: Optional[str] = None
    personal_email: Optional[str] = None
    work_email: Optional[str] = None
    mobile_number: Optional[str] = None
    alternate_phone: Optional[str] = None
    date_of_birth: Optional[str] = None
    gender: Optional[str] = None
    nationality: Optional[str] = None
    passport_number: Optional[str] = None
    passport_expiry: Optional[str] = None
    emirates_id: Optional[str] = None
    emirates_id_expiry: Optional[str] = None
    visa_status: Optional[str] = None
    visa_expiry: Optional[str] = None
    
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    
    emergency_contact_name: Optional[str] = None
    emergency_contact_relation: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    
    designation: Optional[str] = None
    role: Optional[str] = None
    department: Optional[str] = None
    branch_id: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    hod_id: Optional[str] = None
    employment_type: Optional[str] = None
    date_of_joining: Optional[str] = None
    probation_end_date: Optional[str] = None
    employment_status: Optional[str] = None
    
    basic_salary: Optional[float] = None
    housing_allowance: Optional[float] = None
    transport_allowance: Optional[float] = None
    other_allowances: Optional[float] = None
    total_salary: Optional[float] = None
    payment_mode: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    iban: Optional[str] = None
    
    reviewer_1: Optional[str] = None
    reviewer_2: Optional[str] = None
    reviewer_3: Optional[str] = None
    
    modules: Optional[Dict[str, bool]] = None


class LoginRequest(BaseModel):
    employee_id: str
    password: str
