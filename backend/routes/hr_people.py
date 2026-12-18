r"""HR step 4: employee register, ERP logins with a 24-hour activation link, company structure (posts) and the post approvals.

Register (hr_employees)  people by category (helpers.hr_hiring.EMPLOYEE_KINDS): permanent NJ-001, intern NJ-I001, consultant NJ-C001,
                         part-time NJ-P001, daily wage NJ-D001, advisor NJ-A001 (older EMP-0001 / INT-0001 codes are kept).
                         Status active / left. Nothing is ever deleted.
Login                    HR creates the ERP login (or links an existing one). The person gets an e-mail with a link that lets them set
                         their own password within 24 hours. HR can resend it, or send a new set-password link later. Not for the
                         Admin, Chairman and MD accounts.
Company structure        posts in a tree (who reports to whom). HR puts a person into a post; the manager of the post (the person in the
                         post above it) approves. No manager on the line: the MD, then the Chairman, then the Admin approves.
Everything is checked here on the server."""
import logging
import re
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from database import db
from helpers.audit import log_audit
from helpers.auth import hash_password, validate_password_strength
from helpers.hr_access import clean_text, is_admin, is_hr_manager, link_to, load_actor, norm_dept, notify, now_iso, role_of, today_uae, users_with
from helpers.hr_hiring import EMPLOYEE_KINDS, kind_error, new_token, queue_mail, sha
from helpers.org import ACTIVE_FILTER, get_department_head

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · People"])
public = APIRouter(prefix="/api/public/activate", tags=["HR · Account activation (public)"])

VISA = ("none", "visit", "employment", "residence", "cancelled", "other")
KINDS = tuple(EMPLOYEE_KINDS)          # employee (permanent), intern, consultant, part_time, daily_wage, advisor
LOCKED_ROLES = ("superadmin", "chairman", "md")          # their passwords are never reset or re-sent from here
ACTIVATION_HOURS = 24
MAX_DEPTH = 12
_indexed = False


async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.hr_employees.create_index("employee_code", unique=True)
    await db.hr_employees.create_index("source_candidate_id", unique=True, sparse=True)
    await db.hr_employees.create_index("user_id", unique=True, sparse=True)
    await db.hr_posts.create_index("post_id", unique=True)
    await db.hr_post_assignments.create_index("assignment_id", unique=True)
    await db.hr_post_assignments.create_index([("post_id", 1), ("status", 1)])
    await db.hr_post_assignments.create_index([("employee_code", 1), ("status", 1)])
    await db.users.create_index("activation.token_hash", sparse=True)
    _indexed = True


def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)


def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}


async def _mgr(request: Request) -> dict:
    """Admin or HR Manager: the people who keep the register and the structure."""
    u = await load_actor(request)
    if not (is_admin(u) or is_hr_manager(u)):
        _bad("Only the HR Manager can do this.", 403)
    await _ensure()
    return u


def _day(s: Optional[str], label: str, *, allow_future: bool = True, required: bool = False) -> Optional[str]:
    if not s:
        if required:
            _bad(f"Enter {label}.")
        return None
    try:
        d = date.fromisoformat(s[:10])
    except ValueError:
        _bad(f"Enter {label} as YYYY-MM-DD.")
    if not allow_future and d > today_uae():
        _bad(f"{label[0].upper() + label[1:]} cannot be in the future.")
    return d.isoformat()


async def _dept(name: Optional[str], *, required: bool = True) -> Optional[str]:
    d = norm_dept(name)
    if not d:
        if required:
            _bad("Choose the department.")
        return None
    if not await db.masters.find_one({"master_type": "department", "value": d}, {"_id": 1}):
        _bad("Choose a department from the list.")
    return d


async def _emp(code: str) -> dict:
    e = await db.hr_employees.find_one({"employee_code": code.upper()}, {"_id": 0})
    if not e:
        _bad("Employee not found.", 404)
    return e


def _emp_public(e: dict) -> dict:
    return {k: v for k, v in e.items() if k != "_id"}


# --------------------------------------------------------------------------- register
class EmployeeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    full_name: str
    email: str
    kind: str = "employee"
    department: Optional[str] = None
    designation: Optional[str] = None
    joining_date: Optional[str] = None
    phone: Optional[str] = None
    nationality: Optional[str] = None
    date_of_birth: Optional[str] = None
    passport_number: Optional[str] = None
    passport_expiry: Optional[str] = None
    visa_status: Optional[str] = None
    notes: Optional[str] = None


class EmployeeEdit(BaseModel):
    model_config = ConfigDict(extra="ignore")
    full_name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    joining_date: Optional[str] = None
    phone: Optional[str] = None
    nationality: Optional[str] = None
    date_of_birth: Optional[str] = None
    passport_number: Optional[str] = None
    passport_expiry: Optional[str] = None
    visa_status: Optional[str] = None
    notes: Optional[str] = None


_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


async def _clean(body, partial: bool, current: Optional[dict] = None) -> dict:
    d = body.model_dump(exclude_none=True) if partial else body.model_dump()
    out: dict = {}
    for k, v in d.items():
        if k == "full_name":
            v = clean_text(v, 120)
            if len(v) < 2:
                _bad("Enter the full name.")
        elif k == "email":
            v = (v or "").strip().lower()
            if not _EMAIL.match(v):
                _bad("Enter a valid email address.")
        elif k == "kind":
            if v not in KINDS:
                _bad(kind_error())
        elif k == "department":
            v = await _dept(v, required=not partial)
        elif k in ("joining_date",):
            v = _day(v, "the joining date", allow_future=True)
        elif k == "date_of_birth":
            v = _day(v, "the date of birth", allow_future=False)
            if v and date.fromisoformat(v) > today_uae() - timedelta(days=15 * 365):
                _bad("Check the date of birth.")
        elif k == "passport_expiry":
            v = _day(v, "the passport expiry date")
        elif k == "visa_status":
            if v and v not in VISA:
                _bad("Choose a visa status from the list.")
        elif k == "passport_number":
            v = re.sub(r"\s+", "", v or "").upper()[:20] or None
        elif k == "phone":
            v = re.sub(r"[^\d+ ]", "", v or "")[:20] or None
            if v and len(re.sub(r"\D", "", v)) < 7:
                _bad("Enter a valid phone number.")
        elif k in ("designation", "nationality"):
            v = clean_text(v, 120) or None
        elif k == "notes":
            v = clean_text(v, 2000) or None
        out[k] = v
    return out


async def _check_unique(email: Optional[str], passport: Optional[str], skip_code: Optional[str] = None):
    if email:
        o = await db.hr_employees.find_one({"email": email, "status": "active", "employee_code": {"$ne": skip_code}}, {"_id": 0, "full_name": 1, "employee_code": 1})
        if o:
            _bad(f"{o['full_name']} ({o['employee_code']}) already has this email address.", 409)
    if passport:
        o = await db.hr_employees.find_one({"passport_number": passport, "employee_code": {"$ne": skip_code}}, {"_id": 0, "full_name": 1, "employee_code": 1})
        if o:
            _bad(f"{o['full_name']} ({o['employee_code']}) already has this passport number.", 409)


@router.get("/employees/meta")
async def employees_meta(request: Request):
    await _mgr(request)
    deps = sorted(r["value"] for r in await db.masters.find({"master_type": "department"}, {"_id": 0, "value": 1}).to_list(500))
    ids = [int(u["employee_id"]) async for u in db.users.find({"employee_id": {"$regex": r"^\d{3,4}$"}}, {"_id": 0, "employee_id": 1})]
    return {"departments": deps, "visa_statuses": list(VISA), "kinds": list(KINDS),
            "kind_labels": {k: {"label": label, "prefix": prefix} for k, (label, prefix) in EMPLOYEE_KINDS.items()},
            "next_login_id": str(min(9999, (max(ids) + 1) if ids else 1000))}


@router.get("/employees")
async def list_employees(request: Request, q: Optional[str] = None, kind: Optional[str] = None, status: Optional[str] = None, department: Optional[str] = None,
                         page: int = 1, page_size: int = 20):
    await _mgr(request)
    ands: List[dict] = []
    if kind:
        ands.append({"kind": kind})
    if status:
        if status not in ("active", "left"):
            _bad("Unknown status.")
        ands.append({"status": status})
    if department:
        ands.append({"department": norm_dept(department)})
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()[:80]), "$options": "i"}
        ands.append({"$or": [{"full_name": rx}, {"employee_code": rx}, {"email": rx}, {"designation": rx}, {"passport_number": rx}, {"user_id": rx}]})
    flt = {"$and": ands} if ands else {}
    page, page_size = max(1, page), max(1, min(page_size, 100))
    total = await db.hr_employees.count_documents(flt)
    rows = await db.hr_employees.find(flt, {"_id": 0, "history": 0}).sort([("status", 1), ("employee_code", 1)]).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    counts = {f"{r['_id']['status']}:{r['_id']['kind']}": r["n"] for r in await db.hr_employees.aggregate([{"$group": {"_id": {"status": "$status", "kind": "$kind"}, "n": {"$sum": 1}}}]).to_list(200)}
    return {"items": rows, "total": total, "page": page, "page_size": page_size, "counts": counts}


@router.get("/my/employee-record")
async def my_record(request: Request):
    """The signed-in person's own register record (no notes, no salary)."""
    u = await load_actor(request)
    e = await db.hr_employees.find_one({"user_id": u["employee_id"]}, {"_id": 0, "history": 0, "notes": 0, "salary_monthly": 0, "source_candidate_id": 0})
    if not e:
        _bad("You are not in the employee register yet.", 404)
    return e


@router.get("/employees/{code}")
async def get_employee(code: str, request: Request):
    await _mgr(request)
    e = await _emp(code)
    login = None
    if e.get("user_id"):
        uu = await db.users.find_one({"employee_id": e["user_id"]}, {"_id": 0, "employee_id": 1, "role": 1, "is_active": 1, "activation": 1, "activated_at": 1, "name": 1})
        if uu:
            act = uu.get("activation") or {}
            pending = bool(act.get("token_hash")) and not uu.get("activated_at") and act.get("purpose") == "activate"
            login = {"employee_id": uu["employee_id"], "role": uu.get("role"), "active": uu.get("is_active") is not False, "activated": bool(uu.get("activated_at")) or not act.get("purpose") == "activate",
                     "link_pending": bool(act.get("token_hash")), "link_expires_at": act.get("expires_at"), "link_purpose": act.get("purpose"), "waiting_for_activation": pending,
                     "locked_role": (uu.get("role") or "").lower() in LOCKED_ROLES}
    posts = await db.hr_post_assignments.find({"employee_code": e["employee_code"], "status": {"$in": ["pending", "active"]}}, {"_id": 0}).to_list(5)
    return {**_emp_public(e), "login": login, "assignments": posts}


@router.post("/employees")
async def create_employee(body: EmployeeIn, request: Request):
    u = await _mgr(request)
    f = await _clean(body, partial=False)
    await _check_unique(f["email"], f.get("passport_number"))
    from helpers.hr_hiring import next_employee_code
    code = await next_employee_code(f["kind"])
    rec = {"employee_code": code, **f, "joining_date": f.get("joining_date") or today_uae().isoformat(), "status": "active", "post_id": None,   # no "user_id" until a login is linked: Mongo sparse unique index counts null
           "created_by": u["employee_id"], "created_at": now_iso(), "history": [_hist(u, "created")]}
    try:
        await db.hr_employees.insert_one(rec)
    except DuplicateKeyError:
        _bad("This employee already exists.", 409)
    return _emp_public(rec)


@router.put("/employees/{code}")
async def update_employee(code: str, body: EmployeeEdit, request: Request):
    u = await _mgr(request)
    e = await _emp(code)
    f = await _clean(body, partial=True)
    if not f:
        return _emp_public(e)
    if e["status"] == "left":
        _bad("This person has left. The record can no longer be changed.", 409)
    await _check_unique(f.get("email"), f.get("passport_number"), e["employee_code"])
    row = await db.hr_employees.find_one_and_update({"employee_code": e["employee_code"]}, {"$set": {**f, "updated_at": now_iso()},
                                                    "$push": {"history": _hist(u, "edited", ", ".join(sorted(f)))}}, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if f.get("designation") and e.get("user_id"):
        await db.users.update_one({"employee_id": e["user_id"]}, {"$set": {"designation": f["designation"]}})
    return _emp_public(row)


class LeaveIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    left_date: str
    reason: str
    deactivate_login: bool = True
    assets_reason: Optional[str] = None            # needed when the person still holds company assets


@router.post("/employees/{code}/leave")
async def mark_left(code: str, body: LeaveIn, request: Request):
    """The person leaves: the record stays (status left), their posts end, their login is switched off."""
    u = await _mgr(request)
    e = await _emp(code)
    if e["status"] != "active":
        _bad("This person has already left.", 409)
    d = _day(body.left_date, "the last working day", required=True)
    if date.fromisoformat(d) > today_uae() + timedelta(days=60):
        _bad("The last working day is too far away.")
    reason = clean_text(body.reason, 500)
    if len(reason) < 3:
        _bad("Write a short reason.")
    from routes.hr_assets import held_by
    held = await held_by(e["employee_code"])
    if held and len(clean_text(body.assets_reason, 500)) < 3:
        _bad(f"This person still holds {len(held)} company asset(s): {', '.join(a['tag'] for a in held)}. Return them, or write why they are not returned.", 409)
    login_off = False
    if body.deactivate_login and e.get("user_id"):
        uu = await db.users.find_one({"employee_id": e["user_id"]}, {"_id": 0, "role": 1, "is_active": 1})
        if uu and (uu.get("role") or "").lower() in LOCKED_ROLES:
            _bad("The Admin, Chairman and MD logins cannot be switched off from here.", 403)
        if uu and uu.get("is_active") is not False:
            from helpers.deactivation_guard import guard_deactivations
            await guard_deactivations([e["user_id"]])               # the company's daily safety limit
            await db.users.update_one({"employee_id": e["user_id"]}, {"$set": {"is_active": False, "status": "inactive", "left_at": d}})
            login_off = True
    row = await db.hr_employees.find_one_and_update({"employee_code": e["employee_code"], "status": "active"},
                                                    {"$set": {"status": "left", "left_date": d, "left_reason": reason, "post_id": None, "updated_at": now_iso()},
                                                     "$push": {"history": _hist(u, "left", f"{d}: {reason}")}}, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This person has already left.", 409)
    await db.hr_post_assignments.update_many({"employee_code": e["employee_code"], "status": {"$in": ["pending", "active"]}}, {"$set": {"status": "ended", "ended_at": now_iso(), "ended_note": "Left the company"}})
    if login_off:
        await log_audit(employee_id=u["employee_id"], action="hr_login_deactivated", details=f"{e['user_id']} ({e['employee_code']}) left on {d}", ip_address=request.client.host if request.client else "")
    return {**_emp_public(row), "login_deactivated": login_off}


# --------------------------------------------------------------------------- ERP login
class LoginIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    employee_id: str


def _issue(purpose: str) -> tuple:
    tok, h = new_token()
    exp = (datetime.now(timezone.utc) + timedelta(hours=ACTIVATION_HOURS)).isoformat()
    return tok, {"token_hash": h, "expires_at": exp, "purpose": purpose, "sent_at": now_iso()}


def _mail_link(email: str, name: str, token: str, purpose: str):
    link = link_to(f"/activate/{token}")
    what = "set your password and activate your Nishka One account" if purpose == "activate" else "choose a new password for your Nishka One account"
    queue_mail(email, "Activate your Nishka One account" if purpose == "activate" else "Set a new password for Nishka One",
               f"<p>Hi {name.split()[0]},</p><p>Please {what}. The link works for {ACTIVATION_HOURS} hours and only once.</p>"
               f"<p><a href='{link}' style='background:#C04365;color:#fff;padding:10px 18px;border-radius:6px;text-decoration:none'>Set my password</a></p>"
               f"<p style='font-size:12px;color:#666'>If you did not expect this email, ignore it.</p>")
    return link


@router.post("/employees/{code}/login")
async def create_login(code: str, body: LoginIn, request: Request):
    """Creates the ERP login (role employee) and e-mails the activation link."""
    u = await _mgr(request)
    e = await _emp(code)
    if e["status"] != "active":
        _bad("This person has left.", 409)
    if e.get("user_id"):
        _bad("This person already has a login.", 409)
    login_id = (body.employee_id or "").strip()
    if not re.fullmatch(r"\d{3,4}", login_id):
        _bad("The login ID must be 3 or 4 digits.")
    if await db.users.find_one({"employee_id": login_id}, {"_id": 1}):
        _bad("This login ID is already used. Choose another.", 409)
    head = await get_department_head(e["department"])
    if not head:
        _bad(f"Set the head of the {e['department'].title()} department first.", 409)
    from routes.users import UserCreate, create_user
    tmp = secrets.token_urlsafe(18) + "aA1!"
    try:
        await create_user(UserCreate(employee_id=login_id, name=e["full_name"], email=e["email"], password=tmp, role="employee", designation=e.get("designation"),
                                     branch_id="HEAD_OFFICE", manager_id=head, hod_id=head, department=e["department"]), request)
    except HTTPException as ex:
        _bad(str(ex.detail), ex.status_code if ex.status_code in (400, 403, 409) else 422)
    tok, act = _issue("activate")
    await db.users.update_one({"employee_id": login_id}, {"$set": {"activation": act, "must_change_password": True, "activated_at": None, "hr_employee_code": e["employee_code"],
                                                                   "date_of_joining": e.get("joining_date")}})
    await db.hr_employees.update_one({"employee_code": e["employee_code"]}, {"$set": {"user_id": login_id, "updated_at": now_iso()}, "$push": {"history": _hist(u, "login_created", login_id)}})
    link = _mail_link(e["email"], e["full_name"], tok, "activate")
    await log_audit(employee_id=u["employee_id"], action="hr_login_created", details=f"{login_id} for {e['employee_code']}", ip_address=request.client.host if request.client else "")
    return {"employee_id": login_id, "activation_expires_at": act["expires_at"], "link": link}


@router.post("/employees/{code}/login/link")
async def link_login(code: str, body: LoginIn, request: Request):
    """Links a login that already exists in Users & Access to this register record."""
    u = await _mgr(request)
    e = await _emp(code)
    if e["status"] != "active":
        _bad("This person has left.", 409)
    if e.get("user_id"):
        _bad("This person already has a login.", 409)
    lid = (body.employee_id or "").strip()
    uu = await db.users.find_one({"employee_id": lid}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1})
    if not uu:
        _bad("No login with this ID exists.", 404)
    other = await db.hr_employees.find_one({"user_id": lid}, {"_id": 0, "full_name": 1, "employee_code": 1})
    if other:
        _bad(f"This login already belongs to {other['full_name']} ({other['employee_code']}).", 409)
    await db.hr_employees.update_one({"employee_code": e["employee_code"]}, {"$set": {"user_id": lid, "updated_at": now_iso()}, "$push": {"history": _hist(u, "login_linked", lid)}})
    await db.users.update_one({"employee_id": lid}, {"$set": {"hr_employee_code": e["employee_code"]}})
    return {"employee_id": lid, "name": uu.get("name")}


async def _send_link(code: str, request: Request, purpose: str, *, need_pending: bool):
    u = await _mgr(request)
    e = await _emp(code)
    if e["status"] != "active":
        _bad("This person has left.", 409)
    if not e.get("user_id"):
        _bad("This person has no login yet.", 409)
    uu = await db.users.find_one({"employee_id": e["user_id"]}, {"_id": 0, "role": 1, "activation": 1, "activated_at": 1, "is_active": 1})
    if not uu:
        _bad("The login no longer exists.", 404)
    if (uu.get("role") or "").lower() in LOCKED_ROLES:
        _bad("Passwords of the Admin, Chairman and MD accounts cannot be reset or re-sent from here.", 403)
    if uu.get("is_active") is False:
        _bad("This login is switched off.", 409)
    act = uu.get("activation") or {}
    waiting = act.get("purpose") == "activate" and not uu.get("activated_at")
    if need_pending and not waiting:
        _bad("This account is already activated. Use 'Send a new password link'.", 409)
    if not need_pending and waiting:
        _bad("This account is not activated yet. Use 'Resend the activation link'.", 409)
    tok, new = _issue(purpose)
    await db.users.update_one({"employee_id": e["user_id"]}, {"$set": {"activation": new}})
    await db.hr_employees.update_one({"employee_code": e["employee_code"]}, {"$push": {"history": _hist(u, "activation_resent" if need_pending else "password_link_sent")}})
    link = _mail_link(e["email"], e["full_name"], tok, purpose)
    await log_audit(employee_id=u["employee_id"], action="hr_password_link", details=f"{e['user_id']} ({purpose})", ip_address=request.client.host if request.client else "")
    return {"sent": True, "expires_at": new["expires_at"], "link": link}


@router.post("/employees/{code}/login/resend")
async def resend_activation(code: str, request: Request):
    return await _send_link(code, request, "activate", need_pending=True)


@router.post("/employees/{code}/login/reset-password")
async def reset_password(code: str, request: Request):
    return await _send_link(code, request, "reset", need_pending=False)


# --------------------------------------------------------------------------- public: set the password from the link
class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    password: str


async def _by_activation(token: str) -> dict:
    u = await db.users.find_one({"activation.token_hash": sha(token or "")}, {"_id": 0, "password": 0})
    exp = ((u or {}).get("activation") or {}).get("expires_at")
    if not u or not exp or datetime.fromisoformat(exp.replace("Z", "+00:00")) < datetime.now(timezone.utc):
        _bad("This link is not valid or has expired. Ask HR to send you a new one.", 404)
    return u


@public.get("/{token}")
async def activation_info(token: str):
    u = await _by_activation(token)
    return {"name": u.get("name"), "employee_id": u["employee_id"], "purpose": u["activation"]["purpose"], "expires_at": u["activation"]["expires_at"]}


@public.post("/{token}")
async def activate(token: str, body: PasswordIn):
    u = await _by_activation(token)
    res = validate_password_strength(body.password or "")
    if not res.get("valid", not res.get("errors")):
        _bad((res.get("errors") or ["Choose a stronger password."])[0] + ".")
    if u.get("is_active") is False:
        _bad("This account is switched off. Contact HR.", 409)
    purpose = u["activation"]["purpose"]
    row = await db.users.find_one_and_update({"employee_id": u["employee_id"], "activation.token_hash": sha(token)},
                                             {"$set": {"password": hash_password(body.password), "must_change_password": False, "password_changed_at": datetime.utcnow(),
                                                       "activated_at": now_iso(), "activation": {"purpose": purpose, "used_at": now_iso()}}},
                                             return_document=ReturnDocument.AFTER, projection={"_id": 0, "employee_id": 1})
    if not row:
        _bad("This link was already used. Ask HR for a new one.", 409)
    return {"ok": True, "employee_id": u["employee_id"]}


# --------------------------------------------------------------------------- company structure
class PostIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    department: Optional[str] = None
    parent_post_id: Optional[str] = None
    seats: int = Field(default=1, ge=1, le=200)


async def _post(pid: str) -> dict:
    p = await db.hr_posts.find_one({"post_id": pid}, {"_id": 0})
    if not p:
        _bad("Post not found.", 404)
    return p


async def _depth_of(post: Optional[dict]) -> int:
    n = 0
    while post and n <= MAX_DEPTH + 2:
        n += 1
        post = await db.hr_posts.find_one({"post_id": post.get("parent_post_id")}, {"_id": 0}) if post.get("parent_post_id") else None
    return n


async def _descendants(pid: str) -> set:
    out, frontier = set(), [pid]
    while frontier:
        kids = [p["post_id"] for p in await db.hr_posts.find({"parent_post_id": {"$in": frontier}}, {"_id": 0, "post_id": 1}).to_list(2000)]
        frontier = [k for k in kids if k not in out]
        out.update(frontier)
    return out


async def _title_free(title: str, parent: Optional[str], skip: Optional[str] = None):
    o = await db.hr_posts.find_one({"parent_post_id": parent, "title": {"$regex": "^" + re.escape(title) + "$", "$options": "i"}, "active": True, "post_id": {"$ne": skip}}, {"_id": 1})
    if o:
        _bad("A post with this title already exists under the same manager post.", 409)


@router.get("/org/tree")
async def org_tree(request: Request):
    """Readable by everybody who is signed in: post titles, who sits in them. No personal details."""
    await load_actor(request)
    posts = await db.hr_posts.find({}, {"_id": 0}).sort("title", 1).to_list(2000)
    asg = await db.hr_post_assignments.find({"status": {"$in": ["pending", "active"]}}, {"_id": 0}).to_list(5000)
    names = {e["employee_code"]: e for e in await db.hr_employees.find({"employee_code": {"$in": list({a["employee_code"] for a in asg})}}, {"_id": 0, "employee_code": 1, "full_name": 1, "designation": 1}).to_list(5000)}
    by_post: dict = {}
    for a in asg:
        n = names.get(a["employee_code"], {})
        by_post.setdefault(a["post_id"], []).append({"assignment_id": a["assignment_id"], "employee_code": a["employee_code"], "full_name": n.get("full_name"), "designation": n.get("designation"), "status": a["status"]})
    nodes = {p["post_id"]: {**p, "occupants": [x for x in by_post.get(p["post_id"], []) if x["status"] == "active"], "pending": [x for x in by_post.get(p["post_id"], []) if x["status"] == "pending"], "children": []} for p in posts}
    roots = []
    for n in nodes.values():
        n["vacant"] = max(0, n["seats"] - len(n["occupants"]) - len(n["pending"]))
        parent = nodes.get(n.get("parent_post_id"))
        (parent["children"] if parent else roots).append(n)
    return {"roots": roots, "total_posts": len(posts), "vacant_seats": sum(n["vacant"] for n in nodes.values() if n["active"]), "filled_seats": sum(len(n["occupants"]) for n in nodes.values())}


@router.post("/org/posts")
async def create_post(body: PostIn, request: Request):
    u = await _mgr(request)
    title = clean_text(body.title, 100)
    if len(title) < 2:
        _bad("Enter the post title.")
    dept = await _dept(body.department, required=False)
    parent = None
    if body.parent_post_id:
        parent = await _post(body.parent_post_id)
        if not parent["active"]:
            _bad("The post above is closed.", 409)
        if await _depth_of(parent) >= MAX_DEPTH:
            _bad(f"The structure can have at most {MAX_DEPTH} levels.")
    await _title_free(title, body.parent_post_id)
    p = {"post_id": uuid.uuid4().hex[:10], "title": title, "department": dept, "parent_post_id": body.parent_post_id, "seats": body.seats, "active": True,
         "created_by": u["employee_id"], "created_at": now_iso(), "history": [_hist(u, "created")]}
    await db.hr_posts.insert_one(p)
    p.pop("_id", None)
    return p


@router.put("/org/posts/{pid}")
async def update_post(pid: str, body: PostIn, request: Request):
    u = await _mgr(request)
    p = await _post(pid)
    title = clean_text(body.title, 100)
    if len(title) < 2:
        _bad("Enter the post title.")
    dept = await _dept(body.department, required=False)
    if body.parent_post_id != p.get("parent_post_id"):
        if body.parent_post_id:
            if body.parent_post_id == pid or body.parent_post_id in await _descendants(pid):
                _bad("A post cannot report to itself or to a post below it.")
            parent = await _post(body.parent_post_id)
            if not parent["active"]:
                _bad("The post above is closed.", 409)
            if await _depth_of(parent) >= MAX_DEPTH:
                _bad(f"The structure can have at most {MAX_DEPTH} levels.")
    taken = await db.hr_post_assignments.count_documents({"post_id": pid, "status": {"$in": ["pending", "active"]}})
    if body.seats < taken:
        _bad(f"{taken} seat(s) are in use. Remove people first.", 409)
    await _title_free(title, body.parent_post_id, skip=pid)
    row = await db.hr_posts.find_one_and_update({"post_id": pid}, {"$set": {"title": title, "department": dept, "parent_post_id": body.parent_post_id, "seats": body.seats, "updated_at": now_iso()},
                                                "$push": {"history": _hist(u, "edited")}}, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    return row


class ActiveIn(BaseModel):
    active: bool


@router.post("/org/posts/{pid}/active")
async def post_active(pid: str, body: ActiveIn, request: Request):
    """A post is closed, never deleted. It can be closed only when nobody sits in it and nothing reports to it."""
    u = await _mgr(request)
    p = await _post(pid)
    if not body.active:
        if await db.hr_post_assignments.count_documents({"post_id": pid, "status": {"$in": ["pending", "active"]}}):
            _bad("People still sit in this post. Move or end their assignments first.", 409)
        if await db.hr_posts.count_documents({"parent_post_id": pid, "active": True}):
            _bad("Other posts still report to this one. Move or close them first.", 409)
    else:
        if p.get("parent_post_id") and not (await _post(p["parent_post_id"]))["active"]:
            _bad("The post above is closed.", 409)
    row = await db.hr_posts.find_one_and_update({"post_id": pid}, {"$set": {"active": body.active, "updated_at": now_iso()}, "$push": {"history": _hist(u, "opened" if body.active else "closed")}},
                                                return_document=ReturnDocument.AFTER, projection={"_id": 0})
    return row


# --------------------------------------------------------------------------- putting people into posts, and the approval
async def approvers_for(post: dict, assignee_login: Optional[str]) -> tuple:
    """(approver login ids, the post they sit in or a role name). The people in the post above approve; if it is empty the next one up;
    at the top: the MD, then the Chairman, then the Admin. A person never approves their own placement."""
    cur = post
    seen = 0
    while cur.get("parent_post_id") and seen < MAX_DEPTH + 2:
        cur = await db.hr_posts.find_one({"post_id": cur["parent_post_id"]}, {"_id": 0})
        if not cur:
            break
        seen += 1
        codes = [a["employee_code"] for a in await db.hr_post_assignments.find({"post_id": cur["post_id"], "status": "active"}, {"_id": 0, "employee_code": 1}).to_list(50)]
        logins = [e["user_id"] for e in await db.hr_employees.find({"employee_code": {"$in": codes}, "status": "active", "user_id": {"$ne": None}}, {"_id": 0, "user_id": 1}).to_list(50)]
        logins = [x for x in logins if x != assignee_login]
        if logins:
            return logins, cur["title"]
    for role in ("md", "chairman", "superadmin"):
        ids = [x["employee_id"] for x in await users_with(role=role) if x["employee_id"] != assignee_login]
        if ids:
            return ids, role
    return [], "nobody"


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    post_id: str
    employee_code: str
    note: Optional[str] = None


@router.post("/org/assignments")
async def assign(body: AssignIn, request: Request):
    u = await _mgr(request)
    p = await _post(body.post_id)
    e = await _emp(body.employee_code)
    if not p["active"]:
        _bad("This post is closed.", 409)
    if e["status"] != "active":
        _bad("This person has left.", 409)
    cur = await db.hr_post_assignments.find_one({"employee_code": e["employee_code"], "status": {"$in": ["pending", "active"]}}, {"_id": 0})
    if cur:
        pp = await _post(cur["post_id"])
        _bad(f"{e['full_name']} is already {'waiting for approval in' if cur['status'] == 'pending' else 'in'} the post '{pp['title']}'. End that first.", 409)
    used = await db.hr_post_assignments.count_documents({"post_id": p["post_id"], "status": {"$in": ["pending", "active"]}})
    if used >= p["seats"]:
        _bad("All seats of this post are taken.", 409)
    approvers, via = await approvers_for(p, e.get("user_id"))
    if not approvers:
        _bad("Nobody can approve this placement yet. Give someone the post above, or create the MD, Chairman or Admin login.", 409)
    a = {"assignment_id": uuid.uuid4().hex[:12], "post_id": p["post_id"], "post_title": p["title"], "employee_code": e["employee_code"], "employee_name": e["full_name"],
         "status": "pending", "approver_ids": approvers, "approver_via": via, "requested_by": u["employee_id"], "requested_by_name": u.get("name"), "note": clean_text(body.note, 500),
         "requested_at": now_iso(), "history": [_hist(u, "requested", body.note or "")]}
    await db.hr_post_assignments.insert_one(a)
    a.pop("_id", None)
    await notify(approvers, "Post placement needs your approval", f"{e['full_name']} ({e['employee_code']}) → {p['title']}. Requested by {u.get('name')}.", ref_type="hr_post_assignment",
                 ref_id=a["assignment_id"], path="/hr/approvals", email=True)
    return a


@router.get("/org/assignments")
async def list_assignments(request: Request, status: Optional[str] = None, mine: bool = False):
    """HR sees all. An approver sees the ones waiting for them (and what they decided). An employee sees their own."""
    u = await load_actor(request)
    ands: List[dict] = []
    if status:
        if status not in ("pending", "active", "rejected", "ended"):
            _bad("Unknown status.")
        ands.append({"status": status})
    if not (is_admin(u) or is_hr_manager(u)) or mine:
        emp = await db.hr_employees.find_one({"user_id": u["employee_id"]}, {"_id": 0, "employee_code": 1})
        ors: List[dict] = [{"approver_ids": u["employee_id"]}]
        if emp:
            ors.append({"employee_code": emp["employee_code"]})
        ands.append({"$or": ors})
    rows = await db.hr_post_assignments.find({"$and": ands} if ands else {}, {"_id": 0}).sort("requested_at", -1).to_list(500)
    for r in rows:
        r["can_decide"] = r["status"] == "pending" and u["employee_id"] in r.get("approver_ids", [])
    return {"items": rows, "total": len(rows)}


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    note: Optional[str] = None


async def _decide(aid: str, request: Request, approve: bool, note: Optional[str]):
    u = await load_actor(request)
    a = await db.hr_post_assignments.find_one({"assignment_id": aid}, {"_id": 0})
    if not a or not (u["employee_id"] in a.get("approver_ids", []) or is_admin(u) or is_hr_manager(u)):
        _bad("Placement not found.", 404)                                              # people who are not involved are not told it exists
    if u["employee_id"] not in a.get("approver_ids", []):
        _bad("Only the manager of this post can decide.", 403)
    emp = await db.hr_employees.find_one({"employee_code": a["employee_code"]}, {"_id": 0})
    if emp and emp.get("user_id") == u["employee_id"]:
        _bad("You cannot approve your own placement.", 403)
    note = clean_text(note, 1000)
    if not approve and len(note) < 3:
        _bad("Write a note saying why.")
    new = "active" if approve else "rejected"
    row = await db.hr_post_assignments.find_one_and_update({"assignment_id": aid, "status": "pending"},
                                                           {"$set": {"status": new, "decided_by": u["employee_id"], "decided_by_name": u.get("name"), "decided_at": now_iso(), "decision_note": note},
                                                            "$push": {"history": _hist(u, "approved" if approve else "rejected", note)}}, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This placement was already decided. Refresh the page.", 409)
    if approve and emp:
        await db.hr_employees.update_one({"employee_code": a["employee_code"]}, {"$set": {"post_id": a["post_id"], "updated_at": now_iso()}, "$push": {"history": _hist(u, "post_assigned", a["post_title"])}})
    staff = [x["employee_id"] for x in await users_with(role="hr")] + [a["requested_by"]]
    if emp and emp.get("user_id"):
        staff.append(emp["user_id"])
    await notify(staff, "Post placement approved" if approve else "Post placement rejected", f"{a['employee_name']} → {a['post_title']}" + (f": {note}" if note else ""),
                 ref_type="hr_post_assignment", ref_id=aid, path="/hr/approvals", email=False)
    return row


@router.post("/org/assignments/{aid}/approve")
async def approve_assignment(aid: str, body: DecisionIn, request: Request):
    return await _decide(aid, request, True, body.note)


@router.post("/org/assignments/{aid}/reject")
async def reject_assignment(aid: str, body: DecisionIn, request: Request):
    return await _decide(aid, request, False, body.note)


@router.post("/org/assignments/{aid}/end")
async def end_assignment(aid: str, body: DecisionIn, request: Request):
    """HR takes a person out of a post (or withdraws a request that is still waiting). The record stays."""
    u = await _mgr(request)
    a = await db.hr_post_assignments.find_one({"assignment_id": aid}, {"_id": 0})
    if not a:
        _bad("Placement not found.", 404)
    row = await db.hr_post_assignments.find_one_and_update({"assignment_id": aid, "status": {"$in": ["pending", "active"]}},
                                                           {"$set": {"status": "ended", "ended_at": now_iso(), "ended_note": clean_text(body.note, 500)}, "$push": {"history": _hist(u, "ended", body.note or "")}},
                                                           return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This placement is already closed.", 409)
    if a["status"] == "active":
        await db.hr_employees.update_one({"employee_code": a["employee_code"], "post_id": a["post_id"]}, {"$set": {"post_id": None}, "$push": {"history": _hist(u, "post_ended", a["post_title"])}})
    return row
