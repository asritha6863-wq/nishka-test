# ruff: noqa: E501
"""pt.635 — daily reminder (11:00 UAE) to every employee whose leave request is still waiting and has no medical certificate /
ticket, or whose return ticket HR asked for with 'remind every day'. WhatsApp + app note, once per request per day, every day
until the document is uploaded or the request is approved, rejected or cancelled. Never on the day the request / the ask was made.
Runs from the server's own clock (routes/scheduled_jobs.scheduler_loop), claimed once per day so two servers never double-send."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from pymongo.errors import DuplicateKeyError

from database import db
from helpers.date_fmt import fmt_ddmmyyyy
from routes import leave_documents as LD

logger = logging.getLogger(__name__)
UAE = timedelta(hours=4)
REMIND_AT, CATCH_UP_H = (11, 0), 3
JOB, LABEL, KIND = "leave-doc-reminder", "Leave document reminder → employees", "leave_document_reminder"
_done_day = ""


def due(uae: datetime) -> bool:
    slot = uae.replace(hour=REMIND_AT[0], minute=REMIND_AT[1], second=0, microsecond=0)
    return slot <= uae < slot + timedelta(hours=CATCH_UP_H)


def _uae_day(v) -> str:
    """The UAE calendar day of a stored UTC time (datetime or ISO text)."""
    if not v:
        return ""
    d = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return (d.astimezone(timezone.utc) + UAE).date().isoformat()


def reminder_text(leave: dict, missing: bool, return_ticket: bool) -> tuple:
    lt = str(leave.get("leave_type"))
    what = f"{LD.LEAVE_NAME.get(lt, 'Leave').lower()} {fmt_ddmmyyyy(leave.get('start_date'))} → {fmt_ddmmyyyy(leave.get('end_date'))}"
    label = LD.LABEL.get(lt, "Supporting document").lower()
    parts = []
    if missing:
        parts.append(f"Your {what} is still waiting: the {label} is missing, and it cannot be approved without it.")
    if return_ticket:
        parts.append(("HR also asked for your return ticket (not mandatory)." if missing else f"HR asked for your return ticket for your {what}. It is not mandatory, but please send it if you have it."))
    parts.append("Upload a photo or PDF in the app → Attendance → My Leaves.")
    return ("Leave document reminder" if missing else "Return ticket reminder"), " ".join(parts)


async def send_reminders(day: str, test_only: bool = False) -> dict:
    """Remind once for `day` (UAE, YYYY-MM-DD). `test_only` = QA test accounts only; the scheduled run never touches them."""
    qa = await db.users.distinct("employee_id", {"is_test_account": True})
    leaves = await db.leave_requests.find({"status": "pending", "employee_id": {"$in" if test_only else "$nin": qa}}, {"_id": 0}).to_list(2000)
    by_leave = await LD.files_of([lv["leave_id"] for lv in leaves])
    need = await LD.rules()
    now = datetime.now(timezone.utc).isoformat()
    reminded = []
    for lv in leaves:
        fs = by_leave.get(lv["leave_id"], [])
        missing = LD.state(lv.get("leave_type"), len(LD.doc_files(fs)), need)["missing"] and _uae_day(lv.get("created_at")) < day
        rt = lv.get("return_ticket") or {}
        ticket = bool(rt.get("asked_at")) and bool(rt.get("remind")) and not any(f.get("kind") == LD.RT for f in fs) and _uae_day(rt["asked_at"]) < day
        if not (missing or ticket):
            continue
        claim = await db.leave_requests.update_one({"leave_id": lv["leave_id"], "status": "pending", "doc_reminder.day": {"$ne": day}},
                                                   {"$set": {"doc_reminder.day": day, "doc_reminder.at": now}, "$inc": {"doc_reminder.count": 1}})
        if not claim.modified_count:
            continue
        title, text = reminder_text(lv, missing, ticket)
        await LD.tell(lv["employee_id"], title, text, KIND, lv["leave_id"])
        reminded.append({"leave_id": lv["leave_id"], "employee_id": str(lv["employee_id"]), "document": missing, "return_ticket": ticket})
    return {"day": day, "reminded": len(reminded), "leaves": reminded}


async def tick(now: Optional[datetime] = None) -> Optional[dict]:
    """Every minute from the server's own clock: at 11:00 UAE (up to 3 hours late after a restart), once per day."""
    global _done_day
    uae = (now or datetime.now(timezone.utc)) + UAE
    day = uae.date().isoformat()
    if _done_day == day or not due(uae):
        return None
    from routes import scheduled_jobs as SJ
    await SJ._ensure_index()
    key = f"{JOB}:{day}"
    _done_day = day
    try:
        await db[SJ.RUNS].insert_one({"key": key, "job": JOB, "label": LABEL, "mode": "live", "by": "scheduler", "started_at": datetime.now(timezone.utc).isoformat()})
    except DuplicateKeyError:
        return None
    res, err = None, None
    try:
        res = await send_reminders(day)
    except Exception as e:  # noqa: BLE001
        logger.exception("[leave-doc-reminder] failed: %s", e)
        err = str(e)[:300]
    await db[SJ.RUNS].update_one({"key": key}, {"$set": {"finished_at": datetime.now(timezone.utc).isoformat(), "result": res, "error": err}})
    logger.info("[leave-doc-reminder] %s → %s", day, err or (res or {}).get("reminded"))
    return res
