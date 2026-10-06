"""pt.324 — Helpdesk: assignment / approval pings · Emergency tickets · real escalation engine.

Routing per category lives in `ticket_routing_settings` (Portal → Helpdesk Admin → Ticket Routing): Level 1 = first assignee,
Level 2 / Level 3 = escalation contacts with `escalate_after_days`; `emergency.level_2_days / level_3_days` apply to tickets a
manager/director flagged as Emergency (resolve within 1 day). Escalation NOTIFIES the next level (WhatsApp + in-app) and marks
the ticket 'escalated' — the Level-1 assignee stays the owner (user's choice)."""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.notifications import create_notification

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tickets/escalation", tags=["Tickets"])
UAE = timedelta(hours=4)
LOG = "ticket_escalation_log"
ESCALATION_HOURS_UAE = range(9, 22)           # hourly 09:00–21:00 UAE, every day (stores open Sundays)
DEFAULT_EMERGENCY_DAYS = {"level_2_days": 1, "level_3_days": 2}
EMERGENCY_HOURS = 24
EMERGENCY_ROLES = {"manager", "director", "cluster_director", "zonal_director", "hod", "coo", "md", "chairman", "superadmin", "hr"}
OPEN_FOR_ESCALATION = ["open", "approved", "assigned", "in_progress", "waiting_user", "escalated"]
ERP_TYPE = {"code": "ITH016", "name": "ERP / JewelStep data issue (stock mismatch, wrong entry)", "priority": "high", "sla_hours": 6}
_task = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dt(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _ddmm(v) -> str:
    d = _dt(v)
    return (d + UAE).strftime("%d/%m/%Y %H:%M") if d else ""


def _base_url() -> str:
    from routes.procurement_alerts import _base_url as b
    return b()


def ticket_link(ticket_id: str) -> str:
    return f"{_base_url()}/tickets/{ticket_id}"


async def ensure_erp_type() -> None:
    """Idempotent: the ERP/JewelStep data-issue type lives under IT & Hardware."""
    cat = await db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types.code": 1})
    if cat and ERP_TYPE["code"] not in {t.get("code") for t in (cat.get("types") or [])}:
        await db.ticket_categories.update_one({"category_id": "it_hardware"}, {"$push": {"types": ERP_TYPE}, "$set": {"updated_at": _now().isoformat()}})


def emergency_days(routing: Optional[dict]) -> dict:
    e = (routing or {}).get("emergency") or {}
    return {k: int(e.get(k) or DEFAULT_EMERGENCY_DAYS[k]) for k in DEFAULT_EMERGENCY_DAYS}


def clock_start(ticket: dict) -> Optional[datetime]:
    """The escalation clock starts when the ticket reached its assignee (approval time doesn't count against IT)."""
    return _dt(ticket.get("assigned_at")) or _dt(ticket.get("approved_at")) or _dt(ticket.get("created_at"))


def days_open(ticket: dict, now: datetime) -> int:
    start = clock_start(ticket)
    return (now + UAE).date().toordinal() - (start + UAE).date().toordinal() if start else 0


def _summary(ticket: dict) -> str:
    return f"{ticket.get('ticket_id')} · {ticket.get('store_name') or ticket.get('store_id') or ''} · {ticket.get('type_name') or ''} · {str(ticket.get('priority') or '').upper()}" + (" · 🚨 EMERGENCY" if ticket.get("emergency") else "")


async def _ping(eid: str, title: str, message: str, wa: str, notif_type: str, ticket_id: str, whatsapp: bool = True) -> dict:
    from routes.procurement_alerts import _contacts
    from routes.whatsapp_service import send_whatsapp_text
    people = await _contacts({"employee_id": str(eid)})
    row = {"employee_id": str(eid), "name": people[0]["name"] if people else "", "whatsapp": None}
    if people and whatsapp:
        if people[0].get("mobile"):
            try:
                r = await send_whatsapp_text(people[0]["mobile"], wa, context={"module": "routes.ticket_escalation", "kind": notif_type, "ticket_id": ticket_id, "employee_id": str(eid)})
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        else:
            row["whatsapp"] = "no mobile"
    try:
        await create_notification(title=title, message=message, notification_type=notif_type, recipient_employee_id=str(eid), reference_type="ticket", reference_id=ticket_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-notify] in-app failed for %s: %s", eid, e)
    return row


async def notify_assigned(ticket: dict, assignee_id: str, approved_by_name: str = "") -> list:
    """WhatsApp + in-app to the Level-1 assignee the moment a ticket lands on them (created by a manager, or approved)."""
    if not assignee_id:
        return []
    tid = ticket.get("ticket_id")
    due = f" Resolve within {EMERGENCY_HOURS} h (by {_ddmm(ticket.get('emergency_due'))})." if ticket.get("emergency") else ""
    lead = f"Raised by {ticket.get('created_by_name')}" + (f", approved by {approved_by_name}" if approved_by_name else "") + f". {ticket.get('title')}.{due}"
    wa = f"🎫 New ticket assigned to you · {_summary(ticket)} | {lead} | Open: {ticket_link(tid)}"
    rows = [await _ping(assignee_id, f"🎫 New ticket · {tid}" + (" · EMERGENCY" if ticket.get("emergency") else ""), lead, wa, "ticket_assigned", tid)]
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "assignee_notified", "performed_by": "system", "performed_by_name": "Nishka One",
                                         "details": f"{rows[0]['name'] or assignee_id} notified (WhatsApp {rows[0]['whatsapp'] or 'off'} + in-app)", "created_at": _now()})
    return rows


async def notify_approver(ticket: dict, approver_id: str) -> list:
    """WhatsApp + in-app to the store manager / HOD whose approval a staff ticket is waiting for."""
    if not approver_id:
        return []
    tid = ticket.get("ticket_id")
    lead = f"{ticket.get('created_by_name')} raised '{ticket.get('title')}' — it waits for your approval before IT picks it up."
    wa = f"🎫 Ticket awaiting your approval · {_summary(ticket)} | {lead} | Approve: {ticket_link(tid)}"
    return [await _ping(approver_id, f"Approval needed · {tid}", lead, wa, "ticket_approval_needed", tid)]


async def run_ticket_escalations(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Hourly 09–21 UAE: open tickets past their category's Level-2 / Level-3 day counts (emergency tickets use the shorter
    emergency days) → the next-level person gets WhatsApp + in-app, the assignee and requester are told in-app, the ticket is
    marked 'escalated' with the hop recorded in `escalation_history`. Idempotent per level (escalation_level)."""
    now = _now()
    if not force and (now + UAE).hour not in ESCALATION_HOURS_UAE:
        return {"skipped": True, "reason": "outside 09:00–21:00 UAE", "escalated": 0}
    routings = {r["category"]: r async for r in db.ticket_routing_settings.find({}, {"_id": 0})}
    results, escalated = [], 0
    async for t in db.tickets.find({"status": {"$in": OPEN_FOR_ESCALATION}}, {"_id": 0, "attachments": 0, "setup_checklist": 0}):
        routing = routings.get(t.get("category"))
        if not routing:
            continue
        lvl2, lvl3 = routing.get("level_2") or {}, routing.get("level_3") or {}
        em = bool(t.get("emergency"))
        ed = emergency_days(routing)
        d2 = ed["level_2_days"] if em else int(lvl2.get("escalate_after_days") or 0)
        d3 = ed["level_3_days"] if em else int(lvl3.get("escalate_after_days") or 0)
        day = days_open(t, now)
        current = int(t.get("escalation_level") or 1)
        target = 3 if lvl3.get("employee_id") and d3 and day >= d3 else 2 if lvl2.get("employee_id") and d2 and day >= d2 else None
        base = {"ticket_id": t["ticket_id"], "category": t.get("category"), "emergency": em, "days_open": day, "level": current, "assigned_to": t.get("assigned_to_name")}
        if not target or target <= current:
            results.append({**base, "due_level": target, "action": "none"})
            continue
        person = lvl3 if target == 3 else lvl2
        cc_ids = [x for x in {str(t.get("assigned_to") or ""), str(t.get("created_by") or ""), str(lvl2.get("employee_id") or "") if target == 3 else ""} if x and x != str(person["employee_id"])]
        if dry_run:
            results.append({**base, "due_level": target, "action": "would_escalate", "to": {"employee_id": person["employee_id"], "name": person.get("employee_name")}, "cc": cc_ids})
            continue
        reason = (f"Emergency ticket still open after {day} day{'s' if day != 1 else ''}" if em else f"Open for {day} day{'s' if day != 1 else ''}") + f" — Level {target} informed"
        lead = f"{t.get('title')}. Assigned to {t.get('assigned_to_name') or 'nobody'} since {_ddmm(clock_start(t))}; {reason.lower()}."
        wa = f"⚠️ Ticket escalated to you (Level {target}) · {_summary(t)} | {lead} | Open: {ticket_link(t['ticket_id'])}"
        rows = [await _ping(person["employee_id"], f"⚠️ Escalated to you · {t['ticket_id']}", lead, wa, "ticket_escalated", t["ticket_id"])]
        for cid in cc_ids:
            rows.append(await _ping(cid, f"Ticket escalated · {t['ticket_id']}", f"Escalated to Level {target} ({person.get('employee_name')}): {reason}", "", "ticket_escalated_cc", t["ticket_id"], whatsapp=False))
        hop = {"level": target, "employee_id": person["employee_id"], "employee_name": person.get("employee_name"), "escalated_at": now.isoformat(), "after_days": day, "emergency": em, "reason": reason, "notified": rows}
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"status": "escalated", "escalation_level": target, "escalated_at": now, "updated_at": now}, "$push": {"escalation_history": hop}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "escalated", "old_value": t.get("status"), "new_value": "escalated",
                                             "performed_by": requested_by or "system", "performed_by_name": "Nishka One" if not requested_by else requested_by,
                                             "details": f"Level {target} — {person.get('employee_name')} notified. {reason}.", "created_at": now})
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), **base, "to_level": target, "to": person, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
        escalated += 1
        results.append({**base, "due_level": target, "action": "escalated", "to": person, "notified": rows})
    return {"checked": len(results), "escalated": escalated, "dry_run": dry_run, "ran_at": now.isoformat(), "results": results}


async def _loop():
    logger.info("[ticket-escalation] hourly helpdesk escalation scheduler started")
    await asyncio.sleep(180)
    while True:
        try:
            res = await run_ticket_escalations()
            if res.get("escalated"):
                logger.info("[ticket-escalation] escalated %s ticket(s)", res["escalated"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[ticket-escalation] run failed: %s", e)
        await asyncio.sleep(3600)


def start_ticket_escalation_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())


class RunIn(BaseModel):
    dry_run: Optional[bool] = False


async def _gate(request: Request) -> dict:
    from helpers.session_auth import current_actor, actor_rank
    from routes.ticket_setup import is_it_head
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if actor_rank(actor) < 1000 and not await is_it_head(str(actor.get("employee_id") or "")):
        raise HTTPException(status_code=403, detail="Only admins or the IT head can run the escalation check")
    return actor


@router.get("/status")
async def escalation_status(request: Request):
    await _gate(request)
    preview = await run_ticket_escalations(force=True, dry_run=True)
    recent = await db[LOG].find({}, {"_id": 0}).sort("at", -1).limit(20).to_list(20)
    rules = []
    async for r in db.ticket_routing_settings.find({}, {"_id": 0}):
        ed = emergency_days(r)
        rules.append({"category": r["category"], "level_1": (r.get("level_1") or {}).get("employee_name"), "level_2": (r.get("level_2") or {}).get("employee_name"), "level_2_days": (r.get("level_2") or {}).get("escalate_after_days"),
                      "level_3": (r.get("level_3") or {}).get("employee_name"), "level_3_days": (r.get("level_3") or {}).get("escalate_after_days"), "emergency_level_2_days": ed["level_2_days"], "emergency_level_3_days": ed["level_3_days"]})
    return {"rule": f"hourly {ESCALATION_HOURS_UAE.start:02d}:00–{ESCALATION_HOURS_UAE.stop - 1:02d}:00 UAE · day counts per category from Ticket Routing · emergency tickets use the emergency day counts · Level-1 assignee stays the owner",
            "rules": rules, "pending": [r for r in preview["results"] if r["action"] == "would_escalate"], "open_checked": preview["checked"], "recent": recent}


@router.post("/run-now")
async def escalation_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    return await run_ticket_escalations(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))
