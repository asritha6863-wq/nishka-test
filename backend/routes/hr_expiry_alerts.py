"""pt.261 — HR expiry MILESTONE alerts (one combined e-mail per day).

Unlike the rolling Document Expiry digest (doc_expiry_scheduler.py), this
fires a notice exactly once per milestone per document:
  • Visit Visa expiry ............ 14 days · 7 days · expires today
  • Probation end ................ 14 days · 7 days
  • Passport expiry .............. 180 days (6 months)
  • Emirates ID expiry ........... 60 days
  • Employment/Residence Visa .... 60 days
plus a one-time "just expired" line (within the last 7 days).

Dedupe key = (employee_id, field, milestone, expiry_iso) in
`hr_expiry_alert_log`; a renewed (changed) expiry date starts a fresh cycle.
Catch-up: a milestone is due while days_left <= N, so a missed day (server
down, weekend) is still alerted on the next run. Rows are logged ONLY after a
real successful send — SAFETY_MODE preview pods never consume milestones.
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone, date

from fastapi import APIRouter, Request, HTTPException
from database import db
from helpers.email_settings import get_settings, get_scheduler, log_send, resolve_targets
from helpers.fire_claim import claim_fire, already_fired, record_fire_result
from helpers.session_auth import actor_rank

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr-expiry", tags=["HR Expiry Milestone Alerts"])

UAE_OFFSET = timedelta(hours=4)
CHECK_INTERVAL_SEC = 60
SCHED_KEY = "hr_expiry_milestones"
FIRE_LOG_COLLECTION = "hr_expiry_fire_log"
ALERT_LOG_COLLECTION = "hr_expiry_alert_log"
EXPIRED_LOOKBACK_DAYS = 7
_task = None


def _now_uae() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None) + UAE_OFFSET


def _today_uae() -> date:
    return _now_uae().date()


def _parse_date(v):
    if not v:
        return None
    s = str(v).strip()[:10]
    try:
        if "/" in s:
            d, m, y = s.split("/")
            return date(int(y), int(m), int(d))
        return date.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _is_visit(u: dict) -> bool:
    return "VISIT VISA" in {str(u.get("employment_type") or "").upper(), str(u.get("employment_category") or "").upper()}


def _is_probation(u: dict) -> bool:
    return str(u.get("employment_category") or "").upper() == "PROBATION"


# (field, label, milestones (days before), applies-to predicate)
RULES = [
    ("visa_expiry", "Visit Visa", [14, 7, 0], _is_visit),
    ("probation_end_date", "Probation end", [14, 7], _is_probation),
    ("passport_expiry", "Passport", [180], lambda u: True),
    ("emirates_id_expiry", "Emirates ID", [60], lambda u: True),
    ("visa_expiry", "Visa", [60], lambda u: not _is_visit(u)),
]

_USER_PROJ = {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "last_name": 1, "branch_id": 1,
              "department": 1, "designation": 1, "employment_type": 1, "employment_category": 1,
              "visa_expiry": 1, "probation_end_date": 1, "passport_expiry": 1, "emirates_id_expiry": 1}


def _milestone_label(m) -> str:
    if m == "expired":
        return "EXPIRED"
    if m == 0:
        return "EXPIRES TODAY"
    if m >= 30:
        return f"{m // 30}-month notice" if m % 90 == 0 else f"{m}-day notice"
    return f"{m}-day notice"


async def collect_due(today: date | None = None, include_alerted: bool = False) -> dict:
    """Everything that hits a milestone as of `today` (UAE) and has not been
    alerted yet (unless include_alerted). Also lists visit-visa staff whose
    expiry date is missing so HR can fill it in."""
    today = today or _today_uae()
    users = await db.users.find({"is_active": {"$ne": False}, "status": {"$ne": "inactive"}, "is_test_account": {"$ne": True}}, _USER_PROJ).to_list(3000)
    logged = set()
    if not include_alerted:
        async for r in db[ALERT_LOG_COLLECTION].find({}, {"_id": 0, "key": 1}):
            if r.get("key"):
                logged.add(r["key"])
    items, missing_visit = [], []
    for u in users:
        eid = str(u.get("employee_id") or "")
        name = u.get("name") or f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
        base = {"employee_id": eid, "name": name, "branch": u.get("branch_id") or "", "department": u.get("department") or "",
                "designation": u.get("designation") or ""}
        if _is_visit(u) and not _parse_date(u.get("visa_expiry")):
            missing_visit.append(base)
        for field, label, milestones, applies in RULES:
            if not applies(u):
                continue
            d = _parse_date(u.get(field))
            if not d or d.year < 2000:
                continue
            days_left = (d - today).days
            iso = d.isoformat()
            if days_left < 0:
                if days_left < -EXPIRED_LOOKBACK_DAYS:
                    continue
                due = ["expired"]
                pick = "expired"
            else:
                due = [m for m in milestones if days_left <= m]
                if not due:
                    continue
                pick = min(due)
            keys = [f"{eid}|{field}|{m}|{iso}" for m in due]
            if not include_alerted and f"{eid}|{field}|{pick}|{iso}" in logged:
                continue
            items.append({**base, "field": field, "item": label, "expiry_iso": iso,
                          "expiry_ddmm": d.strftime("%d/%m/%Y"),  # date-fmt-ok
                          "days_left": days_left, "milestone": pick, "milestone_label": _milestone_label(pick),
                          "log_keys": keys})
    items.sort(key=lambda x: (x["days_left"], x["item"], x["name"]))
    counts: dict = {}
    for it in items:
        counts[it["item"]] = counts.get(it["item"], 0) + 1
    return {"today": today.isoformat(), "today_ddmm": today.strftime("%d/%m/%Y"),  # date-fmt-ok
            "items": items, "count": len(items), "counts_by_item": counts, "missing_visit_visa_expiry": missing_visit}


_PILL = {
    "expired": ("#FEE2E2", "#991B1B"),
    0: ("#FEE2E2", "#991B1B"),
    7: ("#FEF3C7", "#92400E"),
    14: ("#FFEDD5", "#9A3412"),
    60: ("#DBEAFE", "#1E40AF"),
    180: ("#E0E7FF", "#3730A3"),
}


def build_email(data: dict) -> tuple[str, str]:
    items = data["items"]
    parts = [f"{k} ×{n}" for k, n in data["counts_by_item"].items()]
    subject = f"[Nishka HR] Expiry alerts · {len(items)} item{'s' if len(items) != 1 else ''} — " + (", ".join(parts) if parts else "nothing due")
    rows = []
    for i, it in enumerate(items):
        bg, fg = _PILL.get(it["milestone"], ("#F3F4F6", "#374151"))
        dl = it["days_left"]
        when = "expired " + (f"{abs(dl)}d ago" if dl < 0 else "") if dl < 0 else ("today" if dl == 0 else f"{dl}d left")
        rows.append(
            f'<tr style="background:{"#fff" if i % 2 else "#FAFAFA"}">'
            f'<td style="padding:7px 10px"><b>{it["name"]}</b><span style="color:#9CA3AF"> · {it["employee_id"]}</span>'
            f'<div style="color:#6B7280;font-size:11px">{it["designation"] or ""}</div></td>'
            f'<td style="padding:7px 10px">{it["branch"] or "—"}</td>'
            f'<td style="padding:7px 10px">{it["item"]}</td>'
            f'<td style="padding:7px 10px;font-family:monospace;white-space:nowrap">{it["expiry_ddmm"]}</td>'
            f'<td style="padding:7px 10px;white-space:nowrap">{when}</td>'
            f'<td style="padding:7px 10px"><span style="background:{bg};color:{fg};padding:2px 9px;border-radius:10px;font-size:11px;font-weight:700;white-space:nowrap">{it["milestone_label"]}</span></td>'
            f'</tr>'
        )
    table = (
        '<table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:12px;width:100%">'
        '<thead><tr style="background:#7A1E38;color:#fff">'
        '<th style="padding:8px 10px;text-align:left">Employee</th><th style="padding:8px 10px;text-align:left">Branch</th>'
        '<th style="padding:8px 10px;text-align:left">Item</th><th style="padding:8px 10px;text-align:left">Expiry</th>'
        '<th style="padding:8px 10px;text-align:left">Days</th><th style="padding:8px 10px;text-align:left">Alert</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
    ) if items else '<p style="color:#065F46;background:#ECFDF5;padding:10px 12px;border-radius:8px">✅ Nothing reaches a milestone today.</p>'
    missing = data.get("missing_visit_visa_expiry") or []
    missing_html = ""
    if missing:
        names = ", ".join(f'{m["name"]} ({m["employee_id"]})' for m in missing[:30]) + (f" +{len(missing) - 30} more" if len(missing) > 30 else "")
        base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
        fix_link = f"{base}/api/portal?page=users&fix=visa" if base else ""
        missing_html = (
            f'<div style="margin-top:18px;background:#FFFBEB;border:1px solid #FCD34D;border-radius:8px;padding:10px 12px;font-size:12px;color:#92400E">'
            f'<b>⚠ {len(missing)} visit-visa staff have NO visa expiry recorded</b> — 14/7-day alerts cannot run for them. '
            + (f'<a href="{fix_link}" style="display:inline-block;margin-left:6px;background:#7A1E38;color:#fff;text-decoration:none;padding:4px 10px;border-radius:6px;font-weight:700">Fill visa dates →</a>' if fix_link else 'Open Employee Management → Fill visa dates.')
            + f'<div style="margin-top:4px;color:#78350F">{names}</div></div>'
        )
    html = f"""<!doctype html><html><body style="font-family:Arial,sans-serif;color:#1F2937;padding:20px 0;background:#F8F5F6">
  <div style="max-width:760px;margin:0 auto;background:#fff;border-radius:12px;padding:22px 24px;border:1px solid #F0D4DB">
    <div style="font-size:11px;letter-spacing:1.5px;color:#7A1E38;font-weight:700">NISHKA ONE · HR</div>
    <h2 style="margin:4px 0 2px;color:#0F172A">Expiry alerts — {data["today_ddmm"]}</h2>
    <div style="color:#6B7280;font-size:12px;margin-bottom:14px">Milestones: Visit Visa 14 / 7 days &amp; day-of · Probation end 14 / 7 days · Passport 6 months · Emirates ID &amp; Visa 60 days · just-expired items once.</div>
    {table}
    {missing_html}
    <div style="color:#9CA3AF;font-size:11px;margin-top:20px;border-top:1px solid #E5E7EB;padding-top:10px">
      Each milestone is sent once per document. Renew the document and update its expiry date in the employee profile to start a fresh cycle.
    </div>
  </div>
</body></html>"""
    return subject, html


async def _recipients(cfg: dict) -> list:
    emails: list = []
    try:
        emails = list((await resolve_targets(cfg))["emails"])
    except Exception as e:
        logger.warning(f"[hr-expiry] resolve_targets failed: {e}")
    if not emails:
        async for u in db.users.find({"is_active": {"$ne": False}, "$or": [{"role": "hr"}, {"employee_id": "007"}]},
                                     {"_id": 0, "work_email": 1, "email": 1}):
            e = (u.get("work_email") or u.get("email") or "").strip().lower()
            if e:
                emails.append(e)
    return sorted(set(emails))


async def fire_hr_expiry(force: bool = False) -> dict:
    """Send today's milestone e-mail (idempotent per UAE day unless force)."""
    day_key = _today_uae().isoformat()
    if not force and await already_fired(FIRE_LOG_COLLECTION, "day_key", day_key):
        return {"skipped": True, "reason": "already fired today", "day_key": day_key}
    cfg = await get_scheduler(SCHED_KEY)
    if not (force or cfg.get("enabled", False)):
        return {"skipped": True, "reason": "scheduler disabled"}
    recipients = await _recipients(cfg)
    if not recipients:
        return {"skipped": True, "reason": "no recipients configured"}
    if not force and not await claim_fire(FIRE_LOG_COLLECTION, "day_key", day_key):
        return {"skipped": True, "reason": "already claimed (concurrent fire)", "day_key": day_key}
    data = await collect_due()
    if not data["items"]:
        if not force:
            await record_fire_result(FIRE_LOG_COLLECTION, "day_key", day_key, recipients, True, "nothing due")
        return {"sent": 0, "skipped": True, "reason": "nothing due", "day_key": day_key, "recipients": recipients,
                "missing_visit_visa_expiry": len(data["missing_visit_visa_expiry"])}
    subject, html = build_email(data)
    from routes.email_service import send_email
    res = await send_email(recipients, subject, html)
    status = "ok" if res.get("success") else ("suppressed" if res.get("suppressed") else "failed")
    err = "" if res.get("success") else str(res.get("error") or res.get("reason") or "")
    for to in recipients:
        await log_send(scheduler_key=SCHED_KEY, status=status, recipient=to, subject=subject, error=err)
    logged = 0
    if res.get("success"):
        await db[ALERT_LOG_COLLECTION].create_index("key", unique=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        for it in data["items"]:
            for k in it["log_keys"]:
                r = await db[ALERT_LOG_COLLECTION].update_one(
                    {"key": k},
                    {"$setOnInsert": {"key": k, "employee_id": it["employee_id"], "name": it["name"], "field": it["field"],
                                      "item": it["item"], "milestone": k.split("|")[2], "expiry_iso": it["expiry_iso"],
                                      "sent_at": now_iso, "recipients": recipients, "day_key": day_key}},
                    upsert=True)
                logged += 1 if r.upserted_id else 0
    if not force:
        await record_fire_result(FIRE_LOG_COLLECTION, "day_key", day_key, recipients, bool(res.get("success")), err)
    return {"sent": len(recipients) if res.get("success") else 0, "status": status, "error": err or None,
            "subject": subject, "items": data["count"], "counts_by_item": data["counts_by_item"], "logged": logged,
            "recipients": recipients, "day_key": day_key, "force": force,
            "missing_visit_visa_expiry": len(data["missing_visit_visa_expiry"])}


async def _loop():
    logger.info("[hr-expiry] milestone scheduler loop started (1-minute polling)")
    while True:
        try:
            cfg = await get_scheduler(SCHED_KEY)
            if cfg and cfg.get("enabled", False):
                now = _now_uae()
                try:
                    hh, mm = map(int, (cfg.get("fire_time_uae") or "09:00").split(":"))
                except Exception:
                    hh, mm = 9, 0
                allowed_days = cfg.get("days_of_week") or [0, 1, 2, 3, 4, 5, 6]
                if now.weekday() in allowed_days and now.hour == hh and mm <= now.minute < mm + 2:
                    await fire_hr_expiry(force=False)
        except Exception as e:
            logger.error(f"[hr-expiry] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_hr_expiry_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("[hr-expiry] scheduler task created")


def _require_hr_admin(request: Request) -> dict:
    actor = getattr(request.state, "auth_user", None) or {}
    if actor_rank(actor) >= 1000 or (actor.get("role") or "").lower() in {"hr", "coo", "chairman", "md"}:
        return actor
    raise HTTPException(status_code=403, detail="Only HR, leadership or administrators can view expiry alerts")


@router.get("/preview")
async def preview(request: Request, include_alerted: bool = False):
    _require_hr_admin(request)
    data = await collect_due(include_alerted=include_alerted)
    subject, html = build_email(data)
    cfg = await get_scheduler(SCHED_KEY)
    return {**data, "subject": subject, "html": html, "recipients": await _recipients(cfg),
            "schedule": {"enabled": cfg.get("enabled", False), "fire_time_uae": cfg.get("fire_time_uae"),
                         "days_of_week": cfg.get("days_of_week")},
            "safety_mode": os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")}


@router.post("/run-now")
async def run_now(request: Request):
    _require_hr_admin(request)
    return await fire_hr_expiry(force=True)


@router.get("/log")
async def alert_log(request: Request, limit: int = 100, employee_id: str | None = None):
    _require_hr_admin(request)
    q = {"employee_id": employee_id} if employee_id else {}
    rows = await db[ALERT_LOG_COLLECTION].find(q, {"_id": 0}).sort("sent_at", -1).limit(max(1, min(limit, 500))).to_list(500)
    return {"rows": rows, "count": len(rows)}
