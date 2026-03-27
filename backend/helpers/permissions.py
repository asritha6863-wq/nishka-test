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

# Sub-module definitions grouped by parent module
SUB_MODULE_MAP = {
    "sop": ["sop_library", "sop_daily", "sop_generate"],
    "helpdesk": ["helpdesk_my_tickets", "helpdesk_pending", "helpdesk_it_queue", "helpdesk_all"],
    "branches": ["branch_view", "branch_assign"],
    "appraisals": ["appraisals_self", "appraisals_manager", "appraisals_director"],
    "task_management": ["task_my_tasks", "task_assign", "task_all"],
    "employees": ["hr_employee_directory", "hr_departments", "hr_create_employee", "hr_forms"],
    "sales_reports": ["reports_store_ranking", "reports_consolidated", "reports_hr_completed", "reports_task_compliance"],
}

# Display labels for sub-modules
SUB_MODULE_LABELS = {
    "sop_library": "SOP Library",
    "sop_daily": "Daily SOP Checklist",
    "sop_generate": "Generate / Create SOP",
    "helpdesk_my_tickets": "My Tickets",
    "helpdesk_pending": "Pending Approval",
    "helpdesk_it_queue": "IT Queue",
    "helpdesk_all": "All Tickets",
    "branch_view": "View Branches",
    "branch_assign": "Assign Manager / Director",
    "appraisals_self": "Self Assessment",
    "appraisals_manager": "Manager Review",
    "appraisals_director": "Director Review",
    "task_my_tasks": "My Tasks",
    "task_assign": "Assign Tasks",
    "task_all": "All Tasks",
    "hr_employee_directory": "Employee Directory",
    "hr_departments": "Departments",
    "hr_create_employee": "Create Employee",
    "hr_forms": "Forms Management",
    "reports_store_ranking": "Store Ranking",
    "reports_consolidated": "Consolidated Report",
    "reports_hr_completed": "HR Completed Reviews",
    "reports_task_compliance": "Task Compliance",
}

# Default CRUD permissions per role for each module + sub-modules
DEFAULT_RBAC_PERMISSIONS = {
    "superadmin": {
        "user_management": ["view", "add", "update", "delete"],
        "roles_permissions": ["view", "add", "update", "delete"],
        "employees": ["view", "add", "update", "delete"],
        "hr_employee_directory": ["view", "add", "update"],
        "hr_departments": ["view", "add", "update"],
        "hr_create_employee": ["view", "add"],
        "hr_forms": ["view", "add", "update"],
        "departments": ["view", "add", "update", "delete"],
        "branches": ["view", "add", "update", "delete"],
        "branch_view": ["view"],
        "branch_assign": ["view", "update"],
        "attendance": ["view", "add", "update"],
        "forms": ["view", "add", "update", "delete", "publish"],
        "form_assignments": ["view", "add", "update", "delete"],
        "responses": ["view", "export"],
        "appraisals": ["view", "add", "update", "approve"],
        "appraisals_self": ["view", "add"],
        "appraisals_manager": ["view", "add", "approve"],
        "appraisals_director": ["view", "add", "approve"],
        "incentives": ["view", "add", "update", "approve", "export"],
        "helpdesk": ["view", "add", "update", "assign"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": ["view", "approve"],
        "helpdesk_it_queue": ["view", "assign"],
        "helpdesk_all": ["view"],
        "sop": ["view", "add", "update", "delete"],
        "sop_library": ["view", "add", "update"],
        "sop_daily": ["view", "add"],
        "sop_generate": ["view", "add"],
        "sales_dashboard": ["view"],
        "sales_reports": ["view", "export"],
        "reports_store_ranking": ["view", "export"],
        "reports_consolidated": ["view", "export"],
        "reports_hr_completed": ["view", "export"],
        "reports_task_compliance": ["view", "export"],
        "task_management": ["view", "add", "update", "delete", "assign"],
        "task_my_tasks": ["view", "add"],
        "task_assign": ["view", "add"],
        "task_all": ["view"],
    },
    "hr": {
        "user_management": ["view", "add", "update"],
        "roles_permissions": ["view"],
        "employees": ["view", "add", "update", "delete"],
        "hr_employee_directory": ["view", "add", "update"],
        "hr_departments": ["view", "add", "update"],
        "hr_create_employee": ["view", "add"],
        "hr_forms": ["view", "add", "update"],
        "departments": ["view", "add", "update"],
        "branches": ["view"],
        "branch_view": ["view"],
        "branch_assign": [],
        "attendance": ["view", "add", "update"],
        "forms": ["view", "add", "update", "delete"],
        "form_assignments": ["view", "add", "update", "delete"],
        "responses": ["view", "export"],
        "appraisals": ["view", "add", "update"],
        "appraisals_self": ["view", "add"],
        "appraisals_manager": ["view"],
        "appraisals_director": ["view"],
        "incentives": ["view", "add", "update", "export"],
        "helpdesk": ["view", "add", "update"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": ["view", "approve"],
        "helpdesk_it_queue": ["view"],
        "helpdesk_all": ["view"],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view"],
        "sop_generate": [],
        "sales_dashboard": [],
        "sales_reports": [],
        "reports_store_ranking": ["view"],
        "reports_consolidated": ["view", "export"],
        "reports_hr_completed": ["view", "export"],
        "reports_task_compliance": ["view"],
        "task_management": ["view", "add", "update", "assign"],
        "task_my_tasks": ["view", "add"],
        "task_assign": ["view", "add"],
        "task_all": ["view"],
    },
    "coo": {
        "user_management": ["view"],
        "roles_permissions": ["view"],
        "employees": ["view"],
        "hr_employee_directory": ["view"],
        "hr_departments": ["view"],
        "hr_create_employee": [],
        "hr_forms": ["view"],
        "departments": ["view"],
        "branches": ["view"],
        "branch_view": ["view"],
        "branch_assign": ["view", "update"],
        "attendance": ["view"],
        "forms": ["view", "approve"],
        "form_assignments": ["view"],
        "responses": ["view", "export"],
        "appraisals": ["view", "approve"],
        "appraisals_self": ["view", "add"],
        "appraisals_manager": ["view"],
        "appraisals_director": ["view", "approve"],
        "incentives": [],
        "helpdesk": ["view"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": ["view", "approve"],
        "helpdesk_it_queue": [],
        "helpdesk_all": ["view"],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view"],
        "sop_generate": [],
        "sales_dashboard": [],
        "sales_reports": [],
        "reports_store_ranking": ["view"],
        "reports_consolidated": ["view"],
        "reports_hr_completed": ["view"],
        "reports_task_compliance": ["view"],
        "task_management": ["view"],
        "task_my_tasks": ["view"],
        "task_assign": [],
        "task_all": [],
    },
    "md": {
        "user_management": ["view"],
        "roles_permissions": ["view"],
        "employees": ["view"],
        "hr_employee_directory": ["view"],
        "hr_departments": ["view"],
        "hr_create_employee": [],
        "hr_forms": ["view"],
        "departments": ["view"],
        "branches": ["view"],
        "branch_view": ["view"],
        "branch_assign": ["view", "update"],
        "attendance": ["view"],
        "forms": ["view", "approve"],
        "form_assignments": ["view"],
        "responses": ["view", "export"],
        "appraisals": ["view", "approve"],
        "appraisals_self": ["view", "add"],
        "appraisals_manager": ["view"],
        "appraisals_director": ["view", "approve"],
        "incentives": [],
        "helpdesk": ["view"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": ["view", "approve"],
        "helpdesk_it_queue": [],
        "helpdesk_all": ["view"],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view"],
        "sop_generate": [],
        "sales_dashboard": [],
        "sales_reports": [],
        "reports_store_ranking": ["view"],
        "reports_consolidated": ["view"],
        "reports_hr_completed": ["view"],
        "reports_task_compliance": ["view"],
        "task_management": ["view"],
        "task_my_tasks": ["view"],
        "task_assign": [],
        "task_all": [],
    },
    "chairman": {
        "user_management": ["view"],
        "roles_permissions": ["view"],
        "employees": ["view"],
        "hr_employee_directory": ["view"],
        "hr_departments": ["view"],
        "hr_create_employee": [],
        "hr_forms": ["view"],
        "departments": ["view"],
        "branches": ["view"],
        "branch_view": ["view"],
        "branch_assign": ["view", "update"],
        "attendance": ["view"],
        "forms": ["view", "approve"],
        "form_assignments": ["view"],
        "responses": ["view", "export"],
        "appraisals": ["view", "approve"],
        "appraisals_self": ["view", "add"],
        "appraisals_manager": ["view"],
        "appraisals_director": ["view", "approve"],
        "incentives": ["view", "approve", "export"],
        "helpdesk": ["view"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": ["view", "approve"],
        "helpdesk_it_queue": [],
        "helpdesk_all": ["view"],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view"],
        "sop_generate": [],
        "sales_dashboard": ["view"],
        "sales_reports": ["view", "export"],
        "reports_store_ranking": ["view"],
        "reports_consolidated": ["view"],
        "reports_hr_completed": ["view"],
        "reports_task_compliance": ["view"],
        "task_management": ["view"],
        "task_my_tasks": ["view"],
        "task_assign": [],
        "task_all": [],
    },
    "hod": {
        "user_management": ["view"],
        "employees": ["view"],
        "hr_employee_directory": ["view"],
        "hr_departments": ["view"],
        "hr_create_employee": [],
        "hr_forms": ["view"],
        "departments": ["view"],
        "branches": ["view"],
        "branch_view": ["view"],
        "branch_assign": [],
        "attendance": ["view"],
        "forms": ["view"],
        "form_assignments": ["view"],
        "responses": ["view"],
        "appraisals": ["view"],
        "appraisals_self": ["view", "add"],
        "appraisals_manager": ["view"],
        "appraisals_director": [],
        "incentives": ["view"],
        "helpdesk": ["view", "add"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": [],
        "helpdesk_it_queue": [],
        "helpdesk_all": [],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view", "add"],
        "sop_generate": [],
        "sales_dashboard": ["view"],
        "sales_reports": ["view"],
        "reports_store_ranking": ["view"],
        "reports_consolidated": [],
        "reports_hr_completed": [],
        "reports_task_compliance": [],
        "task_management": ["view", "add"],
        "task_my_tasks": ["view", "add"],
        "task_assign": [],
        "task_all": [],
    },
    "director": {
        "employees": ["view"],
        "hr_employee_directory": ["view"],
        "hr_departments": [],
        "hr_create_employee": [],
        "hr_forms": ["view"],
        "forms": ["view"],
        "responses": ["view"],
        "appraisals": ["view"],
        "appraisals_self": ["view", "add"],
        "appraisals_manager": ["view"],
        "appraisals_director": ["view", "add"],
        "incentives": ["view"],
        "helpdesk": ["view", "add"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": ["view", "approve"],
        "helpdesk_it_queue": [],
        "helpdesk_all": [],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view", "add"],
        "sop_generate": [],
        "sales_dashboard": ["view"],
        "sales_reports": ["view"],
        "reports_store_ranking": ["view"],
        "reports_consolidated": [],
        "reports_hr_completed": [],
        "reports_task_compliance": [],
        "task_management": ["view", "add"],
        "task_my_tasks": ["view", "add"],
        "task_assign": [],
        "task_all": [],
    },
    "manager": {
        "employees": ["view"],
        "hr_employee_directory": ["view"],
        "hr_departments": [],
        "hr_create_employee": [],
        "hr_forms": [],
        "forms": ["view"],
        "responses": ["view"],
        "incentives": ["view"],
        "helpdesk": ["view", "add"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": [],
        "helpdesk_it_queue": [],
        "helpdesk_all": [],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view", "add"],
        "sop_generate": [],
        "sales_dashboard": ["view"],
        "task_management": ["view", "add"],
        "task_my_tasks": ["view", "add"],
        "task_assign": [],
        "task_all": [],
    },
    "employee": {
        "helpdesk": ["view", "add"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": [],
        "helpdesk_it_queue": [],
        "helpdesk_all": [],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view", "add"],
        "sop_generate": [],
        "sales_dashboard": ["view"],
        "task_management": ["view"],
        "task_my_tasks": ["view"],
        "task_assign": [],
        "task_all": [],
    },
    # Staff role - same as employee
    "staff": {
        "helpdesk": ["view", "add"],
        "helpdesk_my_tickets": ["view", "add"],
        "helpdesk_pending": [],
        "helpdesk_it_queue": [],
        "helpdesk_all": [],
        "sop": ["view"],
        "sop_library": ["view"],
        "sop_daily": ["view", "add"],
        "sop_generate": [],
        "sales_dashboard": ["view"],
        "task_management": ["view"],
        "task_my_tasks": ["view"],
        "task_assign": [],
        "task_all": [],
    },
}

# Default module visibility per role
DEFAULT_MODULE_PERMISSIONS = {
    "staff": {
        "sales": False, "forms": False, "hr_team": False, "sop": True,
        "incentives": False, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": False, "quarterly": False, "workflows": False, "reports": False,
        "incidents": False, "branch-performance": False, "branches": False,
    },
    "employee": {
        "sales": False, "forms": False, "hr_team": False, "sop": True,
        "incentives": False, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": False, "quarterly": False, "workflows": False, "reports": False,
        "incidents": False, "branch-performance": False, "branches": False,
    },
    "manager": {
        "sales": True, "forms": True, "hr_team": False, "sop": True,
        "incentives": False, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": False, "workflows": False, "reports": False,
        "incidents": False, "branch-performance": True, "branches": False,
    },
    "director": {
        "sales": True, "forms": True, "hr_team": False, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False, "reports": True,
        "incidents": True, "branch-performance": True, "branches": False,
    },
    "hod": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
    },
    "hr": {
        "sales": False, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
    },
    "coo": {
        "sales": False, "forms": True, "hr_team": True, "sop": True,
        "incentives": False, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": False, "branches": True,
    },
    "md": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
    },
    "chairman": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
    },
    "superadmin": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
    },
}


def get_role_default_permissions(role: str) -> Dict[str, bool]:
    """Get the default module permissions for a role."""
    return DEFAULT_MODULE_PERMISSIONS.get(role, DEFAULT_MODULE_PERMISSIONS.get("employee", {}))


def get_role_default_rbac(role: str) -> Dict[str, List[str]]:
    """Get the default RBAC permissions for a role."""
    return DEFAULT_RBAC_PERMISSIONS.get(role, {})


async def verify_permission(employee_id: str, module: str, action: str) -> bool:
    """Check if an employee has permission for a specific action on a module."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        return False
    role = user.get("role", "employee")
    if role == "superadmin":
        return True
    user_override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})
    if user_override and "permissions" in user_override:
        module_perms = user_override["permissions"].get(module, None)
        if module_perms is not None:
            return action in module_perms
    if user.get("is_admin"):
        return True
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved and "permissions" in saved:
        return action in saved["permissions"].get(module, [])
    return action in DEFAULT_RBAC_PERMISSIONS.get(role, {}).get(module, [])


async def get_user_permissions(employee_id: str, module: str) -> list:
    """Get list of allowed actions for a user on a module."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        return []
    role = user.get("role", "employee")
    if role == "superadmin":
        return ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]
    user_override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})
    if user_override and "permissions" in user_override:
        module_perms = user_override["permissions"].get(module, None)
        if module_perms is not None:
            return module_perms
    if user.get("is_admin"):
        return ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved and "permissions" in saved:
        return saved["permissions"].get(module, [])
    return DEFAULT_RBAC_PERMISSIONS.get(role, {}).get(module, [])
