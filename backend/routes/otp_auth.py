"""Employee-ID OTP login — delivered over WhatsApp (Engati/ConnectPanels).

An ADDITIONAL login path alongside Employee ID + password. A staff member enters
their **Employee ID**; the system looks up their profile and sends a 6-digit
one-time code over WhatsApp to their OFFICIAL mobile first, falling back to their
PERSONAL mobile only when no official number is on file (pt.177, Model B). Token-
less like the password login — returns the SAME {user, session_policy} payload so
the client session flow is identical.

Delivery rule (integration_expert playbook): pick exactly ONE destination —
official → personal → legacy `mobile_number`. Never fall back to another number
because a WhatsApp send failed (that could deliver the same live code twice).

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
        await db[OTP_COLLECTION].create_index("employee_id")
        await db[OTP_COLLECTION].create_index("mobile_number")
        _indexes_ready = True
    except Exception as e:
        logger.warning(f"[otp] index create skipped: {e}")


def _choose_otp_mobile(user: dict):
    """pt.177 (Model B) — pick the ONE number the code is sent to.
    Official first; personal only when official is blank; legacy `mobile_number`
    as a final fallback so staff added before the official/personal split can
    still receive a code. Returns (raw_number, channel)."""
    official = (user.get("official_mobile") or "").strip()
    personal = (user.get("personal_mobile") or "").strip()
    legacy = (user.get("mobile_number") or "").strip()
    if official:
        return official, "official"
    if personal:
        return personal, "personal"
    if legacy:
        return legacy, "mobile"
    return "", ""


def _as_utc(dt):
    if dt is not None and getattr(dt, "tzinfo", None) is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class OtpRequest(BaseModel):
    employee_id: str


@router.post("/request")
async def request_otp(body: OtpRequest, request: Request = None):
    """Send a 6-digit WhatsApp login code to a staff member's OFFICIAL mobile
    (falling back to personal → legacy) after looking them up by Employee ID."""
    await _ensure_indexes()
    eid = (body.employee_id or "").strip()
    if not eid:
        raise HTTPException(400, "Enter your Employee ID.")

    user = await db.users.find_one(
        {"employee_id": eid},
        {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1,
         "personal_mobile": 1, "mobile_number": 1, "is_active": 1},
    )
    if not user or user.get("is_active") is False:
        raise HTTPException(404, "No active Nishka account was found for that Employee ID. Please check your ID, or sign in with your password.")

    raw_number, channel = _choose_otp_mobile(user)
    if not raw_number:
        raise HTTPException(409, "No mobile number is on file for your account. Please sign in with your Employee ID + password, or ask HR to add your number.")

    mobile = normalize_phone_intl(raw_number)
    if not mobile or len(mobile) < 8:
        raise HTTPException(409, "The mobile number on your profile is invalid. Please ask HR to correct it, or sign in with your password.")

    now = datetime.now(timezone.utc)

    # Resend cooldown — throttle repeated requests for the same account.
    last = await db[OTP_COLLECTION].find_one({"employee_id": eid}, sort=[("created_at", -1)])
    if last and last.get("created_at") and not last.get("used"):
        elapsed = (now - _as_utc(last["created_at"])).total_seconds()
        if 0 <= elapsed < OTP_RESEND_COOLDOWN_SECONDS:
            wait = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed) or 1
            raise HTTPException(429, f"Please wait {wait}s before requesting another code.")

    code = "".join(_secrets.choice("0123456789") for _ in range(OTP_LENGTH))
    # Invalidate any outstanding codes for this account, then store the new one.
    await db[OTP_COLLECTION].update_many({"employee_id": eid, "used": False}, {"$set": {"used": True}})
    await db[OTP_COLLECTION].insert_one({
        "employee_id": eid,
        "mobile_number": mobile,
        "delivery_channel": channel,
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
        # Do NOT retry on another number — that could deliver the live code twice.
        logger.warning(f"[otp] whatsapp send failed: {e}")

    await log_audit(employee_id=eid, action="otp_requested",
                    details=f"Login OTP sent to {channel} mobile {_mask_phone(mobile)}",
                    ip_address=_client_ip(request))

    resp = {
        "sent": True,
        "masked_phone": _mask_phone(mobile),
        "name": user.get("name"),
        "delivery": channel,
        "expires_in_seconds": OTP_TTL_SECONDS,
        "channel": "whatsapp",
    }
    if _safety_mode():
        resp["dev_otp"] = code
        resp["dev_note"] = "SAFETY_MODE (preview): real WhatsApp send suppressed; code returned for testing only."
    return resp


class OtpVerify(BaseModel):
    employee_id: str
    code: str


@router.post("/verify")
async def verify_otp(body: OtpVerify, request: Request = None):
    """Verify a WhatsApp login code and sign the user in (token-less)."""
    eid = (body.employee_id or "").strip()
    code = (body.code or "").strip()
    if not eid or not code:
        raise HTTPException(400, "Employee ID and code are required.")

    now = datetime.now(timezone.utc)
    otp = await db[OTP_COLLECTION].find_one({"employee_id": eid, "used": False},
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
        await log_audit(employee_id=eid, action="otp_failed",
                        details="Incorrect OTP", ip_address=_client_ip(request))
        if remaining <= 0:
            raise HTTPException(429, "Incorrect code — that was your last attempt. Please request a new code.")
        raise HTTPException(401, f"Incorrect code. {remaining} attempt(s) remaining.")

    # Success — consume the code.
    await db[OTP_COLLECTION].update_one({"_id": otp["_id"]}, {"$set": {"used": True, "verified_at": now}})

    user = await db.users.find_one({"employee_id": eid})
    if not user:
        raise HTTPException(404, "Account not found.")
    if user.get("is_active") is False:
        await log_audit(employee_id=eid, action="login_blocked",
                        details="Account is disabled (OTP login)", ip_address=_client_ip(request))
        raise HTTPException(403, "Your account has been disabled. Please contact your administrator.")

    # pt.142 — password policy: force DOB-default users to change on OTP login too.
    _must_change = user.get("must_change_password", False)
    if not _must_change:
        from helpers.auth import still_on_dob_default
        _pol = await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})
        if _pol and (_pol.get("config") or {}).get("enforce_dob_change") and still_on_dob_default(user.get("password"), user.get("date_of_birth")):
            _must_change = True
            await db.users.update_one({"employee_id": eid}, {"$set": {"must_change_password": True}})

    user["id"] = str(user["_id"])
    user.pop("_id", None)
    user.pop("password", None)
    if not user.get("email"):
        user["email"] = user.get("work_email") or user.get("personal_email") or None

    await log_audit(employee_id=eid, action="login",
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
