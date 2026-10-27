"""pt.367 — `GET /api/build/status`: is this live build behind the latest saved code? (admins / senior roles).
pt.440 — `GET /api/build/deploy-status`: production's commit, deploy time, heartbeat and screens state for the dashboard card."""
from fastapi import APIRouter, HTTPException, Request

from helpers.build_info import deploy_status, status
from helpers.session_auth import current_actor, actor_rank

router = APIRouter(prefix="/api/build", tags=["build"])
_SENIOR = {"coo", "chairman", "md", "it", "hr"}


def _guard(request: Request) -> None:
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) < 1000 and (actor.get("role") or "").lower() not in _SENIOR:
        raise HTTPException(status_code=403, detail="Admins only")


@router.get("/status")
async def build_status(request: Request):
    _guard(request)
    return await status()


@router.get("/deploy-status")
async def build_deploy_status(request: Request):
    _guard(request)
    return await deploy_status()
