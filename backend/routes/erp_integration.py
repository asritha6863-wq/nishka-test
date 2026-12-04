"""
ERP Integration routes.
Manages JewelStep ERP connection config, auth, and data sync.
Base URL: https://apinishka.jewelstep.com
Auth: API Token (X-API-Token header) or JWT (two-step signIn flow)
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from typing import Optional, Dict, List
from datetime import datetime, timezone
import uuid
import logging
import httpx

from database import db
from helpers.serialize import serialize_doc
from helpers.session_auth import actor_id, require_admin


async def _erp_admin(request: Request) -> None:
    """The ERP connection belongs to the admin portal's JewelStep ERP / Incentive Calculator pages."""
    await require_admin(request, "erp-integration", "incentive-calculator")


router = APIRouter(prefix="/api/erp", tags=["ERP Integration"], dependencies=[Depends(_erp_admin)])
logger = logging.getLogger(__name__)

COLLECTION = "erp_config"
SYNC_LOG_COLLECTION = "erp_sync_log"


# --- Pydantic Models ---

class ERPConfigCreate(BaseModel):
    erp_name: str = Field(default="jewelstep")
    base_url: str = Field(..., description="JewelStep API base URL")
    auth_method: str = Field(default="api_token", description="api_token or jwt")
    api_token: Optional[str] = Field(None, description="Long-lived API token")
    jwt_username: Optional[str] = None
    jwt_password: Optional[str] = None
    jwt_crid: Optional[str] = None
    jwt_branch_id: Optional[int] = None
    jwt_company_id: Optional[int] = None
    jwt_financial_year_id: Optional[int] = None
    is_active: bool = True


class ERPConfigUpdate(BaseModel):
    base_url: Optional[str] = None
    auth_method: Optional[str] = None
    api_token: Optional[str] = None
    jwt_username: Optional[str] = None
    jwt_password: Optional[str] = None
    jwt_crid: Optional[str] = None
    jwt_branch_id: Optional[int] = None
    jwt_company_id: Optional[int] = None
    jwt_financial_year_id: Optional[int] = None
    is_active: Optional[bool] = None


# --- Helper: Get active config ---

async def get_active_config():
    config = await db[COLLECTION].find_one({"is_active": True}, {"_id": 0})
    return config


async def get_erp_headers(config):
    """Build request headers based on auth method."""
    if config["auth_method"] == "api_token" and config.get("api_token"):
        return {
            "X-API-Token": config["api_token"],
            "Content-Type": "application/json"
        }
    elif config["auth_method"] == "jwt":
        # Two-step JWT auth flow
        async with httpx.AsyncClient(timeout=30) as client:
            # Step 1: Initial Sign In
            sign_in_resp = await client.post(
                f"{config['base_url']}/api/app/account/signIn",
                json={
                    "username": config.get("jwt_username"),
                    "password": config.get("jwt_password"),
                    "crid": config.get("jwt_crid")
                }
            )
            if sign_in_resp.status_code != 200:
                raise HTTPException(status_code=401, detail=f"JewelStep signIn failed: {sign_in_resp.text}")
            
            temp_token = sign_in_resp.json().get("accessToken") or sign_in_resp.json().get("token")
            if not temp_token:
                raise HTTPException(status_code=401, detail="No token in signIn response")
            
            # Step 2: Internal Sign In
            internal_resp = await client.post(
                f"{config['base_url']}/api/app/account/internalSignIn",
                headers={"Authorization": f"Bearer {temp_token}"},
                json={
                    "branchId": config.get("jwt_branch_id", 1),
                    "companyId": config.get("jwt_company_id", 1),
                    "financialYearId": config.get("jwt_financial_year_id", 1)
                }
            )
            if internal_resp.status_code != 200:
                raise HTTPException(status_code=401, detail=f"JewelStep internalSignIn failed: {internal_resp.text}")
            
            final_token = internal_resp.json().get("accessToken") or internal_resp.json().get("token")
            if not final_token:
                raise HTTPException(status_code=401, detail="No token in internalSignIn response")
            
            return {
                "Authorization": f"Bearer {final_token}",
                "Content-Type": "application/json"
            }
    
    raise HTTPException(status_code=400, detail="No valid auth method configured")


# --- Config Endpoints ---

@router.get("/config")
async def get_erp_config():
    """Get current ERP integration configuration."""
    configs = []
    async for doc in db[COLLECTION].find({}, {"_id": 0}):
        # Mask sensitive fields
        if doc.get("api_token"):
            doc["api_token_masked"] = doc["api_token"][:8] + "..." + doc["api_token"][-4:] if len(doc.get("api_token", "")) > 12 else "****"
        if doc.get("jwt_password"):
            doc["jwt_password"] = "****"
        configs.append(doc)
    return {"configs": configs}


@router.post("/config")
async def save_erp_config(data: ERPConfigCreate, request: Request, created_by: str = Query(None)):
    """Save or update ERP integration config."""
    created_by = actor_id(request)   # the signed-in person, never the name the client sent
    # Deactivate existing configs if this one is active
    if data.is_active:
        await db[COLLECTION].update_many(
            {"is_active": True},
            {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
    
    doc = {
        "config_id": str(uuid.uuid4())[:8],
        "erp_name": data.erp_name,
        "base_url": data.base_url.rstrip("/"),
        "auth_method": data.auth_method,
        "api_token": data.api_token,
        "jwt_username": data.jwt_username,
        "jwt_password": data.jwt_password,
        "jwt_crid": data.jwt_crid,
        "jwt_branch_id": data.jwt_branch_id,
        "jwt_company_id": data.jwt_company_id,
        "jwt_financial_year_id": data.jwt_financial_year_id,
        "is_active": data.is_active,
        "last_sync_at": None,
        "sync_status": "not_synced",
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[COLLECTION].insert_one(doc)
    doc.pop("_id", None)
    logger.info(f"ERP config created by {created_by}")
    return {"message": "ERP configuration saved", "config": doc}


@router.put("/config/{config_id}")
async def update_erp_config(config_id: str, data: ERPConfigUpdate, request: Request, updated_by: str = Query(None)):
    """Update an existing ERP config."""
    updated_by = actor_id(request)
    existing = await db[COLLECTION].find_one({"config_id": config_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Config not found")
    
    update_data = {}
    for field, value in data.dict(exclude_unset=True).items():
        if value is not None:
            update_data[field] = value
    
    if update_data.get("base_url"):
        update_data["base_url"] = update_data["base_url"].rstrip("/")
    
    if update_data.get("is_active"):
        await db[COLLECTION].update_many(
            {"is_active": True, "config_id": {"$ne": config_id}},
            {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
    
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    update_data["updated_by"] = updated_by
    
    await db[COLLECTION].update_one(
        {"config_id": config_id},
        {"$set": update_data}
    )
    updated = await db[COLLECTION].find_one({"config_id": config_id}, {"_id": 0})
    return {"message": "Config updated", "config": updated}


@router.delete("/config/{config_id}")
async def delete_erp_config(config_id: str, deleted_by: str = Query(None)):
    """Delete an ERP config."""
    result = await db[COLLECTION].delete_one({"config_id": config_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Config not found")
    return {"message": "Config deleted"}


# --- Test Connection ---

@router.post("/test-connection")
async def test_erp_connection(config_id: Optional[str] = None):
    """Test connection to JewelStep ERP."""
    if config_id:
        config = await db[COLLECTION].find_one({"config_id": config_id}, {"_id": 0})
    else:
        config = await get_active_config()
    
    if not config:
        raise HTTPException(status_code=404, detail="No ERP config found")
    
    try:
        headers = await get_erp_headers(config)
        async with httpx.AsyncClient(timeout=15) as client:
            # Try a simple GET request to verify auth works
            resp = await client.get(
                f"{config['base_url']}/api/app/account/profile",
                headers=headers
            )
            if resp.status_code == 200:
                return {
                    "status": "connected",
                    "message": "Successfully connected to JewelStep ERP",
                    "base_url": config["base_url"],
                    "auth_method": config["auth_method"]
                }
            else:
                return {
                    "status": "error",
                    "message": f"Connection failed (HTTP {resp.status_code})",
                    "details": resp.text[:200]
                }
    except httpx.ConnectError as e:
        return {"status": "error", "message": f"Cannot reach {config['base_url']}: {str(e)}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# --- Sync Log ---

@router.get("/sync-log")
async def get_sync_log(limit: int = 20):
    """Get recent sync logs."""
    logs = []
    async for doc in db[SYNC_LOG_COLLECTION].find({}, {"_id": 0}).sort("synced_at", -1).limit(limit):
        logs.append(doc)
    return {"logs": logs}
