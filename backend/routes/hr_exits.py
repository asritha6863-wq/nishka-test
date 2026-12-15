r"""HR step 9 (only the parts the app did not have): exits with a clearance checklist, and interns (end the internship / convert to employee).
Attendance, leave, payroll and performance already exist in the app and are not touched here.
Exit        resignation (the employee), or HR records a termination / end of contract / end of internship.
            requested -> approved (HR sets the last working day) -> cleared -> completed. Rejected and withdrawn are final.
Clearance   assets (checked by the system: nothing may be held), handover (Department Head), finance dues (Finance Director or Admin), HR papers (HR).
            Nobody signs their own clearance.
Completed   HR completes it. That marks the person as left with the same rules as the register (post ended, login switched off).
Convert     an active intern becomes an employee with a new EMP code. The INT record is kept as "converted".
Everything is checked here on the server."""
import logging
from datetime import date, timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from pymongo import ReturnDocument
from database import db
from helpers.hr_access import clean_text, departments_headed, has_cap, is_admin, is_hr_manager, load_actor, norm_dept, notify, now_iso, role_of, today_uae, users_with
from helpers.org import build_department_head_map
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · Exits and interns"])
TYPES = ("resignation", "termination", "contract_end", "internship_end", "other")
NOTICE_DAYS = 30
ITEMS = (("handover", "Work handed over (Department Head)"), ("finance", "Dues and advances settled (Finance)"), ("hr", "HR papers and exit interview (HR)"))
_indexed = False
async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.hr_exits.create_index("exit_id", unique=True)
    await db.hr_exits.create_index([("employee_code", 1), ("status", 1)])
    _indexed = True
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}
def _hr(u: dict) -> bool:
    return is_admin(u) or is_hr_manager(u)
def _day(s: Optional[str], label: str) -> str:
    try:
        return date.fromisoformat((s or "")[:10]).isoformat()
    except ValueError:
        _bad(f"Enter {label} as YYYY-MM-DD.")
def _self(u: dict, x: dict) -> bool:
    return bool(x.get("user_id")) and x["user_id"] == u["employee_id"]
async def _can_sign(u: dict, x: dict, item: str) -> bool:
    if _self(u, x):
        return False
    if item == "hr":
        return _hr(u)
    if item == "finance":
        return is_admin(u) or has_cap(u, "finance_director")
    if item == "handover":
        if norm_dept(x.get("department")) in await departments_headed(u):
            return True
        head = (await build_department_head_map()).get(norm_dept(x.get("department")))
        return bool(head) and head == x.get("user_id") and role_of(u) in ("md", "superadmin")
    return False
async def _can_view(u: dict, x: dict) -> bool:
    if _hr(u) or _self(u, x) or has_cap(u, "finance_director"):
        return True
    return norm_dept(x.get("department")) in await departments_headed(u)
async def _load(exit_id: str, u: dict) -> dict:
    await _ensure()
    x = await db.hr_exits.find_one({"exit_id": exit_id.strip().upper()}, {"_id": 0})
    if not x or not await _can_view(u, x):
        _bad("Exit not found.", 404)
    return x
async def _view(x: dict, u: dict) -> dict:
    from routes.hr_assets import held_by
    out = dict(x)
    out["assets_held"] = await held_by(x["employee_code"]) if x["status"] != "completed" else []
    out["can_sign"] = {k: await _can_sign(u, x, k) for k, _ in ITEMS}
    out["is_hr"] = _hr(u)
    out["is_self"] = _self(u, x)
    if not _hr(u):
        out.pop("history", None)
    return out
async def _hr_ids() -> list:
    return [h["employee_id"] for h in await users_with(role="hr")]
async def _tell(x: dict, u: dict, title: str, msg: str, *, hr=False, employee=False, head=False):
    ids = []
    if hr:
        ids += await _hr_ids()
    if employee and x.get("user_id"):
        ids.append(x["user_id"])
    if head:
        h = (await build_department_head_map()).get(norm_dept(x.get("department")))
        if h:
            ids.append(h)
    ids = [i for i in dict.fromkeys(ids) if i and i != u["employee_id"]]
    if ids:
        await notify(ids, title, msg, ref_type="hr_exit", ref_id=x["exit_id"], path=f"/hr/exits/{x['exit_id']}")
class ExitIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: str = "resignation"
    last_day: str
    reason: str
    employee_code: Optional[str] = None             # HR only; an employee always raises their own
async def _next_id() -> str:
    row = await db.hr_counters.find_one_and_update({"_id": "exit"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return f"EXIT-{row['seq']:04d}"
@router.post("/exits")
async def raise_exit(body: ExitIn, request: Request):
    u = await load_actor(request)
    await _ensure()
    if body.type not in TYPES:
        _bad("Choose the type.")
    if body.employee_code and body.employee_code.strip():
        if not _hr(u):
            _bad("Only the HR Manager can raise an exit for somebody else.", 403)
        e = await db.hr_employees.find_one({"employee_code": body.employee_code.strip().upper()}, {"_id": 0})
    else:
        if body.type != "resignation":
            _bad("Only HR can raise this type. You can raise a resignation.", 403)
        e = await db.hr_employees.find_one({"user_id": u["employee_id"], "status": "active"}, {"_id": 0})
        if not e:
            _bad("You are not in the employee register. Ask HR.", 404)
    if not e:
        _bad("Employee not found.", 404)
    if e.get("status") != "active":
        _bad("This person has already left.", 409)
    if body.type == "internship_end" and e.get("kind") != "intern":
        _bad("Only an intern can have an end of internship.")
    if await db.hr_exits.find_one({"employee_code": e["employee_code"], "status": {"$in": ["requested", "approved"]}}, {"_id": 1}):
        _bad("There is already an open exit for this person.", 409)
    last = _day(body.last_day, "the last working day")
    reason = clean_text(body.reason, 1000)
    if len(reason) < 3:
        _bad("Write a short reason.")
    if date.fromisoformat(last) < today_uae():
        _bad("The last working day cannot be in the past.")
    if body.type == "resignation" and not _hr(u) and date.fromisoformat(last) < today_uae() + timedelta(days=NOTICE_DAYS):
        _bad(f"The notice period is {NOTICE_DAYS} days. Choose a last day on or after {(today_uae() + timedelta(days=NOTICE_DAYS)).isoformat()}, or ask HR.")
    x = {"exit_id": await _next_id(), "employee_code": e["employee_code"], "name": e.get("full_name"), "kind": e.get("kind"), "department": norm_dept(e.get("department")), "user_id": e.get("user_id"),
         "type": body.type, "requested_last_day": last, "last_day": last, "reason": reason, "status": "requested", "raised_by": u["employee_id"], "created_at": now_iso(),
         "clearance": {k: {"label": lbl, "done": False, "by": None, "by_name": None, "at": None, "note": ""} for k, lbl in ITEMS}, "decision_note": "", "history": [_hist(u, "raised", reason)]}
    await db.hr_exits.insert_one(dict(x))
    await _tell(x, u, "Exit raised", f"{x['exit_id']}: {x['name']} ({x['type'].replace('_', ' ')}). Please review.", hr=True)
    return await _view(x, u)
@router.get("/exits")
async def list_exits(request: Request, status: Optional[str] = None):
    u = await load_actor(request)
    await _ensure()
    flt: dict = {"status": status} if status else {}
    rows = await db.hr_exits.find(flt, {"_id": 0, "history": 0, "reason": 0}).sort("created_at", -1).to_list(500)
    if not _hr(u):
        heads = await departments_headed(u)
        rows = [r for r in rows if r["user_id"] == u["employee_id"] or r["department"] in heads or has_cap(u, "finance_director")]
    return rows
@router.get("/exits/{exit_id}")
async def get_exit(exit_id: str, request: Request):
    u = await load_actor(request)
    return await _view(await _load(exit_id, u), u)
class DecideIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    approve: bool
    last_day: Optional[str] = None
    note: Optional[str] = None
@router.post("/exits/{exit_id}/decide")
async def decide(exit_id: str, body: DecideIn, request: Request):
    u = await load_actor(request)
    x = await _load(exit_id, u)
    if not _hr(u) or _self(u, x):
        _bad("Only the HR Manager can decide, and not on their own exit.", 403)
    if x["status"] != "requested":
        _bad("This exit has already been decided.", 409)
    note = clean_text(body.note, 1000)
    if not body.approve:
        if not note:
            _bad("Write why it is rejected.")
        await db.hr_exits.update_one({"exit_id": x["exit_id"], "status": "requested"}, {"$set": {"status": "rejected", "decision_note": note, "decided_by": u["employee_id"], "decided_at": now_iso()}, "$push": {"history": _hist(u, "rejected", note)}})
    else:
        last = _day(body.last_day, "the last working day") if body.last_day else x["requested_last_day"]
        if date.fromisoformat(last) < today_uae():
            _bad("The last working day cannot be in the past.")
        if x["type"] == "resignation" and date.fromisoformat(last) < today_uae() + timedelta(days=NOTICE_DAYS) and not note:
            _bad(f"This is shorter than the {NOTICE_DAYS}-day notice period. Write why it is accepted.")
        await db.hr_exits.update_one({"exit_id": x["exit_id"], "status": "requested"}, {"$set": {"status": "approved", "last_day": last, "decision_note": note, "decided_by": u["employee_id"], "decided_at": now_iso()}, "$push": {"history": _hist(u, "approved", f"{last} {note}")}})
    x = await db.hr_exits.find_one({"exit_id": x["exit_id"]}, {"_id": 0})
    await _tell(x, u, "Exit " + x["status"], f"{x['exit_id']} is {x['status']}.", employee=True, head=body.approve)
    return await _view(x, u)
class SignIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    done: bool = True
    note: Optional[str] = None
@router.post("/exits/{exit_id}/clear/{item}")
async def sign(exit_id: str, item: str, body: SignIn, request: Request):
    u = await load_actor(request)
    x = await _load(exit_id, u)
    if item not in x["clearance"]:
        _bad("Clearance item not found.", 404)
    if not await _can_sign(u, x, item):
        _bad("This clearance item is not yours to sign, and nobody signs their own.", 403)
    if x["status"] != "approved":
        _bad("Clearance starts once HR approves the exit.", 409)
    upd = {f"clearance.{item}.done": body.done, f"clearance.{item}.by": u["employee_id"] if body.done else None, f"clearance.{item}.by_name": u.get("name") if body.done else None,
           f"clearance.{item}.at": now_iso() if body.done else None, f"clearance.{item}.note": clean_text(body.note, 500)}
    await db.hr_exits.update_one({"exit_id": x["exit_id"], "status": "approved"}, {"$set": upd, "$push": {"history": _hist(u, f"{item} {'signed' if body.done else 'reopened'}", body.note or "")}})
    return await _view(await db.hr_exits.find_one({"exit_id": x["exit_id"]}, {"_id": 0}), u)
@router.post("/exits/{exit_id}/withdraw")
async def withdraw(exit_id: str, request: Request):
    u = await load_actor(request)
    x = await _load(exit_id, u)
    if not _self(u, x) and not _hr(u):
        _bad("Only the person or HR can withdraw it.", 403)
    if x["status"] not in ("requested", "approved"):
        _bad("This exit can no longer be withdrawn.", 409)
    await db.hr_exits.update_one({"exit_id": x["exit_id"], "status": x["status"]}, {"$set": {"status": "withdrawn"}, "$push": {"history": _hist(u, "withdrawn")}})
    await _tell(x, u, "Exit withdrawn", f"{x['exit_id']} was withdrawn.", hr=True, employee=True)
    return await _view(await db.hr_exits.find_one({"exit_id": x["exit_id"]}, {"_id": 0}), u)
@router.post("/exits/{exit_id}/complete")
async def complete(exit_id: str, request: Request):
    u = await load_actor(request)
    x = await _load(exit_id, u)
    if not _hr(u) or _self(u, x):
        _bad("Only the HR Manager completes an exit, and not their own.", 403)
    if x["status"] != "approved":
        _bad("The exit must be approved first.", 409)
    open_ = [v["label"] for v in x["clearance"].values() if not v["done"]]
    if open_:
        _bad(f"Clearance is not finished: {'; '.join(open_)}.", 409)
    from routes.hr_assets import held_by
    held = await held_by(x["employee_code"])
    if held:
        _bad(f"Assets are still with this person: {', '.join(a['tag'] for a in held)}. Record their return first.", 409)
    from routes.hr_people import LeaveIn, mark_left
    await mark_left(x["employee_code"], LeaveIn(left_date=x["last_day"], reason=f"{x['type'].replace('_', ' ')}: {x['reason']}"[:500]), request)
    await db.hr_exits.update_one({"exit_id": x["exit_id"], "status": "approved"}, {"$set": {"status": "completed", "completed_at": now_iso(), "completed_by": u["employee_id"]}, "$push": {"history": _hist(u, "completed")}})
    await db.hr_onboarding.update_one({"employee_code": x["employee_code"], "status": "in_progress"}, {"$set": {"status": "completed"}})
    return await _view(await db.hr_exits.find_one({"exit_id": x["exit_id"]}, {"_id": 0}), u)
# --------------------------------------------------------------------------- interns
class ConvertIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    joining_date: str
    designation: Optional[str] = None
    note: Optional[str] = None
@router.post("/employees/{code}/convert")
async def convert(code: str, body: ConvertIn, request: Request):
    u = await load_actor(request)
    if not _hr(u):
        _bad("Only the HR Manager can do this.", 403)
    await _ensure()
    e = await db.hr_employees.find_one({"employee_code": code.strip().upper()}, {"_id": 0})
    if not e:
        _bad("Employee not found.", 404)
    if e.get("kind") != "intern" or e.get("status") != "active":
        _bad("Only an active intern can become an employee.", 409)
    if await db.hr_exits.find_one({"employee_code": e["employee_code"], "status": {"$in": ["requested", "approved"]}}, {"_id": 1}):
        _bad("Finish or withdraw the open exit first.", 409)
    join = _day(body.joining_date, "the joining date")
    from helpers.hr_hiring import next_employee_code
    new_code = await next_employee_code("employee")
    new = {k: v for k, v in e.items() if k not in ("history", "status", "kind", "employee_code", "post_id", "left_date", "left_reason", "probation_status")
           and not (k in ("user_id", "source_candidate_id") and v is None)}   # null would collide on the sparse unique index
    new.update({"employee_code": new_code, "kind": "employee", "status": "active", "joining_date": join, "post_id": None, "converted_from": e["employee_code"], "created_at": now_iso(), "created_by": u["employee_id"],
                "designation": clean_text(body.designation, 120) or e.get("designation"), "history": [_hist(u, "converted from intern", f"{e['employee_code']} {clean_text(body.note, 300)}")]})
    # unique fields move to the new record first, so the same login or candidate is never on two rows
    await db.hr_employees.update_one({"employee_code": e["employee_code"], "status": "active"}, {"$set": {"status": "converted", "converted_to": new_code, "updated_at": now_iso()},
                                      "$unset": {"user_id": "", "source_candidate_id": ""}, "$push": {"history": _hist(u, "converted to employee", new_code)}})
    await db.hr_employees.insert_one(dict(new))
    if e.get("user_id"):
        upd = {"hr_employee_code": new_code}
        if new.get("designation"):
            upd["designation"] = new["designation"]
        await db.users.update_one({"employee_id": e["user_id"]}, {"$set": upd})
    await db.hr_assets.update_many({"holder_code": e["employee_code"], "status": "issued"}, {"$set": {"holder_code": new_code}})
    await db.hr_post_assignments.update_many({"employee_code": e["employee_code"], "status": {"$in": ["pending", "active"]}}, {"$set": {"status": "ended", "ended_at": now_iso(), "ended_note": "Became an employee"}})
    new.pop("history", None)
    return new
