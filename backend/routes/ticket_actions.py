"""pt.326 — Helpdesk ticket actions: one-tap quick replies for the IT assignee · store reopen within the reopen window
(trail kept, clocks restart, Level 1 + Level 2 pinged) · follow-up ticket linked to the old one once the window has closed."""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import EMERGENCY_HOURS, UAE, _dt, _ping, _summary, engine_settings, ticket_link

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tickets", tags=["Tickets"])
REOPENABLE = ["resolved", "closed"]          # pending_confirmation keeps its own "Not fixed" button
OPEN_FOR_REPLY = ["open", "approved", "assigned", "in_progress", "waiting_user", "escalated"]
SENIOR = {"superadmin", "coo", "md", "chairman"}


class QuickReplyIn(BaseModel):
    key: str
    note: Optional[str] = None


class ReopenIn(BaseModel):
    reason: Optional[str] = ""


class FollowUpIn(BaseModel):
    reason: str
    emergency: Optional[bool] = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ddmm(v) -> str:
    d = _dt(v)
    return (d + UAE).strftime("%d/%m/%Y %H:%M") if d else ""


async def reopen_allowed(ticket: dict, eid: str, user: Optional[dict]) -> bool:
    """Requester, the store's manager/director (branch record or own branch), or senior management / admins."""
    if not eid:
        return False
    if eid in (str(ticket.get("created_by") or ""), str((ticket.get("item_handover") or {}).get("to_id") or "")):   # pt.650 — + the person the item was handed to ('not received')
        return True
    user = user or {}
    role = (user.get("role") or "").lower()
    if user.get("is_admin") or role in SENIOR:
        return True
    store = str(ticket.get("store_id") or "").upper()
    branch = await db.branches.find_one({"branch_id": store}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    if eid in (str(branch.get("manager_id") or ""), str(branch.get("director_id") or "")):
        return True
    mine = {str(user.get("branch_id") or "").upper()} | {str(b).upper() for b in (user.get("assigned_branches") or [])}
    return role in ("manager", "director", "cluster_director", "zonal_director") and store in mine


def reopen_window(ticket: dict, s: dict) -> dict:
    closed_at = _dt(ticket.get("closed_at")) or _dt(ticket.get("resolved_at"))
    until = closed_at + timedelta(days=int(s["reopen_days"])) if closed_at else None
    return {"days": int(s["reopen_days"]), "until": until.isoformat() if until else None, "until_ddmm": _ddmm(until) if until else "", "open": bool(until and _now() < until)}


async def reopen_state(ticket: dict, eid: str) -> dict:
    """Attached to GET /tickets/{id} so the app knows which button to show."""
    if ticket.get("status") not in REOPENABLE:
        return {"allowed": False, "window_open": False, "follow_up_allowed": False}
    s = await engine_settings()
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "role": 1, "is_admin": 1, "branch_id": 1, "assigned_branches": 1})
    allowed = await reopen_allowed(ticket, eid, user)
    win = reopen_window(ticket, s)
    return {"allowed": allowed, "window_open": win["open"], "until_ddmm": win["until_ddmm"], "days": win["days"], "follow_up_allowed": allowed and not win["open"]}


async def do_reopen(ticket_id: str, eid: str, reason: str) -> dict:
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if ticket.get("status") not in REOPENABLE:
        raise HTTPException(status_code=400, detail="Only resolved or closed tickets can be reopened")
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "role": 1, "is_admin": 1, "branch_id": 1, "assigned_branches": 1})
    if not await reopen_allowed(ticket, eid, user):
        raise HTTPException(status_code=403, detail="Only the requester or the store's manager / director can reopen this ticket")
    s = await engine_settings()
    win = reopen_window(ticket, s)
    if not win["open"]:
        raise HTTPException(status_code=400, detail=f"The {win['days']}-day reopen window closed on {win['until_ddmm']} — raise a follow-up ticket instead")
    reason = (reason or "").strip()[:300] or "Issue came back"
    now = _now()
    assignee = ticket.get("assigned_to")
    new_status = "in_progress" if assignee else "approved"
    by_name = (user or {}).get("name") or eid
    set_fields = {"status": new_status, "store_confirmed": False, "resolved_at": None, "closed_at": None, "resolution_notes": None, "updated_at": now,
                  "reopened_at": now, "reopened_by": eid, "reopened_by_name": by_name, "reopen_count": int(ticket.get("reopen_count") or 0) + 1,
                  "escalation_level": 1, "reply_nudges": [], "first_assigned_at": ticket.get("first_assigned_at") or ticket.get("assigned_at")}
    if assignee:
        set_fields["assigned_at"] = now           # escalation + nudge clocks restart
    if ticket.get("emergency"):
        set_fields["emergency_due"] = (now + timedelta(hours=EMERGENCY_HOURS)).isoformat()
    hist = {"at": now.isoformat(), "by": eid, "by_name": by_name, "reason": reason, "from_status": ticket.get("status"),
            "escalation_level_before": int(ticket.get("escalation_level") or 1), "nudges_before": len(ticket.get("reply_nudges") or []), "resolved_at_before": _dt(ticket.get("resolved_at")).isoformat() if _dt(ticket.get("resolved_at")) else None}
    push = {"reopen_history": hist}
    back = {"by": eid, "by_name": by_name, "at": now.isoformat(), "reason": reason}
    done = (ticket.get("payment_correction") or {}).get("corrected")
    if done:   # pt.650 — a payment-mode correction reopened after it closed: "Corrected in JewelStep" is open again and the try is kept
        set_fields["payment_correction.corrected"] = None
        push["payment_correction.attempts"] = {**done, "not_fixed": back}
    if ticket.get("item_handover"):   # pt.650 — 'not received': the hand-over record moves to the history, IT records it again
        set_fields["item_handover"] = None
        push["item_handover_history"] = {**ticket["item_handover"], "not_received": back}
    if assignee:
        push["escalation_history"] = {"level": 1, "employee_id": assignee, "employee_name": ticket.get("assigned_to_name"), "assigned_at": now.isoformat(), "reason": f"Reopened by {by_name} — clock restarted"}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": set_fields, "$push": push})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "reopened", "old_value": ticket.get("status"), "new_value": new_status, "performed_by": eid, "performed_by_name": by_name,
                                         "details": f"Ticket reopened (#{set_fields['reopen_count']}): {reason}", "created_at": now})
    t = {**ticket, **set_fields}
    lead = f"{by_name} reopened {ticket_id} — {reason}. {ticket.get('title')}."
    notified = []
    if assignee:
        notified.append(await _ping(str(assignee), f"🔁 Ticket reopened · {ticket_id}", lead, f"🔁 Ticket reopened · {_summary(t)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_reopened", ticket_id))
    routing = await db.ticket_routing_settings.find_one({"category": ticket.get("category")}, {"_id": 0, "level_2": 1}) or {}
    l2 = str((routing.get("level_2") or {}).get("employee_id") or "")
    if l2 and l2 not in (str(assignee or ""), eid):
        notified.append(await _ping(l2, f"🔁 Ticket reopened · {ticket_id}", lead, f"🔁 FYI reopened · {_summary(t)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_reopened_cc", ticket_id))
    if str(ticket.get("created_by") or "") != eid:
        notified.append(await _ping(str(ticket.get("created_by")), f"Ticket reopened · {ticket_id}", lead, "", "ticket_reopened_cc", ticket_id, whatsapp=False))
    from routes.ticket_jobs import check_reopen_trend
    trend = await check_reopen_trend({**ticket, **set_fields}, "reopen", eid)
    return {"success": True, "message": f"Ticket reopened — {ticket.get('assigned_to_name') or 'IT'} and Level 2 have been informed", "status": new_status, "reopen_count": set_fields["reopen_count"], "notified": notified, "trend_alert": trend}


@router.post("/{ticket_id}/quick-reply")
async def quick_reply(ticket_id: str, body: QuickReplyIn, request: Request):
    """One-tap reply by the IT side: posts the comment, applies the configured action (In Progress / Waiting on store / Resolve), tells the requester."""
    from routes.tickets import _it_side
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    actor = await _it_side(ticket, request)
    if ticket.get("status") not in OPEN_FOR_REPLY:
        raise HTTPException(status_code=400, detail=f"Quick replies are for open tickets (this one is '{ticket.get('status')}')")
    s = await engine_settings()
    qr = next((q for q in s["quick_replies"] if q["key"] == body.key), None)
    if not qr:
        raise HTTPException(status_code=404, detail="Unknown quick reply")
    return await apply_quick_reply(ticket, actor, qr, body.note or "")


async def apply_quick_reply(ticket: dict, actor: dict, qr: dict, note: str = "") -> dict:
    """The quick reply itself — also behind the 'Checking now' button of the handler's e-mail (pt.627)."""
    from routes.tickets import resolve_ticket
    ticket_id = ticket["ticket_id"]
    eid, name = str(actor.get("employee_id") or ""), actor.get("name") or ""
    now = _now()
    text = qr["label"] + (f" — {note.strip()[:300]}" if note and note.strip() else "")
    await db.ticket_comments.insert_one({"comment_id": f"CMT-{str(uuid.uuid4())[:8]}", "ticket_id": ticket_id, "comment": text, "comment_type": "quick_reply", "created_by": eid, "created_by_name": name,
                                         "created_by_role": actor.get("role") or "", "is_internal": False, "attachments": [], "created_at": now})
    result = {"success": True, "reply": qr["label"], "status": ticket.get("status")}
    if qr["status"] == "resolve":
        res = await resolve_ticket(ticket_id, resolved_by=eid, resolution_notes=text, root_cause="")
        after = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "status": 1}) or {}
        result["status"] = after.get("status") or "resolved"
        result["message"] = res.get("message") or "Resolved — the store has been asked to confirm"
    else:
        set_fields = {"updated_at": now}
        if not ticket.get("first_response_at"):
            set_fields["first_response_at"] = now
        if qr["status"] in ("in_progress", "waiting_user") and ticket.get("status") != "escalated":
            set_fields["status"] = qr["status"]
            result["status"] = qr["status"]
        if qr["status"] == "in_progress" and not ticket.get("started_at"):  # pt.536 — "Checking now" counts as Start Work
            set_fields["started_at"], set_fields["started_by"] = now, eid
        await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": set_fields})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "quick_reply", "old_value": ticket.get("status"), "new_value": result["status"], "performed_by": eid, "performed_by_name": name,
                                             "details": f"Quick reply: {text}", "created_at": now})
        req = str(ticket.get("created_by") or "")
        if req and req != eid:
            lead = f"{name}: “{text}” on {ticket_id} — {ticket.get('title')}."
            await _ping(req, f"IT replied · {ticket_id}", lead, f"💬 {lead} | Open: {ticket_link(ticket_id)}", "ticket_quick_reply", ticket_id, whatsapp=(qr["status"] == "waiting_user"))
        result["message"] = f"“{qr['label']}” posted" + (f" · status → {result['status'].replace('_', ' ')}" if result["status"] != ticket.get("status") else "")
    return result


@router.post("/{ticket_id}/follow-up")
async def follow_up_ticket(ticket_id: str, body: FollowUpIn, request: Request):
    """Window closed? Raise a new ticket linked to the old one (same category / type / store), the old one records the follow-up."""
    from helpers.session_auth import current_actor
    from routes.tickets import TicketCreate, create_ticket
    actor = dict(current_actor(request) or {})
    eid = str(actor.get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if ticket.get("status") not in REOPENABLE:
        raise HTTPException(status_code=400, detail="Follow-ups are for resolved or closed tickets")
    user = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "role": 1, "is_admin": 1, "branch_id": 1, "assigned_branches": 1})
    if not await reopen_allowed(ticket, eid, user):
        raise HTTPException(status_code=403, detail="Only the requester or the store's manager / director can raise a follow-up")
    win = reopen_window(ticket, await engine_settings())
    if win["open"]:
        raise HTTPException(status_code=400, detail=f"The reopen window is still open until {win['until_ddmm']} — reopen this ticket instead of raising a follow-up")
    reason = (body.reason or "").strip()
    if len(reason) < 5:
        raise HTTPException(status_code=400, detail="Please describe what came back (at least 5 characters)")
    resolved = _ddmm(ticket.get("closed_at") or ticket.get("resolved_at"))
    payload = TicketCreate(title=f"Follow-up: {ticket.get('title') or ticket_id}"[:120], description=f"Follow-up of {ticket_id} (resolved {resolved}). {reason}", category=ticket.get("category"),
                           type_code=ticket.get("type_code"), store_id=ticket.get("store_id"), device_name=ticket.get("device_name"), emergency=bool(body.emergency))
    created = await create_ticket(payload, created_by=eid)
    new_t = created["ticket"]
    now = _now()
    await db.tickets.update_one({"ticket_id": new_t["ticket_id"]}, {"$set": {"follow_up_of": ticket_id}})
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$push": {"follow_ups": {"ticket_id": new_t["ticket_id"], "at": now.isoformat(), "by": eid, "by_name": (user or {}).get("name") or eid}}, "$set": {"updated_at": now}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "follow_up_raised", "performed_by": eid, "performed_by_name": (user or {}).get("name") or eid,
                                         "details": f"Follow-up ticket {new_t['ticket_id']} raised: {reason[:120]}", "created_at": now})
    new_t["follow_up_of"] = ticket_id
    from routes.ticket_jobs import check_reopen_trend
    trend = await check_reopen_trend(ticket, "follow-up", eid)
    return {**created, "message": f"Follow-up ticket {new_t['ticket_id']} raised and linked to {ticket_id}", "trend_alert": trend}
