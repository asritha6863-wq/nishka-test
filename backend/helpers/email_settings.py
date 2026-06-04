"""v213.77 — Centralized Email Settings store.

Single source of truth for ALL outbound email configuration:
  • SMTP credentials (host, port, username, password, from_name)
  • Per-scheduler toggles + schedule + recipients
  • Recent-send log (last 100 messages, for diagnosis)

Stored in MongoDB at `email_settings`. One document with a stable
_id=singleton so reads are O(1). 60-second cache so the schedulers
don't hit Mongo on every fire.
"""
from datetime import datetime, timezone
from database import db
import time as _t
import logging

logger = logging.getLogger(__name__)

_CACHE: dict = {"expires": 0.0, "settings": None}
_TTL = 60.0  # seconds

# v213.77 — Canonical scheduler keys + defaults. The portal UI iterates
# this list so adding a new scheduler is a one-line change here.
SCHEDULER_DEFAULTS: list = [
    {
        "key": "morning_brief",
        "label": "🌅 Morning Spotlight Brief",
        "enabled": True,
        "fire_time_uae": "13:00",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],  # 0=Mon, 6=Sun
        "recipients": ["javeed@nishkajewellery.com"],
        "description": "Daily one-glance recap (3 spotlight bullets + DTD KPI table).",
    },
    {
        "key": "weekly_radar",
        "label": "📊 Weekly Stock Radar",
        "enabled": True,
        "fire_time_uae": "09:00",
        "days_of_week": [0],  # Mondays only
        "recipients": ["javeed@nishkajewellery.com"],
        "description": "Weekly turnover/GP vs prior week + slow-dead stock + fast movers + branch leaderboard.",
    },
    {
        "key": "audit_day3_reminder",
        "label": "🔔 Audit Day-3 Reminder",
        "enabled": True,
        "fire_time_uae": "09:30",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],
        "recipients": [],  # auto-resolved per audit
        "description": "Audit follow-up after 3 days of inaction (recipients auto-resolved).",
    },
    {
        "key": "unassigned_director_reminder",
        "label": "🚨 Unassigned-Director Reminder",
        "enabled": True,
        "fire_time_uae": "08:30",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],
        "recipients": [],  # auto: HR + SuperAdmin + branch directors
        "description": "Alerts when a salesperson has no director 7+ days post-joining.",
    },
    {
        "key": "document_expiry",
        "label": "📄 Document Expiry Alerts",
        "enabled": True,
        "fire_time_uae": "08:00",
        "days_of_week": [0, 1, 2, 3, 4],  # Mon-Fri only
        "recipients": [],  # auto-resolved (HR list)
        "description": "Daily check for expiring Emirates IDs, passports, labour cards.",
    },
    {
        "key": "payroll_reminders",
        "label": "💰 Payroll Reminders",
        "enabled": True,
        "fire_time_uae": "09:00",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],  # gated separately by day-of-month=25
        "recipients": [],
        "description": "Monthly payroll cycle reminder (day-25).",
    },
]


def _default_settings() -> dict:
    return {
        "_id": "singleton",
        "smtp": {
            "host": "smtp.office365.com",
            "port": 587,
            "username": "",        # MUST be filled by SuperAdmin
            "password": "",        # App Password (NEVER the actual account password)
            "from_name": "Nishka One",
            "from_email": "",      # falls back to username if blank
            "tls": True,
        },
        "schedulers": SCHEDULER_DEFAULTS,
        "default_recipient": "javeed@nishkajewellery.com",
        "updated_at": None,
        "updated_by": None,
    }


def _merge_with_defaults(stored: dict) -> dict:
    """Ensure newly-added scheduler keys appear with default values even
    when the stored doc was written before they existed."""
    base = _default_settings()
    out = dict(base)
    out.update(stored or {})
    # SMTP: deep-merge
    smtp = dict(base["smtp"])
    smtp.update((stored or {}).get("smtp") or {})
    out["smtp"] = smtp
    # Schedulers: merge by key
    stored_by_key = {s["key"]: s for s in ((stored or {}).get("schedulers") or [])}
    merged: list = []
    for default_s in base["schedulers"]:
        s = dict(default_s)
        s.update(stored_by_key.get(default_s["key"]) or {})
        merged.append(s)
    out["schedulers"] = merged
    return out


async def get_settings(force: bool = False) -> dict:
    now = _t.time()
    if not force and _CACHE["settings"] and _CACHE["expires"] > now:
        return _CACHE["settings"]
    stored = await db.email_settings.find_one({"_id": "singleton"}, {})
    settings = _merge_with_defaults(stored or {})
    _CACHE["settings"] = settings
    _CACHE["expires"] = now + _TTL
    return settings


async def save_settings(patch: dict, updated_by: str = "") -> dict:
    """Save the SMTP block and/or scheduler array. Validates structure
    softly (just enforces required fields per scheduler)."""
    current = await get_settings(force=True)
    if "smtp" in patch:
        current["smtp"] = {**(current.get("smtp") or {}),
                            **(patch.get("smtp") or {})}
    if "schedulers" in patch and isinstance(patch["schedulers"], list):
        # Index by key for safer merge
        incoming_by_key = {s["key"]: s for s in patch["schedulers"]
                            if isinstance(s, dict) and s.get("key")}
        out_list = []
        for s in current["schedulers"]:
            if s["key"] in incoming_by_key:
                merged = dict(s)
                merged.update(incoming_by_key[s["key"]])
                # Recipients must be a list of strings
                if isinstance(merged.get("recipients"), str):
                    merged["recipients"] = [merged["recipients"]]
                merged["recipients"] = [r.strip() for r in (merged.get("recipients") or [])
                                          if isinstance(r, str) and r.strip()]
                out_list.append(merged)
            else:
                out_list.append(s)
        current["schedulers"] = out_list
    if "default_recipient" in patch:
        current["default_recipient"] = (patch.get("default_recipient") or "").strip()

    current["updated_at"] = datetime.now(timezone.utc).isoformat()
    current["updated_by"] = updated_by or "unknown"

    await db.email_settings.update_one(
        {"_id": "singleton"},
        {"$set": current},
        upsert=True,
    )
    # Bust cache so the very next read sees the new value.
    _CACHE["expires"] = 0.0
    logger.info(f"[email-settings] Saved by {updated_by!r}")
    return current


async def get_scheduler(key: str) -> dict:
    settings = await get_settings()
    for s in settings.get("schedulers") or []:
        if s.get("key") == key:
            return s
    return {}


async def log_send(*, scheduler_key: str, status: str, recipient: str,
                    subject: str, error: str = "") -> None:
    """Persist a single send attempt for the Activity Log on the UI.
    Capped at 100 entries via a TTL collection-style trim."""
    try:
        await db.email_send_log.insert_one({
            "scheduler_key": scheduler_key,
            "status": status,                      # "ok" | "failed"
            "recipient": recipient,
            "subject": subject[:200] if subject else "",
            "error": (error or "")[:300],
            "sent_at": datetime.now(timezone.utc),
        })
        # Keep only the last 100 entries — cheaper than a TTL index for
        # this low-volume collection.
        total = await db.email_send_log.count_documents({})
        if total > 100:
            cutoff_doc = await db.email_send_log.find().sort("sent_at", -1).skip(99).limit(1).to_list(1)
            if cutoff_doc:
                await db.email_send_log.delete_many({"sent_at": {"$lt": cutoff_doc[0]["sent_at"]}})
    except Exception as e:  # never let the log break the send
        logger.warning(f"[email-settings] log_send failed: {e}")


async def get_recent_log(limit: int = 50) -> list:
    cursor = db.email_send_log.find({}, {"_id": 0}).sort("sent_at", -1).limit(limit)
    out: list = []
    async for row in cursor:
        sa = row.get("sent_at")
        if hasattr(sa, "isoformat"):
            row["sent_at"] = sa.isoformat()
        out.append(row)
    return out
