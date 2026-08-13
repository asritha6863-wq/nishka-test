"""Shared Own / Store / All data-scoping for CRM, Helpdesk (tickets) and Tasks.

Owner policy (2026-06):
 - A sales executive (role `employee`) sees ONLY the records they own
   (created / raised / assigned to them).
 - A director / cluster / zonal director sees their STORE(S).
 - COO (007), Manager, all leadership (md/chairman) + HR, and anyone marked
   as "CRM team" (a `view_all` permission tick or a `crm_view_all` user flag)
   see ALL records across every store.

`resolve_module_scope` returns a tuple `(scope, branches)`:
   ("all",    None)      → no filtering (sees everything)
   ("branch", ["KARAMA"])→ only these normalized branches
   ("own",    None)      → only their own records (route decides the field(s))
"""
from typing import Optional, Tuple, List

from database import db
from helpers.branch_scope import get_user_allowed_branches, branch_match_regex
from helpers.permissions import DEFAULT_RBAC_PERMISSIONS

# 007 (COO) + Manager + leadership + HR always see everything (owner-stated).
ALL_ACCESS_ROLES = {"superadmin", "coo", "md", "chairman", "ceo", "hr", "manager"}
# Store-scoped roles.
BRANCH_SCOPE_ROLES = {"director", "cluster_director", "zonal_director"}


async def _effective_actions(employee_id: str, role: str, module: str) -> list:
    """Effective RBAC actions for a user on one module = role defaults →
    saved role perms → per-user override (last wins)."""
    actions = list((DEFAULT_RBAC_PERMISSIONS.get(role, {}) or {}).get(module, []) or [])

    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0, "permissions": 1})
    if saved and isinstance(saved.get("permissions"), dict):
        mod = saved["permissions"].get(module)
        if isinstance(mod, dict):
            actions = [k for k, v in mod.items() if v]
        elif isinstance(mod, list):
            actions = list(mod)

    ov = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0, "permissions": 1})
    if ov and isinstance(ov.get("permissions"), dict):
        mod = ov["permissions"].get(module)
        if isinstance(mod, list):
            actions = list(mod)
        elif isinstance(mod, dict):
            actions = [k for k, v in mod.items() if v]
    return actions


async def resolve_module_scope(
    db_unused, employee_id: Optional[str], module: str = "crm"
) -> Tuple[str, Optional[List[str]]]:
    """Resolve the Own / Store / All scope for a user on a module.

    `module` is the RBAC key used to look up the "view_all" tick (crm /
    task_management / helpdesk) — the same set of people who can view all CRM
    can be granted view-all on tasks/helpdesk independently.
    """
    if not employee_id:
        return ("all", None)  # legacy / no id → global (back-compat)

    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "crm_view_all": 1, "can_view_all_branches": 1, "crm_branches": 1},
    )
    if not user:
        return ("own", None)

    role = (user.get("role") or "").lower()

    # "View all" — a CRM-only per-user flag (crm_view_all), the global
    # can_view_all_branches flag, OR the module's `view_all` RBAC action.
    view_all = bool(user.get("can_view_all_branches"))
    if module == "crm" and bool(user.get("crm_view_all")):
        view_all = True
    if not view_all:
        acts = await _effective_actions(employee_id, role, module)
        view_all = "view_all" in acts

    if role in ALL_ACCESS_ROLES or view_all:
        # pt.129 — Managers are STORE-scoped for CRM (see only their branch's
        # leads), though they stay all-access for tasks/helpdesk. A manager
        # explicitly granted view_all still sees everything.
        if not (module == "crm" and role == "manager" and not view_all):
            return ("all", None)

    # pt.142 — per-user CRM store assignment: any user (even a plain employee)
    # can be scoped to specific store(s) for the CRM module via `crm_branches`
    # (set in the Permission Center) — WITHOUT changing their global role.
    if module == "crm" and not view_all:
        cb = user.get("crm_branches") or []
        if cb:
            from helpers.branch_scope import normalize_branch
            norm = [normalize_branch(b) for b in cb if b]
            return ("branch", [b for b in norm if b])

    if role in BRANCH_SCOPE_ROLES or (module == "crm" and role == "manager"):
        branches = await get_user_allowed_branches(db, employee_id)
        if branches is None:
            return ("all", None)
        return ("branch", branches)

    return ("own", None)


def build_scope_filter(scope, branches, employee_id, own_fields, branch_field="branch"):
    """Build a Mongo condition for a resolved scope, or None for 'all'.

    `own_fields` = the ownership field(s) for THIS module, e.g.
    ["created_by"] (CRM contacts), ["created_by", "assigned_to"] (CRM leads),
    ["raised_by", "assigned_to"] (tickets), ["assigned_by", "assigned_to"] (tasks).
    `branch_field` = the branch field name on the collection (CRM/tickets use
    "branch", tasks use "branch_id").
    """
    if scope == "all":
        return None
    if scope == "branch":
        bl = branches or []
        if not bl:
            return {branch_field: "__NO_ACCESS__"}
        return {"$or": [{branch_field: branch_match_regex(b)} for b in bl]}
    # own
    fields = own_fields or ["created_by"]
    if len(fields) == 1:
        return {fields[0]: employee_id}
    return {"$or": [{f: employee_id} for f in fields]}
