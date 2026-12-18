r"""HR step 1: vacancy request -> Internal Controller -> (Chairman) -> open job.

Collections
  hr_vacancies   one document per request (status, job description, requirements, IC fields, history)
  hr_jobs        the open job created when a request is approved (public apply slug)
  hr_counters    atomic counters for job codes (NJ-<DEPT>-001 ...)

Status flow
  draft --submit--> ic_review --verify--> approved                     (Chairman interview = No)
                                      \--> chairman_review --approve--> approved
  ic_review/chairman_review --return--> returned --(requester edits)--> submit again
  ic_review/chairman_review --reject--> rejected          draft/returned/ic_review/chairman_review --cancel--> cancelled
"""
import logging
import re
import secrets
import uuid
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from database import db
from helpers.audit import log_audit
from helpers.hr_access import (CAP_LABEL, HR_CAPS, clean_text, departments_headed, has_cap, is_admin, is_chairman, is_hr_manager, load_actor,
                               norm_dept, notify, now_iso, role_of, today_uae, users_with)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · Vacancies"])

STATUSES = ["draft", "ic_review", "chairman_review", "returned", "rejected", "cancelled", "approved"]
EDITABLE = ("draft", "returned")
CANCELLABLE = ("draft", "returned", "ic_review", "chairman_review")
DEFAULT_WEIGHTS = {"skills": 40, "experience": 25, "projects": 20, "education": 15}
_indexed = False


async def _ensure_indexes():
    global _indexed
    if _indexed:
        return
    await db.hr_vacancies.create_index("vacancy_id", unique=True)
    await db.hr_vacancies.create_index("job_code", unique=True)
    await db.hr_vacancies.create_index([("status", 1), ("department", 1)])
    await db.hr_jobs.create_index("job_id", unique=True)
    await db.hr_jobs.create_index("vacancy_id", unique=True)
    await db.hr_jobs.create_index("apply_slug", unique=True)
    _indexed = True


# --------------------------------------------------------------------------- models
class Requirements(BaseModel):
    model_config = ConfigDict(extra="ignore")
    education: str = ""
    experience: str = ""
    technical_skills: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    min_years: float = Field(default=0, ge=0, le=60)


class VacancyIn(BaseModel):
    """A typed job_code (or any other unknown field) is ignored: the code is always generated."""
    model_config = ConfigDict(extra="ignore")
    department: Optional[str] = None
    title: str = ""
    headcount: int = Field(default=1, ge=1, le=500)
    reason: str = "new"                       # new | replacement
    replacing_name: Optional[str] = None
    needed_by: Optional[str] = None           # YYYY-MM-DD
    manager_level: bool = False               # a manager-level post: the Managing Director interviews too
    job_description: str = ""
    requirements: Requirements = Field(default_factory=Requirements)


class VerifyIn(BaseModel):
    """Internal Controller's fields. The job description cannot be sent here (extra fields are refused)."""
    model_config = ConfigDict(extra="forbid")
    salary_min: float = Field(ge=0)
    salary_max: float = Field(ge=0)
    location: str = ""
    chairman_interview: bool
    note: Optional[str] = None


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    note: Optional[str] = None


class AccessIn(BaseModel):
    hr_roles: List[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- helpers
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)


def _dept_code(name: str) -> str:
    words = [w for w in re.findall(r"[A-Z0-9]+", name.upper()) if w not in {"AND", "DEPARTMENT", "DEPT", "THE", "OF"}]
    if not words:
        return "GEN"
    return words[0][:4] if len(words) == 1 else "".join(w[0] for w in words)[:4]


async def _next_job_code(department: str) -> str:
    prefix = f"NJ-{_dept_code(department)}"
    row = await db.hr_counters.find_one_and_update({"_id": f"jobcode:{prefix}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return f"{prefix}-{int(row['seq']):03d}"


def _hist(actor: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": actor["employee_id"], "by_name": actor.get("name") or actor["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}


def _public(v: dict) -> dict:
    v = {k: x for k, x in v.items() if k != "_id"}
    return v


def _check_date(s: Optional[str], *, must_be_future: bool) -> Optional[str]:
    if not s:
        return None
    try:
        d = date.fromisoformat(s[:10])
    except ValueError:
        _bad("Enter the needed-by date as YYYY-MM-DD.")
    if must_be_future and d < today_uae():
        _bad("The needed-by date cannot be in the past.")
    return d.isoformat()


def _clean_requirements(r: Requirements) -> dict:
    def lst(xs):
        out = []
        for x in xs or []:
            x = clean_text(x, 80)
            if x and x.lower() not in [o.lower() for o in out]:
                out.append(x)
        return out[:40]
    return {"education": clean_text(r.education, 300), "experience": clean_text(r.experience, 300), "technical_skills": lst(r.technical_skills),
            "soft_skills": lst(r.soft_skills), "languages": lst(r.languages), "min_years": r.min_years}


def _apply_fields(body: VacancyIn) -> dict:
    if body.reason not in ("new", "replacement"):
        _bad("Choose New post or Replacement.")
    return {
        "title": clean_text(body.title, 120), "headcount": body.headcount, "reason": body.reason,
        "replacing_name": clean_text(body.replacing_name, 120) if body.reason == "replacement" else None,
        "needed_by": _check_date(body.needed_by, must_be_future=False), "manager_level": bool(body.manager_level), "job_description": clean_text(body.job_description, 8000),
        "requirements": _clean_requirements(body.requirements),
    }


def _ready_to_submit(v: dict):
    if len(v.get("title") or "") < 2:
        _bad("Enter the position title.")
    if len(v.get("job_description") or "") < 10:
        _bad("Enter the job description (at least 10 characters).")
    if v.get("reason") == "replacement" and not v.get("replacing_name"):
        _bad("Enter the name of the person who is leaving.")
    if not v.get("needed_by"):
        _bad("Enter the needed-by date.")
    _check_date(v["needed_by"], must_be_future=True)


async def _load(vid: str) -> dict:
    v = await db.hr_vacancies.find_one({"vacancy_id": vid}, {"_id": 0})
    if not v:
        _bad("Request not found.", 404)
    return v


async def _can_view(u: dict, v: dict) -> bool:
    """A request is visible to: Admin; the requester; the head of its department; the Internal Controller (everything submitted);
    the Chairman (requests that need his interview); HR Manager and recruiters (once approved)."""
    if is_admin(u) or v["requested_by"] == u["employee_id"]:
        return True
    if v["status"] == "draft":
        return False
    if has_cap(u, "internal_controller"):
        return True
    if is_chairman(u) and v.get("chairman_interview") is True:
        return True
    if v["status"] == "approved" and (is_hr_manager(u) or has_cap(u, "recruiter")):
        return True
    if norm_dept(v["department"]) in await departments_headed(u):
        return True
    return False


async def _visible_filter(u: dict) -> Optional[dict]:
    """Mongo-style filter equal to _can_view, so lists and the detail page can never disagree. None = no restriction."""
    if is_admin(u):
        return None
    ors: List[dict] = [{"requested_by": u["employee_id"]}]
    submitted = {"status": {"$ne": "draft"}}
    if has_cap(u, "internal_controller"):
        ors.append(submitted)
    if is_chairman(u):
        ors.append({**submitted, "chairman_interview": True})
    if is_hr_manager(u) or has_cap(u, "recruiter"):
        ors.append({"status": "approved"})
    heads = await departments_headed(u)
    if heads:
        ors.append({**submitted, "department": {"$in": heads}})
    return {"$or": ors}


async def _transition(vid: str, from_status, set_fields: dict, hist: dict, extra: Optional[dict] = None) -> dict:
    """Atomic: only the first caller wins when two people act on the same request at once."""
    frm = [from_status] if isinstance(from_status, str) else list(from_status)
    upd = {"$set": {**set_fields, "updated_at": now_iso()}, "$push": {"history": hist}}
    if extra:
        upd.update(extra)
    row = await db.hr_vacancies.find_one_and_update({"vacancy_id": vid, "status": {"$in": frm}}, upd, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This request has already moved on. Refresh the page.", 409)
    return row


def _ids(users: List[dict]) -> List[str]:
    return [u["employee_id"] for u in users]


def _path(v: dict) -> str:
    return f"/hr/vacancies/{v['vacancy_id']}"


async def _open_job(v: dict) -> dict:
    levels = ["hr", "department_head"] + (["md"] if v.get("manager_level") else []) + (["chairman"] if v.get("chairman_interview") else [])
    job = {
        "job_id": uuid.uuid4().hex[:12], "vacancy_id": v["vacancy_id"], "job_code": v["job_code"], "title": v["title"], "department": v["department"],
        "description": v["job_description"], "requirements": v["requirements"], "headcount": v["headcount"], "openings": v["headcount"],
        "location": v.get("location"), "min_years": v["requirements"].get("min_years", 0), "languages": v["requirements"].get("languages", []),
        "salary_min": v.get("salary_min"), "salary_max": v.get("salary_max"),            # internal only: never shown on the public pages
        # "ready": approved, waiting for HR to check the job description and publish it — not on the careers site yet (see publish_job)
        "interview_levels": levels, "apply_slug": secrets.token_urlsafe(9), "status": "ready", "scoring_weights": dict(DEFAULT_WEIGHTS),
        "posted_at": None, "created_at": now_iso(),
    }
    try:
        await db.hr_jobs.insert_one(job)
    except DuplicateKeyError:                      # approved twice (should not happen): reuse the job that exists
        job = await db.hr_jobs.find_one({"vacancy_id": v["vacancy_id"]}, {"_id": 0})
    await db.hr_vacancies.update_one({"vacancy_id": v["vacancy_id"]}, {"$set": {"job_id": job["job_id"]}})
    return job


async def _finish_approval(v: dict, actor: dict, who: str) -> dict:
    job = await _open_job(v)
    try:                                               # a newly opened job is matched against the CV bank (talent pool) at once
        from helpers.hr_bank import match_bank_for_job
        await match_bank_for_job(job)
    except Exception as e:  # noqa: BLE001
        logger.warning("[hr] talent-pool matching failed for %s: %s", job.get("job_code"), e)
    hr = await users_with(role="hr")
    rec = await users_with(cap="recruiter")
    await notify([v["requested_by"]], "Vacancy approved", f"Your request {v['job_code']} ({v['title']}) is approved. HR will check the job description and publish it on the careers site.",
                 ref_type="hr_vacancy", ref_id=v["vacancy_id"], path=_path(v))
    await notify(_ids(hr) + _ids(rec), "Job ready to publish", f"{v['job_code']} · {v['title']} ({v['department']}) was approved by the {who}. Check the job description and publish it to the careers site.",
                 ref_type="hr_job", ref_id=job["job_id"], path=f"/hr/jobs/{job['job_id']}")
    return job


# --------------------------------------------------------------------------- access
def _acct(u) -> bool:
    from routes.ic_budget import is_accountant
    return is_accountant(u)


@router.get("/access/me")
async def access_me(request: Request):
    u = await load_actor(request)
    heads = await departments_headed(u)
    caps = [c for c in (u.get("hr_roles") or []) if c in HR_CAPS]
    approver = role_of(u) in ("md", "chairman", "superadmin") or bool(await db.hr_post_assignments.count_documents({"approver_ids": u["employee_id"]}))
    return {"is_post_approver": approver, "employee_id": u["employee_id"], "name": u.get("name"), "role": role_of(u), "hr_roles": caps, "departments_headed": heads,
            "is_admin": is_admin(u), "is_hr_manager": is_hr_manager(u), "is_chairman": is_chairman(u), "is_md": role_of(u) == "md",
            "is_internal_controller": "internal_controller" in caps, "is_recruiter": "recruiter" in caps, "is_accountant": _acct(u)}


@router.get("/access")
async def access_list(request: Request):
    u = await load_actor(request)
    if not (is_admin(u) or is_hr_manager(u)):
        _bad("Only the Admin or the HR Manager can see this.", 403)
    rows = await db.users.find({"hr_roles.0": {"$exists": True}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1, "hr_roles": 1}).to_list(500)
    return {"people": rows, "available": [{"key": k, "label": CAP_LABEL[k]} for k in HR_CAPS]}


@router.put("/access/{employee_id}")
async def access_set(employee_id: str, body: AccessIn, request: Request):
    u = await load_actor(request)
    if not is_admin(u):
        _bad("Only the Admin can give or remove HR roles.", 403)
    bad = [r for r in body.hr_roles if r not in HR_CAPS]
    if bad:
        _bad(f"Unknown HR role: {bad[0]}.")
    target = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "name": 1})
    if not target:
        _bad("Person not found.", 404)
    roles = sorted(set(body.hr_roles))
    await db.users.update_one({"employee_id": employee_id}, {"$set": {"hr_roles": roles}})
    await log_audit(employee_id=u["employee_id"], action="hr_roles_set", details=f"{employee_id}: {', '.join(roles) or 'none'}", ip_address=request.client.host if request.client else "")
    await notify([employee_id], "HR role updated", "Your HR roles are now: " + (", ".join(CAP_LABEL[r] for r in roles) or "none") + ".", ref_type="hr_access", ref_id=employee_id,
                 path="/hr/vacancies", email=False)
    return {"employee_id": employee_id, "hr_roles": roles}


# --------------------------------------------------------------------------- vacancy requests
@router.get("/vacancies/my-departments")
async def my_departments(request: Request):
    """Departments the signed-in person heads: the only ones a request can be raised for."""
    u = await load_actor(request)
    if is_admin(u):
        rows = await db.masters.find({"master_type": "department"}, {"_id": 0, "value": 1}).to_list(500)
        return {"departments": sorted(norm_dept(r["value"]) for r in rows)}
    return {"departments": await departments_headed(u)}


@router.post("/vacancies")
async def create_vacancy(body: VacancyIn, request: Request):
    await _ensure_indexes()
    u = await load_actor(request)
    dept = norm_dept(body.department)
    if not dept:
        _bad("Choose the department.")
    allowed = (await my_departments(request))["departments"]
    if dept not in allowed:
        _bad("You can only raise a request for a department you head.", 403)
    f = _apply_fields(body)
    if len(f["title"]) < 2:
        _bad("Enter the position title.")
    now = now_iso()
    for _ in range(3):
        code = await _next_job_code(dept)
        v = {"vacancy_id": uuid.uuid4().hex[:12], "job_code": code, "status": "draft", "department": dept, **f,
             "requested_by": u["employee_id"], "requested_by_name": u.get("name"), "salary_min": None, "salary_max": None, "location": None,
             "chairman_interview": None, "job_id": None, "history": [_hist(u, "created")], "created_at": now, "updated_at": now}
        try:
            await db.hr_vacancies.insert_one(v)
            return _public(v)
        except DuplicateKeyError:
            continue
    _bad("Could not create the request. Try again.", 409)


@router.get("/vacancies")
async def list_vacancies(request: Request, status: Optional[str] = None, department: Optional[str] = None, q: Optional[str] = None,
                         mine: bool = False, page: int = 1, page_size: int = 20):
    u = await load_actor(request)
    flt: dict = {}
    vis = await _visible_filter(u)
    ands: List[dict] = [vis] if vis else []
    if mine:
        ands.append({"requested_by": u["employee_id"]})
    if status:
        if status not in STATUSES:
            _bad("Unknown status.")
        ands.append({"status": status})
    if department:
        ands.append({"department": norm_dept(department)})
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        ands.append({"$or": [{"title": rx}, {"job_code": rx}, {"department": rx}, {"requested_by_name": rx}]})
    if ands:
        flt = {"$and": ands}
    page, page_size = max(1, page), max(1, min(page_size, 100))
    total = await db.hr_vacancies.count_documents(flt)
    rows = await db.hr_vacancies.find(flt, {"_id": 0, "history": 0, "job_description": 0}).sort("updated_at", -1).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    counts = {r["_id"]: r["n"] for r in await db.hr_vacancies.aggregate([{"$match": vis or {}}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(20)}
    return {"items": rows, "total": total, "page": page, "page_size": page_size, "counts": counts}


@router.get("/vacancies/{vid}")
async def get_vacancy(vid: str, request: Request):
    u = await load_actor(request)
    v = await _load(vid)
    if not await _can_view(u, v):
        _bad("Request not found.", 404)                 # people who may not see it are not told it exists
    me = u["employee_id"]
    is_req = v["requested_by"] == me
    can = {
        "edit": is_req and v["status"] in EDITABLE,
        "submit": is_req and v["status"] in EDITABLE,
        "cancel": (is_req or is_admin(u)) and v["status"] in CANCELLABLE,
        "ic_decide": v["status"] == "ic_review" and not is_req and (has_cap(u, "internal_controller") or is_admin(u)),
        "chairman_decide": v["status"] == "chairman_review" and not is_req and is_chairman(u),
    }
    return {**_public(v), "can": can}


@router.put("/vacancies/{vid}")
async def update_vacancy(vid: str, body: VacancyIn, request: Request):
    u = await load_actor(request)
    v = await _load(vid)
    if v["requested_by"] != u["employee_id"]:
        _bad("Request not found." if not await _can_view(u, v) else "Only the person who raised the request can edit it.", 404 if not await _can_view(u, v) else 403)
    if v["status"] not in EDITABLE:
        _bad("This request can no longer be edited.", 409)
    if body.department and norm_dept(body.department) != v["department"]:
        _bad("The department cannot be changed. Cancel this request and raise a new one.")
    f = _apply_fields(body)
    if len(f["title"]) < 2:
        _bad("Enter the position title.")
    row = await _transition(vid, EDITABLE, f, _hist(u, "edited"))
    return _public(row)


@router.post("/vacancies/{vid}/submit")
async def submit_vacancy(vid: str, request: Request):
    u = await load_actor(request)
    v = await _load(vid)
    if v["requested_by"] != u["employee_id"]:
        _bad("Request not found.", 404) if not await _can_view(u, v) else _bad("Only the person who raised the request can submit it.", 403)
    if v["status"] not in EDITABLE:
        _bad("This request has already been submitted.", 409)
    _ready_to_submit(v)
    row = await _transition(vid, EDITABLE, {"status": "ic_review", "ic_note": None}, _hist(u, "submitted"))
    ics = [x for x in await users_with(cap="internal_controller") if x["employee_id"] != u["employee_id"]]
    await notify(_ids(ics), "Vacancy request to verify", f"{row['job_code']} · {row['title']} ({row['department']}) from {row['requested_by_name']}.", ref_type="hr_vacancy",
                 ref_id=vid, path=_path(row))
    return _public(row)


async def _require_ic(request: Request, vid: str):
    u = await load_actor(request)
    v = await _load(vid)
    if not await _can_view(u, v):
        _bad("Request not found.", 404)
    if v["requested_by"] == u["employee_id"]:
        _bad("You cannot verify or approve your own request.", 403)
    if not (has_cap(u, "internal_controller") or is_admin(u)):
        _bad("Only the Internal Controller can do this.", 403)
    if v["status"] != "ic_review":
        _bad("This request is not waiting for the Internal Controller.", 409)
    return u, v


@router.post("/vacancies/{vid}/ic/verify")
async def ic_verify(vid: str, body: VerifyIn, request: Request):
    u, v = await _require_ic(request, vid)
    loc = clean_text(body.location, 120)
    if not loc:
        _bad("Enter the job location.")
    if body.salary_min > body.salary_max:
        _bad("The minimum salary cannot be more than the maximum salary.")
    fields = {"salary_min": body.salary_min, "salary_max": body.salary_max, "location": loc, "chairman_interview": body.chairman_interview,
              "ic_note": clean_text(body.note, 1000) or None, "verified_by": u["employee_id"], "verified_at": now_iso()}
    if body.chairman_interview:
        row = await _transition(vid, "ic_review", {**fields, "status": "chairman_review"}, _hist(u, "verified", body.note or ""))
        ch = [x for x in await users_with(role="chairman") if x["employee_id"] != v["requested_by"]]
        await notify(_ids(ch), "Vacancy needs your approval", f"{row['job_code']} · {row['title']} ({row['department']}) was verified and needs a Chairman interview.",
                     ref_type="hr_vacancy", ref_id=vid, path=_path(row))
        await notify([v["requested_by"]], "Vacancy verified", f"{row['job_code']} was verified and is now with the Chairman.", ref_type="hr_vacancy", ref_id=vid, path=_path(row))
        return _public(row)
    row = await _transition(vid, "ic_review", {**fields, "status": "approved", "approved_at": now_iso()}, _hist(u, "verified", body.note or ""))
    job = await _finish_approval(row, u, "Internal Controller")
    return {**_public(await _load(vid)), "job": {"job_id": job["job_id"], "apply_slug": job["apply_slug"]}}


async def _ic_back(request: Request, vid: str, note: Optional[str], action: str, status: str):
    u, v = await _require_ic(request, vid)
    note = clean_text(note, 1000)
    if len(note) < 3:
        _bad("Write a note saying why.")
    row = await _transition(vid, "ic_review", {"status": status, "ic_note": note}, _hist(u, action, note))
    await notify([v["requested_by"]], "Vacancy returned" if status == "returned" else "Vacancy rejected", f"{row['job_code']} · {row['title']}: {note}", ref_type="hr_vacancy",
                 ref_id=vid, path=_path(row))
    return _public(row)


@router.post("/vacancies/{vid}/ic/return")
async def ic_return(vid: str, body: NoteIn, request: Request):
    return await _ic_back(request, vid, body.note, "returned", "returned")


@router.post("/vacancies/{vid}/ic/reject")
async def ic_reject(vid: str, body: NoteIn, request: Request):
    return await _ic_back(request, vid, body.note, "rejected", "rejected")


async def _require_chairman(request: Request, vid: str):
    u = await load_actor(request)
    v = await _load(vid)
    if not await _can_view(u, v):
        _bad("Request not found.", 404)
    if v["requested_by"] == u["employee_id"]:
        _bad("You cannot verify or approve your own request.", 403)
    if not is_chairman(u):
        _bad("Only the Chairman can do this.", 403)
    if v["status"] != "chairman_review":
        _bad("This request is not waiting for the Chairman.", 409)
    return u, v


@router.post("/vacancies/{vid}/chairman/approve")
async def chairman_approve(vid: str, body: NoteIn, request: Request):
    u, v = await _require_chairman(request, vid)
    row = await _transition(vid, "chairman_review", {"status": "approved", "approved_at": now_iso(), "approved_by": u["employee_id"]}, _hist(u, "approved", body.note or ""))
    job = await _finish_approval(row, u, "Chairman")
    return {**_public(await _load(vid)), "job": {"job_id": job["job_id"], "apply_slug": job["apply_slug"]}}


async def _ch_back(request: Request, vid: str, note: Optional[str], action: str, status: str):
    u, v = await _require_chairman(request, vid)
    note = clean_text(note, 1000)
    if len(note) < 3:
        _bad("Write a note saying why.")
    row = await _transition(vid, "chairman_review", {"status": status, "chairman_note": note}, _hist(u, action, note))
    await notify([v["requested_by"]], "Vacancy returned" if status == "returned" else "Vacancy rejected", f"{row['job_code']} · {row['title']}: {note}", ref_type="hr_vacancy",
                 ref_id=vid, path=_path(row))
    return _public(row)


@router.post("/vacancies/{vid}/chairman/return")
async def chairman_return(vid: str, body: NoteIn, request: Request):
    return await _ch_back(request, vid, body.note, "returned", "returned")


@router.post("/vacancies/{vid}/chairman/reject")
async def chairman_reject(vid: str, body: NoteIn, request: Request):
    return await _ch_back(request, vid, body.note, "rejected", "rejected")


@router.post("/vacancies/{vid}/cancel")
async def cancel_vacancy(vid: str, body: NoteIn, request: Request):
    u = await load_actor(request)
    v = await _load(vid)
    if not await _can_view(u, v):
        _bad("Request not found.", 404)
    if not (v["requested_by"] == u["employee_id"] or is_admin(u)):
        _bad("Only the person who raised the request can cancel it.", 403)
    if v["status"] not in CANCELLABLE:
        _bad("This request can no longer be cancelled.", 409)
    row = await _transition(vid, CANCELLABLE, {"status": "cancelled"}, _hist(u, "cancelled", body.note or ""))
    if v["status"] in ("ic_review", "chairman_review"):
        who = await users_with(cap="internal_controller") if v["status"] == "ic_review" else await users_with(role="chairman")
        await notify(_ids(who), "Vacancy request cancelled", f"{row['job_code']} · {row['title']} was cancelled.", ref_type="hr_vacancy", ref_id=vid, path=_path(row), email=False)
    return _public(row)


# --------------------------------------------------------------------------- open jobs (HR side)
@router.get("/jobs")
async def list_jobs(request: Request, status: Optional[str] = None, q: Optional[str] = None):
    u = await load_actor(request)
    if not (is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")):
        _bad("Only HR can see the jobs list.", 403)
    flt: dict = {}
    if status:
        flt["status"] = status
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [{"title": rx}, {"job_code": rx}, {"department": rx}]
    rows = await db.hr_jobs.find(flt, {"_id": 0}).sort("created_at", -1).to_list(500)
    rows.sort(key=lambda j: 0 if j.get("status") == "ready" else 1)          # waiting for HR first
    return {"items": [_with_link(j) for j in rows], "total": len(rows), "careers_site": careers_site()}


def careers_site() -> str:
    """The company's own careers website (env CAREERS_SITE_URL, e.g. https://careers.nishkajewellery.com); '' = the app's own /apply page."""
    import os
    return (os.environ.get("CAREERS_SITE_URL") or "").strip().rstrip("/")


def _with_link(j: dict) -> dict:
    site = careers_site()
    return {**j, "public_url": f"{site}/apply/{j['apply_slug']}" if site and j.get("apply_slug") else None}


def _hr_staff(u: dict) -> bool:
    return is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, request: Request):
    u = await load_actor(request)
    if not _hr_staff(u):
        _bad("Job not found.", 404)
    j = await db.hr_jobs.find_one({"job_id": job_id}, {"_id": 0})
    if not j:
        _bad("Job not found.", 404)
    return _with_link(j)


class JobEditIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    chairman_interview: Optional[bool] = None   # HR marks whether the position needs a Chairman / management interview


@router.put("/jobs/{job_id}")
async def edit_job(job_id: str, body: JobEditIn, request: Request):
    """HR checks the approved job description before (or after) it is on the careers site: title, location, description."""
    u = await load_actor(request)
    if not _hr_staff(u):
        _bad("Only HR can change a job.", 403)
    j = await db.hr_jobs.find_one({"job_id": job_id}, {"_id": 0})
    if not j:
        _bad("Job not found.", 404)
    if j.get("status") not in ("ready", "open"):
        _bad("Only a job that is ready or open can be changed.", 409)
    upd: dict = {}
    if body.title is not None:
        t = clean_text(body.title, 120)
        if len(t) < 3:
            _bad("The job title needs at least 3 characters.")
        upd["title"] = t
    if body.location is not None:
        loc = clean_text(body.location, 120)
        if not loc:
            _bad("Enter the job location.")
        upd["location"] = loc
    if body.description is not None:
        d = (body.description or "").strip()[:8000]
        if len(d) < 30:
            _bad("The job description needs at least 30 characters.")
        upd["description"] = d
    if body.chairman_interview is not None:
        # only candidates whose interviews start after this change get the new rounds; started ones keep theirs
        levels = [lv for lv in (j.get("interview_levels") or ["hr", "department_head"]) if lv != "chairman"] + (["chairman"] if body.chairman_interview else [])
        upd["interview_levels"] = levels
        upd["chairman_interview"] = bool(body.chairman_interview)
    if not upd:
        return _with_link(j)
    upd.update({"updated_at": now_iso(), "updated_by": u["employee_id"]})
    await db.hr_jobs.update_one({"job_id": job_id}, {"$set": upd, "$push": {"history": {"action": "edited", "by": u["employee_id"], "at": now_iso(), "fields": sorted(k for k in upd if k not in ("updated_at", "updated_by"))}}})
    return _with_link(await db.hr_jobs.find_one({"job_id": job_id}, {"_id": 0}))


@router.post("/jobs/{job_id}/publish")
async def publish_job(job_id: str, request: Request):
    """HR publishes an approved job: from now on it is on the careers site and candidates can apply."""
    u = await load_actor(request)
    if not _hr_staff(u):
        _bad("Only HR can publish a job.", 403)
    j = await db.hr_jobs.find_one_and_update({"job_id": job_id, "status": "ready"},
                                             {"$set": {"status": "open", "posted_at": now_iso(), "published_by": u["employee_id"], "published_at": now_iso()},
                                              "$push": {"history": {"action": "published", "by": u["employee_id"], "at": now_iso()}}},
                                             return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not j:
        cur = await db.hr_jobs.find_one({"job_id": job_id}, {"_id": 0, "status": 1})
        _bad("Job not found." if not cur else "This job is already published." if cur.get("status") == "open" else "This job is closed or filled.", 404 if not cur else 409)
    v = await db.hr_vacancies.find_one({"vacancy_id": j.get("vacancy_id")}, {"_id": 0, "requested_by": 1, "vacancy_id": 1}) or {}
    if v.get("requested_by"):
        await notify([v["requested_by"]], "Job published", f"{j['job_code']} · {j['title']} is now on the careers site.", ref_type="hr_vacancy", ref_id=v["vacancy_id"], path=_path(v))
    return _with_link(j)
