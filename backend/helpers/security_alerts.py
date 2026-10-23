"""Security alerting on top of the session gate.

  • send_login_email()         — pt.253: EVERY successful sign-in (app + portal)
                                 e-mails the owner (official mail, else personal)
                                 with when / where / device / browser / channel and
                                 any flags (new device, outside UAE, new city).
  • notify_failed_login()      — wrong-password attempts e-mail the owner too
                                 (max one mail per account per 15 min).
  • post_login_checks()        — resolves location, flags new device / geo,
                                 in-app nudge + security event (no WhatsApp to the
                                 owner any more).
  • check_impersonation_streak() — after every blocked identity attempt: ≥N in the
                                 last window → temporary lock (locked_until), sign
                                 out everywhere, audit row, HR notified.
SAFETY_MODE pods suppress the outbound WhatsApp/email but still write the
in-app notification + audit rows, so the behaviour is fully testable in preview.
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from database import db
from helpers.audit import log_audit
from helpers.notifications import create_notification

logger = logging.getLogger(__name__)

IMPERSONATION_DEFAULTS = {"impersonation_max_attempts": 10, "impersonation_window_minutes": 60, "impersonation_lock_minutes": 30}
# pt.281 — the preview/test pod (SAFETY_MODE) shares the production database. Its
# automated browser logins come from a cloud egress IP (34.7.x.x → "Groningen,
# Netherlands") and were landing in the LIVE Location-flags / New-device lists and
# nudging real owners ("Sign-in from outside the UAE"). Test-pod sign-in flags now go
# to a side collection and never nudge the account owner.
_SAFETY_MODE = os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")
LOGIN_EVENTS_COL = "security_events_preview" if _SAFETY_MODE else "security_events"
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
    async for u in db.users.find({"$or": [{"role": {"$in": ["hr", "superadmin"]}}, {"is_admin": True}], "is_active": {"$ne": False}, "is_test_account": {"$ne": True}},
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
        session = {**session, "geo": geo, "recent_travel": recent}
        # pt.253 — EVERY successful sign-in (app + portal) emails the owner; the
        # re-session after a password change is not a new sign-in.
        if session.get("via") != "password-change":
            email_status = await send_login_email(employee_id, session, flags)
        else:
            email_status = {"status": "skipped", "reason": "password-change"}
        if not flags:
            return
        await _notify_owner_flags(employee_id, session, flags, email_status)
    except Exception as e:
        logger.warning(f"[security-alert] post-login checks failed: {e}")


# ── pt.253 — Login alert e-mails (replace the owner WhatsApp nudge) ────────
# pt.264 — obvious provider typos bounce back into the Nishka One mailbox
# (e.g. "@gamil.com"); never send to them and tell HR instead.
EMAIL_TYPO_DOMAINS = {
    "gamil.com": "gmail.com", "gmial.com": "gmail.com", "gmal.com": "gmail.com", "gmaill.com": "gmail.com",
    "gnail.com": "gmail.com", "gimail.com": "gmail.com", "gmail.co": "gmail.com", "gmail.cm": "gmail.com",
    "hotmal.com": "hotmail.com", "hotmial.com": "hotmail.com", "hotmail.co": "hotmail.com",
    "yaho.com": "yahoo.com", "yahooo.com": "yahoo.com", "yahoo.co": "yahoo.com",
    "outlok.com": "outlook.com", "outloook.com": "outlook.com", "iclod.com": "icloud.com",
}


def email_typo_suggestion(addr: str) -> str:
    """'gmail.com' when the domain is a known typo of it, else ''."""
    dom = (addr or "").strip().lower().rsplit("@", 1)[-1] if "@" in (addr or "") else ""
    return EMAIL_TYPO_DOMAINS.get(dom, "")


def login_alert_email(user: dict) -> tuple:
    """(address, kind): official company mail first, else personal. ('', '') when
    none — or ('', 'typo:<address>') when the only address is an obvious typo."""
    from helpers.email_settings import official_email
    off = official_email(user or {})
    if off and not email_typo_suggestion(off):
        return off, "official"
    typo = ""
    for k in ("personal_email", "email"):
        v = ((user or {}).get(k) or "").strip().lower()
        if "@" in v:
            if email_typo_suggestion(v):
                typo = typo or v
                continue
            return v, "personal"
    return "", (f"typo:{typo}" if typo else "")


def _channel(session: dict) -> str:
    label = (session.get("device_label") or "")
    plat = (session.get("platform") or "").lower()
    if label.startswith("Admin Portal"):
        return "Admin Portal (web)"
    if plat in ("ios", "android"):
        return "Nishka One app"
    if plat == "web":
        return "Nishka One web app"
    return "Nishka One"


def _browser(session: dict) -> str:
    """'Chrome 153 on Windows' from the User-Agent; falls back to the device label."""
    import re
    ua = session.get("user_agent") or ""
    low = ua.lower()
    if not ua or "okhttp" in low or "cfnetwork" in low or "darwin" in low:
        return session.get("device_label") or "—"
    name, ver = "Browser", ""
    for key, nm in (("edg/", "Edge"), ("opr/", "Opera"), ("chrome/", "Chrome"), ("firefox/", "Firefox"), ("version/", "Safari")):
        m = re.search(re.escape(key) + r"(\d+)", low)
        if m:
            name, ver = nm, m.group(1)
            break
    osn = "Windows" if "windows" in low else "macOS" if "mac os" in low else "Android" if "android" in low else "iPhone" if "iphone" in low else "iPad" if "ipad" in low else "Linux" if "linux" in low else ""
    return f"{name}{' ' + ver if ver else ''}{' on ' + osn if osn else ''}"


_FLAG_LABEL = {"new_device": ("New device", "#B45309", "#FEF3C7"), "outside_uae": ("Outside the UAE", "#B91C1C", "#FEE2E2"),
               "new_city": ("New location", "#075985", "#E0F2FE"), "recent_travel": ("Recently travelling", "#0F766E", "#F0FDFA")}


def _login_email_html(kind: str, first: str, employee_id: str, rows: list, flags: list, note: str, not_me_url: str = "") -> str:
    badge = "".join(f"<span style='display:inline-block;background:{bg};color:{fg};border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700;margin:0 6px 6px 0'>{lbl}</span>"
                    for f in flags for lbl, fg, bg in [_FLAG_LABEL.get(f, (f, "#374151", "#F3F4F6"))])
    head_col = "#B91C1C" if kind == "failed" else ("#B45309" if flags else "#0F766E")
    heading = "Failed sign-in attempt on your account" if kind == "failed" else ("Sign-in to your account — please review" if flags else "You signed in to Nishka One")
    trs = "".join(f"<tr><td style='padding:6px 10px;color:#6B7280;font-size:13px;white-space:nowrap'>{k}</td><td style='padding:6px 10px;color:#111827;font-size:13px;font-weight:600'>{v}</td></tr>" for k, v in rows)
    # pt.408 — one-tap "This wasn't me": signs out every device, requires an unlock code + a new password
    not_me = (f"<div style='margin:16px 0 4px'><a href='{not_me_url}' style='display:inline-block;background:#B91C1C;color:#fff;text-decoration:none;font-weight:700;font-size:14px;padding:11px 18px;border-radius:999px'>This wasn't me — sign out all devices</a>"
              f"<div style='color:#6B7280;font-size:11.5px;margin-top:6px'>One tap · every device is signed out · you then unlock with a code sent to your own WhatsApp / e-mail and set a new password · HR / IT are told. Link valid 72 hours.</div></div>") if not_me_url else ""
    return (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:560px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
            f"<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · SECURITY</div>"
            f"<div style='padding:18px'>"
            f"<h2 style='margin:0 0 6px;color:{head_col};font-size:18px'>{heading}</h2>"
            f"<p style='margin:0 0 12px;color:#374151;font-size:14px'>Hi {first}, {note}</p>"
            f"{('<div style=' + chr(39) + 'margin-bottom:10px' + chr(39) + '>' + badge + '</div>') if badge else ''}"
            f"<table style='border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:8px'>{trs}</table>"
            f"<p style='margin:14px 0 0;color:#374151;font-size:13px'><b>Was this you?</b> No action needed.<br>"
            f"<b>Not you?</b> {'Tap the red button below — or open' if not_me_url else 'Open'} the app → Profile → <b>Active Sessions</b> → Sign out that device, change your password, and tell HR immediately.</p>"
            f"{not_me}"
            f"<p style='margin:14px 0 0;color:#9CA3AF;font-size:11px'>Account {employee_id} · Times are UAE (GST). Sent automatically by Nishka One — replies are not monitored.</p>"
            f"</div></div>")


async def send_login_email(employee_id: str, session: dict, flags: list, kind: str = "success", attempt_info: Optional[dict] = None) -> dict:
    """E-mail the account owner about a sign-in (or a failed attempt). Official
    address first, else personal. Never raises; returns {status, to, kind}."""
    try:
        from routes.email_service import send_email
        user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "work_email": 1, "email": 1, "personal_email": 1,
                                                                        "branch_id": 1, "branch": 1, "department": 1, "designation": 1})
        if not user:
            return {"status": "no user"}
        to, addr_kind = login_alert_email(user)
        first = (user.get("name") or "").split(" ")[0].title() or "there"
        when = _fmt_uae(session.get("created_at") if isinstance(session.get("created_at"), datetime) else datetime.now(timezone.utc))
        place = _place(session)
        # pt.264 — WHO and WHICH STORE, in the subject and the body (the mailbox
        # that collects these could not tell one sign-in from another).
        who_name = (user.get("name") or employee_id).strip()
        store = (user.get("branch_id") or user.get("branch") or "").strip() or "—"
        who_line = f"{who_name} ({employee_id})"
        role_bits = " · ".join(x for x in ((user.get("designation") or "").strip(), (user.get("department") or "").strip()) if x)
        rows = [("Who", f"{who_name} · ID {employee_id}"), ("Store / branch", store + (f" · {role_bits}" if role_bits else "")),
                ("When", f"{when} GST"), ("Where", f"{place} · IP {session.get('ip') or 'unknown'}"),
                ("Device", session.get("device_label") or "Unknown device"), ("Browser / app", _browser(session)),
                ("Channel", _channel(session))]
        if kind == "failed":
            n = (attempt_info or {}).get("attempts") or 1
            rows.insert(0, ("Attempts", f"{n} failed in the last hour" + (f" · {attempt_info.get('remaining')} left before temporary lock" if (attempt_info or {}).get("remaining") is not None else "")))
            note = "someone entered a wrong password for your Nishka One account. If this was you, simply try again."
            subject = f"[Nishka One] Failed sign-in · {who_line} · {store} · {place} · {when}"
        else:
            if session.get("via") and session.get("via") != "password":
                rows.append(("Method", str(session.get("via")).replace("-", " ").title()))
            rt = session.get("recent_travel") or {}
            if rt:
                rows.append(("Travel", f"declared travel{(' · ' + rt['country']) if rt.get('country') else ''} ended {rt.get('to_date', '')[8:10]}/{rt.get('to_date', '')[5:7]}"))
            note = "your Nishka One account just signed in. Here are the details:"
            flag_txt = " · ".join(_FLAG_LABEL[f][0] for f in flags if f in _FLAG_LABEL)
            subject = f"[Nishka One] {('⚠ ' + flag_txt + ' — ') if flag_txt else ''}Sign-in · {who_line} · {store} · {_browser(session)} · {place} · {when}"
        if not to:
            if addr_kind.startswith("typo:"):
                bad = addr_kind[5:]
                status = {"status": f"invalid email domain — {bad} (did you mean @{email_typo_suggestion(bad)}?)", "to": bad, "kind": "typo"}
                logger.warning(f"[security-alert] login e-mail for {employee_id} skipped: {bad} looks like a typo")
            else:
                status = {"status": "no email", "to": "", "kind": ""}
        else:
            not_me_url = ""
            if kind == "success" and session.get("sid"):
                try:
                    from routes.not_me import create_not_me_link
                    not_me_url = await create_not_me_link(employee_id, session)
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"[security-alert] not-me link failed: {e}")
            html = _login_email_html(kind, first, employee_id, rows, flags if kind != "failed" else [], note, not_me_url)
            res = await send_email([to], subject, html)
            status = {"status": "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:120]),
                      "to": to, "kind": addr_kind}
        status["at"] = datetime.now(timezone.utc).isoformat()
        if kind == "success" and session.get("sid"):
            await db.sessions.update_one({"sid": session["sid"]}, {"$set": {"login_email": status}})
        return status
    except Exception as e:
        logger.warning(f"[security-alert] login email failed: {e}")
        return {"status": f"failed: {e}"[:120]}


FAILED_LOGIN_EMAIL_COOLDOWN_MIN = 15


async def notify_failed_login(employee_id: str, client: dict, ip: str, attempts: int, remaining: int) -> None:
    """Background: e-mail the owner about a wrong-password attempt — at most one
    mail per account per FAILED_LOGIN_EMAIL_COOLDOWN_MIN (brute force never floods)."""
    try:
        since = (datetime.now(timezone.utc) - timedelta(minutes=FAILED_LOGIN_EMAIL_COOLDOWN_MIN)).isoformat()
        if await db.security_events.count_documents({"type": "failed_login_alert", "employee_id": employee_id, "at": {"$gte": since}, "email.status": {"$nin": ["cooldown"]}}):
            status = {"status": "cooldown"}
        else:
            session = {**client, "ip": ip, "created_at": datetime.now(timezone.utc), "geo": await resolve_geo(ip)}
            status = await send_login_email(employee_id, session, [], kind="failed", attempt_info={"attempts": attempts, "remaining": max(remaining, 0)})
        await db.security_events.insert_one({"type": "failed_login_alert", "employee_id": employee_id, "ip": ip, "device_label": client.get("device_label"),
                                             "platform": client.get("platform"), "attempts": attempts, "email": status, "at": datetime.now(timezone.utc).isoformat()})
    except Exception as e:
        logger.warning(f"[security-alert] failed-login alert failed: {e}")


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


async def _notify_owner_flags(employee_id: str, session: dict, flags: list, email_status: Optional[dict] = None) -> None:
    """In-app nudge + security event for a flagged sign-in. pt.253: the owner is
    told by E-MAIL (send_login_email, already sent for every login) — no WhatsApp."""
    user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1})
    if not user:
        return
    when = _fmt_uae(session.get("created_at") if isinstance(session.get("created_at"), datetime) else datetime.now(timezone.utc))
    device = session.get("device_label") or "an unknown device"
    ip = session.get("ip") or "unknown IP"
    place = _place(session)
    title = "New device signed in to your account" if flags == ["new_device"] else ("Sign-in from outside the UAE" if "outside_uae" in flags else "Sign-in from a new location")
    # A traveller signing in repeatedly from the same foreign city gets ONE in-app nudge per 24h.
    deduped = False
    if "new_device" not in flags:
        day_ago = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        deduped = await db[LOGIN_EVENTS_COL].count_documents({
            "type": "geo_login", "employee_id": employee_id, "at": {"$gte": day_ago},
            "geo.city": (session.get("geo") or {}).get("city", ""), "in_app": {"$nin": ["deduped"]},
        }) > 0
    if _SAFETY_MODE:
        deduped = True  # test-pod sign-ins never nudge the real account owner
    if not deduped:
        await create_notification(
            title=title,
            message=f"{device} · {place} · {ip} · {when} GST. Not you? Profile → Active Sessions → Sign out, then change your password.",
            notification_type="security_new_device" if "new_device" in flags else "security_geo_login",
            recipient_employee_id=employee_id,
            reference_type="session", reference_id=session.get("sid"),
        )
    es = email_status or {}
    base = {
        "employee_id": employee_id, "name": user.get("name"), "sid": session.get("sid"),
        "device_label": device, "platform": session.get("platform"), "ip": session.get("ip"), "via": session.get("via"),
        "geo": session.get("geo") or {}, "flags": flags, "at": datetime.now(timezone.utc).isoformat(),
        "email": es.get("status") or "—", "email_to": es.get("to") or "", "email_kind": es.get("kind") or "",
        "whatsapp": "email", "in_app": "deduped" if deduped else "sent",
        "recent_travel": session.get("recent_travel"),
    }
    if _SAFETY_MODE:
        base["env"] = "preview"
    if "new_device" in flags:
        await db[LOGIN_EVENTS_COL].insert_one({"type": "new_device_login", **base})
    geo_flags = [f for f in flags if f in ("outside_uae", "new_city")]
    if geo_flags:
        await db[LOGIN_EVENTS_COL].insert_one({"type": "geo_login", "geo_flags": geo_flags, **base})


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
        "locked_until": until, "lock_reason": "impersonation_streak", "locked_at": now, "lock_attempt_count": n, "lock_reminded_at": None,
    }})
    from helpers.session_auth import bump_session_epoch
    await bump_session_epoch(eid)
    await log_audit(employee_id=eid, action="account_locked",
                    details=f"Auto-locked for {cfg['impersonation_lock_minutes']} min — {n} blocked impersonation attempts in {cfg['impersonation_window_minutes']} min (until {_fmt_uae(until)} GST)")
    lock = {"employee_id": eid, "name": (user or {}).get("name", ""), "role": (user or {}).get("role", ""), "attempts": n, "locked_until": until}
    asyncio.create_task(_notify_hr_lock(lock, cfg))
    asyncio.create_task(notify_locked_person(eid, until, "impersonation_streak", minutes=cfg["impersonation_lock_minutes"]))  # pt.257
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


def lock_message(until: datetime, reason: Optional[str] = None) -> str:
    if reason == "manual" or (isinstance(until, datetime) and (until.replace(tzinfo=until.tzinfo or timezone.utc) - datetime.now(timezone.utc)).days > 365):
        return ("Account locked for security review by HR / administration. "
                "Please contact HR to have it unlocked.")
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
    ids, phones, emails = await _hr_targets()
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
    # pt.253 — e-mail HR/admins + each window's creator as well (official mail, else personal)
    mail_to = set(emails)
    for r in rows:
        if r.get("created_by"):
            cu = await db.users.find_one({"employee_id": r["created_by"]}, {"_id": 0, "work_email": 1, "email": 1, "personal_email": 1})
            addr, _k = login_alert_email(cu or {})
            if addr:
                mail_to.add(addr)
    if mail_to:
        try:
            from routes.email_service import send_email
            items = "".join(f"<li style='margin:4px 0'>{ln}</li>" for ln in lines)
            html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937;max-width:560px'><h2 style='color:#B45309;margin:0 0 8px'>Travel window ends today</h2>"
                    f"<p>The declared travel below ends today. From tomorrow, sign-ins from abroad will be flagged again.</p><ul>{items}</ul>"
                    f"<p>Still travelling? Admin Portal → Security Log → <b>Travel whitelist</b> → <b>Extend 7 days</b>.</p>"
                    f"<p style='color:#6B7280;font-size:12px'>Auto-generated by Nishka One session security.</p></div>")
            res = await send_email(sorted(mail_to), f"[Nishka One Security] Travel window ends today — {len(rows)} traveller{'s' if len(rows) != 1 else ''}", html)
            out["email"] = {"to": sorted(mail_to), "status": "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])}
        except Exception as e:
            out["email"] = {"to": sorted(mail_to), "status": f"failed: {e}"[:80]}
    await record_fire_result(TRAVEL_NUDGE_LOG, "day", today, sorted(ids), True)
    await db.security_events.insert_one({"type": "travel_ending_nudge", "day": today, "windows": [r["id"] for r in rows],
                                         "notified_hr": ids, "at": datetime.now(timezone.utc).isoformat()})
    return out


# ── pt.257 — Lock follow-up: tell the locked person; remind HR after 24h ─────
async def hr_contacts() -> list:
    """HR people (else admins) with name / official e-mail / mobile for 'whom to contact'."""
    proj = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "work_email": 1, "email": 1, "personal_email": 1, "mobile_number": 1}
    rows = await db.users.find({"role": {"$regex": "^hr$", "$options": "i"}, "is_active": {"$ne": False}}, proj).to_list(10)
    if not rows:
        rows = await db.users.find({"is_admin": True, "is_active": {"$ne": False}}, proj).to_list(5)
    from helpers.email_settings import official_email, normalize_phone_intl
    out = []
    for u in rows:
        out.append({"name": u.get("name") or u["employee_id"], "employee_id": u["employee_id"], "email": official_email(u) or "",
                    "phone": normalize_phone_intl(u.get("mobile_number")) or ""})
    return out


async def notify_locked_person(employee_id: str, until: datetime, reason: str, by_name: str = "", note: str = "", minutes: int = 0) -> dict:
    """Short e-mail to the locked employee: what happened, until when, whom to contact.
    Official address first, else personal. Never raises."""
    try:
        from routes.email_service import send_email
        user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "work_email": 1, "email": 1, "personal_email": 1})
        if not user:
            return {"status": "no user"}
        to, kind = login_alert_email(user)
        first = (user.get("name") or "").split(" ")[0].title() or "there"
        long_lock = (until.replace(tzinfo=until.tzinfo or timezone.utc) - datetime.now(timezone.utc)).days > 365
        until_txt = "until HR unlocks it" if long_lock else f"until <b>{_fmt_uae(until)} GST</b>"
        if reason == "manual":
            why = f"HR / administration{(' (' + by_name + ')') if by_name else ''} has locked your Nishka One account for a security review"
        else:
            why = "your Nishka One account was locked automatically after repeated blocked attempts to act as another user"
        contacts = await hr_contacts()
        clist = "".join(f"<li style='margin:3px 0'><b>{c['name']}</b>" + (f" · <a href='mailto:{c['email']}' style='color:#C04365'>{c['email']}</a>" if c['email'] else "")
                        + (f" · {c['phone']}" if c['phone'] else "") + "</li>" for c in contacts[:4]) or "<li>your HR team</li>"
        html = (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:560px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
                f"<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · SECURITY</div>"
                f"<div style='padding:18px'><h2 style='margin:0 0 8px;color:#B91C1C;font-size:18px'>Your account has been locked</h2>"
                f"<p style='margin:0 0 10px;color:#374151;font-size:14px'>Hi {first}, {why}. It stays locked {until_txt}, and you have been signed out on every device."
                f"{(' Reason noted: <i>' + note + '</i>.') if note else ''}</p>"
                f"<p style='margin:0 0 6px;color:#374151;font-size:14px'><b>What to do:</b> nothing is needed from your side except to contact HR if you have questions or believe this is a mistake:</p>"
                f"<ul style='margin:0 0 12px;padding-left:18px;color:#374151;font-size:13px'>{clist}</ul>"
                f"<p style='margin:0;color:#6B7280;font-size:12px'>Once unlocked you can sign in as usual. Do not share your password with anyone — HR will never ask for it.</p>"
                f"<p style='margin:12px 0 0;color:#9CA3AF;font-size:11px'>Account {employee_id} · {_fmt_uae(datetime.now(timezone.utc))} GST · sent automatically by Nishka One.</p></div></div>")
        if not to:
            return {"status": "no email", "to": "", "kind": ""}
        res = await send_email([to], "[Nishka One] Your account has been locked — what to do", html)
        return {"status": "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:100]), "to": to, "kind": kind}
    except Exception as e:
        logger.warning(f"[security-alert] locked-person email failed: {e}")
        return {"status": f"failed: {e}"[:100]}


LOCK_REMINDER_HOURS = 24


async def remind_open_locks(min_hours: int = LOCK_REMINDER_HOURS) -> dict:
    """Locks still open after min_hours (and not reminded in the last min_hours)
    → one HR/admin reminder (in-app + e-mail) listing them. Called hourly."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=min_hours)
    cur = db.users.find({"locked_until": {"$gt": now}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "locked_until": 1,
                                                          "lock_reason": 1, "locked_at": 1, "locked_by": 1, "lock_note": 1, "lock_reminded_at": 1})
    due = []
    async for u in cur:
        la = u.get("locked_at")
        la = la if isinstance(la, datetime) else now
        la = la if la.tzinfo else la.replace(tzinfo=timezone.utc)
        rem = u.get("lock_reminded_at")
        rem = (rem if rem.tzinfo else rem.replace(tzinfo=timezone.utc)) if isinstance(rem, datetime) else None
        if la <= cutoff and (rem is None or rem <= cutoff):
            u["_hours"] = int((now - la).total_seconds() // 3600)
            due.append(u)
    if not due:
        return {"due": 0, "reminded": []}
    ids, _phones, emails = await _hr_targets()
    lines = []
    for u in due:
        lu = u["locked_until"] if u["locked_until"].tzinfo else u["locked_until"].replace(tzinfo=timezone.utc)
        long_lock = (lu - now).days > 365
        lines.append(f"{u.get('name') or u['employee_id']} ({u['employee_id']}{', ' + u['role'] if u.get('role') else ''}) — locked {u['_hours']}h ago"
                     + (f" by {u['locked_by']}" if u.get("lock_reason") == "manual" and u.get("locked_by") else " (auto)")
                     + (f" · {u['lock_note']}" if u.get("lock_note") else "") + (" · until HR unlocks" if long_lock else f" · until {_fmt_uae(lu)} GST"))
    title = f"{len(due)} account lock{'s' if len(due) != 1 else ''} still open after {min_hours}h"
    msg = "; ".join(lines) + ". Unlock (Security Log → Auto-locked accounts / Password Management) or confirm the lock should stay."
    for hid in ids:
        await create_notification(title=title, message=msg, notification_type="security_lock_reminder", recipient_employee_id=hid,
                                  reference_type="user", reference_id=due[0]["employee_id"])
    email_status = "no recipients"
    if emails:
        try:
            from routes.email_service import send_email
            items = "".join(f"<li style='margin:4px 0'>{ln}</li>" for ln in lines)
            html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937;max-width:600px'><h2 style='color:#B45309;margin:0 0 8px'>⏰ {title}</h2>"
                    f"<p>These accounts are still locked. Please unlock them if the review is done, or leave them locked deliberately.</p><ul>{items}</ul>"
                    f"<p style='color:#6B7280;font-size:12px'>You will be reminded again in {min_hours}h while a lock stays open. Nishka One session security.</p></div>")
            res = await send_email(emails, f"[Nishka One Security] {title}", html)
            email_status = "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])
        except Exception as e:
            email_status = f"failed: {e}"[:80]
    await db.users.update_many({"employee_id": {"$in": [u["employee_id"] for u in due]}}, {"$set": {"lock_reminded_at": now}})
    await db.security_events.insert_one({"type": "lock_reminder", "employee_ids": [u["employee_id"] for u in due], "hours": min_hours,
                                         "notified_hr": ids, "email": email_status, "at": now.isoformat()})
    return {"due": len(due), "reminded": [{"employee_id": u["employee_id"], "name": u.get("name"), "hours": u["_hours"]} for u in due], "email": email_status, "hr": ids}


async def notify_unlocked_person(employee_id: str, by_name: str = "", was_security_lock: bool = False) -> dict:
    """pt.258 — e-mail the employee when HR unlocks their account: they can sign in again."""
    try:
        from routes.email_service import send_email
        user = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "work_email": 1, "email": 1, "personal_email": 1})
        if not user:
            return {"status": "no user"}
        to, kind = login_alert_email(user)
        if not to:
            return {"status": "no email", "to": "", "kind": ""}
        first = (user.get("name") or "").split(" ")[0].title() or "there"
        what = "the security lock on your Nishka One account has been lifted" if was_security_lock else "your Nishka One account has been unlocked after the failed sign-in attempts"
        contacts = await hr_contacts()
        clist = ", ".join(f"{c['name']}" + (f" ({c['email']})" if c['email'] else "") for c in contacts[:3]) or "your HR team"
        html = (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:560px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
                f"<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · SECURITY</div>"
                f"<div style='padding:18px'><h2 style='margin:0 0 8px;color:#0F766E;font-size:18px'>&#10003; Your account is unlocked</h2>"
                f"<p style='margin:0 0 10px;color:#374151;font-size:14px'>Hi {first}, {what}{(' by ' + by_name) if by_name else ''}. You can sign in to the app and the Admin Portal again now.</p>"
                f"<p style='margin:0 0 10px;color:#374151;font-size:13px'>Tip: if you had trouble with your password, use <b>Forgot password</b> on the sign-in screen or ask {clist}.</p>"
                f"<p style='margin:0;color:#6B7280;font-size:12px'>You'll still receive a sign-in e-mail each time your account signs in — that is normal.</p>"
                f"<p style='margin:12px 0 0;color:#9CA3AF;font-size:11px'>Account {employee_id} · {_fmt_uae(datetime.now(timezone.utc))} GST · sent automatically by Nishka One.</p></div></div>")
        res = await send_email([to], "[Nishka One] Your account is unlocked — you can sign in again", html)
        return {"status": "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:100]), "to": to, "kind": kind}
    except Exception as e:
        logger.warning(f"[security-alert] unlocked-person email failed: {e}")
        return {"status": f"failed: {e}"[:100]}
