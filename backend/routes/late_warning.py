"""pt.527 — (1) Late-time WhatsApp to staff: a friendly heads-up once their late minutes this pay period pass the warning mark
(default 15 min), and a short notice each time a new ½ day is cut (past the tolerance — default 30 min — then every further 30 min).
Checked every 30 min between 09:00 and 21:00 UAE after the BioTime punches arrive; once per person per mark (late_warning_log).
(2) On the 25th at 10:00 UAE, HR gets the list of staff who still have no salary set (once a month, salary_reminder_log).
All rules live in Monthly Attendance Sheet → Late rules. QA people are never messaged."""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.session_auth import actor_rank, current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Attendance"])
UAE = timezone(timedelta(hours=4))
LOG, SAL_LOG = "late_warning_log", "salary_reminder_log"
HOURS = (9, 21)


def _first(name: str) -> str:
    return (str(name or "").split() or [""])[0].title() or "there"


def _dm(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}"


async def collect(today: date) -> dict:
    """This pay period so far: [{employee_id, name, used, cuts}] for everyone with late minutes, plus the period dates."""
    from routes.attendance_sheet import codes_for, employees, late_settings, pay_period, period_key, totals
    st = await late_settings()
    y, m = (int(x) for x in period_key(today.isoformat(), int(st.get("cutoff_day") or 0)).split("-"))
    pp = pay_period(y, m, st)
    window = [d for d in pp["carried"] + pp["head"] if d <= today.isoformat()]
    emps = [e for e in await employees() if not e["exempt"]]
    grid = await codes_for(emps, window) if emps and window else {}
    people = []
    for e in emps:
        t = totals(grid.get(e["employee_id"], {}))
        if t["late_min"]:
            people.append({"employee_id": e["employee_id"], "name": e["name"], "used": t["late_min"], "lates": t["late_days"], "cuts": t["late_hd"]})
    return {"settings": st, "period": f"{y}-{m:02d}", "from": (pp["carried"] or pp["head"])[0], "to": pp["head"][-1], "people": people}


def message(kind: str, p: dict, c: dict) -> str:
    from routes.attendance_sheet import active_rules, halves, rule_text
    span = f"{_dm(c['from'])}–{_dm(c['to'])}"
    rules = "; ".join(rule_text(r) for r in active_rules(c["settings"])) or "late time is checked by HR"
    lates = f"{p.get('lates', 0)} late{'s' if p.get('lates', 0) != 1 else ''}"
    if kind == "warn":
        return (f"Hi {_first(p['name'])} 👋 A gentle reminder: you have been *{p['used']} min late* this pay period ({span}, {lates}). "
                f"Salary rule: {rules}. Let's be on time 🙂 — Nishka HR")
    return (f"Hi {_first(p['name'])}, your late time this pay period ({span}) is *{p['used']} min* ({lates}), "
            f"so *{halves(p['cuts'])}* will be cut from your salary. Rule: {rules}. Please be on time 🙏 — Nishka HR")


async def _send(eid: str, text: str, kind: str) -> str:
    from routes.approval_engine import _person
    from routes.whatsapp_service import send_whatsapp_text
    p = await _person(eid)
    if not p or p.get("test"):
        return "skipped"
    if not p.get("mobile"):
        return "no mobile"
    try:
        r = await send_whatsapp_text(p["mobile"], text, context={"module": "routes.late_warning", "kind": kind, "employee_id": eid})
        return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
    except Exception as e:  # noqa: BLE001
        return f"failed: {e}"


async def run_late(force: bool = False, dry_run: bool = False, only: Optional[list] = None) -> dict:
    now = datetime.now(UAE)
    if not force and not HOURS[0] <= now.hour < HOURS[1]:
        return {"skipped": "outside 09:00–21:00 UAE", "sent": 0}
    if not force and not (await late_settings_now()).get("messages_live"):
        return {"skipped": "waiting for HR to check the attendance sheet and start the messages", "sent": 0}
    c = await collect(now.date())
    st = c["settings"]
    rows, sent = [], 0
    for p in c["people"]:
        if only and p["employee_id"] not in only:
            continue
        if st.get("cut_notice_on") and p["cuts"]:
            kind, n = "cut", p["cuts"]
        elif st.get("warn_on") and p["used"] > int(st.get("warn_at_min") or 0) and not p["cuts"]:
            kind, n = "warn", 1
        else:
            continue
        key = {"employee_id": p["employee_id"], "period": c["period"], "kind": kind}
        if await db[LOG].find_one({**key, "n": {"$gte": n}}):
            continue
        row = {**p, "kind": kind, "text": message(kind, p, c)}
        if not dry_run:
            try:
                await db[LOG].insert_one({**key, "n": n, "used": p["used"], "at": datetime.now(timezone.utc).isoformat()})
            except Exception:  # noqa: BLE001 — duplicate: another server already sent this one
                continue
            row["whatsapp"] = await _send(p["employee_id"], row["text"], f"late_{kind}")
            sent += row["whatsapp"] == "sent"
        rows.append(row)
    return {"period": c["period"], "from": c["from"], "to": c["to"], "dry_run": dry_run, "sent": sent, "results": rows}


async def late_settings_now() -> dict:
    from routes.attendance_sheet import late_settings
    return await late_settings()


async def run_salary_reminder(force: bool = False, dry_run: bool = False) -> dict:
    from routes.attendance_sheet import employees
    from routes.procurement_alerts import app_url
    now = datetime.now(UAE)
    if not force and not (now.day == 25 and 10 <= now.hour < 13):
        return {"skipped": "only on the 25th, 10:00–13:00 UAE", "sent": 0}
    month = now.strftime("%Y-%m")
    have = set(await db.employee_salaries.distinct("employee_id"))
    missing = [e for e in await employees() if e["employee_id"] not in have]
    if not missing:
        return {"month": month, "missing": 0, "sent": 0}
    if not dry_run and not force:
        try:
            await db[SAL_LOG].insert_one({"month": month, "at": datetime.now(timezone.utc).isoformat(), "missing": len(missing)})
        except Exception:  # noqa: BLE001 — already reminded this month
            return {"skipped": f"already reminded for {month}", "sent": 0}
    names = ", ".join(f"{_first(e['name'])} ({e['employee_id']})" for e in missing[:25]) + (f" +{len(missing) - 25} more" if len(missing) > 25 else "")
    text = (f"🧾 Payroll reminder — *{len(missing)} staff* still have no salary set: {names}. Please upload the salary sheet before payroll: "
            f"portal → Payroll → Employee Salary, or the app → Employee Salaries. {app_url()}")
    hr = [u["employee_id"] async for u in db.users.find({"role": "hr", "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1})]
    rows, sent = [], 0
    for eid in hr:
        row = {"employee_id": eid, "text": text}
        if not dry_run:
            row["whatsapp"] = await _send(eid, text, "salary_reminder")
            sent += row["whatsapp"] == "sent"
        rows.append(row)
    return {"month": month, "missing": len(missing), "dry_run": dry_run, "sent": sent, "results": rows}


async def late_loop() -> None:
    await db[LOG].create_index([("employee_id", 1), ("period", 1), ("kind", 1), ("n", 1)], unique=True)
    logger.info("[late-warning] late-time WhatsApp scheduler started (every 30 min, 09:00–21:00 UAE)")
    while True:
        try:
            res = await run_late()
            if res.get("sent"):
                logger.info("[late-warning] %s: %s WhatsApp sent", res["period"], res["sent"])
        except Exception as e:  # noqa: BLE001
            logger.error("[late-warning] loop error: %s", e)
        await asyncio.sleep(1800)


async def salary_reminder_loop() -> None:
    await db[SAL_LOG].create_index("month", unique=True)
    while True:
        try:
            res = await run_salary_reminder()
            if res.get("sent"):
                logger.info("[salary-reminder] %s: %s staff missing, %s WhatsApp sent", res["month"], res["missing"], res["sent"])
        except Exception as e:  # noqa: BLE001
            logger.error("[salary-reminder] loop error: %s", e)
        await asyncio.sleep(900)


async def _admin(request: Request) -> None:
    """Admins, or HR with 'Monthly Attendance Sheet' → update (they preview the messages before they go out)."""
    from helpers.permissions import verify_permission
    actor = current_actor(request) or {}
    if actor_rank(actor) < 1000 and not await verify_permission(str(actor.get("employee_id") or ""), "attendance_sheet", "update"):
        raise HTTPException(status_code=403, detail="Only HR, Super Admin and 007 can do this")


@router.post("/attendance/late-warning/run")
async def late_now(request: Request, dry_run: bool = True, employee_id: Optional[str] = None):
    """Admin: preview (default) or send the late-time WhatsApp now — employee_id limits it to one person."""
    await _admin(request)
    return await run_late(force=True, dry_run=dry_run, only=[employee_id] if employee_id else None)


@router.post("/payroll/salary-reminder/run")
async def salary_reminder_now(request: Request, dry_run: bool = True):
    """Admin: preview (default) or send the 'staff with no salary' WhatsApp to HR now."""
    await _admin(request)
    return await run_salary_reminder(force=True, dry_run=dry_run)


class LiveIn(BaseModel):
    on: bool


@router.post("/attendance/late-warning/live")
async def late_messages_live(body: LiveIn, request: Request):
    """HR: 'I have checked the attendance sheet — start the late-time WhatsApp to staff' (or pause them)."""
    await _admin(request)
    actor = current_actor(request) or {}
    by = actor.get("name") or actor.get("employee_id")
    await db.attendance_sheet_settings.update_one({"key": "late"}, {"$set": {"key": "late", "messages_live": body.on, "messages_live_by": by,
                                                                          "messages_live_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    await db.audit_log.insert_one({"action": "late_messages_live" if body.on else "late_messages_paused", "by": actor.get("employee_id"), "at": datetime.now(timezone.utc).isoformat()})
    return await late_settings_now()
