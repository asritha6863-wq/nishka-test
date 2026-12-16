"""pt.531 — The server's own clock for the jobs that only had an Emergent platform cron. The live (Render) server runs no platform
cron, so since October / November these had stopped: morning briefing, scheme reminders / digests / payout sheet, upload alerts,
store-head digest, CRM uploader reminder. (Travel passport / approver / finance digests already run from the hourly travel loop.)
Mode (settings 'scheduled_jobs'): trial (default — every WhatsApp / e-mail / in-app goes to 007 only, helpers/delivery_trial) · live · off.
Each job runs once per UAE day (weekly ones on Monday), claimed in scheduled_job_runs so two servers never double-send.
Also the 'App launched' password jobs (WhatsApp password reminders + Branch Password Race update) — those go to the real people."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from database import db
from helpers import delivery_trial
from helpers.audit import log_audit
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scheduled-jobs", tags=["scheduled-jobs"])
RUNS = "scheduled_job_runs"
MODES = ("trial", "live", "off")
UAE = timedelta(hours=4)
CATCH_UP_H = 3
REMIND_AFTER_DAYS = 3
DIGEST_AT = (21, 30)
_BG: set = set()
_indexed = False


# ── the jobs ──────────────────────────────────────────────────────────
async def _briefing():
    from routes.ai_briefing import run_briefing
    r = await run_briefing()
    return r.get("skipped") or [{k: x.get(k) for k in ("scope", "skipped", "error", "recipients", "whatsapp_sent") if x.get(k) is not None} for x in r.get("results", [])]


async def _scheme_overdue():
    from routes.scheme_targets import run_overdue_reminders
    r = await run_overdue_reminders()
    return {"reminded_people": r.get("reminded_people"), **({"skipped": r["skipped"]} if r.get("skipped") else {})}


async def _customer_nudges():
    from routes.scheme_payouts import run_customer_nudge_job
    return await run_customer_nudge_job()


async def _store_head():
    from routes.customer_access import run_store_head_digest
    r = await run_store_head_digest(dry_run=False)
    return {"sent": r.get("sent"), **({"skipped": r["skipped"]} if r.get("skipped") else {})}


async def _crm_uploader():
    from routes.customer_access import run_uploader_reminder
    r = await run_uploader_reminder(dry_run=False)
    return r.get("skipped") or {"sent": r.get("sent")}


async def _pending_upload():
    from routes.upload_alerts import run_alert
    r = await run_alert(dry_run=False)
    return r.get("skipped") or {"missing": r.get("missing"), "recipients": len(r.get("recipients") or [])}


async def _weekly_payout():
    from routes.scheme_payouts import run_weekly_payout_job
    return await run_weekly_payout_job()


async def _overdue_sheet():
    from routes.scheme_payouts import run_overdue_sheet_job
    return await run_overdue_sheet_job()


async def _scheme_upload():
    from routes.upload_alerts import run_scheme_weekly
    r = await run_scheme_weekly(dry_run=False)
    return r.get("skipped") or {"sent": r.get("sent")}


async def _monday_stock():
    from helpers.stock_digest import run_monday_report
    return await run_monday_report()


async def _pw_reminders():
    from routes.signin_security import run_password_auto_reminders
    return await run_password_auto_reminders()


async def _pw_race():
    from routes.signin_security import run_race_updates
    return await run_race_updates()


async def _approver_access():
    from routes.approver_access import run_weekly_report   # pt.560
    return await run_weekly_report()


MON = 0
JOBS = [
    {"key": "scheme-overdue-reminders", "label": "Scheme overdue → salespeople", "h": 9, "m": 30, "fn": _scheme_overdue},
    {"key": "ai-morning-briefing", "label": "Morning briefing (company + each store)", "h": 10, "m": 0, "fn": _briefing},
    {"key": "scheme-customer-nudges", "label": "Scheme instalment reminders → customers", "h": 10, "m": 0, "fn": _customer_nudges},
    {"key": "crm-uploader-reminder", "label": "CRM customer-file reminder", "h": 10, "m": 0, "fn": _crm_uploader},
    {"key": "store-head-digest", "label": "Store-head scheme digest", "h": 10, "m": 30, "fn": _store_head},
    {"key": "pending-upload-alert", "label": "Sales file not uploaded (21:00)", "h": 21, "m": 0, "fn": _pending_upload},
    {"key": "scheme-weekly-payout", "label": "Scheme payout sheet (Monday)", "h": 8, "m": 0, "weekday": MON, "fn": _weekly_payout},
    {"key": "scheme-overdue-sheet", "label": "Overdue sheet e-mail to stores (Monday)", "h": 8, "m": 15, "weekday": MON, "fn": _overdue_sheet},
    {"key": "scheme-upload-reminder", "label": "Scheme report upload reminder (Monday)", "h": 14, "m": 0, "weekday": MON, "fn": _scheme_upload},
    {"key": "approver-access-weekly", "label": "Approvers without Procurement access (Monday)", "h": 10, "m": 0, "weekday": MON, "fn": _approver_access},
    # pt.550 — no clock time: starts when Monday's gold rates are saved on the sales upload (helpers/stock_digest.after_rates_saved)
    {"key": "monday-stock-report", "label": "Monday stock report → management", "h": 0, "m": 0, "weekday": MON, "fn": _monday_stock, "event": True},
    {"key": "password-race", "label": "Branch Password Race → store managers", "h": 10, "m": 15, "fn": _pw_race, "launch": True},
    {"key": "password-reminders", "label": "WhatsApp password reminders (every 2 days)", "h": 11, "m": 0, "fn": _pw_reminders, "launch": True},
]
BY_KEY = {j["key"]: j for j in JOBS}


# ── settings / state ──────────────────────────────────────────────────
async def settings() -> Dict[str, Any]:
    s = await db.settings.find_one({"setting_type": "scheduled_jobs"}, {"_id": 0}) or {}
    return {"mode": s.get("mode") if s.get("mode") in MODES else "trial", "trial_to": s.get("trial_to") or "007",
            "trial_started_at": s.get("trial_started_at"), "trial_reminded_at": s.get("trial_reminded_at"),
            "updated_at": s.get("updated_at"), "updated_by": s.get("updated_by")}


async def _set(patch: Dict[str, Any]) -> None:
    await db.settings.update_one({"setting_type": "scheduled_jobs"}, {"$set": {"setting_type": "scheduled_jobs", **patch}}, upsert=True)


async def _launched() -> bool:
    from routes.signin_security import settings as ss
    return bool((await ss())["app_launched"])


async def _ensure_index() -> None:
    global _indexed
    if not _indexed:
        await db[RUNS].create_index("key", unique=True)
        await db[RUNS].create_index([("job", 1), ("started_at", -1)])
        _indexed = True


def _short(v: Any) -> Any:
    s = str(v)
    return v if len(s) <= 600 else s[:600] + "…"


def _spawn(coro) -> None:
    t = asyncio.get_event_loop().create_task(coro)
    _BG.add(t)
    t.add_done_callback(_BG.discard)


async def run_job(job: Dict[str, Any], key: str, trial: bool, by: str) -> Dict[str, Any]:
    await _ensure_index()
    now = datetime.now(timezone.utc).isoformat()
    try:
        await db[RUNS].insert_one({"key": key, "job": job["key"], "label": job["label"], "mode": "trial" if trial else "live", "by": by, "started_at": now})
    except DuplicateKeyError:
        return {"skipped": "already ran"}
    cfg = await settings()
    tok = st = None
    if trial:
        tok, st = await delivery_trial.begin(job["key"], job["label"], cfg["trial_to"])
        if not cfg["trial_started_at"]:
            await _set({"trial_started_at": now})
    res, err = None, None
    try:
        res = await job["fn"]()
    except Exception as e:  # noqa: BLE001
        logger.exception("[scheduled-jobs] %s failed: %s", job["key"], e)
        err = str(e)[:300]
    finally:
        if tok is not None:
            delivery_trial.end(tok)
    upd = {"finished_at": datetime.now(timezone.utc).isoformat(), "result": _short(res), "error": err, **(delivery_trial.summary(st) if st else {})}
    await db[RUNS].update_one({"key": key}, {"$set": upd})
    logger.info("[scheduled-jobs] %s (%s) → %s", job["key"], "trial" if trial else "live", err or _short(res))
    return upd


async def tick(now: Optional[datetime] = None) -> list:
    """Start every job whose time has come today (up to CATCH_UP_H hours late after a restart) and that has not run yet."""
    await _ensure_index()
    uae = (now or datetime.now(timezone.utc)) + UAE
    cfg = await settings()
    launched = await _launched()
    started = []
    for j in JOBS:
        if j.get("event") or (j.get("launch") and not launched) or (not j.get("launch") and cfg["mode"] == "off"):
            continue
        if j.get("weekday") is not None and uae.weekday() != j["weekday"]:
            continue
        slot = uae.replace(hour=j["h"], minute=j["m"], second=0, microsecond=0)
        if not slot <= uae < slot + timedelta(hours=CATCH_UP_H):
            continue
        key = f"{j['key']}:{uae.date().isoformat()}"
        if await db[RUNS].find_one({"key": key}, {"_id": 1}):
            continue
        _spawn(run_job(j, key, trial=cfg["mode"] == "trial" and not j.get("launch"), by="scheduler"))
        started.append(j["key"])
    await _trial_housekeeping(cfg, uae)
    return started


async def _wa_to(eid: str, text: str, kind: str) -> Dict[str, Any]:
    from helpers.email_settings import normalize_phone_intl
    from routes.otp_auth import _choose_otp_mobile
    from routes.whatsapp_service import send_whatsapp_text
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0}) or {}
    raw, _ = _choose_otp_mobile(u)
    mobile = normalize_phone_intl(raw, nationality=u.get("nationality")) if raw else ""
    if not mobile:
        return {"success": False, "error": "no mobile"}
    return await send_whatsapp_text(mobile, text, context={"module": "routes.scheduled_jobs", "kind": kind, "employee_id": eid})


def trial_reminder_text(days: int) -> str:
    return (f"🧪 Scheduled jobs — the trial has run for {days} days: the morning briefing, scheme reminders, upload alerts and digests "
            f"are still going ONLY to you. When you are happy, open the admin portal → Scheduled Jobs and switch to Live so the real "
            f"people (and customers) get them. Nothing changes until you switch.")


async def _trial_housekeeping(cfg: Dict[str, Any], uae: datetime) -> None:
    if cfg["mode"] != "trial":
        return
    started = cfg["trial_started_at"]
    if started and not cfg["trial_reminded_at"]:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(started)
        if age >= timedelta(days=REMIND_AFTER_DAYS):
            await _set({"trial_reminded_at": datetime.now(timezone.utc).isoformat()})
            await _wa_to(cfg["trial_to"], trial_reminder_text(age.days), "scheduled_jobs_trial_reminder")
    if (uae.hour, uae.minute) >= DIGEST_AT:
        day = uae.date().isoformat()
        key = f"trial-digest:{day}"
        if await db[RUNS].find_one({"key": key}, {"_id": 1}):
            return
        since = (uae.replace(hour=0, minute=0, second=0, microsecond=0) - UAE).replace(tzinfo=timezone.utc).isoformat()
        runs = [r async for r in db[RUNS].find({"mode": "trial", "started_at": {"$gte": since}, "job": {"$in": list(BY_KEY)}}, {"_id": 0}).sort("started_at", 1)]
        if not runs:
            return
        try:
            await db[RUNS].insert_one({"key": key, "job": "trial-digest", "started_at": datetime.now(timezone.utc).isoformat()})
        except DuplicateKeyError:
            return
        await _wa_to(cfg["trial_to"], digest_text(runs, uae), "scheduled_jobs_trial_digest")


def digest_text(runs: list, uae: datetime) -> str:
    lines = [f"🧪 Scheduled-jobs trial · {uae.strftime('%d/%m')} — what would have gone out today (only you received samples):"]
    for r in runs:
        c = r.get("counts") or {}
        n = (c.get("whatsapp") or 0) + (c.get("email") or 0) + (c.get("inapp") or 0)
        at = (datetime.fromisoformat(r["started_at"]) + UAE).strftime("%H:%M")
        what = (f"{c.get('whatsapp', 0)} WhatsApp · {c.get('email', 0)} e-mail · {c.get('inapp', 0)} in-app → {len(r.get('would_reach') or [])} people"
                if n else ("error: " + r["error"][:80] if r.get("error") else "nothing to send"))
        lines.append(f"• {at} {r.get('label') or r['job']} — {what}")
    lines.append("Switch to Live in the admin portal → Scheduled Jobs when ready.")
    return "\n".join(lines)


async def scheduler_loop() -> None:
    logger.info("[scheduled-jobs] loop started (every 60 s)")
    await asyncio.sleep(90)
    while True:
        try:
            await tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[scheduled-jobs] tick failed: %s", e)
        try:
            from routes import weekly_backup   # pt.577 — Sunday 02:00 UAE database backup (not in trial mode)
            await weekly_backup.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[weekly-backup] tick failed: %s", e)
        try:
            from routes import ic_budget   # Internal Controller: budget reminders (30 days before year end / last 16 days)
            await ic_budget.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[ic-budget] tick failed: %s", e)
        try:
            from helpers import store_head_hold   # pt.605 — store heads' Monday messages go out Tuesday 10:00 UAE
            await store_head_hold.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[store-head-hold] tick failed: %s", e)
        try:
            from routes import team_chat   # pt.606 — store / department chat groups follow the staff records
            await team_chat.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[chat] tick failed: %s", e)
        try:
            from routes import ticket_training   # pt.613 — training reminders the day before (10:00 and 18:00 UAE)
            await ticket_training.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[training] tick failed: %s", e)
        try:
            from routes import leave_doc_reminder   # pt.635 — 11:00 UAE: pending leave without its document / asked return ticket
            await leave_doc_reminder.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[leave-doc-reminder] tick failed: %s", e)
        try:
            from routes import leave_hr_digest   # pt.637 — 10:00 UAE: HR's one summary of the leave requests needing a decision
            await leave_hr_digest.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[leave-hr-digest] tick failed: %s", e)
        try:
            from routes import duty_swap_alert   # pt.637 — 1st of the month 10:00 UAE: last month's frequent duty swappers
            await duty_swap_alert.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[duty-swap-alert] tick failed: %s", e)
        try:
            from routes import ticket_workload_alert   # pt.640 — 10:00 UAE: one person holds twice as many open tickets as the others → Level 2 / 3 / HR
            await ticket_workload_alert.tick()
        except Exception as e:  # noqa: BLE001
            logger.error("[workload-alert] tick failed: %s", e)
        await asyncio.sleep(60)


# ── routes (SuperAdmin / 007) ─────────────────────────────────────────
def _owner(request: Request) -> Dict[str, Any]:
    a = current_actor(request)
    if not is_full_access(str(a.get("employee_id") or ""), str(a.get("role") or "")):
        raise HTTPException(403, "Only Super Admin / 007 can manage scheduled jobs")
    return a


def _when(j: Dict[str, Any]) -> str:
    if j.get("event"):
        return "Mondays · as soon as the day's gold rates are saved on the sales upload"
    return ("Mondays " if j.get("weekday") == MON else "Daily ") + f"{j['h']:02d}:{j['m']:02d} UAE"


@router.get("")
async def get_jobs(request: Request):
    _owner(request)
    import os
    await _ensure_index()
    cfg = await settings()
    who = await db.users.find_one({"employee_id": cfg["trial_to"]}, {"_id": 0, "name": 1})
    last = {r["_id"]: r["doc"] async for r in db[RUNS].aggregate([{"$match": {"job": {"$in": list(BY_KEY)}}}, {"$sort": {"started_at": -1}},
                                                                   {"$group": {"_id": "$job", "doc": {"$first": "$$ROOT"}}}, {"$project": {"doc._id": 0}}])}
    jobs = [{"key": j["key"], "label": j["label"], "when": _when(j), "app_launch_job": bool(j.get("launch")), "last": last.get(j["key"])} for j in JOBS]
    return {**cfg, "trial_to_name": (who or {}).get("name"), "remind_after_days": REMIND_AFTER_DAYS, "app_launched": await _launched(),
            "server_sends": os.environ.get("SAFETY_MODE", "false").strip().lower() not in ("true", "1", "yes"), "jobs": jobs}


class ModeIn(BaseModel):
    mode: str
    trial_to: Optional[str] = None


@router.put("")
async def put_mode(body: ModeIn, request: Request):
    a = _owner(request)
    import os
    if body.mode not in MODES:
        raise HTTPException(400, f"mode must be one of {MODES}")
    if body.mode == "live" and os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes"):
        raise HTTPException(400, "Switch to Live on the live admin portal — this preview shares the live database")
    cfg = await settings()
    patch: Dict[str, Any] = {"mode": body.mode, "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": a.get("employee_id")}
    if body.trial_to:
        if not await db.users.find_one({"employee_id": body.trial_to.strip()}, {"_id": 1}):
            raise HTTPException(400, "Trial person not found")
        patch["trial_to"] = body.trial_to.strip()
    if body.mode == "trial" and cfg["mode"] != "trial":
        patch.update({"trial_started_at": None, "trial_reminded_at": None})
    await _set(patch)
    await log_audit(employee_id=a.get("employee_id"), action="scheduled_jobs_mode", details=f"Scheduled jobs → {body.mode}" + (f" (trial to {patch['trial_to']})" if patch.get("trial_to") else ""))
    return await get_jobs(request)


@router.post("/{key}/run")
async def run_now(key: str, request: Request):
    """Run one job now — always in TRIAL (only the trial person receives anything). Counts as that job's run for today."""
    a = _owner(request)
    import os
    if os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes"):
        raise HTTPException(400, "This preview server sends nothing — use Run now on the live admin portal")
    j = BY_KEY.get(key)
    if not j or j.get("launch"):
        raise HTTPException(404, "Unknown job")
    uae = datetime.now(timezone.utc) + UAE
    rkey = f"{key}:{uae.date().isoformat()}"
    if await db[RUNS].find_one({"key": rkey}, {"_id": 1}):
        rkey = f"{key}:manual:{uae.strftime('%Y%m%dT%H%M%S')}"
    _spawn(run_job(j, rkey, trial=True, by=str(a.get("employee_id") or "")))
    await log_audit(employee_id=a.get("employee_id"), action="scheduled_job_run_now", details=f"{key} (trial)")
    return {"accepted": True, "key": rkey}


@router.get("/runs")
async def runs(request: Request, job: str = "", limit: int = 30):
    _owner(request)
    q = {"job": job} if job else {"job": {"$in": list(BY_KEY)}}
    return {"rows": [r async for r in db[RUNS].find(q, {"_id": 0}).sort("started_at", -1).limit(max(1, min(limit, 200)))]}
