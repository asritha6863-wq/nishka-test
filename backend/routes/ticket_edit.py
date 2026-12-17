"""pt.588 — Edit a ticket after it is raised (owner, 24/11/2026).
- The raiser: title + description until the ticket is closed; the type (any department) only until it is approved or picked up —
  then the route is planned again (new approver / assignee are told, old approve links stop working).
- The approver / the IT (department) people handling it / SuperAdmin · 007: the type, only inside the ticket's own department, with a reason —
  the raiser is told what changed and why. Payment-mode and KYC tickets have their own forms and keep their type."""
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

router = APIRouter(prefix="/api", tags=["ticket-edit"])

DONE = ("resolved", "closed", "rejected", "cancelled")
OWN_FORM = {"ITH017", "ITH019"}
PLAN_KEYS = ("title", "description", "category", "type_code", "type_name", "priority", "status", "routed_to_department", "department", "device_name",
             "for_employee", "device_kind", "device_kinds", "device_kind_label", "sim_details", "hardware_decision", "mistake", "pending_approval_by",
             "pending_approval_by_name", "approval_route", "assigned_to", "assigned_to_name", "assigned_by", "assigned_at", "type_route", "escalation_level",
             "escalation_history", "sla_response_due", "sla_resolution_due", "emergency", "emergency_due", "tags", "kind", "support_group")


def _fresh(t: dict) -> bool:
    """Nobody approved it and IT has not picked it up yet."""
    steps = (t.get("store_flow") or {}).get("steps") or []
    return (t.get("status") in ("pending_approval", "open", "assigned") and not t.get("approved_by") and not t.get("first_response_at")
            and not any(s.get("state") == "approved" for s in steps))


async def _handler(t: dict, me: str) -> bool:
    if me in (str(t.get("pending_approval_by") or ""), str(t.get("assigned_to") or "")):
        return True
    r = await db.ticket_routing_settings.find_one({"category": t.get("category")}, {"_id": 0}) or {}
    from routes.ticket_type_route import level_1_ids   # pt.639 — every Level 1 person of the department, not only the first
    return me in {str((r.get(k) or {}).get("employee_id") or "") for k in ("level_1", "level_2", "level_3")} | level_1_ids(r)


async def edit_rights(t: dict, actor: dict) -> dict:
    from routes.ticket_delete import can_delete
    me = str((actor or {}).get("employee_id") or "")
    out = {"text": False, "type": None}
    if not me or t.get("status") in DONE:
        return out
    own_form = t.get("type_code") in OWN_FORM
    if str(t.get("created_by") or "") == me:
        out["text"] = True
        if _fresh(t) and not own_form:
            out["type"] = "any"
    if out["type"] is None and not own_form and (can_delete(actor) or await _handler(t, me)):
        out["type"] = "same_category"
    return out


class EditIn(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    type_code: Optional[str] = None
    device_kinds: Optional[List[str]] = None
    reason: Optional[str] = None


def _kinds(t: dict) -> list:
    return list(t.get("device_kinds") or ([t["device_kind"]] if t.get("device_kind") else []))


async def _type_info(cat: str, code: str) -> tuple:
    from routes.tickets import get_categories_from_db
    cats = await get_categories_from_db()
    c = cats.get(cat)
    if not c:
        raise HTTPException(status_code=400, detail="Pick a valid department")
    ti = next((x for x in c.get("types") or [] if x.get("code") == code and x.get("is_active", True) is not False), None)
    if not ti:
        raise HTTPException(status_code=400, detail=f"Pick a request type of {c.get('name') or cat}")
    return c, ti


def _type_fields(t: dict, code: str, ti: dict, kinds_in: Optional[list]) -> dict:
    """Approver / IT change inside the department: only the type (+ the device items) — the route stays."""
    from routes.tickets import DEVICE_TYPE_CODES, SOFTWARE_REQUEST_CODE, HARDWARE_DECISIONS, device_kinds_label, type_flags
    upd = {"type_code": code, "type_name": ti["name"], "mistake": type_flags(ti)["mistake"]}
    if code in DEVICE_TYPE_CODES:
        kinds = ["software"] if code == SOFTWARE_REQUEST_CODE else (kinds_in or [k for k in _kinds(t) if k != "software"])
        if not kinds:
            raise HTTPException(status_code=400, detail="Pick the device type — laptop, mobile, SIM card, tablet, printer, POS or other")
        upd.update(device_kind=next((k for k in kinds if k != "sim"), "sim"), device_kinds=kinds, device_kind_label=device_kinds_label(kinds))
        if not t.get("device_name"):
            upd["device_name"] = device_kinds_label(kinds)
        if not t.get("hardware_decision"):
            note = "New software request — buy the licence / subscription by default" if kinds == ["software"] else "New device request — buy by default (IT may change to Reuse spare)"
            upd["hardware_decision"] = {"decision": "buy", "label": HARDWARE_DECISIONS["buy"], "note": note, "by": "system", "by_name": "Nishka One", "at": datetime.now(timezone.utc)}
    elif _kinds(t):
        upd.update(device_kind=None, device_kinds=None, device_kind_label=None)
        if (t.get("hardware_decision") or {}).get("by") == "system":
            upd["hardware_decision"] = None
    return upd


async def _tell(eid: str, title: str, lead: str, t: dict, whatsapp: bool = True) -> None:
    from routes.ticket_escalation import _ping, _summary, ticket_link
    try:
        await _ping(eid, title, lead, f"{title} · {_summary(t)} | {lead} | Open: {ticket_link(t['ticket_id'])}", "ticket_edited", t["ticket_id"], whatsapp=whatsapp)
    except Exception:  # noqa: BLE001
        pass


@router.post("/tickets/{ticket_id}/edit")
async def edit_ticket(ticket_id: str, body: EditIn, request: Request):
    from helpers.session_auth import current_actor
    from routes.tickets import TicketCreate, _create_or_plan, device_kind_list, device_kinds_label, type_flags
    from helpers.ticket_what import ticket_what
    actor = dict(current_actor(request) or {})
    me = str(actor.get("employee_id") or "")
    if not me:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if t.get("status") in DONE:
        raise HTTPException(status_code=400, detail=f"{ticket_id} is {t.get('status')} — it can no longer be edited")
    rights = await edit_rights(t, actor)
    me_name = actor.get("name") or (await db.users.find_one({"employee_id": me}, {"_id": 0, "name": 1}) or {}).get("name") or me
    raiser = str(t.get("created_by") or "") == me
    old_title, old_desc = (t.get("title") or "").strip(), (t.get("description") or "").strip()   # stored text may carry a trailing newline
    title = (old_title if body.title is None else body.title).strip()
    desc = (old_desc if body.description is None else body.description).strip()
    if t.get("is_test") and not title.startswith("[TEST]"):
        title = f"[TEST] {title}"
    cat, code = body.category or t.get("category"), body.type_code or t.get("type_code")
    kinds_in = device_kind_list(body.device_kinds) if body.device_kinds is not None else None
    text_changed = title != old_title or desc != old_desc
    type_changed = cat != t.get("category") or code != t.get("type_code") or (kinds_in is not None and kinds_in != _kinds(t))
    if not text_changed and not type_changed:
        raise HTTPException(status_code=400, detail="Nothing was changed")
    if text_changed and not rights["text"]:
        raise HTTPException(status_code=403, detail="Only the person who raised the ticket can change its title or description")
    if type_changed:
        if not rights["type"]:
            raise HTTPException(status_code=403, detail=("The type can be changed only until the ticket is approved or picked up — ask the approver or IT to change it" if raiser
                                                         else "Only the approver or the team handling this ticket can change its type"))
        if t.get("type_code") in OWN_FORM or code in OWN_FORM:
            raise HTTPException(status_code=400, detail="Payment-mode corrections and KYC requests have their own form — raise a new ticket for that")
        if rights["type"] == "same_category" and cat != t.get("category"):
            raise HTTPException(status_code=403, detail="You can change the type only inside this ticket's own department — moving it to another department needs the raiser (before approval) or a new ticket")
    if len(title) < 4:
        raise HTTPException(status_code=400, detail="The title is too short")
    reason = (body.reason or "").strip()
    if type_changed and not raiser and len(reason) < 3:
        raise HTTPException(status_code=400, detail="Say why the type is changed — the raiser sees it")
    c, ti = (await _type_info(cat, code)) if type_changed else (None, None)
    now = datetime.now(timezone.utc)

    changes = []
    if type_changed and cat != t.get("category"):
        old_c = (await db.ticket_categories.find_one({"category_id": t.get("category")}, {"_id": 0, "name": 1}) or {}).get("name") or t.get("category")
        changes.append(f"Department: {old_c} → {c.get('name') or cat}")
    if type_changed and code != t.get("type_code"):
        changes.append(f"Type: {t.get('type_name')} → {ti['name']}")
    if title != old_title:
        changes.append(f"Title: '{old_title}' → '{title}'")
    if desc != old_desc:
        changes.append("Description updated")

    replan = type_changed and rights["type"] == "any"
    unset = {}
    if replan:   # the raiser, before anyone approved / picked it up → plan the whole route again
        fe = (t.get("for_employee") or {}).get("employee_id") or (t.get("created_by") if type_flags(ti)["for_whom_required"] else "")
        kinds = kinds_in if kinds_in is not None else [k for k in _kinds(t)]
        tc = TicketCreate(title=title, description=desc, category=cat, type_code=code, priority=t.get("priority") if code == t.get("type_code") else None,
                          store_id=t.get("store_id") or "", device_name=t.get("device_name") if code == t.get("type_code") else None,
                          emergency=bool(t.get("emergency")), for_employee={"employee_id": fe} if fe else None, device_kinds=kinds or None,
                          sim_details=t.get("sim_details") if "sim" in (kinds or []) else None, is_test=bool(t.get("is_test")))
        plan = await _create_or_plan(tc, str(t.get("created_by")), plan_only=True)
        upd = {k: plan.get(k) for k in PLAN_KEYS}
        if plan.get("store_flow") is not None:
            upd["store_flow"] = plan["store_flow"]
        elif "store_flow" in t:
            unset["store_flow"] = ""
        if (upd.get("pending_approval_by") or upd.get("assigned_to")) != (t.get("pending_approval_by") or t.get("assigned_to")):
            changes.append(f"Now with {upd.get('pending_approval_by_name') or upd.get('assigned_to_name') or 'the queue'}")
        if kinds_in is not None and kinds_in != _kinds(t) and code == t.get("type_code"):
            changes.append(f"Item: {device_kinds_label(_kinds(t)) or '-'} → {device_kinds_label(upd.get('device_kinds') or [])}")
    else:
        upd = {"title": title, "description": desc} if text_changed else {}
        if type_changed:
            upd.update(_type_fields(t, code, ti, kinds_in))
            if kinds_in is not None and code == t.get("type_code"):
                changes.append(f"Item: {device_kinds_label(_kinds(t)) or '-'} → {device_kinds_label(upd.get('device_kinds') or [])}")
    upd["updated_at"] = now
    entry = {"at": now.isoformat(), "by": me, "by_name": me_name, "changes": changes, "reason": reason or None, "replanned": replan}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": upd, "$push": {"edits": entry}, **({"$unset": unset} if unset else {})})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "edited", "performed_by": me, "performed_by_name": me_name,
                                         "details": f"Edited by {me_name}: " + "; ".join(changes) + (f" — reason: {reason}" if reason else ""), "created_at": now})
    new = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})

    # who hears about it
    from routes.ticket_escalation import notify_approver, notify_assigned
    summary = "; ".join(changes)
    old_holder = str(t.get("pending_approval_by") or t.get("assigned_to") or "")
    new_holder = str(new.get("pending_approval_by") or new.get("assigned_to") or "")
    try:
        if replan:
            if new.get("store_flow") and new["store_flow"].get("direct"):
                from routes.ticket_store_flow import on_arrival
                await on_arrival(ticket_id)
            elif new.get("status") == "pending_approval" and new.get("pending_approval_by"):
                await notify_approver(new, str(new["pending_approval_by"]), lead=f"{t.get('created_by_name')} edited '{new.get('title')}' ({summary}) — it waits for your approval.", resend=True)
            elif new.get("assigned_to"):
                await notify_assigned(new, str(new["assigned_to"]))
            if old_holder and old_holder != new_holder and old_holder != me:
                await _tell(old_holder, f"✏️ {ticket_id} no longer needs you", f"{me_name} changed the ticket ({summary}) — it now goes to {new.get('pending_approval_by_name') or new.get('assigned_to_name') or 'the queue'}.", new, whatsapp=False)
        elif new_holder and new_holder != me:
            if new.get("status") == "pending_approval" and raiser:
                await notify_approver(new, new_holder, lead=f"✏️ {t.get('created_by_name')} edited '{new.get('title')}' ({summary}) — it still waits for your approval.", resend=True)
            else:
                await _tell(new_holder, f"✏️ {ticket_id} edited", f"{me_name}: {summary}.", new)
        if not raiser:
            await _tell(str(t.get("created_by")), f"✏️ {ticket_id} · type changed", f"{me_name} changed your ticket — {summary}. Reason: {reason}", new)
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning("[ticket-edit] notify failed for %s: %s", ticket_id, e)
    return {"success": True, "message": f"{ticket_id} updated — " + summary + (" · approval starts again" if replan and new.get("status") == "pending_approval" else ""),
            "changes": changes, "what": ticket_what(new), "ticket": new}
