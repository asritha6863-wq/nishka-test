"""
Alert Scheduler - Automated overdue task & SLA breach notifications.
Background job checks every 2 hours for:
  1. Overdue tasks → notify assignee + manager
  2. Tasks overdue >3 days → escalate to HR/management
  3. SLA breaches on open tickets
"""
from fastapi import APIRouter
from datetime import datetime, timezone, timedelta
from database import db
import asyncio
import uuid
import logging

router = APIRouter(prefix="/api/alerts", tags=["Alert Scheduler"])
logger = logging.getLogger(__name__)

UAE_OFFSET = timedelta(hours=4)
_alert_task = None
_alert_enabled = True
CHECK_INTERVAL_HOURS = 2


def _now_utc():
    return datetime.utcnow()


def _now_uae():
    return datetime.utcnow() + UAE_OFFSET


async def _already_notified(reference_id: str, alert_type: str, hours: int = 24) -> bool:
    """Check if we already sent this alert in the last N hours."""
    cutoff = _now_utc() - timedelta(hours=hours)
    existing = await db.notifications.find_one({
        "reference_id": reference_id,
        "type": {"$in": [alert_type]},
        "created_at": {"$gte": cutoff},
    })
    return existing is not None


async def _send_alert(recipient_id: str, title: str, message: str,
                      alert_type: str, ref_type: str, ref_id: str, priority: str = "high"):
    doc = {
        "notification_id": str(uuid.uuid4()),
        "recipient_employee_id": recipient_id,
        "title": title,
        "message": message,
        "type": alert_type,
        "notification_type": alert_type,
        "reference_type": ref_type,
        "reference_id": ref_id,
        "priority": priority,
        "is_read": False,
        "created_at": datetime.utcnow(),
    }
    await db.notifications.insert_one(doc)
    if ref_type == "task":   # Tasks phase 1 — overdue task alerts also reach the phone
        try:
            from helpers.push import kick_push
            kick_push([recipient_id], title, message, ref_type, ref_id, alert_type)
        except Exception:  # noqa: BLE001
            pass
    return doc


# ── Overdue Task Checker ─────────────────────────────
async def check_overdue_tasks() -> dict:
    """Find overdue tasks and notify assignees + managers."""
    today = _now_uae().strftime("%Y-%m-%d")
    alerts_sent = 0

    overdue_tasks = await db.tasks.find({
        "due_date": {"$lt": today, "$nin": [None, ""]},
        "status": {"$nin": ["done", "approved", "cancelled"]},
    }, {"_id": 0}).to_list(2000)

    for t in overdue_tasks:
        task_id = t.get("task_id", "")
        title = t.get("title", "Untitled")
        assignee = t.get("assigned_to", "")
        due = t.get("due_date", "")
        priority = t.get("priority", "medium")
        assigner = t.get("assigned_by", "")

        if not assignee or not task_id:
            continue

        # Calculate days overdue
        try:
            due_dt = datetime.strptime(due, "%Y-%m-%d")
            today_dt = datetime.strptime(today, "%Y-%m-%d")
            days_overdue = (today_dt - due_dt).days
        except Exception:
            days_overdue = 1

        # ── Level 1: Notify assignee (every 24h) ──
        if not await _already_notified(task_id, "task_overdue", 24):
            if isinstance(assignee, list):
                for a in assignee:
                    await _send_alert(
                        a, "Overdue Task",
                        f'"{title}" is {days_overdue} day(s) overdue (due {due}). Priority: {priority.upper()}',
                        "task_overdue", "task", task_id, "high" if days_overdue > 3 else "normal",
                    )
                    alerts_sent += 1
            else:
                await _send_alert(
                    assignee, "Overdue Task",
                    f'"{title}" is {days_overdue} day(s) overdue (due {due}). Priority: {priority.upper()}',
                    "task_overdue", "task", task_id, "high" if days_overdue > 3 else "normal",
                )
                alerts_sent += 1

        # ── Level 2: Escalate to assigner after 3 days ──
        if days_overdue >= 3 and assigner and not await _already_notified(task_id, "task_overdue_escalation", 48):
            await _send_alert(
                assigner, "Task Escalation - Overdue 3+ Days",
                f'"{title}" assigned to {assignee} is {days_overdue} days overdue. Needs attention.',
                "task_overdue_escalation", "task", task_id, "high",
            )
            alerts_sent += 1

        # ── Level 3: Escalate to management after 7 days ──
        if days_overdue >= 7 and not await _already_notified(task_id, "task_overdue_critical", 72):
            mgmt = await db.users.find(
                {"role": {"$in": ["hr", "superadmin", "coo"]}, "is_active": {"$ne": False}},
                {"_id": 0, "employee_id": 1}
            ).to_list(20)
            for m in mgmt:
                await _send_alert(
                    m["employee_id"], "Critical: Task Overdue 7+ Days",
                    f'"{title}" ({task_id}) is {days_overdue} days overdue. Assigned to: {assignee}.',
                    "task_overdue_critical", "task", task_id, "urgent",
                )
                alerts_sent += 1

    return {"overdue_tasks": len(overdue_tasks), "alerts_sent": alerts_sent}


# ── SLA Breach Checker (Tickets) ─────────────────────
async def check_sla_breaches() -> dict:
    """Check open tickets for SLA breaches."""
    from routes.settings import DEFAULT_SLA_SETTINGS

    now = _now_utc()
    alerts_sent = 0

    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS

    if not sla_config.get("escalation_enabled", True):
        return {"tickets_checked": 0, "alerts_sent": 0}

    tickets = await db.tickets.find(
        {"status": {"$nin": ["closed", "resolved", "rejected"]}},
        {"_id": 0}
    ).to_list(1000)

    for ticket in tickets:
        created_at = ticket.get("created_at")
        ticket_id = ticket.get("ticket_id")
        if not created_at or not ticket_id:
            continue

        priority = ticket.get("priority", "medium")
        pri_config = sla_config.get("priorities", {}).get(priority, {"resolution_hours": 24})
        sla_hours = pri_config.get("resolution_hours", 24)
        sla_deadline = created_at + timedelta(hours=sla_hours)

        if now > sla_deadline:
            hours_overdue = round((now - sla_deadline).total_seconds() / 3600, 1)
            assigned_to = ticket.get("assigned_to")
            if assigned_to and not await _already_notified(ticket_id, "sla_breach", 24):
                await _send_alert(
                    assigned_to, "SLA Breach Alert",
                    f"Ticket #{ticket_id} breached SLA by {hours_overdue}h. Priority: {priority.upper()}",
                    "sla_breach", "ticket", ticket_id,
                    "urgent" if priority == "critical" else "high",
                )
                alerts_sent += 1

    return {"tickets_checked": len(tickets), "alerts_sent": alerts_sent}


async def check_target_gaps() -> dict:
    """Nudge each active director who still has sales-eligible staff with NO GP
    target this month, or resigned accounts lingering in their roster. Creates a
    deduped in-app notification (also visible on the live app's bell)."""
    from routes.sales_dashboard.targets import _compute_target_reminder
    from helpers.alert_routing import branch_leaders
    now = _now_uae()
    yr, mo = now.year, now.month
    checked = 0
    alerts_sent = 0
    # pt.291 — only the store Directors named in Branch Management are nudged.
    store_directors = {l["director"] for l in (await branch_leaders()).values() if l.get("director")}
    async for d in db.users.find(
        {"employee_id": {"$in": sorted(store_directors)}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1},
    ):
        did = d.get("employee_id")
        if not did:
            continue
        checked += 1
        try:
            rem = await _compute_target_reminder(did, d.get("name") or "", yr, mo)
        except Exception as e:
            logger.warning("target-gap check failed for %s: %s", did, e)
            continue
        needs_setting = sum(1 for n in rem.get("needs", []) if n.get("reason") == "needs_target")
        resigned_ct = len(rem.get("resigned", []))
        if needs_setting <= 0 and resigned_ct <= 0:
            continue
        ref = f"target-gap-{did}-{yr}-{mo:02d}"
        if await _already_notified(ref, "target_gap", 20):
            continue
        parts = []
        if needs_setting:
            parts.append(f"{needs_setting} staff still need a {mo:02d}/{yr} GP target")
        if resigned_ct:
            parts.append(f"{resigned_ct} resigned account(s) still in your roster — ask HR to remove")
        await _send_alert(did, "Sales targets pending", ". ".join(parts) + ".",
                          "target_gap", "target_reminder", ref, "high")
        alerts_sent += 1
    return {"directors_checked": checked, "alerts_sent": alerts_sent}


# ── Background Loop ──────────────────────────────────
async def _alert_loop():
    global _alert_enabled
    logger.info("Alert Scheduler: Background loop started")
    while True:
        try:
            if _alert_enabled:
                uae_now = _now_uae()
                # Only run between 7 AM and 10 PM UAE time
                if 7 <= uae_now.hour <= 22:
                    task_result = await check_overdue_tasks()
                    sla_result = await check_sla_breaches()
                    gap_result = await check_target_gaps()
                    # Log the run
                    await db.alert_scheduler_log.insert_one({
                        "run_at": _now_utc(),
                        "task_result": task_result,
                        "sla_result": sla_result,
                        "target_gap_result": gap_result,
                    })
                    logger.info(f"Alert Scheduler: tasks={task_result}, sla={sla_result}, target_gaps={gap_result}")
        except Exception as e:
            logger.error(f"Alert Scheduler error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_HOURS * 3600)


def start_alert_scheduler():
    global _alert_task
    _alert_task = asyncio.ensure_future(_alert_loop())
    logger.info("Alert Scheduler: Task created")


# ── API Endpoints ────────────────────────────────────
@router.get("/status")
async def alert_status():
    """Get alert scheduler status and last run."""
    last_run = await db.alert_scheduler_log.find_one(
        {}, {"_id": 0}, sort=[("run_at", -1)]
    )
    return {
        "enabled": _alert_enabled,
        "interval_hours": CHECK_INTERVAL_HOURS,
        "last_run": last_run,
    }


@router.post("/run-now")
async def run_alerts_now():
    """Manually trigger alert checks."""
    task_result = await check_overdue_tasks()
    sla_result = await check_sla_breaches()
    gap_result = await check_target_gaps()
    await db.alert_scheduler_log.insert_one({
        "run_at": _now_utc(),
        "task_result": task_result,
        "sla_result": sla_result,
        "target_gap_result": gap_result,
        "manual": True,
    })
    return {"task_alerts": task_result, "sla_alerts": sla_result, "target_gap_alerts": gap_result}


@router.post("/run-target-gaps-now")
async def run_target_gaps_now():
    """Manually trigger only the director target-gap nudge (usable on preview
    where the background loop is disabled)."""
    result = await check_target_gaps()
    await db.alert_scheduler_log.insert_one({
        "run_at": _now_utc(), "target_gap_result": result, "manual": True,
    })
    return {"target_gap_alerts": result}


@router.post("/toggle")
async def toggle_alerts():
    """Enable/disable the alert scheduler."""
    global _alert_enabled
    _alert_enabled = not _alert_enabled
    return {"enabled": _alert_enabled}


@router.get("/summary")
async def alert_summary():
    """Get current active alert counts for dashboard display."""
    now = _now_utc()
    today = _now_uae().strftime("%Y-%m-%d")

    # Overdue tasks count
    overdue_tasks = await db.tasks.count_documents({
        "due_date": {"$lt": today, "$nin": [None, ""]},
        "status": {"$nin": ["done", "approved", "cancelled"]},
    })

    # SLA breached tickets
    from routes.settings import DEFAULT_SLA_SETTINGS
    sla_settings = await db.settings.find_one({"setting_type": "sla_settings"}, {"_id": 0})
    sla_config = sla_settings.get("config", DEFAULT_SLA_SETTINGS) if sla_settings else DEFAULT_SLA_SETTINGS

    open_tickets = await db.tickets.find(
        {"status": {"$nin": ["closed", "resolved", "rejected"]}},
        {"_id": 0, "created_at": 1, "priority": 1, "ticket_id": 1}
    ).to_list(500)

    sla_breached = 0
    for t in open_tickets:
        created = t.get("created_at")
        if not created:
            continue
        pri = t.get("priority", "medium")
        hours = sla_config.get("priorities", {}).get(pri, {}).get("resolution_hours", 24)
        if now > created + timedelta(hours=hours):
            sla_breached += 1

    # Unread alert notifications (last 7 days)
    week_ago = now - timedelta(days=7)
    unread_alerts = await db.notifications.count_documents({
        "type": {"$in": ["task_overdue", "task_overdue_escalation", "task_overdue_critical", "sla_breach"]},
        "is_read": False,
        "created_at": {"$gte": week_ago},
    })

    return {
        "overdue_tasks": overdue_tasks,
        "sla_breached_tickets": sla_breached,
        "unread_alerts": unread_alerts,
        "open_tickets": len(open_tickets),
    }


DEFAULT_ALERT_CONFIG = {
    "escalation_enabled": True,
    "level1_days": 0,
    "level2_days": 3,
    "level3_days": 7,
    "level1_interval_hours": 24,
    "level2_interval_hours": 48,
    "level3_interval_hours": 72,
    "active_hours_start": 7,
    "active_hours_end": 22,
    "check_interval_hours": 2,
    "sla_check_enabled": True,
    "notify_roles": ["hr", "superadmin", "coo"],
}


@router.get("/config")
async def get_alert_config():
    """Get alert scheduler configuration."""
    cfg = await db.settings.find_one({"setting_type": "alert_scheduler_config"}, {"_id": 0})
    config = cfg.get("config", DEFAULT_ALERT_CONFIG) if cfg else DEFAULT_ALERT_CONFIG
    return {"config": config}


@router.put("/config")
async def update_alert_config(data: dict):
    """Update alert scheduler configuration."""
    config = data.get("config", {})
    merged = {**DEFAULT_ALERT_CONFIG, **config}
    await db.settings.update_one(
        {"setting_type": "alert_scheduler_config"},
        {"$set": {"setting_type": "alert_scheduler_config", "config": merged, "updated_at": datetime.utcnow()}},
        upsert=True,
    )
    return {"config": merged, "message": "Alert config updated"}
