"""pt.324 — Helpdesk: assignment / approval pings · Emergency tickets · real escalation engine.

Routing per category lives in `ticket_routing_settings` (Portal → Helpdesk Admin → Ticket Routing): Level 1 = first assignee,
Level 2 / Level 3 = escalation contacts with `escalate_after_days`; `emergency.level_2_days / level_3_days` apply to tickets a
manager/director flagged as Emergency (resolve within 1 day). Escalation NOTIFIES the next level (WhatsApp + in-app) and marks
the ticket 'escalated' — the Level-1 assignee stays the owner (user's choice)."""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.notifications import create_notification

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tickets/escalation", tags=["Tickets"])
UAE = timedelta(hours=4)
LOG = "ticket_escalation_log"
ESCALATION_HOURS_UAE = range(9, 22)           # default run window; live values come from engine_settings() (Portal → Ticket Routing)
SETTINGS_COL = "helpdesk_engine_settings"
DEFAULT_ENGINE = {"nudge_hours": 4, "work_start": 9, "work_end": 21, "esc_start": 9, "esc_end": 21,
                  "digest_enabled": True, "digest_hour_uae": 10, "digest_recipient_ids": ["007", "113"],
                  "quick_replies": [{"key": "checking", "label": "Checking now", "status": "in_progress"},
                                    {"key": "need_info", "label": "Need more info from store", "status": "waiting_user"},
                                    {"key": "fixed", "label": "Fixed, please confirm", "status": "resolve"}],
                  "reopen_days": 2,
                  # pt.327
                  "digest_email_ids": ["007", "113"],
                  "daily_plan_enabled": True, "daily_plan_hour_uae": 10, "daily_plan_days": [0, 1, 2, 3, 4, 5],
                  "trend_threshold": 3, "trend_window_days": 30,
                  "confirm_nudge_hours": 24, "confirm_auto_close_days": 3,
                  # pt.328
                  "sla_alerts_enabled": True, "sla_cc_hours": 24,
                  "scorecard_enabled": True, "scorecard_day": 1, "scorecard_hour_uae": 9,
                  # pt.329 — payment-mode corrections
                  "pm_owner_id": None, "pm_finance_ids": ["107"], "pm_inform_ids": ["081"], "pm_register_enabled": True, "pm_register_day": 0, "pm_register_hour_uae": 9, "pm_register_ids": ["107", "007"],
                  "pm_modes": ["Cash", "Card", "Tabby", "Tamara", "Bank transfer", "Cheque", "Old gold exchange", "Gift voucher / credit note", "Other"],
                  # pt.330 — repeat-offender alert (same cashier) · store satisfaction rating
                  "pm_repeat_threshold": 3, "pm_repeat_window_days": 30,
                  "rating_days": 14, "low_rating_max": 2,
                  # pt.595 — owner: the "Click here to approve" e-mail goes to the store head only; the store head approves by e-mail / app / portal (no WhatsApp)
                  # pt.625 — owner (08/12/2026): every approver gets the e-mail; "store_head" can still be chosen in the portal
                  "approval_email_scope": "everyone", "store_head_whatsapp": False}
QUICK_REPLY_STATUSES = {"in_progress": "Mark In Progress", "waiting_user": "Waiting on store", "resolve": "Resolve (store confirms)", "none": "Comment only"}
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


def _app_url() -> str:
    from routes.procurement_alerts import app_url as a
    return a()


def ticket_link(ticket_id: str) -> str:
    return f"{_app_url()}/tickets/{ticket_id}"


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
    from helpers.ticket_what import ticket_what   # pt.588 — the exact item ("New software") instead of the long device-request type name
    return f"{ticket.get('ticket_id')} · {ticket.get('store_name') or ticket.get('store_id') or ''} · {ticket_what(ticket)} · {str(ticket.get('priority') or '').upper()}" + (" · 🚨 EMERGENCY" if ticket.get("emergency") else "")


async def engine_settings() -> dict:
    """pt.326 — admin-editable engine knobs (nudge hours, working hours, escalation window, digest, quick replies, reopen days)."""
    doc = await db[SETTINGS_COL].find_one({"key": "main"}, {"_id": 0}) or {}
    out = dict(DEFAULT_ENGINE)
    out.update({k: v for k, v in doc.items() if k in DEFAULT_ENGINE and v is not None})
    out["updated_at"], out["updated_by"], out["digest_last_week"], out["digest_last_sent_at"] = doc.get("updated_at"), doc.get("updated_by"), doc.get("digest_last_week"), doc.get("digest_last_sent_at")
    out["daily_plan_last_date"] = doc.get("daily_plan_last_date")
    out["scorecard_last_month"], out["scorecard_last_sent_at"] = doc.get("scorecard_last_month"), doc.get("scorecard_last_sent_at")
    out["pm_register_last"] = doc.get("pm_register_last")
    return out


async def _ping(eid: str, title: str, message: str, wa: str, notif_type: str, ticket_id: str, whatsapp: bool = True, reference_type: str = "ticket") -> dict:
    from routes.procurement_alerts import _contacts
    from routes.whatsapp_service import send_whatsapp_text
    if reference_type == "ticket" and ticket_id:  # pt.536 — a QA test ticket never reaches a real person (escalations, nudges, every ping)
        t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "created_by": 1})
        if t and await _qa_to_real(t, str(eid)):
            return {"employee_id": str(eid), "name": "", "whatsapp": "skipped (QA ticket)"}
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
        await create_notification(title=title, message=message, notification_type=notif_type, recipient_employee_id=str(eid), reference_type=reference_type, reference_id=ticket_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-notify] in-app failed for %s: %s", eid, e)
    return row


async def _qa_to_real(ticket: dict, eid: str) -> bool:
    """pt.506 — a QA test account's ticket never reaches a real person's phone or bell."""
    ids = [str(ticket.get("created_by") or ""), str(eid)]
    flags = {u["employee_id"]: bool(u.get("is_test_account")) async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "is_test_account": 1})}
    return flags.get(ids[0], False) and not flags.get(ids[1], False)


async def notify_assigned(ticket: dict, assignee_id: str, approved_by_name: str = "") -> list:
    """WhatsApp + in-app + e-mail (pt.627) to the Level-1 assignee the moment a ticket lands on them (created by a manager, or approved)."""
    if not assignee_id or await _qa_to_real(ticket, assignee_id):
        return []
    tid = ticket.get("ticket_id")
    due = f" Resolve within {EMERGENCY_HOURS} h (by {_ddmm(ticket.get('emergency_due'))})." if ticket.get("emergency") else ""
    lead = f"Raised by {ticket.get('created_by_name')}" + (f", approved by {approved_by_name}" if approved_by_name else "") + f". {ticket.get('title')}.{due}"
    cover = (ticket.get("type_route") or {}).get("cover_for")   # pt.639 — away cover: say whose ticket this would have been
    if cover:
        from routes.ticket_type_route import dmy
        lead += f" {cover.get('name')} is on leave until {dmy(cover.get('until') or '')}, so it came to you."
    wa = f"🎫 New ticket assigned to you · {_summary(ticket)} | {lead} | Open: {ticket_link(tid)}"
    rows = [await _ping(assignee_id, f"🎫 New ticket · {tid}" + (" · EMERGENCY" if ticket.get("emergency") else ""), lead, wa, "ticket_assigned", tid)]
    try:   # pt.627 — the same alert by e-mail; then a reminder e-mail every 24 hours until they do something on the ticket
        from routes.ticket_approver_alerts import say
        from routes.ticket_handler_mail import send_first
        rows[0]["email"] = await send_first(ticket, str(assignee_id), rows[0].get("whatsapp"))
        mail = f" · E-mail: {say(rows[0]['email'])['text']}"
    except Exception as e:  # noqa: BLE001
        mail = ""
        logger.warning("[ticket-notify] handler e-mail for %s failed: %s", tid, e)
    if ticket.get("payment_correction"):  # pt.538 — Finance (e.g. Bimal) kept informed of every cash / card difference reaching its owner
        pm = ticket["payment_correction"]
        info = f"{ticket.get('store_name') or ''}: invoice {pm.get('invoice_no')} · {pm.get('wrong_mode')} → {pm.get('correct_mode')} · AED {pm.get('amount')} — handled by {ticket.get('assigned_to_name') or assignee_id}."
        for fid in (await engine_settings()).get("pm_inform_ids") or []:
            if str(fid) != str(assignee_id):
                await _ping(str(fid), f"💳 Payment-mode correction · {tid}", info, "", "ticket_pm_informed", tid, whatsapp=False)
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "assignee_notified", "performed_by": "system", "performed_by_name": "Nishka One",
                                         "details": f"{rows[0]['name'] or assignee_id} notified (WhatsApp {rows[0]['whatsapp'] or 'off'} + in-app){mail}", "created_at": _now()})
    return rows


async def escalation_mail(ticket: dict, eid: str, level: int, reason: str) -> str:
    """pt.628 — Level 2 / Level 3 get the escalation by e-mail too; how it went is kept with the hop and shown in the activity."""
    try:
        from routes.ticket_handler_mail import send_escalation
        return await send_escalation(ticket, str(eid), level, reason)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-notify] escalation e-mail for %s failed: %s", ticket.get("ticket_id"), e)
        return f"failed: {e}"


def mail_said(row: dict) -> str:
    from routes.ticket_approver_alerts import say
    return f" E-mail: {say(row.get('email'))['text']}." if row.get("email") else ""


async def tracker(ticket: dict, title: str, lead: str, kind: str, whatsapp: bool) -> list:
    """pt.336 — request tracker: the requester (WhatsApp at the big moments, in-app otherwise). pt.506 — a ticket raised
    FOR a colleague updates only the person who raised it."""
    tid = ticket.get("ticket_id")
    req = str(ticket.get("created_by") or "")
    wa = f"{title} · {_summary(ticket)} | {lead} | Open: {ticket_link(tid)}"
    return [await _ping(req, title, lead, wa, kind, tid, whatsapp=whatsapp)] if req else []


RESEND_ONCE = {"approval_resend_pt568_003": ["003"]}   # pt.568 — owner: send Sameer a valid link again (once, on the live server)


async def resend_open_asks_once(now=None) -> dict:
    """Fresh WhatsApp + e-mail links for every ticket still waiting for the named approvers — once per key (claimed in proc_flags first),
    10:00–19:00 UAE, not Sunday. Live only: a preview pod signs links with another secret and must not retire the live ones."""
    import os
    from pymongo.errors import DuplicateKeyError
    if os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes"):
        return {"skipped": "preview"}
    u = (now or datetime.now(timezone.utc)) + timedelta(hours=4)
    if u.weekday() == 6 or not 10 <= u.hour < 19:
        return {"skipped": "outside 10:00–19:00 UAE / Sunday"}
    out = {}
    for key, ids in RESEND_ONCE.items():
        try:
            await db.proc_flags.insert_one({"_id": key, "at": datetime.now(timezone.utc).isoformat()})
        except DuplicateKeyError:
            continue
        rows = []
        for t in await db.tickets.find({"status": "pending_approval", "$or": [{"pending_approval_by": {"$in": ids}}, {"pending_approval_ids": {"$in": ids}}]}, {"_id": 0, "attachments": 0}).to_list(50):
            for who in [x for x in (t.get("pending_approval_ids") or [t["pending_approval_by"]]) if x in ids] or [t["pending_approval_by"]]:
                rows += await notify_approver(t, str(who), resend=True)
        await db.proc_flags.update_one({"_id": key}, {"$set": {"rows": rows}})
        out[key] = rows
    return out


async def notify_approver(ticket: dict, approver_id: str, lead: Optional[str] = None, resend: bool = False) -> list:
    """Whoever a ticket's approval waits for (store manager / director, HOD, payment approver). pt.508 — through the approval
    engine: WhatsApp once with one-tap links (24 h), e-mail with Approve / Reject buttons (48 h), e-mail reminders every 48 h."""
    if not approver_id or await _qa_to_real(ticket, approver_id):
        return []
    tid = ticket.get("ticket_id")
    sf = ticket.get("store_flow") or {}
    then = f" and then {sf['steps'][-1]['name']} ({str(sf['steps'][-1].get('label') or 'store director').lower()})" if len(sf.get("steps") or []) > 1 and sf["steps"][-1]["employee_id"] != str(approver_id) else ""
    lead = lead or f"{ticket.get('created_by_name')} raised '{ticket.get('title')}' — it waits for your approval{then} before {ticket.get('routed_to_department') or 'IT'} picks it up."
    from routes import approval_engine
    from helpers.branch_scope import normalize_branch
    s = await engine_settings()
    b = await db.branches.find_one({"branch_id": normalize_branch(ticket.get("store_id") or "")}, {"_id": 0, "director_id": 1}) or {}
    is_head = bool(b.get("director_id")) and str(b["director_id"]) == str(approver_id) and normalize_branch(ticket.get("store_id") or "") != "HO"
    mail = is_head or s.get("approval_email_scope") == "everyone"   # pt.595
    wa = not is_head or bool(s.get("store_head_whatsapp"))
    req = str(ticket.get("created_by") or "")   # pt.568 — several from the same person waiting for you → one 'Approve all' link too
    n = await db.tickets.count_documents({"status": "pending_approval", "$or": [{"pending_approval_by": str(approver_id)}, {"pending_approval_ids": str(approver_id)}], "created_by": req}) if req else 0
    extra = {"kind": "tickets", "ref": f"{req}~{approver_id}", "label": f"Approve all {n} from {(ticket.get('created_by_name') or req).split(' ')[0].title()}"} if n >= 2 else None
    row = await approval_engine.request("ticket", tid, str(approver_id), head=f"🎫 Ticket awaiting your approval · {_summary(ticket)}", lead=lead,
                                        notif_type="ticket_approval_needed", reference_type="ticket", reference_id=tid, extra=extra, resend=resend, whatsapp=wa, email=mail)
    try:   # pt.625 — WhatsApp / e-mail could not go → the person who raised it is told in the app
        from routes.ticket_approver_alerts import requester_note
        await requester_note(ticket, str(approver_id), row)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-notify] requester note for %s failed: %s", tid, e)
    return [{**row, "store_head": is_head}]


async def run_ticket_escalations(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Hourly 09–21 UAE: open tickets past their category's Level-2 / Level-3 day counts (emergency tickets use the shorter
    emergency days) → the next-level person gets WhatsApp + in-app, the assignee and requester are told in-app, the ticket is
    marked 'escalated' with the hop recorded in `escalation_history`. Idempotent per level (escalation_level)."""
    now = _now()
    s = await engine_settings()
    if not force and not (int(s["esc_start"]) <= (now + UAE).hour < int(s["esc_end"])):
        return {"skipped": True, "reason": f"outside {int(s['esc_start']):02d}:00–{int(s['esc_end']):02d}:00 UAE", "escalated": 0}
    routings = {r["category"]: r async for r in db.ticket_routing_settings.find({}, {"_id": 0})}
    results, escalated = [], 0
    async for t in db.tickets.find({"status": {"$in": OPEN_FOR_ESCALATION}}, {"_id": 0, "attachments": 0, "setup_checklist": 0}):
        routing = routings.get(t.get("category"))
        if not routing or t.get("store_flow") is not None or (t.get("training") or {}).get("own"):  # pt.506 — store chain tickets escalate via ticket_store_flow · pt.628 — a training the planner started himself is no request to chase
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
        if (t.get("type_route") or {}).get("backup_id") and not t["type_route"].get("backup_at"):   # pt.638 — the issue type's backup comes first
            from routes.ticket_type_route import backup_due
            if await backup_due(t):
                results.append({**base, "due_level": target, "action": "none", "note": f"waits for the backup ({t['type_route'].get('backup_name')}) to get it first"})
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
        rows[0]["email"] = await escalation_mail(t, person["employee_id"], target, reason)   # pt.628
        for cid in cc_ids:
            rows.append(await _ping(cid, f"Ticket escalated · {t['ticket_id']}", f"Escalated to Level {target} ({person.get('employee_name')}): {reason}", "", "ticket_escalated_cc", t["ticket_id"], whatsapp=False))
        hop = {"level": target, "employee_id": person["employee_id"], "employee_name": person.get("employee_name"), "escalated_at": now.isoformat(), "after_days": day, "emergency": em, "reason": reason, "notified": rows}
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"status": "escalated", "escalation_level": target, "escalated_at": now, "updated_at": now}, "$push": {"escalation_history": hop}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "escalated", "old_value": t.get("status"), "new_value": "escalated",
                                             "performed_by": requested_by or "system", "performed_by_name": "Nishka One" if not requested_by else requested_by,
                                             "details": f"Level {target} — {person.get('employee_name')} notified. {reason}.{mail_said(rows[0])}", "created_at": now})
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "escalation", **base, "to_level": target, "to": person, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
        escalated += 1
        results.append({**base, "due_level": target, "action": "escalated", "to": person, "notified": rows})
    return {"checked": len(results), "escalated": escalated, "dry_run": dry_run, "ran_at": now.isoformat(), "results": results}


# ───────────────────────── pt.325 — reply nudges (emergency tickets silent for 4 working hours) ─────────────────────────
NUDGE_HOURS = 4
WORK_START, WORK_END = 9, 21


def working_hours_between(start: Optional[datetime], end: datetime, work_start: int = WORK_START, work_end: int = WORK_END) -> float:
    """Hours that fall inside the working window (default 09:00–21:00 UAE) between two instants."""
    if not start or end <= start:
        return 0.0
    s, e, total = start + UAE, end + UAE, 0.0
    day = s.replace(hour=0, minute=0, second=0, microsecond=0)
    while day < e:
        lo, hi = max(s, day + timedelta(hours=int(work_start))), min(e, day + timedelta(hours=int(work_end)))
        if hi > lo:
            total += (hi - lo).total_seconds() / 3600
        day += timedelta(days=1)
    return round(total, 2)


async def last_reply_at(ticket: dict) -> Optional[datetime]:
    """Last IT-side touch — a comment or status change by anyone but the requester, or the previous nudge (clock restarts)."""
    tid, creator = ticket["ticket_id"], str(ticket.get("created_by") or "")
    c = await db.ticket_comments.find_one({"ticket_id": tid, "created_by": {"$ne": creator}}, {"_id": 0, "created_at": 1}, sort=[("created_at", -1)])
    a = await db.ticket_activity.find_one({"ticket_id": tid, "action": {"$in": ["status_changed", "resolved", "assigned", "commented"]}, "performed_by": {"$nin": [creator, "system"]}}, {"_id": 0, "created_at": 1}, sort=[("created_at", -1)])
    nudges = ticket.get("reply_nudges") or []
    cands = [clock_start(ticket), _dt(c["created_at"]) if c else None, _dt(a["created_at"]) if a else None, _dt(nudges[-1]["at"]) if nudges else None]
    cands = [d for d in cands if d]
    return max(cands) if cands else None


async def run_reply_nudges(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Emergency ticket with no IT reply for 4 working hours (09–21 UAE) → assignee gets WhatsApp + in-app; repeats every
    4 silent working hours; from the 2nd nudge the category's Level 2 is copied; stops once the ticket leaves the open states."""
    now = _now()
    s = await engine_settings()
    ws, we, limit = int(s["work_start"]), int(s["work_end"]), float(s["nudge_hours"])
    if not force and not (ws <= (now + UAE).hour < we):
        return {"skipped": True, "reason": f"outside {ws:02d}:00–{we:02d}:00 UAE", "nudged": 0}
    routings = {r["category"]: r async for r in db.ticket_routing_settings.find({}, {"_id": 0})}
    results, nudged = [], 0
    async for t in db.tickets.find({"emergency": True, "status": {"$in": OPEN_FOR_ESCALATION}, "assigned_to": {"$nin": [None, ""]}}, {"_id": 0, "attachments": 0, "setup_checklist": 0}):
        last = await last_reply_at(t)
        silent = working_hours_between(last, now, ws, we)
        n = len(t.get("reply_nudges") or [])
        base = {"ticket_id": t["ticket_id"], "assigned_to": t.get("assigned_to"), "assigned_to_name": t.get("assigned_to_name"), "silent_hours": silent, "nudges_sent": n, "last_reply_at": last.isoformat() if last else None}
        if silent < limit:
            results.append({**base, "action": "none"})
            continue
        lvl2 = (routings.get(t.get("category")) or {}).get("level_2") or {}
        cc = [str(lvl2["employee_id"])] if n >= 1 and lvl2.get("employee_id") and str(lvl2["employee_id"]) != str(t.get("assigned_to")) else []
        if dry_run:
            results.append({**base, "action": "would_nudge", "nudge_no": n + 1, "cc": cc})
            continue
        hours = f"{silent:.0f} working hour{'s' if silent >= 1.5 else ''}"
        lead = f"No reply on emergency ticket {t['ticket_id']} for {hours}. {t.get('title')}. Please comment or update the status now."
        wa = f"⏰ Emergency ticket waiting for your reply · {_summary(t)} | {lead} | Open: {ticket_link(t['ticket_id'])}"
        rows = [await _ping(str(t["assigned_to"]), f"⏰ Reply needed · {t['ticket_id']}", lead, wa, "ticket_reply_nudge", t["ticket_id"])]
        for cid in cc:
            cc_lead = f"{t.get('assigned_to_name') or t.get('assigned_to')} has not replied on emergency ticket {t['ticket_id']} for {hours} (nudge #{n + 1}). {t.get('title')}."
            rows.append(await _ping(cid, f"⏰ No reply on emergency ticket · {t['ticket_id']}", cc_lead, f"⏰ FYI · {_summary(t)} | {cc_lead} | Open: {ticket_link(t['ticket_id'])}", "ticket_reply_nudge_cc", t["ticket_id"]))
        entry = {"n": n + 1, "at": now.isoformat(), "silent_hours": silent, "notified": rows}
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$push": {"reply_nudges": entry}, "$set": {"last_reply_nudge_at": now, "updated_at": now}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "reply_nudge", "performed_by": requested_by or "system", "performed_by_name": "Nishka One" if not requested_by else requested_by,
                                             "details": f"Nudge #{n + 1}: no reply for {hours} — {', '.join(r['name'] or r['employee_id'] for r in rows)} reminded", "created_at": now})
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "reply_nudge", **base, "nudge_no": n + 1, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
        nudged += 1
        results.append({**base, "action": "nudged", "nudge_no": n + 1, "notified": rows})
    return {"checked": len(results), "nudged": nudged, "dry_run": dry_run, "ran_at": now.isoformat(), "results": results}


# ───────────────────────── pt.325 — escalation plan (dates the requester can expect) + live board ─────────────────────────
BOARD_ROLES = {"director", "cluster_director", "zonal_director", "coo", "md", "chairman", "superadmin", "hod"}
CLOSED_STATES = ["resolved", "closed", "rejected"]


def _ddmm_date(d: Optional[datetime]) -> str:
    return (d + UAE).strftime("%d/%m/%Y") if d else ""


def escalation_plan(ticket: dict, routing: Optional[dict]) -> dict:
    """What the requester can expect: who resolves by when, and the dates Level 2 / Level 3 are informed if still open."""
    em = bool(ticket.get("emergency"))
    routing = routing or {}
    l1 = (routing.get("level_1") or {}).get("employee_name") or ticket.get("assigned_to_name") or "IT"
    if ticket.get("status") == "pending_approval":
        who = ticket.get("pending_approval_by_name") or "your manager"
        sf = ticket.get("store_flow") or {}
        rest = [s["name"] for s in (sf.get("steps") or [])[(sf.get("current") or 0) + 1:]]
        dept = ticket.get("routed_to_department") or "IT"
        return {"emergency": em, "steps": [], "sentence": f"Waiting for {who}'s approval" + (f", then {', '.join(rest)}" if rest else "") + f" — the {dept} clock starts the moment it is approved."}
    start = clock_start(ticket)
    lvl = int(ticket.get("escalation_level") or 1)
    closed = ticket.get("status") in CLOSED_STATES
    due = _dt(ticket.get("emergency_due")) if em else _dt(ticket.get("sla_resolution_due"))
    steps = [{"key": "resolve", "label": "Resolve within 1 day" if em else "Target resolution", "who": ticket.get("assigned_to_name") or l1, "at": due.isoformat() if due else None, "ddmm": _ddmm(due) if due else "", "done": closed}]
    ed = emergency_days(routing)
    tr = ticket.get("type_route") or {}
    if tr.get("backup_id") and not ticket.get("fixed_owner") and start:   # pt.638 — the issue type's backup, before Level 2 / 3
        if tr.get("backup_at"):
            steps.append({"key": "backup", "label": "Moved to the backup", "who": tr.get("backup_name"), "on": _ddmm(tr["backup_at"]), "done": True})
        elif str(ticket.get("assigned_to") or "") == str(tr.get("handler_id") or ""):
            acted = ticket["_handler_acted"] if "_handler_acted" in ticket else bool(ticket.get("first_response_at") or ticket.get("started_at"))
            on = start + timedelta(hours=float(tr.get("after_hours") or 24))
            steps.append({"key": "backup", "label": "Moves to the backup", "who": tr.get("backup_name"), "on": _ddmm(on), "done": False, "skipped": acted or closed})
            if not acted and not closed:
                start = on   # Level 2 / 3 count from the moment the backup gets it
    if ticket.get("store_flow") is not None:  # pt.506 — store chain: Tharique day 3 · Javeed day 5 (Sundays skipped)
        from routes.ticket_store_flow import plan_steps
        steps += plan_steps(ticket, closed)
    else:
        for n, key in ((2, "level_2"), (3, "level_3")):
            p = routing.get(key) or {}
            days = ed[f"{key}_days"] if em else int(p.get("escalate_after_days") or 0)
            if p.get("employee_id") and days and start:
                on = start + timedelta(days=days)
                steps.append({"key": key, "label": f"Level {n} informed", "who": p.get("employee_name"), "days": days, "on": _ddmm_date(on), "done": lvl >= n, "skipped": closed and lvl < n})
    parts = [f"{steps[0]['who']} resolves by {steps[0]['ddmm']}" if steps[0]["ddmm"] else f"{steps[0]['who']} is on it"]
    later = [s for s in steps[1:] if s["key"] != "backup"]
    parts += [f"moved to {s['who']} {s['on']}" if s.get("done") else f"moves to {s['who']} {s['on']} if not started" for s in steps[1:] if s["key"] == "backup" and not s.get("skipped")]
    parts += [f"{s['who']} informed {s['on']}" for s in later]
    out = {"emergency": em, "steps": steps, "sentence": " · ".join(parts) + (" if still open" if later and not closed else "")}
    cover = tr.get("cover_for")   # pt.639 — away cover: whose ticket this would have been
    if cover and not closed and str(ticket.get("assigned_to") or "") == str(tr.get("handler_id") or ""):
        from routes.ticket_type_route import dmy
        out["cover"] = f"{cover.get('name')} is on leave until {dmy(cover.get('until') or '')} — {ticket.get('assigned_to_name')} has it instead."
    return out


async def escalation_plan_for(ticket: dict) -> dict:
    routing = await db.ticket_routing_settings.find_one({"category": ticket.get("category")}, {"_id": 0})
    if ticket.get("store_flow") is not None:
        from routes.ticket_store_flow import get_settings
        await get_settings()  # fresh escalation steps / names for the plan strip
    tr = ticket.get("type_route") or {}
    if tr.get("backup_id") and not tr.get("backup_at"):   # pt.638 — has the first person done anything on it yet?
        from routes.ticket_type_route import backup_due
        ticket = {**ticket, "_handler_acted": not await backup_due(ticket)}
    return escalation_plan(ticket, routing)


async def board_access(actor: dict) -> bool:
    """Admins, leadership (directors / COO / MD / chairman / HODs), the IT head and anyone named in a routing chain."""
    from helpers.session_auth import actor_rank
    from routes.ticket_setup import is_it_head
    eid = str(actor.get("employee_id") or "")
    if actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() in BOARD_ROLES or await is_it_head(eid):
        return True
    return bool(await db.ticket_routing_settings.find_one({"$or": [{f"level_{n}.employee_id": eid} for n in (1, 2, 3)] + [{"level_1_more.employee_id": eid}]}, {"_id": 1}))


def sla_state(t: dict, now: Optional[datetime] = None) -> Optional[dict]:
    from routes.ticket_jobs import sla_state as _s
    return _s(t, now or _now())


async def _board_row(t: dict, routings: dict, now: datetime, s: Optional[dict] = None) -> dict:
    s = s or DEFAULT_ENGINE
    em = bool(t.get("emergency"))
    due = _dt(t.get("emergency_due"))
    open_ = t.get("status") not in CLOSED_STATES
    last = await last_reply_at(t) if em and open_ else None
    informed = [{"level": h.get("level"), "employee_id": h.get("employee_id"), "name": h.get("employee_name"), "at": h.get("escalated_at"), "ddmm": _ddmm(h.get("escalated_at")), "reason": h.get("reason"),
                 "via": ", ".join(f"{r.get('name') or r.get('employee_id')} ({' + '.join([c for c, k in (('WhatsApp', 'whatsapp'), ('e-mail', 'email')) if r.get(k) in ('sent', 'suppressed')] + ['app'])})" for r in (h.get("notified") or []))}
                for h in (t.get("escalation_history") or []) if (h.get("level") or 1) > 1]
    nudges = [{"n": x.get("n"), "at": x.get("at"), "ddmm": _ddmm(x.get("at")), "to": ", ".join(r.get("name") or r.get("employee_id") for r in (x.get("notified") or []))} for x in (t.get("reply_nudges") or [])]
    return {"ticket_id": t["ticket_id"], "title": t.get("title"), "store": t.get("store_name") or t.get("store_id"), "type_name": t.get("type_name"), "category": t.get("category"), "priority": t.get("priority"), "status": t.get("status"),
            "emergency": em, "emergency_due": t.get("emergency_due"), "emergency_due_ddmm": _ddmm(due), "overdue": bool(em and open_ and due and due < now),
            "created_by_name": t.get("created_by_name"), "created_at": _dt(t.get("created_at")).isoformat() if _dt(t.get("created_at")) else None, "assigned_to": t.get("assigned_to"), "assigned_to_name": t.get("assigned_to_name"),
            "days_open": days_open(t, now) if open_ else None, "escalation_level": int(t.get("escalation_level") or 1), "informed": informed, "nudges": nudges,
            "silent_hours": working_hours_between(last, now, int(s["work_start"]), int(s["work_end"])) if last else None, "last_reply_at": last.isoformat() if last else None,
            "reopen_count": int(t.get("reopen_count") or 0), "follow_up_of": t.get("follow_up_of"),
            "sla": sla_state(t, now),
            "resolved_at": _dt(t.get("resolved_at")).isoformat() if _dt(t.get("resolved_at")) else None, "plan": escalation_plan(t, routings.get(t.get("category")))}


@router.get("/board")
async def escalation_board(request: Request):
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    from helpers.module_gate import module_on   # pt.628 — its own Permission Center line (IT, directors and management by default; a tick adds others)
    if not await module_on(str(actor.get("employee_id") or ""), "escalation_board"):
        raise HTTPException(status_code=403, detail="The escalation board is for IT, directors and management — the admin can tick it for others in the Permission Center")
    # pt.400 — Permission Center decides: no Helpdesk module → no board (the Home card hides itself on 403)
    from helpers.permissions import verify_permission as _rbac_ok
    if not await _rbac_ok(str(actor.get("employee_id") or ""), "helpdesk", "view"):
        raise HTTPException(status_code=403, detail="Helpdesk is not enabled for you (Permission Center)")
    now = _now()
    s = await engine_settings()
    from routes.ticket_store_flow import get_settings as _sf_settings
    await _sf_settings()
    routings = {r["category"]: r async for r in db.ticket_routing_settings.find({}, {"_id": 0})}
    flag = {"$or": [{"emergency": True}, {"escalation_level": {"$gt": 1}}, {"status": "escalated"}, {"sla_breach.at": {"$exists": True}}]}
    proj = {"_id": 0, "attachments": 0, "setup_checklist": 0, "description": 0}
    open_rows = [await _board_row(t, routings, now, s) async for t in db.tickets.find({"status": {"$nin": CLOSED_STATES}, **flag}, proj).sort("created_at", 1)]
    open_rows.sort(key=lambda r: (not r["overdue"], -r["escalation_level"], not r["emergency"], r["created_at"] or ""))
    since = now - timedelta(days=7)
    closed_rows = [await _board_row(t, routings, now, s) async for t in db.tickets.find({"status": {"$in": CLOSED_STATES}, "updated_at": {"$gte": since}, **flag}, proj).sort("updated_at", -1).limit(10)]
    counts = {"open": len(open_rows), "emergency": sum(1 for r in open_rows if r["emergency"]), "overdue": sum(1 for r in open_rows if r["overdue"]),
              "level_2": sum(1 for r in open_rows if r["escalation_level"] == 2), "level_3": sum(1 for r in open_rows if r["escalation_level"] >= 3),
              "silent": sum(1 for r in open_rows if (r["silent_hours"] or 0) >= float(s["nudge_hours"])), "sla_breached": sum(1 for r in open_rows if (r.get("sla") or {}).get("breached")), "closed_7d": len(closed_rows)}
    return {"as_of": now.isoformat(), "counts": counts, "tickets": open_rows, "recent_closed": closed_rows, "rule": _rule_text(s)}


def _rule_text(s: dict) -> str:
    return (f"Emergency = resolve within {EMERGENCY_HOURS} h · reply nudge after {s['nudge_hours']:g} silent working hours ({int(s['work_start']):02d}–{int(s['work_end']):02d} UAE), "
            f"Level 2 copied from the 2nd nudge · escalations hourly {int(s['esc_start']):02d}–{int(s['esc_end']):02d} UAE per Ticket Routing day counts · Level 1 stays the owner"
            + (f" · SLA breach (non-emergency) → assignee + requester told, Level 2 copied after {s['sla_cc_hours']:g} h" if s.get("sla_alerts_enabled", True) else ""))


# ───────────────────────── pt.326 — Monday helpdesk digest ─────────────────────────
def _hours(a, b) -> Optional[float]:
    da, db_ = _dt(a), _dt(b)
    return round((db_ - da).total_seconds() / 3600, 1) if da and db_ and db_ >= da else None


async def digest_data(start: datetime, end: datetime) -> dict:
    """Previous Mon–Sun: raised / emergency / escalations / nudges / resolved + avg resolution, per store and overall."""
    q = {"$or": [{"created_at": {"$gte": start, "$lt": end}}, {"resolved_at": {"$gte": start, "$lt": end}}, {"escalated_at": {"$gte": start, "$lt": end}}, {"last_reply_nudge_at": {"$gte": start, "$lt": end}}]}
    proj = {"_id": 0, "ticket_id": 1, "store_id": 1, "store_name": 1, "created_at": 1, "resolved_at": 1, "emergency": 1, "escalation_history": 1, "reply_nudges": 1, "status": 1, "escalation_level": 1, "category": 1}
    stores: dict = {}
    tot = {"raised": 0, "emergency": 0, "escalations": 0, "level_3": 0, "nudges": 0, "resolved": 0, "res_hours": [], "em_res_hours": []}

    def st(t):
        key = t.get("store_name") or t.get("store_id") or "—"
        return stores.setdefault(key, {"store": key, "raised": 0, "emergency": 0, "escalations": 0, "resolved": 0, "res_hours": []})
    in_win = lambda v: (lambda d: bool(d and start <= d < end))(_dt(v))  # noqa: E731
    async for t in db.tickets.find(q, proj):
        row = st(t)
        if in_win(t.get("created_at")):
            tot["raised"] += 1; row["raised"] += 1
            if t.get("emergency"):
                tot["emergency"] += 1; row["emergency"] += 1
        hops = [h for h in (t.get("escalation_history") or []) if (h.get("level") or 1) > 1 and in_win(h.get("escalated_at"))]
        tot["escalations"] += len(hops); row["escalations"] += len(hops)
        tot["level_3"] += sum(1 for h in hops if h.get("level") == 3)
        tot["nudges"] += sum(1 for x in (t.get("reply_nudges") or []) if in_win(x.get("at")))
        if in_win(t.get("resolved_at")):
            tot["resolved"] += 1; row["resolved"] += 1
            h = _hours(t.get("created_at"), t.get("resolved_at"))
            if h is not None:
                tot["res_hours"].append(h); row["res_hours"].append(h)
                if t.get("emergency"):
                    tot["em_res_hours"].append(h)
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731
    open_flag = {"status": {"$nin": CLOSED_STATES}, "$or": [{"emergency": True}, {"escalation_level": {"$gt": 1}}]}
    open_em = await db.tickets.count_documents({**open_flag, "emergency": True})
    open_esc = await db.tickets.count_documents({**open_flag, "escalation_level": {"$gt": 1}})
    rows = sorted(({**r, "avg_res_h": avg(r.pop("res_hours"))} for r in stores.values()), key=lambda r: (-r["emergency"], -r["escalations"], -r["raised"]))
    return {"from": (start + UAE).strftime("%d/%m/%Y"), "to": (end + UAE - timedelta(seconds=1)).strftime("%d/%m/%Y"), "raised": tot["raised"], "emergency": tot["emergency"], "escalations": tot["escalations"], "level_3": tot["level_3"],
            "nudges": tot["nudges"], "resolved": tot["resolved"], "avg_res_h": avg(tot["res_hours"]), "em_avg_res_h": avg(tot["em_res_hours"]),
            "within_1_day_pct": round(100 * sum(1 for h in tot["res_hours"] if h <= 24) / len(tot["res_hours"])) if tot["res_hours"] else None,
            "open_emergency": open_em, "open_escalated": open_esc, "stores": rows}


def digest_text(d: dict) -> str:
    h = lambda v: f"{v:g} h" if v is not None else "—"  # noqa: E731
    lines = [f"🛠️ Weekly Helpdesk digest · {d['from']}–{d['to']}",
             f"Raised {d['raised']} · emergency {d['emergency']} · escalations {d['escalations']} (Level 3: {d['level_3']}) · reply nudges {d['nudges']}",
             f"Resolved {d['resolved']} · avg resolution {h(d['avg_res_h'])} · emergencies {h(d['em_avg_res_h'])}" + (f" · within 1 day {d['within_1_day_pct']}%" if d['within_1_day_pct'] is not None else ""),
             f"Still open now: {d['open_emergency']} emergency · {d['open_escalated']} escalated"]
    if d["stores"]:
        lines.append("Per store:")
        lines += [f"• {r['store']} — {r['raised']} raised · {r['emergency']} emergency · {r['escalations']} escalation{'s' if r['escalations'] != 1 else ''} · avg {h(r['avg_res_h'])}" for r in d["stores"][:10]]
    else:
        lines.append("No helpdesk activity last week.")
    lines.append(f"Board: {_app_url()}/tickets/escalation-board")
    return "\n".join(lines)


async def run_helpdesk_digest(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Monday at digest_hour_uae (once per ISO week): WhatsApp + in-app summary of the previous Mon–Sun to digest_recipient_ids."""
    now = _now()
    s = await engine_settings()
    uae = now + UAE
    week = f"{uae.isocalendar()[0]}-W{uae.isocalendar()[1]:02d}"
    if not force:
        if not s["digest_enabled"]:
            return {"skipped": True, "reason": "digest disabled"}
        if uae.weekday() != 0 or uae.hour != int(s["digest_hour_uae"]):
            return {"skipped": True, "reason": "not Monday digest hour"}
        if s.get("digest_last_week") == week:
            return {"skipped": True, "reason": "already sent this week"}
    this_mon = (uae - timedelta(days=uae.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = this_mon - timedelta(days=7) - UAE, this_mon - UAE
    data = await digest_data(start, end)
    text = digest_text(data)
    recipients = [str(x) for x in (s["digest_recipient_ids"] or [])]
    if dry_run:
        from routes.ticket_jobs import digest_rows
        xl_rows = await digest_rows(start, end)
        return {"dry_run": True, "week": week, "recipients": recipients, "data": data, "text": text, "excel_rows": len(xl_rows), "email_to": [str(x) for x in (s.get("digest_email_ids") or [])],
                "schedule": f"Every Monday {int(s['digest_hour_uae']):02d}:00 UAE" + ("" if s["digest_enabled"] else " (disabled)")}
    rows = [await _ping(eid, f"Weekly Helpdesk digest · {data['from']}–{data['to']}", f"{data['raised']} raised · {data['emergency']} emergency · {data['escalations']} escalations · avg resolution {data['avg_res_h'] or '—'} h", text, "helpdesk_weekly_digest", f"digest-{week}", reference_type="helpdesk_digest") for eid in recipients]
    from routes.ticket_jobs import send_digest_email
    email = await send_digest_email(data, text, start, end, s)
    await db[SETTINGS_COL].update_one({"key": "main"}, {"$set": {"digest_last_week": week, "digest_last_sent_at": now.isoformat()}, "$setOnInsert": {"key": "main"}}, upsert=True)
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "digest", "ticket_id": None, "week": week, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows, "email": email, "summary": text.split("\n")[1]})
    return {"sent": len(rows), "week": week, "notified": rows, "email": email, "text": text, "data": data}


async def _loop():
    logger.info("[ticket-escalation] hourly helpdesk scheduler started (escalations · reply nudges · Monday digest · daily plan · confirmation nudges)")
    await asyncio.sleep(180)
    while True:
        from routes.ticket_jobs import run_confirmation_nudges, run_daily_plans, run_monthly_scorecards, run_sla_checks
        from routes.ticket_payment import run_pm_register
        from routes.ticket_store_flow import run_store_flow_escalations
        from routes.approval_engine import run_reminders as run_approval_reminders  # pt.508 — e-mail-only approval reminders, every module
        from routes.mistake_fines import run_mistake_alerts, run_mistakes_summary, run_mistakes_weekly   # pt.595/596 — Monday e-mails · a message on every mistake
        from routes.ticket_approver_alerts import mail_waiting_once   # pt.625 — once: approval e-mail to every approver + the tickets waiting now
        from routes.ticket_handler_mail import run_handler_reminders   # pt.627 — a reminder e-mail every 24 hours until the handler reacts
        from routes.ticket_type_route import run_backup_handover   # pt.638 — untouched within the issue type's hours → its backup (before Level 2 / 3)
        from routes.service_desk import run_response_sla   # Service Desk — first reply overdue for its priority → the handler is told once
        for job in (run_backup_handover, run_response_sla, run_ticket_escalations, run_reply_nudges, run_helpdesk_digest, run_daily_plans, run_confirmation_nudges, run_sla_checks, run_monthly_scorecards, run_pm_register, run_store_flow_escalations, run_approval_reminders,
                    run_mistakes_weekly, run_mistakes_summary, run_mistake_alerts, mail_waiting_once, run_handler_reminders):
            try:
                res = await job()
                hits = {k: res[k] for k in ("escalated", "nudged", "sent", "auto_closed", "breached", "copied", "moved") if res.get(k)}
                if hits:
                    logger.info("[ticket-escalation] %s → %s", job.__name__, hits)
            except Exception as e:  # noqa: BLE001
                logger.warning("[ticket-escalation] %s failed: %s", job.__name__, e)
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
    nudges = await run_reply_nudges(force=True, dry_run=True)
    recent = await db[LOG].find({}, {"_id": 0}).sort("at", -1).limit(20).to_list(20)
    rules = []
    async for r in db.ticket_routing_settings.find({}, {"_id": 0}):
        ed = emergency_days(r)
        from routes.ticket_type_route import level_1_people   # pt.639 — every Level 1 person of the department
        rules.append({"category": r["category"], "level_1": ", ".join(p["name"] for p in level_1_people(r)) or None, "level_2": (r.get("level_2") or {}).get("employee_name"), "level_2_days": (r.get("level_2") or {}).get("escalate_after_days"),
                      "level_3": (r.get("level_3") or {}).get("employee_name"), "level_3_days": (r.get("level_3") or {}).get("escalate_after_days"), "emergency_level_2_days": ed["level_2_days"], "emergency_level_3_days": ed["level_3_days"]})
    s = await engine_settings()
    return {"rule": f"hourly {int(s['esc_start']):02d}:00–{int(s['esc_end']):02d}:00 UAE · day counts per category from Ticket Routing · emergency tickets use the emergency day counts · Level-1 assignee stays the owner",
            "nudge_rule": f"emergency tickets silent for {s['nudge_hours']:g} working hours ({int(s['work_start']):02d}–{int(s['work_end']):02d} UAE) → assignee reminded (WhatsApp + in-app), repeats every {s['nudge_hours']:g} h, Level 2 copied from the 2nd nudge",
            "digest_rule": f"Every Monday {int(s['digest_hour_uae']):02d}:00 UAE to {', '.join(s['digest_recipient_ids'])}" + ("" if s["digest_enabled"] else " (disabled)") + (f" · last sent {s['digest_last_week']}" if s.get("digest_last_week") else "") + f" · Excel e-mail to {', '.join(s.get('digest_email_ids') or []) or 'nobody'}",
            "daily_plan_rule": f"Daily plan {', '.join(['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][int(d)] for d in s['daily_plan_days'])} at {int(s['daily_plan_hour_uae']):02d}:00 UAE to every assignee with open tickets" + ("" if s["daily_plan_enabled"] else " (disabled)"),
            "trend_rule": f"{int(s['trend_threshold'])}+ reopens/follow-ups of the same issue type at one store within {int(s['trend_window_days'])} days → Level 2 + Level 3 told once per window",
            "confirm_rule": "store confirmation: 3 days store (daily) → 3 days store head (daily) → store manager + store head fined, Mr. Javeed + picked people (daily) · stays open until they confirm",
            "backup_rule": __import__("routes.ticket_type_route", fromlist=["RULE"]).RULE,
            "sla_rule": f"non-emergency ticket past its SLA → assignee WhatsApp + in-app, requester in-app; still open {s['sla_cc_hours']:g} h later → Level 2 copied" + ("" if s.get("sla_alerts_enabled", True) else " (disabled)"),
            "pm_rule": f"payment-mode corrections (ITH017): Store Head approves same-day, Director approves older / Store Head's own; owner {s.get('pm_owner_id') or 'IT Level 1'}; Finance {', '.join(s.get('pm_finance_ids') or ['107'])} copied; weekly register day {int(s.get('pm_register_day', 0))} {int(s.get('pm_register_hour_uae', 9)):02d}:00 UAE → {', '.join(s.get('pm_register_ids') or ['107', '007'])}" + ("" if s.get("pm_register_enabled", True) else " (register disabled)"),
            "scorecard_rule": f"monthly store scorecard on day {int(s['scorecard_day'])} at {int(s['scorecard_hour_uae']):02d}:00 UAE → store manager + director per store (WhatsApp + in-app); all-stores version to {', '.join(s['digest_recipient_ids'])} + Excel e-mail to {', '.join(s.get('digest_email_ids') or []) or 'nobody'}" + ("" if s.get("scorecard_enabled", True) else " (disabled)") + (f" · last sent {s['scorecard_last_month']}" if s.get("scorecard_last_month") else ""),
            "pm_repeat_rule": f"{int(s.get('pm_repeat_threshold', 3))}+ payment-mode corrections by the same cashier within {int(s.get('pm_repeat_window_days', 30))} days → Store Head (Director when the cashier is the Store Head) + Finance told once per window",
            "rating_rule": f"store rates the fix 1–5 in one tap (WhatsApp links + app) when confirming, or up to {int(s.get('rating_days', 14))} days after closing; ≤ {int(s.get('low_rating_max', 2))} stars → category Level 2 copied; averages on the monthly scorecard",
            "rules": rules, "pending": [r for r in preview["results"] if r["action"] == "would_escalate"], "open_checked": preview["checked"],
            "pending_nudges": [r for r in nudges["results"] if r["action"] == "would_nudge"], "emergency_checked": nudges["checked"], "recent": recent}


# ───────────────────────── pt.326 — engine settings (Portal → Ticket Routing) + digest run ─────────────────────────
class QuickReplyIn(BaseModel):
    key: Optional[str] = None
    label: str
    status: str = "none"


class EngineSettingsIn(BaseModel):
    nudge_hours: Optional[float] = None
    work_start: Optional[int] = None
    work_end: Optional[int] = None
    esc_start: Optional[int] = None
    esc_end: Optional[int] = None
    digest_enabled: Optional[bool] = None
    digest_hour_uae: Optional[int] = None
    digest_recipient_ids: Optional[List[str]] = None
    quick_replies: Optional[List[QuickReplyIn]] = None
    reopen_days: Optional[int] = None
    digest_email_ids: Optional[List[str]] = None
    daily_plan_enabled: Optional[bool] = None
    daily_plan_hour_uae: Optional[int] = None
    daily_plan_days: Optional[List[int]] = None
    trend_threshold: Optional[int] = None
    trend_window_days: Optional[int] = None
    confirm_nudge_hours: Optional[float] = None
    confirm_auto_close_days: Optional[int] = None
    sla_alerts_enabled: Optional[bool] = None
    sla_cc_hours: Optional[float] = None
    scorecard_enabled: Optional[bool] = None
    scorecard_day: Optional[int] = None
    scorecard_hour_uae: Optional[int] = None
    pm_owner_id: Optional[str] = None
    pm_finance_ids: Optional[List[str]] = None
    pm_inform_ids: Optional[List[str]] = None  # pt.538 — told (in-app) each time a payment-mode correction reaches its owner
    pm_register_ids: Optional[List[str]] = None
    pm_register_enabled: Optional[bool] = None
    pm_register_day: Optional[int] = None
    pm_register_hour_uae: Optional[int] = None
    pm_modes: Optional[List[str]] = None
    pm_repeat_threshold: Optional[int] = None
    pm_repeat_window_days: Optional[int] = None
    rating_days: Optional[int] = None
    low_rating_max: Optional[int] = None
    approval_email_scope: Optional[str] = None   # pt.595 — "store_head" | "everyone"
    store_head_whatsapp: Optional[bool] = None


async def _recipient_names(ids: list) -> list:
    out = []
    async for u in db.users.find({"employee_id": {"$in": [str(x) for x in ids]}}, {"_id": 0, "employee_id": 1, "name": 1}):
        out.append({"employee_id": u["employee_id"], "name": u.get("name")})
    return out


@router.get("/settings")
async def get_engine_settings(request: Request):
    """Any signed-in user (the app needs quick replies + reopen window); editing is admin-only."""
    from helpers.session_auth import current_actor, actor_rank
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    s = await engine_settings()
    return {**s, "digest_recipients": await _recipient_names(s["digest_recipient_ids"]), "digest_email_recipients": await _recipient_names(s.get("digest_email_ids") or []),
            "quick_reply_statuses": QUICK_REPLY_STATUSES, "can_edit": actor_rank(actor) >= 1000}


@router.put("/settings")
async def put_engine_settings(body: EngineSettingsIn, request: Request):
    from helpers.session_auth import current_actor, actor_rank
    actor = dict(current_actor(request) or {})
    if not actor or actor_rank(actor) < 1000:
        raise HTTPException(status_code=403, detail="Only admins can change the helpdesk engine settings")
    cur = await engine_settings()
    new = {k: cur[k] for k in DEFAULT_ENGINE}
    if body.nudge_hours is not None:
        new["nudge_hours"] = float(body.nudge_hours)
    if body.confirm_nudge_hours is not None:
        new["confirm_nudge_hours"] = float(body.confirm_nudge_hours)
    if body.sla_cc_hours is not None:
        new["sla_cc_hours"] = float(body.sla_cc_hours)
    for k in ("work_start", "work_end", "esc_start", "esc_end", "digest_hour_uae", "reopen_days", "daily_plan_hour_uae", "trend_threshold", "trend_window_days", "confirm_auto_close_days", "scorecard_day", "scorecard_hour_uae", "pm_register_day", "pm_register_hour_uae",
              "pm_repeat_threshold", "pm_repeat_window_days", "rating_days", "low_rating_max"):
        v = getattr(body, k)
        if v is not None:
            new[k] = int(v)
    if body.approval_email_scope is not None:
        if body.approval_email_scope not in ("store_head", "everyone"):
            raise HTTPException(status_code=400, detail="Approval e-mail goes to 'store_head' or 'everyone'")
        new["approval_email_scope"] = body.approval_email_scope
    for k in ("digest_enabled", "daily_plan_enabled", "sla_alerts_enabled", "scorecard_enabled", "pm_register_enabled", "store_head_whatsapp"):
        v = getattr(body, k)
        if v is not None:
            new[k] = bool(v)
    if body.daily_plan_days is not None:
        days = sorted({int(d) for d in body.daily_plan_days if 0 <= int(d) <= 6})
        if not days:
            raise HTTPException(status_code=400, detail="Pick at least one day for the daily plan")
        new["daily_plan_days"] = days
    if body.pm_owner_id is not None:
        oid = body.pm_owner_id.strip()
        if oid and not await db.users.find_one({"employee_id": oid, "is_active": {"$ne": False}}, {"_id": 1}):
            raise HTTPException(status_code=400, detail=f"Unknown or inactive employee id: {oid}")
        new["pm_owner_id"] = oid or None
    if body.pm_modes is not None:
        modes, seen = [], set()
        for m in body.pm_modes:
            m = str(m).strip()[:40]
            if m and m.lower() not in seen:
                seen.add(m.lower())
                modes.append(m)
        if len(modes) < 2:
            raise HTTPException(status_code=400, detail="Keep at least two payment modes")
        new["pm_modes"] = modes
    for fld in ("digest_recipient_ids", "digest_email_ids", "pm_finance_ids", "pm_inform_ids", "pm_register_ids"):
        val = getattr(body, fld)
        if val is not None:
            ids = [str(x).strip() for x in val if str(x).strip()]
            found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
            missing = [x for x in ids if x not in found]
            if missing:
                raise HTTPException(status_code=400, detail=f"Unknown or inactive employee id(s): {', '.join(missing)}")
            new[fld] = ids
    if body.quick_replies is not None:
        qrs, seen = [], set()
        for q in body.quick_replies[:6]:
            label = (q.label or "").strip()[:40]
            if not label:
                continue
            status = (q.status or "none").strip()
            if status not in QUICK_REPLY_STATUSES:
                raise HTTPException(status_code=400, detail=f"Quick reply '{label}': unknown action '{status}'")
            key = (q.key or "").strip() or ("qr_" + "".join(ch if ch.isalnum() else "_" for ch in label.lower())[:30])
            if key in seen:
                raise HTTPException(status_code=400, detail=f"Duplicate quick reply '{label}'")
            seen.add(key)
            qrs.append({"key": key, "label": label, "status": status})
        if not qrs:
            raise HTTPException(status_code=400, detail="Keep at least one quick reply")
        new["quick_replies"] = qrs
    if not (0.5 <= new["nudge_hours"] <= 24):
        raise HTTPException(status_code=400, detail="Silence limit must be between 0.5 and 24 hours")
    for a, b, what in (("work_start", "work_end", "Working hours"), ("esc_start", "esc_end", "Escalation window")):
        if not (0 <= new[a] < new[b] <= 24):
            raise HTTPException(status_code=400, detail=f"{what}: start must be before end (0–24)")
    if not (0 <= new["digest_hour_uae"] <= 23) or not (0 <= new["daily_plan_hour_uae"] <= 23):
        raise HTTPException(status_code=400, detail="Digest / daily-plan hour must be 0–23")
    if not (1 <= new["reopen_days"] <= 14):
        raise HTTPException(status_code=400, detail="Reopen window must be 1–14 days")
    if not (2 <= new["trend_threshold"] <= 20) or not (7 <= new["trend_window_days"] <= 120):
        raise HTTPException(status_code=400, detail="Trend alert: threshold 2–20 repeats within 7–120 days")
    if not (1 <= new["confirm_nudge_hours"] <= 72) or not (1 <= new["confirm_auto_close_days"] <= 30):
        raise HTTPException(status_code=400, detail="Confirmation reminder: 1–72 h, auto-close 1–30 days")
    if not (1 <= new["sla_cc_hours"] <= 168):
        raise HTTPException(status_code=400, detail="SLA breach: Level 2 copy must be 1–168 h after the breach")
    if not (1 <= new["scorecard_day"] <= 28) or not (0 <= new["scorecard_hour_uae"] <= 23):
        raise HTTPException(status_code=400, detail="Monthly scorecard: day 1–28, hour 0–23")
    if not (0 <= new["pm_register_day"] <= 6) or not (0 <= new["pm_register_hour_uae"] <= 23):
        raise HTTPException(status_code=400, detail="Payment-corrections register: day 0 (Mon) – 6 (Sun), hour 0–23")
    if not (2 <= new["pm_repeat_threshold"] <= 20) or not (7 <= new["pm_repeat_window_days"] <= 120):
        raise HTTPException(status_code=400, detail="Repeat-offender alert: 2–20 corrections within 7–120 days")
    if not (1 <= new["rating_days"] <= 60) or not (1 <= new["low_rating_max"] <= 3):
        raise HTTPException(status_code=400, detail="Rating: window 1–60 days, low rating ≤ 1–3 stars")
    now = _now().isoformat()
    await db[SETTINGS_COL].update_one({"key": "main"}, {"$set": {**new, "updated_at": now, "updated_by": str(actor.get("employee_id") or "")}, "$setOnInsert": {"key": "main"}}, upsert=True)
    return await get_engine_settings(request)


@router.post("/digest/run-now")
async def digest_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    return await run_helpdesk_digest(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@router.post("/run-now")
async def escalation_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    from routes.ticket_type_route import run_backup_handover   # pt.638 — the backup step runs first, as in the hourly check
    backup = await run_backup_handover(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))
    return {**await run_ticket_escalations(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or "")), "backup": backup}


@router.post("/nudges/run-now")
async def nudges_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    return await run_reply_nudges(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@router.post("/store-flow/run-now")
async def store_flow_run_now(body: RunIn, request: Request):
    await _gate(request)
    from routes.ticket_store_flow import run_store_flow_escalations
    return await run_store_flow_escalations(force=True, dry_run=bool(body.dry_run))


async def _store_flow_payload(actor: dict) -> dict:
    from routes.ticket_store_flow import can_edit, get_settings
    from routes.tickets import get_categories_from_db
    s = await get_settings()
    cats = [{"category_id": k, "name": v.get("name") or k} for k, v in (await get_categories_from_db()).items()]
    return {"settings": {k: s[k] for k in ("categories", "arrival_ids", "escalation", "skip_sundays")}, "names": s["names"], "meta": s["meta"],
            "categories": cats, "can_edit": await can_edit(actor)}


@router.get("/store-flow/settings")
async def store_flow_settings(request: Request):
    """pt.507 — portal 'Store Ticket Escalation': admins, leadership, IT head and routing people can view; admins + 007 edit."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    if not await board_access(actor):
        raise HTTPException(status_code=403, detail="Store ticket escalation settings are for admins, directors and the helpdesk team")
    return await _store_flow_payload(actor)


@router.put("/store-flow/settings")
async def store_flow_settings_save(body: dict, request: Request):
    from helpers.session_auth import current_actor
    from routes.ticket_store_flow import save_settings
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    await save_settings(body, actor)
    return await _store_flow_payload(actor)
