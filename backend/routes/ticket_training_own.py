"""pt.628 — the Training module on the Home screen (Permission Center line 'Training', on for every role):
  • the training planner starts a training himself — no helpdesk request first. It is a training ticket he raises and handles
    (`training.own`): same plan, calendar, day-before reminders, attendance, feedback and rebooking; the attendance closes it.
  • every employee sees the trainings they are on (staff to attend, or the trainer) — coming up and the last six months."""
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from database import db
from helpers.module_gate import gate
from routes import ticket_training as TT

router = APIRouter(prefix="/api/tickets", tags=["Training module"], dependencies=[Depends(gate("training", "Training"))])
BACK_DAYS = 183


class StartIn(TT.PlanIn):
    title: str


def own_due(day: date) -> datetime:
    """An own training has no requester waiting: it is due three days after the training day (time to mark the attendance)."""
    return datetime(day.year, day.month, day.day, 17, tzinfo=timezone.utc) + timedelta(days=3)


async def can_start(me: str) -> tuple:
    planner = await TT.current_planner(await TT._qa(me))
    return bool(planner) and planner["employee_id"] == me, planner


def _row(t: dict, me: str, today: str, rated: set) -> dict:
    from routes import ticket_training_after as after
    tr = t["training"]
    pl, att, who = tr["plan"], tr.get("attendance"), TT.trainer_of(tr)
    holds = who["employee_id"] == me
    live = t.get("status") in TT.OPEN
    if att:
        came = me in {x["employee_id"] for x in att.get("attended") or []}
        state = "held" if holds else "attended" if came else "missed"
    else:
        state = "today" if pl["date"] == today and live else "upcoming" if pl["date"] > today and live else "to_mark" if live else "closed"
    return {"ticket_id": t["ticket_id"], "title": t.get("title"), "date": pl["date"], "time": TT._time(pl), "place": pl.get("place") or "", "note": pl.get("note") or "",
            "trainer_name": who["name"], "planner_name": tr["planner_name"], "role": "trainer" if holds else "staff", "state": state, "staff": len(pl.get("staff") or []),
            "rate": bool(att) and not holds and me in after.asked_ids(tr) and t["ticket_id"] not in rated, "certificate": state in ("attended", "held")}   # pt.630 — the trainer's own too


async def mine(me: str) -> dict:
    from routes import ticket_training_after as after
    today = TT._today()
    recent = {"training.plan.date": {"$gte": (today - timedelta(days=BACK_DAYS)).isoformat()}, "$or": [{"training.staff_ids": me}, {"training.plan.trainer.employee_id": me}, {"training.planner_id": me}]}
    held = {"training.attendance.at": {"$exists": True}, "$or": [{"training.plan.trainer.employee_id": me}, {"training.planner_id": me, "training.plan.trainer": None}]}
    q = {"status": {"$nin": ["rejected", "cancelled"]}, "$or": [recent, {"training.attendance.attended.employee_id": me}, held]}   # pt.629 / 630 — a training attended or held stays: its certificate is here
    found = [t async for t in db.tickets.find(q, {"_id": 0, "ticket_id": 1, "title": 1, "status": 1, "training": 1})]
    rated = set(await db[after.FEEDBACK].distinct("ticket_id", {"employee_id": me, "ticket_id": {"$in": [t["ticket_id"] for t in found]}}))
    rows = [_row(t, me, today.isoformat(), rated) for t in found]
    rows = [r for r in rows if r["state"] != "closed"]
    coming = sorted((r for r in rows if r["state"] in ("today", "upcoming")), key=lambda r: (r["date"], r["time"], r["ticket_id"]))
    earlier = sorted((r for r in rows if r["state"] not in ("today", "upcoming")), key=lambda r: (r["date"], r["ticket_id"]), reverse=True)
    return {"today": today.isoformat(), "coming": coming, "earlier": earlier[:60]}


@router.get("/training/home")
async def home(request: Request):
    """The Training module: what this person may do, and the trainings they are on."""
    actor = TT._actor(request)
    me = actor["employee_id"]
    start, planner = await can_start(me)
    return {"calendar": await TT.can_calendar(actor), "start": start, "planner_name": (planner or {}).get("name") or "", **await mine(me)}


@router.post("/training/own/start")   # three parts — /tickets/{ticket_id}/start is Start Work
async def start_training(body: StartIn, request: Request):
    """The planner starts a training himself: title, day, time, place, trainer, plan and the staff who attend."""
    from routes.tickets import TICKET_DEPARTMENT_ROUTING, TICKET_PRIORITIES, generate_ticket_number
    actor = TT._actor(request)
    me = actor["employee_id"]
    ok, p = await can_start(me)
    if not ok:
        raise HTTPException(403, f"Only {p['name'] if p else 'the training planner'} starts a training here — everyone else raises a Training request in Helpdesk")
    qa = await TT._qa(me)
    title = re.sub(r"\s+", " ", (body.title or "").strip())[:120]
    if len(title) < 3:
        raise HTTPException(400, "Give the training a title — e.g. Diamond grading basics")
    d, plan, place, start, end, staff, trainer = await TT.checked_plan(body, me, qa)
    if not staff:
        raise HTTPException(400, "Add the staff who attend — at least one person")
    if await db.tickets.find_one({"training.own": True, "training.planner_id": me, "title": title, "training.plan.date": d.isoformat(), "status": {"$in": list(TT.OPEN)}}, {"_id": 1}):
        raise HTTPException(409, "A training with this title is already planned for that day — open it from the calendar to change it")
    now = datetime.now(timezone.utc)
    u = await db.users.find_one({"employee_id": me}, {"_id": 0, "branch_id": 1}) or {}
    store = await db.branches.find_one({"branch_id": u.get("branch_id")}, {"_id": 0, "name": 1}) if u.get("branch_id") else None
    cat = await db.ticket_categories.find_one({"category_id": "hr_admin"}, {"_id": 0, "types": 1}) or {}
    kind = next((x.get("name") for x in cat.get("types") or [] if x.get("code") == TT.TRAINING_TYPE), None) or "Training request"
    number = f"TKT-QA-TR-{uuid.uuid4().hex[:8].upper()}" if qa else await generate_ticket_number()   # a QA test training never takes a real ticket number
    entry = {"date": d.isoformat(), "start": start, "end": end, "place": place, "trainer": trainer, "note": plan, "staff": staff, "by": me, "by_name": p["name"], "at": now.isoformat()}
    ids = [x["employee_id"] for x in staff]
    dept = TICKET_DEPARTMENT_ROUTING["hr_admin"]
    doc = {"ticket_id": number, "ticket_number": number, "title": title, "description": plan, "category": "hr_admin", "type_code": TT.TRAINING_TYPE, "type_name": kind, "priority": "low", "status": "assigned",
           "routed_to_department": dept, "department": dept, "store_id": u.get("branch_id"), "store_name": (store or {}).get("name") or u.get("branch_id"), "device_id": None, "device_name": None,
           "created_by": me, "created_by_name": p["name"], "pending_approval_by": None, "pending_approval_by_name": None, "approved_by": None, "approved_by_name": None, "approved_at": None,
           "assigned_to": me, "assigned_to_name": p["name"], "assigned_by": me, "assigned_at": now, "escalation_level": 1,
           "escalation_history": [{"level": 1, "employee_id": me, "employee_name": p["name"], "assigned_at": now.isoformat()}],
           "sla_response_due": now + timedelta(hours=TICKET_PRIORITIES["low"]["response_hours"]), "sla_resolution_due": own_due(d), "sla_breached": False,
           "created_at": now, "updated_at": now, "first_response_at": now, "resolved_at": None, "closed_at": None, "resolution_notes": None, "root_cause": None,
           "store_confirmed": False, "store_confirmed_at": None, "store_feedback": None, "store_rating": None, "attachments": [], "tags": [], "emergency": False, "emergency_due": None,
           "training": {"planner_id": me, "planner_name": p["name"], "planner_department": p["department"], "mode": "hand_over", "own": True, "note": "Started by the planner", "escalated_by": me,
                        "escalated_by_name": p["name"], "escalated_at": now.isoformat(), "loop": [], "loop_ids": [me], "plan": entry, "staff_ids": ids, "history": [entry]}}
    await db.tickets.insert_one(doc)
    doc.pop("_id", None)
    text = f"🎓 Training planned for {TT._when(entry)}: {plan}" + (f" · Trainer: {trainer['name']}" if trainer else "") + f" · {len(staff)} staff to attend"
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": number, "action": "created", "performed_by": me, "performed_by_name": p["name"],
                                         "details": f"Training started by {p['name']} from the Training module — no helpdesk request", "created_at": now})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": number, "action": "training_plan", "new_value": entry["date"], "performed_by": me, "performed_by_name": p["name"],
                                         "details": text[:1500], "created_at": now})
    await db.ticket_comments.insert_one({"comment_id": f"CMT-{str(uuid.uuid4())[:8]}", "ticket_id": number, "comment": text, "comment_type": "update", "created_by": me, "created_by_name": p["name"],
                                         "created_by_role": actor.get("role", ""), "is_internal": False, "attachments": [], "created_at": now})
    first = p["name"].split(" ")[0].title()
    rows = await TT._bell(doc, [i for i in ids if i != me], f"🎓 You are on a training · {number}", f"You are expected at a training on {TT._when(entry)} — {title}. {first}: {plan[:300]}", "ticket_training_invite", wa=True)
    if trainer and trainer["employee_id"] not in ids:
        rows += await TT._bell(doc, [trainer["employee_id"]], f"🎓 You hold a training · {number}", f"You are the trainer for {title} on {TT._when(entry)}. {first}: {plan[:300]}", "ticket_training_invite", wa=True)
    return {"success": True, "ticket_id": number, "plan": entry, "notified": rows, "message": f"Training planned for {TT._when(entry)} — {len(rows)} told"}
