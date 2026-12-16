"""Tasks: "due tomorrow" reminder, once a day at 09:00 UAE (in-app + push to every assignee).

Overdue alerts stay in routes/alert_scheduler.py (assignee daily, assigner after 3 days, management after 7).
The once-a-day claim (helpers.fire_claim) keeps two server processes from both sending.
"""
import asyncio
import logging

from database import db
from helpers.fire_claim import claim_fire, record_fire_result
from helpers.notifications import create_notification
from helpers.task_access import OPEN_STATUSES, assignees_of, uae_today, uae_tomorrow

logger = logging.getLogger(__name__)
FIRE_LOG = "task_reminder_fire_log"
SEND_HOUR_UAE = 9
_task = None


async def fire_due_tomorrow(force: bool = False) -> dict:
    day_key = uae_today()
    if not force and not await claim_fire(FIRE_LOG, "day_key", day_key):
        return {"skipped": True, "reason": "already sent today", "day_key": day_key}
    tomorrow = uae_tomorrow()
    rows = await db.tasks.find({"due_date": tomorrow, "status": {"$in": OPEN_STATUSES}},
                               {"_id": 0, "task_id": 1, "title": 1, "priority": 1, "assigned_to": 1, "assignees": 1}).to_list(5000)
    sent, people = 0, set()
    for t in rows:
        for eid in assignees_of(t):
            try:
                await create_notification(title=f"Due tomorrow: {t.get('title', 'Task')}",
                                          message=f"Priority {str(t.get('priority') or 'medium').upper()}. Finish it or send it for review by tomorrow.",
                                          notification_type="task", recipient_employee_id=eid, reference_type="task", reference_id=t["task_id"])
                sent += 1
                people.add(eid)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"[task-reminders] {t.get('task_id')} → {eid}: {e}")
    if not force:
        await record_fire_result(FIRE_LOG, "day_key", day_key, sorted(people), True, f"{len(rows)} tasks due {tomorrow}")
    logger.info(f"[task-reminders] due {tomorrow}: {len(rows)} tasks, {sent} reminders")
    return {"tasks": len(rows), "reminders": sent, "due_date": tomorrow}


REPEAT_LOG = "task_repeat_fire_log"


async def make_todays_repeating_tasks() -> dict:
    """Phase 2: once per UAE day (the first minute after midnight, or at start-up if the server was down then)."""
    day_key = uae_today()
    if not await claim_fire(REPEAT_LOG, "day_key", day_key):
        return {"skipped": True, "day_key": day_key}
    from routes.tasks import generate_due_occurrences
    out = await generate_due_occurrences(day_key)
    await record_fire_result(REPEAT_LOG, "day_key", day_key, [], True, f"{out['tasks_made']} tasks from {out['series_checked']} series")
    logger.info(f"[task-repeat] {day_key}: {out}")
    return out


async def _loop():
    from datetime import datetime, timedelta, timezone
    logger.info("[task-reminders] daily scheduler started")
    while True:
        try:
            await make_todays_repeating_tasks()   # claims the day first, so this does the work once a day
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[task-repeat] loop error: {e}")
        try:
            now = datetime.now(timezone.utc) + timedelta(hours=4)
            if now.hour == SEND_HOUR_UAE and now.minute < 3:
                await fire_due_tomorrow(force=False)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[task-reminders] loop error: {e}")
        await asyncio.sleep(60)


def start_task_reminder_scheduler():
    global _task
    if _task is None:
        try:
            _task = asyncio.get_event_loop().create_task(_loop())
        except RuntimeError:
            _task = asyncio.ensure_future(_loop())
