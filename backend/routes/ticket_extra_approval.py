"""pt.595 — "Ask for one more approval". After the store head approves, the ticket lands with IT (Mr. Mansoor). When he feels the
store head's approval is not enough (a new laptop, a costly repair …) he asks any leader — a cluster head such as Sameer, the
COO, a department head such as Tharique, Mr. Javeed — to approve too. The ticket waits for that person (app, portal, WhatsApp);
approved → it comes straight back to the same IT person in the same state; rejected → the ticket is closed as rejected and the
store is told why. Every ask and decision is in the ticket's activity and timeline."""
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

router = APIRouter(prefix="/api/tickets", tags=["Ticket extra approval"])
ASKABLE = ("approved", "assigned", "in_progress", "waiting_user", "escalated")
LEADER_ROLES = {"director", "cluster_director", "zonal_director", "coo", "md", "chairman", "hod", "manager", "store_manager", "cluster_head", "operations_head", "superadmin"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ExtraIn(BaseModel):
    approver_id: str
    note: str


async def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    a = dict(current_actor(request) or {})
    if not a.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return a


async def can_ask_extra(t: dict, actor: dict) -> bool:
    """The IT person on the ticket, the category's routing people (Level 1–3), the IT head, admins and 007."""
    from helpers.session_auth import actor_rank
    from routes.ticket_setup import is_it_head
    eid = str(actor.get("employee_id") or "")
    if not eid or t.get("status") not in ASKABLE or t.get("payment_correction"):
        return False
    if actor_rank(actor) >= 1000 or actor.get("is_admin") or eid == "007" or eid == str(t.get("assigned_to") or ""):
        return True
    routing = await db.ticket_routing_settings.find_one({"category": t.get("category")}, {"_id": 0}) or {}
    if eid in {str((routing.get(f"level_{n}") or {}).get("employee_id") or "") for n in (1, 2, 3)}:
        return True
    return await is_it_head(eid)


async def leaders(exclude: set) -> list:
    """Any leader: directors, cluster heads, COO / MD, department heads, store heads / managers and anyone who has a team."""
    managers = set(await db.users.distinct("manager_id", {"is_active": {"$ne": False}}))
    heads = {str(x) for b in await db.branches.find({}, {"_id": 0, "manager_id": 1, "director_id": 1}).to_list(200) for x in (b.get("manager_id"), b.get("director_id")) if x}
    q = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True},
         "$or": [{"role": {"$in": list(LEADER_ROLES)}}, {"employee_id": {"$in": [str(m) for m in managers | heads if m]}}]}
    rows = [{"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "designation": u.get("designation") or "", "branch": u.get("branch_id") or ""}
            async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1})]
    return sorted((r for r in rows if r["employee_id"] not in exclude), key=lambda r: r["name"])


@router.get("/{ticket_id}/extra-approval/leaders")
async def extra_leaders(ticket_id: str, request: Request):
    actor = await _actor(request)
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "status": 1, "assigned_to": 1, "category": 1, "created_by": 1, "payment_correction": 1})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if not await can_ask_extra(t, actor):
        raise HTTPException(status_code=403, detail="Only the IT person on the ticket, the IT head, admins and Mr. Javeed can ask for another approval")
    return {"leaders": await leaders({str(actor["employee_id"]), str(t.get("created_by") or "")})}


@router.post("/{ticket_id}/extra-approval")
async def ask_extra(ticket_id: str, body: ExtraIn, request: Request):
    from routes.ticket_escalation import notify_approver
    actor = await _actor(request)
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0, "setup_checklist": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if not await can_ask_extra(t, actor):
        raise HTTPException(status_code=403, detail="Only the IT person on the ticket, the IT head, admins and Mr. Javeed can ask for another approval while the ticket is with IT")
    note = (body.note or "").strip()
    if len(note) < 5:
        raise HTTPException(status_code=400, detail="Say why one more approval is needed (a few words)")
    aid = str(body.approver_id or "").strip()
    eid, by = str(actor["employee_id"]), actor.get("name") or actor["employee_id"]
    if aid in (eid, str(t.get("created_by") or "")):
        raise HTTPException(status_code=400, detail="Pick someone else — not yourself or the person who raised it")
    who = await db.users.find_one({"employee_id": aid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "is_test_account": 1})
    if not who:
        raise HTTPException(status_code=404, detail="Pick an active leader")
    now = _now()
    rec = {"state": "waiting", "approver_id": aid, "approver_name": who.get("name") or aid, "requested_by": eid, "requested_by_name": by, "requested_at": now.isoformat(), "note": note[:400],
           "back_status": t["status"], "back_assigned_to": t.get("assigned_to"), "back_assigned_to_name": t.get("assigned_to_name")}
    res = await db.tickets.update_one({"ticket_id": ticket_id, "status": t["status"]}, {"$set": {"status": "pending_approval", "pending_approval_by": aid, "pending_approval_by_name": rec["approver_name"],
                                                                                              "extra_approval": rec, "approval_route": f"Extra approval asked by {by}", "updated_at": now}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="The ticket just changed — refresh and try again")
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "extra_approval_requested", "performed_by": eid, "performed_by_name": by,
                                         "details": f"Asked {rec['approver_name']} for one more approval: {rec['note']}", "created_at": now})
    lead = f"{by} ({t.get('routed_to_department') or 'IT'}) needs your approval too on '{t.get('title')}' from {t.get('store_name') or t.get('store_id') or 'HO'} — raised by {t.get('created_by_name')}. Why: {rec['note']}"
    rows = await notify_approver({**t, "status": "pending_approval", "pending_approval_by": aid}, aid, lead=lead)
    try:
        from routes.ticket_escalation import tracker
        await tracker({**t, "status": "pending_approval"}, f"⏳ {ticket_id} needs one more approval", f"{by} asked {rec['approver_name']} to approve your request too — it continues as soon as they decide.", "ticket_extra_approval", whatsapp=False)
    except Exception:  # noqa: BLE001 — the ask itself is recorded
        pass
    return {"success": True, "message": f"Asked {rec['approver_name']} — the ticket waits for their approval, then comes back to {t.get('assigned_to_name') or 'IT'}", "notified": rows}


async def on_extra_decided(ticket: dict, actor_id: str, verb: str, reason: str = "") -> Optional[dict]:
    """Called by approve / reject: when the ticket waits for an extra approval, decide it here (None → the normal flow)."""
    ex = ticket.get("extra_approval") or {}
    if ex.get("state") != "waiting" or ticket.get("status") != "pending_approval":
        return None
    from routes.ticket_escalation import _ping, ticket_link, tracker
    from routes.ticket_store_flow import _can_override
    override = await _can_override(actor_id)
    if str(actor_id) != str(ex.get("approver_id")) and not override:
        raise HTTPException(status_code=403, detail=f"Waiting for {ex.get('approver_name')} to {verb} this ticket")
    u = await db.users.find_one({"employee_id": str(actor_id)}, {"_id": 0, "name": 1}) or {}
    name, now = u.get("name") or actor_id, _now()
    obo = f" on behalf of {ex.get('approver_name')}" if str(actor_id) != str(ex.get("approver_id")) else ""
    done = {**ex, "state": "approved" if verb == "approve" else "rejected", "decided_by": str(actor_id), "decided_by_name": name + obo, "decided_at": now.isoformat(), "reason": reason[:400]}
    tid = ticket["ticket_id"]
    if verb == "approve":
        back = ex.get("back_status") or "assigned"
        await db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": back, "pending_approval_by": None, "pending_approval_by_name": None, "extra_approval": None, "updated_at": now},
                                                         "$push": {"extra_approvals": done}, "$unset": {"approval_route": ""}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "extra_approval_approved", "performed_by": str(actor_id), "performed_by_name": name,
                                             "details": f"Extra approval given by {name}{obo} — back with {ex.get('back_assigned_to_name') or 'IT'}", "created_at": now})
        if ex.get("requested_by"):
            await _ping(ex["requested_by"], f"✅ Approved · {tid}", f"{name}{obo} approved '{ticket.get('title')}' — it is back with you, carry on.", f"✅ {tid} approved by {name} — it is back with you. Open: {ticket_link(tid)}", "ticket_extra_approved", tid)
        await tracker({**ticket, "status": back}, f"✅ {tid} approved by {name}", f"{name} approved your request too — {ex.get('back_assigned_to_name') or 'IT'} carries on.", "ticket_approved", whatsapp=False)
        return {"success": True, "message": f"Approved — back with {ex.get('back_assigned_to_name') or 'IT'}", "extra": True}
    await db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "rejected", "approved_by": str(actor_id), "approved_by_name": name, "approved_at": now, "resolution_notes": reason, "closed_at": now,
                                                     "pending_approval_by": None, "pending_approval_by_name": None, "extra_approval": None, "updated_at": now},
                                                     "$push": {"extra_approvals": done}, "$unset": {"approval_route": ""}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "rejected", "old_value": "pending_approval", "new_value": "rejected", "performed_by": str(actor_id),
                                         "performed_by_name": name, "details": f"Extra approval refused by {name}{obo}: {reason}", "created_at": now})
    if ex.get("requested_by"):
        await _ping(ex["requested_by"], f"❌ Not approved · {tid}", f"{name}{obo} did not approve '{ticket.get('title')}': {reason}", "", "ticket_extra_rejected", tid, whatsapp=False)
    await tracker({**ticket, "status": "rejected"}, f"❌ {tid} rejected by {name}", f"Your request '{ticket.get('title')}' was not approved by {name}" + (f": {reason}" if reason else "."), "ticket_rejected", whatsapp=True)
    return {"success": True, "message": "Ticket rejected", "extra": True}
