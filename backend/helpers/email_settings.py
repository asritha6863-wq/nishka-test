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
import re
import logging

logger = logging.getLogger(__name__)

_CACHE: dict = {"expires": 0.0, "settings": None}
_TTL = 60.0  # seconds

# pt.174 — company-mail policy: EVERY system email goes ONLY to an official
# (company-domain) address. Personal addresses are kept on the profile for
# records but are never used for system mail.
COMPANY_EMAIL_DOMAIN = "nishkajewellery.com"   # primary company domain
# pt.210/pt.211 — the group also operates under morickapgroup.com (Chairman, MD,
# COO). These two are the CORE domains: always official, never removable. Admins
# can add EXTRA allowed domains from Email Settings (self-serve). The effective
# set is cached in-process; is_official_email() is sync so it reads the cache,
# which is refreshed on every settings read and write-through on save.
_CORE_EMAIL_DOMAINS = ("nishkajewellery.com", "morickapgroup.com")
COMPANY_EMAIL_DOMAINS = _CORE_EMAIL_DOMAINS   # backward-compat alias
_ALLOWED_DOMAINS: set = set(d.lower() for d in _CORE_EMAIL_DOMAINS)
_DOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")


def _normalize_domain(d) -> str:
    return (d or "").strip().lower().lstrip("@")


def _set_allowed_domains_cache(domains) -> None:
    global _ALLOWED_DOMAINS
    s = set(d.lower() for d in _CORE_EMAIL_DOMAINS)
    for d in (domains or []):
        nd = _normalize_domain(d)
        if nd:
            s.add(nd)
    _ALLOWED_DOMAINS = s


def get_allowed_email_domains() -> list:
    """Effective allowed domains — core first (locked), then custom (sorted)."""
    core = [d.lower() for d in _CORE_EMAIL_DOMAINS]
    custom = sorted(d for d in _ALLOWED_DOMAINS if d not in core)
    return core + custom


def is_official_email(addr) -> bool:
    a = (addr or "").strip().lower()
    return "@" in a and any(a.endswith("@" + d) for d in _ALLOWED_DOMAINS)


def official_email(user: dict) -> str:
    """The employee's OFFICIAL company email, or '' when they have none
    (in which case system mail SKIPS them — never falls back to personal)."""
    for k in ("work_email", "email"):
        v = (user.get(k) or "").strip().lower()
        if is_official_email(v):
            return v
    return ""


async def get_escalation_recipients() -> list:
    """pt.174 — explicit 'Escalation Recipients' box (official emails only).
    Drives CRM escalation + security-spike emails when set."""
    s = await get_settings()
    return [e for e in (s.get("escalation_recipients") or []) if is_official_email(e)]


async def get_security_mute_ids() -> list:
    """pt.203 — employee ids who should NOT receive the screenshot / security
    (spike + repeat-offender) alert emails, even though they remain on the
    general oversight/CRM list. Managed via Email Settings."""
    s = await get_settings()
    return [str(x).strip() for x in (s.get("security_mute_ids") or []) if str(x).strip()]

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
        "channels": {"email": True, "whatsapp": False},
        "recipient_employee_ids": [],   # e.g. ["001"] → resolves email + WhatsApp
        "recipient_roles": [],          # e.g. ["chairman"] → all users of that role
        "whatsapp_recipients": [],      # manual phone override (authoritative when set)
        "description": "Daily one-glance recap (3 spotlight bullets + DTD KPI table).",
    },
    {
        "key": "weekly_radar",
        "label": "📊 Weekly Stock Radar",
        "enabled": True,
        "fire_time_uae": "09:00",
        "days_of_week": [0],  # Mondays only
        "recipients": ["javeed@nishkajewellery.com"],
        "channels": {"email": True, "whatsapp": False},
        "recipient_employee_ids": [],
        "recipient_roles": [],
        "whatsapp_recipients": [],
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
        "key": "hr_expiry_milestones",
        "label": "⏳ HR Expiry Milestone Alerts",
        "enabled": True,
        "fire_time_uae": "09:00",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],  # every day — the exact day matters
        "recipients": [],
        "channels": {"email": True, "whatsapp": False},
        "recipient_employee_ids": ["007"],
        "recipient_roles": ["hr"],
        "whatsapp_recipients": [],
        "description": "One e-mail per day, each milestone once: Visit Visa 14/7 days & day-of, Probation end 14/7 days, Passport 6 months, Emirates ID & Visa 60 days, just-expired items.",
    },
    {
        "key": "branch_doc_expiry",
        "label": "🏪 Store Licence Renewals",
        "enabled": True,
        "fire_time_uae": "09:00",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],
        "recipients": [],
        "channels": {"email": True, "whatsapp": True},
        "recipient_employee_ids": ["007"],
        "recipient_roles": ["hr"],
        "whatsapp_recipients": [],
        "description": "Each store's Trade licence, Ejari and labour card: 60 / 30 / 14 / 7 days before expiry, on the day, then weekly until renewed — to 007, HR and that store's directors (WhatsApp + e-mail + bell).",
    },
    {
        "key": "weekly_security_digest",
        "label": "🛡️ Weekly Security Digest",
        "enabled": True,
        "fire_time_uae": "09:00",
        "days_of_week": [0],  # Monday
        "recipients": [],
        "recipient_roles": ["hr"],  # + security alert list (admins / escalation recipients) always included
        "description": "Monday summary of blocked impersonation attempts, new-device sign-ins, force sign-outs and auto-locks.",
    },
    {
        "key": "monthly_security_report",
        "label": "🛡️ Monthly Security Report (PDF)",
        "enabled": True,
        "fire_time_uae": "09:00",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],
        "frequency": "monthly",
        "day_of_month": 1,
        "recipients": [],
        "recipient_roles": ["chairman", "coo"],
        "description": "Branded month-end security PDF for the Chairman and COO: blocked impersonation attempts, new devices, location flags, force sign-outs, auto-locks.",
    },
    {
        "key": "daily_signin_digest",
        "label": "🛡️ Daily Sign-in Digest",
        "enabled": True,
        "fire_time_uae": "08:00",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],
        "recipients": [],
        "channels": {"email": True, "whatsapp": False},
        "recipient_employee_ids": ["007"],
        "recipient_roles": [],
        "whatsapp_recipients": [],
        "description": "Every morning: yesterday's sign-ins (app + Admin Portal) by person, device, browser and location, plus failed password attempts — one e-mail instead of reading Sent Items.",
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
    {
        "key": "sales_report",
        "label": "📈 Daily Sales Report (PDF)",
        "enabled": False,
        "fire_time_uae": "08:30",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],
        "frequency": "weekly",       # 'weekly' → use days_of_week | 'monthly' → use day_of_month
        "day_of_month": 1,
        "recipients": [],
        "channels": {"email": True, "whatsapp": False},
        "recipient_employee_ids": [],
        "recipient_roles": [],
        "whatsapp_recipients": [],
        "description": "Yesterday's turnover/GP sales PDF. Whole-company for SuperAdmin/COO, branch-only for directors/managers. Email carries the PDF; WhatsApp sends a summary + secure download link.",
    },
    {
        "key": "sales_report_nudge",
        "label": "👀 Daily Sales Read Nudge (WhatsApp)",
        "enabled": False,
        "fire_time_uae": "19:00",
        "days_of_week": [0, 1, 2, 3, 4, 5, 6],
        "recipients": [],  # auto: today's Daily Sales WhatsApp recipients without a read receipt
        "channels": {"email": False, "whatsapp": True},
        "nudge_mode": "not_read",   # not_read → anyone without a blue ✓✓ | not_delivered → only those not even delivered
        "nudge_message": "Hi {first_name}, gentle reminder from Nishka One — today's Daily Sales report (for {report_date}) is waiting in your WhatsApp above. Please have a look when you get a moment. 🙏",
        "escalation_enabled": True,        # pt.270 / pt.502 — 21:00 ping to Javeed only with the still-unread names
        "escalation_time_uae": "21:00",
        "escalation_ids": ["007"],
        "description": "Evening WhatsApp reminder to every Daily Sales recipient whose report still shows no ✓✓ read receipt. One nudge per leader per day. At 21:00 Javeed gets the names of anyone STILL unread. Skips automatically (and says why on the delivery board) while e& Nexus is not yet sending delivered / read updates.",
    },
    {
        "key": "overstock_alerts",
        "label": "📦 Overstock Alerts (Monday WhatsApp)",
        "enabled": False,
        "fire_time_uae": "09:30",
        "days_of_week": [0],
        "recipients": [],  # auto: each active branch's Director (Masters → Branches) + all COOs (summary)
        "channels": {"email": False, "whatsapp": True},
        "window_days": 30,
        "top_n": 3,
        "threshold_gap": -5,
        "coo_summary": True,
        "description": "Every Monday each ACTIVE branch's Director (from Masters → Branches) gets the branch's 3 most overstocked categories — average stock above proposal over the last 30 days (weight GAP %). Branches with nothing beyond −5% get no message. Every COO receives one chain-wide summary.",
    },
    {
        "key": "template_drift_reminder",
        "label": "🔔 Six-Store WhatsApp Template Reminder (Monday)",
        "enabled": True,
        "fire_time_uae": "10:00",
        "days_of_week": [0],
        "recipients": [],  # auto: reminder_ids + everyone with the coo role
        "channels": {"email": True, "whatsapp": True},
        "reminder_ids": ["107"],
        "reminder_roles": ["coo"],
        "description": "Weekly nudge that the combined Walk-In WhatsApp template still covers fewer stores than are active (needs a new 16-variable template in ConnectPanels). Tells you whether the new template is missing, pending Meta approval, or approved and ready to adopt. Stops automatically the week it is adopted.",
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
        "escalation_recipients": [],
        "security_mute_ids": [],
        "allowed_email_domains": list(_CORE_EMAIL_DOMAINS),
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
    _set_allowed_domains_cache(settings.get("allowed_email_domains"))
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
                # Normalize the multi-channel recipient targeting fields.
                for _lk in ("recipient_employee_ids", "recipient_roles", "whatsapp_recipients", "publish_manager_ids"):
                    if _lk == "publish_manager_ids" and _lk not in merged:
                        continue
                    val = merged.get(_lk)
                    if isinstance(val, str):
                        val = [val]
                    merged[_lk] = [str(x).strip() for x in (val or [])
                                    if isinstance(x, (str, int)) and str(x).strip()]
                # Channels: keep a clean {email, whatsapp} bool dict.
                ch = merged.get("channels")
                if isinstance(ch, dict):
                    merged["channels"] = {
                        "email": bool(ch.get("email", True)),
                        "whatsapp": bool(ch.get("whatsapp", False)),
                    }
                out_list.append(merged)
            else:
                out_list.append(s)
        current["schedulers"] = out_list
    if "default_recipient" in patch:
        current["default_recipient"] = (patch.get("default_recipient") or "").strip()
    if "escalation_recipients" in patch:
        raw = patch.get("escalation_recipients") or []
        if isinstance(raw, str):
            raw = [raw]
        # pt.174 — keep ONLY official company-domain addresses.
        current["escalation_recipients"] = list(dict.fromkeys(
            e.strip().lower() for e in raw
            if isinstance(e, str) and is_official_email(e)
        ))
    if "security_mute_ids" in patch:
        raw = patch.get("security_mute_ids") or []
        if isinstance(raw, str):
            raw = [raw]
        current["security_mute_ids"] = list(dict.fromkeys(
            str(x).strip() for x in raw if str(x).strip()
        ))

    if "allowed_email_domains" in patch:
        raw = patch.get("allowed_email_domains") or []
        if isinstance(raw, str):
            raw = [raw]
        core = [d.lower() for d in _CORE_EMAIL_DOMAINS]
        cleaned = list(core)  # core domains are always present, never removable
        for d in raw:
            nd = _normalize_domain(d)
            if nd and _DOMAIN_RE.match(nd) and nd not in cleaned:
                cleaned.append(nd)
        current["allowed_email_domains"] = cleaned
        _set_allowed_domains_cache(cleaned)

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
                    subject: str, error: str = "", provider: str | None = None) -> None:
    """Persist a single send attempt for the Activity Log on the UI.
    Capped at 100 entries via a TTL collection-style trim."""
    try:
        await db.email_send_log.insert_one({
            "scheduler_key": scheduler_key,
            "status": status,                      # "ok" | "failed"
            "recipient": recipient,
            "subject": subject[:200] if subject else "",
            "error": (error or "")[:300],
            "provider": provider,                  # pt.471 — nexus / engati for WhatsApp rows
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


# ── Multi-channel recipient resolution (v213.119) ────────────────
import re as _re


BLOCKED_REPORT_PHONES = {"+971503674916"}  # pt.516 — owner: never send scheduled reports to this manual number


_NATIONALITY_CC = {"india": "91", "philippin": "63", "filipino": "63", "nepal": "977", "pakistan": "92", "bangladesh": "880", "sri lanka": "94", "egypt": "20"}


def cc_for_nationality(nationality):
    n = str(nationality or "").lower()
    return next((cc for k, cc in _NATIONALITY_CC.items() if k in n), None)


def normalize_phone_intl(raw, default_cc: str = "971", nationality=None):
    """Best-effort normalise a stored phone number to E.164-ish (+<cc><number>).

    Stored Nishka mobiles are messy (e.g. '564562916', '0505397202',
    '9739090916', '564562916.0'). This makes a UAE-aware best guess. The
    portal recipient picker surfaces the result so the user can override a
    wrong guess via the per-scheduler WhatsApp-numbers box.
    """
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if s.endswith(".0"):
        s = s[:-2]
    plus = s.startswith("+")
    digits = _re.sub(r"\D", "", s)
    if not digits:
        return None
    if plus:
        return "+" + digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith(default_cc) and len(digits) >= 11:
        return "+" + digits
    # UAE local with leading 0 (e.g. 0505397202)
    if digits.startswith("0") and len(digits) == 10:
        return "+" + default_cc + digits[1:]
    # UAE mobile without leading 0 (e.g. 564562916 → 9 digits, starts 5)
    if len(digits) == 9 and digits.startswith("5"):
        return "+" + default_cc + digits
    # already carries some country code
    if len(digits) >= 11:
        return "+" + digits
    # pt.519 — 10-digit home-country mobile saved without its code (e.g. Indian 9207592729) → code from nationality
    nat_cc = cc_for_nationality(nationality)
    if len(digits) == 10 and nat_cc:
        return "+" + nat_cc + digits
    # ambiguous → best-effort: prefix the default country code
    return "+" + default_cc + digits


def _pick_email(u: dict):
    # pt.174 — official (company-domain) email only; never personal.
    return official_email(u) or None


async def resolve_targets(cfg: dict) -> dict:
    """Resolve a scheduler config's recipient targeting into concrete
    email + phone lists.

    emails  = explicit `recipients` (raw) + work/personal email of every
              picked employee + every user holding a picked role.
    phones  = if `whatsapp_recipients` is non-empty it is AUTHORITATIVE
              (user-typed override); otherwise the normalised mobile of
              every picked employee + role member.
    """
    emails: list = []
    phones: list = []

    for e in (cfg.get("recipients") or []):
        if isinstance(e, str) and is_official_email(e):
            emails.append(e.strip().lower())

    eids = [str(x).strip() for x in (cfg.get("recipient_employee_ids") or []) if str(x).strip()]
    roles = [str(x).strip().lower() for x in (cfg.get("recipient_roles") or []) if str(x).strip()]

    resolved_phones: list = []
    if eids or roles:
        ors = []
        if eids:
            ors.append({"employee_id": {"$in": eids}})
        if roles:
            ors.append({"role": {"$in": roles}})
        proj = {"_id": 0, "employee_id": 1, "email": 1, "work_email": 1,
                "mobile_number": 1, "is_active": 1}
        async for u in db.users.find({"$or": ors}, proj):
            if u.get("is_active") is False:
                continue
            em = _pick_email(u)
            if em:
                emails.append(em)
            ph = normalize_phone_intl(u.get("mobile_number"))
            if ph:
                resolved_phones.append(ph)

    manual = [normalize_phone_intl(p) for p in (cfg.get("whatsapp_recipients") or [])]
    manual = [p for p in manual if p and p not in BLOCKED_REPORT_PHONES]
    # Manual override wins when present; else use resolved employee/role phones.
    phones = manual if manual else resolved_phones

    return {
        "emails": list(dict.fromkeys(emails)),
        "phones": list(dict.fromkeys(phones)),
    }
