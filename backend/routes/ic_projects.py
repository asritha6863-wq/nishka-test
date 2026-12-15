r"""Internal Controller module, section 4: projects and expense approvals (the app had no projects).
Project     name, department, total budget, work items with a planned amount each. The items add up to at most the budget.
Expense     recorded against a work item. What is inside the item's plan is simply "recorded". What goes above the plan, or has no item, is an EXTRA expense:
            the extra part needs approval by amount (limits are settings): up to L1 Department Head, up to L2 Department Head then IC, above L2 Department Head,
            IC, Chairman. Defaults 5,000 and 50,000.
Committed   recorded + approved + pending + sent back. The plan check uses it, so two expenses cannot both slip under the plan.
Skipping    a step nobody can fill, or that is the requester himself, is skipped and written in the history. If nothing is left, the IC approves
            (the Chairman if the IC is the requester, the Admin if nobody else exists). Nobody approves his own expense.
Add to budget   the last approver may add the extra to the item's plan. If that takes the items above the project budget, a Chairman step is added.
Money is stored as whole fils. Everything is checked here on the server."""
import base64
import io
import logging
import uuid
from datetime import date
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from pymongo import ReturnDocument
from database import db
from helpers.hr_access import clean_text, departments_headed, is_admin, load_actor, norm_dept, notify, now_iso, role_of, users_with
from helpers.org import build_department_head_map
from routes.ic_budget import _full_viewer, aed, is_ic, to_fils
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ic", tags=["Internal Controller · Projects"])
DEFAULT_LIMITS = (500000, 5000000)               # 5,000.00 and 50,000.00 in fils
COUNTED = ("recorded", "pending", "approved", "returned")
LABEL = {"dept_head": "Department Head", "ic": "Internal Controller", "chairman": "Chairman", "admin": "Admin"}
_indexed = False
async def _ensure():
    global _indexed
    if _indexed:
        return
    await db.ic_projects.create_index("project_id", unique=True)
    await db.ic_project_expenses.create_index("exp_id", unique=True)
    await db.ic_project_expenses.create_index([("project_id", 1), ("status", 1)])
    _indexed = True
def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)
def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}
async def _counter(name: str, prefix: str) -> str:
    row = await db.hr_counters.find_one_and_update({"_id": name}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return f"{prefix}-{row['seq']:04d}"
async def _user(request: Request) -> dict:
    u = await load_actor(request)
    await _ensure()
    return u
async def limits() -> tuple:
    s = await db.ic_settings.find_one({"key": "projects"}, {"_id": 0})
    return (s["limit_1"], s["limit_2"]) if s else DEFAULT_LIMITS
async def _is_head(u: dict, dept: str) -> bool:
    return norm_dept(dept) in await departments_headed(u)
async def _can_manage(u: dict, p: dict) -> bool:
    return is_ic(u) or await _is_head(u, p["department"])
async def _can_view(u: dict, p: dict) -> bool:
    return _full_viewer(u) or await _is_head(u, p["department"]) or norm_dept(u.get("department")) == p["department"]
async def _project(pid: str, u: dict) -> dict:
    await _ensure()
    p = await db.ic_projects.find_one({"project_id": pid.strip().upper()}, {"_id": 0})
    if not p or not await _can_view(u, p):
        _bad("Project not found.", 404)
    return p
async def _expenses(pid: str) -> list:
    return await db.ic_project_expenses.find({"project_id": pid}, {"_id": 0}).sort("created_at", 1).to_list(5000)
def _item_figures(p: dict, exps: list) -> list:
    out = []
    for it in p["items"]:
        c = sum(e["amount"] for e in exps if e.get("item_id") == it["item_id"] and e["status"] in COUNTED)
        out.append({"item_id": it["item_id"], "title": it["title"], "planned": aed(it["planned"]), "committed": aed(c), "remaining": aed(max(it["planned"] - c, 0)), "over_by": aed(max(c - it["planned"], 0))})
    return out
def _totals(p: dict, exps: list) -> dict:
    planned = sum(i["planned"] for i in p["items"])
    committed = sum(e["amount"] for e in exps if e["status"] in COUNTED)
    approved = sum(e["amount"] for e in exps if e["status"] in ("recorded", "approved"))
    return {"budget": aed(p["budget"]), "planned": aed(planned), "unplanned_budget": aed(max(p["budget"] - planned, 0)), "committed": aed(committed), "spent": aed(approved),
            "remaining": aed(max(p["budget"] - committed, 0)), "over_by": aed(max(committed - p["budget"], 0)), "pending": sum(1 for e in exps if e["status"] == "pending")}
def _exp_view(e: dict, u: dict, can: bool) -> dict:
    out = {k: v for k, v in e.items() if k not in ("amount", "extra", "history")}
    out["amount"], out["extra"] = aed(e["amount"]), aed(e["extra"])
    out["levels"] = [{**lv, "label": LABEL[lv["role"]]} for lv in e["levels"]]
    out["can_act"] = can
    out["history"] = e["history"] if is_ic(u) or is_admin(u) else []
    return out
# ------------------------------------------------------------------ projects
class ItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    planned: str
class ProjectIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    department: str
    budget: str
    items: List[ItemIn] = []
@router.post("/projects")
async def create_project(body: ProjectIn, request: Request):
    u = await _user(request)
    dept = norm_dept(body.department)
    if not await db.masters.find_one({"master_type": "department", "value": dept}, {"_id": 1}):
        _bad("Choose a department from the list.")
    if not (is_ic(u) or await _is_head(u, dept)):
        _bad("Only the Internal Controller or the Department Head can create a project.", 403)
    name = clean_text(body.name, 120)
    if len(name) < 3:
        _bad("Enter the project name.")
    budget = to_fils(body.budget, "Project budget")
    items = [{"item_id": uuid.uuid4().hex[:8], "title": clean_text(i.title, 120), "planned": to_fils(i.planned, "Planned amount")} for i in body.items]
    if any(not i["title"] for i in items):
        _bad("Every work item needs a title.")
    if sum(i["planned"] for i in items) > budget:
        _bad("The work items add up to more than the project budget.")
    p = {"project_id": await _counter("project", "PRJ"), "name": name, "department": dept, "budget": budget, "status": "active", "items": items, "created_by": u["employee_id"], "created_by_name": u.get("name"),
         "created_at": now_iso(), "history": [_hist(u, "created", f"{name} {aed(budget)}")]}
    await db.ic_projects.insert_one(dict(p))
    return await get_project(p["project_id"], request)
@router.get("/projects")
async def list_projects(request: Request, status: Optional[str] = None):
    u = await _user(request)
    rows = await db.ic_projects.find({"status": status} if status else {}, {"_id": 0}).sort("created_at", -1).to_list(500)
    out = []
    for p in rows:
        if await _can_view(u, p):
            out.append({"project_id": p["project_id"], "name": p["name"], "department": p["department"], "status": p["status"], **_totals(p, await _expenses(p["project_id"]))})
    return out
@router.get("/projects/{pid}")
async def get_project(pid: str, request: Request):
    u = await _user(request)
    p = await _project(pid, u)
    exps = await _expenses(p["project_id"])
    return {"project_id": p["project_id"], "name": p["name"], "department": p["department"], "status": p["status"], "created_by_name": p.get("created_by_name"), "items": _item_figures(p, exps),
            "totals": _totals(p, exps), "can_manage": await _can_manage(u, p), "expenses": [_exp_view(e, u, await _can_act(u, e, p)) for e in exps], "history": p["history"] if is_ic(u) else []}
@router.post("/projects/{pid}/items")
async def add_item(pid: str, body: ItemIn, request: Request):
    u = await _user(request)
    p = await _project(pid, u)
    if not await _can_manage(u, p):
        _bad("Only the Internal Controller or the Department Head can change the plan.", 403)
    if p["status"] != "active":
        _bad("The project is closed.", 409)
    planned = to_fils(body.planned, "Planned amount")
    title = clean_text(body.title, 120)
    if not title:
        _bad("Enter the work item.")
    if sum(i["planned"] for i in p["items"]) + planned > p["budget"]:
        _bad("The work items would add up to more than the project budget.", 409)
    p["items"].append({"item_id": uuid.uuid4().hex[:8], "title": title, "planned": planned})
    await db.ic_projects.update_one({"project_id": p["project_id"]}, {"$set": {"items": p["items"]}, "$push": {"history": _hist(u, "item added", f"{title} {aed(planned)}")}})
    return await get_project(pid, request)
@router.post("/projects/{pid}/close")
async def close_project(pid: str, request: Request):
    u = await _user(request)
    p = await _project(pid, u)
    if not await _can_manage(u, p):
        _bad("Only the Internal Controller or the Department Head can close a project.", 403)
    if any(e["status"] == "pending" for e in await _expenses(p["project_id"])):
        _bad("Some expenses are still waiting for approval.", 409)
    await db.ic_projects.update_one({"project_id": p["project_id"]}, {"$set": {"status": "closed"}, "$push": {"history": _hist(u, "closed")}})
    return await get_project(pid, request)
# ------------------------------------------------------------------ settings
class LimitsIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    limit_1: str
    limit_2: str
@router.get("/project-settings")
async def get_limits(request: Request):
    await _user(request)
    a, b = await limits()
    return {"limit_1": aed(a), "limit_2": aed(b)}
@router.put("/project-settings")
async def set_limits(body: LimitsIn, request: Request):
    u = await _user(request)
    if not is_ic(u):
        _bad("Only the Internal Controller can change the limits.", 403)
    a, b = to_fils(body.limit_1, "First limit"), to_fils(body.limit_2, "Second limit")
    if not 0 < a < b:
        _bad("The first limit must be above zero and below the second.")
    await db.ic_settings.update_one({"key": "projects"}, {"$set": {"key": "projects", "limit_1": a, "limit_2": b, "updated_by": u["employee_id"], "updated_at": now_iso()}}, upsert=True)
    return {"limit_1": aed(a), "limit_2": aed(b)}
# ------------------------------------------------------------------ expenses
async def _eligible(role: str, dept: str, requester: str) -> list:
    if role == "dept_head":
        h = (await build_department_head_map()).get(norm_dept(dept))
        return [h] if h and h != requester else []
    if role == "ic":
        return [x["employee_id"] for x in await users_with(cap="internal_controller") if x["employee_id"] != requester]
    if role == "chairman":
        return [x["employee_id"] for x in await users_with(role="chairman") if x["employee_id"] != requester]
    return [x["employee_id"] for x in await users_with(role="superadmin") if x["employee_id"] != requester]
async def _chain(extra: int, dept: str, requester: str) -> list:
    l1, l2 = await limits()
    roles = ["dept_head"] if extra <= l1 else (["dept_head", "ic"] if extra <= l2 else ["dept_head", "ic", "chairman"])
    levels = []
    for r in roles:
        who = await _eligible(r, dept, requester)
        note = "" if who else ("You are in this step: skipped (nobody approves their own expense)" if r == "dept_head" and (await build_department_head_map()).get(norm_dept(dept)) == requester else "Nobody holds this step: skipped")
        levels.append({"role": r, "status": "waiting" if who else "skipped", "by": None, "by_name": None, "at": now_iso() if not who else None, "note": note})
    if not any(lv["status"] == "waiting" for lv in levels):
        for r in ("ic", "chairman", "admin"):
            if await _eligible(r, dept, requester):
                levels.append({"role": r, "status": "waiting", "by": None, "by_name": None, "at": None, "note": "Added: every earlier step was empty"})
                break
        else:
            _bad("Nobody can approve this expense. Ask the Admin.", 409)
    for lv in levels:
        if lv["status"] == "waiting":
            lv["status"] = "pending"
            break
    return levels
def _current(e: dict) -> Optional[dict]:
    return next((lv for lv in e["levels"] if lv["status"] == "pending"), None)
async def _can_act(u: dict, e: dict, p: dict) -> bool:
    lv = _current(e) if e["status"] == "pending" else None
    if not lv or e["requested_by"] == u["employee_id"]:
        return False
    if lv["role"] == "dept_head":
        return await _is_head(u, p["department"])
    if lv["role"] == "ic":
        return is_ic(u)
    if lv["role"] == "chairman":
        return role_of(u) == "chairman"
    return is_admin(u)
async def _tell_current(e: dict, p: dict):
    lv = _current(e)
    if not lv:
        return
    ids = await _eligible(lv["role"], p["department"], e["requested_by"])
    if ids:
        await notify(ids, "Project expense waiting", f"{e['exp_id']} ({p['name']}): {aed(e['extra'])} above plan needs your approval.", ref_type="ic_project_expense", ref_id=e["exp_id"], path="/ic/project-approvals")
def _price(p: dict, exps: list, item_id: Optional[str], amount: int, skip_exp: Optional[str] = None) -> int:
    """The part of this expense that is above the plan, counting everything already committed on the item."""
    if not item_id:
        return amount
    it = next((i for i in p["items"] if i["item_id"] == item_id), None)
    if not it:
        _bad("Choose a work item of this project.")
    c = sum(e["amount"] for e in exps if e.get("item_id") == item_id and e["status"] in COUNTED and e["exp_id"] != skip_exp)
    return max(0, c + amount - it["planned"]) - max(0, c - it["planned"])
class ExpenseIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    item_id: Optional[str] = None
    description: str
    amount: str
    date: Optional[str] = None
async def _new_levels(e: dict, p: dict, exps: list):
    e["extra"] = _price(p, exps, e.get("item_id"), e["amount"], skip_exp=e["exp_id"])
    if e["extra"] == 0:
        e["status"], e["levels"] = "recorded", []
    else:
        e["status"], e["levels"] = "pending", await _chain(e["extra"], p["department"], e["requested_by"])
async def _can_record(u: dict, p: dict) -> bool:
    return is_ic(u) or await _is_head(u, p["department"]) or norm_dept(u.get("department")) == p["department"]
@router.post("/projects/{pid}/expenses")
async def add_expense(pid: str, body: ExpenseIn, request: Request):
    u = await _user(request)
    p = await _project(pid, u)
    if p["status"] != "active":
        _bad("The project is closed.", 409)
    if not await _can_record(u, p):
        _bad("Only people of the project's department can record an expense.", 403)
    desc = clean_text(body.description, 300)
    if not desc:
        _bad("Describe the expense.")
    amount = to_fils(body.amount, "Amount")
    if amount <= 0:
        _bad("The amount must be above zero.")
    day = (body.date or date.today().isoformat())[:10]
    try:
        date.fromisoformat(day)
    except ValueError:
        _bad("Enter the date as YYYY-MM-DD.")
    exps = await _expenses(p["project_id"])
    e = {"exp_id": await _counter("ic_expense", "EXP"), "project_id": p["project_id"], "item_id": body.item_id or None, "description": desc, "amount": amount, "date": day, "requested_by": u["employee_id"],
         "requested_by_name": u.get("name"), "status": "recorded", "extra": 0, "levels": [], "add_to_budget": False, "created_at": now_iso(), "history": [_hist(u, "raised", f"{aed(amount)}")]}
    await _new_levels(e, p, exps)
    e["history"].append(_hist(u, "recorded" if e["status"] == "recorded" else "sent for approval", f"extra {aed(e['extra'])}"))
    await db.ic_project_expenses.insert_one(dict(e))
    await _tell_current(e, p)
    return _exp_view(e, u, False)
async def _load_exp(exp_id: str, u: dict):
    await _ensure()
    e = await db.ic_project_expenses.find_one({"exp_id": exp_id.strip().upper()}, {"_id": 0})
    if not e:
        _bad("Expense not found.", 404)
    p = await _project(e["project_id"], u)
    return e, p
@router.put("/expenses/{exp_id}")
async def edit_expense(exp_id: str, body: ExpenseIn, request: Request):
    u = await _user(request)
    e, p = await _load_exp(exp_id, u)
    if e["requested_by"] != u["employee_id"] or e["status"] != "returned":
        _bad("Only the person who raised it can change it, after it was sent back.", 403)
    e["description"], e["amount"], e["item_id"] = clean_text(body.description, 300) or e["description"], to_fils(body.amount, "Amount"), body.item_id or None
    if e["amount"] <= 0:
        _bad("The amount must be above zero.")
    _price(p, await _expenses(p["project_id"]), e["item_id"], e["amount"], skip_exp=e["exp_id"])           # validates the item
    await db.ic_project_expenses.update_one({"exp_id": e["exp_id"]}, {"$set": {"description": e["description"], "amount": e["amount"], "item_id": e["item_id"]}, "$push": {"history": _hist(u, "edited")}})
    return _exp_view(await db.ic_project_expenses.find_one({"exp_id": e["exp_id"]}, {"_id": 0}), u, False)
@router.post("/expenses/{exp_id}/submit")
async def resubmit(exp_id: str, request: Request):
    u = await _user(request)
    e, p = await _load_exp(exp_id, u)
    if e["requested_by"] != u["employee_id"] or e["status"] != "returned":
        _bad("Only a sent-back expense can be sent again, by the person who raised it.", 403)
    await _new_levels(e, p, await _expenses(p["project_id"]))
    await db.ic_project_expenses.update_one({"exp_id": e["exp_id"]}, {"$set": {"status": e["status"], "extra": e["extra"], "levels": e["levels"]}, "$push": {"history": _hist(u, "sent again")}})
    await _tell_current(e, p)
    return _exp_view(e, u, False)
class DecideIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    note: Optional[str] = None
    add_to_budget: bool = False
async def _acting(exp_id: str, request: Request):
    u = await _user(request)
    e, p = await _load_exp(exp_id, u)
    if e["status"] != "pending":
        _bad("This expense is not waiting for approval.", 409)
    if e["requested_by"] == u["employee_id"]:
        _bad("You cannot decide your own expense.", 403)
    if not await _can_act(u, e, p):
        _bad("It is not your step.", 403)
    return u, e, p
async def _apply_budget_add(e: dict, p: dict):
    """The extra becomes planned money of the item (a new item for an expense that had none)."""
    items = p["items"]
    it = next((i for i in items if i["item_id"] == e.get("item_id")), None)
    if it:
        it["planned"] += e["extra"]
    else:
        it = {"item_id": uuid.uuid4().hex[:8], "title": e["description"][:120], "planned": e["amount"]}
        items.append(it)
        e["item_id"] = it["item_id"]
    await db.ic_projects.update_one({"project_id": p["project_id"]}, {"$set": {"items": items}, "$push": {"history": {"action": "plan increased", "by": e["requested_by"], "by_name": "approval", "at": now_iso(), "note": f"{e['exp_id']} +{aed(e['extra'])}"}}})
@router.post("/expenses/{exp_id}/approve")
async def approve(exp_id: str, body: DecideIn, request: Request):
    u, e, p = await _acting(exp_id, request)
    lv = _current(e)
    lv.update({"status": "approved", "by": u["employee_id"], "by_name": u.get("name"), "at": now_iso(), "note": clean_text(body.note, 500)})
    nxt = next((x for x in e["levels"] if x["status"] == "waiting"), None)
    if body.add_to_budget:
        e["add_to_budget"] = True
    if nxt:
        nxt["status"] = "pending"
    else:
        if e["add_to_budget"]:
            exceeds = sum(i["planned"] for i in p["items"]) + e["extra"] > p["budget"]
            if exceeds and not any(x["role"] == "chairman" for x in e["levels"]) and await _eligible("chairman", p["department"], e["requested_by"]):
                e["levels"].append({"role": "chairman", "status": "pending", "by": None, "by_name": None, "at": None, "note": "Added: adding to the plan takes the project over its budget"})
                nxt = e["levels"][-1]
            elif exceeds and not any(x["role"] == "chairman" and x["status"] == "approved" for x in e["levels"]):
                _bad("Adding this to the plan takes the project over its budget and the Chairman cannot approve it.", 409)
        if not nxt:
            e["status"] = "approved"
            if e["add_to_budget"]:
                await _apply_budget_add(e, p)
    e["history"].append(_hist(u, f"approved ({LABEL[lv['role']]})", body.note or ""))
    await db.ic_project_expenses.update_one({"exp_id": e["exp_id"]}, {"$set": {"status": e["status"], "levels": e["levels"], "add_to_budget": e["add_to_budget"], "item_id": e.get("item_id")}, "$push": {"history": e["history"][-1]}})
    if e["status"] == "pending":
        await _tell_current(e, p)
    else:
        await notify([e["requested_by"]], "Expense approved", f"{e['exp_id']} ({p['name']}) is approved.", ref_type="ic_project_expense", ref_id=e["exp_id"], path=f"/ic/projects/{p['project_id']}")
    return _exp_view(e, u, False)
async def _close_out(exp_id: str, request: Request, body: DecideIn, status: str):
    u, e, p = await _acting(exp_id, request)
    note = clean_text(body.note, 1000)
    if not note:
        _bad("Write the reason.")
    lv = _current(e)
    lv.update({"status": status, "by": u["employee_id"], "by_name": u.get("name"), "at": now_iso(), "note": note})
    e["status"] = status
    await db.ic_project_expenses.update_one({"exp_id": e["exp_id"]}, {"$set": {"status": status, "levels": e["levels"]}, "$push": {"history": _hist(u, f"{status} ({LABEL[lv['role']]})", note)}})
    await notify([e["requested_by"]], f"Expense {status}", f"{e['exp_id']} ({p['name']}): {note}", ref_type="ic_project_expense", ref_id=e["exp_id"], path=f"/ic/projects/{p['project_id']}")
    return _exp_view(e, u, False)
@router.post("/expenses/{exp_id}/return")
async def send_back(exp_id: str, body: DecideIn, request: Request):
    return await _close_out(exp_id, request, body, "returned")
@router.post("/expenses/{exp_id}/reject")
async def reject(exp_id: str, body: DecideIn, request: Request):
    return await _close_out(exp_id, request, body, "rejected")
@router.get("/project-approvals")
async def approvals(request: Request, tab: str = "waiting"):
    u = await _user(request)
    out = []
    for e in await db.ic_project_expenses.find({} if tab == "done" else {"status": "pending"}, {"_id": 0}).sort("created_at", -1).to_list(2000):
        p = await db.ic_projects.find_one({"project_id": e["project_id"]}, {"_id": 0})
        if not p:
            continue
        if tab == "waiting" and not await _can_act(u, e, p):
            continue
        if tab == "done" and not any(lv.get("by") == u["employee_id"] for lv in e["levels"]):
            continue
        out.append({**_exp_view(e, u, tab == "waiting"), "project_name": p["name"], "department": p["department"]})
    if tab not in ("waiting", "done"):
        _bad("Choose waiting or done.")
    return {"tab": tab, "items": out[:300]}
# ------------------------------------------------------------------ reports
@router.get("/project-reports")
async def project_report(request: Request):
    u = await _user(request)
    projects, people = [], {}
    for p in await db.ic_projects.find({}, {"_id": 0}).sort("created_at", -1).to_list(500):
        if not await _can_view(u, p):
            continue
        exps = await _expenses(p["project_id"])
        projects.append({"project_id": p["project_id"], "name": p["name"], "department": p["department"], "status": p["status"], **_totals(p, exps), "items": _item_figures(p, exps)})
        for e in exps:
            if e["status"] in ("recorded", "approved"):
                k = (e["requested_by"], e["requested_by_name"])
                people[k] = people.get(k, 0) + e["amount"]
    return {"projects": projects, "per_person": [{"employee_id": k[0], "name": k[1], "spent": aed(v)} for k, v in sorted(people.items(), key=lambda kv: -kv[1])]}
@router.get("/project-reports/export")
async def project_export(request: Request):
    rep = await project_report(request)
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Projects"
    ws.append(["Project", "Department", "Status", "Budget", "Planned", "Committed", "Spent", "Remaining", "Over by"])
    for p in rep["projects"]:
        ws.append([f"{p['project_id']} {p['name']}", p["department"], p["status"]] + [float(p[k]) for k in ("budget", "planned", "committed", "spent", "remaining", "over_by")])
    w2 = wb.create_sheet("Per person")
    w2.append(["Employee", "Name", "Spent"])
    for r in rep["per_person"]:
        w2.append([r["employee_id"], r["name"], float(r["spent"])])
    buf = io.BytesIO()
    wb.save(buf)
    return {"filename": "project_expenses.xlsx", "content_base64": base64.b64encode(buf.getvalue()).decode()}
