"""pt.595 — "Ask for one more approval". pt.596 — IT picks ONE or SEVERAL people for this ticket (only one round per ticket); all are asked
at once and EVERYONE must approve before it goes back to IT; any one rejecting closes it as rejected. After the store head approves, the ticket lands with IT (Mr. Mansoor). When he feels the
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
    approver_ids: list = []
    approver_id: str = ""
    note: str


def approvers_of(ex: dict) -> list:
    """[{employee_id, name, state, at, by, by_name, reason}] — one-person asks from pt.595 included."""
    if ex.get("approvers"):
        return list(ex["approvers"])
    return [{"employee_id": str(ex.get("approver_id") or ""), "name": ex.get("approver_name") or "", "state": "waiting" if ex.get("state") == "waiting" else ex.get("state")}] if ex.get("approver_id") else []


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
    if not eid or t.get("status") not in ASKABLE or t.get("payment_correction") or t.get("extra_approvals"):   # pt.596 — one round per ticket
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
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "status": 1, "assigned_to": 1, "category": 1, "created_by": 1, "payment_correction": 1, "extra_approvals": 1})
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
    ids = list(dict.fromkeys(str(x or "").strip() for x in (body.approver_ids or [body.approver_id]) if str(x or "").strip()))
    if not ids:
        raise HTTPException(status_code=400, detail="Pick at least one person to approve")
    if len(ids) > 10:
        raise HTTPException(status_code=400, detail="Pick up to 10 people")
    eid, by = str(actor["employee_id"]), actor.get("name") or actor["employee_id"]
    if set(ids) & {eid, str(t.get("created_by") or "")}:
        raise HTTPException(status_code=400, detail="Pick someone else — not yourself or the person who raised it")
    found = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1})}
    missing = [x for x in ids if x not in found]
    if missing:
        raise HTTPException(status_code=404, detail=f"Not an active leader: {', '.join(missing)}")
    now = _now()
    people = [{"employee_id": x, "name": found[x].get("name") or x, "state": "waiting"} for x in ids]
    names = ", ".join(p["name"] for p in people)
    rec = {"state": "waiting", "approvers": people, "approver_id": ids[0], "approver_name": names, "requested_by": eid, "requested_by_name": by, "requested_at": now.isoformat(), "note": note[:400],
           "back_status": t["status"], "back_assigned_to": t.get("assigned_to"), "back_assigned_to_name": t.get("assigned_to_name")}
    res = await db.tickets.update_one({"ticket_id": ticket_id, "status": t["status"], "extra_approvals": {"$exists": False}},
                                      {"$set": {"status": "pending_approval", "pending_approval_by": ids[0], "pending_approval_by_name": people[0]["name"], "pending_approval_ids": ids,
                                                "extra_approval": rec, "approval_route": f"Extra approval asked by {by}", "updated_at": now}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="The ticket just changed — refresh and try again")
    every = " — everyone must approve" if len(ids) > 1 else ""
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "extra_approval_requested", "performed_by": eid, "performed_by_name": by,
                                         "details": f"Asked {names} for approval{every}: {rec['note']}", "created_at": now})
    others = (lambda me: f" (also asked: {', '.join(p['name'] for p in people if p['employee_id'] != me)} — everyone must approve)" if len(ids) > 1 else "")
    rows = []
    for p in people:
        lead = f"{by} ({t.get('routed_to_department') or 'IT'}) needs your approval too on '{t.get('title')}' from {t.get('store_name') or t.get('store_id') or 'HO'} — raised by {t.get('created_by_name')}. Why: {rec['note']}{others(p['employee_id'])}"
        rows += await notify_approver({**t, "status": "pending_approval", "pending_approval_by": p["employee_id"], "pending_approval_ids": ids}, p["employee_id"], lead=lead)
    try:
        from routes.ticket_escalation import tracker
        await tracker({**t, "status": "pending_approval"}, f"⏳ {ticket_id} needs more approval", f"{by} asked {names} to approve your request too — it continues as soon as {'they all approve' if len(ids) > 1 else 'they decide'}.", "ticket_extra_approval", whatsapp=False)
    except Exception:  # noqa: BLE001 — the ask itself is recorded
        pass
    return {"success": True, "message": f"Asked {names}{every} — the ticket waits, then comes back to {t.get('assigned_to_name') or 'IT'}", "notified": rows}


async def _close_request(tid: str, eid: str) -> None:
    await db.approval_requests.update_many({"kind": "ticket", "ref": tid, "employee_id": str(eid), "open": True}, {"$set": {"open": False, "closed_at": _now()}})


async def on_extra_decided(ticket: dict, actor_id: str, verb: str, reason: str = "") -> Optional[dict]:
    """Called by approve / reject: when the ticket waits for an extra approval, decide it here (None → the normal flow)."""
    ex = ticket.get("extra_approval") or {}
    if ex.get("state") != "waiting" or ticket.get("status") != "pending_approval":
        return None
    from routes.ticket_escalation import _ping, ticket_link, tracker
    from routes.ticket_store_flow import _can_override
    people = approvers_of(ex)
    waiting = [p for p in people if p.get("state") == "waiting"]
    me = next((p for p in waiting if p["employee_id"] == str(actor_id)), None)
    override = await _can_override(actor_id)
    if not me and not override:
        raise HTTPException(status_code=403, detail=f"Waiting for {', '.join(p['name'] for p in waiting) or ex.get('approver_name')} to {verb} this ticket")
    me = me or next((p for p in waiting if p["employee_id"] == str(ticket.get("pending_approval_by") or "")), None) or (waiting[0] if waiting else {"employee_id": "", "name": ex.get("approver_name")})
    u = await db.users.find_one({"employee_id": str(actor_id)}, {"_id": 0, "name": 1}) or {}
    name, now = u.get("name") or actor_id, _now()
    obo = f" on behalf of {me['name']}" if str(actor_id) != me["employee_id"] else ""
    state = "approved" if verb == "approve" else "rejected"
    if ex.get("approvers"):   # atomic per approver — two people approving at the same moment never overwrite each other
        mark = {f"extra_approval.approvers.$.{k}": v for k, v in {"state": state, "at": now.isoformat(), "by": str(actor_id), "by_name": name + obo, "reason": reason[:400]}.items()}
        r = await db.tickets.update_one({"ticket_id": ticket["ticket_id"], "status": "pending_approval", "extra_approval.approvers": {"$elemMatch": {"employee_id": me["employee_id"], "state": "waiting"}}},
                                        {"$set": mark, "$pull": {"pending_approval_ids": me["employee_id"]}})
        if not r.modified_count:
            raise HTTPException(status_code=409, detail="This approval was already recorded — refresh the ticket")
        people = ((await db.tickets.find_one({"ticket_id": ticket["ticket_id"]}, {"_id": 0, "extra_approval": 1}) or {}).get("extra_approval") or {}).get("approvers") or people
    else:
        for p in people:
            if p["employee_id"] == me["employee_id"]:
                p.update(state=state, at=now.isoformat(), by=str(actor_id), by_name=name + obo, reason=reason[:400])
    await _close_request(ticket["ticket_id"], me["employee_id"])
    left = [p for p in people if p.get("state") == "waiting"]
    if verb == "approve" and left:   # pt.596 — everyone must approve: wait for the rest
        tid = ticket["ticket_id"]
        await db.tickets.update_one({"ticket_id": tid}, {"$set": {"pending_approval_by": left[0]["employee_id"], "pending_approval_by_name": left[0]["name"], "updated_at": now}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "extra_approval_partial", "performed_by": str(actor_id), "performed_by_name": name,
                                             "details": f"Approved by {name}{obo} — still waiting for {', '.join(p['name'] for p in left)}", "created_at": now})
        if ex.get("requested_by"):
            await _ping(ex["requested_by"], f"✅ 1 approval in · {tid}", f"{name}{obo} approved '{ticket.get('title')}' — still waiting for {', '.join(p['name'] for p in left)}.", "", "ticket_extra_partial", tid, whatsapp=False)
        return {"success": True, "message": f"Approved — still waiting for {', '.join(p['name'] for p in left)}", "extra": True, "waiting_for": [p["employee_id"] for p in left]}
    for p in left:   # rejected → the others no longer need to decide
        await _close_request(ticket["ticket_id"], p["employee_id"])
    done = {**ex, "approvers": people, "state": "approved" if verb == "approve" else "rejected", "decided_by": str(actor_id), "decided_by_name": name + obo, "decided_at": now.isoformat(), "reason": reason[:400]}
    tid = ticket["ticket_id"]
    if verb == "approve":
        back = ex.get("back_status") or "assigned"
        r = await db.tickets.update_one({"ticket_id": tid, "status": "pending_approval"}, {"$set": {"status": back, "pending_approval_by": None, "pending_approval_by_name": None, "pending_approval_ids": None, "extra_approval": None, "updated_at": now},
                                                                                       "$push": {"extra_approvals": done}, "$unset": {"approval_route": ""}})
        if not r.modified_count:
            return {"success": True, "message": f"Approved — back with {ex.get('back_assigned_to_name') or 'IT'}", "extra": True}
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "extra_approval_approved", "performed_by": str(actor_id), "performed_by_name": name,
                                             "details": f"Extra approval complete — last one by {name}{obo} — back with {ex.get('back_assigned_to_name') or 'IT'}", "created_at": now})
        if ex.get("requested_by"):
            await _ping(ex["requested_by"], f"✅ Approved · {tid}", f"{name}{obo} approved '{ticket.get('title')}' — it is back with you, carry on.", f"✅ {tid} approved by {name} — it is back with you. Open: {ticket_link(tid)}", "ticket_extra_approved", tid)
        await tracker({**ticket, "status": back}, f"✅ {tid} approved by {name}", f"{name} approved your request too — {ex.get('back_assigned_to_name') or 'IT'} carries on.", "ticket_approved", whatsapp=False)
        return {"success": True, "message": f"Approved — back with {ex.get('back_assigned_to_name') or 'IT'}", "extra": True}
    await db.tickets.update_one({"ticket_id": tid, "status": "pending_approval"}, {"$set": {"status": "rejected", "approved_by": str(actor_id), "approved_by_name": name, "approved_at": now, "resolution_notes": reason, "closed_at": now,
                                                     "pending_approval_by": None, "pending_approval_by_name": None, "pending_approval_ids": None, "extra_approval": None, "updated_at": now},
                                                     "$push": {"extra_approvals": done}, "$unset": {"approval_route": ""}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "rejected", "old_value": "pending_approval", "new_value": "rejected", "performed_by": str(actor_id),
                                         "performed_by_name": name, "details": f"Extra approval refused by {name}{obo}: {reason}", "created_at": now})
    if ex.get("requested_by"):
        await _ping(ex["requested_by"], f"❌ Not approved · {tid}", f"{name}{obo} did not approve '{ticket.get('title')}': {reason}", "", "ticket_extra_rejected", tid, whatsapp=False)
    await tracker({**ticket, "status": "rejected"}, f"❌ {tid} rejected by {name}", f"Your request '{ticket.get('title')}' was not approved by {name}" + (f": {reason}" if reason else "."), "ticket_rejected", whatsapp=True)
    return {"success": True, "message": "Ticket rejected", "extra": True}
