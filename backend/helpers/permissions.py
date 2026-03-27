"""Permission constants and enforcement helpers."""
from typing import Dict, List
from database import db

# Scheme Incentive calculation constants
SCHEME_INCENTIVE_PERCENTAGE = 0.05  # 5%
MIN_FIRST_INSTALLMENT = 100  # Minimum 100 AED
MIN_INSTALLMENTS_REQUIRED = 3
MIN_DAYS_REQUIRED = 90

# System roles that cannot be deleted
SYSTEM_ROLES = ['superadmin', 'hr', 'coo', 'md', 'director', 'manager', 'employee', 'chairman', 'hod']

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
        "task_management": ["view", "add", "update", "delete", "assign"],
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
        "task_management": ["view", "add", "update", "assign"],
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
        "task_management": ["view"],
    },
    "md": {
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
        "task_management": ["view"],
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
        "task_management": ["view"],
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
        "task_management": ["view", "add"],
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
        "task_management": ["view", "add"],
    },
    "manager": {
        "employees": ["view"],
        "forms": ["view"],
        "responses": ["view"],
        "helpdesk": ["view", "add"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
        "task_management": ["view", "add"],
    },
    "employee": {
        "helpdesk": ["view", "add"],
        "sop": ["view"],
        "sales_dashboard": ["view"],
        "task_management": ["view"],
    },
}

# Default module permissions per role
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
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": False, "quarterly": False, "workflows": False,
        "reports": False, "incidents": True,
    },
    "director": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False,
        "reports": True, "incidents": True,
    },
    "hr": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True,
        "reports": True, "incidents": True,
    },
    "hod": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False,
        "reports": True, "incidents": True,
    },
    "coo": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True,
        "reports": True, "incidents": True,
    },
    "md": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True,
        "reports": True, "incidents": True,
    },
    "chairman": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False,
        "reports": True, "incidents": True,
    },
    "superadmin": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True,
        "reports": True, "incidents": True,
    },
}


async def verify_permission(employee_id: str, module: str, action: str) -> bool:
    """Check if an employee has permission to perform an action on a module.
    Priority: SuperAdmin > is_admin flag > Per-user RBAC override > Role-based RBAC"""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        return False
    
    role = user.get("role", "employee")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return True
    
    # Check per-user RBAC override first (highest priority after superadmin)
    user_override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})
    if user_override and "permissions" in user_override:
        module_perms = user_override["permissions"].get(module, None)
        if module_perms is not None:
            return action in module_perms
    
    # If user has is_admin flag, grant full access (backwards compat)
    if user.get("is_admin"):
        return True
    
    # Check saved role-based permissions
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved and "permissions" in saved:
        module_perms = saved["permissions"].get(module, [])
        return action in module_perms
    
    # Fall back to defaults
    default_perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    return action in default_perms.get(module, [])


async def get_user_permissions(employee_id: str, module: str) -> list:
    """Get list of allowed actions for a user on a module"""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        return []
    
    role = user.get("role", "employee")
    
    if role == "superadmin":
        return ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]
    
    # Check per-user RBAC override first
    user_override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})
    if user_override and "permissions" in user_override:
        module_perms = user_override["permissions"].get(module, None)
        if module_perms is not None:
            return module_perms
    
    # If user has is_admin flag, grant full access
    if user.get("is_admin"):
        return ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]
    
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved and "permissions" in saved:
        return saved["permissions"].get(module, [])
    
    return DEFAULT_RBAC_PERMISSIONS.get(role, {}).get(module, [])
