# ruff: noqa: E501
"""pt.635 — daily reminder (11:00 UAE) to every employee whose leave request is still waiting and has no medical certificate /
ticket, or whose return ticket HR asked for with 'remind every day'. WhatsApp + app note, once per request per day, every day
until the document is uploaded or the request is approved, rejected or cancelled. Never on the day the request / the ask was made.
Runs from the server's own clock (routes/scheduled_jobs.scheduler_loop), claimed once per day so two servers never double-send.
pt.636 — (1) reminder limit: after N reminders (HR's setting, 3 to start with) the request is flagged to HR — 'Needs HR decision' in
the Leave Documents report and one app note to HR; HR chooses whether the employee is still reminded after that ('keep', the default)
or not ('stop'). (2) each approving manager gets one short list a day of the team's requests that still have no document
(app note + WhatsApp + e-mail — HR's switches), only when there is something on it."""
import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from database import db
from helpers.date_fmt import fmt_ddmmyyyy
from routes import leave_documents as LD

router = APIRouter(prefix="/api/leave/doc-reminders", tags=["leave-doc-reminders"])
logger = logging.getLogger(__name__)
UAE = timedelta(hours=4)
REMIND_AT, CATCH_UP_H = (11, 0), 3
JOB, LABEL, KIND = "leave-doc-reminder", "Leave document reminder → employees", "leave_document_reminder"
LISTS, LIST_KIND, FLAG_KIND = "leave_doc_manager_lists", "leave_document_manager_list", "leave_document_flagged"
CFG_KEY, AFTER, LIST_MAX = "reminders", ("keep", "stop"), 8
CFG_DEFAULT = {"limit": 3, "after_limit": "keep", "manager_list": True, "manager_whatsapp": True, "manager_email": True}
_done_day = ""
_indexed = False


async def settings() -> dict:
    saved = await db[LD.SETTINGS].find_one({"_id": CFG_KEY}, {"_id": 0}) or {}
    cfg = {k: saved.get(k, v) for k, v in CFG_DEFAULT.items()}
    cfg["limit"] = min(30, max(1, int(cfg["limit"] or CFG_DEFAULT["limit"])))
    if cfg["after_limit"] not in AFTER:
        cfg["after_limit"] = "keep"
    return cfg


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


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def reminder_text(leave: dict, missing: bool, return_ticket: bool, hr_told: bool = False) -> tuple:
    lt = str(leave.get("leave_type"))
    what = f"{LD.LEAVE_NAME.get(lt, 'Leave').lower()} {fmt_ddmmyyyy(leave.get('start_date'))} → {fmt_ddmmyyyy(leave.get('end_date'))}"
    label = LD.LABEL.get(lt, "Supporting document").lower()
    parts = []
    if missing:
        parts.append(f"Your {what} is still waiting: the {label} is missing, and it cannot be approved without it.")
    if return_ticket:
        parts.append(("HR also asked for your return ticket (not mandatory)." if missing else f"HR asked for your return ticket for your {what}. It is not mandatory, but please send it if you have it."))
    parts.append("Upload a photo or PDF in the app → Attendance → My Leaves.")
    if hr_told:
        parts.append("HR has been informed that it is still not there.")
    return ("Leave document reminder" if missing else "Return ticket reminder"), " ".join(parts)


def _waiting(lv: dict, fs: List[dict], need: Dict[str, str], day: str) -> tuple:
    """(the leave's own document is missing, the return ticket HR asked with 'remind daily' is not there) — never on the day it was sent / asked."""
    missing = LD.state(lv.get("leave_type"), len(LD.doc_files(fs)), need)["missing"] and _uae_day(lv.get("created_at")) < day
    rt = lv.get("return_ticket") or {}
    ticket = bool(rt.get("asked_at")) and bool(rt.get("remind")) and not any(f.get("kind") == LD.RT for f in fs) and _uae_day(rt["asked_at"]) < day
    return missing, ticket


async def _hr_people(test: bool) -> List[str]:
    q = {"is_active": {"$ne": False}, "status": {"$ne": "inactive"}}
    q.update({"is_test_account": True, "role": {"$in": ["hr", "superadmin"]}} if test else {"is_test_account": {"$ne": True}, "role": "hr"})
    return await db.users.distinct("employee_id", q)


async def _flag(lv: dict, n: int, missing: bool, qa: List[str]) -> bool:
    """The reminder limit is reached: marked on the request once, HR gets one app note."""
    done = await db.leave_requests.update_one({"leave_id": lv["leave_id"], "status": "pending", "doc_reminder.flagged_at": {"$exists": False}},
                                              {"$set": {"doc_reminder.flagged_at": datetime.now(timezone.utc).isoformat(), "doc_reminder.flagged_after": n}})
    if not done.modified_count:
        return False
    what = (f"the {LD.LABEL.get(str(lv.get('leave_type')), 'Supporting document').lower()} is still missing" if missing
            else "the return ticket HR asked for (not mandatory) is still not uploaded")
    text = (f"{lv.get('employee_name') or lv.get('employee_id')}'s {LD._span(lv)}: {n} reminder{_s(n)} sent and {what}. Please decide the request or speak to the employee — "
            "portal → Attendance Settings → Leave Documents → 'Needs HR decision'.")
    for eid in await _hr_people(str(lv["employee_id"]) in qa):
        await LD.tell(eid, "Leave needs HR decision", text, FLAG_KIND, lv["leave_id"], wa=False)
    return True


async def send_reminders(day: str, test_only: bool = False) -> dict:
    """Remind once for `day` (UAE, YYYY-MM-DD). `test_only` = QA test accounts only; the scheduled run never touches them."""
    cfg = await settings()
    qa = await db.users.distinct("employee_id", {"is_test_account": True})
    leaves = await db.leave_requests.find({"status": "pending", "employee_id": {"$in" if test_only else "$nin": qa}}, {"_id": 0}).to_list(2000)
    by_leave = await LD.files_of([lv["leave_id"] for lv in leaves])
    need = await LD.rules()
    now = datetime.now(timezone.utc).isoformat()
    reminded, flagged = [], []
    for lv in leaves:
        missing, ticket = _waiting(lv, by_leave.get(lv["leave_id"], []), need, day)
        if not (missing or ticket):
            continue
        rem = lv.get("doc_reminder") or {}
        count = int(rem.get("count") or 0)
        if count >= cfg["limit"]:   # the limit was reached earlier (or HR lowered it)
            if not rem.get("flagged_at") and await _flag(lv, count, missing, qa):
                flagged.append(lv["leave_id"])
            if cfg["after_limit"] == "stop":
                continue
        claim = await db.leave_requests.update_one({"leave_id": lv["leave_id"], "status": "pending", "doc_reminder.day": {"$ne": day}},
                                                   {"$set": {"doc_reminder.day": day, "doc_reminder.at": now}, "$inc": {"doc_reminder.count": 1}})
        if not claim.modified_count:
            continue
        at_limit = count + 1 >= cfg["limit"] and not rem.get("flagged_at")
        title, text = reminder_text(lv, missing, ticket, hr_told=at_limit)
        await LD.tell(lv["employee_id"], title, text, KIND, lv["leave_id"])
        reminded.append({"leave_id": lv["leave_id"], "employee_id": str(lv["employee_id"]), "document": missing, "return_ticket": ticket})
        if at_limit and await _flag(lv, count + 1, missing, qa):
            flagged.append(lv["leave_id"])
    return {"day": day, "reminded": len(reminded), "leaves": reminded, **({"flagged": flagged} if flagged else {})}


# ───────────────────────── pt.636 — the approving manager's daily list ─────────────────────────
def list_lines(rows: List[dict]) -> List[str]:
    out = []
    for lv in rows:
        rem = lv.get("doc_reminder") or {}
        n = int(rem.get("count") or 0)
        note = f" ({n} reminder{_s(n)} sent{', now with HR for a decision' if rem.get('flagged_at') else ''})" if n else ""
        out.append(f"{lv.get('employee_name') or lv.get('employee_id')} — {LD._span(lv)}, {LD.LABEL.get(str(lv.get('leave_type')), 'Supporting document').lower()} missing{note}")
    return out


def list_text(first: str, rows: List[dict]) -> str:
    lines = list_lines(rows)
    more = f" …and {len(lines) - LIST_MAX} more." if len(lines) > LIST_MAX else ""
    return (f"Hi {first}, {len(rows)} leave request{_s(len(rows))} from your team cannot be approved yet because the document is missing: "
            + "; ".join(f"{i}) {t}" for i, t in enumerate(lines[:LIST_MAX], 1)) + "." + more
            + " They upload it in the app → Attendance → My Leaves; you can approve as soon as it is there.")


def _list_mail(first: str, rows: List[dict]) -> str:
    items = "".join(f"<li style='margin:0 0 6px'>{html.escape(t)}</li>" for t in list_lines(rows))
    return ("<div style='font-family:Arial,Helvetica,sans-serif;max-width:620px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
            "<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · LEAVE DOCUMENTS MISSING</div>"
            f"<div style='padding:18px;color:#374151;font-size:14px'><p style='margin:0 0 10px'>Hi {html.escape(first)}, these leave requests from your team cannot be approved yet "
            f"because the document is missing:</p><ol style='margin:0 0 12px;padding-left:20px'>{items}</ol>"
            "<p style='margin:0;color:#6B7280;font-size:12.5px'>They upload it in the app → Attendance → My Leaves. You can approve as soon as it is there.</p></div></div>")


async def _send_list(u: dict, rows: List[dict], cfg: dict) -> List[str]:
    """App note always; WhatsApp and e-mail when HR left them on and the manager has a number / an address."""
    from helpers.email_settings import normalize_phone_intl
    from helpers.security_alerts import login_alert_email
    from routes.otp_auth import _choose_otp_mobile
    first = (u.get("name") or "").split(" ")[0].title() or "there"
    raw, _ = _choose_otp_mobile(u)
    mobile = normalize_phone_intl(raw, nationality=u.get("nationality")) if raw else ""
    wa = bool(cfg["manager_whatsapp"] and mobile)
    await LD.tell(u["employee_id"], "Leave documents missing", list_text(first, rows), LIST_KIND, rows[0]["leave_id"], wa=wa)
    how = ["app"] + (["whatsapp"] if wa else [])
    email = login_alert_email(u)[0] if cfg["manager_email"] else ""
    if email:
        try:
            from routes.email_service import send_email
            res = await send_email([email], f"[Nishka One] Leave documents missing — {len(rows)} request{_s(len(rows))} from your team", _list_mail(first, rows))
            if res.get("success") or res.get("suppressed"):
                how.append("email")
        except Exception as e:  # noqa: BLE001
            logger.warning("[leave-doc-list] e-mail to %s failed: %s", u["employee_id"], e)
    return how


async def send_manager_lists(day: str, test_only: bool = False) -> dict:
    """One list per approving manager per day: the team's waiting requests whose own document is missing (sent before `day`)."""
    global _indexed
    cfg = await settings()
    if not cfg["manager_list"]:
        return {"day": day, "managers": 0, "lists": [], "skipped": "switched off"}
    if not _indexed:
        await db[LISTS].create_index("key", unique=True)
        _indexed = True
    qa = await db.users.distinct("employee_id", {"is_test_account": True})
    leaves = await db.leave_requests.find({"status": "pending", "employee_id": {"$in" if test_only else "$nin": qa}}, {"_id": 0}).sort("start_date", 1).to_list(2000)
    by_leave = await LD.files_of([lv["leave_id"] for lv in leaves])
    need = await LD.rules()
    teams: Dict[str, List[dict]] = {}
    for lv in leaves:
        ap, emp = str(lv.get("approver_id") or ""), str(lv["employee_id"])
        if ap and ap != emp and (ap in qa) == (emp in qa) and _waiting(lv, by_leave.get(lv["leave_id"], []), need, day)[0]:
            teams.setdefault(ap, []).append(lv)
    sent = []
    for ap, rows in teams.items():
        u = await db.users.find_one({"employee_id": ap, "is_active": {"$ne": False}}, {"_id": 0, "password": 0})
        if not u:
            continue
        key = f"{ap}:{day}"
        try:
            await db[LISTS].insert_one({"key": key, "manager_id": ap, "day": day, "leave_ids": [lv["leave_id"] for lv in rows], "at": datetime.now(timezone.utc).isoformat()})
        except DuplicateKeyError:
            continue
        how = await _send_list(u, rows, cfg)
        await db[LISTS].update_one({"key": key}, {"$set": {"channels": how}})
        sent.append({"manager_id": ap, "leaves": [lv["leave_id"] for lv in rows], "channels": how})
    return {"day": day, "managers": len(sent), "lists": sent}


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
        res["manager_lists"] = await send_manager_lists(day)
    except Exception as e:  # noqa: BLE001
        logger.exception("[leave-doc-reminder] failed: %s", e)
        err = str(e)[:300]
    await db[SJ.RUNS].update_one({"key": key}, {"$set": {"finished_at": datetime.now(timezone.utc).isoformat(), "result": res, "error": err}})
    logger.info("[leave-doc-reminder] %s → %s", day, err or (res or {}).get("reminded"))
    return res


# ───────────────────────── pt.636 — HR's settings (portal → Leave Documents) ─────────────────────────
class CfgIn(BaseModel):
    limit: int = 3
    after_limit: str = "keep"
    manager_list: bool = True
    manager_whatsapp: bool = True
    manager_email: bool = True


@router.get("/settings")
async def get_cfg(request: Request):
    from helpers.permissions import verify_permission
    actor = LD._actor(request)
    if not (LD.is_hr(actor) or await verify_permission(str(actor["employee_id"]), "leave_documents", "view")):
        raise HTTPException(status_code=403, detail="The reminder settings are for HR and the people who hold the Leave Documents report")
    return {**await settings(), "can_edit": LD.is_hr(actor), "time": f"{REMIND_AT[0]:02d}:{REMIND_AT[1]:02d}"}


@router.put("/settings")
async def put_cfg(body: CfgIn, request: Request):
    actor = LD._actor(request)
    if not LD.is_hr(actor):
        raise HTTPException(status_code=403, detail="Only HR or an administrator can change the reminder settings")
    if not 1 <= body.limit <= 30 or body.after_limit not in AFTER:
        raise HTTPException(status_code=400, detail="Set the limit between 1 and 30 reminders, and choose whether the employee is still reminded after it")
    before, after, now = await settings(), body.model_dump(), datetime.now(timezone.utc).isoformat()
    change = {"at": now, "by": str(actor["employee_id"]), "by_name": actor.get("name"), "from": before, "to": after}
    await db[LD.SETTINGS].update_one({"_id": CFG_KEY}, {"$set": {**after, "updated_at": now, "updated_by": change["by"]}, "$push": {"history": {"$each": [change], "$slice": -50}}}, upsert=True)
    return await get_cfg(request)
