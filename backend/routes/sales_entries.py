"""
Sales Entries routes.
Store manual or ERP-synced sales data per employee/branch/month.
Used by the Incentive Auto-Calculator to compute incentive payouts.
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, Dict, List
from datetime import datetime, timezone
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc

router = APIRouter(prefix="/api/sales-entries", tags=["Sales Entries"])
logger = logging.getLogger(__name__)

COLLECTION = "sales_entries"


# --- Pydantic Models ---

class CategorySales(BaseModel):
    num_bills: int = 0
    gross_weight_gm: float = 0
    net_weight_gm: float = 0
    total_amount: float = 0
    making_charge: float = 0
    gross_profit: float = 0


class SalesEntryCreate(BaseModel):
    employee_id: str
    branch_id: str
    period_month: int = Field(..., ge=1, le=12)
    period_year: int = Field(..., ge=2020, le=2099)
    source: str = Field(default="manual", description="manual or erp")
    
    gold: Optional[CategorySales] = CategorySales()
    diamond: Optional[CategorySales] = CategorySales()
    uncut: Optional[CategorySales] = CategorySales()
    precious: Optional[CategorySales] = CategorySales()
    platinum: Optional[CategorySales] = CategorySales()
    silver: Optional[CategorySales] = CategorySales()
    
    target_amount: float = 0
    notes: Optional[str] = None


class SalesEntryUpdate(BaseModel):
    gold: Optional[CategorySales] = None
    diamond: Optional[CategorySales] = None
    uncut: Optional[CategorySales] = None
    precious: Optional[CategorySales] = None
    platinum: Optional[CategorySales] = None
    silver: Optional[CategorySales] = None
    target_amount: Optional[float] = None
    status: Optional[str] = None
    notes: Optional[str] = None


# --- Helpers ---

def compute_totals(data: dict) -> dict:
    """Compute aggregate totals from category data."""
    categories = ["gold", "diamond", "uncut", "precious", "platinum", "silver"]
    total_bills = 0
    total_sales = 0
    total_gross_profit = 0
    total_making_charge = 0
    total_gross_weight = 0
    total_net_weight = 0
    
    for cat in categories:
        cat_data = data.get(cat, {})
        if isinstance(cat_data, dict):
            total_bills += cat_data.get("num_bills", 0)
            total_sales += cat_data.get("total_amount", 0)
            total_gross_profit += cat_data.get("gross_profit", 0)
            total_making_charge += cat_data.get("making_charge", 0)
            total_gross_weight += cat_data.get("gross_weight_gm", 0)
            total_net_weight += cat_data.get("net_weight_gm", 0)
    
    target_amount = data.get("target_amount", 0)
    target_pct = (total_sales / target_amount * 100) if target_amount > 0 else 0
    
    return {
        "total_bills": total_bills,
        "total_sales": round(total_sales, 2),
        "total_gross_profit": round(total_gross_profit, 2),
        "total_making_charge": round(total_making_charge, 2),
        "total_gross_weight_gm": round(total_gross_weight, 3),
        "total_net_weight_gm": round(total_net_weight, 3),
        "target_achievement_pct": round(target_pct, 2),
    }


# --- Endpoints ---

@router.get("")
async def list_sales_entries(
    branch_id: Optional[str] = None,
    employee_id: Optional[str] = None,
    month: Optional[int] = None,
    year: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 50,
    skip: int = 0
):
    """List sales entries with filters."""
    query = {}
    if branch_id:
        query["branch_id"] = branch_id
    if employee_id:
        query["employee_id"] = employee_id
    if month:
        query["period_month"] = month
    if year:
        query["period_year"] = year
    if status:
        query["status"] = status
    
    entries = []
    async for doc in db[COLLECTION].find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit):
        entries.append(doc)
    
    total = await db[COLLECTION].count_documents(query)
    return {"entries": entries, "total": total}


@router.get("/{entry_id}")
async def get_sales_entry(entry_id: str):
    """Get a specific sales entry."""
    entry = await db[COLLECTION].find_one({"entry_id": entry_id}, {"_id": 0})
    if not entry:
        raise HTTPException(status_code=404, detail="Sales entry not found")
    return {"entry": entry}


@router.post("")
async def create_sales_entry(data: SalesEntryCreate, created_by: str = Query(...)):
    """Create a new sales entry (manual or ERP)."""
    # Check for existing entry for same employee/branch/month/year
    existing = await db[COLLECTION].find_one({
        "employee_id": data.employee_id,
        "branch_id": data.branch_id,
        "period_month": data.period_month,
        "period_year": data.period_year
    })
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Entry already exists for employee {data.employee_id} in {data.period_month}/{data.period_year}. Use PUT to update."
        )
    
    # Lookup employee and branch names
    user = await db.users.find_one({"employee_id": data.employee_id}, {"_id": 0, "name": 1, "branch": 1})
    branch = await db.branches.find_one({"branch_id": data.branch_id}, {"_id": 0, "name": 1})
    
    doc = {
        "entry_id": str(uuid.uuid4())[:8],
        "employee_id": data.employee_id,
        "employee_name": user.get("name", "") if user else "",
        "branch_id": data.branch_id,
        "branch_name": branch.get("name", "") if branch else "",
        "period_month": data.period_month,
        "period_year": data.period_year,
        "source": data.source,
        "gold": data.gold.dict() if data.gold else {},
        "diamond": data.diamond.dict() if data.diamond else {},
        "uncut": data.uncut.dict() if data.uncut else {},
        "precious": data.precious.dict() if data.precious else {},
        "platinum": data.platinum.dict() if data.platinum else {},
        "silver": data.silver.dict() if data.silver else {},
        "target_amount": data.target_amount,
        "notes": data.notes,
        "status": "draft",
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    
    # Compute totals
    totals = compute_totals(doc)
    doc.update(totals)
    
    await db[COLLECTION].insert_one(doc)
    doc.pop("_id", None)
    logger.info(f"Sales entry created for {data.employee_id} ({data.period_month}/{data.period_year}) by {created_by}")
    return {"message": "Sales entry created", "entry": doc}


@router.put("/{entry_id}")
async def update_sales_entry(entry_id: str, data: SalesEntryUpdate, updated_by: str = Query(...)):
    """Update a sales entry."""
    existing = await db[COLLECTION].find_one({"entry_id": entry_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Sales entry not found")
    
    update_data = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            if isinstance(value, BaseModel):
                update_data[field] = value.dict()
            else:
                update_data[field] = value
    
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    update_data["updated_by"] = updated_by
    
    await db[COLLECTION].update_one(
        {"entry_id": entry_id},
        {"$set": update_data}
    )
    
    # Recompute totals
    updated = await db[COLLECTION].find_one({"entry_id": entry_id})
    totals = compute_totals(updated)
    await db[COLLECTION].update_one(
        {"entry_id": entry_id},
        {"$set": totals}
    )
    
    final = await db[COLLECTION].find_one({"entry_id": entry_id}, {"_id": 0})
    return {"message": "Sales entry updated", "entry": final}


@router.delete("/{entry_id}")
async def delete_sales_entry(entry_id: str, deleted_by: str = Query(...)):
    """Delete a sales entry."""
    result = await db[COLLECTION].delete_one({"entry_id": entry_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Sales entry not found")
    return {"message": "Sales entry deleted"}


@router.post("/{entry_id}/calculate")
async def calculate_incentive_for_entry(entry_id: str):
    """Calculate incentive for a saved sales entry using the incentive settings engine."""
    entry = await db[COLLECTION].find_one({"entry_id": entry_id}, {"_id": 0})
    if not entry:
        raise HTTPException(status_code=404, detail="Sales entry not found")
    
    # Import the calculation function
    from routes.incentive_settings import get_incentive_for_branch, DEFAULT_CATEGORY_CONFIG, DEFAULT_TARGET_SLABS
    
    setting_resp = await get_incentive_for_branch(entry["branch_id"])
    setting = setting_resp["setting"]
    cat_cfg = setting.get("category_config", DEFAULT_CATEGORY_CONFIG)
    
    # Compute totals from entry
    gold_grams = entry.get("gold", {}).get("net_weight_gm", 0)
    diamond_val = entry.get("diamond", {}).get("total_amount", 0)
    precious_val = entry.get("precious", {}).get("total_amount", 0)
    uncut_val = entry.get("uncut", {}).get("total_amount", 0)
    num_bills = entry.get("total_bills", 0)
    total_sales = entry.get("total_sales", 0)
    gp_collected = entry.get("total_gross_profit", 0)
    target_pct = entry.get("target_achievement_pct", 0)
    
    # Find matching slab
    matched_slab = None
    for slab in setting.get("target_slabs", DEFAULT_TARGET_SLABS):
        min_a = slab["min_achievement"]
        max_a = slab.get("max_achievement")
        if max_a is None:
            if target_pct >= min_a:
                matched_slab = slab
                break
        elif min_a <= target_pct <= max_a:
            matched_slab = slab
            break
    
    if not matched_slab:
        matched_slab = setting.get("target_slabs", DEFAULT_TARGET_SLABS)[0]
    
    # Calculate per category
    breakdown = {}
    
    # Gold (fils per gram)
    gold_rate = matched_slab.get("gold_fills_per_gm", 0)
    if cat_cfg.get("gold", {}).get("enabled", True) and gold_rate > 0 and gold_grams > 0:
        gold_fils = gold_grams * gold_rate
        gold_aed = gold_fils / 100
        breakdown["gold"] = {"grams": gold_grams, "rate": gold_rate, "fils": gold_fils, "aed": round(gold_aed, 2), "included": True}
    else:
        breakdown["gold"] = {"grams": gold_grams, "rate": gold_rate, "fils": 0, "aed": 0, "included": False}
    
    # Diamond, Precious, Uncut (% of sale value)
    for cat_name, cat_val, rate_key in [
        ("diamond", diamond_val, "diamond_pct"),
        ("precious", precious_val, "precious_pct"),
        ("uncut", uncut_val, "uncut_pct"),
    ]:
        rate = matched_slab.get(rate_key, 0)
        enabled = cat_cfg.get(cat_name, {}).get("enabled", True)
        if enabled and rate > 0 and cat_val > 0:
            inc = cat_val * (rate / 100)
            breakdown[cat_name] = {"sale_value": cat_val, "pct": rate, "aed": round(inc, 2), "included": True}
        else:
            breakdown[cat_name] = {"sale_value": cat_val, "pct": rate, "aed": 0, "included": False}
    
    # Bills
    bills_rate = matched_slab.get("bills_incentive_per_bill", 0)
    if cat_cfg.get("bills", {}).get("enabled", True) and bills_rate > 0 and num_bills > 0:
        bills_inc = num_bills * bills_rate
        breakdown["bills"] = {"count": num_bills, "rate": bills_rate, "aed": round(bills_inc, 2), "included": True}
    else:
        breakdown["bills"] = {"count": num_bills, "rate": bills_rate, "aed": 0, "included": False}
    
    # Platinum + Silver (not in standard incentive slabs - shown for info only)
    platinum_val = entry.get("platinum", {}).get("total_amount", 0)
    silver_val = entry.get("silver", {}).get("total_amount", 0)
    breakdown["platinum"] = {"sale_value": platinum_val, "aed": 0, "included": False, "note": "No incentive slab configured"}
    breakdown["silver"] = {"sale_value": silver_val, "aed": 0, "included": False, "note": "No incentive slab configured"}
    
    subtotal = sum(cat.get("aed", 0) for cat in breakdown.values() if cat.get("included"))
    
    # GP Bonus
    gp_bonus_aed = 0
    gp_bonus_pct = 0
    gp_pct_achieved = (gp_collected / total_sales * 100) if total_sales > 0 else 0
    if cat_cfg.get("gp_bonus", {}).get("enabled", True) and setting.get("gp_slabs"):
        for gp_slab in setting["gp_slabs"]:
            min_gp = gp_slab["min_gp_pct"]
            max_gp = gp_slab.get("max_gp_pct")
            if max_gp is None:
                if gp_pct_achieved >= min_gp:
                    gp_bonus_pct = gp_slab["bonus_pct"]
                    break
            elif min_gp <= gp_pct_achieved <= max_gp:
                gp_bonus_pct = gp_slab["bonus_pct"]
                break
        if gp_bonus_pct > 0:
            gp_bonus_aed = total_sales * (gp_bonus_pct / 100)
    
    breakdown["gp_bonus"] = {
        "gp_collected": gp_collected,
        "gp_pct": round(gp_pct_achieved, 2),
        "bonus_pct": gp_bonus_pct,
        "aed": round(gp_bonus_aed, 2),
        "included": gp_bonus_pct > 0
    }
    
    total_incentive = subtotal + gp_bonus_aed
    
    result = {
        "setting_used": setting.get("name", "Default"),
        "target_achievement_pct": target_pct,
        "matched_slab": matched_slab,
        "breakdown": breakdown,
        "subtotal_aed": round(subtotal, 2),
        "gp_bonus_aed": round(gp_bonus_aed, 2),
        "total_incentive_aed": round(total_incentive, 2),
        "calculated_at": datetime.now(timezone.utc).isoformat()
    }
    
    # Save result to entry
    await db[COLLECTION].update_one(
        {"entry_id": entry_id},
        {"$set": {
            "incentive_result": result,
            "total_incentive_aed": round(total_incentive, 2),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    return {
        "entry_id": entry_id,
        "employee_id": entry["employee_id"],
        "employee_name": entry.get("employee_name", ""),
        "branch_name": entry.get("branch_name", ""),
        "period": f"{entry['period_month']}/{entry['period_year']}",
        **result
    }


@router.post("/quick-calculate")
async def quick_calculate(
    branch_id: str = Query(...),
    gold_net_weight_gm: float = Query(0),
    diamond_sale_value: float = Query(0),
    precious_sale_value: float = Query(0),
    uncut_sale_value: float = Query(0),
    platinum_sale_value: float = Query(0),
    silver_sale_value: float = Query(0),
    num_bills: int = Query(0),
    total_sales: float = Query(0),
    gross_profit: float = Query(0),
    target_amount: float = Query(0)
):
    """Quick incentive calculation without saving — for real-time simulation."""
    from routes.incentive_settings import get_incentive_for_branch, DEFAULT_CATEGORY_CONFIG, DEFAULT_TARGET_SLABS
    
    setting_resp = await get_incentive_for_branch(branch_id)
    setting = setting_resp["setting"]
    cat_cfg = setting.get("category_config", DEFAULT_CATEGORY_CONFIG)
    
    actual_total = total_sales if total_sales > 0 else (
        gold_net_weight_gm + diamond_sale_value + precious_sale_value + uncut_sale_value + platinum_sale_value + silver_sale_value
    )
    target_pct = (actual_total / target_amount * 100) if target_amount > 0 else 0
    
    matched_slab = None
    for slab in setting.get("target_slabs", DEFAULT_TARGET_SLABS):
        min_a = slab["min_achievement"]
        max_a = slab.get("max_achievement")
        if max_a is None:
            if target_pct >= min_a:
                matched_slab = slab
                break
        elif min_a <= target_pct <= max_a:
            matched_slab = slab
            break
    
    if not matched_slab:
        matched_slab = setting.get("target_slabs", DEFAULT_TARGET_SLABS)[0]
    
    breakdown = {}
    
    # Gold
    gold_rate = matched_slab.get("gold_fills_per_gm", 0)
    if cat_cfg.get("gold", {}).get("enabled", True) and gold_rate > 0 and gold_net_weight_gm > 0:
        gold_aed = (gold_net_weight_gm * gold_rate) / 100
        breakdown["gold"] = {"value": gold_net_weight_gm, "rate": f"{gold_rate} fils/gm", "aed": round(gold_aed, 2)}
    else:
        breakdown["gold"] = {"value": gold_net_weight_gm, "rate": f"{gold_rate} fils/gm", "aed": 0}
    
    for cat_name, cat_val, rate_key in [
        ("diamond", diamond_sale_value, "diamond_pct"),
        ("precious", precious_sale_value, "precious_pct"),
        ("uncut", uncut_sale_value, "uncut_pct"),
    ]:
        rate = matched_slab.get(rate_key, 0)
        if cat_cfg.get(cat_name, {}).get("enabled", True) and rate > 0 and cat_val > 0:
            breakdown[cat_name] = {"value": cat_val, "rate": f"{rate}%", "aed": round(cat_val * rate / 100, 2)}
        else:
            breakdown[cat_name] = {"value": cat_val, "rate": f"{rate}%", "aed": 0}
    
    bills_rate = matched_slab.get("bills_incentive_per_bill", 0)
    if cat_cfg.get("bills", {}).get("enabled", True) and bills_rate > 0 and num_bills > 0:
        breakdown["bills"] = {"value": num_bills, "rate": f"{bills_rate} AED/bill", "aed": round(num_bills * bills_rate, 2)}
    else:
        breakdown["bills"] = {"value": num_bills, "rate": f"{bills_rate} AED/bill", "aed": 0}
    
    breakdown["platinum"] = {"value": platinum_sale_value, "rate": "N/A", "aed": 0}
    breakdown["silver"] = {"value": silver_sale_value, "rate": "N/A", "aed": 0}
    
    subtotal = sum(cat.get("aed", 0) for cat in breakdown.values())
    
    # GP Bonus
    gp_bonus_aed = 0
    gp_pct = (gross_profit / actual_total * 100) if actual_total > 0 else 0
    if cat_cfg.get("gp_bonus", {}).get("enabled", True) and setting.get("gp_slabs"):
        for gp_slab in setting["gp_slabs"]:
            min_gp = gp_slab["min_gp_pct"]
            max_gp = gp_slab.get("max_gp_pct")
            if max_gp is None:
                if gp_pct >= min_gp:
                    gp_bonus_aed = actual_total * (gp_slab["bonus_pct"] / 100)
                    break
            elif min_gp <= gp_pct <= max_gp:
                gp_bonus_aed = actual_total * (gp_slab["bonus_pct"] / 100)
                break
    
    return {
        "target_amount": target_amount,
        "total_sales": round(actual_total, 2),
        "target_achievement_pct": round(target_pct, 2),
        "matched_slab_range": f"{matched_slab['min_achievement']}% - {matched_slab.get('max_achievement', '100+')}%",
        "breakdown": breakdown,
        "subtotal_aed": round(subtotal, 2),
        "gp_bonus_aed": round(gp_bonus_aed, 2),
        "total_incentive_aed": round(subtotal + gp_bonus_aed, 2)
    }
