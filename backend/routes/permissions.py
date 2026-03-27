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
from helpers.permissions import DEFAULT_MODULE_PERMISSIONS, DEFAULT_RBAC_PERMISSIONS, SYSTEM_ROLES, verify_permission, get_user_permissions

router = APIRouter(prefix="/api", tags=["Permissions"])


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
async def update_employee_permissions(employee_id: str, update: EmployeeModuleOverride, updated_by: str = "system"):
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
    return {"message": f"Permissions overridden for {employee_id}", "employee_id": employee_id, "modules": update.modules}

@router.delete("/employee-permissions/{employee_id}")
async def delete_employee_permissions(employee_id: str):
    """Remove employee-specific overrides, revert to role defaults"""
    await db.employee_module_overrides.delete_one({"employee_id": employee_id})
    return {"message": f"Overrides removed for {employee_id}, reverted to role defaults"}

class UserRbacOverride(BaseModel):
    permissions: Dict[str, List[str]]

@router.get("/user-rbac/{employee_id}")
async def get_user_rbac(employee_id: str):
    """Get per-user RBAC permission overrides (action-level: view, add, update, delete, etc.)"""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1, "name": 1, "is_admin": 1, "designation": 1})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    override = await db.user_rbac_overrides.find_one({"employee_id": employee_id}, {"_id": 0})
    
    # Get role defaults
    role_defaults = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    # Merge: override takes priority
    effective = {}
    all_modules = set(list(role_defaults.keys()) + list(DEFAULT_RBAC_PERMISSIONS.get("superadmin", {}).keys()))
    for mod in all_modules:
        if override and "permissions" in override and mod in override["permissions"]:
            effective[mod] = override["permissions"][mod]
        else:
            effective[mod] = role_defaults.get(mod, [])
    
    return {
        "employee_id": employee_id,
        "name": user.get("name"),
        "role": role,
        "designation": user.get("designation"),
        "is_admin": user.get("is_admin", False),
        "has_override": override is not None and "permissions" in (override or {}),
        "role_defaults": role_defaults,
        "effective_permissions": effective,
        "override_permissions": override.get("permissions", {}) if override else {}
    }

@router.put("/user-rbac/{employee_id}")
async def update_user_rbac(employee_id: str, update: UserRbacOverride, updated_by: str = "superadmin"):
    """Set per-user RBAC permission overrides (action-level control per module)"""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.get("role") == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be overridden")
    
    await db.user_rbac_overrides.update_one(
        {"employee_id": employee_id},
        {"$set": {
            "employee_id": employee_id,
            "permissions": update.permissions,
            "updated_by": updated_by,
            "updated_at": datetime.utcnow().isoformat()
        }},
        upsert=True
    )
    
    # ---- Sync per-user RBAC → employee_module_overrides ----
    rbac_to_mod = {
        "forms": "forms", "employees": "hr_team", "attendance": "attendance",
        "sales_dashboard": "sales", "incentives": "incentives", "sop": "sop",
        "helpdesk": "tickets", "appraisals": "appraisals", "task_management": "tasks",
        "branches": "branches",
    }
    sync_modules = {}
    for rbac_key, mod_key in rbac_to_mod.items():
        if rbac_key in update.permissions:
            sync_modules[mod_key] = "view" in update.permissions[rbac_key]
    if sync_modules:
        existing = await db.employee_module_overrides.find_one({"employee_id": employee_id})
        current = existing.get("modules", {}) if existing else {}
        current.update(sync_modules)
        await db.employee_module_overrides.update_one(
            {"employee_id": employee_id},
            {"$set": {"employee_id": employee_id, "modules": current, "updated_by": updated_by, "updated_at": datetime.utcnow().isoformat()}},
            upsert=True
        )
    
    await db.audit_log.insert_one({
        "employee_id": updated_by,
        "action": "rbac_override_updated",
        "details": f"Updated RBAC overrides for {employee_id}",
        "target_employee": employee_id,
        "timestamp": datetime.utcnow().isoformat()
    })
    
    return {"message": f"RBAC overrides saved for {employee_id}", "employee_id": employee_id}

@router.delete("/user-rbac/{employee_id}")
async def delete_user_rbac(employee_id: str):
    """Remove per-user RBAC overrides, revert to role defaults"""
    await db.user_rbac_overrides.delete_one({"employee_id": employee_id})
    return {"message": f"RBAC overrides removed for {employee_id}, reverted to role defaults"}

@router.get("/user-rbac-list")
async def get_all_user_rbac():
    """Get all users who have RBAC overrides"""
    overrides = await db.user_rbac_overrides.find({}, {"_id": 0}).to_list(500)
    return overrides



@router.get("/module-permissions")
async def get_all_module_permissions():
    """Get module permissions for all roles (HR/COO/SuperAdmin only)"""
    permissions = await db.module_permissions.find({}).to_list(100)
    
    # Build result with defaults for any missing roles
    result = {}
    for role in DEFAULT_MODULE_PERMISSIONS.keys():
        # Find saved permission for this role
        saved = next((p for p in permissions if p.get("role") == role), None)
        if saved:
            result[role] = {
                "modules": saved.get("modules", DEFAULT_MODULE_PERMISSIONS[role]),
                "updated_by": saved.get("updated_by"),
                "updated_at": saved.get("updated_at")
            }
        else:
            result[role] = {
                "modules": DEFAULT_MODULE_PERMISSIONS[role],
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
    
    permission = await db.module_permissions.find_one({"role": role})
    if permission:
        return {
            "role": role,
            "modules": permission.get("modules", DEFAULT_MODULE_PERMISSIONS.get(role, {})),
            "updated_by": permission.get("updated_by"),
            "updated_at": permission.get("updated_at")
        }
    
    # Return defaults if no custom permission set
    return {
        "role": role,
        "modules": DEFAULT_MODULE_PERMISSIONS.get(role, {}),
        "updated_by": None,
        "updated_at": None
    }

@router.put("/module-permissions/{role}")
async def update_role_module_permissions(role: str, update: ModulePermissionUpdate, updated_by: str = "system"):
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
    
    result = await db.module_permissions.update_one(
        {"role": role},
        {"$set": update_data},
        upsert=True
    )
    
    # ---- Sync Module Permissions → RBAC ----
    mod_to_rbac = {
        "forms": "forms", "hr_team": "employees", "attendance": "attendance",
        "sales": "sales_dashboard", "incentives": "incentives", "sop": "sop",
        "tickets": "helpdesk", "appraisals": "appraisals", "tasks": "task_management",
        "branches": "branches",
    }
    current_rbac = await db.rbac_permissions.find_one({"role": role})
    if current_rbac and current_rbac.get("permissions"):
        rbac_perms = dict(current_rbac["permissions"])
    else:
        rbac_perms = dict(DEFAULT_RBAC_PERMISSIONS.get(role, {}))
    changed = False
    for mod_key, rbac_key in mod_to_rbac.items():
        if mod_key in update.modules:
            if update.modules[mod_key]:
                if rbac_key not in rbac_perms:
                    rbac_perms[rbac_key] = ["view"]
                    changed = True
                elif "view" not in rbac_perms[rbac_key]:
                    rbac_perms[rbac_key].append("view")
                    changed = True
            else:
                if rbac_key in rbac_perms and "view" in rbac_perms[rbac_key]:
                    rbac_perms[rbac_key].remove("view")
                    changed = True
    if changed:
        await db.rbac_permissions.update_one(
            {"role": role},
            {"$set": {"role": role, "permissions": rbac_perms, "updated_at": datetime.utcnow().isoformat()}},
            upsert=True
        )
    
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
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return {
            "employee_id": employee_id,
            "role": role,
            "modules": DEFAULT_MODULE_PERMISSIONS["superadmin"]
        }
    
    # Start with role-based module permissions
    permission = await db.module_permissions.find_one({"role": role})
    if permission:
        modules = dict(permission.get("modules", DEFAULT_MODULE_PERMISSIONS.get(role, {})))
    else:
        modules = dict(DEFAULT_MODULE_PERMISSIONS.get(role, {}))
    
    # Apply RBAC restrictions — role-level first
    rbac_saved = await db.rbac_permissions.find_one({"role": role})
    # Map RBAC keys to frontend module tile keys
    # Some RBAC keys map to multiple module tiles (e.g., branches -> both 'branches' and 'branch-performance')
    rbac_to_modules = {
        "forms": ["forms"],
        "employees": ["hr_team"],
        "attendance": ["attendance"],
        "sales_dashboard": ["sales"],
        "incentives": ["incentives"],
        "sop": ["sop"],
        "helpdesk": ["tickets"],
        "appraisals": ["appraisals"],
        "task_management": ["tasks"],
        "branches": ["branch-performance", "branches"],
        "departments": ["hr_team"],
    }
    # Resolve RBAC: prefer DB-saved, fall back to hardcoded defaults
    rbac_perms = None
    if rbac_saved and rbac_saved.get("permissions"):
        rbac_perms = rbac_saved["permissions"]
    else:
        default_rbac = DEFAULT_RBAC_PERMISSIONS.get(role, {})
        if default_rbac:
            rbac_perms = default_rbac
    
    if rbac_perms:
        # Collect which module tiles should be enabled vs disabled by RBAC
        # If multiple RBAC keys map to the same tile, ANY having "view" wins
        rbac_enabled = set()
        rbac_disabled = set()
        for rbac_key, module_keys in rbac_to_modules.items():
            if rbac_key in rbac_perms:
                actions = rbac_perms[rbac_key]
                if actions and "view" in actions:
                    for mk in module_keys:
                        rbac_enabled.add(mk)
                else:
                    for mk in module_keys:
                        rbac_disabled.add(mk)
            # If rbac_key not in rbac_perms, leave module_permissions as-is
        # Apply: enable takes priority over disable (for multi-key mappings)
        for mk in rbac_enabled:
            modules[mk] = True
        for mk in rbac_disabled:
            if mk not in rbac_enabled:
                modules[mk] = False
    
    # Apply per-user RBAC overrides (takes priority over role-level)
    user_rbac = await db.user_rbac_overrides.find_one({"employee_id": employee_id})
    if user_rbac and user_rbac.get("permissions"):
        user_perms = user_rbac["permissions"]
        for rbac_key, module_keys in rbac_to_modules.items():
            if rbac_key in user_perms:
                actions = user_perms[rbac_key]
                if not actions or "view" not in actions:
                    for mk in module_keys:
                        modules[mk] = False
                else:
                    for mk in module_keys:
                        modules[mk] = True
    
    # Apply employee-specific overrides (these take priority)
    emp_override = await db.employee_module_overrides.find_one({"employee_id": employee_id})
    if emp_override and emp_override.get("modules"):
        for mod_key, enabled in emp_override["modules"].items():
            modules[mod_key] = enabled
    
    # Dependency enforcement: Form Scores tile requires Forms access
    if modules.get("forms") == False:
        modules["sales"] = False
    
    # ===== Data-driven Incentive/Sales visibility =====
    # If there's an explicit user-level RBAC override for incentives, respect it.
    # Otherwise, auto-show/hide based on whether the user has actual sales data.
    has_explicit_incentive_override = False
    if user_rbac and user_rbac.get("permissions"):
        up = user_rbac["permissions"]
        if "incentives" in up and len(up["incentives"]) > 0:
            has_explicit_incentive_override = True
        if "sales_dashboard" in up and len(up["sales_dashboard"]) > 0:
            has_explicit_incentive_override = True
    
    if not has_explicit_incentive_override:
        has_sales = await _check_has_sales_data(employee_id, role, user.get("branch_id"))
        if not has_sales:
            modules["incentives"] = False
            modules["sales"] = False
        else:
            modules["incentives"] = True
            modules["sales"] = True
    
    return {
        "employee_id": employee_id,
        "role": role,
        "modules": modules,
        "has_overrides": bool(emp_override and emp_override.get("modules"))
    }

@router.post("/module-permissions/reset/{role}")
async def reset_role_module_permissions(role: str, reset_by: str = "system"):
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
async def create_custom_role(role: RoleCreate):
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
    
    return {k: v for k, v in role_doc.items() if k != "_id"}

@router.put("/roles/{role_id}")
async def update_role(role_id: str, update: RoleUpdate):
    """Update role metadata (name, description, active status)"""
    update_data = {k: v for k, v in update.dict().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="No update data provided")
    
    update_data["updated_at"] = datetime.utcnow().isoformat()
    
    result = await db.custom_roles.update_one(
        {"role_id": role_id},
        {"$set": update_data},
        upsert=True  # Create entry if doesn't exist (for system roles)
    )
    
    return {"message": "Role updated successfully", "role_id": role_id}

@router.delete("/roles/{role_id}")
async def delete_role(role_id: str):
    """Delete a custom role (system roles cannot be deleted)"""
    if role_id in SYSTEM_ROLES:
        raise HTTPException(status_code=403, detail="System roles cannot be deleted")
    
    # Delete role
    result = await db.custom_roles.delete_one({"role_id": role_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Role not found")
    
    # Delete associated permissions
    await db.rbac_permissions.delete_one({"role": role_id})
    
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
    
    for role_id in all_role_ids:
        saved = next((p for p in saved_perms if p.get("role") == role_id), None)
        if saved and saved.get("permissions"):
            result[role_id] = saved.get("permissions")
        else:
            # Use default if available, otherwise empty
            result[role_id] = DEFAULT_RBAC_PERMISSIONS.get(role_id, {})
    
    return result

@router.get("/permissions/{role}")
async def get_role_permissions(role: str):
    """Get RBAC permissions for a specific role"""
    # Check if role exists
    if role not in SYSTEM_ROLES:
        custom = await db.custom_roles.find_one({"role_id": role})
        if not custom:
            raise HTTPException(status_code=404, detail=f"Role not found: {role}")
    
    # Get saved permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        return {"role": role, "permissions": saved.get("permissions")}
    else:
        # Return default permissions
        return {"role": role, "permissions": DEFAULT_RBAC_PERMISSIONS.get(role, {})}

@router.post("/permissions")
async def save_all_permissions(data: PermissionsUpdate):
    """Save RBAC permissions for all roles at once"""
    saved_count = 0
    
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
    
    return {"message": f"Permissions saved for {saved_count} roles", "saved_count": saved_count}

@router.put("/permissions/{role}")
async def update_role_permissions(role: str, permissions: Dict[str, List[str]]):
    """Update RBAC permissions for a specific role"""
    # SuperAdmin permissions cannot be modified (they always have full access)
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be modified")
    
    await db.rbac_permissions.update_one(
        {"role": role},
        {"$set": {
            "role": role,
            "permissions": permissions,
            "updated_at": datetime.utcnow().isoformat()
        }},
        upsert=True
    )
    
    # ---- Sync RBAC → Module Permissions ----
    rbac_to_mod = {
        "forms": "forms", "employees": "hr_team", "attendance": "attendance",
        "sales_dashboard": "sales", "incentives": "incentives", "sop": "sop",
        "helpdesk": "tickets", "appraisals": "appraisals", "task_management": "tasks",
        "branches": "branches",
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
    
    return {"message": f"Permissions updated for role: {role}", "role": role, "permissions": permissions}

@router.post("/permissions/reset/{role}")
async def reset_role_permissions(role: str):
    """Reset a role's RBAC permissions to defaults"""
    if role == "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin permissions cannot be reset")
    
    # Delete saved permissions (will fall back to defaults)
    await db.rbac_permissions.delete_one({"role": role})
    
    default_perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    return {
        "message": f"Permissions reset to defaults for role: {role}",
        "role": role,
        "permissions": default_perms
    }

@router.get("/check-permission/{employee_id}/{module}/{action}")
async def check_permission(employee_id: str, module: str, action: str):
    """Check if an employee has a specific permission on a module"""
    # Get user's role
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    role = user.get("role", "employee")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return {"has_permission": True, "role": role, "module": module, "action": action}
    
    # Get role's permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        perms = saved.get("permissions")
    else:
        perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    module_perms = perms.get(module, [])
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
    Used as a helper function in endpoints that need permission enforcement.
    """
    # Get user's role
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    role = user.get("role", "employee")
    
    # SuperAdmin always has full access
    if role == "superadmin":
        return True
    
    # Get role's permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        perms = saved.get("permissions")
    else:
        perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    module_perms = perms.get(module, [])
    has_permission = action in module_perms
    
    if not has_permission:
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
    
    # SuperAdmin has all permissions
    if role == "superadmin":
        return ["view", "add", "update", "delete", "export", "approve", "publish", "assign"]
    
    # Get role's permissions
    saved = await db.rbac_permissions.find_one({"role": role})
    
    if saved and saved.get("permissions"):
        perms = saved.get("permissions")
    else:
        perms = DEFAULT_RBAC_PERMISSIONS.get(role, {})
    
    return perms.get(module, [])

