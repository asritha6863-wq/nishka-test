"""Server-issued session tokens (JWT, HS256) + a single identity gate for every /api/* call.

Replaces the token-less "trust the client's requested_by/employee_id" model:
  • login / OTP / device-login mint a signed token (sub = employee_id, ver = per-user session_epoch)
  • the middleware requires it on all /api/* routes except an explicit public allowlist
  • any identity param the client sends (requested_by, employee_id, ...) must match the token's
    user — or, for target-style params, the caller must be management outranking the claimed user
  • revocation: per-user session_epoch bump, global force_logout_at, and a per-token (jti) denylist
"""
import os
import re
import json
import time
import uuid
import hmac
import hashlib
import secrets
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse

from database import db
from helpers.org import ROLE_RANK
from helpers.permissions import is_full_access, verify_permission

logger = logging.getLogger(__name__)

JWT_ALG = "HS256"
JWT_ISSUER = "nishka-one"
ACCESS_HOURS = float(os.environ.get("JWT_ACCESS_HOURS", "12"))
REFRESH_AFTER_SECONDS = int(os.environ.get("JWT_REFRESH_AFTER_MINUTES", "30")) * 60
REFRESH_HEADER = "X-Refreshed-Token"

_secret = (os.environ.get("JWT_SECRET") or "").strip()
if not _secret:
    _secret = secrets.token_hex(32)
    logger.warning("JWT_SECRET is not set — using a per-process random secret; every restart signs everyone out. Set JWT_SECRET in the environment.")
JWT_SECRET = _secret

# ── Public routes (no token) ──────────────────────────────────────────────
_PUBLIC_EXACT = {
    ("POST", "/api/login"),
    ("POST", "/api/auth/otp/request"),
    ("POST", "/api/auth/otp/verify"),
    ("POST", "/api/auth/device-login"),
    ("GET", "/api/auth/session-policy"),
    ("GET", "/api/health"),
    ("GET", "/api/health/ping"),
    ("GET", "/api/safety-mode"),
    ("GET", "/api/security/config"),
    ("POST", "/api/security/screenshot-attempt"),
    ("POST", "/api/password/validate"),
    ("GET", "/api/portal"),
    ("GET", "/api/manual"),
    ("POST", "/api/manual/track"),
    ("GET", "/api/docs"),
    ("GET", "/api/redoc"),
    ("GET", "/api/openapi.json"),
    ("POST", "/api/emergency-reset"),
    ("POST", "/api/migrate-data"),
    ("GET", "/api/whatsapp/engati/delivery-webhook"),
    ("POST", "/api/whatsapp/engati/delivery-webhook"),
    ("GET", "/api/crm/webhooks/meta"),
    ("POST", "/api/crm/webhooks/meta"),
}
_PUBLIC_PREFIXES = (
    "/api/portal-assets/",
    "/api/sales-report/file/",
    "/api/sales-dashboard/v2/stock-velocity-radar/views/by-token/",
)
_PUBLIC_RE = (re.compile(r"^/api/permission-audits/signoff/[^/]+(/diff|/pdf)?$"),)


def is_public(method: str, path: str) -> bool:
    if (method, path) in _PUBLIC_EXACT:
        return True
    if path.startswith(_PUBLIC_PREFIXES):
        return True
    return any(r.match(path) for r in _PUBLIC_RE)


# ── Identity params ───────────────────────────────────────────────────────
# Always the caller by convention → must equal the token user.
STRICT_IDENTITY_PARAMS = ("requested_by", "requester_id", "reset_by", "viewer_id", "actor", "performed_by")
# Usually the caller, but also used as a *target* by management (view a report's
# staff member, act on behalf of a subordinate) → allowed only when the caller
# is management AND strictly outranks the claimed user.
SCOPED_IDENTITY_PARAMS = ("employee_id", "uploaded_by", "submitted_by", "changed_by", "from_employee_id")
_ALL_IDENTITY_PARAMS = STRICT_IDENTITY_PARAMS + SCOPED_IDENTITY_PARAMS
MANAGEMENT_MIN_RANK = 50
_BODY_INSPECT_MAX = 2_000_000


def actor_rank(u: Optional[dict]) -> int:
    if not u:
        return 0
    role = (u.get("role") or "employee").strip().lower()
    if is_full_access(u.get("employee_id", ""), role) or u.get("is_admin"):
        return 1000
    if role == "hr":
        return 999  # HR administers every staff record (payroll/attendance/docs) except SuperAdmin-equivalents
    return ROLE_RANK.get(role, 10)


def subject_rank(u: Optional[dict]) -> int:
    if not u:
        return 0
    role = (u.get("role") or "employee").strip().lower()
    if role == "superadmin":
        return 1000
    r = ROLE_RANK.get(role, 10)
    # Owner-equivalents / is_admin are highly protected (only HR/SuperAdmin may act on them)
    return max(r, 100) if (u.get("is_admin") or is_full_access(u.get("employee_id", ""), role)) else r


def actor_outranks(actor: dict, subject: Optional[dict]) -> bool:
    ar = actor_rank(actor)
    return ar >= 1000 or (ar >= MANAGEMENT_MIN_RANK and ar > subject_rank(subject))


# ── Tokens ────────────────────────────────────────────────────────────────
def create_access_token(employee_id: str, session_epoch: int = 0) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(employee_id),
        "ver": int(session_epoch or 0),
        "jti": uuid.uuid4().hex,
        "iss": JWT_ISSUER,
        "iat": now,
        "exp": now + timedelta(hours=ACCESS_HOURS),
    }
    return jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALG)


def decode_token(token: str) -> dict:
    return jwt.decode(
        token, JWT_SECRET, algorithms=[JWT_ALG], issuer=JWT_ISSUER,
        options={"require": ["sub", "exp", "iat", "ver", "jti"]},
    )


async def issue_token_for(employee_id: str) -> str:
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "session_epoch": 1})
    return create_access_token(employee_id, (u or {}).get("session_epoch", 0))


async def bump_session_epoch(employee_id: str) -> None:
    """Invalidate every existing token of one user (password reset, admin action)."""
    await db.users.update_one({"employee_id": employee_id}, {"$inc": {"session_epoch": 1}})
    _user_cache.pop(employee_id, None)


async def revoke_token(claims: dict) -> None:
    exp = datetime.fromtimestamp(int(claims.get("exp") or 0), tz=timezone.utc)
    await db.revoked_tokens.update_one({"jti": claims["jti"]}, {"$set": {"jti": claims["jti"], "exp": exp}}, upsert=True)
    _revoked_jtis.add(claims["jti"])


async def ensure_indexes() -> None:
    try:
        await db.revoked_tokens.create_index("exp", expireAfterSeconds=0)
        await db.revoked_tokens.create_index("jti", unique=True)
        await db.users.update_many({"session_epoch": {"$exists": False}}, {"$set": {"session_epoch": 0}})
    except Exception as e:
        logger.warning(f"session_auth.ensure_indexes: {e}")


def hash_device_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def device_secret_matches(secret: str, stored_hash: Optional[str]) -> bool:
    return bool(stored_hash) and hmac.compare_digest(hash_device_secret(secret), stored_hash)


# ── Small TTL caches (keep the shared Atlas M0 tier calm) ────────────────
_USER_TTL = 20.0
_user_cache: dict = {}
_policy_cache = {"ts": 0.0, "force": 0}
_revoked_jtis: set = set()
_revoked_loaded = 0.0
_USER_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "is_active": 1, "session_epoch": 1}


async def get_user_cached(employee_id: str) -> Optional[dict]:
    hit = _user_cache.get(employee_id)
    now = time.monotonic()
    if hit and now - hit[0] < _USER_TTL:
        return hit[1]
    u = await db.users.find_one({"employee_id": employee_id}, _USER_PROJ)
    if len(_user_cache) > 3000:
        _user_cache.clear()
    _user_cache[employee_id] = (now, u)
    return u


def invalidate_user_cache(employee_id: Optional[str] = None) -> None:
    if employee_id:
        _user_cache.pop(employee_id, None)
    else:
        _user_cache.clear()


async def _force_logout_ts() -> int:
    now = time.monotonic()
    if now - _policy_cache["ts"] < _USER_TTL:
        return _policy_cache["force"]
    force = 0
    try:
        doc = await db.settings.find_one({"setting_type": "session_policy"}, {"_id": 0, "config": 1})
        iso = ((doc or {}).get("config") or {}).get("force_logout_at")
        if iso:
            dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            force = int(dt.timestamp())
    except Exception:
        force = 0
    _policy_cache.update(ts=now, force=force)
    return force


async def _is_revoked(jti: str) -> bool:
    global _revoked_loaded, _revoked_jtis
    if time.monotonic() - _revoked_loaded > 10:
        try:
            rows = await db.revoked_tokens.find({}, {"_id": 0, "jti": 1}).to_list(10000)
            _revoked_jtis = {r["jti"] for r in rows}
        except Exception:
            pass
        _revoked_loaded = time.monotonic()
    return jti in _revoked_jtis


# ── Middleware ────────────────────────────────────────────────────────────
def _deny(status: int, code: str, message: str) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
    return JSONResponse(status_code=status, content={"detail": message, "code": code}, headers=headers)


def _extract_token(request: Request) -> Optional[str]:
    auth = request.headers.get("authorization") or ""
    scheme, _, tok = auth.partition(" ")
    if scheme.lower() == "bearer" and tok.strip():
        return tok.strip()
    if request.method == "GET":
        q = request.query_params.get("_tk")
        if q:
            return q
    return None


async def _collect_identity(request: Request) -> list:
    pairs = []
    q = request.query_params
    for k in _ALL_IDENTITY_PARAMS:
        v = q.get(k)
        if v and v.strip():
            pairs.append((k, v.strip()))
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        ctype = (request.headers.get("content-type") or "").lower()
        if "application/json" in ctype:
            try:
                clen = int(request.headers.get("content-length") or 0)
            except ValueError:
                clen = 0
            if 0 < clen <= _BODY_INSPECT_MAX:
                try:
                    data = json.loads(await request.body() or b"null")
                except Exception:
                    data = None
                if isinstance(data, dict):
                    for k in _ALL_IDENTITY_PARAMS:
                        v = data.get(k)
                        if isinstance(v, str) and v.strip():
                            pairs.append((k, v.strip()))
    return pairs


async def _identity_problem(actor: dict, pairs: list) -> Optional[str]:
    me = str(actor.get("employee_id"))
    for key, val in pairs:
        if val == me:
            continue
        if key in STRICT_IDENTITY_PARAMS or actor_rank(actor) < MANAGEMENT_MIN_RANK:
            return f"'{key}' does not match the signed-in user"
        if actor_rank(actor) >= 1000:
            continue
        subject = await get_user_cached(val)
        if not actor_outranks(actor, subject):
            return f"You are not allowed to act as '{val}'"
    return None


async def _log_security_event(actor: dict, request: Request, reason: str) -> None:
    try:
        await db.security_events.insert_one({
            "id": uuid.uuid4().hex,
            "type": "identity_mismatch",
            "employee_id": actor.get("employee_id"),
            "name": actor.get("name"),
            "method": request.method,
            "path": request.url.path,
            "query": str(request.url.query or "")[:500],
            "reason": reason,
            "ip": (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (request.client.host if request.client else ""),
            "at": datetime.now(timezone.utc).isoformat(),
        })
    except Exception:
        pass


async def session_auth_middleware(request: Request, call_next):
    path = request.url.path or ""
    method = request.method.upper()
    if method == "OPTIONS" or not path.startswith("/api/") or is_public(method, path):
        return await call_next(request)

    token = _extract_token(request)
    if not token:
        return _deny(401, "auth_required", "Please sign in to continue")
    try:
        claims = decode_token(token)
    except jwt.ExpiredSignatureError:
        return _deny(401, "token_expired", "Your session has expired. Please sign in again")
    except jwt.InvalidTokenError:
        return _deny(401, "token_invalid", "Invalid session. Please sign in again")

    eid = str(claims.get("sub") or "")
    user = await get_user_cached(eid)
    if not user or user.get("is_active") is False:
        return _deny(401, "account_inactive", "This account is not active. Please contact your administrator")
    if int(claims.get("ver") or 0) != int(user.get("session_epoch") or 0):
        return _deny(401, "session_revoked", "Your session was signed out. Please sign in again")
    if int(claims.get("iat") or 0) < await _force_logout_ts():
        return _deny(401, "session_revoked", "Your session has ended. Please sign in again")
    if await _is_revoked(claims.get("jti", "")):
        return _deny(401, "session_revoked", "You have been signed out. Please sign in again")

    problem = await _identity_problem(user, await _collect_identity(request))
    if problem:
        await _log_security_event(user, request, problem)
        return _deny(403, "identity_mismatch", problem)

    request.state.auth_user = user
    request.state.auth_claims = claims
    response = await call_next(request)
    if time.time() - int(claims.get("iat") or 0) > REFRESH_AFTER_SECONDS:
        response.headers[REFRESH_HEADER] = create_access_token(eid, user.get("session_epoch", 0))
    return response


# ── Helpers for route code ────────────────────────────────────────────────
def current_actor(request: Optional[Request]) -> dict:
    return (getattr(request.state, "auth_user", None) if request is not None else None) or {}


def actor_id(request: Optional[Request]) -> str:
    return str(current_actor(request).get("employee_id") or "")


async def require_actor_permission(request: Request, module: str, action: str) -> dict:
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) >= 1000:
        return actor
    if not await verify_permission(actor["employee_id"], module, action):
        raise HTTPException(status_code=403, detail=f"You do not have '{action}' permission on {module}")
    return actor
