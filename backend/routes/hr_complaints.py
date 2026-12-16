r"""HR step 7: complaints.
Who can see a complaint: the person who raised it, the HR Manager(s) and the Admin. Nobody else, not even the Department Head, the MD or the Chairman.
If the complaint names an HR Manager as the person complained about, that HR Manager does not see it (the other HR Managers and the Admin do).
Flow     open -> in_review -> resolved / closed. The complainant can reopen a resolved complaint once. Closed is final.
Thread   the complainant and HR write messages on the complaint. Nothing is deleted or edited.
Notifications never contain the text of the complaint, only that something needs attention.
Everything is checked here on the server."""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from pymongo import ReturnDocument
from database import db
from helpers.hr_access import clean_text, is_admin, is_hr_manager, load_actor, notify, now_iso, users_with
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · Complaints"])
CATEGORIES = ("workplace", "harassment", "pay", "safety", "manager", "colleague", "other")
MAX_OPEN_PER_PERSON = 10
_indexed = False
async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.hr_complaints.create_index("code", unique=True)
    await db.hr_complaints.create_index([("raised_by", 1), ("status", 1)])
    _indexed = True
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}
def _handler(u: dict, c: dict) -> bool:
    """HR Manager or Admin, except an HR Manager the complaint is about."""
    if is_admin(u):
        return True
    return is_hr_manager(u) and u["employee_id"] != c.get("against_id")
def _mine(u: dict, c: dict) -> bool:
    return c.get("raised_by") == u["employee_id"]
async def _next_code() -> str:
    row = await db.hr_counters.find_one_and_update({"_id": "complaint"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return f"CMP-{row['seq']:04d}"
async def _load(code: str, u: dict) -> dict:
    """404 (not 403) for anybody who may not see it, so the existence of a complaint is not revealed."""
    await _ensure()
    c = await db.hr_complaints.find_one({"code": code.strip().upper()}, {"_id": 0})
    if not c or not (_mine(u, c) or _handler(u, c)):
        _bad("Complaint not found.", 404)
    return c
def _view(c: dict, u: dict) -> dict:
    out = dict(c)
    out["is_handler"] = _handler(u, c)
    out["is_mine"] = _mine(u, c)
    if not out["is_handler"]:
        out.pop("history", None)
        out.pop("against_id", None)
    return out
async def _tell_handlers(c: dict, title: str, msg: str, skip: Optional[str] = None):
    ids = [x["employee_id"] for x in await users_with(role="hr") if x["employee_id"] not in (c.get("against_id"), skip)]
    if ids:
        await notify(ids, title, msg, ref_type="hr_complaint", ref_id=c["code"], path=f"/hr/complaints/{c['code']}")
class ComplaintIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    category: str
    subject: str
    details: str
    against_id: Optional[str] = None
@router.get("/complaints/meta")
async def meta(request: Request):
    await load_actor(request)
    return {"categories": CATEGORIES}
@router.post("/complaints")
async def raise_complaint(body: ComplaintIn, request: Request):
    u = await load_actor(request)
    await _ensure()
    if body.category not in CATEGORIES:
        _bad("Choose the category.")
    subject, details = clean_text(body.subject, 150), clean_text(body.details, 5000)
    if len(subject) < 3:
        _bad("Write a short subject.")
    if len(details) < 10:
        _bad("Describe what happened.")
    against = (body.against_id or "").strip() or None
    if against and not await db.users.find_one({"employee_id": against}, {"_id": 1}):
        _bad("The person you named was not found. Check the ID or leave it empty.")
    if await db.hr_complaints.count_documents({"raised_by": u["employee_id"], "status": {"$in": ["open", "in_review"]}}) >= MAX_OPEN_PER_PERSON:
        _bad("You have too many open complaints. Wait until some are resolved.", 429)
    c = {"code": await _next_code(), "raised_by": u["employee_id"], "raised_by_name": u.get("name"), "category": body.category, "subject": subject, "details": details,
         "against_id": against, "status": "open", "reopened": False, "created_at": now_iso(), "updated_at": now_iso(), "messages": [],
         "history": [_hist(u, "raised")]}
    await db.hr_complaints.insert_one(dict(c))
    await _tell_handlers(c, "New complaint", f"A complaint {c['code']} was raised. Open it to read.", skip=u["employee_id"])
    return _view(c, u)
@router.get("/my/complaints")
async def my_complaints(request: Request):
    u = await load_actor(request)
    await _ensure()
    rows = await db.hr_complaints.find({"raised_by": u["employee_id"]}, {"_id": 0, "history": 0, "against_id": 0, "details": 0, "messages": 0}).sort("created_at", -1).to_list(200)
    return rows
@router.get("/complaints")
async def list_complaints(request: Request, status: Optional[str] = None):
    u = await load_actor(request)
    await _ensure()
    if not (is_admin(u) or is_hr_manager(u)):
        _bad("Only the HR Manager can see all complaints.", 403)
    flt: dict = {"status": status} if status else {}
    rows = await db.hr_complaints.find(flt, {"_id": 0, "history": 0, "details": 0, "messages": 0}).sort("created_at", -1).to_list(500)
    return [r for r in rows if _handler(u, r)]
@router.get("/complaints/{code}")
async def get_complaint(code: str, request: Request):
    u = await load_actor(request)
    return _view(await _load(code, u), u)
class MessageIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
@router.post("/complaints/{code}/messages")
async def add_message(code: str, body: MessageIn, request: Request):
    u = await load_actor(request)
    c = await _load(code, u)
    text = clean_text(body.text, 3000)
    if not text:
        _bad("Write a message.")
    if c["status"] == "closed":
        _bad("This complaint is closed.", 409)
    if c["status"] == "resolved" and _mine(u, c) and not _handler(u, c):
        _bad("This complaint is resolved. Reopen it to write again.", 409)
    msg = {"by": u["employee_id"], "by_name": u.get("name"), "side": "complainant" if _mine(u, c) else "hr", "at": now_iso(), "text": text}
    await db.hr_complaints.update_one({"code": c["code"]}, {"$push": {"messages": msg}, "$set": {"updated_at": now_iso()}})
    if _mine(u, c):
        await _tell_handlers(c, "Complaint reply", f"{c['code']} has a new message.", skip=u["employee_id"])
    else:
        await notify([c["raised_by"]], "Reply to your complaint", f"HR replied to {c['code']}.", ref_type="hr_complaint", ref_id=c["code"], path=f"/hr/complaints/{c['code']}")
    return _view(await _load(code, u), u)
class StatusIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    status: str
    note: Optional[str] = None
FLOW = {"open": ("in_review", "resolved", "closed"), "in_review": ("resolved", "closed"), "resolved": ("closed",)}
@router.post("/complaints/{code}/status")
async def set_status(code: str, body: StatusIn, request: Request):
    u = await load_actor(request)
    c = await _load(code, u)
    if not _handler(u, c):
        _bad("Only the HR Manager can change the status.", 403)
    if body.status not in FLOW.get(c["status"], ()):
        _bad(f"A {c['status'].replace('_', ' ')} complaint cannot become {body.status.replace('_', ' ')}.", 409)
    note = clean_text(body.note, 1000)
    if body.status in ("resolved", "closed") and not note:
        _bad("Write the outcome.")
    await db.hr_complaints.update_one({"code": c["code"], "status": c["status"]}, {"$set": {"status": body.status, "updated_at": now_iso(), "outcome": note or c.get("outcome")},
                                                                                  "$push": {"history": _hist(u, body.status, note)}})
    await notify([c["raised_by"]], "Your complaint was updated", f"{c['code']} is now {body.status.replace('_', ' ')}.", ref_type="hr_complaint", ref_id=c["code"], path=f"/hr/complaints/{c['code']}")
    return _view(await _load(code, u), u)
@router.post("/complaints/{code}/reopen")
async def reopen(code: str, body: MessageIn, request: Request):
    u = await load_actor(request)
    c = await _load(code, u)
    if not _mine(u, c):
        _bad("Only the person who raised it can reopen it.", 403)
    if c["status"] != "resolved":
        _bad("Only a resolved complaint can be reopened.", 409)
    if c.get("reopened"):
        _bad("This complaint was already reopened once.", 409)
    why = clean_text(body.text, 1000)
    if not why:
        _bad("Write why you reopen it.")
    await db.hr_complaints.update_one({"code": c["code"], "status": "resolved"}, {"$set": {"status": "open", "reopened": True, "updated_at": now_iso()},
                                                                                 "$push": {"history": _hist(u, "reopened", why), "messages": {"by": u["employee_id"], "by_name": u.get("name"), "side": "complainant", "at": now_iso(), "text": why}}})
    await _tell_handlers(c, "Complaint reopened", f"{c['code']} was reopened.", skip=u["employee_id"])
    return _view(await _load(code, u), u)
