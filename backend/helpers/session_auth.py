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
import asyncio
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
from helpers import portal_cookie
from helpers.org import ROLE_RANK
from helpers.permissions import is_full_access, verify_permission

logger = logging.getLogger(__name__)

JWT_ALG = "HS256"
JWT_ISSUER = "nishka-one"
ACCESS_HOURS = float(os.environ.get("JWT_ACCESS_HOURS", "12"))
REFRESH_AFTER_SECONDS = int(os.environ.get("JWT_REFRESH_AFTER_MINUTES", "30")) * 60
REFRESH_HEADER = "X-Refreshed-Token"
DOWNLOAD_TOKEN_SECONDS = int(os.environ.get("DOWNLOAD_TOKEN_SECONDS", "300"))
DOWNLOAD_SCOPE = "download"

_secret = (os.environ.get("JWT_SECRET") or "").strip()
if not _secret:
    _secret = secrets.token_hex(32)
    logger.warning("JWT_SECRET is not set — using a per-process random secret; every restart signs everyone out. Set JWT_SECRET in the environment.")
JWT_SECRET = _secret

# ── Public routes (no token) ──────────────────────────────────────────────
_PUBLIC_EXACT = {
    ("POST", "/api/login"),
    ("POST", "/api/portal-login/start"),    # pt.528 — admin portal: password, then a WhatsApp code
    ("POST", "/api/portal-login/verify"),
    ("POST", "/api/portal-login/resend"),
    ("POST", "/api/signin-code/verify"),   # pt.529 — app: the code after password / Face ID
    ("POST", "/api/signin-code/resend"),
    ("POST", "/api/auth/otp/request"),
    ("POST", "/api/auth/otp/verify"),
    ("POST", "/api/auth/password-reset/request"),   # pt.318 — forgot password (OTP-verified)
    ("POST", "/api/auth/password-reset/verify"),
    ("POST", "/api/auth/password-reset/complete"),
    ("POST", "/api/auth/unlock/request"),   # pt.345 — self-unlock with a WhatsApp / e-mail code
    ("POST", "/api/auth/unlock/verify"),
    ("POST", "/api/auth/device-login"),
    ("POST", "/api/view-as/redeem"),   # pt.619 — the staff app trades the portal's single-use, 60-second code for a view-only token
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
    ("GET", "/api/whatsapp/nexus/delivery-webhook"),
    ("POST", "/api/whatsapp/nexus/delivery-webhook"),
    ("GET", "/api/whatsapp/engati/inbound-webhook"),   # pt.379 — PO copy from WhatsApp (token in URL)
    ("POST", "/api/whatsapp/engati/inbound-webhook"),
    ("GET", "/api/crm/webhooks/meta"),
    ("POST", "/api/crm/webhooks/meta"),
    ("POST", "/api/cron/travel-passport-nudges"),  # pt.354 — platform cron; the route checks WEBHOOK_CRON_SECRET itself
    ("POST", "/api/cron/travel-finance-digest"),   # pt.355 — monthly travel spend digest to Finance (same secret check)
    ("POST", "/api/cron/travel-approver-digest"),  # pt.364 — 09:00 approver digest (same secret check)
    ("POST", "/api/cron/scheme-overdue-reminders"),  # pt.380 — daily overdue scheme-instalment nudges (same secret check)
    ("POST", "/api/cron/scheme-weekly-payout"),  # pt.381 — Monday scheme payout sheet
    ("POST", "/api/cron/scheme-customer-nudges"),  # pt.381 — customer instalment reminders
    ("POST", "/api/cron/scheme-overdue-sheet"),  # pt.384 — Monday overdue follow-up e-mail per store
    ("POST", "/api/cron/pending-upload-alert"),  # pt.388 — 21:00 UAE pending sales-upload WhatsApp (same secret check)
    ("POST", "/api/cron/scheme-upload-reminder"),  # pt.391 — Monday 14:00 UAE scheme Installment Report reminder (same secret check)
    ("POST", "/api/cron/store-head-digest"),  # pt.396 — 10:30 UAE store-head scheme digest (same secret check)
    ("POST", "/api/cron/crm-uploader-reminder"),  # pt.396 — CRM customer-file reminder to the loading staff (same secret check)
    ("POST", "/api/cron/ai-morning-briefing"),  # pt.461 — 10:00 UAE Claude morning briefing (same secret check)
    ("POST", "/api/travel/inbound-quote"),         # pt.373 — inbound-mail hook (Mailgun / SendGrid / Power Automate); the route checks TRAVEL_INBOUND_SECRET itself
}
_PUBLIC_PREFIXES = (
    "/api/public/activate/",  # HR step 4 - set the password from the activation / reset e-mail link (random token, 24 h, once)
    "/api/public/candidate/",  # HR step 3B - the private candidate portal (secret link + one-time e-mail code)
    "/api/public/careers/",  # HR step 2 - the public Careers page and Apply form (job list, job page, CV upload)
    "/api/portal-assets/",
    "/api/procurement-portal",
    "/api/procurement/go/",  # pt.280 — WhatsApp short links (302 → portal, which still needs login)
    "/api/l/",  # pt.547 — every WhatsApp short link (random code → 302 to the real page, which keeps its own login / token)
    "/api/procurement/open/",  # pt.499 — alert links: phone → app, computer → portal (both still need login)
    "/api/auth/unlock-link/",  # pt.345 — admin one-tap unlock page (token in URL, single-use)
    "/api/auth/not-me/",  # pt.408 — "This wasn't me" page from the sign-in e-mail (token in URL, single-use)
    "/api/procurement/po-ack/",  # pt.345 — supplier PO acknowledgement page (token in URL)
    "/api/procurement/grn-proof/",  # pt.436 — supplier proof-of-delivery PDF (hashed token in URL, 90 days)
    "/api/travel/stay-rating/",  # pt.512 — guest rates the hotel from the check-out WhatsApp (hashed per-guest token in URL, 21 days, 1–5 stars only)
    "/api/travel/hotel-reply/",  # pt.509 — hotel answers the room enquiry / confirms the booking / sends the voucher (hashed token in URL, single-use per step, 14 days)
    "/api/travel/confirm/",  # pt.376 — requester one-tap confirm page for a single-quote recommendation (hashed token in URL, single-use)
    "/api/attendance/punch-decide/",  # pt.502 — manager one-tap approve / reject of a punch at another store (hashed token, single-use)
    "/api/procurement/decide/",  # pt.425 — approver one-tap decide page from the approval alert (hashed token in URL, single-use)
    "/api/ticket-confirm/link/",  # pt.593 — store confirms + rates a finished ticket from the e-mail button (hashed token, 7 days, dies when the ticket stops waiting)
    "/api/ticket-handler/link/",  # pt.627 — the handler's 'Checking now' button in the ticket e-mail (hashed token, 7 days, that person only, dies when the ticket leaves them)
    "/api/ticket-decide/",  # pt.507 — ticket approver one-tap Approve / Reject from WhatsApp (hashed token in URL, single-use, 7 days)
    "/api/ai/voice/wa/",  # pt.640 — a WhatsApp answer, spoken (48-character random code in the URL, kept 7 days; the recording only)
    "/api/cert/",  # pt.631 — the page behind the QR code of a training certificate (code in the URL that only the server can make; read-only)
    "/api/approve/",  # pt.508 — every module's one-tap Approve / Reject (hashed token, single-use, WhatsApp 24 h / e-mail 48 h)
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
def create_access_token(employee_id: str, session_epoch: int = 0, sid: Optional[str] = None) -> str:
    """Session token. `sid` identifies the sign-in (device/browser) and survives
    sliding refreshes, so one entry in the Active Sessions list = one sid."""
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(employee_id),
        "ver": int(session_epoch or 0),
        "sid": sid or uuid.uuid4().hex,
        "jti": uuid.uuid4().hex,
        "iss": JWT_ISSUER,
        "iat": now,
        "exp": now + timedelta(hours=ACCESS_HOURS),
    }
    return jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALG)


def create_download_token(claims: dict, path_prefix: str = "/api/", view: Optional[dict] = None) -> str:
    """Short-lived (5 min), GET-only token accepted ONLY via `?_tk=` for the
    given path prefix — so the real session token never appears in a URL.
    pt.617 — minted while viewing as someone, the link is answered as that person too."""
    now = datetime.now(timezone.utc)
    dl = {
        "sub": str(claims["sub"]),
        "ver": int(claims.get("ver") or 0),
        "sid": claims.get("sid") or "",
        "jti": uuid.uuid4().hex,
        "iss": JWT_ISSUER,
        "iat": now,
        "exp": now + timedelta(seconds=DOWNLOAD_TOKEN_SECONDS),
        "scope": DOWNLOAD_SCOPE,
        "pth": path_prefix,
    }
    if view:
        dl["va"] = {"vid": view["vid"], "by": view["by"], "bsid": view["bsid"], "sub": view["target"], "exp": view["exp"]}
    return jwt.encode(dl, JWT_SECRET, algorithm=JWT_ALG)


def decode_token(token: str) -> dict:
    return jwt.decode(
        token, JWT_SECRET, algorithms=[JWT_ALG], issuer=JWT_ISSUER,
        options={"require": ["sub", "exp", "iat", "ver", "jti"]},
    )


async def issue_token_for(employee_id: str, sid: Optional[str] = None) -> str:
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "session_epoch": 1})
    return create_access_token(employee_id, (u or {}).get("session_epoch", 0), sid)


# ── Session registry (Active Sessions screen) ────────────────────────────
def describe_client(request: Optional[Request]) -> dict:
    """Best-effort device label: explicit app headers first, else the User-Agent."""
    if request is None:
        return {"device_label": "Unknown device", "platform": "", "user_agent": "", "device_id": ""}
    h = request.headers
    ua = (h.get("user-agent") or "")[:300]
    label = (h.get("x-device-label") or "").strip()[:80]
    platform = (h.get("x-device-platform") or "").strip().lower()[:20]
    device_id = (h.get("x-device-id") or "").strip()[:80]
    if not label:
        low = ua.lower()
        if "okhttp" in low or "expo" in low and "android" in low:
            label, platform = "Nishka One app (Android)", platform or "android"
        elif "cfnetwork" in low or "darwin" in low:
            label, platform = "Nishka One app (iOS)", platform or "ios"
        else:
            browser = "Edge" if "edg/" in low else "Chrome" if "chrome" in low else "Firefox" if "firefox" in low else "Safari" if "safari" in low else "Browser"
            osn = "Windows" if "windows" in low else "macOS" if "mac os" in low else "Android" if "android" in low else "iOS" if ("iphone" in low or "ipad" in low) else "Linux" if "linux" in low else ""
            label = f"{browser} on {osn}" if osn else browser
            platform = platform or "web"
    return {"device_label": label, "platform": platform, "user_agent": ua, "device_id": device_id}


def client_ip(request: Optional[Request]) -> str:
    if request is None:
        return ""
    return (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (request.client.host if request.client else "")


async def record_session(token: str, request: Optional[Request], via: str) -> None:
    """Write the session row; if this device was never seen for the user (and
    the user has signed in before, so the very first login after rollout is
    silent) fire the new-device WhatsApp/in-app nudge in the background."""
    try:
        claims = decode_token(token)
        info = describe_client(request)
        now = datetime.now(timezone.utc)
        eid = claims["sub"]
        fingerprint = info.get("device_id") or f"{info.get('device_label','')}|{info.get('platform','')}"
        known_device = await db.sessions.count_documents({"employee_id": eid, "fingerprint": fingerprint}) > 0
        has_history = known_device or await db.sessions.count_documents({"employee_id": eid}) > 0
        doc = {
            "sid": claims["sid"], "employee_id": eid, "via": via, "fingerprint": fingerprint,
            "created_at": now, "last_seen_at": now, "exp": datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc),
            "ip": client_ip(request), "active": True, "new_device": bool(has_history and not known_device), **info,
        }
        await db.sessions.update_one({"sid": claims["sid"]}, {"$set": doc}, upsert=True)
        from helpers.security_alerts import post_login_checks
        asyncio.create_task(post_login_checks(eid, doc, known_device, has_history))
    except Exception as e:
        logger.warning(f"record_session failed: {e}")


_last_seen_written: dict = {}


async def _touch_session(sid: str, exp_ts: Optional[int] = None) -> None:
    now = time.monotonic()
    if not sid or now - _last_seen_written.get(sid, 0) < 60:
        return
    _last_seen_written[sid] = now
    if len(_last_seen_written) > 5000:
        _last_seen_written.clear()
    upd = {"last_seen_at": datetime.now(timezone.utc)}
    if exp_ts:
        upd["exp"] = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
    try:
        await db.sessions.update_one({"sid": sid}, {"$set": upd})
    except Exception:
        pass


async def list_sessions(employee_id: str) -> list:
    now = datetime.now(timezone.utc)
    rows = await db.sessions.find(
        {"employee_id": employee_id, "active": True, "exp": {"$gt": now}},
        {"_id": 0, "user_agent": 0},
    ).sort("last_seen_at", -1).to_list(200)
    for r in rows:
        for k in ("created_at", "last_seen_at", "exp"):
            if isinstance(r.get(k), datetime):
                r[k] = r[k].isoformat()
    return rows


async def revoke_session(sid: str) -> bool:
    doc = await db.sessions.find_one({"sid": sid}, {"_id": 0, "exp": 1})
    exp = (doc or {}).get("exp") or (datetime.now(timezone.utc) + timedelta(hours=ACCESS_HOURS))
    await db.revoked_tokens.update_one({"sid": sid}, {"$set": {"sid": sid, "exp": exp}}, upsert=True)
    await db.sessions.update_one({"sid": sid}, {"$set": {"active": False, "revoked_at": datetime.now(timezone.utc)}})
    _revoked_sids.add(sid)
    return bool(doc)


async def revoke_all_sessions(employee_id: str, except_sid: Optional[str] = None) -> int:
    q = {"employee_id": employee_id, "active": True}
    if except_sid:
        q["sid"] = {"$ne": except_sid}
    rows = await db.sessions.find(q, {"_id": 0, "sid": 1}).to_list(500)
    for r in rows:
        await revoke_session(r["sid"])
    return len(rows)


async def bump_session_epoch(employee_id: str) -> None:
    """Invalidate every existing token of one user (password reset, admin action)."""
    await db.users.update_one({"employee_id": employee_id}, {"$inc": {"session_epoch": 1}})
    _user_cache.pop(employee_id, None)
    try:
        await db.sessions.update_many({"employee_id": employee_id, "active": True}, {"$set": {"active": False, "revoked_at": datetime.now(timezone.utc)}})
    except Exception:
        pass


async def revoke_token(claims: dict) -> None:
    """Sign out the calling session (its sid — covers every refreshed token of it)."""
    if claims.get("sid"):
        await revoke_session(claims["sid"])
        return
    exp = datetime.fromtimestamp(int(claims.get("exp") or 0), tz=timezone.utc)
    await db.revoked_tokens.update_one({"jti": claims["jti"]}, {"$set": {"jti": claims["jti"], "exp": exp}}, upsert=True)
    _revoked_jtis.add(claims["jti"])


async def ensure_indexes() -> None:
    try:
        await db.revoked_tokens.create_index("exp", expireAfterSeconds=0)
        idx = await db.revoked_tokens.index_information()
        if "jti_1" in idx and not idx["jti_1"].get("sparse"):
            await db.revoked_tokens.drop_index("jti_1")
        await db.revoked_tokens.create_index("jti", unique=True, sparse=True)
        await db.revoked_tokens.create_index("sid", sparse=True)
        await db.sessions.create_index("exp", expireAfterSeconds=7 * 24 * 3600)
        await db.sessions.create_index("sid", unique=True)
        await db.sessions.create_index([("employee_id", 1), ("active", 1)])
        await db.sessions.create_index([("employee_id", 1), ("fingerprint", 1)])
        await db.security_events.create_index([("type", 1), ("employee_id", 1), ("at", -1)])
        await db.security_events.create_index([("type", 1), ("at", -1)])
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
_revoked_sids: set = set()
_revoked_loaded = 0.0
_USER_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "is_active": 1, "session_epoch": 1, "locked_until": 1, "must_change_password": 1,
              "department": 1, "download_access": 1}
# pt.457 — while a reset/default password is still in force, only these calls go through.
_MUST_CHANGE_ALLOWED = {"/api/password/change", "/api/password/validate", "/api/auth/logout", "/api/auth/session-policy"}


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


async def _is_revoked(jti: str, sid: str = "") -> bool:
    global _revoked_loaded, _revoked_jtis, _revoked_sids
    if time.monotonic() - _revoked_loaded > 10:
        try:
            rows = await db.revoked_tokens.find({}, {"_id": 0, "jti": 1, "sid": 1}).to_list(20000)
            _revoked_jtis = {r["jti"] for r in rows if r.get("jti")}
            _revoked_sids = {r["sid"] for r in rows if r.get("sid")}
        except Exception:
            pass
        _revoked_loaded = time.monotonic()
    return jti in _revoked_jtis or (bool(sid) and sid in _revoked_sids)


# ── Middleware ────────────────────────────────────────────────────────────
def _deny(status: int, code: str, message: str) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
    return JSONResponse(status_code=status, content={"detail": message, "code": code}, headers=headers)


def _extract_token(request: Request) -> tuple:
    """Returns (token, from_query). Header = session token; `?_tk=` (GET only)
    must be a short-lived download token."""
    auth = request.headers.get("authorization") or ""
    scheme, _, tok = auth.partition(" ")
    if scheme.lower() == "bearer" and tok.strip():
        return tok.strip(), False
    if request.method == "GET":
        q = request.query_params.get("_tk")
        if q:
            return q, True
    tok = portal_cookie.read(request)   # pt.609 — admin portal: the HttpOnly session cookie (same-origin calls only)
    if tok:
        request.state.portal_cookie = True
        return tok, False
    return None, False


async def _body_fields(request: Request) -> dict:
    """Top-level fields of the body, whatever content type or length header the client sent
    (FastAPI also reads `application/*+json`; chunked bodies carry no length)."""
    ctype = (request.headers.get("content-type") or "").lower()
    if ctype.startswith("multipart/"):
        return {}
    try:
        raw = await request.body()
    except Exception:
        return {}
    if not raw:
        return {}
    if "x-www-form-urlencoded" in ctype:
        from urllib.parse import parse_qsl
        try:
            return dict(parse_qsl(raw.decode("utf-8", "replace")))
        except Exception:
            return {}
    try:
        data = json.loads(raw) if len(raw) <= 262_144 else await asyncio.to_thread(json.loads, raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


async def _collect_identity(request: Request) -> list:
    pairs = []
    q = request.query_params
    for k in _ALL_IDENTITY_PARAMS:
        for v in q.getlist(k):
            if v and v.strip():
                pairs.append((k, v.strip()))
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        data = await _body_fields(request)
        for k in _ALL_IDENTITY_PARAMS:
            v = data.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                v = str(v)
            if isinstance(v, str) and v.strip():
                pairs.append((k, v.strip()))
    return pairs


async def _identity_problem(actor: dict, pairs: list) -> Optional[tuple]:
    """Returns (message, (key, claimed_value)) on a violation, else None."""
    me = str(actor.get("employee_id"))
    hr_admin = None
    for key, val in pairs:
        if val == me:
            continue
        if key in STRICT_IDENTITY_PARAMS:
            return f"'{key}' does not match the signed-in user", (key, val)
        if actor_rank(actor) >= 1000:
            continue
        if hr_admin is None:  # pt.412 — Employees → Edit holders act on any staff record (reset password, add joiner)
            from helpers.permissions import verify_permission as _vp
            hr_admin = await _vp(me, "employees", "update")
        if hr_admin:
            continue
        if actor_rank(actor) < MANAGEMENT_MIN_RANK:
            return f"'{key}' does not match the signed-in user", (key, val)
        subject = await get_user_cached(val)
        if not actor_outranks(actor, subject):
            return f"You are not allowed to act as '{val}'", (key, val)
    return None


async def _log_security_event(actor: dict, request: Request, reason: str, claimed: tuple = ("", "")) -> None:
    try:
        info = describe_client(request)
        await db.security_events.insert_one({
            "id": uuid.uuid4().hex,
            "type": "identity_mismatch",
            "employee_id": actor.get("employee_id"),
            "name": actor.get("name"),
            "role": actor.get("role"),
            "method": request.method,
            "path": request.url.path,
            "query": str(request.url.query or "").replace("_tk=", "_tk=<redacted>")[:500],
            "claimed_key": claimed[0],
            "claimed_value": claimed[1],
            "reason": reason,
            "ip": client_ip(request),
            "device_label": info["device_label"],
            "platform": info["platform"],
            "at": datetime.now(timezone.utc).isoformat(),
        })
    except Exception:
        pass


async def session_auth_middleware(request: Request, call_next):
    return await portal_cookie.after(request, await _session_gate(request, call_next), int(ACCESS_HOURS * 3600))


async def _session_gate(request: Request, call_next):
    path = request.url.path or ""
    method = request.method.upper()
    if method == "OPTIONS" or not path.startswith("/api/") or is_public(method, path):
        return await call_next(request)

    token, from_query = _extract_token(request)
    if not token:
        return _deny(401, "auth_required", "Please sign in to continue")
    try:
        claims = decode_token(token)
    except jwt.ExpiredSignatureError:
        return _deny(401, "token_expired", "Your session has expired. Please sign in again" if not from_query else "This download link has expired. Please open it again from the app")
    except jwt.InvalidTokenError:
        return _deny(401, "token_invalid", "Invalid session. Please sign in again")
    is_download = claims.get("scope") == DOWNLOAD_SCOPE
    if from_query and not is_download:
        return _deny(401, "token_invalid", "Session tokens are not accepted in links. Please open the download from the app")
    if is_download and (not from_query or not path.startswith(str(claims.get("pth") or "/api/"))):
        return _deny(401, "token_invalid", "This download link is not valid here")

    eid = str(claims.get("sub") or "")
    user = await get_user_cached(eid)
    if not user or user.get("is_active") is False:
        return _deny(401, "account_inactive", "This account is not active. Please contact your administrator")
    from helpers.security_alerts import lock_remaining, lock_message
    _until = lock_remaining(user)
    if _until:
        return _deny(401, "account_locked", lock_message(_until, user.get("lock_reason")))
    if int(claims.get("ver") or 0) != int(user.get("session_epoch") or 0):
        return _deny(401, "session_revoked", "Your session was signed out. Please sign in again")
    if int(claims.get("iat") or 0) < await _force_logout_ts():
        return _deny(401, "session_revoked", "Your session has ended. Please sign in again")
    if await _is_revoked(claims.get("jti", ""), claims.get("sid", "")):
        return _deny(401, "session_revoked", "You have been signed out. Please sign in again")
    if user.get("must_change_password") and path not in _MUST_CHANGE_ALLOWED:
        return _deny(401, "password_change_required", "For your security you need to set a new password. Please sign in again and choose one")

    # pt.617 — View As Staff: the viewer's own sign-in + a grant → answered as the other person, reads only
    from helpers import view_as
    view, real = None, user
    grant = (claims.get("va") if is_download else request.headers.get("x-view-as")) or None
    own = path.startswith(view_as.OWN_PATHS)
    vo = claims.get("vo")   # pt.619 — a one-click view from the portal: this token is not a sign-in, it only looks as that one person
    if vo and path not in view_as.VO_PATHS:
        if own:
            return _deny(403, "view_only", "View only — this tab can only look as the person. Nothing was changed.")
        if not grant:
            return _deny(403, "view_as_ended", view_as.ENDED)
    if grant and not own:
        view, why = await view_as.resolve(grant, user, claims)
        if view and vo and view["vid"] != vo:
            view, why = None, view_as.ENDED
        if not view:
            return _deny(403, "view_as_ended", why)
        if method not in ("GET", "HEAD") and path not in view_as.WRITES_OK:
            return _deny(403, "view_only", f"View only — you are viewing as {view['name']}. Nothing was changed.")
        user = view["user"]

    problem = await _identity_problem(user, await _collect_identity(request))
    if problem and view:
        return _deny(403, "identity_mismatch", problem[0])
    if problem:
        await _log_security_event(user, request, problem[0], problem[1])
        try:
            from helpers.security_alerts import check_impersonation_streak, lock_message
            lock = await check_impersonation_streak(user)
            if lock:
                return _deny(401, "account_locked", lock_message(lock["locked_until"]))
        except Exception as e:
            logger.warning(f"impersonation streak check failed: {e}")
        return _deny(403, "identity_mismatch", problem[0])

    request.state.auth_user = user
    request.state.auth_claims = claims
    request.state.view_as = view
    try:  # pt.401 — remember which app build this employee is on (hourly, fire-and-forget)
        from helpers.app_build import remember_app_build
        remember_app_build(eid, request.headers)
    except Exception:  # noqa: BLE001
        pass
    if view:   # nothing is written, nothing is sent while the request is answered
        from helpers.db_guard import VIEW_ONLY, VIEW_ONLY_SECONDS
        _tok = VIEW_ONLY.set({**view, "until": time.monotonic() + VIEW_ONLY_SECONDS})
        try:
            response = await call_next(request)
        finally:
            VIEW_ONLY.reset(_tok)
    else:
        response = await call_next(request)
    from helpers.download_policy import guard as _download_guard   # pt.576 — managers / employees get no PDF / Excel / CSV
    blocked = await _download_guard(path, user, response)
    if blocked is not None:
        return blocked
    try:   # pt.617 — Download Log: who took which attendance file
        from helpers import download_log
        await download_log.record(request, real, view, claims, response)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"download log failed: {e}")
    if is_download:
        return response
    if vo:   # never renewed: it ends with the view
        return response
    if time.time() - int(claims.get("iat") or 0) > REFRESH_AFTER_SECONDS:
        fresh = create_access_token(eid, real.get("session_epoch", 0), claims.get("sid"))
        if getattr(request.state, "portal_cookie", False):
            portal_cookie.set_cookie(response, fresh, request, int(ACCESS_HOURS * 3600))   # the page never sees the token
        else:
            response.headers[REFRESH_HEADER] = fresh
        await _touch_session(claims.get("sid", ""), int(time.time() + ACCESS_HOURS * 3600))
    else:
        await _touch_session(claims.get("sid", ""))
    return response


# ── Helpers for route code ────────────────────────────────────────────────
def current_actor(request: Optional[Request]) -> dict:
    return (getattr(request.state, "auth_user", None) if request is not None else None) or {}


def actor_id(request: Optional[Request]) -> str:
    return str(current_actor(request).get("employee_id") or "")


_PORTAL_ROLE_ACCESS = {"coo", "chairman", "md", "it"}   # see every admin-portal page while no personal page list is set


async def require_admin(request: Request, *portal_pages: str) -> dict:
    """HR / admins, or someone who holds one of the named admin-portal pages (same rule as the portal menu)."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) >= 999:
        return actor
    u = await db.users.find_one({"employee_id": actor["employee_id"]}, {"_id": 0, "portal_access": 1}) or {}
    pages = {p for p in (u.get("portal_access") or []) if isinstance(p, str)}
    if (pages & set(portal_pages)) if pages else (actor.get("role") or "").strip().lower() in _PORTAL_ROLE_ACCESS:
        return actor
    raise HTTPException(status_code=403, detail="Only an administrator can do this")


def require_self(request: Request, employee_id: str, min_rank: int = 999) -> dict:
    """The signed-in person's own record — or HR / an admin."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if str(actor.get("employee_id")) != str(employee_id) and actor_rank(actor) < min_rank:
        raise HTTPException(status_code=403, detail="You can only open your own records")
    return actor


async def require_actor_permission(request: Request, module: str, action: str) -> dict:
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) >= 1000:
        return actor
    if not await verify_permission(actor["employee_id"], module, action):
        raise HTTPException(status_code=403, detail=f"You do not have '{action}' permission on {module}")
    return actor
