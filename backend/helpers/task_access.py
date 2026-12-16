"""Tasks module: who may see / change which task, the 4-step status flow and the UAE "today".

Scope (decided with the business, Tasks phase 1):
  • all    — HR, Super Admin and the other global roles, admins, "all branches" users, or the "All Tasks" view tick
  • team   — managers / HODs / directors: tasks of their direct team (users.manager_id = me) and of their branch(es)
  • own    — everyone else: tasks assigned to me, created by me or that I follow
Every rule reads the signed-in person from the session; ids sent by the app are never trusted.
"""
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Optional

from fastapi import HTTPException

from database import db
from helpers.branch_scope import GLOBAL_VIEW_ROLES, branch_match_regex, get_user_allowed_branches, normalize_branch
from helpers.module_scope import _effective_actions
from helpers.session_auth import actor_rank

# ── Status flow ──────────────────────────────────────────────────────────
TODO, IN_PROGRESS, IN_REVIEW, DONE, CANCELLED = "todo", "in_progress", "in_review", "done", "cancelled"
STATUSES = [TODO, IN_PROGRESS, IN_REVIEW, DONE, CANCELLED]
OPEN_STATUSES = [TODO, IN_PROGRESS, IN_REVIEW]
CLOSED_STATUSES = [DONE, CANCELLED]
STATUS_LABELS = {TODO: "To Do", IN_PROGRESS: "In Progress", IN_REVIEW: "In Review", DONE: "Done", CANCELLED: "Cancelled"}
# the statuses used before phase 1 → the new ones (the start-up migration rewrites stored tasks with this map)
LEGACY_STATUS = {"created": TODO, "accepted": TODO, "in_progress": IN_PROGRESS, "rejected": IN_PROGRESS,
                 "under_review": IN_REVIEW, "approved": DONE, "cancelled": CANCELLED}
# what the person doing the work may do
ASSIGNEE_MOVES = {TODO: [IN_PROGRESS], IN_PROGRESS: [TODO, IN_REVIEW], IN_REVIEW: [IN_PROGRESS]}
# what the reviewer (the assigner, the assigner's manager, or an admin) may do
REVIEWER_MOVES = {TODO: [IN_PROGRESS, DONE, CANCELLED], IN_PROGRESS: [TODO, IN_REVIEW, DONE, CANCELLED],
                  IN_REVIEW: [DONE, IN_PROGRESS, CANCELLED], DONE: [IN_PROGRESS], CANCELLED: [TODO]}

MANAGER_ROLES = {"manager", "hod", "director", "cluster_director", "zonal_director"}
_ADD_KEYS = ("task_management", "task_assign", "task_my_tasks", "task_all")
UAE = timedelta(hours=4)


def norm_status(s: Optional[str]) -> str:
    return LEGACY_STATUS.get(s or "", s or TODO) if s not in STATUSES else s


def uae_today() -> str:
    return (datetime.now(timezone.utc) + UAE).strftime("%Y-%m-%d")


def uae_tomorrow() -> str:
    return (datetime.now(timezone.utc) + UAE + timedelta(days=1)).strftime("%Y-%m-%d")


def as_list(v) -> List[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v if x]
    return [str(v)] if v else []


def assignees_of(task: dict) -> List[str]:
    return list(dict.fromkeys(as_list(task.get("assigned_to")) + as_list(task.get("assignees"))))


def is_overdue(task: dict, today: Optional[str] = None) -> bool:
    due = str(task.get("due_date") or "")[:10]
    return bool(due) and due < (today or uae_today()) and norm_status(task.get("status")) not in CLOSED_STATUSES


# ── Who is asking ────────────────────────────────────────────────────────
class TaskActor:
    """The signed-in person with their task scope worked out once per request."""

    def __init__(self, user: dict, scope: str, team: List[str], branches: Optional[List[str]], can_add: bool):
        self.user, self.scope, self.team, self.branches, self.can_add = user, scope, team, branches, can_add
        self.eid = str(user.get("employee_id") or "")
        self.role = (user.get("role") or "").strip().lower()

    @property
    def is_admin(self) -> bool:
        return self.scope == "all"


async def load_actor(user: dict) -> TaskActor:
    if not user or not user.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(user["employee_id"])
    row = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1, "can_view_all_branches": 1, "is_admin": 1}) or {}
    role = (row.get("role") or user.get("role") or "employee").strip().lower()
    merged = {**user, **row, "role": role}
    actions = {k: await _effective_actions(eid, role, k) for k in _ADD_KEYS}
    can_add = any("add" in a for a in actions.values())
    if role in GLOBAL_VIEW_ROLES or actor_rank(merged) >= 999 or row.get("can_view_all_branches") or "view" in actions["task_all"]:
        return TaskActor(merged, "all", [], None, True)
    if role in MANAGER_ROLES:
        team = [u["employee_id"] async for u in db.users.find({"manager_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})]
        branches = await get_user_allowed_branches(db, eid)
        if branches is None:       # a manager role with no branch limit sees every task
            return TaskActor(merged, "all", team, None, True)
        return TaskActor(merged, "team", team, [normalize_branch(b) for b in branches if b], can_add)
    return TaskActor(merged, "own", [], [], can_add)


def own_clause(eid: str) -> dict:
    return {"$or": [{"assigned_to": eid}, {"assignees": eid}, {"assigned_by": eid}, {"followers": eid}]}


def visibility_filter(a: TaskActor) -> Optional[dict]:
    """Mongo condition for the tasks this person may see (None = every task)."""
    if a.is_admin:
        return None
    ors = own_clause(a.eid)["$or"]
    if a.scope == "team":
        if a.team:
            ors += [{"assigned_to": {"$in": a.team}}, {"assignees": {"$in": a.team}}, {"assigned_by": {"$in": a.team}}]
        ors += [{"branch_id": branch_match_regex(b)} for b in (a.branches or [])]
    return {"$or": ors}


def _in_branches(branch: Optional[str], branches: Iterable[str]) -> bool:
    return bool(branch) and normalize_branch(branch) in set(branches or [])


def can_view(a: TaskActor, task: dict) -> bool:
    if a.is_admin:
        return True
    people = set(assignees_of(task)) | set(as_list(task.get("followers"))) | {str(task.get("assigned_by") or "")}
    if a.eid in people:
        return True
    if a.scope == "team":
        if set(a.team) & (set(assignees_of(task)) | {str(task.get("assigned_by") or "")}):
            return True
        return _in_branches(task.get("branch_id"), a.branches or [])
    return False


def manages(a: TaskActor, task: dict) -> bool:
    """Admin, the creator, or a manager whose team / branch the task belongs to."""
    if a.is_admin or str(task.get("assigned_by") or "") == a.eid:
        return True
    if a.scope != "team":
        return False
    return bool(set(a.team) & set(assignees_of(task))) or _in_branches(task.get("branch_id"), a.branches or [])


async def is_reviewer(a: TaskActor, task: dict) -> bool:
    """May mark the task Done / send it back: the person who assigned it, that person's manager, or an admin."""
    assigner = str(task.get("assigned_by") or "")
    if a.is_admin or assigner == a.eid:
        return True
    row = await db.users.find_one({"employee_id": assigner}, {"_id": 0, "manager_id": 1}) if assigner else None
    return bool(row and str(row.get("manager_id") or "") == a.eid)


def moves_for(a: TaskActor, task: dict, reviewer: bool, open_children: int = 0) -> List[str]:
    """The moves this person may make. A task with open subtasks cannot be marked Done."""
    cur = norm_status(task.get("status"))
    moves: List[str] = []
    if reviewer:
        moves += REVIEWER_MOVES.get(cur, [])
    if a.eid in assignees_of(task):
        moves += ASSIGNEE_MOVES.get(cur, [])
    out = [m for m in dict.fromkeys(moves) if m != cur]
    return [m for m in out if m != DONE] if open_children else out


async def allowed_moves(a: TaskActor, task: dict, open_children: Optional[int] = None) -> List[str]:
    if open_children is None:
        open_children = await count_open_children(task["task_id"])
    return moves_for(a, task, await is_reviewer(a, task), open_children)


async def count_open_children(task_id: str) -> int:
    return await db.tasks.count_documents({"parent_task_id": task_id, "status": {"$in": OPEN_STATUSES}})


async def open_children_counts(task_ids: List[str]) -> dict:
    counts: dict = {}
    if not task_ids:
        return counts
    async for r in db.tasks.find({"parent_task_id": {"$in": task_ids}, "status": {"$in": OPEN_STATUSES}}, {"_id": 0, "parent_task_id": 1}):
        counts[r["parent_task_id"]] = counts.get(r["parent_task_id"], 0) + 1
    return counts


async def reviewer_ids(a: TaskActor, tasks: List[dict]) -> set:
    """Task ids this person may review, worked out for a whole list with one lookup (Kanban board)."""
    if a.is_admin:
        return {t["task_id"] for t in tasks}
    assigners = list({str(t.get("assigned_by") or "") for t in tasks} - {""})
    mgr = {u["employee_id"]: str(u.get("manager_id") or "")
           async for u in db.users.find({"employee_id": {"$in": assigners}}, {"_id": 0, "employee_id": 1, "manager_id": 1})}
    return {t["task_id"] for t in tasks
            if str(t.get("assigned_by") or "") == a.eid or mgr.get(str(t.get("assigned_by") or "")) == a.eid}


async def check_assignable(a: TaskActor, assignees: List[str]) -> None:
    """Admins assign anyone; managers their team or branch; everyone else only themselves."""
    if a.is_admin:
        return
    others = [x for x in assignees if x != a.eid]
    if not others:
        if not a.can_add:
            raise HTTPException(status_code=403, detail="You do not have permission to create tasks")
        return
    if a.scope != "team" or not a.can_add:
        raise HTTPException(status_code=403, detail="You can only create tasks for yourself")
    rows = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": others}}, {"_id": 0, "employee_id": 1, "branch_id": 1})}
    bad = [x for x in others if x not in rows or not (x in a.team or _in_branches(rows[x].get("branch_id"), a.branches or []))]
    if bad:
        raise HTTPException(status_code=403, detail=f"You can only assign tasks to your team or branch (not allowed: {', '.join(bad)})")


async def require_task(task_id: str) -> dict:
    task = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task["status"] = norm_status(task.get("status"))
    return task


async def require_view(a: TaskActor, task_id: str) -> dict:
    task = await require_task(task_id)
    if not can_view(a, task):
        raise HTTPException(status_code=404, detail="Task not found")   # do not reveal that the task exists
    return task


async def decorate(a: TaskActor, task: dict, full: bool = False) -> dict:
    """Add the computed fields the app shows (overdue, labels) and, for the detail view, what this person may do."""
    task["status"] = norm_status(task.get("status"))
    task["status_label"] = STATUS_LABELS.get(task["status"], task["status"])
    task["is_overdue"] = is_overdue(task)
    task["assignees"] = assignees_of(task)
    if full:
        reviewer = await is_reviewer(a, task)
        is_assignee = a.eid in task["assignees"]
        task["my_role"] = {"assignee": is_assignee, "reviewer": reviewer, "manager": manages(a, task),
                           "follower": a.eid in as_list(task.get("followers"))}
        task["open_children"] = await count_open_children(task["task_id"])
        task["allowed_moves"] = moves_for(a, task, reviewer, task["open_children"])
        task["can_edit"] = manages(a, task)
        task["can_delete"] = a.is_admin or str(task.get("assigned_by") or "") == a.eid
        task["can_attach"] = is_assignee or manages(a, task)
    return task


async def migrate_legacy_statuses() -> dict:
    """One-time: back up tasks that still carry the old statuses, then rewrite them to the 4-step flow. Safe to run again."""
    old = [s for s in LEGACY_STATUS if s not in STATUSES]
    todo = await db.tasks.find({"status": {"$in": old}}, {"_id": 0}).to_list(100000)
    if not todo:
        return {"migrated": 0}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    backup = db[f"tasks_backup_{stamp}"]
    for t in todo:
        await backup.insert_one(dict(t))
    moved = 0
    for t in todo:
        new = LEGACY_STATUS[t["status"]]
        await db.tasks.update_one({"task_id": t["task_id"], "status": t["status"]},
                                  {"$set": {"status": new, "legacy_status": t["status"]}})
        moved += 1
    return {"migrated": moved, "backup": f"tasks_backup_{stamp}"}
