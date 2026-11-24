"""pt.327 — Helpdesk jobs: Monday digest Excel e-mail · 09:00 daily plan per assignee · reopen-trend alert (same store + type ×N in 30 d)
· store-confirmation nudges with auto-close. Hours / days / thresholds live in engine_settings() (Portal → Ticket Routing)."""
import io
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel

from database import db
from routes.ticket_escalation import (CLOSED_STATES, LOG, OPEN_FOR_ESCALATION, SETTINGS_COL, UAE, _app_url, _ddmm, _dt, _gate, _now,
                                      _ping, _summary, days_open, engine_settings, ticket_link)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tickets/escalation", tags=["Tickets"])
TREND_COL = "ticket_trend_alerts"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class RunIn(BaseModel):
    dry_run: Optional[bool] = False


def _h(a, b) -> Optional[float]:
    da, dbb = _dt(a), _dt(b)
    return round((dbb - da).total_seconds() / 3600, 1) if da and dbb and dbb >= da else None


# ───────────────────────── digest Excel + e-mail ─────────────────────────
async def digest_rows(start: datetime, end: datetime) -> list:
    q = {"$or": [{"created_at": {"$gte": start, "$lt": end}}, {"resolved_at": {"$gte": start, "$lt": end}}, {"closed_at": {"$gte": start, "$lt": end}}, {"escalated_at": {"$gte": start, "$lt": end}}]}
    rows = []
    async for t in db.tickets.find(q, {"_id": 0, "attachments": 0, "setup_checklist": 0, "description": 0}).sort("created_at", 1):
        rows.append({"Ticket": t.get("ticket_id"), "Store": t.get("store_name") or t.get("store_id"), "Category": t.get("category"), "Type": t.get("type_name"), "Emergency": "Yes" if t.get("emergency") else "",
                     "Priority": t.get("priority"), "Status": t.get("status"), "Raised by": t.get("created_by_name"), "Owner": t.get("assigned_to_name"),
                     "Raised (UAE)": _ddmm(t.get("created_at")), "Assigned (UAE)": _ddmm(t.get("first_assigned_at") or t.get("assigned_at")), "Resolved (UAE)": _ddmm(t.get("resolved_at")), "Closed (UAE)": _ddmm(t.get("closed_at")),
                     "Resolution hours": _h(t.get("created_at"), t.get("resolved_at")), "Within 1 day": ("Yes" if (_h(t.get("created_at"), t.get("resolved_at")) or 99) <= 24 else "No") if t.get("resolved_at") else "",
                     "Escalation level": int(t.get("escalation_level") or 1), "Escalations": sum(1 for h in (t.get("escalation_history") or []) if (h.get("level") or 1) > 1),
                     "Reply nudges": len(t.get("reply_nudges") or []), "Reopens": int(t.get("reopen_count") or 0), "Follow-ups": len(t.get("follow_ups") or []), "Follow-up of": t.get("follow_up_of") or "",
                     "Store confirmed": "Timeout" if t.get("confirm_mode") == "timeout" else ("Yes" if t.get("store_confirmed") else ""), "Rating": t.get("store_rating") or "", "Rating comment": (t.get("store_feedback") or "")[:200],
                     "Low-rating follow-up": (lambda fu: f"{fu.get('by_name')} called {fu.get('at_ddmm')}" + (f" — {fu.get('note')}" if fu.get("note") else "") if fu else ("pending" if t.get("low_rating_alert") else ""))((t.get("low_rating_alert") or {}).get("follow_up"))})
    return rows


def digest_excel(rows: list, data: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Tickets"
    heads = list(rows[0].keys()) if rows else ["Ticket", "Store", "Type", "Emergency", "Raised (UAE)", "Resolved (UAE)", "Resolution hours"]
    ws.append(heads)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="7F1D1D")
        c.alignment = Alignment(vertical="center")
    for r in rows:
        ws.append([r.get(k) for k in heads])
    for i, k in enumerate(heads, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(42, max([len(str(k))] + [len(str(r.get(k) or "")) for r in rows]) + 2))
    ws.freeze_panes = "A2"
    s = wb.create_sheet("Summary")
    s.append(["Weekly Helpdesk digest", f"{data['from']} – {data['to']}"])
    for k, lbl in (("raised", "Tickets raised"), ("emergency", "Emergency tickets"), ("escalations", "Escalations"), ("level_3", "Reached Level 3"), ("nudges", "Reply nudges"), ("resolved", "Resolved"),
                   ("avg_res_h", "Avg resolution (h)"), ("em_avg_res_h", "Avg resolution — emergencies (h)"), ("within_1_day_pct", "Resolved within 1 day (%)"), ("open_emergency", "Still open — emergency"), ("open_escalated", "Still open — escalated")):
        s.append([lbl, data.get(k) if data.get(k) is not None else "—"])
    s.append([])
    s.append(["Store", "Raised", "Emergency", "Escalations", "Resolved", "Avg resolution (h)"])
    for r in data.get("stores") or []:
        s.append([r["store"], r["raised"], r["emergency"], r["escalations"], r["resolved"], r["avg_res_h"] if r["avg_res_h"] is not None else "—"])
    s.column_dimensions["A"].width = 34
    s.column_dimensions["B"].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def send_digest_email(data: dict, text: str, start: datetime, end: datetime, s: dict) -> dict:
    """Monday e-mail with the per-ticket Excel to digest_email_ids (Finance/IT audit of resolution times)."""
    from routes.email_service import send_email_with_attachments
    from routes.procurement_alerts import _contacts
    ids = [str(x) for x in (s.get("digest_email_ids") or [])]
    people = await _contacts({"employee_id": {"$in": ids}}) if ids else []
    emails = sorted({p["email"] for p in people if p.get("email")})
    if not emails:
        return {"success": False, "reason": "no e-mail addresses on the recipients", "to": [], "rows": 0}
    rows = await digest_rows(start, end)
    xlsx = digest_excel(rows, data)
    fname = f"helpdesk-digest-{(start + UAE).strftime('%Y%m%d')}-{(end + UAE - timedelta(seconds=1)).strftime('%Y%m%d')}.xlsx"
    html = "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#111'>" + "<br>".join(line.replace("&", "&amp;").replace("<", "&lt;") for line in text.split("\n")) + f"<br><br><span style='color:#666'>Attached: {fname} — one row per ticket raised / resolved / escalated last week (Tickets sheet) + weekly summary (Summary sheet).</span></div>"
    try:
        r = await send_email_with_attachments(emails, f"Weekly Helpdesk digest · {data['from']}–{data['to']}", html, [(fname, xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])
    except Exception as e:  # noqa: BLE001
        r = {"success": False, "error": str(e)}
    return {"success": bool(r.get("success")), "suppressed": bool(r.get("suppressed")), "error": r.get("error") or r.get("reason"), "to": emails, "rows": len(rows), "file": fname}


# ───────────────────────── daily plan per assignee ─────────────────────────
def _plan_line(i: int, t: dict, now: datetime) -> str:
    bits = [f"{i}. " + ("🚨 " if t.get("emergency") else "") + f"{t['ticket_id']} · {t.get('store_name') or t.get('store_id') or ''} · {t.get('type_name') or ''} · day {days_open(t, now) + 1}"]
    if int(t.get("escalation_level") or 1) > 1:
        bits.append(f"L{t['escalation_level']}")
    if t.get("emergency") and t.get("emergency_due"):
        bits.append(("OVERDUE " if (_dt(t["emergency_due"]) or now) < now else "due ") + _ddmm(t["emergency_due"]))
    if int(t.get("reopen_count") or 0):
        bits.append(f"reopened ×{t['reopen_count']}")
    if t.get("status") == "waiting_user":
        bits.append("waiting on store")
    return " · ".join(bits)


async def run_daily_plans(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """At daily_plan_hour_uae on daily_plan_days (once a day): every assignee with open tickets gets their list ordered by
    emergency → escalation level → days open (WhatsApp + in-app)."""
    now = _now()
    s = await engine_settings()
    uae = now + UAE
    today = uae.strftime("%Y-%m-%d")
    if not force:
        if not s["daily_plan_enabled"]:
            return {"skipped": True, "reason": "daily plan disabled"}
        if uae.weekday() not in [int(d) for d in s["daily_plan_days"]] or uae.hour != int(s["daily_plan_hour_uae"]):
            return {"skipped": True, "reason": "not the daily-plan hour/day"}
        if s.get("daily_plan_last_date") == today:
            return {"skipped": True, "reason": "already sent today"}
    by: dict = {}
    async for t in db.tickets.find({"status": {"$in": OPEN_FOR_ESCALATION}, "assigned_to": {"$nin": [None, ""]}}, {"_id": 0, "attachments": 0, "setup_checklist": 0, "description": 0}):
        by.setdefault(str(t["assigned_to"]), []).append(t)
    plans = []
    for eid, items in by.items():
        items.sort(key=lambda t: (not t.get("emergency"), -int(t.get("escalation_level") or 1), -days_open(t, now), str(t.get("created_at") or "")))
        em, esc = sum(1 for t in items if t.get("emergency")), sum(1 for t in items if int(t.get("escalation_level") or 1) > 1)
        lines = [f"📋 Your helpdesk plan · {DAYS[uae.weekday()]} {uae.strftime('%d/%m/%Y')}", f"{len(items)} open · {em} emergency · {esc} escalated"]
        lines += [_plan_line(i, t, now) for i, t in enumerate(items[:12], 1)]
        if len(items) > 12:
            lines.append(f"… +{len(items) - 12} more")
        lines.append(f"Open: {_app_url()}/tickets")
        plans.append({"employee_id": eid, "name": items[0].get("assigned_to_name"), "open": len(items), "emergency": em, "escalated": esc, "text": "\n".join(lines), "ticket_ids": [t["ticket_id"] for t in items]})
    if dry_run:
        return {"dry_run": True, "date": today, "plans": plans, "schedule": f"{', '.join(DAYS[int(d)] for d in s['daily_plan_days'])} at {int(s['daily_plan_hour_uae']):02d}:00 UAE" + ("" if s["daily_plan_enabled"] else " (disabled)")}
    notified = []
    for p in plans:
        notified.append(await _ping(p["employee_id"], f"📋 Your helpdesk plan · {uae.strftime('%d/%m/%Y')}", f"{p['open']} open · {p['emergency']} emergency · {p['escalated']} escalated. First: {p['ticket_ids'][0]}", p["text"], "helpdesk_daily_plan", p["ticket_ids"][0]))
    await db[SETTINGS_COL].update_one({"key": "main"}, {"$set": {"daily_plan_last_date": today}, "$setOnInsert": {"key": "main"}}, upsert=True)
    if plans:
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "daily_plan", "ticket_id": None, "date": today, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": notified, "summary": f"{len(plans)} assignee(s) · {sum(p['open'] for p in plans)} open tickets"})
    return {"sent": len(notified), "date": today, "plans": plans, "notified": notified}


# ───────────────────────── reopen-trend alert ─────────────────────────
async def trend_count(store_id: str, type_code: str, since: datetime) -> dict:
    """Reopens + follow-ups for the same store + ticket type since `since` (across all tickets)."""
    n_reopen = n_follow = 0
    tickets = []
    async for t in db.tickets.find({"store_id": store_id, "type_code": type_code, "$or": [{"reopen_history.0": {"$exists": True}}, {"follow_ups.0": {"$exists": True}}]}, {"_id": 0, "ticket_id": 1, "reopen_history.at": 1, "follow_ups.at": 1, "follow_ups.ticket_id": 1}):
        r = sum(1 for h in (t.get("reopen_history") or []) if (_dt(h.get("at")) or since) >= since)
        f = sum(1 for h in (t.get("follow_ups") or []) if (_dt(h.get("at")) or since) >= since)
        if r or f:
            tickets.append({"ticket_id": t["ticket_id"], "reopens": r, "follow_ups": f})
        n_reopen += r
        n_follow += f
    return {"reopens": n_reopen, "follow_ups": n_follow, "total": n_reopen + n_follow, "tickets": tickets}


async def check_reopen_trend(ticket: dict, trigger: str, actor_id: str = "") -> Optional[dict]:
    """After a reopen / follow-up: same store + type ≥ trend_threshold events in trend_window_days → Level 2 + Level 3 told once per window."""
    s = await engine_settings()
    store, type_code = str(ticket.get("store_id") or ""), str(ticket.get("type_code") or "")
    if not store or not type_code:
        return None
    now = _now()
    since = now - timedelta(days=int(s["trend_window_days"]))
    c = await trend_count(store, type_code, since)
    if c["total"] < int(s["trend_threshold"]):
        return None
    if await db[TREND_COL].find_one({"store_id": store, "type_code": type_code, "sent_at": {"$gte": since}}, {"_id": 1}):
        return None
    routing = await db.ticket_routing_settings.find_one({"category": ticket.get("category")}, {"_id": 0}) or {}
    people = [(routing.get("level_2") or {}).get("employee_id"), (routing.get("level_3") or {}).get("employee_id")]
    people = [str(p) for p in people if p]
    lead = (f"{store} has had {c['total']} repeat{'s' if c['total'] != 1 else ''} of '{ticket.get('type_name') or type_code}' in the last {int(s['trend_window_days'])} days "
            f"({c['reopens']} reopen{'s' if c['reopens'] != 1 else ''}, {c['follow_ups']} follow-up{'s' if c['follow_ups'] != 1 else ''}). Latest: {ticket['ticket_id']} ({trigger}). Please look at the root cause.")
    wa = f"📈 Repeat-issue alert · {store} · {ticket.get('type_name') or type_code} | {lead} | Open: {ticket_link(ticket['ticket_id'])}"
    rows = [await _ping(eid, f"📈 Repeat issue · {store}", lead, wa, "ticket_trend_alert", ticket["ticket_id"]) for eid in people]
    doc = {"alert_id": str(uuid.uuid4()), "store_id": store, "type_code": type_code, "type_name": ticket.get("type_name"), "category": ticket.get("category"), "count": c["total"], "reopens": c["reopens"], "follow_ups": c["follow_ups"],
           "threshold": int(s["trend_threshold"]), "window_days": int(s["trend_window_days"]), "tickets": c["tickets"], "trigger": trigger, "trigger_ticket": ticket["ticket_id"], "sent_at": now, "notified": rows, "by": actor_id}
    await db[TREND_COL].insert_one(dict(doc))
    doc.pop("_id", None)
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "trend", "ticket_id": ticket["ticket_id"], "store": store, "type_code": type_code, "count": c["total"], "at": now.isoformat(), "by": actor_id or "system", "notified": rows, "summary": lead})
    return doc


# ───────────────────────── store-confirmation nudges + auto-close ─────────────────────────
async def run_confirmation_nudges(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Resolved tickets waiting for the store: after confirm_nudge_hours → requester + store manager reminded (WhatsApp + in-app),
    repeats every 24 h; after confirm_auto_close_days with no reply → closed as 'confirmed by timeout' (requester + owner told)."""
    now = _now()
    s = await engine_settings()
    wait_h, close_d = float(s["confirm_nudge_hours"]), int(s["confirm_auto_close_days"])
    results, nudged, closed = [], 0, 0
    async for t in db.tickets.find({"status": "pending_confirmation"}, {"_id": 0, "attachments": 0, "setup_checklist": 0, "description": 0}):
        since = _dt(t.get("resolved_at")) or _dt(t.get("updated_at"))
        waited = _h(since, now) or 0.0
        nudges = t.get("confirm_nudges") or []
        last = _dt(nudges[-1]["at"]) if nudges else None
        base = {"ticket_id": t["ticket_id"], "store": t.get("store_name") or t.get("store_id"), "requester": t.get("created_by_name"), "waited_hours": waited, "nudges_sent": len(nudges)}
        if waited >= close_d * 24:
            if dry_run:
                results.append({**base, "action": "would_auto_close"})
                continue
            await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"status": "closed", "store_confirmed": True, "store_confirmed_at": now, "store_confirmed_by": "system", "confirm_mode": "timeout", "closed_at": now, "updated_at": now,
                                                                              "store_feedback": f"Closed automatically — no store reply within {close_d} days"}})
            await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "auto_closed", "old_value": "pending_confirmation", "new_value": "closed", "performed_by": requested_by or "system", "performed_by_name": "Nishka One",
                                                 "details": f"Closed automatically — store did not confirm within {close_d} days of resolution", "created_at": now})
            rows = []
            for eid in {str(t.get("created_by") or ""), str(t.get("assigned_to") or "")} - {""}:
                rows.append(await _ping(eid, f"Ticket closed · {t['ticket_id']}", f"{t.get('title')} — closed automatically after {close_d} days without the store's confirmation. Reopen it within {int(s['reopen_days'])} days if the issue is still there.", "", "ticket_auto_closed", t["ticket_id"], whatsapp=False))
            await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "auto_close", **base, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
            closed += 1
            results.append({**base, "action": "auto_closed", "notified": rows})
            continue
        if not dry_run:
            try:  # pt.593 — e-mail: reminder to the store + head (Javeed copied), later Javeed only
                from routes.ticket_store_confirm import mail_followups
                await mail_followups(t, waited)
            except Exception as _me:  # noqa: BLE001
                logging.getLogger(__name__).warning("[ticket-jobs] confirmation e-mail follow-up failed for %s: %s", t["ticket_id"], _me)
        due = waited >= wait_h and (not last or (now - last) >= timedelta(hours=24))
        if not due:
            results.append({**base, "action": "none"})
            continue
        branch = await db.branches.find_one({"branch_id": str(t.get("store_id") or "").upper()}, {"_id": 0, "manager_id": 1}) or {}
        people = [str(t.get("created_by") or "")]
        mgr = str(branch.get("manager_id") or "")
        if mgr and mgr not in people:
            people.append(mgr)
        people = [p for p in people if p]
        if dry_run:
            results.append({**base, "action": "would_nudge", "to": people, "nudge_no": len(nudges) + 1})
            continue
        closes_on = (since + timedelta(days=close_d)) if since else None
        lead = f"IT marked {t['ticket_id']} as fixed {int(waited)} h ago ({t.get('title')}). Please confirm 'Yes, fixed' or 'Not fixed' in the app" + (f" — it closes automatically on {_ddmm(closes_on)} if nobody replies." if closes_on else ".")
        wa = f"✅ Please confirm · {_summary(t)} | {lead} | Open: {ticket_link(t['ticket_id'])}"
        rows = [await _ping(eid, f"Please confirm the fix · {t['ticket_id']}", lead, wa, "ticket_confirm_nudge", t["ticket_id"]) for eid in people]
        entry = {"n": len(nudges) + 1, "at": now.isoformat(), "waited_hours": waited, "notified": rows}
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$push": {"confirm_nudges": entry}, "$set": {"updated_at": now}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "confirm_nudge", "performed_by": requested_by or "system", "performed_by_name": "Nishka One",
                                             "details": f"Confirmation reminder #{entry['n']} to {', '.join(r['name'] or r['employee_id'] for r in rows)} ({int(waited)} h waiting)", "created_at": now})
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "confirm_nudge", **base, "nudge_no": entry["n"], "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
        nudged += 1
        results.append({**base, "action": "nudged", "nudge_no": entry["n"], "notified": rows})
    return {"checked": len(results), "nudged": nudged, "auto_closed": closed, "dry_run": dry_run, "ran_at": now.isoformat(), "results": results}


async def confirmation_state(ticket: dict) -> Optional[dict]:
    """Attached to GET /tickets/{id} for pending_confirmation tickets: when the reminders start and when it auto-closes."""
    if ticket.get("status") != "pending_confirmation":
        return None
    s = await engine_settings()
    since = _dt(ticket.get("resolved_at")) or _dt(ticket.get("updated_at"))
    if not since:
        return None
    return {"waiting_hours": _h(since, _now()), "remind_after_hours": float(s["confirm_nudge_hours"]), "auto_close_on": (since + timedelta(days=int(s["confirm_auto_close_days"]))).isoformat(),
            "auto_close_ddmm": _ddmm(since + timedelta(days=int(s["confirm_auto_close_days"]))), "nudges": len(ticket.get("confirm_nudges") or []),
            "mails": (ticket.get("confirm_mails") or [])[-3:]}   # pt.593 — e-mails to the store / head / Javeed


# ───────────────────────── pt.328 — SLA breach alerts (non-emergency) ─────────────────────────
def sla_due(t: dict) -> Optional[datetime]:
    """Effective SLA deadline: the type's SLA hours counted from when IT got the ticket (assigned_at) — else from creation."""
    created, due = _dt(t.get("created_at")), _dt(t.get("sla_resolution_due"))
    if not due:
        return None
    assigned = _dt(t.get("assigned_at"))
    if created and assigned and assigned > created:
        return assigned + (due - created)
    return due


def sla_state(t: dict, now: datetime) -> Optional[dict]:
    """Attached to tickets / board rows: {due, due_ddmm, breached, hours_over, alerted_at, cc_at, cc_name} — None for emergency tickets (they have their own clock)."""
    if t.get("emergency"):
        return None
    due = sla_due(t)
    if not due:
        return None
    end = _dt(t.get("resolved_at")) if t.get("status") in CLOSED_STATES or t.get("status") in ("resolved", "pending_confirmation") else None
    ref = end or now
    over = round((ref - due).total_seconds() / 3600, 1) if ref > due else 0.0
    b = t.get("sla_breach") or {}
    return {"due": due.isoformat(), "due_ddmm": _ddmm(due), "breached": bool(over > 0 and (t.get("status") in OPEN_FOR_ESCALATION or b.get("at"))), "hours_over": over,
            "alerted_at": b.get("at"), "cc_at": b.get("cc_at"), "cc_name": b.get("cc_name"), "open": t.get("status") in OPEN_FOR_ESCALATION}


async def run_sla_checks(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Hourly inside the escalation window: non-emergency open tickets past their SLA → assignee (WhatsApp + in-app) + requester (in-app) once;
    still open sla_cc_hours later → the category's Level 2 copied (WhatsApp + in-app), assignee told in-app."""
    now = _now()
    s = await engine_settings()
    uae = now + UAE
    if not force:
        if not s.get("sla_alerts_enabled", True):
            return {"skipped": True, "reason": "SLA alerts disabled"}
        if not (int(s["esc_start"]) <= uae.hour < int(s["esc_end"])):
            return {"skipped": True, "reason": "outside the escalation window"}
    cc_after = float(s.get("sla_cc_hours") or 24)
    results, breached, copied = [], 0, 0
    routings = {r["category"]: r async for r in db.ticket_routing_settings.find({}, {"_id": 0})}
    q = {"status": {"$in": OPEN_FOR_ESCALATION}, "emergency": {"$ne": True}, "sla_resolution_due": {"$ne": None}}
    async for t in db.tickets.find(q, {"_id": 0, "attachments": 0, "setup_checklist": 0, "description": 0}):
        st = sla_state(t, now)
        if not st or st["hours_over"] <= 0:
            continue
        b = t.get("sla_breach") or {}
        base = {"ticket_id": t["ticket_id"], "store": t.get("store_name") or t.get("store_id"), "type": t.get("type_name"), "owner": t.get("assigned_to_name"), "due_ddmm": st["due_ddmm"], "hours_over": st["hours_over"]}
        if not b.get("at"):
            people = [str(t.get("assigned_to") or "")]
            if dry_run:
                results.append({**base, "action": "would_alert", "to": [p for p in people if p] + [str(t.get("created_by") or "")]})
                continue
            lead = f"{t['ticket_id']} ({t.get('title')}) passed its SLA — due {st['due_ddmm']}, now {st['hours_over']:g} h over. Please update the store or resolve it."
            wa = f"⏱️ SLA breached · {_summary(t)} | {lead} | Open: {ticket_link(t['ticket_id'])}"
            rows = [await _ping(eid, f"⏱️ SLA breached · {t['ticket_id']}", lead, wa, "ticket_sla_breach", t["ticket_id"]) for eid in people if eid]
            if t.get("created_by") and str(t["created_by"]) not in people:
                rows.append(await _ping(str(t["created_by"]), f"{t['ticket_id']} is past its SLA", f"Your ticket ({t.get('title')}) was due {st['due_ddmm']}. {t.get('assigned_to_name') or 'IT'} has been reminded.", "", "ticket_sla_breach_requester", t["ticket_id"], whatsapp=False))
            entry = {"at": now.isoformat(), "due": st["due"], "hours_over": st["hours_over"], "notified": rows, "cc_at": None}
            await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"sla_breached": True, "sla_breach": entry, "updated_at": now}})
            await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "sla_breached", "performed_by": requested_by or "system", "performed_by_name": "Nishka One",
                                                 "details": f"SLA breached — due {st['due_ddmm']}, {st['hours_over']:g} h over. Reminded {', '.join(r['name'] or r['employee_id'] for r in rows)}", "created_at": now})
            await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "sla_breach", **base, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
            breached += 1
            results.append({**base, "action": "alerted", "notified": rows})
            continue
        alerted_at = _dt(b.get("at"))
        if b.get("cc_at") or not alerted_at or (now - alerted_at) < timedelta(hours=cc_after):
            results.append({**base, "action": "none", "alerted_at": b.get("at"), "cc_at": b.get("cc_at")})
            continue
        l2 = (routings.get(t.get("category")) or {}).get("level_2") or {}
        l2_id = str(l2.get("employee_id") or "")
        if not l2_id or l2_id == str(t.get("assigned_to") or "") or t.get("store_flow") is not None:  # pt.506 — store chain has its own escalation
            results.append({**base, "action": "none", "note": "no distinct Level 2 for this category"})
            continue
        if dry_run:
            results.append({**base, "action": "would_copy_level_2", "to": [l2_id]})
            continue
        lead = f"{t['ticket_id']} ({t.get('title')}) is still open {cc_after:g} h after its SLA breach — due {st['due_ddmm']}, now {st['hours_over']:g} h over. Owner: {t.get('assigned_to_name') or '—'}."
        wa = f"⏱️ SLA breach · Level 2 copied · {_summary(t)} | {lead} | Open: {ticket_link(t['ticket_id'])}"
        rows = [await _ping(l2_id, f"⏱️ SLA breach · {t['ticket_id']} still open", lead, wa, "ticket_sla_cc", t["ticket_id"])]
        if t.get("assigned_to"):
            rows.append(await _ping(str(t["assigned_to"]), f"{t['ticket_id']} · {l2.get('employee_name') or 'Level 2'} copied", f"Still open {cc_after:g} h after the SLA breach — {l2.get('employee_name') or 'Level 2'} has been copied.", "", "ticket_sla_cc_owner", t["ticket_id"], whatsapp=False))
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"sla_breach.cc_at": now.isoformat(), "sla_breach.cc_name": l2.get("employee_name"), "sla_breach.cc_notified": rows, "updated_at": now}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "sla_level_2_copied", "performed_by": requested_by or "system", "performed_by_name": "Nishka One",
                                             "details": f"{l2.get('employee_name')} copied — still open {cc_after:g} h after the SLA breach ({st['hours_over']:g} h over)", "created_at": now})
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "sla_cc", **base, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": rows})
        copied += 1
        results.append({**base, "action": "copied_level_2", "notified": rows})
    return {"checked": len(results), "breached": breached, "copied": copied, "dry_run": dry_run, "ran_at": now.isoformat(), "results": results,
            "rule": f"non-emergency tickets past their SLA → assignee + requester told once; Level 2 copied after {cc_after:g} h" + ("" if s.get("sla_alerts_enabled", True) else " (disabled)")}


# ───────────────────────── pt.328 — monthly store scorecard ─────────────────────────
def month_window(month: Optional[str], now: datetime) -> tuple:
    """(start_utc, end_utc, 'YYYY-MM', 'Month YYYY') for the given YYYY-MM, default = previous calendar month (UAE)."""
    uae = now + UAE
    if month:
        y, m = int(month[:4]), int(month[5:7])
    else:
        first = uae.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        prev = first - timedelta(days=1)
        y, m = prev.year, prev.month
    start = datetime(y, m, 1, tzinfo=timezone.utc)
    end = datetime(y + (m // 12), (m % 12) + 1, 1, tzinfo=timezone.utc)
    return start - UAE, end - UAE, f"{y:04d}-{m:02d}", start.strftime("%B %Y")


def _pct(n: int, d: int) -> Optional[int]:
    return round(100 * n / d) if d else None


async def scorecard_data(start: datetime, end: datetime) -> dict:
    """Per store + company totals for the window: raised, resolved, avg hours, within-SLA %, reopens, confirmations, timeouts, repeat alerts, emergencies, escalations, open now, store rating (pt.330)."""
    q = {"$or": [{"created_at": {"$gte": start, "$lt": end}}, {"resolved_at": {"$gte": start, "$lt": end}}, {"store_confirmed_at": {"$gte": start, "$lt": end}}, {"rated_at": {"$gte": start, "$lt": end}},
                 {"reopen_history.at": {"$gte": start.isoformat(), "$lt": end.isoformat()}}, {"escalated_at": {"$gte": start, "$lt": end}}, {"status": {"$in": OPEN_FOR_ESCALATION}}]}
    in_win = lambda v: (lambda d: bool(d and start <= d < end))(_dt(v))  # noqa: E731
    low_max = int((await engine_settings()).get("low_rating_max") or 2)
    stores: dict = {}

    def blank(sid, name):
        return {"store_id": sid, "store": name, "raised": 0, "emergency": 0, "resolved": 0, "res_hours": [], "within_sla": 0, "sla_judged": 0,
                "reopens": 0, "confirmed": 0, "timeouts": 0, "escalations": 0, "open_now": 0, "sla_breached_now": 0, "repeat_alerts": 0, "ratings": [], "low_ratings": 0}

    def row(t):
        sid = str(t.get("store_id") or "").upper() or "—"
        return stores.setdefault(sid, blank(sid, t.get("store_name") or sid))
    async for t in db.tickets.find(q, {"_id": 0, "attachments": 0, "setup_checklist": 0, "description": 0, "comments": 0}):
        r = row(t)
        if in_win(t.get("created_at")):
            r["raised"] += 1
            if t.get("emergency"):
                r["emergency"] += 1
        if in_win(t.get("resolved_at")):
            r["resolved"] += 1
            h = _h(t.get("created_at"), t.get("resolved_at"))
            if h is not None:
                r["res_hours"].append(h)
            due = _dt(t.get("emergency_due")) if t.get("emergency") else sla_due(t)
            if due:
                r["sla_judged"] += 1
                if _dt(t["resolved_at"]) <= due:
                    r["within_sla"] += 1
        r["reopens"] += sum(1 for hh in (t.get("reopen_history") or []) if in_win(hh.get("at")))
        if in_win(t.get("store_confirmed_at")):
            if t.get("confirm_mode") == "timeout":
                r["timeouts"] += 1
            else:
                r["confirmed"] += 1
        rv = t.get("store_rating")
        if isinstance(rv, (int, float)) and not isinstance(rv, bool) and 1 <= rv <= 5 and in_win(t.get("rated_at") or t.get("store_confirmed_at")):
            r["ratings"].append(float(rv))
            if rv <= low_max:
                r["low_ratings"] += 1
        r["escalations"] += sum(1 for hh in (t.get("escalation_history") or []) if (hh.get("level") or 1) > 1 and in_win(hh.get("escalated_at")))
        if t.get("status") in OPEN_FOR_ESCALATION:
            r["open_now"] += 1
            st = sla_state(t, _now())
            if st and st["breached"]:
                r["sla_breached_now"] += 1
    async for a in db[TREND_COL].find({"sent_at": {"$gte": start, "$lt": end}}, {"_id": 0, "store_id": 1}):
        sid = str(a.get("store_id") or "").upper()
        if sid:
            stores.setdefault(sid, blank(sid, sid))["repeat_alerts"] += 1
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731

    def fin(r):
        hrs, rt = r.pop("res_hours"), r.pop("ratings")
        return {**r, "avg_res_h": avg(hrs), "within_sla_pct": _pct(r["within_sla"], r["sla_judged"]), "confirm_pct": _pct(r["confirmed"], r["confirmed"] + r["timeouts"]), "avg_rating": avg(rt), "rated": len(rt)}
    rows = sorted((fin(r) for r in stores.values()), key=lambda r: (-r["raised"], r["store"]))
    tot = {"store_id": "ALL", "store": "All stores", "raised": sum(r["raised"] for r in rows), "emergency": sum(r["emergency"] for r in rows), "resolved": sum(r["resolved"] for r in rows),
           "within_sla": sum(r["within_sla"] for r in rows), "sla_judged": sum(r["sla_judged"] for r in rows), "reopens": sum(r["reopens"] for r in rows), "confirmed": sum(r["confirmed"] for r in rows),
           "timeouts": sum(r["timeouts"] for r in rows), "escalations": sum(r["escalations"] for r in rows), "open_now": sum(r["open_now"] for r in rows), "sla_breached_now": sum(r["sla_breached_now"] for r in rows),
           "repeat_alerts": sum(r["repeat_alerts"] for r in rows), "rated": sum(r["rated"] for r in rows), "low_ratings": sum(r["low_ratings"] for r in rows)}
    tot["avg_res_h"] = round(sum(r["avg_res_h"] * r["resolved"] for r in rows if r["avg_res_h"] is not None) / max(1, sum(r["resolved"] for r in rows if r["avg_res_h"] is not None)), 1) if any(r["avg_res_h"] is not None for r in rows) else None
    tot["avg_rating"] = round(sum(r["avg_rating"] * r["rated"] for r in rows if r["avg_rating"] is not None) / max(1, tot["rated"]), 1) if tot["rated"] else None
    tot["within_sla_pct"], tot["confirm_pct"] = _pct(tot["within_sla"], tot["sla_judged"]), _pct(tot["confirmed"], tot["confirmed"] + tot["timeouts"])
    return {"from": (start + UAE).strftime("%d/%m/%Y"), "to": (end + UAE - timedelta(seconds=1)).strftime("%d/%m/%Y"), "stores": rows, "total": tot}


# pt.329 — month-on-month trend. "lower is better" metrics flip the good/bad colouring.
TREND_METRICS = ["raised", "emergency", "resolved", "avg_res_h", "within_sla_pct", "reopens", "confirmed", "timeouts", "confirm_pct", "escalations", "repeat_alerts", "open_now", "avg_rating", "low_ratings", "rated"]
LOWER_IS_BETTER = {"raised", "emergency", "avg_res_h", "reopens", "timeouts", "escalations", "repeat_alerts", "open_now", "low_ratings"}


def _delta(cur, prev, key: str) -> Optional[dict]:
    if cur is None or prev is None:
        return None
    d = round(cur - prev, 1)
    if d == 0:
        return {"prev": prev, "delta": 0, "dir": "same", "good": None}
    better = (d < 0) if key in LOWER_IS_BETTER else (d > 0)
    return {"prev": prev, "delta": d, "dir": "down" if d < 0 else "up", "good": better}


def with_trend(cur: dict, prev: dict) -> dict:
    """Attach prev values + deltas to every store row (and the total) of `cur`."""
    pmap = {r["store_id"]: r for r in prev["stores"]}
    def enrich(r, p):
        return {**r, "prev": {k: (p or {}).get(k) for k in TREND_METRICS} if p else None, "trend": {k: _delta(r.get(k), (p or {}).get(k), k) for k in TREND_METRICS} if p else {}}
    return {**cur, "stores": [enrich(r, pmap.get(r["store_id"])) for r in cur["stores"]], "total": enrich(cur["total"], prev["total"]),
            "prev_period": prev.get("period"), "prev_month": prev.get("month"),
            "new_stores": [r["store"] for r in cur["stores"] if r["store_id"] not in pmap], "gone_quiet": [r["store"] for r in prev["stores"] if r["store_id"] not in {x["store_id"] for x in cur["stores"]}]}


async def scorecard_with_trend(month: Optional[str], now: datetime) -> dict:
    start, end, ym, period = month_window(month, now)
    pstart, pend, pym, pperiod = month_window(pym_of(ym), now)
    cur = {"month": ym, "period": period, **(await scorecard_data(start, end))}
    prev = {"month": pym, "period": pperiod, **(await scorecard_data(pstart, pend))}
    return with_trend(cur, prev)


def pym_of(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y - 1:04d}-12" if m == 1 else f"{y:04d}-{m - 1:02d}"


def _arrow(t: Optional[dict], unit: str = "") -> str:
    if not t:
        return ""
    if t["dir"] == "same":
        return " (= last month)"
    sym = "▲" if t["dir"] == "up" else "▼"
    return f" ({sym} from {t['prev']:g}{unit})"


def scorecard_text(r: dict, period: str, all_stores: bool = False, stores: Optional[list] = None) -> str:
    h = lambda v: f"{v:g} h" if v is not None else "—"  # noqa: E731
    p = lambda v: f"{v}%" if v is not None else "—"  # noqa: E731
    tr = r.get("trend") or {}
    lines = [f"📊 Helpdesk scorecard · {r['store']} · {period}" + (" · vs last month" if tr else ""),
             f"Raised {r['raised']}{_arrow(tr.get('raised'))} ({r['emergency']} emergency) · resolved {r['resolved']}{_arrow(tr.get('resolved'))} · avg {h(r['avg_res_h'])}{_arrow(tr.get('avg_res_h'), ' h')} · within SLA {p(r['within_sla_pct'])}{_arrow(tr.get('within_sla_pct'), '%')}",
             f"Reopens {r['reopens']}{_arrow(tr.get('reopens'))} · store confirmations {r['confirmed']} (timeouts {r['timeouts']}{_arrow(tr.get('timeouts'))}) · escalations {r['escalations']}{_arrow(tr.get('escalations'))} · repeat-issue alerts {r['repeat_alerts']}{_arrow(tr.get('repeat_alerts'))}",
             f"Open now: {r['open_now']}" + (f" ({r['sla_breached_now']} past SLA)" if r["sla_breached_now"] else ""),
             f"Store rating ★ {r['avg_rating'] if r.get('avg_rating') is not None else '—'}{_arrow(tr.get('avg_rating'))} ({r.get('rated', 0)} rated" + (f", {r['low_ratings']} low{_arrow(tr.get('low_ratings'))}" if r.get("low_ratings") else "") + ")"]
    good = [k for k, t in tr.items() if t and t.get("good") is True]
    bad = [k for k, t in tr.items() if t and t.get("good") is False]
    if tr:
        nice = {"raised": "fewer tickets", "emergency": "fewer emergencies", "avg_res_h": "faster resolution", "within_sla_pct": "better SLA", "reopens": "fewer reopens", "timeouts": "fewer confirmation timeouts", "confirm_pct": "better confirmation rate", "escalations": "fewer escalations", "repeat_alerts": "fewer repeat issues", "open_now": "less backlog", "avg_rating": "better store rating", "low_ratings": "fewer low ratings"}
        worse = {"raised": "more tickets", "emergency": "more emergencies", "avg_res_h": "slower resolution", "within_sla_pct": "worse SLA", "reopens": "more reopens", "timeouts": "more confirmation timeouts", "confirm_pct": "weaker confirmation rate", "escalations": "more escalations", "repeat_alerts": "more repeat issues", "open_now": "bigger backlog", "avg_rating": "lower store rating", "low_ratings": "more low ratings"}
        if good:
            lines.append("Improved: " + ", ".join(nice[k] for k in good if k in nice))
        if bad:
            lines.append("Slipped: " + ", ".join(worse[k] for k in bad if k in worse))
    if all_stores and stores:
        lines.append("Per store:")
        lines += [f"• {x['store']} — {x['raised']} raised{_arrow((x.get('trend') or {}).get('raised'))} · {x['resolved']} resolved · avg {h(x['avg_res_h'])}{_arrow((x.get('trend') or {}).get('avg_res_h'), ' h')} · SLA {p(x['within_sla_pct'])}{_arrow((x.get('trend') or {}).get('within_sla_pct'), '%')} · reopens {x['reopens']}{_arrow((x.get('trend') or {}).get('reopens'))}" for x in stores[:10]]
    lines.append(f"Board: {_app_url()}/tickets/escalation-board")
    return "\n".join(lines)


def scorecard_excel(data: dict, rows: list, period: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Stores"
    heads = ["Store", "Raised", "Emergency", "Resolved", "Avg resolution (h)", "Within SLA (%)", "Reopens", "Store confirmed", "Timeouts", "Confirm rate (%)", "Escalations", "Repeat-issue alerts", "Open now", "Open past SLA", "Avg rating (★)", "Rated", "Low ratings"]
    keys = ["store", "raised", "emergency", "resolved", "avg_res_h", "within_sla_pct", "reopens", "confirmed", "timeouts", "confirm_pct", "escalations", "repeat_alerts", "open_now", "sla_breached_now", "avg_rating", "rated", "low_ratings"]
    prev_label = data.get("prev_period")
    if prev_label:  # pt.329 — previous-month columns + Δ
        heads += [f"Prev raised ({prev_label})", "Δ raised", "Prev resolved", "Δ resolved", "Prev avg (h)", "Δ avg (h)", "Prev within SLA (%)", "Δ SLA (pts)", "Prev reopens", "Δ reopens", "Prev escalations", "Δ escalations", "Prev repeat alerts", "Δ repeat alerts", "Prev avg rating", "Δ rating"]
    ws.append([f"Helpdesk scorecard · {period} ({data['from']} – {data['to']})" + (f" · vs {prev_label}" if prev_label else "")])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append(heads)
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="7F1D1D")
        c.alignment = Alignment(vertical="center")
    for r in data["stores"] + [data["total"]]:
        row = [r.get(k) if r.get(k) is not None else "—" for k in keys]
        if prev_label:
            pv, tr = r.get("prev") or {}, r.get("trend") or {}
            for k in ("raised", "resolved", "avg_res_h", "within_sla_pct", "reopens", "escalations", "repeat_alerts", "avg_rating"):
                row += [pv.get(k) if pv.get(k) is not None else "—", (tr.get(k) or {}).get("delta") if tr.get(k) else "—"]
        ws.append(row)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for i, k in enumerate(heads, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(30, len(k) + 4))
    ws.freeze_panes = "A3"
    t = wb.create_sheet("Tickets")
    theads = list(rows[0].keys()) if rows else ["Ticket", "Store", "Type", "Raised (UAE)", "Resolved (UAE)", "Resolution hours"]
    t.append(theads)
    for c in t[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="7F1D1D")
    for r in rows:
        t.append([r.get(k) for k in theads])
    for i, k in enumerate(theads, 1):
        t.column_dimensions[get_column_letter(i)].width = max(12, min(42, max([len(str(k))] + [len(str(r.get(k) or "")) for r in rows]) + 2))
    t.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def _store_leads(store_id: str) -> list:
    b = await db.branches.find_one({"branch_id": store_id}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
    ids = [str(x) for x in (b.get("manager_id"), b.get("director_id")) if x]
    out = []
    for eid in ids:
        if eid not in out and await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 1}):
            out.append(eid)
    return out


async def run_monthly_scorecards(force: bool = False, dry_run: bool = False, requested_by: str = "", month: Optional[str] = None) -> dict:
    """On scorecard_day at scorecard_hour_uae (once per month): each store's manager + director get their store's card (WhatsApp + in-app);
    digest recipients get the all-stores card; digest e-mail recipients get the Excel (Stores + Tickets sheets)."""
    now = _now()
    s = await engine_settings()
    uae = now + UAE
    start, end, ym, period = month_window(month, now)
    if not force:
        if not s.get("scorecard_enabled", True):
            return {"skipped": True, "reason": "scorecard disabled"}
        if uae.day != int(s["scorecard_day"]) or uae.hour != int(s["scorecard_hour_uae"]):
            return {"skipped": True, "reason": "not the scorecard day/hour"}
        if s.get("scorecard_last_month") == ym:
            return {"skipped": True, "reason": "already sent this month"}
    data = await scorecard_with_trend(ym, now)
    plans = []
    for r in data["stores"]:
        if r["store_id"] in ("—", "") or not (r["raised"] or r["resolved"] or r["open_now"] or r["reopens"]):
            continue
        leads = await _store_leads(r["store_id"])
        plans.append({"store_id": r["store_id"], "store": r["store"], "to": leads, "text": scorecard_text(r, period)})
    all_text = scorecard_text(data["total"], period, all_stores=True, stores=data["stores"])
    recipients = [str(x) for x in (s["digest_recipient_ids"] or [])]
    email_ids = [str(x) for x in (s.get("digest_email_ids") or [])]
    schedule = f"Day {int(s['scorecard_day'])} of every month at {int(s['scorecard_hour_uae']):02d}:00 UAE" + ("" if s.get("scorecard_enabled", True) else " (disabled)")
    if dry_run:
        return {"dry_run": True, "month": ym, "period": period, "data": data, "plans": plans, "all_text": all_text, "recipients": recipients, "email_to": email_ids, "schedule": schedule}
    notified = []
    for p in plans:
        for eid in p["to"]:
            notified.append({**(await _ping(eid, f"📊 Helpdesk scorecard · {p['store']} · {period}", p["text"].split("\n")[1], p["text"], "helpdesk_scorecard", f"scorecard-{ym}-{p['store_id']}", reference_type="helpdesk_scorecard")), "store": p["store"]})
    for eid in recipients:
        notified.append({**(await _ping(eid, f"📊 Helpdesk scorecard · all stores · {period}", all_text.split("\n")[1], all_text, "helpdesk_scorecard", f"scorecard-{ym}-ALL", reference_type="helpdesk_scorecard")), "store": "All stores"})
    email = {"success": False, "reason": "no recipients", "to": []}
    if email_ids:
        from routes.email_service import send_email_with_attachments
        from routes.procurement_alerts import _contacts
        people = await _contacts({"employee_id": {"$in": email_ids}})
        emails = sorted({p["email"] for p in people if p.get("email")})
        if emails:
            rows = await digest_rows(start, end)
            fname = f"helpdesk-scorecard-{ym}.xlsx"
            html = "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#111'>" + "<br>".join(line.replace("&", "&amp;").replace("<", "&lt;") for line in all_text.split("\n")) + f"<br><br><span style='color:#666'>Attached: {fname} — Stores sheet (one row per store) + Tickets sheet (every ticket raised / resolved in {period}).</span></div>"
            try:
                r = await send_email_with_attachments(emails, f"Helpdesk scorecard · {period}", html, [(fname, scorecard_excel(data, rows, period), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            email = {"success": bool(r.get("success")), "suppressed": bool(r.get("suppressed")), "error": r.get("error") or r.get("reason"), "to": emails, "rows": len(rows), "file": fname}
        else:
            email = {"success": False, "reason": "no e-mail addresses on the recipients", "to": []}
    await db[SETTINGS_COL].update_one({"key": "main"}, {"$set": {"scorecard_last_month": ym, "scorecard_last_sent_at": now.isoformat()}, "$setOnInsert": {"key": "main"}}, upsert=True)
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "scorecard", "ticket_id": None, "month": ym, "at": now.isoformat(), "by": requested_by or "scheduler", "notified": notified, "email": email,
                              "summary": f"{period} · {len(plans)} store(s) · {data['total']['raised']} raised · {data['total']['resolved']} resolved"})
    return {"sent": len(notified), "month": ym, "period": period, "plans": plans, "notified": notified, "email": email, "all_text": all_text, "data": data}


# ───────────────────────── endpoints ─────────────────────────
@router.post("/sla/run-now")
async def sla_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    return await run_sla_checks(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


class ScorecardRunIn(BaseModel):
    dry_run: Optional[bool] = False
    month: Optional[str] = None  # YYYY-MM, default previous month


@router.post("/scorecard/run-now")
async def scorecard_run_now(body: ScorecardRunIn, request: Request):
    actor = await _gate(request)
    month = (body.month or "").strip() or None
    if month and (len(month) != 7 or month[4] != "-" or not month[:4].isdigit() or not month[5:].isdigit() or not 1 <= int(month[5:]) <= 12):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="month must look like 2026-05")
    return await run_monthly_scorecards(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""), month=month)


@router.get("/scorecard")
async def scorecard_view(request: Request, month: Optional[str] = None):
    """Board viewers: the per-store scorecard for a month (default previous month)."""
    from routes.ticket_escalation import board_access
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor or not await board_access(actor):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="The scorecard is for IT, directors and management")
    return await scorecard_with_trend((month or "").strip() or None, _now())


@router.get("/scorecard/excel")
async def scorecard_excel_download(request: Request, month: Optional[str] = None):
    from fastapi.responses import Response
    await _gate(request)
    now = _now()
    start, end, ym, period = month_window((month or "").strip() or None, now)
    data = await scorecard_with_trend(ym, now)
    xlsx = scorecard_excel(data, await digest_rows(start, end), period)
    return Response(content=xlsx, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="helpdesk-scorecard-{ym}.xlsx"'})


@router.get("/digest/excel")
async def digest_excel_download(request: Request):
    """Admins / IT head: download last week's per-ticket digest workbook (same file the Monday e-mail carries)."""
    from fastapi.responses import Response
    from routes.ticket_escalation import digest_data
    await _gate(request)
    uae = _now() + UAE
    this_mon = (uae - timedelta(days=uae.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = this_mon - timedelta(days=7) - UAE, this_mon - UAE
    data = await digest_data(start, end)
    xlsx = digest_excel(await digest_rows(start, end), data)
    fname = f"helpdesk-digest-{(start + UAE).strftime('%Y%m%d')}-{(end + UAE - timedelta(seconds=1)).strftime('%Y%m%d')}.xlsx"
    return Response(content=xlsx, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/daily-plan/run-now")
async def daily_plan_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    return await run_daily_plans(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@router.post("/confirm-nudges/run-now")
async def confirm_nudges_run_now(body: RunIn, request: Request):
    actor = await _gate(request)
    return await run_confirmation_nudges(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@router.get("/trend/alerts")
async def trend_alerts(request: Request):
    from routes.ticket_escalation import board_access
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor or not await board_access(actor):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="The trend alerts are for IT, directors and management")
    s = await engine_settings()
    since = _now() - timedelta(days=int(s["trend_window_days"]))
    out = []
    async for a in db[TREND_COL].find({"sent_at": {"$gte": since}}, {"_id": 0}).sort("sent_at", -1).limit(20):
        a["sent_ddmm"] = _ddmm(a.get("sent_at"))
        a["sent_at"] = a["sent_at"].isoformat() if isinstance(a.get("sent_at"), datetime) else a.get("sent_at")
        out.append(a)
    return {"rule": f"{int(s['trend_threshold'])}+ reopens/follow-ups of the same issue type at one store within {int(s['trend_window_days'])} days → Level 2 + Level 3 told once per window", "alerts": out}
