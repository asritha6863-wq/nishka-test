"""Walk-In Tracker access rules.

Head Office is not a retail store: HO staff (employees, managers, directors,
COO, Chairman, MD, HR) have no Walk-In Tracker at all. Only SuperAdmin and the
full-access owner IDs keep the chain-wide analytics view.
"""
from typing import Optional

from database import db
from helpers.permissions import is_full_access

WALKIN_HO_NAMES = {"HO", "HEAD OFFICE"}
DIRECTOR_ROLES = {"director", "cluster_director", "zonal_director"}

_USER_PROJ = {"_id": 0, "employee_id": 1, "role": 1, "branch_id": 1}


def walkin_disabled_for_user(user: Optional[dict]) -> bool:
    if not user:
        return False
    if is_full_access(str(user.get("employee_id") or ""), user.get("role") or ""):
        return False
    return (user.get("branch_id") or "").strip().upper() in WALKIN_HO_NAMES


async def walkin_disabled_for(employee_id: str) -> bool:
    user = await db.users.find_one({"employee_id": str(employee_id)}, _USER_PROJ)
    return walkin_disabled_for_user(user)


def is_director_role(role: Optional[str]) -> bool:
    return (role or "").strip().lower() in DIRECTOR_ROLES
