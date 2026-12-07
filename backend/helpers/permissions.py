"""Permission constants and enforcement helpers."""
from typing import Dict, List
from database import db

# Scheme Incentive calculation constants
SCHEME_INCENTIVE_PERCENTAGE = 0.05  # 5%
MIN_FIRST_INSTALLMENT = 100  # Minimum 100 AED
MIN_INSTALLMENTS_REQUIRED = 3
MIN_DAYS_REQUIRED = 90

# System roles that cannot be deleted
SYSTEM_ROLES = ['superadmin', 'hr', 'coo', 'md', 'director', 'cluster_director', 'zonal_director', 'manager', 'employee', 'chairman', 'hod']

# Sub-module definitions grouped by parent module
SUB_MODULE_MAP = {
    "sop": ["sop_library", "sop_daily", "sop_generate"],
    "helpdesk": ["helpdesk_my_tickets", "helpdesk_pending", "helpdesk_it_queue", "helpdesk_all"],
    "branches": ["branch_view", "branch_assign"],
    "appraisals": ["appraisals_self", "appraisals_manager", "appraisals_director"],
    "task_management": ["task_my_tasks", "task_assign", "task_all"],
    "employees": ["hr_employee_directory", "hr_departments", "hr_create_employee", "hr_forms"],
    "sales_reports": ["reports_store_ranking", "reports_consolidated", "reports_hr_completed", "reports_task_compliance"],
    # v213.47 — Sales-dashboard sub-tiles surfaced as discrete RBAC keys so
    # admins can grant/revoke individual analytics pages without touching
    # the parent sales-dashboard permission.
    "sales_dashboard": [
        "sales_turnover", "branch_performance", "branch_compare",
        "top_salespeople", "sales_targets", "performance_review",
        "incentive_audit",
    ],
}

# Display labels for sub-modules
SUB_MODULE_LABELS = {
    "incentives": "My Incentives",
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
    # v213.47 — Sales dashboard sub-tile labels (mirrors mobile UI tiles).
    "sales_turnover": "Sales & Turnover",
    "branch_performance": "Branch Performance",
    "branch_compare": "Compare Branches",
    "top_salespeople": "Top Salespeople",
    "sales_targets": "Set Sales Targets",
    "performance_review": "Performance Review",
    "incentive_audit": "Incentive Audit",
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
        "crm": ["view", "add", "update", "delete", "export"],
        "walk_ins": ["view", "add", "update", "export"],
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
        "crm": ["view", "add", "update", "delete", "export"],
        "walk_ins": ["view", "add", "update", "export"],
        "attendance_sheet": ["view", "update", "export", "approve"],  # pt.526 — approve = lock the month
        "payroll_salary": ["view", "update", "export"],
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
        "crm": ["view"],
        "walk_ins": ["view", "export"],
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
        "crm": ["view"],
        "walk_ins": ["view", "export"],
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
        "sales_dashboard": ["view", "export"],
        "sales_reports": ["view", "export"],
        "reports_store_ranking": ["view"],
        "reports_consolidated": ["view"],
        "reports_hr_completed": ["view"],
        "reports_task_compliance": ["view"],
        "task_management": ["view"],
        "task_my_tasks": ["view"],
        "task_assign": [],
        "task_all": [],
        "crm": ["view"],
        "walk_ins": ["view", "export"],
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
        "crm": ["view"],
        "walk_ins": ["view", "add", "update", "export"],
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
        "crm": ["view"],
        "walk_ins": ["view", "add", "update", "export"],
    },
    "cluster_director": {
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
        "reports_consolidated": ["view"],
        "reports_hr_completed": [],
        "reports_task_compliance": [],
        "task_management": ["view", "add"],
        "task_my_tasks": ["view", "add"],
        "task_assign": ["view", "add"],
        "task_all": [],
        "crm": ["view"],
        "walk_ins": ["view", "add", "update", "export"],
    },
    "zonal_director": {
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
        "reports_consolidated": ["view"],
        "reports_hr_completed": [],
        "reports_task_compliance": [],
        "task_management": ["view", "add"],
        "task_my_tasks": ["view", "add"],
        "task_assign": ["view", "add"],
        "task_all": [],
        "crm": ["view"],
        "walk_ins": ["view", "add", "update", "export"],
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
        "crm": ["view"],
        "walk_ins": ["view", "add", "update"],
    },
    "employee": {
        "helpdesk": [],
        "helpdesk_my_tickets": [],
        "helpdesk_pending": [],
        "helpdesk_it_queue": [],
        "helpdesk_all": [],
        "sop": [],
        "sop_library": [],
        "sop_daily": [],
        "sop_generate": [],
        "sales_dashboard": [],
        "incentives": ["view"],
        "task_management": [],
        "task_my_tasks": [],
        "task_assign": [],
        "task_all": [],
        "walk_ins": [],
    },
}

# v213.47 — Auto-extend every role's DEFAULT_RBAC_PERMISSIONS with the new
# sales-dashboard sub-tile keys, mirroring whatever access the role already
# has on the parent `sales_dashboard` key. This keeps things consistent so
# directors who can see the sales dashboard automatically inherit access to
# all sub-tiles, but admins can revoke individual sub-tiles per role/employee
# via the Permission Center without touching code.
_SALES_DASHBOARD_SUBTILES = [
    "sales_turnover", "branch_performance", "branch_compare",
    "top_salespeople", "sales_targets", "performance_review",
    "incentive_audit",
]
# v213.49 — Every leadership role NEEDS the `export` action on
# `sales_dashboard` so the Turnover Breakdown modal renders the
# Download PDF / Excel + Email buttons. Previously only Chairman had
# this — Directors / MD / COO / HR were blocked from exporting and
# the buttons silently disappeared without explanation.
_LEADERSHIP_ROLES_WITH_EXPORT = {
    "chairman", "md", "coo", "director", "hod",
    "cluster_director", "zonal_director", "hr", "superadmin",
}
for _role, _perms in DEFAULT_RBAC_PERMISSIONS.items():
    if _role in _LEADERSHIP_ROLES_WITH_EXPORT:
        _sd = list(_perms.get("sales_dashboard", []))
        if "view" not in _sd:
            _sd.append("view")
        if "export" not in _sd:
            _sd.append("export")
        _perms["sales_dashboard"] = _sd
        _sr = list(_perms.get("sales_reports", []))
        if "view" not in _sr:
            _sr.append("view")
        if "export" not in _sr:
            _sr.append("export")
        _perms["sales_reports"] = _sr
for _role, _perms in DEFAULT_RBAC_PERMISSIONS.items():
    _parent = list(_perms.get("sales_dashboard", []))
    for _key in _SALES_DASHBOARD_SUBTILES:
        if _key not in _perms:
            _perms[_key] = list(_parent)

# v213.243 — Zero-making incentive EXEMPT-barcode management (RBAC-gated).
# SuperAdmin / HR / Directors may MANAGE (view/add/update/delete/export);
# COO / MD / Chairman / HOD may VIEW the promotion-expense report.
_EXEMPT_MANAGE_ROLES = {"superadmin", "hr", "director", "cluster_director", "zonal_director"}
_EXEMPT_VIEW_ROLES = {"coo", "md", "chairman", "hod"}
for _role, _perms in DEFAULT_RBAC_PERMISSIONS.items():
    if "incentive_exemptions" in _perms:
        continue
    if _role in _EXEMPT_MANAGE_ROLES:
        _perms["incentive_exemptions"] = ["view", "add", "update", "delete", "export"]
    elif _role in _EXEMPT_VIEW_ROLES:
        _perms["incentive_exemptions"] = ["view", "export"]

# 2026-06 (pt.107) — Stock Turn module brought under RBAC control. The "view"
# action grants module visibility; the "add" action grants the Excel UPLOAD
# capability. Directors get view-only (NO upload) by default; HR / SuperAdmin
# may upload. Admins can grant/revoke upload per role/user in the Permission
# Center. Roles NOT listed (manager/employee/hod) simply don't get the key, so
# the module stays hidden for them — matching prior role-based visibility.
_STOCK_TURN_UPLOAD_ROLES = {"superadmin", "hr"}
_STOCK_TURN_VIEW_ROLES = {
    "director", "cluster_director", "zonal_director",
    "coo", "md", "chairman", "hr", "superadmin",
}
for _role, _perms in DEFAULT_RBAC_PERMISSIONS.items():
    if "stock_turn" in _perms:
        continue
    if _role in _STOCK_TURN_UPLOAD_ROLES:
        _perms["stock_turn"] = ["view", "add", "export"]
    elif _role in _STOCK_TURN_VIEW_ROLES:
        _perms["stock_turn"] = ["view", "export"]

# pt.353 — Travel Requests tile: ticked for every role by default (anyone may travel); admins untick per role / user in the Permission Center.
# pt.444 — Attendance tile (punch in / out, My Duty) for every role by default: all staff punch on the phone (pt.433).
for _role, _perms in DEFAULT_RBAC_PERMISSIONS.items():
    _perms.setdefault("travel", ["view"])
    _perms.setdefault("attendance", ["view", "add"])

# Default module visibility per role
DEFAULT_MODULE_PERMISSIONS = {
    "employee": {
        "sales": False, "forms": False, "hr_team": False, "sop": False,
        "incentives": True, "attendance": False, "tasks": False, "tickets": False,
        "appraisals": False, "quarterly": False, "workflows": False, "reports": False,
        "incidents": False, "branch-performance": False, "branches": False,
        "walk_ins": False,
    },
    "manager": {
        "sales": True, "forms": True, "hr_team": False, "sop": True,
        "incentives": False, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": False, "workflows": False, "reports": False,
        "incidents": False, "branch-performance": True, "branches": False,
        "walk_ins": True,
    },
    "director": {
        "sales": True, "forms": True, "hr_team": False, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False, "reports": True,
        "incidents": True, "branch-performance": True, "branches": False,
        "walk_ins": True,
    },
    "cluster_director": {
        "sales": True, "forms": True, "hr_team": False, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False, "reports": True,
        "incidents": True, "branch-performance": True, "branches": False,
        "walk_ins": True,
    },
    "zonal_director": {
        "sales": True, "forms": True, "hr_team": False, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False, "reports": True,
        "incidents": True, "branch-performance": True, "branches": False,
        "walk_ins": True,
    },
    "hod": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": False, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
        "walk_ins": True,
    },
    "hr": {
        "sales": False, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
        "walk_ins": True,
    },
    "coo": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "crm": True, "form-scores": True, "walk_ins": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": False, "branches": True,
    },
    "md": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
        "walk_ins": True,
    },
    "chairman": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
        "walk_ins": True,
    },
    "superadmin": {
        "sales": True, "forms": True, "hr_team": True, "sop": True,
        "incentives": True, "attendance": True, "tasks": True, "tickets": True,
        "appraisals": True, "quarterly": True, "workflows": True, "reports": True,
        "incidents": True, "branch-performance": True, "branches": True,
        "walk_ins": True,
    },
}

# v213.145 — db.module_permissions RETIREMENT.
# Historically the per-role visibility of these 4 legacy modules
# (reports / quarterly / workflows / incidents) lived ONLY in the
# db.module_permissions collection (edited via the legacy portal Permission
# Center). To make that collection safely DROPPABLE with ZERO behavior change,
# we bake the CURRENT EFFECTIVE per-role visibility (snapshotted & verified
# 2026-06-10 against the live DB) straight into the code defaults here. This is
# applied as a post-definition override so it also fixes the duplicate-`coo`
# literal keys above. get_my_modules() no longer reads db.module_permissions
# (it overrode nothing else), so the collection can be dropped post-redeploy.
_LEGACY_MODULE_VISIBILITY = {
    # role:              (reports, quarterly, workflows, incidents)
    "employee":          (False, False, False, False),
    "manager":           (False, False, False, False),
    "director":          (False, False, False, False),
    "cluster_director":  (True,  True,  False, True),
    "zonal_director":    (True,  True,  False, True),
    "hod":               (False, False, False, False),
    "hr":                (False, False, False, False),
    "coo":               (False, False, False, False),
    "md":                (False, True,  True,  True),
    "chairman":          (False, False, False, False),
    "superadmin":        (True,  True,  True,  True),
}
for _role, (_rp, _qt, _wf, _ic) in _LEGACY_MODULE_VISIBILITY.items():
    _m = DEFAULT_MODULE_PERMISSIONS.setdefault(_role, {})
    _m["reports"], _m["quarterly"], _m["workflows"], _m["incidents"] = _rp, _qt, _wf, _ic


# v213.47 — Mirror the sales-dashboard module gate onto every sub-tile gate
# so a role that has access to the parent gets all sub-tiles by default.
_SALES_SUBTILE_MODULE_KEYS = [
    "sales-turnover", "branch-performance", "branch-compare",
    "top-salespeople", "sales-targets", "performance-review",
    "incentive-audit",
]
for _role, _mods in DEFAULT_MODULE_PERMISSIONS.items():
    _parent_open = bool(_mods.get("sales", False))
    for _k in _SALES_SUBTILE_MODULE_KEYS:
        _mods.setdefault(_k, _parent_open)

# pt.107 — Stock Turn module visibility default. /my-modules re-derives this
# from RBAC for normal users, but the SuperAdmin full-access path reads this
# dict directly, so it must be present here too.
for _role, _mods in DEFAULT_MODULE_PERMISSIONS.items():
    _mods.setdefault("stock-turn", _role in _STOCK_TURN_VIEW_ROLES)

# pt.306 — Procurement tile default by role (/my-modules re-derives it per user from the procurement teams/heads).
for _role, _mods in DEFAULT_MODULE_PERMISSIONS.items():
    _mods.setdefault("procurement", _role in ("manager", "director", "cluster_director", "zonal_director", "hod", "hr", "coo", "md", "chairman", "superadmin"))
    _mods.setdefault("assets", _role in ("director", "cluster_director", "zonal_director", "hod", "hr", "coo", "md", "chairman", "superadmin"))  # pt.308
    _mods.setdefault("travel", True)  # pt.353 — /my-modules re-derives it from the RBAC `travel` key


def get_role_default_permissions(role: str) -> Dict[str, bool]:
    """Get the default module permissions for a role."""
    return DEFAULT_MODULE_PERMISSIONS.get(role, DEFAULT_MODULE_PERMISSIONS.get("employee", {}))


def get_role_default_rbac(role: str) -> Dict[str, List[str]]:
    """Get the default RBAC permissions for a role."""
    return DEFAULT_RBAC_PERMISSIONS.get(role, {})


# ── Recommended per-role permission presets ("sensible defaults" button) ──────
# Applied in one click from the Permission Center → per-role quick-actions. The
# base is the curated code default for the role; the My-Incentives visibility
# policy is then applied on top (2026-06): managers, HR, HOD and employees can
# see their own "My Incentives" tab; directors, cluster/zonal directors, MD,
# COO and chairman are excluded (leadership don't draw a personal pool share).
INCENTIVE_TAB_ROLES = {"employee", "manager", "hr", "hod", "superadmin"}


def get_recommended_preset(role: str) -> Dict[str, List[str]]:
    """The recommended RBAC permission set for a role — a complete, opinionated
    'sensible defaults' bundle the admin can apply with one tap."""
    rkey = (role or "").strip().lower()
    base = {k: list(v) for k, v in DEFAULT_RBAC_PERMISSIONS.get(rkey, {}).items()}
    if rkey in INCENTIVE_TAB_ROLES:
        base["incentives"] = base.get("incentives") or ["view"]
    else:
        base["incentives"] = []
    return base


# ── Owner allowlist ──────────────────────────────────────────────────────────
# Employee IDs hard-locked to SuperAdmin-EQUIVALENT permissions regardless of
# their stored role/overrides/is_admin flag. Their `role` is intentionally left
# untouched (e.g. 007 stays "coo") so org-chart, approval-routing and
# exec-dashboard logic keep working — ONLY permission checks treat them as
# full-access. Added 2026-06-01 so the owner (007 / JAVEED) can never lose
# access via DB override pruning/resets. To grant another owner, add their
# employee_id here (single source of truth, mirrored in frontend authStore).
SUPERADMIN_EQUIVALENT_IDS = {"007"}

# Every action a SuperAdmin can perform (used when granting full access).
ALL_ACTIONS = ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]


def get_canonical_rbac_modules() -> List[str]:
    """Ordered union of every RBAC module key across all default roles.

    SuperAdmin defines the most complete set + canonical order; any extra keys
    found only on other roles are appended afterwards. Used by the
    permissions-matrix CSV export/import so both sides agree on the module list.
    """
    ordered: List[str] = []
    seen = set()
    role_order = ["superadmin"] + [r for r in DEFAULT_RBAC_PERMISSIONS if r != "superadmin"]
    for role in role_order:
        for key in DEFAULT_RBAC_PERMISSIONS.get(role, {}):
            if key not in seen:
                seen.add(key)
                ordered.append(key)
    return ordered


def rbac_module_label(key: str) -> str:
    """Human-friendly label for an RBAC module key (sub-modules use the known
    label map; parent modules are prettified from the key)."""
    if key in SUB_MODULE_LABELS:
        return SUB_MODULE_LABELS[key]
    return key.replace("_", " ").title()


def is_full_access(employee_id: str = "", role: str = "") -> bool:
    """True if the user must be treated as SuperAdmin for permission checks."""
    return (role or "").strip().lower() == "superadmin" or str(employee_id) in SUPERADMIN_EQUIVALENT_IDS


# pt.576 — owner rule: managers and employees never download PDF / Excel / CSV files (exceptions in helpers/download_policy.py).
# Directors and every leadership role, admins, HR and Finance keep downloads; plus these named people (114 = Jeby Varghese).
DOWNLOAD_LOCKED_ROLES = {"manager", "employee"}
DOWNLOAD_FREE_IDS = {"114"}
DOWNLOAD_FREE_DEPT_WORDS = ("HUMAN RESOURCE", "FINANCE", "ACCOUNT")
# pt.615 / pt.616 — personal switch in the Permission Center (users.download_access) for someone the role rule locks: 'attendance_sheet'
# = only the attendance Excel files (Staff Attendance board + Monthly Attendance Sheet), 'all' = like the roles that keep downloads.
# A stored value wins; 165 (Bushara) starts on the attendance files.
DOWNLOAD_ACCESS = ("off", "attendance_sheet", "all")
DOWNLOAD_ACCESS_START = {"165": "attendance_sheet"}


def role_downloads(user: dict) -> bool:
    """The pt.576 role rule alone, before the personal switch."""
    if not user:
        return False
    eid = str(user.get("employee_id") or "")
    role = (user.get("role") or "employee").strip().lower()
    if role not in DOWNLOAD_LOCKED_ROLES or user.get("is_admin") or is_full_access(eid, role) or eid in DOWNLOAD_FREE_IDS:
        return True
    dept = str(user.get("department") or "").upper()
    return any(w in dept for w in DOWNLOAD_FREE_DEPT_WORDS)


def download_access(user: dict) -> str:
    v = str((user or {}).get("download_access") or DOWNLOAD_ACCESS_START.get(str((user or {}).get("employee_id") or "")) or "off")
    return v if v in DOWNLOAD_ACCESS else "off"


def can_download(user: dict) -> bool:
    return bool(user) and (role_downloads(user) or download_access(user) == "all")


def download_modules(user: dict) -> set:
    """Modules whose file a download-locked person still gets through the personal switch."""
    return {"attendance_sheet", "attendance_board"} if user and not can_download(user) and download_access(user) == "attendance_sheet" else set()


def export_rule(user: dict, module: str, acts: list) -> list:
    """Export as the download rule leaves it: gone for a locked person — except on a module the personal switch opens, where whoever
    may view the page may download it."""
    if can_download(user):
        return acts
    kept = [a for a in (acts or []) if a != "export"]
    return kept + ["export"] if module in download_modules(user) and "view" in kept else kept


def strip_export(perms: dict, user: dict) -> dict:
    return {m: export_rule(user, m, acts) if isinstance(acts, list) else acts for m, acts in (perms or {}).items()}


async def verify_permission(employee_id: str, module: str, action: str) -> bool:
    """Check if an employee has permission for a specific action on a module."""
    if action in HELPDESK_FLOOR.get(module, ()):   # pt.568 — every employee has Helpdesk
        return True
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        return False
    if action == "export" and not can_download(user):   # pt.576
        if module not in download_modules(user):
            return False
        action = "view"   # pt.615 — personal switch: whoever may open this page may download it
    role = (user.get("role") or "employee").lower()
    if is_full_access(employee_id, role):
        return True
    user_override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})
    if user_override and "permissions" in user_override:
        from helpers.module_registry import override_permissions as _ovr_perms
        module_perms = (await _ovr_perms(user_override)).get(module, None)
        if module_perms is not None:
            return action in module_perms
    if user.get("is_admin"):
        return True
    # Merge: start with defaults (+ pt.398 registry-derived defaults), overlay saved so missing modules keep defaults
    from helpers.module_registry import role_defaults_with_registry
    merged = await role_defaults_with_registry(role)
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved and "permissions" in saved:
        merged.update(saved["permissions"])
    if not merged.get("attendance"):  # pt.444 — everyone punches in / out (same rule as /my-modules)
        merged["attendance"] = ["view", "add"]
    from helpers.rbac_rules import apply_data_driven
    merged = await apply_data_driven(user, merged)
    return action in merged.get(module, [])


async def verify_sales_export(employee_id: str) -> bool:
    """pt.404 — the Sales tab IS the 'Sales & Turnover' tile, so its PDF / Excel downloads
    are allowed by Export on EITHER the parent Sales Dashboard row or the Sales & Turnover sub-row."""
    if await verify_permission(employee_id, "sales_dashboard", "export"):
        return True
    return await verify_permission(employee_id, "sales_turnover", "export")


# pt.568 — owner: every employee has Helpdesk (raise + follow own tickets, and approve what waits for them), whatever the overrides say
HELPDESK_FLOOR = {"helpdesk": ["view", "add"], "helpdesk_my_tickets": ["view", "add"], "helpdesk_pending": ["view", "approve"]}


def with_helpdesk_floor(module: str, perms: list) -> list:
    return list(dict.fromkeys(list(perms or []) + HELPDESK_FLOOR[module])) if module in HELPDESK_FLOOR else perms


async def get_user_permissions(employee_id: str, module: str) -> list:
    """Get list of allowed actions for a user on a module (Helpdesk floor applied)."""
    return with_helpdesk_floor(module, await _user_permissions(employee_id, module))


async def _user_permissions(employee_id: str, module: str) -> list:
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not user:
        return []
    perms = await _user_permissions_of(user, employee_id, module)
    return export_rule(user, module, perms)   # pt.576 / pt.615


async def _user_permissions_of(user: dict, employee_id: str, module: str) -> list:
    role = (user.get("role") or "employee").lower()
    if is_full_access(employee_id, role):
        return list(ALL_ACTIONS)
    user_override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})
    if user_override and "permissions" in user_override:
        from helpers.module_registry import override_permissions as _ovr_perms
        module_perms = (await _ovr_perms(user_override)).get(module, None)
        if module_perms is not None:
            return module_perms
    if user.get("is_admin"):
        return ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]
    # Merge: start with defaults (+ registry), overlay saved so missing modules keep defaults, then built-in rules
    from helpers.module_registry import role_defaults_with_registry
    from helpers.rbac_rules import apply_data_driven
    merged = await role_defaults_with_registry(role)
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved and "permissions" in saved:
        merged.update(saved["permissions"])
    merged = await apply_data_driven(user, merged)
    return merged.get(module, [])
