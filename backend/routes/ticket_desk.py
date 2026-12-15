"""pt.594 — Portal Ticketing Dashboard desk: one ticket's full picture (who it waits with and since when) and — for admins and
Mr. Javeed (007) only — Send a reminder to whoever holds it now · Escalate now to the next level · Approve on the approver's
behalf · Reassign to another IT person. Every action is written to the ticket's activity under the person who pressed it."""
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import _ddmm, _dt, _ping, _qa_to_real, _summary, escalation_mail, mail_said, notify_assigned, ticket_link

router = APIRouter(prefix="/api/ticket-desk", tags=["Ticket desk"])
GAP_MIN = 10
WORKING = ("approved", "assigned", "in_progress", "waiting_user", "escalated", "open")
REASSIGNABLE = ("approved", "assigned", "in_progress", "waiting_user", "escalated")


class NoteIn(BaseModel):
    note: Optional[str] = ""


class ReassignIn(BaseModel):
    to: str
    note: Optional[str] = ""


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _actor(request: Request, act: bool = True) -> tuple:
    from helpers.session_auth import actor_rank, current_actor
    actor = dict(current_actor(request) or {})
    eid = str(actor.get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    can = actor_rank(actor) >= 1000 or bool(actor.get("is_admin")) or eid == "007"
    if act and not can:
        raise HTTPException(status_code=403, detail="Only admins and Mr. Javeed can send reminders, escalate, approve on behalf or reassign from the portal")
    return actor, can


async def _ticket(ticket_id: str) -> dict:
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "setup_checklist": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return t


def waiting_with(t: dict) -> Optional[dict]:
    """Who has the ball now, and since when."""
    st = t.get("status")
    sf = t.get("store_flow") or {}
    ex = t.get("extra_approval") or {}
    if st == "pending_approval" and ex.get("state") == "waiting":   # pt.595 — IT asked more leaders (pt.596: several, all must approve)
        left = [p for p in ex.get("approvers") or [] if p.get("state") == "waiting"]
        many = len(ex.get("approvers") or []) > 1
        w = {"kind": "approver", "label": f"an extra approval (asked by {ex.get('requested_by_name')}{' — everyone must approve' if many else ''})",
             "employee_id": left[0]["employee_id"] if left else ex.get("approver_id"), "name": ", ".join(p["name"] for p in left) if left else ex.get("approver_name"), "since": ex.get("requested_at")}
    elif st == "pending_approval":
        steps, cur = sf.get("steps") or [], int(sf.get("current") or 0)
        since = (steps[cur - 1].get("at") if 0 < cur <= len(steps) else None) or t.get("created_at")
        w = {"kind": "approver", "label": "approval", "employee_id": t.get("pending_approval_by"), "name": t.get("pending_approval_by_name") or t.get("pending_approval_by"), "since": since}
    elif st == "approved" and not t.get("assigned_to"):
        w = {"kind": "department", "label": "the department", "employee_id": None, "name": t.get("routed_to_department") or "IT", "since": t.get("approved_at") or t.get("created_at")}
    elif st == "waiting_user":
        w = {"kind": "requester", "label": "a reply from the person who raised it", "employee_id": t.get("created_by"), "name": t.get("created_by_name"), "since": t.get("updated_at")}
    elif st in WORKING:
        w = {"kind": "assignee", "label": "the work" if t.get("started_at") else "Start Work", "employee_id": t.get("assigned_to"), "name": t.get("assigned_to_name") or "nobody yet",
             "since": t.get("started_at") or t.get("assigned_at") or t.get("approved_at") or t.get("created_at")}
    elif st == "pending_confirmation":
        from routes.ticket_item_handover import named_person   # pt.650 — a named person is asked (a hand-over's receiver · a Head Office requester)
        pid, pname = named_person(t)
        w = {"kind": "store", "label": f"{pname}'s confirmation" if pid else "the store's confirmation", "employee_id": pid or t.get("created_by"),
             "name": pname if pid else f"{t.get('store_name') or t.get('store_id') or ''} store", "since": t.get("resolved_at")}
    elif st == "pending_procurement":
        w = {"kind": "procurement", "label": "Procurement", "employee_id": None, "name": "Procurement", "since": t.get("updated_at")}
    else:
        return None
    since = _dt(w["since"])
    w["since"] = since.isoformat() if since else None
    w["since_ddmm"] = _ddmm(since) if since else ""
    w["hours"] = round((_now() - since).total_seconds() / 3600, 1) if since else None
    return w


async def next_level(t: dict) -> Optional[dict]:
    """The next escalation step for an open ticket (store chain steps for store tickets, Ticket Routing Level 2 / 3 otherwise)."""
    if t.get("status") not in WORKING:
        return None
    if t.get("store_flow") is not None:
        if not (t.get("store_flow") or {}).get("dept_at"):
            return None
        from routes.ticket_store_flow import _names, get_settings, step_ids
        cfg = await get_settings()
        done = {e.get("kind") for e in t["store_flow"].get("emails") or []}
        for n, r in enumerate(sorted(cfg["escalation"], key=lambda r: int(r["after_days"]))):
            kind = f"day{int(r['after_days'])}"
            ids = step_ids(r, t.get("category"))
            if kind not in done and ids:
                return {"level": n + 2, "kind": kind, "ids": ids, "name": await _names(ids), "store_flow": True}
        return None
    routing = await db.ticket_routing_settings.find_one({"category": t.get("category")}, {"_id": 0}) or {}
    for lvl in (2, 3):
        p = routing.get(f"level_{lvl}") or {}
        if lvl > int(t.get("escalation_level") or 1) and p.get("employee_id"):
            return {"level": lvl, "ids": [str(p["employee_id"])], "name": p.get("employee_name") or p["employee_id"], "store_flow": False,
                    "lvl2": str((routing.get("level_2") or {}).get("employee_id") or "")}
    return None


DEPT_STAFF = {"HR": "HUMAN RESOURCES|HR", "INVENTORY": "SUPPLY CHAIN|INVENTORY", "INVESTMENT": "INVESTOR|INVESTMENT", "FINANCE": "FINANCE", "IT": "IT"}   # ticket department → staff department
DEPT_ROLES = {"IT": ["it_engineer", "it_manager"], "HR": ["hr"]}


def dept_word(t: dict) -> str:
    """pt.628 — 'HR', 'IT', 'Finance' … — the department a ticket is with, for the wording of the desk ('' when unknown)."""
    return re.sub(r"\s+department$", "", str(t.get("routed_to_department") or t.get("department") or "").strip(), flags=re.I)


async def _it_people(t: dict) -> list:
    """Who a ticket can be reassigned to: its category's Level 1–3 and the staff of the department it is with."""
    routing = await db.ticket_routing_settings.find_one({"category": t.get("category")}, {"_id": 0}) or {}
    ids = [str((routing.get(f"level_{n}") or {}).get("employee_id") or "") for n in (1, 2, 3)]
    dept = (dept_word(t) or "IT").upper().split()[0]
    q = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "$or": [{"employee_id": {"$in": [i for i in ids if i]}}, {"role": {"$in": DEPT_ROLES.get(dept, [])}},
                                                                                {"department": {"$regex": f"^({DEPT_STAFF.get(dept) or re.escape(dept)})", "$options": "i"}}]}
    rows = [{"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"], "designation": u.get("designation") or ""}
            async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1}).limit(60)]
    return sorted(rows, key=lambda r: (r["employee_id"] not in ids, r["name"]))


async def _hand_over_to(t: dict) -> list:
    """pt.649 — who a ticket can be handed over to from the portal: every routing department with its Level 1 / Level 2 people
    (the same list as the app's 'Hand over'), without the person who has it now. A QA test ticket only offers QA accounts."""
    from routes.ticket_handoff import _departments
    qa = bool(await db.users.find_one({"employee_id": str(t.get("created_by") or ""), "is_test_account": True}, {"_id": 1}))
    deps = [{**d, "people": [p for p in d["people"] if p["employee_id"] != str(t.get("assigned_to") or "")]} for d in await _departments(qa)]
    return [d for d in deps if d["people"]]


async def _log(t: dict, action: str, actor: dict, details: str) -> None:
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": action, "performed_by": str(actor.get("employee_id") or ""),
                                         "performed_by_name": actor.get("name") or actor.get("employee_id"), "details": details, "created_at": _now()})


@router.get("/gallery")
async def fix_gallery(request: Request, store: str = "", limit: int = 20):
    """pt.594 — the last finished tickets of one store with their BEFORE / AFTER screenshots (same audience as the full
    rating leaderboard), plus the fault types that repeat in that list."""
    from collections import Counter
    from routes.ticket_rating import _board_full
    actor, _ = await _actor(request, act=False)
    if not await _board_full(actor):
        raise HTTPException(status_code=403, detail="The before / after gallery is for admins, directors and the helpdesk leads")
    me = await db.users.find_one({"employee_id": str(actor["employee_id"])}, {"_id": 0, "is_test_account": 1}) or {}
    # QA accounts also see QA tickets (naming is_test lets them past the pt.586 guard); everyone else never does
    base = {"fix_photos.after.attachment_id": {"$exists": True}, "is_test": {"$in": [True, False, None]} if me.get("is_test_account") else {"$ne": True}}
    stores = [{"store": r["_id"], "count": r["n"]} async for r in db.tickets.aggregate([{"$match": base}, {"$group": {"_id": "$store_id", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]) if r["_id"]]
    store = (store or "").strip().upper() or (stores[0]["store"] if stores else "")
    limit = min(max(int(limit or 20), 1), 50)
    items = []
    async for t in db.tickets.find({**base, "store_id": store}, {"_id": 0, "ticket_id": 1, "title": 1, "type_name": 1, "status": 1, "store_name": 1, "store_id": 1, "resolved_at": 1,
                                                                  "resolved_by_name": 1, "assigned_to_name": 1, "store_rating": 1, "fix_photos": 1, "resolution_notes": 1}).sort("resolved_at", -1).limit(limit):
        fp = t.get("fix_photos") or {}
        items.append({"ticket_id": t["ticket_id"], "title": t.get("title") or "", "type_name": t.get("type_name") or "", "status": t.get("status"), "store": t.get("store_name") or t.get("store_id"),
                      "resolved_ddmm": _ddmm(_dt(t.get("resolved_at"))) if t.get("resolved_at") else "", "by": t.get("resolved_by_name") or t.get("assigned_to_name") or "",
                      "rating": t.get("store_rating"), "notes": (t.get("resolution_notes") or "")[:140],
                      "before": (fp.get("before") or {}).get("attachment_id"), "after": (fp.get("after") or {}).get("attachment_id")})
    repeats = [{"type": k, "count": n} for k, n in Counter(i["type_name"] for i in items if i["type_name"]).most_common() if n >= 2]
    return {"store": store, "stores": stores, "items": items, "repeats": repeats, "limit": limit}


@router.get("/{ticket_id}")
async def desk_state(ticket_id: str, request: Request):
    actor, can = await _actor(request, act=False)
    from routes.ticket_escalation import board_access
    if not can and not await board_access(actor):
        raise HTTPException(status_code=403, detail="The ticket desk is for admins, directors and the helpdesk team")
    t = await _ticket(ticket_id)
    w, nxt = waiting_with(t), await next_level(t)
    st, dept = t.get("status"), dept_word(t)
    last = (t.get("desk_reminders") or [])[-1:] or [None]
    acts = {
        "remind": {"ok": bool(w) and w["kind"] != "procurement", "to": w and w["name"],
                   "why": "" if w and w["kind"] != "procurement" else ("It is with Procurement — chase it from Procurement" if w else "Nothing is waiting")},
        "escalate": {"ok": bool(nxt), "why": "" if nxt else ("Waiting for approval — send a reminder or approve on behalf" if st == "pending_approval" else
                                                           "Already at the last level" if st in WORKING else "Only open tickets can be escalated"), "to": nxt and nxt["name"], "level": nxt and nxt["level"]},
        "approve": {"ok": st == "pending_approval", "why": "" if st == "pending_approval" else "Not waiting for an approval"},
        "reassign": {"ok": st in REASSIGNABLE and not t.get("fixed_owner"), "why": "" if st in REASSIGNABLE and not t.get("fixed_owner") else
                     ("Payment-mode corrections stay with the fixed IT owner" if t.get("fixed_owner") else f"Only open tickets with {dept or 'the department'} can be reassigned")},
        # pt.649 — another department takes the ticket (the app's 'Hand over', now on the portal too): POST /api/tickets/{id}/hand-over
        "hand_over": {"ok": st in WORKING and not t.get("fixed_owner"), "why": "" if st in WORKING and not t.get("fixed_owner") else
                      ("Payment-mode corrections stay with the fixed IT owner" if t.get("fixed_owner") else "Only open tickets can be handed over to another department")},
    }
    from routes.ticket_extra_approval import can_ask_extra
    return {"ticket_id": ticket_id, "status": st, "waiting": w, "can_act": can, "actions": acts, "last_reminder": last[0], "can_ask_extra": await can_ask_extra(t, actor), "dept": dept,
            "it_people": await _it_people(t) if can and acts["reassign"]["ok"] else [], "departments": await _hand_over_to(t) if can and acts["hand_over"]["ok"] else []}


@router.post("/{ticket_id}/remind")
async def desk_remind(ticket_id: str, body: NoteIn, request: Request):
    actor, _ = await _actor(request)
    t = await _ticket(ticket_id)
    w = waiting_with(t)
    if not w or w["kind"] == "procurement":
        raise HTTPException(status_code=400, detail="It is with Procurement — chase it from Procurement" if w else "Nothing is waiting on this ticket")
    if w["kind"] == "approver":   # same rule + 10-minute gap as the Resend approval link button
        from routes.tickets import resend_approval_link
        return await resend_approval_link(ticket_id, request)
    now, note = _now(), (body.note or "").strip()[:300]
    last = (t.get("desk_reminders") or [])[-1:]
    if last and now - _dt(last[0]["at"]) < timedelta(minutes=GAP_MIN):
        raise HTTPException(status_code=429, detail=f"A reminder went {int((now - _dt(last[0]['at'])).total_seconds() // 60) or 'less than 1'} min ago — try again in a few minutes")
    by = actor.get("name") or actor.get("employee_id")
    rows, to_name = [], w["name"]
    if w["kind"] == "store":
        from routes.ticket_store_confirm import send_confirm_mail
        m = await send_confirm_mail(ticket_id, "resend", by=str(actor.get("employee_id")), by_name=by)
        rows.append({"email": m.get("status") or m.get("reason"), "to": m.get("to")})
        if t.get("created_by"):
            lead = f"{by} is asking the store to confirm {ticket_id} — {t.get('title')}. Waiting since {w['since_ddmm']}." + (f" {note}" if note else "")
            rows.append(await _ping(t["created_by"], f"Please confirm the fix · {ticket_id}", lead, f"✅ Please confirm · {_summary(t)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_desk_reminder", ticket_id))
    else:
        eid = w["employee_id"]
        if w["kind"] == "department":
            routing = await db.ticket_routing_settings.find_one({"category": t.get("category")}, {"_id": 0}) or {}
            eid, to_name = str((routing.get("level_1") or {}).get("employee_id") or ""), (routing.get("level_1") or {}).get("employee_name") or w["name"]
        if not eid:
            raise HTTPException(status_code=400, detail="Nobody to remind — assign the ticket first")
        doing = {"assignee": "please pick it up" if w["label"] == "Start Work" else "please update or finish it", "requester": "IT is waiting for your reply", "department": "please assign it"}[w["kind"]]
        lead = f"{by} is asking about {ticket_id} — {t.get('title')}. With you since {w['since_ddmm']} ({int(w['hours'] or 0)} h): {doing}." + (f" Note: {note}" if note else "")
        rows.append(await _ping(eid, f"⏰ Reminder · {ticket_id}", lead, f"⏰ Reminder · {_summary(t)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_desk_reminder", ticket_id))
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "email": 1, "work_email": 1}) or {}
        mail = u.get("email") or u.get("work_email")
        if mail and not await _qa_to_real(t, eid):
            from routes.email_service import send_email
            r = await send_email([mail], f"⏰ Reminder · {ticket_id} · {t.get('title')}", f"<p style='font-family:Arial;font-size:15px'><b>{lead}</b></p><p><a href='{ticket_link(ticket_id)}'>Open the ticket</a></p>")
            rows[-1]["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason')}"
    entry = {"at": now.isoformat(), "by": actor.get("employee_id"), "by_name": by, "to": to_name, "kind": w["kind"], "note": note, "rows": rows}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$push": {"desk_reminders": {"$each": [entry], "$slice": -20}}})
    await _log(t, "desk_reminder", actor, f"Reminder sent to {to_name} ({w['label']})" + (f": {note}" if note else ""))
    return {"success": True, "message": f"Reminder sent to {to_name}", "rows": rows}


@router.post("/{ticket_id}/escalate")
async def desk_escalate(ticket_id: str, body: NoteIn, request: Request):
    actor, _ = await _actor(request)
    t = await _ticket(ticket_id)
    nxt = await next_level(t)
    if not nxt:
        raise HTTPException(status_code=400, detail=f"Nothing to escalate to — it is not open with {dept_word(t) or 'the department'}, or it is already at the last level")
    now, note, by = _now(), (body.note or "").strip()[:300], actor.get("name") or actor.get("employee_id")
    reason = f"Escalated now by {by}" + (f": {note}" if note else "")
    if nxt["store_flow"]:
        from routes.ticket_store_flow import send_alert
        lead = f"'{t.get('title')}' from {t.get('store_name') or t.get('store_id')} — {reason}."
        rec = await send_alert(t, nxt["kind"], nxt["ids"], f"[Nishka One] ⚠ {ticket_id} escalated to you · {t.get('store_name') or t.get('store_id')} · {t.get('type_name')}",
                               "⚠️ Escalated to you", lead, lead=lead)
        rows = rec["pings"]
    else:
        lead = f"{t.get('title')}. Assigned to {t.get('assigned_to_name') or 'nobody'}; {reason}."
        rows = [await _ping(nxt["ids"][0], f"⚠️ Escalated to you · {ticket_id}", lead, f"⚠️ Ticket escalated to you (Level {nxt['level']}) · {_summary(t)} | {lead} | Open: {ticket_link(ticket_id)}", "ticket_escalated", ticket_id)]
        rows[0]["email"] = await escalation_mail(t, nxt["ids"][0], nxt["level"], reason)   # pt.628
        for cid in {str(t.get("assigned_to") or ""), str(t.get("created_by") or ""), nxt["lvl2"] if nxt["level"] == 3 else ""} - {"", nxt["ids"][0]}:
            rows.append(await _ping(cid, f"Ticket escalated · {ticket_id}", f"Escalated to Level {nxt['level']} ({nxt['name']}): {reason}", "", "ticket_escalated_cc", ticket_id, whatsapp=False))
    hop = {"level": nxt["level"], "employee_id": nxt["ids"][0], "employee_name": nxt["name"], "escalated_at": now.isoformat(), "manual": True, "by": actor.get("employee_id"), "by_name": by,
           "emergency": bool(t.get("emergency")), "reason": reason, "notified": rows}
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"status": "escalated", "escalation_level": max(nxt["level"], int(t.get("escalation_level") or 1)), "escalated_at": now, "updated_at": now},
                                                          "$push": {"escalation_history": hop}})
    await _log(t, "escalated", actor, f"Level {nxt['level']} — {nxt['name']} informed. {reason}." + (mail_said(rows[0]) if rows and not nxt["store_flow"] else ""))
    return {"success": True, "message": f"Escalated to Level {nxt['level']} — {nxt['name']} informed", "level": nxt["level"]}


@router.post("/{ticket_id}/approve")
async def desk_approve(ticket_id: str, body: NoteIn, request: Request):
    from routes.tickets import approve_ticket
    actor, _ = await _actor(request)
    t = await _ticket(ticket_id)
    if t.get("status") != "pending_approval":
        raise HTTPException(status_code=400, detail="This ticket is not waiting for an approval")
    note = (body.note or "").strip()[:300]
    res = await approve_ticket(ticket_id, approved_by=str(actor["employee_id"]))
    await _log(t, "approved_on_behalf", actor, f"Approved from the portal on behalf of {t.get('pending_approval_by_name') or t.get('pending_approval_by')}" + (f": {note}" if note else ""))
    return {"success": True, "message": (res or {}).get("message") or "Approved", "next_approver": (res or {}).get("next_approver")}


@router.post("/{ticket_id}/reassign")
async def desk_reassign(ticket_id: str, body: ReassignIn, request: Request):
    actor, _ = await _actor(request)
    t = await _ticket(ticket_id)
    if t.get("status") not in REASSIGNABLE:
        raise HTTPException(status_code=400, detail=f"Only open tickets with {dept_word(t) or 'the department'} can be reassigned")
    if t.get("fixed_owner"):
        raise HTTPException(status_code=400, detail=f"Payment-mode corrections stay with {t.get('assigned_to_name') or 'the fixed IT owner'}")
    to = str(body.to or "").strip()
    if to == str(t.get("assigned_to") or ""):
        raise HTTPException(status_code=400, detail="It is already with this person")
    u = await db.users.find_one({"employee_id": to, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Pick an active employee")
    now, note, by = _now(), (body.note or "").strip()[:300], actor.get("name") or actor.get("employee_id")
    old_id, old_name = str(t.get("assigned_to") or ""), t.get("assigned_to_name") or "nobody"
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"status": "assigned", "assigned_to": to, "assigned_to_name": u.get("name") or to, "assigned_by": actor.get("employee_id"),
                                                                   "assigned_at": now, "started_at": None, "started_by": None, "updated_at": now},
                                                          "$push": {"reassignments": {"at": now.isoformat(), "from": old_id, "from_name": old_name, "to": to, "to_name": u.get("name"), "by": actor.get("employee_id"), "by_name": by, "note": note}}})
    await _log(t, "assigned", actor, f"Reassigned from {old_name} to {u.get('name') or to}" + (f": {note}" if note else ""))
    fresh = await _ticket(ticket_id)
    await notify_assigned(fresh, to, approved_by_name=by)
    if old_id:
        await _ping(old_id, f"Ticket moved · {ticket_id}", f"{by} moved {ticket_id} ({t.get('title')}) to {u.get('name') or to}." + (f" {note}" if note else ""), "", "ticket_reassigned", ticket_id, whatsapp=False)
    return {"success": True, "message": f"Reassigned to {u.get('name') or to} — they have been told"}
