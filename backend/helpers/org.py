"""Central organisation / reporting-line resolution.

The reporting line is derived from Branch Management (each branch declares its
Manager + Director) plus Department Heads (each department declares its HOD in
the Departments master — used for HO / cross-branch departments).

Rules:
- Store-branch staff (branch != HO)  -> manager = branch.manager_id,
  director = branch.director_id.
- HO / department staff              -> manager = their Department Head (HOD),
  director = HO branch director (fallback to branch director).
- Senior roles are never given a manager (they sit at the top of the line).

Department Head resolution (user choice "c" = both):
1. Explicit HOD set on the Departments master (`masters.metadata.hod_id`).
2. Auto-inferred fallback: the most senior ACTIVE employee in the department
   (by role seniority) when no active explicit HOD is set.
"""
import re
from datetime import datetime, timezone
from database import db

# Resigned / inactive staff are hidden from every operational list.
ACTIVE_FILTER = {"is_active": {"$ne": False}, "status": {"$ne": "inactive"}}

SENIOR_ROLES = {
    "director", "cluster_director", "zonal_director",
    "coo", "md", "chairman", "hr", "superadmin",
}
HO_BRANCH = "HO"

# Role seniority used to auto-infer a department head when none is set.
ROLE_RANK = {
    "superadmin": 110, "chairman": 100, "md": 95, "coo": 90,
    "cluster_director": 78, "zonal_director": 76, "director": 70,
    "hod": 60, "hr": 55, "manager": 50, "employee": 10, "staff": 10,
}

# Helpdesk ticket "routed_to_department" display names (see
# routes/tickets.py TICKET_DEPARTMENT_ROUTING). These differ from the HR
# department names (e.g. "Finance Department" vs "FINANCE & ACCOUNTS"), so we
# normalise both sides to a canonical key for HOD ticket visibility.
TICKET_ROUTING_DEPARTMENTS = [
    "IT Department", "Operations Department", "Maintenance Department",
    "Inventory Department", "HR Department", "Finance Department",
    "Marketing Department", "Investment Department", "General Support",
]

_CANON = {
    "FINANCE & ACCOUNTS": "FINANCE", "FINANCE": "FINANCE", "ACCOUNTS": "FINANCE",
    "IT": "IT", "INFORMATION TECHNOLOGY": "IT",
    "HUMAN RESOURCES": "HR", "HR": "HR", "HR & ADMIN": "HR", "HR ADMIN": "HR",
    "MARKETING": "MARKETING",
    "OPERATIONS": "OPERATIONS",
    "MAINTENANCE": "MAINTENANCE",
    "INVENTORY": "INVENTORY", "SUPPLY CHAIN MANAGEMENT": "INVENTORY",
    "SUPPLY CHAIN": "INVENTORY",
    "INVESTMENT": "INVESTMENT",
    "INVESTOR RELATIONS & BUSINESS DEVELOPMENT": "INVESTMENT",
    "INVESTOR RELATIONS": "INVESTMENT",
    "GENERAL SUPPORT": "GENERAL", "GENERAL": "GENERAL",
}


def canon_department(name: str):
    """Normalise an HR department name OR a ticket routing department name to a
    shared canonical key so the two naming conventions can be matched."""
    if not name:
        return None
    s = re.sub(r"\s+DEPARTMENT$", "", name.strip().upper()).strip()
    return _CANON.get(s, s)


def ticket_departments_for(hr_department: str):
    """Ticket routing department display name(s) that belong to an HR
    department (e.g. "FINANCE & ACCOUNTS" -> ["Finance Department"])."""
    c = canon_department(hr_department)
    if not c:
        return []
    return [d for d in TICKET_ROUTING_DEPARTMENTS if canon_department(d) == c]


async def _active_employee_ids():
    return set(await db.users.distinct("employee_id", ACTIVE_FILTER))


async def _infer_department_head(department: str, active_ids: set | None = None):
    """Most senior ACTIVE employee in a department (auto-infer fallback)."""
    members = await db.users.find(
        {"department": department, **ACTIVE_FILTER},
        {"_id": 0, "employee_id": 1, "role": 1},
    ).to_list(2000)
    if not members:
        return None
    members.sort(key=lambda u: (
        -ROLE_RANK.get((u.get("role") or "employee").lower(), 0),
        u.get("employee_id", ""),
    ))
    return members[0]["employee_id"]


async def get_department_head(department: str, *, auto_infer: bool = True):
    """Return the head of a department.

    Precedence: explicit (active) HOD on the Departments master, else the
    auto-inferred senior-most active member (when auto_infer)."""
    if not department:
        return None
    m = await db.masters.find_one(
        {"master_type": "department", "value": department.strip().upper()},
        {"_id": 0, "metadata": 1},
    )
    explicit = ((m or {}).get("metadata") or {}).get("hod_id") or None
    if explicit:
        active = await db.users.find_one(
            {"employee_id": explicit, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1}
        )
        if active:
            return explicit
    if not auto_infer:
        return None
    return await _infer_department_head(department)


async def set_department_head(department: str, head_id: str):
    """Explicitly set a department's HOD on the Departments master."""
    await db.masters.update_one(
        {"master_type": "department", "value": (department or "").strip().upper()},
        {"$set": {"metadata.hod_id": head_id or None,
                  "updated_at": datetime.now(timezone.utc).isoformat()}},
    )


async def build_department_head_map(auto_infer: bool = True):
    """Bulk {department_name: head_id} for ALL departments (explicit + inferred)."""
    explicit = {}
    async for m in db.masters.find(
        {"master_type": "department"}, {"_id": 0, "value": 1, "metadata": 1}
    ):
        v = m.get("value")
        hid = (m.get("metadata") or {}).get("hod_id")
        if v and hid:
            explicit[v] = hid

    members_by_dept: dict[str, list] = {}
    async for u in db.users.find(
        ACTIVE_FILTER, {"_id": 0, "employee_id": 1, "role": 1, "department": 1}
    ):
        d = u.get("department")
        if d:
            members_by_dept.setdefault(d, []).append(u)
    active_ids = {u["employee_id"] for lst in members_by_dept.values() for u in lst}

    result = {}
    all_depts = set(explicit) | set(members_by_dept)
    for d in all_depts:
        if not d:
            continue
        hid = explicit.get(d)
        if hid and hid in active_ids:
            result[d] = hid
        elif auto_infer and members_by_dept.get(d):
            mem = sorted(members_by_dept[d], key=lambda u: (
                -ROLE_RANK.get((u.get("role") or "employee").lower(), 0),
                u.get("employee_id", ""),
            ))
            result[d] = mem[0]["employee_id"]
    return result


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
    b = await db.branches.find_one(
        {"branch_id": branch_id}, {"_id": 0, "manager_id": 1, "director_id": 1}
    )
    if not b:
        return None, None
    return (b.get("manager_id") or None), (b.get("director_id") or None)


async def resolve_reporting_line(user: dict, dept_head_map: dict | None = None):
    """Return (manager_id, director_id) for an employee, derived from Branch
    Management + Department Heads. Pass dept_head_map to avoid per-call lookups."""
    emp = user.get("employee_id")
    branch_id = user.get("branch_id") or ""
    department = user.get("department") or ""
    b_mgr, b_dir = await _branch_leaders(branch_id)

    if branch_id and branch_id != HO_BRANCH:
        manager_id, director_id = b_mgr, b_dir
    else:
        # HO / department staff roll up to their Department Head.
        if dept_head_map is not None:
            dept_head = dept_head_map.get(department)
        else:
            dept_head = await get_department_head(department)
        ho_mgr, ho_dir = await _branch_leaders(HO_BRANCH)
        manager_id = dept_head or b_mgr or ho_mgr
        director_id = b_dir or ho_dir

    if manager_id == emp:
        manager_id = director_id
    if director_id == emp:
        director_id = None
    return manager_id, director_id


async def resolve_team_assignments(branch_id: str | None = None):
    """Active employees with manager/director/hod resolved live from Branch
    Management + Department Heads (used by the Admin Portal Team Assignment)."""
    query = dict(ACTIVE_FILTER)
    if branch_id:
        query["branch_id"] = branch_id

    users = await db.users.find(
        query,
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1,
         "branch_id": 1, "department": 1, "reviewer_1": 1, "reviewer_2": 1,
         "reviewer_3": 1, "status": 1},
    ).to_list(2000)

    # Pre-load branch leaders + department heads once.
    branch_map = {}
    async for b in db.branches.find({}, {"_id": 0, "branch_id": 1, "manager_id": 1, "director_id": 1}):
        branch_map[b.get("branch_id")] = (b.get("manager_id") or None, b.get("director_id") or None)
    dept_head_map = await build_department_head_map()
    ho_mgr, ho_dir = branch_map.get(HO_BRANCH, (None, None))

    for u in users:
        emp = u.get("employee_id")
        bid = u.get("branch_id") or ""
        dept = u.get("department") or ""
        b_mgr, b_dir = branch_map.get(bid, (None, None))
        head = dept_head_map.get(dept)
        if bid and bid != HO_BRANCH:
            mgr, dirr = b_mgr, b_dir
        else:
            mgr = head or b_mgr or ho_mgr
            dirr = b_dir or ho_dir
        if u.get("role") in SENIOR_ROLES:
            mgr = None
        if mgr == emp:
            mgr = dirr
        if dirr == emp:
            dirr = None
        u["manager_id"] = mgr
        u["director_id"] = dirr
        u["hod_id"] = head if head and head != emp else None
    return users


async def sync_reporting_lines():
    """One-time / on-demand backfill aligning every active employee's
    manager_id + director_id with the branch + department-head rules above.
    Senior roles are left without a manager."""
    updated = 0
    dept_head_map = await build_department_head_map()
    cursor = db.users.find(
        ACTIVE_FILTER,
        {"_id": 0, "employee_id": 1, "branch_id": 1, "department": 1, "role": 1},
    )
    async for u in cursor:
        mgr, dirr = await resolve_reporting_line(u, dept_head_map)
        if u.get("role") in SENIOR_ROLES:
            mgr = None  # seniors have no upward manager
        await db.users.update_one(
            {"employee_id": u["employee_id"]},
            {"$set": {"manager_id": mgr, "director_id": dirr,
                      "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
        updated += 1
    return updated
