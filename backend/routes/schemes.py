from fastapi import APIRouter, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime, timedelta
from bson import ObjectId
import uuid

from database import db
from helpers.serialize import serialize_doc
from helpers.permissions import SCHEME_INCENTIVE_PERCENTAGE, MIN_FIRST_INSTALLMENT, MIN_INSTALLMENTS_REQUIRED, MIN_DAYS_REQUIRED
from helpers.session_auth import current_actor, actor_rank
import io
from openpyxl import Workbook, load_workbook

router = APIRouter(prefix="/api", tags=["Schemes"])

_SCHEME_MONEY_ROLES = {"hr", "coo", "superadmin", "chairman", "md"}
_SCHEME_RECORD_FIELDS = {
    "employee_id", "employee_name", "store_branch", "customer_name", "scheme_type", "scheme_id", "invoice_date",
    "first_installment_amount", "total_scheme_value", "installments_paid", "scheme_status", "closure_date",
    "last_installment_date", "week_number", "year",
}


def _money_actor(request: Request) -> str:
    """Scheme incentive payments and record changes: HR and the leadership roles only (the HR screen's own rule). Returns the signed-in ID."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) >= 999 or (actor.get("role") or "").strip().lower() in _SCHEME_MONEY_ROLES:
        return str(actor["employee_id"])
    raise HTTPException(status_code=403, detail="Only HR or the leadership team can record or change scheme incentive payments")

class SchemeIncentiveRecord(BaseModel):
    employee_id: str
    employee_name: str
    store_branch: Optional[str] = None
    customer_name: str
    scheme_type: str  # "Golden Bonanza" or "Golden Future"
    scheme_id: str  # Unique identifier
    invoice_number: str
    invoice_date: str  # YYYY-MM-DD
    first_installment_amount: float
    total_scheme_value: Optional[float] = None
    installments_paid: int = 1
    scheme_status: str = "Active"  # Active, Closed, Completed
    closure_date: Optional[str] = None
    last_installment_date: Optional[str] = None
    week_number: Optional[int] = None
    year: Optional[int] = None

class SchemeIncentiveUpload(BaseModel):
    records: List[SchemeIncentiveRecord]
    uploaded_by: str

class SchemePaymentRecord(BaseModel):
    employee_id: str
    amount: float
    payment_date: str
    payment_reference: Optional[str] = None
    paid_by: str
    notes: Optional[str] = None
    incentive_type: Optional[str] = "scheme"  # "scheme", "sales", "bonus", "manual", "other"

# Scheme Target Models
class SchemeTargetCreate(BaseModel):
    branch_id: str
    employee_id: Optional[str] = None  # If None, it's a branch-level target
    scheme_type: str  # "Golden Bonanza", "Golden Future", "All"
    target_count: int  # Number of schemes to achieve
    target_amount: float  # Total scheme value target
    period_type: str  # "weekly", "monthly", "yearly"
    period_start: str  # YYYY-MM-DD
    period_end: str  # YYYY-MM-DD
    set_by: str  # Director/HR employee_id

class SchemePayoutBatch(BaseModel):
    payout_date: str  # YYYY-MM-DD
    period_start: str  # Start of period being paid
    period_end: str  # End of period being paid
    processed_by: str  # HR employee_id
    notes: Optional[str] = None


def calculate_scheme_incentive_status(record: dict) -> dict:
    """Calculate incentive status and amount for a scheme record"""
    first_installment = record.get("first_installment_amount", 0)
    installments_paid = record.get("installments_paid", 0)
    invoice_date_str = record.get("invoice_date")
    scheme_status = record.get("scheme_status", "Active")
    
    # Calculate incentive amount (5% of first installment if >= 100 AED)
    incentive_amount = 0
    if first_installment >= MIN_FIRST_INSTALLMENT:
        incentive_amount = first_installment * SCHEME_INCENTIVE_PERCENTAGE
    
    # Calculate days since invoice
    days_elapsed = 0
    if invoice_date_str:
        try:
            invoice_date = datetime.strptime(invoice_date_str, "%Y-%m-%d")
            days_elapsed = (datetime.utcnow() - invoice_date).days
        except Exception:
            pass
    
    # Determine eligibility status
    conditions_met = installments_paid >= MIN_INSTALLMENTS_REQUIRED and days_elapsed >= MIN_DAYS_REQUIRED
    
    if scheme_status == "Closed" and not conditions_met:
        # Customer closed early without meeting conditions - negative incentive
        status = "Negative"
        net_amount = -incentive_amount
    elif scheme_status == "Completed" or conditions_met:
        # Eligible for payout - either completed OR conditions met (regardless of Active/Closed status)
        status = "Eligible"
        net_amount = incentive_amount
    else:
        # Still pending - conditions not yet met
        status = "Pending"
        net_amount = incentive_amount  # Will be payable once conditions met
    
    return {
        "incentive_amount": round(incentive_amount, 2),
        "net_amount": round(net_amount, 2),
        "status": status,
        "days_elapsed": days_elapsed,
        "conditions_met": conditions_met,
        "installments_met": installments_paid >= MIN_INSTALLMENTS_REQUIRED,
        "days_met": days_elapsed >= MIN_DAYS_REQUIRED
    }

@router.get("/scheme-incentives")
async def get_all_scheme_incentives(
    employee_id: Optional[str] = None,
    status: Optional[str] = None,
    scheme_type: Optional[str] = None,
    year: Optional[int] = None,
    week: Optional[int] = None
):
    """Get all scheme incentive records with filters"""
    query = {}
    if employee_id:
        query["employee_id"] = employee_id
    if scheme_type:
        query["scheme_type"] = scheme_type
    if year:
        query["year"] = year
    if week:
        query["week_number"] = week
    
    records = await db.scheme_incentives.find(query).sort("invoice_date", -1).to_list(1000)
    
    # Calculate incentive status for each record
    result = []
    for record in records:
        incentive_calc = calculate_scheme_incentive_status(record)
        serialized = serialize_doc(record)
        serialized.update(incentive_calc)
        
        # Filter by status if provided
        if status and incentive_calc["status"] != status:
            continue
        
        result.append(serialized)
    
    return result

@router.get("/scheme-incentives/summary/{employee_id}")
async def get_employee_scheme_summary(employee_id: str):
    """Get scheme incentive summary for an employee"""
    records = await db.scheme_incentives.find({"employee_id": employee_id}).to_list(1000)
    payments = await db.scheme_incentive_payments.find({"employee_id": employee_id}).to_list(1000)
    
    total_schemes = len(records)
    total_first_installments = 0
    gross_incentive = 0
    pending_amount = 0
    eligible_amount = 0
    negative_amount = 0
    
    schemes_by_status = {"Active": 0, "Closed": 0, "Completed": 0}
    schemes_by_type = {"Golden Bonanza": 0, "Golden Future": 0}
    
    for record in records:
        first_installment = record.get("first_installment_amount", 0)
        total_first_installments += first_installment
        
        # Count by status and type
        scheme_status = record.get("scheme_status", "Active")
        scheme_type = record.get("scheme_type", "Unknown")
        schemes_by_status[scheme_status] = schemes_by_status.get(scheme_status, 0) + 1
        schemes_by_type[scheme_type] = schemes_by_type.get(scheme_type, 0) + 1
        
        # Calculate incentive
        incentive_calc = calculate_scheme_incentive_status(record)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            gross_incentive += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            pending_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Eligible":
            eligible_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            negative_amount += abs(incentive_calc["net_amount"])
    
    # Calculate total paid
    total_paid = sum(p.get("amount", 0) for p in payments)
    
    # Net payable = eligible - negative - already paid
    net_payable = eligible_amount - negative_amount
    balance_to_pay = max(0, net_payable - total_paid)
    
    return {
        "employee_id": employee_id,
        "total_schemes_enrolled": total_schemes,
        "schemes_by_status": schemes_by_status,
        "schemes_by_type": schemes_by_type,
        "total_first_installments": round(total_first_installments, 2),
        "gross_incentive_earned": round(gross_incentive, 2),
        "pending_amount": round(pending_amount, 2),
        "eligible_amount": round(eligible_amount, 2),
        "negative_deductions": round(negative_amount, 2),
        "net_payable": round(net_payable, 2),
        "total_paid": round(total_paid, 2),
        "balance_to_pay": round(balance_to_pay, 2)
    }

@router.get("/scheme-incentives/dashboard")
async def get_scheme_incentives_dashboard():
    """Get overall scheme incentives dashboard for HR"""
    records = await db.scheme_incentives.find({}).to_list(5000)
    payments = await db.scheme_incentive_payments.find({}).to_list(5000)
    
    # Group by employee
    employee_summaries = {}
    
    for record in records:
        emp_id = record.get("employee_id")
        if emp_id not in employee_summaries:
            employee_summaries[emp_id] = {
                "employee_id": emp_id,
                "employee_name": record.get("employee_name", "Unknown"),
                "store_branch": record.get("store_branch", "-"),
                "total_schemes": 0,
                "total_first_installments": 0,
                "gross_incentive": 0,
                "pending": 0,
                "eligible": 0,
                "negative": 0,
                "paid": 0
            }
        
        summary = employee_summaries[emp_id]
        summary["total_schemes"] += 1
        
        first_installment = record.get("first_installment_amount", 0)
        summary["total_first_installments"] += first_installment
        
        incentive_calc = calculate_scheme_incentive_status(record)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            summary["gross_incentive"] += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            summary["pending"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Eligible":
            summary["eligible"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            summary["negative"] += abs(incentive_calc["net_amount"])
    
    # Add payment info
    for payment in payments:
        emp_id = payment.get("employee_id")
        if emp_id in employee_summaries:
            employee_summaries[emp_id]["paid"] += payment.get("amount", 0)
    
    # Calculate balance for each
    result = []
    for emp_id, summary in employee_summaries.items():
        summary["net_payable"] = round(summary["eligible"] - summary["negative"], 2)
        summary["balance_to_pay"] = round(max(0, summary["net_payable"] - summary["paid"]), 2)
        # Round all values
        for key in ["total_first_installments", "gross_incentive", "pending", "eligible", "negative", "paid"]:
            summary[key] = round(summary[key], 2)
        result.append(summary)
    
    # Sort by balance_to_pay descending
    result.sort(key=lambda x: x["balance_to_pay"], reverse=True)
    
    # Calculate totals
    totals = {
        "total_employees": len(result),
        "total_schemes": sum(r["total_schemes"] for r in result),
        "total_first_installments": round(sum(r["total_first_installments"] for r in result), 2),
        "total_gross_incentive": round(sum(r["gross_incentive"] for r in result), 2),
        "total_pending": round(sum(r["pending"] for r in result), 2),
        "total_eligible": round(sum(r["eligible"] for r in result), 2),
        "total_negative": round(sum(r["negative"] for r in result), 2),
        "total_paid": round(sum(r["paid"] for r in result), 2),
        "total_balance": round(sum(r["balance_to_pay"] for r in result), 2)
    }
    
    return {
        "employees": result,
        "totals": totals
    }

# ============ Comprehensive Scheme Performance APIs ============

@router.get("/scheme-incentives/employee-performance/{employee_id}")
async def get_employee_scheme_performance(
    employee_id: str,
    period: str = "monthly",  # weekly, monthly, yearly
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None
):
    """Get comprehensive scheme performance for an employee"""
    from datetime import datetime
    
    now = datetime.utcnow()
    if not year:
        year = now.year
    if not month:
        month = now.month
    
    # Build date range based on period
    if period == "weekly":
        # Get current week's data
        start_of_week = now - timedelta(days=now.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        date_query = {
            "invoice_date": {
                "$gte": start_of_week.strftime("%Y-%m-%d"),
                "$lte": end_of_week.strftime("%Y-%m-%d")
            }
        }
    elif period == "monthly":
        # Get current month's data
        date_query = {
            "invoice_date": {
                "$gte": f"{year}-{month:02d}-01",
                "$lte": f"{year}-{month:02d}-31"
            }
        }
    else:  # yearly
        date_query = {
            "invoice_date": {
                "$gte": f"{year}-01-01",
                "$lte": f"{year}-12-31"
            }
        }
    
    # Get all schemes for this employee in the period
    query = {"employee_id": employee_id, **date_query}
    records = await db.scheme_incentives.find(query).to_list(1000)
    
    # Get all payments for this employee
    payments = await db.scheme_incentive_payments.find({"employee_id": employee_id}).to_list(500)
    total_paid = sum(p.get("amount", 0) for p in payments)
    
    # Get scheme targets for this employee
    target_query = {"employee_id": employee_id, "year": year}
    if period == "monthly":
        target_query["month"] = month
    targets = await db.scheme_targets.find(target_query).to_list(10)
    
    # Calculate performance metrics
    total_schemes = len(records)
    total_first_installments = sum(r.get("first_installment_amount", 0) for r in records)
    
    # Calculate incentive breakdown
    gross_incentive = 0
    pending_incentive = 0
    eligible_incentive = 0
    deducted_incentive = 0
    
    golden_bonanza_count = 0
    golden_future_count = 0
    golden_bonanza_value = 0
    golden_future_value = 0
    
    for record in records:
        incentive_calc = calculate_scheme_incentive_status(record)
        gross_incentive += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            pending_incentive += incentive_calc["incentive_amount"]
        elif incentive_calc["status"] == "Eligible":
            eligible_incentive += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            deducted_incentive += abs(incentive_calc["net_amount"])
        
        # Count by scheme type
        scheme_type = record.get("scheme_type", "")
        if "Bonanza" in scheme_type:
            golden_bonanza_count += 1
            golden_bonanza_value += record.get("first_installment_amount", 0)
        elif "Future" in scheme_type:
            golden_future_count += 1
            golden_future_value += record.get("first_installment_amount", 0)
    
    # Get target info
    target_count = 0
    target_amount = 0
    for t in targets:
        target_count += t.get("target_count", 0)
        target_amount += t.get("target_amount", 0)
    
    # Calculate net and balance
    net_earned = eligible_incentive - deducted_incentive
    balance_pending = max(0, net_earned - total_paid)
    
    return {
        "employee_id": employee_id,
        "period": period,
        "year": year,
        "month": month if period == "monthly" else None,
        
        # Targets
        "target": {
            "scheme_count": target_count,
            "scheme_amount": round(target_amount, 2)
        },
        
        # Achieved
        "achieved": {
            "total_schemes": total_schemes,
            "total_amount": round(total_first_installments, 2),
            "achievement_percentage": round((total_schemes / target_count * 100) if target_count > 0 else 0, 1)
        },
        
        # By Scheme Type
        "by_scheme_type": {
            "golden_bonanza": {
                "count": golden_bonanza_count,
                "value": round(golden_bonanza_value, 2)
            },
            "golden_future": {
                "count": golden_future_count,
                "value": round(golden_future_value, 2)
            }
        },
        
        # Incentive Breakdown
        "incentives": {
            "gross_earned": round(gross_incentive, 2),
            "pending": round(pending_incentive, 2),
            "eligible": round(eligible_incentive, 2),
            "deducted_early_close": round(deducted_incentive, 2),
            "net_earned": round(net_earned, 2)
        },
        
        # Payout Status
        "payout": {
            "total_received": round(total_paid, 2),
            "balance_pending": round(balance_pending, 2)
        }
    }

@router.get("/scheme-incentives/branch-performance/{branch_id}")
async def get_branch_scheme_performance(
    branch_id: str,
    period: str = "monthly",
    year: Optional[int] = None,
    month: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    """Branch performance — scheme PLUS sales+GP per employee.

    Date range resolution order:
      1. explicit `start_date` + `end_date` (YYYY-MM-DD) — used by the
         mobile date-range picker.
      2. fallback to `year` + `month` when month > 0 (single month).
      3. fallback to `year` only (full year).
      4. final fallback to current month.

    For every employee returned by the scheme aggregation we ALSO inject
    `total_sales`, `total_gp`, `gp_pct` from `sales_invoices` over the
    same window so the UI can show one unified row (Sales → GP → Scheme).
    """
    now = datetime.utcnow()

    # ---- 1. Resolve the date window the caller wants ---------------------
    if start_date and end_date:
        sd = start_date[:10]
        ed = end_date[:10]
    elif year and month and month > 0:
        sd = f"{year}-{month:02d}-01"
        # `-31` is fine — Mongo string comparison still works because dates
        # are stored ISO-8601 ("YYYY-MM-DD…").
        ed = f"{year}-{month:02d}-31"
    elif year:
        sd = f"{year}-01-01"
        ed = f"{year}-12-31"
    else:
        y = now.year
        m = now.month
        sd = f"{y}-{m:02d}-01"
        ed = f"{y}-{m:02d}-31"

    # ---- 2. Pull scheme records for this branch in the window -----------
    records = await db.scheme_incentives.find(
        {"store_branch": branch_id, "invoice_date": {"$gte": sd, "$lte": ed}}
    ).to_list(5000)
    
    # Group by employee
    employee_performance = {}
    for record in records:
        emp_id = record.get("employee_id")
        if emp_id not in employee_performance:
            employee_performance[emp_id] = {
                "employee_id": emp_id,
                "employee_name": record.get("employee_name", "Unknown"),
                "total_schemes": 0,
                "total_value": 0,
                "gross_incentive": 0,
                "eligible": 0,
                "pending": 0,
                "deducted": 0
            }
        
        emp = employee_performance[emp_id]
        emp["total_schemes"] += 1
        emp["total_value"] += record.get("first_installment_amount", 0)
        
        incentive_calc = calculate_scheme_incentive_status(record)
        emp["gross_incentive"] += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Eligible":
            emp["eligible"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Pending":
            emp["pending"] += incentive_calc["incentive_amount"]
        elif incentive_calc["status"] == "Negative":
            emp["deducted"] += abs(incentive_calc["net_amount"])
    
    # ---- 3. Sales + GP per salesperson over the same window -------------
    # Resolve every branch alias variant so the sales_invoices.branch match
    # works regardless of "AL X" vs "X" stored values. Reuses the canonical
    # alias map already used in sales_dashboard.
    try:
        from routes.sales_dashboard import get_all_variants, normalize_branch, BRANCH_CANONICAL_MAP
        from helpers.gp_expr import SAFE_GP_EXPR
    except Exception:
        get_all_variants = lambda x: {x}  # noqa: E731
        normalize_branch = lambda x: (x or "").upper().strip()  # noqa: E731
        BRANCH_CANONICAL_MAP = {}
        SAFE_GP_EXPR = {"$ifNull": ["$profit", 0]}  # safe fallback

    # v213.67 — Bulletproof branch matching. The Render PROD DB had several
    # rows with unexpected spellings ("ALKARAMA" no space, "Al-Karama" with
    # hyphen, "MUSSAFFAH " trailing space) that the previous matcher missed,
    # leaving every branch except HAMDAN reporting 0 sales. We now normalise
    # BOTH sides by stripping non-alphanumerics + uppercasing, then matching
    # against the canonical alias map.
    def _canon(s: str) -> str:
        return "".join(ch for ch in (s or "").upper() if ch.isalnum())

    target_canon = _canon(branch_id)
    target_canonical_name = normalize_branch(branch_id)  # e.g. "KARAMA" -> "KARAMA"

    # Pre-compute the canonical bucket each known alias belongs to.
    alias_canon_to_canonical = {_canon(k): v for k, v in BRANCH_CANONICAL_MAP.items()}
    # Add identity entries so "KARAMA" -> "KARAMA" works.
    for canon_name in set(BRANCH_CANONICAL_MAP.values()):
        alias_canon_to_canonical.setdefault(_canon(canon_name), canon_name)
    alias_canon_to_canonical.setdefault(target_canon, target_canonical_name)

    sales_branches = await db["sales_invoices"].distinct("branch")
    branch_variants = set(get_all_variants(target_canonical_name))
    for b in sales_branches:
        if not b:
            continue
        bc = _canon(b)
        # Three ways a stored value matches the requested branch:
        #   1. Identical canonical key ("KARAMA" / "karama" / "Karama ")
        #   2. Maps to the same canonical bucket via the alias table
        #      ("ALKARAMA" → "KARAMA", "MUSSAFFAH" → "MUSAFFAH")
        #   3. Stripping a leading "AL" yields the target canonical
        #      ("ALKARAMA" with no space → "KARAMA")
        if (
            bc == target_canon
            or alias_canon_to_canonical.get(bc) == target_canonical_name
            or (bc.startswith("AL") and bc[2:] == target_canon)
        ):
            branch_variants.add(b)

    sales_match = {
        "date": {"$gte": sd, "$lte": ed},
        "branch": {"$in": list(branch_variants)} if branch_variants else None,
    }
    if sales_match["branch"] is None:
        sales_match.pop("branch")

    sales_pipe = [
        {"$match": sales_match},
        {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
        {"$group": {
            "_id": {
                "name": {"$ifNull": ["$sales_person", ""]},
                "emp_id": {"$ifNull": ["$sales_person_id", None]},
            },
            "total_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "total_gp": {"$sum": "$_row_gp"},
            "total_pieces": {"$sum": {"$ifNull": ["$pcs", 0]}},
        }},
    ]
    sales_rows = await db["sales_invoices"].aggregate(sales_pipe).to_list(None)
    # Build two index keys: by employee_id (most reliable when the invoice
    # carries it) and by normalised salesperson name (the common case).
    sales_by_id: dict[str, dict] = {}
    sales_by_name: dict[str, dict] = {}
    for row in sales_rows:
        eid = (row["_id"].get("emp_id") or "").strip() if row["_id"].get("emp_id") else ""
        name_raw = (row["_id"].get("name") or "").strip()
        bucket = {
            "total_sales": round(row.get("total_sales") or 0, 2),
            "total_gp": round(row.get("total_gp") or 0, 2),
        }
        if eid:
            sales_by_id[eid] = bucket
        if name_raw:
            sales_by_name[name_raw.upper()] = bucket

    # ---- 4. Merge sales numbers into the scheme employee map -----------
    employees = list(employee_performance.values())
    # Resolve any salesperson rows that DON'T appear in scheme_incentives —
    # the user wants sales+GP visible even if the employee has no scheme.
    seen_emp_ids = {e["employee_id"] for e in employees}
    # Look up names→user docs in bulk to resolve missing employee_ids.
    user_docs = await db.users.find(
        {"is_active": {"$ne": False}, "branch_id": {"$exists": True}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1},
    ).to_list(None)
    name_to_eid = {(u.get("name") or "").upper(): u.get("employee_id") for u in user_docs}

    for sp_name, bucket in sales_by_name.items():
        eid = name_to_eid.get(sp_name)
        if eid and eid in seen_emp_ids:
            continue  # will be picked up by enrichment loop below
        # Add a new row for sales-only employees
        employees.append({
            "employee_id": eid or "",
            "employee_name": sp_name.title(),
            "total_schemes": 0,
            "total_value": 0,
            "gross_incentive": 0,
            "eligible": 0,
            "pending": 0,
            "deducted": 0,
            "_synthetic_from_sales": True,
        })

    # Enrich every employee row with the sales+GP buckets.
    for emp in employees:
        eid = emp.get("employee_id") or ""
        sp_name = (emp.get("employee_name") or "").upper()
        bucket = sales_by_id.get(eid) or sales_by_name.get(sp_name) or {}
        emp["total_sales"] = round(bucket.get("total_sales") or 0, 2)
        emp["total_gp"] = round(bucket.get("total_gp") or 0, 2)
        emp["gp_pct"] = (
            round((emp["total_gp"] / emp["total_sales"]) * 100, 2)
            if emp["total_sales"] > 0 else 0.0
        )
        # Round the scheme fields too (kept from old behaviour)
        emp["total_value"] = round(emp["total_value"], 2)
        emp["gross_incentive"] = round(emp["gross_incentive"], 2)
        emp["eligible"] = round(emp["eligible"], 2)
        emp["pending"] = round(emp["pending"], 2)
        emp["deducted"] = round(emp["deducted"], 2)
        emp["net_earned"] = round(emp["eligible"] - emp["deducted"], 2)

    # Sort by total_sales desc by default so the busiest reps are at the
    # top — the frontend can re-sort client-side.
    employees.sort(key=lambda x: x.get("total_sales", 0), reverse=True)

    # ---- 5. Branch totals ------------------------------------------------
    total_sales_all = round(sum(e["total_sales"] for e in employees), 2)
    total_gp_all = round(sum(e["total_gp"] for e in employees), 2)
    totals = {
        "total_schemes": sum(e["total_schemes"] for e in employees),
        "total_value": round(sum(e["total_value"] for e in employees), 2),
        "gross_incentive": round(sum(e["gross_incentive"] for e in employees), 2),
        "eligible": round(sum(e["eligible"] for e in employees), 2),
        "pending": round(sum(e["pending"] for e in employees), 2),
        "deducted": round(sum(e["deducted"] for e in employees), 2),
        "net_earned": round(sum(e["net_earned"] for e in employees), 2),
        # New — sales + GP at branch level so the mobile KPI tiles can show
        # them above the scheme tiles.
        "total_sales": total_sales_all,
        "total_gp": total_gp_all,
        "gp_pct": round((total_gp_all / total_sales_all) * 100, 2) if total_sales_all > 0 else 0.0,
    }

    return {
        "branch_id": branch_id,
        "period": period,
        "year": year,
        "month": month if period == "monthly" else None,
        "date_from": sd,
        "date_to": ed,
        "employees": employees,
        "totals": totals,
    }



@router.get("/scheme-incentives/branch-performance-pdf/{branch_id}")
async def export_branch_performance_pdf(
    branch_id: str,
    year: Optional[int] = None,
    month: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    """GET-based PDF download for the Branch Performance page.

    Same data as `/branch-performance/{branch_id}` but rendered as a PDF
    using the shared `helpers.pdf_table.generate_table_pdf` helper. The
    mobile button just opens this URL via `window.location.href` so the
    browser handles the file save natively — no POST, no axios, no CORS
    preflight headaches.
    """
    from helpers.pdf_table import generate_table_pdf
    from starlette.responses import Response
    import asyncio as _asyncio

    data = await get_branch_scheme_performance(
        branch_id=branch_id,
        period="monthly" if (month and month > 0) else "yearly",
        year=year,
        month=month,
        start_date=start_date,
        end_date=end_date,
    )
    totals = data.get("totals") or {}
    employees = data.get("employees") or []
    # v213.52 — canonical UAE DD/MM/YYYY date range (was raw ISO).
    from helpers.date_format import fmt_range
    period_label = fmt_range(data.get('date_from'), data.get('date_to'))

    summary = [
        ("Total Sales (AED)",  f"{(totals.get('total_sales') or 0):,.0f}"),
        ("Total GP (AED)",     f"{(totals.get('total_gp') or 0):,.0f}"),
        ("GP %",               f"{(totals.get('gp_pct') or 0):.2f}%"),
        ("Schemes",            f"{totals.get('total_schemes') or 0}"),
        ("Scheme Net (AED)",   f"{(totals.get('net_earned') or 0):,.0f}"),
    ]

    columns = ["#", "Employee", "ID", "Sales (AED)", "GP (AED)", "GP %",
               "Schemes", "Scheme Gross", "Scheme Net"]
    rows = []
    for i, e in enumerate(employees, start=1):
        rows.append([
            i,
            (e.get("employee_name") or "")[:32],
            e.get("employee_id") or "—",
            float(e.get("total_sales") or 0),
            float(e.get("total_gp") or 0),
            f"{e.get('gp_pct') or 0:.2f}%",
            int(e.get("total_schemes") or 0),
            float(e.get("gross_incentive") or 0),
            float(e.get("net_earned") or 0),
        ])

    pdf_bytes = await _asyncio.to_thread(
        generate_table_pdf,
        title=f"Branch Performance — {branch_id.upper()}",
        columns=columns,
        rows=rows,
        period_label=period_label,
        summary_kpis=summary,
        col_widths=[10, 50, 18, 25, 25, 15, 18, 25, 25],
        landscape_mode=True,
        note=f"Sorted by Sales desc. {len(rows)} salespeople in period.",
    )
    fname = f"branch_performance_{branch_id.lower()}_{(data.get('date_from') or '').replace('-','')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )

@router.post("/scheme-targets")
async def create_scheme_target(target: SchemeTargetCreate, request: Request):
    """Create scheme target for branch or employee"""
    target.set_by = _money_actor(request) if actor_rank(current_actor(request)) < 70 else str(current_actor(request)["employee_id"])   # directors and above, HR — recorded as the signed-in person
    target_data = target.dict()
    target_data["target_id"] = str(uuid.uuid4())
    target_data["created_at"] = datetime.utcnow()
    
    await db.scheme_targets.insert_one(target_data)
    target_data.pop("_id", None)
    return target_data

@router.get("/scheme-targets")
async def get_scheme_targets(
    branch_id: Optional[str] = None,
    employee_id: Optional[str] = None,
    year: Optional[int] = None,
    month: Optional[int] = None
):
    """Get scheme targets with filters"""
    query = {}
    if branch_id:
        query["branch_id"] = branch_id
    if employee_id:
        query["employee_id"] = employee_id
    if year:
        query["year"] = year
    if month:
        query["month"] = month
    
    targets = await db.scheme_targets.find(query, {"_id": 0}).to_list(100)
    return targets

@router.post("/scheme-incentives/process-payout")
async def process_scheme_payout(payout: SchemePayoutBatch, request: Request):
    """Process payout for a batch of scheme incentives"""
    payout.processed_by = _money_actor(request)
    # Get all eligible schemes in the period
    records = await db.scheme_incentives.find({
        "invoice_date": {
            "$gte": payout.period_start,
            "$lte": payout.period_end
        }
    }).to_list(5000)
    
    # Calculate eligible amounts per employee
    employee_payouts = {}
    for record in records:
        incentive_calc = calculate_scheme_incentive_status(record)
        if incentive_calc["status"] == "Eligible":
            emp_id = record.get("employee_id")
            if emp_id not in employee_payouts:
                employee_payouts[emp_id] = {
                    "employee_id": emp_id,
                    "employee_name": record.get("employee_name", "Unknown"),
                    "amount": 0,
                    "scheme_count": 0
                }
            employee_payouts[emp_id]["amount"] += incentive_calc["net_amount"]
            employee_payouts[emp_id]["scheme_count"] += 1
    
    # Create payment records
    payments_created = []
    for emp_id, payout_info in employee_payouts.items():
        if payout_info["amount"] > 0:
            payment_record = {
                "payment_id": str(uuid.uuid4()),
                "employee_id": emp_id,
                "amount": round(payout_info["amount"], 2),
                "payment_date": payout.payout_date,
                "period_start": payout.period_start,
                "period_end": payout.period_end,
                "paid_by": payout.processed_by,
                "notes": payout.notes,
                "incentive_type": "scheme",
                "created_at": datetime.utcnow()
            }
            await db.scheme_incentive_payments.insert_one(payment_record)
            payment_record.pop("_id", None)
            payments_created.append(payment_record)
    
    return {
        "message": f"Payout processed for {len(payments_created)} employees",
        "total_amount": round(sum(p["amount"] for p in payments_created), 2),
        "payments": payments_created
    }
async def upload_scheme_incentives(file: UploadFile = File(...), uploaded_by: str = "system"):
    """Upload scheme incentives from Excel file - also handles payment data if present"""
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Please upload an Excel file (.xlsx or .xls)")
    
    try:
        contents = await file.read()
        workbook = load_workbook(io.BytesIO(contents))
        sheet = workbook.active
        
        # Get headers from first row
        headers = [cell.value.lower().replace(" ", "_") if cell.value else f"col_{i}" 
                   for i, cell in enumerate(sheet[1])]
        
        records_added = 0
        records_updated = 0
        payments_recorded = 0
        errors = []
        
        for row_idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
            try:
                # Create record dict from row
                record_data = dict(zip(headers, row))
                
                # Skip empty rows
                if not record_data.get("employee_id") or not record_data.get("invoice_number"):
                    continue
                
                # Parse and validate data
                invoice_date = record_data.get("invoice_date")
                if isinstance(invoice_date, datetime):
                    invoice_date = invoice_date.strftime("%Y-%m-%d")
                elif invoice_date:
                    invoice_date = str(invoice_date)[:10]
                
                closure_date = record_data.get("closure_date")
                if isinstance(closure_date, datetime):
                    closure_date = closure_date.strftime("%Y-%m-%d")
                elif closure_date:
                    closure_date = str(closure_date)[:10]
                
                last_installment_date = record_data.get("last_installment_date")
                if isinstance(last_installment_date, datetime):
                    last_installment_date = last_installment_date.strftime("%Y-%m-%d")
                elif last_installment_date:
                    last_installment_date = str(last_installment_date)[:10]
                
                # Calculate week number and year from invoice date
                week_number = None
                year = None
                if invoice_date:
                    try:
                        inv_dt = datetime.strptime(invoice_date, "%Y-%m-%d")
                        week_number = inv_dt.isocalendar()[1]
                        year = inv_dt.year
                    except Exception:
                        pass
                
                # Generate scheme_id if not provided
                scheme_id = record_data.get("scheme_id") or f"SCH-{record_data.get('invoice_number')}"
                
                document = {
                    "employee_id": str(record_data.get("employee_id", "")).strip(),
                    "employee_name": str(record_data.get("employee_name", "")).strip(),
                    "store_branch": str(record_data.get("store_branch", "")).strip() if record_data.get("store_branch") else None,
                    "customer_name": str(record_data.get("customer_name", "")).strip(),
                    "scheme_type": str(record_data.get("scheme_type", "")).strip(),
                    "scheme_id": scheme_id,
                    "invoice_number": str(record_data.get("invoice_number", "")).strip(),
                    "invoice_date": invoice_date,
                    "first_installment_amount": float(record_data.get("first_installment_amount", 0) or 0),
                    "total_scheme_value": float(record_data.get("total_scheme_value", 0) or 0) if record_data.get("total_scheme_value") else None,
                    "installments_paid": int(record_data.get("installments_paid", 1) or 1),
                    "scheme_status": str(record_data.get("scheme_status", "Active")).strip(),
                    "closure_date": closure_date if closure_date else None,
                    "last_installment_date": last_installment_date if last_installment_date else None,
                    "week_number": week_number,
                    "year": year,
                    "uploaded_by": uploaded_by,
                    "uploaded_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }
                
                # Upsert based on invoice_number
                result = await db.scheme_incentives.update_one(
                    {"invoice_number": document["invoice_number"]},
                    {"$set": document},
                    upsert=True
                )
                
                if result.upserted_id:
                    records_added += 1
                else:
                    records_updated += 1
                
                # Check if payment data is present in this row
                payment_amount = record_data.get("payment_amount") or record_data.get("paid_amount")
                if payment_amount and float(payment_amount) > 0:
                    payment_date = record_data.get("payment_date")
                    if isinstance(payment_date, datetime):
                        payment_date = payment_date.strftime("%Y-%m-%d")
                    elif payment_date:
                        payment_date = str(payment_date)[:10]
                    else:
                        payment_date = datetime.utcnow().strftime("%Y-%m-%d")
                    
                    payment_reference = record_data.get("payment_reference") or record_data.get("reference_number") or f"UPLOAD-{datetime.utcnow().strftime('%Y%m%d')}"
                    
                    payment_doc = {
                        "employee_id": document["employee_id"],
                        "amount": float(payment_amount),
                        "payment_date": payment_date,
                        "reference_number": str(payment_reference).strip(),
                        "payment_method": str(record_data.get("payment_method", "Bank Transfer")).strip(),
                        "notes": f"Payment via Excel upload - Invoice: {document['invoice_number']}",
                        "recorded_by": uploaded_by,
                        "created_at": datetime.utcnow()
                    }
                    
                    # Check for duplicate payment (same employee, same reference)
                    existing_payment = await db.scheme_incentive_payments.find_one({
                        "employee_id": payment_doc["employee_id"],
                        "reference_number": payment_doc["reference_number"]
                    })
                    
                    if not existing_payment:
                        await db.scheme_incentive_payments.insert_one(payment_doc)
                        payments_recorded += 1
                    
            except Exception as e:
                errors.append(f"Row {row_idx}: {str(e)}")
        
        return {
            "success": True,
            "records_added": records_added,
            "records_updated": records_updated,
            "payments_recorded": payments_recorded,
            "total_processed": records_added + records_updated,
            "errors": errors[:10] if errors else []  # Return first 10 errors
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")

@router.post("/scheme-incentives/payment")
async def record_scheme_payment(payment: SchemePaymentRecord, request: Request):
    """Record a payment made to an employee for scheme incentives"""
    payment.paid_by = _money_actor(request)   # the signed-in person, never the name the client sent
    payment_doc = {
        "employee_id": payment.employee_id,
        "amount": payment.amount,
        "payment_date": payment.payment_date,
        "payment_reference": payment.payment_reference,
        "paid_by": payment.paid_by,
        "notes": payment.notes,
        "incentive_type": payment.incentive_type or "scheme",
        "created_at": datetime.utcnow()
    }
    
    result = await db.scheme_incentive_payments.insert_one(payment_doc)
    
    return {
        "success": True,
        "payment_id": str(result.inserted_id),
        "message": f"Payment of {payment.amount} AED recorded for {payment.employee_id}"
    }

@router.get("/scheme-incentives/payments/{employee_id}")
async def get_employee_payments(employee_id: str):
    """Get all payments made to an employee"""
    payments = await db.scheme_incentive_payments.find(
        {"employee_id": employee_id}
    ).sort("payment_date", -1).to_list(100)
    
    return [serialize_doc(p) for p in payments]

@router.get("/scheme-incentives/template")
async def download_scheme_template():
    """Download Excel template for scheme incentive upload"""
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Scheme Incentives"
    
    # Define headers
    headers = [
        "employee_id", "employee_name", "store_branch", "customer_name",
        "scheme_type", "invoice_number", "invoice_date", "first_installment_amount",
        "total_scheme_value", "installments_paid", "scheme_status", 
        "closure_date", "last_installment_date"
    ]
    
    # Style definitions
    header_fill = PatternFill(start_color="C04365", end_color="C04365", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    # Write headers
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border
    
    # Add sample data
    sample_data = [
        ["EMP001", "Ahmed Ali", "Dubai Mall", "John Doe", "Golden Bonanza", 
         "INV-2024-001", "2024-01-15", 500, 5000, 4, "Active", "", "2024-04-15"],
        ["EMP002", "Sara Khan", "Marina Mall", "Jane Smith", "Golden Future",
         "INV-2024-002", "2024-02-01", 1000, 10000, 2, "Active", "", "2024-03-01"],
        ["EMP001", "Ahmed Ali", "Dubai Mall", "Bob Wilson", "Golden Bonanza",
         "INV-2024-003", "2023-10-01", 200, 2000, 5, "Completed", "", "2024-02-01"],
        ["EMP003", "Mohammed Hassan", "City Center", "Alice Brown", "Golden Future",
         "INV-2024-004", "2024-01-20", 150, 1500, 1, "Closed", "2024-02-15", "2024-01-20"],
    ]
    
    for row_idx, row_data in enumerate(sample_data, 2):
        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = thin_border
    
    # Adjust column widths
    column_widths = [12, 18, 15, 18, 15, 18, 12, 22, 18, 16, 14, 12, 20]
    for col, width in enumerate(column_widths, 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = width
    
    # Add instructions sheet
    instructions = wb.create_sheet("Instructions")
    instructions_content = [
        ["Scheme Incentive Upload Instructions"],
        [""],
        ["Column Descriptions:"],
        ["employee_id", "Employee ID (required) - Must match system employee ID"],
        ["employee_name", "Employee Name (required)"],
        ["store_branch", "Store/Branch name (optional)"],
        ["customer_name", "Customer Name (required)"],
        ["scheme_type", "Scheme Type (required) - 'Golden Bonanza' or 'Golden Future'"],
        ["invoice_number", "Invoice Number (required) - Unique identifier"],
        ["invoice_date", "Invoice/Enrollment Date (required) - Format: YYYY-MM-DD"],
        ["first_installment_amount", "First Installment Amount in AED (required)"],
        ["total_scheme_value", "Total Scheme Value in AED (optional)"],
        ["installments_paid", "Number of installments paid so far (default: 1)"],
        ["scheme_status", "Status: Active, Closed, or Completed (default: Active)"],
        ["closure_date", "Date customer closed (if applicable) - Format: YYYY-MM-DD"],
        ["last_installment_date", "Last installment payment date - Format: YYYY-MM-DD"],
        [""],
        ["Incentive Rules:"],
        ["- 5% of first installment (if >= 100 AED)"],
        ["- Conditions: Minimum 3 installments AND 90 days from invoice date"],
        ["- If customer closes before conditions met: Negative incentive (deducted)"],
    ]
    
    for row_idx, content in enumerate(instructions_content, 1):
        if isinstance(content, list):
            for col_idx, value in enumerate(content, 1):
                instructions.cell(row=row_idx, column=col_idx, value=value)
        else:
            instructions.cell(row=row_idx, column=1, value=content)
    
    instructions.column_dimensions['A'].width = 25
    instructions.column_dimensions['B'].width = 60
    
    # Save to bytes
    output = io.BytesIO()
    try:
        from helpers.excel_branding import brand_all_sheets
        brand_all_sheets(wb, title="Scheme Incentive Template", subtitle="Nishka Jewellery · UAE", span_cols=13)
    except Exception:
        pass
    wb.save(output)
    output.seek(0)
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=scheme_incentive_template.xlsx"}
    )

# ===================== BULK PAYMENT APIS =====================

class BulkPaymentItem(BaseModel):
    employee_id: str
    amount: float
    
class BulkPaymentRequest(BaseModel):
    payments: List[BulkPaymentItem]
    payment_date: str
    reference_number: str
    payment_method: str = "Bank Transfer"
    notes: Optional[str] = None
    recorded_by: str

@router.get("/scheme-incentives/pending-by-branch")
async def get_pending_payments_by_branch(branch_id: Optional[str] = None):
    """Get all employees with pending scheme incentive balance, grouped by branch"""
    # Get all scheme incentive records
    records = await db.scheme_incentives.find({}).to_list(5000)
    payments = await db.scheme_incentive_payments.find({}).to_list(5000)
    
    # Group payments by employee
    payments_by_employee = {}
    for p in payments:
        emp_id = p.get("employee_id")
        if emp_id not in payments_by_employee:
            payments_by_employee[emp_id] = 0
        payments_by_employee[emp_id] += p.get("amount", 0)
    
    # Calculate balance for each employee
    employee_balances = {}
    for record in records:
        emp_id = record.get("employee_id")
        branch = record.get("store_branch")
        emp_name = record.get("employee_name")
        
        if emp_id not in employee_balances:
            employee_balances[emp_id] = {
                "employee_id": emp_id,
                "employee_name": emp_name,
                "branch": branch,
                "gross_incentive": 0,
                "eligible_amount": 0,
                "pending_amount": 0,
                "negative_amount": 0,
                "scheme_count": 0
            }
        
        incentive_calc = calculate_scheme_incentive_status(record)
        first_installment = record.get("first_installment_amount", 0)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            employee_balances[emp_id]["gross_incentive"] += incentive_calc["incentive_amount"]
        
        employee_balances[emp_id]["scheme_count"] += 1
        
        if incentive_calc["status"] == "Eligible":
            employee_balances[emp_id]["eligible_amount"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Pending":
            employee_balances[emp_id]["pending_amount"] += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            employee_balances[emp_id]["negative_amount"] += abs(incentive_calc["net_amount"])
    
    # Calculate balance to pay
    result_by_branch = {}
    for emp_id, data in employee_balances.items():
        total_paid = payments_by_employee.get(emp_id, 0)
        net_payable = data["eligible_amount"] - data["negative_amount"]
        balance = max(0, net_payable - total_paid)
        
        if balance > 0:  # Only include employees with pending balance
            branch = data["branch"] or "Unknown"
            
            # Filter by branch if specified
            if branch_id and branch != branch_id:
                continue
            
            if branch not in result_by_branch:
                result_by_branch[branch] = {
                    "branch": branch,
                    "employees": [],
                    "total_balance": 0
                }
            
            employee_data = {
                "employee_id": emp_id,
                "employee_name": data["employee_name"],
                "scheme_count": data["scheme_count"],
                "gross_incentive": round(data["gross_incentive"], 2),
                "eligible_amount": round(data["eligible_amount"], 2),
                "total_paid": round(total_paid, 2),
                "balance_to_pay": round(balance, 2)
            }
            
            result_by_branch[branch]["employees"].append(employee_data)
            result_by_branch[branch]["total_balance"] += balance
    
    # Sort employees within each branch by balance
    for branch in result_by_branch.values():
        branch["employees"].sort(key=lambda x: x["balance_to_pay"], reverse=True)
        branch["total_balance"] = round(branch["total_balance"], 2)
        branch["employee_count"] = len(branch["employees"])
    
    # Sort branches by total balance
    branches = sorted(result_by_branch.values(), key=lambda x: x["total_balance"], reverse=True)
    
    # Calculate grand totals
    grand_total = sum(b["total_balance"] for b in branches)
    total_employees = sum(b["employee_count"] for b in branches)
    
    return {
        "branches": branches,
        "summary": {
            "total_branches": len(branches),
            "total_employees_with_balance": total_employees,
            "grand_total_balance": round(grand_total, 2)
        }
    }

@router.post("/scheme-incentives/bulk-payment")
async def process_bulk_payment(request: BulkPaymentRequest, http_request: Request):
    """Process bulk payment for multiple employees at once"""
    request.recorded_by = _money_actor(http_request)
    if not request.payments:
        raise HTTPException(status_code=400, detail="No payments provided")
    
    successful = 0
    failed = []
    total_amount = 0
    
    for payment in request.payments:
        try:
            payment_doc = {
                "employee_id": payment.employee_id,
                "amount": payment.amount,
                "payment_date": request.payment_date,
                "reference_number": request.reference_number,
                "payment_method": request.payment_method,
                "notes": request.notes or f"Bulk payment - {len(request.payments)} employees",
                "recorded_by": request.recorded_by,
                "bulk_payment": True,
                "created_at": datetime.utcnow()
            }
            
            await db.scheme_incentive_payments.insert_one(payment_doc)
            successful += 1
            total_amount += payment.amount
            
        except Exception as e:
            failed.append({
                "employee_id": payment.employee_id,
                "error": str(e)
            })
    
    return {
        "success": True,
        "payments_processed": successful,
        "payments_failed": len(failed),
        "total_amount_paid": round(total_amount, 2),
        "reference_number": request.reference_number,
        "failed_payments": failed[:10] if failed else []
    }

@router.get("/scheme-incentives/payment-template")
async def download_payment_template(branch_id: Optional[str] = None):
    """Download Excel template with pending balances for bulk payment"""
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    # Get pending balances
    pending_data = await get_pending_payments_by_branch(branch_id)
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Pending Payments"
    
    # Headers
    headers = ["Employee ID", "Employee Name", "Branch", "Eligible Amount", "Already Paid", 
               "Balance Due", "Payment Amount", "Payment Reference", "Payment Method", "Notes"]
    
    header_fill = PatternFill(start_color="C04365", end_color="C04365", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border
    
    # Data rows
    row_idx = 2
    for branch in pending_data["branches"]:
        for emp in branch["employees"]:
            ws.cell(row=row_idx, column=1, value=emp["employee_id"]).border = thin_border
            ws.cell(row=row_idx, column=2, value=emp["employee_name"]).border = thin_border
            ws.cell(row=row_idx, column=3, value=branch["branch"]).border = thin_border
            ws.cell(row=row_idx, column=4, value=emp["eligible_amount"]).border = thin_border
            ws.cell(row=row_idx, column=5, value=emp["total_paid"]).border = thin_border
            ws.cell(row=row_idx, column=6, value=emp["balance_to_pay"]).border = thin_border
            # Payment amount - default to balance due
            ws.cell(row=row_idx, column=7, value=emp["balance_to_pay"]).border = thin_border
            ws.cell(row=row_idx, column=8, value="").border = thin_border  # Reference
            ws.cell(row=row_idx, column=9, value="Bank Transfer").border = thin_border  # Method
            ws.cell(row=row_idx, column=10, value="").border = thin_border  # Notes
            row_idx += 1
    
    # Adjust column widths
    widths = [12, 20, 15, 15, 12, 12, 15, 18, 15, 25]
    for col, width in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = width
    
    # Summary at bottom
    row_idx += 1
    ws.cell(row=row_idx, column=5, value="TOTAL:").font = Font(bold=True)
    ws.cell(row=row_idx, column=6, value=pending_data["summary"]["grand_total_balance"]).font = Font(bold=True)
    
    output = io.BytesIO()
    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title="Bulk Payment Template", subtitle=f"Branch: {branch_id or 'All'}", span_cols=max(ws.max_column, 10))
    except Exception:
        pass
    wb.save(output)
    output.seek(0)
    
    filename = f"payment_template_{branch_id or 'all_branches'}_{datetime.utcnow().strftime('%d%m%Y')}.xlsx"
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.post("/scheme-incentives/upload-payments")
async def upload_bulk_payments(request: Request, file: UploadFile = File(...), recorded_by: str = "system"):
    """Upload bulk payments from Excel file"""
    recorded_by = _money_actor(request)
    
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Please upload an Excel file")
    
    try:
        contents = await file.read()
        workbook = load_workbook(io.BytesIO(contents))
        sheet = workbook.active
        
        headers = [cell.value.lower().replace(" ", "_") if cell.value else f"col_{i}" 
                   for i, cell in enumerate(sheet[1])]
        
        payments_recorded = 0
        skipped = 0
        errors = []
        total_amount = 0
        
        for row_idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
            try:
                data = dict(zip(headers, row))
                
                employee_id = data.get("employee_id")
                payment_amount = data.get("payment_amount") or data.get("amount")
                
                if not employee_id or not payment_amount or float(payment_amount) <= 0:
                    skipped += 1
                    continue
                
                payment_date = data.get("payment_date")
                if isinstance(payment_date, datetime):
                    payment_date = payment_date.strftime("%Y-%m-%d")
                else:
                    payment_date = datetime.utcnow().strftime("%Y-%m-%d")
                
                payment_doc = {
                    "employee_id": str(employee_id).strip(),
                    "amount": float(payment_amount),
                    "payment_date": payment_date,
                    "reference_number": str(data.get("payment_reference", "") or data.get("reference_number", "")).strip() or f"UPLOAD-{datetime.utcnow().strftime('%Y%m%d%H%M')}",
                    "payment_method": str(data.get("payment_method", "Bank Transfer")).strip(),
                    "notes": str(data.get("notes", "")).strip() or "Uploaded via Excel",
                    "recorded_by": recorded_by,
                    "uploaded": True,
                    "created_at": datetime.utcnow()
                }
                
                await db.scheme_incentive_payments.insert_one(payment_doc)
                payments_recorded += 1
                total_amount += payment_doc["amount"]
                
            except Exception as e:
                errors.append(f"Row {row_idx}: {str(e)}")
        
        return {
            "success": True,
            "payments_recorded": payments_recorded,
            "rows_skipped": skipped,
            "total_amount": round(total_amount, 2),
            "errors": errors[:10] if errors else []
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")

@router.get("/scheme-incentives/payment-history")
async def get_payment_history(
    branch_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 100
):
    """Get payment history with filters"""
    query = {}
    
    if start_date:
        query["payment_date"] = {"$gte": start_date}
    if end_date:
        if "payment_date" in query:
            query["payment_date"]["$lte"] = end_date
        else:
            query["payment_date"] = {"$lte": end_date}
    
    payments = await db.scheme_incentive_payments.find(query).sort("created_at", -1).to_list(limit)
    
    # Get employee info for branch filtering
    if branch_id:
        # Get employees from this branch
        branch_employees = await db.scheme_incentives.find(
            {"store_branch": branch_id}
        ).distinct("employee_id")
        
        payments = [p for p in payments if p.get("employee_id") in branch_employees]
    
    return {
        "payments": [serialize_doc(p) for p in payments],
        "total_count": len(payments),
        "total_amount": round(sum(p.get("amount", 0) for p in payments), 2)
    }

@router.delete("/scheme-incentives/payment/{payment_id}")
async def delete_payment(payment_id: str, request: Request):
    """Delete a payment record (for corrections)"""
    _money_actor(request)
    try:
        result = await db.scheme_incentive_payments.delete_one({"_id": ObjectId(payment_id)})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Payment not found")
        return {"success": True, "message": "Payment deleted"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# ===================== END BULK PAYMENT APIS =====================

@router.delete("/scheme-incentives/{invoice_number}")
async def delete_scheme_record(invoice_number: str, request: Request):
    """Delete a scheme incentive record"""
    _money_actor(request)
    result = await db.scheme_incentives.delete_one({"invoice_number": invoice_number})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"success": True, "message": f"Record {invoice_number} deleted"}

@router.put("/scheme-incentives/{invoice_number}")
async def update_scheme_record(invoice_number: str, updates: dict, request: Request):
    """Update a scheme incentive record"""
    by = _money_actor(request)
    updates = {k: v for k, v in (updates or {}).items() if k in _SCHEME_RECORD_FIELDS and not isinstance(v, (dict, list))}
    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update — only the scheme record's own fields can be changed")
    updates["updated_at"] = datetime.utcnow()
    updates["updated_by"] = by
    result = await db.scheme_incentives.update_one(
        {"invoice_number": invoice_number},
        {"$set": updates}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"success": True, "message": f"Record {invoice_number} updated"}

@router.get("/scheme-incentives/employee-report/{employee_id}")
async def get_employee_scheme_report(employee_id: str):
    """Get detailed scheme incentive report for an employee (for HR view)"""
    records = await db.scheme_incentives.find({"employee_id": employee_id}).sort("invoice_date", -1).to_list(1000)
    payments = await db.scheme_incentive_payments.find({"employee_id": employee_id}).sort("payment_date", -1).to_list(100)
    
    if not records:
        return {
            "employee_id": employee_id,
            "employee_name": "Unknown",
            "summary": {
                "total_schemes": 0,
                "active_schemes": 0,
                "completed_schemes": 0,
                "early_closures": 0,
                "total_first_installments": 0,
                "gross_incentive": 0,
                "pending_amount": 0,
                "eligible_amount": 0,
                "negative_deductions": 0,
                "total_paid": 0,
                "balance_to_pay": 0,
                "running_balance": 0
            },
            "schemes_by_type": {},
            "schemes_by_month": [],
            "records": [],
            "payments": []
        }
    
    employee_name = records[0].get("employee_name", "Unknown")
    store_branch = records[0].get("store_branch", "-")
    
    # Calculate statistics
    total_schemes = len(records)
    active_schemes = 0
    completed_schemes = 0
    early_closures = 0
    total_first_installments = 0
    gross_incentive = 0
    pending_amount = 0
    eligible_amount = 0
    negative_deductions = 0
    
    schemes_by_type = {"Golden Bonanza": 0, "Golden Future": 0}
    schemes_by_month = {}
    
    processed_records = []
    
    for record in records:
        scheme_status = record.get("scheme_status", "Active")
        scheme_type = record.get("scheme_type", "Unknown")
        first_installment = record.get("first_installment_amount", 0)
        invoice_date = record.get("invoice_date", "")
        
        # Count by status
        if scheme_status == "Active":
            active_schemes += 1
        elif scheme_status == "Completed":
            completed_schemes += 1
        elif scheme_status == "Closed":
            # Check if it was early closure
            incentive_calc = calculate_scheme_incentive_status(record)
            if not incentive_calc["conditions_met"]:
                early_closures += 1
        
        # Count by type
        if scheme_type in schemes_by_type:
            schemes_by_type[scheme_type] += 1
        
        # Count by month
        if invoice_date:
            month_key = invoice_date[:7]  # YYYY-MM
            if month_key not in schemes_by_month:
                schemes_by_month[month_key] = {"month": month_key, "count": 0, "first_installments": 0, "incentive": 0}
            schemes_by_month[month_key]["count"] += 1
            schemes_by_month[month_key]["first_installments"] += first_installment
        
        total_first_installments += first_installment
        
        # Calculate incentive
        incentive_calc = calculate_scheme_incentive_status(record)
        
        if first_installment >= MIN_FIRST_INSTALLMENT:
            gross_incentive += incentive_calc["incentive_amount"]
            if invoice_date:
                month_key = invoice_date[:7]
                if month_key in schemes_by_month:
                    schemes_by_month[month_key]["incentive"] += incentive_calc["incentive_amount"]
        
        if incentive_calc["status"] == "Pending":
            pending_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Eligible":
            eligible_amount += incentive_calc["net_amount"]
        elif incentive_calc["status"] == "Negative":
            negative_deductions += abs(incentive_calc["net_amount"])
        
        # Add to processed records
        serialized = serialize_doc(record)
        serialized.update(incentive_calc)
        processed_records.append(serialized)
    
    # Calculate totals
    total_paid = sum(p.get("amount", 0) for p in payments)
    net_payable = eligible_amount - negative_deductions
    balance_to_pay = max(0, net_payable - total_paid)
    
    # Running balance includes pending amounts that will become eligible
    running_balance = balance_to_pay + pending_amount - negative_deductions
    
    # Sort schemes by month
    sorted_months = sorted(schemes_by_month.values(), key=lambda x: x["month"], reverse=True)
    
    return {
        "employee_id": employee_id,
        "employee_name": employee_name,
        "store_branch": store_branch,
        "summary": {
            "total_schemes": total_schemes,
            "active_schemes": active_schemes,
            "completed_schemes": completed_schemes,
            "early_closures": early_closures,
            "total_first_installments": round(total_first_installments, 2),
            "gross_incentive": round(gross_incentive, 2),
            "pending_amount": round(pending_amount, 2),
            "eligible_amount": round(eligible_amount, 2),
            "negative_deductions": round(negative_deductions, 2),
            "total_paid": round(total_paid, 2),
            "balance_to_pay": round(balance_to_pay, 2),
            "running_balance": round(running_balance, 2)
        },
        "schemes_by_type": schemes_by_type,
        "schemes_by_month": sorted_months,
        "records": processed_records,
        "payments": [serialize_doc(p) for p in payments]
    }

@router.get("/scheme-incentives/branch-summary")
async def get_branch_scheme_summary():
    """Get scheme incentive summary by branch for HR dashboard"""
    records = await db.scheme_incentives.find({}).to_list(5000)
    
    branch_data = {}
    
    for record in records:
        branch = record.get("store_branch") or "Unknown"
        if branch not in branch_data:
            branch_data[branch] = {
                "branch": branch,
                "total_schemes": 0,
                "total_first_installments": 0,
                "gross_incentive": 0,
                "early_closures": 0,
                "employees": set()
            }
        
        branch_data[branch]["total_schemes"] += 1
        branch_data[branch]["total_first_installments"] += record.get("first_installment_amount", 0)
        branch_data[branch]["employees"].add(record.get("employee_id"))
        
        if record.get("scheme_status") == "Closed":
            incentive_calc = calculate_scheme_incentive_status(record)
            if not incentive_calc["conditions_met"]:
                branch_data[branch]["early_closures"] += 1
        
        if record.get("first_installment_amount", 0) >= MIN_FIRST_INSTALLMENT:
            branch_data[branch]["gross_incentive"] += record.get("first_installment_amount", 0) * SCHEME_INCENTIVE_PERCENTAGE
    
    # Convert sets to counts and round values
    result = []
    for branch, data in branch_data.items():
        result.append({
            "branch": branch,
            "total_schemes": data["total_schemes"],
            "total_employees": len(data["employees"]),
            "total_first_installments": round(data["total_first_installments"], 2),
            "gross_incentive": round(data["gross_incentive"], 2),
            "early_closures": data["early_closures"]
        })
    
    result.sort(key=lambda x: x["total_schemes"], reverse=True)
    return result

# Notification Routes
