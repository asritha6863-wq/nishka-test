"""Tasks module for Nishka One (phase 1: tasks, My Tasks, list, attachments, notifications).

Every endpoint works out the signed-in person on the server (helpers.task_access) and only returns or changes
tasks that person may see. Status flow: To Do → In Progress → In Review → Done (+ Cancelled, kept as an archive).
Overdue is never stored: it is worked out from the due date against today's UAE date.
"""
import base64
import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, field_validator

from database import db
from helpers.notifications import create_notification
from helpers.session_auth import current_actor
from helpers import task_access as ta
from helpers import task_series as ts
from helpers.task_access import CLOSED_STATUSES, DONE, IN_PROGRESS, IN_REVIEW, OPEN_STATUSES, STATUS_LABELS, STATUSES, TODO

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])

PRIORITIES = ["low", "medium", "high", "critical"]
CATEGORIES = ["general", "inventory", "sales", "hr", "compliance", "operations", "maintenance", "other"]
RECURRENCE = ["daily", "weekly", "biweekly", "monthly"]
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_ATTACHMENTS = 20
# content type → the first bytes a real file of that type starts with (a renamed .exe is refused)
_ATTACHMENT_TYPES = {
    "image/jpeg": [b"\xff\xd8\xff"], "image/png": [b"\x89PNG\r\n\x1a\n"], "image/gif": [b"GIF87a", b"GIF89a"], "image/webp": [b"RIFF"],
    "application/pdf": [b"%PDF"],
    "application/msword": [b"\xd0\xcf\x11\xe0"], "application/vnd.ms-excel": [b"\xd0\xcf\x11\xe0"],
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [b"PK\x03\x04"],
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [b"PK\x03\x04"],
}
_EXT_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp", "pdf": "application/pdf",
              "doc": "application/msword", "xls": "application/vnd.ms-excel",
              "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
_INLINE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "application/pdf"}


# ============ models ============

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


class RepeatModel(BaseModel):
    """daily · weekly (weekdays 0 = Mon … 6 = Sun, every 1 or 2 weeks) · monthly (day_of_month)."""
    pattern: str
    interval: int = 1
    weekdays: Optional[List[int]] = None
    day_of_month: Optional[int] = None
    end_date: Optional[str] = None


class CommentEdit(_TaskText):
    text: str


class SeriesUpdate(_TaskText):
    active: Optional[bool] = None
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    end_date: Optional[str] = None


class TaskCreate(_TaskText):
    title: str
    description: Optional[str] = None
    assigned_to: Optional[str] = None          # legacy single assignee
    assignees: Optional[List[str]] = None
    followers: Optional[List[str]] = None
    assigned_by: Optional[str] = None           # ignored: always the signed-in person
    separate_copies: bool = False
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    priority: str = "medium"
    category: str = "general"
    branch_id: Optional[str] = None
    department: Optional[str] = None
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None
    subtasks: Optional[List[SubtaskModel]] = None   # the checklist (kept under this name for older screens)
    dependencies: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    parent_task_id: Optional[str] = None             # phase 2: this task is a subtask of another task
    repeat: Optional[RepeatModel] = None             # phase 2: make a recurring series instead of one task
    project_id: Optional[str] = None                 # phase 3
    milestone_id: Optional[str] = None


class TaskUpdate(_TaskText):
    title: Optional[str] = None
    description: Optional[str] = None
    assigned_to: Optional[str] = None
    assignees: Optional[List[str]] = None
    followers: Optional[List[str]] = None
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    branch_id: Optional[str] = None
    department: Optional[str] = None
    tags: Optional[List[str]] = None
    project_id: Optional[str] = None                 # phase 3 (empty value = take it out of the project)
    milestone_id: Optional[str] = None


class StatusUpdate(_TaskText):
    status: str
    employee_id: Optional[str] = None           # ignored: always the signed-in person
    notes: Optional[str] = None


class CommentCreate(_TaskText):
    employee_id: Optional[str] = None
    employee_name: Optional[str] = None
    text: str
    mentions: Optional[List[str]] = None


class SubtaskToggle(BaseModel):
    employee_id: Optional[str] = None


class SeenRequest(BaseModel):
    employee_id: Optional[str] = None


class FollowRequest(BaseModel):
    employee_id: Optional[str] = None


class Base64Attachment(BaseModel):
    filename: str
    content_type: Optional[str] = None
    base64_data: str


# ============ helpers ============

def _now():
    return datetime.now(timezone.utc).isoformat()


def _log_entry(action, by, details=None):
    return {"action": action, "by": by, "at": _now(), "details": details or ""}


def _date(v: Optional[str], field: str) -> Optional[str]:
    """'YYYY-MM-DD' (a full ISO time is cut to the day); empty → None; anything else is refused."""
    if v in (None, ""):
        return None
    s = str(v).strip()[:10]
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field} must be a date (YYYY-MM-DD)")
    return s


def _check_fields(priority=None, category=None, recurrence=None, start=None, due=None, title=None):
    if title is not None and not str(title).strip():
        raise HTTPException(status_code=400, detail="Title is required")
    if title is not None and len(title) > 200:
        raise HTTPException(status_code=400, detail="Title can be at most 200 characters")
    if priority is not None and priority not in PRIORITIES:
        raise HTTPException(status_code=400, detail=f"Priority must be one of {', '.join(PRIORITIES)}")
    if category is not None and category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Category must be one of {', '.join(CATEGORIES)}")
    if recurrence is not None and recurrence not in RECURRENCE:
        raise HTTPException(status_code=400, detail=f"Repeat must be one of {', '.join(RECURRENCE)}")
    if start and due and start > due:
        raise HTTPException(status_code=400, detail="Start date cannot be after the due date")


async def _actor(request: Request) -> ta.TaskActor:
    return await ta.load_actor(current_actor(request))


def _same_person_or_admin(a: ta.TaskActor, employee_id: str) -> None:
    """Old endpoints carry an employee id in the path: only that person (or an admin) may read it."""
    if str(employee_id) != a.eid and not a.is_admin:
        raise HTTPException(status_code=403, detail="You can only see your own tasks here")


async def _active_users(ids: List[str]) -> List[str]:
    if not ids:
        return []
    found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=400, detail=f"Unknown or inactive employee: {', '.join(missing)}")
    return ids


async def _name(eid: str) -> str:
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1})
    return (u or {}).get("name") or eid


async def _default_branch(assignees: List[str], creator: str) -> Optional[str]:
    """The assignees' branch when they share one, else the creator's."""
    rows = [u async for u in db.users.find({"employee_id": {"$in": assignees}}, {"_id": 0, "branch_id": 1})]
    branches = {str(r.get("branch_id") or "").strip() for r in rows if r.get("branch_id")}
    if len(branches) == 1:
        return branches.pop()
    me = await db.users.find_one({"employee_id": creator}, {"_id": 0, "branch_id": 1})
    return (me or {}).get("branch_id")


async def _notify_task(recipients, title: str, message: str, task_id: Optional[str] = None, skip: Optional[str] = None):
    """Best-effort in-app + push notification; tapping it opens the task."""
    seen = set()
    for rid in recipients or []:
        rid = str(rid) if rid else ""
        if not rid or rid in seen or rid == skip:
            continue
        seen.add(rid)
        try:
            await create_notification(title=title, message=message, notification_type="task", recipient_employee_id=rid,
                                      reference_type="task" if task_id else None, reference_id=task_id)
        except Exception:
            pass


def _subtasks(items) -> list:
    out = []
    for i, st in enumerate(items or []):
        if isinstance(st, str):          # a plain line (repeating-task checklist); str also has a .title() method
            title = st
        elif isinstance(st, dict):
            title = st.get("title")
        else:
            title = getattr(st, "title", None)
        if not isinstance(title, str) or not title.strip():
            continue
        out.append({"idx": i, "title": title, "completed": False, "completed_at": None, "completed_by": None})
    return out


def _new_doc(*, title, description, assignees, followers, assigned_by, start_date, due_date, priority, category, branch_id,
             department=None, is_recurring=False, recurrence_pattern=None, subtasks=None, dependencies=None, tags=None,
             log_details="", extra=None) -> dict:
    now = _now()
    doc = {
        "task_id": f"TASK-{uuid.uuid4().hex[:8].upper()}",
        "title": title, "description": description,
        "assigned_to": list(assignees), "followers": [f for f in followers if f not in assignees],
        "assigned_by": assigned_by, "start_date": start_date, "due_date": due_date,
        "priority": priority, "category": category, "branch_id": branch_id, "department": department,
        "status": TODO, "is_recurring": is_recurring, "recurrence_pattern": recurrence_pattern if is_recurring else None,
        "subtasks": subtasks or [], "dependencies": dependencies or [], "tags": tags or [],
        "comments": [], "attachments": [],
        "activity_log": [_log_entry("created", assigned_by, log_details or f"Task assigned to {', '.join(assignees)}")],
        "created_at": now, "updated_at": now, "started_at": None, "submitted_at": None, "completed_at": None,
    }
    doc.update(extra or {})
    return doc


async def _insert(doc: dict) -> dict:
    await db.tasks.insert_one(doc)
    doc.pop("_id", None)
    return doc


# ============ create ============

@router.post("")
async def create_task(task: TaskCreate, request: Request):
    a = await _actor(request)
    assignees = list(dict.fromkeys(ta.as_list(task.assignees) or ta.as_list(task.assigned_to) or [a.eid]))
    start, due = _date(task.start_date, "Start date"), _date(task.due_date, "Due date")
    rep = task.repeat.model_dump() if task.repeat else ({"pattern": task.recurrence_pattern} if task.is_recurring and task.recurrence_pattern else None)
    _check_fields(task.priority, task.category, None, start, None if rep else due, task.title)
    parent = None
    if task.parent_task_id:
        if rep:
            raise HTTPException(status_code=400, detail="A subtask cannot repeat. Make the main task repeat instead.")
        parent = await ta.require_view(a, task.parent_task_id)
        if not (ta.manages(a, parent) or a.eid in ta.assignees_of(parent)):
            raise HTTPException(status_code=403, detail="Only the people working on a task can add subtasks to it")
        if parent["status"] in CLOSED_STATUSES:
            raise HTTPException(status_code=400, detail="This task is finished. Reopen it before adding subtasks.")
        if parent.get("parent_task_id"):
            raise HTTPException(status_code=400, detail="A subtask cannot have its own subtasks")
    await _active_users(assignees)
    # splitting your own task into subtasks for yourself needs no extra right; anything else follows the normal assign rules
    if not (parent and assignees == [a.eid] and a.eid in ta.assignees_of(parent)):
        await ta.check_assignable(a, assignees)
    followers = await _active_users([f for f in dict.fromkeys(ta.as_list(task.followers)) if f not in assignees])
    branch = task.branch_id or (parent or {}).get("branch_id") or await _default_branch(assignees, a.eid)
    if rep:
        if task.project_id:
            raise HTTPException(status_code=400, detail="A repeating task cannot belong to a project")
        return await _create_series(a, task, assignees, followers, branch, rep, start or ta.uae_today())
    from routes.task_work import check_project_link
    if parent and not task.project_id:   # a subtask sits in its parent's project
        link = {"project_id": parent.get("project_id"), "milestone_id": parent.get("milestone_id")}
    else:
        link = await check_project_link(a, task.project_id, task.milestone_id)
    assigner_name = await _name(a.eid)
    extra = {"parent_task_id": parent["task_id"]} if parent else {}
    extra.update({k: v for k, v in link.items() if v})
    common = dict(title=task.title.strip(), description=task.description, followers=followers, assigned_by=a.eid,
                  start_date=start, due_date=due, priority=task.priority, category=task.category, branch_id=branch,
                  department=task.department, dependencies=task.dependencies, tags=task.tags)
    prio = task.priority.upper()
    if parent:
        await db.tasks.update_one({"task_id": parent["task_id"]}, {"$push": {"activity_log": _log_entry("subtask_added", a.eid, task.title.strip())},
                                                                  "$set": {"updated_at": _now()}})

    if task.separate_copies and len(assignees) > 1:
        created, group = [], _now()
        for emp in assignees:
            doc = await _insert(_new_doc(assignees=[emp], subtasks=_subtasks(task.subtasks), extra={"bulk_assign_group": group, **extra}, **common))
            created.append(await ta.decorate(a, doc))
            await _notify_task([emp], f"New task: {task.title}", f"Assigned by {assigner_name}. Priority: {prio}", doc["task_id"], skip=a.eid)
        await _notify_task(followers, f"You're following: {task.title}", f"{assigner_name} assigned this to {len(assignees)} people.", created[0]["task_id"], skip=a.eid)
        return {"message": f"Created {len(created)} task copies", "tasks": created, "count": len(created)}

    doc = await _insert(_new_doc(assignees=assignees, subtasks=_subtasks(task.subtasks), extra=extra, **common))
    await _notify_task(assignees, f"New task: {task.title}", f"Assigned by {assigner_name}. Priority: {prio}", doc["task_id"], skip=a.eid)
    await _notify_task(followers, f"You're following: {task.title}", f"Assigned by {assigner_name}. Priority: {prio}", doc["task_id"], skip=a.eid)
    return await ta.decorate(a, doc, full=True)


# ============ recurring series (phase 2) ============
# A series (db.task_series) holds the task details + a repeat rule. Each day the rule falls on, one normal task is made
# from it (series_id + occurrence_date); making the same day twice is impossible, so a re-run or a restart is safe.

def _series_label(s: dict) -> str:
    return ts.describe(s)


async def _create_series(a: ta.TaskActor, task: TaskCreate, assignees: List[str], followers: List[str], branch: Optional[str],
                         rep: dict, start: str) -> dict:
    try:
        rule = ts.normalise(rep, start)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if start < ta.uae_today():
        raise HTTPException(status_code=400, detail="A repeating task cannot start in the past")
    now = _now()
    s = {"series_id": f"SER-{uuid.uuid4().hex[:8].upper()}", "title": task.title.strip(), "description": task.description,
         "assignees": assignees, "followers": followers, "assigned_by": a.eid, "priority": task.priority, "category": task.category,
         "branch_id": branch, "department": task.department, "tags": task.tags or [],
         "checklist": [st.title for st in (task.subtasks or []) if st.title.strip()], "separate_copies": bool(task.separate_copies and len(assignees) > 1),
         "start_date": start, **rule, "active": True, "made": 0, "last_made_date": None, "created_at": now, "updated_at": now}
    await db.task_series.insert_one(s)
    s.pop("_id", None)
    today = ta.uae_today()
    made = await _make_occurrence(s, today)
    first = made[0] if made else None
    if first:
        msg = "Repeating task saved. The first one is due today."
    else:
        nd = start if (start > today and ts.occurs_on(s, start)) else ts.next_date(s, max(start, today))
        msg = f"Repeating task saved. The first one will be made on {nd[8:10]}/{nd[5:7]}/{nd[:4]}." if nd else \
              "Repeating task saved, but no day falls between its start and end date."
    return {"series": await _decorate_series(a, s), "task": await ta.decorate(a, first, full=True) if first else None,
            "task_id": first["task_id"] if first else None, "message": msg}


async def _make_occurrence(s: dict, day: str) -> List[dict]:
    """Make the task(s) for one day of a series. Returns [] when the day is not in the rule or was already made."""
    if not s.get("active") or not ts.occurs_on(s, day):
        return []
    if await db.tasks.find_one({"series_id": s["series_id"], "occurrence_date": day}, {"_id": 1}):
        return []
    people = [u["employee_id"] async for u in db.users.find({"employee_id": {"$in": s.get("assignees") or []}, "is_active": {"$ne": False}},
                                                           {"_id": 0, "employee_id": 1})]
    if not people:
        return []
    label = _series_label(s)
    groups = [[p] for p in people] if s.get("separate_copies") else [people]
    made = []
    for g in groups:
        doc = await _insert(_new_doc(title=s["title"], description=s.get("description"), assignees=g, followers=s.get("followers") or [],
                                     assigned_by=s["assigned_by"], start_date=day, due_date=day, priority=s.get("priority", "medium"),
                                     category=s.get("category", "general"), branch_id=s.get("branch_id"), department=s.get("department"),
                                     subtasks=_subtasks(s.get("checklist") or []), tags=s.get("tags"),
                                     log_details=f"Made by the repeating task ({label})",
                                     extra={"series_id": s["series_id"], "occurrence_date": day, "repeat_label": label}))
        doc["activity_log"][0]["by"] = "system"
        await db.tasks.update_one({"task_id": doc["task_id"]}, {"$set": {"activity_log": doc["activity_log"]}})
        made.append(doc)
        await _notify_task(g, f"New task: {s['title']}", f"{label}. Due today.", doc["task_id"])
    await db.task_series.update_one({"series_id": s["series_id"]}, {"$set": {"last_made_date": day, "updated_at": _now()}, "$inc": {"made": len(made)}})
    return made


async def generate_due_occurrences(day: Optional[str] = None) -> dict:
    """Make today's tasks for every active series (the daily job, the admin button and start-up all call this)."""
    day = day or ta.uae_today()
    made, series = 0, 0
    async for s in db.task_series.find({"active": True}, {"_id": 0}):
        series += 1
        try:
            made += len(await _make_occurrence(s, day))
        except Exception:  # noqa: BLE001 — one broken series must not stop the others
            continue
    return {"day": day, "series_checked": series, "tasks_made": made}


def _series_filter(a: ta.TaskActor) -> Optional[dict]:
    if a.is_admin:
        return None
    from helpers.branch_scope import branch_match_regex
    ors = [{"assigned_by": a.eid}, {"assignees": a.eid}]
    if a.scope == "team":
        if a.team:
            ors.append({"assignees": {"$in": a.team}})
        ors += [{"branch_id": branch_match_regex(b)} for b in (a.branches or [])]
    return {"$or": ors}


def _can_manage_series(a: ta.TaskActor, s: dict) -> bool:
    if a.is_admin or s.get("assigned_by") == a.eid:
        return True
    if a.scope != "team":
        return False
    from helpers.branch_scope import normalize_branch
    return bool(set(a.team) & set(s.get("assignees") or [])) or (bool(s.get("branch_id")) and normalize_branch(s["branch_id"]) in set(a.branches or []))


async def _decorate_series(a: ta.TaskActor, s: dict) -> dict:
    today = ta.uae_today()
    s["label"] = _series_label(s)
    nd = None
    if s.get("active"):
        made_today = await db.tasks.find_one({"series_id": s["series_id"], "occurrence_date": today}, {"_id": 1})
        nd = today if (ts.occurs_on(s, today) and not made_today) else ts.next_date(s, today)
        while nd and await db.tasks.find_one({"series_id": s["series_id"], "occurrence_date": nd}, {"_id": 1}):
            nd = ts.next_date(s, nd)   # skip days already made (e.g. made early by hand)
    s["next_date"] = nd
    s["can_manage"] = _can_manage_series(a, s)
    s["ended"] = bool(s.get("end_date") and s["end_date"] < today)
    return s


async def _require_series(a: ta.TaskActor, sid: str, manage: bool = False) -> dict:
    s = await db.task_series.find_one({"series_id": sid}, {"_id": 0})
    f = _series_filter(a)
    if not s or (f and not await db.task_series.find_one({"$and": [{"series_id": sid}, f]}, {"_id": 1})):
        raise HTTPException(status_code=404, detail="Repeating task not found")
    if manage and not _can_manage_series(a, s):
        raise HTTPException(status_code=403, detail="Only the person who set up this repeating task, their manager or an admin can change it")
    return s


async def migrate_legacy_recurring() -> dict:
    """Once: tasks marked "recurring" before phase 2 become a series (starting tomorrow); the task itself stays as it is."""
    moved = 0
    tomorrow = ta.uae_tomorrow()
    async for t in db.tasks.find({"is_recurring": True, "series_id": {"$exists": False}}, {"_id": 0}):
        try:
            rule = ts.normalise({"pattern": t.get("recurrence_pattern") or "daily"}, tomorrow)
        except ValueError:
            rule = ts.normalise({"pattern": "daily"}, tomorrow)
        sid = f"SER-{uuid.uuid4().hex[:8].upper()}"
        await db.task_series.insert_one({"series_id": sid, "title": t.get("title"), "description": t.get("description"),
                                         "assignees": ta.assignees_of(t), "followers": ta.as_list(t.get("followers")),
                                         "assigned_by": t.get("assigned_by"), "priority": t.get("priority", "medium"),
                                         "category": t.get("category", "general"), "branch_id": t.get("branch_id"),
                                         "department": t.get("department"), "tags": t.get("tags") or [],
                                         "checklist": [st.get("title") for st in (t.get("subtasks") or []) if st.get("title")],
                                         "separate_copies": False, "start_date": tomorrow, **rule, "active": True, "made": 0,
                                         "last_made_date": None, "created_at": _now(), "updated_at": _now(), "from_task": t["task_id"]})
        await db.tasks.update_one({"task_id": t["task_id"]}, {"$set": {"is_recurring": False, "series_id": sid}})
        moved += 1
    return {"series_made": moved}


# ============ lists ============

_LIST_FIELDS = {"_id": 0, "comments": 0, "activity_log": 0}


def _search_clause(search: str) -> dict:
    rx = {"$regex": re.escape(search.strip()[:80]), "$options": "i"}
    return {"$or": [{"title": rx}, {"task_id": rx}, {"description": rx}]}


def _build_query(a: ta.TaskActor, scope: str = "all", status: Optional[str] = None, priority: Optional[str] = None,
                 who: Optional[str] = None, assigned_by: Optional[str] = None, category: Optional[str] = None,
                 branch_id: Optional[str] = None, department: Optional[str] = None, search: Optional[str] = None,
                 include_closed: bool = True, overdue_only: bool = False) -> dict:
    """The filter for a task list or the board: what this person may see, then the filters they chose."""
    today = ta.uae_today()
    parts = []
    vf = ta.visibility_filter(a)
    if vf:
        parts.append(vf)
    if scope == "mine":
        parts.append({"$or": [{"assigned_to": a.eid}, {"assignees": a.eid}]})
    elif scope == "following":
        parts.append({"followers": a.eid})
    elif scope == "created":
        parts.append({"assigned_by": a.eid})
    wanted = [s.strip() for s in (status or "").split(",") if s.strip()]
    if "overdue" in wanted or overdue_only:
        wanted = [s for s in wanted if s != "overdue"]
        parts.append({"due_date": {"$lt": today, "$nin": [None, ""]}, "status": {"$in": OPEN_STATUSES}})
    if wanted:
        bad = [s for s in wanted if s not in STATUSES]
        if bad:
            raise HTTPException(status_code=400, detail=f"Unknown status: {', '.join(bad)}")
        parts.append({"status": {"$in": wanted}})
    elif not include_closed:
        parts.append({"status": {"$in": OPEN_STATUSES}})
    if priority:
        parts.append({"priority": {"$in": [p for p in priority.split(",") if p]}})
    if who:
        parts.append({"$or": [{"assigned_to": who}, {"assignees": who}]})
    if assigned_by:
        parts.append({"assigned_by": assigned_by})
    if category:
        parts.append({"category": category})
    if branch_id:
        from helpers.branch_scope import branch_match_regex
        parts.append({"branch_id": branch_match_regex(branch_id)})
    if department:
        parts.append({"department": department})
    if search and search.strip():
        parts.append(_search_clause(search))
    return {"$and": parts} if len(parts) > 1 else (parts[0] if parts else {})


async def _add_parents(a: ta.TaskActor, rows: List[dict]) -> None:
    """Subtasks show which task they belong to — only when this person may see that task too."""
    ids = list({t["parent_task_id"] for t in rows if t.get("parent_task_id")})
    if not ids:
        return
    parents = {p["task_id"]: p async for p in db.tasks.find({"task_id": {"$in": ids}},
               {"_id": 0, "task_id": 1, "title": 1, "assigned_to": 1, "assignees": 1, "followers": 1, "assigned_by": 1, "branch_id": 1})}
    for t in rows:
        p = parents.get(t.get("parent_task_id") or "")
        if p and ta.can_view(a, p):
            t["parent_title"] = p.get("title")


@router.get("")
async def list_tasks(
    request: Request,
    status: str = Query(None, description="comma list of todo,in_progress,in_review,done,cancelled or 'overdue'"),
    priority: str = Query(None), assignee: str = Query(None), assigned_to: str = Query(None), assigned_by: str = Query(None),
    category: str = Query(None), branch_id: str = Query(None), department: str = Query(None), search: str = Query(None),
    scope: str = Query("all", description="all | mine | following | created"),
    overdue_only: bool = Query(False), include_closed: bool = Query(True),
    sort: str = Query("due", description="due | created | priority"),
    skip: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=500),
    employee_id: str = Query(None),   # ignored: kept so older screens keep working
):
    a = await _actor(request)
    today = ta.uae_today()
    query = _build_query(a, scope=scope, status=status, priority=priority, who=assignee or assigned_to, assigned_by=assigned_by,
                         category=category, branch_id=branch_id, department=department, search=search,
                         include_closed=include_closed, overdue_only=overdue_only)
    rows = await db.tasks.find(query, _LIST_FIELDS).to_list(5000)
    total = len(rows)
    prank = {p: i for i, p in enumerate(reversed(PRIORITIES))}
    if sort == "created":
        rows.sort(key=lambda t: t.get("created_at") or "", reverse=True)
    elif sort == "priority":
        rows.sort(key=lambda t: (prank.get(t.get("priority"), 9), t.get("due_date") or "9999"))
    else:   # due date first (no date last), then priority
        rows.sort(key=lambda t: (t.get("due_date") or "9999-99-99", prank.get(t.get("priority"), 9)))
    page = rows[skip: skip + limit]
    await _add_parents(a, page)
    return {"tasks": [await ta.decorate(a, t) for t in page], "total": total, "today": today}


@router.get("/mine")
async def my_tasks(request: Request):
    """My Tasks: open tasks assigned to me split into Today / Overdue / Upcoming (+ done today, + following)."""
    a = await _actor(request)
    today = ta.uae_today()
    rows = await db.tasks.find({"$or": [{"assigned_to": a.eid}, {"assignees": a.eid}]}, _LIST_FIELDS).to_list(2000)
    out = {"today": [], "overdue": [], "upcoming": [], "in_review": [], "done_today": []}
    for t in rows:
        t = await ta.decorate(a, t)
        due = str(t.get("due_date") or "")[:10]
        if t["status"] == DONE:
            if t.get("completed_at") and _uae_day(t["completed_at"]) == today:
                out["done_today"].append(t)
            continue
        if t["status"] == ta.CANCELLED:
            continue
        if t["status"] == IN_REVIEW:
            out["in_review"].append(t)
        if due and due < today:
            out["overdue"].append(t)
        elif due == today or (not due and str(t.get("start_date") or "")[:10] == today):
            out["today"].append(t)
        elif t["status"] != IN_REVIEW:
            out["upcoming"].append(t)
    for k in ("today", "overdue", "upcoming", "in_review"):
        out[k].sort(key=lambda t: (t.get("due_date") or "9999-99-99", t.get("priority") != "critical", t.get("priority") != "high"))
    await _add_parents(a, rows)
    following = await db.tasks.find({"followers": a.eid, "status": {"$in": OPEN_STATUSES}}, _LIST_FIELDS).to_list(500)
    out["following"] = [await ta.decorate(a, t) for t in following]
    out["counts"] = {k: len(v) for k, v in out.items() if isinstance(v, list)}
    out["today_date"] = today
    return out


def _uae_day(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (dt + ta.UAE).strftime("%Y-%m-%d")
    except Exception:
        return str(iso)[:10]


@router.get("/filters")
async def task_filters(request: Request):
    """What the filter bar may offer this person: branches and assignees from the tasks they can see, plus fixed lists."""
    a = await _actor(request)
    vf = ta.visibility_filter(a) or {}
    rows = await db.tasks.find(vf, {"_id": 0, "branch_id": 1, "assigned_to": 1, "assignees": 1}).to_list(5000)
    branches = sorted({str(t.get("branch_id")) for t in rows if t.get("branch_id")})
    people = sorted({p for t in rows for p in ta.assignees_of(t)})
    names = {u["employee_id"]: u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": people}}, {"_id": 0, "employee_id": 1, "name": 1})}
    return {"branches": branches, "assignees": [{"employee_id": p, "name": names.get(p, p)} for p in people],
            "statuses": [{"key": s, "label": STATUS_LABELS[s]} for s in STATUSES] + [{"key": "overdue", "label": "Overdue"}],
            "priorities": PRIORITIES, "categories": CATEGORIES, "scope": a.scope, "can_create": a.can_add or a.is_admin,
            "me": a.eid,
            "can_assign_others": a.is_admin or (a.scope == "team" and a.can_add)}


@router.get("/assignable")
async def assignable_people(request: Request, q: str = Query("", max_length=60)):
    """People this person may assign a task to (admins: everyone; managers: team + branch; others: themselves)."""
    a = await _actor(request)
    base = {"is_active": {"$ne": False}}
    if not a.is_admin:
        if a.scope == "team":
            from helpers.branch_scope import branch_match_regex
            ors = [{"employee_id": a.eid}] + ([{"employee_id": {"$in": a.team}}] if a.team else []) + [{"branch_id": branch_match_regex(b)} for b in (a.branches or [])]
            base["$or"] = ors
        else:
            base["employee_id"] = a.eid
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        base = {"$and": [base, {"$or": [{"name": rx}, {"employee_id": rx}]}]}
    rows = await db.users.find(base, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "designation": 1}).sort("name", 1).to_list(300)
    return {"people": rows}


@router.get("/analytics")
async def task_analytics(request: Request, assigned_by: str = Query(None), branch_id: str = Query(None)):
    a = await _actor(request)
    parts = [p for p in [ta.visibility_filter(a), {"assigned_by": assigned_by} if assigned_by else None,
                         {"branch_id": branch_id} if branch_id else None] if p]
    match = {"$and": parts} if len(parts) > 1 else (parts[0] if parts else {})
    rows = await db.tasks.find(match, {"_id": 0, "status": 1, "priority": 1, "due_date": 1, "assigned_to": 1, "assignees": 1, "category": 1}).to_list(5000)
    today = ta.uae_today()
    by_status, by_priority, by_category, per = {}, {}, {}, {}
    overdue = 0
    for t in rows:
        s = ta.norm_status(t.get("status"))
        by_status[s] = by_status.get(s, 0) + 1
        by_priority[t.get("priority", "medium")] = by_priority.get(t.get("priority", "medium"), 0) + 1
        by_category[t.get("category", "general")] = by_category.get(t.get("category", "general"), 0) + 1
        if ta.is_overdue({**t, "status": s}, today):
            overdue += 1
        for p in ta.assignees_of(t) or [""]:
            per.setdefault(p, {"total": 0, "done": 0})
            per[p]["total"] += 1
            per[p]["done"] += 1 if s == DONE else 0
    total = len(rows)
    top = []
    for eid, d in sorted(per.items(), key=lambda x: x[1]["total"], reverse=True)[:10]:
        top.append({"employee_id": eid, "name": await _name(eid) if eid else "—", "total": d["total"], "done": d["done"],
                    "approved": d["done"], "rate": round(d["done"] / d["total"] * 100, 1) if d["total"] else 0})
    return {"total": total, "by_status": by_status, "by_priority": by_priority, "by_category": by_category, "overdue": overdue,
            "completion_rate": round(by_status.get(DONE, 0) / total * 100, 1) if total else 0, "top_assignees": top}


# ---- older endpoints still used by the app badge, the SOP hub and the portal ----

@router.get("/my/{employee_id}")
async def get_my_tasks(employee_id: str, request: Request, include_done: bool = False):
    a = await _actor(request)
    _same_person_or_admin(a, employee_id)
    q = {"$or": [{"assigned_to": employee_id}, {"assignees": employee_id}]}
    if not include_done:
        q = {"$and": [q, {"status": {"$in": OPEN_STATUSES}}]}
    rows = await db.tasks.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [await ta.decorate(a, t) for t in rows]


@router.get("/assigned-by/{manager_id}")
async def get_tasks_assigned_by(manager_id: str, request: Request):
    a = await _actor(request)
    _same_person_or_admin(a, manager_id)
    rows = await db.tasks.find({"assigned_by": manager_id}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [await ta.decorate(a, t) for t in rows]


@router.get("/following/{employee_id}")
async def get_following_tasks(employee_id: str, request: Request):
    a = await _actor(request)
    _same_person_or_admin(a, employee_id)
    rows = await db.tasks.find({"followers": employee_id}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [await ta.decorate(a, t) for t in rows]


@router.get("/unread-count/{employee_id}")
async def unread_count(employee_id: str, request: Request):
    """How many of my tasks (assigned to me or followed) have new comments by others since I last opened them."""
    a = await _actor(request)
    _same_person_or_admin(a, employee_id)
    rows = await db.tasks.find({"$or": [{"assigned_to": employee_id}, {"assignees": employee_id}, {"followers": employee_id}]},
                               {"_id": 0, "task_id": 1, "comments": 1}).to_list(1000)
    reads = await db.task_reads.find({"employee_id": employee_id}, {"_id": 0, "task_id": 1, "last_seen_at": 1}).to_list(2000)
    seen = {r["task_id"]: r.get("last_seen_at", "") for r in reads}
    ids = []
    for t in rows:
        others = [c for c in (t.get("comments") or []) if c.get("employee_id") != employee_id and c.get("created_at")]
        if others and max(c["created_at"] for c in others) > seen.get(t["task_id"], ""):
            ids.append(t["task_id"])
    return {"unread": len(ids), "task_ids": ids}


@router.get("/my-tasks/{employee_id}")
async def get_my_tasks_legacy(employee_id: str, request: Request, include_completed: bool = False):
    a = await _actor(request)
    _same_person_or_admin(a, employee_id)
    q = {"$or": [{"assigned_to": employee_id}, {"assignees": employee_id}]}
    if not include_completed:
        q = {"$and": [q, {"status": {"$in": OPEN_STATUSES}}]}
    rows = await db.tasks.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    today = ta.uae_today()
    for t in rows:
        await ta.decorate(a, t)
        t["is_completed"] = t["status"] == DONE
        t["is_completed_today"] = bool(t.get("completed_at")) and _uae_day(t["completed_at"]) == today
        t["my_completion"] = {"completed_at": t["completed_at"]} if t.get("completed_at") else None
    return rows


@router.get("/unified/{employee_id}")
async def get_unified_tasks(employee_id: str, request: Request):
    """SOP daily checklist steps + my open manual tasks (used by the SOP hub)."""
    a = await _actor(request)
    _same_person_or_admin(a, employee_id)
    from helpers.uae_date import uae_day_start_utc
    today_dt = uae_day_start_utc()
    employee = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not employee:
        return {"sop_tasks": [], "manual_tasks": [], "stats": {"total": 0, "completed": 0, "percentage": 0}}
    user_role = employee.get("role", "employee")
    acks = await db.sop_acknowledgments.find({"employee_id": employee_id}, {"_id": 0, "sop_code": 1}).to_list(1000)
    daily_sops = await db.sops.find({"sop_code": {"$in": [x["sop_code"] for x in acks]}, "status": "active", "requires_daily_checklist": True,
                                     "roles_applicable": {"$in": [user_role, "all"]}}, {"_id": 0}).to_list(100)
    done = await db.sop_daily_completions.find({"employee_id": employee_id, "completed_date": {"$gte": today_dt}}, {"_id": 0}).to_list(1000)
    done_keys = {f"{c['sop_code']}_{c['step_no']}": c for c in done}
    sop_tasks = []
    for sop in daily_sops:
        for step in sop.get("steps", []):
            key = f"{sop['sop_code']}_{step['step_no']}"
            c = done_keys.get(key)
            sop_tasks.append({"type": "sop", "sop_code": sop["sop_code"], "sop_title": sop["title"], "step_no": step["step_no"],
                              "title": step["step_title"], "description": step["step_description"], "is_completed": c is not None,
                              "completed_at": c["completed_at"].isoformat() if c and hasattr(c.get("completed_at"), "isoformat") else (c or {}).get("completed_at"),
                              "priority": "medium", "category": sop.get("category", "store_operations")})
    raw = await db.tasks.find({"$and": [{"$or": [{"assigned_to": employee_id}, {"assignees": employee_id}]}, {"status": {"$in": OPEN_STATUSES}}]}, {"_id": 0}).to_list(500)
    manual = [{"type": "manual", "task_id": t["task_id"], "title": t["title"], "description": t.get("description"),
               "is_completed": False, "completed_at": t.get("completed_at"), "due_date": t.get("due_date"),
               "priority": t.get("priority", "medium"), "category": t.get("category", "general"), "assigned_by": t.get("assigned_by"),
               "is_recurring": t.get("is_recurring", False), "status": ta.norm_status(t.get("status")), "is_overdue": ta.is_overdue(t)} for t in raw]
    ts, cs = len(sop_tasks), len([t for t in sop_tasks if t["is_completed"]])
    total, completed = ts + len(manual), cs
    return {"sop_tasks": sop_tasks, "manual_tasks": manual,
            "stats": {"total": total, "completed": completed, "pending": total - completed,
                      "percentage": round(completed / total * 100) if total else 0,
                      "sop_total": ts, "sop_completed": cs, "manual_total": len(manual), "manual_completed": 0}}


# ============ templates (read: everyone · change: Admin / HR) ============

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


def _tpl_steps(titles):
    return [{"idx": i, "title": t, "completed": False, "completed_at": None, "completed_by": None} for i, t in enumerate(titles)]


DEFAULT_TEMPLATES = [
    {"template_id": "TPL-ONBOARDING", "name": "Employee Onboarding Checklist", "description": "Complete onboarding checklist for new employees joining the team",
     "category": "hr", "priority": "high", "tags": ["onboarding", "hr", "new-employee"], "is_recurring": False, "is_system": True,
     "subtasks": _tpl_steps(["Complete employee registration form", "Submit ID & visa documents", "Collect uniform and name badge",
                             "System access setup (POS, email)", "Complete product knowledge training", "Review SOPs and acknowledge",
                             "Store tour and safety briefing", "Buddy assignment and introduction"])},
    {"template_id": "TPL-STORE-AUDIT", "name": "Store Audit", "description": "Comprehensive store audit covering display, inventory, cleanliness, and compliance",
     "category": "compliance", "priority": "high", "tags": ["audit", "store", "compliance"], "is_recurring": False, "is_system": True,
     "subtasks": _tpl_steps(["Check display arrangement and lighting", "Verify price tags on all items", "Inspect jewellery storage and safe",
                             "Review CCTV and security systems", "Check staff grooming and uniform", "Verify inventory count vs system",
                             "Inspect cleaning and housekeeping", "Review customer feedback log", "Check fire safety equipment"])},
    {"template_id": "TPL-INVENTORY", "name": "Inventory Check", "description": "Weekly inventory count and reconciliation process",
     "category": "inventory", "priority": "medium", "tags": ["inventory", "count", "reconciliation"], "is_recurring": True, "recurrence_pattern": "weekly", "is_system": True,
     "subtasks": _tpl_steps(["Print current stock report from system", "Physical count - Gold jewellery", "Physical count - Diamond jewellery",
                             "Physical count - Silver items", "Physical count - Accessories", "Reconcile physical vs system count",
                             "Report discrepancies to manager", "Update system with corrections"])},
    {"template_id": "TPL-DAILY-OPS", "name": "Daily Opening/Closing Procedures", "description": "Standard opening and closing procedures for store operations",
     "category": "operations", "priority": "medium", "tags": ["daily", "opening", "closing", "operations"], "is_recurring": True, "recurrence_pattern": "daily", "is_system": True,
     "subtasks": _tpl_steps(["Open safe and verify overnight seal", "Set up display counters", "Power on POS systems and test", "Check AC and lighting",
                             "Review daily targets and promotions", "End-of-day sales reconciliation", "Secure all jewellery in safe/vault",
                             "Close POS, print Z-report", "Final security check and lock up"])},
]


async def _require_task_admin(request: Request) -> ta.TaskActor:
    a = await _actor(request)
    if not a.is_admin:
        raise HTTPException(status_code=403, detail="Only Admin / HR can change task settings")
    return a


@router.get("/templates")
async def list_templates(request: Request):
    await _actor(request)
    return await db.task_templates.find({}, {"_id": 0}).sort("name", 1).to_list(200)


@router.get("/templates/{template_id}")
async def get_template(template_id: str, request: Request):
    await _actor(request)
    tpl = await db.task_templates.find_one({"template_id": template_id}, {"_id": 0})
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    return tpl


@router.post("/templates")
async def create_template(data: TemplateCreate, request: Request):
    a = await _require_task_admin(request)
    _check_fields(data.priority, data.category, data.recurrence_pattern if data.is_recurring else None)
    doc = {"template_id": f"TPL-{uuid.uuid4().hex[:8].upper()}", "name": data.name, "description": data.description, "category": data.category,
           "priority": data.priority, "subtasks": _subtasks(data.subtasks), "tags": data.tags or [], "is_recurring": data.is_recurring,
           "recurrence_pattern": data.recurrence_pattern, "is_system": False, "created_by": a.eid, "created_at": _now()}
    await db.task_templates.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/templates/{template_id}")
async def update_template(template_id: str, data: TemplateUpdate, request: Request):
    await _require_task_admin(request)
    update = {k: v for k, v in data.dict().items() if v is not None}
    if not update:
        raise HTTPException(status_code=400, detail="No fields to update")
    _check_fields(update.get("priority"), update.get("category"), update.get("recurrence_pattern"))
    if update.get("subtasks"):
        update["subtasks"] = _subtasks(update["subtasks"])
    result = await db.task_templates.update_one({"template_id": template_id}, {"$set": update})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return await db.task_templates.find_one({"template_id": template_id}, {"_id": 0})


@router.delete("/templates/{template_id}")
async def delete_template(template_id: str, request: Request):
    await _require_task_admin(request)
    result = await db.task_templates.delete_one({"template_id": template_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"message": "Template deleted"}


@router.post("/templates/seed")
async def seed_templates(request: Request):
    await _require_task_admin(request)
    seeded = 0
    for tpl in DEFAULT_TEMPLATES:
        if not await db.task_templates.find_one({"template_id": tpl["template_id"]}):
            await db.task_templates.insert_one({**tpl, "created_at": _now()})
            seeded += 1
    return {"message": f"Seeded {seeded} templates", "total": await db.task_templates.count_documents({})}


@router.post("/from-template/{template_id}")
async def create_task_from_template(template_id: str, request: Request, assigned_to: str = Query(...), assigned_by: str = Query(None),
                                    due_date: str = Query(None), start_date: str = Query(None)):
    a = await _actor(request)
    tpl = await db.task_templates.find_one({"template_id": template_id}, {"_id": 0})
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    await _active_users([assigned_to])
    await ta.check_assignable(a, [assigned_to])
    start, due = _date(start_date, "Start date"), _date(due_date, "Due date")
    _check_fields(start=start, due=due)
    doc = await _insert(_new_doc(title=tpl["name"], description=tpl.get("description"), assignees=[assigned_to], followers=[], assigned_by=a.eid,
                                 start_date=start, due_date=due, priority=tpl.get("priority", "medium"), category=tpl.get("category", "general"),
                                 branch_id=await _default_branch([assigned_to], a.eid), is_recurring=tpl.get("is_recurring", False),
                                 recurrence_pattern=tpl.get("recurrence_pattern"), subtasks=_subtasks(tpl.get("subtasks")), tags=tpl.get("tags"),
                                 log_details=f"Created from template: {tpl['name']}", extra={"template_id": template_id}))
    await _notify_task([assigned_to], f"New task: {tpl['name']}", f"Assigned by {await _name(a.eid)}. Priority: {tpl.get('priority', 'medium').upper()}", doc["task_id"], skip=a.eid)
    return await ta.decorate(a, doc)


class BulkAssign(_TaskText):
    employee_ids: List[str]
    assigned_by: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    priority: str = "medium"
    category: str = "general"
    template_id: Optional[str] = None
    subtasks: Optional[List[SubtaskModel]] = None
    tags: Optional[List[str]] = None


@router.post("/bulk-assign")
async def bulk_assign_tasks(payload: BulkAssign, request: Request):
    """One private task copy per employee."""
    a = await _actor(request)
    ids = list(dict.fromkeys(payload.employee_ids or []))
    if not ids:
        raise HTTPException(status_code=400, detail="No employees selected")
    await _active_users(ids)
    await ta.check_assignable(a, ids)
    tpl = None
    if payload.template_id:
        tpl = await db.task_templates.find_one({"template_id": payload.template_id}, {"_id": 0})
        if not tpl:
            raise HTTPException(status_code=404, detail="Template not found")
    title = tpl["name"] if tpl else payload.title
    priority = tpl.get("priority", "medium") if tpl else payload.priority
    category = tpl.get("category", "general") if tpl else payload.category
    start, due = _date(payload.start_date, "Start date"), _date(payload.due_date, "Due date")
    _check_fields(priority, category, start=start, due=due, title=title or "")
    group, created, name = _now(), [], await _name(a.eid)
    for emp in ids:
        doc = await _insert(_new_doc(title=title, description=tpl.get("description") if tpl else payload.description, assignees=[emp], followers=[],
                                     assigned_by=a.eid, start_date=start, due_date=due, priority=priority, category=category,
                                     branch_id=await _default_branch([emp], a.eid),
                                     is_recurring=tpl.get("is_recurring", False) if tpl else False,
                                     recurrence_pattern=tpl.get("recurrence_pattern") if tpl else None,
                                     subtasks=_subtasks(tpl.get("subtasks") if tpl else payload.subtasks), tags=(tpl or {}).get("tags") or payload.tags,
                                     log_details=f"Bulk assigned to {emp} ({len(ids)} employees)",
                                     extra={"bulk_assign_group": group, "template_id": payload.template_id}))
        created.append(doc["task_id"])
        await _notify_task([emp], f"New task: {title}", f"Assigned by {name}. Priority: {priority.upper()}", doc["task_id"], skip=a.eid)
    return {"message": f"Bulk assigned {len(created)} tasks", "task_ids": created, "employee_count": len(ids)}


@router.get("/recurring")
async def list_series(request: Request, include_stopped: bool = True):
    """Repeating tasks this person may see (Admin / HR: all · managers: theirs, team + branch · others: theirs)."""
    a = await _actor(request)
    parts = [p for p in [_series_filter(a), None if include_stopped else {"active": True}] if p]
    q = {"$and": parts} if len(parts) > 1 else (parts[0] if parts else {})
    rows = await db.task_series.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return {"series": [await _decorate_series(a, s) for s in rows]}


@router.put("/recurring/{series_id}")
async def update_series(series_id: str, data: SeriesUpdate, request: Request):
    """Pause / resume, or change the title, description, priority or end date (future tasks only)."""
    a = await _actor(request)
    s = await _require_series(a, series_id, manage=True)
    upd = {k: v for k, v in data.model_dump().items() if v is not None and k != "end_date"}
    if "end_date" in data.model_fields_set:
        end = _date(data.end_date, "End date")
        if end and end < s["start_date"]:
            raise HTTPException(status_code=400, detail="The end date is before the start date")
        upd["end_date"] = end
    _check_fields(upd.get("priority"), title=upd.get("title"))
    if not upd:
        raise HTTPException(status_code=400, detail="No changes")
    upd["updated_at"] = _now()
    await db.task_series.update_one({"series_id": series_id}, {"$set": upd})
    s = await db.task_series.find_one({"series_id": series_id}, {"_id": 0})
    if upd.get("active") is True:   # resumed today: make today's task if the rule falls on today
        await _make_occurrence(s, ta.uae_today())
        s = await db.task_series.find_one({"series_id": series_id}, {"_id": 0})
    return await _decorate_series(a, s)


@router.delete("/recurring/{series_id}")
async def delete_series(series_id: str, request: Request):
    """Stop for good. Tasks already made stay as they are."""
    a = await _actor(request)
    await _require_series(a, series_id, manage=True)
    await db.task_series.delete_one({"series_id": series_id})
    return {"ok": True}


@router.post("/recurring/run")
@router.post("/recurring/generate")
async def run_series_now(request: Request):
    """Admin: make today's repeating tasks now (it also runs by itself just after midnight UAE and at start-up)."""
    await _require_task_admin(request)
    return await generate_due_occurrences()


@router.get("/board")
async def task_board(
    request: Request, search: str = Query(None), priority: str = Query(None), assignee: str = Query(None),
    branch_id: str = Query(None), scope: str = Query("all"), done_days: int = Query(14, ge=1, le=90),
):
    """Kanban: open tasks in To Do / In Progress / In Review, plus tasks done in the last `done_days` days.
    Each card carries the moves this person may make, so the board only accepts drops the server would accept."""
    a = await _actor(request)
    from datetime import timedelta
    since = (datetime.now(timezone.utc) - timedelta(days=done_days)).isoformat()
    q = _build_query(a, scope=scope, priority=priority, who=assignee, branch_id=branch_id, search=search)
    q = {"$and": [q, {"$or": [{"status": {"$in": OPEN_STATUSES}}, {"status": DONE, "completed_at": {"$gte": since}}]}]} if q else \
        {"$or": [{"status": {"$in": OPEN_STATUSES}}, {"status": DONE, "completed_at": {"$gte": since}}]}
    rows = await db.tasks.find(q, _LIST_FIELDS).to_list(2000)
    reviewers = await ta.reviewer_ids(a, rows)
    kids = await ta.open_children_counts([t["task_id"] for t in rows])
    await _add_parents(a, rows)
    prank = {p: i for i, p in enumerate(reversed(PRIORITIES))}
    cols = {s: [] for s in (TODO, IN_PROGRESS, IN_REVIEW, DONE)}
    for t in rows:
        await ta.decorate(a, t)
        t["open_children"] = kids.get(t["task_id"], 0)
        t["allowed_moves"] = ta.moves_for(a, t, t["task_id"] in reviewers, t["open_children"])
        if t["status"] in cols:
            cols[t["status"]].append(t)
    for k, v in cols.items():
        if k == DONE:
            v.sort(key=lambda t: t.get("completed_at") or "", reverse=True)
        else:
            v.sort(key=lambda t: (t.get("due_date") or "9999-99-99", prank.get(t.get("priority"), 9)))
        cols[k] = v[:200]
    return {"columns": cols, "counts": {k: len(v) for k, v in cols.items()}, "today": ta.uae_today(), "done_days": done_days}


@router.post("/reminders/run")
async def run_reminders_now(request: Request):
    """Admin: send today's "due tomorrow" reminders now (normally sent at 09:00 UAE)."""
    await _require_task_admin(request)
    from routes.task_reminders import fire_due_tomorrow
    return await fire_due_tomorrow(force=True)


@router.post("/admin/migrate-statuses")
async def migrate_statuses(request: Request):
    """Admin: rewrite tasks still on the old statuses (also runs once at start-up). A backup copy is kept."""
    await _require_task_admin(request)
    return await ta.migrate_legacy_statuses()


# ============ one task ============

@router.get("/{task_id}")
async def get_task(task_id: str, request: Request):
    a = await _actor(request)
    t = await ta.decorate(a, await ta.require_view(a, task_id), full=True)
    # subtasks this person may see, the task it belongs to, and the repeating task that made it
    kids = await db.tasks.find({"parent_task_id": task_id}, {"_id": 0, "comments": 0, "activity_log": 0}).to_list(200)
    t["children"] = [await ta.decorate(a, k) for k in kids if ta.can_view(a, k)]
    t["children"].sort(key=lambda k: (k["status"] in CLOSED_STATUSES, k.get("due_date") or "9999-99-99"))
    if t.get("parent_task_id"):
        p = await db.tasks.find_one({"task_id": t["parent_task_id"]}, {"_id": 0, "comments": 0, "activity_log": 0})
        t["parent"] = {"task_id": p["task_id"], "title": p.get("title"), "status": ta.norm_status(p.get("status"))} if p and ta.can_view(a, p) else None
    if t.get("series_id"):
        s = await db.task_series.find_one({"series_id": t["series_id"]}, {"_id": 0})
        t["series"] = {"series_id": s["series_id"], "label": ts.describe(s), "active": bool(s.get("active"))} if s else \
            {"series_id": t["series_id"], "label": t.get("repeat_label") or "Repeating task (stopped)", "active": False}
    t["can_add_subtask"] = (ta.manages(a, t) or a.eid in t["assignees"]) and t["status"] not in CLOSED_STATUSES and not t.get("parent_task_id")
    from routes.task_work import task_extras   # phase 3: project / milestone names, time logged, my timer
    await task_extras(a, t)
    return t


@router.put("/{task_id}")
async def update_task(task_id: str, data: TaskUpdate, request: Request):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    if not ta.manages(a, task):
        raise HTTPException(status_code=403, detail="Only the person who created this task, their manager or an admin can edit it")
    update = {k: v for k, v in data.dict().items() if v is not None and k not in ("project_id", "milestone_id")}
    if "project_id" in data.model_fields_set or "milestone_id" in data.model_fields_set:
        from routes.task_work import check_project_link
        pid = (data.project_id if "project_id" in data.model_fields_set else task.get("project_id")) or None
        update.update(await check_project_link(a, pid, (data.milestone_id or None) if pid else None))
    for k in ("start_date", "due_date"):
        if k in data.model_fields_set:   # an empty value clears the date
            update[k] = _date(getattr(data, k), k.replace("_", " ").capitalize())
    start = update["start_date"] if "start_date" in update else task.get("start_date")
    due = update["due_date"] if "due_date" in update else task.get("due_date")
    _check_fields(update.get("priority"), update.get("category"), start=start, due=due, title=update.get("title"))
    if "assignees" in update or "assigned_to" in update:
        new = list(dict.fromkeys(ta.as_list(update.pop("assignees", None)) or ta.as_list(update.pop("assigned_to", None))))
        if not new:
            raise HTTPException(status_code=400, detail="At least one assignee is required")
        await _active_users(new)
        added_people = [x for x in new if x not in ta.assignees_of(task)]
        if added_people:   # only people newly put on the task are checked against who this person may assign
            await ta.check_assignable(a, added_people)
        update["assigned_to"] = new
        update["assignees"] = new
    if "followers" in update:
        update["followers"] = await _active_users([f for f in dict.fromkeys(ta.as_list(update["followers"]))
                                                   if f not in update.get("assigned_to", ta.assignees_of(task))])
    if not update:
        raise HTTPException(status_code=400, detail="No fields to update")
    update["updated_at"] = _now()
    changed = ", ".join(k for k in update if k != "updated_at")
    await db.tasks.update_one({"task_id": task_id}, {"$set": update, "$push": {"activity_log": _log_entry("edited", a.eid, f"Changed: {changed}")}})
    added = [x for x in update.get("assigned_to", []) if x not in ta.assignees_of(task)]
    if added:
        await _notify_task(added, f"New task: {update.get('title', task['title'])}", f"Assigned by {await _name(a.eid)}", task_id, skip=a.eid)
    return await ta.decorate(a, await ta.require_task(task_id), full=True)


@router.delete("/{task_id}")
async def delete_task(task_id: str, request: Request):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    if not (a.is_admin or str(task.get("assigned_by") or "") == a.eid):
        raise HTTPException(status_code=403, detail="Only the person who created this task or an admin can delete it")
    await db.tasks.delete_one({"task_id": task_id})
    await db.tasks.update_many({"parent_task_id": task_id}, {"$set": {"parent_task_id": None}})   # its subtasks become normal tasks
    return {"message": "Task deleted"}


@router.put("/{task_id}/status")
async def update_status(task_id: str, data: StatusUpdate, request: Request):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    new = ta.norm_status(data.status)
    if new not in STATUSES:
        raise HTTPException(status_code=400, detail=f"Unknown status '{data.status}'")
    open_kids = await ta.count_open_children(task_id)
    if new == DONE and open_kids:
        raise HTTPException(status_code=400, detail=f"Finish or cancel its {open_kids} open subtask{'s' if open_kids > 1 else ''} first")
    allowed = await ta.allowed_moves(a, task, open_kids)
    if new not in allowed:
        nice = ", ".join(STATUS_LABELS[s] for s in allowed) or "none"
        raise HTTPException(status_code=403, detail=f"You cannot move this task from {STATUS_LABELS[task['status']]} to {STATUS_LABELS[new]}. You can: {nice}")
    if new in (IN_PROGRESS, IN_REVIEW, DONE) and task.get("dependencies"):
        for dep_id in task["dependencies"]:
            dep = await db.tasks.find_one({"task_id": dep_id}, {"_id": 0, "status": 1, "title": 1})
            if dep and ta.norm_status(dep.get("status")) != DONE:
                raise HTTPException(status_code=400, detail=f"Finish {dep_id} ({dep.get('title', '')}) first")
    now = _now()
    updates = {"status": new, "updated_at": now}
    if new == IN_PROGRESS and not task.get("started_at"):
        updates["started_at"] = now
    if new == IN_REVIEW:
        updates["submitted_at"] = now
    if new == DONE:
        updates["completed_at"] = now
        updates["completed_by"] = a.eid
    elif task.get("completed_at"):
        updates["completed_at"] = None
    note = (data.notes or "").strip()
    log = _log_entry(f"status_{new}", a.eid, f"{STATUS_LABELS[task['status']]} → {STATUS_LABELS[new]}" + (f": {note}" if note else ""))
    await db.tasks.update_one({"task_id": task_id}, {"$set": updates, "$push": {"activity_log": log}})

    me = await _name(a.eid)
    people = ta.assignees_of(task) + ta.as_list(task.get("followers"))
    if new == IN_REVIEW:
        reviewers = [task.get("assigned_by")]
        await _notify_task(reviewers + ta.as_list(task.get("followers")), f"Sent for review: {task['title']}", f"{me} finished this task and sent it for review.", task_id, skip=a.eid)
    elif new == DONE:
        await _notify_task(people + [task.get("assigned_by")], f"Task done: {task['title']}", note or f"Marked done by {me}", task_id, skip=a.eid)
    elif new == IN_PROGRESS and task["status"] in (IN_REVIEW, DONE):
        await _notify_task(ta.assignees_of(task), f"Sent back: {task['title']}", note or f"{me} sent this task back to In Progress", task_id, skip=a.eid)
    elif new == ta.CANCELLED:
        await _notify_task(people, f"Task cancelled: {task['title']}", note or f"Cancelled by {me}", task_id, skip=a.eid)
    return await ta.decorate(a, await ta.require_task(task_id), full=True)


@router.post("/{task_id}/complete")
async def complete_task(task_id: str, request: Request):
    """One-tap finish (SOP hub): the assignee sends it for review, or marks it Done when they also assigned it."""
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    allowed = await ta.allowed_moves(a, task)
    target = DONE if DONE in allowed else IN_REVIEW if IN_REVIEW in allowed else None
    if target is None and task["status"] == TODO and IN_PROGRESS in allowed:
        await update_status(task_id, StatusUpdate(status=IN_PROGRESS), request)
        task = await ta.require_task(task_id)
        allowed = await ta.allowed_moves(a, task)
        target = DONE if DONE in allowed else IN_REVIEW if IN_REVIEW in allowed else None
    if target is None:
        raise HTTPException(status_code=403, detail="You cannot finish this task")
    return await update_status(task_id, StatusUpdate(status=target), request)


@router.post("/{task_id}/comments")
async def add_comment(task_id: str, data: CommentCreate, request: Request):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    text = (data.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Write a comment first")
    if len(text) > 4000:
        raise HTTPException(status_code=400, detail="A comment can be at most 4000 characters")
    name = await _name(a.eid)
    members = set(ta.assignees_of(task)) | set(ta.as_list(task.get("followers"))) | {str(task.get("assigned_by") or "")}
    mentions = [m for m in dict.fromkeys(ta.as_list(data.mentions)) if m != a.eid]
    # anyone may mention the task's own people; only someone who manages the task may pull a new person in
    if not ta.manages(a, task):
        mentions = [m for m in mentions if m in members]
    else:
        mentions = [m for m in mentions if m in members or await db.users.find_one({"employee_id": m, "is_active": {"$ne": False}}, {"_id": 1})]
    comment = {"id": uuid.uuid4().hex[:8], "employee_id": a.eid, "employee_name": name, "text": text, "mentions": mentions, "created_at": _now()}
    await db.tasks.update_one({"task_id": task_id}, {"$push": {"comments": comment}, "$set": {"updated_at": _now()}})
    newcomers = [m for m in mentions if m not in members]
    if newcomers:
        await db.tasks.update_one({"task_id": task_id}, {"$addToSet": {"followers": {"$each": newcomers}}})
    await _notify_task(mentions, f"You were mentioned in: {task['title']}", f"{name}: {text[:80]}", task_id, skip=a.eid)
    audience = [m for m in members if m not in mentions]
    await _notify_task(audience, f"New comment on: {task['title']}", f"{name}: {text[:100]}", task_id, skip=a.eid)
    return comment


@router.put("/{task_id}/comments/{comment_id}")
async def edit_comment(task_id: str, comment_id: str, data: CommentEdit, request: Request):
    """Only the person who wrote a comment can change it."""
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    text = (data.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="A comment cannot be empty")
    if len(text) > 4000:
        raise HTTPException(status_code=400, detail="A comment can be at most 4000 characters")
    comments = task.get("comments") or []
    c = next((x for x in comments if x.get("id") == comment_id), None)
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")
    if c.get("employee_id") != a.eid:
        raise HTTPException(status_code=403, detail="You can only change your own comments")
    c.update({"text": text, "edited_at": _now()})
    await db.tasks.update_one({"task_id": task_id}, {"$set": {"comments": comments, "updated_at": _now()}})
    return c


@router.delete("/{task_id}/comments/{comment_id}")
async def delete_comment(task_id: str, comment_id: str, request: Request):
    """The writer, the task creator / their manager / an admin can remove a comment."""
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    c = next((x for x in task.get("comments") or [] if x.get("id") == comment_id), None)
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")
    if not (c.get("employee_id") == a.eid or ta.manages(a, task)):
        raise HTTPException(status_code=403, detail="You can only remove your own comments")
    await db.tasks.update_one({"task_id": task_id}, {"$pull": {"comments": {"id": comment_id}},
                                                    "$push": {"activity_log": _log_entry("comment_removed", a.eid, (c.get("text") or "")[:60])},
                                                    "$set": {"updated_at": _now()}})
    return {"ok": True}


@router.delete("/{task_id}/subtasks/{idx}")
async def remove_checklist_item(task_id: str, idx: int, request: Request):
    """Remove one checklist line (stored as `subtasks` for older screens)."""
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    if not (ta.manages(a, task) or a.eid in ta.assignees_of(task)):
        raise HTTPException(status_code=403, detail="Only the people working on this task can change its checklist")
    items = task.get("subtasks") or []
    if idx < 0 or idx >= len(items):
        raise HTTPException(status_code=404, detail="Checklist item not found")
    gone = items.pop(idx)
    for i, it in enumerate(items):
        it["idx"] = i
    await db.tasks.update_one({"task_id": task_id}, {"$set": {"subtasks": items, "updated_at": _now()},
                                                    "$push": {"activity_log": _log_entry("checklist_removed", a.eid, gone.get("title"))}})
    return {"ok": True, "subtasks": items}


@router.post("/{task_id}/subtasks")
async def add_subtask(task_id: str, subtask: SubtaskModel, request: Request):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    if not (ta.manages(a, task) or a.eid in ta.assignees_of(task)):
        raise HTTPException(status_code=403, detail="Only the people working on this task can add subtasks")
    if not subtask.title.strip():
        raise HTTPException(status_code=400, detail="Subtask title is required")
    st = {"idx": len(task.get("subtasks") or []), "title": subtask.title.strip(), "completed": False, "completed_at": None, "completed_by": None}
    await db.tasks.update_one({"task_id": task_id}, {"$push": {"subtasks": st}, "$set": {"updated_at": _now()}})
    return st


@router.put("/{task_id}/subtasks/{idx}")
async def toggle_subtask(task_id: str, idx: int, request: Request, data: Optional[SubtaskToggle] = None):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    if not (ta.manages(a, task) or a.eid in ta.assignees_of(task)):
        raise HTTPException(status_code=403, detail="Only the people working on this task can tick its subtasks")
    subs = task.get("subtasks") or []
    if idx < 0 or idx >= len(subs):
        raise HTTPException(status_code=404, detail="Subtask not found")
    cur = bool(subs[idx].get("completed"))
    subs[idx].update({"completed": not cur, "completed_at": None if cur else _now(), "completed_by": None if cur else a.eid})
    await db.tasks.update_one({"task_id": task_id}, {"$set": {"subtasks": subs, "updated_at": _now()}})
    return {"toggled": not cur, "subtask": subs[idx]}


@router.post("/{task_id}/seen")
async def mark_task_seen(task_id: str, request: Request, data: Optional[SeenRequest] = None):
    a = await _actor(request)
    await ta.require_view(a, task_id)
    await db.task_reads.update_one({"employee_id": a.eid, "task_id": task_id}, {"$set": {"last_seen_at": _now()}}, upsert=True)
    return {"ok": True}


@router.post("/{task_id}/follow")
async def follow_task(task_id: str, request: Request, data: Optional[FollowRequest] = None):
    """Follow a task you can already see (following never opens a task you could not see)."""
    a = await _actor(request)
    await ta.require_view(a, task_id)
    await db.tasks.update_one({"task_id": task_id}, {"$addToSet": {"followers": a.eid}, "$set": {"updated_at": _now()}})
    return await ta.decorate(a, await ta.require_task(task_id), full=True)


@router.post("/{task_id}/unfollow")
async def unfollow_task(task_id: str, request: Request, data: Optional[FollowRequest] = None):
    a = await _actor(request)
    await ta.require_view(a, task_id)
    await db.tasks.update_one({"task_id": task_id}, {"$pull": {"followers": a.eid}, "$set": {"updated_at": _now()}})
    task = await ta.require_task(task_id)
    return await ta.decorate(a, task, full=True) if ta.can_view(a, task) else {"task_id": task_id, "unfollowed": True}


# ============ attachments ============

def _check_file(filename: str, content_type: Optional[str], content: bytes) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    ctype = (content_type or "").split(";")[0].strip().lower() or _EXT_TYPES.get(ext, "")
    if ctype not in _ATTACHMENT_TYPES or _EXT_TYPES.get(ext) != ctype:
        raise HTTPException(status_code=400, detail="Only pictures (JPG, PNG, GIF, WEBP), PDF, Word and Excel files can be attached")
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty")
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=400, detail="A file can be at most 10 MB")
    if not any(content.startswith(sig) for sig in _ATTACHMENT_TYPES[ctype]) or (ctype == "image/webp" and content[8:12] != b"WEBP"):
        raise HTTPException(status_code=400, detail="The file does not match its type. Please attach the original file.")
    return ctype


async def _save_attachment(a: ta.TaskActor, task: dict, filename: str, content_type: Optional[str], content: bytes) -> dict:
    from starlette.concurrency import run_in_threadpool
    from helpers.object_storage import APP_NAME, put_object
    if not (a.eid in ta.assignees_of(task) or ta.manages(a, task)):
        raise HTTPException(status_code=403, detail="Only the people working on this task can attach files")
    if len(task.get("attachments") or []) >= MAX_ATTACHMENTS:
        raise HTTPException(status_code=400, detail=f"A task can have at most {MAX_ATTACHMENTS} files")
    filename = re.sub(r"[\\/\x00-\x1f]", "_", (filename or "file").strip())[:120] or "file"
    ctype = _check_file(filename, content_type, content)
    att_id = f"ATT-{uuid.uuid4().hex[:10].upper()}"
    path = f"{APP_NAME}/tasks/{task['task_id']}/{att_id}.{filename.rsplit('.', 1)[-1].lower()}"
    if not await run_in_threadpool(put_object, path, content, ctype):
        raise HTTPException(status_code=503, detail="File storage is unavailable. Please try again in a minute.")
    rec = {"attachment_id": att_id, "filename": filename, "storage_path": path, "content_type": ctype, "size": len(content),
           "uploaded_by": a.eid, "uploaded_at": _now()}
    await db.tasks.update_one({"task_id": task["task_id"]}, {"$push": {"attachments": rec, "activity_log": _log_entry("attachment_added", a.eid, filename)},
                                                            "$set": {"updated_at": _now()}})
    return {k: rec[k] for k in ("attachment_id", "filename", "content_type", "size", "uploaded_by", "uploaded_at")}


@router.post("/{task_id}/attachments/base64")
async def upload_attachment_base64(task_id: str, att: Base64Attachment, request: Request):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    data = att.base64_data.split(",", 1)[1] if "," in att.base64_data[:100] else att.base64_data
    if len(data) > MAX_ATTACHMENT_BYTES * 4 // 3 + 8:
        raise HTTPException(status_code=400, detail="A file can be at most 10 MB")
    try:
        content = base64.b64decode(data, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="The file could not be read")
    return await _save_attachment(a, task, att.filename, att.content_type, content)


@router.post("/{task_id}/attachments")
async def upload_attachment(task_id: str, request: Request, file: UploadFile = File(...)):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    content = await file.read(MAX_ATTACHMENT_BYTES + 1)
    return await _save_attachment(a, task, file.filename or "file", file.content_type, content)


@router.get("/{task_id}/attachments/{attachment_id}")
async def get_attachment(task_id: str, attachment_id: str, request: Request, download: bool = False):
    from urllib.parse import quote
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import Response
    from helpers.object_storage import get_object
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    att = next((x for x in task.get("attachments") or [] if x.get("attachment_id") == attachment_id), None)
    if not att:
        raise HTTPException(status_code=404, detail="File not found")
    got = await run_in_threadpool(get_object, att["storage_path"])
    if not got:
        raise HTTPException(status_code=404, detail="This file is no longer available")
    ctype = att.get("content_type") or "application/octet-stream"
    inline = ctype in _INLINE_TYPES and not download
    return Response(content=got[0], media_type=ctype if inline else "application/octet-stream",
                    headers={"Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(att['filename'])}",
                             "Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.delete("/{task_id}/attachments/{attachment_id}")
async def delete_attachment(task_id: str, attachment_id: str, request: Request):
    a = await _actor(request)
    task = await ta.require_view(a, task_id)
    att = next((x for x in task.get("attachments") or [] if x.get("attachment_id") == attachment_id), None)
    if not att:
        raise HTTPException(status_code=404, detail="File not found")
    if not (att.get("uploaded_by") == a.eid or ta.manages(a, task)):
        raise HTTPException(status_code=403, detail="Only the person who attached this file, the task creator or an admin can remove it")
    await db.tasks.update_one({"task_id": task_id}, {"$pull": {"attachments": {"attachment_id": attachment_id}},
                                                    "$push": {"activity_log": _log_entry("attachment_removed", a.eid, att.get("filename"))},
                                                    "$set": {"updated_at": _now()}})
    return {"ok": True}
