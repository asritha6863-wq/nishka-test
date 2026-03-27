"""
Incentive Settings routes.
Configurable slab-based incentive structure for jewellery sales.
Supports global (all branches) or per-branch customization.
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timezone
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc

router = APIRouter(prefix="/api/incentive-settings", tags=["Incentive Settings"])
logger = logging.getLogger(__name__)

COLLECTION = "incentive_settings"


# --- Pydantic Models ---

class TargetSlab(BaseModel):
    min_achievement: float = Field(..., description="Min target achievement % (inclusive)")
    max_achievement: Optional[float] = Field(None, description="Max target achievement % (exclusive). None = unlimited")
    gold_fills_per_gm: float = Field(..., description="Fils per gram of gold sold")
    diamond_pct: float = Field(..., description="% of diamond sale value")
    precious_pct: float = Field(..., description="% of precious stone sale value")
    uncut_pct: float = Field(..., description="% of uncut stone sale value")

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
    is_active: bool = Field(True)

class IncentiveSettingUpdate(BaseModel):
    name: Optional[str] = None
    applies_to_all_branches: Optional[bool] = None
    branch_ids: Optional[List[str]] = None
    target_slabs: Optional[List[TargetSlab]] = None
    gp_slabs: Optional[List[GPSlab]] = None
    is_active: Optional[bool] = None


# --- Default Incentive Structure (from user's image) ---

DEFAULT_TARGET_SLABS = [
    {"min_achievement": 0, "max_achievement": 59.99, "gold_fills_per_gm": 15, "diamond_pct": 0.50, "precious_pct": 0.50, "uncut_pct": 0.50},
    {"min_achievement": 60, "max_achievement": 79.99, "gold_fills_per_gm": 25, "diamond_pct": 0.75, "precious_pct": 0.75, "uncut_pct": 0.75},
    {"min_achievement": 80, "max_achievement": 99.99, "gold_fills_per_gm": 40, "diamond_pct": 1.00, "precious_pct": 1.00, "uncut_pct": 1.00},
    {"min_achievement": 100, "max_achievement": None, "gold_fills_per_gm": 50, "diamond_pct": 1.25, "precious_pct": 1.25, "uncut_pct": 1.25},
]

DEFAULT_GP_SLABS = [
    {"min_gp_pct": 0, "max_gp_pct": 29.99, "bonus_pct": 0},
    {"min_gp_pct": 30, "max_gp_pct": 49.99, "bonus_pct": 0.25},
    {"min_gp_pct": 50, "max_gp_pct": 74.99, "bonus_pct": 0.50},
    {"min_gp_pct": 75, "max_gp_pct": None, "bonus_pct": 1.00},
]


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
    # First try branch-specific
    setting = await db[COLLECTION].find_one(
        {"branch_ids": branch_id, "is_active": True},
        {"_id": 0}
    )
    if not setting:
        # Fall back to global
        setting = await db[COLLECTION].find_one(
            {"applies_to_all_branches": True, "is_active": True},
            {"_id": 0}
        )
    if not setting:
        # Return defaults
        return {
            "setting": {
                "setting_id": "default",
                "name": "Default Incentive Structure",
                "applies_to_all_branches": True,
                "branch_ids": [],
                "target_slabs": DEFAULT_TARGET_SLABS,
                "gp_slabs": DEFAULT_GP_SLABS,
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
    created_by: str = Query(...)
):
    """Create a new incentive setting."""
    doc = {
        "setting_id": str(uuid.uuid4())[:8],
        "name": data.name,
        "applies_to_all_branches": data.applies_to_all_branches,
        "branch_ids": data.branch_ids or [],
        "target_slabs": [s.dict() for s in data.target_slabs],
        "gp_slabs": [s.dict() for s in (data.gp_slabs or [])],
        "is_active": data.is_active,
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    # If global and active, deactivate other global settings
    if data.applies_to_all_branches and data.is_active:
        await db[COLLECTION].update_many(
            {"applies_to_all_branches": True, "is_active": True},
            {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )

    # If branch-specific and active, deactivate other active settings for same branches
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
    updated_by: str = Query(...)
):
    """Update an existing incentive setting."""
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
    if data.is_active is not None:
        update_data["is_active"] = data.is_active

        # If activating a global setting, deactivate others
        if data.is_active and update_data.get("applies_to_all_branches", existing.get("applies_to_all_branches")):
            await db[COLLECTION].update_many(
                {"applies_to_all_branches": True, "is_active": True, "setting_id": {"$ne": setting_id}},
                {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
            )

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
    deleted_by: str = Query(...)
):
    """Delete an incentive setting."""
    result = await db[COLLECTION].delete_one({"setting_id": setting_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Incentive setting not found")
    logger.info(f"Incentive setting '{setting_id}' deleted by {deleted_by}")
    return {"message": "Incentive setting deleted"}


@router.post("/seed-defaults")
async def seed_default_incentive(created_by: str = Query(...)):
    """Seed the default incentive structure from user's specifications."""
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
    target_achievement_pct: float = Query(0, description="Target achievement percentage"),
    gp_collected: float = Query(0, description="Gross Profit collected (AED)"),
    total_sales: float = Query(0, description="Total sales value (AED) for GP% calculation")
):
    """Calculate incentive for an employee based on their sales data and the applicable slab."""
    # Get applicable setting
    setting_resp = await get_incentive_for_branch(branch_id)
    setting = setting_resp["setting"]

    # Find the matching target achievement slab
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

    # Calculate incentives per category
    # Gold: fills per gram (1 fil = 0.01 AED)
    gold_incentive_fils = gold_grams_sold * matched_slab["gold_fills_per_gm"]
    gold_incentive_aed = gold_incentive_fils / 100

    diamond_incentive = diamond_sale_value * (matched_slab["diamond_pct"] / 100)
    precious_incentive = precious_sale_value * (matched_slab["precious_pct"] / 100)
    uncut_incentive = uncut_sale_value * (matched_slab["uncut_pct"] / 100)

    subtotal = gold_incentive_aed + diamond_incentive + precious_incentive + uncut_incentive

    # GP Bonus calculation
    gp_bonus_aed = 0
    gp_bonus_pct = 0
    matched_gp_slab = None
    if total_sales > 0 and setting.get("gp_slabs"):
        gp_pct = (gp_collected / total_sales) * 100
        for gp_slab in setting["gp_slabs"]:
            min_gp = gp_slab["min_gp_pct"]
            max_gp = gp_slab.get("max_gp_pct")
            if max_gp is None:
                if gp_pct >= min_gp:
                    matched_gp_slab = gp_slab
                    break
            elif min_gp <= gp_pct <= max_gp:
                matched_gp_slab = gp_slab
                break

        if matched_gp_slab:
            gp_bonus_pct = matched_gp_slab["bonus_pct"]
            gp_bonus_aed = total_sales * (gp_bonus_pct / 100)

    total_incentive = subtotal + gp_bonus_aed

    return {
        "employee_id": employee_id,
        "branch_id": branch_id,
        "setting_used": setting.get("name", "Default"),
        "target_achievement_pct": target_achievement_pct,
        "matched_slab": {
            "min": matched_slab["min_achievement"],
            "max": matched_slab.get("max_achievement"),
            "gold_fills_per_gm": matched_slab["gold_fills_per_gm"],
            "diamond_pct": matched_slab["diamond_pct"],
            "precious_pct": matched_slab["precious_pct"],
            "uncut_pct": matched_slab["uncut_pct"],
        },
        "breakdown": {
            "gold": {"grams_sold": gold_grams_sold, "fills_per_gm": matched_slab["gold_fills_per_gm"], "total_fils": gold_incentive_fils, "total_aed": round(gold_incentive_aed, 2)},
            "diamond": {"sale_value": diamond_sale_value, "pct": matched_slab["diamond_pct"], "incentive_aed": round(diamond_incentive, 2)},
            "precious": {"sale_value": precious_sale_value, "pct": matched_slab["precious_pct"], "incentive_aed": round(precious_incentive, 2)},
            "uncut": {"sale_value": uncut_sale_value, "pct": matched_slab["uncut_pct"], "incentive_aed": round(uncut_incentive, 2)},
            "subtotal_aed": round(subtotal, 2),
            "gp_bonus": {
                "gp_collected": gp_collected,
                "gp_pct": round((gp_collected / total_sales * 100) if total_sales > 0 else 0, 2),
                "bonus_pct": gp_bonus_pct,
                "bonus_aed": round(gp_bonus_aed, 2),
            },
        },
        "total_incentive_aed": round(total_incentive, 2),
    }
