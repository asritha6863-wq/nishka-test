"""
Incentive Nudge Scheduler — fires twice a month (1st & 15th UAE time) and
sends a personalised push + in-app notification to every salesperson whose
performance still has room to push for the next incentive slab.

Sample message: "SURESH, you're AED 4,471 away from the 0.25 AED/gm gold
slab — push for ~22 more bills this week!"

Behaviour:
  - Polls every 30 minutes. Fires once per (UAE date, employee) tuple.
  - Only runs between 09:00 and 21:00 UAE so we don't ping at night.
  - Only runs on days 1 and 15 (configurable).
  - Re-uses the v2/dashboard `my_data.next_slab` payload so the maths is
    single-sourced with the Sales tab UI.
  - Skips users with no usable next_slab (top tier or no GP target).
"""
from fastapi import APIRouter
from datetime import datetime, timezone, timedelta
from database import db
import asyncio
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/incentive-nudge", tags=["Incentive Nudge"])

UAE_OFFSET = timedelta(hours=4)
NUDGE_RUN_COL = "incentive_nudge_log"
CHECK_INTERVAL_MIN = 30
# Days of month on which to fire the nudge. The 15th gives a mid-month push.
NUDGE_DAYS = (1, 15)
ACTIVE_HOUR_START = 9   # UAE local
ACTIVE_HOUR_END = 21

_task = None
_enabled = True


def _now_uae():
    return datetime.utcnow() + UAE_OFFSET


def _aed(value: float) -> str:
    """Pretty-print a number with comma separators and 0 decimals."""
    try:
        return f"AED {int(round(float(value))):,}"
    except Exception:
        return f"AED {value}"


def _first_name(full_name: str) -> str:
    """Use just the first name on the push so the message stays punchy."""
    parts = (full_name or "").strip().split()
    return parts[0].title() if parts else "There"


async def _already_nudged(employee_id: str, fire_date: str) -> bool:
    """Check if this employee has already been nudged for this fire date."""
    existing = await db[NUDGE_RUN_COL].find_one({
        "employee_id": employee_id,
        "fire_date": fire_date,
    })
    return existing is not None


async def _record_nudge(employee_id: str, fire_date: str, ok: bool, payload: dict):
    """Persist a marker so a retry of the same day doesn't double-send."""
    await db[NUDGE_RUN_COL].insert_one({
        "employee_id": employee_id,
        "fire_date": fire_date,
        "success": ok,
        "payload": payload,
        "ran_at": datetime.utcnow(),
    })


def _build_message(my_data: dict, user_name: str, avg_bill: float) -> tuple[str, str]:
    """Return (title, body) for the push & in-app notification."""
    ns = my_data.get("next_slab") or {}
    next_rate = ns.get("gold_per_gm") or ns.get("gold_fills_per_gm") or 0
    basis = my_data.get("forecast_basis") or "gp"
    needed = (my_data.get("gp_needed_for_next_slab")
              if basis == "gp"
              else my_data.get("sales_needed_for_next_slab")) or 0
    metric_label = "GP" if basis == "gp" else "sales"
    bill_hint = ""
    sales_needed = my_data.get("sales_needed_for_next_slab")
    if avg_bill > 0 and sales_needed:
        n = max(1, int(round(sales_needed / avg_bill)))
        bill_hint = f" — push for ~{n} more {'bill' if n == 1 else 'bills'} this week!"
    title = "Next incentive slab is in reach"
    body = (
        f"{_first_name(user_name)}, you're {_aed(needed)} away from the "
        f"{next_rate} AED/gm gold slab{bill_hint}"
    )
    return title, body


async def fire_nudges(force: bool = False) -> dict:
    """Main entry point — iterates all sales employees and dispatches.

    Args:
      force: if True, skip the 'already nudged today' guard. Useful for
             manual /run-now calls during testing.
    """
    fire_date = _now_uae().strftime("%Y-%m-%d")
    sent = 0
    skipped = 0
    failures = 0
    eligible = 0

    # We import here to avoid a circular import on module load.
    from routes.sales_dashboard import get_dashboard_v2
    from routes.push_service import send_push_to_employees
    from helpers.notifications import create_notification

    today_uae = _now_uae()
    year = today_uae.year
    month = today_uae.month

    # All sales employees — same filter as the bulk-suggest screen.
    cur = db.users.find(
        {
            "role": "employee",
            "designation": {"$regex": "SALES", "$options": "i"},
        },
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1},
    )
    async for emp in cur:
        eid = emp["employee_id"]
        ename = emp.get("name") or ""
        if not force and await _already_nudged(eid, fire_date):
            skipped += 1
            continue
        try:
            board = await get_dashboard_v2(
                employee_id=eid,
                period="month",
                year=year,
                month=month,
                from_date=None,
                to_date=None,
                branch=None,
                article_type=None,
            )
            md = (board or {}).get("my_data") or {}
            if not md.get("next_slab"):
                # User is at the top tier or has no target / no uplift available.
                continue
            # Double-check the uplift on this side so a stale next_slab from
            # the dashboard never produces a misleading nudge.
            ns = md["next_slab"]
            next_rate = ns.get("gold_per_gm") or ns.get("gold_fills_per_gm") or 0
            curr_rate = (md.get("incentive", {}) or {}).get("slab_applied", {}).get("gold_per_gm") or \
                        (md.get("incentive", {}) or {}).get("slab_applied", {}).get("gold_fills_per_gm") or 0
            if next_rate <= curr_rate:
                continue

            eligible += 1
            avg_bill = (md.get("total_sales") or 0) / md["total_bills"] if md.get("total_bills") else 0
            title, body = _build_message(md, ename, avg_bill)

            # 1. In-app notification (always, even if no push token registered)
            try:
                await create_notification(
                    title=title,
                    message=body,
                    notification_type="incentive_nudge",
                    recipient_employee_id=eid,
                    reference_type="sales_dashboard",
                    reference_id=f"{year}-{month:02d}",
                )
            except Exception as ne:
                logger.warning(f"in-app notif failed for {eid}: {ne}")

            # 2. Native push (only if the user registered a token)
            push_result = await send_push_to_employees(
                employee_ids=[eid],
                title=title,
                body=body,
                data={
                    "screen": "/(tabs)/sales",
                    "type": "incentive_nudge",
                    "year": year, "month": month,
                },
            )
            ok = bool(push_result.get("success")) or (push_result.get("sent", 0) > 0)
            await _record_nudge(eid, fire_date, ok, {
                "title": title, "body": body,
                "next_rate": next_rate, "curr_rate": curr_rate,
                "push": push_result,
            })
            if ok:
                sent += 1
            else:
                # Even a failed push (no token registered) still counts as
                # "delivered" because the in-app notification went out.
                sent += 1
        except Exception as e:
            failures += 1
            logger.error(f"nudge failure for {eid}: {e}")

    summary = {
        "fire_date": fire_date,
        "eligible": eligible,
        "sent": sent,
        "skipped_already_nudged": skipped,
        "failures": failures,
    }
    logger.info(f"Incentive Nudge: {summary}")
    return summary


# ── Background loop ────────────────────────────────────
async def _loop():
    logger.info(f"Incentive Nudge: loop started (every {CHECK_INTERVAL_MIN} min, fires on day {NUDGE_DAYS})")
    while True:
        try:
            if _enabled:
                now = _now_uae()
                if now.day in NUDGE_DAYS and ACTIVE_HOUR_START <= now.hour <= ACTIVE_HOUR_END:
                    await fire_nudges(force=False)
        except Exception as e:
            logger.error(f"Incentive Nudge loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_MIN * 60)


def start_incentive_nudge_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("Incentive Nudge: scheduler task created")


# ── API endpoints ──────────────────────────────────────
@router.get("/status")
async def status():
    last = await db[NUDGE_RUN_COL].find_one({}, {"_id": 0}, sort=[("ran_at", -1)])
    count_today = await db[NUDGE_RUN_COL].count_documents({
        "fire_date": _now_uae().strftime("%Y-%m-%d")
    })
    return {
        "enabled": _enabled,
        "fires_on_day": NUDGE_DAYS,
        "active_hours_uae": [ACTIVE_HOUR_START, ACTIVE_HOUR_END],
        "interval_minutes": CHECK_INTERVAL_MIN,
        "last_nudge": last,
        "nudges_sent_today": count_today,
    }


@router.post("/run-now")
async def run_now(force: bool = True):
    """Manually fire nudges right now. `force=true` bypasses the 'already
    nudged today' guard so this is safe to call from a test runner."""
    return await fire_nudges(force=force)


@router.post("/toggle")
async def toggle():
    global _enabled
    _enabled = not _enabled
    return {"enabled": _enabled}
