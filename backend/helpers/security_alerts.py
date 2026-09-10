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
HOME_COUNTRY = "United Arab Emirates"
_GEO_UNKNOWN = {"", "Unknown", "Local"}
UAE = timezone(timedelta(hours=4))


def _fmt_uae(dt: Optional[datetime]) -> str:
    if not dt:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(UAE).strftime("%d/%m/%Y %H:%M")


async def impersonation_settings() -> dict:
    doc = await db.settings.find_one({"setting_type": "lockout"}, {"_id": 0, "config": 1})
    stored = (doc or {}).get("config") or {}
    cfg = dict(IMPERSONATION_DEFAULTS)
    for k in cfg:
        try:
            v = int(stored.get(k) or 0)
            if v > 0:
                cfg[k] = v
        except (TypeError, ValueError):
            pass
    cfg["impersonation_lock_enabled"] = bool(stored.get("impersonation_lock_enabled", True))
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


# ── Post-login checks: new device + location flags ───────────────────────
async def resolve_geo(ip: str) -> dict:
    """City/country for the sign-in IP (ip-api.com, 3s budget). Never raises."""
    try:
        from helpers.audit import resolve_ip_location
        g = await resolve_ip_location(ip or "")
        return {"city": g.get("city") or "", "country": g.get("country") or "", "region": g.get("region") or ""}
    except Exception:
        return {"city": "", "country": "", "region": ""}


async def post_login_checks(employee_id: str, session: dict, known_device: bool, has_history: bool) -> None:
    """Background task after the session row is written: resolve the location,
    flag outside-UAE / new-city sign-ins, and nudge the owner ONCE (in-app +
    WhatsApp) combining every flag of this login."""
    try:
        sid = session.get("sid")
        geo = await resolve_geo(session.get("ip") or "")
        flags = []
        if has_history and not known_device:
            flags.append("new_device")
        country, city = geo.get("country") or "", geo.get("city") or ""
        travelling = await is_travelling(employee_id)
        if travelling:
            flags.append("travel_ok")  # declared trip: location never raises a flag
        if not travelling and country and country not in _GEO_UNKNOWN and country != HOME_COUNTRY:
            flags.append("outside_uae")
        if not travelling and has_history and city and city not in _GEO_UNKNOWN and country not in _GEO_UNKNOWN:
            seen_city = await db.sessions.count_documents({"employee_id": employee_id, "sid": {"$ne": sid}, "geo.city": city}) > 0
            seen_any_geo = await db.sessions.count_documents({"employee_id": employee_id, "sid": {"$ne": sid}, "geo.city": {"$nin": ["", None, "Unknown", "Local"]}}) > 0
            if seen_any_geo and not seen_city:
                flags.append("new_city")
        recent = None
        if "outside_uae" in flags or "new_city" in flags:
            recent = await recent_travel(employee_id)  # window ended in the last 3 days → "recently travelling"
            if recent:
                flags.append("recent_travel")
        await db.sessions.update_one({"sid": sid}, {"$set": {"geo": geo, "geo_flags": [f for f in flags if f in ("outside_uae", "new_city")], "flags": flags, "travelling": travelling, "recent_travel": recent}})
        flags = [f for f in flags if f != "travel_ok"]
        if not flags:
            return
        session = {**session, "geo": geo, "recent_travel": recent}
        await _notify_owner_flags(employee_id, session, flags)
    except Exception as e:
        logger.warning(f"[security-alert] post-login checks failed: {e}")


async def is_travelling(employee_id: str) -> bool:
    """True when HR declared a travel window covering today (UAE date)."""
    today = datetime.now(UAE).strftime("%Y-%m-%d")
    return await db.travel_windows.count_documents({
        "employee_id": employee_id, "active": True, "from_date": {"$lte": today}, "to_date": {"$gte": today},
    }) > 0


RECENT_TRAVEL_DAYS = 3


async def recent_travel(employee_id: str) -> Optional[dict]:
    """The travel window that ended within the last RECENT_TRAVEL_DAYS (UAE), if any."""
    today = datetime.now(UAE).date()
    w = await db.travel_windows.find_one(
        {"employee_id": employee_id, "active": True,
         "to_date": {"$gte": (today - timedelta(days=RECENT_TRAVEL_DAYS)).isoformat(), "$lt": today.isoformat()}},
        {"_id": 0, "id": 1, "to_date": 1, "from_date": 1, "country": 1}, sort=[("to_date", -1)])
    return w or None


def _place(session: dict) -> str:
    g = session.get("geo") or {}
    bits = [b for b in (g.get("city"), g.get("country")) if b and b not in _GEO_UNKNOWN]
    return ", ".join(bits) if bits else "unknown location"


async def _notify_owner_flags(employee_id: str, session: dict, flags: list) -> None:
    from helpers.email_settings import normalize_phone_intl
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "mobile_number": 1})
    if not user:
        return
    when = _fmt_uae(session.get("created_at") if isinstance(session.get("created_at"), datetime) else datetime.now(timezone.utc))
    device = session.get("device_label") or "an unknown device"
    ip = session.get("ip") or "unknown IP"
    place = _place(session)
    first = (user.get("name") or "").split(" ")[0].title() or "Hi"
    reasons = []
    if "new_device" in flags:
        reasons.append("a NEW device")
    if "outside_uae" in flags:
        reasons.append(f"OUTSIDE the UAE ({place})")
    elif "new_city" in flags:
        reasons.append(f"a new location ({place})")
    why = " and ".join(reasons)
    title = "New device signed in to your account" if flags == ["new_device"] else ("Sign-in from outside the UAE" if "outside_uae" in flags else "Sign-in from a new location")
    text = (f"Nishka One security: Hi {first}, your account ({employee_id}) just signed in from {why} — "
            f"{device} · {ip} · {when} GST. If this was you, no action needed. "
            f"If not: open Profile → Active Sessions in the app, tap Sign out on that device, then change your password or contact HR.")
    # A traveller signing in repeatedly from the same foreign city gets ONE nudge per 24h.
    deduped = False
    if "new_device" not in flags:
        day_ago = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        deduped = await db.security_events.count_documents({
            "type": "geo_login", "employee_id": employee_id, "at": {"$gte": day_ago},
            "geo.city": (session.get("geo") or {}).get("city", ""), "whatsapp": {"$nin": ["deduped"]},
        }) > 0
    if deduped:
        wa = "deduped"
    else:
        await create_notification(
            title=title,
            message=f"{device} · {place} · {ip} · {when} GST. Not you? Profile → Active Sessions → Sign out, then change your password.",
            notification_type="security_new_device" if "new_device" in flags else "security_geo_login",
            recipient_employee_id=employee_id,
            reference_type="session", reference_id=session.get("sid"),
        )
        phone = normalize_phone_intl(user.get("mobile_number"))
        result = await _whatsapp(phone, text) if phone else {"success": False, "error": "no mobile number"}
        wa = "sent" if result.get("success") else ("suppressed" if result.get("suppressed") else f"failed: {result.get('error','')}")
    base = {
        "employee_id": employee_id, "name": user.get("name"), "sid": session.get("sid"),
        "device_label": device, "platform": session.get("platform"), "ip": session.get("ip"), "via": session.get("via"),
        "geo": session.get("geo") or {}, "flags": flags, "whatsapp": wa, "at": datetime.now(timezone.utc).isoformat(),
        "recent_travel": session.get("recent_travel"),
    }
    if "new_device" in flags:
        await db.security_events.insert_one({"type": "new_device_login", **base})
    geo_flags = [f for f in flags if f in ("outside_uae", "new_city")]
    if geo_flags:
        await db.security_events.insert_one({"type": "geo_login", "geo_flags": geo_flags, **base})


async def notify_new_device(employee_id: str, session: dict) -> None:
    """Back-compat wrapper (device-only nudge)."""
    await _notify_owner_flags(employee_id, session, ["new_device"])


# ── Impersonation streak → temporary lock ─────────────────────────────────
async def check_impersonation_streak(actor: dict) -> Optional[dict]:
    """Called after a blocked identity attempt has been logged. Returns the lock
    doc when this call locked the account, else None."""
    from helpers.session_auth import actor_rank
    cfg = await impersonation_settings()
    eid = actor.get("employee_id")
    if not eid or actor_rank(actor) >= 1000 or not cfg.get("impersonation_lock_enabled", True):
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


# ── Travel window ending today → nudge HR + the person who marked it ─────
TRAVEL_NUDGE_LOG = "travel_nudge_fire_log"


def _dmy(iso: str) -> str:
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")  # date-fmt-ok
    except Exception:
        return iso or "—"


async def travel_windows_ending(day: Optional[str] = None) -> list:
    day = day or datetime.now(UAE).strftime("%Y-%m-%d")
    return await db.travel_windows.find({"active": True, "to_date": day}, {"_id": 0}).sort("name", 1).to_list(200)


async def fire_travel_ending_nudges(force: bool = False, dry_run: bool = False) -> dict:
    """Once per UAE day (09:00 via scheduler): for every travel window whose
    to_date is today, notify HR/admins + the creator in-app and WhatsApp HR so a
    still-abroad sign-in tomorrow is reviewed (or the window extended) — not missed."""
    from helpers.fire_claim import claim_fire, record_fire_result
    today = datetime.now(UAE).strftime("%Y-%m-%d")
    rows = await travel_windows_ending(today)
    out = {"day": today, "ending": len(rows), "notified": [], "whatsapp": None, "skipped": None, "dry_run": dry_run}
    if not rows:
        out["skipped"] = "no travel windows end today"
        return out
    if dry_run:
        out["people"] = [{"employee_id": r["employee_id"], "name": r.get("name"), "country": r.get("country")} for r in rows]
        return out
    if not force and not await claim_fire(TRAVEL_NUDGE_LOG, "day", today):
        out["skipped"] = "already sent today"
        return out
    ids, phones, _ = await _hr_targets()
    lines = []
    for r in rows:
        who = f"{r.get('name') or r['employee_id']} ({r['employee_id']})"
        where = f" · {r['country']}" if r.get("country") else ""
        lines.append(f"{who}{where} — travelling {_dmy(r['from_date'])} → {_dmy(r['to_date'])}")
        recips = set(ids) | ({r["created_by"]} if r.get("created_by") else set())
        msg = (f"{who}'s declared travel{where} ends today ({_dmy(r['to_date'])}). From tomorrow, sign-ins from abroad will be "
               f"flagged again. Still travelling? Security Log → Travel whitelist → Extend 7 days.")
        for hid in recips:
            await create_notification(title="Travel window ends today", message=msg, notification_type="security_travel_ending",
                                      recipient_employee_id=hid, reference_type="travel", reference_id=r.get("id"))
        out["notified"].append({"employee_id": r["employee_id"], "name": r.get("name"), "recipients": sorted(recips)})
    wa_text = ("Nishka One security: travel window ends today for " + "; ".join(lines) +
               ". Foreign sign-ins flag again from tomorrow — extend in Security Log → Travel whitelist if still abroad.")
    wa = []
    for ph in phones:
        res = await _whatsapp(ph, wa_text)
        wa.append({"phone": ph, "status": "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])})
    out["whatsapp"] = wa
    await record_fire_result(TRAVEL_NUDGE_LOG, "day", today, sorted(ids), True)
    await db.security_events.insert_one({"type": "travel_ending_nudge", "day": today, "windows": [r["id"] for r in rows],
                                         "notified_hr": ids, "at": datetime.now(timezone.utc).isoformat()})
    return out
