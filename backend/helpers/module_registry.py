"""Dynamic module registry — single source of truth for the app's RBAC
modules, consumed by BOTH the Portal Permission Center and the mobile
Roles & Permissions screen.

Design (per user, 2026-06 fork pt.122+):
  * A curated BASE list guarantees the modules the app already ships with
    (identical to the old hard-coded UPC_MODULES / roles-permissions MODULES).
  * A filesystem SCAN of the frontend app folder auto-discovers any NEW
    module file added to the codebase (with an ignore-list for non-module
    routes) so it surfaces in the UI with zero manual backend registration.
  * Discovered modules are PERSISTED to Mongo (`module_registry` collection)
    which the preview + production deployments SHARE — so a scan run in the
    dev/preview environment (which can see the frontend files) makes the new
    module available on production too, where the backend cannot see the
    frontend folder.

The registry never deletes; it only augments. Base modules always win on
metadata (label/actions/category) so a stray file can't override a shipped
module.
"""
from __future__ import annotations

import os
import time
import re
from typing import List, Dict, Optional

from database import db

FRONTEND_APP_DIR = os.environ.get("FRONTEND_APP_DIR", "/app/frontend/app")

# Every action a module can expose in the Permission Center matrix.
DEFAULT_ACTIONS = ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]

# ---- Curated base (mirrors the shipped UPC_MODULES + a category each) -------
# Each: key (UI/module id), rbac (permission key saved to rbac_permissions),
# label, actions, icon (FontAwesome), route, category.
# `mobile_key` = the tile key used by the mobile Home grid (app/(tabs)/index.tsx PLATFORM_MODULES) when it differs from `key`;
# `default_roles` = roles that get "view" by code default (mirrors the tile's `roles`, "all" = every role). pt.398 — every Home
# tile is registered here so the Permission Center matrix + per-user Override + /my-modules all speak the same keys.
MGMT = ["superadmin", "coo", "chairman", "md", "director", "cluster_director", "zonal_director", "hr"]
BASE_MODULES: List[Dict] = [
    {"key": "sales", "rbac": "sales_dashboard", "label": "Sales Dashboard", "actions": DEFAULT_ACTIONS, "icon": "chart-line", "route": "/(tabs)/sales", "category": "Sales", "mobile_key": "sales"},
    {"key": "reports", "rbac": "sales_reports", "label": "Reports & Analytics", "actions": DEFAULT_ACTIONS, "icon": "pie-chart", "route": "/(tabs)/analytics", "category": "Sales", "mobile_key": "reports"},
    {"key": "ai_search", "rbac": "ai_search", "label": "Ask Nishka (AI)", "actions": ["view"], "icon": "wand-magic-sparkles", "route": "/ai-search", "category": "Sales", "mobile_key": "ai-search", "default_roles": MGMT},
    {"key": "my_team", "rbac": "my_team", "label": "My Team", "actions": ["view", "export"], "icon": "people-group", "route": "/director/my-team", "category": "Sales", "mobile_key": "my-team", "default_roles": MGMT},
    {"key": "target_audit", "rbac": "target_audit", "label": "Target Audit Log", "actions": ["view", "export"], "icon": "receipt", "route": "/director/target-audit", "category": "Sales", "mobile_key": "target-audit", "default_roles": MGMT},
    {"key": "profit_warnings", "rbac": "profit_warnings", "label": "Profit Warnings", "actions": ["view", "export"], "icon": "triangle-exclamation", "route": "/director/profit-warnings", "category": "Incentives", "mobile_key": "profit-warnings", "default_roles": MGMT},
    # pt.628 — GP alerts centre, gold sales analysis, discount leaderboard: Super Admin / 007 until a role or a person is ticked
    {"key": "leadership_reports", "rbac": "leadership_reports", "label": "Leadership Reports", "actions": ["view"], "icon": "chart-pie", "route": "/leadership", "category": "Sales", "mobile_key": "leadership-reports", "default_roles": []},
    {"key": "forms", "rbac": "forms", "label": "Forms & Approvals", "actions": DEFAULT_ACTIONS, "icon": "file-alt", "route": "/(tabs)/assessments", "category": "Assessment & Forms", "mobile_key": "forms"},
    {"key": "form_assignments", "rbac": "form_assignments", "label": "Form Assignments", "actions": DEFAULT_ACTIONS, "icon": "file-signature", "route": "/forms-management", "category": "Assessment & Forms"},
    {"key": "responses", "rbac": "responses", "label": "Responses", "actions": DEFAULT_ACTIONS, "icon": "reply-all", "route": "/forms-management/responses", "category": "Assessment & Forms"},
    {"key": "form_scores", "rbac": "form_scores", "label": "Form Scores", "actions": ["view", "export"], "icon": "chart-bar", "route": "/hr/score-dashboard", "category": "Assessment & Forms", "mobile_key": "form-scores", "default_roles": ["hr", "superadmin", "coo", "chairman", "director", "cluster_director", "zonal_director"]},
    {"key": "appraisals", "rbac": "appraisals", "label": "Appraisals", "actions": DEFAULT_ACTIONS, "icon": "star", "route": "/(tabs)/assessments", "category": "Assessment & Forms", "mobile_key": "appraisals"},
    {"key": "quarterly", "rbac": "quarterly", "label": "Quarterly Reviews", "actions": DEFAULT_ACTIONS, "icon": "calendar-alt", "route": "/quarterly-reviews", "category": "Assessment & Forms", "mobile_key": "quarterly"},
    {"key": "hr_team", "rbac": "employees", "label": "Employees (HR & Team)", "actions": DEFAULT_ACTIONS, "icon": "users", "route": "/(tabs)/hr", "category": "HR Management", "mobile_key": "hrms"},
    {"key": "departments", "rbac": "departments", "label": "Departments", "actions": DEFAULT_ACTIONS, "icon": "sitemap", "route": "/hr/departments", "category": "HR Management"},
    {"key": "branches", "rbac": "branches", "label": "Branches", "actions": DEFAULT_ACTIONS, "icon": "code-branch", "route": "/branches", "category": "HR Management", "mobile_key": "branches"},
    {"key": "attendance", "rbac": "attendance", "label": "Attendance", "actions": DEFAULT_ACTIONS, "icon": "clock", "route": "/attendance", "category": "HR Management", "mobile_key": "attendance"},
    # pt.634 — My Duty: every employee's own published duties + duty swaps (untick 'Swap duty' to stop a role / person swapping)
    {"key": "hr_module", "rbac": "hr_module", "label": "HR Module (hiring & people)", "actions": ["view"], "icon": "user-tie", "route": "/hr/module", "category": "HR Management", "mobile_key": "hr-module", "default_roles": ["all"]},
    {"key": "chairman_report", "rbac": "chairman_report", "label": "Chairman's report (text and voice)", "actions": ["view"], "icon": "microphone", "route": "/chairman/report", "category": "Finance", "mobile_key": "chairman-report", "default_roles": ["superadmin", "chairman", "md"]},
    {"key": "internal_control", "rbac": "internal_control", "label": "Internal Control (budgets, purchases, books)", "actions": ["view"], "icon": "shield-halved", "route": "/ic", "category": "Finance", "mobile_key": "internal-control", "default_roles": ["superadmin", "chairman", "md"]},
    {"key": "my_duty", "rbac": "my_duty", "label": "My Duty", "actions": ["view", "swap"], "icon": "user-clock", "route": "/attendance/my-roster", "category": "HR Management", "mobile_key": "my-duty", "default_roles": ["all"], "default_actions": ["view", "swap"]},
    # pt.635 — portal report: every leave request with its documents (medical certificates, tickets). HR by default; Super Admin / 007 always
    {"key": "leave_documents", "rbac": "leave_documents", "label": "Leave Documents Report", "actions": ["view", "export"], "icon": "folder-open", "route": "portal: Attendance Settings → Leave Documents", "category": "HR Management", "default_roles": ["hr"]},
    # pt.414 — day-by-day store duty roster (plan → Store Director approves → published; changes need a reason + two approvals)
    {"key": "duty_roster", "rbac": "duty_roster", "label": "Duty Roster", "actions": ["view", "add", "update", "approve"], "icon": "calendar-days", "route": "/duty-roster", "category": "HR Management", "mobile_key": "duty-roster", "default_roles": MGMT + ["manager"]},
    # pt.526 — salary + attendance-sheet pages: HR / Super Admin / 007 by default, grantable in Permission Center and Portal Access
    {"key": "attendance_sheet", "rbac": "attendance_sheet", "label": "Monthly Attendance Sheet", "actions": ["view", "update", "export", "approve"], "icon": "table-cells", "route": "portal: Payroll → Monthly Attendance Sheet", "category": "HR Management", "default_roles": ["hr"]},
    {"key": "payroll_salary", "rbac": "payroll_salary", "label": "Employee Salaries", "actions": ["view", "update", "export"], "icon": "money-check-dollar", "route": "/payroll/salaries", "category": "HR Management", "mobile_key": "salaries", "default_roles": ["hr"]},
    {"key": "unassigned_staff", "rbac": "unassigned_staff", "label": "Unassigned Staff", "actions": ["view", "update"], "icon": "user-plus", "route": "/director/unassigned-staff", "category": "HR Management", "mobile_key": "unassigned-staff", "default_roles": MGMT},
    {"key": "sop", "rbac": "sop", "label": "SOP", "actions": DEFAULT_ACTIONS, "icon": "clipboard-list", "route": "/(tabs)/sops", "category": "Support", "mobile_key": "sop"},
    {"key": "tickets", "rbac": "helpdesk", "label": "Helpdesk", "actions": DEFAULT_ACTIONS + ["view_all"], "icon": "headset", "route": "/tickets", "category": "Support", "mobile_key": "tickets"},
    # pt.628 — screens that had no Permission Center line. Team Chat and Training (own trainings) are on for every role; the
    # three helpdesk boards keep their built-in audience (helpers/rbac_rules.BOARD_RULES) and a tick adds a role or a person.
    {"key": "chat", "rbac": "chat", "label": "Team Chat", "actions": ["view"], "icon": "comments", "route": "/chat", "category": "Support", "mobile_key": "chat", "default_roles": ["all"]},
    {"key": "training", "rbac": "training", "label": "Training", "actions": ["view"], "icon": "chalkboard-teacher", "route": "/training", "category": "Support", "mobile_key": "training", "default_roles": ["all"]},
    {"key": "escalation_board", "rbac": "escalation_board", "label": "Helpdesk — Escalation Board", "actions": ["view"], "icon": "level-up-alt", "route": "/tickets/escalation-board", "category": "Support"},
    {"key": "mistakes_report", "rbac": "mistakes_report", "label": "Helpdesk — Mistakes Report", "actions": ["view"], "icon": "exclamation-circle", "route": "/tickets/mistakes", "category": "Support"},
    {"key": "approval_speed", "rbac": "approval_speed", "label": "Helpdesk — Approval Speed", "actions": ["view"], "icon": "tachometer-alt", "route": "/tickets/approval-speed", "category": "Support"},
    {"key": "incentives", "rbac": "incentives", "label": "My Incentives", "actions": DEFAULT_ACTIONS, "icon": "coins", "route": "/(tabs)/incentives", "category": "Incentives", "mobile_key": "incentives"},
    {"key": "scheme_payouts", "rbac": "scheme_payouts", "label": "Scheme Payouts", "actions": ["view", "update", "approve", "export"], "icon": "money-bill-wave", "route": "/scheme/payouts", "category": "Incentives", "mobile_key": "scheme-payouts", "default_roles": MGMT + ["manager"]},
    {"key": "tasks", "rbac": "task_management", "label": "Task Management", "actions": DEFAULT_ACTIONS + ["view_all"], "icon": "tasks", "route": "/tasks", "category": "Operations", "mobile_key": "task-management"},
    {"key": "crm", "rbac": "crm", "label": "CRM", "actions": DEFAULT_ACTIONS + ["view_all"], "icon": "address-book", "route": "/crm", "category": "Operations", "mobile_key": "crm"},
    {"key": "scheme_customers", "rbac": "scheme_customers", "label": "Scheme Customers", "actions": ["view", "export", "view_all"], "icon": "people-group", "route": "/scheme/customers", "category": "Operations", "mobile_key": "scheme-customers", "default_roles": ["all"]},
    {"key": "walk_ins", "rbac": "walk_ins", "label": "Walk-Ins", "actions": DEFAULT_ACTIONS, "icon": "walking", "route": "/walk-ins", "category": "Operations", "mobile_key": "walk-ins"},
    {"key": "stock_turn", "rbac": "stock_turn", "label": "Stock Turn", "actions": ["view", "add", "export", "view_all", "set_targets"], "icon": "boxes-stacked", "route": "/director/stock-turn", "category": "Operations", "mobile_key": "stock-turn"},
    {"key": "travel", "rbac": "travel", "label": "Travel Requests", "actions": ["view"], "icon": "plane", "route": "/travel", "category": "Operations", "mobile_key": "travel"},
    # pt.385 — scheme follow-up desk: only due / overdue / stopped customers to call or WhatsApp (no incentive, no closed / paid lists)
    {"key": "scheme_followup", "rbac": "scheme_followup", "label": "Scheme Follow-up", "actions": ["view", "edit", "view_all"], "icon": "phone", "route": "/scheme/followup", "category": "Operations", "mobile_key": "scheme-followup", "default_roles": MGMT + ["manager"]},
    {"key": "procurement", "rbac": "procurement", "label": "Procurement", "actions": DEFAULT_ACTIONS, "icon": "cart-shopping", "route": "/procurement", "category": "Operations", "mobile_key": "procurement", "default_roles": MGMT + ["manager", "hod"]},
    {"key": "assets", "rbac": "assets", "label": "IT Assets", "actions": DEFAULT_ACTIONS, "icon": "laptop", "route": "/it-assets", "category": "Operations", "mobile_key": "assets", "default_roles": MGMT + ["hod"]},
    {"key": "workflows", "rbac": "workflows", "label": "Workflow Builder", "actions": DEFAULT_ACTIONS, "icon": "project-diagram", "route": "(coming soon)", "category": "Operations", "mobile_key": "workflow-hub"},
    {"key": "incidents", "rbac": "incidents", "label": "Incident Reports", "actions": DEFAULT_ACTIONS, "icon": "exclamation-triangle", "route": "(coming soon)", "category": "Operations", "mobile_key": "incidents"},
    {"key": "user_management", "rbac": "user_management", "label": "User Management", "actions": DEFAULT_ACTIONS, "icon": "user-cog", "route": "portal: Users", "category": "Administration"},
    {"key": "roles_permissions", "rbac": "roles_permissions", "label": "Roles & Permissions", "actions": DEFAULT_ACTIONS, "icon": "shield-alt", "route": "portal: Permission Center", "category": "Administration"},
    {"key": "security_log", "rbac": "security_log", "label": "Security Log", "actions": ["view", "export"], "icon": "shield-halved", "route": "/security-log", "category": "Administration", "mobile_key": "security-log", "default_roles": MGMT},
    {"key": "whatsapp_delivery", "rbac": "whatsapp_delivery", "label": "WhatsApp Delivery", "actions": ["view"], "icon": "whatsapp", "route": "/whatsapp-delivery", "category": "Administration", "mobile_key": "whatsapp-delivery", "default_roles": ["superadmin"]},
    # pt.533 — Message Log (every WhatsApp / e-mail / in-app message to a person); the API itself only answers Super Admin / 007 / admins / HR
    {"key": "message_log", "rbac": "message_log", "label": "Message Log", "actions": ["view"], "icon": "envelope-open-text", "route": "/message-log", "category": "Administration", "mobile_key": "message-log", "default_roles": ["superadmin", "hr"]},
]

# Infra / utility / auth routes that are NOT user-assignable modules.
INFRA_IGNORE = {
    "_layout", "index", "login", "+not-found", "+html", "profile",
    "notifications", "change-password", "edit-profile", "faq", "fill-form",
    "review-form", "trusted-devices", "ai-search", "employee-feedback", "team",
    "sign",  # pt.346 one-tap PO e-sign landing page (token link), not a module
}

CATEGORY_ORDER = [
    "Administration", "HR Management", "Assessment & Forms",
    "Incentives", "Support", "Sales", "Operations", "Other",
]

# pt.275 — Auto-filing of newly discovered modules. Each rule maps a keyword
# pattern (tested against key + label + route) to (portal-nav category, RBAC
# registry category). Order matters: the first match wins, so the specific
# business words come before the generic "admin/config" catch-all.
_CATEGORY_RULES = [
    (r"procure|requisition|supplier|purchase|grn|goods[- ]receipt|invoice|inventory", "Procurement", "Operations"),
    (r"security|login|session|trusted|device|lock|impersonat", "Admin", "Administration"),
    (r"payroll|salary|payslip|advance|wps|loan", "Payroll", "HR Management"),
    (r"attendance|shift|roster|holiday|leave|biotime|check-?in|face|weekly[- ]off", "Attendance", "HR Management"),
    (r"ticket|helpdesk|sla", "Helpdesk", "Support"),
    (r"incentive|pool|exemption", "Incentives", "Incentives"),
    (r"crm|walk|customer|salesperson|sales|stock|target|scrap|leaderboard|erp|jewelstep", "Sales", "Sales"),
    (r"sop|task|compliance|workflow|incident|celebration", "Operations", "Operations"),
    (r"form|assessment|appraisal|quarterly|response|review|score|ranking|position|performance", "Performance", "Assessment & Forms"),
    (r"employee|staff|team|hr\b|hr[-_]|people|user|profile|probation|visa|feedback|branch|department|onboard", "People", "HR Management"),
    (r"upload|export|download|migration|backup|remap|categor|master", "Data", "Administration"),
    (r"email|notification|alert|scheduler|schedule|report|analytics|digest", "Admin", "Administration"),
    (r"api|integration|config|docs|setting|permission|rbac|role|password|admin|module|audit", "Admin", "Administration"),
]


def infer_category(key: str, label: str = "", route: str = "", vocab: str = "portal") -> str:
    """Best-effort category for a module the code did not curate. `vocab` picks
    the vocabulary: 'portal' (Portal Access / CMD_MODULES cats) or 'rbac'
    (Permission Center CATEGORY_ORDER). Falls back to 'Other'."""
    hay = " ".join(str(x or "") for x in (key, label, route)).lower()
    for pat, portal_cat, rbac_cat in _CATEGORY_RULES:
        if re.search(pat, hay):
            return portal_cat if vocab == "portal" else rbac_cat
    return "Other"

_COLLECTION = "module_registry"
_cache: Dict = {"ts": 0.0, "data": None}
_CACHE_TTL = 60  # seconds


def _route_basename(route: str) -> str:
    if not route:
        return ""
    r = route.split(":")[-1].strip().strip("/")
    r = r.split("/")[-1]
    return r.lower()


def _base_known_tokens() -> set:
    tokens = set()
    for m in BASE_MODULES:
        tokens.add(m["key"].lower())
        tokens.add(m["rbac"].lower())
        if m.get("mobile_key"):
            tokens.add(str(m["mobile_key"]).lower().replace("-", "_"))
        rb = _route_basename(m.get("route", ""))
        if rb:
            tokens.add(rb)
    return tokens


def _derive_key(filename: str) -> str:
    name = re.sub(r"\.(tsx|jsx|ts|js)$", "", filename)
    name = re.sub(r"-hub$", "", name)
    return name.replace("-", "_").lower()


def _prettify(key: str) -> str:
    return key.replace("_", " ").title()


def scan_frontend_modules() -> List[Dict]:
    """Scan the frontend app folder for module route files not already covered
    by the base registry. Returns a list of newly-discovered module dicts.
    Silent no-op when the frontend folder isn't present (production backend)."""
    if not os.path.isdir(FRONTEND_APP_DIR):
        return []

    known = _base_known_tokens()
    scan_dirs = [
        FRONTEND_APP_DIR,
        os.path.join(FRONTEND_APP_DIR, "modules"),
        os.path.join(FRONTEND_APP_DIR, "(tabs)"),
    ]
    discovered: Dict[str, Dict] = {}
    for d in scan_dirs:
        if not os.path.isdir(d):
            continue
        try:
            entries = os.listdir(d)
        except OSError:
            continue
        for fn in entries:
            if not fn.endswith((".tsx", ".jsx")):
                continue
            base_no_ext = re.sub(r"\.(tsx|jsx)$", "", fn)
            if base_no_ext in INFRA_IGNORE:
                continue
            key = _derive_key(fn)
            if not key or key in known or key in discovered:
                continue
            discovered[key] = {
                "key": key,
                "rbac": key,
                "label": _prettify(key),
                "actions": DEFAULT_ACTIONS,
                "icon": "cube",
                "route": f"/{base_no_ext}",
                "category": infer_category(key, _prettify(key), base_no_ext, vocab="rbac"),
                "discovered": True,
            }
    return list(discovered.values())


MOBILE_HOME_FILE = os.environ.get("MOBILE_HOME_FILE", os.path.join(FRONTEND_APP_DIR, "(tabs)", "index.tsx"))
_TILE_RE = re.compile(r"key:\s*'([a-z0-9-]+)'.*?title:\s*'([^']*)'.*?route:\s*(?:'([^']*)'|null).*?roles:\s*\[([^\]]*)\]", re.S)


# Sales-dashboard sub-tiles are sub-features of `sales_dashboard` (Permission Center sub-rows), not modules of their own.
SUB_FEATURE_KEYS = {"sales_turnover", "branch_performance", "branch_compare", "top_salespeople", "sales_targets", "performance_review", "incentive_audit",
                    "sales-turnover", "branch-performance", "branch-compare", "top-salespeople", "sales-targets", "performance-review", "incentive-audit"}


def scan_mobile_tiles(known_keys: set) -> List[Dict]:
    """pt.398 — auto-register every Home tile (PLATFORM_MODULES in app/(tabs)/index.tsx) the curated base does not know,
    carrying its title, route and role list (→ code-default "view"). Silent no-op where the frontend isn't present."""
    if not os.path.isfile(MOBILE_HOME_FILE):
        return []
    try:
        with open(MOBILE_HOME_FILE, "r", encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return []
    start = src.find("const PLATFORM_MODULES")
    end = src.find("];", start)
    if start < 0 or end < 0:
        return []
    out: List[Dict] = []
    for key, title, route, roles in _TILE_RE.findall(src[start:end]):
        rbac = key.replace("-", "_")
        if key in known_keys or rbac in known_keys or key in SUB_FEATURE_KEYS:
            continue
        role_list = [r.strip().strip("'\"") for r in roles.split(",") if r.strip()]
        title = (re.split(r"\s+[—(]", title)[0].strip() or title)
        out.append({"key": rbac, "rbac": rbac, "label": title, "actions": ["view", "export"], "icon": "cube", "route": route or "",
                    "category": infer_category(rbac, title, route or "", vocab="rbac"), "mobile_key": key, "default_roles": role_list, "discovered": True})
    return out


def registry_role_defaults(modules: List[Dict]) -> Dict[str, Dict[str, List[str]]]:
    """{role: {rbac_key: [actions]}} derived from each module's `default_roles` — the code-default layer for modules that
    DEFAULT_RBAC_PERMISSIONS never listed. "view" (+ "export" when the module offers it); superadmin gets every action."""
    from helpers.permissions import SYSTEM_ROLES
    out: Dict[str, Dict[str, List[str]]] = {r: {} for r in SYSTEM_ROLES}
    for m in modules:
        roles = m.get("default_roles") or []
        acts = list(m.get("default_actions") or (["view"] + (["export"] if "export" in (m.get("actions") or []) else [])))
        for r in SYSTEM_ROLES:
            if r == "superadmin":
                out[r][m["rbac"]] = list(m.get("actions") or ["view"])
            elif "all" in roles or r in roles:
                out[r][m["rbac"]] = list(acts)
    return out


async def role_defaults_with_registry(role: str) -> Dict[str, List[str]]:
    """DEFAULT_RBAC_PERMISSIONS[role] + registry-derived defaults for keys the hard-coded table does not know."""
    from helpers.permissions import DEFAULT_RBAC_PERMISSIONS
    role = (role or "employee").strip().lower()
    base = {k: list(v) for k, v in DEFAULT_RBAC_PERMISSIONS.get(role, {}).items()}
    derived = registry_role_defaults(await get_module_registry()).get(role, {})
    for k, v in derived.items():
        base.setdefault(k, v)
    return base


# Permission Center sub-rows (mirror of UPC_SUB_MODULE_MAP in static/js/unified-permissions.js) — part of a locked snapshot.
SUB_MODULE_KEYS = set(SUB_FEATURE_KEYS) | {
    "sop_library", "sop_daily", "sop_generate",
    "helpdesk_my_tickets", "helpdesk_pending", "helpdesk_it_queue", "helpdesk_all",
    "task_my_tasks", "task_assign", "task_all",
    "hr_employee_directory", "hr_departments", "hr_create_employee", "hr_forms",
    "reports_store_ranking", "reports_consolidated", "reports_hr_completed", "reports_task_compliance",
    "appraisals_self", "appraisals_manager", "appraisals_director",
}


async def lockable_keys() -> set:
    """Every RBAC key an admin can tick in the Permission Center: registry modules + their sub-rows."""
    keys = {m["rbac"] for m in await get_module_registry()}
    return keys | {k for k in SUB_MODULE_KEYS if "-" not in k}


async def override_permissions(override: Optional[Dict]) -> Dict[str, List[str]]:
    """pt.399 — the per-user override as it must be applied. A LOCKED override ("Lock to ticked only") is a complete
    snapshot: every lockable key it does not list — including modules registered later — counts as explicitly revoked."""
    if not override or not isinstance(override.get("permissions"), dict):
        return {}
    perms = {k: list(v) for k, v in override["permissions"].items()}
    if override.get("locked"):
        for k in await lockable_keys():
            perms.setdefault(k, [])
    return perms


def all_module_keys(modules: List[Dict]) -> List[str]:
    """Every key the mobile Home / tabs may look up: registry key, rbac key and mobile tile key."""
    keys: List[str] = []
    for m in modules:
        for k in (m.get("key"), m.get("rbac"), m.get("mobile_key")):
            if k and k not in keys:
                keys.append(k)
    return keys


async def _load_persisted() -> List[Dict]:
    try:
        rows = await db[_COLLECTION].find({}, {"_id": 0}).to_list(500)
        return rows or []
    except Exception:
        return []


async def _persist(modules: List[Dict]) -> None:
    for m in modules:
        try:
            await db[_COLLECTION].update_one(
                {"key": m["key"]},
                {"$set": {**m, "discovered": True}},
                upsert=True,
            )
        except Exception:
            pass


async def get_module_registry(force_scan: bool = False) -> List[Dict]:
    """Merged registry: BASE (authoritative) + persisted discovered + a fresh
    filesystem scan (when the frontend folder is reachable). Cached for a
    short TTL; pass force_scan=True to bypass and re-scan/persist."""
    now = time.time()
    if not force_scan and _cache["data"] is not None and (now - _cache["ts"]) < _CACHE_TTL:
        return _cache["data"]

    result: List[Dict] = [dict(m) for m in BASE_MODULES]
    seen = {m["key"].lower() for m in result} | {m["rbac"].lower() for m in result}

    # persisted discovered (rows filed under "Other" before pt.275 are re-filed once)
    for m in await _load_persisted():
        k = str(m.get("key", "")).lower()
        if k and k not in seen:
            if (m.get("category") or "Other") == "Other":
                cat = infer_category(m.get("key"), m.get("label"), m.get("route"), vocab="rbac")
                if cat != "Other":
                    m["category"] = cat
                    try:
                        await db[_COLLECTION].update_one({"key": m["key"]}, {"$set": {"category": cat}})
                    except Exception:
                        pass
            result.append(m)
            seen.add(k)

    # fresh scan (dev/preview) → persist new finds so prod picks them up
    if force_scan or os.path.isdir(FRONTEND_APP_DIR):
        fresh = [m for m in scan_frontend_modules() if m["key"].lower() not in seen]
        known_tiles = seen | {str(m.get("mobile_key") or "").lower() for m in result}
        fresh += [m for m in scan_mobile_tiles(known_tiles) if m["key"].lower() not in seen]
        if fresh:
            await _persist(fresh)
            for m in fresh:
                result.append(m)
                seen.add(m["key"].lower())

    _cache["data"] = result
    _cache["ts"] = now
    return result


def group_by_category(modules: List[Dict]) -> List[Dict]:
    """Shape the flat registry into the grouped structure the mobile
    Roles & Permissions screen expects: [{category, modules:[...]}]."""
    buckets: Dict[str, List[Dict]] = {}
    for m in modules:
        cat = m.get("category") or "Other"
        buckets.setdefault(cat, []).append(m)
    ordered: List[Dict] = []
    for cat in CATEGORY_ORDER:
        if cat in buckets:
            ordered.append({"category": cat, "modules": buckets.pop(cat)})
    for cat, mods in buckets.items():  # any custom categories last
        ordered.append({"category": cat, "modules": mods})
    return ordered


# ============ Portal-nav modules (admin portal left-nav) =====================
# The vanilla-JS admin portal keeps its own nav registry (CMD_MODULES in
# portal.html). We scan it so the "Portal Access" screen auto-surfaces any
# nav module added to the portal, with no manual backend whitelist edit.
# pt.397 — resolve relative to this package (same way routes/portal.py serves it) so the scan also works when the
# deployment does not live at /app/backend; the hard-coded path silently returned [] in production and the
# Portal Access picker then showed only the curated whitelist (no Scheme Customers, "Crm Admin" with no category).
PORTAL_HTML_PATH = os.environ.get("PORTAL_HTML_PATH") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "portal.html")
_portal_cache: Dict = {"ts": 0.0, "data": None}


def scan_portal_modules() -> List[Dict]:
    """Discover portal nav modules from portal.html. Sources (deduped, CMD wins
    on metadata): (1) command-palette CMD_MODULES array, AND (2) the LEFT-NAV
    itself — renderSidebar's `_add('key','Label')`, `_addRoot('key','Label')`
    and `_addGroup` sub-items `{key:'k',label:'l'}`. Scanning the sidebar means
    ANY module added to the nav auto-surfaces in Portal Access (and becomes
    grantable) with zero backend/whitelist edits — the previous CMD-only scan
    silently dropped sidebar-only modules (e.g. security-log).
    Returns [{key,label,category}]. Cached briefly; silent [] if unreadable."""
    now = time.time()
    if _portal_cache["data"] is not None and (now - _portal_cache["ts"]) < _CACHE_TTL:
        return _portal_cache["data"]
    out: Dict[str, Dict] = {}

    def _clean_label(s: str) -> str:
        s = re.sub(r"<[^>]+>", "", s or "")          # strip inline badge HTML
        return re.sub(r"\s+", " ", s).strip()

    def _put(key: str, label: str, cat: str) -> None:
        if key and key not in out:
            clean = _clean_label(label) or _prettify(key.replace("-", "_"))
            if not cat or cat == "Other":
                cat = infer_category(key, clean, "", vocab="portal")
            out[key] = {"key": key, "label": clean, "category": cat or "Other"}
    try:
        if os.path.isfile(PORTAL_HTML_PATH):
            with open(PORTAL_HTML_PATH, "r", encoding="utf-8") as f:
                text = f.read()
            # 1) Command-palette registry (carries real categories) — wins on meta.
            block = re.search(r"const\s+CMD_MODULES\s*=\s*\[(.*?)\];", text, re.S)
            if block:
                for m in re.finditer(
                    r"key:\s*'([^']+)'\s*,\s*label:\s*'([^']*)'(?:\s*,\s*cat:\s*'([^']*)')?",
                    block.group(1),
                ):
                    _put(m.group(1), m.group(2), m.group(3) or "Other")
            # 2) Left-nav sub-menu items: the GROUP label (e.g. "Attendance Settings",
            #    "Payroll") is the best category hint for its {key,label} children.
            for g in re.finditer(r"_addGroup\(\s*'[^']+'\s*,\s*'([^']*)'\s*,\s*\[(.*?)\]\s*\)", text, re.S):
                gcat = infer_category("", g.group(1), "", vocab="portal")
                for m in re.finditer(r"\{\s*key:\s*'([^']+)'\s*,\s*label:\s*'([^']*)'\s*\}", g.group(2)):
                    _put(m.group(1), m.group(2), gcat)
            # 3) Left-nav leaf/root items: _add('key','Label'..) / _addRoot('key','Label')
            for m in re.finditer(r"_add(?:Root)?\(\s*'([^']+)'\s*,\s*'([^']*)'", text):
                _put(m.group(1), m.group(2), "Other")
            # 4) Any remaining { key:'k', label:'l' } literals
            for m in re.finditer(r"\{\s*key:\s*'([^']+)'\s*,\s*label:\s*'([^']*)'\s*\}", text):
                _put(m.group(1), m.group(2), "Other")
    except Exception:
        out = {}
    result = list(out.values())
    _portal_cache["data"] = result
    _portal_cache["ts"] = now
    return result


def get_portal_module_keys(base: Optional[set] = None) -> List[str]:
    """Sorted union of the curated base portal whitelist + discovered nav keys."""
    keys = set(base or set())
    for m in scan_portal_modules():
        keys.add(m["key"])
    return sorted(keys)


def get_portal_modules_meta(all_keys: List[str]) -> List[Dict]:
    """Complete {key,label,category} metadata for every portal module key.
    Uses portal.html CMD_MODULES where available, else a title-cased label +
    'Other' category — so meta is always a superset of all_modules (no blanks
    for whitelist keys that aren't in the command-palette registry)."""
    scanned = {m["key"]: m for m in scan_portal_modules()}
    out: List[Dict] = []
    for k in all_keys:
        if k in scanned:
            out.append(scanned[k])
        else:
            out.append({"key": k, "label": _prettify(k.replace("-", "_")), "category": "Other"})
    return out
