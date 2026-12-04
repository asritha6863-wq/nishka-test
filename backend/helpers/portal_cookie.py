"""pt.609 — the admin portal's session lives in an HttpOnly cookie, so no script on the page can read it.
The portal pages (same origin) send `X-Portal-Session: 1`; only then, and only for same-origin requests, is the cookie used."""
import json
import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

COOKIE = "nishka_portal_session"
TRUST, TRUST_PATH = "nishka_pc_trust_", "/api/portal-login"   # pt.610 — 'trust this computer': one cookie per person, sent to the sign-in calls only
SIGN_IN_PATHS = {"/api/portal-login/start", "/api/portal-login/verify", "/api/login", "/api/password/change"}


def wants(request: Request) -> bool:
    return request.headers.get("x-portal-session") == "1"


def same_origin(request: Request) -> bool:
    """The browser says where a request comes from (Sec-Fetch-Site, else Origin) — another site never gets the cookie session."""
    site = (request.headers.get("sec-fetch-site") or "").lower()
    if site:
        return site == "same-origin"
    origin = request.headers.get("origin")
    if not origin:
        return True
    hosts = {(request.headers.get("host") or "").lower(), (request.headers.get("x-forwarded-host") or "").split(",")[0].strip().lower()} - {""}
    return urlparse(origin).netloc.lower() in hosts


def read(request: Request) -> Optional[str]:
    return (request.cookies.get(COOKIE) or None) if wants(request) and same_origin(request) else None


def _secure(request: Request) -> bool:
    return not (request.headers.get("host") or "").lower().startswith(("localhost", "127.0.0.1"))


def set_cookie(response: Response, token: str, request: Request, max_age: int) -> None:
    response.set_cookie(COOKIE, token, max_age=max_age, path="/api", httponly=True, secure=_secure(request), samesite="strict")


def clear(response: Response, request: Request) -> None:
    response.delete_cookie(COOKIE, path="/api", httponly=True, secure=_secure(request), samesite="strict")


def _trust_name(eid: str) -> str:
    return TRUST + re.sub(r"[^A-Za-z0-9]", "_", str(eid))[:40]


def read_trust(request: Request, eid: str) -> str:
    return (request.cookies.get(_trust_name(eid)) or "") if same_origin(request) else ""


def set_trust(response: Response, request: Request, eid: str, secret: str, until_iso: str) -> None:
    left = int((datetime.fromisoformat(until_iso) - datetime.now(timezone.utc)).total_seconds())
    response.set_cookie(_trust_name(eid), secret, max_age=max(left, 0), path=TRUST_PATH, httponly=True, secure=_secure(request), samesite="strict")


def clear_trust(response: Response, request: Request, eid: str) -> None:
    response.delete_cookie(_trust_name(eid), path=TRUST_PATH, httponly=True, secure=_secure(request), samesite="strict")


async def after(request: Request, response: Response, max_age: int) -> Response:
    """Portal sign-in answers: the token moves out of the JSON into the cookie. Sign-out or a refused session: the cookie goes."""
    path = request.url.path
    if getattr(request.state, "portal_cookie", False):
        ended = response.status_code == 401 and response.headers.get("www-authenticate") == "Bearer" and b"password_change_required" not in (getattr(response, "body", b"") or b"")
        if path == "/api/auth/logout" or ended:
            clear(response, request)
            return response
    if not (request.method == "POST" and path in SIGN_IN_PATHS and response.status_code == 200 and wants(request) and same_origin(request)):
        return response
    raw = getattr(response, "body", None)
    if raw is None:
        raw = b"".join([chunk async for chunk in response.body_iterator])
    headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type", "set-cookie")}
    cookies = [h for h in response.raw_headers if h[0].lower() == b"set-cookie"]   # e.g. the trusted-computer cookie the route set
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not data.get("access_token"):
        out = Response(content=raw, status_code=200, headers=headers, media_type="application/json")
    else:
        token = data.pop("access_token")
        data.pop("token_type", None)
        out = JSONResponse(content=data, headers=headers)
        set_cookie(out, token, request, max_age)
    out.raw_headers.extend(cookies)
    return out
