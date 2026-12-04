"""Advanced Task Management System for Nishka One"""
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional
from datetime import datetime, timezone, timedelta
import uuid

from database import db
from helpers.notifications import create_notification
from helpers.session_auth import actor_id
from helpers.module_scope import resolve_module_scope, build_scope_filter

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])

# Status workflow
STATUSES = ["created", "accepted", "in_progress", "under_review", "approved", "rejected", "cancelled"]
PRIORITIES = ["low", "medium", "high", "critical"]
CATEGORIES = ["general", "inventory", "sales", "hr", "compliance", "operations", "maintenance", "other"]
RECURRENCE = ["daily", "weekly", "biweekly", "monthly"]

# Valid status transitions
TRANSITIONS = {
    "created": ["accepted", "cancelled"],
    "accepted": ["in_progress", "cancelled"],
    "in_progress": ["under_review", "cancelled"],
    "under_review": ["approved", "rejected"],
    "rejected": ["in_progress"],
    "approved": [],
    "cancelled": [],
}


def _plain(v):
    """Task text is shown in the admin portal and in alerts: angle brackets become look-alikes so it can never be read as markup."""
    if isinstance(v, str):
        return v.replace("<", "‹").replace(">", "›")
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


class _TaskText(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _no_markup(cls, v):
        return _plain(v)


class SubtaskModel(_TaskText):
    title: str
    completed: bool = False


class TaskCreate(_TaskText):
    title: str
    description: Optional[str] = None
    assigned_to: Optional[str] = None          # legacy single-assignee (kept for back-compat)
    assignees: Optional[List[str]] = None       # multi-assignee (preferred)
    followers: Optional[List[str]] = None       # observers — notified, can't action
    assigned_by: str
    separate_copies: bool = False               # create one private task copy per assignee
    due_date: Optional[str] = None
    priority: str = "medium"
    category: str = "general"
    branch_id: Optional[str] = None
    department: Optional[str] = None
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None
    subtasks: Optional[List[SubtaskModel]] = None
    dependencies: Optional[List[str]] = None
    tags: Optional[List[str]] = None


class TaskUpdate(_TaskText):
    title: Optional[str] = None
    description: Optional[str] = None
    assigned_to: Optional[str] = None
    assignees: Optional[List[str]] = None
    followers: Optional[List[str]] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    branch_id: Optional[str] = None
    department: Optional[str] = None
    tags: Optional[List[str]] = None


class StatusUpdate(_TaskText):
    status: str
    employee_id: str
    notes: Optional[str] = None


class CommentCreate(_TaskText):
    employee_id: str
    employee_name: Optional[str] = None
    text: str
    mentions: Optional[List[str]] = None


class SubtaskToggle(BaseModel):
    employee_id: str


def _now():
    return datetime.now(timezone.utc).isoformat()


def _log_entry(action, by, details=None):
    return {"action": action, "by": by, "at": _now(), "details": details or ""}


def _as_list(v):
    """Coerce an assignee/follower value (str | list | None) into a clean id list."""
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v if x]
    return [str(v)] if v else []


async def _assigner_name(assigned_by: str) -> str:
    a = await db.users.find_one({"employee_id": assigned_by}, {"_id": 0, "name": 1})
    return a["name"] if a else assigned_by


async def _notify_task(recipients, title: str, message: str):
    """Best-effort 'task' notification to each unique recipient."""
    seen = set()
    for rid in recipients or []:
        rid = str(rid) if rid else ""
        if not rid or rid in seen:
            continue
        seen.add(rid)
        try:
            await create_notification(
                title=title, message=message,
                notification_type="task", recipient_employee_id=rid,
            )
        except Exception:
            pass


# ============ CRUD ============

@router.post("")
async def create_task(task: TaskCreate, request: Request):
    task.assigned_by = actor_id(request)   # the signed-in person, never the name the client sent
    assignees = _as_list(task.assignees) or _as_list(task.assigned_to)
    if not assignees:
        raise HTTPException(status_code=400, detail="At least one assignee is required")
    followers = [f for f in _as_list(task.followers) if f not in assignees]
    now = _now()
    assigner_name = await _assigner_name(task.assigned_by)

    base_subtasks = []
    if task.subtasks:
        for i, st in enumerate(task.subtasks):
            base_subtasks.append({"idx": i, "title": st.title, "completed": False, "completed_at": None, "completed_by": None})

    def _build(assigned_value, group=None):
        doc = {
            "task_id": f"TASK-{uuid.uuid4().hex[:8].upper()}",
            "title": task.title,
            "description": task.description,
            "assigned_to": assigned_value,
            "followers": list(followers),
            "assigned_by": task.assigned_by,
            "due_date": task.due_date,
            "priority": task.priority,
            "category": task.category,
            "branch_id": task.branch_id,
            "department": task.department,
            "status": "created",
            "is_recurring": task.is_recurring,
            "recurrence_pattern": task.recurrence_pattern,
            "subtasks": [dict(st) for st in base_subtasks],
            "dependencies": task.dependencies or [],
            "tags": task.tags or [],
            "comments": [],
            "activity_log": [_log_entry("created", task.assigned_by, f"Task assigned to {', '.join(assigned_value)}")],
            "created_at": now,
            "updated_at": now,
            "accepted_at": None,
            "submitted_at": None,
            "completed_at": None,
        }
        if group:
            doc["bulk_assign_group"] = group
        return doc

    prio = (task.priority or "medium").upper()

    # Mode (b): one private copy per assignee
    if task.separate_copies and len(assignees) > 1:
        created = []
        for emp in assignees:
            doc = _build([emp], group=now)
            await db.tasks.insert_one(doc)
            doc.pop("_id", None)
            created.append(doc)
            await _notify_task([emp], f"New task: {task.title}", f"Assigned by {assigner_name}. Priority: {prio}")
        await _notify_task(followers, f"You're following: {task.title}", f"{assigner_name} assigned this to {len(assignees)} people.")
        return {"message": f"Created {len(created)} task copies", "tasks": created, "count": len(created)}

    # Mode (a): one shared task with multiple assignees
    doc = _build(assignees)
    await db.tasks.insert_one(doc)
    doc.pop("_id", None)
    await _notify_task(assignees, f"New task: {task.title}", f"Assigned by {assigner_name}. Priority: {prio}")
    await _notify_task(followers, f"You're following: {task.title}", f"Assigned by {assigner_name}. Priority: {prio}")
    return doc


@router.get("")
async def list_tasks(
    status: str = Query(None),
    priority: str = Query(None),
    assigned_to: str = Query(None),
    assigned_by: str = Query(None),
    category: str = Query(None),
    branch_id: str = Query(None),
    department: str = Query(None),
    search: str = Query(None),
    employee_id: str = Query(None),
    overdue_only: bool = Query(False),
    skip: int = 0,
    limit: int = 200
):
    query = {}
    if status:
        query["status"] = status if "," not in status else {"$in": status.split(",")}
    if priority:
        query["priority"] = priority
    if assigned_to:
        query["assigned_to"] = assigned_to
    if assigned_by:
        query["assigned_by"] = assigned_by
    if category:
        query["category"] = category
    if branch_id:
        query["branch_id"] = branch_id
    if department:
        query["department"] = department
    if search:
        query["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"task_id": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
        ]
    if overdue_only:
        query["due_date"] = {"$lt": _now()[:10]}
        query["status"] = {"$nin": ["approved", "cancelled"]}

    # Own / Store / All privacy. "Own" = a task assigned to me (single or
    # multi-assignee), created by me, or one I follow. Directors also see their
    # store's tasks (store OR own), matching the Helpdesk pattern.
    scope, branches = await resolve_module_scope(db, employee_id, "task_management")
    own_clause = {"$or": [
        {"assigned_to": employee_id},
        {"assignees": employee_id},
        {"assigned_by": employee_id},
        {"followers": employee_id},
    ]}
    sf = None
    if scope == "branch":
        branch_clause = build_scope_filter(scope, branches, employee_id, [], branch_field="branch_id")
        sf = {"$or": [branch_clause, own_clause]}
    elif scope == "own":
        sf = own_clause
    if sf:
        query = {"$and": [query, sf]} if query else sf

    tasks = await db.tasks.find(query, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.tasks.count_documents(query)
    return {"tasks": tasks, "total": total}


@router.get("/analytics")
async def task_analytics(assigned_by: str = Query(None), branch_id: str = Query(None)):
    match = {}
    if assigned_by:
        match["assigned_by"] = assigned_by
    if branch_id:
        match["branch_id"] = branch_id

    all_tasks = await db.tasks.find(match, {"_id": 0, "status": 1, "priority": 1, "due_date": 1, "assigned_to": 1, "created_at": 1, "completed_at": 1, "category": 1}).to_list(5000)

    total = len(all_tasks)
    by_status = {}
    by_priority = {}
    by_category = {}
    overdue = 0
    today = _now()[:10]

    for t in all_tasks:
        s = t.get("status", "created")
        by_status[s] = by_status.get(s, 0) + 1
        p = t.get("priority", "medium")
        by_priority[p] = by_priority.get(p, 0) + 1
        cat = t.get("category", "general")
        by_category[cat] = by_category.get(cat, 0) + 1
        if t.get("due_date") and t["due_date"] < today and s not in ("approved", "cancelled"):
            overdue += 1

    approved = by_status.get("approved", 0)
    completion_rate = round((approved / total * 100) if total > 0 else 0, 1)

    # Top assignees
    assignee_map = {}
    for t in all_tasks:
        aid = t.get("assigned_to", "")
        # Handle old tasks where assigned_to might be a list
        if isinstance(aid, list):
            aid = aid[0] if aid else ""
        if aid not in assignee_map:
            assignee_map[aid] = {"total": 0, "approved": 0}
        assignee_map[aid]["total"] += 1
        if t.get("status") == "approved":
            assignee_map[aid]["approved"] += 1

    top_assignees = []
    for eid, data in sorted(assignee_map.items(), key=lambda x: x[1]["total"], reverse=True)[:10]:
        emp = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1})
        top_assignees.append({
            "employee_id": eid,
            "name": emp["name"] if emp else eid,
            "total": data["total"],
            "approved": data["approved"],
            "rate": round((data["approved"] / data["total"] * 100) if data["total"] > 0 else 0, 1)
        })

    return {
        "total": total,
        "by_status": by_status,
        "by_priority": by_priority,
        "by_category": by_category,
        "overdue": overdue,
        "completion_rate": completion_rate,
        "top_assignees": top_assignees,
    }


@router.get("/my/{employee_id}")
async def get_my_tasks(employee_id: str, include_done: bool = False):
    query = {"assigned_to": employee_id}
    if not include_done:
        query["status"] = {"$nin": ["approved", "cancelled"]}
    tasks = await db.tasks.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)
    return tasks


@router.get("/assigned-by/{manager_id}")
async def get_tasks_assigned_by(manager_id: str):
    tasks = await db.tasks.find({"assigned_by": manager_id}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return tasks


@router.get("/following/{employee_id}")
async def get_following_tasks(employee_id: str):
    """Tasks this employee follows (observer) — may not be an assignee."""
    tasks = await db.tasks.find({"followers": employee_id}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return tasks


class SeenRequest(BaseModel):
    employee_id: str


@router.post("/{task_id}/seen")
async def mark_task_seen(task_id: str, data: SeenRequest):
    """Record that the employee has opened/seen this task (clears its unread badge)."""
    await db.task_reads.update_one(
        {"employee_id": data.employee_id, "task_id": task_id},
        {"$set": {"last_seen_at": _now()}},
        upsert=True,
    )
    return {"ok": True}


@router.get("/unread-count/{employee_id}")
async def unread_count(employee_id: str):
    """How many of my tasks (assigned to me or followed) have new comments by others since I last opened them."""
    tasks = await db.tasks.find(
        {"$or": [{"assigned_to": employee_id}, {"followers": employee_id}]},
        {"_id": 0, "task_id": 1, "comments": 1},
    ).to_list(500)
    reads = await db.task_reads.find({"employee_id": employee_id}, {"_id": 0, "task_id": 1, "last_seen_at": 1}).to_list(1000)
    seen = {r["task_id"]: r.get("last_seen_at", "") for r in reads}
    unread_ids = []
    for t in tasks:
        others = [c for c in (t.get("comments") or []) if c.get("employee_id") != employee_id and c.get("created_at")]
        if not others:
            continue
        latest = max(c["created_at"] for c in others)
        if latest > seen.get(t["task_id"], ""):
            unread_ids.append(t["task_id"])
    return {"unread": len(unread_ids), "task_ids": unread_ids}


class FollowRequest(BaseModel):
    employee_id: str


@router.post("/{task_id}/follow")
async def follow_task(task_id: str, data: FollowRequest):
    task = await db.tasks.find_one({"task_id": task_id}, {"_id": 1, "title": 1, "assigned_by": 1})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    await db.tasks.update_one(
        {"task_id": task_id},
        {"$addToSet": {"followers": data.employee_id}, "$set": {"updated_at": _now()}},
    )
    return await db.tasks.find_one({"task_id": task_id}, {"_id": 0})


@router.post("/{task_id}/unfollow")
async def unfollow_task(task_id: str, data: FollowRequest):
    res = await db.tasks.update_one(
        {"task_id": task_id},
        {"$pull": {"followers": data.employee_id}, "$set": {"updated_at": _now()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    return await db.tasks.find_one({"task_id": task_id}, {"_id": 0})



# ============ TASK TEMPLATES ============

class TemplateCreate(_TaskText):
    name: str
    description: Optional[str] = None
    category: str = "general"
    priority: str = "medium"
    subtasks: Optional[List[SubtaskModel]] = None
    tags: Optional[List[str]] = None
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None
    is_system: bool = False


class TemplateUpdate(_TaskText):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[str] = None
    subtasks: Optional[List[SubtaskModel]] = None
    tags: Optional[List[str]] = None
    is_recurring: Optional[bool] = None
    recurrence_pattern: Optional[str] = None


DEFAULT_TEMPLATES = [
    {
        "template_id": "TPL-ONBOARDING",
        "name": "Employee Onboarding Checklist",
        "description": "Complete onboarding checklist for new employees joining the team",
        "category": "hr",
        "priority": "high",
        "subtasks": [
            {"idx": 0, "title": "Complete employee registration form", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 1, "title": "Submit ID & visa documents", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 2, "title": "Collect uniform and name badge", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 3, "title": "System access setup (POS, email)", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 4, "title": "Complete product knowledge training", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 5, "title": "Review SOPs and acknowledge", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 6, "title": "Store tour and safety briefing", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 7, "title": "Buddy assignment and introduction", "completed": False, "completed_at": None, "completed_by": None},
        ],
        "tags": ["onboarding", "hr", "new-employee"],
        "is_recurring": False,
        "is_system": True,
    },
    {
        "template_id": "TPL-STORE-AUDIT",
        "name": "Store Audit",
        "description": "Comprehensive store audit covering display, inventory, cleanliness, and compliance",
        "category": "compliance",
        "priority": "high",
        "subtasks": [
            {"idx": 0, "title": "Check display arrangement and lighting", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 1, "title": "Verify price tags on all items", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 2, "title": "Inspect jewellery storage and safe", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 3, "title": "Review CCTV and security systems", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 4, "title": "Check staff grooming and uniform", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 5, "title": "Verify inventory count vs system", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 6, "title": "Inspect cleaning and housekeeping", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 7, "title": "Review customer feedback log", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 8, "title": "Check fire safety equipment", "completed": False, "completed_at": None, "completed_by": None},
        ],
        "tags": ["audit", "store", "compliance"],
        "is_recurring": False,
        "is_system": True,
    },
    {
        "template_id": "TPL-INVENTORY",
        "name": "Inventory Check",
        "description": "Weekly inventory count and reconciliation process",
        "category": "inventory",
        "priority": "medium",
        "subtasks": [
            {"idx": 0, "title": "Print current stock report from system", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 1, "title": "Physical count - Gold jewellery", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 2, "title": "Physical count - Diamond jewellery", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 3, "title": "Physical count - Silver items", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 4, "title": "Physical count - Accessories", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 5, "title": "Reconcile physical vs system count", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 6, "title": "Report discrepancies to manager", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 7, "title": "Update system with corrections", "completed": False, "completed_at": None, "completed_by": None},
        ],
        "tags": ["inventory", "count", "reconciliation"],
        "is_recurring": True,
        "recurrence_pattern": "weekly",
        "is_system": True,
    },
    {
        "template_id": "TPL-DAILY-OPS",
        "name": "Daily Opening/Closing Procedures",
        "description": "Standard opening and closing procedures for store operations",
        "category": "operations",
        "priority": "medium",
        "subtasks": [
            {"idx": 0, "title": "Open safe and verify overnight seal", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 1, "title": "Set up display counters", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 2, "title": "Power on POS systems and test", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 3, "title": "Check AC and lighting", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 4, "title": "Review daily targets and promotions", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 5, "title": "End-of-day sales reconciliation", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 6, "title": "Secure all jewellery in safe/vault", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 7, "title": "Close POS, print Z-report", "completed": False, "completed_at": None, "completed_by": None},
            {"idx": 8, "title": "Final security check and lock up", "completed": False, "completed_at": None, "completed_by": None},
        ],
        "tags": ["daily", "opening", "closing", "operations"],
        "is_recurring": True,
        "recurrence_pattern": "daily",
        "is_system": True,
    },
]

@router.get("/templates")
async def list_templates():
    templates = await db.task_templates.find({}, {"_id": 0}).sort("name", 1).to_list(100)
    return templates


@router.get("/templates/{template_id}")
async def get_template(template_id: str):
    tpl = await db.task_templates.find_one({"template_id": template_id}, {"_id": 0})
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    return tpl


@router.post("/templates")
async def create_template(data: TemplateCreate):
    template_id = f"TPL-{uuid.uuid4().hex[:8].upper()}"

    subtasks = []
    if data.subtasks:
        for i, st in enumerate(data.subtasks):
            subtasks.append({"idx": i, "title": st.title, "completed": False, "completed_at": None, "completed_by": None})

    doc = {
        "template_id": template_id,
        "name": data.name,
        "description": data.description,
        "category": data.category,
        "priority": data.priority,
        "subtasks": subtasks,
        "tags": data.tags or [],
        "is_recurring": data.is_recurring,
        "recurrence_pattern": data.recurrence_pattern,
        "is_system": False,
        "created_at": _now(),
    }
    await db.task_templates.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/templates/{template_id}")
async def update_template(template_id: str, data: TemplateUpdate):
    update = {k: v for k, v in data.dict().items() if v is not None}
    if not update:
        raise HTTPException(status_code=400, detail="No fields to update")

    if "subtasks" in update and update["subtasks"]:
        update["subtasks"] = [{"idx": i, "title": st["title"], "completed": False, "completed_at": None, "completed_by": None} for i, st in enumerate(update["subtasks"])]

    result = await db.task_templates.update_one({"template_id": template_id}, {"$set": update})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return await db.task_templates.find_one({"template_id": template_id}, {"_id": 0})


@router.delete("/templates/{template_id}")
async def delete_template(template_id: str):
    result = await db.task_templates.delete_one({"template_id": template_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"message": "Template deleted"}


@router.post("/templates/seed")
async def seed_templates():
    """Seed default templates if they don't exist"""
    seeded = 0
    for tpl in DEFAULT_TEMPLATES:
        exists = await db.task_templates.find_one({"template_id": tpl["template_id"]})
        if not exists:
            tpl["created_at"] = _now()
            await db.task_templates.insert_one(tpl)
            seeded += 1
    return {"message": f"Seeded {seeded} templates", "total": await db.task_templates.count_documents({})}


@router.post("/from-template/{template_id}")
async def create_task_from_template(template_id: str, request: Request, assigned_to: str = Query(...), assigned_by: str = Query(None), due_date: str = Query(None)):
    """Create a new task from a template"""
    assigned_by = actor_id(request)
    tpl = await db.task_templates.find_one({"template_id": template_id}, {"_id": 0})
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")

    task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
    now = _now()

    subtasks = [{"idx": i, "title": st["title"], "completed": False, "completed_at": None, "completed_by": None} for i, st in enumerate(tpl.get("subtasks", []))]

    doc = {
        "task_id": task_id,
        "title": tpl["name"],
        "description": tpl.get("description"),
        "assigned_to": [assigned_to],
        "followers": [],
        "assigned_by": assigned_by,
        "due_date": due_date,
        "priority": tpl.get("priority", "medium"),
        "category": tpl.get("category", "general"),
        "status": "created",
        "is_recurring": tpl.get("is_recurring", False),
        "recurrence_pattern": tpl.get("recurrence_pattern"),
        "subtasks": subtasks,
        "dependencies": [],
        "tags": tpl.get("tags", []),
        "comments": [],
        "activity_log": [_log_entry("created", assigned_by, f"Created from template: {tpl['name']}")],
        "template_id": template_id,
        "created_at": now,
        "updated_at": now,
        "accepted_at": None,
        "submitted_at": None,
        "completed_at": None,
    }

    await db.tasks.insert_one(doc)

    assigner_name = await _assigner_name(assigned_by)
    await _notify_task([assigned_to], f"New task: {tpl['name']}", f"Assigned by {assigner_name}. Priority: {tpl.get('priority','medium').upper()}")

    doc.pop("_id", None)
    return doc


class BulkAssign(_TaskText):
    employee_ids: List[str]
    assigned_by: str
    title: Optional[str] = None
    description: Optional[str] = None
    due_date: Optional[str] = None
    priority: str = "medium"
    category: str = "general"
    template_id: Optional[str] = None
    subtasks: Optional[List[SubtaskModel]] = None
    tags: Optional[List[str]] = None

@router.post("/bulk-assign")
async def bulk_assign_tasks(payload: BulkAssign, request: Request):
    """Create individual task copies for multiple employees at once."""
    payload.assigned_by = actor_id(request)
    if not payload.employee_ids:
        raise HTTPException(status_code=400, detail="No employees selected")

    # Resolve template if provided
    tpl = None
    if payload.template_id:
        tpl = await db.task_templates.find_one({"template_id": payload.template_id}, {"_id": 0})
        if not tpl:
            raise HTTPException(status_code=404, detail="Template not found")

    title = tpl["name"] if tpl else payload.title
    if not title:
        raise HTTPException(status_code=400, detail="Title is required when not using a template")

    description = tpl.get("description") if tpl else payload.description
    priority = tpl.get("priority", "medium") if tpl else payload.priority
    category = tpl.get("category", "general") if tpl else payload.category
    raw_subtasks = tpl.get("subtasks", []) if tpl else [{"title": s.title} for s in (payload.subtasks or [])]
    tags = tpl.get("tags", []) if tpl else (payload.tags or [])
    is_recurring = tpl.get("is_recurring", False) if tpl else False
    recurrence_pattern = tpl.get("recurrence_pattern") if tpl else None

    now = _now()
    assigner = await db.users.find_one({"employee_id": payload.assigned_by}, {"_id": 0, "name": 1})
    assigner_name = assigner["name"] if assigner else payload.assigned_by

    created = []
    for emp_id in payload.employee_ids:
        task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
        subtasks = [{"idx": i, "title": st.get("title", st) if isinstance(st, dict) else st, "completed": False, "completed_at": None, "completed_by": None} for i, st in enumerate(raw_subtasks)]
        doc = {
            "task_id": task_id,
            "title": title,
            "description": description,
            "assigned_to": [emp_id],
            "followers": [],
            "assigned_by": payload.assigned_by,
            "due_date": payload.due_date,
            "priority": priority,
            "category": category,
            "status": "created",
            "is_recurring": is_recurring,
            "recurrence_pattern": recurrence_pattern,
            "subtasks": subtasks,
            "dependencies": [],
            "tags": tags,
            "comments": [],
            "activity_log": [_log_entry("created", payload.assigned_by, f"Bulk assigned to {emp_id} ({len(payload.employee_ids)} employees)")],
            "bulk_assign_group": now,
            "template_id": payload.template_id,
            "created_at": now,
            "updated_at": now,
            "accepted_at": None,
            "submitted_at": None,
            "completed_at": None,
        }
        await db.tasks.insert_one(doc)
        doc.pop("_id", None)
        created.append(task_id)

        await _notify_task([emp_id], f"New task: {title}", f"Assigned by {assigner_name}. Priority: {priority.upper()}")

    return {"message": f"Bulk assigned {len(created)} tasks", "task_ids": created, "employee_count": len(payload.employee_ids)}


@router.get("/{task_id}")
async def get_task(task_id: str):
    task = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.put("/{task_id}")
async def update_task(task_id: str, data: TaskUpdate):
    update = {k: v for k, v in data.dict().items() if v is not None}
    # Multi-assignee: store the list under `assigned_to` (Mongo equality match
    # on an array still works for `{"assigned_to": eid}` lookups).
    if "assignees" in update:
        update["assigned_to"] = _as_list(update.pop("assignees"))
    if "followers" in update:
        update["followers"] = _as_list(update["followers"])
    if not update:
        raise HTTPException(status_code=400, detail="No fields to update")
    update["updated_at"] = _now()

    result = await db.tasks.update_one({"task_id": task_id}, {"$set": update})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")

    return await db.tasks.find_one({"task_id": task_id}, {"_id": 0})


@router.delete("/{task_id}")
async def delete_task(task_id: str):
    result = await db.tasks.delete_one({"task_id": task_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted"}


# ============ STATUS WORKFLOW ============

@router.put("/{task_id}/status")
async def update_status(task_id: str, data: StatusUpdate):
    task = await db.tasks.find_one({"task_id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    current = task["status"]
    new_status = data.status

    if new_status not in TRANSITIONS.get(current, []):
        raise HTTPException(status_code=400, detail=f"Cannot move from '{current}' to '{new_status}'. Allowed: {TRANSITIONS.get(current, [])}")

    # Check dependencies for 'accepted'
    if new_status == "accepted" and task.get("dependencies"):
        for dep_id in task["dependencies"]:
            dep = await db.tasks.find_one({"task_id": dep_id}, {"_id": 0, "status": 1})
            if dep and dep["status"] != "approved":
                raise HTTPException(status_code=400, detail=f"Dependency {dep_id} not yet approved")

    updates = {"status": new_status, "updated_at": _now()}
    if new_status == "accepted":
        updates["accepted_at"] = _now()
    elif new_status == "under_review":
        updates["submitted_at"] = _now()
    elif new_status == "approved":
        updates["completed_at"] = _now()

    log = _log_entry(f"status_{new_status}", data.employee_id, data.notes or f"Status changed to {new_status}")
    await db.tasks.update_one({"task_id": task_id}, {"$set": updates, "$push": {"activity_log": log}})

    # Notify
    assignees = _as_list(task.get("assigned_to"))
    followers = _as_list(task.get("followers"))
    if new_status == "under_review":
        await _notify_task([task["assigned_by"]] + followers, f"Task submitted for review: {task['title']}", f"By {data.employee_id}")
    elif new_status in ("approved", "rejected"):
        await _notify_task(assignees + followers, f"Task {new_status}: {task['title']}", data.notes or "")

    return await db.tasks.find_one({"task_id": task_id}, {"_id": 0})


# ============ COMMENTS ============

@router.post("/{task_id}/comments")
async def add_comment(task_id: str, data: CommentCreate, request: Request):
    task = await db.tasks.find_one({"task_id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    data.employee_id = actor_id(request)   # the signed-in person under their real name
    emp = await db.users.find_one({"employee_id": data.employee_id}, {"_id": 0, "name": 1})
    data.employee_name = emp["name"] if emp else data.employee_id

    mentions = [m for m in _as_list(data.mentions) if m]
    comment = {
        "id": uuid.uuid4().hex[:8],
        "employee_id": data.employee_id,
        "employee_name": data.employee_name,
        "text": data.text,
        "mentions": mentions,
        "created_at": _now(),
    }

    await db.tasks.update_one({"task_id": task_id}, {"$push": {"comments": comment}, "$set": {"updated_at": _now()}})

    # @mentions auto-follow: add mentioned people (except the commenter) as followers
    new_followers = [m for m in mentions if m != data.employee_id]
    if new_followers:
        await db.tasks.update_one({"task_id": task_id}, {"$addToSet": {"followers": {"$each": new_followers}}})
        await _notify_task(new_followers, f"You were mentioned in: {task['title']}", f"{data.employee_name}: {data.text[:80]}")

    # Notify everyone else involved except the commenter & the just-mentioned (already notified)
    audience = [task["assigned_by"]] + _as_list(task.get("assigned_to")) + _as_list(task.get("followers"))
    audience = [a for a in audience if a != data.employee_id and a not in new_followers]
    await _notify_task(audience, f"New comment on: {task['title']}", data.text[:100])

    return comment


# ============ SUBTASKS ============

@router.post("/{task_id}/subtasks")
async def add_subtask(task_id: str, subtask: SubtaskModel):
    task = await db.tasks.find_one({"task_id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    idx = len(task.get("subtasks", []))
    st = {"idx": idx, "title": subtask.title, "completed": False, "completed_at": None, "completed_by": None}

    await db.tasks.update_one({"task_id": task_id}, {"$push": {"subtasks": st}, "$set": {"updated_at": _now()}})
    return st


@router.put("/{task_id}/subtasks/{idx}")
async def toggle_subtask(task_id: str, idx: int, data: SubtaskToggle):
    task = await db.tasks.find_one({"task_id": task_id})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    subtasks = task.get("subtasks", [])
    if idx >= len(subtasks):
        raise HTTPException(status_code=404, detail="Subtask not found")

    current = subtasks[idx].get("completed", False)
    subtasks[idx]["completed"] = not current
    subtasks[idx]["completed_at"] = _now() if not current else None
    subtasks[idx]["completed_by"] = data.employee_id if not current else None

    await db.tasks.update_one({"task_id": task_id}, {"$set": {"subtasks": subtasks, "updated_at": _now()}})
    return {"toggled": not current, "subtask": subtasks[idx]}


# ============ RECURRING GENERATION ============

@router.post("/recurring/generate")
async def generate_recurring():
    today = _now()[:10]
    recurring = await db.tasks.find({"is_recurring": True, "status": {"$nin": ["cancelled"]}}, {"_id": 0}).to_list(500)

    created = 0
    for t in recurring:
        pattern = t.get("recurrence_pattern", "daily")
        last_gen = t.get("last_generated", "")

        if pattern == "daily" and last_gen == today:
            continue
        if pattern == "weekly" and last_gen and (datetime.fromisoformat(today) - datetime.fromisoformat(last_gen)).days < 7:
            continue
        if pattern == "monthly" and last_gen and (datetime.fromisoformat(today) - datetime.fromisoformat(last_gen)).days < 28:
            continue

        new_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
        new_due = None
        if t.get("due_date"):
            new_due = today

        new_task = {
            "task_id": new_id,
            "title": t["title"],
            "description": t.get("description"),
            "assigned_to": t["assigned_to"],
            "assigned_by": t["assigned_by"],
            "due_date": new_due,
            "priority": t.get("priority", "medium"),
            "category": t.get("category", "general"),
            "branch_id": t.get("branch_id"),
            "department": t.get("department"),
            "status": "created",
            "is_recurring": False,
            "recurrence_pattern": None,
            "subtasks": [{"idx": i, "title": st["title"], "completed": False, "completed_at": None, "completed_by": None} for i, st in enumerate(t.get("subtasks", []))],
            "dependencies": [],
            "tags": t.get("tags", []),
            "comments": [],
            "activity_log": [_log_entry("auto_created", "system", f"Recurring from {t['task_id']}")],
            "parent_task_id": t["task_id"],
            "created_at": _now(),
            "updated_at": _now(),
            "accepted_at": None,
            "submitted_at": None,
            "completed_at": None,
        }
        await db.tasks.insert_one(new_task)
        await db.tasks.update_one({"task_id": t["task_id"]}, {"$set": {"last_generated": today}})
        created += 1

    return {"message": f"Generated {created} recurring tasks"}


# ============ BACKWARD COMPAT (old mobile endpoints) ============

@router.get("/my-tasks/{employee_id}")
async def get_my_tasks_legacy(employee_id: str, include_completed: bool = False):
    query = {"assigned_to": employee_id}
    if not include_completed:
        query["status"] = {"$nin": ["approved", "cancelled"]}
    tasks = await db.tasks.find(query, {"_id": 0}).sort("created_at", -1).to_list(200)

    # Add compat fields
    for t in tasks:
        t["is_completed"] = t.get("status") == "approved"
        t["is_completed_today"] = False
        t["my_completion"] = None
        if t.get("completed_at"):
            t["is_completed_today"] = t["completed_at"][:10] == _now()[:10]
            t["my_completion"] = {"completed_at": t["completed_at"]}

    return tasks


@router.get("/unified/{employee_id}")
async def get_unified_tasks(employee_id: str):
    # v213.89 — Anchor "today" to UAE midnight (UTC+4) so a task completed
    # at 11 PM UAE doesn't read as "yesterday" until 4 AM UAE the next day
    # (user-reported: "daily task is not repeating every day once completed").
    from helpers.uae_date import uae_day_start_utc
    today_dt = uae_day_start_utc()

    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not employee:
        return {"sop_tasks": [], "manual_tasks": [], "stats": {"total": 0, "completed": 0, "percentage": 0}}

    user_role = employee.get("role", "employee")

    # SOP daily tasks
    acknowledged_sops = await db.sop_acknowledgments.find({"employee_id": employee_id}, {"_id": 0, "sop_code": 1}).to_list(1000)
    acknowledged_codes = [ack["sop_code"] for ack in acknowledged_sops]

    daily_sops = await db.sops.find({
        "sop_code": {"$in": acknowledged_codes},
        "status": "active",
        "requires_daily_checklist": True,
        "roles_applicable": {"$in": [user_role, "all"]}
    }, {"_id": 0}).to_list(100)

    sop_completions = await db.sop_daily_completions.find(
        {"employee_id": employee_id, "completed_date": {"$gte": today_dt}}, {"_id": 0}
    ).to_list(1000)
    sop_completion_keys = {f"{c['sop_code']}_{c['step_no']}" for c in sop_completions}

    sop_tasks = []
    for sop in daily_sops:
        for step in sop.get("steps", []):
            task_key = f"{sop['sop_code']}_{step['step_no']}"
            completion = next((c for c in sop_completions if f"{c['sop_code']}_{c['step_no']}" == task_key), None)
            sop_tasks.append({
                "type": "sop", "sop_code": sop["sop_code"], "sop_title": sop["title"],
                "step_no": step["step_no"], "title": step["step_title"],
                "description": step["step_description"],
                "is_completed": task_key in sop_completion_keys,
                "completed_at": completion["completed_at"].isoformat() if completion else None,
                "priority": "medium", "category": sop.get("category", "store_operations")
            })

    # Manual tasks
    manual_raw = await db.tasks.find({"assigned_to": employee_id, "status": {"$nin": ["approved", "cancelled"]}}, {"_id": 0}).to_list(200)
    manual_tasks = [{
        "type": "manual", "task_id": t["task_id"], "title": t["title"],
        "description": t.get("description"), "is_completed": t.get("status") == "approved",
        "completed_at": t.get("completed_at"), "due_date": t.get("due_date"),
        "priority": t.get("priority", "medium"), "category": t.get("category", "general"),
        "assigned_by": t.get("assigned_by"), "is_recurring": t.get("is_recurring", False),
        "status": t.get("status", "created")
    } for t in manual_raw]

    total_sop = len(sop_tasks)
    completed_sop = len([t for t in sop_tasks if t["is_completed"]])
    total_manual = len(manual_tasks)
    completed_manual = len([t for t in manual_tasks if t["is_completed"]])
    total = total_sop + total_manual
    completed = completed_sop + completed_manual

    return {
        "sop_tasks": sop_tasks,
        "manual_tasks": manual_tasks,
        "stats": {
            "total": total, "completed": completed, "pending": total - completed,
            "percentage": round((completed / total * 100) if total > 0 else 0),
            "sop_total": total_sop, "sop_completed": completed_sop,
            "manual_total": total_manual, "manual_completed": completed_manual
        }
    }




