r"""HR step 5: onboarding checklist, probation, induction (verified by the Department Head, approved by HR) and L&D referrals with marks.
One onboarding file (hr_onboarding) per employee, created by the HR Manager from the register.
Checklist     tasks owned by HR, the employee or the Department Head. Only the owner (or HR) ticks them.
Probation     starts on the joining date, at most 6 months in total. HR confirms, extends or ends it. Confirming needs the induction
              approved and every L&D course passed.
Induction     topics come from the department's template. The Department Head verifies each topic and submits. HR approves or returns it.
              Nobody verifies their own induction (for a Department Head the MD or Admin does it).
L&D           HR refers the employee to a course and records the marks. Result is pass / fail against the pass mark.
Everything is checked here on the server."""
import logging
import uuid
from datetime import date, timedelta
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from database import db
from helpers.hr_access import clean_text, departments_headed, is_admin, is_hr_manager, load_actor, norm_dept, notify, now_iso, role_of, today_uae
from helpers.hr_hiring import PROBATION_KINDS
from helpers.org import build_department_head_map
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · Onboarding"])
MAX_PROBATION_MONTHS = 6
DEFAULT_CHECKLIST = [
    ("Sign the employment contract", "hr"), ("Collect passport, visa and Emirates ID copies", "hr"), ("Open the payroll / bank details", "hr"),
    ("Issue the ID card and access", "hr"), ("Set up the workstation and e-mail", "dept_head"), ("Read the staff handbook", "employee"),
    ("Upload a passport photo", "employee"),
]
DEFAULT_INDUCTION = ["Company introduction and values", "Department role and daily duties", "Safety and security rules", "Systems and tools training", "Meet the team"]
_indexed = False
async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.hr_onboarding.create_index("employee_code", unique=True)
    await db.hr_onboarding.create_index("onboarding_id", unique=True)
    await db.hr_induction_templates.create_index("department", unique=True)
    _indexed = True
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}
def _hr(u: dict) -> bool:
    return is_admin(u) or is_hr_manager(u)
async def _hr_only(request: Request) -> dict:
    u = await load_actor(request)
    if not _hr(u):
        _bad("Only the HR Manager can do this.", 403)
    await _ensure()
    return u
async def _rec(code: str) -> dict:
    r = await db.hr_onboarding.find_one({"employee_code": code.upper()}, {"_id": 0})
    if not r:
        _bad("No onboarding file for this employee.", 404)
    return r
def _is_self(u: dict, r: dict) -> bool:
    return bool(r.get("user_id")) and r["user_id"] == u["employee_id"]
async def _is_head_of(u: dict, r: dict) -> bool:
    return norm_dept(r.get("department")) in await departments_headed(u)
async def _can_verify(u: dict, r: dict) -> bool:
    """The Department Head verifies. Nobody verifies themselves. A head's own induction is verified by the MD or Admin."""
    if _is_self(u, r):
        return False
    if await _is_head_of(u, r):
        return True
    head = (await build_department_head_map()).get(norm_dept(r.get("department")))
    return bool(head) and head == r.get("user_id") and role_of(u) in ("md", "superadmin")
async def _can_view(u: dict, r: dict) -> bool:
    return _hr(u) or _is_self(u, r) or await _is_head_of(u, r) or await _can_verify(u, r)
def _passed(item: dict) -> Optional[bool]:
    if item.get("marks") is None:
        return None
    return item["marks"] >= item["pass_mark"]
def _view(r: dict, u: dict) -> dict:
    out = {k: v for k, v in r.items() if k != "_id"}
    out["lnd"] = [{**x, "passed": _passed(x)} for x in r.get("lnd", [])]
    out["can_hr"] = _hr(u)
    if not _hr(u):
        out.pop("history", None)
    return out
async def _recipients(r: dict, *, hr=True, head=False, employee=False) -> list:
    ids = []
    if hr:
        from helpers.hr_access import users_with
        ids += [x["employee_id"] for x in await users_with(role="hr")]
    if head:
        h = (await build_department_head_map()).get(norm_dept(r.get("department")))
        if h:
            ids.append(h)
    if employee and r.get("user_id"):
        ids.append(r["user_id"])
    return [i for i in dict.fromkeys(ids) if i]
async def _tell(r: dict, u: dict, title: str, msg: str, **who):
    ids = [i for i in await _recipients(r, **who) if i != u["employee_id"]]
    if ids:
        await notify(ids, title, msg, ref_type="hr_onboarding", ref_id=r["employee_code"], path=f"/hr/onboarding/{r['employee_code']}")
def _item(title: str, owner: str) -> dict:
    return {"id": uuid.uuid4().hex[:8], "title": title, "owner": owner, "done": False, "done_by": None, "done_at": None, "note": ""}
async def _template(dept: str) -> list:
    t = await db.hr_induction_templates.find_one({"department": norm_dept(dept)}, {"_id": 0})
    return (t or {}).get("topics") or DEFAULT_INDUCTION
def _probation_end(start: str, months: int) -> str:
    d = date.fromisoformat(start)
    m = d.month - 1 + months
    y, mo = d.year + m // 12, m % 12 + 1
    day = min(d.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1])
    return date(y, mo, day).isoformat()
# --------------------------------------------------------------------------- start, list, read
@router.post("/onboarding/{code}/start")
async def start(code: str, request: Request):
    u = await _hr_only(request)
    e = await db.hr_employees.find_one({"employee_code": code.upper()}, {"_id": 0})
    if not e:
        _bad("Employee not found.", 404)
    if e.get("status") != "active":
        _bad("This employee has left.", 409)
    if await db.hr_onboarding.find_one({"employee_code": e["employee_code"]}, {"_id": 1}):
        _bad("Onboarding has already started for this employee.", 409)
    start_day = (e.get("joining_date") or today_uae().isoformat())[:10]
    topics = await _template(e.get("department") or "")
    r = {"onboarding_id": uuid.uuid4().hex, "employee_code": e["employee_code"], "name": e.get("full_name"), "kind": e.get("kind"), "department": norm_dept(e.get("department")),
         "user_id": e.get("user_id"), "joining_date": start_day, "status": "in_progress", "created_at": now_iso(),
         "checklist": [_item(t, o) for t, o in DEFAULT_CHECKLIST],
         "probation": None if (e.get("kind") or "employee") not in PROBATION_KINDS else {"months": MAX_PROBATION_MONTHS, "start": start_day, "end": _probation_end(start_day, MAX_PROBATION_MONTHS), "status": "running", "decisions": []},
         "induction": {"status": "pending", "items": [{"id": uuid.uuid4().hex[:8], "title": t, "verified": False, "verified_by": None, "verified_at": None, "note": ""} for t in topics],
                       "submitted_at": None, "decided_by": None, "decided_at": None, "note": ""},
         "lnd": [], "history": [_hist(u, "started")]}
    await db.hr_onboarding.insert_one(dict(r))
    await _tell(r, u, "Onboarding started", f"{r['name']} ({r['employee_code']}) joins {r['department']}. Please verify the induction topics.", hr=False, head=True, employee=True)
    return _view(r, u)
@router.get("/onboarding")
async def list_onboarding(request: Request, status: Optional[str] = None, department: Optional[str] = None):
    u = await load_actor(request)
    await _ensure()
    q: dict = {}
    if not _hr(u):
        heads = await departments_headed(u)
        if not heads:
            _bad("Only the HR Manager or a Department Head can see this.", 403)
        q["department"] = {"$in": heads}
    elif department:
        q["department"] = norm_dept(department)
    if status:
        q["status"] = status
    rows = await db.hr_onboarding.find(q, {"_id": 0, "history": 0}).sort("created_at", -1).to_list(500)
    out = []
    for r in rows:
        ind = r["induction"]
        out.append({"employee_code": r["employee_code"], "name": r["name"], "department": r["department"], "kind": r["kind"], "status": r["status"], "joining_date": r["joining_date"],
                    "checklist_done": sum(1 for c in r["checklist"] if c["done"]), "checklist_total": len(r["checklist"]), "induction_status": ind["status"],
                    "induction_verified": sum(1 for i in ind["items"] if i["verified"]), "induction_total": len(ind["items"]),
                    "probation_status": (r.get("probation") or {}).get("status"), "probation_end": (r.get("probation") or {}).get("end")})
    return out
@router.get("/my/onboarding")
async def my_onboarding(request: Request):
    u = await load_actor(request)
    await _ensure()
    r = await db.hr_onboarding.find_one({"user_id": u["employee_id"]}, {"_id": 0})
    return _view(r, u) if r else None
@router.get("/onboarding/templates")
async def templates(request: Request):
    await _hr_only(request)
    rows = await db.hr_induction_templates.find({}, {"_id": 0}).to_list(200)
    return {"default": DEFAULT_INDUCTION, "departments": rows}
class TemplateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    topics: List[str]
@router.put("/onboarding/templates/{dept}")
async def save_template(dept: str, body: TemplateIn, request: Request):
    u = await _hr_only(request)
    d = norm_dept(dept)
    if not await db.masters.find_one({"master_type": "department", "value": d}, {"_id": 1}):
        _bad("Choose a department from the list.")
    topics = [clean_text(t, 200) for t in body.topics if clean_text(t, 200)]
    if not topics or len(topics) > 30:
        _bad("Enter between 1 and 30 topics.")
    await db.hr_induction_templates.update_one({"department": d}, {"$set": {"department": d, "topics": topics, "updated_by": u["employee_id"], "updated_at": now_iso()}}, upsert=True)
    return {"department": d, "topics": topics}
@router.get("/onboarding/{code}")
async def get_onboarding(code: str, request: Request):
    u = await load_actor(request)
    await _ensure()
    r = await _rec(code)
    if not await _can_view(u, r):
        _bad("Onboarding not found.", 404)
    v = _view(r, u)
    v["can_verify"] = await _can_verify(u, r)
    v["is_self"] = _is_self(u, r)
    from routes.hr_assets import held_by
    v["assets"] = await held_by(r["employee_code"])
    return v
# --------------------------------------------------------------------------- checklist
class TickIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    done: bool = True
    note: Optional[str] = None
class ItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    owner: str = "hr"
@router.post("/onboarding/{code}/checklist")
async def add_task(code: str, body: ItemIn, request: Request):
    u = await _hr_only(request)
    r = await _rec(code)
    title = clean_text(body.title, 200)
    if not title:
        _bad("Enter the task.")
    if body.owner not in ("hr", "employee", "dept_head"):
        _bad("Choose who does the task.")
    if len(r["checklist"]) >= 40:
        _bad("Too many tasks.")
    it = _item(title, body.owner)
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"]}, {"$push": {"checklist": it, "history": _hist(u, "task added", title)}})
    return it
@router.post("/onboarding/{code}/checklist/{iid}")
async def tick(code: str, iid: str, body: TickIn, request: Request):
    u = await load_actor(request)
    await _ensure()
    r = await _rec(code)
    if not await _can_view(u, r):
        _bad("Onboarding not found.", 404)
    it = next((c for c in r["checklist"] if c["id"] == iid), None)
    if not it:
        _bad("Task not found.", 404)
    allowed = _hr(u) or (it["owner"] == "employee" and _is_self(u, r)) or (it["owner"] == "dept_head" and await _can_verify(u, r))
    if not allowed:
        _bad("This task is not yours to tick.", 403)
    if r["status"] == "completed":
        _bad("Onboarding is complete.", 409)
    upd = {"checklist.$.done": body.done, "checklist.$.done_by": u["employee_id"] if body.done else None, "checklist.$.done_at": now_iso() if body.done else None,
           "checklist.$.note": clean_text(body.note, 500)}
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"], "checklist.id": iid}, {"$set": upd, "$push": {"history": _hist(u, "task done" if body.done else "task reopened", it["title"])}})
    return await get_onboarding(code, request)
# --------------------------------------------------------------------------- induction
class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verified: bool = True
    note: Optional[str] = None
@router.post("/onboarding/{code}/induction/{iid}/verify")
async def verify(code: str, iid: str, body: VerifyIn, request: Request):
    u = await load_actor(request)
    await _ensure()
    r = await _rec(code)
    if not await _can_view(u, r):
        _bad("Onboarding not found.", 404)
    if not await _can_verify(u, r):
        _bad("Only the Department Head verifies the induction, and nobody verifies their own.", 403)
    if r["induction"]["status"] not in ("pending", "returned"):
        _bad("The induction is already submitted.", 409)
    if not any(i["id"] == iid for i in r["induction"]["items"]):
        _bad("Topic not found.", 404)
    ok = body.verified
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"], "induction.items.id": iid}, {"$set": {
        "induction.items.$.verified": ok, "induction.items.$.verified_by": u["employee_id"] if ok else None, "induction.items.$.verified_at": now_iso() if ok else None,
        "induction.items.$.note": clean_text(body.note, 500)}, "$push": {"history": _hist(u, "topic verified" if ok else "topic unverified", iid)}})
    return await get_onboarding(code, request)
@router.post("/onboarding/{code}/induction/submit")
async def submit_induction(code: str, request: Request):
    u = await load_actor(request)
    await _ensure()
    r = await _rec(code)
    if not await _can_view(u, r):
        _bad("Onboarding not found.", 404)
    if not await _can_verify(u, r):
        _bad("Only the Department Head can submit the induction.", 403)
    if r["induction"]["status"] not in ("pending", "returned"):
        _bad("The induction is already submitted.", 409)
    left = [i["title"] for i in r["induction"]["items"] if not i["verified"]]
    if left:
        _bad(f"Verify every topic first. Still open: {', '.join(left)}.", 409)
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"]}, {"$set": {"induction.status": "submitted", "induction.submitted_at": now_iso(), "induction.submitted_by": u["employee_id"]},
                                                                             "$push": {"history": _hist(u, "induction submitted")}})
    await _tell(r, u, "Induction waiting for approval", f"{u.get('name')} verified the induction of {r['name']} ({r['employee_code']}).")
    return await get_onboarding(code, request)
class DecideIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    approve: bool
    note: Optional[str] = None
@router.post("/onboarding/{code}/induction/decide")
async def decide_induction(code: str, body: DecideIn, request: Request):
    u = await _hr_only(request)
    r = await _rec(code)
    if r["induction"]["status"] != "submitted":
        _bad("The induction has not been submitted.", 409)
    note = clean_text(body.note, 1000)
    if not body.approve and not note:
        _bad("Write why the induction is returned.")
    upd = {"induction.status": "approved" if body.approve else "returned", "induction.decided_by": u["employee_id"], "induction.decided_at": now_iso(), "induction.note": note}
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"]}, {"$set": upd, "$push": {"history": _hist(u, "induction approved" if body.approve else "induction returned", note)}})
    await _tell(r, u, "Induction " + ("approved" if body.approve else "returned"), f"HR {'approved' if body.approve else 'returned'} the induction of {r['name']}. {note}", hr=False, head=True, employee=body.approve)
    return await get_onboarding(code, request)
# --------------------------------------------------------------------------- L&D
class LndIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    topic: str
    due_date: Optional[str] = None
    pass_mark: int = 50
class MarksIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    marks: int
    note: Optional[str] = None
@router.post("/onboarding/{code}/lnd")
async def refer_lnd(code: str, body: LndIn, request: Request):
    u = await _hr_only(request)
    r = await _rec(code)
    topic = clean_text(body.topic, 200)
    if not topic:
        _bad("Enter the course.")
    if not 1 <= body.pass_mark <= 100:
        _bad("The pass mark must be between 1 and 100.")
    due = None
    if body.due_date:
        try:
            due = date.fromisoformat(body.due_date[:10]).isoformat()
        except ValueError:
            _bad("Enter the due date as YYYY-MM-DD.")
    it = {"id": uuid.uuid4().hex[:8], "topic": topic, "due_date": due, "pass_mark": body.pass_mark, "marks": None, "referred_by": u["employee_id"], "referred_at": now_iso(), "recorded_by": None, "recorded_at": None, "note": ""}
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"]}, {"$push": {"lnd": it, "history": _hist(u, "L&D referral", topic)}})
    await _tell(r, u, "Course assigned", f"You are referred to: {topic}.", hr=False, employee=True)
    return await get_onboarding(code, request)
@router.post("/onboarding/{code}/lnd/{lid}/marks")
async def record_marks(code: str, lid: str, body: MarksIn, request: Request):
    u = await _hr_only(request)
    r = await _rec(code)
    if not any(x["id"] == lid for x in r["lnd"]):
        _bad("Course not found.", 404)
    if not 0 <= body.marks <= 100:
        _bad("Marks must be between 0 and 100.")
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"], "lnd.id": lid}, {"$set": {"lnd.$.marks": body.marks, "lnd.$.recorded_by": u["employee_id"], "lnd.$.recorded_at": now_iso(), "lnd.$.note": clean_text(body.note, 500)},
                                                                                           "$push": {"history": _hist(u, "L&D marks", f"{lid}: {body.marks}")}})
    return await get_onboarding(code, request)
# --------------------------------------------------------------------------- probation
class ProbationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    outcome: str                      # confirm | extend | end
    months: Optional[int] = None      # extend: extra months
    note: Optional[str] = None
@router.post("/onboarding/{code}/probation/decide")
async def decide_probation(code: str, body: ProbationIn, request: Request):
    u = await _hr_only(request)
    r = await _rec(code)
    p = r.get("probation")
    if not p:
        _bad("This category has no probation (only permanent and part-time staff serve one).", 409)
    if p["status"] not in ("running", "extended"):
        _bad("The probation is already closed.", 409)
    note = clean_text(body.note, 1000)
    if body.outcome not in ("confirm", "extend", "end"):
        _bad("Choose confirm, extend or end.")
    if body.outcome in ("extend", "end") and not note:
        _bad("Write the reason.")
    set_: dict = {}
    if body.outcome == "confirm":
        if r["induction"]["status"] != "approved":
            _bad("Confirm only after HR has approved the induction.", 409)
        open_ = [x["topic"] for x in r["lnd"] if _passed(x) is not True]
        if open_:
            _bad(f"Every L&D course must be passed first. Not passed: {', '.join(open_)}.", 409)
        set_ = {"probation.status": "confirmed", "status": "completed"}
    elif body.outcome == "extend":
        extra = body.months or 0
        total = p["months"] + extra
        if extra < 1 or total > MAX_PROBATION_MONTHS:
            _bad(f"Probation can be {MAX_PROBATION_MONTHS} months at most in total. Use a shorter extension, or confirm or end it.", 409)
        set_ = {"probation.status": "extended", "probation.months": total, "probation.end": _probation_end(p["start"], total)}
    else:
        set_ = {"probation.status": "ended", "status": "completed"}
    dec = {"outcome": body.outcome, "by": u["employee_id"], "at": now_iso(), "note": note}
    await db.hr_onboarding.update_one({"employee_code": r["employee_code"]}, {"$set": set_, "$push": {"probation.decisions": dec, "history": _hist(u, f"probation {body.outcome}", note)}})
    await db.hr_employees.update_one({"employee_code": r["employee_code"]}, {"$set": {"probation_status": set_.get("probation.status")}})
    await _tell(r, u, "Probation " + body.outcome, f"Probation of {r['name']}: {body.outcome}. {note}", hr=False, head=True, employee=True)
    return await get_onboarding(code, request)
