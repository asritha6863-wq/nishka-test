from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
from bson import ObjectId
import uuid
import logging

from database import db
from helpers.serialize import serialize_doc
from helpers.permissions import DEFAULT_MODULE_PERMISSIONS, DEFAULT_RBAC_PERMISSIONS, SYSTEM_ROLES, is_full_access, ALL_ACTIONS, get_canonical_rbac_modules, rbac_module_label, get_recommended_preset
from helpers.walkin_access import walkin_disabled_for_user
from helpers.privacy import can_compare_branches, can_view_full_profile, can_view_security_today, has_full_security_log

async def _fresh_module_gate(request: Request):
    """pt.628 — a tick saved here applies at once: the 30-second module answers (helpers/module_gate) are dropped after every change."""
    yield
    if request.method != "GET":
        from helpers.module_gate import clear
        clear()


router = APIRouter(prefix="/api", tags=["Permissions"], dependencies=[Depends(_fresh_module_gate)])


def _require_admin(request) -> dict:
    """pt.402 — permission changes are for admins / SuperAdmin only (the session middleware already authenticated the caller).
    Before this, any signed-in employee could PUT their own RBAC override."""
    from helpers.session_auth import current_actor
    actor = current_actor(request) if request is not None else {}
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    role = (actor.get("role") or "").lower()
    if actor.get("is_admin") or is_full_access(str(actor.get("employee_id") or ""), role):
        return actor
    raise HTTPException(status_code=403, detail="Only admins can change permissions")

logger = logging.getLogger(__name__)


# ============ Permission Audit Log Helper ============
async def log_permission_change(action_type: str, target_type: str, target_id: str, 
                                 changed_by: str, details: dict, before: dict = None, after: dict = None):
    """Log a permission change to the audit log collection."""
    entry = {
        "action_type": action_type,
        "target_type": target_type,
        "target_id": target_id,
        "changed_by": changed_by,
        "details": details,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if before is not None:
        entry["before"] = before
    if after is not None:
        entry["after"] = after
    
    # Lookup changed_by name
    if changed_by and changed_by != "system":
        user = await db.users.find_one({"employee_id": changed_by}, {"_id": 0, "name": 1})
        if user:
            entry["changed_by_name"] = user.get("name", changed_by)
    
    await db.permission_audit_log.insert_one(entry)


@router.get("/permission-audit-log")
async def get_permission_audit_log(
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    changed_by: Optional[str] = None,
    action_type: Optional[str] = None,
):
    """Get permission audit log with optional filters."""
    query = {}
    if target_type:
        query["target_type"] = target_type
    if target_id:
        query["target_id"] = target_id
    if changed_by:
        query["changed_by"] = changed_by
    if action_type:
        query["action_type"] = action_type
    
    total = await db.permission_audit_log.count_documents(query)
    entries = await db.permission_audit_log.find(query, {"_id": 0}).sort("timestamp", -1).skip(skip).limit(limit).to_list(limit)
    
    return {"total": total, "entries": entries}


class ModulePermissionUpdate(BaseModel):
    modules: Dict[str, bool]

class RoleCreate(BaseModel):
    role_id: str
    name: str
    description: Optional[str] = None

class RoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

class PermissionsUpdate(BaseModel):
    permissions: Dict[str, Dict[str, List[str]]]

class EmployeeModuleOverride(BaseModel):
    modules: Dict[str, bool]

@router.get("/employee-permissions/{employee_id}")
async def get_employee_permissions(employee_id: str):
    """Get employee-specific module permission overrides"""
    override = await db.employee_module_overrides.find_one({"employee_id": employee_id})
    if override:
        return {
            "employee_id": employee_id,
            "modules": override.get("modules", {}),
            "updated_by": override.get("updated_by"),
            "updated_at": override.get("updated_at")
        }
    return {"employee_id": employee_id, "modules": {}, "updated_by": None, "updated_at": None}

@router.put("/employee-permissions/{employee_id}")
async def update_employee_permissions(employee_id: str, update: EmployeeModuleOverride, updated_by: str = "system", request: Request = None):
    _require_admin(request)
    """Set employee-specific module permission overrides (overrides role defaults)"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="Employee not found")
    if user.get("role") == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be overridden")
    await db.employee_module_overrides.update_one(
        {"employee_id": employee_id},
        {"$set": {
            "employee_id": employee_id,
            "modules": update.modules,
            "updated_by": updated_by,
            "updated_at": datetime.utcnow().isoformat()
        }},
        upsert=True
    )
    await log_permission_change("module_override_set", "employee", employee_id, updated_by,
        {"modules_changed": update.modules}, after=update.modules)
    return {"message": f"Permissions overridden for {employee_id}", "employee_id": employee_id, "modules": update.modules}

@router.delete("/employee-permissions/{employee_id}")
async def delete_employee_permissions(employee_id: str, request: Request = None):
    _require_admin(request)
    """Remove employee-specific overrides, revert to role defaults"""
    await db.employee_module_overrides.delete_one({"employee_id": employee_id})
    await log_permission_change("module_override_reset", "employee", employee_id, "system",
        {"action": "Reverted to role defaults"})
    return {"message": f"Overrides removed for {employee_id}, reverted to role defaults"}

class UserRbacOverride(BaseModel):
    permissions: Dict[str, List[str]]
    lock: Optional[bool] = None  # pt.399 — True: save as a complete "ticked only" snapshot; False: unlock; None: keep
    preset: Optional[str] = None  # pt.402 — preset key this lock came from (sales_only / store_head / uploader)

@router.get("/user-rbac/{employee_id}")
async def get_user_rbac(employee_id: str):
    """Get per-user RBAC permission overrides (action-level: view, add, update, delete, etc.)"""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "role": 1, "name": 1, "is_admin": 1, "designation": 1, "branch_id": 1, "department": 1, "download_access": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = (user.get("role") or "employee").lower()
    override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})

    # Hard-locked owner allowlist → full SuperAdmin-equivalent effective perms,
    # regardless of role/override state (mirrors backend SUPERADMIN_EQUIVALENT_IDS).
    if is_full_access(employee_id, role):
        from helpers.module_registry import role_defaults_with_registry as _rd
        sa_perms = await _rd("superadmin")
        return {
            "employee_id": employee_id,
            "name": user.get("name"),
            "role": role,
            "designation": user.get("designation"),
            "is_admin": True,
            "has_override": False,
            "role_defaults": sa_perms,
            "effective_permissions": sa_perms,
            "override_permissions": {},
            "can_download": True,
            "download": {"by_role": True, "access": "off"},
        }

    # Get role defaults: START with hardcoded defaults (+ pt.398 registry-derived defaults), then overlay admin-configured
    # This ensures modules not explicitly saved still have their default permissions
    from helpers.module_registry import role_defaults_with_registry
    role_defaults = await role_defaults_with_registry(role)
    
    saved_role_perms = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved_role_perms and saved_role_perms.get("permissions"):
        # Admin portal has saved custom permissions for this role
        raw_perms = saved_role_perms["permissions"]
        # Convert from {module: {view: true, add: false}} to {module: ["view"]}
        # and overlay onto defaults (saved values take priority)
        for mod, perms in raw_perms.items():
            if isinstance(perms, dict):
                role_defaults[mod] = [k for k, v in perms.items() if v]
            elif isinstance(perms, list):
                role_defaults[mod] = perms
            else:
                role_defaults[mod] = []
    
    # pt.400 — per-user built-in rules (procurement team access, IT-asset caps, WhatsApp / Compare-Branches allow-lists,
    # scheme follow-up for management) are part of the baseline the matrix shows, so ticks == reality
    from helpers.rbac_rules import apply_data_driven
    role_defaults = await apply_data_driven(user, role_defaults)

    # Merge: user override takes priority over role defaults (pt.399: a LOCKED override revokes every unlisted key)
    from helpers.module_registry import override_permissions as _ovr_perms
    applied_override = await _ovr_perms(override)
    effective = {}
    all_modules = set(list(role_defaults.keys()) + list((await role_defaults_with_registry("superadmin")).keys()))
    for mod in all_modules:
        if mod in applied_override:
            effective[mod] = applied_override[mod]
        else:
            effective[mod] = role_defaults.get(mod, [])

    from helpers.permissions import HELPDESK_FLOOR, with_helpdesk_floor   # pt.568 — every employee has Helpdesk
    for mod in HELPDESK_FLOOR:
        effective[mod] = with_helpdesk_floor(mod, effective.get(mod, []))

    # Head Office staff have no Walk-In Tracker regardless of role/override.
    walk_ins_ho_disabled = walkin_disabled_for_user(user)
    if walk_ins_ho_disabled:
        effective["walk_ins"] = []
    from helpers.permissions import can_download, download_access, role_downloads, strip_export   # pt.576 — managers / employees never download
    dl_ok = can_download(user)
    if not dl_ok:
        effective = strip_export(effective, user)
    
    return {
        "can_download": dl_ok,
        "download": {"by_role": role_downloads(user), "access": download_access(user)},   # pt.615 — personal switch
        "employee_id": employee_id,
        "name": user.get("name"),
        "role": role,
        "designation": user.get("designation"),
        "is_admin": user.get("is_admin", False),
        "has_override": override is not None and "permissions" in (override or {}),
        "role_defaults": role_defaults,
        "effective_permissions": effective,
        "override_permissions": override.get("permissions", {}) if override else {},
        "locked": bool(override and override.get("locked")),
        "preset": (override or {}).get("preset") if (override and override.get("locked")) else None,
        "walk_ins_ho_disabled": walk_ins_ho_disabled,
    }

class DownloadAccessIn(BaseModel):
    access: str


@router.put("/user-rbac/{employee_id}/download-access")
async def set_download_access(employee_id: str, body: DownloadAccessIn, request: Request):
    """pt.615 — personal download switch for someone whose role gets no files: off · the Monthly Attendance Sheet only · everything."""
    actor = _require_admin(request)
    from helpers.permissions import DOWNLOAD_ACCESS, download_access, role_downloads
    from helpers.session_auth import invalidate_user_cache
    if body.access not in DOWNLOAD_ACCESS:
        raise HTTPException(status_code=400, detail="Choose off, attendance_sheet or all")
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "department": 1, "download_access": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if role_downloads(user):
        raise HTTPException(status_code=400, detail="Downloads are already on for this person through the role or department")
    before = download_access(user)
    await db.users.update_one({"employee_id": employee_id}, {"$set": {"download_access": body.access}})
    invalidate_user_cache(employee_id)
    await log_permission_change("download_access_set", "employee", employee_id, str(actor.get("employee_id") or ""), {"action": f"Downloads: {before} → {body.access}"})
    return {"employee_id": employee_id, "access": body.access}


@router.put("/user-rbac/{employee_id}")
async def update_user_rbac(employee_id: str, update: UserRbacOverride, updated_by: str = "superadmin", request: Request = None):
    _require_admin(request)
    """Set per-user RBAC permission overrides (action-level control per module).

    Prunes modules whose permissions exactly match role defaults, so role-level
    changes propagate naturally to users without stale overrides blocking them.
    """
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    role = (user.get("role") or "employee").lower()
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be overridden")

    # Build role defaults (DEFAULT_RBAC + pt.398 registry defaults + saved role perms) to compare against
    from helpers.module_registry import role_defaults_with_registry
    role_defaults = await role_defaults_with_registry(role)
    saved_role_perms = await db.rbac_permissions.find_one({"role": role}, {"_id": 0})
    if saved_role_perms and saved_role_perms.get("permissions"):
        for mod, perms in saved_role_perms["permissions"].items():
            if isinstance(perms, dict):
                role_defaults[mod] = [k for k, v in perms.items() if v]
            elif isinstance(perms, list):
                role_defaults[mod] = perms
            else:
                role_defaults[mod] = []

    from helpers.rbac_rules import apply_data_driven
    role_defaults = await apply_data_driven(user, role_defaults)

    # pt.399 — "Lock to ticked only": the override becomes a complete snapshot (nothing pruned, every lockable key
    # written explicitly, `locked: True`) so modules registered later stay hidden until an admin ticks them.
    existing = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0, "locked": 1, "preset": 1})
    locked = update.lock if update.lock is not None else bool(existing and existing.get("locked"))
    if locked:
        from helpers.module_registry import lockable_keys
        snapshot = {mod: list(acts) for mod, acts in (update.permissions or {}).items()}
        for k in await lockable_keys():
            snapshot.setdefault(k, [])
        await db.user_rbac_overrides.update_one(
            {"employee_id": employee_id},
            {"$set": {
                "employee_id": employee_id,
                "permissions": snapshot,
                "locked": True,
                "preset": update.preset,  # only apply-preset sets it; any manual save clears it
                "locked_by": updated_by,
                "locked_at": datetime.utcnow().isoformat(),
                "updated_by": updated_by,
                "updated_at": datetime.utcnow().isoformat()
            }},
            upsert=True
        )
        await db.employee_module_overrides.delete_one({"employee_id": employee_id})
        await log_permission_change("rbac_override_locked", "employee", employee_id, updated_by,
            {"action": "Locked per-user RBAC to ticked modules only", "preset": update.preset}, after=update.permissions)
        return {"message": f"RBAC locked to ticked modules for {employee_id}", "employee_id": employee_id, "locked": True, "preset": update.preset}

    # Prune modules that match role defaults (no need to persist redundant state)
    pruned_perms = {}
    for mod, acts in (update.permissions or {}).items():
        default_acts = set(role_defaults.get(mod, []))
        if set(acts) != default_acts:
            pruned_perms[mod] = acts

    if pruned_perms:
        await db.user_rbac_overrides.update_one(
            {"employee_id": employee_id},
            {"$set": {
                "employee_id": employee_id,
                "permissions": pruned_perms,
                "locked": False,
                "updated_by": updated_by,
                "updated_at": datetime.utcnow().isoformat()
            }},
            upsert=True
        )
    else:
        # User's permissions exactly match role defaults — drop override entirely
        await db.user_rbac_overrides.delete_one({"employee_id": employee_id})
    
    # pt.398 — the legacy employee_module_overrides mirror is gone: RBAC (role defaults → Permission Center → per-user
    # override) is the single source of truth for /my-modules, and the stale mirror kept has_overrides true after a reset.
    await db.employee_module_overrides.delete_one({"employee_id": employee_id})

    await db.audit_log.insert_one({
        "employee_id": updated_by,
        "action": "rbac_override_updated",
        "details": f"Updated RBAC overrides for {employee_id}",
        "target_employee": employee_id,
        "timestamp": datetime.utcnow().isoformat()
    })
    await log_permission_change("rbac_override_set", "employee", employee_id, updated_by,
        {"action": "Set per-user RBAC overrides"}, after=update.permissions)
    
    return {"message": f"RBAC overrides saved for {employee_id}", "employee_id": employee_id}

@router.delete("/user-rbac/{employee_id}")
async def delete_user_rbac(employee_id: str, request: Request = None):
    _require_admin(request)
    """Remove per-user RBAC overrides, revert to role defaults"""
    await db.user_rbac_overrides.delete_one({"employee_id": employee_id})
    await db.employee_module_overrides.delete_one({"employee_id": employee_id})
    await log_permission_change("rbac_override_reset", "employee", employee_id, "system",
        {"action": "Reverted RBAC to role defaults"})
    return {"message": f"RBAC overrides removed for {employee_id}, reverted to role defaults"}

@router.get("/user-rbac-presets")
async def list_lock_presets():
    """pt.402 — one-tap lock presets for Employee Overrides"""
    from helpers.rbac_presets import PRESETS
    return {"presets": PRESETS}


@router.post("/user-rbac/{employee_id}/apply-preset")
async def apply_lock_preset(employee_id: str, request: Request, preset: str = Query(...), updated_by: str = Query("system")):
    """pt.402 — tick exactly the preset's modules and lock (everything else revoked, incl. future modules)."""
    from helpers.rbac_presets import PRESET_BY_KEY
    _require_admin(request)
    p = PRESET_BY_KEY.get(preset)
    if not p:
        raise HTTPException(status_code=404, detail=f"Unknown preset '{preset}'")
    return await update_user_rbac(employee_id, UserRbacOverride(permissions={k: list(v) for k, v in p["permissions"].items()}, lock=True, preset=preset), updated_by, request)


@router.get("/user-rbac-list")
async def get_all_user_rbac():
    """Get all users who have RBAC overrides"""
    overrides = await db.user_rbac_overrides.find({}, {"_id": 0}).to_list(500)
    return overrides



@router.get("/module-permissions")
async def get_all_module_permissions():
    """Get module permissions for all roles (HR/COO/SuperAdmin only)"""
    permissions = await db.module_permissions.find({}).to_list(100)
    
    # Build result: merge defaults with saved (so new keys always appear)
    result = {}
    for role in DEFAULT_MODULE_PERMISSIONS.keys():
        saved = next((p for p in permissions if p.get("role") == role), None)
        merged = dict(DEFAULT_MODULE_PERMISSIONS[role])
        if saved:
            merged.update(saved.get("modules", {}))
            result[role] = {
                "modules": merged,
                "updated_by": saved.get("updated_by"),
                "updated_at": saved.get("updated_at")
            }
        else:
            result[role] = {
                "modules": merged,
                "updated_by": None,
                "updated_at": None
            }
    
    return result

@router.get("/module-permissions/{role}")
async def get_role_module_permissions(role: str):
    """Get module permissions for a specific role"""
    if role not in DEFAULT_MODULE_PERMISSIONS and role != "superadmin":
        raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return {"role": role, "modules": DEFAULT_MODULE_PERMISSIONS["superadmin"]}
    
    # Merge defaults with saved so new keys always appear
    merged = dict(DEFAULT_MODULE_PERMISSIONS.get(role, {}))
    permission = await db.module_permissions.find_one({"role": role})
    if permission:
        merged.update(permission.get("modules", {}))
        return {
            "role": role,
            "modules": merged,
            "updated_by": permission.get("updated_by"),
            "updated_at": permission.get("updated_at")
        }
    
    return {
        "role": role,
        "modules": merged,
        "updated_by": None,
        "updated_at": None
    }

@router.put("/module-permissions/{role}")
async def update_role_module_permissions(role: str, update: ModulePermissionUpdate, updated_by: str = "system", request: Request = None):
    _require_admin(request)
    """Update module permissions for a role (HR/COO/SuperAdmin only)"""
    if role not in DEFAULT_MODULE_PERMISSIONS:
        raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
    
    # SuperAdmin permissions cannot be modified
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be modified")
    
    update_data = {
        "role": role,
        "modules": update.modules,
        "updated_by": updated_by,
        "updated_at": datetime.utcnow()
    }
    
    await db.module_permissions.update_one(
        {"role": role},
        {"$set": update_data},
        upsert=True
    )
    
    # Note: Module visibility is synced FROM RBAC permissions (one-way).
    # We do NOT sync back from module visibility to RBAC to avoid 
    # auto-adding "view" permission when a module is turned on.
    
    # Clear per-employee overrides for this role — portal settings take precedence
    users_of_role = await db.users.find({"role": role}, {"_id": 0, "employee_id": 1}).to_list(10000)
    if users_of_role:
        emp_ids = [u["employee_id"] for u in users_of_role]
        await db.employee_module_overrides.delete_many({"employee_id": {"$in": emp_ids}})
    
    return {
        "message": f"Permissions updated for role: {role}",
        "role": role,
        "modules": update.modules,
        "updated_by": updated_by
    }


async def _check_has_sales_data(employee_id: str, role: str, branch_id: str = None) -> bool:
    """Check if employee or their team has actual sales/incentive data.
    - Executive roles (chairman, md, coo): check if ANY sales data exists company-wide
    - Managers: check their branch records
    - Directors: check branches they oversee
    - Employees/staff: check personal records
    """
    # Executive roles see all company sales — check if ANY data exists
    if role in ("chairman", "md", "coo"):
        any_sales = await db.sales_data.count_documents({})
        if any_sales > 0:
            return True
        any_achievements = await db.sales_achievements.count_documents({})
        if any_achievements > 0:
            return True
        any_incentive = await db.incentive_data.count_documents({})
        if any_incentive > 0:
            return True
        return False

    # Check personal sales data first
    personal_sales = await db.sales_data.count_documents({"employee_id": employee_id})
    if personal_sales > 0:
        return True
    personal_incentive = await db.incentive_data.count_documents({"employee_id": employee_id})
    if personal_incentive > 0:
        return True
    personal_scheme = await db.scheme_incentives.count_documents({"employee_id": employee_id})
    if personal_scheme > 0:
        return True
    personal_achievements = await db.sales_achievements.count_documents({"employee_id": employee_id})
    if personal_achievements > 0:
        return True
    
    # For managers: check their branch
    if role in ("manager",) and branch_id:
        branch_sales = await db.sales_data.count_documents({"branch_id": branch_id})
        if branch_sales > 0:
            return True
        branch_achievements = await db.sales_achievements.count_documents({"branch_id": branch_id})
        if branch_achievements > 0:
            return True
    
    # For directors: check all branches they oversee
    if role in ("director",):
        # Directors may oversee branches where they are listed as director
        branches = await db.branches.find({"director_id": employee_id}).to_list(100)
        branch_ids = [b.get("branch_id") for b in branches]
        if branch_id:
            branch_ids.append(branch_id)
        if branch_ids:
            dir_sales = await db.sales_data.count_documents({"branch_id": {"$in": branch_ids}})
            if dir_sales > 0:
                return True
            dir_achievements = await db.sales_achievements.count_documents({"branch_id": {"$in": branch_ids}})
            if dir_achievements > 0:
                return True
    
    return False


@router.get("/my-modules/{employee_id}")
async def get_my_modules(employee_id: str):
    """Get accessible modules for the current user based on their role + employee overrides"""
    # pt.190 — exclude the heavy base64 `profile_picture`; this hot endpoint runs
    # on every Home load and never needs the avatar. (Reading the full superadmin
    # doc took ~18s and hung "Loading modules...".)
    from helpers.rbac_prefetch import PREFETCH
    _pf = PREFETCH.get()  # pt.402 — bulk callers (Module Audit) hand us users / role matrix / overrides up front
    user = (_pf or {}).get("users", {}).get(employee_id) if _pf else None
    if user is None:
        user = await db.users.find_one({"employee_id": employee_id}, {"profile_picture": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    # v213.47 — Normalize role to lowercase for dictionary lookups. User
    # records sometimes store the role as "COO"/"HR"/"MD" (legacy data) but
    # both DEFAULT_MODULE_PERMISSIONS and DEFAULT_RBAC_PERMISSIONS are keyed
    # lowercase. Without this, COO users get the empty 'employee' fallback
    # and lose access to incidents/quarterly/reports/workflows.
    role_key = (role or "employee").strip().lower()
    
    from helpers.module_registry import all_module_keys, get_module_registry, role_defaults_with_registry
    registry = await get_module_registry()
    # SuperAdmin (or hard-locked owner allowlist) always has full access — every registered module / tile key
    if is_full_access(employee_id, role_key):
        sa_modules = dict(DEFAULT_MODULE_PERMISSIONS["superadmin"])
        for k in all_module_keys(registry):
            sa_modules[k] = True
        return {
            "employee_id": employee_id,
            "role": role,
            "modules": sa_modules,
            "privacy": _privacy_flags(user),
            "has_overrides": False,
        }
    
    # v213.145 — db.module_permissions is now FULLY RETIRED as a source of
    # module visibility. It only ever overrode the 4 legacy modules
    # (reports / quarterly / workflows / incidents) — verified 2026-06-10 it
    # touched nothing else — and their current effective per-role visibility is
    # now baked into DEFAULT_MODULE_PERMISSIONS (see _LEGACY_MODULE_VISIBILITY).
    # RBAC remains authoritative for every RBAC-mapped key below. We therefore
    # no longer read the legacy doc, so db.module_permissions can be dropped
    # with ZERO behavior change.
    modules = dict(DEFAULT_MODULE_PERMISSIONS.get(role_key, DEFAULT_MODULE_PERMISSIONS.get("employee", {})))
    
    # ── RBAC as source of truth for module visibility ──
    # Build effective RBAC permissions: role defaults → saved role perms → user overrides
    rbac_to_mod = {
        "forms": "forms", "employees": "hr_team", "attendance": "attendance",
        "sales_dashboard": "sales", "incentives": "incentives", "sop": "sop",
        "helpdesk": "tickets", "appraisals": "appraisals", "task_management": "tasks",
        "branches": "branches", "crm": "crm", "walk_ins": "walk_ins", "stock_turn": "stock-turn", "travel": "travel",
        # v213.47 — Admin portal modules surfaced so per-user RBAC overrides
        # actually flow into the module visibility check.
        "user_management": "user_management",
        "roles_permissions": "roles_permissions",
        "form_assignments": "form_assignments",
        "responses": "responses",
        "departments": "departments",
        # v213.47 — Sales-dashboard sub-tiles now visible to the mobile UI so
        # admins can grant/revoke individual analytics pages.
        "sales_turnover":     "sales-turnover",
        "branch_performance": "branch-performance",
        "branch_compare":     "branch-compare",
        "top_salespeople":    "top-salespeople",
        "sales_targets":      "sales-targets",
        "performance_review": "performance-review",
        "incentive_audit":    "incentive-audit",
        # 2026-08 — make the existing "Reports & Analytics" permission row
        # actually gate the Reports & Analytics tile (previously the tick did
        # nothing). Defaults mirror prior visibility so nothing changes until an
        # admin edits it in the Permission Center.
        "sales_reports":      "reports",
        # pt.385 — scheme follow-up desk (granted per employee in the Permission Center)
        "scheme_followup":    "scheme_followup",
    }
    
    # Layer 1: Role RBAC defaults from code (+ pt.398 registry-derived defaults for every registered tile)
    # v213.118 — use the normalized lowercase role_key. User records sometimes
    # store the role uppercase ("EMPLOYEE"/"MANAGER"/"DIRECTOR"). Looking up
    # DEFAULT_RBAC_PERMISSIONS with the raw role then returns {} and the user
    # loses EVERY module (walk_ins included). Keyed dicts are all lowercase.
    effective_rbac = await role_defaults_with_registry(role_key)
    
    # Layer 2: Saved role RBAC from DB (admin-configured role permissions override code defaults)
    if _pf is not None:
        saved_role_rbac = _pf.get("roles", {}).get(role) or _pf.get("roles", {}).get(role_key)
    else:
        saved_role_rbac = await db.rbac_permissions.find_one({"role": {"$in": [role, role_key]}})
    if saved_role_rbac and saved_role_rbac.get("permissions"):
        effective_rbac.update(saved_role_rbac["permissions"])
    # pt.444 — everybody punches in / out on the phone (pt.433) and sees "My Duty": the Attendance tile is on for every
    # role, even where an old Permission Center snapshot saved it empty. A per-user Override (below) can still remove it.
    if not effective_rbac.get("attendance"):
        effective_rbac["attendance"] = ["view", "add"]
    
    # Layer 3: Per-user RBAC overrides (highest priority)
    if _pf is not None:
        user_rbac = _pf.get("overrides", {}).get(employee_id)
    else:
        user_rbac = await db.user_rbac_overrides.find_one({"employee_id": employee_id})
    if user_rbac and user_rbac.get("permissions"):
        # pt.399 — a LOCKED override is a complete snapshot (unlisted keys → revoked)
        from helpers.module_registry import override_permissions as _ovr_perms
        user_rbac = {**user_rbac, "permissions": await _ovr_perms(user_rbac)}
    # pt.400 — per-user built-in rules sit between the role matrix and the explicit override (same layer as /user-rbac)
    from helpers.rbac_rules import apply_data_driven
    effective_rbac = await apply_data_driven(user, effective_rbac, set((user_rbac or {}).get("permissions", {}).keys()))
    if user_rbac and user_rbac.get("permissions"):
        effective_rbac.update(user_rbac["permissions"])
    from helpers.permissions import HELPDESK_FLOOR, with_helpdesk_floor   # pt.568 — every employee has Helpdesk (tile + pending tab)
    for _hm in HELPDESK_FLOOR:
        effective_rbac[_hm] = with_helpdesk_floor(_hm, effective_rbac.get(_hm, []))

    # v213.105 — Cascade Sales-Dashboard access to its sub-tiles. When an admin
    # grants `sales_dashboard` (saved to DB) the individual analytics tiles
    # (Sales & Turnover, Branch Performance, …) must light up too. Older saved
    # RBAC docs only stored `sales_dashboard` and never the sub-tile keys, so
    # the tiles fell back to an empty code-default and stayed hidden on the Home
    # page. Inherit the EFFECTIVE parent permission for any sub-tile NOT
    # explicitly configured by saved role RBAC or a per-user override — an
    # explicit [] is still respected, so admins can revoke an individual tile.
    _SALES_DASHBOARD_SUBTILES = [
        "sales_turnover", "branch_performance", "branch_compare",
        "top_salespeople", "sales_targets", "performance_review", "incentive_audit",
    ]
    _explicit_subtile_keys = set()
    if saved_role_rbac and saved_role_rbac.get("permissions"):
        _explicit_subtile_keys |= set(saved_role_rbac["permissions"].keys())
    if user_rbac and user_rbac.get("permissions"):
        _explicit_subtile_keys |= set(user_rbac["permissions"].keys())
    _parent_sd = effective_rbac.get("sales_dashboard", [])
    if isinstance(_parent_sd, list) and _parent_sd:
        for _st in _SALES_DASHBOARD_SUBTILES:
            if _st not in _explicit_subtile_keys:
                effective_rbac[_st] = list(_parent_sd)

    # Apply RBAC as the authoritative source for module visibility.
    # RBAC (role defaults → saved role RBAC → per-user override) is now the
    # SINGLE source of truth so /my-modules always agrees with /user-rbac
    # (which the Permission Center reads). We intentionally NO LONGER AND-gate
    # against the legacy db.module_permissions doc for RBAC-mapped keys — that
    # subtractive gate (old v213.107) was zeroing RBAC-granted sub-tiles and
    # caused the "Permission Center says granted but the app hides it" bug.
    def _granted(k):
        v = effective_rbac.get(k, [])
        return isinstance(v, list) and len(v) > 0

    for rbac_key, mod_key in rbac_to_mod.items():
        modules[mod_key] = _granted(rbac_key)

    # pt.398 — REGISTRY-DRIVEN: every registered module (curated + auto-discovered Home tiles) is gated by its RBAC key,
    # emitted under its registry key AND its mobile tile key, so the Permission Center matrix / per-user Override and the
    # Home grid can never disagree. A per-user override on a key is final (`_user_explicit`); otherwise the module's own
    # built-in rule (data-driven procurement / IT-asset caps / WhatsApp allow-list / Compare-Branches allow-list) decides.
    for _m in registry:
        _g = _granted(_m["rbac"])
        modules[_m["key"]] = _g
        if _m.get("mobile_key"):
            modules[_m["mobile_key"]] = _g

    # v213.141 — Child→parent rollup. A granted sub-tile is useless if its
    # parent module card/tab is hidden, because the user can never reach it.
    # So a parent module is visible when its OWN rbac key OR ANY of its child
    # rbac keys is granted. This keeps every granted permission reachable and
    # fixes "HR has tiles granted but sees no module" (parents were saved empty
    # while children were granted).
    _PARENT_ROLLUP = {
        "sales": ["sales_dashboard", "sales_turnover", "branch_performance",
                  "branch_compare", "top_salespeople", "sales_targets",
                  "performance_review", "incentive_audit"],
        "hr_team": ["employees", "hr_employee_directory", "hr_departments",
                    "hr_create_employee", "hr_forms"],
        "tickets": ["helpdesk", "helpdesk_my_tickets", "helpdesk_pending",
                    "helpdesk_it_queue", "helpdesk_all"],
        "sop": ["sop", "sop_library", "sop_daily", "sop_generate"],
        "tasks": ["task_management", "task_my_tasks", "task_assign", "task_all"],
        "appraisals": ["appraisals", "appraisals_self", "appraisals_manager",
                       "appraisals_director"],
        # pt.398 — `branch_view` / `branch_assign` are hidden API keys (not Permission Center rows); rolling them up leaked the
        # Branches tile to users whose override revoked `branches`.
        "branches": ["branches"],
        "forms": ["forms", "form_assignments", "responses"],
    }
    for _parent, _children in _PARENT_ROLLUP.items():
        if any(_granted(c) for c in _children):
            modules[_parent] = True

    # Head Office staff have no Walk-In Tracker (only SuperAdmin / 007 keep it).
    if walkin_disabled_for_user(user):
        modules["walk_ins"] = False

    # pt.400 — Compare Branches allow-list / procurement team access / IT-asset caps / WhatsApp allow-list / scheme follow-up
    # for management are applied through helpers.rbac_rules (same layer the Permission Center shows) — see above.

    if "view" not in (effective_rbac.get("my_duty") or []):   # pt.634 — 'Swap duty' alone does not open My Duty
        modules["my_duty"] = modules["my-duty"] = False

    # Dependency enforcement: Form Scores tile requires Forms access
    if modules.get("forms") is False:
        modules["form-scores"] = modules["form_scores"] = False
    
    return {
        "employee_id": employee_id,
        "role": role,
        "modules": modules,
        "privacy": _privacy_flags(user),
        "has_overrides": bool(user_rbac and user_rbac.get("permissions")),
        "locked": bool(user_rbac and user_rbac.get("locked")),
    }


def _privacy_flags(user: dict) -> dict:
    """pt.288 — allow-list flags the app uses to gate PII / security surfaces."""
    return {
        "full_profiles": can_view_full_profile(user),
        "security_today": can_view_security_today(user),
        "branch_compare": can_compare_branches(user),
        "security_log_all": has_full_security_log(user),
    }

@router.post("/module-permissions/reset/{role}")
async def reset_role_module_permissions(role: str, reset_by: str = "system", request: Request = None):
    _require_admin(request)
    """Reset module permissions for a role to defaults (HR/COO/SuperAdmin only)"""
    if role not in DEFAULT_MODULE_PERMISSIONS:
        raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
    
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be reset")
    
    # Delete custom permissions, will fall back to defaults
    await db.module_permissions.delete_one({"role": role})
    
    return {
        "message": f"Permissions reset to defaults for role: {role}",
        "role": role,
        "modules": DEFAULT_MODULE_PERMISSIONS[role]
    }

@router.get("/roles")
async def get_all_roles():
    """Get all roles including system and custom roles"""
    # Get saved custom roles from DB
    saved_roles = await db.custom_roles.find({}).to_list(100)
    saved_roles_clean = [{k: v for k, v in role.items() if k != "_id"} for role in saved_roles]
    
    # Build list with system roles first
    all_roles = []
    for role_id in SYSTEM_ROLES:
        # Check if there's saved metadata for this system role
        saved = next((r for r in saved_roles_clean if r.get("role_id") == role_id), None)
        all_roles.append({
            "role_id": role_id,
            "name": saved.get("name") if saved else role_id.replace("_", " ").title(),
            "description": saved.get("description") if saved else f"System role: {role_id}",
            "is_system": True,
            "is_active": saved.get("is_active", True) if saved else True
        })
    
    # Add any custom roles
    for role in saved_roles_clean:
        if role.get("role_id") not in SYSTEM_ROLES:
            all_roles.append({
                "role_id": role.get("role_id"),
                "name": role.get("name", role.get("role_id", "").replace("_", " ").title()),
                "description": role.get("description", ""),
                "is_system": False,
                "is_active": role.get("is_active", True)
            })
    
    return all_roles

@router.post("/roles")
async def create_custom_role(role: RoleCreate, request: Request = None):
    _require_admin(request)
    """Create a new custom role"""
    # Check if role already exists
    existing = await db.custom_roles.find_one({"role_id": role.role_id})
    if existing or role.role_id in SYSTEM_ROLES:
        raise HTTPException(status_code=400, detail="Role ID already exists")
    
    role_doc = {
        "role_id": role.role_id,
        "name": role.name,
        "description": role.description or "",
        "is_system": False,
        "is_active": True,
        "created_at": datetime.utcnow().isoformat()
    }
    
    await db.custom_roles.insert_one(role_doc)
    
    # Initialize empty permissions for this role
    await db.rbac_permissions.update_one(
        {"role": role.role_id},
        {"$set": {"role": role.role_id, "permissions": {}, "updated_at": datetime.utcnow().isoformat()}},
        upsert=True
    )

    # Keep the Master Settings "role" dropdown in sync (single source of truth = /api/roles)
    await db.masters.update_one(
        {"master_type": "role", "value": role.role_id},
        {"$setOnInsert": {
            "item_id": str(uuid.uuid4()), "master_type": "role",
            "value": role.role_id, "created_at": datetime.utcnow().isoformat(),
        }},
        upsert=True,
    )

    return {k: v for k, v in role_doc.items() if k != "_id"}

@router.post("/roles/clone")
async def clone_role(payload: dict, request: Request = None):
    _require_admin(request)
    """Create a new role by copying an existing role's permissions (one-tap duplicate).

    Body: { source_role_id, role_id, name, description? }
    Copies the SOURCE role's effective RBAC + module permissions to the new role,
    and keeps the Master Settings "role" list in sync.
    """
    source_role_id = (payload.get("source_role_id") or "").strip()
    role_id = (payload.get("role_id") or "").strip().lower().replace(" ", "_")
    name = (payload.get("name") or "").strip()
    description = payload.get("description") or ""

    if not source_role_id or not role_id or not name:
        raise HTTPException(status_code=400, detail="source_role_id, role_id and name are required")

    # Source must exist (system or custom)
    if source_role_id not in SYSTEM_ROLES and not await db.custom_roles.find_one({"role_id": source_role_id}):
        raise HTTPException(status_code=404, detail=f"Source role '{source_role_id}' not found")

    # Target must not exist
    if role_id in SYSTEM_ROLES or await db.custom_roles.find_one({"role_id": role_id}):
        raise HTTPException(status_code=400, detail=f"Role '{role_id}' already exists")

    now = datetime.utcnow().isoformat()

    # Effective RBAC permissions of the source = defaults merged with saved overrides
    eff_rbac = dict(DEFAULT_RBAC_PERMISSIONS.get(source_role_id, {}))
    saved_rbac = await db.rbac_permissions.find_one({"role": source_role_id})
    if saved_rbac and saved_rbac.get("permissions"):
        eff_rbac.update(saved_rbac["permissions"])

    # Effective module visibility of the source = defaults merged with saved overrides
    eff_modules = dict(DEFAULT_MODULE_PERMISSIONS.get(source_role_id, {}))
    saved_mod = await db.module_permissions.find_one({"role": source_role_id})
    if saved_mod and saved_mod.get("modules"):
        eff_modules.update(saved_mod["modules"])

    role_doc = {
        "role_id": role_id,
        "name": name,
        "description": description,
        "is_system": False,
        "is_active": True,
        "created_at": now,
        "cloned_from": source_role_id,
    }
    await db.custom_roles.insert_one(role_doc)

    await db.rbac_permissions.update_one(
        {"role": role_id},
        {"$set": {"role": role_id, "permissions": eff_rbac, "updated_at": now}},
        upsert=True,
    )
    if eff_modules:
        await db.module_permissions.update_one(
            {"role": role_id},
            {"$set": {"role": role_id, "modules": eff_modules, "updated_at": now}},
            upsert=True,
        )

    # Keep the Master Settings "role" dropdown in sync (single source of truth = /api/roles)
    await db.masters.update_one(
        {"master_type": "role", "value": role_id},
        {"$setOnInsert": {
            "item_id": str(uuid.uuid4()), "master_type": "role",
            "value": role_id, "created_at": now,
        }},
        upsert=True,
    )

    return {k: v for k, v in role_doc.items() if k != "_id"}


@router.put("/roles/{role_id}")
async def update_role(role_id: str, update: RoleUpdate, request: Request = None):
    _require_admin(request)
    """Update role metadata (name, description, active status)"""
    update_data = {k: v for k, v in update.dict().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No update data provided")
    
    update_data["updated_at"] = datetime.utcnow().isoformat()
    
    await db.custom_roles.update_one(
        {"role_id": role_id},
        {"$set": update_data},
        upsert=True  # Create entry if doesn't exist (for system roles)
    )
    
    return {"message": "Role updated successfully", "role_id": role_id}

@router.delete("/roles/{role_id}")
async def delete_role(role_id: str, request: Request = None):
    _require_admin(request)
    """Delete a custom role (system roles cannot be deleted)"""
    if role_id in SYSTEM_ROLES:
        raise HTTPException(status_code=403, detail="System roles cannot be deleted")
    
    # Delete role
    result = await db.custom_roles.delete_one({"role_id": role_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Role not found")
    
    # Delete associated permissions
    await db.rbac_permissions.delete_one({"role": role_id})

    # Keep the Master Settings "role" dropdown in sync
    await db.masters.delete_many({"master_type": "role", "value": role_id})

    return {"message": "Role deleted successfully", "role_id": role_id}

@router.get("/permissions")
async def get_all_permissions():
    """Get all RBAC permissions for all roles"""
    # Get saved permissions from DB
    saved_perms = await db.rbac_permissions.find({}).to_list(100)
    
    # Build result with defaults for any missing roles
    result = {}
    all_role_ids = list(SYSTEM_ROLES)
    
    # Add custom roles
    custom_roles = await db.custom_roles.find({"role_id": {"$nin": SYSTEM_ROLES}}).to_list(100)
    all_role_ids.extend([r.get("role_id") for r in custom_roles if r.get("role_id")])
    
    from helpers.module_registry import role_defaults_with_registry
    for role_id in all_role_ids:
        saved = next((p for p in saved_perms if p.get("role") == role_id), None)
        # Start with defaults (+ pt.398 registry-derived), overlay saved permissions so new/missing modules keep defaults
        merged = await role_defaults_with_registry(role_id)
        if saved and saved.get("permissions"):
            merged.update(saved.get("permissions"))
        result[role_id] = merged
    
    return result

@router.get("/permissions/{role}")
async def get_role_permissions(role: str):
    """Get RBAC permissions for a specific role"""
    # Check if role exists
    if role not in SYSTEM_ROLES:
        custom = await db.custom_roles.find_one({"role_id": role})
        if not custom:
            raise HTTPException(status_code=404, detail=f"Role not found: {role}")
    
    # Start with defaults (+ pt.398 registry-derived), overlay saved permissions
    from helpers.module_registry import role_defaults_with_registry
    merged = await role_defaults_with_registry(role)
    saved = await db.rbac_permissions.find_one({"role": role})
    if saved and saved.get("permissions"):
        merged.update(saved.get("permissions"))
    
    return {"role": role, "permissions": merged}

@router.post("/permissions")
async def save_all_permissions(data: PermissionsUpdate, request: Request = None):
    _require_admin(request)
    """Save RBAC permissions for all roles at once"""
    saved_count = 0
    
    # Map RBAC modules → module_permission keys
    rbac_to_mod = {
        "forms": "forms", "employees": "hr_team", "attendance": "attendance",
        "sales_dashboard": "sales", "incentives": "incentives", "sop": "sop",
        "helpdesk": "tickets", "appraisals": "appraisals", "task_management": "tasks",
        "branches": "branches", "crm": "crm", "walk_ins": "walk_ins", "stock_turn": "stock-turn", "travel": "travel",
    }
    
    for role, perms in data.permissions.items():
        await db.rbac_permissions.update_one(
            {"role": role},
            {"$set": {
                "role": role,
                "permissions": perms,
                "updated_at": datetime.utcnow().isoformat()
            }},
            upsert=True
        )
        saved_count += 1
        
        # Sync RBAC → Module Permissions (so tab visibility matches RBAC access)
        if role != "superadmin":
            sync_modules = {}
            for rbac_key, mod_key in rbac_to_mod.items():
                if rbac_key in perms:
                    sync_modules[mod_key] = "view" in perms[rbac_key]
            if sync_modules:
                current_mod_perm = await db.module_permissions.find_one({"role": role})
                if current_mod_perm:
                    current_modules = current_mod_perm.get("modules", {})
                else:
                    current_modules = dict(DEFAULT_MODULE_PERMISSIONS.get(role, {}))
                current_modules.update(sync_modules)
                await db.module_permissions.update_one(
                    {"role": role},
                    {"$set": {"role": role, "modules": current_modules, "updated_at": datetime.utcnow()}},
                    upsert=True
                )
    
    return {"message": f"Permissions saved for {saved_count} roles", "saved_count": saved_count}

@router.put("/permissions/{role}")
async def update_role_permissions(role: str, permissions: Dict[str, List[str]], changed_by: str = "system", request: Request = None):
    _require_admin(request)
    """Update RBAC permissions for a specific role"""
    # SuperAdmin permissions cannot be modified (they always have full access)
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be modified")
    
    # Capture before state for audit
    before_doc = await db.rbac_permissions.find_one({"role": role}, {"_id": 0, "permissions": 1})
    before_perms = before_doc.get("permissions", {}) if before_doc else {}
    
    await db.rbac_permissions.update_one(
        {"role": role},
        {"$set": {
            "role": role,
            "permissions": permissions,
            "updated_at": datetime.utcnow().isoformat()
        }},
        upsert=True
    )
    
    # ---- Sync role changes → user overrides ----
    # When role permissions change, propagate new additions to user overrides
    # that have the same module defined (so overrides don't block role-level additions)
    users_with_role = await db.users.find({"role": role}, {"_id": 0, "employee_id": 1}).to_list(1000)
    role_eids = [u["employee_id"] for u in users_with_role]
    if role_eids:
        overrides = await db.user_rbac_overrides.find({"employee_id": {"$in": role_eids}}).to_list(1000)
        for ov in overrides:
            ov_perms = ov.get("permissions", {})
            updated = False
            for mod, new_actions in permissions.items():
                if not isinstance(new_actions, list):
                    continue
                if mod in ov_perms:
                    ov_mod = ov_perms[mod] if isinstance(ov_perms[mod], list) else []
                    # Add any newly granted role actions to the user override
                    for action in new_actions:
                        if action not in ov_mod:
                            ov_mod.append(action)
                            updated = True
                    # Remove any actions removed from role level
                    for action in list(ov_mod):
                        if action not in new_actions:
                            ov_mod.remove(action)
                            updated = True
                    ov_perms[mod] = ov_mod
            if updated:
                await db.user_rbac_overrides.update_one(
                    {"employee_id": ov["employee_id"]},
                    {"$set": {"permissions": ov_perms, "updated_at": datetime.utcnow().isoformat()}}
                )

    # ---- Sync RBAC → Module Permissions ----
    rbac_to_mod = {
        "forms": "forms", "employees": "hr_team", "attendance": "attendance",
        "sales_dashboard": "sales", "incentives": "incentives", "sop": "sop",
        "helpdesk": "tickets", "appraisals": "appraisals", "task_management": "tasks",
        "branches": "branches", "crm": "crm", "walk_ins": "walk_ins", "stock_turn": "stock-turn", "travel": "travel",
    }
    sync_modules = {}
    for rbac_key, mod_key in rbac_to_mod.items():
        if rbac_key in permissions:
            sync_modules[mod_key] = "view" in permissions[rbac_key]
    if sync_modules:
        current_mod_perm = await db.module_permissions.find_one({"role": role})
        if current_mod_perm:
            current_modules = current_mod_perm.get("modules", {})
        else:
            current_modules = dict(DEFAULT_MODULE_PERMISSIONS.get(role, {}))
        current_modules.update(sync_modules)
        await db.module_permissions.update_one(
            {"role": role},
            {"$set": {"role": role, "modules": current_modules, "updated_at": datetime.utcnow()}},
            upsert=True
        )
    
    # Compute what changed for audit
    changed_modules = {}
    all_mods = set(list(before_perms.keys()) + list(permissions.keys()))
    for mod in all_mods:
        old_acts = set(before_perms.get(mod, []) if isinstance(before_perms.get(mod), list) else [])
        new_acts = set(permissions.get(mod, []) if isinstance(permissions.get(mod), list) else [])
        if old_acts != new_acts:
            added = list(new_acts - old_acts)
            removed = list(old_acts - new_acts)
            if added or removed:
                changed_modules[mod] = {"added": added, "removed": removed}
    
    if changed_modules:
        await log_permission_change("role_rbac_update", "role", role, changed_by,
            {"modules_changed": changed_modules}, before=before_perms, after=permissions)
    
    return {"message": f"Permissions updated for role: {role}", "role": role, "permissions": permissions}


# ---------------------------------------------------------------------------
# pt.272 — Access Templates: save a role's effective RBAC matrix as a reusable,
# named template and apply it to any (non-superadmin) role later.
# ---------------------------------------------------------------------------
class AccessTemplateCreate(BaseModel):
    name: str
    source_role: Optional[str] = None
    permissions: Optional[Dict[str, List[str]]] = None
    description: Optional[str] = ""
    created_by: Optional[str] = "system"


async def _effective_role_rbac(role: str) -> Dict[str, List[str]]:
    eff = {k: list(v) for k, v in DEFAULT_RBAC_PERMISSIONS.get(role, {}).items()}
    saved = await db.rbac_permissions.find_one({"role": role}, {"_id": 0, "permissions": 1})
    if saved and saved.get("permissions"):
        eff.update({k: list(v) for k, v in saved["permissions"].items() if isinstance(v, list)})
    return eff


def _template_public(t: dict) -> dict:
    perms = t.get("permissions") or {}
    return {
        "template_id": t.get("template_id"),
        "name": t.get("name"),
        "description": t.get("description") or "",
        "source_role": t.get("source_role"),
        "permissions": perms,
        "module_count": sum(1 for v in perms.values() if v),
        "action_count": sum(len(v) for v in perms.values() if isinstance(v, list)),
        "created_by": t.get("created_by"),
        "created_at": t.get("created_at"),
        "last_applied_to": t.get("last_applied_to"),
        "last_applied_at": t.get("last_applied_at"),
        "apply_count": t.get("apply_count", 0),
    }


@router.get("/access-templates")
async def list_access_templates():
    docs = await db.access_templates.find({}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return {"templates": [_template_public(t) for t in docs]}


@router.post("/access-templates")
async def create_access_template(body: AccessTemplateCreate, request: Request = None):
    _require_admin(request)
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Template name is required")
    if await db.access_templates.find_one({"name_lc": name.lower()}):
        raise HTTPException(status_code=409, detail=f"A template named '{name}' already exists")
    if body.permissions:
        perms = {k: [a for a in v if isinstance(a, str)] for k, v in body.permissions.items() if isinstance(v, list)}
    elif body.source_role:
        if body.source_role == "superadmin":
            raise HTTPException(status_code=400, detail="SuperAdmin cannot be used as a template source")
        if body.source_role not in SYSTEM_ROLES and not await db.custom_roles.find_one({"role_id": body.source_role}):
            raise HTTPException(status_code=404, detail=f"Role '{body.source_role}' not found")
        perms = await _effective_role_rbac(body.source_role)
    else:
        raise HTTPException(status_code=400, detail="Provide a source_role or an explicit permissions map")
    doc = {
        "template_id": str(uuid.uuid4()),
        "name": name,
        "name_lc": name.lower(),
        "description": (body.description or "").strip(),
        "source_role": body.source_role,
        "permissions": perms,
        "created_by": body.created_by or "system",
        "created_at": datetime.utcnow().isoformat(),
        "apply_count": 0,
    }
    await db.access_templates.insert_one(doc)
    await log_permission_change("access_template_created", "template", doc["template_id"], doc["created_by"],
                                {"name": name, "source_role": body.source_role, "module_count": len(perms)})
    return _template_public(doc)


@router.delete("/access-templates/{template_id}")
async def delete_access_template(template_id: str, deleted_by: str = "system", request: Request = None):
    _require_admin(request)
    t = await db.access_templates.find_one({"template_id": template_id}, {"_id": 0, "name": 1})
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.access_templates.delete_one({"template_id": template_id})
    await log_permission_change("access_template_deleted", "template", template_id, deleted_by, {"name": t.get("name")})
    return {"message": f"Template '{t.get('name')}' deleted"}


@router.get("/access-templates/{template_id}/diff/{role}")
async def diff_access_template(template_id: str, role: str):
    """Preview what applying the template to `role` would add / remove."""
    t = await db.access_templates.find_one({"template_id": template_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    current = await _effective_role_rbac(role)
    target = t.get("permissions") or {}
    changes = {}
    for mod in set(current) | set(target):
        cur, new = set(current.get(mod, [])), set(target.get(mod, []))
        if cur != new:
            changes[mod] = {"added": sorted(new - cur), "removed": sorted(cur - new)}
    return {"template_id": template_id, "role": role, "changes": changes, "unchanged": not changes}


@router.post("/access-templates/{template_id}/apply/{role}")
async def apply_access_template(template_id: str, role: str, applied_by: str = "system", request: Request = None):
    _require_admin(request)
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be modified")
    if role not in SYSTEM_ROLES and not await db.custom_roles.find_one({"role_id": role}):
        raise HTTPException(status_code=404, detail=f"Role '{role}' not found")
    t = await db.access_templates.find_one({"template_id": template_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    perms = {k: list(v) for k, v in (t.get("permissions") or {}).items() if isinstance(v, list)}
    await update_role_permissions(role, perms, changed_by=applied_by)
    now = datetime.utcnow().isoformat()
    await db.access_templates.update_one(
        {"template_id": template_id},
        {"$set": {"last_applied_to": role, "last_applied_at": now}, "$inc": {"apply_count": 1}},
    )
    await log_permission_change("access_template_applied", "role", role, applied_by,
                                {"template_id": template_id, "template_name": t.get("name")})
    return {"message": f"Template '{t.get('name')}' applied to {role}", "role": role, "permissions": perms}

@router.get("/permissions/matrix/export")
async def export_permissions_matrix():
    """Download the FULL Roles × Modules × Actions RBAC matrix as CSV (read-only).

    One row per (role, module). Y/N column per action (view, add, update, delete,
    export, approve, publish, assign). Covers system roles + custom roles. Effective
    permissions = role defaults overlaid with any saved overrides (same as
    /permissions), so re-importing an unedited file is a no-op.
    """
    import csv
    import io as _io
    from datetime import datetime as _dt

    modules = get_canonical_rbac_modules()
    saved_roles = await db.custom_roles.find({}, {"_id": 0}).to_list(200)
    role_name = {}
    for r in saved_roles:
        if r.get("role_id"):
            role_name[r["role_id"]] = r.get("name") or r["role_id"].replace("_", " ").title()
    role_ids = list(SYSTEM_ROLES) + [
        r["role_id"] for r in saved_roles if r.get("role_id") and r["role_id"] not in SYSTEM_ROLES
    ]

    saved_perms = await db.rbac_permissions.find({}, {"_id": 0}).to_list(200)
    saved_by_role = {p.get("role"): (p.get("permissions") or {}) for p in saved_perms}

    buf = _io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["role_id", "role_name", "module_key", "module_name"] + list(ALL_ACTIONS))
    for rid in role_ids:
        rname = role_name.get(rid) or rid.replace("_", " ").title()
        eff = dict(DEFAULT_RBAC_PERMISSIONS.get(rid, {}))
        eff.update(saved_by_role.get(rid, {}))
        for mk in modules:
            acts = eff.get(mk, []) or []
            if not isinstance(acts, list):
                acts = []
            row = [rid, rname, mk, rbac_module_label(mk)] + ["Y" if a in acts else "N" for a in ALL_ACTIONS]
            writer.writerow(row)
    buf.seek(0)
    fname = f"permissions_matrix_{_dt.now().strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


_MATRIX_TRUE_CELLS = {"Y", "YES", "TRUE", "1", "X", "✓", "✔"}


@router.post("/permissions/matrix/import")
async def import_permissions_matrix(
    file: UploadFile = File(...),
    dry_run: bool = Query(True, description="When true (default) compute changes WITHOUT writing"),
    changed_by: str = Query("system"),
    request: Request = None,
):
    """Import an edited permissions-matrix CSV (the format produced by
    /permissions/matrix/export).

    dry_run=true (default) → returns the exact per-role changes (added/removed
    actions per module) WITHOUT writing anything — used to preview before confirm.
    dry_run=false → applies the changes via the standard role-update path
    (audit-logged, user overrides + module visibility synced). The SuperAdmin row
    is always ignored (its permissions are immutable). Unknown roles/modules are
    skipped with a warning. Partial CSVs are supported (only listed modules change).
    """
    _require_admin(request)
    import csv
    import io as _io

    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    reader = csv.DictReader(_io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="Empty or unreadable CSV file")
    header_lc = {(h or "").strip().lower() for h in reader.fieldnames}
    if not {"role_id", "module_key"}.issubset(header_lc):
        raise HTTPException(
            status_code=400,
            detail="CSV must include 'role_id' and 'module_key' columns plus action columns "
                   "(view, add, update, delete, export, approve, publish, assign).",
        )

    canonical = set(get_canonical_rbac_modules())
    valid_roles = set(SYSTEM_ROLES)
    async for r in db.custom_roles.find({}, {"_id": 0, "role_id": 1}):
        if r.get("role_id"):
            valid_roles.add(r["role_id"])

    def cell(row: dict, name: str) -> str:
        for k, v in row.items():
            if (k or "").strip().lower() == name:
                return (v or "").strip()
        return ""

    incoming: Dict[str, Dict[str, list]] = {}
    warnings: List[str] = []
    unknown_roles = set()
    rownum = 1
    for row in reader:
        rownum += 1
        rid = cell(row, "role_id")
        mk = cell(row, "module_key")
        if not rid or not mk:
            continue
        if rid not in valid_roles:
            unknown_roles.add(rid)
            continue
        if mk not in canonical:
            warnings.append(f"Row {rownum}: unknown module '{mk}' ignored")
            continue
        granted = [a for a in ALL_ACTIONS if cell(row, a).upper() in _MATRIX_TRUE_CELLS]
        incoming.setdefault(rid, {})[mk] = granted
    if unknown_roles:
        warnings.append(f"Unknown roles ignored: {', '.join(sorted(unknown_roles))}")
    if not incoming:
        raise HTTPException(status_code=400, detail="No valid (role, module) rows found in CSV")

    saved_perms = await db.rbac_permissions.find({}, {"_id": 0}).to_list(200)
    saved_by_role = {p.get("role"): (p.get("permissions") or {}) for p in saved_perms}

    role_changes = []
    apply_plan: Dict[str, dict] = {}
    col_actions = set(ALL_ACTIONS)
    for rid, mods in incoming.items():
        eff = dict(DEFAULT_RBAC_PERMISSIONS.get(rid, {}))
        eff.update(saved_by_role.get(rid, {}))
        new_perms = dict(eff)
        changes = {}
        for mk, acts in mods.items():
            old = set(eff.get(mk, []) if isinstance(eff.get(mk), list) else [])
            # Preserve any currently-granted actions that are NOT represented as
            # CSV columns (e.g. a custom 'reject' action saved in production) so a
            # round-trip of the 8-action matrix never silently strips them.
            preserved = {a for a in old if a not in col_actions}
            new = set(acts) | preserved
            new_perms[mk] = sorted(new)
            if old != new:
                changes[mk] = {
                    "module_name": rbac_module_label(mk),
                    "added": sorted(new - old),
                    "removed": sorted(old - new),
                }
        if not changes:
            continue
        is_super = rid == "superadmin"
        role_changes.append({
            "role_id": rid,
            "change_count": len(changes),
            "changes": changes,
            "skipped": is_super,
            "skip_reason": "SuperAdmin permissions cannot be modified" if is_super else None,
        })
        if not is_super:
            apply_plan[rid] = new_perms

    role_changes.sort(key=lambda x: x["role_id"])
    applied = []
    if not dry_run:
        for rid in sorted(apply_plan):
            await update_role_permissions(rid, apply_plan[rid], changed_by)
            applied.append(rid)
        if applied:
            await log_permission_change(
                "permissions_matrix_import", "matrix", ",".join(applied), changed_by,
                {"applied_roles": applied, "warnings": warnings},
            )

    return {
        "dry_run": dry_run,
        "roles_with_changes": len(role_changes),
        "role_changes": role_changes,
        "applied_roles": applied,
        "warnings": warnings,
    }


@router.post("/permissions/reset/{role}")
async def reset_role_permissions(role: str, reset_by: str = "system", request: Request = None):
    _require_admin(request)
    """Reset a role's RBAC permissions to defaults"""
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be reset")
    
    # Delete saved permissions (will fall back to defaults)
    await db.rbac_permissions.delete_one({"role": role})
    
    # Also sync module_permissions to match the code defaults
    # This prevents stale module visibility data
    default_perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    rbac_to_mod = {
        "forms": "forms", "employees": "hr_team", "attendance": "attendance",
        "sales_dashboard": "sales", "incentives": "incentives", "sop": "sop",
        "helpdesk": "tickets", "appraisals": "appraisals", "task_management": "tasks",
        "branches": "branches", "crm": "crm", "walk_ins": "walk_ins", "stock_turn": "stock-turn", "travel": "travel",
    }
    sync_modules = {}
    for rbac_key, mod_key in rbac_to_mod.items():
        sync_modules[mod_key] = "view" in default_perms.get(rbac_key, [])
    
    current_mod_perm = await db.module_permissions.find_one({"role": role})
    if current_mod_perm:
        current_modules = current_mod_perm.get("modules", {})
    else:
        current_modules = dict(DEFAULT_MODULE_PERMISSIONS.get(role, {}))
    current_modules.update(sync_modules)
    await db.module_permissions.update_one(
        {"role": role},
        {"$set": {"role": role, "modules": current_modules, "updated_at": datetime.utcnow()}},
        upsert=True
    )
    
    await log_permission_change("role_rbac_reset", "role", role, reset_by,
        {"action": f"Reset {role} RBAC to defaults"}, after=default_perms)
    
    return {
        "message": f"Permissions reset to defaults for role: {role}",
        "role": role,
        "permissions": default_perms
    }


@router.get("/permissions/preset/{role}")
async def get_role_preset(role: str):
    """Preview the recommended permission preset for a role (no write)."""
    return {"role": role, "permissions": get_recommended_preset(role)}


@router.post("/permissions/apply-preset/{role}")
async def apply_role_preset(role: str, applied_by: str = "system", request: Request = None):
    _require_admin(request)
    """Apply the recommended 'sensible defaults' permission preset for a role.

    One-click setup: writes the curated recommended RBAC bundle for the role
    (and syncs module visibility via the shared write-path), so an admin can
    stand up a role's access without ticking each box. Fine-tuning individual
    ticks afterwards still works.
    """
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be modified")
    preset = get_recommended_preset(role)
    if not preset:
        raise HTTPException(status_code=404, detail=f"No preset defined for role '{role}'")
    result = await update_role_permissions(role, preset, changed_by=applied_by)
    return {"message": f"Recommended preset applied for role: {role}", "role": role,
            "permissions": preset, "detail": result}

@router.get("/modules-registry")
async def get_modules_registry(grouped: bool = False, rescan: bool = False):
    """Single source of truth for the app's assignable modules.

    Powers BOTH the Portal Permission Center and the mobile Roles &
    Permissions screen so a module added to the codebase auto-surfaces in the
    UI with no manual per-screen registration. Set `grouped=true` for the
    category-grouped shape the mobile screen expects; `rescan=true` forces a
    fresh filesystem discovery + persist.
    """
    from helpers.module_registry import get_module_registry, group_by_category
    modules = await get_module_registry(force_scan=rescan)
    payload = {"modules": modules, "total": len(modules)}
    if grouped:
        payload["grouped"] = group_by_category(modules)
    return payload


@router.post("/modules-registry/rescan")
async def rescan_modules_registry(requested_by: str = "system", request: Request = None):
    _require_admin(request)
    """Force a filesystem re-scan of the frontend app folder to discover any
    newly-added module and persist it to the shared registry (so it appears
    on production too). Admin/full-access callers only."""
    if requested_by and requested_by != "system":
        u = await db.users.find_one({"employee_id": requested_by}, {"_id": 0, "role": 1, "is_admin": 1})
        role = (u or {}).get("role", "")
        if not (is_full_access(requested_by, role) or (u or {}).get("is_admin")):
            raise HTTPException(status_code=403, detail="Not authorised to rescan modules")
    from helpers.module_registry import get_module_registry
    modules = await get_module_registry(force_scan=True)
    discovered = [m for m in modules if m.get("discovered")]
    return {"message": "Module registry rescanned", "total": len(modules),
            "discovered_count": len(discovered), "discovered": discovered}


@router.get("/check-permission/{employee_id}/{module}/{action}")
async def check_permission(employee_id: str, module: str, action: str):
    """Check if an employee has a specific permission on a module"""
    # Get user's role
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    
    # SuperAdmin (or hard-locked owner allowlist) always has full access
    if is_full_access(employee_id, role):
        return {"has_permission": True, "role": role, "module": module, "action": action}
    
    # Merge: start with defaults, overlay saved so missing modules keep defaults
    merged = dict(DEFAULT_RBAC_PERMISSIONS.get(role, {}))
    saved = await db.rbac_permissions.find_one({"role": role})
    if saved and saved.get("permissions"):
        merged.update(saved.get("permissions"))
    
    module_perms = merged.get(module, [])
    has_permission = action in module_perms
    
    return {
        "has_permission": has_permission,
        "role": role,
        "module": module,
        "action": action,
        "allowed_actions": module_perms
    }

# ============ Permission Enforcement Helper ============

async def verify_permission(employee_id: str, module: str, action: str) -> bool:
    """
    Verify if an employee has permission to perform an action on a module.
    Returns True if permitted, raises HTTPException if not.
    """
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    role = user.get("role", "employee")
    if is_full_access(employee_id, role):
        return True
    
    # Merge: start with defaults, overlay saved so missing modules keep defaults
    merged = dict(DEFAULT_RBAC_PERMISSIONS.get(role, {}))
    saved = await db.rbac_permissions.find_one({"role": role})
    if saved and saved.get("permissions"):
        merged.update(saved.get("permissions"))
    
    module_perms = merged.get(module, [])
    if action not in module_perms:
        raise HTTPException(
            status_code=403, 
            detail=f"Permission denied: {role} cannot {action} {module}"
        )
    
    return True

async def get_user_permissions(employee_id: str, module: str) -> list:
    """Get list of allowed actions for a user on a specific module"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        return []
    
    role = user.get("role", "employee")
    if is_full_access(employee_id, role):
        return list(ALL_ACTIONS)
    
    # Merge: start with defaults, overlay saved so missing modules keep defaults
    merged = dict(DEFAULT_RBAC_PERMISSIONS.get(role, {}))
    saved = await db.rbac_permissions.find_one({"role": role})
    if saved and saved.get("permissions"):
        merged.update(saved.get("permissions"))
    
    return merged.get(module, [])

