# pt.529 — Sign-in security: one 6-digit code (WhatsApp + e-mail, per owner settings) for the admin portal (every sign-in),
# the app (people who can open the portal / admins), and Face ID phones once a week; trusted computers (7 days);
# the Password Progress Board with one-tap reminders (e-mail now, WhatsApp switch ready for the store release).
import asyncio
import html
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pymongo import ReturnDocument

from database import db
from helpers.audit import log_audit
from helpers.auth import hash_password, verify_password
from helpers.session_auth import actor_rank, current_actor, device_secret_matches, hash_device_secret

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["signin-security"])
COL = "portal_login_challenges"
EMAIL_LOG = "signin_email_log"  # pt.530 — sign-in code e-mails (WhatsApp sends are in whatsapp_send_log); never stores the code
CODE_SOURCES = ("routes.signin_security", "routes.portal_login", "routes.otp_auth")
_BG: set = set()
TTL, COOLDOWN, MAX_TRIES, MAX_RESENDS = 300, 45, 5, 3
DEFAULTS = {"code_whatsapp": True, "code_email": True, "code_email_first": True, "app_code_scope": "portal", "trust_days": 7, "app_trust_days": 1,
            "reminder_email": True, "reminder_whatsapp": False,
            "app_launched": False, "launched_at": None, "launched_by": None}
CONTACT = ("official_mobile", "personal_mobile", "mobile_number", "work_email", "email", "personal_email", "nationality")
PORTAL_ROLES = {"hr", "coo", "chairman", "superadmin", "it", "md", "director"}
ADMIN_ROLES = {"hr", "it", "superadmin"}
_indexed = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt) -> Optional[datetime]:
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except ValueError:
            return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)) if dt else None


def _safety() -> bool:
    from routes.otp_auth import _safety_mode
    return _safety_mode()


async def settings() -> dict:
    doc = await db.settings.find_one({"setting_type": "signin_security"}, {"_id": 0}) or {}
    return {**DEFAULTS, **{k: v for k, v in (doc.get("config") or {}).items() if k in DEFAULTS}}


def is_admin_scope(user: dict) -> bool:
    return user.get("is_admin") is True or (user.get("role") or "").lower() in ADMIN_ROLES or user.get("employee_id") == "007"


def can_open_portal(user: dict) -> bool:
    return is_admin_scope(user) or (user.get("role") or "").lower() in PORTAL_ROLES or bool(user.get("portal_access"))


def app_code_needed(user: dict, cfg: dict) -> bool:
    """App sign-in needs the code too: everyone who can open the admin portal, or only HR / IT / Super Admin / 007."""
    if user.get("is_test_account"):
        return False
    return is_admin_scope(user) if cfg.get("app_code_scope") == "admins" else can_open_portal(user)


def _destinations(user: dict, cfg: dict) -> dict:
    from helpers.email_settings import normalize_phone_intl
    from helpers.security_alerts import login_alert_email
    from routes.otp_auth import _choose_otp_mobile
    raw, _ = _choose_otp_mobile(user)
    mobile = normalize_phone_intl(raw, nationality=user.get("nationality")) if raw else ""  # pt.531 — 10-digit home number → country from nationality (was +971…)
    email, _ = login_alert_email(user)
    return {"mobile": mobile if cfg["code_whatsapp"] and len(mobile) >= 8 else "", "email": email if cfg["code_email"] else ""}


def code_destinations(user: dict, cfg: dict) -> dict:
    """pt.636 — a sign-in code goes by e-mail only; WhatsApp only for the people with no e-mail on their profile (owner's switch 'E-mail first')."""
    dest = _destinations(user, cfg)
    if cfg.get("code_email_first", True) and dest["email"]:
        dest["mobile"] = ""
    return dest


async def code_owner(eid: str) -> str:
    """pt.642 — 'FULL NAME (Employee ID 081)': several people can share one official mail ID, so every code e-mail names whose code it is."""
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1}) or {}
    return f"{(u.get('name') or 'Employee').strip()} (Employee ID {eid})"


def owner_box(owner: str) -> str:
    return (f"<p style='margin:0 0 14px;padding:10px 12px;background:#FDF2F5;border-left:4px solid #C04365;border-radius:6px;color:#111827;font-size:14px'>"
            f"This code is for <b>{html.escape(owner)}</b></p>")


async def mail_code(eid: str, name: str, email: str, code: str, purpose: Optional[str], what: str = "sign-in code") -> dict:
    """One 6-digit code by e-mail; the send is written to the sign-in e-mail log (never the code)."""
    from routes.email_service import send_email
    owner = await code_owner(eid)
    body = (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:520px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
            f"<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · {html.escape(what.upper())}</div>"
            f"<div style='padding:18px;color:#374151;font-size:14px'>{owner_box(owner)}<p style='margin:0 0 10px'>Hi {html.escape(name or 'there')}, your {html.escape(what)} is</p>"
            f"<p style='margin:0 0 12px;font-size:30px;letter-spacing:8px;font-weight:800;color:#111827'>{code}</p>"
            f"<p style='margin:0 0 8px'>It expires in 5 minutes. Enter it on the Nishka One sign-in screen.</p>"
            f"<p style='margin:0;color:#6B7280;font-size:12px'>If you did not try to sign in, change your password and tell IT — nobody can get in without this code.</p></div></div>")
    try:
        res = await send_email([email], f"[Nishka One] {what.capitalize()} for {owner}", body)
    except Exception as e:  # noqa: BLE001
        res = {"success": False, "error": str(e)[:200]}
    await db[EMAIL_LOG].insert_one({"employee_id": eid, "purpose": purpose, "to_masked": _mask_email(email), "sent_at": _now().isoformat(),
                                    "success": bool(res.get("success")), "suppressed": bool(res.get("suppressed")),
                                    "error": None if res.get("success") else str(res.get("error") or res.get("reason") or "not sent")[:200]})
    return res


def _mask_email(addr: str) -> str:
    from routes.account_unlock import _mask_email as m
    return m(addr)


def _sent_to(ch: dict) -> List[str]:
    from routes.otp_auth import _mask_phone
    return ([f"WhatsApp {_mask_phone(ch['mobile'])}"] if ch.get("mobile") else []) + ([f"e-mail {_mask_email(ch['email'])}"] if ch.get("email") else [])


async def _deliver(ch: dict, code: str) -> None:
    async def wa():
        from routes.whatsapp_service import send_whatsapp_text
        await send_whatsapp_text(ch["mobile"], f"Your Nishka One sign-in code is {code}. It expires in 5 minutes. Do not share this code with anyone.",
                                 context={"module": "routes.signin_security", "kind": "signin_code", "employee_id": ch["employee_id"]})

    async def mail():
        await mail_code(ch["employee_id"], ch.get("name") or "there", ch["email"], code, ch.get("purpose"))

    jobs = ([wa()] if ch.get("mobile") else []) + ([mail()] if ch.get("email") else [])
    for r in await asyncio.gather(*jobs, return_exceptions=True):
        if isinstance(r, Exception):
            logger.warning(f"[signin-code] delivery failed: {r}")


def _code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(6))


def reply(ch: dict, code: str = "") -> dict:
    out = {"otp_required": True, "challenge_id": ch["challenge_id"], "purpose": ch["purpose"], "name": ch.get("name"), "sent_to": _sent_to(ch),
           "masked_phone": ", ".join(_sent_to(ch)), "expires_in_seconds": max(0, int((_utc(ch["expires_at"]) - _now()).total_seconds()))}
    if _safety() and code:
        out["dev_otp"] = code  # preview only — WhatsApp / e-mail are suppressed there
    return out


async def new_challenge(user: dict, ip: str, purpose: str, device: Optional[dict] = None) -> dict:
    """Create a code for this sign-in and send it to every channel the owner switched on."""
    global _indexed
    if not _indexed:
        await db[COL].create_index("expires_at", expireAfterSeconds=3600)
        _indexed = True
    cfg = await settings()
    dest = code_destinations(user, cfg)
    if not dest["mobile"] and not dest["email"]:
        raise HTTPException(409, "A sign-in code is needed, but there is no mobile number or e-mail on your profile to send it to. Please ask HR to add them.")
    code, now = _code(), _now()
    # pt.529c — a second tap / retry within 45 s reuses the code already on its way instead of sending (and invalidating) another one
    recent = await db[COL].find_one({"employee_id": user["employee_id"], "purpose": purpose, "used": False, "attempts": 0,
                                     "sent_at": {"$gte": now - timedelta(seconds=COOLDOWN)}}, {"_id": 0}, sort=[("sent_at", -1)])
    if recent and _utc(recent["expires_at"]) > now:
        return {**reply(recent, recent.get("dev_code", "")), "trust_days": int(cfg["trust_days"] or 7), "app_trust_days": int(cfg["app_trust_days"] or 1), "already_sent": True}
    await db[COL].update_many({"employee_id": user["employee_id"], "used": False}, {"$set": {"used": True}})
    ch = {"challenge_id": secrets.token_urlsafe(24), "employee_id": user["employee_id"], "name": (user.get("name") or "").split(" ")[0].title(),
          "purpose": purpose, **dest, "device": device or {}, "code_hash": hash_password(code), "created_at": now, "sent_at": now,
          "expires_at": now + timedelta(seconds=TTL), "attempts": 0, "resends": 0, "used": False, "ip": ip, **({"dev_code": code} if _safety() else {})}
    await db[COL].insert_one(dict(ch))
    await _deliver(ch, code)
    await log_audit(employee_id=user["employee_id"], action="signin_code_sent", details=f"{purpose} sign-in code sent to {', '.join(_sent_to(ch))}", ip_address=ip)
    return {**reply(ch, code), "trust_days": int(cfg["trust_days"] or 7), "app_trust_days": int(cfg["app_trust_days"] or 1)}


async def _live(challenge_id: str) -> dict:
    ch = await db[COL].find_one({"challenge_id": challenge_id, "used": False}, {"_id": 0})
    if not ch:
        raise HTTPException(400, "This code is no longer valid. Please sign in again.")
    if _now() > _utc(ch["expires_at"]):
        await db[COL].update_one({"challenge_id": challenge_id}, {"$set": {"used": True}})
        raise HTTPException(400, "This code has expired. Please sign in again.")
    return ch


async def check_code(challenge_id: str, code: str, ip: str, purposes: tuple) -> tuple:
    """Atomic: count the try, compare, burn the challenge. Returns (challenge, user)."""
    cid = challenge_id.strip()
    ch = await _live(cid)
    if ch.get("purpose", "portal") not in purposes:
        raise HTTPException(400, "This code is no longer valid. Please sign in again.")
    ch = await db[COL].find_one_and_update({"challenge_id": cid, "used": False, "attempts": {"$lt": MAX_TRIES}}, {"$inc": {"attempts": 1}},
                                           return_document=ReturnDocument.AFTER)
    if not ch:
        raise HTTPException(429, "Too many tries. Please sign in again.")
    if not verify_password(code.strip(), ch["code_hash"]):
        left = MAX_TRIES - int(ch["attempts"])
        await log_audit(employee_id=ch["employee_id"], action="signin_code_failed", details=f"Incorrect {ch.get('purpose')} sign-in code", ip_address=ip)
        if left <= 0:
            await db[COL].update_one({"challenge_id": cid}, {"$set": {"used": True}})
            raise HTTPException(429, "Incorrect code — that was the last try. Please sign in again.")
        raise HTTPException(401, f"Incorrect code. {left} attempt(s) left.")
    if not await db[COL].find_one_and_update({"challenge_id": cid, "used": False}, {"$set": {"used": True, "verified_at": _now()}}):
        raise HTTPException(400, "This code is no longer valid. Please sign in again.")
    user = await db.users.find_one({"employee_id": ch["employee_id"]})
    if not user or user.get("is_active") is False:
        raise HTTPException(403, "Your account has been disabled. Please contact your administrator.")
    return ch, user


async def resend(challenge_id: str, ip: str) -> dict:
    ch = await _live(challenge_id.strip())
    if int(ch.get("resends") or 0) >= MAX_RESENDS:
        raise HTTPException(429, "That's the most codes for one sign-in. Please go back and sign in again.")
    wait = COOLDOWN - (_now() - _utc(ch["sent_at"])).total_seconds()
    if wait > 0:
        raise HTTPException(429, f"Please wait {int(wait) or 1}s before asking for another code.")
    code, now = _code(), _now()
    upd = {"code_hash": hash_password(code), "sent_at": now, "expires_at": now + timedelta(seconds=TTL), "attempts": 0, "resends": int(ch.get("resends") or 0) + 1,
           **({"dev_code": code} if _safety() else {})}
    await db[COL].update_one({"challenge_id": ch["challenge_id"]}, {"$set": upd})
    await _deliver(ch, code)
    await log_audit(employee_id=ch["employee_id"], action="signin_code_sent", details=f"{ch.get('purpose')} sign-in code re-sent to {', '.join(_sent_to(ch))}", ip_address=ip)
    return reply({**ch, **upd}, code)


# ── trusted computers (admin portal) ──────────────────────────────────────
async def trusted_computer_ok(eid: str, device_id: str, secret: str) -> bool:
    if not device_id or not secret:
        return False
    rec = await db.trusted_devices.find_one({"employee_id": eid, "device_id": device_id, "kind": "computer", "active": True})
    until = _utc((rec or {}).get("trusted_until"))
    if not rec or not until or until < _now() or not device_secret_matches(secret, rec.get("secret_hash")):
        return False
    await db.trusted_devices.update_one({"_id": rec["_id"]}, {"$set": {"last_used_at": _now().isoformat()}})
    return True


async def rekey_trusted_computer(eid: str, device_id: str) -> tuple:
    """pt.610 — a computer trusted before the secret moved into a cookie: the old secret (the page could read it) dies, a fresh one is issued; same end date."""
    secret = secrets.token_urlsafe(32)
    rec = await db.trusted_devices.find_one_and_update({"employee_id": eid, "device_id": device_id, "kind": "computer", "active": True}, {"$set": {"secret_hash": hash_device_secret(secret)}})
    return secret, rec["trusted_until"]


async def trust_computer(eid: str, device: dict, ip: str = "") -> dict:
    days = int((await settings())["trust_days"] or 7)
    secret, now = secrets.token_urlsafe(32), _now()
    until = (now + timedelta(days=days)).isoformat()
    did = (device.get("device_id") or "").strip()[:80] or secrets.token_hex(12)
    name = (device.get("device_name") or "Computer").strip()[:80]
    before = await db.trusted_devices.find_one({"employee_id": eid, "device_id": did}, {"_id": 0, "active": 1})
    await db.trusted_devices.update_one({"employee_id": eid, "device_id": did}, {
        "$set": {"kind": "computer", "device_name": name, "platform": "web", "os_version": "",
                 "active": True, "last_used_at": now.isoformat(), "trusted_until": until, "secret_hash": hash_device_secret(secret),
                 "code_verified_at": now.isoformat(), "revoked_at": None, "revoked_by": None},
        "$setOnInsert": {"id": secrets.token_hex(16), "employee_id": eid, "device_id": did, "enabled_at": now.isoformat()}}, upsert=True)
    if not before or before.get("active") is False:
        schedule_new_device_alert(eid, name, "computer", ip)
    return {"device_id": did, "trust_secret": secret, "trusted_until": until, "trust_days": days}


# ── pt.636 — the app: 'No code on this device for 1 day' (the password is still asked) ──
def _app_did(device_id: str) -> str:
    return "app:" + (device_id or "").strip()[:80]


async def app_device_trusted(eid: str, device_id: str, secret: str) -> bool:
    if not (device_id or "").strip() or not secret:
        return False
    rec = await db.trusted_devices.find_one({"employee_id": eid, "device_id": _app_did(device_id), "kind": "app", "active": True})
    until = _utc((rec or {}).get("trusted_until"))
    if not rec or not until or until < _now() or not device_secret_matches(secret, rec.get("secret_hash")):
        return False
    await db.trusted_devices.update_one({"_id": rec["_id"]}, {"$set": {"last_used_at": _now().isoformat()}})
    return True


async def trust_app_device(eid: str, device: dict, ip: str = "") -> dict:
    """The person ticked 'No code on this device' after a correct code: this app install skips the code until the end date."""
    days = int((await settings())["app_trust_days"] or 1)
    secret, now = secrets.token_urlsafe(32), _now()
    until = (now + timedelta(days=days)).isoformat()
    raw = (device.get("device_id") or "").strip()[:80]
    did, name = _app_did(raw), (device.get("device_name") or "Nishka One app").strip()[:80]
    before = await db.trusted_devices.find_one({"employee_id": eid, "device_id": did}, {"_id": 0, "active": 1})
    await db.trusted_devices.update_one({"employee_id": eid, "device_id": did}, {
        "$set": {"kind": "app", "device_name": name, "platform": (device.get("platform") or "").strip()[:20], "os_version": (device.get("os_version") or "").strip()[:20],
                 "active": True, "last_used_at": now.isoformat(), "trusted_until": until, "secret_hash": hash_device_secret(secret),
                 "code_verified_at": now.isoformat(), "revoked_at": None, "revoked_by": None},
        "$setOnInsert": {"id": secrets.token_hex(16), "employee_id": eid, "device_id": did, "enabled_at": now.isoformat()}}, upsert=True)
    if not before or before.get("active") is False:
        schedule_new_device_alert(eid, name, "app", ip)
    return {"device_id": raw, "trust_secret": secret, "trusted_until": until, "trust_days": days}


# ── pt.530 — new-device alert (WhatsApp + e-mail) ─────────────────────────
def new_device_text(first: str, device_name: str, kind: str, when: str, ip: str, days: int) -> str:
    what = (f"Face ID / fingerprint sign-in was turned on for *{device_name}*" if kind == "phone"
            else f"the Nishka One app on *{device_name}* was trusted for {days} day{'' if days == 1 else 's'} (no sign-in code needed there)" if kind == "app"
            else f"the computer *{device_name}* was trusted for {days} days (no code needed there)")
    return (f"🔐 Nishka One security — Hi {first}, {what} on {when} UAE{f' (IP {ip})' if ip else ''}. "
            f"Not you? Open Profile → Trusted devices and remove it, change your password and tell IT.")


async def alert_new_device(eid: str, device_name: str, kind: str, ip: str = "") -> dict:
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "is_test_account": 1, **{k: 1 for k in CONTACT}})
    if not u or u.get("is_test_account"):
        return {"skipped": "test account or not found"}
    cfg = await settings()
    dest = (code_destinations if kind == "app" else _destinations)(u, {**DEFAULTS, "code_whatsapp": True, "code_email": True, "code_email_first": cfg["code_email_first"]})
    first = (u.get("name") or "").split(" ")[0].title() or "there"
    when = (_now() + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M")
    text = new_device_text(first, device_name or "a device", kind, when, ip, int(cfg["app_trust_days" if kind == "app" else "trust_days"] or 7))
    out = {"whatsapp": None, "email": None}
    try:
        if dest["mobile"]:
            from routes.whatsapp_service import send_whatsapp_text
            r = await send_whatsapp_text(dest["mobile"], text, context={"module": "routes.signin_security", "kind": "new_device_alert", "employee_id": eid})
            out["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error')}"
        if dest["email"]:
            from routes.email_service import send_email
            r = await send_email([dest["email"]], "[Nishka One] A new device was trusted for your sign-in",
                                 f"<div style='font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#374151;max-width:520px'><p>{html.escape(text).replace('*', '')}</p></div>")
            out["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error')}"
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[new-device-alert] {eid}: {e}")
    await log_audit(employee_id=eid, action="new_device_alert", details=f"New {kind} trusted: {device_name} — WhatsApp {out['whatsapp'] or 'no mobile'}, e-mail {out['email'] or 'no e-mail'}", ip_address=ip)
    return out


def schedule_new_device_alert(eid: str, device_name: str, kind: str, ip: str = "") -> None:
    """Fire-and-forget — the sign-in must not wait for WhatsApp / e-mail."""
    try:
        t = asyncio.get_event_loop().create_task(alert_new_device(eid, device_name, kind, ip))
        _BG.add(t)
        t.add_done_callback(_BG.discard)
    except Exception as e:  # noqa: BLE001
        logger.info(f"[new-device-alert] not scheduled: {e}")


async def phone_code_due(rec: dict) -> bool:
    days = int((await settings())["trust_days"] or 7)
    last = _utc(rec.get("code_verified_at"))
    return not last or last < _now() - timedelta(days=days)


# ── app: code step after password / Face ID ──────────────────────────────
class CodeIn(BaseModel):
    challenge_id: str
    code: str
    trust_device: bool = False   # pt.636 — 'No code on this device for 1 day'
    device_id: str = ""
    device_name: str = ""
    platform: str = ""
    os_version: str = ""


class ResendIn(BaseModel):
    challenge_id: str


def _ip(request: Request) -> str:
    from routes.otp_auth import _client_ip
    return _client_ip(request)


@router.post("/signin-code/verify")
async def app_verify(body: CodeIn, request: Request):
    from routes.auth import build_session_payload
    ch, user = await check_code(body.challenge_id, body.code, _ip(request), ("app", "device"))
    if ch["purpose"] == "device":
        did = (ch.get("device") or {}).get("device_id")
        await db.trusted_devices.update_one({"employee_id": user["employee_id"], "device_id": did}, {"$set": {"code_verified_at": _now().isoformat(), "last_used_at": _now().isoformat()}})
        return await build_session_payload(user, _ip(request), "Login via trusted device + sign-in code", request, "biometric")
    out = await build_session_payload(user, _ip(request), "Login successful (password + sign-in code)", request, "password")
    if body.trust_device and body.device_id.strip():
        out["code_trust"] = await trust_app_device(user["employee_id"], body.model_dump(include={"device_id", "device_name", "platform", "os_version"}), _ip(request))
    return out


@router.post("/signin-code/resend")
async def app_resend(body: ResendIn, request: Request):
    return await resend(body.challenge_id, _ip(request))


# ── owner settings ────────────────────────────────────────────────────────
def _owner(request: Request) -> dict:
    actor = current_actor(request)
    if actor_rank(actor) < 1000:
        raise HTTPException(403, "Only 007 / Super Admin can change sign-in security")
    return actor


def _hr(request: Request) -> dict:
    actor = current_actor(request)
    if actor_rank(actor) < 999 and (actor.get("role") or "").lower() not in {"it", "coo", "md", "chairman"}:
        raise HTTPException(403, "Only HR, IT, Super Admin and 007 can open this")
    return actor


@router.get("/signin-security")
async def get_settings(request: Request):
    actor = _hr(request)
    return {**await settings(), "can_edit": actor_rank(actor) >= 1000, "no_email": len(await no_email_people(await _test_actor(actor)))}


class SettingsIn(BaseModel):
    code_whatsapp: bool = True
    code_email: bool = True
    code_email_first: bool = True   # pt.636 — e-mail only; WhatsApp only for people without an e-mail
    app_code_scope: str = "portal"
    trust_days: int = 7
    app_trust_days: int = 1         # pt.636 — the app's 'No code on this device' tick


@router.put("/signin-security")
async def put_settings(body: SettingsIn, request: Request):
    actor = _owner(request)
    if not (body.code_whatsapp or body.code_email):
        raise HTTPException(400, "Keep at least one way to send the sign-in code (WhatsApp or e-mail)")
    if body.app_code_scope not in ("portal", "admins") or not 1 <= body.trust_days <= 30 or not 1 <= body.app_trust_days <= 30:
        raise HTTPException(400, "Choose who needs the code in the app, and trust a computer / phone for 1–30 days")
    await db.settings.update_one({"setting_type": "signin_security"}, {"$set": {"setting_type": "signin_security", **{f"config.{k}": v for k, v in body.model_dump().items()},
                                                                               "updated_by": actor.get("employee_id"), "updated_at": _now()}}, upsert=True)
    await log_audit(employee_id=actor.get("employee_id"), action="signin_security_updated", details=str(body.model_dump()))
    return await get_settings(request)


# ── Password Progress Board ───────────────────────────────────────────────
async def _progress_rows() -> list:
    last_login = {r["_id"]: r["at"] async for r in db.sessions.aggregate([{"$group": {"_id": "$employee_id", "at": {"$max": "$created_at"}}}])}
    reminded = {}
    async for r in db.password_reminders.aggregate([{"$group": {"_id": "$employee_id", "at": {"$max": "$at"}, "n": {"$sum": 1}}}]):
        reminded[r["_id"]] = r
    rows = []
    async for u in db.users.find({"is_active": {"$ne": False}, "status": {"$ne": "inactive"}, "is_test_account": {"$ne": True}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "department": 1, "designation": 1, "role": 1, "password_changed_at": 1,
                                  "must_change_password": 1, **{k: 1 for k in CONTACT}}).sort("employee_id", 1):
        dest = _destinations(u, {**DEFAULTS, "code_whatsapp": True, "code_email": True})
        rem = reminded.get(u["employee_id"]) or {}
        ll = last_login.get(u["employee_id"])
        rows.append({"employee_id": u["employee_id"], "name": u.get("name"), "branch": u.get("branch_id"), "department": u.get("department"), "designation": u.get("designation"),
                     "status": "done" if u.get("password_changed_at") else "pending", "changed_at": u.get("password_changed_at"), "must_change": bool(u.get("must_change_password")),
                     "last_login": _utc(ll).isoformat() if ll else None, "has_mobile": bool(dest["mobile"]), "has_email": bool(dest["email"]),
                     "last_reminded_at": _utc(rem["at"]).isoformat() if rem.get("at") else None, "reminders": rem.get("n", 0)})
    return rows


def race_board(rows: list) -> list:
    """pt.531 — Branch Password Race: stores ranked by the share of staff who set their own password (ties → more done first)."""
    from helpers.branch_scope import normalize_branch
    by: dict = {}
    for r in rows:
        key = normalize_branch(r.get("branch") or "")
        if not key:
            continue  # staff without a store stay on the board above, not in the race
        b = by.setdefault(key, {"branch": key, "total": 0, "done": 0, "pending": []})
        b["total"] += 1
        if r["status"] == "done":
            b["done"] += 1
        else:
            b["pending"].append((r.get("name") or r["employee_id"]).title())
    out = sorted(by.values(), key=lambda b: (-(b["done"] / b["total"]), -b["done"], b["branch"]))
    for i, b in enumerate(out, 1):
        b.update(rank=i, pct=round(b["done"] * 100 / b["total"]), pending_count=len(b["pending"]), pending=b["pending"][:12])
    return out


@router.get("/password-progress")
async def password_progress(request: Request):
    _hr(request)
    rows = await _progress_rows()
    cfg = await settings()
    done = sum(1 for r in rows if r["status"] == "done")
    return {"summary": {"total": len(rows), "done": done, "pending": len(rows) - done}, "rows": rows,
            "channels": {"reminder_email": cfg["reminder_email"], "reminder_whatsapp": cfg["reminder_whatsapp"]},
            "launch": {"app_launched": cfg["app_launched"], "launched_at": cfg["launched_at"], "launched_by": cfg["launched_by"]},
            "race": race_board(rows) if cfg["app_launched"] else []}


class ChannelsIn(BaseModel):
    reminder_email: bool = True
    reminder_whatsapp: bool = False


@router.put("/password-progress/channels")
async def put_channels(body: ChannelsIn, request: Request):
    actor = _hr(request)
    await db.settings.update_one({"setting_type": "signin_security"}, {"$set": {"setting_type": "signin_security", "config.reminder_email": body.reminder_email,
                                                                               "config.reminder_whatsapp": body.reminder_whatsapp}}, upsert=True)
    await log_audit(employee_id=actor.get("employee_id"), action="password_reminder_channels", details=str(body.model_dump()))
    cfg = await settings()
    return {"reminder_email": cfg["reminder_email"], "reminder_whatsapp": cfg["reminder_whatsapp"]}


class LaunchIn(BaseModel):
    app_launched: bool


@router.put("/password-progress/launch")
async def put_launch(body: LaunchIn, request: Request):
    """pt.531 — 'App launched': WhatsApp password reminders on (automatic, every 2 days to who is still pending), the Branch Password Race
    board for HR and a daily race update to each store manager. Switching it off stops all three."""
    actor = _hr(request)
    cur = await settings()
    doc = await db.settings.find_one({"setting_type": "signin_security"}, {"_id": 0, "whatsapp_before_launch": 1}) or {}
    if body.app_launched == cur["app_launched"]:
        return {"app_launched": cur["app_launched"], "launched_at": cur["launched_at"], "reminder_whatsapp": cur["reminder_whatsapp"]}
    if body.app_launched:
        patch = {"config.app_launched": True, "config.reminder_whatsapp": True, "whatsapp_before_launch": cur["reminder_whatsapp"],
                 "config.launched_at": _now().isoformat(), "config.launched_by": actor.get("employee_id")}
    else:  # undo: WhatsApp reminders back to how HR had them before the launch
        patch = {"config.app_launched": False, "config.reminder_whatsapp": bool(doc.get("whatsapp_before_launch", False)),
                 "config.launched_at": None, "config.launched_by": None}
    await db.settings.update_one({"setting_type": "signin_security"}, {"$set": {"setting_type": "signin_security", **patch}}, upsert=True)
    await log_audit(employee_id=actor.get("employee_id"), action="app_launched" if body.app_launched else "app_launch_undone",
                    details="App launched — WhatsApp password reminders, Branch Password Race and the daily race update are on" if body.app_launched else "App-launched switch turned off")
    cfg = await settings()
    return {"app_launched": cfg["app_launched"], "launched_at": cfg["launched_at"], "reminder_whatsapp": cfg["reminder_whatsapp"]}


class RemindIn(BaseModel):
    employee_ids: List[str]


def _remind_text(first: str) -> str:
    return (f"Hi {first}, please set your own Nishka One password — it takes a minute. Sign in to the Nishka One app or the admin portal and "
            f"you'll be asked to choose a new one (or go to Profile → Change password). — Nishka HR")


async def send_password_reminders(ids: List[str], by: str, gap_hours: int = 20) -> dict:
    """Remind the chosen people who have not set their own password (at most once per gap_hours each), on the channels switched on."""
    cfg = await settings()
    since, sent, skipped = _now() - timedelta(hours=gap_hours), [], []
    for eid in ids:
        u = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "password_changed_at": 1, "is_test_account": 1,
                                                                                         **{k: 1 for k in CONTACT}})
        if not u or u.get("is_test_account"):
            skipped.append({"employee_id": eid, "reason": "not found"})
            continue
        if u.get("password_changed_at"):
            skipped.append({"employee_id": eid, "reason": "already set"})
            continue
        if await db.password_reminders.find_one({"employee_id": eid, "at": {"$gte": since}}):
            skipped.append({"employee_id": eid, "reason": "reminded recently"})
            continue
        dest = _destinations(u, {**DEFAULTS, "code_whatsapp": cfg["reminder_whatsapp"], "code_email": cfg["reminder_email"]})
        if not dest["mobile"] and not dest["email"]:
            skipped.append({"employee_id": eid, "reason": "no e-mail / mobile"})
            continue
        text = _remind_text((u.get("name") or "").split(" ")[0].title() or "there")
        try:
            if dest["mobile"]:
                from routes.whatsapp_service import send_whatsapp_text
                await send_whatsapp_text(dest["mobile"], text, context={"module": "routes.password_progress", "kind": "password_reminder", "employee_id": eid})
            if dest["email"]:
                from routes.email_service import send_email
                await send_email([dest["email"]], "[Nishka One] Please set your own password",
                                 f"<div style='font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#374151;max-width:520px'><p>{html.escape(text)}</p></div>")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[password-reminder] {eid}: {e}")
        ch = [c for c, on in (("whatsapp", dest["mobile"]), ("email", dest["email"])) if on]
        await db.password_reminders.insert_one({"employee_id": eid, "at": _now(), "channels": ch, "by": by})
        sent.append({"employee_id": eid, "channels": ch})
    return {"sent": sent, "skipped": skipped}


@router.post("/password-progress/remind")
async def remind(body: RemindIn, request: Request):
    """One tap: remind the chosen people who have not set their own password (once a day each), on the channels switched on."""
    actor = _hr(request)
    cfg = await settings()
    if not (cfg["reminder_email"] or cfg["reminder_whatsapp"]):
        raise HTTPException(400, "Switch on e-mail or WhatsApp reminders first")
    ids = list(dict.fromkeys(str(x).strip() for x in body.employee_ids if str(x).strip()))[:300]
    out = await send_password_reminders(ids, actor.get("employee_id"))
    await log_audit(employee_id=actor.get("employee_id"), action="password_reminders_sent", details=f"{len(out['sent'])} sent, {len(out['skipped'])} skipped")
    return out


# ── pt.531 — App-launched daily jobs (run by routes/scheduled_jobs) ──────────
async def run_password_auto_reminders() -> dict:
    cfg = await settings()
    if not cfg["app_launched"]:
        return {"skipped": "app not launched"}
    ids = [r["employee_id"] for r in await _progress_rows() if r["status"] == "pending"][:200]
    out = await send_password_reminders(ids, "auto", gap_hours=46)
    return {"sent": len(out["sent"]), "skipped": len(out["skipped"])}


def race_text(first: str, mine: list, board: list) -> str:
    lead = board[0]
    lines = [f"🏁 Branch Password Race · {(_now() + timedelta(hours=4)).strftime('%d/%m')}", f"Hi {first},"]
    for b in mine:
        more = f" +{b['pending_count'] - 8} more" if b["pending_count"] > 8 else ""
        lines.append(f"*{b['branch']}* is #{b['rank']} of {len(board)} — {b['done']}/{b['total']} done ({b['pct']}%). Still to set: {', '.join(b['pending'][:8])}{more}.")
    lines.append(f"Leader: {lead['branch']} {lead['pct']}%. Ask your team to sign in to Nishka One and set their own password today.")
    return "\n".join(lines)


async def run_race_updates() -> dict:
    """Each store manager: their store's rank, % done and who is still pending (only stores with someone pending)."""
    cfg = await settings()
    if not cfg["app_launched"]:
        return {"skipped": "app not launched"}
    from helpers.branch_scope import normalize_branch
    from helpers.notifications import create_bulk_notifications
    from routes.whatsapp_service import send_whatsapp_text
    board = race_board(await _progress_rows())
    by_branch = {normalize_branch(b["branch"]): b for b in board}
    heads: dict = {}
    async for br in db.branches.find({"status": {"$ne": "inactive"}, "manager_id": {"$nin": [None, ""]}}, {"_id": 0, "branch_id": 1, "name": 1, "manager_id": 1}):
        b = by_branch.get(normalize_branch(br.get("branch_id") or br.get("name") or ""))
        if b and b["pending_count"]:
            heads.setdefault(str(br["manager_id"]), []).append(b)
    sent = []
    for eid, mine in heads.items():
        u = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, **{k: 1 for k in CONTACT}})
        if not u:
            continue
        text = race_text((u.get("name") or "").split(" ")[0].title() or "there", mine, board)
        dest = _destinations(u, {**DEFAULTS, "code_whatsapp": True, "code_email": False})
        try:
            if dest["mobile"]:
                await send_whatsapp_text(dest["mobile"], text, context={"module": "routes.password_progress", "kind": "password_race", "employee_id": eid})
            await create_bulk_notifications([eid], "Branch Password Race", text.split("\n", 2)[-1][:240], "password_race", "password_race", eid)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[password-race] {eid}: {e}")
        sent.append({"employee_id": eid, "stores": [b["branch"] for b in mine]})
    return {"sent": len(sent), "managers": sent}


# ── pt.531 — fix a wrong mobile / e-mail straight from the failed-code card ──
async def _contact_view(eid: str) -> dict:
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, **{k: 1 for k in CONTACT}})
    if not u:
        raise HTTPException(404, "Employee not found")
    from routes.otp_auth import _choose_otp_mobile
    raw, field = _choose_otp_mobile(u)
    dest = _destinations(u, {**DEFAULTS, "code_whatsapp": True, "code_email": True})
    return {**{k: u.get(k) for k in ("employee_id", "name", *CONTACT)}, "mobile_field": {"official": "official_mobile", "personal": "personal_mobile", "mobile": "mobile_number"}.get(field, "official_mobile"),
            "mobile_raw": raw, "code_goes_to": dest["mobile"], "email_used": dest["email"]}


@router.get("/signin-security/contact/{eid}")
async def get_contact(eid: str, request: Request):
    _hr(request)
    return await _contact_view(eid)


class ContactIn(BaseModel):
    mobile: Optional[str] = None
    email: Optional[str] = None


@router.put("/signin-security/contact/{eid}")
async def put_contact(eid: str, body: ContactIn, request: Request):
    """HR / IT / Super Admin / 007: correct the mobile the sign-in code goes to (saved with its country code) or the e-mail."""
    import re
    from helpers.email_settings import normalize_phone_intl
    from helpers.security_alerts import login_alert_email
    actor = _hr(request)
    if await _test_actor(actor) and not await db.users.find_one({"employee_id": eid, "is_test_account": True}, {"_id": 1}):
        raise HTTPException(404, "Employee not found")   # pt.637 — a QA test account only ever changes QA test accounts
    cur = await _contact_view(eid)
    patch, notes = {}, []
    if body.mobile is not None:
        m = normalize_phone_intl(body.mobile.strip(), nationality=cur.get("nationality")) or ""
        if not re.fullmatch(r"\+\d{10,15}", m) or (m.startswith("+971") and not re.fullmatch(r"\+9715\d{8}", m)):
            raise HTTPException(400, "Type the mobile with its country code, e.g. +971501234567 or +919876543210")
        patch[cur["mobile_field"]] = m
        notes.append(f"mobile {cur['mobile_field']}: {(cur.get('mobile_raw') or '—')} → {m}")
    if body.email is not None:
        e = body.email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", e):
            raise HTTPException(400, "Type a valid e-mail address")
        field = "work_email" if login_alert_email({"work_email": e})[1] == "official" else "personal_email"
        patch[field] = e
        notes.append(f"{field}: {cur.get(field) or '—'} → {e}")
    if not patch:
        raise HTTPException(400, "Nothing to change")
    await db.users.update_one({"employee_id": eid}, {"$set": {**patch, "updated_at": _now().isoformat()}})
    await db.signin_contact_fixes.insert_one({"employee_id": eid, "at": _now().isoformat(), "by": actor.get("employee_id"), "changes": notes})
    await log_audit(employee_id=actor.get("employee_id"), action="signin_contact_fixed", details=f"{eid}: " + "; ".join(notes))
    return await _contact_view(eid)


# ── pt.637 — staff with no e-mail on file: their sign-in codes still go by WhatsApp ──
async def _test_actor(actor: dict) -> bool:
    return bool(await db.users.find_one({"employee_id": str(actor.get("employee_id") or ""), "is_test_account": True}, {"_id": 1}))


async def no_email_people(test: bool) -> List[dict]:
    """Active staff whose profile has no usable e-mail: a sign-in code can only reach them by WhatsApp (or not at all). QA accounts only for a QA viewer."""
    from helpers.security_alerts import login_alert_email
    out = []
    async for u in db.users.find({"is_active": {"$ne": False}, "status": {"$ne": "inactive"}, "is_test_account": True if test else {"$ne": True}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "department": 1, "designation": 1, **{k: 1 for k in CONTACT}}):
        addr, kind = login_alert_email(u)
        if addr:
            continue
        out.append({"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "branch": u.get("branch_id") or "", "department": u.get("department") or "",
                    "designation": u.get("designation") or "", "mobile": _destinations(u, {**DEFAULTS, "code_whatsapp": True, "code_email": True})["mobile"],
                    "mistyped": str(kind)[5:] if str(kind).startswith("typo:") else ""})
    return sorted(out, key=lambda x: (x["branch"], x["name"]))


@router.get("/signin-security/no-email")
async def no_email(request: Request):
    """HR / IT / Super Admin / 007: the list, so an e-mail can be added (PUT /signin-security/contact/{eid}) and the codes stop going by WhatsApp."""
    actor = _hr(request)
    rows = await no_email_people(await _test_actor(actor))
    return {"count": len(rows), "no_mobile": sum(1 for r in rows if not r["mobile"]), "rows": rows, "email_first": bool((await settings())["code_email_first"])}


# ── pt.530 — Code delivery report (HR): sign-in codes that did not reach WhatsApp / e-mail ──
def _why(err: str) -> str:
    from routes.whatsapp_delivery import plain_reason
    return plain_reason(err)


def _failed(r: dict, channel: str) -> bool:
    if channel == "E-mail":
        return not r.get("success") and not r.get("suppressed")
    return r.get("tick") in ("failed", "undelivered", "rejected") and not r.get("recovered") or (r.get("suppressed") and r.get("error") == "muted_by_preference")


@router.get("/signin-security/delivery-report")
async def delivery_report(request: Request, days: int = 7):
    """HR / IT / Super Admin / 007: people whose LAST sign-in code on a channel did not arrive — one line per person + channel.
    pt.532 — counts people (not attempts); a later code that arrived clears the line; failures to a number / e-mail that is no
    longer on the profile (old numbers) are left out unless HR fixed it from this card."""
    _hr(request)
    days = max(1, min(int(days or 7), 30))
    since = (_now() - timedelta(days=days)).isoformat()
    from routes.whatsapp_delivery import SEND_LOG, _phone_index, receipts_connected, ticks_for, _mask as _mask_phone
    conn = await receipts_connected()
    wa = [r async for r in db[SEND_LOG].find({"source": {"$in": list(CODE_SOURCES)}, "kind": {"$ne": "new_device_alert"}, "sent_at": {"$gte": since}},
                                             {"_id": 0, "message": 0}).sort("sent_at", -1).limit(3000)][::-1]
    wa = await ticks_for(wa, conn["connected"])
    mails = [r async for r in db[EMAIL_LOG].find({"sent_at": {"$gte": since}}, {"_id": 0}).sort("sent_at", -1).limit(3000)][::-1]
    attempts = [{"employee_id": r.get("employee_id"), "phone": r.get("phone"), "channel": "WhatsApp", "to": r.get("phone_masked"), "at": r.get("sent_at"),
                 "failed": _failed(r, "WhatsApp"), "problem": _why(r.get("tick_error") or r.get("error") or r.get("tick"))} for r in wa]
    attempts += [{"employee_id": r.get("employee_id"), "channel": "E-mail", "to": r.get("to_masked"), "at": r.get("sent_at"),
                  "failed": _failed(r, "E-mail"), "problem": _why(r.get("error"))} for r in mails if not r.get("suppressed")]
    idx = await _phone_index(sorted({a["phone"] for a in attempts if a.get("phone") and a["failed"]}), [a["employee_id"] for a in attempts if a.get("employee_id")])
    groups: dict = {}
    for a in attempts:
        who = idx.get("#" + str(a.get("employee_id") or "")) or idx.get(a.get("phone") or "") or {}
        eid = a.get("employee_id") or who.get("employee_id") or ""
        g = groups.setdefault((eid or a["to"], a["channel"]), {"employee_id": eid, "name": who.get("name") or "(unknown number)", "channel": a["channel"], "to": a["to"],
                                                              "times": 0, "first_at": None, "last_at": a["at"], "problem": "", "last_ok": False})
        g["last_ok"] = not a["failed"]
        if a["failed"]:
            g["times"] += 1
            g["first_at"] = g["first_at"] or a["at"]
            g.update({"last_at": a["at"], "problem": a["problem"], "to": a["to"]})
    open_rows = [g for g in groups.values() if g["times"] and not g["last_ok"]]
    eids = [g["employee_id"] for g in open_rows if g["employee_id"]]
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": eids}}, {"_id": 0, "employee_id": 1, "branch_id": 1, "designation": 1, **{k: 1 for k in CONTACT}})}
    last_in = {r["_id"]: _utc(r["at"]) async for r in db.sessions.aggregate([{"$match": {"employee_id": {"$in": eids}}}, {"$group": {"_id": "$employee_id", "at": {"$max": "$created_at"}}}])}
    fixes = {r["_id"]: r["at"] async for r in db.signin_contact_fixes.aggregate([{"$match": {"employee_id": {"$in": eids}}}, {"$group": {"_id": "$employee_id", "at": {"$max": "$at"}}}])}
    rows, old = [], 0
    for g in sorted(open_rows, key=lambda g: g["last_at"], reverse=True):
        u, li = users.get(g["employee_id"]) or {}, last_in.get(g["employee_id"])
        dest = _destinations(u, {**DEFAULTS, "code_whatsapp": True, "code_email": True}) if u else {"mobile": "", "email": ""}
        now_to = (_mask_phone(dest["mobile"]) if dest["mobile"] else "") if g["channel"] == "WhatsApp" else (_mask_email(dest["email"]) if dest["email"] else "")
        moved = bool(u and now_to and now_to != g["to"])
        fixed_here = bool(moved and fixes.get(g["employee_id"]) and fixes[g["employee_id"]] >= g["last_at"])
        if moved and not fixed_here:
            old += 1  # the code now goes to a different number / e-mail — an old number, not a problem any more
            continue
        g.pop("last_ok", None)
        g.update({"branch": u.get("branch_id"), "designation": u.get("designation"), "signed_in_after": bool(li and _utc(g["last_at"]) and li > _utc(g["last_at"])),
                  "now_goes_to": now_to, "fixed": fixed_here, "fixed_at": fixes.get(g["employee_id"])})
        rows.append(g)
    rows = rows[:60]
    people = {g["employee_id"] or g["to"] for g in rows}
    open_people = {g["employee_id"] or g["to"] for g in rows if not g["fixed"]}
    return {"days": days, "summary": {"codes_sent": len(wa) + len(mails), "not_delivered": len(open_people), "people": len(people),
                                      "fixed": len(people - open_people), "old_numbers_skipped": old},
            "receipts_connected": conn["connected"], "rows": rows}
