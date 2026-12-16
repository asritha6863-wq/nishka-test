"""Tasks phase 3 — projects + milestones, calendar, start/stop timer + timesheet, reports and Excel export.

Registered in server.py BEFORE routes.tasks, so /api/tasks/projects, /calendar, /timesheet … are matched before
/api/tasks/{task_id}. Every list uses the same visibility as the rest of Tasks (helpers.task_access).
"""
import io
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator

from database import db
from helpers import task_access as ta
from helpers import task_series as ts
from helpers.branch_scope import branch_match_regex, normalize_branch
from helpers.session_auth import current_actor
from helpers.task_access import CANCELLED, CLOSED_STATUSES, DONE, OPEN_STATUSES

router = APIRouter(prefix="/api/tasks", tags=["Tasks: projects, time, reports"])

PROJECT_STATUSES = ["active", "completed", "archived"]
PROJECTS_ON = False   # the owner removed the Projects module: no /api/tasks/projects routes, tasks are not linked to projects (data is kept)
MAX_TIMER_MINUTES = 16 * 60          # a timer left running overnight is cut at 16 hours
MAX_MANUAL_MINUTES = 16 * 60
MANUAL_BACK_DAYS = 31                # time can be added by hand for the last 31 days


def _now():
    return datetime.now(timezone.utc).isoformat()


def _plain(v):
    if isinstance(v, str):
        return v.replace("<", "‹").replace(">", "›")
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


class _Text(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _no_markup(cls, v):
        return _plain(v)


def _date(v: Optional[str], field: str) -> Optional[str]:
    if v in (None, ""):
        return None
    s = str(v).strip()[:10]
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field} must be a date (YYYY-MM-DD)")
    return s


async def _actor(request: Request) -> ta.TaskActor:
    return await ta.load_actor(current_actor(request))


def _uae_day(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (dt + ta.UAE).strftime("%Y-%m-%d")
    except Exception:
        return str(iso)[:10]


async def _names(ids) -> dict:
    ids = [i for i in set(ids) if i]
    return {u["employee_id"]: u.get("name") or u["employee_id"]
            async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1})}


def _and(*parts) -> dict:
    p = [x for x in parts if x]
    return {"$and": p} if len(p) > 1 else (p[0] if p else {})


# ======================================================================================================================
# PROJECTS
# ======================================================================================================================

class MilestoneIn(_Text):
    title: str
    due_date: Optional[str] = None


class ProjectCreate(_Text):
    title: str
    description: Optional[str] = None
    branch_id: Optional[str] = None
    members: Optional[List[str]] = None
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    milestones: Optional[List[MilestoneIn]] = None


class ProjectUpdate(_Text):
    title: Optional[str] = None
    description: Optional[str] = None
    branch_id: Optional[str] = None
    members: Optional[List[str]] = None
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    status: Optional[str] = None


def _project_filter(a: ta.TaskActor) -> Optional[dict]:
    if a.is_admin:
        return None
    ors = [{"owner": a.eid}, {"members": a.eid}]
    if a.scope == "team":
        if a.team:
            ors += [{"owner": {"$in": a.team}}, {"members": {"$in": a.team}}]
        ors += [{"branch_id": branch_match_regex(b)} for b in (a.branches or [])]
    return {"$or": ors}


def can_manage_project(a: ta.TaskActor, p: dict) -> bool:
    if a.is_admin or p.get("owner") == a.eid:
        return True
    if a.scope != "team":
        return False
    return bool(p.get("branch_id")) and normalize_branch(p["branch_id"]) in set(a.branches or [])


def can_add_to_project(a: ta.TaskActor, p: dict) -> bool:
    return can_manage_project(a, p) or a.eid in (p.get("members") or [])


async def _require_project(a: ta.TaskActor, pid: str, manage: bool = False) -> dict:
    f = _project_filter(a)
    p = await db.task_projects.find_one(_and({"project_id": pid}, f), {"_id": 0})
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    if manage and not can_manage_project(a, p):
        raise HTTPException(status_code=403, detail="Only the project owner, the branch manager or an admin can change this project")
    return p


async def check_project_link(a: ta.TaskActor, project_id: Optional[str], milestone_id: Optional[str]) -> dict:
    """Used by task create / edit: the project must be one this person may add tasks to, the milestone must be in it."""
    if not PROJECTS_ON:
        return {}
    if not project_id:
        if milestone_id:
            raise HTTPException(status_code=400, detail="Pick the project before the milestone")
        return {"project_id": None, "milestone_id": None}
    p = await _require_project(a, project_id)
    if not can_add_to_project(a, p):
        raise HTTPException(status_code=403, detail="Only the project's owner, members or branch manager can add tasks to it")
    if p.get("status") != "active":
        raise HTTPException(status_code=400, detail="This project is closed. Reopen it before adding tasks.")
    if milestone_id and not any(m["milestone_id"] == milestone_id for m in p.get("milestones") or []):
        raise HTTPException(status_code=400, detail="That milestone is not in this project")
    return {"project_id": project_id, "milestone_id": milestone_id or None}


def _progress(tasks: List[dict]) -> dict:
    live = [t for t in tasks if ta.norm_status(t.get("status")) != CANCELLED]
    done = sum(1 for t in live if ta.norm_status(t.get("status")) == DONE)
    overdue = sum(1 for t in live if ta.is_overdue(t))
    return {"total": len(live), "done": done, "overdue": overdue, "percent": round(done / len(live) * 100) if live else 0}


async def _decorate_project(a: ta.TaskActor, p: dict, tasks: List[dict]) -> dict:
    today = ta.uae_today()
    p["progress"] = _progress(tasks)
    ms = []
    for m in p.get("milestones") or []:
        mt = [t for t in tasks if t.get("milestone_id") == m["milestone_id"]]
        pr = _progress(mt)
        state = "done" if pr["total"] and pr["done"] == pr["total"] else ("overdue" if m.get("due_date") and m["due_date"] < today else "open")
        ms.append({**m, "progress": pr, "state": state})
    p["milestones"] = ms
    p["can_manage"] = can_manage_project(a, p)
    p["can_add_tasks"] = can_add_to_project(a, p) and p.get("status") == "active"
    p["is_overdue"] = bool(p.get("due_date") and p["due_date"] < today and p.get("status") == "active" and p["progress"]["percent"] < 100)
    return p


def _milestones(items, start=None, due=None) -> list:
    out = []
    for m in items or []:
        title = (m.title if hasattr(m, "title") else m.get("title") or "").strip()
        if not title:
            continue
        md = _date(m.due_date if hasattr(m, "due_date") else m.get("due_date"), "Milestone date")
        out.append({"milestone_id": f"MS-{uuid.uuid4().hex[:6].upper()}", "title": title[:120], "due_date": md})
    return out


@router.get("/projects")
async def list_projects(request: Request, status: str = Query("active")):
    a = await _actor(request)
    q = _and(_project_filter(a), {"status": status} if status in PROJECT_STATUSES else None)
    rows = await db.task_projects.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    ids = [p["project_id"] for p in rows]
    tasks = await db.tasks.find({"project_id": {"$in": ids}}, {"_id": 0, "project_id": 1, "milestone_id": 1, "status": 1, "due_date": 1}).to_list(20000) if ids else []
    names = await _names([p.get("owner") for p in rows])
    out = []
    for p in rows:
        d = await _decorate_project(a, p, [t for t in tasks if t.get("project_id") == p["project_id"]])
        d["owner_name"] = names.get(p.get("owner"), p.get("owner"))
        out.append(d)
    return {"projects": out, "can_create": a.is_admin or (a.scope == "team" and a.can_add)}


@router.post("/projects")
async def create_project(data: ProjectCreate, request: Request):
    a = await _actor(request)
    if not (a.is_admin or (a.scope == "team" and a.can_add)):
        raise HTTPException(status_code=403, detail="Only managers and Admin / HR can create projects")
    title = (data.title or "").strip()
    if not title or len(title) > 150:
        raise HTTPException(status_code=400, detail="Give the project a title (up to 150 characters)")
    start, due = _date(data.start_date, "Start date"), _date(data.due_date, "Due date")
    if start and due and start > due:
        raise HTTPException(status_code=400, detail="The start date is after the due date")
    members = [m for m in dict.fromkeys(ta.as_list(data.members)) if m != a.eid]
    if members:
        await ta.check_assignable(a, members)   # the same people this person may give tasks to
    branch = data.branch_id or (await db.users.find_one({"employee_id": a.eid}, {"_id": 0, "branch_id": 1}) or {}).get("branch_id")
    if not a.is_admin and branch and normalize_branch(branch) not in set(a.branches or []):
        raise HTTPException(status_code=403, detail="You can only create projects for your own branch")
    now = _now()
    p = {"project_id": f"PRJ-{uuid.uuid4().hex[:8].upper()}", "title": title, "description": data.description, "owner": a.eid,
         "members": members, "branch_id": branch, "start_date": start, "due_date": due, "status": "active",
         "milestones": _milestones(data.milestones), "created_at": now, "updated_at": now}
    await db.task_projects.insert_one(p)
    p.pop("_id", None)
    return await _decorate_project(a, p, [])


@router.get("/projects/{project_id}")
async def get_project(project_id: str, request: Request):
    a = await _actor(request)
    p = await _require_project(a, project_id)
    all_tasks = await db.tasks.find({"project_id": project_id}, {"_id": 0, "comments": 0, "activity_log": 0}).to_list(5000)
    d = await _decorate_project(a, p, all_tasks)
    seen = [await ta.decorate(a, t) for t in all_tasks if ta.can_view(a, t)]
    seen.sort(key=lambda t: (t["status"] in CLOSED_STATUSES, t.get("due_date") or "9999-99-99"))
    d["tasks"] = seen
    d["hidden_tasks"] = len(all_tasks) - len(seen)   # tasks of other people this person may not open
    names = await _names([p.get("owner")] + list(p.get("members") or []))
    d["owner_name"] = names.get(p.get("owner"), p.get("owner"))
    d["member_names"] = {m: names.get(m, m) for m in p.get("members") or []}
    return d


@router.put("/projects/{project_id}")
async def update_project(project_id: str, data: ProjectUpdate, request: Request):
    a = await _actor(request)
    p = await _require_project(a, project_id, manage=True)
    upd = {k: v for k, v in data.model_dump().items() if v is not None}
    if "title" in upd and not upd["title"].strip():
        raise HTTPException(status_code=400, detail="The title cannot be empty")
    if "status" in upd and upd["status"] not in PROJECT_STATUSES:
        raise HTTPException(status_code=400, detail="Status must be active, completed or archived")
    for k in ("start_date", "due_date"):
        if k in data.model_fields_set:
            upd[k] = _date(getattr(data, k), k.replace("_", " ").capitalize())
    s, d = upd.get("start_date", p.get("start_date")), upd.get("due_date", p.get("due_date"))
    if s and d and s > d:
        raise HTTPException(status_code=400, detail="The start date is after the due date")
    if "members" in upd:
        members = [m for m in dict.fromkeys(ta.as_list(upd["members"])) if m != p.get("owner")]
        new = [m for m in members if m not in (p.get("members") or [])]
        if new:
            await ta.check_assignable(a, new)
        upd["members"] = members
    if not upd:
        raise HTTPException(status_code=400, detail="No changes")
    upd["updated_at"] = _now()
    await db.task_projects.update_one({"project_id": project_id}, {"$set": upd})
    return await get_project(project_id, request)


@router.post("/projects/{project_id}/milestones")
async def add_milestone(project_id: str, data: MilestoneIn, request: Request):
    a = await _actor(request)
    p = await _require_project(a, project_id, manage=True)
    ms = _milestones([data])
    if not ms:
        raise HTTPException(status_code=400, detail="Give the milestone a title")
    if len(p.get("milestones") or []) >= 50:
        raise HTTPException(status_code=400, detail="A project can have at most 50 milestones")
    await db.task_projects.update_one({"project_id": project_id}, {"$push": {"milestones": ms[0]}, "$set": {"updated_at": _now()}})
    return ms[0]


@router.put("/projects/{project_id}/milestones/{milestone_id}")
async def edit_milestone(project_id: str, milestone_id: str, data: MilestoneIn, request: Request):
    a = await _actor(request)
    p = await _require_project(a, project_id, manage=True)
    ms = p.get("milestones") or []
    m = next((x for x in ms if x["milestone_id"] == milestone_id), None)
    if not m:
        raise HTTPException(status_code=404, detail="Milestone not found")
    if not data.title.strip():
        raise HTTPException(status_code=400, detail="Give the milestone a title")
    m.update({"title": data.title.strip()[:120], "due_date": _date(data.due_date, "Milestone date")})
    await db.task_projects.update_one({"project_id": project_id}, {"$set": {"milestones": ms, "updated_at": _now()}})
    return m


@router.delete("/projects/{project_id}/milestones/{milestone_id}")
async def remove_milestone(project_id: str, milestone_id: str, request: Request):
    """The milestone goes; its tasks stay in the project without a milestone."""
    a = await _actor(request)
    p = await _require_project(a, project_id, manage=True)
    ms = [x for x in p.get("milestones") or [] if x["milestone_id"] != milestone_id]
    if len(ms) == len(p.get("milestones") or []):
        raise HTTPException(status_code=404, detail="Milestone not found")
    await db.task_projects.update_one({"project_id": project_id}, {"$set": {"milestones": ms, "updated_at": _now()}})
    await db.tasks.update_many({"project_id": project_id, "milestone_id": milestone_id}, {"$set": {"milestone_id": None}})
    return {"ok": True}


async def task_extras(a: ta.TaskActor, t: dict) -> None:
    """Task detail: its project / milestone names and the time logged on it."""
    if PROJECTS_ON and t.get("project_id"):
        p = await db.task_projects.find_one({"project_id": t["project_id"]}, {"_id": 0, "project_id": 1, "title": 1, "milestones": 1,
                                                                              "owner": 1, "members": 1, "branch_id": 1})
        if p and await db.task_projects.find_one(_and({"project_id": p["project_id"]}, _project_filter(a)), {"_id": 1}):
            m = next((x for x in p.get("milestones") or [] if x["milestone_id"] == t.get("milestone_id")), None)
            t["project"] = {"project_id": p["project_id"], "title": p.get("title"), "milestone": m["title"] if m else None}
    entries = await db.task_time.find({"task_id": t["task_id"]}, {"_id": 0}).to_list(2000)
    now = datetime.now(timezone.utc)
    total = 0
    for e in entries:
        total += e.get("minutes") or (_running_minutes(e, now) if not e.get("ended_at") else 0)
    mine = next((e for e in entries if e["employee_id"] == a.eid and not e.get("ended_at")), None)
    t["time"] = {"total_minutes": total, "entries": len(entries), "my_running": bool(mine),
                 "my_started_at": mine["started_at"] if mine else None,
                 "can_log": a.eid in t.get("assignees", ta.assignees_of(t)) and t.get("status") not in CLOSED_STATUSES}


# ======================================================================================================================
# CALENDAR
# ======================================================================================================================

@router.get("/calendar")
async def calendar(request: Request, start: str = Query(...), end: str = Query(...), scope: str = Query("all"),
                   assignee: str = Query(None), branch_id: str = Query(None), project_id: str = Query(None)):
    """Tasks by due date between start and end (at most 62 days), plus the days repeating tasks will still make a task."""
    a = await _actor(request)
    s, e = _date(start, "Start"), _date(end, "End")
    if not s or not e or s > e:
        raise HTTPException(status_code=400, detail="Give a start and an end date")
    if (date.fromisoformat(e) - date.fromisoformat(s)).days > 62:
        raise HTTPException(status_code=400, detail="Show at most 62 days at a time")
    parts = [ta.visibility_filter(a), {"due_date": {"$gte": s, "$lte": e}}, {"status": {"$ne": CANCELLED}}]
    if scope == "mine":
        parts.append({"$or": [{"assigned_to": a.eid}, {"assignees": a.eid}]})
    if assignee:
        parts.append({"$or": [{"assigned_to": assignee}, {"assignees": assignee}]})
    if branch_id:
        parts.append({"branch_id": branch_match_regex(branch_id)})
    if project_id:
        parts.append({"project_id": project_id})
    rows = await db.tasks.find(_and(*parts), {"_id": 0, "comments": 0, "activity_log": 0}).to_list(3000)
    tasks = [await ta.decorate(a, t) for t in rows]
    tasks.sort(key=lambda t: (t.get("due_date") or "", t["status"] == DONE))
    # repeating tasks: the days still to come (today onwards) on which a task will be made
    planned = []
    if not project_id:
        from routes.tasks import _series_filter
        sq = _and(_series_filter(a), {"active": True})
        today = ta.uae_today()
        day0 = max(s, today)
        async for ser in db.task_series.find(sq, {"_id": 0}):
            if scope == "mine" and a.eid not in (ser.get("assignees") or []):
                continue
            if assignee and assignee not in (ser.get("assignees") or []):
                continue
            if branch_id and normalize_branch(ser.get("branch_id") or "") != normalize_branch(branch_id):
                continue
            d = date.fromisoformat(day0)
            while d.isoformat() <= e and len(planned) < 1500:
                iso = d.isoformat()
                if ts.occurs_on(ser, iso) and not await db.tasks.find_one({"series_id": ser["series_id"], "occurrence_date": iso}, {"_id": 1}):
                    planned.append({"series_id": ser["series_id"], "title": ser.get("title"), "date": iso,
                                    "assignees": ser.get("assignees") or [], "priority": ser.get("priority", "medium")})
                d += timedelta(days=1)
    return {"tasks": tasks, "planned": planned, "start": s, "end": e, "today": ta.uae_today()}


# ======================================================================================================================
# TIMER + TIMESHEET
# ======================================================================================================================

class ManualTime(_Text):
    minutes: int
    date: Optional[str] = None
    note: Optional[str] = None


def _running_minutes(e: dict, now: datetime) -> int:
    started = datetime.fromisoformat(e["started_at"].replace("Z", "+00:00"))
    return max(0, min(MAX_TIMER_MINUTES, int((now - started).total_seconds() // 60)))


async def _stop_running(eid: str, note: Optional[str] = None) -> Optional[dict]:
    e = await db.task_time.find_one({"employee_id": eid, "ended_at": None}, {"_id": 0})
    if not e:
        return None
    now = datetime.now(timezone.utc)
    started = datetime.fromisoformat(e["started_at"].replace("Z", "+00:00"))
    raw = int((now - started).total_seconds() // 60)
    minutes = max(1, min(MAX_TIMER_MINUTES, raw))
    upd = {"ended_at": now.isoformat(), "minutes": minutes}
    if raw > MAX_TIMER_MINUTES:
        upd["note"] = ((e.get("note") or "") + " (timer was left running; cut at 16 hours)").strip()
    if note:
        upd["note"] = note[:300]
    await db.task_time.update_one({"entry_id": e["entry_id"]}, {"$set": upd})
    e.update(upd)
    return e


async def _task_for_time(a: ta.TaskActor, task_id: str) -> dict:
    t = await ta.require_view(a, task_id)
    if a.eid not in ta.assignees_of(t):
        raise HTTPException(status_code=403, detail="Only the people this task is assigned to can log time on it")
    if t["status"] in CLOSED_STATUSES:
        raise HTTPException(status_code=400, detail="This task is finished. Time can no longer be logged on it.")
    return t


@router.get("/timer")
async def my_timer(request: Request):
    a = await _actor(request)
    e = await db.task_time.find_one({"employee_id": a.eid, "ended_at": None}, {"_id": 0})
    if not e:
        return {"running": False}
    return {"running": True, "entry": e, "minutes": _running_minutes(e, datetime.now(timezone.utc))}


@router.post("/timer/stop")
async def stop_timer(request: Request, data: Optional[dict] = None):
    a = await _actor(request)
    e = await _stop_running(a.eid, (data or {}).get("note") if isinstance(data, dict) else None)
    if not e:
        raise HTTPException(status_code=400, detail="No timer is running")
    return {"stopped": e}


@router.post("/{task_id}/timer/start")
async def start_timer(task_id: str, request: Request):
    """One timer per person: starting this one stops any other that is running."""
    a = await _actor(request)
    t = await _task_for_time(a, task_id)
    stopped = await _stop_running(a.eid)
    now = _now()
    e = {"entry_id": f"TIME-{uuid.uuid4().hex[:10].upper()}", "task_id": task_id, "task_title": t.get("title"), "employee_id": a.eid,
         "branch_id": t.get("branch_id"), "project_id": t.get("project_id"), "started_at": now, "ended_at": None, "minutes": None,
         "date": ta.uae_today(), "source": "timer", "note": None, "created_at": now}
    await db.task_time.insert_one(e)
    e.pop("_id", None)
    return {"running": e, "stopped": stopped}


@router.post("/{task_id}/time")
async def add_time(task_id: str, data: ManualTime, request: Request):
    """Add time by hand (forgot to start the timer): 1 minute to 16 hours, today or up to 31 days back."""
    a = await _actor(request)
    t = await _task_for_time(a, task_id)
    if not 1 <= int(data.minutes) <= MAX_MANUAL_MINUTES:
        raise HTTPException(status_code=400, detail="Time must be between 1 minute and 16 hours")
    day = _date(data.date, "Date") or ta.uae_today()
    today = ta.uae_today()
    if day > today or (date.fromisoformat(today) - date.fromisoformat(day)).days > MANUAL_BACK_DAYS:
        raise HTTPException(status_code=400, detail=f"Time can be added for today or the last {MANUAL_BACK_DAYS} days")
    now = _now()
    e = {"entry_id": f"TIME-{uuid.uuid4().hex[:10].upper()}", "task_id": task_id, "task_title": t.get("title"), "employee_id": a.eid,
         "branch_id": t.get("branch_id"), "project_id": t.get("project_id"), "started_at": None, "ended_at": now,
         "minutes": int(data.minutes), "date": day, "source": "manual", "note": (data.note or "").strip()[:300] or None, "created_at": now}
    await db.task_time.insert_one(e)
    e.pop("_id", None)
    return e


@router.delete("/time/{entry_id}")
async def remove_time(entry_id: str, request: Request):
    a = await _actor(request)
    e = await db.task_time.find_one({"entry_id": entry_id}, {"_id": 0})
    if not e or (e["employee_id"] != a.eid and not a.is_admin):
        raise HTTPException(status_code=404, detail="Time entry not found")
    if not e.get("ended_at"):
        raise HTTPException(status_code=400, detail="Stop the timer first")
    await db.task_time.delete_one({"entry_id": entry_id})
    return {"ok": True}


async def _people_in_scope(a: ta.TaskActor) -> Optional[set]:
    """Whose time this person may see: everyone (None) · team + branch · only themselves."""
    if a.is_admin:
        return None
    if a.scope == "team":
        ids = set(a.team) | {a.eid}
        ors = [{"branch_id": branch_match_regex(b)} for b in (a.branches or [])]
        if ors:
            ids |= {u["employee_id"] async for u in db.users.find({"$or": ors}, {"_id": 0, "employee_id": 1})}
        return ids
    return {a.eid}


def _range(frm: Optional[str], to: Optional[str], default_days: int = 7):
    to = _date(to, "To") or ta.uae_today()
    frm = _date(frm, "From") or (date.fromisoformat(to) - timedelta(days=default_days - 1)).isoformat()
    if frm > to:
        raise HTTPException(status_code=400, detail="'From' is after 'To'")
    if (date.fromisoformat(to) - date.fromisoformat(frm)).days > 366:
        raise HTTPException(status_code=400, detail="Pick at most one year")
    return frm, to


@router.get("/timesheet")
async def timesheet(request: Request, employee_id: str = Query(None), date_from: str = Query(None), date_to: str = Query(None)):
    """Time logged per day and per task. Your own by default; managers can pick their team / branch, Admin / HR anyone."""
    a = await _actor(request)
    who = employee_id or a.eid
    allowed = await _people_in_scope(a)
    if allowed is not None and who not in allowed:
        raise HTTPException(status_code=403, detail="You can only see the timesheet of your team or branch")
    frm, to = _range(date_from, date_to)
    rows = await db.task_time.find({"employee_id": who, "date": {"$gte": frm, "$lte": to}}, {"_id": 0}).sort("date", 1).to_list(5000)
    now = datetime.now(timezone.utc)
    by_day, by_task = {}, {}
    for e in rows:
        m = e.get("minutes") or (_running_minutes(e, now) if not e.get("ended_at") else 0)
        e["minutes_now"] = m
        by_day[e["date"]] = by_day.get(e["date"], 0) + m
        k = e["task_id"]
        by_task.setdefault(k, {"task_id": k, "title": e.get("task_title"), "minutes": 0})
        by_task[k]["minutes"] += m
    people = None
    if allowed is None or len(allowed) > 1:
        q = {"is_active": {"$ne": False}} if allowed is None else {"employee_id": {"$in": sorted(allowed)}}
        people = await db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1}).sort("name", 1).to_list(2000)
    return {"employee_id": who, "name": (await _names([who])).get(who, who), "from": frm, "to": to, "entries": rows,
            "by_day": by_day, "by_task": sorted(by_task.values(), key=lambda x: -x["minutes"]),
            "total_minutes": sum(by_day.values()), "people": people}


# ======================================================================================================================
# REPORTS + EXCEL
# ======================================================================================================================

async def _report_data(a: ta.TaskActor, frm: str, to: str, branch_id: Optional[str], project_id: Optional[str]) -> dict:
    today = ta.uae_today()
    parts = [ta.visibility_filter(a), {"status": {"$ne": CANCELLED}}]
    if branch_id:
        parts.append({"branch_id": branch_match_regex(branch_id)})
    if project_id:
        parts.append({"project_id": project_id})
    rows = await db.tasks.find(_and(*parts), {"_id": 0, "comments": 0, "activity_log": 0, "attachments": 0}).to_list(50000)
    ids = {t["task_id"] for t in rows}
    time_rows = await db.task_time.find({"date": {"$gte": frm, "$lte": to}}, {"_id": 0}).to_list(50000)
    time_rows = [e for e in time_rows if e["task_id"] in ids]
    blank = lambda: {"pending": 0, "overdue": 0, "completed": 0, "on_time": 0, "minutes": 0}
    emp, br = {}, {}
    for t in rows:
        st = ta.norm_status(t.get("status"))
        done_day = _uae_day(t["completed_at"]) if t.get("completed_at") else None
        completed = st == DONE and done_day and frm <= done_day <= to
        on_time = completed and (not t.get("due_date") or done_day <= t["due_date"])
        overdue = st in OPEN_STATUSES and ta.is_overdue({**t, "status": st}, today)
        pending = st in OPEN_STATUSES and not overdue
        for who in ta.assignees_of(t) or ["—"]:
            r = emp.setdefault(who, blank())
            r["pending"] += pending; r["overdue"] += overdue; r["completed"] += bool(completed); r["on_time"] += bool(on_time)
        b = br.setdefault(t.get("branch_id") or "—", blank())
        b["pending"] += pending; b["overdue"] += overdue; b["completed"] += bool(completed); b["on_time"] += bool(on_time)
    for e in time_rows:
        m = e.get("minutes") or 0
        emp.setdefault(e["employee_id"], blank())["minutes"] += m
        br.setdefault(e.get("branch_id") or "—", blank())["minutes"] += m
    names = await _names(emp.keys())
    users = {u["employee_id"]: u.get("branch_id") async for u in db.users.find({"employee_id": {"$in": list(emp)}}, {"_id": 0, "employee_id": 1, "branch_id": 1})}

    def fin(r):
        r["on_time_percent"] = round(r["on_time"] / r["completed"] * 100) if r["completed"] else None
        return r
    by_emp = sorted([fin({"employee_id": k, "name": names.get(k, k), "branch_id": users.get(k), **v}) for k, v in emp.items()],
                    key=lambda r: (-r["overdue"], -r["pending"], r["name"]))
    by_branch = sorted([fin({"branch_id": k, **v}) for k, v in br.items()], key=lambda r: (-r["overdue"], r["branch_id"]))
    totals = fin({k: sum(r[k] for r in by_branch) for k in ("pending", "overdue", "completed", "on_time", "minutes")})
    return {"from": frm, "to": to, "today": today, "by_employee": by_emp, "by_branch": by_branch, "totals": totals,
            "tasks": rows, "time": time_rows, "names": names}


@router.get("/reports/summary")
async def report_summary(request: Request, date_from: str = Query(None), date_to: str = Query(None),
                         branch_id: str = Query(None), project_id: str = Query(None)):
    """Pending, overdue and completed (in the dates) by employee and by branch, plus time logged. Limited to the tasks
    this person may see, so an employee sees their own line only."""
    a = await _actor(request)
    frm, to = _range(date_from, date_to, 30)
    d = await _report_data(a, frm, to, branch_id, project_id)
    for k in ("tasks", "time", "names"):
        d.pop(k)
    from helpers.permissions import can_download
    d["can_export"] = can_download(current_actor(request))
    return d


_FORMULA = re.compile(r"^[=+\-@\t\r]")


def _cell(v):
    """Text that Excel would run as a formula is written as plain text."""
    if isinstance(v, str) and _FORMULA.match(v):
        return "'" + v
    return v


@router.get("/reports/export.xlsx")
async def report_export(request: Request, date_from: str = Query(None), date_to: str = Query(None),
                        branch_id: str = Query(None), project_id: str = Query(None)):
    """Excel: by employee, by branch, every task and the timesheet. Downloads follow the company rule (pt.576)."""
    from helpers.permissions import can_download
    if not can_download(current_actor(request)):
        raise HTTPException(status_code=403, detail="Downloads are turned off for your role. You can still see the report on screen.")
    a = await _actor(request)
    frm, to = _range(date_from, date_to, 30)
    d = await _report_data(a, frm, to, branch_id, project_id)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="A62B4C")

    def sheet(ws, title, headers, rows):
        ws.title = title
        ws.append(headers)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
        for r in rows:
            ws.append([_cell(x) for x in r])
        for i, h in enumerate(headers, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = max(12, min(45, len(str(h)) + 6))
        ws.freeze_panes = "A2"

    hrs = lambda m: round((m or 0) / 60, 2)
    pct = lambda r: "" if r.get("on_time_percent") is None else r["on_time_percent"]
    sheet(wb.active, "By employee", ["Employee ID", "Name", "Branch", "Pending", "Overdue", f"Completed {frm} to {to}", "On time %", "Hours logged"],
          [[r["employee_id"], r["name"], r.get("branch_id") or "", r["pending"], r["overdue"], r["completed"], pct(r), hrs(r["minutes"])] for r in d["by_employee"]])
    sheet(wb.create_sheet(), "By branch", ["Branch", "Pending", "Overdue", f"Completed {frm} to {to}", "On time %", "Hours logged"],
          [[r["branch_id"], r["pending"], r["overdue"], r["completed"], pct(r), hrs(r["minutes"])] for r in d["by_branch"]])
    names = await _names([p for t in d["tasks"] for p in ta.assignees_of(t)] + [t.get("assigned_by") for t in d["tasks"]])
    proj = {p["project_id"]: p.get("title") async for p in db.task_projects.find({}, {"_id": 0, "project_id": 1, "title": 1})}
    sheet(wb.create_sheet(), "Tasks", ["Task ID", "Title", "Status", "Overdue", "Priority", "Branch", "Assigned to", "Assigned by", "Start", "Due",
                                       "Completed", "Project", "Category"],
          [[t["task_id"], t.get("title"), ta.STATUS_LABELS.get(ta.norm_status(t.get("status")), t.get("status")), "Yes" if ta.is_overdue(t) else "",
            t.get("priority"), t.get("branch_id") or "", ", ".join(names.get(x, x) for x in ta.assignees_of(t)), names.get(t.get("assigned_by"), t.get("assigned_by")),
            t.get("start_date") or "", t.get("due_date") or "", _uae_day(t["completed_at"]) if t.get("completed_at") else "",
            proj.get(t.get("project_id"), "") if t.get("project_id") else "", t.get("category") or ""] for t in d["tasks"]])
    tnames = await _names([e["employee_id"] for e in d["time"]])
    sheet(wb.create_sheet(), "Timesheet", ["Date", "Employee ID", "Name", "Task ID", "Task", "Minutes", "Hours", "How", "Note"],
          [[e["date"], e["employee_id"], tnames.get(e["employee_id"], e["employee_id"]), e["task_id"], e.get("task_title"), e.get("minutes") or 0,
            hrs(e.get("minutes")), "Timer" if e.get("source") == "timer" else "Added by hand", e.get("note") or ""] for e in d["time"] if e.get("ended_at")])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"tasks-report_{frm}_to_{to}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})

if not PROJECTS_ON:   # take the project routes out; /api/tasks/projects... then answers 404 like any unknown task
    router.routes[:] = [r for r in router.routes if not getattr(r, "path", "").startswith("/api/tasks/projects")]
