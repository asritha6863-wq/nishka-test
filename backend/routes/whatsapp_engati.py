"""
WhatsApp via Engati Broadcast Wrapper API (ConnectPanels white-label) — v213.118.

ConnectPanels (app.connectpanels.com, by ADLINKS) is a white-label of the
**Engati** conversational platform. Proactive WhatsApp messages must use an
**approved WhatsApp template** (WhatsApp policy), sent through Engati's
Broadcast Wrapper API:

    POST {api_base}/bot-api/v2.0/customer/{customer_id}/bot/{bot_key}/broadcast
    Authorization: Basic <API key>      (literal "Basic " + raw key — NOT base64)
    Content-Type: application/json

Body shape (see https://help.engati.ai/engati-apis):
    {
      "broadcastTitle": "...", "publishedOn": "<ISO>", "platform": "whatsapp",
      "users": [{"phoneNumber": "+9715...", "firstName": "", ...}],
      "payload": {"type": "WHATSAPP_TEMPLATE",
                  "content": [{"type": "TEMPLATE", "template": {<template payload>}}]},
      "status": null
    }

The `<template payload>` (namespace, name, language, components) is exactly the
object produced by the portal's "Broadcast > Message Templates > Generate cURL".

Config lives in `notification_channels` (channel="whatsapp", provider="engati").
"""
import logging
import os
import re
from datetime import datetime, timezone
from typing import Optional, Dict, Any

import httpx
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from database import db
from helpers.permissions import is_full_access

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp", tags=["WhatsApp (Engati)"])


async def get_engati_config() -> Optional[Dict[str, Any]]:
    """Engati WhatsApp credentials from DB (provider='engati')."""
    cfg = await db["notification_channels"].find_one(
        {"channel": "whatsapp", "provider": "engati"}, {"_id": 0}
    )
    if not cfg or not cfg.get("api_key") or not cfg.get("customer_id") or not cfg.get("bot_key"):
        return None
    return cfg


def _normalize_phone(phone: str) -> str:
    """Engati requires '+' + country code (e.g. +9715...)."""
    p = (phone or "").strip().replace(" ", "").replace("-", "")
    if not p:
        return p
    if p.startswith("00"):
        p = "+" + p[2:]
    if not p.startswith("+"):
        p = "+" + p
    return p


def _interpret_response(http_status: int, data: Dict[str, Any]) -> bool:
    """Engati success: HTTP 200 AND (responseObject == true OR status.code == 1000)."""
    if http_status != 200 or not isinstance(data, dict):
        return False
    if data.get("responseObject") is True:
        return True
    status = data.get("status") or {}
    return status.get("code") == 1000 or str(status.get("desc", "")).upper() == "SUCCESS"


def _sanitize_template_text(s: Any) -> Any:
    """WhatsApp/Meta REJECTS template body-variable values that contain newlines
    (\\n / \\r), tabs, or runs of 4+ spaces — the broadcast is "accepted" by
    Engati (renders in the ConnectPanels inbox with a pending clock) but is never
    delivered to the phone. This collapses any such whitespace to a single space
    so a stray '\\n' in a caller's message text can never silently kill delivery.
    NOTE: this only affects VARIABLE VALUES; the approved template body's own
    static line breaks are unaffected (they live in the WABA, not in params)."""
    if not isinstance(s, str):
        return s
    s = s.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip()


def _sanitize_template(tpl: Dict[str, Any]) -> Dict[str, Any]:
    """Sanitize every text parameter value in a template's components in-place."""
    for comp in (tpl.get("components") or []):
        for p in (comp.get("parameters") or []):
            if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str):
                p["text"] = _sanitize_template_text(p["text"])
    return tpl


async def send_engati_template(
    phone: str,
    template: Dict[str, Any],
    *,
    title: str = "Nishka One Notification",
    user_fields: Optional[Dict[str, Any]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Send a single approved WhatsApp template to one phone number via Engati.

    `template` is the `{"namespace","name","language","components"}` object from
    the portal's Generate cURL (the value placed under payload.content[].template).
    """
    if config is None:
        config = await get_engati_config()
    if not config:
        return {"success": False, "error": "Engati WhatsApp not configured"}
    if not config.get("enabled", True):
        return {"success": False, "error": "Engati WhatsApp channel disabled"}

    # v213.232 — PREVIEW/FORK GUARD. Preview & fork pods share the PRODUCTION
    # MongoDB + the same Engati credentials and run the SAME background schedulers,
    # so without this they fire REAL daily-sales WhatsApp messages to staff using a
    # throwaway preview URL (the dead "nishka-hr-portal-2.preview..." PDF link bug).
    # SAFETY_MODE is true on every preview/fork pod and false on the live Render
    # service, so it is the reliable "I am NOT production" signal. Suppress here at
    # the single send chokepoint → no preview pod can ever message real staff.
    if os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes"):
        logger.warning(
            "[engati] SAFETY_MODE active — WhatsApp send to %s SUPPRESSED (preview/non-prod pod)",
            phone,
        )
        return {"success": False, "suppressed": True, "reason": "safety_mode_preview", "phone": phone}

    # Defense-in-depth: WhatsApp drops template messages whose variable values
    # contain newlines/tabs/4+ spaces. Sanitize ALL text params at this single
    # chokepoint so no send path (notifications, reports, tests) can be dropped.
    template = _sanitize_template(template)

    base = config["api_base"].rstrip("/")
    url = f"{base}/bot-api/v2.0/customer/{config['customer_id']}/bot/{config['bot_key']}/broadcast"

    user: Dict[str, Any] = {"phoneNumber": _normalize_phone(phone)}
    if user_fields:
        user.update(user_fields)

    body = {
        "broadcastId": None,
        "broadcastTitle": title,
        "publishedOn": datetime.now(timezone.utc).isoformat(),
        "platform": "whatsapp",
        "users": [user],
        "payload": {
            "type": "WHATSAPP_TEMPLATE",
            "content": [{"type": "TEMPLATE", "template": template}],
        },
        "status": None,
    }
    headers = {
        "Authorization": f"Basic {config['api_key']}",
        "Content-Type": "application/json",
        "accept": "application/hal+json",
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(url, json=body, headers=headers)
        try:
            data = r.json()
        except Exception:
            data = {"raw": r.text[:500]}
        ok = _interpret_response(r.status_code, data)
        if not ok:
            logger.warning("[engati] send failed: HTTP %s %s", r.status_code, data)
        return {"success": ok, "http_status": r.status_code, "response": data}
    except Exception as e:
        logger.exception("[engati] send exception")
        return {"success": False, "error": str(e)}


async def send_engati_document(
    phone: str,
    doc_url: str,
    filename: str,
    caption: str,
    *,
    template_name: str,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Send a PDF/document via an APPROVED document-header WhatsApp template.

    Requires a template (name=`template_name`) approved in the WhatsApp Business
    account with a DOCUMENT header + a single body text variable. Without such a
    template WhatsApp blocks proactive media, so callers fall back to text+link.
    """
    if config is None:
        config = await get_engati_config()
    if not config:
        return {"success": False, "error": "Engati WhatsApp not configured"}
    lang = config.get("template_lang") or "en"
    namespace = config.get("namespace")
    template: Dict[str, Any] = {
        "name": template_name,
        "language": {"code": lang, "policy": "deterministic"},
        "components": [
            {"type": "header", "parameters": [
                {"type": "document", "document": {"link": doc_url, "filename": filename}}]},
            {"type": "body", "parameters": [{"type": "text", "text": caption}]},
        ],
    }
    if namespace:
        template["namespace"] = namespace
    return await send_engati_template(phone, template, title="Nishka Sales Report", config=config)


# ── Endpoints ────────────────────────────────────────────────────
async def send_whatsapp_notification(
    phone: str,
    message: str,
    *,
    template_name: Optional[str] = None,
    title: str = "Nishka One Notification",
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Send an internal notification by injecting `message` into the configured
    template's single body variable {{1}}. The template name comes from config
    (`notification_template_name`) unless overridden. This is the path the app's
    notification dispatch uses for WhatsApp."""
    if config is None:
        config = await get_engati_config()
    if not config:
        return {"success": False, "error": "Engati WhatsApp not configured"}
    name = template_name or config.get("notification_template_name") or "alert_template"
    lang = config.get("template_lang") or "en"
    template = {
        "name": name,
        "language": {"code": lang, "policy": "deterministic"},
        "components": [
            {"type": "body", "parameters": [{"type": "text", "text": message}]}
        ],
    }
    return await send_engati_template(phone, template, title=title, config=config)


class EngatiNotifyRequest(BaseModel):
    phone: str
    message: str
    template_name: Optional[str] = None
    title: Optional[str] = "Nishka One Notification"


@router.post("/engati/send-notification")
async def engati_send_notification(req: EngatiNotifyRequest):
    """Send an internal notification message via the configured body-{{1}} template."""
    return await send_whatsapp_notification(
        req.phone, req.message, template_name=req.template_name,
        title=req.title or "Nishka One Notification",
    )


class EngatiTestRequest(BaseModel):
    phone: str
    template: Dict[str, Any]
    title: Optional[str] = "Nishka One Test"
    user_fields: Optional[Dict[str, Any]] = None


@router.post("/engati/test")
async def engati_test(req: EngatiTestRequest):
    """Fire a single approved-template message to a phone number (live test)."""
    return await send_engati_template(
        req.phone, req.template, title=req.title or "Nishka One Test",
        user_fields=req.user_fields,
    )


@router.get("/engati/config-status")
async def engati_config_status():
    cfg = await get_engati_config()
    if not cfg:
        return {"configured": False}
    base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
    token = cfg.get("webhook_token") or ""
    webhook_url = f"{base}/api/whatsapp/engati/delivery-webhook" + (f"?token={token}" if token else "") if base else ""
    return {
        "configured": True,
        "provider": "engati",
        "api_base": cfg.get("api_base"),
        "customer_id": cfg.get("customer_id"),
        "bot_key_tail": str(cfg.get("bot_key", ""))[-4:],
        "sender_number": cfg.get("sender_number"),
        "enabled": cfg.get("enabled", True),
        "delivery_webhook_url": webhook_url,
        "delivery_webhook_configured": bool(token),
    }


# ── Editable WhatsApp API connection (RBAC-gated to SuperAdmin / 007) ──
def _mask_secret(s: str, keep: int = 4) -> str:
    s = str(s or "")
    if not s:
        return ""
    if len(s) <= keep:
        return "•" * len(s)
    return "•" * (len(s) - keep) + s[-keep:]


async def _engati_can_edit(employee_id: str) -> bool:
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    role = (u.get("role") if u else "") or ""
    return is_full_access(employee_id, role)


class EngatiConfigUpdate(BaseModel):
    api_base: Optional[str] = None
    customer_id: Optional[str] = None
    bot_key: Optional[str] = None
    api_key: Optional[str] = None  # secret — only updated when a fresh value is sent
    sender_number: Optional[str] = None
    enabled: Optional[bool] = None
    notification_template_name: Optional[str] = None


@router.get("/engati/config")
async def engati_get_config(employee_id: str):
    """Full WhatsApp API config for the settings UI (secret masked). RBAC-gated."""
    if not await _engati_can_edit(employee_id):
        return {"can_edit": False}
    cfg = await db["notification_channels"].find_one(
        {"channel": "whatsapp", "provider": "engati"}, {"_id": 0}
    ) or {}
    return {
        "can_edit": True,
        "configured": bool(cfg.get("api_key") and cfg.get("customer_id") and cfg.get("bot_key")),
        "api_base": cfg.get("api_base") or "https://app.connectpanels.com",
        "customer_id": cfg.get("customer_id") or "",
        "bot_key": cfg.get("bot_key") or "",
        "api_key_masked": _mask_secret(cfg.get("api_key")),
        "api_key_set": bool(cfg.get("api_key")),
        "sender_number": cfg.get("sender_number") or "",
        "enabled": cfg.get("enabled", True),
        "notification_template_name": cfg.get("notification_template_name") or "",
        "updated_at": cfg.get("updated_at"),
    }


@router.put("/engati/config")
async def engati_put_config(update: EngatiConfigUpdate, employee_id: str):
    if not await _engati_can_edit(employee_id):
        raise HTTPException(status_code=403, detail="Only SuperAdmin / Owner can edit WhatsApp API settings.")
    patch = {k: v for k, v in update.dict().items() if v is not None}
    # Never overwrite the stored API key with an empty value or the masked placeholder.
    if "api_key" in patch:
        ak = str(patch["api_key"]).strip()
        if not ak or set(ak) <= {"•"}:
            patch.pop("api_key")
        else:
            patch["api_key"] = ak
    for k in ("api_base", "customer_id", "bot_key", "sender_number", "notification_template_name"):
        if k in patch and isinstance(patch[k], str):
            patch[k] = patch[k].strip()
    if not patch:
        raise HTTPException(status_code=400, detail="No fields to update")
    patch["channel"] = "whatsapp"
    patch["provider"] = "engati"
    patch["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db["notification_channels"].update_one(
        {"channel": "whatsapp", "provider": "engati"}, {"$set": patch}, upsert=True
    )
    return await engati_get_config(employee_id)


# ── TRUE delivery receipts (inbound status webhook) ───────────────
# Engati's broadcast SEND response returns only {"responseObject": true} — no
# message id and no pollable per-recipient delivery-report endpoint (verified:
# the report paths 401/405). The ONLY source of a TRUE WhatsApp receipt
# (delivered / read / failed) is an INBOUND status webhook that Engati /
# ConnectPanels POSTs to us. This stores those events so the UI can show real
# delivery status instead of mere send-acceptance.
DELIVERY_RECEIPTS_COLLECTION = "whatsapp_delivery_receipts"

# Higher rank = further along the funnel. failed/undelivered are terminal-bad.
_STATUS_RANK = {
    "failed": -1, "undelivered": -1, "rejected": -1,
    "queued": 0, "sent": 1, "submitted": 1, "accepted": 1,
    "delivered": 2, "read": 3,
}


def _normalize_status(raw_status: str) -> str:
    s = (raw_status or "").strip().lower()
    if s in ("submitted", "accepted", "enqueued"):
        return "sent"
    if s in ("undeliverable", "undelivered"):
        return "undelivered"
    if s in ("rejected", "failure", "error"):
        return "failed"
    return s


def _norm_wa_phone(p) -> str:
    p = str(p or "").strip().replace(" ", "").replace("-", "")
    if not p:
        return ""
    if p.startswith("00"):
        p = "+" + p[2:]
    if not p.startswith("+"):
        p = "+" + p
    return p


def _parse_status_timestamp(ts) -> datetime:
    if ts is None:
        return datetime.now(timezone.utc)
    # Meta sends epoch-seconds (often as a string).
    try:
        if isinstance(ts, (int, float)) or (isinstance(ts, str) and ts.isdigit()):
            return datetime.fromtimestamp(int(ts), tz=timezone.utc)
    except Exception:
        pass
    try:
        from dateutil.parser import parse as _p
        dt = _p(str(ts))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def _extract_status_events(body: Any) -> list:
    """Extract delivery-status events from whatever shape Engati/Meta posts.

    Supports the canonical Meta Cloud webhook shape
    (entry[].changes[].value.statuses[]), a top-level {"statuses":[...]}, and
    generic flat payloads ({"to"/"phone"/"recipient", "status", "messageId"}).
    Returns [{phone, status, wamid, status_at, error}]."""
    events: list = []

    def _add(phone, status, wamid, ts, error):
        ph = _norm_wa_phone(phone)
        st = _normalize_status(status)
        if not ph or not st:
            return
        events.append({
            "phone": ph, "status": st, "wamid": wamid,
            "status_at": _parse_status_timestamp(ts), "error": error,
        })

    def _err_from(obj) -> Optional[str]:
        errs = obj.get("errors") or obj.get("error")
        if isinstance(errs, list) and errs:
            e0 = errs[0]
            if isinstance(e0, dict):
                return e0.get("title") or e0.get("message") or str(e0.get("code") or "")
            return str(e0)
        if isinstance(errs, dict):
            return errs.get("title") or errs.get("message") or str(errs.get("code") or "")
        if isinstance(errs, str):
            return errs
        return None

    if not isinstance(body, dict):
        return events

    # 1) Meta Cloud shape
    entries = body.get("entry")
    if isinstance(entries, list):
        for ent in entries:
            for ch in (ent.get("changes") or []):
                val = ch.get("value") or {}
                for st in (val.get("statuses") or []):
                    _add(st.get("recipient_id") or st.get("recipient") or val.get("recipient_id"),
                         st.get("status"), st.get("id"), st.get("timestamp"), _err_from(st))
        if events:
            return events

    # 2) Top-level statuses[]
    if isinstance(body.get("statuses"), list):
        for st in body["statuses"]:
            _add(st.get("recipient_id") or st.get("to") or st.get("phone") or st.get("phoneNumber"),
                 st.get("status") or st.get("deliveryStatus"),
                 st.get("id") or st.get("messageId") or st.get("wamid"),
                 st.get("timestamp") or st.get("time"), _err_from(st))
        if events:
            return events

    # 3) Generic flat payload (single event) — scan common key names
    phone = (body.get("recipient_id") or body.get("to") or body.get("recipient")
             or body.get("phone") or body.get("phoneNumber") or body.get("msisdn")
             or body.get("wa_id") or body.get("number"))
    status = (body.get("status") or body.get("deliveryStatus") or body.get("messageStatus")
              or body.get("event") or body.get("eventType"))
    wamid = (body.get("id") or body.get("messageId") or body.get("message_id")
             or body.get("wamid") or body.get("waMessageId"))
    ts = body.get("timestamp") or body.get("time") or body.get("statusTimestamp")
    if phone and status:
        _add(phone, status, wamid, ts, _err_from(body))
    return events


async def record_delivery_status(event: dict):
    """Persist one delivery-status event (idempotent on (phone, wamid, status))."""
    doc = {
        "phone": event["phone"],
        "wamid": event.get("wamid"),
        "status": event["status"],
        "rank": _STATUS_RANK.get(event["status"], 0),
        "error": event.get("error"),
        "status_at": event["status_at"].isoformat(),
        "received_at": datetime.now(timezone.utc).isoformat(),
    }
    key = {"phone": doc["phone"], "wamid": doc["wamid"], "status": doc["status"]}
    await db[DELIVERY_RECEIPTS_COLLECTION].update_one(key, {"$set": doc}, upsert=True)


async def latest_status_for_phone(phone: str, since_iso: Optional[str] = None) -> Optional[dict]:
    """Best delivery status reached for a phone since `since_iso` (ISO string).
    A confirmed delivery wins: read > delivered. Only if the message never reached
    delivered/read does 'failed' win (so an accepted-but-undelivered send is never
    hidden by an earlier 'sent'); otherwise the highest-rank status."""
    ph = _norm_wa_phone(phone)
    q: Dict[str, Any] = {"phone": ph}
    if since_iso:
        q["received_at"] = {"$gte": since_iso}
    docs = await db[DELIVERY_RECEIPTS_COLLECTION].find(q, {"_id": 0}).to_list(200)
    if not docs:
        return None
    # A confirmed delivery/read (rank>=2) means the message DID reach the phone —
    # never let a stale/duplicate 'failed' callback that lands afterwards override
    # it. Prefer the best success first; only fall back to 'failed' when the
    # message never reached delivered/read.
    success = [d for d in docs if d.get("rank", 0) >= 2]
    if success:
        return sorted(success, key=lambda d: (d.get("rank", 0), d.get("status_at") or ""))[-1]
    failed = [d for d in docs if d.get("rank", 0) < 0]
    if failed:
        return sorted(failed, key=lambda d: d.get("status_at") or "")[-1]
    return sorted(docs, key=lambda d: (d.get("rank", 0), d.get("status_at") or ""))[-1]


@router.get("/engati/delivery-webhook")
async def delivery_webhook_verify(request: Request):
    """Webhook verification handshake (echoes hub.challenge if a platform sends
    one; otherwise just confirms the endpoint is reachable)."""
    qp = dict(request.query_params)
    challenge = qp.get("hub.challenge") or qp.get("challenge")
    if challenge:
        return PlainTextResponse(challenge)
    return {"ok": True, "endpoint": "engati-delivery-webhook"}


@router.post("/engati/delivery-webhook")
async def delivery_webhook(request: Request):
    """Receive WhatsApp delivery-status callbacks from Engati / ConnectPanels.

    Configure this URL in ConnectPanels/Engati (Developer/Webhook settings) as
    the message-status callback. We parse multiple payload shapes, store each
    status event, and ALWAYS return 200 fast (webhook best practice)."""
    cfg = await get_engati_config()
    token_required = (cfg or {}).get("webhook_token")
    if token_required and request.query_params.get("token") != token_required:
        logger.warning("[engati] delivery-webhook rejected: bad/missing token")
        return {"ok": True}  # don't reveal; ignore
    try:
        body = await request.json()
    except Exception:
        return {"ok": True, "stored": 0}
    events = _extract_status_events(body)
    if not events:
        logger.info("[engati] delivery-webhook: unrecognized payload (logged for parser tuning): %s",
                    str(body)[:600])
        return {"ok": True, "stored": 0}
    for ev in events:
        try:
            await record_delivery_status(ev)
        except Exception as e:  # noqa: BLE001
            logger.warning("[engati] record_delivery_status failed: %s", e)
    return {"ok": True, "stored": len(events)}
