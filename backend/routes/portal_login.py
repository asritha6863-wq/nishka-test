# pt.528 / pt.529 — Admin portal sign-in = Employee ID + password, then a 6-digit code (WhatsApp + e-mail per Sign-in security),
# unless this computer was trusted in the last 7 days. QA test accounts (no mobile) skip the code so automated checks keep working.
from fastapi import APIRouter, Request
from pydantic import BaseModel

from routes.auth import UserLogin, build_session_payload, password_user
from routes.otp_auth import _client_ip
from routes.signin_security import check_code, new_challenge, resend, trust_computer, trusted_computer_ok

router = APIRouter(prefix="/api/portal-login", tags=["portal-login"])


class StartIn(BaseModel):
    employee_id: str
    password: str
    device_id: str = ""
    device_name: str = ""
    trust_secret: str = ""


@router.post("/start")
async def start(body: StartIn, request: Request):
    """Step 1: the password. Right → a code goes out (or a trusted computer goes straight in)."""
    user, ip = await password_user(UserLogin(employee_id=body.employee_id, password=body.password), request)
    if user.get("is_test_account"):
        return await build_session_payload(user, ip, "Portal login (QA test account — no code step)", request, "portal")
    if await trusted_computer_ok(user["employee_id"], body.device_id.strip(), body.trust_secret.strip()):
        return {**await build_session_payload(user, ip, "Portal login (password, trusted computer)", request, "portal"), "trusted_computer": True}
    return await new_challenge(user, ip, "portal", {"device_id": body.device_id.strip()[:80], "device_name": body.device_name.strip()[:80]})


class VerifyIn(BaseModel):
    challenge_id: str
    code: str
    trust_device: bool = False


@router.post("/verify")
async def verify(body: VerifyIn, request: Request):
    """Step 2: the code → the portal session (and the one-time password change if still due). 'Trust this computer' → 7 days without a code."""
    ip = _client_ip(request)
    ch, user = await check_code(body.challenge_id, body.code, ip, ("portal",))
    out = await build_session_payload(user, ip, "Portal login (password + sign-in code)", request, "portal")
    if body.trust_device:
        out["trust"] = await trust_computer(user["employee_id"], ch.get("device") or {}, ip)
    return out


class ResendIn(BaseModel):
    challenge_id: str


@router.post("/resend")
async def resend_code(body: ResendIn, request: Request):
    return await resend(body.challenge_id, _client_ip(request))
