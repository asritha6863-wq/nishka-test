"""pt.617 — View As Staff: Super Admin and 007 open the app or the admin portal exactly as another person sees it — view only.
The viewer stays signed in as himself; his calls carry a 60-minute grant (header X-View-As) and the session gate then answers as the
other person: reads only (no POST / PUT / DELETE), no database write, no WhatsApp / e-mail / phone alert. Every view is kept in the
Security Log (security_events, type 'view_as'); the person viewed is not told."""
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt

from database import db
from helpers.db_guard import view_only
from helpers.permissions import can_download, is_full_access

MINUTES = 60
SCOPE = "view_as"
EVENTS = "security_events"
HEADER = "x-view-as"
OWN_PATHS = ("/api/view-as/", "/api/auth/logout")   # the viewer's own calls — never answered as the other person
WRITES_OK = {"/api/auth/download-token"}             # the only non-GET call that goes through while viewing (it writes nothing)
ENDED = "This View As session has ended. Start it again from View As Staff."
ONLY = "View As Staff is only for Super Admin and 007"
_HIDE = {"password", "session_epoch", "locked_until", "lock_reason", "locked_at", "lock_attempt_count", "must_change_password", "failed_login_attempts"}
_state: dict = {}   # vid → (checked at, ended?)
_seen: dict = {}    # vid → [calls not yet written, last write]


def viewing() -> Optional[dict]:
    """The view this request is served under (None = an ordinary request)."""
    return view_only()


def can_use(user: Optional[dict]) -> bool:
    return bool(user) and is_full_access(str(user.get("employee_id") or ""), (user.get("role") or "").strip().lower())


def _keys() -> tuple:
    """The grant is signed with its own key, so it can never pass as a session token."""
    from helpers.session_auth import JWT_ALG, JWT_ISSUER, JWT_SECRET
    return f"{JWT_SECRET}:view-as", JWT_ALG, JWT_ISSUER


def read_grant(token: str) -> Optional[dict]:
    secret, alg, iss = _keys()
    try:
        g = jwt.decode(token or "", secret, algorithms=[alg], issuer=iss, options={"require": ["sub", "exp", "vid", "by"]})
    except jwt.PyJWTError:
        return None
    return g if g.get("scope") == SCOPE else None


async def _ended(vid: str) -> bool:
    hit, now = _state.get(vid), time.monotonic()
    if hit and now - hit[0] < 10:
        return hit[1]
    doc = await db[EVENTS].find_one({"id": vid, "type": SCOPE}, {"_id": 0, "ended_at": 1})
    gone = not doc or bool(doc.get("ended_at"))
    if len(_state) > 2000:
        _state.clear()
    _state[vid] = (now, gone)
    return gone


async def _count(vid: str) -> None:
    row, now = _seen.setdefault(vid, [0, 0.0]), time.monotonic()
    row[0] += 1
    if now - row[1] < 5:
        return
    n, row[0], row[1] = row[0], 0, now
    try:
        await db[EVENTS].update_one({"id": vid, "type": SCOPE}, {"$inc": {"requests": n}, "$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
    except Exception:  # noqa: BLE001
        pass


async def resolve(grant, user: dict, claims: dict) -> tuple:
    """(view, '') for a live grant of this very sign-in, else (None, why). `grant` is the X-View-As token, or the fields a
    download link carries."""
    from helpers.session_auth import get_user_cached
    g = read_grant(grant) if isinstance(grant, str) else grant if isinstance(grant, dict) else None
    if not g or str(g.get("by")) != str(user.get("employee_id")) or (g.get("bsid") or "") != (claims.get("sid") or "") or int(g.get("exp") or 0) < time.time():
        return None, ENDED
    if not can_use(user):
        return None, ONLY
    if await _ended(g["vid"]):
        return None, ENDED
    target = await get_user_cached(str(g["sub"]))
    if not target or target.get("is_active") is False:
        return None, "This person's account is not active any more"
    await _count(g["vid"])
    return {"vid": g["vid"], "by": str(user["employee_id"]), "by_name": user.get("name") or "", "bsid": g.get("bsid") or "", "target": str(target["employee_id"]),
            "name": target.get("name") or str(target["employee_id"]), "user": target, "exp": int(g["exp"])}, ""


async def profile(employee_id: str) -> Optional[dict]:
    """The person as the app / portal gets them at sign-in (no password, no lock fields)."""
    u = await db.users.find_one({"employee_id": str(employee_id)})
    if not u:
        return None
    u["id"] = str(u.pop("_id"))
    for k in list(u):
        low = k.lower()
        if k in _HIDE or "secret" in low or "token" in low or low.startswith("otp"):
            u.pop(k)
        elif isinstance(u[k], datetime):
            u[k] = u[k].isoformat()
    if not u.get("email"):
        u["email"] = u.get("work_email") or u.get("personal_email") or None
    u["can_download"] = can_download(u)
    return u


async def start(actor: dict, claims: dict, target_id: str, surface: str, request) -> dict:
    from fastapi import HTTPException
    from helpers.session_auth import JWT_ISSUER, client_ip, describe_client
    by = str(actor.get("employee_id") or "")
    if not can_use(actor):
        raise HTTPException(403, ONLY)
    target = await db.users.find_one({"employee_id": str(target_id).strip(), "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_test_account": 1})
    if not target:
        raise HTTPException(404, "Choose an active member of staff")
    if target["employee_id"] == by:
        raise HTTPException(400, "That is you — choose somebody else")
    me = await db.users.find_one({"employee_id": by}, {"_id": 0, "is_test_account": 1}) or {}
    if bool(me.get("is_test_account")) != bool(target.get("is_test_account")):
        raise HTTPException(400, "A test account can only view as another test account" if me.get("is_test_account") else "Test accounts are not staff — choose a member of staff")
    now, vid, info = datetime.now(timezone.utc), uuid.uuid4().hex, describe_client(request)
    exp = now + timedelta(minutes=MINUTES)
    await db[EVENTS].insert_one({"id": vid, "type": SCOPE, "employee_id": by, "name": actor.get("name") or "", "role": actor.get("role") or "", "target_id": target["employee_id"],
                                 "target_name": target.get("name") or "", "target_role": target.get("role") or "", "surface": "portal" if surface == "portal" else "app",
                                 "at": now.isoformat(), "expires_at": exp.isoformat(), "ended_at": None, "requests": 0, "ip": client_ip(request),
                                 "device_label": info["device_label"], "platform": info["platform"]})
    secret, alg, _ = _keys()
    grant = jwt.encode({"scope": SCOPE, "vid": vid, "by": by, "bsid": claims.get("sid") or "", "sub": target["employee_id"], "iss": JWT_ISSUER, "iat": now, "exp": exp}, secret, algorithm=alg)
    return {"grant": grant, "vid": vid, "expires_at": exp.isoformat(), "minutes": MINUTES, "user": await profile(target["employee_id"]),
            "by": {"employee_id": by, "name": actor.get("name") or ""}}


async def stop(vid: str, by: str) -> bool:
    left = (_seen.pop(vid, None) or [0])[0]   # calls counted but not written yet
    got = await db[EVENTS].update_one({"id": vid, "type": SCOPE, "employee_id": str(by), "ended_at": None},
                                      {"$set": {"ended_at": datetime.now(timezone.utc).isoformat()}, "$inc": {"requests": left}})
    _state[vid] = (time.monotonic(), True)
    return bool(got.modified_count)
