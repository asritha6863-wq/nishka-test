"""v213.63 — Unassigned-Director Reminder Scheduler.

Daily check (10:00 UAE, Mon–Sat) that finds every active salesperson whose
`director_id` is still empty more than `STALE_DAYS` after their joining
date and:

  1. Emits a single rolled-up in-app notification to HR + SuperAdmin
     ("3 salespersons in KARAMA have no director after 7+ days").
  2. Also notifies the branch's existing director(s) so they can
     self-assign via the Set Sales Targets unassigned-claim flow.
  3. Records a marker per (employee_id, fire_date) so we don't spam
     the same staff member daily.

Why a scheduler instead of just-in-time? HR doesn't necessarily visit
Set Sales Targets every day, so an active reminder closes the loop.

The same module exposes `/api/unassigned-director-reminder/preview`
and `/run-now` so the user can verify behaviour without waiting.
"""
from fastapi import APIRouter
from datetime import datetime, timezone, timedelta
from database import db
from helpers.notifications import create_notification, create_bulk_notifications
from helpers.branch_scope import branch_match_regex
import asyncio
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/unassigned-director-reminder", tags=["Unassigned Reminder"])

UAE_OFFSET = timedelta(hours=4)
STALE_DAYS = 7
FIRE_HOUR_UAE = 10      # pt.569 — owner rule: morning reminders at 10:00 UAE, Mon–Sat (was 08:30 daily)
FIRE_MINUTE_UAE = 0
CHECK_INTERVAL_MIN = 30
REMINDER_LOG_COL = "unassigned_director_reminder_log"

# Roles that count as "salespersons" for this scheduler. Senior roles
# are explicitly excluded — directors and HQ leadership are NOT supposed
# to have a `director_id` set above them.
SALESPERSON_ROLES = {"employee", "manager"}
SENIOR_ROLES_EXCLUDED = {
    "director", "cluster_director", "zonal_director",
    "coo", "md", "chairman", "hr", "superadmin", "hod",
}

# v213.63 — HO/Head-Office staff are administrative, not retail salespeople.
# They never have a "store director" and should be excluded from this
# reminder (mirrors the global rule used across sales aggregations).
_HO_BRANCH_KEYS = {"HO", "HEADOFFICE"}


def _canon_branch_token(s: str) -> str:
    return "".join(ch for ch in (s or "").upper() if ch.isalnum())

_task = None
_enabled = True


def _now_uae() -> datetime:
    return datetime.utcnow() + UAE_OFFSET


def _parse_joining(d) -> datetime | None:
    """Best-effort parse of joining_date. Accepts ISO strings, datetimes."""
    if not d:
        return None
    if isinstance(d, datetime):
        return d
    if isinstance(d, str):
        try:
            return datetime.fromisoformat(d.replace("Z", "+00:00"))
        except Exception:
            try:
                return datetime.strptime(d[:10], "%Y-%m-%d")
            except Exception:
                return None
    return None


async def _scan_stale_unassigned() -> list[dict]:
    """Return every active salesperson missing `director_id` for >= STALE_DAYS whose store has no Director in Branches
    (pt.497 — staff of a store that has one are filled from it automatically)."""
    from helpers.alert_routing import active_ids, branch_leaders
    from helpers.branch_scope import normalize_branch
    leaders = await branch_leaders()
    live = await active_ids({lead.get("director") for lead in leaders.values()})
    cursor = db.users.find(
        {
            "$and": [
                {"$or": [
                    {"director_id": {"$exists": False}},
                    {"director_id": ""},
                    {"director_id": None},
                ]},
                {"role": {"$nin": list(SENIOR_ROLES_EXCLUDED)}},
                {"is_active": {"$ne": False}},
                {"$or": [
                    {"status": {"$exists": False}},
                    {"status": {"$ne": "inactive"}},
                ]},
            ]
        },
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "branch": 1,
         "role": 1, "joining_date": 1, "designation": 1, "status": 1},
    )

    cutoff = _now_uae() - timedelta(days=STALE_DAYS)
    stale = []
    async for u in cursor:
        role = (u.get("role") or "").lower()
        if role not in SALESPERSON_ROLES and role != "":
            continue
        if (leaders.get(normalize_branch(u.get("branch_id") or u.get("branch") or "")) or {}).get("director") in live:
            continue
        jd = _parse_joining(u.get("joining_date"))
        if jd is None:
            # No joining_date on record — treat as stale only if their
            # employee_id is short (legacy onboarded users always have a
            # record older than STALE_DAYS).
            stale.append({**u, "days_unassigned": None})
            continue
        if jd <= cutoff:
            days = (_now_uae() - jd).days
            stale.append({**u, "days_unassigned": days})
    return stale


def _group_by_branch(items: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for it in items:
        raw = (it.get("branch_id") or it.get("branch") or "UNASSIGNED")
        # v213.63 — Skip HO/Head Office — these are administrative staff,
        # not retail salespeople, and should never trigger a director-assignment
        # reminder.
        if _canon_branch_token(raw) in _HO_BRANCH_KEYS:
            continue
        out.setdefault(raw.upper(), []).append(it)
    return out


async def _already_reminded(branch: str, fire_date: str) -> bool:
    existing = await db[REMINDER_LOG_COL].find_one({
        "branch": branch,
        "fire_date": fire_date,
    })
    return existing is not None


async def _record_reminder(branch: str, fire_date: str, n: int, sample_ids: list[str]):
    await db[REMINDER_LOG_COL].insert_one({
        "branch": branch,
        "fire_date": fire_date,
        "count": n,
        "sample_employee_ids": sample_ids[:10],
        "ran_at": datetime.utcnow(),
    })


async def fire_reminders(force: bool = False) -> dict:
    """Run the reminder pass. Returns a summary dict."""
    fire_date = _now_uae().strftime("%Y-%m-%d")
    from helpers.transfers import fill_blank_heads
    heads_filled = len(await fill_blank_heads())
    stale = await _scan_stale_unassigned()
    by_branch = _group_by_branch(stale)

    notified_branches = 0
    notifications_sent = 0
    skipped = 0

    for branch, items in by_branch.items():
        if not force and await _already_reminded(branch, fire_date):
            skipped += 1
            continue

        names_preview = ", ".join(
            (i.get("name") or "").split()[0].title() for i in items[:3] if i.get("name")
        )
        if len(items) > 3:
            names_preview += f" +{len(items) - 3} more"

        title = f"{len(items)} unassigned salesperson{'s' if len(items) > 1 else ''} in {branch}"
        message = (
            f"{names_preview} in {branch} {'have' if len(items) > 1 else 'has'} "
            f"no director and their store has no Director set in Branches. Set the store's "
            f"Director in Branches (staff then follow it automatically) or claim them in Set Sales Targets."
        )

        # 1. Send to HR + SuperAdmin (rolled-up, branch-level)
        for role in ("hr", "superadmin"):
            await create_notification(
                title=title,
                message=message,
                notification_type="unassigned_director_reminder",
                recipient_role=role,
                reference_type="branch",
                reference_id=branch,
            )

        # 2. Send to the branch's Director as set in Branch Management (pt.291 — store team only)
        from helpers.alert_routing import store_team_ids
        dir_ids = sorted(await store_team_ids(branch, ["director"]))
        if dir_ids:
            await create_bulk_notifications(
                employee_ids=dir_ids,
                title=title,
                message=message + " You can claim them from Set Sales Targets.",
                notification_type="unassigned_director_reminder",
                reference_type="branch",
                reference_id=branch,
            )

        await _record_reminder(branch, fire_date, len(items),
                               [i["employee_id"] for i in items if i.get("employee_id")])
        notified_branches += 1
        notifications_sent += 2 + len(dir_ids)

    summary = {
        "fire_date": fire_date,
        "heads_filled": heads_filled,
        "total_stale_salespeople": len(stale),
        "branches_with_gaps": len(by_branch),
        "branches_notified": notified_branches,
        "branches_skipped_already_today": skipped,
        "notifications_sent": notifications_sent,
    }
    logger.info(f"Unassigned-Director Reminder: {summary}")
    return summary


# ── Background loop ───────────────────────────────────────────────
async def _loop():
    logger.info(
        f"Unassigned-Director Reminder: loop started (fires daily {FIRE_HOUR_UAE:02d}:{FIRE_MINUTE_UAE:02d} UAE)"
    )
    while True:
        try:
            from helpers.transfers import fill_blank_heads
            await fill_blank_heads()
            if _enabled:
                now = _now_uae()
                if now.weekday() != 6 and now.hour == FIRE_HOUR_UAE and now.minute >= FIRE_MINUTE_UAE \
                        and now.minute < FIRE_MINUTE_UAE + CHECK_INTERVAL_MIN:
                    await fire_reminders(force=False)
        except Exception as e:
            logger.error(f"Unassigned-Director Reminder loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_MIN * 60)


def start_unassigned_director_reminder_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("Unassigned-Director Reminder: scheduler task created")


# ── API endpoints ─────────────────────────────────────────────────
@router.get("/preview")
async def preview():
    """Dry-run: return who would be reminded without sending any
    notification. Useful for the admin UI debug pane."""
    stale = await _scan_stale_unassigned()
    by_branch = _group_by_branch(stale)
    return {
        "fire_date": _now_uae().strftime("%Y-%m-%d"),
        "total_stale": len(stale),
        "by_branch": {
            b: {
                "count": len(items),
                "sample": [
                    {"employee_id": i.get("employee_id"),
                     "name": i.get("name"),
                     "days_unassigned": i.get("days_unassigned")}
                    for i in items[:5]
                ],
            }
            for b, items in by_branch.items()
        },
    }


@router.post("/run-now")
async def run_now(force: bool = True):
    """Manually fire reminders right now. `force=true` bypasses the
    'already reminded today' guard so this is safe to call from a test
    runner."""
    return await fire_reminders(force=force)


@router.get("/status")
async def status():
    fire_date = _now_uae().strftime("%Y-%m-%d")
    today_count = await db[REMINDER_LOG_COL].count_documents({"fire_date": fire_date})
    last = await db[REMINDER_LOG_COL].find_one({}, {"_id": 0}, sort=[("ran_at", -1)])
    return {
        "enabled": _enabled,
        "fire_hour_uae": f"{FIRE_HOUR_UAE:02d}:{FIRE_MINUTE_UAE:02d}",
        "stale_days_threshold": STALE_DAYS,
        "branches_reminded_today": today_count,
        "last_reminder": last,
    }


@router.post("/toggle")
async def toggle():
    global _enabled
    _enabled = not _enabled
    return {"enabled": _enabled}
