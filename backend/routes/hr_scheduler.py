"""
HR Notification Scheduler - Daily automated birthday & anniversary emails.
Checks employee DOB/joining dates and sends configured notification templates.
"""
from fastapi import APIRouter, Query, HTTPException
from datetime import datetime, timezone, timedelta
from typing import Optional
import asyncio
import logging

from database import db
from helpers.date_fmt import fmt_ddmmyyyy

router = APIRouter(prefix="/api/hr-scheduler", tags=["HR Scheduler"])
logger = logging.getLogger(__name__)

SCHEDULER_COL = "hr_scheduler_log"
EVENT_CONFIG_COL = "notification_event_config"

# UAE timezone offset (+4 hours)
UAE_OFFSET = timedelta(hours=4)

_scheduler_task = None
_scheduler_enabled = True


def get_uae_now():
    return datetime.now(timezone.utc) + UAE_OFFSET


async def ensure_hr_event_configs():
    """Ensure birthday/anniversary event configs exist in the DB."""
    hr_events = [
        {"event_type": "birthday_wishes", "email": True, "whatsapp": False, "sms": False},
        {"event_type": "work_anniversary_wishes", "email": True, "whatsapp": False, "sms": False},
        {"event_type": "joining_anniversary_wishes", "email": True, "whatsapp": False, "sms": False},
    ]
    for evt in hr_events:
        existing = await db[EVENT_CONFIG_COL].find_one({"event_type": evt["event_type"]})
        if not existing:
            await db[EVENT_CONFIG_COL].insert_one(evt)
            logger.info(f"Seeded HR event config: {evt['event_type']}")


async def find_todays_celebrations():
    """Find employees with birthdays or joining anniversaries today (UAE time)."""
    today = get_uae_now()
    today_month = today.month
    today_day = today.day
    today_str_md = f"-{today_month:02d}-{today_day:02d}"

    users = await db.users.find(
        {"is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "email": 1, "work_email": 1,
         "personal_email": 1, "mobile_number": 1, "date_of_birth": 1, "date_of_joining": 1,
         "branch_id": 1, "department": 1, "designation": 1}
    ).to_list(2000)

    birthdays = []
    work_anniversaries = []
    joining_anniversaries = []

    for u in users:
        email = u.get("work_email") or u.get("email") or u.get("personal_email")
        if not email:
            continue

        dob = u.get("date_of_birth", "")
        doj = u.get("date_of_joining", "")

        # Check birthday (match month-day)
        if dob and isinstance(dob, str) and today_str_md in dob:
            try:
                birth_year = int(dob.split("-")[0])
                age = today.year - birth_year
                birthdays.append({**u, "email": email, "age": age})
            except (ValueError, IndexError):
                birthdays.append({**u, "email": email, "age": 0})

        # Check joining anniversary (match month-day, exclude current year joins)
        if doj and isinstance(doj, str) and today_str_md in doj:
            try:
                join_year = int(doj.split("-")[0])
                years = today.year - join_year
                if years >= 1:
                    work_anniversaries.append({**u, "email": email, "years_of_service": years})
                    joining_anniversaries.append({**u, "email": email, "years_of_service": years})
            except (ValueError, IndexError):
                pass

    return {
        "birthdays": birthdays,
        "work_anniversaries": work_anniversaries,
        "joining_anniversaries": joining_anniversaries,
        "date": today.strftime("%Y-%m-%d"),
    }


async def send_hr_notifications(celebrations: dict, dry_run: bool = False):
    """Send notifications for today's celebrations using the notification dispatcher."""
    from routes.notification_center import send_notification
    from helpers.email_settings import normalize_phone_intl

    results = {"birthday_emails": 0, "anniversary_emails": 0, "errors": [], "details": []}

    # Birthday wishes
    for emp in celebrations.get("birthdays", []):
        data = {
            "employee_name": emp["name"],
            "employee_id": emp["employee_id"],
            "branch": emp.get("branch_id", ""),
            "department": emp.get("department", ""),
            "designation": emp.get("designation", ""),
            "age": str(emp.get("age", "")),
        }
        if dry_run:
            results["details"].append({"type": "birthday", "employee": emp["name"], "email": emp["email"], "dry_run": True})
            results["birthday_emails"] += 1
            continue
        try:
            wa_phone = normalize_phone_intl(emp.get("mobile_number"))
            res = await send_notification(
                "birthday_wishes",
                {"email": [emp["email"]], "whatsapp": [wa_phone] if wa_phone else []},
                data
            )
            results["birthday_emails"] += 1
            results["details"].append({"type": "birthday", "employee": emp["name"], "email": emp["email"], "result": res})
        except Exception as e:
            results["errors"].append(f"Birthday email for {emp['name']}: {str(e)}")

    # Work anniversary wishes
    for emp in celebrations.get("work_anniversaries", []):
        data = {
            "employee_name": emp["name"],
            "employee_id": emp["employee_id"],
            "branch": emp.get("branch_id", ""),
            "department": emp.get("department", ""),
            "designation": emp.get("designation", ""),
            # pt.205 — template uses {{years}} and {{joining_date}}; these keys
            # were missing, so the email showed raw placeholders.
            "years": str(emp.get("years_of_service", "")),
            "joining_date": fmt_ddmmyyyy(emp.get("date_of_joining")) or "",
            "years_of_service": str(emp.get("years_of_service", "")),
        }
        if dry_run:
            results["details"].append({"type": "work_anniversary", "employee": emp["name"], "email": emp["email"], "dry_run": True})
            results["anniversary_emails"] += 1
            continue
        try:
            wa_phone = normalize_phone_intl(emp.get("mobile_number"))
            res = await send_notification(
                "work_anniversary_wishes",
                {"email": [emp["email"]], "whatsapp": [wa_phone] if wa_phone else []},
                data
            )
            results["anniversary_emails"] += 1
            results["details"].append({"type": "work_anniversary", "employee": emp["name"], "email": emp["email"], "result": res})
        except Exception as e:
            results["errors"].append(f"Work anniversary email for {emp['name']}: {str(e)}")

    return results


@router.get("/preview-anniversary")
async def preview_anniversary(employee_id: str = Query(...)):
    """pt.205 — render (WITHOUT sending) the Work Anniversary email for an
    employee, so HR/QA can confirm {{years}} and {{joining_date}} resolve and no
    raw placeholders leak. Returns the merged data, rendered subject/body and any
    unresolved {{...}} tokens (should be empty)."""
    import re
    from routes.notification_center import _fill, DEFAULT_TEMPLATES
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0})
    if not u:
        raise HTTPException(status_code=404, detail="Employee not found")
    doj = u.get("date_of_joining")
    years = ""
    if doj:
        try:
            d = doj if isinstance(doj, datetime) else datetime.fromisoformat(str(doj).replace("Z", "").split("T")[0])
            today = datetime.now(timezone.utc)
            years = str(today.year - d.year - ((today.month, today.day) < (d.month, d.day)))
        except Exception:
            years = ""
    data = {
        "employee_name": u.get("name", ""),
        "employee_id": u.get("employee_id", ""),
        "branch": u.get("branch_id", ""),
        "department": u.get("department", ""),
        "designation": u.get("designation", ""),
        "years": years,
        "joining_date": fmt_ddmmyyyy(doj) or "",
        "years_of_service": years,
    }
    tmpl = DEFAULT_TEMPLATES.get("work_anniversary_wishes", {}).get("email", {})
    subject = _fill(tmpl.get("subject", ""), data)
    body = _fill(tmpl.get("body", ""), data)
    unresolved = re.findall(r"\{\{[^}]+\}\}", subject + body)
    return {"employee_id": employee_id, "data": data, "subject": subject,
            "body": body, "unresolved_placeholders": unresolved}



async def run_daily_check():
    """The main daily check - finds celebrations and sends notifications."""
    logger.info("HR Scheduler: Running daily celebration check...")
    celebrations = await find_todays_celebrations()
    total = len(celebrations["birthdays"]) + len(celebrations["work_anniversaries"])

    if total == 0:
        logger.info("HR Scheduler: No celebrations today.")
        log_entry = {
            "run_date": get_uae_now().strftime("%Y-%m-%d"),
            "run_at": datetime.now(timezone.utc).isoformat(),
            "birthdays_found": 0,
            "anniversaries_found": 0,
            "emails_sent": 0,
            "errors": [],
            "status": "completed_no_celebrations"
        }
        await db[SCHEDULER_COL].insert_one(log_entry)
        return log_entry

    results = await send_hr_notifications(celebrations)

    log_entry = {
        "run_date": get_uae_now().strftime("%Y-%m-%d"),
        "run_at": datetime.now(timezone.utc).isoformat(),
        "birthdays_found": len(celebrations["birthdays"]),
        "anniversaries_found": len(celebrations["work_anniversaries"]),
        "emails_sent": results["birthday_emails"] + results["anniversary_emails"],
        "errors": results["errors"],
        "details": results["details"],
        "status": "completed"
    }
    await db[SCHEDULER_COL].insert_one(log_entry)
    logger.info(f"HR Scheduler: Sent {log_entry['emails_sent']} emails ({log_entry['birthdays_found']} birthdays, {log_entry['anniversaries_found']} anniversaries)")
    return log_entry


async def scheduler_loop():
    """Background loop that runs the daily check at 8:00 AM UAE time (4:00 AM UTC)."""
    global _scheduler_enabled
    await asyncio.sleep(5)  # Wait for app startup
    await ensure_hr_event_configs()
    logger.info("HR Scheduler: Background loop started (8:00 AM UAE daily)")

    while True:
        try:
            if not _scheduler_enabled:
                await asyncio.sleep(60)
                continue

            now_utc = datetime.now(timezone.utc)
            now_uae = now_utc + UAE_OFFSET

            # Calculate next 8:00 AM UAE
            target = now_uae.replace(hour=8, minute=0, second=0, microsecond=0)
            if now_uae >= target:
                target += timedelta(days=1)

            wait_seconds = (target - now_uae).total_seconds()
            logger.info(f"HR Scheduler: Next run at {target.strftime('%Y-%m-%d %H:%M')} UAE (in {wait_seconds/3600:.1f}h)")
            await asyncio.sleep(wait_seconds)

            # Check if already ran today
            today_str = get_uae_now().strftime("%Y-%m-%d")
            existing = await db[SCHEDULER_COL].find_one({"run_date": today_str})
            if existing:
                logger.info(f"HR Scheduler: Already ran today ({today_str}), skipping.")
                await asyncio.sleep(3600)
                continue

            await run_daily_check()

        except asyncio.CancelledError:
            logger.info("HR Scheduler: Loop cancelled")
            break
        except Exception as e:
            logger.error(f"HR Scheduler error: {e}")
            await asyncio.sleep(300)


def start_scheduler():
    """Start the background scheduler task."""
    global _scheduler_task
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(scheduler_loop())
        logger.info("HR Scheduler: Task created")


# ============ API ENDPOINTS ============

@router.get("/status")
async def get_scheduler_status():
    """Get scheduler status and last run info."""
    last_run = await db[SCHEDULER_COL].find_one(
        {}, {"_id": 0}, sort=[("run_at", -1)]
    )
    return {
        "enabled": _scheduler_enabled,
        "running": _scheduler_task is not None and not _scheduler_task.done() if _scheduler_task else False,
        "last_run": last_run,
        "next_check": "8:00 AM UAE daily",
    }


@router.post("/toggle")
async def toggle_scheduler(enabled: bool = True):
    """Enable or disable the scheduler."""
    global _scheduler_enabled
    _scheduler_enabled = enabled
    return {"enabled": _scheduler_enabled, "message": f"Scheduler {'enabled' if enabled else 'disabled'}"}


@router.post("/run-now")
async def run_scheduler_now(dry_run: bool = False):
    """Manually trigger the daily HR check (for testing)."""
    celebrations = await find_todays_celebrations()
    total = len(celebrations["birthdays"]) + len(celebrations["work_anniversaries"])

    if dry_run:
        results = await send_hr_notifications(celebrations, dry_run=True)
        return {
            "dry_run": True,
            "date": celebrations["date"],
            "birthdays": [{"name": e["name"], "email": e["email"], "age": e.get("age")} for e in celebrations["birthdays"]],
            "work_anniversaries": [{"name": e["name"], "email": e["email"], "years": e.get("years_of_service")} for e in celebrations["work_anniversaries"]],
            "total_would_send": total,
            "results": results,
        }

    result = await run_daily_check()
    return {
        "dry_run": False,
        "result": {k: v for k, v in result.items() if k != "_id"},
    }


@router.get("/preview-today")
async def preview_todays_celebrations():
    """Preview who has celebrations today without sending anything."""
    celebrations = await find_todays_celebrations()
    return {
        "date": celebrations["date"],
        "birthdays": [{"name": e["name"], "employee_id": e["employee_id"], "email": e.get("email"), "age": e.get("age")} for e in celebrations["birthdays"]],
        "work_anniversaries": [{"name": e["name"], "employee_id": e["employee_id"], "email": e.get("email"), "years": e.get("years_of_service")} for e in celebrations["work_anniversaries"]],
        "total": len(celebrations["birthdays"]) + len(celebrations["work_anniversaries"]),
    }


@router.get("/log")
async def get_scheduler_log(limit: int = Query(30, ge=1, le=100)):
    """Get scheduler run history."""
    logs = await db[SCHEDULER_COL].find(
        {}, {"_id": 0}
    ).sort("run_at", -1).to_list(limit)
    return logs
