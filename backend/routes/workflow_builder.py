"""Custom Workflow Builder (v213.178).

A no-code engine that lets SuperAdmin / HR design generic "Request" workflows:
  - a custom REQUEST FORM (fields the requester fills),
  - a multi-step APPROVAL CHAIN (each step routed to a role or a specific person),
  - AUTOMATION RULES ("when submitted / approved / rejected / completed → notify …").

Employees submit requests against an active workflow; each request walks the approval
chain. Approvers act (approve / reject) from their inbox; automation fires in-app
notifications at each lifecycle event.

Collections
  workflow_definitions  — the templates built by admins (status draft|active|archived)
  workflow_requests     — live instances submitted by employees

Routing (per user choice): SuperAdmin + HR build; approver steps resolve by RBAC role
(canonical SYSTEM_ROLES) or a named person. Role steps prefer same-branch holders of
the role, falling back to all holders.

All ids are uuid4 (no ObjectId) and every read projects out `_id`, so responses are
JSON-clean. Timestamps stored as UTC ISO strings; display uses UAE (+4) where shown.
"""
from __future__ import annotations

import uuid
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from database import db
from helpers.permissions import is_full_access, SYSTEM_ROLES
from helpers.notifications import create_notification

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/workflows", tags=["Workflow Builder"])

# Roles that are stationed at a single branch — role-routing prefers same-branch holders.
_BRANCH_LEVEL_ROLES = {"manager", "director", "hod"}
_BUILDER_ROLES = {"superadmin", "hr"}
_FIELD_TYPES = {"text", "textarea", "number", "date", "select", "checkbox"}
_TRIGGERS = {"on_submit", "on_approve", "on_reject", "on_complete"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _gst(ts: Optional[str] = None) -> str:
    """ISO/UTC → DD/MM/YYYY HH:MM GST display."""
    try:
        dt = datetime.fromisoformat((ts or _now_iso()).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except Exception:
        dt = datetime.now(timezone.utc)
    return (dt.astimezone(timezone.utc) + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M GST")


async def _get_user(employee_id: str) -> Optional[dict]:
    if not employee_id:
        return None
    return await db.users.find_one(
        {"employee_id": str(employee_id)},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "branch": 1, "is_active": 1},
    )


def _can_build(user: Optional[dict]) -> bool:
    if not user:
        return False
    if is_full_access(user.get("employee_id", ""), user.get("role", "")):
        return True
    return (user.get("role") or "").strip().lower() in _BUILDER_ROLES


async def _resolve_step_approvers(step: dict, submitter_branch: str) -> Dict[str, Any]:
    """Return {ids:[...], names:[...]} for a step's approver_type role|user."""
    atype = (step.get("approver_type") or "role").lower()
    if atype == "user":
        uid = step.get("approver_user_id")
        if not uid:
            return {"ids": [], "names": []}
        u = await _get_user(str(uid))
        if not u or u.get("is_active") is False:
            return {"ids": [str(uid)], "names": [step.get("approver_user_name") or str(uid)]}
        return {"ids": [u["employee_id"]], "names": [u.get("name") or u["employee_id"]]}

    role = (step.get("approver_role") or "").strip().lower()
    if not role:
        return {"ids": [], "names": []}
    holders = await db.users.find(
        {"role": role, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1},
    ).to_list(1000)
    if role in _BRANCH_LEVEL_ROLES and submitter_branch:
        same = [h for h in holders if (h.get("branch_id") or "").upper() == submitter_branch.upper()]
        if same:
            holders = same
    return {
        "ids": [h["employee_id"] for h in holders],
        "names": [h.get("name") or h["employee_id"] for h in holders],
    }


# ───────────────────────── Pydantic models ─────────────────────────
class FormField(BaseModel):
    key: str
    label: str
    type: str = "text"
    required: bool = False
    options: List[str] = []
    placeholder: str = ""


class Step(BaseModel):
    id: Optional[str] = None
    name: str = "Approval"
    approver_type: str = "role"          # role | user
    approver_role: Optional[str] = None
    approver_user_id: Optional[str] = None
    approver_user_name: Optional[str] = None
    sla_hours: Optional[int] = None
    escalate_to_type: Optional[str] = None     # none | role | user
    escalate_to_role: Optional[str] = None
    escalate_to_user_id: Optional[str] = None
    allow_reject: bool = True


class AutomationAction(BaseModel):
    type: str = "notify"                  # notify | assign | set_status | set_user_field | create_ticket
    target_type: str = "role"             # role | user | submitter   (notify / assign)
    target_role: Optional[str] = None
    target_user_id: Optional[str] = None
    message: str = ""
    # set_status
    status_label: Optional[str] = None
    # set_user_field
    field: Optional[str] = None
    value: Optional[str] = None
    value_from: Optional[str] = None      # a form_data key to copy from
    # create_ticket
    ticket_category: Optional[str] = None     # IT | Operations | Maintenance | ...
    ticket_priority: Optional[str] = None     # critical | high | medium | low
    ticket_title: Optional[str] = None


class AutomationRule(BaseModel):
    id: Optional[str] = None
    name: str = "Rule"
    trigger: str = "on_submit"
    actions: List[AutomationAction] = []


class WorkflowDefinitionIn(BaseModel):
    employee_id: str
    name: str
    description: str = ""
    request_type: str = "General Request"
    icon: str = "git-branch"
    status: str = "draft"                 # draft | active | archived
    form_fields: List[FormField] = []
    steps: List[Step] = []
    automation_rules: List[AutomationRule] = []
    canvas: Dict[str, Any] = {}
    submit_roles: List[str] = []          # empty = all active employees


class StatusIn(BaseModel):
    employee_id: str
    status: str


class RequestIn(BaseModel):
    employee_id: str
    workflow_id: str
    title: str = ""
    form_data: Dict[str, Any] = {}


class ActionIn(BaseModel):
    employee_id: str
    action: str                           # approve | reject
    comment: str = ""


# ───────────────────────── Definition CRUD ─────────────────────────
@router.get("/meta")
async def workflow_meta():
    """Static metadata for the builder UI."""
    return {
        "roles": SYSTEM_ROLES,
        "field_types": sorted(_FIELD_TYPES),
        "triggers": sorted(_TRIGGERS),
        "trigger_labels": {
            "on_submit": "When request is submitted",
            "on_approve": "When a step is approved",
            "on_reject": "When request is rejected",
            "on_complete": "When request is fully approved",
        },
        "action_types": ["notify", "assign", "set_status", "set_user_field", "create_ticket"],
        "action_labels": {
            "notify": "Notify someone",
            "assign": "Assign the request",
            "set_status": "Set a status label",
            "set_user_field": "Update an employee field",
            "create_ticket": "Open a Helpdesk ticket",
        },
        "ticket_categories": ["IT", "Operations", "Maintenance", "Inventory-Gold", "HR", "Finance"],
        "ticket_priorities": ["critical", "high", "medium", "low"],
        "escalate_types": ["none", "role", "user"],
    }


@router.get("/definitions")
async def list_definitions(employee_id: str = Query(...), include_archived: bool = False):
    user = await _get_user(employee_id)
    if not _can_build(user):
        raise HTTPException(403, "Only SuperAdmin or HR can manage workflows")
    q: dict = {} if include_archived else {"status": {"$ne": "archived"}}
    items = await db.workflow_definitions.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    # attach live request counts
    for w in items:
        w["request_count"] = await db.workflow_requests.count_documents({"workflow_id": w["id"]})
    return {"definitions": items, "count": len(items)}


@router.get("/definitions/{workflow_id}")
async def get_definition(workflow_id: str, employee_id: str = Query(...)):
    user = await _get_user(employee_id)
    if not _can_build(user):
        raise HTTPException(403, "Only SuperAdmin or HR can manage workflows")
    doc = await db.workflow_definitions.find_one({"id": workflow_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Workflow not found")
    return doc


def _validate_def(body: WorkflowDefinitionIn):
    if not body.name.strip():
        raise HTTPException(400, "Workflow name is required")
    if not body.steps:
        raise HTTPException(400, "Add at least one approval step")
    keys = set()
    for f in body.form_fields:
        if not f.key.strip() or not f.label.strip():
            raise HTTPException(400, "Each form field needs a key and a label")
        if f.key in keys:
            raise HTTPException(400, f"Duplicate field key: {f.key}")
        keys.add(f.key)
        if f.type not in _FIELD_TYPES:
            raise HTTPException(400, f"Invalid field type: {f.type}")
        if f.type == "select" and not f.options:
            raise HTTPException(400, f"Select field '{f.label}' needs options")
    for s in body.steps:
        if s.approver_type == "role" and not (s.approver_role or "").strip():
            raise HTTPException(400, f"Step '{s.name}' must pick a role")
        if s.approver_type == "user" and not (s.approver_user_id or "").strip():
            raise HTTPException(400, f"Step '{s.name}' must pick a person")
    for r in body.automation_rules:
        if r.trigger not in _TRIGGERS:
            raise HTTPException(400, f"Invalid automation trigger: {r.trigger}")


@router.post("/definitions")
async def create_definition(body: WorkflowDefinitionIn):
    user = await _get_user(body.employee_id)
    if not _can_build(user):
        raise HTTPException(403, "Only SuperAdmin or HR can create workflows")
    _validate_def(body)
    if body.status not in ("draft", "active", "archived"):
        body.status = "draft"
    wid = str(uuid.uuid4())
    now = _now_iso()
    doc = body.model_dump(exclude={"employee_id"})
    # stamp ids on steps & rules
    for s in doc["steps"]:
        s["id"] = s.get("id") or str(uuid.uuid4())
    for r in doc["automation_rules"]:
        r["id"] = r.get("id") or str(uuid.uuid4())
    doc.update({
        "id": wid,
        "created_by": user["employee_id"],
        "created_by_name": user.get("name") or user["employee_id"],
        "created_at": now,
        "updated_at": now,
    })
    await db.workflow_definitions.insert_one(doc)
    doc.pop("_id", None)
    logger.info(f"[workflow] created '{doc['name']}' ({wid}) by {user['employee_id']}")
    return {"ok": True, "id": wid, "definition": doc}


@router.put("/definitions/{workflow_id}")
async def update_definition(workflow_id: str, body: WorkflowDefinitionIn):
    user = await _get_user(body.employee_id)
    if not _can_build(user):
        raise HTTPException(403, "Only SuperAdmin or HR can edit workflows")
    existing = await db.workflow_definitions.find_one({"id": workflow_id}, {"_id": 0, "id": 1})
    if not existing:
        raise HTTPException(404, "Workflow not found")
    _validate_def(body)
    doc = body.model_dump(exclude={"employee_id"})
    for s in doc["steps"]:
        s["id"] = s.get("id") or str(uuid.uuid4())
    for r in doc["automation_rules"]:
        r["id"] = r.get("id") or str(uuid.uuid4())
    if doc.get("status") not in ("draft", "active", "archived"):
        doc["status"] = "draft"
    doc["updated_at"] = _now_iso()
    await db.workflow_definitions.update_one({"id": workflow_id}, {"$set": doc})
    saved = await db.workflow_definitions.find_one({"id": workflow_id}, {"_id": 0})
    return {"ok": True, "definition": saved}


@router.post("/definitions/{workflow_id}/status")
async def set_status(workflow_id: str, body: StatusIn):
    user = await _get_user(body.employee_id)
    if not _can_build(user):
        raise HTTPException(403, "Only SuperAdmin or HR can change workflow status")
    if body.status not in ("draft", "active", "archived"):
        raise HTTPException(400, "Invalid status")
    res = await db.workflow_definitions.update_one(
        {"id": workflow_id}, {"$set": {"status": body.status, "updated_at": _now_iso()}})
    if not res.matched_count:
        raise HTTPException(404, "Workflow not found")
    return {"ok": True, "status": body.status}


# ───────────────────────── Requests ─────────────────────────
@router.get("/catalog")
async def request_catalog(employee_id: str = Query(...)):
    """Active workflows the given user is allowed to submit."""
    user = await _get_user(employee_id)
    if not user:
        raise HTTPException(404, "User not found")
    role = (user.get("role") or "").lower()
    items = await db.workflow_definitions.find(
        {"status": "active"},
        {"_id": 0, "id": 1, "name": 1, "description": 1, "request_type": 1, "icon": 1,
         "form_fields": 1, "steps": 1, "submit_roles": 1},
    ).sort("name", 1).to_list(500)
    allowed = []
    for w in items:
        sr = [r.lower() for r in (w.get("submit_roles") or [])]
        if sr and role not in sr and not is_full_access(user["employee_id"], role):
            continue
        w["step_count"] = len(w.get("steps") or [])
        allowed.append(w)
    return {"catalog": allowed, "count": len(allowed)}


_PROTECTED_USER_FIELDS = {"_id", "id", "employee_id", "password", "password_hash",
                          "role", "is_active", "username", "branch_id"}


async def _create_ticket_from_request(act: dict, request: dict) -> str:
    """Open a Helpdesk ticket from a workflow request (best-effort)."""
    from routes.tickets import generate_ticket_number, TICKET_PRIORITIES
    now = datetime.now(timezone.utc)
    priority = (act.get("ticket_priority") or "medium").lower()
    if priority not in TICKET_PRIORITIES:
        priority = "medium"
    res_hours = TICKET_PRIORITIES[priority]["resolution_hours"]
    resp_hours = TICKET_PRIORITIES[priority]["response_hours"]
    tn = await generate_ticket_number()
    desc_lines = [f"{k}: {v}" for k, v in (request.get("form_data") or {}).items()]
    desc = (f"Auto-created from workflow '{request.get('workflow_name')}' "
            f"(request {request.get('id')}).\n" + "\n".join(desc_lines))
    doc = {
        "ticket_id": tn, "ticket_number": tn,
        "title": (act.get("ticket_title") or request.get("title") or request.get("workflow_name") or "Request")[:200],
        "description": desc,
        "category": act.get("ticket_category") or "IT",
        "type_code": "WF999", "type_name": "Workflow auto-ticket",
        "priority": priority, "status": "open",
        "routed_to_department": None,
        "store_id": request.get("branch"), "store_name": request.get("branch"),
        "device_id": None, "device_name": None,
        "created_by": request.get("submitted_by"),
        "created_by_name": request.get("submitted_by_name"),
        "pending_approval_by": None, "pending_approval_by_name": None,
        "approved_by": None, "approved_by_name": None, "approved_at": None,
        "assigned_to": None, "assigned_to_name": None, "assigned_by": None, "assigned_at": None,
        "escalation_level": 0, "escalation_history": [],
        "sla_response_due": now + timedelta(hours=resp_hours),
        "sla_resolution_due": now + timedelta(hours=res_hours),
        "sla_breached": False,
        "created_at": now, "updated_at": now,
        "first_response_at": None, "resolved_at": None, "closed_at": None,
        "resolution_notes": None, "root_cause": None,
        "store_confirmed": False, "store_confirmed_at": None,
        "store_feedback": None, "store_rating": None,
        "attachments": [], "tags": ["workflow"],
        "source_workflow_request": request.get("id"),
    }
    await db.tickets.insert_one(doc)
    return tn


async def _run_automation(definition: dict, request: dict, trigger: str):
    """Fire every automation rule whose trigger matches. Supports notify / assign /
    set_status / set_user_field / create_ticket. Request-level changes (assignee,
    custom_status, linked ticket) are persisted and merged into the live request dict.
    Automations must never break the request flow."""
    submitter_id = request.get("submitted_by")
    title = f"Workflow · {request.get('workflow_name')}"
    ref = {"reference_type": "workflow_request", "reference_id": request["id"]}
    patch: dict = {}
    for rule in definition.get("automation_rules") or []:
        if rule.get("trigger") != trigger:
            continue
        for act in rule.get("actions") or []:
            atype = (act.get("type") or "notify").lower()
            try:
                if atype == "notify":
                    msg = act.get("message") or f"{request.get('workflow_name')}: {request.get('title')}"
                    tgt = (act.get("target_type") or "role").lower()
                    if tgt == "submitter" and submitter_id:
                        await create_notification(title=title, message=msg, notification_type="workflow",
                                                  recipient_employee_id=submitter_id, **ref)
                    elif tgt == "user" and act.get("target_user_id"):
                        await create_notification(title=title, message=msg, notification_type="workflow",
                                                  recipient_employee_id=str(act["target_user_id"]), **ref)
                    elif tgt == "role" and act.get("target_role"):
                        await create_notification(title=title, message=msg, notification_type="workflow",
                                                  recipient_role=(act["target_role"] or "").lower(), **ref)
                elif atype == "assign":
                    ttype = act.get("target_type") if act.get("target_type") in ("role", "user") else "role"
                    resolved = await _resolve_step_approvers(
                        {"approver_type": ttype, "approver_role": act.get("target_role"),
                         "approver_user_id": act.get("target_user_id")}, request.get("branch") or "")
                    if resolved["ids"]:
                        patch["assignee"] = resolved["ids"][0]
                        patch["assignee_name"] = resolved["names"][0]
                        await create_notification(
                            title=f"Assigned · {request.get('workflow_name')}",
                            message=f"You have been assigned '{request.get('title')}'.",
                            notification_type="workflow", recipient_employee_id=resolved["ids"][0], **ref)
                elif atype == "set_status":
                    if act.get("status_label"):
                        patch["custom_status"] = act["status_label"]
                elif atype == "set_user_field":
                    field = (act.get("field") or "").strip()
                    target = str(act.get("target_user_id") or submitter_id or "")
                    if field and field not in _PROTECTED_USER_FIELDS and target:
                        val = act.get("value")
                        if act.get("value_from"):
                            val = (request.get("form_data") or {}).get(act["value_from"], val)
                        await db.users.update_one({"employee_id": target}, {"$set": {field: val}})
                elif atype == "create_ticket":
                    tn = await _create_ticket_from_request(act, request)
                    patch["linked_ticket_id"] = tn
                    if submitter_id:
                        await create_notification(
                            title=f"Ticket opened · {tn}",
                            message=f"A Helpdesk ticket {tn} was opened for '{request.get('title')}'.",
                            notification_type="workflow", recipient_employee_id=submitter_id, **ref)
            except Exception as e:
                logger.warning(f"[workflow] automation '{atype}' failed: {e}")
    if patch:
        try:
            await db.workflow_requests.update_one({"id": request["id"]}, {"$set": patch})
            request.update(patch)
        except Exception as e:
            logger.warning(f"[workflow] automation patch persist failed: {e}")


async def _notify_step_approvers(request: dict, step_state: dict):
    for aid in step_state.get("resolved_approver_ids") or []:
        try:
            await create_notification(
                title=f"Approval needed · {request.get('workflow_name')}",
                message=f"{request.get('submitted_by_name')} submitted '{request.get('title')}' "
                        f"— your approval is needed ({step_state.get('name')}).",
                notification_type="workflow_approval",
                recipient_employee_id=aid,
                reference_type="workflow_request", reference_id=request["id"])
        except Exception as e:
            logger.warning(f"[workflow] approver notify failed: {e}")


@router.post("/requests")
async def submit_request(body: RequestIn):
    user = await _get_user(body.employee_id)
    if not user:
        raise HTTPException(404, "User not found")
    wf = await db.workflow_definitions.find_one({"id": body.workflow_id}, {"_id": 0})
    if not wf:
        raise HTTPException(404, "Workflow not found")
    if wf.get("status") != "active":
        raise HTTPException(400, "This workflow is not active")
    role = (user.get("role") or "").lower()
    sr = [r.lower() for r in (wf.get("submit_roles") or [])]
    if sr and role not in sr and not is_full_access(user["employee_id"], role):
        raise HTTPException(403, "You are not allowed to submit this request")

    # validate required fields
    for f in wf.get("form_fields") or []:
        if f.get("required") and not str(body.form_data.get(f["key"], "")).strip():
            raise HTTPException(400, f"'{f['label']}' is required")

    branch = user.get("branch_id") or user.get("branch") or ""
    now_pre = _now_iso()
    steps_state = []
    for idx, s in enumerate(wf.get("steps") or []):
        resolved = await _resolve_step_approvers(s, branch)
        steps_state.append({
            "step_id": s.get("id"),
            "name": s.get("name"),
            "approver_type": s.get("approver_type"),
            "approver_role": s.get("approver_role"),
            "resolved_approver_ids": resolved["ids"],
            "resolved_approver_names": resolved["names"],
            "sla_hours": s.get("sla_hours"),
            "escalate_to_type": s.get("escalate_to_type"),
            "escalate_to_role": s.get("escalate_to_role"),
            "escalate_to_user_id": s.get("escalate_to_user_id"),
            "status": "pending" if idx == 0 else "waiting",
            "started_at": now_pre if idx == 0 else None,
            "escalated": False,
            "acted_by": None, "acted_by_name": None, "comment": None, "acted_at": None,
        })

    rid = str(uuid.uuid4())
    now = _now_iso()
    title = body.title.strip() or wf.get("request_type") or wf.get("name")
    req = {
        "id": rid,
        "workflow_id": wf["id"],
        "workflow_name": wf.get("name"),
        "request_type": wf.get("request_type"),
        "title": title,
        "form_data": body.form_data,
        "submitted_by": user["employee_id"],
        "submitted_by_name": user.get("name") or user["employee_id"],
        "branch": branch,
        "assignee": None, "assignee_name": None,
        "custom_status": None, "linked_ticket_id": None,
        "status": "pending" if steps_state else "approved",
        "current_step": 0,
        "steps_state": steps_state,
        "history": [{"action": "submitted", "by": user["employee_id"],
                     "by_name": user.get("name"), "at": now, "comment": ""}],
        "created_at": now,
        "updated_at": now,
    }
    await db.workflow_requests.insert_one(req)
    req.pop("_id", None)

    await _run_automation(wf, req, "on_submit")
    if steps_state:
        await _notify_step_approvers(req, steps_state[0])
    else:
        await _run_automation(wf, req, "on_complete")
    logger.info(f"[workflow] request {rid} submitted by {user['employee_id']} on {wf['name']}")
    return {"ok": True, "id": rid, "request": req}


@router.get("/requests")
async def list_requests(employee_id: str = Query(...),
                        scope: str = Query("mine"),
                        status: Optional[str] = None):
    """scope = mine (submitted by me) | approvals (pending my action) | all (builders)."""
    user = await _get_user(employee_id)
    if not user:
        raise HTTPException(404, "User not found")
    q: dict = {}
    if scope == "mine":
        q["submitted_by"] = user["employee_id"]
    elif scope == "approvals":
        q["status"] = "pending"
        q["steps_state"] = {"$elemMatch": {
            "status": "pending", "resolved_approver_ids": user["employee_id"]}}
    elif scope == "all":
        if not _can_build(user):
            raise HTTPException(403, "Only SuperAdmin or HR can view all requests")
    if status and scope != "approvals":
        q["status"] = status
    items = await db.workflow_requests.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return {"requests": items, "count": len(items)}


@router.get("/requests/pending-count")
async def pending_count(employee_id: str = Query(...)):
    user = await _get_user(employee_id)
    if not user:
        return {"count": 0}
    n = await db.workflow_requests.count_documents({
        "status": "pending",
        "steps_state": {"$elemMatch": {"status": "pending", "resolved_approver_ids": user["employee_id"]}},
    })
    return {"count": n}


@router.get("/requests/{request_id}")
async def get_request(request_id: str, employee_id: str = Query(...)):
    user = await _get_user(employee_id)
    if not user:
        raise HTTPException(404, "User not found")
    req = await db.workflow_requests.find_one({"id": request_id}, {"_id": 0})
    if not req:
        raise HTTPException(404, "Request not found")
    is_approver = any(user["employee_id"] in (st.get("resolved_approver_ids") or [])
                      for st in req.get("steps_state") or [])
    if not (req.get("submitted_by") == user["employee_id"] or is_approver or _can_build(user)):
        raise HTTPException(403, "Not allowed to view this request")
    return req


@router.post("/requests/{request_id}/action")
async def act_on_request(request_id: str, body: ActionIn):
    user = await _get_user(body.employee_id)
    if not user:
        raise HTTPException(404, "User not found")
    if body.action not in ("approve", "reject"):
        raise HTTPException(400, "action must be approve or reject")
    req = await db.workflow_requests.find_one({"id": request_id}, {"_id": 0})
    if not req:
        raise HTTPException(404, "Request not found")
    if req.get("status") != "pending":
        raise HTTPException(400, f"Request already {req.get('status')}")

    idx = req.get("current_step", 0)
    steps = req.get("steps_state") or []
    if idx >= len(steps):
        raise HTTPException(400, "No pending step")
    cur = steps[idx]
    allowed_ids = cur.get("resolved_approver_ids") or []
    if user["employee_id"] not in allowed_ids and not is_full_access(user["employee_id"], user.get("role", "")):
        raise HTTPException(403, "You are not an approver for this step")

    now = _now_iso()
    cur["acted_by"] = user["employee_id"]
    cur["acted_by_name"] = user.get("name") or user["employee_id"]
    cur["comment"] = body.comment
    cur["acted_at"] = now
    wf = await db.workflow_definitions.find_one({"id": req["workflow_id"]}, {"_id": 0})

    if body.action == "reject":
        cur["status"] = "rejected"
        req["status"] = "rejected"
        req["history"].append({"action": "rejected", "by": user["employee_id"],
                               "by_name": user.get("name"), "at": now, "comment": body.comment,
                               "step": cur.get("name")})
        await db.workflow_requests.update_one({"id": request_id}, {"$set": {
            "status": "rejected", "current_step": idx,
            "steps_state": steps, "history": req["history"], "updated_at": now}})
        if wf:
            await _run_automation(wf, req, "on_reject")
        try:
            await create_notification(
                title=f"Request rejected · {req.get('workflow_name')}",
                message=f"Your request '{req.get('title')}' was rejected by {user.get('name')}"
                        + (f": {body.comment}" if body.comment else "."),
                notification_type="workflow", recipient_employee_id=req["submitted_by"],
                reference_type="workflow_request", reference_id=request_id)
        except Exception:
            pass
        return {"ok": True, "status": "rejected"}

    # approve
    cur["status"] = "approved"
    req["history"].append({"action": "approved", "by": user["employee_id"],
                           "by_name": user.get("name"), "at": now, "comment": body.comment,
                           "step": cur.get("name")})
    if wf:
        await _run_automation(wf, req, "on_approve")

    nxt = idx + 1
    if nxt < len(steps):
        steps[nxt]["status"] = "pending"
        steps[nxt]["started_at"] = now
        steps[nxt]["escalated"] = False
        req["current_step"] = nxt
        req["status"] = "pending"
        await db.workflow_requests.update_one({"id": request_id}, {"$set": {
            "current_step": nxt, "status": "pending",
            "steps_state": steps, "history": req["history"], "updated_at": now}})
        await _notify_step_approvers(req, steps[nxt])
        return {"ok": True, "status": "pending", "advanced_to": steps[nxt]["name"]}

    # final step approved → completed
    req["status"] = "approved"
    await db.workflow_requests.update_one({"id": request_id}, {"$set": {
        "status": "approved", "current_step": idx,
        "steps_state": steps, "history": req["history"], "updated_at": now}})
    if wf:
        await _run_automation(wf, req, "on_complete")
    try:
        await create_notification(
            title=f"Request approved · {req.get('workflow_name')}",
            message=f"Your request '{req.get('title')}' has been fully approved.",
            notification_type="workflow", recipient_employee_id=req["submitted_by"],
            reference_type="workflow_request", reference_id=request_id)
    except Exception:
        pass
    return {"ok": True, "status": "approved"}


@router.post("/requests/{request_id}/cancel")
async def cancel_request(request_id: str, body: ActionIn):
    user = await _get_user(body.employee_id)
    if not user:
        raise HTTPException(404, "User not found")
    req = await db.workflow_requests.find_one({"id": request_id}, {"_id": 0, "submitted_by": 1, "status": 1, "history": 1})
    if not req:
        raise HTTPException(404, "Request not found")
    if req.get("submitted_by") != user["employee_id"] and not _can_build(user):
        raise HTTPException(403, "Only the requester can cancel")
    if req.get("status") != "pending":
        raise HTTPException(400, f"Cannot cancel a {req.get('status')} request")
    now = _now_iso()
    hist = req.get("history") or []
    hist.append({"action": "cancelled", "by": user["employee_id"],
                 "by_name": user.get("name"), "at": now, "comment": body.comment})
    await db.workflow_requests.update_one({"id": request_id}, {"$set": {
        "status": "cancelled", "history": hist, "updated_at": now}})
    return {"ok": True, "status": "cancelled"}



# ───────────────────────── SLA escalation scheduler ─────────────────────────
import asyncio  # noqa: E402

_SLA_CHECK_INTERVAL_SEC = 300  # scan every 5 minutes
_sla_task = None


async def _sla_escalate_once():
    """Scan pending requests; for the active step, if it has an SLA and has been
    pending longer than sla_hours without being escalated, notify the escalation
    target (or re-ping the approvers) once and mark it escalated."""
    now = datetime.now(timezone.utc)
    cursor = db.workflow_requests.find(
        {"status": "pending"},
        {"_id": 0, "id": 1, "workflow_name": 1, "title": 1, "current_step": 1,
         "steps_state": 1, "branch": 1, "submitted_by_name": 1})
    breached = 0
    async for req in cursor:
        steps = req.get("steps_state") or []
        idx = req.get("current_step", 0)
        if idx >= len(steps):
            continue
        cur = steps[idx]
        sla = cur.get("sla_hours")
        if not sla or cur.get("escalated") or cur.get("status") != "pending":
            continue
        started = cur.get("started_at")
        if not started:
            continue
        try:
            sdt = datetime.fromisoformat(str(started).replace("Z", "+00:00"))
            if sdt.tzinfo is None:
                sdt = sdt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if (now - sdt) < timedelta(hours=float(sla)):
            continue

        # SLA breached — resolve escalation recipients
        etype = (cur.get("escalate_to_type") or "none").lower()
        recipients: List[str] = []
        role_recipient = None
        if etype == "user" and cur.get("escalate_to_user_id"):
            recipients = [str(cur["escalate_to_user_id"])]
        elif etype == "role" and cur.get("escalate_to_role"):
            role_recipient = (cur["escalate_to_role"] or "").lower()
        else:
            recipients = list(cur.get("resolved_approver_ids") or [])  # re-ping approvers

        msg = (f"SLA breached ({sla}h) on '{req.get('title')}' at step "
               f"'{cur.get('name')}'. Please action it.")
        try:
            if role_recipient:
                await create_notification(
                    title=f"⏰ SLA breach · {req.get('workflow_name')}", message=msg,
                    notification_type="workflow_escalation", recipient_role=role_recipient,
                    reference_type="workflow_request", reference_id=req["id"])
            for rid in recipients:
                await create_notification(
                    title=f"⏰ SLA breach · {req.get('workflow_name')}", message=msg,
                    notification_type="workflow_escalation", recipient_employee_id=rid,
                    reference_type="workflow_request", reference_id=req["id"])
            cur["escalated"] = True
            await db.workflow_requests.update_one({"id": req["id"]}, {"$set": {"steps_state": steps}})
            breached += 1
        except Exception as e:
            logger.warning(f"[workflow] escalation failed for {req.get('id')}: {e}")
    if breached:
        logger.info(f"[workflow] SLA escalations sent: {breached}")
    return breached


async def _sla_loop():
    logger.info("[workflow] SLA escalation loop started (5-minute polling)")
    while True:
        try:
            await _sla_escalate_once()
        except Exception as e:
            logger.error(f"[workflow] SLA loop error: {e}")
        await asyncio.sleep(_SLA_CHECK_INTERVAL_SEC)


def start_workflow_sla_scheduler():
    global _sla_task
    _sla_task = asyncio.ensure_future(_sla_loop())
    logger.info("[workflow] SLA escalation task created")
