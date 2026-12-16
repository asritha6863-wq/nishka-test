"""pt.425 — phone alerts: browser (Web Push / VAPID) for the web app + Expo push for the installed app.
Every in-app notification (helpers.notifications) fans out here, fire-and-forget. VAPID keys are generated once and kept in
`settings` (setting_type web_push_vapid) so preview and production share them without any env setup."""
import asyncio
import base64
import json
import logging
import os
from datetime import datetime, timezone
from typing import Iterable, Optional

from database import db

logger = logging.getLogger(__name__)
SUBS = "web_push_subscriptions"
_vapid_cache: Optional[dict] = None
_SETTING = {"setting_type": "web_push_vapid"}


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


async def vapid_keys() -> dict:
    """{public (urlsafe b64 raw point), private_pem, subject}. Generated on first use."""
    global _vapid_cache
    if _vapid_cache:
        return _vapid_cache
    doc = await db.settings.find_one(_SETTING, {"_id": 0})
    if not doc:
        from py_vapid import Vapid
        from cryptography.hazmat.primitives import serialization
        v = Vapid()
        v.generate_keys()
        raw = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        doc = {**_SETTING, "public": _b64(raw), "private_pem": v.private_pem().decode(), "created_at": datetime.now(timezone.utc).isoformat()}
        await db.settings.update_one(_SETTING, {"$setOnInsert": doc}, upsert=True)
        doc = await db.settings.find_one(_SETTING, {"_id": 0}) or doc
    _vapid_cache = {"public": doc["public"], "private_pem": doc["private_pem"], "subject": os.environ.get("VAPID_SUBJECT") or "mailto:admin@nishkaone.app"}
    return _vapid_cache


def _url_for(reference_type: Optional[str], reference_id: Optional[str], notification_type: str = "") -> str:
    if reference_type == "requisition" and reference_id:
        return f"/procurement/{reference_id}"
    if reference_type == "purchase_order" and reference_id:
        return "/procurement?tab=approvals"
    if reference_type == "travel_request" and reference_id:
        return f"/travel/{reference_id}"
    if reference_type == "ticket" and reference_id:
        return f"/tickets/{reference_id}"
    if reference_type == "chat" and reference_id:
        return f"/chat/{reference_id}"   # pt.606 — Nishka Chat
    if reference_type == "task" and reference_id:
        from urllib.parse import quote
        return f"/task/{quote(str(reference_id), safe='')}"   # Tasks phase 1 — a phone alert opens the task (a page, not a hidden tab)
    if reference_type == "duty_roster":
        return "/duty-roster"
    if notification_type == "proc_po_signature_needed":
        return "/(tabs)/profile"
    return "/notifications"


def _send_web(sub: dict, payload: dict, keys: dict) -> Optional[int]:
    """Blocking send. Returns an HTTP status to drop the subscription on (404/410) or None."""
    from pywebpush import webpush, WebPushException
    from py_vapid import Vapid
    try:
        webpush(subscription_info={"endpoint": sub["endpoint"], "keys": sub["keys"]}, data=json.dumps(payload),
                vapid_private_key=Vapid.from_pem(keys["private_pem"].encode()), vapid_claims={"sub": keys["subject"]}, ttl=3600, timeout=15)
        return None
    except WebPushException as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        logger.warning("[push] web push to %s failed: %s", sub.get("employee_id"), str(e)[:160])
        return status or 500
    except Exception as e:  # noqa: BLE001 — unusable keys / encoding problems: drop the subscription
        logger.warning("[push] web push error: %s", str(e)[:160])
        return 400


async def push_to(employee_ids: Iterable[str], title: str, body: str, url: str = "/notifications", tag: str = "") -> dict:
    ids = [str(e) for e in dict.fromkeys(employee_ids) if e]
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if not ids or viewing():
        return {"web": 0, "expo": 0}
    out = {"web": 0, "expo": 0}
    payload = {"title": title[:120], "body": body[:300], "url": url, "tag": tag or url}
    subs = [s async for s in db[SUBS].find({"employee_id": {"$in": ids}, "active": {"$ne": False}}, {"_id": 0})]
    if subs:
        keys = await vapid_keys()
        loop = asyncio.get_running_loop()
        results = await asyncio.gather(*[loop.run_in_executor(None, _send_web, s, payload, keys) for s in subs])
        for s, gone in zip(subs, results):
            if gone in (400, 403, 404, 410):
                await db[SUBS].update_one({"endpoint": s["endpoint"]}, {"$set": {"active": False, "gone_at": datetime.now(timezone.utc).isoformat(), "gone_status": gone}})
            elif not gone:
                out["web"] += 1
    try:
        from routes.push_service import send_push_to_employees
        r = await send_push_to_employees(ids, title[:120], body[:300], {"url": url})
        out["expo"] = int(r.get("sent") or 0) if r.get("success") else 0
    except Exception as e:  # noqa: BLE001
        logger.warning("[push] expo push failed: %s", str(e)[:160])
    return out


def kick_push(employee_ids: Iterable[str], title: str, message: str, reference_type: Optional[str] = None, reference_id: Optional[str] = None, notification_type: str = "") -> None:
    """Fire-and-forget from the notification helpers (never blocks the request)."""
    ids = [str(e) for e in employee_ids if e]
    if not ids:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    url = _url_for(reference_type, reference_id, notification_type)

    async def _run():
        try:
            from helpers.alert_prefs import filter_ids
            wanted = await filter_ids(ids, "push", notification_type)  # pt.427 — per-person alert preferences
            if wanted:
                await push_to(wanted, title, message, url, tag=f"{reference_type or 'n'}:{reference_id or ''}")
        except Exception as e:  # noqa: BLE001
            logger.warning("[push] fan-out failed: %s", str(e)[:160])
    loop.create_task(_run())


async def status_for(employee_id: str) -> dict:
    web = await db[SUBS].count_documents({"employee_id": str(employee_id), "active": {"$ne": False}})
    expo = await db.push_tokens.count_documents({"employee_id": str(employee_id), "active": True})
    return {"web_subscriptions": web, "expo_tokens": expo, "vapid_public_key": (await vapid_keys())["public"]}
