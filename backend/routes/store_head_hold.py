"""pt.605 — Store heads' Monday hold: status for Super Admin / 007 / portal admins / HR, switch on / off, send the held messages now."""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers import store_head_hold as sh
from helpers.session_auth import current_actor
from routes.message_log import can_open

router = APIRouter(prefix="/api/store-head-hold", tags=["store-head-hold"])


def _gate(request: Request) -> dict:
    a = dict(current_actor(request) or {})
    if not a:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not can_open(a):
        raise HTTPException(status_code=403, detail="Only Super Admin, 007, portal admins and HR")
    return a


@router.get("")
async def status(request: Request):
    _gate(request)
    h = await sh.heads(force=True)
    names = {u["employee_id"]: u.get("name") or "" async for u in db.users.find({"employee_id": {"$in": list(h["ids"])}}, {"_id": 0, "employee_id": 1, "name": 1})}
    held = [d async for d in db[sh.HOLD].find({"status": "held"}, {"_id": 0, "hold_id": 1, "channel": 1, "employee_ids": 1, "subject": 1, "text": 1, "held_at": 1, "release_at": 1})
            .sort("held_at", -1).limit(100)]
    for d in held:
        d["preview"] = (d.pop("subject", None) or d.pop("text", None) or "")[:120]
        d.pop("text", None)
    return {"enabled": await sh.enabled(), "rule": "Monday WhatsApp / e-mail to store heads → Tuesday 10:00 UAE, on WhatsApp and e-mail (sign-in codes never held)",
            "store_heads": sorted([{"employee_id": e, "name": names.get(e, "")} for e in h["ids"]], key=lambda x: x["employee_id"]),
            "held": held, "held_count": await db[sh.HOLD].count_documents({"status": "held"}), "next_release": sh.release_at().isoformat()}


class EnabledIn(BaseModel):
    enabled: bool


@router.put("")
async def set_enabled(body: EnabledIn, request: Request):
    a = _gate(request)
    await db.app_settings.update_one({"key": sh.SETTING_KEY}, {"$set": {"enabled": body.enabled, "updated_at": datetime.now(timezone.utc).isoformat(),
                                                                       "updated_by": str(a.get("employee_id") or "")}}, upsert=True)
    return {"ok": True, "enabled": body.enabled}


@router.post("/release-now")
async def release_now(request: Request):
    _gate(request)
    return await sh.release_due(force=True)
