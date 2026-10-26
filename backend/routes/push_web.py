"""pt.425 — phone alerts (Web Push subscriptions for the web app, Expo tokens for the installed app) + admin storage health."""
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from database import db
from helpers import push
from helpers.session_auth import current_actor, actor_rank

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Push"])


def _me(request: Request) -> dict:
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


class SubIn(BaseModel):
    subscription: dict
    ua: Optional[str] = ""


@router.get("/push/web/public-key")
async def public_key(request: Request):
    _me(request)
    return {"public_key": (await push.vapid_keys())["public"]}


@router.post("/push/web/subscribe")
async def subscribe(body: SubIn, request: Request):
    actor = _me(request)
    sub = body.subscription or {}
    if not sub.get("endpoint") or not (sub.get("keys") or {}).get("p256dh") or not (sub.get("keys") or {}).get("auth"):
        raise HTTPException(status_code=400, detail="Invalid push subscription")
    now = datetime.now(timezone.utc).isoformat()
    await db[push.SUBS].update_one({"endpoint": sub["endpoint"]}, {"$set": {"employee_id": str(actor["employee_id"]), "endpoint": sub["endpoint"], "keys": sub["keys"],
                                                                        "ua": (body.ua or request.headers.get("user-agent") or "")[:200], "active": True, "updated_at": now},
                                                               "$setOnInsert": {"created_at": now}}, upsert=True)
    return await push.status_for(actor["employee_id"])


class UnsubIn(BaseModel):
    endpoint: str


@router.post("/push/web/unsubscribe")
async def unsubscribe(body: UnsubIn, request: Request):
    actor = _me(request)
    await db[push.SUBS].delete_one({"endpoint": body.endpoint, "employee_id": str(actor["employee_id"])})
    return await push.status_for(actor["employee_id"])


@router.get("/push/status")
async def status(request: Request):
    actor = _me(request)
    return await push.status_for(actor["employee_id"])


@router.get("/push/prefs")
async def get_alert_prefs(request: Request):
    """pt.427 — which alert families reach this person's phone / WhatsApp (the bell always gets everything)."""
    from helpers import alert_prefs
    actor = _me(request)
    return {"categories": alert_prefs.CATEGORIES, "prefs": await alert_prefs.get_prefs(actor["employee_id"]), "mandatory_note": "Approval requests, OTPs and signature requests always reach you."}


class PrefsIn(BaseModel):
    push: dict = {}
    whatsapp: dict = {}


@router.put("/push/prefs")
async def put_alert_prefs(body: PrefsIn, request: Request):
    from helpers import alert_prefs
    actor = _me(request)
    prefs = await alert_prefs.save_prefs(actor["employee_id"], body.model_dump())
    return {"categories": alert_prefs.CATEGORIES, "prefs": prefs, "mandatory_note": "Approval requests, OTPs and signature requests always reach you."}


@router.post("/push/test")
async def test_push(request: Request):
    actor = _me(request)
    r = await push.push_to([str(actor["employee_id"])], "Nishka One · test alert", "Phone alerts are on — decisions on your requests will show up here.", "/notifications", tag="test")
    return {"sent": r}


@router.get("/admin/storage-health")
async def storage_health(request: Request):
    actor = _me(request)
    if actor_rank(actor) < 999:
        raise HTTPException(status_code=403, detail="Admins only")
    from helpers import object_storage
    return await run_in_threadpool(object_storage.storage_health)
