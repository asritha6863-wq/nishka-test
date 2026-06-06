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
from datetime import datetime, timezone
from typing import Optional, Dict, Any

import httpx
from fastapi import APIRouter
from pydantic import BaseModel

from database import db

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
    return {
        "configured": True,
        "provider": "engati",
        "api_base": cfg.get("api_base"),
        "customer_id": cfg.get("customer_id"),
        "bot_key_tail": str(cfg.get("bot_key", ""))[-4:],
        "sender_number": cfg.get("sender_number"),
        "enabled": cfg.get("enabled", True),
    }
