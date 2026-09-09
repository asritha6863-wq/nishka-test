"""Security alerting on top of the session gate.

  • notify_new_device()        — WhatsApp + in-app nudge to the account owner the
                                 first time their account signs in from a device
                                 (device id / label) never seen before.
  • check_impersonation_streak() — after every blocked identity attempt: ≥N in the
                                 last window → temporary lock (locked_until), sign
                                 out everywhere, audit row, HR notified.
SAFETY_MODE pods suppress the outbound WhatsApp/email but still write the
in-app notification + audit rows, so the behaviour is fully testable in preview.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from database import db
from helpers.audit import log_audit
from helpers.notifications import create_notification

logger = logging.getLogger(__name__)

IMPERSONATION_DEFAULTS = {"impersonation_max_attempts": 10, "impersonation_window_minutes": 60, "impersonation_lock_minutes": 30}
UAE = timezone(timedelta(hours=4))


def _fmt_uae(dt: Optional[datetime]) -> str:
    if not dt:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(UAE).strftime("%d/%m/%Y %H:%M")


async def impersonation_settings() -> dict:
    doc = await db.settings.find_one({"setting_type": "lockout"}, {"_id": 0, "config": 1})
    cfg = dict(IMPERSONATION_DEFAULTS)
    for k in cfg:
        try:
            v = int(((doc or {}).get("config") or {}).get(k) or 0)
            if v > 0:
                cfg[k] = v
        except (TypeError, ValueError):
            pass
    return cfg


async def _hr_targets() -> tuple:
    """HR + admins: (employee_ids, phones, emails)."""
    from helpers.email_settings import normalize_phone_intl, official_email
    ids, phones, emails = [], [], []
    async for u in db.users.find({"$or": [{"role": {"$in": ["hr", "superadmin"]}}, {"is_admin": True}], "is_active": {"$ne": False}},
                                 {"_id": 0, "employee_id": 1, "mobile_number": 1, "work_email": 1, "email": 1}):
        ids.append(u["employee_id"])
        ph = normalize_phone_intl(u.get("mobile_number"))
        if ph:
            phones.append(ph)
        em = official_email(u)
        if em:
            emails.append(em)
    return ids, sorted(set(phones)), sorted(set(emails))


async def _whatsapp(phone: str, text: str) -> dict:
    try:
        from routes.whatsapp_service import send_whatsapp_text
        return await send_whatsapp_text(phone, text)
    except Exception as e:
        logger.warning(f"[security-alert] whatsapp failed: {e}")
        return {"success": False, "error": str(e)}


# ── New device sign-in ────────────────────────────────────────────────────
async def notify_new_device(employee_id: str, session: dict) -> None:
    """Runs as a background task right after the session row is written."""
    try:
        from helpers.email_settings import normalize_phone_intl
        user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "mobile_number": 1})
        if not user:
            return
        when = _fmt_uae(session.get("created_at") if isinstance(session.get("created_at"), datetime) else datetime.now(timezone.utc))
        device = session.get("device_label") or "an unknown device"
        ip = session.get("ip") or "unknown IP"
        first = (user.get("name") or "").split(" ")[0].title() or "Hi"
        text = (f"Nishka One security: Hi {first}, your account ({employee_id}) just signed in from a NEW device — "
                f"{device} · {ip} · {when} GST. If this was you, no action needed. "
                f"If not: open Profile → Active Sessions in the app, tap Sign out on that device, then change your password or contact HR.")
        await create_notification(
            title="New device signed in to your account",
            message=f"{device} · {ip} · {when} GST. Not you? Profile → Active Sessions → Sign out, then change your password.",
            notification_type="security_new_device",
            recipient_employee_id=employee_id,
            reference_type="session", reference_id=session.get("sid"),
        )
        phone = normalize_phone_intl(user.get("mobile_number"))
        result = await _whatsapp(phone, text) if phone else {"success": False, "error": "no mobile number"}
        await db.security_events.insert_one({
            "type": "new_device_login", "employee_id": employee_id, "name": user.get("name"),
            "sid": session.get("sid"), "device_label": device, "platform": session.get("platform"),
            "ip": session.get("ip"), "via": session.get("via"),
            "whatsapp": "sent" if result.get("success") else ("suppressed" if result.get("suppressed") else f"failed: {result.get('error','')}"),
            "at": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        logger.warning(f"[security-alert] new-device notify failed: {e}")


# ── Impersonation streak → temporary lock ─────────────────────────────────
async def check_impersonation_streak(actor: dict) -> Optional[dict]:
    """Called after a blocked identity attempt has been logged. Returns the lock
    doc when this call locked the account, else None."""
    from helpers.session_auth import actor_rank
    cfg = await impersonation_settings()
    eid = actor.get("employee_id")
    if not eid or actor_rank(actor) >= 1000:
        return None  # never auto-lock SuperAdmin-equivalents (their mismatches are logged, not punished)
    now = datetime.now(timezone.utc)
    since = (now - timedelta(minutes=cfg["impersonation_window_minutes"])).isoformat()
    n = await db.security_events.count_documents({"type": "identity_mismatch", "employee_id": eid, "at": {"$gte": since}})
    if n < cfg["impersonation_max_attempts"]:
        return None
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "locked_until": 1, "name": 1, "role": 1})
    lu = (user or {}).get("locked_until")
    if isinstance(lu, datetime) and (lu if lu.tzinfo else lu.replace(tzinfo=timezone.utc)) > now:
        return None  # already locked
    until = now + timedelta(minutes=cfg["impersonation_lock_minutes"])
    await db.users.update_one({"employee_id": eid}, {"$set": {
        "locked_until": until, "lock_reason": "impersonation_streak", "locked_at": now, "lock_attempt_count": n,
    }})
    from helpers.session_auth import bump_session_epoch
    await bump_session_epoch(eid)
    await log_audit(employee_id=eid, action="account_locked",
                    details=f"Auto-locked for {cfg['impersonation_lock_minutes']} min — {n} blocked impersonation attempts in {cfg['impersonation_window_minutes']} min (until {_fmt_uae(until)} GST)")
    lock = {"employee_id": eid, "name": (user or {}).get("name", ""), "role": (user or {}).get("role", ""), "attempts": n, "locked_until": until}
    asyncio.create_task(_notify_hr_lock(lock, cfg))
    return lock


async def _notify_hr_lock(lock: dict, cfg: dict) -> None:
    try:
        ids, phones, emails = await _hr_targets()
        who = f"{lock.get('name') or 'Unknown'} ({lock['employee_id']}{', ' + lock['role'] if lock.get('role') else ''})"
        until = _fmt_uae(lock["locked_until"])
        title = "Account auto-locked — impersonation attempts"
        msg = (f"{who} made {lock['attempts']} blocked attempts to act as other users in the last "
               f"{cfg['impersonation_window_minutes']} min. Account locked until {until} GST and signed out everywhere. "
               f"Review Security Log → Blocked Attempts; unlock early from Password Management if legitimate.")
        for hid in ids:
            await create_notification(title=title, message=msg, notification_type="security_auto_lock",
                                      recipient_employee_id=hid, reference_type="user", reference_id=lock["employee_id"])
        wa = f"Nishka One security: {title}. {msg}"
        for ph in phones:
            await _whatsapp(ph, wa)
        if emails:
            try:
                from routes.email_service import send_email
                html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937'><h2 style='color:#B91C1C;margin:0 0 8px'>🔒 {title}</h2>"
                        f"<p>{msg}</p><p style='color:#6B7280;font-size:12px'>Auto-generated by Nishka One session security.</p></div>")
                await send_email(emails, f"[Nishka One Security] Auto-lock: {who}", html)
            except Exception as e:
                logger.warning(f"[security-alert] lock email failed: {e}")
        await db.security_events.insert_one({
            "type": "auto_lock", "employee_id": lock["employee_id"], "name": lock.get("name"), "role": lock.get("role"),
            "attempts": lock["attempts"], "locked_until": lock["locked_until"].isoformat(),
            "notified_hr": ids, "at": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        logger.warning(f"[security-alert] HR lock notify failed: {e}")


def lock_remaining(user: Optional[dict]) -> Optional[datetime]:
    """Returns the lock expiry when the user is currently auto-locked, else None."""
    lu = (user or {}).get("locked_until")
    if not isinstance(lu, datetime):
        return None
    if lu.tzinfo is None:
        lu = lu.replace(tzinfo=timezone.utc)
    return lu if lu > datetime.now(timezone.utc) else None


def lock_message(until: datetime) -> str:
    return (f"Account temporarily locked for security review until {_fmt_uae(until)} GST "
            f"(repeated attempts to act as another user). HR has been notified — contact them to unlock earlier.")
