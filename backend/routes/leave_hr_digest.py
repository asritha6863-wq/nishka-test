# ruff: noqa: E501
"""pt.637 — HR's morning summary (10:00 UAE): every waiting leave request that reached the reminder limit ('Needs HR decision')
in ONE e-mail and one short app note per HR person — instead of a separate note for each request. Listed every morning for as
long as a request is still waiting; nothing is sent when no request is waiting for HR. Runs from the server's own clock
(routes/scheduled_jobs.scheduler_loop), claimed once per day so two servers never double-send."""
import html
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from pymongo.errors import DuplicateKeyError

from database import db
from helpers.date_fmt import fmt_ddmmyyyy
from routes import leave_doc_reminder as REM
from routes import leave_documents as LD

logger = logging.getLogger(__name__)
UAE = timedelta(hours=4)
CATCH_UP_H, NOTE_MAX = 3, 5
JOB, LABEL, SENT = "leave-hr-digest", "Leaves needing HR decision → HR (one e-mail)", "leave_hr_digests"
_done_day = ""
_indexed = False


def due(uae: datetime) -> bool:
    slot = uae.replace(hour=REM.HR_AT[0], minute=REM.HR_AT[1], second=0, microsecond=0)
    return slot <= uae < slot + timedelta(hours=CATCH_UP_H)


async def waiting(test_only: bool = False) -> List[dict]:
    """The waiting requests that reached the reminder limit and still lack their document / the asked return ticket — longest flagged first."""
    qa = await db.users.distinct("employee_id", {"is_test_account": True})
    leaves = await db.leave_requests.find({"status": "pending", "doc_reminder.flagged_at": {"$exists": True}, "employee_id": {"$in" if test_only else "$nin": qa}}, {"_id": 0}).to_list(2000)
    by_leave = await LD.files_of([lv["leave_id"] for lv in leaves])
    need = await LD.rules()
    ids = sorted({str(lv["approver_id"]) for lv in leaves if lv.get("approver_id")})
    names = {u["employee_id"]: u.get("name") or "" async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1})}
    rows = []
    for lv in leaves:
        fs = by_leave.get(lv["leave_id"], [])
        missing = LD.state(lv.get("leave_type"), len(LD.doc_files(fs)), need)["missing"]
        rt = LD.return_ticket_state(lv, fs)
        ticket = rt["asked"] and rt["remind"] and not rt["uploaded"]
        if not (missing or ticket):
            continue
        rem = lv.get("doc_reminder") or {}
        what = ([LD.LABEL.get(str(lv.get("leave_type")), "Supporting document")] if missing else []) + (["Return ticket (asked by HR, not mandatory)"] if ticket else [])
        rows.append({"leave_id": lv["leave_id"], "employee_id": str(lv["employee_id"]), "employee_name": lv.get("employee_name") or str(lv["employee_id"]),
                     "branch": lv.get("branch_id") or lv.get("department") or "", "span": LD._span(lv), "start_date": str(lv.get("start_date") or ""), "missing": " + ".join(what),
                     "reminders": int(rem.get("count") or 0), "flagged_day": REM._uae_day(rem.get("flagged_at")), "approver_name": names.get(str(lv.get("approver_id") or "")) or ""})
    return sorted(rows, key=lambda r: (r["flagged_day"], r["start_date"], r["employee_name"]))


def digest_subject(rows: List[dict], day: str) -> str:
    n = len(rows)
    return f"[Nishka One] {n} leave request{'' if n == 1 else 's'} need{'s' if n == 1 else ''} HR decision — {fmt_ddmmyyyy(day)}"


def note_text(rows: List[dict], mailed: bool) -> str:
    n = len(rows)
    names = "; ".join(f"{r['employee_name']} ({r['span']})" for r in rows[:NOTE_MAX]) + (f" …and {n - NOTE_MAX} more" if n > NOTE_MAX else "")
    return (f"{n} leave request{'' if n == 1 else 's'} need{'s' if n == 1 else ''} your decision — the document is still missing after the reminders: {names}. "
            f"The full list is in {'your e-mail and in ' if mailed else ''}the portal → Attendance Settings → Leave Documents → 'Needs HR decision'.")


def digest_mail(first: str, rows: List[dict], cfg: dict, day: str) -> str:
    th = "padding:8px 10px;text-align:left;font-size:11px;color:#6B7280;text-transform:uppercase;letter-spacing:.4px;border-bottom:1px solid #E5E7EB"
    td = "padding:9px 10px;font-size:13px;color:#374151;border-bottom:1px solid #F3F4F6;vertical-align:top"
    e = html.escape
    body = "".join(
        f"<tr><td style='{td}'><b>{e(r['employee_name'])}</b><br><span style='color:#9CA3AF;font-size:12px'>{e(r['employee_id'])}{' · ' + e(r['branch']) if r['branch'] else ''}</span></td>"
        f"<td style='{td}'>{e(r['span'])}</td><td style='{td};color:#B91C1C;font-weight:700'>{e(r['missing'])}</td><td style='{td}'>{r['reminders']} sent</td>"
        f"<td style='{td}'>{fmt_ddmmyyyy(r['flagged_day'])}</td><td style='{td}'>{e(r['approver_name']) or '—'}</td></tr>" for r in rows)
    n = len(rows)
    after = "The employees are still reminded every day." if cfg.get("after_limit") != "stop" else "The employees are no longer reminded."
    return ("<div style='font-family:Arial,Helvetica,sans-serif;max-width:860px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
            "<div style='background:#C04365;color:#fff;padding:14px 18px;font-size:13px;letter-spacing:1px;font-weight:700'>NISHKA ONE · LEAVES NEEDING HR DECISION</div>"
            f"<div style='padding:18px;color:#374151;font-size:14px'><p style='margin:0 0 12px'>Hi {e(first)}, on {fmt_ddmmyyyy(day)} {n} leave request{'' if n == 1 else 's'} "
            f"{'is' if n == 1 else 'are'} still waiting without {'its' if n == 1 else 'their'} document after {cfg.get('limit')} reminder{'' if cfg.get('limit') == 1 else 's'} or more:</p>"
            f"<table style='width:100%;border-collapse:collapse'><tr><th style='{th}'>Employee</th><th style='{th}'>Leave</th><th style='{th}'>Still missing</th><th style='{th}'>Reminders</th>"
            f"<th style='{th}'>With HR since</th><th style='{th}'>Approver</th></tr>{body}</table>"
            f"<p style='margin:14px 0 0;color:#6B7280;font-size:12.5px'>{after} Decide the request or speak to the employee — portal → Attendance Settings → Leave Documents → "
            "filter “Needs HR decision”. This summary comes every morning while a request is waiting.</p></div></div>")


async def send_hr_digest(day: str, test_only: bool = False) -> dict:
    """One e-mail + one short app note per HR person for `day` (UAE). `test_only` = QA test accounts only; the scheduled run never touches them."""
    global _indexed
    rows = await waiting(test_only)
    if not rows:
        return {"day": day, "leaves": 0, "people": [], "skipped": "nothing waiting"}
    if not _indexed:
        await db[SENT].create_index("key", unique=True)
        _indexed = True
    from helpers.security_alerts import login_alert_email
    cfg, people = await REM.settings(), []
    for eid in sorted(await REM._hr_people(test_only)):
        key = f"{eid}:{day}"
        try:
            await db[SENT].insert_one({"key": key, "employee_id": eid, "day": day, "leave_ids": [r["leave_id"] for r in rows], "at": datetime.now(timezone.utc).isoformat()})
        except DuplicateKeyError:
            continue
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password": 0}) or {}
        how, email = [], login_alert_email(u)[0]
        if email:
            try:
                from routes.email_service import send_email
                res = await send_email([email], digest_subject(rows, day), digest_mail((u.get("name") or "").split(" ")[0].title() or "there", rows, cfg, day))
                if res.get("success") or res.get("suppressed"):
                    how.append("email")
            except Exception as e:  # noqa: BLE001
                logger.warning("[leave-hr-digest] e-mail to %s failed: %s", eid, e)
        await LD.tell(eid, "Leaves need HR decision", note_text(rows, "email" in how), REM.FLAG_KIND, rows[0]["leave_id"], wa=False)
        how.append("app")
        await db[SENT].update_one({"key": key}, {"$set": {"channels": how}})
        people.append({"employee_id": eid, "channels": how})
    return {"day": day, "leaves": len(rows), "people": people}


async def tick(now: Optional[datetime] = None) -> Optional[dict]:
    """Every minute from the server's own clock: at 10:00 UAE (up to 3 hours late after a restart), once per day."""
    global _done_day
    uae = (now or datetime.now(timezone.utc)) + UAE
    day = uae.date().isoformat()
    if _done_day == day or not due(uae):
        return None
    from routes import scheduled_jobs as SJ
    await SJ._ensure_index()
    _done_day = day
    try:
        await db[SJ.RUNS].insert_one({"key": f"{JOB}:{day}", "job": JOB, "label": LABEL, "mode": "live", "by": "scheduler", "started_at": datetime.now(timezone.utc).isoformat()})
    except DuplicateKeyError:
        return None
    res, err = None, None
    try:
        res = await send_hr_digest(day)
    except Exception as e:  # noqa: BLE001
        logger.exception("[leave-hr-digest] failed: %s", e)
        err = str(e)[:300]
    await db[SJ.RUNS].update_one({"key": f"{JOB}:{day}"}, {"$set": {"finished_at": datetime.now(timezone.utc).isoformat(), "result": res, "error": err}})
    logger.info("[leave-hr-digest] %s → %s", day, err or (res or {}).get("leaves"))
    return res
