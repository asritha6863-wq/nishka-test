"""pt.524 — Monday 10:30 UAE WhatsApp about LAST week's (Mon–Sun) missing punch-ins: days someone was expected at work (not on
week off, leave or a holiday, not 'no punch needed') with no machine or app punch, per the Monthly Attendance Sheet.
Each store head gets his own store ("HAMDAN: Dehin 2, Rajesh 3, Robin 4"); HR and 007 get every branch. Once per week
(claimed in missed_punch_alert_log, safe on several servers); QA people never included or messaged."""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.session_auth import actor_rank, current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/attendance", tags=["Attendance"])
LOG = "missed_punch_alert_log"
UAE = timezone(timedelta(hours=4))
SEND_AT, LAST_HOUR = (10, 30), 13
ALL_LIST_IDS = ("007",)


def _last_week(today: date) -> list:
    mon = today - timedelta(days=today.weekday() + 7)
    return [(mon + timedelta(days=i)).isoformat() for i in range(7)]


def _first(name: str) -> str:
    return (str(name or "").split() or [""])[0].title()


def _names(people: list) -> str:
    firsts = [_first(p["name"]) for p in people]
    return ", ".join(f"{f}{' (' + p['employee_id'] + ')' if firsts.count(f) > 1 else ''} {p['days']}" for f, p in zip(firsts, people))


async def collect(days: list) -> dict:
    """{branch: [{employee_id, name, days}]} — biggest gaps first."""
    from routes.attendance_sheet import codes_for, employees
    emps = await employees()
    grid = await codes_for(emps, days) if emps else {}
    out: dict = {}
    for e in emps:
        n = sum(1 for d in days if grid[e["employee_id"]][d]["c"] == "A")
        if n:
            out.setdefault(e["branch"], []).append({"employee_id": e["employee_id"], "name": e["name"], "days": n})
    for b in out:
        out[b].sort(key=lambda p: (-p["days"], p["name"]))
    return dict(sorted(out.items()))


async def run_weekly(force: bool = False, dry_run: bool = False) -> dict:
    from helpers.branch_scope import normalize_branch
    from routes import procurement_alerts as alerts
    from routes.approval_engine import _person
    from routes.whatsapp_service import send_whatsapp_text
    now = datetime.now(UAE)
    if not force and (now.weekday() != 0 or (now.hour, now.minute) < SEND_AT or now.hour >= LAST_HOUR):
        return {"skipped": "only Mondays 10:30–13:00 UAE", "sent": 0}
    days = _last_week(now.date())
    week = f"{days[0][8:]}/{days[0][5:7]}–{days[-1][8:]}/{days[-1][5:7]}"
    if not dry_run:
        try:
            await db[LOG].insert_one({"week": days[0], "at": datetime.now(timezone.utc).isoformat(), "status": "running"})
        except Exception:  # noqa: BLE001 — duplicate key: already sent for this week
            return {"skipped": f"already sent for the week of {days[0]}", "sent": 0}
    missing = await collect(days)
    tail = "Days with no machine or app punch (week offs, leave, holidays not counted). Please check with your staff and send leave / corrections to HR."
    msgs: dict = {}
    heads = {normalize_branch(k): v for k, v in (await alerts.branch_heads()).items()}
    for b, people in missing.items():
        head = (alerts.store_head_ids({"branch": b}, {b: heads.get(b) or {}}) or [None])[0]
        if head and b != "HO":
            msgs.setdefault(head, []).append(f"{b}: {_names(people)}")
    full = " · ".join(f"{b}: {_names(p)}" for b, p in missing.items())
    hr = [u["employee_id"] async for u in db.users.find({"role": "hr", "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1})]
    for eid in list(dict.fromkeys(hr + list(ALL_LIST_IDS))):
        if full:
            msgs[eid] = [full]
    rows, sent = [], 0
    for eid, parts in msgs.items():
        p = await _person(eid)
        if not p or p.get("test"):
            continue
        text = f"🕘 Missing punch-ins last week ({week}) · {' · '.join(parts)} | {tail}"
        row = {"employee_id": eid, "name": p.get("name"), "text": text}
        if not dry_run:
            if p.get("mobile"):
                try:
                    r = await send_whatsapp_text(p["mobile"], text, context={"module": "routes.missed_punch_alert", "kind": "missed_punch_weekly", "employee_id": eid})
                    row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
                except Exception as e:  # noqa: BLE001
                    row["whatsapp"] = f"failed: {e}"
                sent += row["whatsapp"] == "sent"
            else:
                row["whatsapp"] = "no mobile"
        rows.append(row)
    if not dry_run:
        await db[LOG].update_one({"week": days[0]}, {"$set": {"status": "done", "sent": sent, "recipients": [{k: v for k, v in r.items() if k != "text"} for r in rows]}})
    return {"week": days, "dry_run": dry_run, "sent": sent, "missing": missing, "results": rows}


async def weekly_loop() -> None:
    await db[LOG].create_index("week", unique=True)
    logger.info("[missed-punch] Monday 10:30 UAE missing punch-in WhatsApp scheduler started")
    while True:
        try:
            res = await run_weekly()
            if res.get("results"):
                logger.info("[missed-punch] week %s: %s people, %s WhatsApp sent", res["week"][0], len(res["results"]), res["sent"])
        except Exception as e:  # noqa: BLE001
            logger.error("[missed-punch] loop error: %s", e)
        await asyncio.sleep(300)


@router.post("/missed-punch-alert/run")
async def run_now(request: Request, dry_run: bool = True):
    """Admin: preview (default) or send last week's missing punch-in WhatsApp now."""
    if actor_rank(current_actor(request) or {}) < 1000:
        raise HTTPException(status_code=403, detail="Admins only")
    return await run_weekly(force=True, dry_run=dry_run)
