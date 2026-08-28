from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc

router = APIRouter(prefix="/api", tags=["Sales"])

class SalesAchievement(BaseModel):
    id: Optional[str] = None
    employee_id: str
    branch_id: str
    date: datetime
    sales_amount: float
    category: str  # gold, diamond, platinum, silver, studded, investment, etc.
    incentive_earned: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Product Categories (synced from ERP or manually added)
class ProductCategory(BaseModel):
    id: Optional[str] = None
    category_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str  # Gold, Diamond, Platinum, Silver, etc.
    display_name: str
    color: str = "#D4AF37"  # For UI display
    is_active: bool = True
    sort_order: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)

# Additional Metrics (Google Reviews, Leads, etc. - entered by HR)
class AdditionalMetric(BaseModel):
    id: Optional[str] = None
    metric_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    employee_id: str
    branch_id: Optional[str] = None
    metric_type: str  # "google_review", "lead", "customer_feedback", etc.
    value: float  # Rating for reviews, count for leads
    details: Optional[str] = None  # Additional notes
    date: datetime
    entered_by: str  # HR employee_id who entered this
    created_at: datetime = Field(default_factory=datetime.utcnow)

class AdditionalMetricCreate(BaseModel):
    employee_id: str
    branch_id: Optional[str] = None
    metric_type: str
    value: float
    details: Optional[str] = None
    date: datetime

# Notification Models
class Notification(BaseModel):
    id: Optional[str] = None
    notification_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    recipient_employee_id: str
    recipient_role: Optional[str] = None  # Target specific role (e.g., all HRs)
    title: str
    message: str
    notification_type: str  # form_published, form_approved, form_rejected, assessment_assigned, etc.
    reference_type: Optional[str] = None  # form, assessment, user
    reference_id: Optional[str] = None
    is_read: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

class NotificationCreate(BaseModel):
    recipient_employee_id: Optional[str] = None  # Specific user
    recipient_role: Optional[str] = None  # Target role (e.g., 'hr', 'coo')
    title: str
    message: str
    notification_type: str
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None


# ============ Sales Achievement & Dashboard APIs ============

@router.get("/incentive/employee/{employee_id}")
async def get_employee_incentive(employee_id: str, month: int = None, year: int = None):
    """Get incentive data for an employee from uploaded Excel data"""
    now = datetime.utcnow()
    m = month or now.month
    y = year or now.year
    incentives = await db.incentive_data.find(
        {"employee_id": employee_id, "month": m, "year": y}, {"_id": 0}
    ).to_list(100)
    total = sum(i.get("incentive_amount", 0) for i in incentives)
    return {"employee_id": employee_id, "month": m, "year": y, "total_incentive": total, "breakdown": incentives}



@router.post("/sales/record")
async def record_sales(sales_data: dict):
    """Record daily sales from ERP integration"""
    sales_record = {
        "employee_id": sales_data.get("employee_id"),
        "branch_id": sales_data.get("branch_id"),
        "date": datetime.fromisoformat(sales_data.get("date")) if sales_data.get("date") else datetime.utcnow(),
        "sales_amount": float(sales_data.get("sales_amount", 0)),
        "category": sales_data.get("category", "general"),
        "incentive_earned": float(sales_data.get("incentive_earned", 0)),
        "created_at": datetime.utcnow()
    }
    
    result = await db.sales_achievements.insert_one(sales_record)
    sales_record["id"] = str(result.inserted_id)
    sales_record.pop("_id", None)
    return sales_record

@router.get("/sales/employee/{employee_id}")
async def get_employee_sales(employee_id: str, month: int = None, year: int = None, period: str = "month"):
    """Get sales data for an employee - supports day/month/year views"""
    query = {"employee_id": employee_id}
    
    now = datetime.utcnow()
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now
    elif period == "month":
        month = month or now.month
        year = year or now.year
        start_date = datetime(year, month, 1)
        if month == 12:
            end_date = datetime(year + 1, 1, 1)
        else:
            end_date = datetime(year, month + 1, 1)
    elif period == "year":
        year = year or now.year
        start_date = datetime(year, 1, 1)
        end_date = datetime(year + 1, 1, 1)
    else:
        start_date = datetime(now.year, now.month, 1)
        end_date = now
    
    query["date"] = {"$gte": start_date, "$lt": end_date}
    
    sales = await db.sales_achievements.find(query).sort("date", 1).to_list(1000)
    
    total_sales = sum(s.get("sales_amount", 0) for s in sales)
    total_incentive = sum(s.get("incentive_earned", 0) for s in sales)
    
    # Get targets for comparison
    targets = await db.targets.find({
        "employee_id": employee_id,
        "month": month or now.month,
        "year": year or now.year
    }).to_list(10)
    
    total_target = sum(t.get("target_value", 0) for t in targets)
    achievement_percentage = (total_sales / total_target * 100) if total_target > 0 else 0
    
    # Daily breakdown for graphs
    daily_data = {}
    for s in sales:
        day_key = s["date"].strftime("%Y-%m-%d")
        if day_key not in daily_data:
            daily_data[day_key] = {"date": day_key, "sales": 0, "incentive": 0}
        daily_data[day_key]["sales"] += s.get("sales_amount", 0)
        daily_data[day_key]["incentive"] += s.get("incentive_earned", 0)
    
    return {
        "employee_id": employee_id,
        "period": period,
        "total_sales": total_sales,
        "total_target": total_target,
        "achievement_percentage": round(achievement_percentage, 2),
        "total_incentive": total_incentive,
        "daily_breakdown": list(daily_data.values()),
        "sales_count": len(sales)
    }

@router.get("/sales/team-ranking/{employee_id}")
async def get_team_ranking(employee_id: str):
    """Get employee's ranking within their team"""
    # Get employee's branch/manager
    employee = await db.users.find_one({"employee_id": employee_id})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    branch_id = employee.get("branch_id")
    now = datetime.utcnow()
    
    # Get all team members in same branch
    team_members = await db.users.find({
        "branch_id": branch_id,
        "role": "employee"
    }).to_list(100)
    
    # Calculate total sales for each team member this month
    rankings = []
    for member in team_members:
        sales = await db.sales_achievements.find({
            "employee_id": member["employee_id"],
            "date": {
                "$gte": datetime(now.year, now.month, 1),
                "$lt": datetime(now.year, now.month + 1, 1) if now.month < 12 else datetime(now.year + 1, 1, 1)
            }
        }).to_list(1000)
        
        total_sales = sum(s.get("sales_amount", 0) for s in sales)
        rankings.append({
            "employee_id": member["employee_id"],
            "name": member.get("name"),
            "total_sales": total_sales
        })
    
    # Sort by sales descending
    rankings.sort(key=lambda x: x["total_sales"], reverse=True)
    
    # Find employee's rank
    employee_rank = next((i + 1 for i, r in enumerate(rankings) if r["employee_id"] == employee_id), 0)
    
    return {
        "employee_id": employee_id,
        "rank": employee_rank,
        "total_team_members": len(rankings),
        "team_rankings": rankings[:10]  # Top 10
    }

@router.get("/sales/store/{branch_id}")
async def get_store_sales(branch_id: str, period: str = "month", month: int = None, year: int = None, employee_id: str = None):
    """Get total store sales - for Store Directors. Branch-scoped (v213.143)."""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    _allowed = await get_user_allowed_branches(db, employee_id)
    if _allowed is not None and normalize_branch(branch_id) not in set(_allowed):
        raise HTTPException(status_code=403, detail="You do not have access to this branch")
    now = datetime.utcnow()
    
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now
    elif period == "month":
        month = month or now.month
        year = year or now.year
        start_date = datetime(year, month, 1)
        end_date = datetime(year, month + 1, 1) if month < 12 else datetime(year + 1, 1, 1)
    elif period == "year":
        year = year or now.year
        start_date = datetime(year, 1, 1)
        end_date = datetime(year + 1, 1, 1)
    else:
        start_date = datetime(now.year, now.month, 1)
        end_date = now
    
    # Get all employees in this branch
    employees = await db.users.find({"branch_id": branch_id}).to_list(100)
    employee_ids = [e["employee_id"] for e in employees]
    
    # Get all sales for this branch
    sales = await db.sales_achievements.find({
        "branch_id": branch_id,
        "date": {"$gte": start_date, "$lt": end_date}
    }).to_list(10000)
    
    total_sales = sum(s.get("sales_amount", 0) for s in sales)
    total_incentive = sum(s.get("incentive_earned", 0) for s in sales)
    
    # Employee breakdown
    employee_sales = {}
    for s in sales:
        emp_id = s.get("employee_id")
        if emp_id not in employee_sales:
            emp = next((e for e in employees if e["employee_id"] == emp_id), {})
            employee_sales[emp_id] = {
                "employee_id": emp_id,
                "name": emp.get("name", "Unknown"),
                "profile_picture": emp.get("profile_picture"),  # Include profile picture
                "sales": 0,
                "incentive": 0
            }
        employee_sales[emp_id]["sales"] += s.get("sales_amount", 0)
        employee_sales[emp_id]["incentive"] += s.get("incentive_earned", 0)
    
    # Get store target
    branch = await db.branches.find_one({"branch_id": branch_id})
    store_target = branch.get("monthly_target", 0) if branch else 0
    
    # Daily breakdown
    daily_data = {}
    for s in sales:
        day_key = s["date"].strftime("%Y-%m-%d")
        if day_key not in daily_data:
            daily_data[day_key] = {"date": day_key, "sales": 0}
        daily_data[day_key]["sales"] += s.get("sales_amount", 0)
    
    return {
        "branch_id": branch_id,
        "branch_name": branch.get("name") if branch else branch_id,
        "period": period,
        "total_sales": total_sales,
        "store_target": store_target,
        "achievement_percentage": round((total_sales / store_target * 100) if store_target > 0 else 0, 2),
        "total_incentive": total_incentive,
        "employee_breakdown": list(employee_sales.values()),
        "daily_breakdown": list(daily_data.values())
    }

@router.get("/sales/total-retail")
async def get_total_retail_sales(period: str = "month", month: int = None, year: int = None, employee_id: str = None):
    """Get total retail sales - scoped by role.
    CEO/COO/superadmin: all stores. Director: their branches. Manager/employee: their branch.
    """
    now = datetime.utcnow()
    
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now
    elif period == "month":
        month = month or now.month
        year = year or now.year
        start_date = datetime(year, month, 1)
        end_date = datetime(year, month + 1, 1) if month < 12 else datetime(year + 1, 1, 1)
    elif period == "year":
        year = year or now.year
        start_date = datetime(year, 1, 1)
        end_date = datetime(year + 1, 1, 1)
    else:
        start_date = datetime(now.year, now.month, 1)
        end_date = now
    
    # Build query with optional branch scoping
    query = {"date": {"$gte": start_date, "$lt": end_date}}
    
    scope_label = "all"
    if employee_id:
        user = await db.users.find_one({"employee_id": employee_id})
        if user:
            role = user.get("role", "employee")
            if role in ("superadmin", "coo", "chairman", "md"):
                pass  # No filter — see all stores
            elif role == "director":
                # v213.143 — director scope = branches they DIRECT (director_id)
                # ∪ assigned_branches. NOT the stale stationed branch_id.
                branches = await db.branches.find({"director_id": employee_id}).to_list(100)
                branch_ids = [b.get("branch_id") for b in branches if b.get("branch_id")]
                for ab in (user.get("assigned_branches") or []):
                    if ab and ab not in branch_ids:
                        branch_ids.append(ab)
                if branch_ids:
                    query["branch_id"] = {"$in": branch_ids}
                    scope_label = "director"
            elif role in ("manager",):
                # Manager sees their branch only
                if user.get("branch_id"):
                    query["branch_id"] = user["branch_id"]
                    scope_label = "branch"
            else:
                # Employee sees their branch
                if user.get("branch_id"):
                    query["branch_id"] = user["branch_id"]
                    scope_label = "branch"
    
    # Fetch sales with scoped query
    sales = await db.sales_achievements.find(query).to_list(100000)
    
    total_sales = sum(s.get("sales_amount", 0) for s in sales)
    total_incentive = sum(s.get("incentive_earned", 0) for s in sales)
    
    # Store breakdown
    store_sales = {}
    branches = await db.branches.find().to_list(100)
    branch_map = {b["branch_id"]: b.get("name", b["branch_id"]) for b in branches}
    
    for s in sales:
        branch_id = s.get("branch_id")
        if branch_id not in store_sales:
            store_sales[branch_id] = {
                "branch_id": branch_id,
                "branch_name": branch_map.get(branch_id, branch_id),
                "sales": 0,
                "incentive": 0
            }
        store_sales[branch_id]["sales"] += s.get("sales_amount", 0)
        store_sales[branch_id]["incentive"] += s.get("incentive_earned", 0)
    
    # Also include uploaded sales_data (Excel-imported)
    sd_query = {}
    if "branch_id" in query:
        sd_query["branch_id"] = query["branch_id"]
    uploaded_sales = await db.sales_data.find(sd_query).to_list(100000)
    for s in uploaded_sales:
        branch_id = s.get("branch_id")
        if not branch_id:
            continue
        amount = float(s.get("sales_amount", 0))
        total_sales += amount
        if branch_id not in store_sales:
            store_sales[branch_id] = {
                "branch_id": branch_id,
                "branch_name": branch_map.get(branch_id, branch_id),
                "sales": 0,
                "incentive": 0
            }
        store_sales[branch_id]["sales"] += amount
    
    # Monthly breakdown (for year view)
    monthly_data = {}
    for s in sales:
        month_key = s["date"].strftime("%Y-%m")
        if month_key not in monthly_data:
            monthly_data[month_key] = {"month": month_key, "sales": 0}
        monthly_data[month_key]["sales"] += s.get("sales_amount", 0)
    
    # Daily breakdown (for month view)
    daily_data = {}
    for s in sales:
        day_key = s["date"].strftime("%Y-%m-%d")
        if day_key not in daily_data:
            daily_data[day_key] = {"date": day_key, "sales": 0}
        daily_data[day_key]["sales"] += s.get("sales_amount", 0)
    
    return {
        "period": period,
        "scope": scope_label,
        "total_sales": total_sales,
        "total_incentive": total_incentive,
        "store_breakdown": sorted(list(store_sales.values()), key=lambda x: x["sales"], reverse=True),
        "monthly_breakdown": list(monthly_data.values()),
        "daily_breakdown": list(daily_data.values())
    }

@router.get("/sales/branch-drilldown/{branch_id}")
async def get_branch_employee_sales(branch_id: str, period: str = "month", month: int = None, year: int = None, employee_id: str = None):
    """CEO/COO drill-down: Get employee-level sales breakdown for a specific branch. Branch-scoped (v213.143)."""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    _allowed = await get_user_allowed_branches(db, employee_id)
    if _allowed is not None and normalize_branch(branch_id) not in set(_allowed):
        raise HTTPException(status_code=403, detail="You do not have access to this branch")
    now = datetime.utcnow()
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_date = now
    elif period == "month":
        m = month or now.month
        y = year or now.year
        start_date = datetime(y, m, 1)
        end_date = datetime(y, m + 1, 1) if m < 12 else datetime(y + 1, 1, 1)
    elif period == "year":
        y = year or now.year
        start_date = datetime(y, 1, 1)
        end_date = datetime(y + 1, 1, 1)
    else:
        start_date = datetime(now.year, now.month, 1)
        end_date = now
    
    sales = await db.sales_achievements.find({
        "branch_id": branch_id,
        "date": {"$gte": start_date, "$lt": end_date}
    }).to_list(100000)
    
    # Group by employee
    emp_sales = {}
    for s in sales:
        eid = s.get("employee_id")
        if eid not in emp_sales:
            emp_sales[eid] = {"employee_id": eid, "name": "", "total_sales": 0, "total_incentive": 0, "categories": {}}
        emp_sales[eid]["total_sales"] += s.get("sales_amount", 0)
        emp_sales[eid]["total_incentive"] += s.get("incentive_earned", 0)
        cat = s.get("category", "general")
        emp_sales[eid]["categories"][cat] = emp_sales[eid]["categories"].get(cat, 0) + s.get("sales_amount", 0)
    
    # Get employee names
    emp_ids = list(emp_sales.keys())
    if emp_ids:
        employees = await db.users.find({"employee_id": {"$in": emp_ids}}, {"_id": 0, "employee_id": 1, "name": 1}).to_list(500)
        name_map = {e["employee_id"]: e.get("name", e["employee_id"]) for e in employees}
        for eid in emp_sales:
            emp_sales[eid]["name"] = name_map.get(eid, eid)
    
    # Also check sales_data collection (uploaded Excel data)
    uploaded_sales = await db.sales_data.find({"branch_id": branch_id}).to_list(10000)
    for s in uploaded_sales:
        eid = s.get("employee_id")
        if eid not in emp_sales:
            emp_sales[eid] = {"employee_id": eid, "name": eid, "total_sales": 0, "total_incentive": 0, "categories": {}}
        emp_sales[eid]["total_sales"] += float(s.get("sales_amount", 0))
        cat = s.get("category", "general")
        emp_sales[eid]["categories"][cat] = emp_sales[eid]["categories"].get(cat, 0) + float(s.get("sales_amount", 0))
    
    # Resolve names for any employees still missing names (from sales_data)
    missing_name_ids = [eid for eid, data in emp_sales.items() if data["name"] == eid]
    if missing_name_ids:
        extra_employees = await db.users.find({"employee_id": {"$in": missing_name_ids}}, {"_id": 0, "employee_id": 1, "name": 1}).to_list(500)
        for e in extra_employees:
            emp_sales[e["employee_id"]]["name"] = e.get("name", e["employee_id"])
    
    # Get branch info
    branch = await db.branches.find_one({"branch_id": branch_id}, {"_id": 0})
    branch_name = branch.get("name", branch_id) if branch else branch_id
    
    return {
        "branch_id": branch_id,
        "branch_name": branch_name,
        "period": period,
        "employee_breakdown": sorted(list(emp_sales.values()), key=lambda x: x["total_sales"], reverse=True)
    }

# ========== HR DASHBOARD (detailed) ==========

@router.get("/dashboard/hr-detailed")
async def get_hr_dashboard_detailed():
    """Get HR dashboard detailed statistics - employee counts, department stats, pending assessments"""
    
    # Total employees by role
    users = await db.users.find().to_list(1000)
    role_counts = {}
    dept_counts = {}
    
    for u in users:
        role = u.get("role", "unknown")
        dept = u.get("department", "Unassigned")
        
        role_counts[role] = role_counts.get(role, 0) + 1
        dept_counts[dept] = dept_counts.get(dept, 0) + 1
    
    # Pending assessments (forms assigned but not submitted)
    total_targets = await db.targets.count_documents({})
    completed_responses = await db.responses.count_documents({"status": {"$in": ["submitted", "approved"]}})
    pending_assessments = total_targets - completed_responses if total_targets > completed_responses else 0
    
    # Recent responses pending review
    pending_reviews = await db.responses.count_documents({"status": "pending_review"})
    
    # Forms count
    total_forms = await db.forms.count_documents({})
    published_forms = await db.forms.count_documents({"status": "published"})
    
    # Branches count  
    total_branches = await db.branches.count_documents({})
    
    # Departments count
    total_departments = await db.departments.count_documents({"is_active": True})
    
    # Recent activity - last 5 responses
    recent_responses = await db.responses.find().sort("submitted_at", -1).limit(5).to_list(5)
    recent_activity = []
    for r in recent_responses:
        user = await db.users.find_one({"employee_id": r.get("employee_id")})
        form = await db.forms.find_one({"form_id": r.get("form_id")})
        recent_activity.append({
            "type": "assessment",
            "employee_name": user.get("name") if user else "Unknown",
            "form_name": form.get("name") if form else "Unknown Form",
            "status": r.get("status"),
            "date": r.get("submitted_at").isoformat() if r.get("submitted_at") else None
        })
    
    return {
        "employee_stats": {
            "total": len(users),
            "by_role": role_counts,
            "by_department": dept_counts
        },
        "assessment_stats": {
            "total_forms": total_forms,
            "published_forms": published_forms,
            "pending_assessments": pending_assessments,
            "pending_reviews": pending_reviews
        },
        "organization": {
            "branches": total_branches,
            "departments": total_departments
        },
        "recent_activity": recent_activity
    }


# ========== PRODUCT CATEGORIES ==========
@router.get("/categories")
async def get_categories():
    """Get all product categories"""
    categories = await db.product_categories.find().sort("sort_order", 1).to_list(100)
    return [serialize_doc(c) for c in categories]

@router.post("/categories")
async def create_category(name: str, display_name: str, color: str = "#D4AF37"):
    """Create a new product category (HR only)"""
    category = {
        "category_id": str(uuid.uuid4()),
        "name": name.lower(),
        "display_name": display_name,
        "color": color,
        "is_active": True,
        "sort_order": await db.product_categories.count_documents({}) + 1,
        "created_at": datetime.utcnow()
    }
    result = await db.product_categories.insert_one(category)
    category["id"] = str(result.inserted_id)
    category.pop("_id", None)
    return category

# ========== ADDITIONAL METRICS (Google Reviews, Leads) ==========
@router.get("/metrics")
async def get_metrics(employee_id: Optional[str] = None, branch_id: Optional[str] = None, metric_type: Optional[str] = None):
    """Get additional metrics with optional filters"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if branch_id:
        query["branch_id"] = branch_id
    if metric_type:
        query["metric_type"] = metric_type
    
    metrics = await db.additional_metrics.find(query).sort("date", -1).to_list(500)
    return [serialize_doc(m) for m in metrics]

@router.post("/metrics")
async def create_metric(metric: AdditionalMetricCreate, entered_by: str):
    """Create a new additional metric (HR entry)"""
    metric_doc = {
        "metric_id": str(uuid.uuid4()),
        "employee_id": metric.employee_id,
        "branch_id": metric.branch_id,
        "metric_type": metric.metric_type,
        "value": metric.value,
        "details": metric.details,
        "date": metric.date,
        "entered_by": entered_by,
        "created_at": datetime.utcnow()
    }
    result = await db.additional_metrics.insert_one(metric_doc)
    metric_doc["id"] = str(result.inserted_id)
    return serialize_doc(metric_doc)

@router.get("/metrics/summary/{employee_id}")
async def get_employee_metrics_summary(employee_id: str):
    """Get metrics summary for an employee (reviews, leads, etc.)"""
    # Google Reviews
    reviews = await db.additional_metrics.find({
        "employee_id": employee_id,
        "metric_type": "google_review"
    }).to_list(500)
    
    avg_rating = sum(r.get("value", 0) for r in reviews) / len(reviews) if reviews else 0
    
    # Leads
    leads = await db.additional_metrics.find({
        "employee_id": employee_id,
        "metric_type": "lead"
    }).to_list(500)
    
    total_leads = sum(l.get("value", 0) for l in leads)
    
    return {
        "google_reviews": {
            "count": len(reviews),
            "average_rating": round(avg_rating, 2)
        },
        "leads": {
            "total": int(total_leads)
        }
    }

# ========== SALES BY CATEGORY ==========
@router.get("/sales/by-category")
async def get_sales_by_category(employee_id: Optional[str] = None, branch_id: Optional[str] = None, period: str = "month"):
    """Get sales breakdown by product category"""
    # Build date filter
    now = datetime.utcnow()
    if period == "day":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "month":
        start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif period == "year":
        start_date = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    # Build query
    query = {"date": {"$gte": start_date}}
    if employee_id:
        query["employee_id"] = employee_id
    if branch_id:
        query["branch_id"] = branch_id
    
    # Get sales
    sales = await db.sales_achievements.find(query).to_list(10000)
    
    # Get categories
    categories = await db.product_categories.find({"is_active": True}).sort("sort_order", 1).to_list(100)
    category_colors = {c["name"]: c.get("color", "#D4AF37") for c in categories}
    
    # Aggregate by category
    category_sales = {}
    total_sales = 0
    
    for s in sales:
        cat = s.get("category", "other").lower()
        if cat not in category_sales:
            category_sales[cat] = {
                "category": cat,
                "display_name": cat.title(),
                "sales": 0,
                "count": 0,
                "color": category_colors.get(cat, "#888888")
            }
        category_sales[cat]["sales"] += s.get("sales_amount", 0)
        category_sales[cat]["count"] += 1
        total_sales += s.get("sales_amount", 0)
    
    # Calculate percentages
    breakdown = []
    for cat_data in sorted(category_sales.values(), key=lambda x: x["sales"], reverse=True):
        cat_data["percentage"] = round((cat_data["sales"] / total_sales * 100) if total_sales > 0 else 0, 1)
        breakdown.append(cat_data)
    
    return {
        "period": period,
        "total_sales": total_sales,
        "breakdown": breakdown
    }

class SalesTargetItem(BaseModel):
    branch_id: str
    branch_name: str
    category: str  # 'gp' — single Gross Profit target per branch (simplified from gold/diamond/etc.)
    target: float
    month: int
    year: int

class SalesTargetsCreate(BaseModel):
    month: int
    year: int
    targets: List[SalesTargetItem]

@router.get("/sales-targets")
async def get_sales_targets(month: int, year: int):
    """Get sales targets for a specific month/year"""
    targets = await db.sales_targets.find(
        {"month": month, "year": year},
        {"_id": 0}
    ).to_list(500)
    
    return {"month": month, "year": year, "targets": targets}

@router.post("/sales-targets")
async def save_sales_targets(data: SalesTargetsCreate):
    """Save sales targets for a month/year (overwrites existing)"""
    # Delete existing targets for this month/year
    await db.sales_targets.delete_many({"month": data.month, "year": data.year})
    
    # Insert new targets
    if data.targets:
        targets_docs = []
        for t in data.targets:
            targets_docs.append({
                "branch_id": t.branch_id,
                "branch_name": t.branch_name,
                "category": t.category,
                "target": t.target,
                "month": data.month,
                "year": data.year,
                "created_at": datetime.utcnow().isoformat()
            })
        await db.sales_targets.insert_many(targets_docs)
    
    return {"message": f"Saved {len(data.targets)} targets for {data.month}/{data.year}"}

@router.get("/sales-targets/summary")
async def get_sales_targets_summary(branch_id: Optional[str] = None, year: Optional[int] = None):
    """Get summary of sales targets vs achieved"""
    current_year = year or datetime.utcnow().year
    
    query = {"year": current_year}
    if branch_id:
        query["branch_id"] = branch_id
    
    targets = await db.sales_targets.find(query, {"_id": 0}).to_list(500)
    
    # Group by category
    summary = {}
    for t in targets:
        cat = t.get("category")
        if cat not in summary:
            summary[cat] = {"target": 0, "achieved": 0}
        summary[cat]["target"] += t.get("target", 0)
        summary[cat]["achieved"] += t.get("achieved", 0)
    
    return {"year": current_year, "branch_id": branch_id, "summary": summary}


