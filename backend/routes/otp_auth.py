"""Mobile-number OTP login — delivered over WhatsApp (Engati/ConnectPanels).

An ADDITIONAL login path alongside Employee ID + password. A staff member enters
their registered mobile number, receives a 6-digit one-time code on WhatsApp, and
signs in. Token-less like the password login — returns the SAME {user,
session_policy} payload so the client session flow is identical.

Security notes:
  • Codes are bcrypt-hashed at rest, single-use, expire in 5 minutes.
  • A MongoDB TTL index auto-purges expired codes.
  • Resend cooldown (45s) + max 5 verify attempts per code.
  • On preview pods (SAFETY_MODE) the real WhatsApp send is suppressed, so the
    code is returned as `dev_otp` for testing ONLY. It is NEVER exposed on prod.
"""
import os
import logging
import secrets as _secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.auth import hash_password, verify_password
from helpers.email_settings import normalize_phone_intl
from helpers.audit import log_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth/otp", tags=["Auth"])

OTP_COLLECTION = "login_otps"
OTP_LENGTH = 6
OTP_TTL_SECONDS = 300              # 5 minutes
OTP_RESEND_COOLDOWN_SECONDS = 45
OTP_MAX_VERIFY_ATTEMPTS = 5

_indexes_ready = False


def _safety_mode() -> bool:
    return os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")


def _mask_phone(phone: str) -> str:
    p = str(phone or "")
    if len(p) <= 5:
        return p
    return p[:4] + "•" * (len(p) - 7) + p[-3:]


def _client_ip(request: Request | None) -> str:
    if not request:
        return ""
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "")


async def _ensure_indexes():
    global _indexes_ready
    if _indexes_ready:
        return
    try:
        await db[OTP_COLLECTION].create_index("expires_at", expireAfterSeconds=0)
        await db[OTP_COLLECTION].create_index("mobile_number")
        _indexes_ready = True
    except Exception as e:
        logger.warning(f"[otp] index create skipped: {e}")


async def _find_active_users_by_mobile(mobile_norm: str) -> list:
    """Match ACTIVE users whose stored mobile normalises to the same E.164."""
    matches = []
    proj = {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1, "is_active": 1}
    async for u in db.users.find({"mobile_number": {"$nin": ["", None]}}, proj):
        if u.get("is_active") is False:
            continue
        if normalize_phone_intl(u.get("mobile_number")) == mobile_norm:
            matches.append(u)
    return matches


def _as_utc(dt):
    if dt is not None and getattr(dt, "tzinfo", None) is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class OtpRequest(BaseModel):
    mobile_number: str


@router.post("/request")
async def request_otp(body: OtpRequest, request: Request = None):
    """Send a 6-digit WhatsApp login code to a staff member's registered mobile."""
    await _ensure_indexes()
    mobile = normalize_phone_intl(body.mobile_number)
    if not mobile or len(mobile) < 8:
        raise HTTPException(400, "Enter a valid mobile number including country code (e.g. +9715XXXXXXXX).")

    users = await _find_active_users_by_mobile(mobile)
    if not users:
        raise HTTPException(404, "No active Nishka account is linked to this mobile number. Please sign in with your Employee ID + password, or ask HR to update your number.")
    if len(users) > 1:
        raise HTTPException(409, "This mobile number is linked to more than one account. Please sign in with your Employee ID + password.")

    user = users[0]
    eid = user.get("employee_id")
    now = datetime.now(timezone.utc)

    # Resend cooldown — throttle repeated requests for the same number.
    last = await db[OTP_COLLECTION].find_one({"mobile_number": mobile}, sort=[("created_at", -1)])
    if last and last.get("created_at") and not last.get("used"):
        elapsed = (now - _as_utc(last["created_at"])).total_seconds()
        if 0 <= elapsed < OTP_RESEND_COOLDOWN_SECONDS:
            wait = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed) or 1
            raise HTTPException(429, f"Please wait {wait}s before requesting another code.")

    code = "".join(_secrets.choice("0123456789") for _ in range(OTP_LENGTH))
    # Invalidate any outstanding codes, then store the new one.
    await db[OTP_COLLECTION].update_many({"mobile_number": mobile, "used": False}, {"$set": {"used": True}})
    await db[OTP_COLLECTION].insert_one({
        "mobile_number": mobile,
        "employee_id": eid,
        "code_hash": hash_password(code),
        "created_at": now,
        "expires_at": now + timedelta(seconds=OTP_TTL_SECONDS),
        "attempts": 0,
        "used": False,
    })

    # Deliver over WhatsApp (single-line — Engati/Meta drop messages with newlines).
    msg = (f"Your Nishka One login code is {code}. It expires in 5 minutes. "
           f"Do not share this code with anyone.")
    suppressed = False
    try:
        from routes.whatsapp_service import send_whatsapp_text
        res = await send_whatsapp_text(mobile, msg)
        suppressed = bool(res.get("suppressed"))
    except Exception as e:
        logger.warning(f"[otp] whatsapp send failed: {e}")

    await log_audit(employee_id=eid, action="otp_requested",
                    details=f"Login OTP sent to mobile {_mask_phone(mobile)}",
                    ip_address=_client_ip(request))

    resp = {
        "sent": True,
        "masked_phone": _mask_phone(mobile),
        "name": user.get("name"),
        "expires_in_seconds": OTP_TTL_SECONDS,
        "channel": "whatsapp",
    }
    if _safety_mode():
        resp["dev_otp"] = code
        resp["dev_note"] = "SAFETY_MODE (preview): real WhatsApp send suppressed; code returned for testing only."
    return resp


class OtpVerify(BaseModel):
    mobile_number: str
    code: str


@router.post("/verify")
async def verify_otp(body: OtpVerify, request: Request = None):
    """Verify a WhatsApp login code and sign the user in (token-less)."""
    mobile = normalize_phone_intl(body.mobile_number)
    code = (body.code or "").strip()
    if not mobile or not code:
        raise HTTPException(400, "Mobile number and code are required.")

    now = datetime.now(timezone.utc)
    otp = await db[OTP_COLLECTION].find_one({"mobile_number": mobile, "used": False},
                                            sort=[("created_at", -1)])
    if not otp:
        raise HTTPException(400, "No active code found. Please request a new code.")

    if now > _as_utc(otp.get("expires_at")):
        await db[OTP_COLLECTION].update_one({"_id": otp["_id"]}, {"$set": {"used": True}})
        raise HTTPException(400, "This code has expired. Please request a new code.")

    attempts = int(otp.get("attempts", 0)) + 1
    if attempts > OTP_MAX_VERIFY_ATTEMPTS:
        await db[OTP_COLLECTION].update_one({"_id": otp["_id"]}, {"$set": {"used": True}})
        raise HTTPException(429, "Too many incorrect attempts. Please request a new code.")

    if not verify_password(code, otp["code_hash"]):
        remaining = OTP_MAX_VERIFY_ATTEMPTS - attempts
        upd = {"attempts": attempts}
        if remaining <= 0:
            upd["used"] = True
        await db[OTP_COLLECTION].update_one({"_id": otp["_id"]}, {"$set": upd})
        await log_audit(employee_id=otp.get("employee_id"), action="otp_failed",
                        details="Incorrect OTP", ip_address=_client_ip(request))
        if remaining <= 0:
            raise HTTPException(429, "Incorrect code — that was your last attempt. Please request a new code.")
        raise HTTPException(401, f"Incorrect code. {remaining} attempt(s) remaining.")

    # Success — consume the code.
    await db[OTP_COLLECTION].update_one({"_id": otp["_id"]}, {"$set": {"used": True, "verified_at": now}})

    user = await db.users.find_one({"employee_id": otp["employee_id"]})
    if not user:
        raise HTTPException(404, "Account not found.")
    if user.get("is_active") is False:
        await log_audit(employee_id=otp["employee_id"], action="login_blocked",
                        details="Account is disabled (OTP login)", ip_address=_client_ip(request))
        raise HTTPException(403, "Your account has been disabled. Please contact your administrator.")

    # pt.142 — password policy: force DOB-default users to change on OTP login too.
    _must_change = user.get("must_change_password", False)
    if not _must_change:
        from helpers.auth import still_on_dob_default
        _pol = await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})
        if _pol and (_pol.get("config") or {}).get("enforce_dob_change") and still_on_dob_default(user.get("password"), user.get("date_of_birth")):
            _must_change = True
            await db.users.update_one({"employee_id": otp["employee_id"]}, {"$set": {"must_change_password": True}})

    user["id"] = str(user["_id"])
    user.pop("_id", None)
    user.pop("password", None)
    if not user.get("email"):
        user["email"] = user.get("work_email") or user.get("personal_email") or None

    await log_audit(employee_id=otp["employee_id"], action="login",
                    details=f"Login successful via mobile OTP - {user.get('name','')} ({user.get('role','')})",
                    ip_address=_client_ip(request))

    from routes.auth import _load_or_init_session_policy
    policy = await _load_or_init_session_policy()
    return {
        "user": user,
        "message": "Login successful",
        "must_change_password": _must_change,
        "session_policy": policy,
    }
