r"""HR step 6: company assets (laptop, phone, SIM, ID card, uniform, keys...).
Register     hr_assets, one row per item with a unique tag. Status: in_stock, issued, lost, retired. Nothing is deleted.
Issue        HR gives an in-stock item to an active employee. The employee confirms receipt. An item is held by one person at a time.
Return       HR records the return and the condition. Unusable items are retired, the rest go back to stock.
Exit         a person who still holds assets cannot be marked as left unless HR writes why (see hr_people.mark_left).
Access       HR Manager and Admin keep the register. An employee sees only the items issued to them.
Everything is checked here on the server."""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from pymongo.errors import DuplicateKeyError
from database import db
from helpers.hr_access import clean_text, is_admin, is_hr_manager, load_actor, notify, now_iso
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · Assets"])
TYPES = ("laptop", "phone", "sim", "id_card", "uniform", "keys", "other")
CONDITIONS = ("new", "good", "fair", "damaged", "unusable")
STATUSES = ("in_stock", "issued", "lost", "retired")
_indexed = False
async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.hr_assets.create_index("tag", unique=True)
    await db.hr_assets.create_index([("holder_code", 1), ("status", 1)])
    _indexed = True
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}
async def _mgr(request: Request) -> dict:
    u = await load_actor(request)
    if not (is_admin(u) or is_hr_manager(u)):
        _bad("Only the HR Manager can do this.", 403)
    await _ensure()
    return u
async def _asset(tag: str) -> dict:
    a = await db.hr_assets.find_one({"tag": tag.strip().upper()}, {"_id": 0})
    if not a:
        _bad("Asset not found.", 404)
    return a
def _check(v: Optional[str], allowed: tuple, label: str) -> str:
    if v not in allowed:
        _bad(f"Choose the {label}.")
    return v
async def held_by(code: str) -> list:
    """Items an employee holds right now (also used by the exit rule and the onboarding file)."""
    return await db.hr_assets.find({"holder_code": code, "status": "issued"}, {"_id": 0, "history": 0}).sort("tag", 1).to_list(200)
class AssetIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: str
    name: str
    tag: str
    serial: Optional[str] = None
    condition: str = "new"
    notes: Optional[str] = None
@router.get("/assets/meta")
async def meta(request: Request):
    await _mgr(request)
    return {"types": TYPES, "conditions": CONDITIONS, "statuses": STATUSES}
@router.get("/assets")
async def list_assets(request: Request, q: Optional[str] = None, status: Optional[str] = None, type: Optional[str] = None):
    await _mgr(request)
    flt: dict = {}
    if status:
        flt["status"] = status
    if type:
        flt["type"] = type
    rows = await db.hr_assets.find(flt, {"_id": 0, "history": 0}).sort("tag", 1).to_list(1000)
    if q:
        s = q.strip().lower()
        rows = [r for r in rows if s in " ".join(str(r.get(k) or "") for k in ("tag", "name", "serial", "holder_name", "holder_code")).lower()]
    return rows
@router.get("/my/assets")
async def my_assets(request: Request):
    u = await load_actor(request)
    await _ensure()
    return await db.hr_assets.find({"holder_user_id": u["employee_id"], "status": "issued"}, {"_id": 0, "history": 0}).sort("tag", 1).to_list(200)
@router.get("/assets/{tag}")
async def get_asset(tag: str, request: Request):
    await _mgr(request)
    return await _asset(tag)
@router.post("/assets")
async def create_asset(body: AssetIn, request: Request):
    u = await _mgr(request)
    tag = clean_text(body.tag, 40).upper().replace(" ", "")
    name = clean_text(body.name, 120)
    if len(tag) < 2 or not name:
        _bad("Enter the asset tag and name.")
    doc = {"tag": tag, "type": _check(body.type, TYPES, "type"), "name": name, "serial": clean_text(body.serial, 80), "condition": _check(body.condition, CONDITIONS, "condition"),
           "notes": clean_text(body.notes, 1000), "status": "in_stock", "holder_code": None, "holder_user_id": None, "holder_name": None, "acknowledged_at": None,
           "created_at": now_iso(), "history": [_hist(u, "added")]}
    try:
        await db.hr_assets.insert_one(dict(doc))
    except DuplicateKeyError:
        _bad("An asset with this tag already exists.", 409)
    doc.pop("history")
    return doc
class AssetEdit(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = None
    serial: Optional[str] = None
    notes: Optional[str] = None
    condition: Optional[str] = None
@router.put("/assets/{tag}")
async def edit_asset(tag: str, body: AssetEdit, request: Request):
    u = await _mgr(request)
    a = await _asset(tag)
    upd: dict = {}
    if body.name is not None:
        if not clean_text(body.name, 120):
            _bad("Enter the name.")
        upd["name"] = clean_text(body.name, 120)
    if body.serial is not None:
        upd["serial"] = clean_text(body.serial, 80)
    if body.notes is not None:
        upd["notes"] = clean_text(body.notes, 1000)
    if body.condition is not None:
        upd["condition"] = _check(body.condition, CONDITIONS, "condition")
    if not upd:
        _bad("Nothing to change.")
    await db.hr_assets.update_one({"tag": a["tag"]}, {"$set": upd, "$push": {"history": _hist(u, "edited", ", ".join(upd))}})
    return await _asset(tag)
class IssueIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    employee_code: str
    note: Optional[str] = None
@router.post("/assets/{tag}/issue")
async def issue(tag: str, body: IssueIn, request: Request):
    u = await _mgr(request)
    a = await _asset(tag)
    e = await db.hr_employees.find_one({"employee_code": body.employee_code.strip().upper()}, {"_id": 0})
    if not e:
        _bad("Employee not found.", 404)
    if e.get("status") != "active":
        _bad("This employee has left.", 409)
    # one holder at a time: the filter on status makes a double issue fail even when two requests race
    row = await db.hr_assets.find_one_and_update({"tag": a["tag"], "status": "in_stock"}, {"$set": {
        "status": "issued", "holder_code": e["employee_code"], "holder_user_id": e.get("user_id"), "holder_name": e.get("full_name"), "issued_at": now_iso(), "acknowledged_at": None},
        "$push": {"history": _hist(u, "issued", f"{e['employee_code']} {clean_text(body.note, 300)}")}}, projection={"_id": 0, "history": 0})
    if not row:
        _bad(f"This asset is {a['status'].replace('_', ' ')} and cannot be issued.", 409)
    if e.get("user_id"):
        await notify([e["user_id"]], "Asset issued to you", f"{a['name']} ({a['tag']}). Please confirm that you received it.", ref_type="hr_asset", ref_id=a["tag"], path="/hr/assets")
    return await _asset(tag)
@router.post("/assets/{tag}/acknowledge")
async def acknowledge(tag: str, request: Request):
    u = await load_actor(request)
    await _ensure()
    a = await _asset(tag)
    if a["status"] != "issued" or not a.get("holder_user_id") or a["holder_user_id"] != u["employee_id"]:
        _bad("Asset not found.", 404)
    if a.get("acknowledged_at"):
        _bad("You already confirmed this asset.", 409)
    await db.hr_assets.update_one({"tag": a["tag"], "status": "issued"}, {"$set": {"acknowledged_at": now_iso()}, "$push": {"history": _hist(u, "received")}})
    return {"tag": a["tag"], "acknowledged": True}
class ReturnIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    condition: str
    note: Optional[str] = None
@router.post("/assets/{tag}/return")
async def give_back(tag: str, body: ReturnIn, request: Request):
    u = await _mgr(request)
    a = await _asset(tag)
    cond = _check(body.condition, CONDITIONS, "condition")
    if a["status"] != "issued":
        _bad("This asset is not issued.", 409)
    status = "retired" if cond == "unusable" else "in_stock"
    await db.hr_assets.update_one({"tag": a["tag"], "status": "issued"}, {"$set": {"status": status, "condition": cond, "holder_code": None, "holder_user_id": None, "holder_name": None, "acknowledged_at": None},
                                  "$push": {"history": _hist(u, "returned", f"{a['holder_code']} · {cond}. {clean_text(body.note, 300)}")}})
    return await _asset(tag)
class NoteIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    note: str
@router.post("/assets/{tag}/lost")
async def lost(tag: str, body: NoteIn, request: Request):
    u = await _mgr(request)
    a = await _asset(tag)
    note = clean_text(body.note, 500)
    if not note:
        _bad("Write what happened.")
    if a["status"] not in ("issued", "in_stock"):
        _bad("This asset is already closed.", 409)
    await db.hr_assets.update_one({"tag": a["tag"]}, {"$set": {"status": "lost", "lost_from": a.get("holder_code")}, "$push": {"history": _hist(u, "lost", f"{a.get('holder_code') or 'stock'}: {note}")}})
    return await _asset(tag)
@router.post("/assets/{tag}/retire")
async def retire(tag: str, body: NoteIn, request: Request):
    u = await _mgr(request)
    a = await _asset(tag)
    note = clean_text(body.note, 500)
    if not note:
        _bad("Write why.")
    if a["status"] != "in_stock":
        _bad("Only an item in stock can be retired. Return it first.", 409)
    await db.hr_assets.update_one({"tag": a["tag"]}, {"$set": {"status": "retired"}, "$push": {"history": _hist(u, "retired", note)}})
    return await _asset(tag)
@router.get("/employees/{code}/assets")
async def employee_assets(code: str, request: Request):
    await _mgr(request)
    return await held_by(code.strip().upper())
