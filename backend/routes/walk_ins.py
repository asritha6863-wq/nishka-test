"""
Walk-In Analytics Module
Tracks retail store foot traffic with hourly granularity.
Supports daily/weekly/monthly/yearly analysis and branch comparison.
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone, timedelta
from database import db
import math

router = APIRouter(prefix="/api/walk-ins", tags=["Walk-Ins"])

# ── Models ──────────────────────────────────────────────

class WalkInEntry(BaseModel):
    branch: str
    date: str  # YYYY-MM-DD
    hour_slot: int = Field(ge=0, le=23)
    walk_in_count: int = Field(ge=0)
    conversion_count: int = Field(ge=0, default=0)

class BulkWalkInEntry(BaseModel):
    branch: str
    date: str  # YYYY-MM-DD
    entries: List[dict]  # [{hour_slot, walk_in_count, conversion_count}]

# ── Helpers ─────────────────────────────────────────────

async def get_user_branches(employee_id: str):
    """Get branches the user is allowed to see based on role."""
    user = await db.users.find_one(
        {"employee_id": employee_id},
        {"_id": 0, "role": 1, "branch_id": 1, "assigned_branches": 1}
    )
    if not user:
        return None, None
    role = user.get("role", "")
    HO = ["HEAD OFFICE", "HO"]
    branch_id = (user.get("branch_id") or "").upper()
    assigned = user.get("assigned_branches") or []
    # Operational roles see all
    if role in ["superadmin", "hr", "coo", "md", "chairman"] or branch_id in HO:
        return role, None  # None = all branches
    # Directors see assigned branches
    if role in ["director", "cluster_director", "zonal_director"]:
        branches = [b.upper() for b in assigned] if assigned else ([branch_id] if branch_id else None)
        return role, branches
    # Others see own branch
    return role, [branch_id] if branch_id else []

def build_branch_filter(allowed_branches, requested_branch=None):
    """Build a MongoDB branch filter."""
    if requested_branch:
        requested = requested_branch.upper()
        if allowed_branches is not None and requested not in allowed_branches:
            raise HTTPException(403, "Not authorized for this branch")
        return {"branch": requested}
    if allowed_branches is not None:
        return {"branch": {"$in": allowed_branches}}
    return {}

# ── CRUD ────────────────────────────────────────────────

@router.post("", status_code=201)
async def create_walk_in(entry: WalkInEntry, entered_by: str = Query(...)):
    """Create or update a walk-in entry for a specific branch/date/hour."""
    doc = entry.dict()
    doc["branch"] = doc["branch"].upper()
    now = datetime.now(timezone.utc).isoformat()

    result = await db.walk_ins.update_one(
        {"branch": doc["branch"], "date": doc["date"], "hour_slot": doc["hour_slot"]},
        {"$set": {
            "walk_in_count": doc["walk_in_count"],
            "conversion_count": doc["conversion_count"],
            "entered_by": entered_by,
            "updated_at": now,
        }, "$setOnInsert": {"created_at": now}},
        upsert=True
    )
    return {"message": "Walk-in recorded", "upserted": result.upserted_id is not None}


@router.post("/bulk", status_code=201)
async def bulk_create_walk_ins(data: BulkWalkInEntry, entered_by: str = Query(...)):
    """Bulk upsert walk-in entries for a full day at a branch."""
    branch = data.branch.upper()
    now = datetime.now(timezone.utc).isoformat()
    ops = []
    from pymongo import UpdateOne
    for e in data.entries:
        hour = int(e.get("hour_slot", 0))
        ops.append(UpdateOne(
            {"branch": branch, "date": data.date, "hour_slot": hour},
            {"$set": {
                "walk_in_count": int(e.get("walk_in_count", 0)),
                "conversion_count": int(e.get("conversion_count", 0)),
                "entered_by": entered_by,
                "updated_at": now,
            }, "$setOnInsert": {"created_at": now}},
            upsert=True
        ))
    if ops:
        result = await db.walk_ins.bulk_write(ops)
        return {"message": f"Saved {len(ops)} entries", "modified": result.modified_count, "upserted": result.upserted_count}
    return {"message": "No entries provided"}


@router.get("/entries")
async def get_entries(
    employee_id: str = Query(...),
    branch: Optional[str] = None,
    date: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    """List walk-in entries with filters."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    query = build_branch_filter(allowed, branch)
    if date:
        query["date"] = date
    elif date_from and date_to:
        query["date"] = {"$gte": date_from, "$lte": date_to}

    entries = await db.walk_ins.find(query, {"_id": 0}).sort([("date", -1), ("hour_slot", 1)]).to_list(5000)
    return {"entries": entries, "count": len(entries)}


@router.delete("")
async def delete_entry(branch: str, date: str, hour_slot: int):
    """Delete a specific walk-in entry."""
    result = await db.walk_ins.delete_one({"branch": branch.upper(), "date": date, "hour_slot": hour_slot})
    if result.deleted_count == 0:
        raise HTTPException(404, "Entry not found")
    return {"message": "Deleted"}

# ── Analytics ───────────────────────────────────────────

@router.get("/analytics/daily")
async def daily_analytics(
    employee_id: str = Query(...),
    date: str = Query(..., description="YYYY-MM-DD"),
    branch: Optional[str] = None,
):
    """Hourly breakdown for a specific date. Returns 24 hour slots."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = build_branch_filter(allowed, branch)
    match["date"] = date

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$hour_slot",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(24)

    # Fill all 24 hours
    hour_map = {r["_id"]: r for r in results}
    hourly = []
    total_walk_ins = 0
    total_conversions = 0
    peak_hour = 0
    peak_count = 0
    for h in range(24):
        data = hour_map.get(h, {})
        w = data.get("walk_ins", 0)
        c = data.get("conversions", 0)
        total_walk_ins += w
        total_conversions += c
        if w > peak_count:
            peak_count = w
            peak_hour = h
        hourly.append({
            "hour": h,
            "label": f"{h:02d}:00",
            "walk_ins": w,
            "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
        })

    return {
        "date": date,
        "hourly": hourly,
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_hour": f"{peak_hour:02d}:00",
        "peak_count": peak_count,
    }


@router.get("/analytics/weekly")
async def weekly_analytics(
    employee_id: str = Query(...),
    date: str = Query(..., description="Any date in the week (YYYY-MM-DD)"),
    branch: Optional[str] = None,
):
    """Day-wise breakdown for the week containing the given date."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    ref = datetime.strptime(date, "%Y-%m-%d")
    week_start = ref - timedelta(days=ref.weekday())  # Monday
    week_end = week_start + timedelta(days=6)  # Sunday
    start_str = week_start.strftime("%Y-%m-%d")
    end_str = week_end.strftime("%Y-%m-%d")

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": start_str, "$lte": end_str}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$date",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(7)
    day_map = {r["_id"]: r for r in results}

    days_of_week = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    daily = []
    total_walk_ins = 0
    total_conversions = 0
    peak_day = ""
    peak_count = 0

    for i in range(7):
        d = week_start + timedelta(days=i)
        ds = d.strftime("%Y-%m-%d")
        data = day_map.get(ds, {})
        w = data.get("walk_ins", 0)
        c = data.get("conversions", 0)
        total_walk_ins += w
        total_conversions += c
        if w > peak_count:
            peak_count = w
            peak_day = days_of_week[i]
        daily.append({
            "date": ds,
            "day": days_of_week[i],
            "walk_ins": w,
            "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
        })

    return {
        "week_start": start_str,
        "week_end": end_str,
        "daily": daily,
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_day": peak_day,
        "peak_count": peak_count,
        "avg_daily": round(total_walk_ins / 7, 1),
    }


@router.get("/analytics/monthly")
async def monthly_analytics(
    employee_id: str = Query(...),
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: Optional[str] = None,
):
    """Daily breakdown for a specific month."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    start_str = f"{year}-{month:02d}-01"
    if month == 12:
        end_str = f"{year + 1}-01-01"
    else:
        end_str = f"{year}-{month + 1:02d}-01"

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": start_str, "$lt": end_str}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$date",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(31)

    total_walk_ins = sum(r["walk_ins"] for r in results)
    total_conversions = sum(r["conversions"] for r in results)
    peak = max(results, key=lambda r: r["walk_ins"]) if results else {"_id": "", "walk_ins": 0}
    active_days = len([r for r in results if r["walk_ins"] > 0])

    # Also compute week-wise summary
    weeks = {}
    for r in results:
        d = datetime.strptime(r["_id"], "%Y-%m-%d")
        week_num = d.isocalendar()[1]
        if week_num not in weeks:
            weeks[week_num] = {"walk_ins": 0, "conversions": 0, "label": f"Week {len(weeks) + 1}"}
        weeks[week_num]["walk_ins"] += r["walk_ins"]
        weeks[week_num]["conversions"] += r["conversions"]

    return {
        "year": year, "month": month,
        "daily": [{"date": r["_id"], "walk_ins": r["walk_ins"], "conversions": r["conversions"],
                    "conversion_rate": round(r["conversions"] / r["walk_ins"] * 100, 1) if r["walk_ins"] > 0 else 0}
                   for r in results],
        "weekly_summary": list(weeks.values()),
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_date": peak["_id"],
        "peak_count": peak["walk_ins"],
        "avg_daily": round(total_walk_ins / active_days, 1) if active_days > 0 else 0,
        "active_days": active_days,
    }


@router.get("/analytics/yearly")
async def yearly_analytics(
    employee_id: str = Query(...),
    year: int = Query(...),
    branch: Optional[str] = None,
):
    """Month-wise breakdown for a specific year."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    start_str = f"{year}-01-01"
    end_str = f"{year + 1}-01-01"

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": start_str, "$lt": end_str}

    pipeline = [
        {"$match": match},
        {"$addFields": {"month_num": {"$toInt": {"$substr": ["$date", 5, 2]}}}},
        {"$group": {
            "_id": "$month_num",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(12)

    month_map = {r["_id"]: r for r in results}
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    monthly = []
    total_walk_ins = 0
    total_conversions = 0
    peak_month = ""
    peak_count = 0

    for m in range(1, 13):
        data = month_map.get(m, {})
        w = data.get("walk_ins", 0)
        c = data.get("conversions", 0)
        total_walk_ins += w
        total_conversions += c
        if w > peak_count:
            peak_count = w
            peak_month = month_names[m - 1]
        monthly.append({
            "month": m, "label": month_names[m - 1],
            "walk_ins": w, "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
        })

    return {
        "year": year,
        "monthly": monthly,
        "total_walk_ins": total_walk_ins,
        "total_conversions": total_conversions,
        "conversion_rate": round(total_conversions / total_walk_ins * 100, 1) if total_walk_ins > 0 else 0,
        "peak_month": peak_month,
        "peak_count": peak_count,
        "avg_monthly": round(total_walk_ins / 12, 1),
    }


@router.get("/analytics/branch-comparison")
async def branch_comparison(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
):
    """Compare walk-in performance across branches for a date range."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = {"date": {"$gte": date_from, "$lte": date_to}}
    if allowed is not None:
        match["branch"] = {"$in": allowed}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$branch",
            "walk_ins": {"$sum": "$walk_in_count"},
            "conversions": {"$sum": "$conversion_count"},
            "days": {"$addToSet": "$date"},
        }},
        {"$addFields": {"active_days": {"$size": "$days"}}},
        {"$project": {"days": 0}},
        {"$sort": {"walk_ins": -1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(200)

    grand_total = sum(r["walk_ins"] for r in results)
    branches = []
    for r in results:
        w = r["walk_ins"]
        c = r["conversions"]
        branches.append({
            "branch": r["_id"],
            "walk_ins": w,
            "conversions": c,
            "conversion_rate": round(c / w * 100, 1) if w > 0 else 0,
            "share_pct": round(w / grand_total * 100, 1) if grand_total > 0 else 0,
            "active_days": r["active_days"],
            "avg_daily": round(w / r["active_days"], 1) if r["active_days"] > 0 else 0,
        })

    return {
        "date_from": date_from, "date_to": date_to,
        "branches": branches,
        "grand_total": grand_total,
    }


@router.get("/analytics/peak-hours")
async def peak_hours_analysis(
    employee_id: str = Query(...),
    date_from: str = Query(...),
    date_to: str = Query(...),
    branch: Optional[str] = None,
):
    """Analyze peak hours across a date range. Shows avg walk-ins per hour slot."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = build_branch_filter(allowed, branch)
    match["date"] = {"$gte": date_from, "$lte": date_to}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$hour_slot",
            "total_walk_ins": {"$sum": "$walk_in_count"},
            "total_conversions": {"$sum": "$conversion_count"},
            "entry_count": {"$sum": 1},
        }},
        {"$sort": {"_id": 1}}
    ]
    results = await db.walk_ins.aggregate(pipeline).to_list(24)

    hour_map = {r["_id"]: r for r in results}
    hourly = []
    for h in range(24):
        data = hour_map.get(h, {})
        total = data.get("total_walk_ins", 0)
        count = data.get("entry_count", 1) or 1
        hourly.append({
            "hour": h,
            "label": f"{h:02d}:00",
            "avg_walk_ins": round(total / count, 1),
            "total_walk_ins": total,
        })

    sorted_by_avg = sorted(hourly, key=lambda x: x["avg_walk_ins"], reverse=True)
    top3 = sorted_by_avg[:3]

    return {
        "date_from": date_from, "date_to": date_to,
        "hourly": hourly,
        "top_peak_hours": [{"hour": t["label"], "avg": t["avg_walk_ins"]} for t in top3],
    }


@router.get("/branches")
async def get_walk_in_branches(employee_id: str = Query(...)):
    """Get list of branches that have walk-in data, filtered by user access."""
    role, allowed = await get_user_branches(employee_id)
    if role is None:
        raise HTTPException(404, "User not found")

    match = {}
    if allowed is not None:
        match["branch"] = {"$in": allowed}

    branches = await db.walk_ins.distinct("branch", match)
    # Also get all branches from the branches collection for entry form
    all_branches = await db.branches.find({}, {"_id": 0, "name": 1}).to_list(200)
    all_branch_names = sorted(set([b["name"].upper() for b in all_branches]))

    return {"data_branches": sorted(branches), "all_branches": all_branch_names}
