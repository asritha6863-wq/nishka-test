"""
Incentive Settings routes.
Configurable slab-based incentive structure for jewellery sales.
Supports global (all branches) or per-branch customization.
Categories: Gold, Diamond, Precious, Uncut, Bills (customer count).
Each category can be enabled/disabled and marked mandatory/non-mandatory.
Zero value in any category = that category is skipped in calculation.
"""
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime, timezone
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.session_auth import actor_id

router = APIRouter(prefix="/api/incentive-settings", tags=["Incentive Settings"])
logger = logging.getLogger(__name__)

COLLECTION = "incentive_settings"

# Roles allowed to manage incentive settings (SuperAdmin + HR)
ALLOWED_ROLES = ["superadmin", "hr"]


# --- Pydantic Models ---

class CategoryConfig(BaseModel):
    gold: dict = Field(default={"enabled": True, "mandatory": False})
    diamond: dict = Field(default={"enabled": True, "mandatory": False})
    precious: dict = Field(default={"enabled": True, "mandatory": False})
    uncut: dict = Field(default={"enabled": True, "mandatory": False})
    bills: dict = Field(default={"enabled": True, "mandatory": False})
    gp_bonus: dict = Field(default={"enabled": True, "mandatory": False})

class TargetSlab(BaseModel):
    min_achievement: float = Field(..., description="Min target achievement % (inclusive)")
    max_achievement: Optional[float] = Field(None, description="Max target achievement % (exclusive). None = unlimited")
    # Legacy fields — kept for backwards compatibility on older settings rows.
    gold_fills_per_gm: float = Field(0, description="AED per gram of gold sold (legacy field name kept for back-compat). 0 = not considered")
    diamond_pct: float = Field(0, description="% of diamond making/sale. 0 = not considered")
    precious_pct: float = Field(0, description="% of precious stone making/sale. 0 = not considered")
    uncut_pct: float = Field(0, description="% of uncut stone making/sale. 0 = not considered")
    bills_incentive_per_bill: float = Field(0, description="AED per bill/customer. 0 = not considered")
    # New fields driven by the 08/05/2026 'Monthly Sales & Scheme Incentive Policy'.
    gold_gp_rate: float = Field(0, description="% of gold GROSS PROFIT awarded as incentive (NEW, replaces a portion of legacy gold_fills_per_gm logic).")
    other_gp_rate: float = Field(0, description="% applied to combined diamond+precious+uncut GP (NEW, supersedes individual pct fields when set).")
    pieces_aed: float = Field(0, description="Flat AED per piece sold (NEW, uses Pcs column from sales upload).")
    description: Optional[str] = Field(None, description="Human label, e.g. 'Entry Level', 'Top Performer'.")

class GPSlab(BaseModel):
    min_gp_pct: float = Field(..., description="Min GP achievement % (inclusive)")
    max_gp_pct: Optional[float] = Field(None, description="Max GP achievement % (exclusive). None = unlimited")
    bonus_pct: float = Field(..., description="Bonus % on total sales value")

class IncentiveSettingCreate(BaseModel):
    name: str = Field(..., description="Setting name, e.g. 'Q1 2026 Incentive'")
    applies_to_all_branches: bool = Field(True, description="If true, applies globally")
    branch_ids: Optional[List[str]] = Field(None, description="Specific branch IDs if not global")
    target_slabs: List[TargetSlab]
    gp_slabs: Optional[List[GPSlab]] = Field(None, description="GP bonus slabs (optional)")
    category_config: Optional[Dict] = Field(None, description="Enable/mandatory toggles per category")
    is_active: bool = Field(True)
    # 08/05/2026 policy additions — all optional so older clients keep working.
    min_eligibility_pct: Optional[float] = Field(None, description="GP achievement %% below which no incentive is paid. Defaults to 0 (off).")
    common_pool_pct: Optional[float] = Field(None, description="%% of every salesperson's gross incentive that goes into the team common pool. Default 0 (off).")
    pool_store_pct: Optional[float] = Field(None, description="%% of the common pool redistributed to the store team.")
    pool_ho_pct: Optional[float] = Field(None, description="%% of the common pool redistributed to head-office staff.")
    special_duty_aed_per_day: Optional[float] = Field(None, description="AED compensation per day for store staff assigned to HO/IT/SCM/HR/Accounts.")
    scheme_first_installment_pct: Optional[float] = Field(None, description="%% of first instalment paid out as scheme incentive (retention rules applied separately).")
    # 27/06/2026 — 3-way GROSS split (configurable). direct + store_pool + ho_pool = 100.
    split_direct_pct: Optional[float] = Field(None, description="%% of GROSS incentive paid directly to the selling employee (default 75).")
    split_store_pool_pct: Optional[float] = Field(None, description="%% of GROSS that goes to the store support pool (mgr/cashier/GRE), distributed store-wise (default 20).")
    split_ho_pool_pct: Optional[float] = Field(None, description="%% of GROSS that goes to the company-wide Head-Office pool (default 5).")

class IncentiveSettingUpdate(BaseModel):
    name: Optional[str] = None
    applies_to_all_branches: Optional[bool] = None
    branch_ids: Optional[List[str]] = None
    target_slabs: Optional[List[TargetSlab]] = None
    gp_slabs: Optional[List[GPSlab]] = None
    category_config: Optional[Dict] = None
    is_active: Optional[bool] = None
    min_eligibility_pct: Optional[float] = None
    common_pool_pct: Optional[float] = None
    pool_store_pct: Optional[float] = None
    pool_ho_pct: Optional[float] = None
    special_duty_aed_per_day: Optional[float] = None
    scheme_first_installment_pct: Optional[float] = None
    split_direct_pct: Optional[float] = None
    split_store_pool_pct: Optional[float] = None
    split_ho_pool_pct: Optional[float] = None


# --- Default Structures ---

DEFAULT_CATEGORY_CONFIG = {
    "gold": {"enabled": True, "mandatory": False},
    "diamond": {"enabled": True, "mandatory": False},
    "precious": {"enabled": True, "mandatory": False},
    "uncut": {"enabled": True, "mandatory": False},
    "bills": {"enabled": True, "mandatory": False},
    "gp_bonus": {"enabled": True, "mandatory": False},
}

DEFAULT_TARGET_SLABS = [
    # 22/06/2026 "Gold and Others" policy. Per slab: AED/piece, % of gold GP,
    # AED/gram of gold weight, and a single % across combined diamond+platinum+
    # precious+uncut GP. Eligibility floor (30%) + 75/25 pool live on the setting.
    {"min_achievement": 30, "max_achievement": 50, "pieces_aed": 1.0, "gold_gp_rate": 1.00, "gold_fills_per_gm": 0.10, "other_gp_rate": 2.00, "diamond_pct": 0, "precious_pct": 0, "uncut_pct": 0, "bills_incentive_per_bill": 0, "description": "Entry Level"},
    {"min_achievement": 50, "max_achievement": 75, "pieces_aed": 1.0, "gold_gp_rate": 1.25, "gold_fills_per_gm": 0.15, "other_gp_rate": 2.50, "diamond_pct": 0, "precious_pct": 0, "uncut_pct": 0, "bills_incentive_per_bill": 0, "description": "Standard"},
    {"min_achievement": 75, "max_achievement": 100, "pieces_aed": 1.0, "gold_gp_rate": 1.50, "gold_fills_per_gm": 0.20, "other_gp_rate": 3.00, "diamond_pct": 0, "precious_pct": 0, "uncut_pct": 0, "bills_incentive_per_bill": 0, "description": "High Performer"},
    {"min_achievement": 100, "max_achievement": None, "pieces_aed": 1.0, "gold_gp_rate": 1.75, "gold_fills_per_gm": 0.25, "other_gp_rate": 3.25, "diamond_pct": 0, "precious_pct": 0, "uncut_pct": 0, "bills_incentive_per_bill": 0, "description": "Top Performer"},
]

DEFAULT_GP_SLABS = [
    {"min_gp_pct": 0, "max_gp_pct": 29.99, "bonus_pct": 0},
    {"min_gp_pct": 30, "max_gp_pct": 49.99, "bonus_pct": 0.25},
    {"min_gp_pct": 50, "max_gp_pct": 74.99, "bonus_pct": 0.50},
    {"min_gp_pct": 75, "max_gp_pct": None, "bonus_pct": 1.00},
]


async def _verify_access(employee_id: str):
    """Verify user has SuperAdmin or HR role."""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    role = user.get("role", "")
    is_admin = user.get("is_admin", False)
    if role not in ALLOWED_ROLES and not is_admin:
        raise HTTPException(status_code=403, detail="Access denied. SuperAdmin or HR role required.")
    return user


# --- Endpoints ---

@router.get("")
async def list_incentive_settings(
    branch_id: Optional[str] = None,
    active_only: bool = True
):
    """List all incentive settings. Optionally filter by branch."""
    query = {}
    if active_only:
        query["is_active"] = True
    if branch_id:
        query["$or"] = [
            {"applies_to_all_branches": True},
            {"branch_ids": branch_id}
        ]

    settings = []
    async for doc in db[COLLECTION].find(query, {"_id": 0}):
        settings.append(doc)

    return {"settings": settings, "count": len(settings)}


@router.get("/for-branch/{branch_id}")
async def get_incentive_for_branch(branch_id: str):
    """Get the active incentive setting applicable to a specific branch.
    Priority: branch-specific > global."""
    setting = await db[COLLECTION].find_one(
        {"branch_ids": branch_id, "is_active": True},
        {"_id": 0}
    )
    if not setting:
        setting = await db[COLLECTION].find_one(
            {"applies_to_all_branches": True, "is_active": True},
            {"_id": 0}
        )
    if not setting:
        return {
            "setting": {
                "setting_id": "default",
                "name": "Default Incentive Structure",
                "applies_to_all_branches": True,
                "branch_ids": [],
                "target_slabs": DEFAULT_TARGET_SLABS,
                "gp_slabs": DEFAULT_GP_SLABS,
                "category_config": DEFAULT_CATEGORY_CONFIG,
                "is_active": True,
                "is_default": True
            }
        }
    return {"setting": setting}


@router.get("/{setting_id}")
async def get_incentive_setting(setting_id: str):
    """Get a specific incentive setting by ID."""
    setting = await db[COLLECTION].find_one(
        {"setting_id": setting_id}, {"_id": 0}
    )
    if not setting:
        raise HTTPException(status_code=404, detail="Incentive setting not found")
    return {"setting": setting}


@router.post("")
async def create_incentive_setting(
    data: IncentiveSettingCreate,
    request: Request,
    created_by: str = Query(None)
):
    """Create a new incentive setting."""
    created_by = actor_id(request)   # the signed-in person, never the name the client sent
    await _verify_access(created_by)

    doc = {
        "setting_id": str(uuid.uuid4())[:8],
        "name": data.name,
        "applies_to_all_branches": data.applies_to_all_branches,
        "branch_ids": data.branch_ids or [],
        "target_slabs": [s.dict() for s in data.target_slabs],
        "gp_slabs": [s.dict() for s in (data.gp_slabs or [])],
        "category_config": data.category_config or DEFAULT_CATEGORY_CONFIG,
        "is_active": data.is_active,
        # 08/05/2026 policy additions — None means "fall back to legacy math".
        "min_eligibility_pct": data.min_eligibility_pct,
        "common_pool_pct": data.common_pool_pct,
        "pool_store_pct": data.pool_store_pct,
        "pool_ho_pct": data.pool_ho_pct,
        "special_duty_aed_per_day": data.special_duty_aed_per_day,
        "scheme_first_installment_pct": data.scheme_first_installment_pct,
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    if data.applies_to_all_branches and data.is_active:
        await db[COLLECTION].update_many(
            {"applies_to_all_branches": True, "is_active": True},
            {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )

    if not data.applies_to_all_branches and data.branch_ids and data.is_active:
        await db[COLLECTION].update_many(
            {"branch_ids": {"$in": data.branch_ids}, "is_active": True, "applies_to_all_branches": False},
            {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )

    await db[COLLECTION].insert_one(doc)
    doc.pop("_id", None)
    logger.info(f"Incentive setting '{data.name}' created by {created_by}")
    return {"message": "Incentive setting created", "setting": doc}


@router.put("/{setting_id}")
async def update_incentive_setting(
    setting_id: str,
    data: IncentiveSettingUpdate,
    request: Request,
    updated_by: str = Query(None)
):
    """Update an existing incentive setting."""
    updated_by = actor_id(request)
    await _verify_access(updated_by)

    existing = await db[COLLECTION].find_one({"setting_id": setting_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Incentive setting not found")

    update_data = {}
    if data.name is not None:
        update_data["name"] = data.name
    if data.applies_to_all_branches is not None:
        update_data["applies_to_all_branches"] = data.applies_to_all_branches
    if data.branch_ids is not None:
        update_data["branch_ids"] = data.branch_ids
    if data.target_slabs is not None:
        update_data["target_slabs"] = [s.dict() for s in data.target_slabs]
    if data.gp_slabs is not None:
        update_data["gp_slabs"] = [s.dict() for s in data.gp_slabs]
    if data.category_config is not None:
        update_data["category_config"] = data.category_config
    if data.is_active is not None:
        update_data["is_active"] = data.is_active
        if data.is_active and update_data.get("applies_to_all_branches", existing.get("applies_to_all_branches")):
            await db[COLLECTION].update_many(
                {"applies_to_all_branches": True, "is_active": True, "setting_id": {"$ne": setting_id}},
                {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
            )
    # 08/05/2026 policy fields — only update when explicitly provided.
    for fld in (
        "min_eligibility_pct", "common_pool_pct", "pool_store_pct", "pool_ho_pct",
        "special_duty_aed_per_day", "scheme_first_installment_pct",
    ):
        v = getattr(data, fld, None)
        if v is not None:
            update_data[fld] = v

    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    update_data["updated_by"] = updated_by

    await db[COLLECTION].update_one(
        {"setting_id": setting_id},
        {"$set": update_data}
    )

    updated = await db[COLLECTION].find_one({"setting_id": setting_id}, {"_id": 0})
    logger.info(f"Incentive setting '{setting_id}' updated by {updated_by}")
    return {"message": "Incentive setting updated", "setting": updated}


@router.delete("/{setting_id}")
async def delete_incentive_setting(
    setting_id: str,
    request: Request,
    deleted_by: str = Query(None)
):
    """Delete an incentive setting."""
    deleted_by = actor_id(request)
    await _verify_access(deleted_by)
    result = await db[COLLECTION].delete_one({"setting_id": setting_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Incentive setting not found")
    logger.info(f"Incentive setting '{setting_id}' deleted by {deleted_by}")
    return {"message": "Incentive setting deleted"}


@router.post("/seed-defaults")
async def seed_default_incentive(request: Request, created_by: str = Query(None)):
    """Seed the default incentive structure."""
    created_by = actor_id(request)
    await _verify_access(created_by)
    existing = await db[COLLECTION].find_one(
        {"applies_to_all_branches": True, "is_active": True}
    )
    if existing:
        return {"message": "Active global incentive setting already exists", "setting_id": existing.get("setting_id")}

    doc = {
        "setting_id": str(uuid.uuid4())[:8],
        "name": "Default Incentive Structure",
        "applies_to_all_branches": True,
        "branch_ids": [],
        "target_slabs": DEFAULT_TARGET_SLABS,
        "gp_slabs": DEFAULT_GP_SLABS,
        "category_config": DEFAULT_CATEGORY_CONFIG,
        "is_active": True,
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[COLLECTION].insert_one(doc)
    doc.pop("_id", None)
    return {"message": "Default incentive structure seeded", "setting": doc}


@router.get("/calculate/{employee_id}")
async def calculate_employee_incentive(
    employee_id: str,
    branch_id: str = Query(...),
    gold_grams_sold: float = Query(0, description="Total gold grams sold"),
    diamond_sale_value: float = Query(0, description="Total diamond sale value (AED)"),
    precious_sale_value: float = Query(0, description="Total precious stone sale value (AED)"),
    uncut_sale_value: float = Query(0, description="Total uncut stone sale value (AED)"),
    num_bills: int = Query(0, description="Number of bills/customers attended"),
    target_achievement_pct: float = Query(0, description="Target achievement percentage"),
    gp_collected: float = Query(0, description="Gross Profit collected (AED)"),
    total_sales: float = Query(0, description="Total sales value (AED) for GP% calculation")
):
    """Calculate incentive for an employee.
    Zero slab value = category skipped. Zero input = category skipped."""
    setting_resp = await get_incentive_for_branch(branch_id)
    setting = setting_resp["setting"]
    cat_cfg = setting.get("category_config", DEFAULT_CATEGORY_CONFIG)

    # Find matching target achievement slab
    matched_slab = None
    for slab in setting["target_slabs"]:
        min_a = slab["min_achievement"]
        max_a = slab.get("max_achievement")
        if max_a is None:
            if target_achievement_pct >= min_a:
                matched_slab = slab
                break
        elif min_a <= target_achievement_pct <= max_a:
            matched_slab = slab
            break

    if not matched_slab:
        matched_slab = setting["target_slabs"][0] if setting["target_slabs"] else None

    if not matched_slab:
        return {"error": "No incentive slab configured", "incentive": {}}

    # --- Calculate per category (0 in slab OR 0 input = skip) ---
    breakdown = {}

    # Gold
    gold_rate = matched_slab.get("gold_fills_per_gm", 0)
    gold_enabled = cat_cfg.get("gold", {}).get("enabled", True)
    if gold_enabled and gold_rate > 0 and gold_grams_sold > 0:
        gold_fils = gold_grams_sold * gold_rate
        gold_aed = gold_fils / 100
        breakdown["gold"] = {"grams_sold": gold_grams_sold, "fills_per_gm": gold_rate, "total_fils": gold_fils, "total_aed": round(gold_aed, 2), "included": True}
    else:
        breakdown["gold"] = {"grams_sold": gold_grams_sold, "fills_per_gm": gold_rate, "total_fils": 0, "total_aed": 0, "included": False}

    # Diamond
    diamond_rate = matched_slab.get("diamond_pct", 0)
    diamond_enabled = cat_cfg.get("diamond", {}).get("enabled", True)
    if diamond_enabled and diamond_rate > 0 and diamond_sale_value > 0:
        diamond_inc = diamond_sale_value * (diamond_rate / 100)
        breakdown["diamond"] = {"sale_value": diamond_sale_value, "pct": diamond_rate, "incentive_aed": round(diamond_inc, 2), "included": True}
    else:
        breakdown["diamond"] = {"sale_value": diamond_sale_value, "pct": diamond_rate, "incentive_aed": 0, "included": False}

    # Precious
    precious_rate = matched_slab.get("precious_pct", 0)
    precious_enabled = cat_cfg.get("precious", {}).get("enabled", True)
    if precious_enabled and precious_rate > 0 and precious_sale_value > 0:
        precious_inc = precious_sale_value * (precious_rate / 100)
        breakdown["precious"] = {"sale_value": precious_sale_value, "pct": precious_rate, "incentive_aed": round(precious_inc, 2), "included": True}
    else:
        breakdown["precious"] = {"sale_value": precious_sale_value, "pct": precious_rate, "incentive_aed": 0, "included": False}

    # Uncut
    uncut_rate = matched_slab.get("uncut_pct", 0)
    uncut_enabled = cat_cfg.get("uncut", {}).get("enabled", True)
    if uncut_enabled and uncut_rate > 0 and uncut_sale_value > 0:
        uncut_inc = uncut_sale_value * (uncut_rate / 100)
        breakdown["uncut"] = {"sale_value": uncut_sale_value, "pct": uncut_rate, "incentive_aed": round(uncut_inc, 2), "included": True}
    else:
        breakdown["uncut"] = {"sale_value": uncut_sale_value, "pct": uncut_rate, "incentive_aed": 0, "included": False}

    # Bills (Customer Count)
    bills_rate = matched_slab.get("bills_incentive_per_bill", 0)
    bills_enabled = cat_cfg.get("bills", {}).get("enabled", True)
    if bills_enabled and bills_rate > 0 and num_bills > 0:
        bills_inc = num_bills * bills_rate
        breakdown["bills"] = {"num_bills": num_bills, "rate_per_bill": bills_rate, "incentive_aed": round(bills_inc, 2), "included": True}
    else:
        breakdown["bills"] = {"num_bills": num_bills, "rate_per_bill": bills_rate, "incentive_aed": 0, "included": False}

    # Subtotal (sum of included categories only)
    subtotal = sum(
        cat.get("total_aed", 0) if "total_aed" in cat else cat.get("incentive_aed", 0)
        for cat in breakdown.values()
        if cat.get("included")
    )
    breakdown["subtotal_aed"] = round(subtotal, 2)

    # GP Bonus
    gp_bonus_aed = 0
    gp_bonus_pct = 0
    gp_pct_achieved = 0
    gp_enabled = cat_cfg.get("gp_bonus", {}).get("enabled", True)
    if gp_enabled and total_sales > 0 and setting.get("gp_slabs"):
        gp_pct_achieved = (gp_collected / total_sales) * 100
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
        "bonus_aed": round(gp_bonus_aed, 2),
        "included": gp_enabled and gp_bonus_pct > 0
    }

    total_incentive = subtotal + gp_bonus_aed

    return {
        "employee_id": employee_id,
        "branch_id": branch_id,
        "setting_used": setting.get("name", "Default"),
        "target_achievement_pct": target_achievement_pct,
        "matched_slab": {
            "min": matched_slab["min_achievement"],
            "max": matched_slab.get("max_achievement"),
            "gold_fills_per_gm": matched_slab.get("gold_fills_per_gm", 0),
            "diamond_pct": matched_slab.get("diamond_pct", 0),
            "precious_pct": matched_slab.get("precious_pct", 0),
            "uncut_pct": matched_slab.get("uncut_pct", 0),
            "bills_incentive_per_bill": matched_slab.get("bills_incentive_per_bill", 0),
        },
        "category_config": cat_cfg,
        "breakdown": breakdown,
        "total_incentive_aed": round(total_incentive, 2),
    }
