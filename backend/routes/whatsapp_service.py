"""
WhatsApp Service - Meta Cloud API Integration for Nishka One.
Sends template and text messages via WhatsApp Business API.
"""
import httpx
import logging
from typing import Optional, Dict, Any, List
from database import db

logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v21.0"
GRAPH_API_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

async def get_whatsapp_config() -> Optional[Dict[str, Any]]:
    """Get WhatsApp channel credentials from DB."""
    config = await db["notification_channels"].find_one({"channel": "whatsapp"}, {"_id": 0})
    if not config:
        return None
    if not config.get("access_token") or config["access_token"] == "********":
        return None
    return config

async def _to_e164(raw: str, ctx: Dict[str, Any]) -> str:
    """pt.519 — numbers saved without a country code: 9-digit UAE (50xxxxxxx) → +971, 10-digit home mobile → code from the staff member's nationality."""
    from helpers.email_settings import normalize_phone_intl
    s = str(raw or "").strip()
    digits = "".join(ch for ch in s if ch.isdigit())
    if not s or s.startswith("+") or s.startswith("00") or not digits:
        return raw
    if len(digits) == 10 and not digits.startswith("0"):
        q = {"employee_id": str(ctx["employee_id"])} if ctx.get("employee_id") else {"$or": [{k: s} for k in ("official_mobile", "personal_mobile", "mobile_number", "mobile")]}
        u = await db.users.find_one(q, {"_id": 0, "nationality": 1})
        nat = (u or {}).get("nationality")
        return normalize_phone_intl(s, nationality=nat) if nat else raw
    return normalize_phone_intl(s) or raw


async def send_whatsapp_text(
    recipient_phone: str,
    message_text: str,
    config: Optional[Dict[str, Any]] = None,
    *,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Single WhatsApp chokepoint. pt.317 — every attempt is written to `whatsapp_send_log`
    (who / what / when / outcome + optional context {pr_id, ticket_id, employee_id, kind}) so the
    IT delivery board can pair sends with the provider's delivery / read receipts."""
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    import inspect
    caller = ""
    try:
        caller = inspect.stack()[1].frame.f_globals.get("__name__", "")
    except Exception:  # noqa: BLE001
        pass
    ctx = context or {}
    try:  # pt.547 — every link → one short, uniform <backend host>/l/<code> (module / request / token never visible)
        from routes.wa_links import shorten_text
        message_text = await shorten_text(message_text)
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-links] %s", e)
    from helpers import delivery_trial  # pt.531 — scheduled-job trial: goes to the trial person only
    if delivery_trial.active():
        return await delivery_trial.whatsapp(recipient_phone, message_text, ctx)
    recipient_phone = await _to_e164(recipient_phone, ctx)
    if ctx.get("employee_id"):  # pt.427 — the person's own alert preferences (approvals / OTPs are never muted)
        try:
            from helpers.alert_prefs import allowed
            if not await allowed(str(ctx["employee_id"]), "whatsapp", module=ctx.get("module") or caller, kind=str(ctx.get("kind") or "")):
                res = {"success": False, "suppressed": True, "reason": "muted_by_preference"}
                try:
                    from routes.whatsapp_delivery import log_send
                    await log_send(recipient_phone, message_text, res, caller, ctx)
                except Exception:  # noqa: BLE001
                    pass
                return res
        except Exception as e:  # noqa: BLE001
            logger.warning("[wa-prefs] preference check failed: %s", e)
    try:  # pt.605 — a store head gets nothing on a Monday: held for Tuesday 10:00 UAE (WhatsApp + e-mail)
        from helpers import store_head_hold
        held = await store_head_hold.hold_whatsapp(recipient_phone, message_text, ctx, caller)
        if held:
            try:
                from routes.whatsapp_delivery import log_send
                await log_send(recipient_phone, message_text, {"success": False, "suppressed": True, "reason": "held_for_tuesday_10am"}, caller, ctx)
            except Exception:  # noqa: BLE001
                pass
            return held
    except Exception as e:  # noqa: BLE001
        logger.warning("[store-head-hold] check failed: %s", e)
    res = await _send_whatsapp_text(recipient_phone, message_text, config)
    ctx = dict(context or {})
    try:  # pt.633 — credit used up → the admins are warned once (e-mail + bell); accepted again → they hear that too
        from routes import whatsapp_credit
        await whatsapp_credit.note(res)
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-credit] could not record the credit state: %s", e)
    try:  # pt.532 — provider briefly down → 3 tries over ~15 min (never for sign-in codes: they expire, the e-mail copy covers them)
        from helpers import wa_retry
        from routes.whatsapp_delivery import _SECRET_SOURCES
        if wa_retry.is_transient(res) and str(ctx.get("module") or caller) not in _SECRET_SOURCES:
            ctx.update({"retry_id": await wa_retry.enqueue(recipient_phone, message_text, ctx, caller, res), "attempt": 1, "will_retry": True})
            res = {**res, "retry_scheduled": True}
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-retry] could not schedule a retry: %s", e)
    try:
        from routes.whatsapp_delivery import log_send
        await log_send(recipient_phone, message_text, res, caller, ctx)
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-log] could not record send: %s", e)
    return res


async def _send_whatsapp_text(
    recipient_phone: str,
    message_text: str,
    config: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Send a text message via WhatsApp.

    v213.118: If an Engati/ConnectPanels channel is configured (provider="engati"),
    route through the approved `nishka_one_alert` template (WhatsApp policy requires
    proactive messages to be templates). Otherwise fall back to the Meta Cloud API
    text path below. `message_text` becomes the template's {{1}} body variable.
    recipient_phone: International format (e.g., '971547047726' or '+9715...').
    """
    # Prefer Engati (ConnectPanels) when configured — single integration point so
    # every existing WhatsApp call site (walk-in summary, notification center, etc.)
    # uses it automatically.
    # pt.459 — e& enterprise Nexus first (one portal for every message); Engati only as the configured fallback.
    nx_res = None
    try:
        from routes.whatsapp_nexus import get_nexus_config, nexus_active, nexus_fallback_to_engati, send_notification
        nx_cfg = await get_nexus_config()
        if nexus_active(nx_cfg):
            nx_res = await send_notification(recipient_phone, message_text, config=nx_cfg)
            if nx_res.get("success") or nx_res.get("suppressed") or not nexus_fallback_to_engati(nx_cfg):
                return nx_res
            logger.warning("[whatsapp] Nexus send failed (%s) — falling back to Engati", nx_res.get("error"))
    except Exception as e:
        logger.error(f"Nexus WhatsApp routing failed, falling back to Engati: {e}")
        nx_res = {"success": False, "error": str(e)[:200]}
    try:
        from routes.whatsapp_engati import get_engati_config, send_whatsapp_notification
        engati_cfg = await get_engati_config()
        if engati_cfg and engati_cfg.get("enabled", True) and engati_cfg.get("provider") != "nexus":
            res = await send_whatsapp_notification(recipient_phone, message_text, config=engati_cfg, skip_nexus=True)
            if nx_res is not None and not res.get("suppressed"):
                from routes.whatsapp_nexus import note_engati_fallback
                await note_engati_fallback(str(nx_res.get("error") or ""), source="text")
            # Normalise to the {success, message_id/error} shape used by callers.
            if res.get("success"):
                return {"success": True, "message_id": "engati", "provider": "engati", "nexus_error": (nx_res or {}).get("error")}
            # Preserve the SAFETY_MODE suppression signal so callers (e.g. the
            # daily-sales test-send) can show "suppressed in preview" instead of a
            # confusing "failed: None".
            if res.get("suppressed"):
                return {"success": False, "suppressed": True,
                        "reason": res.get("reason"), "provider": "engati"}
            return {"success": False, "error": res.get("error") or str(res.get("response")), "provider": "engati"}
    except Exception as e:
        logger.error(f"Engati WhatsApp routing failed, falling back to Meta Cloud: {e}")

    if not config:
        config = await get_whatsapp_config()
    if not config:
        return nx_res or {"success": False, "error": "WhatsApp not configured"}

    phone_number_id = config.get("bot_id") or config.get("phone_number_id", "")
    access_token = config.get("access_token", "")

    if not phone_number_id or not access_token:
        return {"success": False, "error": "WhatsApp phone_number_id or access_token missing"}

    url = f"{GRAPH_API_BASE}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone.replace("+", "").replace(" ", "").replace("-", ""),
        "type": "text",
        "text": {"body": message_text},
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=headers, json=payload, timeout=15.0)

        if response.status_code == 200:
            result = response.json()
            msg_id = result.get("messages", [{}])[0].get("id", "")
            logger.info(f"WhatsApp text sent to {recipient_phone}, msg_id={msg_id}")
            return {"success": True, "message_id": msg_id}
        else:
            error_data = response.json()
            error_msg = error_data.get("error", {}).get("message", response.text)
            error_code = error_data.get("error", {}).get("code", response.status_code)
            logger.error(f"WhatsApp API error {error_code}: {error_msg}")
            return {"success": False, "error": f"API error {error_code}: {error_msg}"}

    except httpx.TimeoutException:
        logger.error("WhatsApp API request timed out")
        return {"success": False, "error": "Request timed out"}
    except Exception as e:
        logger.error(f"WhatsApp send error: {e}")
        return {"success": False, "error": str(e)}

async def send_whatsapp_template(
    recipient_phone: str,
    template_name: str,
    template_language: str = "en",
    template_parameters: Optional[List[str]] = None,
    config: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Send a pre-approved template message via WhatsApp Cloud API.
    """
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    from helpers import delivery_trial
    if delivery_trial.active():
        return await delivery_trial.whatsapp(recipient_phone, f"[template {template_name}] " + " · ".join(str(p) for p in (template_parameters or [])), {})
    if not config:
        config = await get_whatsapp_config()
    if not config:
        return {"success": False, "error": "WhatsApp not configured"}

    phone_number_id = config.get("bot_id") or config.get("phone_number_id", "")
    access_token = config.get("access_token", "")

    url = f"{GRAPH_API_BASE}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    template_obj: Dict[str, Any] = {
        "name": template_name,
        "language": {"code": template_language},
    }
    if template_parameters:
        template_obj["components"] = [{
            "type": "body",
            "parameters": [{"type": "text", "text": p} for p in template_parameters],
        }]

    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone.replace("+", "").replace(" ", "").replace("-", ""),
        "type": "template",
        "template": template_obj,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, headers=headers, json=payload, timeout=15.0)

        if response.status_code == 200:
            result = response.json()
            msg_id = result.get("messages", [{}])[0].get("id", "")
            logger.info(f"WhatsApp template '{template_name}' sent to {recipient_phone}")
            return {"success": True, "message_id": msg_id}
        else:
            error_data = response.json()
            error_msg = error_data.get("error", {}).get("message", response.text)
            logger.error(f"WhatsApp template error: {error_msg}")
            return {"success": False, "error": error_msg}

    except Exception as e:
        logger.error(f"WhatsApp template send error: {e}")
        return {"success": False, "error": str(e)}
