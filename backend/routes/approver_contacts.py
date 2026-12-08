"""pt.626 — Missing Contact List: everyone who approves something (line managers / heads of department, store heads, purchase /
payment / travel approvers, anyone a ticket waits for now) whose profile has no usable e-mail or no mobile — so HR can fix them
in one place. Uses the very lookup the alerts use, so 'missing' here = 'could not be sent' there."""
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.email_settings import is_official_email, normalize_phone_intl
from helpers.permissions import verify_permission
from helpers.security_alerts import email_typo_suggestion, login_alert_email
from helpers.session_auth import actor_rank, current_actor

router = APIRouter()
ACTIVE = {"is_active": {"$ne": False}, "employment_status": {"$nin": ["RESIGNED", "TERMINATED"]}}
PROC_LISTS = (("finance_ids", "Purchase requests — Finance"), ("operations_ids", "Purchase requests — Operations"), ("budget_ids", "Purchase requests — Budget"),
              ("md_ids", "Purchase requests — MD"), ("pay_approver_ids", "Payment requests"), ("senior_signer_ids", "Purchase orders — signature"))
TRAVEL_LISTS = (("finance_head_ids", "Travel — Finance head"), ("operations_head_ids", "Travel — Operations head"))


async def _may(request: Request) -> dict:
    """The people who may edit an employee record (Employee Management) — the list lets them type the missing detail."""
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) >= 1000 or await verify_permission(actor["employee_id"], "employees", "update"):
        return actor
    raise HTTPException(status_code=403, detail="Only HR / an employees administrator can see the approver contact list")


async def approvers(with_test: bool = False) -> dict:
    """employee_id → {roles: [what they approve], ticket: a ticket can wait for them, waiting: tickets waiting for them now}."""
    from routes.procurement import get_settings
    out: dict = {}

    def add(eid, role: str, ticket: bool = False) -> None:
        if eid:
            p = out.setdefault(str(eid), {"roles": [], "ticket": False, "waiting": 0})
            if role and role not in p["roles"]:
                p["roles"].append(role)
            p["ticket"] = p["ticket"] or ticket

    staff = {**ACTIVE} if with_test else {**ACTIVE, "is_test_account": {"$ne": True}}
    reports: dict = {}
    async for u in db.users.find(staff, {"_id": 0, "manager_id": 1, "hod_id": 1}):
        for k in {str(u.get("manager_id") or ""), str(u.get("hod_id") or "")} - {""}:
            reports[k] = reports.get(k, 0) + 1
    for eid, n in reports.items():
        add(eid, f"Line manager / head of {n} staff", ticket=True)
    async for b in db.branches.find({"is_active": {"$ne": False}}, {"_id": 0, "branch_id": 1, "name": 1, "manager_id": 1, "director_id": 1}):
        add(b.get("manager_id"), f"Store manager — {b.get('name') or b.get('branch_id')}", ticket=True)
        add(b.get("director_id"), f"Store director — {b.get('name') or b.get('branch_id')}", ticket=True)
    ps = await get_settings()
    for key, label in PROC_LISTS:
        for eid in ps.get(key) or []:
            add(eid, label)
    heads: dict = {}
    async for c in db.proc_categories.find({}, {"_id": 0, "name": 1, "owner_ids": 1}):
        for eid in c.get("owner_ids") or []:
            heads.setdefault(str(eid), []).append(c.get("name") or "")
    for eid, names in heads.items():
        add(eid, "Purchase requests — category head (" + ", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "") + ")")
    ts = await db.travel_settings.find_one({}, {"_id": 0, "finance_head_ids": 1, "operations_head_ids": 1}) or {}
    for key, label in TRAVEL_LISTS:
        for eid in ts.get(key) or []:
            add(eid, label)
    # naming is_test keeps the db guard (pt.586) from hiding test tickets for a test viewer
    async for t in db.tickets.find({"status": "pending_approval", "is_test": {"$in": [True, False, None]} if with_test else {"$ne": True}},
                                   {"_id": 0, "pending_approval_by": 1, "pending_approval_ids": 1}):
        for eid in {str(x) for x in (t.get("pending_approval_ids") or [t.get("pending_approval_by")]) if x}:
            add(eid, "", ticket=True)
            out[eid]["waiting"] += 1
    return out


def contact(u: dict) -> dict:
    email, kind = login_alert_email(u)
    return {"email": email or "", "mobile": normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile")) or "",
            "typo": kind[5:] if str(kind).startswith("typo:") else ""}


async def missing_rows(with_test: bool = False, only: Optional[str] = None) -> tuple:
    """(rows of approvers with something missing, how many approvers there are)."""
    who = await approvers(with_test)
    q = {**ACTIVE, "employee_id": {"$in": [only] if only else list(who)}}
    if not with_test:
        q["is_test_account"] = {"$ne": True}
    rows, total = [], 0
    async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1, "branch_id": 1, "official_mobile": 1, "mobile_number": 1,
                                     "personal_mobile": 1, "work_email": 1, "email": 1, "personal_email": 1}):
        p = who.get(str(u["employee_id"]))
        if not p:
            continue
        total += 1
        c = contact(u)
        miss = [k for k in ("email", "mobile") if not c[k]]
        if miss:
            rows.append({"employee_id": str(u["employee_id"]), "name": u.get("name") or "", "designation": u.get("designation") or "", "department": u.get("department") or "",
                         "branch": u.get("branch_id") or "", "approves": p["roles"] or ["A ticket is waiting for them"], "ticket_approver": p["ticket"], "waiting": p["waiting"],
                         "missing": miss, **c})
    rows.sort(key=lambda r: (-r["waiting"], r["name"]))
    return rows, total


@router.get("/approver-contacts")
async def list_approver_contacts(request: Request):
    actor = await _may(request)
    me = await db.users.find_one({"employee_id": str(actor.get("employee_id"))}, {"_id": 0, "is_test_account": 1}) or {}
    rows, total = await missing_rows(with_test=bool(me.get("is_test_account")))
    return {"rows": rows, "count": len(rows), "ticket_count": sum(1 for r in rows if r["ticket_approver"]), "approvers": total}


class ContactIn(BaseModel):
    email: Optional[str] = None
    mobile: Optional[str] = None


@router.put("/approver-contacts/{employee_id}")
async def save_approver_contact(employee_id: str, body: ContactIn, request: Request):
    """Saves through the normal employee update (same permission, same checks): a company address → Official Email, any other →
    Personal Email; the mobile → Official Mobile."""
    from routes.users import UserUpdate, update_user
    await _may(request)
    email, mobile = (body.email or "").strip().lower(), (body.mobile or "").strip()
    if not email and not mobile:
        raise HTTPException(status_code=400, detail="Type the e-mail address or the mobile number first")
    if employee_id not in await approvers(with_test=True):
        raise HTTPException(status_code=404, detail="This person is not on the approver list — use Employee Management")
    fields: dict = {}
    if email:
        if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            raise HTTPException(status_code=400, detail=f"'{email}' is not an e-mail address")
        if email_typo_suggestion(email):
            raise HTTPException(status_code=400, detail=f"'{email}' looks mistyped — did you mean @{email_typo_suggestion(email)}?")
        fields["work_email" if is_official_email(email) else "personal_email"] = email
    if mobile:
        fields["official_mobile"] = mobile if mobile.startswith("+") else (normalize_phone_intl(mobile) or mobile)
    await update_user(employee_id, UserUpdate(**fields), request)
    rows, _ = await missing_rows(with_test=True, only=employee_id)
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "work_email": 1, "email": 1, "personal_email": 1}) or {}
    c = contact(u)
    still = rows[0]["missing"] if rows else []
    first = (str(u.get("name") or "").split() or [employee_id])[0].title()
    return {"ok": True, "employee_id": employee_id, "email": c["email"], "mobile": c["mobile"], "missing": still,
            "message": f"Saved — {first}'s approval alerts now go to " + " and ".join(x for x in [c["email"], c["mobile"]] if x)
                       + (f". Still missing: {' and '.join('e-mail' if k == 'email' else 'mobile' for k in still)}" if still else "")}
