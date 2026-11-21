"""pt.572 — Weekly Approval Speed Report (owner rule): how long each approval waited for its approver, counting WORKING TIME only
(09:00–18:00 UAE, Monday–Saturday; Sunday off). Covers Helpdesk ticket approvals, purchase-request approvals, PO sign-offs and
supplier payments marked paid by Accounts. Every Monday 10:00 UAE Javeed (007) gets everyone's and each approver their own
(WhatsApp + e-mail + bell); the app page /approvals/speed-report shows the same (admins / 007 everyone, others only themselves)."""
import asyncio
import html as _html
import logging
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.session_auth import actor_rank, current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/approval-speed-report", tags=["Approvals"])
LOG = "approval_speed_report_log"
UAE = timedelta(hours=4)
WORK_START, WORK_END = 9, 18
SEND_HOUR, LAST_HOUR = 10, 13   # Monday from 10:00 UAE; catches up until 13:00 after a restart
OWNER_IDS = ("007",)
WORK_TIME = "09:00–18:00 UAE, Monday–Saturday (Sunday off)"
MODULES = {"helpdesk": "Helpdesk ticket", "request": "Purchase request", "po": "PO sign-off", "payment": "Payment (Accounts)"}
T_DECIDE = ("approved_step", "approved", "rejected")
T_CLOCK = ("created", "approval_reverted", *T_DECIDE)
PR_CLOCK = ("submitted", "resubmitted", "stage_skipped", "stage_auto_cleared", "auto_approved")


def _utc(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def work_hours(a: Optional[datetime], b: Optional[datetime]) -> float:
    """Working hours between two moments — only 09:00–18:00 UAE on Monday–Saturday count."""
    if not a or not b or b <= a:
        return 0.0
    s, e = (a + UAE).replace(tzinfo=None), (b + UAE).replace(tzinfo=None)
    tot, d = 0.0, s.date()
    while d <= e.date():
        if d.weekday() != 6:
            lo, hi = max(s, datetime.combine(d, time(WORK_START))), min(e, datetime.combine(d, time(WORK_END)))
            if hi > lo:
                tot += (hi - lo).total_seconds()
        d += timedelta(days=1)
    return round(tot / 3600, 2)


def week_bounds(monday: Optional[str], now: Optional[datetime] = None) -> tuple:
    """(since, until, monday) in UTC for the Mon–Sun UAE week starting `monday` (default: last full week)."""
    if monday:
        try:
            d = date.fromisoformat(monday)
        except ValueError:
            raise HTTPException(status_code=400, detail="week must be a date like 2026-11-16")
        d -= timedelta(days=d.weekday())
    else:
        u = (now or datetime.now(timezone.utc)) + UAE
        d = u.date() - timedelta(days=u.weekday() + 7)
    since = datetime.combine(d, time(0), tzinfo=timezone.utc) - UAE
    return since, since + timedelta(days=7), d


def fmt_h(h: Optional[float]) -> str:
    if h is None:
        return "—"
    if h < 1:
        return f"{max(1, round(h * 60))} min"
    return f"{h:.1f} h" + (f" ({h / 9:.1f} working days)" if h >= 9 else "")


def _item(module: str, ref: str, number: str, title: str, eid: str, name: str, start, end, action: str) -> dict:
    return {"module": module, "module_label": MODULES[module], "ref": ref, "number": number or ref, "title": (title or "")[:80], "approver_id": str(eid),
            "approver_name": name or "", "start": start.isoformat() if start else None, "end": end.isoformat() if end else None,
            "hours": work_hours(start, end), "action": action}


async def _helpdesk(since, until, now, tests) -> tuple:
    dec, wait = [], []
    ids = set(await db.ticket_activity.distinct("ticket_id", {"action": {"$in": list(T_DECIDE)}, "performed_by": {"$nin": ["system", "", None]},
                                                              "created_at": {"$gte": since, "$lt": until}}))
    ids |= set(await db.tickets.distinct("ticket_id", {"status": "pending_approval"}))
    if not ids:
        return dec, wait
    proj = {"_id": 0, "ticket_id": 1, "ticket_number": 1, "title": 1, "type_name": 1, "created_by": 1, "created_at": 1, "status": 1, "pending_approval_by": 1, "pending_approval_by_name": 1}
    tickets = {t["ticket_id"]: t async for t in db.tickets.find({"ticket_id": {"$in": list(ids)}}, proj)}
    acts = defaultdict(list)
    async for a in db.ticket_activity.find({"ticket_id": {"$in": list(ids)}, "action": {"$in": list(T_CLOCK)}},
                                           {"_id": 0, "ticket_id": 1, "action": 1, "performed_by": 1, "performed_by_name": 1, "created_at": 1}):
        acts[a["ticket_id"]].append(a)
    for tid, t in tickets.items():
        if str(t.get("created_by") or "") in tests:
            continue
        clock, label = _utc(t.get("created_at")), t.get("title") or t.get("type_name")
        for a in sorted(acts[tid], key=lambda x: _utc(x.get("created_at")) or since):
            at = _utc(a.get("created_at"))
            who = str(a.get("performed_by") or "")
            if a["action"] in T_DECIDE and who not in ("system", "") and at and clock and since <= at < until:
                dec.append(_item("helpdesk", tid, t.get("ticket_number") or tid, label, who, a.get("performed_by_name"), clock, at, "rejected" if a["action"] == "rejected" else "approved"))
            clock = at or clock
        if t.get("status") == "pending_approval" and t.get("pending_approval_by"):
            wait.append(_item("helpdesk", tid, t.get("ticket_number") or tid, label, t["pending_approval_by"], t.get("pending_approval_by_name"), clock, now, "waiting"))
    return dec, wait


async def _requests(since, until, now, tests, settings) -> tuple:
    from routes import procurement_alerts as alerts
    from routes.procurement import PR_STAGES
    stages = [s for s in PR_STAGES if s != "pending_issue"]   # handing the items over at the HO store is not an approval
    dec, wait = [], []
    s_iso, u_iso = since.isoformat(), until.isoformat()
    q = {"$or": [{"history": {"$elemMatch": {"at": {"$gte": s_iso, "$lt": u_iso}, "action": {"$regex": "^(approved|rejected|returned):"}}}}, {"status": {"$in": stages}}]}
    async for pr in db.proc_requisitions.find(q, {"_id": 0, "attachments": 0, "quotations": 0}):
        if str((pr.get("requested_by") or {}).get("employee_id") or "") in tests:
            continue
        title, clock = alerts._lines_brief(pr, 1)[:80], None
        for h in sorted(pr.get("history") or [], key=lambda x: str(x.get("at") or "")):
            act, at = str(h.get("action") or ""), _utc(h.get("at"))
            kind, _, stage = act.partition(":")
            if kind in ("approved", "rejected", "returned") and stage:
                by = h.get("by") or {}
                if stage != "pending_issue" and clock and at and by.get("employee_id") and since <= at < until:
                    dec.append(_item("request", pr["pr_id"], pr.get("number"), title, by["employee_id"], by.get("name"), clock, at, kind))
                clock = at or clock
            elif act in PR_CLOCK:
                clock = at or clock
        if pr.get("status") in stages:
            start = _utc(pr.get("stage_entered_at")) or clock
            for p in await alerts.stage_approvers(pr["status"], settings, pr):
                if p.get("employee_id"):
                    wait.append(_item("request", pr["pr_id"], pr.get("number"), title, p["employee_id"], p.get("name"), start, now, "waiting"))
    return dec, wait


async def _pos(since, until, now, tests) -> tuple:
    dec, wait = [], []
    s_iso, u_iso = since.isoformat(), until.isoformat()
    q = {"$or": [{"approval.steps.at": {"$gte": s_iso, "$lt": u_iso}}, {"approval.status": "pending", "status": "draft"}]}
    async for po in db.proc_purchase_orders.find(q, {"_id": 0, "po_id": 1, "number": 1, "status": 1, "supplier.name": 1, "created_by": 1, "approval": 1}):
        if str((po.get("created_by") or {}).get("employee_id") or "") in tests:
            continue
        ap, title = po.get("approval") or {}, (po.get("supplier") or {}).get("name") or ""
        clock = _utc(ap.get("started_at"))
        for i, st in enumerate(ap.get("steps") or []):
            if st.get("state") in ("approved", "rejected") and st.get("at"):
                at, by = _utc(st["at"]), st.get("by") or {"employee_id": st.get("employee_id"), "name": st.get("name")}
                if clock and at and by.get("employee_id") and since <= at < until:
                    dec.append(_item("po", po["po_id"], po.get("number"), title, by["employee_id"], by.get("name"), clock, at, st["state"]))
                clock = at or clock
                continue
            if ap.get("status") == "pending" and ap.get("current") == i and po.get("status") == "draft" and st.get("employee_id"):
                wait.append(_item("po", po["po_id"], po.get("number"), title, st["employee_id"], st.get("name"), clock or _utc(st.get("asked_at")), now, "waiting"))
            break
    return dec, wait


async def _payments(since, until, now, tests, settings) -> tuple:
    from routes.procurement_payreq import payer_ids
    dec, wait = [], []
    proj = {"_id": 0, "req_id": 1, "number": 1, "supplier_name": 1, "po_number": 1, "requested_by": 1, "requested_at": 1, "approved_at": 1, "paid_at": 1, "paid_by": 1}
    async for x in db.proc_payment_requests.find({"status": "paid", "paid_at": {"$gte": since.isoformat(), "$lt": until.isoformat()}}, proj):
        by = x.get("paid_by") or {}
        if str((x.get("requested_by") or {}).get("employee_id") or "") in tests or not by.get("employee_id"):
            continue
        title = f"{x.get('supplier_name') or ''} · {x.get('po_number') or ''}".strip(" ·")
        dec.append(_item("payment", x["req_id"], x.get("number"), title, by["employee_id"], by.get("name"), _utc(x.get("approved_at")) or _utc(x.get("requested_at")), _utc(x["paid_at"]), "paid"))
    async for x in db.proc_payment_requests.find({"status": "approved"}, proj):
        if str((x.get("requested_by") or {}).get("employee_id") or "") in tests:
            continue
        title = f"{x.get('supplier_name') or ''} · {x.get('po_number') or ''}".strip(" ·")
        for eid in payer_ids(settings):
            wait.append(_item("payment", x["req_id"], x.get("number"), title, eid, "", _utc(x.get("approved_at")) or _utc(x.get("requested_at")), now, "waiting"))
    return dec, wait


def _summary(dec: list, wait: list) -> list:
    people: dict = {}

    def row(eid: str, name: str) -> dict:
        r = people.setdefault(eid, {"employee_id": eid, "name": name or "", "decided": 0, "_h": [], "by_module": {}, "slowest": None, "waiting_now": 0, "oldest_waiting": None})
        r["name"] = r["name"] or name or ""
        return r
    for d in dec:
        r = row(d["approver_id"], d["approver_name"])
        r["decided"] += 1
        r["_h"].append(d["hours"])
        m = r["by_module"].setdefault(d["module"], {"label": d["module_label"], "decided": 0, "_h": []})
        m["decided"] += 1
        m["_h"].append(d["hours"])
        if not r["slowest"] or d["hours"] > r["slowest"]["hours"]:
            r["slowest"] = d
    for w in wait:
        r = row(w["approver_id"], w["approver_name"])
        r["waiting_now"] += 1
        if not r["oldest_waiting"] or w["hours"] > r["oldest_waiting"]["hours"]:
            r["oldest_waiting"] = w
    out = []
    for r in people.values():
        hs = sorted(r.pop("_h"))
        r["avg_hours"] = round(sum(hs) / len(hs), 2) if hs else None
        r["median_hours"] = hs[len(hs) // 2] if hs else None
        r["within_day_pct"] = round(100 * sum(1 for h in hs if h <= WORK_END - WORK_START) / len(hs)) if hs else None
        for m in r["by_module"].values():
            mh = m.pop("_h")
            m["avg_hours"] = round(sum(mh) / len(mh), 2)
        out.append(r)
    out.sort(key=lambda r: (-(r["avg_hours"] if r["avg_hours"] is not None else -1), -r["waiting_now"], r["name"]))
    return out


async def build(since: datetime, until: datetime, now: Optional[datetime] = None) -> dict:
    from routes.procurement import get_settings
    now = now or datetime.now(timezone.utc)
    settings = await get_settings()
    tests = set(await db.users.distinct("employee_id", {"is_test_account": True}))
    parts = await asyncio.gather(_helpdesk(since, until, now, tests), _requests(since, until, now, tests, settings), _pos(since, until, now, tests), _payments(since, until, now, tests, settings))
    dec = [d for p in parts for d in p[0] if d["approver_id"] not in tests]
    wait = [w for p in parts for w in p[1] if w["approver_id"] not in tests]
    missing = {x["approver_id"] for x in dec + wait if not x["approver_name"]}
    if missing:
        names = {u["employee_id"]: u.get("name") or "" async for u in db.users.find({"employee_id": {"$in": list(missing)}}, {"_id": 0, "employee_id": 1, "name": 1})}
        for x in dec + wait:
            x["approver_name"] = x["approver_name"] or names.get(x["approver_id"], x["approver_id"])
    dec.sort(key=lambda d: -d["hours"])
    wait.sort(key=lambda w: -w["hours"])
    hs = [d["hours"] for d in dec]
    totals = {"decided": len(dec), "avg_hours": round(sum(hs) / len(hs), 2) if hs else None, "waiting_now": len({(w["module"], w["ref"]) for w in wait}),
              "within_day_pct": round(100 * sum(1 for h in hs if h <= WORK_END - WORK_START) / len(hs)) if hs else None,
              "by_module": {k: {"label": v, "decided": sum(1 for d in dec if d["module"] == k)} for k, v in MODULES.items()}}
    return {"decisions": dec, "waiting": wait, "people": _summary(dec, wait), "totals": totals}


def _label(monday: date) -> str:
    return f"{monday.strftime('%d/%m')} – {(monday + timedelta(days=6)).strftime('%d/%m/%Y')}"


def _sees_all(actor: dict) -> bool:
    return actor_rank(actor) >= 1000 or str(actor.get("employee_id") or "") in OWNER_IDS


@router.get("")
async def approval_speed_report(request: Request, week: Optional[str] = None, employee_id: Optional[str] = None):
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    me, full = str(actor.get("employee_id") or ""), _sees_all(actor)
    since, until, monday = week_bounds(week)
    data = await build(since, until)
    who = (str(employee_id) if employee_id and full else None) or (None if full else me)
    if who:
        data["decisions"] = [d for d in data["decisions"] if d["approver_id"] == who]
        data["waiting"] = [w for w in data["waiting"] if w["approver_id"] == who]
        data["people"] = [p for p in data["people"] if p["employee_id"] == who]
    this_monday = week_bounds(None)[2] + timedelta(days=7)
    return {"week": monday.isoformat(), "label": _label(monday), "work_time": WORK_TIME, "scope": "person" if who else "all", "person": who, "can_see_all": full,
            "prev_week": (monday - timedelta(days=7)).isoformat(), "next_week": (monday + timedelta(days=7)).isoformat() if monday < this_monday else None,
            "modules": MODULES, "totals": data["totals"] if not who else None, "people": data["people"],
            "decisions": data["decisions"][:300], "waiting": data["waiting"][:300]}


# ─────────────────────────────── Monday message ───────────────────────────────
def _link(week: str) -> str:
    from routes.procurement_alerts import app_url
    return f"{app_url()}/approvals/speed-report?week={week}"


def owner_message(first: str, label: str, data: dict, link: str) -> tuple:
    t, ppl = data["totals"], [p for p in data["people"] if p["decided"]]
    top = " · ".join(f"{i}) {p['name'].split(' ')[0].title()} {fmt_h(p['avg_hours'])} avg over {p['decided']}" for i, p in enumerate(ppl[:5], 1)) or "none"
    oldest = data["waiting"][0] if data["waiting"] else None
    wa = (f"⏱ Approval speed · last week {label} (working time only, {WORK_START:02d}:00–{WORK_END:02d}:00 Mon–Sat) | Hi {first} — {t['decided']} approvals decided, "
          f"average {fmt_h(t['avg_hours'])}" + (f", {t['within_day_pct']}% within one working day" if t["within_day_pct"] is not None else "")
          + f" | Slowest: {top} | Still waiting now: {t['waiting_now']}" + (f" (oldest {oldest['number']} · {oldest['approver_name'].split(' ')[0].title()} · {fmt_h(oldest['hours'])})" if oldest else "")
          + f" | Full report: {link}")
    rows = "".join(f"<tr><td style='padding:5px 8px'>{_html.escape(p['name'])}</td><td style='padding:5px 8px;text-align:right'>{p['decided']}</td>"
                   f"<td style='padding:5px 8px;text-align:right'><b>{fmt_h(p['avg_hours'])}</b></td><td style='padding:5px 8px'>{_html.escape(p['slowest']['number'] + ' · ' + fmt_h(p['slowest']['hours'])) if p['slowest'] else '—'}</td>"
                   f"<td style='padding:5px 8px;text-align:right'>{p['within_day_pct'] if p['within_day_pct'] is not None else '—'}{'%' if p['within_day_pct'] is not None else ''}</td>"
                   f"<td style='padding:5px 8px;text-align:right'>{p['waiting_now'] or '—'}</td><td style='padding:5px 8px'>{fmt_h(p['oldest_waiting']['hours']) if p['oldest_waiting'] else '—'}</td></tr>"
                   for p in data["people"])
    table = ("<table style='border-collapse:collapse;font-size:13px;width:100%'><tr style='background:#F3F4F6;text-align:left'><th style='padding:5px 8px'>Approver</th>"
             "<th style='padding:5px 8px;text-align:right'>Decided</th><th style='padding:5px 8px;text-align:right'>Average</th><th style='padding:5px 8px'>Slowest</th>"
             "<th style='padding:5px 8px;text-align:right'>Within 1 working day</th><th style='padding:5px 8px;text-align:right'>Waiting now</th><th style='padding:5px 8px'>Oldest waiting</th></tr>"
             f"{rows}</table>")
    return wa, _mail(f"Approval speed · {label}", f"Hi {first}, here is how quickly everyone approved last week — {t['decided']} decisions, average {fmt_h(t['avg_hours'])}. "
                     f"Only working time counts ({WORK_TIME}).", table, link)


def own_message(first: str, label: str, p: dict, items: list, waiting: list, link: str) -> tuple:
    slow = p.get("slowest")
    wa = (f"⏱ Your approval speed · last week {label} (working time only) | Hi {first} — you decided {p['decided']}"
          + (f", average {fmt_h(p['avg_hours'])}" if p["decided"] else "") + (f", slowest {slow['number']} {fmt_h(slow['hours'])}" if slow else "")
          + f" | Still waiting for you now: {p['waiting_now']}" + (f" (oldest {p['oldest_waiting']['number']} · {fmt_h(p['oldest_waiting']['hours'])})" if p["oldest_waiting"] else "")
          + f" | Details: {link}")
    li = "".join(f"<tr><td style='padding:4px 8px'>{_html.escape(x['module_label'])}</td><td style='padding:4px 8px'>{_html.escape(x['number'])}</td>"
                 f"<td style='padding:4px 8px'>{_html.escape(x['title'])}</td><td style='padding:4px 8px;text-align:right'><b>{fmt_h(x['hours'])}</b>{' so far' if x['action'] == 'waiting' else ''}</td></tr>"
                 for x in (waiting[:10] + items[:15]))
    table = ("<table style='border-collapse:collapse;font-size:13px;width:100%'><tr style='background:#F3F4F6;text-align:left'><th style='padding:4px 8px'>Type</th>"
             f"<th style='padding:4px 8px'>No.</th><th style='padding:4px 8px'>What</th><th style='padding:4px 8px;text-align:right'>Working time</th></tr>{li}</table>") if li else ""
    lead = (f"Hi {first}, last week you decided {p['decided']} approval{'s' if p['decided'] != 1 else ''}" + (f" — average {fmt_h(p['avg_hours'])}" if p["decided"] else "")
            + f". {p['waiting_now']} {'is' if p['waiting_now'] == 1 else 'are'} still waiting for you now. Only working time counts ({WORK_TIME}).")
    return wa, _mail(f"Your approval speed · {label}", lead, table, link)


def _mail(head: str, lead: str, table: str, link: str) -> str:
    return (f"<div style='font-family:Arial,sans-serif;color:#111827;max-width:760px'><h2 style='margin:0 0 8px;font-size:18px'>⏱ {_html.escape(head)}</h2>"
            f"<p style='font-size:14px;line-height:1.5'>{_html.escape(lead)}</p>{table}"
            f"<p style='margin-top:16px'><a href='{link}' style='display:inline-block;padding:10px 20px;border-radius:999px;background:#0F766E;color:#fff;font-weight:700;text-decoration:none'>Open the report</a></p></div>")


async def _send(p: dict, head: str, wa: str, html: str, key: str, message: str) -> dict:
    from helpers.notifications import create_notification
    from routes.email_service import send_email
    from routes.whatsapp_service import send_whatsapp_text
    row = {"employee_id": p["employee_id"], "name": p.get("name"), "whatsapp": "no mobile", "email": "no email"}
    if p.get("mobile"):
        try:
            r = await send_whatsapp_text(p["mobile"], wa.replace("\n", " "), context={"module": "routes.approval_speed_report", "kind": "approval_speed_report", "employee_id": p["employee_id"]})
            row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            row["whatsapp"] = f"failed: {e}"
    if p.get("email"):
        try:
            r = await send_email([p["email"]], f"[Nishka One] {head}", html)
            row["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            row["email"] = f"failed: {e}"
    try:
        await create_notification(title=head[:80], message=message[:240], notification_type="approval_speed_report", recipient_employee_id=p["employee_id"],
                                  reference_type="approval_speed", reference_id=key)
    except Exception as e:  # noqa: BLE001
        logger.warning("[approval-speed] bell for %s failed: %s", p["employee_id"], e)
    return row


async def run_weekly(force: bool = False, dry_run: bool = False, only: Optional[list] = None, now: Optional[datetime] = None) -> dict:
    from routes.approval_engine import _person
    from routes.procurement_alerts import _first
    now = now or datetime.now(timezone.utc)
    u = now + UAE
    if not force and (u.weekday() != 0 or not SEND_HOUR <= u.hour < LAST_HOUR):
        return {"skipped": "not Monday 10:00–13:00 UAE", "sent": 0}
    since, until, monday = week_bounds(None, now)
    key, label, link = monday.isoformat(), _label(monday), _link(monday.isoformat())
    if not dry_run and not only and not force:
        try:
            await db[LOG].insert_one({"week": key, "at": now.isoformat(), "status": "running"})
        except Exception:  # noqa: BLE001 — duplicate key: another server (or an earlier tick) already has this week; retry only a failed build
            retry = await db[LOG].update_one({"week": key, "status": "failed"}, {"$set": {"status": "running", "at": now.isoformat()}})
            if not retry.modified_count:
                return {"skipped": f"already sent for the week of {key}", "sent": 0}
    try:
        data = await build(since, until, now)
    except Exception:
        if not dry_run and not only and not force:
            await db[LOG].update_one({"week": key, "status": "running"}, {"$set": {"status": "failed"}})   # the next tick tries again
        raise
    rows = []
    targets = list(OWNER_IDS) + [p["employee_id"] for p in data["people"] if p["employee_id"] not in OWNER_IDS]
    for eid in targets:
        if only and eid not in only:
            continue
        p = await _person(eid)
        if not p or p.get("test"):
            continue
        first = _first(p.get("name") or "") or "there"
        if eid in OWNER_IDS:
            head = f"Approval speed · {label}"
            wa, html = owner_message(first, label, data, link)
            msg = f"{data['totals']['decided']} approvals decided last week, average {fmt_h(data['totals']['avg_hours'])} — tap for everyone's speed."
        else:
            mine = next(x for x in data["people"] if x["employee_id"] == eid)
            head = f"Your approval speed · {label}"
            wa, html = own_message(first, label, mine, [d for d in data["decisions"] if d["approver_id"] == eid], [w for w in data["waiting"] if w["approver_id"] == eid], link)
            msg = f"You decided {mine['decided']} last week" + (f", average {fmt_h(mine['avg_hours'])}" if mine["decided"] else "") + f" · {mine['waiting_now']} waiting now."
        row = {"employee_id": eid, "name": p.get("name"), "whatsapp_text": wa} if dry_run else await _send(p, head, wa, html, key, msg)
        rows.append(row)
    if not dry_run and not only and not force:
        await db[LOG].update_one({"week": key}, {"$set": {"status": "done", "sent": rows}})
    return {"week": key, "label": label, "dry_run": dry_run, "people": len(rows), "results": rows, "sent": sum(1 for r in rows if r.get("whatsapp") == "sent" or r.get("email") == "sent")}


async def ensure_index() -> None:
    await db[LOG].create_index("week", unique=True)


@router.post("/run")
async def run_now(request: Request, dry_run: bool = True, employee_id: Optional[str] = None):
    """Admins / 007: preview (default) or send last week's report now — employee_id limits it to one person (does not count as Monday's)."""
    actor = current_actor(request) or {}
    if not _sees_all(actor):
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_weekly(force=True, dry_run=dry_run, only=[employee_id] if employee_id else None)
