"""pt.400 — Per-user built-in access rules as ONE RBAC layer.

Order everywhere (Permission Center `/user-rbac`, `/my-modules`, `verify_permission`, module APIs):
    role defaults (code + registry) → saved role matrix → THESE data-driven rules → explicit per-user override.
So what the Permission Center shows for a person is exactly what the app and the APIs apply, and an admin's explicit tick /
untick (or a locked override) always wins over a built-in rule.
"""
from typing import Dict, List, Optional

from helpers.privacy import can_compare_branches

MGMT_FOLLOWUP_ROLES = {"hr", "coo", "chairman", "md", "director", "zonal_director", "cluster_director", "manager", "admin", "ceo"}


def _keep_or_view(base: Dict[str, List[str]], key: str) -> List[str]:
    cur = base.get(key) or []
    return list(cur) if cur else ["view"]


async def _escalation_board(user: dict) -> bool:
    from routes.ticket_escalation import board_access
    return await board_access(user)


async def _approval_speed(user: dict) -> bool:
    from routes.ticket_approval_speed import scope_for
    return bool(await scope_for(user))


async def _mistakes_report(user: dict) -> bool:
    from database import db
    if await _approval_speed(user):
        return True
    return bool(await db.users.find_one({"manager_id": str(user.get("employee_id") or ""), "is_active": {"$ne": False}}, {"_id": 1}))


# pt.628 — the helpdesk boards: who had each one before it became a Permission Center line. These rules only ADD — a tick
# on a role or a person gives the board to others, an untick on the person takes it away.
BOARD_RULES = {"escalation_board": _escalation_board, "mistakes_report": _mistakes_report, "approval_speed": _approval_speed}


async def data_driven_rbac(user: dict, base: Dict[str, List[str]]) -> Dict[str, List[str]]:
    """Returns {rbac_key: actions} to overlay on `base` (role defaults + saved role matrix) for this user."""
    out: Dict[str, List[str]] = {}
    role = (user.get("role") or "employee").lower()
    eid = str(user.get("employee_id") or "")
    dept = str(user.get("department") or "").upper()

    # Procurement: management, procurement / finance / budget / operations / issue teams, Category Heads, Store Heads
    try:
        from routes.procurement import has_module_access as _proc_access
        out["procurement"] = _keep_or_view(base, "procurement") if await _proc_access(user) else []
    except Exception:  # noqa: BLE001
        pass
    # IT Assets register: IT team, admins, management (everyone still sees "My Assets" on Home)
    try:
        from routes.assets import _caps as _asset_caps
        out["assets"] = _keep_or_view(base, "assets") if _asset_caps(user)["view_all"] else []
    except Exception:  # noqa: BLE001
        pass
    # WhatsApp delivery board: pt.516 — 007 + SuperAdmin only
    out["whatsapp_delivery"] = _keep_or_view(base, "whatsapp_delivery") if (role == "superadmin" or eid == "007") else []
    # Compare Branches is an allow-list (007, 107, Chairman, SuperAdmin) — can only take away
    if not can_compare_branches(user):
        out["branch_compare"] = []
    # Scheme follow-up desk: store / HO management always (scoped to their stores)
    if role in MGMT_FOLLOWUP_ROLES or user.get("is_admin"):
        out["scheme_followup"] = _keep_or_view(base, "scheme_followup")
    # pt.418 — Duty Roster tile: whoever may plan (Settings / Portal Access → Duty Roster), approve (Store Director) or oversee (HR / owner)
    try:
        from routes.duty_roster import role_of as _dr_role
        dr = await _dr_role(eid)
        out["duty_roster"] = (list(base.get("duty_roster") or []) or ["view", "add", "update", "approve"]) if (dr["can_plan"] or dr["approver_stores"] or dr["view_all"]) else []
    except Exception:  # noqa: BLE001
        pass
    for key, rule in BOARD_RULES.items():
        try:
            if await rule(user):
                out[key] = _keep_or_view(base, key)
        except Exception:  # noqa: BLE001
            pass
    return out


async def apply_data_driven(user: dict, base: Dict[str, List[str]], explicit: Optional[set] = None) -> Dict[str, List[str]]:
    """base + data-driven rules, skipping keys the per-user override sets explicitly."""
    merged = dict(base)
    for k, v in (await data_driven_rbac(user, base)).items():
        if explicit and k in explicit:
            continue
        merged[k] = v
    return merged
