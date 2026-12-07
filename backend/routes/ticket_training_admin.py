"""pt.617 — Training, for the admins:
  • Training Access (Permission Center) — who plans the trainings, who opens the calendar and the attendance report, and the people
    the admins add on top (they get the calendar and the report; planning stays with the one planner — Training Planner page).
  • Training Status — upcoming trainings with their day-before reminders, attendance still to mark, tickets waiting for a plan."""
import os
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.session_auth import require_admin
from routes import ticket_training as TT

router = APIRouter(prefix="/api/training-admin", tags=["Training admin"])
_WHO = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "department": 1, "branch_id": 1, "is_admin": 1}


class ViewerIn(BaseModel):
    employee_id: str


def _rule(u: dict) -> str:
    role = (u.get("role") or "").strip().lower()
    return "Full access (007)" if u["employee_id"] == "007" else "Super Admin" if role == "superadmin" else "HR" if role == "hr" else "Portal admin"


async def _access(actor: dict) -> dict:
    me = str(actor["employee_id"])
    qa = await TT._qa(me)
    s = await db[TT.SETTINGS].find_one({"key": "training"}, {"_id": 0}) or {}
    planner = await TT.current_planner(qa)
    staff = {"is_active": {"$ne": False}, "is_test_account": True if qa else {"$ne": True}}
    people: dict = {}

    def add(u: dict, why: str, **more) -> None:
        row = people.setdefault(u["employee_id"], {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "designation": u.get("designation") or "",
                                                   "department": u.get("department") or "", "branch_id": u.get("branch_id") or "", "why": [], "plans": False, "added": False})
        row["why"].append(why)
        row.update(more)

    by_rule = {**staff, "$or": [{"role": {"$regex": "^(superadmin|hr)$", "$options": "i"}}, {"is_admin": True}, {"employee_id": "007"}]}
    async for u in db.users.find(by_rule, _WHO).sort("name", 1):
        add(u, _rule(u))
    if planner:
        add(await db.users.find_one({"employee_id": planner["employee_id"]}, _WHO) or planner, "Plans the trainings", plans=True)
    qa_ids = await db.users.distinct("employee_id", {"is_test_account": True})
    former = await db.tickets.distinct("training.planner_id", {"status": {"$in": list(TT.OPEN)}, "created_by": {"$in" if qa else "$nin": qa_ids}})
    extra = await TT.extra_viewers(qa)
    ids = [i for i in dict.fromkeys(list(former) + extra) if i]
    found = {u["employee_id"]: u async for u in db.users.find({**staff, "employee_id": {"$in": ids}}, _WHO)}
    for i in former:
        if i in found and not (planner and i == planner["employee_id"]):
            add(found[i], "Finishing trainings planned earlier")
    for i in extra:
        if i in found:
            add(found[i], "Added here", added=True)
    rows = sorted(people.values(), key=lambda r: (not r["plans"], not r["added"], r["name"].lower()))
    return {"planner": planner, "planner_is_default": not qa and not s.get("planner_id"), "qa": qa, "people": rows, "total": len(rows),
            "added": [r for r in rows if r["added"]], "log": (s.get("qa_viewer_log" if qa else "viewer_log") or [])[::-1][:10]}


@router.get("/access")
async def access(request: Request):
    return await _access(await require_admin(request, "permission-center"))


async def _change(request: Request, employee_id: str, add: bool) -> dict:
    from routes.permissions import log_permission_change
    actor = await require_admin(request, "permission-center")
    me, eid = str(actor["employee_id"]), str(employee_id).strip()
    qa = await TT._qa(me)
    u = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "is_test_account": 1})
    key = "qa_viewers" if qa else "viewers"
    has = eid in await TT.extra_viewers(qa)
    if add and (not u or bool(u.get("is_test_account")) != qa):
        raise HTTPException(400, "Choose an active member of staff")
    if add and has:
        raise HTTPException(400, f"{u['name']} is already added")
    if not add and not has:
        raise HTTPException(404, "This person is not on the added list")
    name = (u or {}).get("name") or eid
    row = {"employee_id": eid, "name": name, "action": "added" if add else "removed", "by": me, "by_name": actor.get("name") or me, "at": datetime.now(timezone.utc).isoformat()}
    await db[TT.SETTINGS].update_one({"key": "training"}, {"$addToSet" if add else "$pull": {key: eid}, "$push": {"qa_viewer_log" if qa else "viewer_log": {"$each": [row], "$slice": -50}}}, upsert=True)
    await log_permission_change("training_access_" + row["action"], "employee", eid, me, {"action": f"Training calendar and attendance report: {'access given' if add else 'added access removed'} — {name}"})
    return await _access(actor)


@router.post("/viewers")
async def add_viewer(body: ViewerIn, request: Request):
    """One more person who opens the training calendar and the attendance report."""
    return await _change(request, body.employee_id, True)


@router.post("/viewers/{employee_id}/remove")
async def remove_viewer(employee_id: str, request: Request):
    return await _change(request, employee_id, False)


# ── Training Status ───────────────────────────────────────────────────
def _slot_at(day: str, hour: int) -> datetime:
    d = date.fromisoformat(day) - timedelta(days=1)
    return datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc) - TT.UAE


def reminders(tr: dict, now: datetime) -> list:
    """The two day-before reminders of a planned training: sent (when, to how many), still to come, being sent, or not sent because
    the plan was saved after that time."""
    pl, done, log = tr["plan"], set(tr.get("reminded") or []), tr.get("reminder_log") or {}
    out = []
    for i, (slot, hour) in enumerate(TT.SLOTS):
        key, at = f"{pl['date']}:{slot}", _slot_at(pl["date"], hour)
        until = _slot_at(pl["date"], TT.SLOTS[i + 1][1]) if i + 1 < len(TT.SLOTS) else _slot_at(pl["date"], 0) + timedelta(days=1)
        row = {"slot": slot, "label": f"{hour:02d}:00 the day before", "due_at": at.isoformat(), "sent_at": None, "told": None}
        if key in done:
            hit = log.get(key) or {}
            row.update({"state": "sent", "sent_at": hit.get("at") or at.isoformat(), "told": hit.get("told")})
        elif str(pl.get("at") or "") >= at.isoformat():
            row["state"] = "skipped"   # planned after this reminder's time
        elif now < at:
            row["state"] = "scheduled"
        else:
            row["state"] = "due" if now < until else "missed"
        out.append(row)
    return out


def _row(t: dict) -> dict:
    tr = t["training"]
    pl, who = tr.get("plan") or {}, TT.trainer_of(tr) if tr.get("plan") else {}
    return {"ticket_id": t["ticket_id"], "title": t.get("title") or "", "requester": t.get("created_by_name") or "", "store": t.get("store_name") or t.get("store_id") or "",
            "planner_name": tr.get("planner_name") or "", "date": pl.get("date") or "", "time": TT._time(pl) if pl else "", "place": pl.get("place") or "",
            "trainer_name": who.get("name") or "", "staff": len(pl.get("staff") or []), "status": t.get("status")}


@router.get("/status")
async def status(request: Request):
    actor = await require_admin(request, "training-status", "training-planner")
    qa = await TT._qa(str(actor["employee_id"]))
    qa_ids = await db.users.distinct("employee_id", {"is_test_account": True})
    now, today = datetime.now(timezone.utc), TT._today()
    base = {"training.planner_id": {"$exists": True}, "created_by": {"$in" if qa else "$nin": qa_ids}}
    keep = {"_id": 0, "ticket_id": 1, "title": 1, "status": 1, "created_by_name": 1, "store_name": 1, "store_id": 1, "training": 1}
    upcoming, pending, waiting, sent = [], [], [], []
    async for t in db.tickets.find({**base, "status": {"$in": list(TT.OPEN)}}, keep):
        tr = t["training"]
        pl = tr.get("plan")
        if not pl:
            waiting.append({**_row(t), "escalated_at": tr.get("escalated_at"), "days": (now - datetime.fromisoformat(tr["escalated_at"])).days if tr.get("escalated_at") else None})
        elif pl["date"] > today.isoformat():
            upcoming.append({**_row(t), "days": (date.fromisoformat(pl["date"]) - today).days, "reminders": reminders(tr, now)})
        elif not (tr.get("attendance") or {}).get("at"):
            pending.append({**_row(t), "days": (today - date.fromisoformat(pl["date"])).days, "reminders": reminders(tr, now)})
    since = (today - timedelta(days=14)).isoformat()
    async for t in db.tickets.find({**base, "training.plan.date": {"$gte": since}, "training.reminded.0": {"$exists": True}}, keep):
        sent += [{**_row(t), **r} for r in reminders(t["training"], now) if r["state"] == "sent"]
    upcoming.sort(key=lambda x: (x["date"], x["time"]))
    pending.sort(key=lambda x: x["date"])
    waiting.sort(key=lambda x: x.get("escalated_at") or "")
    sent.sort(key=lambda x: x["sent_at"], reverse=True)
    nxt = min((r["due_at"] for x in upcoming for r in x["reminders"] if r["state"] in ("scheduled", "due")), default=None)
    tick = TT.LAST_TICK
    return {"today": today.isoformat(), "now": now.isoformat(), "qa": qa,
            "clock": {"last_tick": tick.isoformat() if tick else None, "running": bool(tick and (now - tick) < timedelta(minutes=5)), "slots": [f"{h:02d}:00" for _, h in TT.SLOTS],
                      "preview": os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")},   # the preview copy runs no background clock
            "summary": {"upcoming": len(upcoming), "reminders_sent": len(sent), "attendance_pending": len(pending), "waiting_plan": len(waiting), "next_reminder": nxt},
            "upcoming": upcoming, "pending": pending, "waiting": waiting, "sent": sent[:60]}
