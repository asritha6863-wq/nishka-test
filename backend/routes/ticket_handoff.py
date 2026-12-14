"""pt.538 — Helpdesk hand-offs: the person handling a ticket can LOOP IN another department (they are told, see it in
My Tickets and reply — the handler keeps it) or HAND IT OVER (the other department becomes the owner; escalation then
follows that department's routing). Payment-mode corrections keep their fixed owner — loop-in only.
TRANSFER — the ticket moves to a colleague of the SAME department (e.g. anyone in Finance & Accounts for a Finance ticket);
the department keeps it, the colleague becomes the handler. Never for payment-mode corrections (fixed owner)."""
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import _ping, _summary, ticket_link

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])
DONE = ("closed", "rejected", "cancelled")
HANDOVER_OK = ("open", "approved", "assigned", "in_progress", "waiting_user", "escalated")


class HandoffIn(BaseModel):
    target_id: str
    category: str
    note: Optional[str] = ""


class DoneIn(BaseModel):
    note: str


class TransferIn(BaseModel):
    to: str
    note: Optional[str] = ""


async def _colleagues(t: dict) -> list:
    """Who a ticket may be transferred to: active staff of the department it is with (+ that category's Level 1–3), never the present handler."""
    if t.get("_qa"):   # a QA test ticket only ever moves between QA accounts (the preview shares the live database)
        rows = [{"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "designation": u.get("designation") or ""}
                async for u in db.users.find({"is_test_account": True, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1}).sort("employee_id", 1).limit(8)]
    else:
        from routes.ticket_desk import _it_people
        rows = await _it_people(t)
    return [r for r in rows if r["employee_id"] != str(t.get("assigned_to") or "")]


def _transfer_blocked(t: dict) -> str:
    if t.get("fixed_owner"):
        return f"Payment-mode corrections stay with {t.get('assigned_to_name') or 'their fixed owner'} — they cannot be transferred"
    if t.get("status") not in HANDOVER_OK:
        return f"Only open tickets can be transferred (this one is '{t.get('status')}')"
    return ""


async def _departments(qa: bool = False) -> list:
    if qa:  # a QA test ticket is only ever shown to QA accounts (the preview shares the live database)
        people = [{"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "level": 1}
                  async for u in db.users.find({"is_test_account": True, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1}).sort("employee_id", 1).limit(8)]
        return [{"category": "qa_test", "name": "QA test team", "people": people}]
    names = {c["category_id"]: c.get("name") async for c in db.ticket_categories.find({}, {"_id": 0, "category_id": 1, "name": 1})}
    out = []
    async for r in db.ticket_routing_settings.find({}, {"_id": 0}):
        people, seen = [], set()
        for lvl, p in [("level_1", r.get("level_1") or {}), *[("level_1", x) for x in r.get("level_1_more") or []], ("level_2", r.get("level_2") or {})]:
            if p.get("employee_id") and p["employee_id"] not in seen:
                seen.add(p["employee_id"])
                people.append({"employee_id": p["employee_id"], "name": p.get("employee_name") or p["employee_id"], "level": int(lvl[-1])})
        if people:
            out.append({"category": r["category"], "name": names.get(r["category"]) or r["category"], "people": people})
    return sorted(out, key=lambda d: d["name"])


async def _load(ticket_id: str, request: Request) -> tuple:
    from routes.tickets import _it_side
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(404, "Ticket not found")
    actor = await _it_side(t, request)
    t["_qa"] = bool(await db.users.find_one({"employee_id": str(t.get("created_by") or ""), "is_test_account": True}, {"_id": 1}))
    return t, actor


async def _target(body: HandoffIn, t: dict) -> tuple:
    dep = next((d for d in await _departments(t["_qa"]) if d["category"] == body.category), None)
    person = next((p for p in (dep or {}).get("people") or [] if p["employee_id"] == body.target_id), None)
    if not person:
        raise HTTPException(400, "Pick a person from the department list")
    return dep, person


@router.get("/{ticket_id}/handoff-options")
async def handoff_options(ticket_id: str, request: Request):
    t, actor = await _load(ticket_id, request)
    looped = {x["employee_id"] for x in t.get("looped_in") or []}
    deps = await _departments(t["_qa"])
    for d in deps:
        for p in d["people"]:
            p["looped_in"] = p["employee_id"] in looped
            p["is_owner"] = p["employee_id"] == t.get("assigned_to")
    from routes.ticket_desk import dept_word
    blocked = _transfer_blocked(t)
    return {"departments": deps, "can_loop_in": t.get("status") not in DONE, "can_hand_over": t.get("status") in HANDOVER_OK and not t.get("fixed_owner"),
            "hand_over_blocked": "Payment-mode corrections stay with their fixed IT owner — loop someone in instead." if t.get("fixed_owner") else "",
            "dept": dept_word(t) or "the department", "can_transfer": not blocked, "transfer_blocked": blocked, "colleagues": [] if blocked else await _colleagues(t)}


@router.post("/{ticket_id}/transfer")
async def transfer(ticket_id: str, body: TransferIn, request: Request):
    """The handler (or the department's team / an admin) moves the ticket to a colleague of the same department — they become the handler."""
    from routes.ticket_escalation import notify_assigned
    t, actor = await _load(ticket_id, request)
    blocked = _transfer_blocked(t)
    if blocked:
        raise HTTPException(400, blocked)
    to = str(body.to or "").strip()
    if to == str(t.get("assigned_to") or ""):
        raise HTTPException(400, "It is already with this person")
    u = next((p for p in await _colleagues(t) if p["employee_id"] == to), None)
    if not u:
        from routes.ticket_desk import dept_word
        raise HTTPException(400, f"Pick a colleague from {dept_word(t) or 'the department'} — a ticket can only be transferred inside the department it is with")
    now, note = datetime.now(timezone.utc), (body.note or "").strip()[:300]
    old_id, old_name, by = str(t.get("assigned_to") or ""), t.get("assigned_to_name") or "nobody", actor.get("name") or actor["employee_id"]
    await db.tickets.update_one({"ticket_id": ticket_id}, {
        "$set": {"status": "assigned", "assigned_to": to, "assigned_to_name": u["name"], "assigned_by": actor["employee_id"], "assigned_at": now, "started_at": None, "started_by": None, "updated_at": now},
        "$push": {"reassignments": {"at": now.isoformat(), "from": old_id, "from_name": old_name, "to": to, "to_name": u["name"], "by": actor["employee_id"], "by_name": by, "note": note, "kind": "transfer"}}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "transferred", "old_value": old_id, "new_value": to, "performed_by": actor["employee_id"],
                                         "performed_by_name": by, "details": f"Transferred from {old_name} to {u['name']}" + (f": {note}" if note else ""), "created_at": now})
    t.pop("_qa", None)
    rows = await notify_assigned({**t, "assigned_to": to, "assigned_to_name": u["name"], "status": "assigned"}, to, approved_by_name=by)
    if old_id and old_id != actor["employee_id"]:
        rows.append(await _ping(old_id, f"Ticket transferred · {ticket_id}", f"{by} transferred {ticket_id} ({t.get('title')}) to {u['name']}." + (f" {note}" if note else ""), "", "ticket_reassigned", ticket_id, whatsapp=False))
    req = str(t.get("created_by") or "")
    if req and req not in (actor["employee_id"], to):
        rows.append(await _ping(req, f"Your ticket moved · {ticket_id}", f"Your ticket is now with {u['name']}.", "", "ticket_handed_over", ticket_id, whatsapp=False))
    return {"success": True, "assigned_to": to, "assigned_to_name": u["name"], "message": f"Transferred to {u['name']} — they have been told", "notified": rows}


@router.post("/{ticket_id}/loop-in")
async def loop_in(ticket_id: str, body: HandoffIn, request: Request):
    t, actor = await _load(ticket_id, request)
    if t.get("status") in DONE:
        raise HTTPException(400, "This ticket is already " + t["status"])
    dep, p = await _target(body, t)
    if p["employee_id"] == t.get("assigned_to"):
        raise HTTPException(400, f"{p['name']} already handles this ticket")
    if p["employee_id"] in {x["employee_id"] for x in t.get("looped_in") or []}:
        raise HTTPException(409, f"{p['name']} is already looped in")
    now, note = datetime.now(timezone.utc), (body.note or "").strip()[:300]
    entry = {"employee_id": p["employee_id"], "name": p["name"], "department": dep["name"], "category": dep["category"], "note": note,
             "by": actor["employee_id"], "by_name": actor.get("name"), "at": now.isoformat()}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$push": {"looped_in": entry}, "$set": {"updated_at": now}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "looped_in", "new_value": p["employee_id"], "performed_by": actor["employee_id"],
                                         "performed_by_name": actor.get("name"), "details": f"Looped in {p['name']} ({dep['name']})" + (f": {note}" if note else ""), "created_at": now})
    lead = f"{actor.get('name')} needs your help on this ticket ({t.get('title')})" + (f": {note}" if note else "") + f". {t.get('assigned_to_name') or 'The handler'} keeps it — reply on the ticket."
    row = await _ping(p["employee_id"], f"🤝 Your help needed · {ticket_id}", lead, f"🤝 Your help needed · {_summary(t)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_looped_in", ticket_id)
    return {"success": True, "looped_in": entry, "notified": row}


@router.post("/{ticket_id}/hand-over")
async def hand_over(ticket_id: str, body: HandoffIn, request: Request):
    from routes.tickets import TICKET_DEPARTMENT_ROUTING
    t, actor = await _load(ticket_id, request)
    if t.get("fixed_owner"):
        raise HTTPException(400, "Payment-mode corrections stay with their fixed IT owner — loop someone in instead")
    if t.get("status") not in HANDOVER_OK:
        raise HTTPException(400, f"Only open tickets can be handed over (this one is '{t.get('status')}')")
    dep, p = await _target(body, t)
    if p["employee_id"] == t.get("assigned_to"):
        raise HTTPException(400, f"{p['name']} already handles this ticket")
    now, note = datetime.now(timezone.utc), (body.note or "").strip()[:300]
    dept_label = TICKET_DEPARTMENT_ROUTING.get(dep["category"], dep["name"])
    prev = {"assigned_to": t.get("assigned_to"), "assigned_to_name": t.get("assigned_to_name"), "category": t.get("category"), "department": t.get("routed_to_department")}
    hop = {"level": 1, "employee_id": p["employee_id"], "employee_name": p["name"], "assigned_at": now.isoformat(), "handed_over_by": actor["employee_id"], "note": note}
    await db.tickets.update_one({"ticket_id": ticket_id}, {
        "$set": {"assigned_to": p["employee_id"], "assigned_to_name": p["name"], "assigned_by": actor["employee_id"], "assigned_at": now, "status": "assigned",
                 "started_at": None, "started_by": None, "escalation_level": 1, "category": dep["category"], "routed_to_department": dept_label, "department": dept_label, "updated_at": now},
        "$push": {"escalation_history": hop, "handovers": {**prev, "to": p["employee_id"], "to_name": p["name"], "to_category": dep["category"], "by": actor["employee_id"],
                                                           "by_name": actor.get("name"), "note": note, "at": now.isoformat()}}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "handed_over", "old_value": t.get("assigned_to"), "new_value": p["employee_id"],
                                         "performed_by": actor["employee_id"], "performed_by_name": actor.get("name"),
                                         "details": f"Handed over from {t.get('assigned_to_name') or '—'} to {p['name']} ({dep['name']})" + (f": {note}" if note else ""), "created_at": now})
    t.pop("_qa", None)
    t2 = {**t, "assigned_to": p["employee_id"], "assigned_to_name": p["name"], "category": dep["category"]}
    lead = f"{actor.get('name')} handed this ticket over to you ({t.get('title')})" + (f": {note}" if note else "") + ". It is yours now — tap Start Work when you begin."
    rows = [await _ping(p["employee_id"], f"🎫 Handed over to you · {ticket_id}", lead, f"🎫 Ticket handed over to you · {_summary(t2)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_assigned", ticket_id)]
    req = str(t.get("created_by") or "")
    if req and req not in (actor["employee_id"], p["employee_id"]):
        rows.append(await _ping(req, f"Your ticket moved · {ticket_id}", f"Your ticket is now with {p['name']} ({dep['name']}).", "", "ticket_handed_over", ticket_id, whatsapp=False))
    old = str(t.get("assigned_to") or "")
    if old and old not in (actor["employee_id"], p["employee_id"]):
        rows.append(await _ping(old, f"Ticket handed over · {ticket_id}", f"{actor.get('name')} handed {ticket_id} over to {p['name']} ({dep['name']}).", "", "ticket_handed_over", ticket_id, whatsapp=False))
    return {"success": True, "assigned_to": p["employee_id"], "assigned_to_name": p["name"], "department": dep["name"], "notified": rows,
            "message": f"Handed over to {p['name']} ({dep['name']}) — they have been told"}


@router.post("/{ticket_id}/loop-in/done")
async def loop_in_done(ticket_id: str, body: DoneIn, request: Request):
    """pt.539 — the looped-in person answers ("My part done" + a short note); the handler sees it on the ticket and in the list."""
    from helpers.session_auth import current_actor
    me = current_actor(request)
    eid = str(me.get("employee_id") or "")
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(404, "Ticket not found")
    rows = t.get("looped_in") or []
    idx = next((i for i, x in enumerate(rows) if x.get("employee_id") == eid and not x.get("done_at")), None)
    if idx is None:
        raise HTTPException(403 if not any(x.get("employee_id") == eid for x in rows) else 400,
                            "You were not looped into this ticket" if not any(x.get("employee_id") == eid for x in rows) else "You already marked your part done")
    note = (body.note or "").strip()[:500]
    if len(note) < 3:
        raise HTTPException(400, "Write a short answer for the handler (what you checked / found)")
    now = datetime.now(timezone.utc)
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {f"looped_in.{idx}.done_at": now.isoformat(), f"looped_in.{idx}.done_note": note, "updated_at": now}})
    who = rows[idx]
    await db.ticket_comments.insert_one({"comment_id": f"CMT-{str(uuid.uuid4())[:8]}", "ticket_id": ticket_id, "comment": f"✅ My part done ({who.get('department')}): {note}", "comment_type": "update",
                                         "created_by": eid, "created_by_name": me.get("name") or who.get("name"), "created_by_role": me.get("role", ""), "is_internal": True, "attachments": [], "created_at": now})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "loop_in_done", "new_value": eid, "performed_by": eid,
                                         "performed_by_name": me.get("name") or who.get("name"), "details": f"{who.get('name')} ({who.get('department')}) — my part done: {note}", "created_at": now})
    told = []
    for rid in dict.fromkeys([str(t.get("assigned_to") or ""), str(who.get("by") or "")]):
        if rid and rid != eid:
            told.append(await _ping(rid, f"✅ {who.get('name', '').split(' ')[0]} answered · {ticket_id}", f"{who.get('name')} ({who.get('department')}) finished their part: {note}", "", "ticket_loop_in_done", ticket_id, whatsapp=False))
    return {"success": True, "done_at": now.isoformat(), "told": told}
