"""HR module: who is who, and notifications.

Role mapping (the app already has these roles; the three that did not exist are capability flags kept on the user as `hr_roles`):

    Admin ................. role "superadmin"
    Chairman / MD ......... role "chairman" / "md"
    Executive Director .... role "coo"
    HR Manager ............ role "hr"                        (head of the HR department)
    Department Head ....... the HOD of a department in the Departments master (helpers.org.get_department_head)
    Internal Controller ... hr_roles contains "internal_controller"
    Recruiter ............. hr_roles contains "recruiter"
    Finance Director ...... hr_roles contains "finance_director"
    Employee .............. anybody else

Every check here runs on the server; the screens only hide what the server would refuse anyway."""
import asyncio
import html
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import HTTPException, Request

from database import db
from helpers.notifications import create_notification
from helpers.org import ACTIVE_FILTER, build_department_head_map
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)

HR_CAPS = ("internal_controller", "recruiter", "finance_director", "senior_internal_auditor")
CAP_LABEL = {"internal_controller": "Internal Controller", "recruiter": "Recruiter", "finance_director": "Finance Director", "senior_internal_auditor": "Senior Internal Auditor (view only)"}
UAE = timezone(timedelta(hours=4))


def today_uae():
    return datetime.now(UAE).date()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def role_of(u: Optional[dict]) -> str:
    return ((u or {}).get("role") or "").strip().lower()


def is_admin(u) -> bool:
    return role_of(u) == "superadmin"


def is_hr_manager(u) -> bool:
    return role_of(u) == "hr"


def is_chairman(u) -> bool:
    return role_of(u) == "chairman"


def has_cap(u, cap: str) -> bool:
    return cap in ((u or {}).get("hr_roles") or [])


def norm_dept(name: Optional[str]) -> str:
    return (name or "").strip().upper()


async def load_actor(request: Request) -> dict:
    """The signed-in person, read fresh from the database (role and capabilities are never trusted from the token)."""
    a = current_actor(request)
    if not a or not a.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    u = await db.users.find_one({"employee_id": a["employee_id"]}, {"_id": 0, "password": 0})
    if not u or u.get("is_active") is False or u.get("status") == "inactive":
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return u


async def departments_headed(u: dict) -> List[str]:
    """Departments this person heads (upper-case names, as stored in the Departments master)."""
    me = u.get("employee_id")
    mp = await build_department_head_map()
    return sorted(norm_dept(d) for d, head in mp.items() if head == me)


async def users_with(*, cap: Optional[str] = None, role: Optional[str] = None) -> List[dict]:
    q: dict = {**ACTIVE_FILTER}
    if cap:
        q["hr_roles"] = cap
    if role:
        q["role"] = role
    return await db.users.find(q, {"_id": 0, "password": 0}).to_list(500)


def _email_of(u: dict) -> str:
    return (u.get("work_email") or u.get("email") or "").strip()


def link_to(path: str) -> str:
    base = (os.environ.get("APP_PUBLIC_URL") or "http://localhost:8081").rstrip("/")
    return f"{base}{path}"


_BG: set = set()


async def _mail(to: str, subject: str, body: str, link: str):
    try:
        from routes.email_service import send_email
        page = (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:560px'><p>{html.escape(body)}</p>"
                f"<p><a href='{html.escape(link)}'>Open in Nishka One</a></p></div>")
        await send_email([to], subject, page)
    except Exception as e:  # noqa: BLE001  (an e-mail problem never blocks the HR step itself)
        logger.warning("[hr] e-mail to %s failed: %s", to, e)


async def notify(employee_ids, title: str, message: str, *, ref_type: str, ref_id: str, path: str, email: bool = True) -> int:
    """In-app notification (+ phone push, by the helper) and an e-mail with a link, for each person once."""
    ids = []
    for i in employee_ids or []:
        if i and i not in ids:
            ids.append(i)
    if not ids:
        return 0
    users = {u["employee_id"]: u for u in await db.users.find({"employee_id": {"$in": ids}, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1, "email": 1, "work_email": 1}).to_list(len(ids))}
    link = link_to(path)
    n = 0
    for i in ids:
        u = users.get(i)
        if not u:
            continue
        await create_notification(title=title, message=message, notification_type="hr", recipient_employee_id=i, reference_type=ref_type, reference_id=ref_id)
        n += 1
        if email and _email_of(u):
            t = asyncio.get_event_loop().create_task(_mail(_email_of(u), title, message, link))
            _BG.add(t)
            t.add_done_callback(_BG.discard)
    return n


def clean_text(v, limit: int = 4000) -> str:
    return re.sub(r"\s+\n", "\n", (v or "").strip())[:limit]
