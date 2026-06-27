"""
Incentive Pool Distribution (v213.237, 27/06/2026).

Each eligible salesperson's GROSS incentive splits 3 ways (all configurable):
  • split_direct_pct      -> paid directly to the salesperson (their app)
  • split_store_pool_pct  -> that store's support pool (Managers / Senior Sales
                             Managers / Cashiers / Guest Relations) — store-wise
  • split_ho_pool_pct     -> company-wide Head-Office pool

This module stores ONLY the configuration (the split %s live on the active
incentive setting; the recipient lists + their %s live in
`incentive_pool_distribution`). The monthly pool computation/payout is a
separate step (built next).

Recipient %s use the "enter % for some, split the remainder equally" rule:
recipients with an explicit pct keep it; the rest share (100 - sum_explicit)
equally.
"""
from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, Dict, List
from datetime import datetime, timezone
import logging

from database import db
from helpers.branch_scope import normalize_branch

router = APIRouter(prefix="/api/incentive-pool", tags=["Incentive Pool"])
logger = logging.getLogger(__name__)

ALLOWED_ROLES = {"superadmin", "hr"}
DIST_COLLECTION = "incentive_pool_distribution"
DIST_ID = "global"

# Designation keywords that qualify someone for the STORE support pool.
STORE_SUPPORT_KEYWORDS = ["MANAGER", "CASHIER", "GUEST RELATION"]
HO_BRANCH_KEYS = {"HO", "HEAD OFFICE"}

DEFAULT_SPLIT = {"split_direct_pct": 75.0, "split_store_pool_pct": 20.0, "split_ho_pool_pct": 5.0}


async def _verify(employee_id: str):
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in ALLOWED_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. SuperAdmin or HR role required.")
    return u


def _is_store_support(designation: str) -> bool:
    d = (designation or "").upper()
    return any(k in d for k in STORE_SUPPORT_KEYWORDS)


async def _active_store_branches() -> List[str]:
    """Canonical names of active branches, excluding Head Office."""
    out = []
    async for b in db.branches.find({}):
        name = b.get("name")
        status = (b.get("status") or "active").lower()
        if not name or status == "inactive":
            continue
        canon = normalize_branch(name)
        if canon and canon.upper() not in HO_BRANCH_KEYS and canon not in out:
            out.append(canon)
    return sorted(out)


async def _candidates():
    """All active store staff grouped by canonical branch (with a `suggested`
    flag for likely support roles) + all active Head-Office staff."""
    store_branches = await _active_store_branches()
    store: Dict[str, list] = {b: [] for b in store_branches}
    ho: list = []
    async for u in db.users.find(
        {"status": {"$ne": "inactive"}},
        {"employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "role": 1},
    ):
        canon = normalize_branch(u.get("branch_id") or "")
        desig = u.get("designation") or ""
        person = {
            "employee_id": u.get("employee_id"),
            "name": u.get("name"),
            "designation": desig,
            "suggested": _is_store_support(desig),
        }
        if canon and canon.upper() in HO_BRANCH_KEYS:
            ho.append(person)
        elif canon in store:
            store[canon].append(person)
    # suggested support staff first, then the rest — both alphabetical
    for b in store:
        store[b].sort(key=lambda p: (not p["suggested"], p["name"] or ""))
    ho.sort(key=lambda p: (p["name"] or ""))
    return store, ho


@router.get("/config")
async def get_pool_config(employee_id: str = Query(...)):
    await _verify(employee_id)

    setting = await db.incentive_settings.find_one({"is_active": True}) or {}
    split = {
        "split_direct_pct": setting.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]),
        "split_store_pool_pct": setting.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]),
        "split_ho_pool_pct": setting.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]),
    }

    dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
    store_candidates, ho_candidates = await _candidates()

    return {
        "split": split,
        "store_recipients": dist.get("store_recipients", {}),   # {branch: [{employee_id, pct}]}
        "ho_recipients": dist.get("ho_recipients", []),         # [{employee_id, pct}]
        "store_candidates": store_candidates,                   # {branch: [{employee_id, name, designation}]}
        "ho_candidates": ho_candidates,
        "updated_at": dist.get("updated_at"),
        "updated_by": dist.get("updated_by"),
    }


@router.put("/config")
async def save_pool_config(employee_id: str = Query(...), payload: Dict = Body(...)):
    await _verify(employee_id)

    split = payload.get("split") or {}
    d = float(split.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]))
    s = float(split.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]))
    h = float(split.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]))
    for v in (d, s, h):
        if v < 0 or v > 100:
            raise HTTPException(400, "Split percentages must be between 0 and 100.")
    if abs((d + s + h) - 100.0) > 0.01:
        raise HTTPException(400, f"Split must total 100% (got {round(d + s + h, 2)}%).")

    # validate recipient %s don't exceed 100 within each group
    def _validate_pcts(items, label):
        total = sum(float(it.get("pct") or 0) for it in items)
        if total > 100.01:
            raise HTTPException(400, f"{label}: explicit %s total {round(total,2)}% (>100%).")

    store_recipients = payload.get("store_recipients") or {}
    ho_recipients = payload.get("ho_recipients") or []
    for br, items in store_recipients.items():
        _validate_pcts(items, f"Store {br}")
    _validate_pcts(ho_recipients, "Head Office")

    now = datetime.now(timezone.utc).isoformat()

    # split %s live on the active incentive setting
    await db.incentive_settings.update_many(
        {"is_active": True},
        {"$set": {"split_direct_pct": d, "split_store_pool_pct": s, "split_ho_pool_pct": h,
                  "common_pool_pct": round(s + h, 2), "updated_at": now}},
    )

    # recipients live in the distribution singleton
    await db[DIST_COLLECTION].update_one(
        {"_id": DIST_ID},
        {"$set": {"store_recipients": store_recipients, "ho_recipients": ho_recipients,
                  "updated_at": now, "updated_by": employee_id}},
        upsert=True,
    )

    return {"success": True, "split": {"split_direct_pct": d, "split_store_pool_pct": s, "split_ho_pool_pct": h}}
