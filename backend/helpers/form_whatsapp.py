"""pt.477 — WhatsApp for assessment forms: every publish tells each assignee where the form is (Assessments tab),
a reminder goes to non-responders the day before the deadline (10:00 UAE), and HR can re-send a nudge any time.
In-app bell notifications stay as before; WhatsApp goes through the central chokepoint (Nexus)."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from database import db
from helpers.email_settings import normalize_phone_intl
from routes.otp_auth import _choose_otp_mobile

logger = logging.getLogger(__name__)

UAE = timezone(timedelta(hours=4))
REMINDER_HOUR_UAE = 10
CHECK_INTERVAL_MIN = 30
WHERE = "Open the Nishka One app → Assessments tab (bottom bar) → Tap to fill form."


def _first_name(u: Dict[str, Any]) -> str:
    return ((u.get("name") or "").strip().split() or ["there"])[0].title()


def _due(assignment: Dict[str, Any]) -> str:
    d = assignment.get("end_date")
    if isinstance(d, str):
        try:
            d = datetime.fromisoformat(d.replace("Z", "+00:00"))
        except ValueError:
            return d
    return d.strftime("%d/%m/%Y") if isinstance(d, datetime) else "the deadline"


def form_message(kind: str, form: Dict[str, Any], assignment: Dict[str, Any], user: Dict[str, Any]) -> str:
    title = (form.get("title") or "Assessment form").strip()
    due = _due(assignment)
    hi = f"Hi {_first_name(user)}."
    if kind == "reminder":
        return f"{hi} Reminder: your assessment form *{title}* is due {due} (tomorrow) and is still not filled. {WHERE} Thank you."
    if kind == "nudge":
        return f"{hi} Your assessment form *{title}* is waiting for you in Nishka One — please fill it before {due}. {WHERE}"
    return f"{hi} A new assessment form is waiting for you in Nishka One: *{title}*. Please fill it before {due}. {WHERE} It takes about 10 minutes."


async def _non_responders(form_id: str, assignment_id: str, employee_ids: List[str]) -> List[str]:
    done = await db.responses.distinct("employee_id", {"form_id": form_id, "assignment_id": assignment_id, "responder_role": "employee"})
    done_set = set(done)
    return [e for e in employee_ids if e not in done_set]


async def whatsapp_form_assignees(form_id: str, assignment_id: str, employee_ids: List[str], kind: str = "published", *, only_pending: bool = False) -> Dict[str, Any]:
    """One WhatsApp per real, active assignee (test accounts and people without a mobile are skipped;
    one number = one message). Tally is stored on the assignment as `whatsapp_<kind>`."""
    from routes.whatsapp_service import send_whatsapp_text
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0})
    assignment = await db.form_assignments.find_one({"assignment_id": assignment_id}, {"_id": 0})
    tally: Dict[str, Any] = {"kind": kind, "at": datetime.now(timezone.utc).isoformat(), "targets": 0, "sent": 0, "failed": 0, "suppressed": 0,
                             "skipped_no_phone": [], "skipped_test": 0, "skipped_done": 0, "failed_ids": []}
    if not form or not assignment:
        tally["error"] = "form or assignment not found"
        return tally
    ids = list(dict.fromkeys(employee_ids or []))
    if only_pending:
        pending = await _non_responders(form_id, assignment_id, ids)
        tally["skipped_done"] = len(ids) - len(pending)
        ids = pending
    users = await db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "password_hash": 0}).to_list(2000)
    seen: set = set()
    for u in users:
        if u.get("is_test") or u.get("is_test_account") or u.get("is_active") is False:
            tally["skipped_test"] += 1
            continue
        raw, _ch = _choose_otp_mobile(u)
        phone = normalize_phone_intl(raw) if raw else None
        if not phone:
            tally["skipped_no_phone"].append(u["employee_id"])
            continue
        if phone in seen:
            continue
        seen.add(phone)
        tally["targets"] += 1
        try:
            res = await send_whatsapp_text(phone, form_message(kind, form, assignment, u),
                                           context={"module": "routes.forms", "kind": f"form_{kind}", "employee_id": str(u["employee_id"]), "form_id": form_id})
        except Exception as e:  # noqa: BLE001
            res = {"success": False, "error": str(e)[:200]}
        if res.get("suppressed"):
            tally["suppressed"] += 1
        elif res.get("success"):
            tally["sent"] += 1
        else:
            tally["failed"] += 1
            tally["failed_ids"].append(u["employee_id"])
    try:
        await db.form_assignments.update_one({"assignment_id": assignment_id}, {"$set": {f"whatsapp_{kind}": tally}})
    except Exception as e:  # noqa: BLE001
        logger.warning("[forms-wa] tally persist failed: %s", e)
    logger.info("[forms-wa] %s %s: sent=%s failed=%s suppressed=%s no_phone=%s", kind, form_id[:8], tally["sent"], tally["failed"], tally["suppressed"], len(tally["skipped_no_phone"]))
    return tally


def kick_publish_whatsapp(form_id: str, assignment_id: str, employee_ids: List[str]) -> None:
    """Fire-and-forget after publish so the HTTP reply does not wait for 80+ sends."""
    async def _run():
        try:
            await whatsapp_form_assignees(form_id, assignment_id, employee_ids, "published")
        except Exception as e:  # noqa: BLE001
            logger.error("[forms-wa] publish WhatsApp failed: %s", e)
    asyncio.create_task(_run())


# ── day-before-deadline reminder ─────────────────────────────────────────
def _now_uae() -> datetime:
    return datetime.now(UAE)


async def due_tomorrow_assignments(today_uae: Optional[datetime] = None) -> List[Dict[str, Any]]:
    today = (today_uae or _now_uae()).date()
    tomorrow = today + timedelta(days=1)
    out = []
    async for a in db.form_assignments.find({"status": "active", "end_date": {"$ne": None}}, {"_id": 0}):
        d = a.get("end_date")
        if isinstance(d, str):
            try:
                d = datetime.fromisoformat(d.replace("Z", "+00:00"))
            except ValueError:
                continue
        if isinstance(d, datetime) and d.date() == tomorrow and not a.get("whatsapp_reminder"):
            out.append(a)
    return out


async def run_deadline_reminders(force: bool = False) -> Dict[str, Any]:
    out = {"assignments": 0, "sent": 0, "failed": 0, "suppressed": 0}
    for a in await due_tomorrow_assignments():
        ids = a.get("assigned_to") if isinstance(a.get("assigned_to"), list) else []
        if not ids:
            continue
        t = await whatsapp_form_assignees(a["form_id"], a["assignment_id"], ids, "reminder", only_pending=True)
        out["assignments"] += 1
        for k in ("sent", "failed", "suppressed"):
            out[k] += t.get(k, 0)
    return out


async def _loop():
    logger.info("[forms-wa] deadline reminder loop started (daily %02d:00 UAE)", REMINDER_HOUR_UAE)
    while True:
        try:
            now = _now_uae()
            if now.hour == REMINDER_HOUR_UAE and now.minute < CHECK_INTERVAL_MIN:
                await run_deadline_reminders()
        except Exception as e:  # noqa: BLE001
            logger.error("[forms-wa] reminder loop error: %s", e)
        await asyncio.sleep(CHECK_INTERVAL_MIN * 60)


def start_form_reminder_scheduler():
    asyncio.ensure_future(_loop())
