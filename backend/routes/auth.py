from fastapi import APIRouter, HTTPException, UploadFile, File, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
from bson import ObjectId
import uuid
import logging
import os
import re

from database import db
from helpers.serialize import serialize_doc
from helpers.auth import hash_password, verify_password, validate_password_strength, generate_temporary_password, default_password_from_dob, still_on_dob_default, still_on_default_password, is_weak_new_password
from helpers.audit import log_audit
from helpers.session_auth import (
    issue_token_for, bump_session_epoch, revoke_token, current_actor, device_secret_matches,
    record_session, list_sessions, revoke_session, revoke_all_sessions, create_download_token,
    actor_rank, actor_outranks, get_user_cached, DOWNLOAD_TOKEN_SECONDS, require_actor_permission,
)
from helpers.security_alerts import lock_remaining, lock_message

router = APIRouter(prefix="/api", tags=["Auth"])
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App version / auto-update (pt.153). The client captures `app_version` on load
# and hard-reloads whenever it changes → everyone lands on the freshest build
# and re-logs in. Value = process boot time in production (changes on every
# deploy); frozen to "preview" in the SAFETY_MODE preview pod so dev hot-reloads
# never sign anyone out. Admins can also force a bump (POST /auth/push-app-update).
# ---------------------------------------------------------------------------
_SAFETY_MODE = os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")
_APP_BOOT_VERSION = datetime.now(timezone.utc).isoformat()


def _compute_app_version(cfg: dict) -> str:
    if _SAFETY_MODE:
        return "preview"
    manual = (cfg or {}).get("app_version_manual") or ""
    return f"{_APP_BOOT_VERSION}::{manual}" if manual else _APP_BOOT_VERSION


class UserLogin(BaseModel):
    employee_id: str
    password: str
    supports_code: bool = False  # pt.529 — app builds that can show the sign-in code step send true
    device_id: str = ""          # pt.636 — with trust_secret: this app install was ticked 'No code on this device' (1 day)
    trust_secret: str = ""

class PasswordResetRequest(BaseModel):
    employee_id: str
    reset_by: str

class PasswordChangeRequest(BaseModel):
    employee_id: str
    current_password: Optional[str] = None
    new_password: str

class PasswordValidateRequest(BaseModel):
    password: str

# pt.529 — an older app / web build can't show the code step: tell the person how to get in instead of a broken sign-in
OLD_APP_MSG = ("Your account now needs a sign-in code, and this version of the app can't show it yet. "
               "Tap the 'WhatsApp OTP' tab above to sign in now — or refresh the page / update the app to get the new sign-in screen.")


@router.post("/login")
async def login(credentials: UserLogin, request: Request = None):
    user, real_ip = await password_user(credentials, request)
    from routes.signin_security import app_code_needed, new_challenge, settings as signin_settings
    if app_code_needed(user, await signin_settings()):  # pt.529 — portal people / admins: password, then a sign-in code
        from routes.signin_security import app_device_trusted
        if await app_device_trusted(user["employee_id"], credentials.device_id, credentials.trust_secret):   # pt.636 — ticked 'No code on this device'
            return {**await build_session_payload(user, real_ip, "Login successful (password, no code on this device today)", request, "password"), "code_trusted": True}
        if not credentials.supports_code:
            raise HTTPException(status_code=426, detail=OLD_APP_MSG)
        return await new_challenge(user, real_ip, "app")
    return await build_session_payload(user, real_ip, "Login successful", request, "password")


async def password_user(credentials: UserLogin, request: Request = None):
    """Employee ID + password check with the lockout / disabled / hold rules. Returns (user, ip); raises on any failure.
    Shared by the app login and the portal's password + WhatsApp code sign-in."""
    import re
    # pt.344 — one canonical id for lookup, lockout counters and audit: trim spaces; 'superadmin' is case-insensitive
    credentials.employee_id = credentials.employee_id.strip()
    if credentials.employee_id.casefold() == "superadmin":
        credentials.employee_id = "superadmin"
    # Validate employee_id: must be 3-4 digits only (exception: 'superadmin')
    if credentials.employee_id.lower() != "superadmin":
        if not re.match(r'^\d{3,4}$', credentials.employee_id):
            raise HTTPException(status_code=400, detail="Employee ID must be 3 to 4 digits (numbers only)")
    
    # Get real IP from proxy headers
    real_ip = ""
    if request:
        real_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    
    # Security auto-lock (impersonation streak) — checked before anything else.
    _locked_user = await db.users.find_one({"employee_id": credentials.employee_id}, {"_id": 0, "locked_until": 1, "lock_reason": 1})
    _until = lock_remaining(_locked_user)
    if _until:
        await log_audit(employee_id=credentials.employee_id, action="login_blocked", details="Account locked (security review)", ip_address=real_ip)
        raise HTTPException(status_code=423, detail=lock_message(_until, (_locked_user or {}).get("lock_reason")))

    MAX_ATTEMPTS = 3
    LOCKOUT_WINDOW_HOURS = 1
    
    # Fetch configurable lockout settings from DB
    lockout_settings = await db.settings.find_one({"setting_type": "lockout"}, {"_id": 0})
    if lockout_settings and lockout_settings.get("config"):
        lc = lockout_settings["config"]
        MAX_ATTEMPTS = lc.get("max_attempts", 3)
        LOCKOUT_WINDOW_HOURS = lc.get("lockout_window_hours", 1)
    
    # Check if account is locked (too many failed attempts in the last hour)
    from_time = datetime.utcnow() - timedelta(hours=LOCKOUT_WINDOW_HOURS)
    recent_fails = await db.audit_log.count_documents({
        "employee_id": credentials.employee_id,
        "action": "login_failed",
        "timestamp": {"$gte": from_time}
    })
    
    if recent_fails >= MAX_ATTEMPTS:
        # Check if there's been a successful login or admin unlock after the lockout
        last_unlock = await db.audit_log.find_one(
            {"employee_id": credentials.employee_id, "action": {"$in": ["login", "account_unlocked"]}, "timestamp": {"$gte": from_time}},
            sort=[("timestamp", -1)]
        )
        # Count fails AFTER the last unlock
        if last_unlock:
            fails_after_unlock = await db.audit_log.count_documents({
                "employee_id": credentials.employee_id,
                "action": "login_failed",
                "timestamp": {"$gte": last_unlock["timestamp"]}
            })
            if fails_after_unlock >= MAX_ATTEMPTS:
                await log_audit(employee_id=credentials.employee_id, action="login_blocked", details="Account temporarily locked - too many failed attempts", ip_address=real_ip)
                raise HTTPException(status_code=423, detail="Account temporarily locked due to too many failed attempts. Please contact your administrator to unlock your account.")
        else:
            await log_audit(employee_id=credentials.employee_id, action="login_blocked", details="Account temporarily locked - too many failed attempts", ip_address=real_ip)
            raise HTTPException(status_code=423, detail="Account temporarily locked due to too many failed attempts. Please contact your administrator to unlock your account.")
    
    user = await db.users.find_one({"employee_id": credentials.employee_id})
    if not user or not verify_password(credentials.password, user["password"]):
        # Log failed login attempt
        await log_audit(
            employee_id=credentials.employee_id,
            action="login_failed",
            details="Invalid credentials",
            ip_address=real_ip,
        )
        # Calculate remaining attempts
        current_fails = recent_fails + 1
        remaining = MAX_ATTEMPTS - current_fails
        if user:
            # pt.253 — tell the real owner by e-mail (max one mail per 15 min per account)
            import asyncio as _aio
            from helpers.security_alerts import notify_failed_login
            from helpers.session_auth import describe_client
            _aio.create_task(notify_failed_login(credentials.employee_id, describe_client(request), real_ip, current_fails, remaining))
        if remaining <= 0:
            if user:  # pt.345 — 007 / IT / HR get a WhatsApp one-tap unlock link the moment the lock engages
                from routes.account_unlock import kick_lock_alert
                from helpers.session_auth import describe_client as _dc
                kick_lock_alert(user, _dc(request), real_ip, current_fails)
            raise HTTPException(status_code=423, detail="Account temporarily locked due to too many failed attempts. Please contact your administrator to unlock your account.")
        elif remaining == 1:
            raise HTTPException(status_code=401, detail=f"Invalid credentials. WARNING: 1 attempt remaining before your account is temporarily locked.")
        else:
            raise HTTPException(status_code=401, detail=f"Invalid credentials. {remaining} attempts remaining.")
    
    # Block deactivated users
    if user.get("is_active") == False:
        await log_audit(
            employee_id=credentials.employee_id,
            action="login_blocked",
            details="Account is disabled",
            ip_address=real_ip,
        )
        raise HTTPException(status_code=403, detail="Your account has been disabled. Please contact your administrator.")

    # pt.408 — "This wasn't me" hold: the password alone is not enough until the owner proves the channel (unlock code / OTP)
    if user.get("not_me_hold"):
        from routes.not_me import not_me_hold_message
        await log_audit(employee_id=credentials.employee_id, action="login_blocked", details="Account held after 'This wasn't me' report", ip_address=real_ip)
        raise HTTPException(status_code=423, detail=not_me_hold_message(user.get("not_me_hold")))
    return user, real_ip


async def build_session_payload(user: dict, real_ip: str, detail_prefix: str, request: Request = None, via: str = "password") -> dict:
    """Shared tail of every sign-in path (password / OTP / trusted device):
    strips secrets, applies the DOB-default password policy, writes the audit
    row and mints the signed session token the client must send back as
    `Authorization: Bearer <token>` on every /api call."""
    employee_id = user["employee_id"]
    _until = lock_remaining(user)
    if _until:
        await log_audit(employee_id=employee_id, action="login_blocked", details="Account locked (security review)", ip_address=real_ip)
        raise HTTPException(status_code=423, detail=lock_message(_until, user.get("lock_reason")))
    for k in ("locked_until", "lock_reason", "locked_at", "lock_attempt_count"):
        user.pop(k, None)
    user["id"] = str(user["_id"])
    _stored_hash = user.get("password") or ""
    user.pop("_id", None)
    user.pop("password", None)
    user.pop("session_epoch", None)

    # Populate email from work_email (official) or personal_email if not set
    if not user.get("email"):
        user["email"] = user.get("work_email") or user.get("personal_email") or None

    await log_audit(
        employee_id=employee_id,
        action="login",
        details=f"{detail_prefix} - {user.get('name', '')} ({user.get('role', '')})",
        ip_address=real_ip,
    )

    must_change = user.get("must_change_password", False)

    # pt.142 — Password policy: when go-live enforcement is ON, force any staff
    # still using their DOB/birthday default to set a strong password first.
    # pt.528 — one-time "set your own password": always on the admin portal; in the app once the
    # owner switches `force_first_change_app` on (after the store release). QA test accounts are exempt.
    if not must_change and _stored_hash:
        _cfg = ((await db.settings.find_one({"setting_type": "password_policy"}, {"_id": 0})) or {}).get("config") or {}
        _first = (not user.get("password_changed_at") and not user.get("is_test_account")
                  and (via == "portal" or (via in ("password", "otp", "biometric") and _cfg.get("force_first_change_app"))))
        if _first or (_cfg.get("enforce_dob_change") and still_on_default_password(_stored_hash, user.get("date_of_birth"))):
            must_change = True
            await db.users.update_one(
                {"employee_id": employee_id},
                {"$set": {"must_change_password": True}},
            )
            from helpers.session_auth import invalidate_user_cache
            invalidate_user_cache(employee_id)   # the gate must see the flag on the very next call, not after the cache expires

    # Global session epoch (force_logout_at) — client stores this stamp and is
    # forced to re-login whenever it changes (v213.139).
    policy = await _load_or_init_session_policy()

    token = await issue_token_for(employee_id)
    await record_session(token, request, via)
    from helpers.permissions import can_download   # pt.576 — the apps hide download buttons when False
    user["can_download"] = can_download(user)

    return {
        "user": user,
        "message": "Login successful",
        "must_change_password": must_change,
        "session_policy": policy,
        "access_token": token,
        "token_type": "bearer",
    }


class DeviceLoginRequest(BaseModel):
    employee_id: str
    device_id: str
    device_secret: str
    supports_code: bool = False


@router.post("/auth/device-login")
async def device_login(req: DeviceLoginRequest, request: Request):
    """Biometric quick sign-in: the device proves possession of the secret it
    was handed when Trusted-Device registration happened (after a password
    login). Revoked devices, unknown devices and wrong secrets are refused and
    counted as failed logins (so the normal lockout applies)."""
    real_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    eid = (req.employee_id or "").strip()
    rec = await db.trusted_devices.find_one({"employee_id": eid, "device_id": (req.device_id or "").strip()})
    if not rec or not rec.get("active") or rec.get("kind") == "computer":
        await log_audit(employee_id=eid, action="login_failed", details="Device sign-in refused (device unknown or revoked)", ip_address=real_ip)
        raise HTTPException(status_code=401, detail={"message": "Quick sign-in is not enabled for this device. Please sign in with your password.", "code": "device_revoked"})
    if not device_secret_matches(req.device_secret or "", rec.get("secret_hash")):
        await log_audit(employee_id=eid, action="login_failed", details="Device sign-in refused (bad device secret)", ip_address=real_ip)
        raise HTTPException(status_code=401, detail={"message": "Quick sign-in needs to be set up again. Please sign in with your password.", "code": "device_secret_invalid"})
    user = await db.users.find_one({"employee_id": eid})
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    if user.get("is_active") is False:
        await log_audit(employee_id=eid, action="login_blocked", details="Account is disabled (device login)", ip_address=real_ip)
        raise HTTPException(status_code=403, detail="Your account has been disabled. Please contact your administrator.")
    if user.get("not_me_hold"):  # pt.408 — a remembered device is not proof of the owner either
        from routes.not_me import not_me_hold_message
        await log_audit(employee_id=eid, action="login_blocked", details="Account held after 'This wasn't me' report (device login)", ip_address=real_ip)
        raise HTTPException(status_code=423, detail=not_me_hold_message(user.get("not_me_hold")))
    from routes.signin_security import app_code_needed, new_challenge, phone_code_due, settings as signin_settings
    if app_code_needed(user, await signin_settings()) and await phone_code_due(rec):  # pt.529 — Face ID phones: the code once a week
        if not req.supports_code:
            raise HTTPException(status_code=426, detail=OLD_APP_MSG)
        return await new_challenge(user, real_ip, "device", {"device_id": rec["device_id"], "device_name": rec.get("device_name") or ""})
    await db.trusted_devices.update_one({"_id": rec["_id"]}, {"$set": {"last_used_at": datetime.now(timezone.utc).isoformat()}})
    return await build_session_payload(user, real_ip, "Login successful via trusted device", request, "biometric")


@router.post("/auth/logout")
async def logout(request: Request):
    """Revoke the calling token (jti denylist). Other devices stay signed in."""
    claims = getattr(request.state, "auth_claims", None) or {}
    if claims.get("jti"):
        await revoke_token(claims)
    return {"success": True}


@router.get("/auth/me")
async def whoami(request: Request):
    actor = current_actor(request)
    return {"employee_id": actor.get("employee_id"), "name": actor.get("name"), "role": actor.get("role"), "is_admin": bool(actor.get("is_admin"))}


# ── Short-lived download links ────────────────────────────────────────────
class DownloadTokenRequest(BaseModel):
    path_prefix: Optional[str] = "/api/"


@router.post("/auth/download-token")
async def mint_download_token(req: DownloadTokenRequest, request: Request):
    """5-minute, GET-only token for browser/OS-opened downloads (PDF/Excel).
    Accepted ONLY as `?_tk=` on paths under `path_prefix`; never as a session."""
    claims = getattr(request.state, "auth_claims", None) or {}
    prefix = (req.path_prefix or "/api/").strip()
    if not prefix.startswith("/api/"):
        raise HTTPException(status_code=400, detail="path_prefix must start with /api/")
    return {"download_token": create_download_token(claims, prefix, getattr(request.state, "view_as", None)), "expires_in": DOWNLOAD_TOKEN_SECONDS, "path_prefix": prefix}


# ── Active sessions ───────────────────────────────────────────────────────
def _with_current(rows: list, sid: str) -> list:
    for r in rows:
        r["current"] = (r.get("sid") == sid)
    return rows


@router.get("/auth/sessions")
async def my_sessions(request: Request):
    actor = current_actor(request)
    sid = (getattr(request.state, "auth_claims", None) or {}).get("sid", "")
    return {"sessions": _with_current(await list_sessions(actor["employee_id"]), sid), "current_sid": sid}


@router.post("/auth/sessions/revoke-others")
async def revoke_other_sessions(request: Request):
    actor = current_actor(request)
    sid = (getattr(request.state, "auth_claims", None) or {}).get("sid", "")
    n = await revoke_all_sessions(actor["employee_id"], except_sid=sid)
    await log_audit(employee_id=actor["employee_id"], action="sessions_revoked", details=f"Signed out {n} other device(s)", ip_address=request.headers.get("x-forwarded-for", request.client.host if request.client else ""))
    return {"success": True, "revoked": n}


@router.post("/auth/sessions/{sid}/revoke")
async def revoke_one_session(sid: str, request: Request):
    actor = current_actor(request)
    doc = await db.sessions.find_one({"sid": sid}, {"_id": 0, "employee_id": 1, "device_label": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Session not found")
    if doc["employee_id"] != actor["employee_id"] and not _can_manage_sessions_of(actor, await get_user_cached(doc["employee_id"])):
        raise HTTPException(status_code=403, detail="You can only sign out your own sessions")
    await revoke_session(sid)
    await log_audit(employee_id=actor["employee_id"], action="session_revoked", details=f"Signed out session {sid[:8]} ({doc.get('device_label','')}) of {doc['employee_id']}", ip_address=request.headers.get("x-forwarded-for", request.client.host if request.client else ""))
    return {"success": True}


def _can_manage_sessions_of(actor: dict, target: Optional[dict]) -> bool:
    """HR / SuperAdmin / is_admin may sign anyone out (except a SuperAdmin account
    unless they are one themselves); other management may sign out staff they outrank."""
    role = (actor.get("role") or "").lower()
    if actor_rank(actor) >= 1000 or role == "hr":
        return (target or {}).get("role", "").lower() != "superadmin" or actor_rank(actor) >= 1000
    return actor_outranks(actor, target)


@router.get("/auth/sessions/of/{employee_id}")
async def sessions_of(employee_id: str, request: Request):
    actor = current_actor(request)
    target = await get_user_cached(employee_id)
    if not target:
        raise HTTPException(status_code=404, detail="Employee not found")
    if not _can_manage_sessions_of(actor, target):
        raise HTTPException(status_code=403, detail="You are not allowed to view this employee's sessions")
    return {"employee_id": employee_id, "name": target.get("name"), "sessions": await list_sessions(employee_id)}


@router.post("/auth/sessions/of/{employee_id}/revoke-all")
async def revoke_all_of(employee_id: str, request: Request):
    """Force sign-out everywhere (lost phone / offboarding): bumps the user's
    session epoch so EVERY token dies immediately, and closes the session rows."""
    actor = current_actor(request)
    target = await get_user_cached(employee_id)
    if not target:
        raise HTTPException(status_code=404, detail="Employee not found")
    if not _can_manage_sessions_of(actor, target):
        raise HTTPException(status_code=403, detail="You are not allowed to sign out this employee")
    n = await revoke_all_sessions(employee_id)
    await bump_session_epoch(employee_id)
    await log_audit(employee_id=actor["employee_id"], action="sessions_force_signout", details=f"Force signed out {employee_id} ({target.get('name','')}) everywhere — {n} session(s)", ip_address=request.headers.get("x-forwarded-for", request.client.host if request.client else ""))
    return {"success": True, "revoked": n}


# ---------------------------------------------------------------------------
# Session policy — token-less forced re-login + idle timeout (v213.139)
# ---------------------------------------------------------------------------
DEFAULT_IDLE_TIMEOUT_MINUTES = 60


async def _load_or_init_session_policy() -> dict:
    """Singleton session policy in db.settings (setting_type='session_policy').

    `force_logout_at` is an ISO-8601 UTC string acting as the global "session
    epoch": any client whose stored stamp differs must re-login.
    `idle_timeout_minutes` drives the client-side inactivity auto-logout.
    Initialises to NOW on first read so the epoch is always set.
    """
    doc = await db.settings.find_one({"setting_type": "session_policy"}, {"_id": 0})
    cfg = (doc or {}).get("config") or {}
    if not cfg.get("force_logout_at"):
        cfg = {
            "force_logout_at": datetime.now(timezone.utc).isoformat(),
            "idle_timeout_minutes": int(cfg.get("idle_timeout_minutes", DEFAULT_IDLE_TIMEOUT_MINUTES)),
        }
        await db.settings.update_one(
            {"setting_type": "session_policy"},
            {"$set": {"config": cfg}},
            upsert=True,
        )
    return {
        "force_logout_at": cfg.get("force_logout_at"),
        "idle_timeout_minutes": int(cfg.get("idle_timeout_minutes", DEFAULT_IDLE_TIMEOUT_MINUTES)),
        "app_version": _compute_app_version(cfg),
    }


@router.get("/auth/password-nudge")
async def password_nudge(request: Request):
    """pt.322 — go-live banner for staff still on their date-of-birth password."""
    from helpers.session_auth import current_actor
    from routes.settings import password_nudge_for
    actor = current_actor(request) or {}
    user = await db.users.find_one({"employee_id": str(actor.get("employee_id") or "")}, {"_id": 0, "password": 1, "date_of_birth": 1, "employee_id": 1})
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return await password_nudge_for(user)


@router.get("/auth/session-policy")
async def get_session_policy(response: Response):
    """Public: the app polls this on launch/focus/interval to enforce the
    session epoch + idle timeout + app-version auto-update. No PII is returned."""
    response.headers["Cache-Control"] = "no-store"
    return await _load_or_init_session_policy()


class ForceLogoutAllRequest(BaseModel):
    requested_by: str
    idle_timeout_minutes: Optional[int] = None


@router.post("/auth/force-logout-all")
async def force_logout_all(req: ForceLogoutAllRequest, request: Request):
    """Admin: bump the global session epoch so EVERY user is forced to
    re-login on their next launch/focus/poll. Idempotent (upsert of a single
    field). Optionally updates the idle-timeout minutes too."""
    requester = await db.users.find_one({"employee_id": req.requested_by})
    _role = (requester or {}).get("role", "").strip().lower()
    if not requester or not (requester.get("is_admin") or _role in {"superadmin", "coo", "hr", "chairman", "md", "director"}):
        raise HTTPException(status_code=403, detail="Only admins can force a global logout")

    now_iso = datetime.now(timezone.utc).isoformat()
    set_cfg = {"config.force_logout_at": now_iso}
    if req.idle_timeout_minutes is not None:
        set_cfg["config.idle_timeout_minutes"] = int(req.idle_timeout_minutes)
    await db.settings.update_one(
        {"setting_type": "session_policy"},
        {"$set": set_cfg},
        upsert=True,
    )
    real_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    await log_audit(
        employee_id=req.requested_by,
        action="force_logout_all",
        details=f"Global forced re-login triggered (epoch={now_iso})",
        ip_address=real_ip,
    )
    return await _load_or_init_session_policy()


class PushAppUpdateRequest(BaseModel):
    requested_by: str
    force_relogin: bool = True


@router.post("/auth/push-app-update")
async def push_app_update(req: PushAppUpdateRequest, request: Request):
    """Admin: bump the app-version stamp so EVERY open app hard-reloads onto the
    latest build (and, when force_relogin, re-logs in) on its next poll. Use this
    after deploying a new release. Automatic detection already covers the common
    case (production boot version changes on each deploy); this is the manual
    'push update to everyone' override."""
    requester = await db.users.find_one({"employee_id": req.requested_by})
    _role = (requester or {}).get("role", "").strip().lower()
    if not requester or not (requester.get("is_admin") or _role in {"superadmin", "coo", "hr", "chairman", "md", "director"}):
        raise HTTPException(status_code=403, detail="Only admins can push an app update")

    now_iso = datetime.now(timezone.utc).isoformat()
    set_cfg = {"config.app_version_manual": now_iso}
    if req.force_relogin:
        set_cfg["config.force_logout_at"] = now_iso
    await db.settings.update_one(
        {"setting_type": "session_policy"},
        {"$set": set_cfg},
        upsert=True,
    )
    real_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    await log_audit(
        employee_id=req.requested_by,
        action="push_app_update",
        details=f"App update pushed (version={now_iso}, force_relogin={req.force_relogin})",
        ip_address=real_ip,
    )
    return await _load_or_init_session_policy()


class UpdateSessionPolicyRequest(BaseModel):
    requested_by: str
    idle_timeout_minutes: int


@router.put("/auth/session-policy")
async def update_session_policy(req: UpdateSessionPolicyRequest, request: Request):
    """Admin: change the idle auto-logout timeout WITHOUT forcing a global
    re-login. Every client picks up the new value on its next poll. Kept
    separate from force-logout-all so admins can tune the timeout safely."""
    requester = await db.users.find_one({"employee_id": req.requested_by})
    _role = (requester or {}).get("role", "").strip().lower()
    if not requester or not (requester.get("is_admin") or _role in {"superadmin", "coo", "hr", "chairman", "md", "director"}):
        raise HTTPException(status_code=403, detail="Only admins can change session settings")

    mins = int(req.idle_timeout_minutes)
    if mins < 1 or mins > 1440:
        raise HTTPException(status_code=400, detail="Idle timeout must be between 1 and 1440 minutes")

    # Make sure the singleton (and its epoch) exists, then update ONLY the
    # timeout — leaving force_logout_at untouched so nobody gets kicked out.
    await _load_or_init_session_policy()
    await db.settings.update_one(
        {"setting_type": "session_policy"},
        {"$set": {"config.idle_timeout_minutes": mins}},
        upsert=True,
    )
    real_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    await log_audit(
        employee_id=req.requested_by,
        action="update_session_policy",
        details=f"Idle auto-logout timeout set to {mins} minutes",
        ip_address=real_ip,
    )
    return await _load_or_init_session_policy()


@router.post("/unlock-account/{employee_id}")
async def unlock_account(employee_id: str, request: Request = None):
    """Admin unlock: logs an account_unlocked event (resets the failed-login
    counter) and clears any security auto-lock (locked_until). HR and
    SuperAdmin-equivalents may unlock without the employees.update permission
    (they are the people the lock alerts go to)."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request) or {}
    if not (actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() == "hr"):
        actor = await require_actor_permission(request, "employees", "update")
    real_ip = ""
    if request:
        real_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    
    user = await db.users.find_one({"employee_id": employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # pt.258 — was the person actually shut out? (security lock, or recent failed attempts)
    from helpers.security_alerts import lock_remaining, notify_unlocked_person
    was_security_lock = lock_remaining(user) is not None
    recent_fails = await db.audit_log.count_documents({"employee_id": employee_id, "action": "login_failed",
                                                       "timestamp": {"$gte": datetime.utcnow() - timedelta(hours=1)}})
    await db.users.update_one({"employee_id": employee_id}, {"$unset": {"locked_until": "", "lock_reason": "", "locked_at": "", "lock_attempt_count": "",
                                                                        "locked_by": "", "lock_note": "", "lock_reminded_at": ""}})
    from helpers.session_auth import invalidate_user_cache
    invalidate_user_cache(employee_id)
    await log_audit(
        employee_id=employee_id,
        action="account_unlocked",
        details=f"Account unlocked by {actor.get('employee_id', 'admin')}",
        ip_address=real_ip,
    )
    person_email = {"status": "skipped (was not locked)"}
    if was_security_lock or recent_fails:
        person_email = await notify_unlocked_person(employee_id, by_name=actor.get("name") or "", was_security_lock=was_security_lock)
    return {"message": f"Account {employee_id} has been unlocked successfully", "person_email": person_email, "was_security_lock": was_security_lock}


@router.get("/locked-accounts")
async def get_locked_accounts():
    """Return the list of employee_ids that are currently locked out.

    Lockout is audit-based (recent `login_failed` entries), mirroring the
    login flow, so this is the source of truth the Password Management screen
    needs to show real lock status and an Unlock action.
    """
    MAX_ATTEMPTS = 3
    LOCKOUT_WINDOW_HOURS = 1
    lockout_settings = await db.settings.find_one({"setting_type": "lockout"}, {"_id": 0})
    if lockout_settings and lockout_settings.get("config"):
        lc = lockout_settings["config"]
        MAX_ATTEMPTS = lc.get("max_attempts", 3)
        LOCKOUT_WINDOW_HOURS = lc.get("lockout_window_hours", 1)

    from_time = datetime.utcnow() - timedelta(hours=LOCKOUT_WINDOW_HOURS)
    candidates = await db.audit_log.aggregate([
        {"$match": {"action": "login_failed", "timestamp": {"$gte": from_time}}},
        {"$group": {"_id": "$employee_id", "fails": {"$sum": 1}}},
        {"$match": {"fails": {"$gte": MAX_ATTEMPTS}}},
    ]).to_list(500)

    locked = []
    for c in candidates:
        eid = c["_id"]
        last_unlock = await db.audit_log.find_one(
            {"employee_id": eid, "action": {"$in": ["login", "account_unlocked"]}, "timestamp": {"$gte": from_time}},
            sort=[("timestamp", -1)]
        )
        if last_unlock:
            fails_after = await db.audit_log.count_documents({
                "employee_id": eid, "action": "login_failed",
                "timestamp": {"$gte": last_unlock["timestamp"]}
            })
            if fails_after >= MAX_ATTEMPTS:
                locked.append(eid)
        else:
            locked.append(eid)
    auto_locked = []
    async for u in db.users.find({"locked_until": {"$gt": datetime.now(timezone.utc)}}, {"_id": 0, "employee_id": 1, "name": 1, "locked_until": 1, "lock_reason": 1, "lock_attempt_count": 1}):
        if isinstance(u["locked_until"], datetime):
            u["locked_until"] = (u["locked_until"] if u["locked_until"].tzinfo else u["locked_until"].replace(tzinfo=timezone.utc)).isoformat()
        auto_locked.append(u)
        if u["employee_id"] not in locked:
            locked.append(u["employee_id"])
    return {"locked": locked, "count": len(locked), "auto_locked": auto_locked}


@router.post("/password/validate")
async def validate_password(request: PasswordValidateRequest):
    """Validate password strength without saving"""
    result = validate_password_strength(request.password)
    return result

@router.post("/password/reset")
async def reset_user_password(request: PasswordResetRequest, http_request: Request):
    """Admin resets a user's password - generates temporary password"""
    # Verify the user exists
    user = await db.users.find_one({"employee_id": request.employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # The signed-in admin (hr, coo, superadmin) — never the name the client sent
    request.reset_by = str(current_actor(http_request).get("employee_id") or "")
    admin = await db.users.find_one({"employee_id": request.reset_by})
    if not admin or admin.get("role") not in ["hr", "coo", "superadmin"]:
        raise HTTPException(status_code=403, detail="Only HR, COO, or SuperAdmin can reset passwords")
    _guard_reset_target(current_actor(http_request), user)
    
    # Generate temporary password
    temp_password = generate_temporary_password()
    
    # Update user with new password and force change flag
    await db.users.update_one(
        {"employee_id": request.employee_id},
        {
            "$set": {
                "password": hash_password(temp_password),
                "must_change_password": True,
                "password_reset_at": datetime.utcnow(),
                "password_reset_by": request.reset_by
            }
        }
    )
    await bump_session_epoch(request.employee_id)
    
    # Create mock email record (for future Outlook integration)
    email_record = {
        "type": "password_reset",
        "to_email": user.get("email"),
        "to_name": user.get("name"),
        "to_employee_id": request.employee_id,
        "subject": "Nishka One - Your Password Has Been Reset",
        "body": f"""
Dear {user.get('name')},

Your password for Nishka One has been reset by {admin.get('name')} ({admin.get('role').upper()}).

Your temporary password is: {temp_password}

Please log in using this temporary password. You will be required to create a new password upon login.

Password Requirements:
- At least 8 characters
- At least 1 uppercase letter (A-Z)
- At least 1 lowercase letter (a-z)
- At least 1 number (0-9)
- At least 1 special character (!@#$%^&*)

If you did not request this reset, please contact HR immediately.

Best regards,
Nishka One System
        """.strip(),
        "status": "pending",  # pending, sent, failed
        "created_at": datetime.utcnow(),
        "created_by": request.reset_by,
        "mock_email": True  # Flag indicating this is a mock email
    }
    await db.email_queue.insert_one(email_record)
    
    return {
        "success": True,
        "message": f"Password reset for {request.employee_id}",
        "temporary_password": temp_password,
        "note": "User must change password on next login",
        "email_queued": True,
        "email_to": user.get("email")
    }

@router.post("/password/change")
async def change_password(request: PasswordChangeRequest, http_request: Request = None):
    """User changes their own password"""
    me = str(current_actor(http_request).get("employee_id") or "")
    if not me:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if str(request.employee_id or "").strip() != me:
        raise HTTPException(status_code=403, detail="You can only change your own password")
    request.employee_id = me
    user = await db.users.find_one({"employee_id": me})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # If not a forced reset, verify current password
    must_change = user.get("must_change_password", False)
    if not must_change:
        if not request.current_password:
            raise HTTPException(status_code=400, detail="Current password is required")
        if not verify_password(request.current_password, user["password"]):
            raise HTTPException(status_code=401, detail="Current password is incorrect")
    
    # Validate new password strength
    validation = validate_password_strength(request.new_password)
    if not validation["is_valid"]:
        raise HTTPException(
            status_code=400, 
            detail={"message": "Password does not meet requirements", "errors": validation["errors"]}
        )

    # pt.142 — never allow the DOB/birthday default or an all-numeric password
    _weak = is_weak_new_password(request.new_password, user.get("date_of_birth"))
    if _weak:
        raise HTTPException(status_code=400, detail={"message": _weak, "errors": [_weak]})
    
    # Update password and clear the force change flag
    await db.users.update_one(
        {"employee_id": request.employee_id},
        {
            "$set": {
                "password": hash_password(request.new_password),
                "must_change_password": False,
                "password_changed_at": datetime.utcnow()
            }
        }
    )
    # Sign out every other session of this user; hand the caller a fresh token.
    await bump_session_epoch(request.employee_id)
    fresh = await issue_token_for(request.employee_id)
    await record_session(fresh, http_request, "password-change")
    
    return {
        "success": True,
        "message": "Password changed successfully",
        "access_token": fresh,
        "token_type": "bearer",
    }


class AdminPasswordReset(BaseModel):
    employee_id: str
    new_password: str
    requested_by: str

async def _can_reset_passwords(requested_by: str) -> bool:
    """Admins / senior roles, or anyone holding Employees → Edit (pt.412 Portal Access 'Edit' tick)."""
    requester = await db.users.find_one({"employee_id": requested_by}, {"_id": 0, "is_admin": 1, "role": 1})
    if not requester:
        return False
    if requester.get("is_admin") or (requester.get("role") or "").strip().lower() in {"superadmin", "coo", "hr", "chairman", "md", "director"}:
        return True
    from helpers.permissions import verify_permission
    return await verify_permission(requested_by, "employees", "update")


def _guard_reset_target(actor: dict, target: dict) -> None:
    """A reset hands over the account: only an admin resets an admin / owner; only a Super Admin resets a Super Admin."""
    from helpers.session_auth import subject_rank
    ar, sr = actor_rank(actor), subject_rank(target)
    if str(actor.get("employee_id")) == str(target.get("employee_id")) or ar >= 1000 or (sr < 1000 if ar >= 999 else sr < 100):
        return
    raise HTTPException(status_code=403, detail="Only an administrator can reset this person's password")


@router.post("/admin-reset-password")
async def admin_reset_password(req: AdminPasswordReset, request: Request):
    """Admin endpoint to reset any user's password."""
    req.requested_by = str(current_actor(request).get("employee_id") or "")   # the signed-in person, never the name the client sent
    if not req.requested_by or not await _can_reset_passwords(req.requested_by):
        raise HTTPException(status_code=403, detail="Only admins can reset passwords")
    
    user = await db.users.find_one({"employee_id": req.employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    _guard_reset_target(current_actor(request), user)
    
    real_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    
    hashed = hash_password(req.new_password)
    # pt.457 — a password an admin knows is only temporary: the employee must replace it at the next sign-in.
    await db.users.update_one(
        {"employee_id": req.employee_id},
        {"$set": {"password": hashed, "must_change_password": True, "is_locked": False, "failed_login_attempts": 0,
                  "password_reset_at": datetime.utcnow(), "password_reset_by": req.requested_by},
         "$unset": {"not_me_hold": ""}}
    )
    await bump_session_epoch(req.employee_id)
    
    # Resetting the password must ALSO clear the audit-based lockout, otherwise
    # the account stays "temporarily locked" (lockout is computed from recent
    # login_failed entries) and the user still cannot log in.
    await db.audit_log.delete_many({
        "employee_id": req.employee_id,
        "action": {"$in": ["login_failed", "login_blocked"]}
    })
    await log_audit(
        employee_id=req.employee_id,
        action="account_unlocked",
        details=f"Lockout cleared via admin password reset by {req.requested_by}",
        ip_address=real_ip
    )
    await log_audit(
        employee_id=req.requested_by,
        action="password_reset",
        details=f"Admin reset password for {req.employee_id}",
        ip_address=real_ip
    )
    
    return {"success": True, "must_change_password": True,
            "message": f"Password for {req.employee_id} has been reset and account unlocked — they must set a new password at their next sign-in"}


class AdminResetToDefault(BaseModel):
    employee_id: str
    requested_by: str

@router.post("/admin-reset-to-default")
async def admin_reset_to_default(req: AdminResetToDefault, request: Request):
    """Reset an employee's password to their DOB-derived default (DDMMYYYY,
    e.g. DOB 1986-10-25 -> '25101986'), or the fallback '1' when they have no
    Date of Birth on record. Clears lockout. pt.457 — the default is a one-time
    key: the employee is forced to choose a new password at the next sign-in
    (`must_change_password`), and the server gate blocks every other API call
    until they do."""
    req.requested_by = str(current_actor(request).get("employee_id") or "")   # the signed-in person, never the name the client sent
    if not req.requested_by or not await _can_reset_passwords(req.requested_by):
        raise HTTPException(status_code=403, detail="Only admins can reset passwords")

    user = await db.users.find_one({"employee_id": req.employee_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    _guard_reset_target(current_actor(request), user)

    real_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")

    has_dob = bool(user.get("date_of_birth"))
    default_pw = default_password_from_dob(user.get("date_of_birth"))
    hashed = hash_password(default_pw)
    await db.users.update_one(
        {"employee_id": req.employee_id},
        {"$set": {
            "password": hashed,
            "must_change_password": True,
            "is_locked": False,
            "failed_login_attempts": 0,
            "password_reset_at": datetime.utcnow(),
            "password_reset_by": req.requested_by,
        }, "$unset": {"not_me_hold": ""}}
    )
    await bump_session_epoch(req.employee_id)
    # Clear the audit-based lockout so the account isn't still "temporarily locked".
    await db.audit_log.delete_many({
        "employee_id": req.employee_id,
        "action": {"$in": ["login_failed", "login_blocked"]}
    })
    await log_audit(employee_id=req.employee_id, action="account_unlocked",
                    details=f"Lockout cleared via reset-to-default by {req.requested_by}", ip_address=real_ip)
    await log_audit(employee_id=req.requested_by, action="password_reset",
                    details=f"Reset {req.employee_id} to default password ({'DOB' if has_dob else 'fallback 1'}); new password required at next sign-in", ip_address=real_ip)
    wa = await _whatsapp_reset_notice(user, req.requested_by, has_dob)

    return {
        "success": True,
        "employee_id": req.employee_id,
        "name": user.get("name"),
        "has_dob": has_dob,
        "date_of_birth": user.get("date_of_birth"),
        "default_password": default_pw,
        "must_change_password": True,
        "whatsapp": wa,
        "message": f"Password for {req.employee_id} reset to default ({'Date of Birth DDMMYYYY' if has_dob else 'no DOB → 1'}) and account unlocked — they must set a new password at their next sign-in",
    }


async def _whatsapp_reset_notice(user: dict, admin_id: str, has_dob: bool) -> dict:
    """pt.458 — tell the employee on WhatsApp that their password was reset: sign in with the date of birth
    (DDMMYYYY — never the actual digits in the message) and set a new password. Returns {sent, to, reason}."""
    try:
        from routes.otp_auth import _choose_otp_mobile
        from routes.whatsapp_service import send_whatsapp_text
        mob, channel = _choose_otp_mobile(user)
        if not mob:
            return {"sent": False, "to": None, "reason": "no mobile number on file"}
        admin = await db.users.find_one({"employee_id": admin_id}, {"_id": 0, "name": 1}) or {}
        first = (user.get("name") or "").split()[0].title() if user.get("name") else "there"
        how = ("your DATE OF BIRTH as DDMMYYYY (day, month, year with no spaces — e.g. 5 March 1990 = 05031990)" if has_dob
               else "the temporary password 1 (we have no date of birth on file for you — please ask HR to add it)")
        text = (f"Hi {first}, your Nishka One password was reset by {admin.get('name') or 'the administrator'}.\n\n"
                f"Sign in with your Employee ID {user.get('employee_id')} and {how}. The app will ask you to set a NEW password straight away — "
                f"the default stops working after that.\n\nIf you did not expect this, contact HR immediately. - Nishka One")
        res = await send_whatsapp_text(mob, text, context={"employee_id": user.get("employee_id"), "kind": "password_reset_default", "module": "employees"})
        digits = re.sub(r"\D", "", str(mob))
        masked = f"+{digits[:3]} •••• {digits[-4:]}" if len(digits) >= 7 else "on file"
        ok = bool((res or {}).get("success"))
        reason = None if ok else ("suppressed in preview (Safety Mode) — goes out in production" if (res or {}).get("suppressed") else ((res or {}).get("error") or (res or {}).get("reason") or "send failed"))
        return {"sent": ok, "to": masked, "channel": channel, "suppressed": bool((res or {}).get("suppressed")), "reason": reason}
    except Exception as e:  # noqa: BLE001
        logger.warning("reset-notice whatsapp to %s failed: %s", user.get("employee_id"), e)
        return {"sent": False, "to": None, "reason": str(e)[:120]}




class EmergencyResetRequest(BaseModel):
    secret_key: str
    new_password: str = "1"

def _check_emergency_secret(secret_key: str) -> None:
    """Break-glass endpoints: only usable when EMERGENCY_RESET_SECRET is set in
    the environment (no built-in default) and the caller presents it."""
    import hmac as _hmac
    reset_secret = (os.environ.get("EMERGENCY_RESET_SECRET") or "").strip()
    if not reset_secret or not _hmac.compare_digest(str(secret_key or ""), reset_secret):
        raise HTTPException(status_code=403, detail="Invalid secret key")


@router.post("/emergency-reset")
async def emergency_reset(req: EmergencyResetRequest, request: Request):
    """Emergency endpoint to unlock all admin accounts, reset passwords, and set admin permissions. Requires secret key."""
    _check_emergency_secret(req.secret_key)
    
    hashed = hash_password(req.new_password)
    admin_ids = ["superadmin", "007", "110"]
    unlocked = []
    
    for emp_id in admin_ids:
        user = await db.users.find_one({"employee_id": emp_id})
        if user:
            await db.users.update_one(
                {"employee_id": emp_id},
                {"$set": {
                    "password": hashed,
                    "is_locked": False,
                    "failed_login_attempts": 0,
                    "is_admin": True,
                    "is_active": True,
                    "status": "active"
                }}
            )
            await bump_session_epoch(emp_id)
            await db.audit_log.delete_many({
                "employee_id": emp_id,
                "action": {"$in": ["login_failed", "login_blocked"]}
            })
            unlocked.append(emp_id)
    
    real_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    await log_audit(employee_id="superadmin", action="emergency_reset", details=f"Accounts unlocked, password reset, admin granted: {', '.join(unlocked)}", ip_address=real_ip)
    
    return {
        "success": True,
        "message": f"Accounts unlocked, admin granted, password set to '{req.new_password}': {', '.join(unlocked)}"
    }



@router.post("/migrate-data")
async def migrate_data(req: EmergencyResetRequest, request: Request):
    """Migrate all data (users, departments, branches, forms) from bundled export. Requires secret key AND ALLOW_MIGRATE_DATA=true."""
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586 — it replaced every user / department / branch / form
    if (os.environ.get("ALLOW_MIGRATE_DATA") or "").strip().lower() not in ("true", "1", "yes"):
        raise HTTPException(status_code=403, detail="Data migration is disabled on this server")
    _check_emergency_secret(req.secret_key)
    
    import json
    
    # Load migration data
    data_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "migration_data.json")
    if not os.path.exists(data_path):
        raise HTTPException(status_code=404, detail="Migration data file not found")
    
    with open(data_path, 'r') as f:
        data = json.load(f)
    
    results = {}
    
    # Migrate users - replace all existing
    if data.get("users"):
        await db.users.delete_many({})
        # Hash password for all users
        for u in data["users"]:
            if not u.get("password") or not u["password"].startswith("$2"):
                u["password"] = hash_password(req.new_password)
        await db.users.insert_many(data["users"])
        results["users"] = len(data["users"])
    
    # Migrate departments
    if data.get("departments"):
        await db.departments.delete_many({})
        await db.departments.insert_many(data["departments"])
        results["departments"] = len(data["departments"])
    
    # Migrate branches → register into db.masters (the single source of truth);
    # db.branches is a derived mirror/view, so we seed masters then re-sync.
    # v213.145
    if data.get("branches"):
        from helpers.branch_sync import ensure_branch_master, branches_is_view, sync_branches_from_masters
        for b in data["branches"]:
            bid = b.get("branch_id") or b.get("name")
            if bid:
                await ensure_branch_master(bid, b.get("name") or bid)
        if not await branches_is_view():
            await db.branches.delete_many({})
            await db.branches.insert_many(data["branches"])
        await sync_branches_from_masters()
        results["branches"] = len(data["branches"])
    
    # Migrate forms
    if data.get("forms"):
        await db.forms.delete_many({})
        await db.forms.insert_many(data["forms"])
        results["forms"] = len(data["forms"])
    
    # Migrate settings
    if data.get("settings"):
        for s in data["settings"]:
            setting_type = s.get("setting_type")
            if setting_type:
                await db.settings.update_one({"setting_type": setting_type}, {"$set": s}, upsert=True)
        results["settings"] = len(data["settings"])
    
    # Ensure admin flags are set
    for emp_id in ["superadmin", "007", "110"]:
        await db.users.update_one(
            {"employee_id": emp_id},
            {"$set": {"is_admin": True, "is_active": True, "status": "active", "is_locked": False, "failed_login_attempts": 0}}
        )
    
    real_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    await log_audit(employee_id="superadmin", action="data_migration", details=f"Full data migration: {results}", ip_address=real_ip)
    
    return {
        "success": True,
        "message": "Data migration complete",
        "migrated": results
    }


class FeedbackRequest(BaseModel):
    from_employee_id: str
    from_name: str = ""
    subject: str
    message: str
    category: str = "general"

@router.post("/feedback")
async def submit_feedback(req: FeedbackRequest, request: Request):
    """Submit employee feedback — stored for admin review."""
    # Resolve employee details for richer data
    emp = await db.users.find_one({"employee_id": req.from_employee_id}, {"_id": 0, "name": 1, "department": 1, "branch_id": 1, "role": 1, "designation": 1})
    feedback = {
        "feedback_id": str(uuid.uuid4())[:8],
        "from_employee_id": req.from_employee_id,
        "from_name": req.from_name or (emp or {}).get("name", ""),
        "from_department": (emp or {}).get("department", ""),
        "from_branch": (emp or {}).get("branch_id", ""),
        "from_role": (emp or {}).get("role", ""),
        "from_designation": (emp or {}).get("designation", ""),
        "subject": req.subject,
        "message": req.message,
        "category": req.category,
        "status": "new",
        "admin_notes": "",
        "created_at": datetime.utcnow().isoformat(),
    }
    await db.feedback.insert_one(feedback)

    # Notify admins
    admins = await db.users.find({"is_admin": True}, {"_id": 0, "employee_id": 1}).to_list(20)
    for a in admins:
        await db.notifications.insert_one({
            "notification_id": str(uuid.uuid4()),
            "recipient_employee_id": a["employee_id"],
            "recipient_id": a["employee_id"],
            "type": "feedback",
            "title": f"New {req.category.title()} Feedback",
            "message": req.subject,
            "is_read": False,
            "created_at": datetime.utcnow().isoformat(),
        })

    # Confirmation notification for the submitter
    await db.notifications.insert_one({
        "notification_id": str(uuid.uuid4()),
        "recipient_employee_id": req.from_employee_id,
        "recipient_id": req.from_employee_id,
        "type": "feedback_confirmation",
        "title": "Feedback Received",
        "message": f"Your {req.category} feedback \"{req.subject}\" has been recorded. Thank you for sharing!",
        "is_read": False,
        "created_at": datetime.utcnow().isoformat(),
    })

    return {"success": True, "message": "Feedback submitted successfully"}

@router.get("/feedback")
async def get_feedback(employee_id: str = None, category: str = None, status: str = None):
    """Get feedback. If no filters, returns ALL feedback for admin portal."""
    query = {}
    if employee_id:
        query["from_employee_id"] = employee_id
    if category:
        query["category"] = category
    if status:
        query["status"] = status
    feedbacks = await db.feedback.find(query, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return feedbacks

@router.get("/feedback/stats")
async def get_feedback_stats():
    """Get feedback category counts and status summary for admin dashboard."""
    pipeline = [
        {"$group": {"_id": {"category": "$category", "status": "$status"}, "count": {"$sum": 1}}},
    ]
    results = await db.feedback.aggregate(pipeline).to_list(100)

    cats = {}
    total = 0
    new_count = 0
    for r in results:
        cat = r["_id"]["category"]
        st = r["_id"]["status"]
        cnt = r["count"]
        total += cnt
        if st == "new":
            new_count += cnt
        if cat not in cats:
            cats[cat] = {"total": 0, "new": 0, "reviewed": 0, "resolved": 0}
        cats[cat]["total"] += cnt
        cats[cat][st] = cats[cat].get(st, 0) + cnt

    return {"total": total, "new": new_count, "categories": cats}

class FeedbackUpdateRequest(BaseModel):
    status: str = None
    admin_notes: str = None

@router.put("/feedback/{feedback_id}")
async def update_feedback(feedback_id: str, req: FeedbackUpdateRequest):
    """Admin updates feedback status or notes."""
    update_fields = {}
    if req.status:
        update_fields["status"] = req.status
    if req.admin_notes is not None:
        update_fields["admin_notes"] = req.admin_notes
    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields to update")
    update_fields["updated_at"] = datetime.utcnow().isoformat()
    result = await db.feedback.update_one({"feedback_id": feedback_id}, {"$set": update_fields})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return {"success": True, "message": "Feedback updated"}
