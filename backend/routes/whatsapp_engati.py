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
import json
import os
import re
from datetime import datetime, timezone, timedelta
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
    """Effective WhatsApp config. Engati credentials from DB (provider='engati'); pt.459 — when e& Nexus is the
    active provider its template / sender choices are surfaced here (and a Nexus-shaped stub is returned when
    Engati is no longer configured) so every existing caller keeps working unchanged."""
    cfg = await db["notification_channels"].find_one(
        {"channel": "whatsapp", "provider": "engati"}, {"_id": 0}
    )
    engati_ok = bool(cfg and cfg.get("api_key") and cfg.get("customer_id") and cfg.get("bot_key"))
    try:
        from routes.whatsapp_nexus import get_nexus_config, nexus_active
        nx = await get_nexus_config()
        if nexus_active(nx):
            eff: Dict[str, Any] = dict(cfg or {}) if engati_ok else {
                "channel": "whatsapp", "provider": "nexus", "api_base": nx.get("api_base"), "customer_id": "nexus", "bot_key": "nexus", "api_key": "nexus"}
            eff["active_provider"] = "nexus"
            eff["enabled"] = True
            for k in ("notification_template_name", "report_template_name", "template_lang"):
                if nx.get(k):
                    eff[k] = nx[k]
            eff["sender_number"] = nx.get("from_number") or eff.get("sender_number")
            eff["webhook_token"] = eff.get("webhook_token") or nx.get("webhook_token")
            eff["namespace"] = None  # Nexus resolves the namespace itself
            return eff
    except Exception as e:  # noqa: BLE001
        logger.info("[whatsapp] nexus config lookup failed: %s", e)
    if not engati_ok:
        return None
    return cfg


def _template_var_count(tpl: dict) -> int:
    body = next((c for c in (tpl.get("components") or []) if str(c.get("type", "")).upper() == "BODY"), {})
    return len(set(re.findall(r"{{(\d+)}}", body.get("text") or "")))


async def list_waba_templates(config: Optional[Dict[str, Any]] = None, timeout: float = 15.0) -> list:
    """Every template registered on the WABA as [{name, language, status, category, var_count, body}] — used to
    verify a template is really approved (and has the right slot count) before the app starts sending through it.
    pt.459 — comes from e& Nexus when it is the active provider (Engati list only as fallback)."""
    cfg = config or await get_engati_config()
    if not cfg:
        raise RuntimeError("WhatsApp (Engati) is not configured")
    try:
        from routes.whatsapp_nexus import get_nexus_config, nexus_active, nexus_fallback_to_engati, list_templates
        nx = await get_nexus_config()
        if nexus_active(nx):
            try:
                return await list_templates(nx)
            except Exception as e:  # noqa: BLE001
                if not (nexus_fallback_to_engati(nx) and cfg.get("provider") != "nexus"):
                    raise
                logger.warning("[whatsapp] Nexus template list failed, using Engati list: %s", e)
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        logger.info("[whatsapp] nexus template routing skipped: %s", e)
    if cfg.get("provider") == "nexus":
        raise RuntimeError("e& Nexus template list unavailable")
    base = (cfg.get("api_base") or "").rstrip("/")
    url = f"{base}/bot-api/v1.0/customer/{cfg['customer_id']}/bot/{cfg['bot_key']}/templates?limit=500"
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(url, headers={"Authorization": "Basic " + cfg["api_key"]})
    if r.status_code != 200:
        raise RuntimeError(f"Engati template list returned HTTP {r.status_code}")
    out = []
    for t in (r.json() or {}).get("waba_templates") or []:
        body = next((c for c in (t.get("components") or []) if str(c.get("type", "")).upper() == "BODY"), {})
        out.append({
            "name": t.get("name"), "language": t.get("language"),
            "status": str(t.get("status") or "").lower(), "category": t.get("category"),
            "var_count": _template_var_count(t), "body": body.get("text") or "",
        })
    return out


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
    skip_nexus: bool = False,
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

    # pt.459 — e& Nexus is the primary provider: every template send (notifications, PDF documents, walk-in
    # reports) is converted at this single chokepoint; Engati is only reached as the configured fallback.
    nexus_error = None
    try:
        from routes.whatsapp_nexus import get_nexus_config, nexus_active, nexus_fallback_to_engati, send_meta_template
        nx = await get_nexus_config()
        if nexus_active(nx) and not skip_nexus:
            res = await send_meta_template(phone, template, config=nx)
            if res.get("success") or res.get("suppressed") or not nexus_fallback_to_engati(nx) or config.get("provider") == "nexus":
                return res
            nexus_error = str(res.get("error") or "")
            logger.warning("[whatsapp] Nexus send failed (%s) — falling back to Engati", nexus_error)
    except Exception as e:  # noqa: BLE001
        nexus_error = str(e)[:200]
        logger.warning("[whatsapp] Nexus routing error, falling back to Engati: %s", e)
    if config.get("provider") == "nexus":
        return {"success": False, "error": "e& Nexus send failed and Engati is not configured", "provider": "nexus"}
    if nexus_error is not None and not os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes"):
        try:
            from routes.whatsapp_nexus import note_engati_fallback
            await note_engati_fallback(nexus_error, source=f"template:{template.get('name') or ''}")
        except Exception:  # noqa: BLE001
            pass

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
    skip_nexus: bool = False,
) -> Dict[str, Any]:
    """Send an internal notification by injecting `message` into the configured
    template's single body variable {{1}}. The template name comes from config
    (`notification_template_name`) unless overridden. This is the path the app's
    notification dispatch uses for WhatsApp."""
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    from routes.wa_links import shorten_text  # pt.547 — direct callers (PO copy…) get the same short links
    message = await shorten_text(message)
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
    return await send_engati_template(phone, template, title=title, config=config, skip_nexus=skip_nexus)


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
        "provider": cfg.get("active_provider") or cfg.get("provider") or "engati",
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


_KNOWN_STATUSES = {"queued", "sent", "submitted", "accepted", "enqueued", "delivered", "read", "failed", "failure",
                   "error", "undelivered", "undeliverable", "rejected", "delivery_failed"}


def _normalize_status(raw_status: str) -> str:
    s = str(raw_status or "").strip().lower().replace("message_", "").replace("message ", "")
    if s in ("submitted", "accepted", "enqueued", "queued_sent"):
        return "sent"
    if s in ("undeliverable", "undelivered"):
        return "undelivered"
    if s in ("rejected", "failure", "error", "delivery_failed", "not_delivered", "notdelivered"):
        return "failed"
    if s in ("seen", "opened"):
        return "read"
    return s if s in _KNOWN_STATUSES or s in ("delivered", "read") else ""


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


_PHONE_KEYS = ("recipient_id", "to", "recipient", "phone", "phoneNumber", "phone_number", "msisdn", "wa_id", "number",
               "recipient_phone", "recipientPhone", "mobile", "mobileNumber", "contact", "customerPhone", "customer_phone",
               "userId", "user_id", "from", "destination", "waId")
_STATUS_KEYS = ("status", "deliveryStatus", "delivery_status", "messageStatus", "message_status", "status_type",
                "statusType", "event", "eventType", "event_type", "type")
_ID_KEYS = ("id", "messageId", "message_id", "wamid", "waMessageId", "wa_message_id", "msgId", "msg_id", "broadcastId")
_TS_KEYS = ("timestamp", "time", "statusTimestamp", "status_timestamp", "updatedAt", "updated_at", "eventTime", "event_time", "sentAt", "deliveredAt", "readAt")
_WRAPPER_KEYS = ("data", "payload", "message", "body", "result", "event", "statusUpdate", "status_update", "delivery")


def _first(obj: dict, keys: tuple):
    for k in keys:
        v = obj.get(k)
        if v not in (None, "", [], {}):
            return v
    return None


def _extract_status_events(body: Any) -> list:
    """Extract delivery-status events from whatever shape Engati / ConnectPanels /
    Meta posts. Supports the canonical Meta Cloud shape
    (entry[].changes[].value.statuses[]), top-level or wrapped {"statuses":[...]},
    a bare JSON array of events, wrapper objects (data / payload / statusUpdate …)
    and generic flat payloads with many key aliases (pt.267).
    Returns [{phone, status, wamid, status_at, error}]."""
    events: list = []
    if isinstance(body, list):  # a batch of events
        for item in body:
            events.extend(_extract_status_events(item))
        return events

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

    # 2) Top-level (or wrapped) statuses[] / events[] / messages[]
    for list_key in ("statuses", "events", "messages", "results", "rows", "records"):
        lst = body.get(list_key)
        if isinstance(lst, list) and lst and all(isinstance(x, dict) for x in lst):
            for st in lst:
                ph = _first(st, _PHONE_KEYS) or _first(body, _PHONE_KEYS)
                stt = _first(st, _STATUS_KEYS)
                if isinstance(stt, str) and stt.strip().lower() not in _KNOWN_STATUSES:
                    stt = _first({k: v for k, v in st.items() if k != "type"}, _STATUS_KEYS)
                _add(ph, stt, _first(st, _ID_KEYS), _first(st, _TS_KEYS), _err_from(st))
            if events:
                return events

    # 3) Generic flat payload (single event) — scan common key names
    phone = _first(body, _PHONE_KEYS)
    if isinstance(phone, dict):  # Connectly-style {"recipient": {"id": "+971…"}}
        phone = _first(phone, ("id", "phone", "number", "waId", "wa_id"))
    status = _first(body, _STATUS_KEYS)
    if isinstance(status, dict):  # {"status": {"status": "delivered", "id": …}}
        status = _first(status, ("status", "state", "value"))
    inner_su = _first(body, ("statusUpdate", "status_update", "delivery"))
    if not isinstance(inner_su, dict):
        inner_su = None
    if status is None and inner_su:
        # {"recipient": {...}, "statusUpdate": {"status": "delivered", "id": …}} — status lives in the sibling dict
        status = _first(inner_su, ("status", "state", "value"))
    elif isinstance(status, str) and status.strip().lower() not in _KNOWN_STATUSES:
        # 'type'/'event' was a topic name (e.g. "delivery_status") — look for the real status elsewhere
        status = _first(inner_su, ("status", "state", "value")) if inner_su else _first({k: v for k, v in body.items() if k not in ("type", "event", "eventType", "event_type")}, _STATUS_KEYS)
    wamid = _first(body, _ID_KEYS)
    if inner_su:
        wamid = _first(inner_su, _ID_KEYS) or wamid
    ts = _first(body, _TS_KEYS) or (_first(inner_su, _TS_KEYS) if inner_su else None)
    if phone and isinstance(status, str):
        _add(phone, status, wamid, ts, _err_from(body) or (_err_from(inner_su) if inner_su else None))
        if events:
            return events

    # 4) Wrapper objects → recurse once
    for wk in _WRAPPER_KEYS:
        inner = body.get(wk)
        if isinstance(inner, (dict, list)):
            events.extend(_extract_status_events(inner))
            if events:
                return events
    return events


async def record_delivery_status(event: dict, source: str = "seed", test: bool = False):
    """Persist one delivery-status event (idempotent on (phone, wamid, status)).
    source: 'seed' (our own baseline 'sent' row) | 'webhook' (real provider callback)."""
    doc = {
        "phone": event["phone"],
        "wamid": event.get("wamid"),
        "status": event["status"],
        "rank": _STATUS_RANK.get(event["status"], 0),
        "error": event.get("error"),
        "status_at": event["status_at"].isoformat(),
        "received_at": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "test": bool(test),
    }
    key = {"phone": doc["phone"], "wamid": doc["wamid"], "status": doc["status"]}
    await db[DELIVERY_RECEIPTS_COLLECTION].update_one(key, {"$set": doc}, upsert=True)


WEBHOOK_INBOX_COLLECTION = "whatsapp_webhook_inbox"
_REAL_RECEIPT_Q = {"test": {"$ne": True}, "phone": {"$not": {"$regex": "971500000000$"}},
                   "$and": [{"$or": [{"wamid": None}, {"wamid": {"$not": {"$regex": "^selftest-"}}}]},
                            {"$or": [{"source": "webhook"}, {"wamid": {"$nin": [None, ""]}},
                                     {"status": {"$in": ["delivered", "read", "failed", "undelivered", "rejected"]}}]}]}


async def real_receipts_count(days: int = 30) -> int:
    """Provider callbacks that actually arrived (never our own seeded 'sent' rows, never self-tests)."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    return await db[DELIVERY_RECEIPTS_COLLECTION].count_documents({**_REAL_RECEIPT_Q, "received_at": {"$gte": since}})


async def real_read_count(days: int = 30) -> int:
    """pt.516 — provider 'read' callbacks (blue ✓✓) that actually arrived."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    return await db[DELIVERY_RECEIPTS_COLLECTION].count_documents({**_REAL_RECEIPT_Q, "status": "read", "received_at": {"$gte": since}})


async def last_real_receipt_at() -> Optional[str]:
    doc = await db[DELIVERY_RECEIPTS_COLLECTION].find_one(_REAL_RECEIPT_Q, {"_id": 0, "received_at": 1}, sort=[("received_at", -1)])
    return (doc or {}).get("received_at")


def webhook_public_url(token: str = "") -> str:
    base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
    return (f"{base}/api/whatsapp/engati/delivery-webhook" + (f"?token={token}" if token else "")) if base else ""


CONNECTPANELS_SETUP_STEPS = [
    "Log in to app.connectpanels.com (Engati) with the Nishka account.",
    "Left menu → Configure → Deployment → WhatsApp (the deployed +971 54 704 7726 number).",
    "Find the “Status Webhook” (message-status callback) field and paste the URL below — keep the ?token=… part.",
    "Optional: add a custom header X-Webhook-Token with the same token instead of the query string.",
    "Save. Then press “Test webhook” here — if the test shows up in the inbox below, the URL is reachable; the next Daily Sales report will show ✓✓ delivered / read per leader.",
]


async def latest_status_for_phone(phone: str, since_iso: Optional[str] = None, until_iso: Optional[str] = None) -> Optional[dict]:
    """Best delivery status reached for a phone since `since_iso` (ISO string,
    optionally up to `until_iso` — pt.270 read scorecard per send-day).
    A confirmed delivery wins: read > delivered. Only if the message never reached
    delivered/read does 'failed' win (so an accepted-but-undelivered send is never
    hidden by an earlier 'sent'); otherwise the highest-rank status."""
    ph = _norm_wa_phone(phone)
    q: Dict[str, Any] = {"phone": ph, "test": {"$ne": True}}
    if since_iso or until_iso:
        q["received_at"] = {}
        if since_iso:
            q["received_at"]["$gte"] = since_iso
        if until_iso:
            q["received_at"]["$lt"] = until_iso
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
    tokens = {t for t in ((cfg or {}).get("webhook_token"),) if t}
    try:  # pt.459 — the same endpoint also serves the e& Nexus profile callback
        from routes.whatsapp_nexus import get_nexus_config
        nx_tok = ((await get_nexus_config()) or {}).get("webhook_token")
        if nx_tok:
            tokens.add(nx_tok)
    except Exception:  # noqa: BLE001
        pass
    token_required = bool(tokens)
    auth_hdr = request.headers.get("authorization") or ""
    presented = (request.query_params.get("token") or request.headers.get("x-webhook-token")
                 or (auth_hdr[7:] if auth_hdr.lower().startswith("bearer ") else "") or "")
    token_ok = (not token_required) or (presented in tokens)
    raw_text = ""
    body: Any = None
    try:
        raw_bytes = await request.body()
        raw_text = raw_bytes.decode("utf-8", "replace")[:6000]
        body = json.loads(raw_text) if raw_text.strip() else None
    except Exception:
        body = None
    events = _extract_status_events(body) if token_ok and body is not None else []
    is_test = isinstance(body, dict) and bool(body.get("nishka_selftest"))
    # pt.267 — keep every callback (even unparsed / bad-token) so the payload
    # shape can be tuned without server logs.
    try:
        await db[WEBHOOK_INBOX_COLLECTION].insert_one({
            "received_at": datetime.now(timezone.utc).isoformat(),
            "ip": (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "") or "").split(",")[0].strip(),
            "user_agent": (request.headers.get("user-agent") or "")[:200],
            "content_type": (request.headers.get("content-type") or "")[:80],
            "token_ok": token_ok, "test": is_test, "parsed": len(events),
            "statuses": [{"phone": e["phone"][:5] + "…" + e["phone"][-3:], "status": e["status"], "wamid": e.get("wamid")} for e in events[:20]],
            "raw": raw_text[:3000],
        })
        cnt = await db[WEBHOOK_INBOX_COLLECTION].estimated_document_count()
        if cnt > 400:
            old_docs = await db[WEBHOOK_INBOX_COLLECTION].find({}, {"_id": 1}).sort("received_at", 1).limit(cnt - 300).to_list(200)
            if old_docs:
                await db[WEBHOOK_INBOX_COLLECTION].delete_many({"_id": {"$in": [d["_id"] for d in old_docs]}})
    except Exception as e:  # noqa: BLE001
        logger.warning("[engati] webhook inbox write failed: %s", e)
    if not token_ok:
        logger.warning("[engati] delivery-webhook rejected: bad/missing token")
        return {"ok": True}  # don't reveal; ignore
    inbound = 0
    try:  # pt.463 — inbound TEXT (a director replying to the briefing) → Claude answers on WhatsApp, in the background
        from routes.whatsapp_inbound import process_webhook_inbound
        inbound = await process_webhook_inbound(body, "nexus" if "nexus" in str(request.url.path) else "engati")
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] webhook hand-off failed: %s", e)
    if not events:
        if inbound:
            return {"ok": True, "stored": 0, "inbound": inbound}
        logger.info("[engati] delivery-webhook: unrecognized payload (kept in inbox for parser tuning): %s", raw_text[:600])
        return {"ok": True, "stored": 0}
    for ev in events:
        try:
            await record_delivery_status(ev, source="webhook", test=is_test)
        except Exception as e:  # noqa: BLE001
            logger.warning("[engati] record_delivery_status failed: %s", e)
    return {"ok": True, "stored": len(events), "inbound": inbound}


@router.get("/engati/webhook-inbox")
async def webhook_inbox(request: Request, limit: int = 15):
    """pt.267 — admin view of the last provider callbacks + wiring status."""
    actor = getattr(request.state, "auth_user", None) or {}
    if not await _engati_can_edit(actor.get("employee_id") or ""):
        raise HTTPException(status_code=403, detail="Only WhatsApp administrators can view the webhook inbox")
    cfg = await get_engati_config() or {}
    rows = await db[WEBHOOK_INBOX_COLLECTION].find({}, {"_id": 0, "raw": 0}).sort("received_at", -1).limit(max(1, min(limit, 100))).to_list(100)
    total = await db[WEBHOOK_INBOX_COLLECTION].estimated_document_count()
    last = rows[0]["received_at"] if rows else None
    last_real = None
    for r in rows:
        if r.get("parsed") and not r.get("test") and r.get("token_ok"):
            last_real = r["received_at"]
            break
    return {"webhook_url": webhook_public_url(cfg.get("webhook_token") or ""), "token_configured": bool(cfg.get("webhook_token")),
            "public_base_set": bool(os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL")),
            "setup_steps": CONNECTPANELS_SETUP_STEPS,
            "total_callbacks": total, "last_callback_at": last, "last_real_callback_at": last_real,
            "real_receipts_30d": await real_receipts_count(30), "last_real_receipt_at": await last_real_receipt_at(),
            "rows": rows}


@router.post("/engati/webhook-selftest")
async def webhook_selftest(request: Request):
    """pt.267 — POST a synthetic Meta-shaped 'delivered' status to our OWN public
    webhook URL (with the token) to prove the URL ConnectPanels will call is
    reachable end-to-end. Marked nishka_selftest so it never counts as a real receipt."""
    actor = getattr(request.state, "auth_user", None) or {}
    if not await _engati_can_edit(actor.get("employee_id") or ""):
        raise HTTPException(status_code=403, detail="Only WhatsApp administrators can run the webhook self-test")
    cfg = await get_engati_config() or {}
    url = webhook_public_url(cfg.get("webhook_token") or "")
    if not url:
        raise HTTPException(status_code=400, detail="PUBLIC_BASE_URL is not set on the server — the webhook URL cannot be built")
    payload = {"nishka_selftest": True, "object": "whatsapp_business_account",
               "entry": [{"changes": [{"value": {"statuses": [{"id": f"selftest-{int(datetime.now(timezone.utc).timestamp())}",
                                                                "recipient_id": "971500000000", "status": "delivered",
                                                                "timestamp": str(int(datetime.now(timezone.utc).timestamp()))}]}}]}]}
    import httpx
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(url, json=payload, headers={"User-Agent": "NishkaOne-webhook-selftest"})
        ok = r.status_code == 200
        try:
            j = r.json()
        except Exception:
            j = {}
        return {"success": ok and int(j.get("stored") or 0) >= 1, "http_status": r.status_code, "response": j, "url_tested": url.split("?")[0],
                "message": ("Webhook reachable — a test 'delivered' status was accepted and parsed. Paste the URL in ConnectPanels → Status Webhook."
                            if ok and int(j.get("stored") or 0) >= 1 else f"Endpoint answered HTTP {r.status_code} but did not store the test status — check the token / PUBLIC_BASE_URL.")}
    except Exception as e:  # noqa: BLE001
        return {"success": False, "http_status": 0, "url_tested": url.split("?")[0], "message": f"Could not reach {url.split('?')[0]}: {e}"}
