"""pt.345 — locked-account recovery.

  POST /api/auth/unlock/request {employee_id, channel: whatsapp|email} → 6-digit code to the person's own mobile / e-mail
  POST /api/auth/unlock/verify  {employee_id, code}                   → failed-password lock cleared (no session issued — sign in again)
  GET  /api/auth/unlock-link/{token}   → confirmation page for an admin (GET never mutates — WhatsApp fetches links for previews)
  POST /api/auth/unlock-link/{token}   → single-use consume → account unlocked, person told
  notify_account_locked(...)           → the moment a lock engages: WhatsApp + in-app to 007, IT and HR with their own one-tap link

Codes are bcrypt-hashed, link tokens are HMAC-SHA256 hashed with JWT_SECRET; both single-use with TTL. Security-review locks
(impersonation, locked_until) are NOT self-serviceable — only admins lift those."""
import asyncio
import hashlib
import hmac
import html
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from database import db
from helpers.audit import log_audit
from helpers.auth import hash_password, verify_password
from helpers.notifications import create_notification

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["account-unlock"])

OTP_COLL = "login_otps"
LINKS = "unlock_links"
ALERTS = "lock_alerts"
PURPOSE = "unlock"
OTP_TTL = 300
OTP_COOLDOWN = 45
OTP_MAX_ATTEMPTS = 5
OTP_MAX_PER_HOUR = 5
LINK_TTL = timedelta(hours=24)
ALERT_DEDUPE_MIN = 15
ADMIN_FIXED = ("007",)
ADMIN_ROLES = ("it", "hr")
UAE = timedelta(hours=4)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _norm(eid: str) -> str:
    eid = (eid or "").strip()
    return "superadmin" if eid.casefold() == "superadmin" else eid


def _ip(request: Optional[Request]) -> str:
    if not request:
        return ""
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")


def _safety() -> bool:
    return os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")


def _base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def _hash_token(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), raw.encode(), hashlib.sha256).hexdigest()


def _hhmm(dt: datetime) -> str:
    return (dt + UAE).strftime("%d/%m/%Y %H:%M")


def _mask_email(addr: str) -> str:
    try:
        name, dom = addr.split("@", 1)
        return f"{name[0]}{'•' * max(2, len(name) - 2)}{name[-1] if len(name) > 1 else ''}@{dom}"
    except ValueError:
        return "•••"


async def _lockout_cfg() -> tuple:
    doc = await db.settings.find_one({"setting_type": "lockout"}, {"_id": 0})
    cfg = (doc or {}).get("config") or {}
    return int(cfg.get("max_attempts", 3)), int(cfg.get("lockout_window_hours", 1))


async def failed_login_lock_state(eid: str) -> dict:
    """Mirror of the /api/login lockout rule: ≥ MAX `login_failed` rows in the window, counted after the last login / unlock."""
    max_attempts, window_h = await _lockout_cfg()
    from_time = datetime.utcnow() - timedelta(hours=window_h)
    fails = await db.audit_log.count_documents({"employee_id": eid, "action": "login_failed", "timestamp": {"$gte": from_time}})
    if fails >= max_attempts:
        last_unlock = await db.audit_log.find_one({"employee_id": eid, "action": {"$in": ["login", "account_unlocked"]}, "timestamp": {"$gte": from_time}}, sort=[("timestamp", -1)])
        if last_unlock:
            fails = await db.audit_log.count_documents({"employee_id": eid, "action": "login_failed", "timestamp": {"$gte": last_unlock["timestamp"]}})
    return {"locked": fails >= max_attempts, "fails": fails, "max_attempts": max_attempts, "window_hours": window_h}


async def _clear_lock(eid: str, details: str, ip: str) -> None:
    from helpers.session_auth import invalidate_user_cache
    await log_audit(employee_id=eid, action="account_unlocked", details=details, ip_address=ip)
    await db.users.update_one({"employee_id": eid}, {"$unset": {"not_me_hold": ""}})  # pt.408 — the owner proved the channel
    invalidate_user_cache(eid)


# ─────────────────────────────── self-unlock with a code ───────────────────────────────
class UnlockRequest(BaseModel):
    employee_id: str
    channel: str = "whatsapp"


class UnlockVerify(BaseModel):
    employee_id: str
    code: str


@router.post("/unlock/request")
async def request_unlock_code(body: UnlockRequest, request: Request = None):
    from helpers.email_settings import normalize_phone_intl
    from helpers.security_alerts import lock_remaining, login_alert_email
    from routes.otp_auth import _choose_otp_mobile, _mask_phone
    eid = _norm(body.employee_id)
    channel = (body.channel or "whatsapp").strip().lower()
    if not eid:
        raise HTTPException(400, "Enter your Employee ID.")
    if channel not in ("whatsapp", "email"):
        raise HTTPException(400, "Choose WhatsApp or e-mail.")
    ip = _ip(request)
    since = _now() - timedelta(hours=1)
    if await db[OTP_COLL].count_documents({"employee_id": eid, "purpose": PURPOSE, "created_at": {"$gte": since}}) >= OTP_MAX_PER_HOUR:
        raise HTTPException(429, "Too many unlock codes requested for this account. Please try again in an hour or ask HR / IT to unlock you.")
    if ip and await db[OTP_COLL].count_documents({"purpose": PURPOSE, "ip": ip, "created_at": {"$gte": since}}) >= 15:
        raise HTTPException(429, "Too many requests from this device. Please try again later.")
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1,
                                                          "work_email": 1, "email": 1, "personal_email": 1, "is_active": 1, "locked_until": 1, "lock_reason": 1, "not_me_hold": 1})
    if not user or user.get("is_active") is False:
        raise HTTPException(404, "No active Nishka account was found for that Employee ID.")
    if lock_remaining(user):
        raise HTTPException(423, "This lock was placed for a security review — only HR or an admin can lift it. Please contact them.")
    state = await failed_login_lock_state(eid)
    if not state["locked"] and not user.get("not_me_hold"):  # pt.408 — a "This wasn't me" hold is self-serviceable too
        raise HTTPException(400, "Your account is not locked. Sign in with your password — or use “Forgot password” if you can't remember it.")
    last = await db[OTP_COLL].find_one({"employee_id": eid, "purpose": PURPOSE, "used": False}, sort=[("created_at", -1)])
    if last and last.get("created_at"):
        created = last["created_at"] if last["created_at"].tzinfo else last["created_at"].replace(tzinfo=timezone.utc)
        elapsed = (_now() - created).total_seconds()
        if 0 <= elapsed < OTP_COOLDOWN:
            raise HTTPException(429, f"Please wait {int(OTP_COOLDOWN - elapsed) or 1}s before requesting another code.")
    if channel == "whatsapp":   # pt.636 — codes go by e-mail; WhatsApp only for people with no e-mail on their profile
        from routes.signin_security import settings as signin_settings
        cfg = await signin_settings()
        if cfg.get("code_email_first", True) and cfg.get("code_email", True) and login_alert_email(user)[0]:
            channel = "email"
    if channel == "whatsapp":
        raw, kind = _choose_otp_mobile(user)
        dest = normalize_phone_intl(raw) if raw else ""
        if not dest or len(dest) < 8:
            raise HTTPException(409, "No valid mobile number is on your profile. Try the e-mail code instead, or ask HR / IT to unlock you.")
        masked = _mask_phone(dest)
    else:
        dest, kind = login_alert_email(user)
        if not dest:
            raise HTTPException(409, "No e-mail address is on your profile. Try the WhatsApp code instead, or ask HR / IT to unlock you.")
        masked = _mask_email(dest)
    code = "".join(secrets.choice("0123456789") for _ in range(6))
    now = _now()
    await db[OTP_COLL].update_many({"employee_id": eid, "purpose": PURPOSE, "used": False}, {"$set": {"used": True}})
    await db[OTP_COLL].insert_one({"employee_id": eid, "purpose": PURPOSE, "delivery_channel": channel, "destination_kind": kind, "masked": masked, "code_hash": hash_password(code),
                                   "created_at": now, "expires_at": now + timedelta(seconds=OTP_TTL), "attempts": 0, "used": False, "ip": ip})
    first = (user.get("name") or "").split(" ")[0].title() or "there"
    status = "failed"
    try:
        if channel == "whatsapp":
            from routes.whatsapp_service import send_whatsapp_text
            res = await send_whatsapp_text(dest, f"Nishka One: your account unlock code is {code}. It expires in 5 minutes. After entering it, sign in with your password. If you did not request this, ignore it.",
                                           context={"module": "routes.account_unlock", "kind": "unlock_code", "employee_id": eid})
        else:
            from routes.email_service import send_email
            from routes.signin_security import code_owner, owner_box
            owner = await code_owner(eid)   # pt.642 — a shared official mail ID: the e-mail names whose code it is
            html_body = (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:520px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
                         f"<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · ACCOUNT UNLOCK</div>"
                         f"<div style='padding:18px;color:#374151;font-size:14px'>{owner_box(owner)}<p style='margin:0 0 10px'>Hi {html.escape(first)}, your account unlock code is</p>"
                         f"<p style='margin:0 0 12px;font-size:30px;letter-spacing:8px;font-weight:800;color:#111827'>{code}</p>"
                         f"<p style='margin:0 0 8px'>It expires in 5 minutes. Enter it on the sign-in page, then sign in with your password.</p>"
                         f"<p style='margin:0;color:#6B7280;font-size:12px'>If you did not request this, you can ignore this e-mail — nothing changes without the code.</p></div></div>")
            res = await send_email([dest], f"[Nishka One] Account unlock code for {owner}", html_body)
        status = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else "failed"
    except Exception as e:  # noqa: BLE001
        logger.warning("[unlock] code delivery failed: %s", e)
    await log_audit(employee_id=eid, action="unlock_code_requested", details=f"Self-unlock code sent by {channel} to {masked} ({status})", ip_address=ip)
    resp = {"sent": status != "failed", "status": status, "channel": channel, "masked": masked, "name": user.get("name"), "expires_in_seconds": OTP_TTL}
    if _safety():
        resp["dev_otp"] = code
        resp["dev_note"] = "SAFETY_MODE (preview): real send suppressed; code returned for testing only."
    return resp


@router.post("/unlock/verify")
async def verify_unlock_code(body: UnlockVerify, request: Request = None):
    eid = _norm(body.employee_id)
    code = (body.code or "").strip()
    if not eid or not re.fullmatch(r"\d{6}", code):
        raise HTTPException(400, "Enter the 6-digit code.")
    ip = _ip(request)
    now = _now()
    otp = await db[OTP_COLL].find_one({"employee_id": eid, "purpose": PURPOSE, "used": False}, sort=[("created_at", -1)])
    if not otp:
        raise HTTPException(400, "No active unlock code found. Please request a new code.")
    exp = otp["expires_at"] if otp["expires_at"].tzinfo else otp["expires_at"].replace(tzinfo=timezone.utc)
    if now > exp:
        await db[OTP_COLL].update_one({"_id": otp["_id"]}, {"$set": {"used": True}})
        raise HTTPException(400, "This code has expired. Please request a new code.")
    attempts = int(otp.get("attempts", 0)) + 1
    if attempts > OTP_MAX_ATTEMPTS or not verify_password(code, otp["code_hash"]):
        remaining = max(0, OTP_MAX_ATTEMPTS - attempts)
        await db[OTP_COLL].update_one({"_id": otp["_id"]}, {"$set": {"attempts": attempts, **({"used": True} if remaining <= 0 else {})}})
        await log_audit(employee_id=eid, action="unlock_code_failed", details="Incorrect unlock code", ip_address=ip)
        if remaining <= 0:
            raise HTTPException(429, "Too many incorrect attempts. Please request a new code.")
        raise HTTPException(401, f"Incorrect code. {remaining} attempt(s) remaining.")
    claimed = await db[OTP_COLL].find_one_and_update({"_id": otp["_id"], "used": False}, {"$set": {"used": True, "verified_at": now}})
    if not claimed:
        raise HTTPException(400, "This code was already used. Please request a new code.")
    await _clear_lock(eid, f"Self-unlock with a {otp.get('delivery_channel', 'whatsapp')} code sent to {otp.get('masked', '')}", ip)
    await db.security_events.insert_one({"type": "self_unlock", "employee_id": eid, "channel": otp.get("delivery_channel"), "ip": ip, "at": now.isoformat()})
    await db[LINKS].update_many({"employee_id": eid, "used_at": None}, {"$set": {"used_at": now, "used_by": "self", "superseded": True}})
    return {"unlocked": True, "message": "Your account is unlocked. Sign in with your password now."}


# ─────────────────────────────── admin alert + one-tap unlock link ───────────────────────────────
async def _admin_targets(exclude: str) -> list:
    out = []
    async for u in db.users.find({"$or": [{"employee_id": {"$in": list(ADMIN_FIXED)}}, {"role": {"$in": list(ADMIN_ROLES)}}], "is_active": {"$ne": False}, "is_test_account": {"$ne": True}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1}):
        if u["employee_id"] != exclude:
            out.append(u)
    return out


async def notify_account_locked(user: dict, client: dict, ip: str, attempts: int) -> dict:
    """Fired by /api/login the moment the failed-password lock engages (deduped per account for 15 min)."""
    from helpers.email_settings import normalize_phone_intl
    from routes.otp_auth import _choose_otp_mobile
    eid = user["employee_id"]
    now = _now()
    if await db[ALERTS].find_one({"employee_id": eid, "at": {"$gte": now - timedelta(minutes=ALERT_DEDUPE_MIN)}}):
        return {"skipped": "already alerted"}
    name = user.get("name") or eid
    device = (client or {}).get("device_label") or "unknown device"
    sent = []
    for adm in await _admin_targets(eid):
        raw = secrets.token_urlsafe(24)
        await db[LINKS].insert_one({"token_hash": _hash_token(raw), "employee_id": eid, "employee_name": name, "admin_id": adm["employee_id"], "admin_name": adm.get("name") or adm["employee_id"],
                                    "created_at": now, "expires_at": now + LINK_TTL, "used_at": None, "lock_ip": ip, "lock_device": device, "attempts": attempts})
        link = f"{_base()}/api/auth/unlock-link/{raw}"
        text = (f"🔒 Nishka One: {name} ({eid}) is locked after {attempts} failed logins from {device} · {ip or 'unknown IP'} at {_hhmm(now)} GST. "
                f"Unlock (one tap, valid 24 h): {link}")
        wa = "no mobile"
        raw_mobile, _k = _choose_otp_mobile(adm)
        mobile = normalize_phone_intl(raw_mobile) if raw_mobile else ""
        if mobile:
            try:
                from routes.whatsapp_service import send_whatsapp_text
                r = await send_whatsapp_text(mobile, text, context={"module": "routes.account_unlock", "kind": "account_locked", "employee_id": adm["employee_id"]})
                wa = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or ''}"[:80]
            except Exception as e:  # noqa: BLE001
                wa = f"failed: {e}"[:80]
        try:
            await create_notification(title=f"🔒 Account locked: {name} ({eid})"[:80], message=f"{attempts} failed logins from {device} · {ip or 'unknown IP'}. Tap the WhatsApp link to unlock, or use Employee Management → Unlock.",
                                      notification_type="account_locked_alert", recipient_employee_id=adm["employee_id"], reference_type="user", reference_id=eid)
        except Exception as e:  # noqa: BLE001
            logger.warning("[lock-alert] in-app failed: %s", e)
        sent.append({"employee_id": adm["employee_id"], "name": adm.get("name"), "whatsapp": wa})
    await db[ALERTS].insert_one({"employee_id": eid, "name": name, "at": now, "attempts": attempts, "ip": ip, "device": device, "notified": sent})
    await db.security_events.insert_one({"type": "account_locked", "employee_id": eid, "name": name, "attempts": attempts, "ip": ip, "device": device, "notified": [s["employee_id"] for s in sent], "at": now.isoformat()})
    return {"notified": sent}


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>{html.escape(title)} · Nishka One</title>
<style>body{{margin:0;background:#FBF4F6;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1F2937}}.box{{max-width:440px;margin:40px auto;background:#fff;border-radius:16px;box-shadow:0 10px 30px rgba(192,67,101,.12);overflow:hidden}}
.hd{{background:#C04365;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700}}.bd{{padding:22px 20px}}h1{{font-size:20px;margin:0 0 10px}}p{{margin:0 0 10px;font-size:14px;line-height:1.5}}
dl{{margin:12px 0;font-size:13px}}dt{{color:#6B7280}}dd{{margin:0 0 8px;font-weight:600}}button{{width:100%;border:0;border-radius:999px;background:#C04365;color:#fff;font-weight:800;font-size:15px;padding:13px;cursor:pointer}}button:hover{{background:#A83654}}
.ok{{color:#0F766E}}.bad{{color:#B91C1C}}.muted{{color:#6B7280;font-size:12px}}</style></head>
<body><div class="box"><div class="hd">Nishka One · Account security</div><div class="bd">{body}</div></div></body></html>"""
    return HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"})


@router.get("/unlock-link/{token}", response_class=HTMLResponse)
async def unlock_link_page(token: str):
    """Shows what will happen; the unlock itself is the POST (link-preview crawlers only GET)."""
    rec = await db[LINKS].find_one({"token_hash": _hash_token(token)})
    if not rec:
        return _page("Link not found", "<h1 class='bad'>This link is not valid</h1><p>It may have been mistyped. Use Employee Management → Unlock in the Admin Portal instead.</p>", 404)
    exp = rec["expires_at"] if rec["expires_at"].tzinfo else rec["expires_at"].replace(tzinfo=timezone.utc)
    if rec.get("used_at"):
        who = "the person themself (unlock code)" if rec.get("used_by") == "self" else rec.get("used_by_name") or "another admin"
        return _page("Already unlocked", f"<h1 class='ok'>✓ Already unlocked</h1><p><b>{html.escape(rec.get('employee_name') or rec['employee_id'])}</b> ({rec['employee_id']}) was unlocked by {html.escape(who)} at {_hhmm(rec['used_at'] if rec['used_at'].tzinfo else rec['used_at'].replace(tzinfo=timezone.utc))} GST. Nothing more to do.</p>", 410)
    if _now() > exp:
        return _page("Link expired", "<h1 class='bad'>This link has expired</h1><p>Unlock links are valid for 24 hours. Use Employee Management → Unlock in the Admin Portal instead.</p>", 410)
    state = await failed_login_lock_state(rec["employee_id"])
    still = "" if state["locked"] else "<p class='muted'>Note: the lock has already lifted (window passed or signed in since). Confirming simply records the unlock.</p>"
    return _page("Unlock account", f"""<h1>Unlock {html.escape(rec.get('employee_name') or rec['employee_id'])}?</h1>
<dl><dt>Employee ID</dt><dd>{html.escape(rec['employee_id'])}</dd><dt>Locked</dt><dd>{_hhmm(rec['created_at'] if rec['created_at'].tzinfo else rec['created_at'].replace(tzinfo=timezone.utc))} GST · {rec.get('attempts', 3)} failed logins</dd>
<dt>From</dt><dd>{html.escape(rec.get('lock_device') or 'unknown device')} · {html.escape(rec.get('lock_ip') or 'unknown IP')}</dd><dt>You</dt><dd>{html.escape(rec.get('admin_name') or rec['admin_id'])}</dd></dl>{still}
<form method="post"><button type="submit" data-testid="unlock-link-confirm">Unlock now</button></form>
<p class="muted" style="margin-top:12px">Single-use link · the person is told on WhatsApp / e-mail · recorded in the audit log under your name.</p>""")


@router.post("/unlock-link/{token}", response_class=HTMLResponse)
async def unlock_link_consume(token: str, request: Request):
    from helpers.email_settings import normalize_phone_intl
    from helpers.security_alerts import notify_unlocked_person
    from routes.otp_auth import _choose_otp_mobile
    now = _now()
    rec = await db[LINKS].find_one_and_update({"token_hash": _hash_token(token), "used_at": None, "expires_at": {"$gt": now}}, {"$set": {"used_at": now, "used_ip": _ip(request)}})
    if not rec:
        await db.security_events.insert_one({"type": "unlock_link_rejected", "ip": _ip(request), "at": now.isoformat()})
        return _page("Link expired", "<h1 class='bad'>This link has expired or was already used</h1><p>Use Employee Management → Unlock in the Admin Portal instead.</p>", 410)
    eid, admin_name = rec["employee_id"], rec.get("admin_name") or rec["admin_id"]
    await db[LINKS].update_one({"_id": rec["_id"]}, {"$set": {"used_by": rec["admin_id"], "used_by_name": admin_name}})
    await db[LINKS].update_many({"employee_id": eid, "used_at": None}, {"$set": {"used_at": now, "used_by": rec["admin_id"], "used_by_name": admin_name, "superseded": True}})
    await _clear_lock(eid, f"Unlocked by {admin_name} ({rec['admin_id']}) via WhatsApp one-tap link", _ip(request))
    person = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1})
    told = []
    if person:
        raw_mobile, _k = _choose_otp_mobile(person)
        mobile = normalize_phone_intl(raw_mobile) if raw_mobile else ""
        if mobile:
            try:
                from routes.whatsapp_service import send_whatsapp_text
                r = await send_whatsapp_text(mobile, f"✅ Nishka One: your account is unlocked by {admin_name}. You can sign in again with your password.", context={"module": "routes.account_unlock", "kind": "account_unlocked", "employee_id": eid})
                told.append("whatsapp " + ("sent" if r.get("success") else "suppressed" if r.get("suppressed") else "failed"))
            except Exception as e:  # noqa: BLE001
                told.append(f"whatsapp failed: {e}"[:60])
        mail = await notify_unlocked_person(eid, by_name=admin_name)
        told.append(f"e-mail {mail.get('status', '')}")
    await db.security_events.insert_one({"type": "admin_unlock_link", "employee_id": eid, "by": rec["admin_id"], "by_name": admin_name, "ip": _ip(request), "at": now.isoformat()})
    return _page("Unlocked", f"<h1 class='ok'>✓ Unlocked by {html.escape(admin_name)}</h1><p><b>{html.escape((person or {}).get('name') or eid)}</b> ({html.escape(eid)}) can sign in again with their password. They have been told ({html.escape(', '.join(told) or 'no contact details')}).</p><p class='muted'>Recorded in the audit log at {_hhmm(now)} GST.</p>")


def kick_lock_alert(user: dict, client: dict, ip: str, attempts: int) -> None:
    async def _run():
        try:
            if (await failed_login_lock_state(user["employee_id"]))["locked"]:
                await notify_account_locked(user, client, ip, attempts)
        except Exception as e:  # noqa: BLE001
            logger.warning("[lock-alert] failed: %s", e)
    asyncio.create_task(_run())
