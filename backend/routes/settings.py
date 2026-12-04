from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
from copy import deepcopy
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.scoring import DEFAULT_SCORE_WEIGHTS, get_score_weights
from helpers.permissions import is_full_access

router = APIRouter(prefix="/api", tags=["Settings"])


async def _settings_admin(request: Request, *pages: str) -> dict:
    """Who the settings screens let in: HR / admins, holders of the admin-portal page, or the app's Admin-tab list."""
    from helpers.session_auth import current_actor, require_admin
    actor = current_actor(request)
    if actor:
        rec = await db.settings.find_one({"setting_type": "admin_tab_access"}, {"_id": 0, "employee_ids": 1}) or {}
        ids = rec.get("employee_ids")
        if str(actor.get("employee_id")) in [str(i) for i in (ids if ids is not None else DEFAULT_ADMIN_TAB_IDS)]:
            return actor
    return await require_admin(request, *pages)


def _admin_only(*pages: str):
    async def _dep(request: Request):
        await _settings_admin(request, *pages)
    return Depends(_dep)


async def _gp_manager(request: Request) -> tuple:
    """GP limits: the named finance managers or whoever holds the settings screens. Returns the signed-in (id, name)."""
    from helpers.session_auth import current_actor
    actor = current_actor(request)
    me = str(actor.get("employee_id") or "")
    if me not in GP_WL_MANAGERS:
        await _settings_admin(request, "settings")
    return me, actor.get("name") or me


def _gp_wl_actor(change, request: Request) -> bool:
    """Stamps the change with the signed-in person; True when they are a barcode manager or a Super Admin."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    change.changed_by = str(actor.get("employee_id") or "")
    change.changed_by_name = actor.get("name") or change.changed_by
    return change.changed_by in GP_WL_MANAGERS or actor_rank(actor) >= 1000


class ScoreWeightsUpdate(BaseModel):
    employee: Optional[Dict[str, float]] = None
    manager: Optional[Dict[str, float]] = None
    director: Optional[Dict[str, float]] = None
    hod: Optional[Dict[str, float]] = None

@router.get("/settings/score-weights")
async def get_score_weights_settings():
    """Get current score calculation weights"""
    weights = await get_score_weights()
    return {
        "weights": weights,
        "description": {
            "employee": "Employee workflow: Self -> Manager -> Director",
            "manager": "Manager workflow: Self -> Director -> COO",
            "director": "Director workflow: Self -> COO -> Chairman",
            "hod": "HOD workflow: Self -> COO -> Chairman"
        },
        "explanation": {
            "self": "Weight for employee's self-assessment score",
            "reviewer_1": "Weight for first reviewer's score (Manager for employees)",
            "reviewer_2": "Weight for final reviewer's score (Director for employees)"
        }
    }


@router.put("/settings/score-weights", dependencies=[_admin_only("settings")])
async def update_score_weights_settings(weights_update: ScoreWeightsUpdate):
    """
    Update score calculation weights.
    
    Example payload:
    {
        "employee": {"self": 0.20, "reviewer_1": 0.30, "reviewer_2": 0.50},
        "manager": {"self": 0.20, "reviewer_1": 0.40, "reviewer_2": 0.40}
    }
    
    Weights must sum to 1.0 for each role.
    """
    update_dict = weights_update.dict(exclude_none=True)
    
    # Validate weights sum to 1.0
    for role, role_weights in update_dict.items():
        total = sum(role_weights.values())
        if abs(total - 1.0) > 0.01:  # Allow small floating point error
            raise HTTPException(status_code=400, detail=f"Weights for {role} must sum to 1.0, got {total}")
    
    # Get existing settings or create new
    existing = await db.settings.find_one({"setting_type": "score_weights"})
    
    if existing:
        # Merge with existing weights
        current_weights = existing.get("weights", DEFAULT_SCORE_WEIGHTS)
        for role, role_weights in update_dict.items():
            current_weights[role] = role_weights
        
        await db.settings.update_one(
            {"setting_type": "score_weights"},
            {"$set": {"weights": current_weights, "updated_at": datetime.utcnow()}}
        )
    else:
        # Create new settings with defaults merged
        new_weights = DEFAULT_SCORE_WEIGHTS.copy()
        for role, role_weights in update_dict.items():
            new_weights[role] = role_weights
        
        await db.settings.insert_one({
            "setting_type": "score_weights",
            "weights": new_weights,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        })
    
    return {"message": "Score weights updated successfully", "weights": await get_score_weights()}


@router.post("/settings/score-weights/reset", dependencies=[_admin_only("settings")])
async def reset_score_weights():
    """Reset score weights to default values"""
    await db.settings.delete_one({"setting_type": "score_weights"})
    return {"message": "Score weights reset to defaults", "weights": DEFAULT_SCORE_WEIGHTS}



# ============ SLA Settings APIs ============

# Default SLA configuration
DEFAULT_SLA_SETTINGS = {
    "priorities": {
        "critical": {"response_hours": 0.5, "resolution_hours": 2, "escalation_days": 1},
        "high": {"response_hours": 1, "resolution_hours": 6, "escalation_days": 2},
        "medium": {"response_hours": 4, "resolution_hours": 24, "escalation_days": 5},
        "low": {"response_hours": 8, "resolution_hours": 48, "escalation_days": 10}
    },
    "escalation_enabled": True,
    "require_store_confirmation": True,  # Store must confirm before IT can close
    "auto_escalate_to_director_days": 3,  # Days before escalating to department director
    "auto_escalate_to_coo_days": 7,  # Days before escalating to COO
    "notify_on_sla_breach": True,
    "notify_on_escalation": True
}

@router.get("/settings/sla")
async def get_sla_settings():
    """Get current SLA settings"""
    settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    if settings:
        return settings.get("config", DEFAULT_SLA_SETTINGS)
    return DEFAULT_SLA_SETTINGS

@router.put("/settings/sla", dependencies=[_admin_only("helpdesk-settings", "settings")])
async def update_sla_settings(config: dict):
    """Update SLA settings"""
    await db.settings.update_one(
        {"setting_type": "sla_settings"},
        {"$set": {"setting_type": "sla_settings", "config": config, "updated_at": datetime.utcnow()}},
        upsert=True
    )
    return {"message": "SLA settings updated successfully", "config": config}

@router.post("/settings/sla/reset", dependencies=[_admin_only("helpdesk-settings", "settings")])
async def reset_sla_settings():
    """Reset SLA settings to defaults"""
    await db.settings.delete_one({"setting_type": "sla_settings"})
    return {"message": "SLA settings reset to defaults", "config": DEFAULT_SLA_SETTINGS}

# ============ Lockout Settings APIs ============

DEFAULT_LOCKOUT_SETTINGS = {
    "max_attempts": 3,
    "lockout_window_hours": 1,
    "auto_unlock_hours": 0,
    "security_alert_threshold": 5,
    # pt.249 — impersonation auto-lock (identity gate): N blocked attempts in W minutes → lock L minutes
    "impersonation_lock_enabled": True,
    "impersonation_max_attempts": 10,
    "impersonation_window_minutes": 60,
    "impersonation_lock_minutes": 30,
}

# (key, min, max) — anything outside is rejected so a typo can't disable protection
_LOCKOUT_INT_RANGES = {
    "max_attempts": (1, 20), "lockout_window_hours": (1, 72), "auto_unlock_hours": (0, 72), "security_alert_threshold": (1, 50),
    "impersonation_max_attempts": (3, 100), "impersonation_window_minutes": (5, 1440), "impersonation_lock_minutes": (5, 1440),
}


@router.get("/settings/lockout")
async def get_lockout_settings():
    """Get current account lockout settings (defaults filled in)"""
    settings = await db.settings.find_one({"setting_type": "lockout"}, {"_id": 0})
    return {**DEFAULT_LOCKOUT_SETTINGS, **((settings or {}).get("config") or {})}


@router.put("/settings/lockout")
async def update_lockout_settings(config: dict, request: Request):
    """Update account lockout settings — SuperAdmin / admins only."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    if actor_rank(actor) < 1000:
        raise HTTPException(status_code=403, detail="Only a SuperAdmin can change lockout rules")
    clean = {}
    for key, (lo, hi) in _LOCKOUT_INT_RANGES.items():
        if key in config:
            try:
                v = int(config[key])
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"{key} must be a whole number")
            if v < lo or v > hi:
                raise HTTPException(status_code=400, detail=f"{key} must be between {lo} and {hi}")
            clean[key] = v
    if "impersonation_lock_enabled" in config:
        clean["impersonation_lock_enabled"] = bool(config["impersonation_lock_enabled"])
    existing = await db.settings.find_one({"setting_type": "lockout"}, {"_id": 0, "config": 1})
    merged = {**DEFAULT_LOCKOUT_SETTINGS, **((existing or {}).get("config") or {}), **clean}
    await db.settings.update_one(
        {"setting_type": "lockout"},
        {"$set": {"setting_type": "lockout", "config": merged, "updated_at": datetime.utcnow(), "updated_by": actor.get("employee_id")}},
        upsert=True
    )
    from helpers.audit import log_audit
    await log_audit(employee_id=actor.get("employee_id", ""), action="lockout_settings_updated",
                    details="Lockout rules: " + ", ".join(f"{k}={v}" for k, v in clean.items()))
    return {"message": "Lockout settings updated successfully", "config": merged}

# ============ Password Policy (pt.142) ============

@router.get("/settings/password-policy")
async def get_password_policy():
    """Current DOB-default enforcement state."""
    doc = await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})
    cfg = (doc or {}).get("config") or {}
    return {
        "enforce_dob_change": bool(cfg.get("enforce_dob_change", False)),
        # pt.322 — go-live plan: staff still on their DOB default see a banner from `banner_days` before; the switch flips itself at 00:00 UAE on the date
        "go_live_date": cfg.get("go_live_date"),
        "auto_enable": bool(cfg.get("auto_enable", True)),
        "banner_days": int(cfg.get("banner_days") or 7),
        "auto_enabled_at": cfg.get("auto_enabled_at"),
        "force_first_change_app": bool(cfg.get("force_first_change_app", False)),  # pt.528 — app: everyone sets their own password once
        "updated_at": (doc or {}).get("updated_at"),
        "updated_by": cfg.get("updated_by"),
    }

@router.put("/settings/password-policy")
async def update_password_policy(payload: dict):
    """Toggle 'force staff off their DOB default at login'. SuperAdmin or HR only."""
    requested_by = str(payload.get("requested_by") or "")
    requester = await db.users.find_one({"employee_id": requested_by})
    role = (requester or {}).get("role", "").strip().lower()
    if not requester or not (requester.get("is_admin") or role in {"superadmin", "hr"}):
        raise HTTPException(status_code=403, detail="Only SuperAdmin or HR can change the password policy")
    enforce = bool(payload.get("enforce_dob_change"))
    go_live = (payload.get("go_live_date") or "").strip() or None
    if go_live:
        try:
            datetime.strptime(go_live, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Go-live date must be YYYY-MM-DD")
    try:
        banner_days = max(1, min(int(payload.get("banner_days") or 7), 60))
    except (TypeError, ValueError):
        banner_days = 7
    prev = ((await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})) or {}).get("config") or {}
    cfg = {"enforce_dob_change": enforce, "go_live_date": go_live, "auto_enable": bool(payload.get("auto_enable", True)), "banner_days": banner_days,
           "auto_enabled_at": prev.get("auto_enabled_at") if enforce else None, "updated_by": requested_by,
           "force_first_change_app": bool(payload.get("force_first_change_app", prev.get("force_first_change_app", False)))}
    await db.settings.update_one(
        {"setting_type": "password_policy"},
        {"$set": {"setting_type": "password_policy", "config": cfg, "updated_at": datetime.utcnow()}},
        upsert=True,
    )
    return {"message": "Password policy updated", "enforce_dob_change": enforce, "go_live_date": go_live, "auto_enable": cfg["auto_enable"], "banner_days": banner_days,
            "force_first_change_app": cfg["force_first_change_app"]}


async def password_policy_auto_enable() -> dict:
    """pt.322 — scheduler: flip enforcement ON at 00:00 UAE on the go-live date (idempotent)."""
    doc = await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})
    cfg = (doc or {}).get("config") or {}
    if cfg.get("enforce_dob_change") or not cfg.get("go_live_date") or not cfg.get("auto_enable", True):
        return {"skipped": True}
    today_uae = (datetime.now(timezone.utc) + timedelta(hours=4)).date().isoformat()
    if today_uae < cfg["go_live_date"]:
        return {"skipped": True, "reason": "before go-live"}
    now = datetime.now(timezone.utc)
    await db.settings.update_one({"setting_type": "password_policy"},
                                 {"$set": {"config": {**cfg, "enforce_dob_change": True, "auto_enabled_at": now.isoformat(), "updated_by": "scheduler (go-live)"}, "updated_at": now}})
    try:
        from helpers.audit import log_audit
        await log_audit(employee_id="system", action="password_policy_auto_enabled", details=f"DOB-default password enforcement switched ON automatically on go-live date {cfg['go_live_date']}")
    except Exception:  # noqa: BLE001
        pass
    return {"enabled": True, "go_live_date": cfg["go_live_date"]}


async def flag_default_passwords_once() -> dict:
    """Security review (02/12/2026), runs once: enforcement goes ON and everyone still on a default (date-of-birth)
    password must choose their own at the next sign-in. Passwords people already changed are not touched."""
    import asyncio
    from helpers.auth import still_on_default_password
    from helpers.session_auth import invalidate_user_cache
    try:
        if await db.settings.find_one({"setting_type": "default_password_sweep"}, {"_id": 1}):
            return {"skipped": True}
        now = datetime.now(timezone.utc)
        cfg = ((await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})) or {}).get("config") or {}
        if not cfg.get("enforce_dob_change"):
            await db.settings.update_one({"setting_type": "password_policy"},
                                         {"$set": {"setting_type": "password_policy", "config": {**cfg, "enforce_dob_change": True, "updated_by": "security review"}, "updated_at": now}}, upsert=True)
        users = await db.users.find({"must_change_password": {"$ne": True}}, {"_id": 0, "employee_id": 1, "password": 1, "date_of_birth": 1}).to_list(20000)
        flagged = [u["employee_id"] for u in users
                   if u.get("employee_id") and await asyncio.to_thread(still_on_default_password, u.get("password") or "", u.get("date_of_birth"))]
        if flagged:
            await db.users.update_many({"employee_id": {"$in": flagged}}, {"$set": {"must_change_password": True}})
            invalidate_user_cache()
        await db.settings.update_one({"setting_type": "default_password_sweep"},
                                     {"$set": {"setting_type": "default_password_sweep", "done_at": now, "flagged": len(flagged)}}, upsert=True)
        from helpers.audit import log_audit
        await log_audit(employee_id="system", action="default_password_sweep", details=f"{len(flagged)} account(s) still on a default password must now set their own")
        return {"flagged": len(flagged)}
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("[security] default-password sweep failed: %s", e)
        return {"error": str(e)}


async def password_nudge_for(user: dict) -> dict:
    """pt.322 — banner payload for the app: shows from `banner_days` before go-live to staff still on their DOB default (or when already enforced)."""
    from helpers.auth import still_on_dob_default
    doc = await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})
    cfg = (doc or {}).get("config") or {}
    on_default = bool(user.get("password")) and still_on_dob_default(user.get("password"), user.get("date_of_birth"))
    go_live = cfg.get("go_live_date")
    enforced = bool(cfg.get("enforce_dob_change"))
    out = {"show": False, "on_dob_default": on_default, "enforced": enforced, "go_live_date": go_live, "go_live_ddmm": None, "days_left": None, "title": "", "message": ""}
    if not on_default or not go_live:
        return out
    try:
        gl = datetime.strptime(go_live, "%Y-%m-%d").date()
    except ValueError:
        return out
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    days_left = (gl - today).days
    out.update({"go_live_ddmm": gl.strftime("%d/%m/%Y"), "days_left": days_left})
    if days_left > int(cfg.get("banner_days") or 7):
        return out
    if days_left > 0:
        out.update({"show": True, "title": f"Set your own password — {days_left} day{'s' if days_left != 1 else ''} left",
                    "message": f"From {gl.strftime('%d/%m/%Y')} your date-of-birth password will stop working. Choose your own password now (8+ characters, upper & lower case, a number and a symbol)."})
    else:
        out.update({"show": True, "title": "Your date-of-birth password has expired", "message": "Please set your own password now to keep using Nishka One."})
    return out

# ============ Document Expiry Settings APIs ============

DEFAULT_DOC_EXPIRY_SETTINGS = {
    "passport": {"label": "Passport", "due_days": 180},
    "emirates_id": {"label": "Emirates ID", "due_days": 60},
    "visa": {"label": "Visa", "due_days": 60},
    "labour_card": {"label": "Labour Card", "due_days": 60},
    "insurance": {"label": "Medical Insurance", "due_days": 60}
}

@router.get("/settings/document-expiry")
async def get_document_expiry_settings():
    """Get current document expiry notification thresholds"""
    settings = await db.settings.find_one({"setting_type": "document_expiry"}, {"_id": 0})
    if settings:
        return settings.get("config", DEFAULT_DOC_EXPIRY_SETTINGS)
    return DEFAULT_DOC_EXPIRY_SETTINGS

@router.put("/settings/document-expiry", dependencies=[_admin_only("settings")])
async def update_document_expiry_settings(config: dict):
    """Update document expiry notification thresholds (due_days per document type)"""
    await db.settings.update_one(
        {"setting_type": "document_expiry"},
        {"$set": {"setting_type": "document_expiry", "config": config, "updated_at": datetime.utcnow()}},
        upsert=True
    )
    return {"message": "Document expiry settings updated successfully", "config": config}

@router.post("/settings/document-expiry/reset", dependencies=[_admin_only("settings")])
async def reset_document_expiry_settings():
    """Reset document expiry settings to defaults"""
    await db.settings.delete_one({"setting_type": "document_expiry"})
    return {"message": "Document expiry settings reset to defaults", "config": DEFAULT_DOC_EXPIRY_SETTINGS}

@router.get("/tickets/overdue")
async def get_overdue_tickets():
    """Get all tickets that have breached SLA"""
    now = datetime.utcnow()
    
    # Get SLA settings
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS
    
    overdue_tickets = []
    
    # Find all open tickets
    tickets = await db.tickets.find({
        "status": {"$nin": ["closed", "resolved", "rejected"]}
    }).to_list(1000)
    
    for ticket in tickets:
        created_at = ticket.get("created_at")
        if not created_at:
            continue
            
        priority = ticket.get("priority", "medium")
        priority_config = sla_config["priorities"].get(priority, {"resolution_hours": 24})
        sla_hours = priority_config.get("resolution_hours", 24)
        
        # Calculate SLA deadline
        sla_deadline = created_at + timedelta(hours=sla_hours)
        
        if now > sla_deadline:
            hours_overdue = (now - sla_deadline).total_seconds() / 3600
            ticket["_id"] = str(ticket["_id"])
            ticket["hours_overdue"] = round(hours_overdue, 1)
            ticket["sla_deadline"] = sla_deadline.isoformat()
            overdue_tickets.append(ticket)
    
    return {"overdue_count": len(overdue_tickets), "tickets": overdue_tickets}

@router.get("/tickets/escalations")
async def get_tickets_for_escalation():
    """Get tickets that need escalation based on SLA settings"""
    now = datetime.utcnow()
    
    # Get SLA settings
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS
    
    if not sla_config.get("escalation_enabled", True):
        return {"escalation_enabled": False, "tickets": []}
    
    escalate_to_director = []
    escalate_to_coo = []
    
    # Find all unresolved tickets
    tickets = await db.tickets.find({
        "status": {"$nin": ["closed", "resolved", "rejected"]}
    }).to_list(1000)
    
    director_days = sla_config.get("auto_escalate_to_director_days", 3)
    coo_days = sla_config.get("auto_escalate_to_coo_days", 7)
    
    for ticket in tickets:
        created_at = ticket.get("created_at")
        if not created_at:
            continue
            
        days_open = (now - created_at).days
        ticket["_id"] = str(ticket["_id"])
        ticket["days_open"] = days_open
        
        if days_open >= coo_days:
            escalate_to_coo.append(ticket)
        elif days_open >= director_days:
            escalate_to_director.append(ticket)
    
    return {
        "escalation_enabled": True,
        "escalate_to_director": escalate_to_director,
        "escalate_to_coo": escalate_to_coo,
        "thresholds": {
            "director_days": director_days,
            "coo_days": coo_days
        }
    }



# ========== GENERAL SETTINGS ==========

class GeneralSettingsUpdate(BaseModel):
    company_name: Optional[str] = None
    default_currency: Optional[str] = None
    performance_cap: Optional[float] = None
    default_rating_scale: Optional[int] = None

DEFAULT_GENERAL_SETTINGS = {
    "setting_type": "general",
    "company_name": "Nishka Jewellery",
    "default_currency": "AED (Dirham)",
    "performance_cap": 120,
    "default_rating_scale": 5,
}

@router.get("/settings/general")
async def get_general_settings():
    settings = await db.settings.find_one({"setting_type": "general"}, {"_id": 0})
    if not settings:
        return DEFAULT_GENERAL_SETTINGS
    return {k: v for k, v in settings.items() if k != "_id"}

@router.put("/settings/general", dependencies=[_admin_only("settings")])
async def update_general_settings(update: GeneralSettingsUpdate):
    update_dict = {k: v for k, v in update.dict().items() if v is not None}
    if not update_dict:
        raise HTTPException(status_code=400, detail="No fields to update")
    update_dict["setting_type"] = "general"
    update_dict["updated_at"] = datetime.utcnow().isoformat()
    await db.settings.update_one(
        {"setting_type": "general"},
        {"$set": update_dict},
        upsert=True
    )
    settings = await db.settings.find_one({"setting_type": "general"}, {"_id": 0})
    return {k: v for k, v in settings.items() if k != "_id"}


# ========== ADMIN-TAB ACCESS ALLOWLIST ==========
# Controls which employee IDs see the mobile Admin (gear) tab. SuperAdmin role
# ALWAYS sees the tab regardless of this list. Previously hardcoded in the
# frontend (`_layout.tsx` ADMIN_TAB_ALLOWED_IDS = ['007','110']) — now editable
# from the Admin panel (HR → Admin Tab Access).
DEFAULT_ADMIN_TAB_IDS = ["007", "110"]


class AdminTabAccessUpdate(BaseModel):
    employee_ids: List[str]
    actor_employee_id: Optional[str] = None
    actor_role: Optional[str] = None


@router.get("/settings/admin-tab-access")
async def get_admin_tab_access():
    """Return the list of employee IDs allowed to see the Admin (gear) tab.
    SuperAdmin role always has access on top of this list."""
    rec = await db.settings.find_one({"setting_type": "admin_tab_access"}, {"_id": 0})
    ids = rec.get("employee_ids") if rec else None
    if ids is None:
        ids = list(DEFAULT_ADMIN_TAB_IDS)
    return {
        "employee_ids": ids,
        "note": "SuperAdmin role always has Admin-tab access regardless of this list.",
    }


@router.put("/settings/admin-tab-access")
async def update_admin_tab_access(update: AdminTabAccessUpdate, request: Request):
    """Update the Admin-tab allowlist. Only SuperAdmin or the owner (007) may change it."""
    from helpers.session_auth import current_actor
    actor = current_actor(request)   # the signed-in person, never the ID / role the client sent
    actor_id = str(actor.get("employee_id") or "")
    actor_role = actor.get("role") or ""
    if not is_full_access(actor_id, actor_role):
        raise HTTPException(
            status_code=403,
            detail="Only SuperAdmin or the owner (007) can change Admin tab access.",
        )
    # Sanitise: trimmed, de-duplicated, non-empty strings
    ids: List[str] = []
    for x in update.employee_ids:
        s = str(x).strip()
        if s and s not in ids:
            ids.append(s)
    await db.settings.update_one(
        {"setting_type": "admin_tab_access"},
        {"$set": {
            "setting_type": "admin_tab_access",
            "employee_ids": ids,
            "updated_at": datetime.utcnow().isoformat(),
            "updated_by": actor_id,
        }},
        upsert=True,
    )
    return {"employee_ids": ids, "message": "Admin tab access updated successfully."}



# ========== GP THRESHOLDS (pt.112) ==========
# Two finance-tunable limits used across the Sales GP engine:
#   • warn_gp_pct     — upload warning: flag any invoice whose Profit exceeds
#                       this % of its sale (surfaced in the pre-upload report).
#   • auto_cap_gp_pct — the implausible-GP guard: invoices whose GP exceeds this
#                       % of sale are treated as corrupt and neutralised in ALL
#                       GP reports (dashboard, PDF/Excel, incentives). Applied
#                       LIVE via helpers.gp_expr.set_gp_plausible_ratio().
DEFAULT_GP_THRESHOLDS = {"warn_gp_pct": 60, "auto_cap_gp_pct": 85}


async def get_gp_thresholds():
    from helpers.gold_gp_tiers import DEFAULT_GOLD_GP_TIERS, normalize_gold_gp_tiers
    rec = await db.settings.find_one({"setting_type": "gp_thresholds"}, {"_id": 0})
    if not rec:
        return {**DEFAULT_GP_THRESHOLDS, "gold_gp_tiers": deepcopy(DEFAULT_GOLD_GP_TIERS)}
    try:
        tiers = normalize_gold_gp_tiers(rec.get("gold_gp_tiers")) if rec.get("gold_gp_tiers") else deepcopy(DEFAULT_GOLD_GP_TIERS)
    except ValueError:
        tiers = deepcopy(DEFAULT_GOLD_GP_TIERS)
    return {
        "warn_gp_pct": rec.get("warn_gp_pct", DEFAULT_GP_THRESHOLDS["warn_gp_pct"]),
        "auto_cap_gp_pct": rec.get("auto_cap_gp_pct", DEFAULT_GP_THRESHOLDS["auto_cap_gp_pct"]),
        "gold_gp_tiers": tiers,  # pt.297 — per-karat Gold GP % colour floors
    }


class GpThresholdsUpdate(BaseModel):
    warn_gp_pct: Optional[float] = None
    auto_cap_gp_pct: Optional[float] = None
    gold_gp_tiers: Optional[Dict[str, Dict[str, float]]] = None  # pt.297
    changed_by: Optional[str] = None
    changed_by_name: Optional[str] = None


async def _record_gp_audit(action: str, old: dict, new: dict, changed_by: str, changed_by_name: str):
    """Append a GP-threshold change to the finance audit trail."""
    now = datetime.now(timezone.utc)
    uae = now + timedelta(hours=4)  # UAE = UTC+4 (no DST)
    await db.gp_threshold_audit.insert_one({
        "action": action,
        "changed_by": changed_by or "unknown",
        "changed_by_name": changed_by_name or changed_by or "Unknown",
        "warn_gp_pct": {"old": old.get("warn_gp_pct"), "new": new.get("warn_gp_pct")},
        "auto_cap_gp_pct": {"old": old.get("auto_cap_gp_pct"), "new": new.get("auto_cap_gp_pct")},
        "gold_gp_tiers": {"old": old.get("gold_gp_tiers"), "new": new.get("gold_gp_tiers")},
        "timestamp": now.isoformat(),
        "timestamp_display": uae.strftime("%d/%m/%Y %H:%M"),
    })


@router.get("/settings/gp-thresholds")
async def get_gp_thresholds_settings():
    from helpers.gold_gp_tiers import DEFAULT_GOLD_GP_TIERS
    cfg = await get_gp_thresholds()
    return {
        **cfg,
        "defaults": {**DEFAULT_GP_THRESHOLDS, "gold_gp_tiers": deepcopy(DEFAULT_GOLD_GP_TIERS)},
        "description": {
            "warn_gp_pct": "Upload warning: flag any invoice whose Profit exceeds this % of its sale.",
            "auto_cap_gp_pct": "Auto-cap: invoices whose GP exceeds this % of sale are treated as corrupt and neutralised in all GP reports.",
            "gold_gp_tiers": "Gold GP % colour per karat: green at/above the green floor, amber at/above the amber floor, red below it (purity tables in app, PDF and Excel).",
        },
    }


@router.get("/settings/gp-thresholds/audit")
async def get_gp_thresholds_audit(limit: int = 50):
    """Finance audit trail: who changed the GP thresholds, when, and old->new."""
    logs = await db.gp_threshold_audit.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    return {"entries": logs}


@router.put("/settings/gp-thresholds")
async def update_gp_thresholds_settings(update: GpThresholdsUpdate, request: Request):
    update.changed_by, update.changed_by_name = await _gp_manager(request)
    cur = await get_gp_thresholds()
    warn = update.warn_gp_pct if update.warn_gp_pct is not None else cur["warn_gp_pct"]
    cap = update.auto_cap_gp_pct if update.auto_cap_gp_pct is not None else cur["auto_cap_gp_pct"]
    for label, v in (("Warn %", warn), ("Auto-cap %", cap)):
        try:
            fv = float(v)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"{label} must be a number.")
        if not (0 < fv <= 100):
            raise HTTPException(status_code=400, detail=f"{label} must be between 1 and 100.")
    if float(warn) > float(cap):
        raise HTTPException(status_code=400, detail="Warn % cannot be greater than Auto-cap %.")
    from helpers.gold_gp_tiers import normalize_gold_gp_tiers, set_gold_gp_tiers
    try:
        tiers = normalize_gold_gp_tiers(update.gold_gp_tiers) if update.gold_gp_tiers is not None else cur["gold_gp_tiers"]
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    new_vals = {"warn_gp_pct": float(warn), "auto_cap_gp_pct": float(cap), "gold_gp_tiers": tiers}
    await db.settings.update_one(
        {"setting_type": "gp_thresholds"},
        {"$set": {"setting_type": "gp_thresholds", **new_vals, "updated_at": datetime.utcnow().isoformat()}},
        upsert=True,
    )
    from helpers.gp_expr import set_gp_plausible_ratio
    set_gp_plausible_ratio(float(cap) / 100.0)
    set_gold_gp_tiers(tiers)
    # Only log when a value actually changed (avoid noise from no-op saves).
    if new_vals["warn_gp_pct"] != cur["warn_gp_pct"] or new_vals["auto_cap_gp_pct"] != cur["auto_cap_gp_pct"] or tiers != cur["gold_gp_tiers"]:
        await _record_gp_audit("update", cur, new_vals, update.changed_by, update.changed_by_name)
    return {**new_vals, "message": "GP thresholds updated. Auto-cap and Gold GP % colours applied live to all reports."}


@router.post("/settings/gp-thresholds/reset")
async def reset_gp_thresholds(request: Request, changed_by: str = "", changed_by_name: str = ""):
    changed_by, changed_by_name = await _gp_manager(request)
    cur = await get_gp_thresholds()
    await db.settings.delete_one({"setting_type": "gp_thresholds"})
    from helpers.gp_expr import set_gp_plausible_ratio
    from helpers.gold_gp_tiers import DEFAULT_GOLD_GP_TIERS, set_gold_gp_tiers
    set_gp_plausible_ratio(DEFAULT_GP_THRESHOLDS["auto_cap_gp_pct"] / 100.0)
    set_gold_gp_tiers(None)
    defaults = {**DEFAULT_GP_THRESHOLDS, "gold_gp_tiers": deepcopy(DEFAULT_GOLD_GP_TIERS)}
    if cur != defaults:
        await _record_gp_audit("reset", cur, defaults, changed_by, changed_by_name)
    return {**defaults, "message": "GP thresholds reset to defaults."}



# ========== GP RECLAIM WHITELIST (pt.188) ==========
# Barcodes whose genuine high margin is TRUSTED, so the implausible-GP guard
# never caps them in STORE GP (Sales Analysis + Sales Dashboard + PDF/Excel).
# Salesman-incentive GP is intentionally UNAFFECTED. Applied live via
# helpers.gp_expr.set_gp_whitelist(). Restricted (UI-gated) to Tharique (107),
# Javeed (007) and Super Admin.
GP_WL_MANAGERS = {"107", "007", "superadmin"}


async def _get_gp_whitelist_doc():
    rec = await db.settings.find_one({"setting_type": "gp_cap_whitelist"}, {"_id": 0})
    if not rec:
        return {"barcodes": [], "entries": []}
    return {"barcodes": rec.get("barcodes", []), "entries": rec.get("entries", [])}


async def _apply_gp_whitelist():
    """Push the persisted whitelist into the live GP expressions."""
    from helpers.gp_expr import set_gp_whitelist
    doc = await _get_gp_whitelist_doc()
    return set_gp_whitelist(doc["barcodes"])


class GpWhitelistChange(BaseModel):
    barcode: str
    product: Optional[str] = None
    note: Optional[str] = None
    changed_by: Optional[str] = None
    changed_by_name: Optional[str] = None


@router.get("/settings/gp-whitelist")
async def get_gp_whitelist_settings():
    doc = await _get_gp_whitelist_doc()
    return {"barcodes": doc["barcodes"], "entries": doc["entries"], "count": len(doc["barcodes"])}


@router.get("/settings/gp-whitelist/audit")
async def get_gp_whitelist_audit(limit: int = 50):
    logs = await db.gp_whitelist_audit.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    return {"entries": logs}


async def _record_wl_audit(action: str, barcode: str, product: str, changed_by: str, changed_by_name: str, note: str = ""):
    now = datetime.now(timezone.utc)
    uae = now + timedelta(hours=4)
    await db.gp_whitelist_audit.insert_one({
        "action": action,
        "barcode": barcode,
        "product": product or "",
        "note": note or "",
        "changed_by": changed_by or "unknown",
        "changed_by_name": changed_by_name or changed_by or "Unknown",
        "timestamp": now.isoformat(),
        "timestamp_display": uae.strftime("%d/%m/%Y %H:%M"),
    })


@router.post("/settings/gp-whitelist/add")
async def add_gp_whitelist(change: GpWhitelistChange, request: Request):
    if not _gp_wl_actor(change, request):
        raise HTTPException(status_code=403, detail="Only Tharique, Javeed or Super Admin can reclaim barcodes.")
    bc = (change.barcode or "").strip().upper()
    if not bc:
        raise HTTPException(status_code=400, detail="Barcode is required.")
    doc = await _get_gp_whitelist_doc()
    if bc in doc["barcodes"]:
        return {"message": "Already reclaimed.", "count": len(doc["barcodes"]), "barcodes": doc["barcodes"]}
    now = datetime.now(timezone.utc)
    uae = now + timedelta(hours=4)
    entry = {
        "barcode": bc,
        "product": (change.product or "").strip(),
        "note": (change.note or "").strip(),
        "added_by": change.changed_by or "",
        "added_by_name": change.changed_by_name or change.changed_by or "",
        "added_at": now.isoformat(),
        "added_at_display": uae.strftime("%d/%m/%Y %H:%M"),
    }
    await db.settings.update_one(
        {"setting_type": "gp_cap_whitelist"},
        {"$addToSet": {"barcodes": bc, "entries": entry},
         "$set": {"setting_type": "gp_cap_whitelist", "updated_at": now.isoformat()}},
        upsert=True,
    )
    n = await _apply_gp_whitelist()
    await _record_wl_audit("add", bc, entry["product"], change.changed_by, change.changed_by_name, entry["note"])
    return {"message": f"Barcode {bc} reclaimed — its true profit now counts in all store GP reports.", "count": n}


@router.post("/settings/gp-whitelist/remove")
async def remove_gp_whitelist(change: GpWhitelistChange, request: Request):
    if not _gp_wl_actor(change, request):
        raise HTTPException(status_code=403, detail="Only Tharique, Javeed or Super Admin can change reclaimed barcodes.")
    bc = (change.barcode or "").strip().upper()
    if not bc:
        raise HTTPException(status_code=400, detail="Barcode is required.")
    doc = await _get_gp_whitelist_doc()
    new_barcodes = [b for b in doc["barcodes"] if b != bc]
    new_entries = [e for e in doc["entries"] if (e.get("barcode") or "").upper() != bc]
    await db.settings.update_one(
        {"setting_type": "gp_cap_whitelist"},
        {"$set": {"setting_type": "gp_cap_whitelist", "barcodes": new_barcodes,
                  "entries": new_entries, "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )
    n = await _apply_gp_whitelist()
    await _record_wl_audit("remove", bc, "", change.changed_by, change.changed_by_name)
    return {"message": f"Barcode {bc} is capped again by the implausible-GP guard.", "count": n}
