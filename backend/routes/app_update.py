"""pt.401 — App Update Nudge: tells an app build whether it is behind, lets admins tune the message and see the fleet."""
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.app_build import (LEGACY_BUILD, SERVER_APP_BUILD, client_build_from, get_policy, is_older, save_policy)
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api", tags=["App Update"])


def _is_admin(u: dict) -> bool:
    return bool(u.get("is_admin") or (u.get("role") or "").lower() == "superadmin")


@router.get("/app-update")
async def app_update_status(request: Request):
    """Called by the app on Home. `needs_update` → gentle banner. Non-app callers (portal) never need an update."""
    pol = await get_policy()
    build = client_build_from(request.headers) or ""
    platform = (request.headers.get("x-device-platform") or "").strip().lower()
    needs = bool(pol["enabled"] and build and is_older(build, pol["effective_min_build"]))
    url = pol["android_url"] if platform == "android" else pol["ios_url"] if platform == "ios" else ""
    return {
        "needs_update": needs,
        "client_build": build or None,
        "min_build": pol["effective_min_build"],
        "latest_build": SERVER_APP_BUILD,
        "platform": platform,
        "message": pol["message"],
        "update_url": url or None,
        "web_hint": pol["web_hint"],
    }


class PolicyPatch(BaseModel):
    enabled: Optional[bool] = None
    min_build: Optional[str] = None
    message: Optional[str] = None
    android_url: Optional[str] = None
    ios_url: Optional[str] = None
    web_hint: Optional[str] = None


@router.get("/app-update/policy")
async def read_policy(request: Request):
    if not _is_admin(current_actor(request)):
        raise HTTPException(status_code=403, detail="Admins only")
    return await get_policy()


@router.put("/app-update/policy")
async def write_policy(patch: PolicyPatch, request: Request):
    actor = current_actor(request)
    if not _is_admin(actor):
        raise HTTPException(status_code=403, detail="Admins only")
    data = {k: v for k, v in patch.model_dump().items() if v is not None}
    if "message" in data and not data["message"].strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    return await save_policy(data, str(actor.get("employee_id") or ""))


@router.get("/app-update/fleet")
async def fleet(request: Request):
    """Who is on which app build (last seen). Old builds cannot show the banner — this is how HO knows whom to chase."""
    if not _is_admin(current_actor(request)):
        raise HTTPException(status_code=403, detail="Admins only")
    pol = await get_policy()
    rows = await db.users.find(
        {"app_build": {"$exists": True}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "app_build": 1, "app_version": 1, "app_platform": 1, "app_seen_at": 1},
    ).sort("app_seen_at", -1).to_list(2000)
    counts: dict = {}
    for r in rows:
        r["outdated"] = is_older(r.get("app_build") or LEGACY_BUILD, pol["effective_min_build"])
        counts[r.get("app_build") or LEGACY_BUILD] = counts.get(r.get("app_build") or LEGACY_BUILD, 0) + 1
    return {
        "latest_build": SERVER_APP_BUILD,
        "min_build": pol["effective_min_build"],
        "enabled": pol["enabled"],
        "counts": counts,
        "outdated": [r for r in rows if r["outdated"]],
        "current": [r for r in rows if not r["outdated"]],
        "total": len(rows),
    }
