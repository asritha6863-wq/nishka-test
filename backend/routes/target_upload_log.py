"""pt.540 — Target Change Log: every target upload with old vs new store figures; restore / undo (Super Admin, 007, Tharique, Akhil, Bimal)."""
from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.session_auth import current_actor
from helpers.target_upload_log import can_view_log, restore

router = APIRouter(prefix="/api/target-upload-log", tags=["Target Change Log"])


def _guard(request: Request) -> dict:
    me = current_actor(request)
    if not can_view_log(me):
        raise HTTPException(status_code=403, detail="Only Super Admin, 007, Tharique, Akhil and Bimal can open the Target Change Log")
    return me


@router.get("/access")
async def log_access(request: Request):
    return {"allowed": can_view_log(current_actor(request))}


@router.get("")
async def list_log(request: Request, limit: int = 50):
    _guard(request)
    rows = [r async for r in db.target_upload_log.find({}, {"_id": 0, "scope": 0}).sort("at", -1).limit(max(1, min(limit, 200)))]
    return {"count": len(rows), "entries": rows}


@router.get("/{log_id}")
async def get_entry(log_id: str, request: Request):
    _guard(request)
    row = await db.target_upload_log.find_one({"log_id": log_id}, {"_id": 0})
    if not row:
        raise HTTPException(status_code=404, detail="Log entry not found")
    return row


@router.post("/{log_id}/restore")
async def restore_entry(log_id: str, request: Request, side: str = "after", preview: bool = False):
    me = _guard(request)
    if side not in ("after", "before"):
        raise HTTPException(status_code=400, detail="side must be 'after' or 'before'")
    out = await restore(log_id, side, preview=preview, actor=me)
    if out is None:
        raise HTTPException(status_code=404, detail="Log entry not found")
    return out
