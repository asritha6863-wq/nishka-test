"""
Sales Dashboard API - Role-based sales performance dashboard.
Connects uploaded sales data (sales_invoices) with targets and incentive slabs.
Each role sees a personalized view based on configurable visibility permissions.
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List, Dict
from datetime import datetime, timezone
import uuid
import logging

from database import db

router = APIRouter(prefix="/api/sales-dashboard", tags=["Sales Dashboard"])
logger = logging.getLogger(__name__)

SALES_COL = "sales_invoices"
TARGETS_COL = "branch_sales_targets"
EMP_TARGETS_COL = "employee_sales_targets"
INCENTIVE_COL = "incentive_settings"
VISIBILITY_COL = "sales_visibility_settings"

DEFAULT_TARGET_SLABS = [
    {"min_achievement": 0, "max_achievement": 59.99, "gold_per_gm": 15, "diamond_pct": 0.50, "precious_pct": 0.50, "uncut_pct": 0.50, "bills_per_bill": 0},
    {"min_achievement": 60, "max_achievement": 79.99, "gold_per_gm": 25, "diamond_pct": 0.75, "precious_pct": 0.75, "uncut_pct": 0.75, "bills_per_bill": 0},
    {"min_achievement": 80, "max_achievement": 99.99, "gold_per_gm": 40, "diamond_pct": 1.00, "precious_pct": 1.00, "uncut_pct": 1.00, "bills_per_bill": 0},
    {"min_achievement": 100, "max_achievement": None, "gold_per_gm": 50, "diamond_pct": 1.25, "precious_pct": 1.25, "uncut_pct": 1.25, "bills_per_bill": 0},
]


# ============ BRANCH TARGETS CRUD ============

@router.post("/targets/branch")
async def set_branch_target(
    branch: str = Query(...),
    month: int = Query(...),
    year: int = Query(...),
    target_amount: float = Query(...),
    created_by: str = Query("SYSTEM")
):
    """Set monthly sales target for a branch."""
    await db[TARGETS_COL].update_one(
        {"branch": branch.upper(), "month": month, "year": year},
        {"$set": {
            "branch": branch.upper(),
            "month": month,
            "year": year,
            "target_amount": target_amount,
            "updated_by": created_by,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }},
        upsert=True
    )
    return {"success": True, "branch": branch.upper(), "month": month, "year": year, "target_amount": target_amount}


@router.get("/targets/branch")
async def get_branch_targets(
    month: Optional[int] = None,
    year: Optional[int] = None,
    branch: Optional[str] = None
):
    """Get branch sales targets."""
    query = {}
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    if branch:
        query["branch"] = branch.upper()
    targets = []
    async for doc in db[TARGETS_COL].find(query, {"_id": 0}):
        targets.append(doc)
    return {"targets": targets}


@router.post("/targets/branch/bulk")
async def set_branch_targets_bulk(
    data: List[Dict],
    created_by: str = Query("SYSTEM")
):
    """Set targets for multiple branches at once. Each item: {branch, month, year, target_amount}"""
    updated = 0
    for item in data:
        await db[TARGETS_COL].update_one(
            {"branch": item["branch"].upper(), "month": item["month"], "year": item["year"]},
            {"$set": {
                "branch": item["branch"].upper(),
                "month": item["month"],
                "year": item["year"],
                "target_amount": item["target_amount"],
                "updated_by": created_by,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }},
            upsert=True
        )
        updated += 1
    return {"success": True, "updated": updated}


# ============ EMPLOYEE TARGETS CRUD ============

@router.post("/targets/employee")
async def set_employee_target(
    employee_name: str = Query(...),
    branch: str = Query(...),
    month: int = Query(...),
    year: int = Query(...),
    target_amount: float = Query(...),
    assigned_by: str = Query("SYSTEM")
):
    """Set monthly sales target for an individual employee (salesperson)."""
    await db[EMP_TARGETS_COL].update_one(
        {"employee_name": employee_name.upper(), "branch": branch.upper(), "month": month, "year": year},
        {"$set": {
            "employee_name": employee_name.upper(),
            "branch": branch.upper(),
            "month": month,
            "year": year,
            "target_amount": target_amount,
            "assigned_by": assigned_by,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }},
        upsert=True
    )
    return {"success": True, "employee_name": employee_name.upper(), "target_amount": target_amount}


@router.get("/targets/employee")
async def get_employee_targets(
    month: Optional[int] = None,
    year: Optional[int] = None,
    branch: Optional[str] = None,
    employee_name: Optional[str] = None
):
    """Get employee sales targets."""
    query = {}
    if month is not None:
        query["month"] = month
    if year is not None:
        query["year"] = year
    if branch:
        query["branch"] = branch.upper()
    if employee_name:
        query["employee_name"] = employee_name.upper()
    targets = []
    async for doc in db[EMP_TARGETS_COL].find(query, {"_id": 0}):
        targets.append(doc)
    return {"targets": targets}


@router.post("/targets/employee/bulk")
async def set_employee_targets_bulk(
    data: List[Dict],
    assigned_by: str = Query("SYSTEM")
):
    """Set targets for multiple employees. Each: {employee_name, branch, month, year, target_amount}"""
    updated = 0
    for item in data:
        await db[EMP_TARGETS_COL].update_one(
            {"employee_name": item["employee_name"].upper(), "branch": item["branch"].upper(),
             "month": item["month"], "year": item["year"]},
            {"$set": {
                "employee_name": item["employee_name"].upper(),
                "branch": item["branch"].upper(),
                "month": item["month"],
                "year": item["year"],
                "target_amount": item["target_amount"],
                "assigned_by": assigned_by,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }},
            upsert=True
        )
        updated += 1
    return {"success": True, "updated": updated}


# ============ INCENTIVE CALCULATION ============

async def get_incentive_slabs():
    """Get active incentive slab configuration."""
    setting = await db[INCENTIVE_COL].find_one({}, {"_id": 0})
    if setting and setting.get("target_slabs"):
        return setting["target_slabs"]
    return DEFAULT_TARGET_SLABS


def calc_incentive(achievement_pct, sales_data, slabs):
    """Calculate incentive based on achievement % and slab rates."""
    matched_slab = slabs[0]
    for slab in slabs:
        mn = slab.get("min_achievement", 0)
        mx = slab.get("max_achievement")
        if mx is None:
            if achievement_pct >= mn:
                matched_slab = slab
                break
        elif mn <= achievement_pct <= mx:
            matched_slab = slab
            break

    gold_per_gm = matched_slab.get("gold_per_gm", matched_slab.get("gold_fills_per_gm", 0))
    diamond_pct = matched_slab.get("diamond_pct", 0)
    precious_pct = matched_slab.get("precious_pct", 0)
    uncut_pct = matched_slab.get("uncut_pct", 0)
    bills_per_bill = matched_slab.get("bills_per_bill", matched_slab.get("bills_incentive_per_bill", 0))

    gold_wt = sales_data.get("gold_gjw_wt", 0)
    diamond_making = sales_data.get("diamond_making", 0)
    precious_making = sales_data.get("precious_making", 0)
    uncut_making = sales_data.get("uncut_making", 0)
    total_bills = sales_data.get("total_bills", 0)

    gold_incentive = gold_wt * gold_per_gm
    diamond_incentive = diamond_making * (diamond_pct / 100)
    precious_incentive = precious_making * (precious_pct / 100)
    uncut_incentive = uncut_making * (uncut_pct / 100)
    bills_incentive = total_bills * bills_per_bill

    total = gold_incentive + diamond_incentive + precious_incentive + uncut_incentive + bills_incentive

    return {
        "slab_applied": matched_slab,
        "gold_incentive": round(gold_incentive, 2),
        "diamond_incentive": round(diamond_incentive, 2),
        "precious_incentive": round(precious_incentive, 2),
        "uncut_incentive": round(uncut_incentive, 2),
        "bills_incentive": round(bills_incentive, 2),
        "total_incentive": round(total, 2)
    }


# ============ DASHBOARD API ============

@router.get("/performance")
async def get_performance_dashboard(
    month: int = Query(...),
    year: int = Query(...),
    branch: Optional[str] = Query(None),
    employee_name: Optional[str] = Query(None)
):
    """
    Get sales performance data with target achievement and incentive calculation.
    Returns per-salesperson data with targets, actuals, achievement %, and incentives.
    """
    # Build date range for the month
    from_date = f"{year}-{month:02d}-01"
    if month == 12:
        to_date = f"{year + 1}-01-01"
    else:
        to_date = f"{year}-{month + 1:02d}-01"
    # Use day before next month start
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    to_date = f"{year}-{month:02d}-{last_day}"

    # Get actual sales from sales_invoices
    match_filter = {
        "date": {"$gte": from_date, "$lte": to_date},
        "is_return": False
    }
    if branch:
        match_filter["branch"] = branch.upper()
    if employee_name:
        match_filter["sales_person"] = employee_name.upper()

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "cat": "$article_type"},
            "invoices": {"$addToSet": "$invoice_no"},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_wt": {"$sum": "$net_wt"},
            "sales_amount": {"$sum": "$sales_amount"},
            "net_amount": {"$sum": "$net_amount"},
            "collected_making": {"$sum": "$collected_making"},
            "profit": {"$sum": "$profit"}
        }}
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # Build per-salesperson data
    sp_map = {}
    for r in rows:
        sp = r["_id"]["sp"]
        br = r["_id"]["branch"]
        cat = r["_id"]["cat"]
        bills = len(r["invoices"])

        if sp not in sp_map:
            sp_map[sp] = {
                "sales_person": sp,
                "branch": br,
                "total_sales": 0,
                "total_net": 0,
                "total_profit": 0,
                "total_gross_wt": 0,
                "total_bills": 0,
                "gold_gjw_wt": 0,
                "diamond_making": 0,
                "precious_making": 0,
                "uncut_making": 0,
                "categories": {}
            }

        s = sp_map[sp]
        s["total_sales"] += r["sales_amount"]
        s["total_net"] += r["net_amount"]
        s["total_profit"] += r["profit"]
        s["total_gross_wt"] += r["gross_wt"]
        s["total_bills"] += bills
        s["categories"][cat] = {
            "bills": bills,
            "gross_wt": round(r["gross_wt"], 3),
            "sales_amount": round(r["sales_amount"], 2),
            "collected_making": round(r["collected_making"], 2),
            "profit": round(r["profit"], 2)
        }

        # Accumulate incentive-eligible amounts
        if cat == "GJW":
            s["gold_gjw_wt"] += r["gross_wt"]
        elif cat == "DJW":
            s["diamond_making"] += r["collected_making"]
        elif cat == "PRJW":
            s["precious_making"] += r["collected_making"]
        elif cat == "UDJW":
            s["uncut_making"] += r["collected_making"]

    # Get targets
    target_query = {"month": month, "year": year}
    if branch:
        target_query["branch"] = branch.upper()

    emp_targets = {}
    async for t in db[EMP_TARGETS_COL].find(target_query, {"_id": 0}):
        emp_targets[t["employee_name"]] = t.get("target_amount", 0)

    branch_targets = {}
    btq = {"month": month, "year": year}
    if branch:
        btq["branch"] = branch.upper()
    async for t in db[TARGETS_COL].find(btq, {"_id": 0}):
        branch_targets[t["branch"]] = t.get("target_amount", 0)

    # Get incentive slabs
    slabs = await get_incentive_slabs()

    # Calculate performance for each salesperson
    results = []
    for sp_name, s in sp_map.items():
        target = emp_targets.get(sp_name, 0)
        achievement_pct = (s["total_sales"] / target * 100) if target > 0 else 0

        incentive = calc_incentive(achievement_pct, s, slabs)

        results.append({
            "sales_person": sp_name,
            "branch": s["branch"],
            "total_sales": round(s["total_sales"], 2),
            "total_net": round(s["total_net"], 2),
            "total_profit": round(s["total_profit"], 2),
            "total_gross_wt": round(s["total_gross_wt"], 3),
            "total_bills": s["total_bills"],
            "target_amount": target,
            "achievement_pct": round(achievement_pct, 1),
            "incentive": incentive,
            "categories": s["categories"]
        })

    # Sort by total_sales descending (ranking)
    results.sort(key=lambda x: x["total_sales"], reverse=True)

    # Add rank
    for i, r in enumerate(results):
        r["rank"] = i + 1

    # Branch summary
    branch_summary = {}
    for r in results:
        br = r["branch"]
        if br not in branch_summary:
            branch_summary[br] = {
                "branch": br,
                "total_sales": 0, "total_profit": 0, "total_bills": 0,
                "total_gross_wt": 0, "salespeople_count": 0,
                "target_amount": branch_targets.get(br, 0),
                "total_incentive": 0
            }
        bs = branch_summary[br]
        bs["total_sales"] += r["total_sales"]
        bs["total_profit"] += r["total_profit"]
        bs["total_bills"] += r["total_bills"]
        bs["total_gross_wt"] += r["total_gross_wt"]
        bs["salespeople_count"] += 1
        bs["total_incentive"] += r["incentive"]["total_incentive"]

    for br, bs in branch_summary.items():
        bs["total_sales"] = round(bs["total_sales"], 2)
        bs["total_profit"] = round(bs["total_profit"], 2)
        bs["total_gross_wt"] = round(bs["total_gross_wt"], 3)
        bs["total_incentive"] = round(bs["total_incentive"], 2)
        bs["achievement_pct"] = round((bs["total_sales"] / bs["target_amount"] * 100) if bs["target_amount"] > 0 else 0, 1)

    return {
        "month": month,
        "year": year,
        "branch_filter": branch,
        "salespeople": results,
        "branch_summary": list(branch_summary.values()),
        "slabs_used": slabs,
        "last_data_date": to_date
    }


# ============ ROLE-BASED DASHBOARD FOR MOBILE ============

# Roles that see all data
MANAGEMENT_ROLES = {"superadmin", "coo", "chairman", "md", "hr", "hod"}
# Roles that see their assigned branches
DIRECTOR_ROLES = {"director", "cluster_director", "zonal_director"}
# HO branch identifier
HO_BRANCH = "HEAD OFFICE"

@router.get("/my-dashboard")
async def get_my_dashboard(
    employee_id: str = Query(...),
    month: int = Query(...),
    year: int = Query(...)
):
    """
    Role-based sales dashboard.
    - Management: all branches
    - Directors/Zonal/Cluster: their assigned_branches
    - Employees: own sales + ranking in their branch
    - HO employees: returns empty (no sales dashboard)
    """
    import calendar

    # Lookup user
    user = await db["users"].find_one(
        {"employee_id": employee_id},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "assigned_branches": 1}
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    role = (user.get("role") or "employee").lower()
    user_name = (user.get("name") or "").upper()
    branch_id = (user.get("branch_id") or "").upper()
    assigned_branches = user.get("assigned_branches") or []

    # HO employees (non-management, non-director) get no sales dashboard
    if role not in MANAGEMENT_ROLES and role not in DIRECTOR_ROLES and role != "manager":
        if branch_id == HO_BRANCH or branch_id == "HO":
            return {
                "access": "none",
                "reason": "HO employees do not have a sales dashboard",
                "month": month, "year": year
            }

    # Build date range
    last_day = calendar.monthrange(year, month)[1]
    from_date = f"{year}-{month:02d}-01"
    to_date = f"{year}-{month:02d}-{last_day}"

    # Determine which branches to query
    branch_filter = None
    if role in MANAGEMENT_ROLES:
        branch_filter = None  # all branches
    elif role in DIRECTOR_ROLES:
        if assigned_branches:
            branch_filter = [b.upper() for b in assigned_branches]
        elif branch_id:
            branch_filter = [branch_id]
        else:
            branch_filter = None
    elif role == "manager":
        branch_filter = [branch_id] if branch_id else None
    else:
        # Regular employee: their own branch
        branch_filter = [branch_id] if branch_id else None

    # Build match filter
    match_filter = {
        "date": {"$gte": from_date, "$lte": to_date},
        "is_return": False
    }
    if branch_filter:
        if len(branch_filter) == 1:
            match_filter["branch"] = branch_filter[0]
        else:
            match_filter["branch"] = {"$in": branch_filter}

    # Aggregate sales by salesperson
    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "branch": "$branch", "cat": "$article_type"},
            "invoices": {"$addToSet": "$invoice_no"},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_wt": {"$sum": "$net_wt"},
            "sales_amount": {"$sum": "$sales_amount"},
            "net_amount": {"$sum": "$net_amount"},
            "collected_making": {"$sum": "$collected_making"},
            "profit": {"$sum": "$profit"}
        }}
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    # Build per-salesperson data
    sp_map = {}
    for r in rows:
        sp = r["_id"]["sp"]
        br = r["_id"]["branch"]
        cat = r["_id"]["cat"]
        bills = len(r["invoices"])
        if sp not in sp_map:
            sp_map[sp] = {
                "sales_person": sp, "branch": br,
                "total_sales": 0, "total_net": 0, "total_profit": 0,
                "total_gross_wt": 0, "total_bills": 0,
                "gold_gjw_wt": 0, "diamond_making": 0,
                "precious_making": 0, "uncut_making": 0,
                "categories": {}
            }
        s = sp_map[sp]
        s["total_sales"] += r["sales_amount"]
        s["total_net"] += r["net_amount"]
        s["total_profit"] += r["profit"]
        s["total_gross_wt"] += r["gross_wt"]
        s["total_bills"] += bills
        s["categories"][cat] = {
            "bills": bills, "gross_wt": round(r["gross_wt"], 3),
            "sales_amount": round(r["sales_amount"], 2),
            "collected_making": round(r["collected_making"], 2),
            "profit": round(r["profit"], 2)
        }
        if cat == "GJW":
            s["gold_gjw_wt"] += r["gross_wt"]
        elif cat == "DJW":
            s["diamond_making"] += r["collected_making"]
        elif cat == "PRJW":
            s["precious_making"] += r["collected_making"]
        elif cat == "UDJW":
            s["uncut_making"] += r["collected_making"]

    # Get targets
    emp_targets = {}
    async for t in db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        emp_targets[t["employee_name"]] = t.get("target_amount", 0)
    branch_targets = {}
    async for t in db[TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        branch_targets[t["branch"]] = t.get("target_amount", 0)

    slabs = await get_incentive_slabs()

    results = []
    for sp_name, s in sp_map.items():
        target = emp_targets.get(sp_name, 0)
        achievement_pct = (s["total_sales"] / target * 100) if target > 0 else 0
        incentive = calc_incentive(achievement_pct, s, slabs)
        results.append({
            "sales_person": sp_name, "branch": s["branch"],
            "total_sales": round(s["total_sales"], 2),
            "total_net": round(s["total_net"], 2),
            "total_profit": round(s["total_profit"], 2),
            "total_gross_wt": round(s["total_gross_wt"], 3),
            "total_bills": s["total_bills"],
            "target_amount": target,
            "achievement_pct": round(achievement_pct, 1),
            "incentive": incentive, "categories": s["categories"]
        })
    results.sort(key=lambda x: x["total_sales"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1

    # Branch summary
    branch_summary = {}
    for r in results:
        br = r["branch"]
        if br not in branch_summary:
            branch_summary[br] = {
                "branch": br, "total_sales": 0, "total_profit": 0,
                "total_bills": 0, "total_gross_wt": 0, "salespeople_count": 0,
                "target_amount": branch_targets.get(br, 0), "total_incentive": 0,
                "salespeople": []
            }
        bs = branch_summary[br]
        bs["total_sales"] += r["total_sales"]
        bs["total_profit"] += r["total_profit"]
        bs["total_bills"] += r["total_bills"]
        bs["total_gross_wt"] += r["total_gross_wt"]
        bs["salespeople_count"] += 1
        bs["total_incentive"] += r["incentive"]["total_incentive"]
        bs["salespeople"].append(r)
    for br, bs in branch_summary.items():
        bs["total_sales"] = round(bs["total_sales"], 2)
        bs["total_profit"] = round(bs["total_profit"], 2)
        bs["total_gross_wt"] = round(bs["total_gross_wt"], 3)
        bs["total_incentive"] = round(bs["total_incentive"], 2)
        bs["achievement_pct"] = round((bs["total_sales"] / bs["target_amount"] * 100) if bs["target_amount"] > 0 else 0, 1)

    # Find user's own data
    my_data = None
    my_rank = None
    for r in results:
        if r["sales_person"] == user_name or user_name in r["sales_person"] or r["sales_person"] in user_name:
            my_data = r
            my_rank = r["rank"]
            break

    # Get last data date
    last_date_doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}},
        {"_id": 0, "date": 1},
        sort=[("date", -1)]
    )
    last_data_date = last_date_doc["date"] if last_date_doc else None

    # Determine access level
    if role in MANAGEMENT_ROLES:
        access = "full"
    elif role in DIRECTOR_ROLES:
        access = "director"
    elif role == "manager":
        access = "manager"
    else:
        access = "employee"

    return {
        "access": access,
        "role": role,
        "user_name": user_name,
        "assigned_branches": assigned_branches,
        "month": month,
        "year": year,
        "last_data_date": last_data_date,
        "my_data": my_data,
        "my_rank": my_rank,
        "total_salespeople": len(results),
        "salespeople": results if access != "employee" else [],
        "branch_summary": sorted(branch_summary.values(), key=lambda x: x["total_sales"], reverse=True),
        "slabs_used": slabs
    }


# ============ VISIBILITY SETTINGS ============

DEFAULT_VISIBILITY = {
    "employee":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": False, "branch_sales": False, "all_branches": False},
    "manager":   {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": False},
    "director":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": False},
    "coo":       {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "hr":        {"own_sales": False, "own_target": False, "own_incentive": False, "own_ranking": False, "team_sales": True, "branch_sales": True, "all_branches": True},
    "md":        {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "chairman":  {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
    "superadmin": {"own_sales": True, "own_target": True, "own_incentive": True, "own_ranking": True, "team_sales": True, "branch_sales": True, "all_branches": True},
}


@router.get("/visibility")
async def get_visibility_settings():
    """Get sales dashboard visibility settings per role."""
    doc = await db[VISIBILITY_COL].find_one({}, {"_id": 0})
    if doc and doc.get("roles"):
        return {"roles": doc["roles"]}
    return {"roles": DEFAULT_VISIBILITY}


@router.put("/visibility")
async def update_visibility_settings(roles: Dict[str, Dict[str, bool]]):
    """Update sales dashboard visibility settings per role."""
    await db[VISIBILITY_COL].update_one(
        {},
        {"$set": {"roles": roles, "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True
    )
    return {"success": True, "roles": roles}
