"""pt.646 — 'Add someone from my store' on Set Targets. A store's manager / director can put a person of their OWN store who is
hidden by the job-title rule (cashier, trainee …) on the target list, and take them off again. It is the same switch as HR's
'Always include in Sales Targets' in Employees, so the person then shows on every target screen with the 'not a selling role'
note. Directors / management, people HR excluded and the manager himself stay HR-only. Every change is logged and HR is told."""
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.audit import log_audit
from helpers.branch_scope import get_user_allowed_branches, normalize_branch
from helpers.session_auth import current_actor
from .core import MANAGEMENT_ROLES, _is_sales_target_eligible, roster_override_reason, router

logger = logging.getLogger(__name__)
SETTERS = {"director", "cluster_director", "zonal_director", "manager", "coo", "chairman", "md", "superadmin", "hr"}   # the people who set salesperson targets
HEAD_OFFICE = {"HO", "HEAD OFFICE", "HEADOFFICE"}
PROJ = {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1, "section": 1, "branch": 1, "branch_id": 1, "role": 1, "is_active": 1,
        "always_include_in_targets": 1, "exclude_from_targets": 1, "always_include_set_by": 1, "is_test_account": 1}


class IncludeIn(BaseModel):
    include: bool


async def _me(request: Request) -> tuple:
    """(the signed-in person as the database has them now, the stores they may set targets for — None = every store)."""
    eid = str(current_actor(request).get("employee_id") or "")
    me = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_test_account": 1}) if eid else None
    if not me:
        raise HTTPException(status_code=401, detail="Sign in again")
    if (me.get("role") or "").lower() not in SETTERS:
        raise HTTPException(status_code=403, detail="Only the people who set sales targets can change who is on the target list")
    return me, await get_user_allowed_branches(db, eid)


def _store(u: dict) -> str:
    return str(u.get("branch_id") or u.get("branch") or "").strip().upper()


def _in_my_stores(u: dict, allowed: Optional[list], me: Optional[dict] = None) -> bool:
    b = _store(u)
    if u.get("is_test_account") and not (me or {}).get("is_test_account"):   # QA test accounts are never offered to real managers
        return False
    return bool(b) and b not in HEAD_OFFICE and (allowed is None or normalize_branch(b) in allowed)


def _by_title(u: dict) -> bool:
    """On the target list by the job-title rule alone (no 'Always include')."""
    return _is_sales_target_eligible({**u, "always_include_in_targets": False})


def _cannot(me: dict, u: dict) -> Optional[str]:
    """Why this person's place on the list cannot be changed from Set Targets (None = it can)."""
    if str(u.get("employee_id")) == str(me.get("employee_id")):
        return "You cannot add yourself — ask HR"
    role, desig = (u.get("role") or "").lower(), (u.get("designation") or "").upper()
    if role in MANAGEMENT_ROLES or "director" in role or "DIRECTOR" in desig:
        return "Directors and management are added by HR only (Employees → Edit)"
    if u.get("exclude_from_targets") is True:
        return "HR ticked “Exclude from Sales Targets” — only HR can change that"
    return None


def _row(me: dict, u: dict) -> dict:
    return {"employee_id": str(u.get("employee_id") or ""), "name": u.get("name") or "", "designation": u.get("designation") or "", "department": u.get("department") or "",
            "branch": _store(u), "reason": roster_override_reason({**u, "always_include_in_targets": True}) or "Not a selling role",
            "on_list": u.get("always_include_in_targets") is True, "cannot": _cannot(me, u), "added_by": u.get("always_include_set_by")}


@router.get("/targets/hidden-staff")
async def hidden_store_staff(request: Request):
    """People posted in the caller's stores who are not on the target list by their job title — and whether they were added by hand."""
    me, allowed = await _me(request)
    rows = [_row(me, u) async for u in db.users.find({"is_active": {"$ne": False}}, PROJ) if _in_my_stores(u, allowed, me) and not _by_title(u)]
    rows.sort(key=lambda r: (r["branch"], r["name"]))
    return {"staff": rows, "stores": sorted(allowed) if allowed is not None else None}


@router.post("/targets/hidden-staff/{employee_id}")
async def set_on_target_list(employee_id: str, body: IncludeIn, request: Request):
    me, allowed = await _me(request)
    u = await db.users.find_one({"employee_id": employee_id, "is_active": {"$ne": False}}, PROJ)
    if not u or not _in_my_stores(u, allowed, me):
        raise HTTPException(status_code=404, detail="No such person in your stores")
    if _by_title(u):
        raise HTTPException(status_code=400, detail=f"{u.get('name')} is on the target list by their job title already")
    why_not = _cannot(me, u)
    if why_not:
        raise HTTPException(status_code=403, detail=why_not)
    if (u.get("always_include_in_targets") is True) != body.include:
        now = datetime.now(timezone.utc).isoformat()
        by = {"employee_id": me["employee_id"], "name": me.get("name") or "", "role": me.get("role") or "", "at": now, "via": "set_targets"}
        await db.users.update_one({"employee_id": employee_id}, {"$set": {"always_include_in_targets": body.include, "always_include_set_by": by if body.include else None, "updated_at": now}})
        await log_audit(employee_id=me["employee_id"], action="always_include_in_targets_changed",
                        details=f"{u.get('name')} ({employee_id}): Always include in Sales Targets → {'ON' if body.include else 'OFF'} — from Set Targets by {me.get('name')} ({me.get('role')}), store {_store(u)}")
        u = {**u, "always_include_in_targets": body.include, "always_include_set_by": by if body.include else None}
        if body.include and not u.get("is_test_account"):
            try:   # HR hears about every hand-added person (same alert as the tick in Employees)
                from helpers.roster_sanity import alert_roster_override
                await alert_roster_override(u, me, roster_override_reason(u) or "not a selling role")
            except Exception as e:  # noqa: BLE001
                logger.warning("[roster-add] HR alert failed for %s: %s", employee_id, e)
    return _row(me, u)
