"""pt.427 — per-person alert preferences: which alert families reach the phone (push) and WhatsApp; the bell always gets everything.
Approval requests can never be switched off. Defaults: everything on."""
import logging
from datetime import datetime, timezone
from typing import Iterable, Optional

from database import db

logger = logging.getLogger(__name__)
COLL = "alert_prefs"
CATEGORIES = [
    {"key": "procurement", "label": "Procurement", "description": "Decisions on your requests, comments and mentions, PO and delivery steps"},
    {"key": "travel", "label": "Travel", "description": "Options, tickets, bills and travel desk updates"},
    {"key": "duty", "label": "Duty roster", "description": "Published shifts, weekly offs, swap requests and reminders"},
    {"key": "helpdesk", "label": "Helpdesk", "description": "Ticket updates, ratings and escalations"},
    {"key": "other", "label": "Everything else", "description": "HR, schemes, announcements and reports"},
]
CHANNELS = ("push", "whatsapp")
_MANDATORY = ("approval_needed", "approve", "otp", "unlock", "locked", "not_me", "signature_needed", "escalat", "signin", "new_device")


def category_for(notification_type: str = "", module: str = "", kind: str = "") -> str:
    t, m = (notification_type or "").lower(), (module or "").lower()
    if t.startswith("proc_") or "procurement" in m:
        return "procurement"
    if t.startswith("travel_") or "travel" in m:
        return "travel"
    if t.startswith("duty") or "roster" in t or "duty_roster" in m or "roster" in m:
        return "duty"
    if t.startswith("ticket") or "helpdesk" in m or m.startswith("routes.ticket"):
        return "helpdesk"
    return "other"


def is_mandatory(notification_type: str = "", kind: str = "") -> bool:
    blob = f"{notification_type or ''} {kind or ''}".lower()
    return any(x in blob for x in _MANDATORY)


async def get_prefs(employee_id: str) -> dict:
    doc = await db[COLL].find_one({"employee_id": str(employee_id)}, {"_id": 0}) or {}
    out = {ch: {c["key"]: True for c in CATEGORIES} for ch in CHANNELS}
    for ch in CHANNELS:
        for k, v in (doc.get(ch) or {}).items():
            if k in out[ch]:
                out[ch][k] = bool(v)
    return out


async def save_prefs(employee_id: str, body: dict) -> dict:
    clean = {ch: {c["key"]: bool((body.get(ch) or {}).get(c["key"], True)) for c in CATEGORIES} for ch in CHANNELS}
    await db[COLL].update_one({"employee_id": str(employee_id)}, {"$set": {**clean, "updated_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    return clean


async def allowed(employee_id: Optional[str], channel: str, notification_type: str = "", module: str = "", kind: str = "") -> bool:
    if not employee_id or is_mandatory(notification_type, kind):
        return True
    cat = category_for(notification_type, module, kind)
    try:
        doc = await db[COLL].find_one({"employee_id": str(employee_id)}, {"_id": 0, channel: 1})
    except Exception as e:  # noqa: BLE001
        logger.warning("[alert-prefs] lookup failed: %s", e)
        return True
    return bool(((doc or {}).get(channel) or {}).get(cat, True))


async def filter_ids(ids: Iterable[str], channel: str, notification_type: str = "") -> list:
    ids = [str(i) for i in dict.fromkeys(ids) if i]
    if not ids or is_mandatory(notification_type):
        return ids
    cat = category_for(notification_type)
    muted = {d["employee_id"] async for d in db[COLL].find({"employee_id": {"$in": ids}, f"{channel}.{cat}": False}, {"_id": 0, "employee_id": 1})}
    return [i for i in ids if i not in muted]
