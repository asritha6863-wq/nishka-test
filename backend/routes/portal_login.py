# pt.528 — Admin portal sign-in = Employee ID + password, then a 6-digit WhatsApp code (every time).
# QA test accounts (is_test_account, no mobile) skip the code so automated checks keep working.
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pymongo import ReturnDocument

from database import db
from helpers.audit import log_audit
from helpers.auth import hash_password, verify_password
from helpers.email_settings import normalize_phone_intl
from routes.auth import UserLogin, build_session_payload, password_user
from routes.otp_auth import OTP_MAX_VERIFY_ATTEMPTS, OTP_RESEND_COOLDOWN_SECONDS, OTP_TTL_SECONDS, _choose_otp_mobile, _client_ip, _mask_phone, _safety_mode

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/portal-login", tags=["portal-login"])
COL = "portal_login_challenges"
MAX_RESENDS = 3
_indexed = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def _send(mobile: str, code: str) -> None:
    try:
        from routes.whatsapp_service import send_whatsapp_text
        await send_whatsapp_text(mobile, f"Your Nishka One admin portal code is {code}. It expires in 5 minutes. Do not share this code with anyone.")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[portal-login] whatsapp send failed: {e}")


def _reply(ch: dict, code: str = "") -> dict:
    out = {"otp_required": True, "challenge_id": ch["challenge_id"], "masked_phone": _mask_phone(ch["mobile"]), "name": ch.get("name"),
           "expires_in_seconds": max(0, int((_utc(ch["expires_at"]) - _now()).total_seconds()))}
    if _safety_mode() and code:
        out["dev_otp"] = code  # preview only — real WhatsApp is suppressed there
    return out


class StartIn(BaseModel):
    employee_id: str
    password: str


@router.post("/start")
async def start(body: StartIn, request: Request):
    """Step 1: the password. Right → a WhatsApp code goes to the official mobile and a challenge id comes back."""
    user, ip = await password_user(UserLogin(employee_id=body.employee_id, password=body.password), request)
    if user.get("is_test_account"):
        return await build_session_payload(user, ip, "Portal login (QA test account — no WhatsApp step)", request, "portal")
    raw, _ = _choose_otp_mobile(user)
    mobile = normalize_phone_intl(raw) if raw else ""
    if not mobile or len(mobile) < 8:
        raise HTTPException(409, "The admin portal needs a WhatsApp code, but there is no valid mobile number on your profile. Please ask HR to add your official mobile.")
    global _indexed
    if not _indexed:
        await db[COL].create_index("expires_at", expireAfterSeconds=3600)
        _indexed = True
    code = "".join(secrets.choice("0123456789") for _ in range(6))
    now = _now()
    await db[COL].update_many({"employee_id": user["employee_id"], "used": False}, {"$set": {"used": True}})
    ch = {"challenge_id": secrets.token_urlsafe(24), "employee_id": user["employee_id"], "name": (user.get("name") or "").split(" ")[0].title(),
          "mobile": mobile, "code_hash": hash_password(code), "created_at": now, "sent_at": now, "expires_at": now + timedelta(seconds=OTP_TTL_SECONDS),
          "attempts": 0, "used": False, "ip": ip}
    await db[COL].insert_one(dict(ch))
    await _send(mobile, code)
    await log_audit(employee_id=user["employee_id"], action="portal_otp_sent", details=f"Portal sign-in code sent to {_mask_phone(mobile)}", ip_address=ip)
    return _reply(ch, code)


class VerifyIn(BaseModel):
    challenge_id: str
    code: str


async def _live(challenge_id: str) -> dict:
    ch = await db[COL].find_one({"challenge_id": challenge_id, "used": False}, {"_id": 0})
    if not ch:
        raise HTTPException(400, "This code is no longer valid. Please sign in again.")
    if _now() > _utc(ch["expires_at"]):
        await db[COL].update_one({"challenge_id": challenge_id}, {"$set": {"used": True}})
        raise HTTPException(400, "This code has expired. Please sign in again.")
    return ch


@router.post("/verify")
async def verify(body: VerifyIn, request: Request):
    """Step 2: the WhatsApp code → the portal session (and the one-time password change if still due)."""
    await _live(body.challenge_id.strip())
    ip = _client_ip(request)
    # count the try atomically first, so parallel guesses can't share one attempt
    ch = await db[COL].find_one_and_update({"challenge_id": body.challenge_id.strip(), "used": False, "attempts": {"$lt": OTP_MAX_VERIFY_ATTEMPTS}},
                                           {"$inc": {"attempts": 1}}, return_document=ReturnDocument.AFTER)
    if not ch:
        raise HTTPException(429, "Too many tries. Please sign in again.")
    if not verify_password(body.code.strip(), ch["code_hash"]):
        left = OTP_MAX_VERIFY_ATTEMPTS - int(ch["attempts"])
        if left <= 0:
            await db[COL].update_one({"challenge_id": ch["challenge_id"]}, {"$set": {"used": True}})
        await log_audit(employee_id=ch["employee_id"], action="portal_otp_failed", details="Incorrect portal sign-in code", ip_address=ip)
        if left <= 0:
            raise HTTPException(429, "Incorrect code — that was the last try. Please sign in again.")
        raise HTTPException(401, f"Incorrect code. {left} attempt(s) left.")
    if not await db[COL].find_one_and_update({"challenge_id": ch["challenge_id"], "used": False}, {"$set": {"used": True, "verified_at": _now()}}):
        raise HTTPException(400, "This code is no longer valid. Please sign in again.")
    user = await db.users.find_one({"employee_id": ch["employee_id"]})
    if not user or user.get("is_active") is False:
        raise HTTPException(403, "Your account has been disabled. Please contact your administrator.")
    return await build_session_payload(user, ip, "Portal login (password + WhatsApp code)", request, "portal")


class ResendIn(BaseModel):
    challenge_id: str


@router.post("/resend")
async def resend(body: ResendIn, request: Request):
    ch = await _live(body.challenge_id.strip())
    if int(ch.get("resends") or 0) >= MAX_RESENDS:
        raise HTTPException(429, "That's the most codes for one sign-in. Please go back and sign in again.")
    wait = OTP_RESEND_COOLDOWN_SECONDS - (_now() - _utc(ch["sent_at"])).total_seconds()
    if wait > 0:
        raise HTTPException(429, f"Please wait {int(wait) or 1}s before asking for another code.")
    code, now = "".join(secrets.choice("0123456789") for _ in range(6)), _now()
    upd = {"code_hash": hash_password(code), "sent_at": now, "expires_at": now + timedelta(seconds=OTP_TTL_SECONDS), "attempts": 0, "resends": int(ch.get("resends") or 0) + 1}
    await db[COL].update_one({"challenge_id": ch["challenge_id"]}, {"$set": upd})
    await _send(ch["mobile"], code)
    await log_audit(employee_id=ch["employee_id"], action="portal_otp_sent", details=f"Portal sign-in code re-sent to {_mask_phone(ch['mobile'])}", ip_address=_client_ip(request))
    return _reply({**ch, **upd}, code)
