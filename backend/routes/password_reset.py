# ruff: noqa: E501
"""pt.318 — "Forgot password" self-service (OTP-verified).

  POST /api/auth/password-reset/request   {employee_id}            → WhatsApp code to the registered mobile (reuses the OTP login store, purpose=reset)
  POST /api/auth/password-reset/verify    {employee_id, code}      → single-use opaque reset ticket (10 min, HMAC digest stored, never the ticket)
  POST /api/auth/password-reset/complete  {employee_id, reset_ticket, new_password, confirm_password}
                                           → policy-checked new password, every other session signed out, fresh session returned
Internal staff app: employee IDs are not secret, so the request step keeps the OTP-login behaviour (masked phone shown) instead of a
blind generic reply. Codes/tickets are never logged or stored in clear."""
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from helpers.auth import hash_password, verify_password, validate_password_strength, is_weak_new_password
from helpers.audit import log_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth/password-reset", tags=["password-reset"])

TICKETS = "password_reset_tickets"
TICKET_TTL = timedelta(minutes=10)
MAX_PER_HOUR = 5  # reset requests per account per hour


class ResetRequest(BaseModel):
    employee_id: str = Field(min_length=1, max_length=40)


class ResetVerify(BaseModel):
    employee_id: str = Field(min_length=1, max_length=40)
    code: str = Field(pattern=r"^\d{6}$")


class ResetComplete(BaseModel):
    employee_id: str = Field(min_length=1, max_length=40)
    reset_ticket: str = Field(min_length=30, max_length=200)
    new_password: str = Field(min_length=1, max_length=256)
    confirm_password: str = Field(min_length=1, max_length=256)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _digest(ticket: str) -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise HTTPException(status_code=500, detail="Server secret missing")
    return hmac.new(f"reset:{secret}".encode(), ticket.encode(), hashlib.sha256).hexdigest()


async def _indexes():
    try:
        await db[TICKETS].create_index("expires_at", expireAfterSeconds=0)
        await db[TICKETS].create_index([("ticket_hash", 1)], unique=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("[pw-reset] index: %s", e)


@router.post("/request")
async def request_reset(body: ResetRequest, request: Request = None):
    """Send the 6-digit code — by e-mail, WhatsApp only without an e-mail on file (pt.636; same store/cooldown as OTP login, tagged purpose=reset)."""
    from routes.otp_auth import request_otp, OtpRequest, OTP_COLLECTION, _client_ip
    eid = body.employee_id.strip()
    since = _now() - timedelta(hours=1)
    if await db[OTP_COLLECTION].count_documents({"employee_id": eid, "purpose": "reset", "created_at": {"$gte": since}}) >= MAX_PER_HOUR:
        raise HTTPException(429, "Too many reset codes requested for this account. Please try again in an hour or ask IT.")
    resp = await request_otp(OtpRequest(employee_id=eid), request)
    await db[OTP_COLLECTION].update_many({"employee_id": eid, "used": False}, {"$set": {"purpose": "reset"}})
    await log_audit(employee_id=eid, action="password_reset_requested", details=f"Forgot-password code sent to {resp.get('masked_phone')}", ip_address=_client_ip(request))
    return {**resp, "purpose": "reset"}


@router.post("/verify")
async def verify_reset(body: ResetVerify, request: Request = None):
    """Check the code; mint a single-use reset ticket (only its HMAC digest is stored)."""
    from routes.otp_auth import OTP_COLLECTION, OTP_MAX_VERIFY_ATTEMPTS, _as_utc, _client_ip
    await _indexes()
    eid = body.employee_id.strip()
    now = _now()
    otp = await db[OTP_COLLECTION].find_one({"employee_id": eid, "used": False, "purpose": "reset"}, sort=[("created_at", -1)])
    if not otp:
        raise HTTPException(400, "No active reset code found. Please request a new code.")
    if now > _as_utc(otp.get("expires_at")):
        await db[OTP_COLLECTION].update_one({"_id": otp["_id"]}, {"$set": {"used": True}})
        raise HTTPException(400, "This code has expired. Please request a new code.")
    attempts = int(otp.get("attempts", 0)) + 1
    if attempts > OTP_MAX_VERIFY_ATTEMPTS or not verify_password(body.code, otp["code_hash"]):
        remaining = max(0, OTP_MAX_VERIFY_ATTEMPTS - attempts)
        await db[OTP_COLLECTION].update_one({"_id": otp["_id"]}, {"$set": {"attempts": attempts, **({"used": True} if remaining <= 0 else {})}})
        await log_audit(employee_id=eid, action="password_reset_code_failed", details="Incorrect reset code", ip_address=_client_ip(request))
        if remaining <= 0:
            raise HTTPException(429, "Too many incorrect attempts. Please request a new code.")
        raise HTTPException(401, f"Incorrect code. {remaining} attempt(s) remaining.")
    # consume atomically — two parallel verifications cannot both mint a ticket
    claimed = await db[OTP_COLLECTION].find_one_and_update({"_id": otp["_id"], "used": False}, {"$set": {"used": True, "verified_at": now}})
    if not claimed:
        raise HTTPException(400, "This code was already used. Please request a new code.")
    ticket = secrets.token_urlsafe(32)
    await db[TICKETS].insert_one({"employee_id": eid, "ticket_hash": _digest(ticket), "created_at": now, "expires_at": now + TICKET_TTL, "used_at": None})
    return {"reset_ticket": ticket, "expires_in": int(TICKET_TTL.total_seconds())}


@router.post("/complete")
async def complete_reset(body: ResetComplete, request: Request = None):
    """Set the new password (company policy + no DOB/all-digit), sign out every other session, return a fresh one."""
    from routes.auth import build_session_payload
    from helpers.session_auth import bump_session_epoch
    from routes.otp_auth import _client_ip
    eid = body.employee_id.strip()
    if not secrets.compare_digest(body.new_password, body.confirm_password):
        raise HTTPException(400, "The two passwords do not match.")
    user = await db.users.find_one({"employee_id": eid})
    if not user or user.get("is_active") is False:
        raise HTTPException(400, "Invalid or expired reset ticket.")
    now = _now()
    claimed = await db[TICKETS].find_one_and_update({"employee_id": eid, "ticket_hash": _digest(body.reset_ticket), "used_at": None, "expires_at": {"$gt": now}}, {"$set": {"used_at": now}})
    if not claimed:
        raise HTTPException(400, "Invalid or expired reset ticket. Please start again.")
    v = validate_password_strength(body.new_password)
    if not v["is_valid"]:
        # give the ticket back — the person only mistyped the policy
        await db[TICKETS].update_one({"_id": claimed["_id"]}, {"$set": {"used_at": None}})
        raise HTTPException(status_code=400, detail={"message": "Password does not meet requirements", "errors": v["errors"]})
    weak = is_weak_new_password(body.new_password, user.get("date_of_birth"))
    if weak:
        await db[TICKETS].update_one({"_id": claimed["_id"]}, {"$set": {"used_at": None}})
        raise HTTPException(status_code=400, detail={"message": weak, "errors": [weak]})
    await db.users.update_one({"employee_id": eid}, {"$set": {"password": hash_password(body.new_password), "must_change_password": False, "password_changed_at": now, "password_reset_via": "whatsapp_otp"}})
    await bump_session_epoch(eid)
    await log_audit(employee_id=eid, action="password_reset_completed", details="Password set via forgot-password (one-time code); other sessions signed out", ip_address=_client_ip(request))
    user = await db.users.find_one({"employee_id": eid})
    payload = await build_session_payload(user, _client_ip(request), "Signed in after password reset", request, "password-reset")
    payload["must_change_password"] = False
    return payload
