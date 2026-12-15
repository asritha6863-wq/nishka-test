"""pt.650 — an item was handed over (a charger, a device, a SIM …): IT records who received it when finishing the ticket, or later
on a ticket that still waits for confirmation. The ticket closes only when the person who received it confirms (owner, 15/12/2026):
  requester — the person who asked received it: they confirm 'Received' on the ticket (named instead of 'the store');
  receiver  — someone else received it: IT names them + a photo of the hand-over; the ticket closes when that person confirms.
Head Office tickets have no store head: after the person, their manager is asked, then Mr. Javeed."""
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/item-handover", tags=["Ticket item hand-over"])
MODES = ("requester", "receiver")
OPEN = ("approved", "assigned", "in_progress", "waiting_user", "escalated")
MODE_TEXT = {"requester": "the requester confirms 'Received'", "receiver": "the receiver confirms 'Received'"}


def handover(t: dict) -> dict:
    return t.get("item_handover") or {}


def is_ho(t: dict) -> bool:
    return str(t.get("store_id") or "").upper() in ("", "HO")


def _first(name: str) -> str:
    return str(name or "").split(" ")[0].title()


def named_person(t: dict) -> tuple:
    """(employee_id, name) of the person asked to confirm by name — the hand-over's receiver, else the requester of a Head Office ticket."""
    h = handover(t)
    if h.get("mode") in ("requester", "receiver") and h.get("to_id"):
        return str(h["to_id"]), h.get("to_name") or str(h["to_id"])
    return (str(t.get("created_by") or ""), t.get("created_by_name") or str(t.get("created_by") or "")) if is_ho(t) else ("", "")


async def confirm_person(t: dict) -> dict:
    """Who is asked to confirm a finished ticket by name: a named receiver, or the requester of a Head Office ticket (+ their manager)."""
    h = handover(t)
    named = h.get("mode") in ("requester", "receiver") and bool(h.get("to_id"))
    pid, name = named_person(t)
    out = {"by_person": bool(pid), "named": named, "employee_id": pid, "name": name, "manager_id": "", "manager_name": ""}
    if pid and is_ho(t):
        u = await db.users.find_one({"employee_id": pid}, {"_id": 0, "manager_id": 1}) or {}
        mid = str(u.get("manager_id") or "").strip()
        m = await db.users.find_one({"employee_id": mid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1}) if mid else None
        if m and mid not in (pid, str(t.get("assigned_to") or ""), str(t.get("resolved_by") or "")):   # never the engineer who did the work
            out.update(manager_id=mid, manager_name=m.get("name") or mid)
    return out


async def extra_confirmer(t: dict, eid: str) -> bool:
    """Besides the requester and the store heads: the named receiver, and — Head Office — the person's manager."""
    if not eid:
        return False
    p = await confirm_person(t)
    return (p["named"] and eid == p["employee_id"]) or (bool(p["manager_id"]) and eid == p["manager_id"])


async def person_may_confirm(t: dict, eid: str) -> bool:
    """The app's Confirm buttons for the receiver / the manager: while it waits, never the engineer, never after the escalation."""
    if not eid or t.get("status") != "pending_confirmation" or t.get("setup_for_pr") or eid in (str(t.get("assigned_to") or ""), str(t.get("resolved_by") or "")):
        return False
    if not await extra_confirmer(t, eid):
        return False
    from routes.ticket_store_confirm import escalated, may_confirm_escalated
    return not escalated(t) or await may_confirm_escalated(eid)


def person_labels(p: dict, who: str, day: int, sd: int, hd: int, esc_names: str, head_from: str, fine_on: str, ho: bool) -> dict:
    """The waiting card's wording when a person — not 'the store' — is asked."""
    first, mgr = _first(p["name"]), p.get("manager_name") or ""
    if who == "store":
        label = f"With {p['name']} — day {day} of {sd}"
    elif who == "head":
        label = f"With {mgr} ({first}'s manager) — day {day} of {hd}" if mgr else f"With {p['name']} — still not confirmed" if ho else f"With the store head — day {day} of {hd}"
    else:
        label = f"With {esc_names} — {p['name']}{' and ' + mgr if mgr else ''} did not confirm"
    if who == "escalate":
        note = f"Stays open until {esc_names} confirms it — {first} can no longer close it."
    elif ho:
        note = (f"{mgr} ({first}'s manager) is asked from {head_from}" if mgr else f"{first} is reminded every day") + f" · not confirmed by {fine_on} → it goes to Mr. Javeed — then it stays open until he confirms"
    else:
        note = f"Store head from {head_from} · not confirmed by {fine_on} → store manager + store head fined, goes to Mr. Javeed — then it stays open until he confirms"
    return {"stage_label": label, "note": note}


def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


async def can_record(t: dict, actor: dict) -> str:
    """'' · 'finish' (the ticket is open: the hand-over finishes it) · 'after' (it already waits for confirmation)."""
    from helpers.session_auth import actor_rank
    eid = str((actor or {}).get("employee_id") or "")
    lp = t.get("linked_pr") or {}
    if not eid or eid == str(t.get("created_by") or "") or t.get("setup_for_pr") or t.get("payment_correction") or (lp and lp.get("status") not in ("cancelled", "rejected")):
        return ""
    admin = actor_rank(actor) >= 1000
    if t.get("status") in OPEN:
        if admin or str(t.get("assigned_to") or "") == eid:
            return "finish"
        from routes.tickets import ticket_departments_for   # the same people as every other IT-side action: the team the ticket is routed to
        me = await db.users.find_one({"employee_id": eid}, {"_id": 0, "department": 1}) or {}
        routed = str(t.get("routed_to_department") or t.get("department") or "")
        return "finish" if bool(routed) and routed in ticket_departments_for(me.get("department") or "") else ""
    if t.get("status") == "pending_confirmation":
        return "after" if admin or eid == "007" or eid in (str(t.get("assigned_to") or ""), str(t.get("resolved_by") or "")) else ""
    return ""


async def handover_state(t: dict, actor: dict) -> Optional[dict]:
    """Attached to GET /tickets/{id}: the recorded hand-over and whether the viewer may record one."""
    when = await can_record(t, actor)
    h = handover(t)
    if not when and not h:
        return None
    return {"recorded": h or None, "can_record": bool(when), "when": when, "modes": list(MODES) if when == "finish" else ["receiver"] if when else [],
            "requester": {"employee_id": str(t.get("created_by") or ""), "name": t.get("created_by_name") or ""}}


@router.get("/people")
async def people(request: Request, q: str = ""):
    """Staff search for 'who received it' — name and employee ID only."""
    actor = _actor(request)
    if len(q.strip()) < 2:
        return {"people": []}
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    me = await db.users.find_one({"employee_id": str(actor["employee_id"])}, {"_id": 0, "is_test_account": 1}) or {}
    flt = {"is_active": {"$ne": False}, "is_test_account": True if me.get("is_test_account") else {"$ne": True}, "employee_id": {"$ne": str(actor["employee_id"])}, "$or": [{"name": rx}, {"employee_id": rx}]}
    return {"people": [u async for u in db.users.find(flt, {"_id": 0, "employee_id": 1, "name": 1}).sort("name", 1).limit(12)]}


class HandoverIn(BaseModel):
    to_id: Optional[str] = ""
    mode: str = "requester"
    photo: Optional[str] = ""
    note: Optional[str] = ""


async def _log(tid: str, action: str, eid: str, name: str, details: str, old: str = "", new: str = "") -> None:
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": action, "old_value": old, "new_value": new, "performed_by": eid,
                                         "performed_by_name": name, "details": details, "created_at": datetime.now(timezone.utc)})


@router.post("/{ticket_id}")
async def record(ticket_id: str, body: HandoverIn, request: Request):
    from routes.ticket_escalation import _ping, _summary, ticket_link
    actor = _actor(request)
    eid = str(actor["employee_id"])
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    when = await can_record(t, actor)
    if not when:
        if t.get("status") not in (*OPEN, "pending_confirmation"):
            raise HTTPException(status_code=400, detail=f"A hand-over cannot be recorded on a ticket in status '{t.get('status')}'")
        raise HTTPException(status_code=403, detail="Only the person handling this ticket (or an admin) can record the hand-over — never the person who asked")
    mode = (body.mode or "").strip().lower()
    if mode not in MODES:
        raise HTTPException(status_code=400, detail="Choose how the hand-over is confirmed")
    if when == "after" and mode == "requester":
        raise HTTPException(status_code=400, detail=f"{t.get('created_by_name') or 'The requester'} is already asked to confirm — name who received it instead")
    to_id = str(t.get("created_by") or "") if mode == "requester" else (body.to_id or "").strip()
    if not to_id:
        raise HTTPException(status_code=400, detail="Pick who received it")
    if to_id == eid:
        raise HTTPException(status_code=400, detail="You cannot record a hand-over to yourself")
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": [to_id, eid, str(t.get("created_by") or "")]}}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1, "is_test_account": 1})}
    to = users.get(to_id)
    if not to or to.get("is_active") is False:
        raise HTTPException(status_code=400, detail="The person who received it must be an active employee")
    if bool(to.get("is_test_account")) != bool((users.get(str(t.get("created_by") or "")) or {}).get("is_test_account")):
        raise HTTPException(status_code=400, detail="A test ticket can only be handed to a test account, and a real ticket only to a real person")
    files = {a.get("attachment_id"): a for a in t.get("attachments") or [] if a.get("attachment_id")}
    pic = files.get(str(body.photo or "")) if body.photo else None
    if body.photo and (not pic or not str(pic.get("content_type") or "").startswith("image/")):
        raise HTTPException(status_code=400, detail="The hand-over photo must be a picture attached to this ticket")
    if mode != "requester" and not pic:
        raise HTTPException(status_code=400, detail="Add a photo of the hand-over — it is the proof that the item was given")
    note = (body.note or "").strip()[:500]
    if when == "finish" and len(note) < 3:
        raise HTTPException(status_code=400, detail="Say what was handed over (e.g. Type-C charger)")
    name = (users.get(eid) or {}).get("name") or actor.get("name") or eid
    to_name = to.get("name") or to_id
    now = datetime.now(timezone.utc)
    h = {"to_id": to_id, "to_name": to_name, "mode": mode, "note": note, "by": eid, "by_name": name, "at": now.isoformat(), "when": when,
         "photo": {k: pic.get(k) for k in ("attachment_id", "filename", "content_type")} if pic else None}
    res = await db.tickets.update_one({"ticket_id": ticket_id, "status": t["status"]}, {"$set": {"item_handover": h, "updated_at": now}})
    if not res.matched_count:
        raise HTTPException(status_code=409, detail="This ticket changed a moment ago — open it again")
    text = f"Handed to {to_name}" + (f": {note}" if note else "")
    await _log(ticket_id, "item_handed_over", eid, name, f"{text}{' — photo attached' if pic else ''} · {MODE_TEXT[mode]}")
    t2 = {**t, "item_handover": h}
    if when == "finish":
        from routes.tickets import finish_ticket
        await finish_ticket(t2, eid, text, "item_handover", None, confirm=True)
    else:   # it already waited: the named receiver is asked now and the reminders start over
        await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"resolved_at": now, "confirm_nudges": [], "updated_at": now}})
        try:
            from routes.ticket_store_confirm import send_confirm_mail
            await send_confirm_mail(ticket_id, "first", by=eid, by_name=name)
        except Exception as e:  # noqa: BLE001
            logger.warning("[item-handover] confirmation e-mail failed: %s", e)
    told = []
    if to_id != str(t.get("created_by") or ""):
        lead = f"{name} recorded that you received {note or 'the item'} ({ticket_id} · {t.get('title') or ''}). Please open the ticket and confirm 'Yes, received' — or 'Not received'."
        told.append(await _ping(to_id, f"Please confirm you received it · {ticket_id}", lead, f"📦 Please confirm · {_summary(t2)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_handover_confirm", ticket_id))
    return {"success": True, "message": f"{_first(to_name)} is asked to confirm 'Received' — the ticket closes when they do", "item_handover": h, "ticket_status": "pending_confirmation", "notified": told}
