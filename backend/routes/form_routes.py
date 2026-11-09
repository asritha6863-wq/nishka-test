"""pt.479 — Form review routes ("the chain").

HR / SuperAdmin build named route templates before creating a form — an ordered list of steps such as
Manager → Store head → HR, Manager → HR, L&D head → HR, or no step at all (direct to HR). A form carries a
snapshot of its route (`review_route`); it can be changed any time (new submissions follow the new route).

Each middle step only APPROVES & FORWARDS (or RETURNS to the employee with a comment); the LAST step scores
(the existing reviewer questionnaire — `POST /responses/{id}/review`). A route with no steps marks the
response approved on submit so HR sees it straight away.

Response fields: `route = {route_id, name, steps:[{type, label, reviewer_ids, reviewer_names, status, acted_by,
acted_by_name, acted_at, comment}], current, final_step}`, `status in (in_route, returned, approved)`,
`pending_reviewer_ids` (denormalised for the queue). Forms WITHOUT `review_route` keep the legacy role chain.
"""
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.notifications import create_bulk_notifications
from helpers.permissions import verify_permission
from helpers.session_auth import current_actor, require_actor_permission

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Form Routes"])

COL = "form_routes"
STEP_TYPES: Dict[str, str] = {
    "manager": "Manager",
    "director": "Store head (Director)",
    "dept_head": "Department head",
    "hr": "HR",
    "person": "Named person",
}


class StepIn(BaseModel):
    type: str
    employee_id: Optional[str] = None
    label: Optional[str] = None


class RouteIn(BaseModel):
    name: str
    description: Optional[str] = None
    steps: List[StepIn] = []


class FormRouteIn(BaseModel):
    route_id: Optional[str] = None
    steps: Optional[List[StepIn]] = None


class RouteAction(BaseModel):
    actor_id: str
    action: str  # approve | return
    comment: Optional[str] = None


class DeptHeadIn(BaseModel):
    department: str
    employee_id: Optional[str] = None


def _is_route_admin(actor: Dict[str, Any]) -> bool:
    return actor.get("role") in ("hr", "superadmin") or str(actor.get("employee_id")) == "007"


async def _require_route_admin(request: Request) -> Dict[str, Any]:
    actor = current_actor(request)
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in again")
    if not _is_route_admin(actor) and not await verify_permission(actor["employee_id"], "hr_forms", "update"):
        raise HTTPException(status_code=403, detail="Only HR, SuperAdmin or Forms Management (update) can manage routes")
    return actor


async def _clean_steps(steps: List[StepIn]) -> List[Dict[str, Any]]:
    out = []
    for s in steps:
        if s.type not in STEP_TYPES:
            raise HTTPException(status_code=400, detail=f"Unknown step type '{s.type}'")
        step: Dict[str, Any] = {"type": s.type, "label": (s.label or STEP_TYPES[s.type]).strip()}
        if s.type == "person":
            if not s.employee_id:
                raise HTTPException(status_code=400, detail="A named-person step needs an employee")
            u = await db.users.find_one({"employee_id": s.employee_id}, {"_id": 0, "name": 1, "employee_id": 1})
            if not u:
                raise HTTPException(status_code=404, detail=f"Employee {s.employee_id} not found")
            step["employee_id"] = s.employee_id
            step["name"] = u.get("name") or s.employee_id
            if not s.label:
                step["label"] = step["name"]
        out.append(step)
    return out


def route_summary(steps: List[Dict[str, Any]]) -> str:
    if not steps:
        return "Direct to HR (no approval step)"
    labels = [s["label"] for s in steps]
    return " → ".join(labels if steps[-1].get("type") == "hr" else labels + ["HR"])


# ───────────────────────── templates ─────────────────────────
@router.get("/form-routes")
async def list_routes(request: Request):
    await require_actor_permission(request, "hr_forms", "view")
    rows = await db[COL].find({"is_active": {"$ne": False}}, {"_id": 0}).sort("name", 1).to_list(200)
    for r in rows:
        r["summary"] = route_summary(r.get("steps") or [])
    return {"routes": rows, "step_types": STEP_TYPES}


@router.post("/form-routes")
async def create_route(body: RouteIn, request: Request):
    actor = await _require_route_admin(request)
    doc = {"route_id": str(uuid.uuid4()), "name": body.name.strip(), "description": (body.description or "").strip(),
           "steps": await _clean_steps(body.steps), "is_active": True, "created_by": actor["employee_id"],
           "created_at": datetime.utcnow().isoformat(), "updated_at": datetime.utcnow().isoformat()}
    if not doc["name"]:
        raise HTTPException(status_code=400, detail="Give the route a name")
    await db[COL].insert_one(dict(doc))
    doc["summary"] = route_summary(doc["steps"])
    return doc


@router.get("/form-routes/department-heads")
async def department_heads(request: Request):
    await require_actor_permission(request, "hr_forms", "view")
    rows = []
    async for d in db.departments.find({"is_active": {"$ne": False}}, {"_id": 0, "department_id": 1, "name": 1, "head_employee_id": 1}):
        head = await db.users.find_one({"employee_id": d.get("head_employee_id")}, {"_id": 0, "name": 1}) if d.get("head_employee_id") else None
        rows.append({"department": d.get("name"), "department_id": d.get("department_id"), "head_employee_id": d.get("head_employee_id"), "head_name": (head or {}).get("name")})
    return sorted(rows, key=lambda r: r["department"] or "")


@router.put("/form-routes/department-heads")
async def set_department_head(body: DeptHeadIn, request: Request):
    actor = await _require_route_admin(request)
    if body.employee_id:
        u = await db.users.find_one({"employee_id": body.employee_id}, {"_id": 0, "name": 1})
        if not u:
            raise HTTPException(status_code=404, detail="Employee not found")
    r = await db.departments.update_one({"name": body.department}, {"$set": {"head_employee_id": body.employee_id or None, "head_set_by": actor["employee_id"], "head_set_at": datetime.utcnow().isoformat()}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Department not found")
    return {"ok": True, "department": body.department, "head_employee_id": body.employee_id}


@router.put("/form-routes/{route_id}")
async def update_route(route_id: str, body: RouteIn, request: Request):
    actor = await _require_route_admin(request)
    upd = {"name": body.name.strip(), "description": (body.description or "").strip(), "steps": await _clean_steps(body.steps),
           "updated_by": actor["employee_id"], "updated_at": datetime.utcnow().isoformat()}
    r = await db[COL].update_one({"route_id": route_id}, {"$set": upd})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Route not found")
    doc = await db[COL].find_one({"route_id": route_id}, {"_id": 0})
    doc["summary"] = route_summary(doc["steps"])
    return doc


@router.delete("/form-routes/{route_id}")
async def delete_route(route_id: str, request: Request):
    actor = await _require_route_admin(request)
    r = await db[COL].update_one({"route_id": route_id}, {"$set": {"is_active": False, "deleted_by": actor["employee_id"], "deleted_at": datetime.utcnow().isoformat()}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Route not found")
    return {"ok": True}


# ───────────────────────── resolution ─────────────────────────
async def resolve_step(step: Dict[str, Any], employee: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Who has to act at this step for THIS employee → (ids, names). Empty = nobody found (step is skipped)."""
    from routes.responses import _resolve_branch_director, _resolve_branch_manager
    t = step.get("type")
    if t == "person" and step.get("employee_id"):
        u = await db.users.find_one({"employee_id": step["employee_id"]}, {"_id": 0, "name": 1})
        return [step["employee_id"]], [(u or {}).get("name") or step["employee_id"]]
    if t == "manager":
        m = await _resolve_branch_manager(employee)
        if m and m.get("employee_id") != employee.get("employee_id"):
            return [m["employee_id"]], [m.get("name") or m["employee_id"]]
        return [], []
    if t == "director":
        d = await _resolve_branch_director(employee)
        if d and d.get("employee_id") != employee.get("employee_id"):
            return [d["employee_id"]], [d.get("name") or d["employee_id"]]
        return [], []
    if t == "dept_head":
        dept = await db.departments.find_one({"name": employee.get("department")}, {"_id": 0, "head_employee_id": 1})
        hid = (dept or {}).get("head_employee_id")
        if hid and hid != employee.get("employee_id"):
            u = await db.users.find_one({"employee_id": hid}, {"_id": 0, "name": 1})
            return [hid], [(u or {}).get("name") or hid]
        return [], []
    if t == "hr":
        hr = await db.users.find({"role": "hr", "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1}).to_list(50)
        return [u["employee_id"] for u in hr], [u.get("name") or u["employee_id"] for u in hr]
    return [], []


async def build_route(form: Dict[str, Any], employee: Dict[str, Any]) -> Dict[str, Any]:
    rr = form.get("review_route") or {}
    steps_out: List[Dict[str, Any]] = []
    for s in rr.get("steps") or []:
        ids, names = await resolve_step(s, employee)
        steps_out.append({"type": s["type"], "label": s.get("label") or STEP_TYPES.get(s["type"], s["type"]), "reviewer_ids": ids, "reviewer_names": names,
                          "status": "pending" if ids else "skipped", "acted_by": None, "acted_by_name": None, "acted_at": None,
                          "comment": None if ids else "nobody holds this position for this employee"})
    live = [i for i, s in enumerate(steps_out) if s["status"] == "pending"]
    if live:
        steps_out[live[0]]["entered_at"] = datetime.utcnow().isoformat()   # pt.481 — stale-approver reminders start here
    return {"route_id": rr.get("route_id"), "name": rr.get("name") or route_summary(rr.get("steps") or []), "steps": steps_out,
            "current": live[0] if live else None, "final_step": live[-1] if live else None}


def _hist(event: str, by: Optional[str] = None, by_name: Optional[str] = None, step_label: Optional[str] = None,
          comment: Optional[str] = None, on_behalf_of: Optional[str] = None, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """pt.481 — one audit-trail entry stored on the response (`route_history`)."""
    e = {"event": event, "at": datetime.utcnow().isoformat(), "by": by, "by_name": by_name, "step_label": step_label, "comment": comment}
    if on_behalf_of:
        e["on_behalf_of"] = on_behalf_of
    if extra:
        e.update(extra)
    return e


# ───────────────────────── delegations ("while away") ─────────────────────────
DELEG_COL = "form_route_delegations"


def _today_iso() -> str:
    return (datetime.utcnow() + timedelta(hours=4)).date().isoformat()   # UAE calendar day


async def active_delegations(principal_ids: Optional[List[str]] = None, delegate_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Delegations in force today. Filter by the people who delegated (principals) and/or by the stand-in."""
    today = _today_iso()
    q: Dict[str, Any] = {"from_date": {"$lte": today}, "to_date": {"$gte": today}}
    if principal_ids is not None:
        q["employee_id"] = {"$in": list(principal_ids)}
    if delegate_id is not None:
        q["delegate_id"] = delegate_id
    return await db[DELEG_COL].find(q, {"_id": 0}).to_list(500)


async def _with_delegates(ids: List[str]) -> Dict[str, Optional[str]]:
    """{employee_id: principal or None} — the reviewers plus whoever stands in for them today."""
    out: Dict[str, Optional[str]] = {i: None for i in ids}
    for d in await active_delegations(principal_ids=ids):
        out.setdefault(d["delegate_id"], d["employee_id"])
    return out


def _pending_ids(route: Dict[str, Any]) -> List[str]:
    cur = route.get("current")
    if cur is None:
        return []
    return list(route["steps"][cur].get("reviewer_ids") or [])


async def _notify_reviewers(response: Dict[str, Any], form: Dict[str, Any], step: Dict[str, Any], is_final: bool, *, reminder: bool = False) -> None:
    from routes.whatsapp_service import send_whatsapp_text
    from helpers.form_whatsapp import _first_name
    base_ids = step.get("reviewer_ids") or []
    if not base_ids:
        return
    targets = await _with_delegates(base_ids)   # pt.481 — stand-ins get the same alert
    ids = list(targets.keys())
    title = form.get("title") or "Assessment form"
    who = response.get("employee_name") or response.get("employee_id")
    what = "review and scoring" if is_final else "approval"
    head = "Reminder: form still awaiting your " + what if reminder else f"Form awaiting your {what}"
    try:
        await create_bulk_notifications(employee_ids=ids, title=head, message=f"{who}'s '{title}' is waiting for your {what}." + (" It has been with you for 2 days." if reminder else ""),
                                        notification_type="form_route", reference_type="response", reference_id=response["response_id"])
    except Exception as e:  # noqa: BLE001
        logger.warning("[form-route] bell failed: %s", e)
    from helpers.email_settings import normalize_phone_intl
    from routes.otp_auth import _choose_otp_mobile
    async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1, "mobile": 1, "is_test_account": 1}):
        if u.get("is_test_account"):
            continue
        raw, _ch = _choose_otp_mobile(u)
        phone = normalize_phone_intl(raw) if raw else None
        if not phone:
            continue
        lead = "Reminder: " if reminder else ""
        behalf = f" (you are standing in for {targets.get(u['employee_id'])})" if targets.get(u["employee_id"]) else ""
        msg = f"Hi {_first_name(u)}. {lead}{who}'s form *{title}* is waiting for your {what} in Nishka One{behalf}. Open the app → Assessments → To approve."
        try:
            await send_whatsapp_text(phone, msg, context={"module": "routes.form_routes", "kind": "form_route_reminder" if reminder else "form_route_step", "employee_id": u["employee_id"], "response_id": response["response_id"]})
        except Exception as e:  # noqa: BLE001
            logger.warning("[form-route] WhatsApp to %s failed: %s", u["employee_id"], e)


PENDING_STATUSES = ["submitted", "pending_manager_review", "pending_director_review", "pending_coo_review", "in_route"]


async def start_route(response: Dict[str, Any], form: Dict[str, Any], employee: Dict[str, Any],
                      event: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Called on (re)submission of a response whose form has a route. Returns the fields to $set."""
    route = await build_route(form, employee)
    history = list(response.get("route_history") or [])
    history.append(event or _hist("resubmitted" if history else "submitted", by=employee.get("employee_id"), by_name=employee.get("name")))
    if route["current"] is None:
        history.append(_hist("auto_approved", step_label="Direct to HR", comment="No approval step — straight to HR"))
        return {"route": route, "route_history": history, "status": "approved", "pending_reviewer_ids": [], "approved_at": datetime.utcnow(), "approved_by": "route:direct"}
    fields = {"route": route, "route_history": history, "status": "in_route", "pending_reviewer_ids": _pending_ids(route), "returned_comment": None}
    await _notify_reviewers({**response, **fields}, form, route["steps"][route["current"]], route["current"] == route["final_step"])
    return fields


async def reroute_pending(form: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    """pt.481 — HR changed a form's route: move every submission still waiting onto the new route
    (Direct to HR → straight to HR's scoring list; otherwise step 1 of the new route is notified)."""
    moved, skipped = 0, 0
    name = (form.get("review_route") or {}).get("name") or "Direct to HR"
    async for r in db.responses.find({"form_id": form["form_id"], "status": {"$in": PENDING_STATUSES}}, {"_id": 0}):
        emp = await db.users.find_one({"employee_id": r.get("employee_id")}, {"_id": 0})
        if not emp:
            skipped += 1
            continue
        ev = _hist("rerouted", by=actor.get("employee_id"), by_name=actor.get("name"), comment=f"Route changed to “{name}” by HR")
        fields = await start_route(r, form, emp, event=ev)
        fields["updated_at"] = datetime.utcnow()
        await db.responses.update_one({"response_id": r["response_id"]}, {"$set": fields})
        moved += 1
    return {"ok": True, "moved": moved, "skipped": skipped, "route": name}


async def complete_final_step(response: Dict[str, Any], reviewer_id: str) -> Dict[str, Any]:
    """The last step's scored review arrived → close the route."""
    route = dict(response.get("route") or {})
    cur = route.get("current")
    u = await db.users.find_one({"employee_id": reviewer_id}, {"_id": 0, "name": 1})
    label = None
    if cur is not None:
        route["steps"][cur].update(status="approved", acted_by=reviewer_id, acted_by_name=(u or {}).get("name"), acted_at=datetime.utcnow().isoformat())
        label = route["steps"][cur].get("label")
    route["current"] = None
    await db.responses.update_one({"response_id": response["response_id"]}, {"$push": {"route_history": _hist("scored", by=reviewer_id, by_name=(u or {}).get("name"), step_label=label)}})
    return {"route": route, "pending_reviewer_ids": []}


# ───────────────────────── stale-approver reminders (pt.481) ─────────────────────────
STALE_AFTER_DAYS = 2


async def run_approver_reminders(dry_run: bool = False) -> Dict[str, Any]:
    """Once per step: WhatsApp + bell the approver(s) whose turn has lasted ≥ 2 days. Idempotent via steps[cur].reminded_at."""
    cutoff = datetime.utcnow() - timedelta(days=STALE_AFTER_DAYS)
    out = {"checked": 0, "reminded": 0, "items": [], "dry_run": dry_run}
    async for r in db.responses.find({"status": "in_route"}, {"_id": 0, "answers": 0}):
        route = r.get("route") or {}
        cur = route.get("current")
        if cur is None:
            continue
        step = route["steps"][cur]
        out["checked"] += 1
        if step.get("reminded_at"):
            continue
        entered = step.get("entered_at") or (r.get("submitted_at").isoformat() if isinstance(r.get("submitted_at"), datetime) else str(r.get("submitted_at") or ""))
        try:
            entered_dt = datetime.fromisoformat(str(entered)[:19])
        except ValueError:
            continue
        if entered_dt > cutoff:
            continue
        out["items"].append({"response_id": r["response_id"], "employee": r.get("employee_name") or r.get("employee_id"), "step": step.get("label"), "reviewers": step.get("reviewer_ids"), "since": entered})
        if dry_run:
            continue
        form = await db.forms.find_one({"form_id": r["form_id"]}, {"_id": 0, "title": 1}) or {}
        await _notify_reviewers(r, form, step, cur == route.get("final_step"), reminder=True)
        route["steps"][cur]["reminded_at"] = datetime.utcnow().isoformat()
        await db.responses.update_one({"response_id": r["response_id"]}, {"$set": {"route": route},
                                                                           "$push": {"route_history": _hist("reminded", step_label=step.get("label"), comment=f"Reminder sent after {STALE_AFTER_DAYS} days")}})
        out["reminded"] += 1
    return out


@router.post("/form-routes/remind-stale")
async def remind_stale(request: Request, dry_run: bool = False):
    await require_actor_permission(request, "hr_forms", "update")
    return await run_approver_reminders(dry_run=dry_run)


@router.get("/form-routes/delegations")
async def list_delegations(request: Request, employee_id: Optional[str] = None):
    """Mine (any signed-in user) or everyone's (HR / SuperAdmin / 007)."""
    actor = current_actor(request) or {}
    me = str(actor.get("employee_id") or "")
    admin = _is_route_admin(actor)
    q: Dict[str, Any] = {}
    if employee_id:
        if not admin and employee_id != me:
            raise HTTPException(status_code=403, detail="You can only see your own delegation")
        q["employee_id"] = employee_id
    elif not admin:
        q["employee_id"] = me
    rows = await db[DELEG_COL].find(q, {"_id": 0}).sort("from_date", -1).to_list(500)
    today = _today_iso()
    for d in rows:
        d["active"] = d["from_date"] <= today <= d["to_date"]
        d["expired"] = d["to_date"] < today
    return rows


class DelegationIn(BaseModel):
    employee_id: str
    delegate_id: str
    from_date: str   # YYYY-MM-DD
    to_date: str


@router.post("/form-routes/delegations")
async def set_delegation(body: DelegationIn, request: Request):
    actor = current_actor(request) or {}
    me = str(actor.get("employee_id") or "")
    if body.employee_id != me and not _is_route_admin(actor):
        raise HTTPException(status_code=403, detail="Only HR can set a delegate for someone else")
    if body.delegate_id == body.employee_id:
        raise HTTPException(status_code=400, detail="Pick a colleague, not yourself")
    try:
        f, t = datetime.fromisoformat(body.from_date).date(), datetime.fromisoformat(body.to_date).date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Dates must be YYYY-MM-DD")
    if t < f:
        raise HTTPException(status_code=400, detail="'To' must not be before 'From'")
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": [body.employee_id, body.delegate_id]}}, {"_id": 0, "employee_id": 1, "name": 1})}
    if body.delegate_id not in users:
        raise HTTPException(status_code=404, detail="Delegate not found")
    doc = {"delegation_id": str(uuid.uuid4()), "employee_id": body.employee_id, "employee_name": (users.get(body.employee_id) or {}).get("name"),
           "delegate_id": body.delegate_id, "delegate_name": users[body.delegate_id].get("name"), "from_date": f.isoformat(), "to_date": t.isoformat(),
           "set_by": me, "created_at": datetime.utcnow().isoformat()}
    await db[DELEG_COL].delete_many({"employee_id": body.employee_id})   # one delegation per person at a time
    await db[DELEG_COL].insert_one(dict(doc))
    try:
        await create_bulk_notifications(employee_ids=[body.delegate_id], title="You are a stand-in approver",
                                        message=f"{doc['employee_name'] or body.employee_id} handed their form approvals to you from {f.strftime('%d/%m/%Y')} to {t.strftime('%d/%m/%Y')}.",
                                        notification_type="form_route", reference_type="delegation", reference_id=doc["delegation_id"])
    except Exception as e:  # noqa: BLE001
        logger.warning("[form-route] delegation bell failed: %s", e)
    return doc


@router.delete("/form-routes/delegations/{delegation_id}")
async def remove_delegation(delegation_id: str, request: Request):
    actor = current_actor(request) or {}
    d = await db[DELEG_COL].find_one({"delegation_id": delegation_id}, {"_id": 0})
    if not d:
        raise HTTPException(status_code=404, detail="Delegation not found")
    if d["employee_id"] != str(actor.get("employee_id") or "") and not _is_route_admin(actor):
        raise HTTPException(status_code=403, detail="Not yours to remove")
    await db[DELEG_COL].delete_one({"delegation_id": delegation_id})
    return {"ok": True}


@router.get("/responses/{response_id}/route-history")
async def route_history(response_id: str, request: Request):
    """pt.481 — full audit trail: submitted → approved / returned (with comments) → scored, plus reminders and stand-ins."""
    actor = current_actor(request) or {}
    r = await db.responses.find_one({"response_id": response_id}, {"_id": 0, "route": 1, "route_history": 1, "employee_id": 1, "employee_name": 1, "status": 1, "form_id": 1, "submitted_at": 1})
    if not r:
        raise HTTPException(status_code=404, detail="Response not found")
    me = str(actor.get("employee_id") or "")
    reviewers = {i for s in (r.get("route") or {}).get("steps", []) for i in (s.get("reviewer_ids") or [])}
    if not (_is_route_admin(actor) or actor.get("role") in ("hr", "superadmin", "director", "coo", "chairman") or me == r.get("employee_id") or me in reviewers):
        raise HTTPException(status_code=403, detail="Not allowed to view this trail")
    hist = list(r.get("route_history") or [])
    if not hist:   # legacy / pre-pt.481 responses — rebuild from the step states
        if r.get("submitted_at"):
            hist.append({"event": "submitted", "at": str(r["submitted_at"]), "by": r.get("employee_id"), "by_name": r.get("employee_name")})
        for s in (r.get("route") or {}).get("steps", []):
            if s.get("status") in ("approved", "returned"):
                hist.append({"event": s["status"], "at": s.get("acted_at"), "by": s.get("acted_by"), "by_name": s.get("acted_by_name"), "step_label": s.get("label"), "comment": s.get("comment")})
    return {"response_id": response_id, "status": r.get("status"), "route": r.get("route"), "history": hist}


# ───────────────────────── queue + actions ─────────────────────────
@router.get("/forms/{form_id}/next-approver/{employee_id}")
async def form_next_approver(form_id: str, employee_id: str, request: Request):
    """Who step 1 resolves to for this employee (shown on the fill screen). routed=False → legacy role chain applies."""
    actor = current_actor(request)
    if actor and str(actor.get("employee_id")) != str(employee_id) and actor.get("role") not in ("hr", "superadmin"):
        raise HTTPException(status_code=403, detail="Not your form")
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0, "review_route": 1})
    if not form or form.get("review_route") is None:
        return {"routed": False}
    steps = form["review_route"].get("steps") or []
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "password": 0})
    for step in steps:
        ids, names = await resolve_step(step, employee or {})
        if ids:
            return {"routed": True, "name": ", ".join(names), "role": step["label"], "summary": form["review_route"].get("summary")}
    return {"routed": True, "name": "HR", "role": "Direct to HR", "summary": form["review_route"].get("summary")}


@router.get("/responses/route-queue/{employee_id}")
async def route_queue(employee_id: str, request: Request):
    actor = current_actor(request)
    if actor and str(actor.get("employee_id")) != str(employee_id) and actor.get("role") not in ("hr", "superadmin"):
        raise HTTPException(status_code=403, detail="You can only see your own queue")
    standing_in = {d["employee_id"]: d.get("employee_name") or d["employee_id"] for d in await active_delegations(delegate_id=employee_id)}   # pt.481
    out = []
    async for r in db.responses.find({"status": "in_route", "pending_reviewer_ids": {"$in": [employee_id] + list(standing_in.keys())}}, {"_id": 0, "answers": 0}).sort("submitted_at", 1):
        route = r.get("route") or {}
        cur = route.get("current")
        if cur is None:
            continue
        form = await db.forms.find_one({"form_id": r["form_id"]}, {"_id": 0, "form_id": 1, "title": 1, "form_type": 1})
        emp = await db.users.find_one({"employee_id": r["employee_id"]}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1})
        done = [{"label": s["label"], "by": s.get("acted_by_name"), "at": s.get("acted_at"), "comment": s.get("comment")} for s in route["steps"][:cur] if s.get("status") == "approved"]
        mine = employee_id in (route["steps"][cur].get("reviewer_ids") or [])
        principal = None if mine else next((standing_in[p] for p in route["steps"][cur].get("reviewer_ids") or [] if p in standing_in), None)
        out.append({"response_id": r["response_id"], "form": form, "employee": emp or {"employee_id": r["employee_id"], "name": r.get("employee_name")},
                    "submitted_at": str(r.get("submitted_at") or ""), "comments": r.get("comments"), "total_score": r.get("total_score"),
                    "step": {"index": cur, "label": route["steps"][cur]["label"], "is_final": cur == route.get("final_step"), "of": len(route["steps"]),
                             "since": route["steps"][cur].get("entered_at"), "reminded_at": route["steps"][cur].get("reminded_at")},
                    "route_name": route.get("name"), "approved_so_far": done, "on_behalf_of": principal})
    return out


@router.post("/responses/{response_id}/route-action")
async def route_action(response_id: str, body: RouteAction, request: Request):
    actor = current_actor(request)
    if actor and str(actor.get("employee_id")) != str(body.actor_id) and actor.get("role") not in ("hr", "superadmin"):
        raise HTTPException(status_code=403, detail="You can only act as yourself")
    r = await db.responses.find_one({"response_id": response_id})
    if not r or not r.get("route"):
        raise HTTPException(status_code=404, detail="Routed response not found")
    route = r["route"]
    cur = route.get("current")
    if r.get("status") != "in_route" or cur is None:
        raise HTTPException(status_code=400, detail="This form is not waiting for approval")
    reviewers = route["steps"][cur].get("reviewer_ids") or []
    on_behalf_of = None
    if body.actor_id not in reviewers:
        deleg = next((d for d in await active_delegations(principal_ids=reviewers, delegate_id=body.actor_id)), None)   # pt.481 — stand-in
        if not deleg:
            raise HTTPException(status_code=403, detail="It is not your turn on this form")
        on_behalf_of = deleg.get("employee_name") or deleg["employee_id"]
    if body.action not in ("approve", "return"):
        raise HTTPException(status_code=400, detail="action must be approve or return")
    u = await db.users.find_one({"employee_id": body.actor_id}, {"_id": 0, "name": 1})
    now = datetime.utcnow()
    step = route["steps"][cur]
    form = await db.forms.find_one({"form_id": r["form_id"]}, {"_id": 0}) or {}
    if body.action == "return":
        if not (body.comment or "").strip():
            raise HTTPException(status_code=400, detail="Say what should be changed when returning a form")
        step.update(status="returned", acted_by=body.actor_id, acted_by_name=(u or {}).get("name"), acted_at=now.isoformat(), comment=body.comment.strip(), on_behalf_of=on_behalf_of)
        route["current"] = None
        await db.responses.update_one({"response_id": response_id}, {"$set": {"route": route, "status": "returned", "pending_reviewer_ids": [], "returned_comment": body.comment.strip(),
                                                                              "returned_by": body.actor_id, "returned_at": now, "updated_at": now},
                                                                     "$push": {"route_history": _hist("returned", body.actor_id, (u or {}).get("name"), step.get("label"), body.comment.strip(), on_behalf_of)}})
        try:
            await create_bulk_notifications(employee_ids=[r["employee_id"]], title="Form returned to you",
                                            message=f"'{form.get('title', 'Your form')}' was returned by {(u or {}).get('name') or body.actor_id}: {body.comment.strip()} — please update and resubmit.",
                                            notification_type="form_route", reference_type="response", reference_id=response_id)
        except Exception as e:  # noqa: BLE001
            logger.warning("[form-route] return bell failed: %s", e)
        return {"ok": True, "status": "returned"}
    if cur == route.get("final_step"):
        raise HTTPException(status_code=400, detail="The last step scores the form — open it as a review instead of approving")
    step.update(status="approved", acted_by=body.actor_id, acted_by_name=(u or {}).get("name"), acted_at=now.isoformat(), comment=(body.comment or "").strip() or None, on_behalf_of=on_behalf_of)
    nxt = next((i for i in range(cur + 1, len(route["steps"])) if route["steps"][i]["status"] == "pending"), None)
    route["current"] = nxt
    if nxt is not None:
        route["steps"][nxt]["entered_at"] = now.isoformat()
    fields: Dict[str, Any] = {"route": route, "updated_at": now, "pending_reviewer_ids": _pending_ids(route) if nxt is not None else []}
    if nxt is None:
        fields.update(status="approved", approved_at=now, approved_by=body.actor_id)
    await db.responses.update_one({"response_id": response_id}, {"$set": fields, "$push": {"route_history": _hist("approved", body.actor_id, (u or {}).get("name"), step.get("label"), (body.comment or "").strip() or None, on_behalf_of)}})
    if nxt is not None:
        await _notify_reviewers({**r, **fields}, form, route["steps"][nxt], nxt == route.get("final_step"))
    return {"ok": True, "status": fields.get("status", "in_route"), "next_step": route["steps"][nxt]["label"] if nxt is not None else None}
