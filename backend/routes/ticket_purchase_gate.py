"""pt.650 — Supply Chain purchases on a ticket: the SCM head (Vibin) approves the purchase with one tap → the ticket goes to
Procurement. It lands with Mansoor first, the whole Procurement team is told and any of them can take it over; whoever has it fills in
the item and the price (→ purchase request), then the quotation and the PO. Nobody else sends an Inventory ticket to Procurement."""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/purchase-gate", tags=["Ticket purchase gate"])
SCM_APPROVER, PROC_FIRST, ON_BEHALF = "006", "019", ("007",)
SETTINGS = "helpdesk_engine_settings"   # {key: "purchase_gate", qa_approver_id, qa_owner_id, qa_team_ids} — stand-ins for QA test tickets only
OPEN = ("open", "approved", "assigned", "in_progress", "waiting_user", "escalated")
DONE = ("closed", "resolved", "rejected", "cancelled", "pending_confirmation", "ready_for_collection")


def scm_ticket(t: dict) -> bool:
    return str(t.get("category") or "").startswith("inventory_")


def gate(t: dict) -> dict:
    return t.get("purchase_gate") or {}


def pr_open(t: dict) -> bool:
    lp = t.get("linked_pr") or {}
    return bool(lp) and lp.get("status") not in ("cancelled", "rejected")


def owner_id(t: dict) -> str:
    return str((gate(t).get("owner") or {}).get("employee_id") or "")


def may_raise(t: dict, eid: str) -> bool:
    """The purchase request itself: only after the approval, only the person in Procurement who has the ticket."""
    return bool(gate(t).get("approved")) and not pr_open(t) and t.get("status") in (*OPEN, "pending_procurement") and bool(eid) and owner_id(t) == str(eid)


async def _person(eid: str) -> Optional[dict]:
    return await db.users.find_one({"employee_id": str(eid), "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "is_test_account": 1}) if eid else None


async def people(t: dict) -> dict:
    """{approvers, first, team} — the real people, or the QA stand-ins when a QA test account raised the ticket."""
    if ((await _person(t.get("created_by"))) or {}).get("is_test_account"):
        s = await db[SETTINGS].find_one({"key": "purchase_gate"}, {"_id": 0}) or {}
        return {"approvers": [str(s["qa_approver_id"])] if s.get("qa_approver_id") else [], "first": str(s.get("qa_owner_id") or ""), "team": [str(x) for x in s.get("qa_team_ids") or []]}
    from routes import procurement as proc, procurement_alerts as alerts
    team = [str(p["employee_id"]) for p in await alerts.procurement_team(await proc.get_settings())]
    if PROC_FIRST not in team and await _person(PROC_FIRST):   # owner (15/12/2026): it always goes to Mansoor first — whatever the Procurement list of the Settings says
        team.insert(0, PROC_FIRST)
    return {"approvers": [SCM_APPROVER, *ON_BEHALF], "first": PROC_FIRST if PROC_FIRST in team else "", "team": team}


async def can_approve(t: dict, eid: str, ppl: Optional[dict] = None) -> bool:
    if not eid or not scm_ticket(t) or t.get("status") not in OPEN or gate(t).get("approved") or pr_open(t) or str(t.get("created_by") or "") == str(eid):
        return False
    return str(eid) in (ppl or await people(t))["approvers"]


async def can_take_over(t: dict, eid: str, ppl: Optional[dict] = None) -> bool:
    if not eid or not gate(t).get("approved") or pr_open(t) or t.get("status") in DONE or owner_id(t) == str(eid):
        return False
    return str(eid) in (ppl or await people(t))["team"]


async def gate_state(t: dict, eid: str) -> Optional[dict]:
    """Attached to GET /tickets/{id} on Inventory tickets: what the viewer may do and who has it."""
    if not scm_ticket(t) or (not gate(t).get("approved") and t.get("status") not in OPEN):
        return None
    ppl = await people(t)
    first = await _person(ppl["approvers"][0]) if ppl["approvers"] else None
    return {"approved": gate(t).get("approved"), "owner": gate(t).get("owner"), "approver_name": (first or {}).get("name") or "",
            "can_approve": await can_approve(t, eid, ppl), "can_take_over": await can_take_over(t, eid, ppl), "can_raise": may_raise(t, eid), "pr_open": pr_open(t)}


def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


async def _load(ticket_id: str) -> dict:
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if not scm_ticket(t):
        raise HTTPException(status_code=400, detail="Only Inventory (Supply Chain) tickets are approved for purchase here")
    return t


async def _log(tid: str, action: str, eid: str, name: str, details: str, old: str = "", new: str = "") -> None:
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": action, "old_value": old, "new_value": new, "performed_by": eid,
                                         "performed_by_name": name, "details": details, "created_at": datetime.now(timezone.utc)})


class ApproveIn(BaseModel):
    note: Optional[str] = ""


@router.post("/{ticket_id}/approve")
async def approve_purchase(ticket_id: str, body: ApproveIn, request: Request):
    """One tap by the SCM head: the purchase is approved and the ticket is with Procurement."""
    from routes.ticket_escalation import _ping, _summary, ticket_link, tracker
    actor = _actor(request)
    eid = str(actor["employee_id"])
    t = await _load(ticket_id)
    ppl = await people(t)
    head = await _person(ppl["approvers"][0]) if ppl["approvers"] else None
    if gate(t).get("approved"):
        raise HTTPException(status_code=409, detail=f"{gate(t)['approved'].get('by_name') or 'Someone'} already approved this purchase — it is with Procurement")
    if pr_open(t):
        raise HTTPException(status_code=409, detail=f"This ticket is already with Procurement ({(t.get('linked_pr') or {}).get('number') or 'PR'})")
    if t.get("status") not in OPEN:
        raise HTTPException(status_code=400, detail=f"A ticket in status '{t.get('status')}' cannot be approved for purchase")
    if str(t.get("created_by") or "") == eid:
        raise HTTPException(status_code=403, detail="You cannot approve a purchase you asked for yourself")
    if eid not in ppl["approvers"]:
        raise HTTPException(status_code=403, detail=f"Only {(head or {}).get('name') or 'the Supply Chain head'} can approve a purchase for Supply Chain")
    me = await _person(eid) or {}
    name = me.get("name") or actor.get("name") or eid
    first = await _person(ppl["first"])
    now = datetime.now(timezone.utc)
    note = (body.note or "").strip()[:300]
    approved = {"by": eid, "by_name": name, "at": now.isoformat(), "note": note}
    owner = {"employee_id": first["employee_id"], "name": first.get("name") or first["employee_id"], "at": now.isoformat(), "how": "first"} if first else None
    sets = {"purchase_gate": {"approved": approved, "owner": owner, "before": {k: t.get(k) for k in ("status", "assigned_to", "assigned_to_name")}}, "status": "pending_procurement",
            "assigned_to": (owner or {}).get("employee_id"), "assigned_to_name": (owner or {}).get("name"), "assigned_at": now, "updated_at": now}
    res = await db.tickets.update_one({"ticket_id": ticket_id, "status": t["status"], "purchase_gate.approved.by": {"$exists": False}}, {"$set": sets})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="This ticket changed a moment ago — open it again")
    who = f"with {owner['name']} first — anyone in Procurement can take it over" if owner else "waiting for someone in Procurement to take it over"
    await _log(ticket_id, "purchase_approved", eid, name, f"Purchase approved by {name}" + (f" — “{note}”" if note else "") + f". Sent to Procurement ({who}).", t["status"], "pending_procurement")
    fresh = {**t, **sets}
    told = []
    for p in dict.fromkeys(ppl["team"]):
        if p == eid:
            continue
        msg = f"{name} approved the purchase on {ticket_id} ({t.get('title') or ''})." + (f" Note: {note}." if note else "") + (
            " It is with you — fill in the item and the price to raise the purchase request, then the quotation and the PO." if owner and p == owner["employee_id"]
            else f" It is with {owner['name']} — you can take it over on the ticket." if owner else " Nobody has it yet — take it over on the ticket to raise the purchase request.")
        told.append(await _ping(p, f"Purchase approved · {ticket_id}", msg, f"🛒 Purchase approved · {_summary(fresh)} | {msg} | Open: {ticket_link(ticket_id)}", "ticket_purchase_approved", ticket_id))
    if str(t.get("created_by") or "") not in ppl["team"]:
        try:
            await tracker(fresh, f"🛒 Purchase approved · {ticket_id}", f"{name} approved the purchase. It is with Procurement now ({who}) — you will be updated here at every step.", "ticket_procurement", whatsapp=True)
        except Exception as e:  # noqa: BLE001
            logger.warning("[purchase-gate] requester note failed: %s", e)
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"purchase_gate.told": told}})
    return {"success": True, "message": f"Purchase approved — the ticket is with Procurement ({who})", "purchase_gate": {**sets["purchase_gate"], "told": told}, "ticket_status": "pending_procurement"}


@router.post("/{ticket_id}/take-over")
async def take_over(ticket_id: str, request: Request):
    """Someone in Procurement takes the approved purchase over — they raise the purchase request, the quotation and the PO."""
    from routes.ticket_escalation import _ping, _summary, ticket_link
    actor = _actor(request)
    eid = str(actor["employee_id"])
    t = await _load(ticket_id)
    if not gate(t).get("approved"):
        raise HTTPException(status_code=400, detail="This purchase is not approved yet — it is not with Procurement")
    if pr_open(t):
        raise HTTPException(status_code=409, detail=f"The purchase request {(t.get('linked_pr') or {}).get('number') or ''} is already raised — hand it over on the request itself".replace("  ", " "))
    if t.get("status") in DONE:
        raise HTTPException(status_code=400, detail=f"A ticket in status '{t.get('status')}' cannot be taken over")
    if owner_id(t) == eid:
        raise HTTPException(status_code=409, detail="You already have this ticket")
    if eid not in (await people(t))["team"]:
        raise HTTPException(status_code=403, detail="Only the Procurement team can take this ticket over")
    me = await _person(eid) or {}
    name = me.get("name") or actor.get("name") or eid
    prev = gate(t).get("owner") or {}
    now = datetime.now(timezone.utc)
    owner = {"employee_id": eid, "name": name, "at": now.isoformat(), "how": "took_over", "from": prev.get("employee_id")}
    res = await db.tickets.update_one({"ticket_id": ticket_id, "purchase_gate.owner.employee_id": prev.get("employee_id")},
                                      {"$set": {"purchase_gate.owner": owner, "assigned_to": eid, "assigned_to_name": name, "assigned_at": now, "updated_at": now}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="Someone else took this ticket over a moment ago — open it again")
    await _log(ticket_id, "purchase_taken_over", eid, name, f"{name} took the purchase over in Procurement" + (f" from {prev.get('name')}" if prev.get("name") else ""), prev.get("name") or "", name)
    told = []
    if prev.get("employee_id"):
        msg = f"{name} took over the purchase on {ticket_id} ({t.get('title') or ''}) — nothing more for you to do on it."
        told.append(await _ping(str(prev["employee_id"]), f"Taken over · {ticket_id}", msg, f"🛒 Taken over · {_summary(t)} | {msg} | Open: {ticket_link(ticket_id)}", "ticket_purchase_taken_over", ticket_id))
    return {"success": True, "message": "It is with you now — fill in the item and the price to raise the purchase request", "owner": owner, "notified": told}
