"""pt.612 — Training tickets: the person handling a ticket about training (HR — Jiji) escalates it in one tap to the Learning & Development
planner (Subeesh). She chooses each time: he TAKES THE TICKET OVER (she keeps following) or she KEEPS IT and he adds his plan. He records the
planned training date + a short plan; every step goes to everyone in the loop — the requester, the handler, the requester's store head /
manager and the department's second level — and the ticket shows up in their My Tickets."""
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import _ping, _qa_to_real, _summary, ticket_link

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])
SETTINGS = "helpdesk_engine_settings"   # {key: "training", planner_id} — who plans trainings (default below)
DEFAULT_PLANNER = "020"                 # Subeesh Radhakrishnan — Learning and Development
TRAINING_TYPE = "HR007"                 # HR & Admin → "Training request"
OPEN = ("open", "approved", "assigned", "in_progress", "waiting_user", "escalated")
DONE = ("closed", "rejected", "cancelled")
UAE = timedelta(hours=4)
MODES = {"hand_over": "takes the ticket over", "keep": "adds the training plan"}


class EscalateIn(BaseModel):
    mode: str = "hand_over"   # hand_over — the planner becomes the handler · keep — the handler keeps the ticket, the planner adds the plan
    note: Optional[str] = ""


class PlanIn(BaseModel):
    date: str   # YYYY-MM-DD
    plan: str


def is_training(t: dict) -> bool:
    return t.get("type_code") == TRAINING_TYPE or "training" in str(t.get("type_name") or "").lower()


def _day(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%a %d/%m/%Y")


async def _person(eid: str) -> Optional[dict]:
    u = await db.users.find_one({"employee_id": str(eid), "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1}) if eid else None
    dept = (u.get("department") or "").title().replace(" And ", " and ").replace(" Of ", " of ") if u else ""
    return {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "department": dept} if u else None


async def planner_for(t: dict) -> Optional[dict]:
    """Who plans the training. A QA test ticket only ever goes to the QA stand-in (never to the real planner)."""
    s = await db[SETTINGS].find_one({"key": "training"}, {"_id": 0}) or {}
    qa = bool(await db.users.find_one({"employee_id": str(t.get("created_by") or ""), "is_test_account": True}, {"_id": 1}))
    p = await _person(str((s.get("qa_planner_id") if qa else s.get("planner_id") or DEFAULT_PLANNER) or ""))
    return {**p, "department": p["department"] or "Learning and Development"} if p else None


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


async def training_state(t: dict, request: Request) -> dict:
    """What the viewer can do: escalate (not yet escalated), hand the ticket over later (escalated as 'keep'), set the plan (the planner)."""
    from helpers.session_auth import current_actor
    from routes.tickets import _it_side
    tr = t.get("training") or {}
    me = str((current_actor(request) or {}).get("employee_id") or "")
    planner = {"employee_id": tr["planner_id"], "name": tr["planner_name"], "department": tr.get("planner_department")} if tr else await planner_for(t)
    out = {"planner": planner, "can_escalate": False, "can_hand_over": False, "can_plan": bool(tr) and tr["planner_id"] == me and t.get("status") not in DONE}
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


@router.post("/{ticket_id}/training/plan")
async def save_plan(ticket_id: str, body: PlanIn, request: Request):
    """The planner sets (or changes) the training date + a short plan — on the ticket for everyone, and an alert to the whole loop."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    me = str(actor.get("employee_id") or "")
    if not me:
        raise HTTPException(401, "Please sign in to continue")
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(404, "Ticket not found")
    tr = t.get("training")
    if not tr:
        raise HTTPException(400, "This ticket has not been escalated for a training plan")
    if tr["planner_id"] != me:
        raise HTTPException(403, f"Only {tr['planner_name']} sets the training plan on this ticket")
    if t.get("status") in DONE:
        raise HTTPException(400, f"This ticket is already {t['status']}")
    try:
        d = date.fromisoformat((body.date or "").strip()[:10])
    except ValueError:
        raise HTTPException(400, "Give the training date as day / month / year")
    today = (datetime.now(timezone.utc) + UAE).date()
    if d < today or d > today + timedelta(days=366):
        raise HTTPException(400, "The training date cannot be in the past" if d < today else "The training date cannot be more than a year ahead")
    plan = (body.plan or "").strip()[:600]
    if len(plan) < 5:
        raise HTTPException(400, "Write a short plan — what the training covers, where and for whom")
    prev = tr.get("plan") or {}
    if prev.get("date") == d.isoformat() and prev.get("note") == plan:
        raise HTTPException(400, "This is already the plan — change the date or the text")
    now, name = datetime.now(timezone.utc), tr["planner_name"]
    entry = {"date": d.isoformat(), "note": plan, "by": me, "by_name": name, "at": now.isoformat()}
    sets = {"training.plan": entry, "updated_at": now}
    idx = next((i for i, x in enumerate(t.get("looped_in") or []) if x.get("employee_id") == me), None)
    if idx is not None:   # escalated as 'keep': his plan is his answer in the looped-in list
        sets.update({f"looped_in.{idx}.done_at": (t["looped_in"][idx].get("done_at") or now.isoformat()), f"looped_in.{idx}.done_note": f"Training on {_day(entry['date'])}: {plan[:200]}"})
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": sets, "$push": {"training.history": {"$each": [entry], "$slice": -30}}})
    changed = bool(prev)
    text = (f"🎓 Training plan changed — now {_day(entry['date'])} (was {_day(prev['date'])}): {plan}" if changed and prev["date"] != entry["date"]
            else f"🎓 Training plan updated — {_day(entry['date'])}: {plan}" if changed else f"🎓 Training planned for {_day(entry['date'])}: {plan}")
    await db.ticket_comments.insert_one({"comment_id": f"CMT-{str(uuid.uuid4())[:8]}", "ticket_id": ticket_id, "comment": text, "comment_type": "update", "created_by": me, "created_by_name": name,
                                         "created_by_role": actor.get("role", ""), "is_internal": False, "attachments": [], "created_at": now})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "training_plan", "old_value": prev.get("date"), "new_value": entry["date"], "performed_by": me,
                                         "performed_by_name": name, "details": text, "created_at": now})
    first, title = name.split(" ")[0].title(), f"🎓 Training {'plan changed' if changed else 'planned'} · {ticket_id}"
    rows = await _tell(t, tr, {me}, title, f"Your training is {'now ' if changed else ''}planned for {_day(entry['date'])}. {first}: {plan[:300]}",
                       f"{first} {'changed the plan' if changed else 'planned the training'} for {t.get('created_by_name') or 'the requester'} ({t.get('title')}): {_day(entry['date'])} — {plan[:300]}",
                       "ticket_training_plan", requester_whatsapp=True)
    return {"success": True, "plan": entry, "notified": rows}
