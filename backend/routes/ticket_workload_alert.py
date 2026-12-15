# ruff: noqa: E501
"""pt.640 — Workload alert (every day 10:00 UAE): when ONE person of a department holds at least twice as many open tickets as each of the
others who handle that department — and at least 3 more — the department's Level 2 and Level 3 people and HR get one note: in the app,
on WhatsApp and by e-mail, listing every such department they look after. It comes again each morning while the load stays that way and
nothing is sent when the load is even. Compared: the department's Level 1 people and the people named on an issue type (not backups, not
Level 2 / 3). Someone on approved leave today is not counted among 'the others'. Runs from the server's own clock
(routes/scheduled_jobs.scheduler_loop), claimed once per person per day so two servers never double-send."""
import html
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from pymongo.errors import DuplicateKeyError

from database import db
from helpers.date_fmt import fmt_ddmmyyyy
from routes.ticket_type_route import _active, away_until, dmy, level_1_people

logger = logging.getLogger(__name__)
UAE = timedelta(hours=4)
AT, CATCH_UP_H = (10, 0), 3
TIMES, MIN_GAP, NAMES_MAX = 2, 3, 4
JOB, LABEL, SENT, KIND = "ticket-workload-alert", "Uneven ticket load → Level 2 / Level 3 / HR", "ticket_workload_alerts", "ticket_workload_alert"
_done_day = ""
_indexed = False


def due(uae: datetime) -> bool:
    slot = uae.replace(hour=AT[0], minute=AT[1], second=0, microsecond=0)
    return slot <= uae < slot + timedelta(hours=CATCH_UP_H)


def uneven_of(people: List[dict]) -> Optional[dict]:
    """[{employee_id, name, open, away_until}] → {top, others} when one person holds at least TIMES × the open tickets of each of the
    others at work today and at least MIN_GAP more; None when the load is even (or there is nobody at work to compare with)."""
    if len(people) < 2:
        return None
    top = max(people, key=lambda p: p["open"])
    others = sorted((p for p in people if p is not top and not p.get("away_until")), key=lambda p: -p["open"])
    if not others:
        return None
    nxt = others[0]["open"]
    return {"top": top, "others": others} if top["open"] >= TIMES * nxt and top["open"] - nxt >= MIN_GAP else None


async def uneven(test_only: bool = False) -> List[dict]:
    """Every active department whose load is uneven right now. `test_only` = QA accounts and their tickets only; the scheduled run never counts them."""
    from routes.ticket_escalation import OPEN_FOR_ESCALATION
    qa = set(await db.users.distinct("employee_id", {"is_test_account": True}))
    cats = [c async for c in db.ticket_categories.find({"is_active": {"$ne": False}}, {"_id": 0, "category_id": 1, "name": 1, "types": 1}).sort("name", 1)]
    ids = [c["category_id"] for c in cats]
    routings = {r["category"]: r async for r in db.ticket_routing_settings.find({"category": {"$in": ids}}, {"_id": 0})}
    match = {"category": {"$in": ids}, "status": {"$in": OPEN_FOR_ESCALATION}, "created_by": {"$in" if test_only else "$nin": sorted(qa)}, **({} if test_only else {"is_test": {"$ne": True}})}
    held = {(r["_id"]["c"], str(r["_id"].get("p") or "")): r["n"] async for r in db.tickets.aggregate([{"$match": match}, {"$group": {"_id": {"c": "$category", "p": "$assigned_to"}, "n": {"$sum": 1}}}])}
    rows = []
    for c in cats:
        cid, routing = c["category_id"], routings.get(c["category_id"]) or {}
        l1 = level_1_people(routing)
        who = [p["employee_id"] for p in l1] + [str((t.get("handler") or {}).get("employee_id") or "") for t in c.get("types") or []]
        people = []
        for eid in dict.fromkeys(i for i in who if i and (i in qa) == test_only):
            u = await _active(eid)
            if u:
                away = await away_until(eid)
                people.append({"employee_id": eid, "name": u.get("name") or eid, "open": held.get((cid, eid), 0), "away_until": dmy(away) if away else None})
        hit = uneven_of(people)
        if hit:
            heads = [str((routing.get(k) or {}).get("employee_id") or "") for k in ("level_2", "level_3")]
            rows.append({"category": cid, "name": c.get("name") or cid, **hit, "heads": [h for h in dict.fromkeys(heads) if h and (h in qa) == test_only], "can_spread": len(l1) > 1})
    return rows


def line(r: dict) -> str:
    top, others = r["top"], r["others"]
    rest = ", ".join(f"{p['name']} {p['open']}" for p in others[:NAMES_MAX]) + (f" …and {len(others) - NAMES_MAX} more" if len(others) > NAMES_MAX else "")
    return (f"{r['name']}: {top['name']} holds {top['open']} open ticket{'' if top['open'] == 1 else 's'}"
            + (f" (on leave until {top['away_until']})" if top.get("away_until") else "") + f" — the other{'' if len(others) == 1 else 's'}: {rest}")


def title_of(rows: List[dict]) -> str:
    return f"Uneven ticket load — {rows[0]['name'] if len(rows) == 1 else str(len(rows)) + ' departments'}"


def advice(rows: List[dict]) -> str:
    return ("Helpdesk → Workload shows who holds what." + (" Tickets nobody has started can be moved with 'Spread the load' (portal → Ticket Routing)." if any(r["can_spread"] for r in rows) else ""))


def workload_link() -> str:
    from routes.procurement_alerts import app_url
    return f"{app_url()}/tickets/workload"


def alert_mail(first: str, rows: List[dict], day: str) -> str:
    th = "padding:8px 10px;text-align:left;font-size:11px;color:#6B7280;text-transform:uppercase;letter-spacing:.4px;border-bottom:1px solid #E5E7EB"
    td = "padding:9px 10px;font-size:13px;color:#374151;border-bottom:1px solid #F3F4F6;vertical-align:top"
    e = html.escape
    body = "".join(
        f"<tr><td style='{td}'><b>{e(r['name'])}</b></td>"
        f"<td style='{td};color:#B91C1C;font-weight:700'>{e(r['top']['name'])} — {r['top']['open']}{' · on leave until ' + e(r['top']['away_until']) if r['top'].get('away_until') else ''}</td>"
        f"<td style='{td}'>{'<br>'.join(e(p['name']) + ' — ' + str(p['open']) for p in r['others'])}</td></tr>" for r in rows)
    n = len(rows)
    return ("<div style='font-family:Arial,Helvetica,sans-serif;max-width:760px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
            "<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · UNEVEN TICKET LOAD</div>"
            f"<div style='padding:18px;color:#374151;font-size:14px'><p style='margin:0 0 12px'>Hi {e(first)}, on {fmt_ddmmyyyy(day)} one person holds at least twice as many open tickets "
            f"as the others in {'this department' if n == 1 else 'these ' + str(n) + ' departments'}:</p>"
            f"<table style='width:100%;border-collapse:collapse'><tr><th style='{th}'>Department</th><th style='{th}'>Holds the most (open tickets)</th><th style='{th}'>The others</th></tr>{body}</table>"
            f"<p style='margin:14px 0 0;color:#6B7280;font-size:12.5px'>{e(advice(rows))} <a href='{e(workload_link())}' style='color:#C04365'>Open the workload</a>. "
            "This note comes every morning while the load stays this uneven.</p></div></div>")


async def send_alerts(day: str, test_only: bool = False) -> dict:
    """One app note + one WhatsApp + one e-mail per person for `day` (UAE): a department's Level 2 / Level 3 for their department, HR for all of them."""
    global _indexed
    rows = await uneven(test_only)
    if not rows:
        return {"day": day, "departments": [], "people": [], "skipped": "the load is even"}
    if not _indexed:
        await db[SENT].create_index("key", unique=True)
        _indexed = True
    from helpers.security_alerts import login_alert_email
    from routes import leave_doc_reminder as REM
    from routes.ticket_escalation import _ping
    hr, per = set(await REM._hr_people(test_only)), {}
    for r in rows:
        for eid in set(r["heads"]) | hr:
            per.setdefault(eid, []).append(r)
    people = []
    for eid in sorted(per):
        mine = per[eid]
        key = f"{eid}:{day}"
        try:
            await db[SENT].insert_one({"key": key, "employee_id": eid, "day": day, "departments": [r["category"] for r in mine], "at": datetime.now(timezone.utc).isoformat()})
        except DuplicateKeyError:
            continue
        u = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "password": 0, "password_hash": 0})
        if not u:
            continue
        title, lines = title_of(mine), [line(r) for r in mine]
        told = await _ping(eid, title, " · ".join(lines) + ". " + advice(mine), f"⚖️ {title} | " + " | ".join(lines) + f" | Open: {workload_link()}", KIND, mine[0]["category"], reference_type="ticket_workload")
        how, email = ["app"] + ([f"whatsapp: {told['whatsapp']}"] if told.get("whatsapp") else []), login_alert_email(u)[0]
        if email:
            try:
                from routes.email_service import send_email
                res = await send_email([email], f"[Nishka One] {title} — {fmt_ddmmyyyy(day)}", alert_mail((u.get("name") or "").split(" ")[0].title() or "there", mine, day))
                how.append("email" if res.get("success") or res.get("suppressed") else f"email failed: {res.get('message') or res.get('error') or 'unknown'}")
            except Exception as e:  # noqa: BLE001
                logger.warning("[workload-alert] e-mail to %s failed: %s", eid, e)
        else:
            how.append("no email")
        await db[SENT].update_one({"key": key}, {"$set": {"channels": how}})
        people.append({"employee_id": eid, "departments": [r["category"] for r in mine], "channels": how})
    return {"day": day, "departments": [{"category": r["category"], "top": r["top"]["employee_id"], "open": r["top"]["open"], "next": r["others"][0]["open"]} for r in rows], "people": people}


async def tick(now: Optional[datetime] = None) -> Optional[dict]:
    """Every minute from the server's own clock: at 10:00 UAE (up to 3 hours late after a restart), once per day."""
    global _done_day
    uae = (now or datetime.now(timezone.utc)) + UAE
    day = uae.date().isoformat()
    if _done_day == day or not due(uae):
        return None
    from routes import scheduled_jobs as SJ
    await SJ._ensure_index()
    _done_day = day
    try:
        await db[SJ.RUNS].insert_one({"key": f"{JOB}:{day}", "job": JOB, "label": LABEL, "mode": "live", "by": "scheduler", "started_at": datetime.now(timezone.utc).isoformat()})
    except DuplicateKeyError:
        return None
    res, err = None, None
    try:
        res = await send_alerts(day)
    except Exception as e:  # noqa: BLE001
        logger.exception("[workload-alert] failed: %s", e)
        err = str(e)[:300]
    await db[SJ.RUNS].update_one({"key": f"{JOB}:{day}"}, {"$set": {"finished_at": datetime.now(timezone.utc).isoformat(), "result": res, "error": err}})
    logger.info("[workload-alert] %s → %s", day, err or len((res or {}).get("departments") or []))
    return res
