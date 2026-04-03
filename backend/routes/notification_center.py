"""
Notification Center - Unified notification management for Nishka One.
Manages credentials for Email/WhatsApp/SMS channels,
event-based enable/disable matrix, message templates, and notification log.
"""
from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from pydantic import BaseModel, Field
import logging

from database import db

router = APIRouter(prefix="/api/notification-config", tags=["Notification Center"])
logger = logging.getLogger(__name__)

CHANNEL_COL = "notification_channels"
EVENT_CONFIG_COL = "notification_event_config"
TEMPLATE_COL = "notification_templates"
NOTIF_LOG_COL = "notification_log"
EMAIL_CONFIG_COL = "email_config"  # Shared with email_service.py

# Default event types for Nishka One
DEFAULT_EVENTS = [
    {"event_type": "monthly_performance_report", "label": "Monthly Performance Report", "category": "Reports"},
    {"event_type": "payroll_processed", "label": "Payroll Processed", "category": "Payroll"},
    {"event_type": "salary_slip_generated", "label": "Salary Slip Generated", "category": "Payroll"},
    {"event_type": "leave_approved", "label": "Leave Approved", "category": "HR"},
    {"event_type": "leave_rejected", "label": "Leave Rejected", "category": "HR"},
    {"event_type": "new_form_assignment", "label": "New Form Assignment", "category": "Performance"},
    {"event_type": "assessment_due_reminder", "label": "Assessment Due Reminder", "category": "Performance"},
    {"event_type": "ticket_created", "label": "Ticket Created", "category": "Helpdesk"},
    {"event_type": "ticket_resolved", "label": "Ticket Resolved", "category": "Helpdesk"},
    {"event_type": "document_expiry_alert", "label": "Document Expiry Alert", "category": "HR"},
    {"event_type": "password_reset", "label": "Password Reset", "category": "System"},
    {"event_type": "target_achievement_alert", "label": "Target Achievement Alert", "category": "Sales"},
]

DEFAULT_CHANNEL_CONFIG = {
    "email": {
        "channel": "email",
        "enabled": False,
        "smtp_server": "smtp.office365.com",
        "smtp_port": 587,
        "sender_email": "",
        "sender_password": "",
        "sender_name": "Nishka One",
        "use_tls": True,
    },
    "whatsapp": {
        "channel": "whatsapp",
        "enabled": False,
        "provider": "",
        "account_id": "",
        "bot_id": "",
        "access_token": "",
        "sandbox": False,
    },
    "sms": {
        "channel": "sms",
        "enabled": False,
        "provider": "",
        "api_key": "",
        "sender_id": "",
        "api_url": "",
    },
}


# ==================== CHANNELS (Credentials) ====================

@router.get("/channels")
async def get_all_channels():
    """Get all channel configurations (passwords masked)."""
    channels = {}
    async for doc in db[CHANNEL_COL].find({}, {"_id": 0}):
        ch = doc["channel"]
        if ch == "email" and doc.get("sender_password"):
            doc["sender_password"] = "********"
        if ch == "whatsapp" and doc.get("access_token"):
            doc["access_token"] = "********"
        if ch == "sms" and doc.get("api_key"):
            doc["api_key"] = "********"
        channels[ch] = doc

    # Fill defaults for missing channels
    for ch in ["email", "whatsapp", "sms"]:
        if ch not in channels:
            channels[ch] = DEFAULT_CHANNEL_CONFIG[ch].copy()

    return channels


@router.get("/channels/{channel}")
async def get_channel(channel: str):
    """Get a specific channel configuration."""
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")
    doc = await db[CHANNEL_COL].find_one({"channel": channel}, {"_id": 0})
    if not doc:
        return DEFAULT_CHANNEL_CONFIG[channel].copy()
    # Mask secrets
    if channel == "email" and doc.get("sender_password"):
        doc["sender_password"] = "********"
    if channel == "whatsapp" and doc.get("access_token"):
        doc["access_token"] = "********"
    if channel == "sms" and doc.get("api_key"):
        doc["api_key"] = "********"
    return doc


@router.put("/channels/{channel}")
async def update_channel(channel: str, config: Dict[str, Any] = Body(...)):
    """Update channel credentials. Masked fields (********) are preserved."""
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")

    existing = await db[CHANNEL_COL].find_one({"channel": channel})

    # Preserve masked passwords — don't overwrite with ********
    if channel == "email" and config.get("sender_password") == "********" and existing:
        config["sender_password"] = existing.get("sender_password", "")
    if channel == "whatsapp" and config.get("access_token") == "********" and existing:
        config["access_token"] = existing.get("access_token", "")
    if channel == "sms" and config.get("api_key") == "********" and existing:
        config["api_key"] = existing.get("api_key", "")

    config["channel"] = channel
    config["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db[CHANNEL_COL].update_one(
        {"channel": channel}, {"$set": config}, upsert=True
    )

    # Sync email credentials to email_config collection (used by email_service.py)
    if channel == "email":
        email_doc = {
            "smtp_server": config.get("smtp_server", "smtp.office365.com"),
            "smtp_port": config.get("smtp_port", 587),
            "sender_email": config.get("sender_email", ""),
            "sender_password": config.get("sender_password", ""),
            "sender_name": config.get("sender_name", "Nishka One"),
            "use_tls": config.get("use_tls", True),
            "is_configured": bool(config.get("sender_email") and config.get("sender_password")),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        await db[EMAIL_CONFIG_COL].update_one({}, {"$set": email_doc}, upsert=True)

    return {"success": True, "message": f"{channel.title()} credentials saved"}


@router.post("/channels/{channel}/test")
async def test_channel(channel: str, recipient: str = Query(...)):
    """Send a test message through the specified channel."""
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")

    if channel == "email":
        from routes.email_service import send_email
        html = """
        <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:20px">
            <div style="background:#1a1a2e;color:#fff;padding:20px;border-radius:10px 10px 0 0;text-align:center">
                <h2 style="margin:0">Nishka One</h2>
                <p style="margin:5px 0 0;opacity:0.8;font-size:13px">Test Email</p>
            </div>
            <div style="background:#fff;padding:24px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 10px 10px">
                <p>This is a test email from <strong>Nishka One Notification Center</strong>.</p>
                <p>If you received this, your Email SMTP configuration is working correctly.</p>
                <p style="color:#888;font-size:12px;margin-top:20px">Sent at: """ + datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC") + """</p>
            </div>
        </div>"""
        result = await send_email([recipient], "Nishka One - Test Email", html)
        if not result["success"]:
            await db[NOTIF_LOG_COL].insert_one({
                "channel": "email", "to": recipient, "subject": "Test Email",
                "status": "failed", "error": result.get("error", "Unknown"),
                "sent_at": datetime.now(timezone.utc).isoformat(),
            })
            raise HTTPException(status_code=400, detail=result["error"])
        await db[NOTIF_LOG_COL].insert_one({
            "channel": "email", "to": recipient, "subject": "Test Email",
            "status": "sent", "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return result

    elif channel == "whatsapp":
        # Placeholder — WhatsApp integration will be connected when provider is configured
        config = await db[CHANNEL_COL].find_one({"channel": "whatsapp"}, {"_id": 0})
        if not config or not config.get("access_token") or config["access_token"] == "********":
            raise HTTPException(status_code=400, detail="WhatsApp not configured. Please enter credentials first.")
        # Log the test attempt
        await db[NOTIF_LOG_COL].insert_one({
            "channel": "whatsapp",
            "to": recipient,
            "subject": "Test Message",
            "status": "pending_integration",
            "message": "WhatsApp integration will be connected when API provider is fully set up.",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": "WhatsApp credentials saved. Integration will be activated once provider API is connected."}

    elif channel == "sms":
        config = await db[CHANNEL_COL].find_one({"channel": "sms"}, {"_id": 0})
        if not config or not config.get("api_key") or config["api_key"] == "********":
            raise HTTPException(status_code=400, detail="SMS not configured. Please enter credentials first.")
        await db[NOTIF_LOG_COL].insert_one({
            "channel": "sms",
            "to": recipient,
            "subject": "Test Message",
            "status": "pending_integration",
            "message": "SMS integration will be connected when API provider is fully set up.",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": "SMS credentials saved. Integration will be activated once provider API is connected."}


# ==================== EVENT CONFIG (Enable/Disable Matrix) ====================

@router.get("/events")
async def get_event_configs():
    """Get all event notification configs."""
    configs = {}
    async for doc in db[EVENT_CONFIG_COL].find({}, {"_id": 0}):
        configs[doc["event_type"]] = doc

    # Fill defaults for missing events
    result = []
    for ev in DEFAULT_EVENTS:
        evt = ev["event_type"]
        if evt in configs:
            entry = configs[evt]
            entry["label"] = ev["label"]
            entry["category"] = ev["category"]
            result.append(entry)
        else:
            result.append({
                "event_type": evt,
                "label": ev["label"],
                "category": ev["category"],
                "sms": False,
                "whatsapp": False,
                "email": False,
            })
    return result


@router.put("/events")
async def update_event_configs(configs: List[Dict[str, Any]] = Body(...)):
    """Bulk update event notification configs."""
    for cfg in configs:
        evt = cfg.get("event_type")
        if not evt:
            continue
        doc = {
            "event_type": evt,
            "sms": bool(cfg.get("sms", False)),
            "whatsapp": bool(cfg.get("whatsapp", False)),
            "email": bool(cfg.get("email", False)),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        await db[EVENT_CONFIG_COL].update_one(
            {"event_type": evt}, {"$set": doc}, upsert=True
        )
    return {"success": True, "message": f"Updated {len(configs)} event configurations"}


# ==================== TEMPLATES ====================

@router.get("/templates")
async def get_all_templates():
    """Get all notification templates."""
    templates = []
    async for doc in db[TEMPLATE_COL].find({}, {"_id": 0}):
        templates.append(doc)

    # Fill defaults for events without templates
    existing = {(t["event_type"], t["channel"]) for t in templates}
    for ev in DEFAULT_EVENTS:
        for ch in ["email", "whatsapp", "sms"]:
            if (ev["event_type"], ch) not in existing:
                templates.append({
                    "event_type": ev["event_type"],
                    "label": ev["label"],
                    "channel": ch,
                    "subject": "",
                    "body": "",
                })
    return templates


@router.get("/templates/{event_type}")
async def get_event_templates(event_type: str):
    """Get templates for a specific event."""
    templates = {}
    async for doc in db[TEMPLATE_COL].find({"event_type": event_type}, {"_id": 0}):
        templates[doc["channel"]] = doc

    ev_info = next((e for e in DEFAULT_EVENTS if e["event_type"] == event_type), None)
    label = ev_info["label"] if ev_info else event_type

    for ch in ["email", "whatsapp", "sms"]:
        if ch not in templates:
            templates[ch] = {
                "event_type": event_type,
                "label": label,
                "channel": ch,
                "subject": "",
                "body": "",
            }
    return templates


@router.put("/templates/{event_type}/{channel}")
async def update_template(event_type: str, channel: str, template: Dict[str, Any] = Body(...)):
    """Update a notification template."""
    if channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail="Invalid channel")

    doc = {
        "event_type": event_type,
        "channel": channel,
        "subject": template.get("subject", ""),
        "body": template.get("body", ""),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await db[TEMPLATE_COL].update_one(
        {"event_type": event_type, "channel": channel},
        {"$set": doc},
        upsert=True,
    )
    return {"success": True, "message": "Template saved"}


# ==================== NOTIFICATION LOG ====================

@router.get("/log")
async def get_notification_log(limit: int = 50, channel: str = None):
    """Get notification send log."""
    query = {}
    if channel:
        query["channel"] = channel
    logs = []
    async for doc in db[NOTIF_LOG_COL].find(query, {"_id": 0}).sort("sent_at", -1).limit(limit):
        logs.append(doc)
    return {"logs": logs, "count": len(logs)}


# ==================== SEND NOTIFICATION (Dispatcher) ====================

async def send_notification(event_type: str, recipients: Dict[str, List[str]], data: Dict[str, Any] = None):
    """
    Dispatch notification to enabled channels for a given event.
    recipients = {"email": ["a@b.com"], "whatsapp": ["+971..."], "sms": ["+971..."]}
    Returns summary of send results.
    """
    # Check which channels are enabled for this event
    event_cfg = await db[EVENT_CONFIG_COL].find_one({"event_type": event_type}, {"_id": 0})
    if not event_cfg:
        return {"sent": False, "reason": "Event not configured"}

    results = {}

    # Email
    if event_cfg.get("email") and recipients.get("email"):
        try:
            template = await db[TEMPLATE_COL].find_one(
                {"event_type": event_type, "channel": "email"}, {"_id": 0}
            )
            subject = (template or {}).get("subject", f"Nishka One - {event_type}")
            body = (template or {}).get("body", "")
            if body and data:
                for k, v in data.items():
                    body = body.replace(f"{{{{{k}}}}}", str(v))
                    subject = subject.replace(f"{{{{{k}}}}}", str(v))

            from routes.email_service import send_email
            result = await send_email(recipients["email"], subject, body)
            results["email"] = result
        except Exception as e:
            results["email"] = {"success": False, "error": str(e)}

    # WhatsApp (placeholder)
    if event_cfg.get("whatsapp") and recipients.get("whatsapp"):
        results["whatsapp"] = {"success": False, "message": "WhatsApp integration pending provider setup"}

    # SMS (placeholder)
    if event_cfg.get("sms") and recipients.get("sms"):
        results["sms"] = {"success": False, "message": "SMS integration pending provider setup"}

    return results
