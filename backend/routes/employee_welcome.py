"""pt.579 — 'Send welcome' in Employee Management (owner: only when someone who can edit employees taps it). One WhatsApp to
the new joiner — work number first, else personal — with their employee ID, the app link and how to sign in. The password
is never changed (owner choice); a joiner still on the date-of-birth start password must set their own at first sign-in."""
import logging
import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.audit import log_audit
from helpers.auth import still_on_dob_default
from helpers.session_auth import current_actor
from routes.users import _bump_users_cache, _require_employees_perm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/employees", tags=["Employees"])
_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "password": 1, "date_of_birth": 1,
         "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1, "is_active": 1, "welcome": 1}
_LINKS_ID = "links"
_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


async def _actor(request: Request) -> dict:
    actor = current_actor(request)
    if not actor:
        raise HTTPException(401, "Please sign in to continue")
    try:
        await _require_employees_perm(str(actor.get("employee_id") or ""), "update")
    except HTTPException:
        raise HTTPException(403, "Only people who can edit employees can send welcome messages")
    return actor


def _first_name(u: dict) -> str:
    raw = (u.get("first_name") or u.get("name") or "").strip().split()
    return raw[0].title() if raw else "there"


def _number(u: dict) -> tuple:
    for key, label in (("official_mobile", "work"), ("personal_mobile", "personal"), ("mobile_number", "on file")):
        v = str(u.get(key) or "").strip()
        if v:
            return v, label
    return "", ""


async def _links() -> dict:
    from routes.procurement_alerts import app_url
    doc = await db.employee_welcome_settings.find_one({"_id": _LINKS_ID}, {"_id": 0}) or {}
    return {"android_link": doc.get("android_link") or "", "ios_link": doc.get("ios_link") or "", "web_link": app_url(),
            "updated_at": doc.get("updated_at"), "updated_by_name": doc.get("updated_by_name")}


def welcome_text(u: dict, links: dict, mode: str) -> str:
    eid = u["employee_id"]
    stores = [(lbl, links.get(k)) for lbl, k in (("Android", "android_link"), ("iPhone", "ios_link")) if links.get(k)]
    if 0 < len(stores) < 2:
        stores.append(("Web browser", links["web_link"]))
    app = ("Download Nishka One:\n" + "\n".join(f"• {lbl}: {url}" for lbl, url in stores)) if stores \
        else f"Download / open Nishka One: {links['web_link']}"
    pw = ("Password: your date of birth as DDMMYYYY (e.g. 05031995). You will be asked to set your own password the first time you sign in."
          if mode == "dob" else "Password: the one you already use — or choose 'WhatsApp OTP' on the sign-in screen to get a one-time code.")
    return (f"Welcome to the Nishka family, {_first_name(u)}! 🎉\nYour employee ID is {eid}.\n\n"
            f"{app}\nUser ID: {eid}\n{pw}\n\nAny questions — contact HR.")


async def _load(employee_id: str) -> dict:
    u = await db.users.find_one({"employee_id": employee_id}, _PROJ)
    if not u:
        raise HTTPException(404, "Employee not found")
    return u


async def _plan(u: dict) -> dict:
    to, src = _number(u)
    mode = "dob" if still_on_dob_default(u.get("password") or "", u.get("date_of_birth")) else "own"
    links = await _links()
    problem = ("This employee is disabled" if u.get("is_active") is False
               else "No work or personal mobile number on file — add one first" if not to else None)
    return {"employee_id": u["employee_id"], "name": u.get("name"), "to": to, "to_source": src, "password_mode": mode,
            "text": welcome_text(u, links, mode), "problem": problem, "can_send": problem is None, "last": u.get("welcome"), "links": links}


@router.get("/welcome-settings")
async def get_welcome_settings(request: Request):
    await _actor(request)
    return await _links()


@router.put("/welcome-settings")
async def set_welcome_settings(body: dict, request: Request):
    actor = await _actor(request)
    patch = {}
    for k in ("android_link", "ios_link"):
        if k not in body:
            continue
        v = str(body.get(k) or "").strip()
        if v and not _URL_RE.match(v):
            raise HTTPException(400, f"{'Android' if k == 'android_link' else 'iPhone'} link must start with http:// or https://")
        patch[k] = v
    by = str(actor.get("employee_id") or "")
    me = await db.users.find_one({"employee_id": by}, {"_id": 0, "name": 1}) or {}
    patch.update(updated_at=datetime.now(timezone.utc).isoformat(), updated_by=by, updated_by_name=me.get("name") or by)
    await db.employee_welcome_settings.update_one({"_id": _LINKS_ID}, {"$set": patch}, upsert=True)
    await log_audit(employee_id=by, action="employee_welcome_links", details=f"Android: {patch.get('android_link', '(unchanged)') or '-'} · iPhone: {patch.get('ios_link', '(unchanged)') or '-'}")
    return await _links()


@router.get("/{employee_id}/welcome")
async def welcome_preview(employee_id: str, request: Request):
    await _actor(request)
    return await _plan(await _load(employee_id))


@router.post("/{employee_id}/send-welcome")
async def send_welcome(employee_id: str, request: Request):
    actor = await _actor(request)
    u = await _load(employee_id)
    plan = await _plan(u)
    if plan["problem"]:
        raise HTTPException(400, plan["problem"])
    from routes.whatsapp_service import send_whatsapp_text
    res = await send_whatsapp_text(plan["to"], plan["text"], context={"module": "routes.employee_welcome", "kind": "employee_welcome", "employee_id": employee_id})
    status = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else "failed"
    by = str(actor.get("employee_id") or "")
    me = await db.users.find_one({"employee_id": by}, {"_id": 0, "name": 1}) or {}
    prev = u.get("welcome") or {}
    now = datetime.now(timezone.utc).isoformat()
    rec = {"at": now, "by": by, "by_name": me.get("name") or by, "to": plan["to"], "to_source": plan["to_source"],
           "status": status, "error": None if status != "failed" else str(res.get("error") or res.get("reason") or "")[:200],
           "password_mode": plan["password_mode"], "count": int(prev.get("count") or 0) + (1 if status == "sent" else 0),
           "last_sent_at": now if status == "sent" else prev.get("last_sent_at")}
    patch = {"welcome": rec}
    if status == "sent" and plan["password_mode"] == "dob":
        patch["must_change_password"] = True   # password itself untouched — they pick their own at the first sign-in
    await db.users.update_one({"employee_id": employee_id}, {"$set": patch})
    _bump_users_cache()
    await log_audit(employee_id=by, action="employee_welcome_sent", details=f"Welcome WhatsApp to {employee_id} ({plan['to_source']} {plan['to']}): {status}")
    logger.info("[welcome] %s → %s %s", employee_id, plan["to"], status)
    return {"ok": status == "sent", **rec, "text": plan["text"]}
