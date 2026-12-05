"""pt.612 — Training tickets: the person handling a ticket about training (HR — Jiji) escalates it in one tap to the Learning & Development
planner (Subeesh). She chooses each time: he TAKES THE TICKET OVER (she keeps following) or she KEEPS IT and he adds his plan. He records the
planned training date + a short plan; every step goes to everyone in the loop — the requester, the handler, the requester's store head /
manager and the department's second level — and the ticket shows up in their My Tickets.
pt.613 — the planner picks the staff who attend · a training calendar for the planner, HR and admins (same-day clashes) · a reminder to
everyone the day before at 10:00 and 18:00 UAE · attendance ticks that finish the ticket · admins choose the planner (unfinished tickets move)."""
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from routes.ticket_escalation import _ping, _qa_to_real, _summary, ticket_link

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])
SETTINGS = "helpdesk_engine_settings"   # {key: "training", planner_id, qa_planner_id, changes[]} — who plans trainings (default below)
DEFAULT_PLANNER = "020"                 # Subeesh Radhakrishnan — Learning and Development
TRAINING_TYPE = "HR007"                 # HR & Admin → "Training request"
OPEN = ("open", "approved", "assigned", "in_progress", "waiting_user", "escalated")
FINISHABLE = OPEN[1:]                   # what tickets.resolve_ticket accepts
DONE = ("closed", "rejected", "cancelled")
UAE = timedelta(hours=4)
MODES = {"hand_over": "takes the ticket over", "keep": "adds the training plan"}
SLOTS = (("am", 10), ("pm", 18))        # the day-before reminders, UAE clock
MAX_STAFF = 60
_indexed = False


class EscalateIn(BaseModel):
    mode: str = "hand_over"   # hand_over — the planner becomes the handler · keep — the handler keeps the ticket, the planner adds the plan
    note: Optional[str] = ""


class PlanIn(BaseModel):
    date: str   # YYYY-MM-DD
    plan: str
    staff: List[str] = Field(default_factory=list, max_length=MAX_STAFF)   # employee IDs of the staff who attend


class AttendanceIn(BaseModel):
    attended: List[str] = Field(default_factory=list, max_length=200)


class PlannerIn(BaseModel):
    planner_id: str


def is_training(t: dict) -> bool:
    return t.get("type_code") == TRAINING_TYPE or "training" in str(t.get("type_name") or "").lower()


def _day(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%a %d/%m/%Y")


def _today() -> date:
    return (datetime.now(timezone.utc) + UAE).date()


def _names(rows: list) -> str:
    return ", ".join(f"{x['name']} (#{x['employee_id']})" for x in rows)


def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor.get("employee_id"):
        raise HTTPException(401, "Please sign in to continue")
    return {**actor, "employee_id": str(actor["employee_id"])}


async def _person(eid: str) -> Optional[dict]:
    u = await db.users.find_one({"employee_id": str(eid), "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1}) if eid else None
    dept = (u.get("department") or "").title().replace(" And ", " and ").replace(" Of ", " of ") if u else ""
    return {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "department": dept} if u else None


async def _qa(eid: str) -> bool:
    return bool(eid) and bool(await db.users.find_one({"employee_id": str(eid), "is_test_account": True}, {"_id": 1}))


async def _staff(ids: list, qa: bool) -> list:
    """Active colleagues by ID, each once, in the order given (a QA test ticket only takes QA accounts)."""
    ids = list(dict.fromkeys(str(i).strip() for i in ids if str(i).strip()))
    found = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "is_test_account": 1})}
    missing = [i for i in ids if i not in found or bool(found[i].get("is_test_account")) != qa]
    if missing:
        raise HTTPException(400, f"Not found among the active staff: {', '.join(missing[:5])}")
    return [{"employee_id": i, "name": found[i].get("name") or i} for i in ids]


async def current_planner(qa: bool = False) -> Optional[dict]:
    """Who plans the trainings now. QA test tickets only ever use the QA stand-in (never the real planner)."""
    s = await db[SETTINGS].find_one({"key": "training"}, {"_id": 0}) or {}
    p = await _person(str((s.get("qa_planner_id") if qa else s.get("planner_id") or DEFAULT_PLANNER) or ""))
    return {**p, "department": p["department"] or "Learning and Development"} if p else None


async def planner_for(t: dict) -> Optional[dict]:
    return await current_planner(await _qa(str(t.get("created_by") or "")))


async def can_calendar(actor: dict) -> bool:
    """The training calendar: HR and admins, the planner, and a former planner while a training of his is still unfinished."""
    from routes.message_log import can_open as hr_admin
    me = str(actor.get("employee_id") or "")
    if not me:
        return False
    if hr_admin(actor) or me == ((await current_planner(await _qa(me))) or {}).get("employee_id"):
        return True
    return bool(await db.tickets.find_one({"training.planner_id": me, "status": {"$in": list(OPEN)}}, {"_id": 1}))


async def _hr_first() -> str:
    r = await db.ticket_routing_settings.find_one({"category": "hr_admin"}, {"_id": 0, "level_1": 1}) or {}
    return str((r.get("level_1") or {}).get("employee_id") or "")


async def _second_level(category: str) -> Optional[dict]:
    r = await db.ticket_routing_settings.find_one({"category": category}, {"_id": 0, "level_2": 1}) or {}
    return await _person(str((r.get("level_2") or {}).get("employee_id") or ""))


async def _boss(t: dict) -> Optional[dict]:
    """The requester's store head (store staff — the store manager when the store has no head) or own manager (head office)."""
    from helpers.branch_scope import normalize_branch
    from routes.ticket_store_flow import _store_heads
    c = await db.users.find_one({"employee_id": str(t.get("created_by") or "")}, {"_id": 0, "branch_id": 1, "manager_id": 1, "hod_id": 1, "is_test_account": 1}) or {}
    store = normalize_branch(t.get("store_id") or c.get("branch_id") or "")
    if store and store != "HO":
        mgr, head = await _store_heads(store, bool(c.get("is_test_account")))
        p = head or mgr
        return {"employee_id": p["employee_id"], "name": p["name"], "role": "Store head" if head else "Store manager"} if p else None
    for fld in ("manager_id", "hod_id"):
        p = await _person(str(c.get(fld) or "").strip())
        if p:
            return {"employee_id": p["employee_id"], "name": p["name"], "role": "Manager"}
    return None


async def _loop(t: dict, planner: dict, actor: dict) -> list:
    """Everyone kept informed besides the planner — each person once, in this order."""
    second = await _second_level(t.get("category") or "")
    rows = [{"employee_id": str(t.get("created_by") or ""), "name": t.get("created_by_name"), "role": "Raised the ticket"},
            {"employee_id": str(t.get("assigned_to") or ""), "name": t.get("assigned_to_name"), "role": "Handler"},
            {"employee_id": str(actor["employee_id"]), "name": actor.get("name"), "role": "Escalated it"},
            await _boss(t), {**second, "role": "Second level"} if second else None]
    out, seen = [], {planner["employee_id"]}
    for r in rows:
        if r and r["employee_id"] and r["employee_id"] not in seen and not await _qa_to_real(t, r["employee_id"]):
            seen.add(r["employee_id"])
            out.append({"employee_id": r["employee_id"], "name": r.get("name") or r["employee_id"], "role": r["role"]})
    return out


def _sealed(t: dict) -> bool:
    """Attendance is saved and the ticket was not opened again — the training is over."""
    return bool((t.get("training") or {}).get("attendance")) and t.get("status") not in OPEN


async def training_state(t: dict, request: Request) -> dict:
    """What the viewer can do: escalate (not yet escalated), hand the ticket over later (escalated as 'keep'), and — the planner — set the
    plan and, from the training day on, mark the attendance."""
    from helpers.session_auth import current_actor
    from routes.tickets import _it_side
    tr = t.get("training") or {}
    actor = dict(current_actor(request) or {})
    me = str(actor.get("employee_id") or "")
    planner = {"employee_id": tr["planner_id"], "name": tr["planner_name"], "department": tr.get("planner_department")} if tr else await planner_for(t)
    mine, pl = bool(tr) and tr["planner_id"] == me, tr.get("plan") or {}
    out = {"planner": planner, "can_escalate": False, "can_hand_over": False, "can_plan": mine and t.get("status") not in DONE and not _sealed(t),
           "can_attend": mine and bool(pl) and pl["date"] <= _today().isoformat() and t.get("status") in FINISHABLE,
           "can_calendar": bool(tr) and await can_calendar(actor)}
    if not planner or t.get("status") not in OPEN or planner["employee_id"] in (me, str(t.get("assigned_to") or "")) or (tr and tr.get("mode") != "keep"):
        return out
    if not is_training(t) and (not t.get("assigned_to") or str(t["assigned_to"]) != await _hr_first()):
        return out
    try:
        await _it_side(t, request)
    except HTTPException:
        return out
    return {**out, "can_escalate": not tr, "can_hand_over": not t.get("fixed_owner")}


async def _tell(t: dict, tr: dict, skip: set, title: str, to_requester: str, to_others: str, kind: str, requester_whatsapp: bool = False) -> list:
    rows, tid, req = [], t["ticket_id"], str(t.get("created_by") or "")
    for p in tr.get("loop") or []:
        if p["employee_id"] in skip:
            continue
        mine = p["employee_id"] == req
        msg = to_requester if mine else to_others
        rows.append(await _ping(p["employee_id"], title, msg, f"{title} · {_summary(t)} | {msg} | Open: {ticket_link(tid)}", kind, tid, whatsapp=mine and requester_whatsapp))
    return rows


async def _bell(t: dict, ids: list, title: str, msg: str, kind: str) -> list:
    """App bell + phone alert only."""
    return [await _ping(i, title, msg, "", kind, t["ticket_id"], whatsapp=False) for i in ids]


@router.post("/{ticket_id}/training/escalate")
async def escalate(ticket_id: str, body: EscalateIn, request: Request):
    from routes.ticket_handoff import _load
    t, actor = await _load(ticket_id, request)
    t.pop("_qa", None)
    if body.mode not in MODES:
        raise HTTPException(400, "Choose: the planner takes the ticket over, or you keep it and the planner adds the plan")
    st, old = await training_state(t, request), t.get("training")
    p = st["planner"]
    if old and not (body.mode == "hand_over" and st["can_hand_over"]):
        raise HTTPException(409, f"This ticket is already with {old['planner_name']} for the training plan")
    if not old and not st["can_escalate"]:
        raise HTTPException(403, "Only the person handling a ticket about training can escalate it to Learning and Development while it is open")
    if body.mode == "hand_over" and not st["can_hand_over"]:
        raise HTTPException(400, "This ticket keeps its fixed owner — keep it and let the planner add the plan instead")
    now, note, me = datetime.now(timezone.utc), (body.note or "").strip()[:300], str(actor["employee_id"])
    tr = old or {"planner_id": p["employee_id"], "planner_name": p["name"], "planner_department": p["department"], "mode": body.mode, "note": note, "escalated_by": me,
                 "escalated_by_name": actor.get("name"), "escalated_at": now.isoformat(), "loop": await _loop(t, p, actor), "plan": None, "history": []}
    tr["loop_ids"] = [x["employee_id"] for x in tr["loop"]] + [tr["planner_id"]]
    sets, push = {"updated_at": now}, {}
    if old:
        sets.update({"training.mode": "hand_over", "training.handed_over_at": now.isoformat(), "training.handed_over_by": me})
    else:
        sets["training"] = tr
    if body.mode == "hand_over":
        sets.update({"assigned_to": p["employee_id"], "assigned_to_name": p["name"], "assigned_by": me, "assigned_at": now, "status": "assigned", "started_at": None, "started_by": None, "escalation_level": 1})
        push["escalation_history"] = {"level": 1, "employee_id": p["employee_id"], "employee_name": p["name"], "assigned_at": now.isoformat(), "handed_over_by": me, "note": note}
        push["handovers"] = {"assigned_to": t.get("assigned_to"), "assigned_to_name": t.get("assigned_to_name"), "category": t.get("category"), "department": t.get("routed_to_department"), "to": p["employee_id"],
                             "to_name": p["name"], "to_category": t.get("category"), "by": me, "by_name": actor.get("name"), "note": note, "at": now.isoformat()}
    else:
        push["looped_in"] = {"employee_id": p["employee_id"], "name": p["name"], "department": p["department"], "category": "training", "note": note, "by": me, "by_name": actor.get("name"), "at": now.isoformat()}
    got = await db.tickets.update_one({"ticket_id": ticket_id, "training.mode": "keep" if old else {"$exists": False}}, {"$set": sets, "$push": push})
    if not got.modified_count:
        raise HTTPException(409, "Someone escalated this ticket a moment ago — open it again")
    keeper = t.get("assigned_to_name") or actor.get("name")
    how = f"{p['name']} takes the ticket over" if body.mode == "hand_over" else f"{keeper} keeps the ticket, {p['name']} adds the training plan"
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "training_escalated", "old_value": t.get("assigned_to"), "new_value": p["employee_id"], "performed_by": me,
                                         "performed_by_name": actor.get("name"), "details": f"Escalated to {p['name']} ({p['department']}) for training — {how}" + (f": {note}" if note else ""), "created_at": now})
    t2 = {**t, **({"assigned_to": p["employee_id"], "assigned_to_name": p["name"]} if body.mode == "hand_over" else {})}
    ask = "It is yours now — add the training date and plan, then finish the ticket." if body.mode == "hand_over" else f"{keeper} keeps the ticket — please add the training date and plan."
    lead = f"{actor.get('name')} escalated this training ticket to you ({t.get('title')})" + (f": {note}" if note else "") + f". {ask}"
    rows = [await _ping(p["employee_id"], f"🎓 Training ticket for you · {ticket_id}", lead, f"🎓 Training ticket for you · {_summary(t2)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_training", ticket_id)]
    first = p["name"].split(" ")[0].title()
    rows += await _tell(t2, tr, {me, p["employee_id"]}, f"🎓 Training ticket with {first} · {ticket_id}",
                        f"Your request is now with {p['name']} ({p['department']}) to plan the training — you will be told the date here.",
                        f"{t.get('created_by_name') or 'A colleague'}'s training request ({t.get('title')}) is now with {p['name']} ({p['department']}) — {how}. You are kept in the loop.", "ticket_training")
    return {"success": True, "training": {**tr, "mode": body.mode}, "assigned_to": t2.get("assigned_to"), "notified": rows}


async def _planned_ticket(ticket_id: str, me: str, what: str) -> tuple:
    """The escalated ticket, for its planner only."""
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(404, "Ticket not found")
    tr = t.get("training")
    if not tr:
        raise HTTPException(400, "This ticket has not been escalated for a training plan")
    if tr["planner_id"] != me:
        raise HTTPException(403, f"Only {tr['planner_name']} {what} on this ticket")
    return t, tr


@router.post("/{ticket_id}/training/plan")
async def save_plan(ticket_id: str, body: PlanIn, request: Request):
    """The planner sets (or changes) the training date, a short plan and the staff who attend — on the ticket for everyone, an alert to the
    whole loop and to the staff."""
    actor = _actor(request)
    me = actor["employee_id"]
    t, tr = await _planned_ticket(ticket_id, me, "sets the training plan")
    if t.get("status") in DONE:
        raise HTTPException(400, f"This ticket is already {t['status']}")
    if _sealed(t):
        raise HTTPException(400, "The attendance is already saved — this training is finished")
    try:
        d = date.fromisoformat((body.date or "").strip()[:10])
    except ValueError:
        raise HTTPException(400, "Give the training date as day / month / year")
    today = _today()
    if d < today or d > today + timedelta(days=366):
        raise HTTPException(400, "The training date cannot be in the past" if d < today else "The training date cannot be more than a year ahead")
    plan = (body.plan or "").strip()[:600]
    if len(plan) < 5:
        raise HTTPException(400, "Write a short plan — what the training covers, where and for whom")
    staff = await _staff(body.staff, await _qa(str(t.get("created_by") or "")))
    prev = tr.get("plan") or {}
    was, ids = [x["employee_id"] for x in prev.get("staff") or []], [x["employee_id"] for x in staff]
    if prev.get("date") == d.isoformat() and prev.get("note") == plan and was == ids:
        raise HTTPException(400, "This is already the plan — change the date, the text or the staff")
    now, name = datetime.now(timezone.utc), tr["planner_name"]
    entry = {"date": d.isoformat(), "note": plan, "staff": staff, "by": me, "by_name": name, "at": now.isoformat()}
    sets = {"training.plan": entry, "training.staff_ids": ids, "updated_at": now}
    idx = next((i for i, x in enumerate(t.get("looped_in") or []) if x.get("employee_id") == me), None)
    if idx is not None:   # escalated as 'keep': his plan is his answer in the looped-in list
        sets.update({f"looped_in.{idx}.done_at": (t["looped_in"][idx].get("done_at") or now.isoformat()), f"looped_in.{idx}.done_note": f"Training on {_day(entry['date'])}: {plan[:200]}"})
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": sets, "$push": {"training.history": {"$each": [entry], "$slice": -30}}})
    changed, moved = bool(prev), bool(prev) and prev["date"] != entry["date"]
    text = (f"🎓 Training plan changed — now {_day(entry['date'])} (was {_day(prev['date'])}): {plan}" if moved
            else f"🎓 Training plan updated — {_day(entry['date'])}: {plan}" if changed else f"🎓 Training planned for {_day(entry['date'])}: {plan}")
    text += f" · {len(staff)} staff to attend" if staff else ""
    await db.ticket_comments.insert_one({"comment_id": f"CMT-{str(uuid.uuid4())[:8]}", "ticket_id": ticket_id, "comment": text, "comment_type": "update", "created_by": me, "created_by_name": name,
                                         "created_by_role": actor.get("role", ""), "is_internal": False, "attachments": [], "created_at": now})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "training_plan", "old_value": prev.get("date"), "new_value": entry["date"], "performed_by": me,
                                         "performed_by_name": name, "details": text, "created_at": now})
    first, title = name.split(" ")[0].title(), f"🎓 Training {'plan changed' if changed else 'planned'} · {ticket_id}"
    rows = await _tell(t, tr, {me}, title, f"Your training is {'now ' if changed else ''}planned for {_day(entry['date'])}. {first}: {plan[:300]}",
                       f"{first} {'changed the plan' if changed else 'planned the training'} for {t.get('created_by_name') or 'the requester'} ({t.get('title')}): {_day(entry['date'])} — {plan[:300]}",
                       "ticket_training_plan", requester_whatsapp=True)
    # the staff who attend (those in the loop were told above): new names are invited, the rest hear of a new date / text, removed names are told
    loop = set(tr.get("loop_ids") or [])
    new = [i for i in ids if i not in was and i not in loop]
    kept = [i for i in ids if i in was and i not in loop] if moved or prev.get("note") != plan else []
    gone = [i for i in was if i not in ids and i not in loop]
    rows += await _bell(t, new, f"🎓 You are on a training · {ticket_id}", f"You are expected at a training on {_day(entry['date'])}. {first}: {plan[:300]}", "ticket_training_invite")
    rows += await _bell(t, kept, title, f"The training you attend is {'now ' if moved else ''}on {_day(entry['date'])}. {first}: {plan[:300]}", "ticket_training_invite")
    rows += await _bell(t, gone, f"🎓 Training list changed · {ticket_id}", f"You are no longer on the list for the training on {_day(prev['date'])}." if prev else "", "ticket_training_invite")
    return {"success": True, "plan": entry, "notified": rows}


@router.post("/{ticket_id}/training/attendance")
async def save_attendance(ticket_id: str, body: AttendanceIn, request: Request):
    """From the training day on, the planner ticks who came. The record finishes the ticket (the requester confirms as with any ticket)
    and the loop is told."""
    from routes.tickets import finish_ticket
    me = _actor(request)["employee_id"]
    t, tr = await _planned_ticket(ticket_id, me, "marks the attendance")
    pl = tr.get("plan")
    if not pl:
        raise HTTPException(400, "Add the training date and plan first")
    if pl["date"] > _today().isoformat():
        raise HTTPException(400, f"The training is on {_day(pl['date'])} — attendance can be marked from that day")
    if t.get("status") not in FINISHABLE:
        raise HTTPException(400, f"This ticket is {str(t.get('status')).replace('_', ' ')} — attendance cannot be saved now")
    came = await _staff(body.attended, await _qa(str(t.get("created_by") or "")))
    if not came:
        raise HTTPException(400, "Tick at least one person — if the training did not take place, change the date instead")
    here, invited = {x["employee_id"] for x in came}, pl.get("staff") or []
    absent = [x for x in invited if x["employee_id"] not in here]
    now = datetime.now(timezone.utc)
    att = {"attended": came, "absent": absent, "invited": len(invited), "by": me, "by_name": tr["planner_name"], "at": now.isoformat()}
    got = await db.tickets.update_one({"ticket_id": ticket_id, "status": {"$in": list(FINISHABLE)}, "training.attendance.at": (tr.get("attendance") or {}).get("at")},
                                      {"$set": {"training.attendance": att, "updated_at": now}})
    if not got.modified_count:
        raise HTTPException(409, "The attendance was saved a moment ago — open the ticket again")
    count = f"{len(came)} attended" + (f" of {len(invited)} invited" if invited else "")
    note = f"Training held on {_day(pl['date'])} — {count}: {_names(came)}." + (f" Did not attend: {_names(absent)}." if absent else "")
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "training_attendance", "new_value": len(came), "performed_by": me,
                                         "performed_by_name": tr["planner_name"], "details": note[:1500], "created_at": now})
    res = await finish_ticket({**t, "training": {**tr, "attendance": att}}, me, note[:1500], "training", None)
    first = tr["planner_name"].split(" ")[0].title()
    rows = await _tell(t, tr, {me, str(t.get("created_by") or "")}, f"🎓 Training done · {ticket_id}", "",
                       f"{first} marked the attendance for {t.get('created_by_name') or 'the requester'}'s training ({t.get('title')}): {count}. The ticket is finished and waits for the requester to confirm.",
                       "ticket_training_done")
    return {"success": True, "attendance": att, "message": res.get("message"), "notified": rows}


# ── the day-before reminders ──────────────────────────────────────────
async def _remind(t: dict) -> list:
    tr, tid, req = t["training"], t["ticket_id"], str(t.get("created_by") or "")
    pl = tr["plan"]
    staff = [x["employee_id"] for x in pl.get("staff") or []]
    title, when = f"⏰ Training tomorrow · {tid}", f"tomorrow, {_day(pl['date'])}. {pl['note'][:300]}"
    rows = []
    for eid in dict.fromkeys((tr.get("loop_ids") or []) + staff):
        msg = (f"Reminder: your training is {when}" if eid == req else f"Reminder: you are expected at a training {when}" if eid in staff
               else f"Reminder: the training for {t.get('created_by_name') or 'the requester'} ({t.get('title')}) is {when}")
        rows.append(await _ping(eid, title, msg, f"{title} | {msg} | Open: {ticket_link(tid)}", "ticket_training_reminder", tid, whatsapp=eid == req))
    return rows


async def send_reminders(now: Optional[datetime] = None) -> int:
    """The day before a training, at 10:00 and again at 18:00 UAE, everyone in the loop and the staff who attend are reminded — each slot
    once per ticket and date (claimed on the ticket, so two servers never send twice). A plan saved after a slot's time skips that slot."""
    global _indexed
    if not _indexed:
        await db.tickets.create_index("training.plan.date", sparse=True)
        _indexed = True
    uae = (now or datetime.now(timezone.utc)) + UAE
    due = [(k, h) for k, h in SLOTS if uae.hour >= h]
    if not due:
        return 0
    slot, hour = due[-1]
    day = (uae.date() + timedelta(days=1)).isoformat()
    start = (uae.replace(hour=hour, minute=0, second=0, microsecond=0) - UAE).isoformat()
    key, told = f"{day}:{slot}", 0
    while True:
        t = await db.tickets.find_one_and_update({"training.plan.date": day, "training.plan.at": {"$lt": start}, "status": {"$in": list(OPEN)}, "training.reminded": {"$ne": key}},
                                                 {"$addToSet": {"training.reminded": key}}, projection={"_id": 0, "attachments": 0})
        if not t:
            return told
        told += len(await _remind(t))


async def tick() -> None:
    """Every minute from the server's own clock (routes/scheduled_jobs.scheduler_loop)."""
    await send_reminders()


# ── the calendar (planner, HR, admins) ────────────────────────────────
@router.get("/training/access")
async def access(request: Request):
    return {"calendar": await can_calendar(_actor(request))}


@router.get("/training/people")
async def people(request: Request, q: str = ""):
    """Staff search for the attendance list — name and employee ID only."""
    actor = _actor(request)
    if not await can_calendar(actor):
        raise HTTPException(403, "Only the training planner, HR and admins can search the staff here")
    if len(q.strip()) < 2:
        return {"people": []}
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    flt = {"is_active": {"$ne": False}, "is_test_account": True if await _qa(actor["employee_id"]) else {"$ne": True}, "$or": [{"name": rx}, {"employee_id": rx}]}
    return {"people": [u async for u in db.users.find(flt, {"_id": 0, "employee_id": 1, "name": 1}).sort("name", 1).limit(12)]}


@router.get("/training/calendar")
async def calendar(request: Request):
    """Every planned training by date — days still to come (a day with more than one training is a clash), the last 30 days, and the
    tickets still waiting for a plan. QA test tickets are only shown to QA accounts."""
    actor = _actor(request)
    if not await can_calendar(actor):
        raise HTTPException(403, "The training calendar is for the training planner, HR and admins")
    me = actor["employee_id"]
    qa_ids = await db.users.distinct("employee_id", {"is_test_account": True})
    today = _today().isoformat()
    since = (_today() - timedelta(days=30)).isoformat()
    q = {"training.planner_id": {"$exists": True}, "created_by": {"$in" if me in qa_ids else "$nin": qa_ids}, "status": {"$nin": ["rejected", "cancelled"]}}
    days, waiting = {}, []
    async for t in db.tickets.find(q, {"_id": 0, "ticket_id": 1, "title": 1, "status": 1, "created_by_name": 1, "store_name": 1, "store_id": 1, "training": 1}):
        tr = t["training"]
        pl, att = tr.get("plan"), tr.get("attendance")
        row = {"ticket_id": t["ticket_id"], "title": t.get("title"), "requester": t.get("created_by_name"), "store": t.get("store_name") or t.get("store_id") or "",
               "planner_name": tr["planner_name"], "mine": tr["planner_id"] == me}
        if not pl:
            if t["status"] in OPEN:
                waiting.append({**row, "escalated_at": tr.get("escalated_at")})
            continue
        if pl["date"] < since:
            continue
        live = t["status"] in OPEN
        state = "done" if att and not live else "to_mark" if live and pl["date"] < today else "planned" if live else "closed"
        days.setdefault(pl["date"], []).append({**row, "note": pl["note"], "staff": len(pl.get("staff") or []), "state": state,
                                                "attended": len(att["attended"]) if att else None, "invited": att.get("invited") if att else None})
    out = [{"date": d, "items": sorted(items, key=lambda x: x["ticket_id"]), "clash": d >= today and sum(1 for x in items if x["state"] == "planned") > 1} for d, items in days.items()]
    return {"today": today, "days": sorted((d for d in out if d["date"] >= today), key=lambda d: d["date"]),
            "earlier": sorted((d for d in out if d["date"] < today), key=lambda d: d["date"], reverse=True),
            "waiting": sorted(waiting, key=lambda x: x.get("escalated_at") or "")}


# ── who plans the trainings (admin portal → Training Planner) ─────────
def _admin(request: Request) -> dict:
    from helpers.session_auth import actor_rank
    actor = _actor(request)
    if actor_rank(actor) < 1000:
        raise HTTPException(403, "Only admins can choose who plans the trainings")
    return actor


def _unfinished(planner_id: str, qa_ids: list, qa: bool) -> dict:
    return {"training.planner_id": planner_id, "status": {"$in": list(OPEN)}, "created_by": {"$in" if qa else "$nin": qa_ids}}


async def _planner_payload(actor: dict) -> dict:
    qa = await _qa(actor["employee_id"])
    s = await db[SETTINGS].find_one({"key": "training"}, {"_id": 0}) or {}
    p = await current_planner(qa)
    qa_ids = await db.users.distinct("employee_id", {"is_test_account": True})
    return {"planner": p, "is_default": not qa and not s.get("planner_id"), "qa": qa,
            "unfinished": await db.tickets.count_documents(_unfinished(p["employee_id"], qa_ids, qa)) if p else 0,
            "changes": (s.get("qa_changes" if qa else "changes") or [])[::-1][:10]}


@router.get("/training/planner")
async def get_planner(request: Request):
    return await _planner_payload(_admin(request))


async def _move(t: dict, old: dict, new: dict, by: dict, now: datetime) -> None:
    """One unfinished training ticket goes to the new planner: the plan stays, the former planner keeps following; a ticket he had taken
    over is handled by the new planner."""
    tr, tid, o, n = t["training"], t["ticket_id"], old["employee_id"], new["employee_id"]
    loop = [x for x in tr.get("loop") or [] if x["employee_id"] not in (o, n)] + [{"employee_id": o, "name": old["name"], "role": "Planned it before"}]
    sets = {"training.planner_id": n, "training.planner_name": new["name"], "training.planner_department": new["department"], "training.loop": loop,
            "training.loop_ids": [x["employee_id"] for x in loop] + [n], "updated_at": now}
    push = {"training.planner_changes": {"from": o, "from_name": old["name"], "to": n, "to_name": new["name"], "by": by["employee_id"], "by_name": by["name"], "at": now.isoformat()}}
    loop_in = None
    if str(t.get("assigned_to") or "") == o:
        sets.update({"assigned_to": n, "assigned_to_name": new["name"], "assigned_by": by["employee_id"], "assigned_at": now, "status": "assigned", "started_at": None, "started_by": None})
        push["escalation_history"] = {"level": 1, "employee_id": n, "employee_name": new["name"], "assigned_at": now.isoformat(), "handed_over_by": by["employee_id"], "note": "New training planner"}
        push["handovers"] = {"assigned_to": o, "assigned_to_name": old["name"], "category": t.get("category"), "department": t.get("routed_to_department"), "to": n, "to_name": new["name"],
                             "to_category": t.get("category"), "by": by["employee_id"], "by_name": by["name"], "note": "New training planner", "at": now.isoformat()}
    else:
        rows = t.get("looped_in") or []
        for i, x in enumerate(rows):
            if x.get("employee_id") == o and x.get("category") == "training" and not x.get("done_at"):
                sets.update({f"looped_in.{i}.done_at": now.isoformat(), f"looped_in.{i}.done_note": f"Passed to {new['name']}"})
        if n != str(t.get("assigned_to") or "") and not any(x.get("employee_id") == n for x in rows):
            loop_in = {"employee_id": n, "name": new["name"], "department": new["department"], "category": "training", "note": tr.get("note") or "", "by": by["employee_id"], "by_name": by["name"], "at": now.isoformat()}
    await db.tickets.update_one({"ticket_id": tid, "training.planner_id": o}, {"$set": sets, "$push": push})
    if loop_in:
        await db.tickets.update_one({"ticket_id": tid}, {"$push": {"looped_in": loop_in}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "training_planner_changed", "old_value": o, "new_value": n, "performed_by": by["employee_id"],
                                         "performed_by_name": by["name"], "details": f"Training planner changed: {old['name']} → {new['name']}", "created_at": now})


@router.put("/training/planner")
async def set_planner(body: PlannerIn, request: Request):
    """Admins choose who plans the trainings. Unfinished training tickets move to the new planner (he is told once, with the list);
    the former planner keeps seeing them. A QA admin only ever changes the QA stand-in."""
    actor = _admin(request)
    me = actor["employee_id"]
    qa = await _qa(me)
    by = {"employee_id": me, "name": actor.get("name") or (await _person(me) or {}).get("name") or me}
    new = await _person(body.planner_id.strip())
    if not new or await _qa(new["employee_id"]) != qa:
        raise HTTPException(400, "Choose an active member of staff")
    old = await current_planner(qa)
    if old and old["employee_id"] == new["employee_id"]:
        raise HTTPException(400, f"{new['name']} already plans the trainings")
    now = datetime.now(timezone.utc)
    qa_ids = await db.users.distinct("employee_id", {"is_test_account": True})
    tickets = await db.tickets.find(_unfinished(old["employee_id"], qa_ids, qa), {"_id": 0, "attachments": 0}).to_list(500) if old else []
    change = {"from": (old or {}).get("employee_id"), "from_name": (old or {}).get("name"), "to": new["employee_id"], "to_name": new["name"], "by": me, "by_name": by["name"],
              "at": now.isoformat(), "moved": len(tickets)}
    await db[SETTINGS].update_one({"key": "training"}, {"$set": {"qa_planner_id": new["employee_id"]} if qa else {"planner_id": new["employee_id"], "updated_at": now.isoformat(), "updated_by": me},
                                                         "$push": {"qa_changes" if qa else "changes": {"$each": [change], "$slice": -30}}}, upsert=True)
    for t in tickets:
        await _move(t, old, new, by, now)
    ids = [t["ticket_id"] for t in tickets]
    n = len(ids)
    what = f"{n} unfinished training ticket{'s' if n != 1 else ''}"
    lead = (f"{by['name']} chose you to plan the trainings from now on." + (f" {what} moved to you from {old['name']}: {', '.join(ids[:8])}{'…' if n > 8 else ''}. Open My Tickets to see them." if n else ""))
    told = [await _ping(new["employee_id"], "🎓 You now plan the trainings", lead, f"🎓 You now plan the trainings | {lead}", "ticket_training_planner", ids[0] if ids else "")]
    if old:
        told += [await _ping(old["employee_id"], f"🎓 Trainings are now planned by {new['name'].split(' ')[0].title()}",
                             f"{by['name']} chose {new['name']} to plan the trainings from now on." + (f" {what} moved over — you still see them in My Tickets." if n else ""),
                             "", "ticket_training_planner", ids[0] if ids else "", whatsapp=False)]
    return {**await _planner_payload(actor), "moved": n, "notified": told}
