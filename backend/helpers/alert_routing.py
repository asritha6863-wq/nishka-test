"""pt.291 — one place that decides WHO receives store / company-wide alerts.

Store alerts (rush, unattended walk-ins, daily walk-in summary, target gap,
unassigned staff, GP anomalies) → ONLY that store's Director + Manager as set in
Branch Management (db.masters, master_type=branch). Company-wide alerts and
digests → Chairman 001 · MD 002 · 007. Nothing fans out by role any more.
"""
from typing import Dict, Iterable, Optional, Set

from database import db
from helpers.branch_scope import normalize_branch

COMPANY_WIDE_IDS = ("001", "002", "007")
GLOBAL_ALERT_ROLES = {"coo", "md", "chairman", "superadmin", "hr", "ceo"}
DIRECTOR_KEYS = {"director", "cluster_director", "zonal_director", "store_director"}
MANAGER_KEYS = {"manager", "store_manager"}


_LEADERS_TTL = 30.0
_leaders_cache: dict = {"at": 0.0, "val": None}


async def branch_leaders() -> Dict[str, dict]:
    """{CANONICAL_BRANCH: {director, manager}} from Branch Management (active stores only). 30 s cache."""
    import time
    if _leaders_cache["val"] is not None and time.monotonic() - _leaders_cache["at"] < _LEADERS_TTL:
        return dict(_leaders_cache["val"])
    out: Dict[str, dict] = {}
    async for b in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = b.get("metadata") or {}
        if meta.get("is_active") is False:
            continue
        canon = normalize_branch(b.get("value") or meta.get("branch_id") or "")
        if canon:
            out[canon] = {"director": str(meta.get("director_id") or "") or None,
                          "manager": str(meta.get("manager_id") or "") or None}
    _leaders_cache.update(at=time.monotonic(), val=dict(out))
    return out


async def active_ids(ids: Iterable[Optional[str]]) -> Set[str]:
    want = {str(i) for i in ids if i}
    if not want:
        return set()
    return {u["employee_id"] async for u in db.users.find(
        {"employee_id": {"$in": list(want)}, "is_active": {"$ne": False}, "status": {"$ne": "inactive"}},
        {"_id": 0, "employee_id": 1})}


async def store_team_ids(branch: str, roles: Iterable[str] = ("manager", "director")) -> Set[str]:
    lead = (await branch_leaders()).get(normalize_branch(branch)) or {}
    want = set()
    for r in roles or []:
        r = (r or "").lower()
        if r in MANAGER_KEYS:
            want.add(lead.get("manager"))
        elif r in DIRECTOR_KEYS:
            want.add(lead.get("director"))
    return await active_ids(want)


async def company_wide_ids() -> Set[str]:
    return await active_ids(COMPANY_WIDE_IDS)


async def resolve_alert_recipients(branch: Optional[str], roles: Iterable[str]) -> Set[str]:
    """Roles → employee ids: global roles collapse to the company-wide trio, store roles to the store team."""
    roles = [(r or "").lower() for r in (roles or [])]
    ids: Set[str] = set()
    if any(r in GLOBAL_ALERT_ROLES for r in roles):
        ids |= await company_wide_ids()
    if branch:
        ids |= await store_team_ids(branch, roles)
    return ids


async def stores_led_by(employee_id: str) -> Set[str]:
    """Canonical STORES where this person is the Branch-Management Director or Manager (HO excluded)."""
    eid = str(employee_id or "")
    return {b for b, l in (await branch_leaders()).items()
            if eid and b != "HO" and eid in (l.get("director"), l.get("manager"))}
