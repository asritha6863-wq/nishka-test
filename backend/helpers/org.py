"""Central organisation / reporting-line resolution.

The reporting line is derived from Branch Management (each branch declares its
Manager + Director) plus Department Heads (a department head supervises every
employee in their department — used for HO / cross-branch departments).

Rules:
- Store-branch staff (branch != HO)  -> manager = branch.manager_id,
  director = branch.director_id.
- HO / department staff              -> manager = their Department Head,
  director = HO branch director (fallback to branch director).
- Senior roles are never given a manager (they sit at the top of the line).
"""
from datetime import datetime, timezone
from database import db

# Resigned / inactive staff are hidden from every operational list.
ACTIVE_FILTER = {"is_active": {"$ne": False}, "status": {"$ne": "inactive"}}

SENIOR_ROLES = {
    "director", "cluster_director", "zonal_director",
    "coo", "md", "chairman", "hr", "superadmin",
}
HO_BRANCH = "HO"


async def get_department_head(department: str):
    if not department:
        return None
    doc = await db.department_heads.find_one({"department": department})
    return (doc or {}).get("head_id") or None


async def set_department_head(department: str, head_id: str):
    await db.department_heads.update_one(
        {"department": department},
        {"$set": {"department": department, "head_id": head_id or "",
                  "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )


async def get_branches_led_by(employee_id: str):
    """Branch ids where this employee is the declared Manager or Director."""
    if not employee_id:
        return []
    rows = await db.branches.find(
        {"$or": [{"manager_id": employee_id}, {"director_id": employee_id}]},
        {"_id": 0, "branch_id": 1},
    ).to_list(50)
    return [r["branch_id"] for r in rows if r.get("branch_id")]


async def _branch_leaders(branch_id: str):
    if not branch_id:
        return None, None
    b = await db.branches.find_one({"branch_id": branch_id}, {"_id": 0, "manager_id": 1, "director_id": 1})
    if not b:
        return None, None
    return (b.get("manager_id") or None), (b.get("director_id") or None)


async def resolve_reporting_line(user: dict):
    """Return (manager_id, director_id) for an employee."""
    emp = user.get("employee_id")
    branch_id = user.get("branch_id") or ""
    department = user.get("department") or ""
    b_mgr, b_dir = await _branch_leaders(branch_id)

    if branch_id and branch_id != HO_BRANCH:
        manager_id, director_id = b_mgr, b_dir
    else:
        # HO / department staff roll up to their Department Head.
        dept_head = await get_department_head(department)
        ho_mgr, ho_dir = await _branch_leaders(HO_BRANCH)
        manager_id = dept_head or b_mgr or ho_mgr
        director_id = b_dir or ho_dir

    if manager_id == emp:
        manager_id = director_id
    if director_id == emp:
        director_id = None
    return manager_id, director_id


async def sync_reporting_lines():
    """One-time / on-demand backfill aligning every active employee's
    manager_id + director_id with the branch + department-head rules above.
    Senior roles are left without a manager."""
    updated = 0
    cursor = db.users.find(
        ACTIVE_FILTER,
        {"_id": 0, "employee_id": 1, "branch_id": 1, "department": 1, "role": 1},
    )
    async for u in cursor:
        mgr, dirr = await resolve_reporting_line(u)
        if u.get("role") in SENIOR_ROLES:
            mgr = None  # seniors have no upward manager
        await db.users.update_one(
            {"employee_id": u["employee_id"]},
            {"$set": {"manager_id": mgr, "director_id": dirr,
                      "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
        updated += 1
    return updated
