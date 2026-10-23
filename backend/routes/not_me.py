"""pt.408 — "This wasn't me — sign out all devices" one-tap link inside the sign-in e-mail.

  GET  /api/auth/not-me/{token}  → confirmation page (never mutates — mail scanners prefetch links)
  POST /api/auth/not-me/{token}  → single-use: every session of the account is signed out (session epoch bump),
                                    a `not_me_hold` is placed (password sign-in refused until the owner proves the
                                    channel with an unlock code sent to THEIR OWN WhatsApp / e-mail), a new password
                                    is forced at the next sign-in, 007 / IT / HR are told.
Tokens: 32 random bytes, HMAC-SHA256(JWT_SECRET) digest only in Mongo, 72 h TTL, conditional consume (no replay)."""
import asyncio
import html
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from database import db
from helpers.audit import log_audit
from helpers.notifications import create_notification
from helpers.session_auth import bump_session_epoch
from routes.account_unlock import _admin_targets, _base, _hash_token, _hhmm, _ip, _page

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["not-me"])

LINKS = "not_me_links"
LINK_TTL = timedelta(hours=72)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


_indexed = False


async def _ensure_indexes() -> None:
    global _indexed
    if _indexed:
        return
    try:
        await db[LINKS].create_index("token_hash", unique=True, name="not_me_token_hash")
        await db[LINKS].create_index("expires_at", expireAfterSeconds=0, name="not_me_expiry_ttl")
    except Exception as e:  # noqa: BLE001
        logger.warning("[not-me] index creation skipped: %s", e)
    _indexed = True


async def create_not_me_link(employee_id: str, session: dict) -> str:
    """Returns the absolute URL to embed in the sign-in e-mail (raw token never stored or logged)."""
    await _ensure_indexes()
    raw = secrets.token_urlsafe(32)
    now = _now()
    await db[LINKS].insert_one({
        "token_hash": _hash_token(raw), "employee_id": employee_id, "sid": session.get("sid"),
        "ip": session.get("ip") or "", "device": session.get("device_label") or "", "platform": session.get("platform") or "",
        "created_at": now, "expires_at": now + LINK_TTL, "used_at": None,
    })
    return f"{_base()}/api/auth/not-me/{raw}"


def not_me_hold_message(hold: Optional[dict]) -> str:
    when = _hhmm(_aware(hold["at"])) if hold and isinstance(hold.get("at"), datetime) else ""
    return ("Your account is locked: a sign-in was reported as “This wasn't me”" + (f" on {when} GST" if when else "") +
            ". Unlock it with a one-time code sent to your own WhatsApp / e-mail, then set a new password.")


def _summary(rec: dict) -> str:
    return (f"<dl><dt>Account</dt><dd>{html.escape(rec.get('employee_name') or rec['employee_id'])} ({html.escape(rec['employee_id'])})</dd>"
            f"<dt>Reported sign-in</dt><dd>{html.escape(rec.get('device') or 'unknown device')} · {html.escape(rec.get('ip') or 'unknown IP')} · {_hhmm(_aware(rec['created_at']))} GST</dd></dl>")


@router.get("/not-me/{token}", response_class=HTMLResponse)
async def not_me_page(token: str):
    rec = await db[LINKS].find_one({"token_hash": _hash_token(token)})
    if not rec:
        return _page("Link not found", "<h1 class='bad'>This link is not valid</h1><p>It may have been mistyped. Open the app → Profile → Active Sessions to sign out devices.</p>", 404)
    user = await db.users.find_one({"employee_id": rec["employee_id"]}, {"_id": 0, "name": 1})
    rec["employee_name"] = (user or {}).get("name")
    if rec.get("used_at"):
        return _page("Already done", f"<h1 class='ok'>✓ Already secured</h1><p>Every device was signed out at {_hhmm(_aware(rec['used_at']))} GST. Sign in, enter the unlock code sent to you, then set a new password.</p>", 410)
    if _now() > _aware(rec["expires_at"]):
        return _page("Link expired", "<h1 class='bad'>This link has expired</h1><p>Links are valid for 72 hours. Open the app → Profile → Active Sessions to sign out devices, then change your password.</p>", 410)
    return _page("This wasn't me", f"""<h1>Sign out every device?</h1>{_summary(rec)}
<p>Continue only if you do <b>not</b> recognise this sign-in. We will immediately:</p>
<p>① sign out <b>every</b> device on this account &nbsp;② lock password sign-in until you enter a one-time code sent to <b>your own</b> WhatsApp / e-mail &nbsp;③ ask you to set a <b>new password</b> &nbsp;④ tell HR / IT.</p>
<form method="post"><button type="submit" data-testid="not-me-confirm" style="background:#B91C1C">This wasn't me — sign out all devices</button></form>
<p class="muted" style="margin-top:12px">Single-use link · recorded in the audit log.</p>""")


@router.post("/not-me/{token}", response_class=HTMLResponse)
async def not_me_consume(token: str, request: Request):
    now = _now()
    rec = await db[LINKS].find_one_and_update({"token_hash": _hash_token(token), "used_at": None, "expires_at": {"$gt": now}},
                                              {"$set": {"used_at": now, "used_ip": _ip(request)}})
    if not rec:
        await db.security_events.insert_one({"type": "not_me_link_rejected", "ip": _ip(request), "at": now.isoformat()})
        return _page("Link expired", "<h1 class='bad'>This link has expired or was already used</h1><p>Open the app → Profile → Active Sessions to sign out devices, then change your password.</p>", 410)
    eid = rec["employee_id"]
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1})
    name = (user or {}).get("name") or eid
    hold = {"at": now, "ip": rec.get("ip") or "", "device": rec.get("device") or "", "sid": rec.get("sid"), "reported_from_ip": _ip(request)}
    await db.users.update_one({"employee_id": eid}, {"$set": {"not_me_hold": hold, "must_change_password": True}})
    await bump_session_epoch(eid)
    await db[LINKS].update_many({"employee_id": eid, "used_at": None}, {"$set": {"used_at": now, "superseded": True}})
    await log_audit(employee_id=eid, action="not_me_signout_all",
                    details=f"'This wasn't me' confirmed from e-mail link — all devices signed out, unlock code + new password required (reported sign-in: {rec.get('device') or 'unknown device'} · {rec.get('ip') or 'unknown IP'})",
                    ip_address=_ip(request))
    await db.security_events.insert_one({"type": "not_me_signout_all", "employee_id": eid, "name": name, "device": rec.get("device"), "ip": rec.get("ip"), "sid": rec.get("sid"), "reported_from_ip": _ip(request), "at": now.isoformat()})
    asyncio.create_task(_tell_admins(eid, name, rec))
    rec["employee_name"] = name
    return _page("Secured", f"<h1 class='ok'>✓ Every device is signed out</h1>{_summary(rec)}"
                 "<p><b>To get back in:</b> open Nishka One → sign in → tap <b>Unlock myself with a code</b> (WhatsApp or e-mail on your profile) → sign in → set a new password.</p>"
                 f"<p class='muted'>HR / IT have been told · recorded in the audit log at {_hhmm(now)} GST.</p>")


async def _tell_admins(eid: str, name: str, rec: dict) -> None:
    try:
        from helpers.email_settings import normalize_phone_intl
        from routes.otp_auth import _choose_otp_mobile
        text = (f"⚠ Nishka One: {name} ({eid}) reported a sign-in as NOT THEIRS ({rec.get('device') or 'unknown device'} · {rec.get('ip') or 'unknown IP'}). "
                f"All their devices are signed out; they must unlock with a code and set a new password. Review: Admin Portal → Login Audit.")
        for adm in await _admin_targets(eid):
            raw_mobile, _k = _choose_otp_mobile(adm)
            mobile = normalize_phone_intl(raw_mobile) if raw_mobile else ""
            if mobile:
                try:
                    from routes.whatsapp_service import send_whatsapp_text
                    await send_whatsapp_text(mobile, text, context={"module": "routes.not_me", "kind": "not_me_report", "employee_id": adm["employee_id"]})
                except Exception as e:  # noqa: BLE001
                    logger.warning("[not-me] whatsapp to %s failed: %s", adm["employee_id"], e)
            await create_notification(title=f"⚠ 'Not me' report: {name} ({eid})"[:80],
                                      message=f"{rec.get('device') or 'unknown device'} · {rec.get('ip') or 'unknown IP'}. Devices signed out; unlock code + new password required.",
                                      notification_type="not_me_report", recipient_employee_id=adm["employee_id"], reference_type="user", reference_id=eid)
    except Exception as e:  # noqa: BLE001
        logger.warning("[not-me] admin notify failed: %s", e)
