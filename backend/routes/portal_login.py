# pt.528 / pt.529 — Admin portal sign-in = Employee ID + password, then a 6-digit code (WhatsApp + e-mail per Sign-in security),
# unless this computer was trusted in the last 7 days. QA test accounts (no mobile) skip the code so automated checks keep working.
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from helpers import portal_cookie
from routes.auth import UserLogin, build_session_payload, password_user
from routes.otp_auth import _client_ip
from routes.signin_security import check_code, new_challenge, rekey_trusted_computer, resend, trust_computer, trusted_computer_ok

router = APIRouter(prefix="/api/portal-login", tags=["portal-login"])


class StartIn(BaseModel):
    employee_id: str
    password: str
    device_id: str = ""
    device_name: str = ""
    trust_secret: str = ""   # only from a browser trusted before pt.610 (it kept the secret in page storage) — swapped for the cookie on first use


@router.post("/start")
async def start(body: StartIn, request: Request, response: Response):
    """Step 1: the password. Right → a code goes out (or a trusted computer goes straight in).
    pt.610 — 'trust this computer' is an HttpOnly cookie: no script on the page can read the secret."""
    user, ip = await password_user(UserLogin(employee_id=body.employee_id, password=body.password), request)
    if user.get("is_test_account"):
        return await build_session_payload(user, ip, "Portal login (QA test account — no code step)", request, "portal")
    eid, did = user["employee_id"], body.device_id.strip()
    kept = portal_cookie.read_trust(request, eid)
    if await trusted_computer_ok(eid, did, kept):
        return {**await build_session_payload(user, ip, "Portal login (password, trusted computer)", request, "portal"), "trusted_computer": True}
    if await trusted_computer_ok(eid, did, body.trust_secret.strip()):
        secret, until = await rekey_trusted_computer(eid, did)
        portal_cookie.set_trust(response, request, eid, secret, until)
        return {**await build_session_payload(user, ip, "Portal login (password, trusted computer)", request, "portal"), "trusted_computer": True, "trust_moved": True}
    if kept:
        portal_cookie.clear_trust(response, request, eid)
    return await new_challenge(user, ip, "portal", {"device_id": did[:80], "device_name": body.device_name.strip()[:80]})


class VerifyIn(BaseModel):
    challenge_id: str
    code: str
    trust_device: bool = False


@router.post("/verify")
async def verify(body: VerifyIn, request: Request, response: Response):
    """Step 2: the code → the portal session (and the one-time password change if still due). 'Trust this computer' → 7 days without a code."""
    ip = _client_ip(request)
    ch, user = await check_code(body.challenge_id, body.code, ip, ("portal",))
    out = await build_session_payload(user, ip, "Portal login (password + sign-in code)", request, "portal")
    if body.trust_device:
        trust = await trust_computer(user["employee_id"], ch.get("device") or {}, ip)
        portal_cookie.set_trust(response, request, user["employee_id"], trust.pop("trust_secret"), trust["trusted_until"])
        out["trust"] = trust   # device, end date, days — the secret itself goes only into the cookie
    return out


class ResendIn(BaseModel):
    challenge_id: str


@router.post("/resend")
async def resend_code(body: ResendIn, request: Request):
    return await resend(body.challenge_id, _client_ip(request))
