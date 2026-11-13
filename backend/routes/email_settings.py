"""v213.77 — REST API for the Email Settings hub."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime, timezone
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from helpers.email_settings import (
    get_settings, save_settings, get_recent_log, log_send, normalize_phone_intl,
    get_allowed_email_domains, _CORE_EMAIL_DOMAINS,
)
from database import db
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/email-settings", tags=["Email Settings"])


@router.get("")
async def read_settings():
    """Return the full settings doc. Password is masked unless explicitly
    requested via `?reveal=true` (still requires SuperAdmin in practice)."""
    s = await get_settings()
    # Mask the password before sending to the UI.
    smtp = dict(s.get("smtp") or {})
    if smtp.get("password"):
        smtp["password"] = "•" * 10  # never echo it back
    out = dict(s)
    out["smtp"] = smtp
    return out


# pt.211 — Self-serve allowed company email domains.
@router.get("/allowed-domains")
async def get_allowed_domains_api():
    await get_settings()  # refreshes the in-process domain cache
    core = [d.lower() for d in _CORE_EMAIL_DOMAINS]
    alld = get_allowed_email_domains()
    return {"core": core, "custom": [d for d in alld if d not in core], "all": alld}


class AllowedDomainsPatch(BaseModel):
    domains: List[str] = []
    updated_by: Optional[str] = None


@router.put("/allowed-domains")
async def put_allowed_domains_api(payload: AllowedDomainsPatch):
    await save_settings({"allowed_email_domains": payload.domains}, updated_by=payload.updated_by or "")
    await get_settings(force=True)
    core = [d.lower() for d in _CORE_EMAIL_DOMAINS]
    alld = get_allowed_email_domains()
    return {"core": core, "custom": [d for d in alld if d not in core], "all": alld}


class SmtpPatch(BaseModel):
    host: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
    from_name: Optional[str] = None
    from_email: Optional[str] = None
    tls: Optional[bool] = None


class SchedulerPatch(BaseModel):
    key: str
    enabled: Optional[bool] = None
    fire_time_uae: Optional[str] = None  # "HH:MM"
    days_of_week: Optional[List[int]] = None
    recipients: Optional[List[str]] = None
    channels: Optional[Dict[str, bool]] = None
    recipient_employee_ids: Optional[List[str]] = None
    recipient_roles: Optional[List[str]] = None
    whatsapp_recipients: Optional[List[str]] = None
    frequency: Optional[str] = None       # 'weekly' | 'monthly'
    day_of_month: Optional[int] = None    # 1..31 (used when frequency='monthly')
    delivery_alert_enabled: Optional[bool] = None
    delivery_alert_offset_min: Optional[int] = None
    delivery_alert_ids: Optional[List[str]] = None
    nudge_message: Optional[str] = None   # pt.269 — read-nudge wording ({first_name} {name} {report_date})
    nudge_mode: Optional[str] = None      # 'not_read' | 'not_delivered'
    escalation_enabled: Optional[bool] = None   # pt.270
    escalation_time_uae: Optional[str] = None
    escalation_ids: Optional[List[str]] = None
    window_days: Optional[int] = None           # pt.271 — overstock alerts
    top_n: Optional[int] = None
    threshold_gap: Optional[float] = None
    coo_summary: Optional[bool] = None
    reminder_ids: Optional[List[str]] = None    # pt.271 — template reminder
    reminder_roles: Optional[List[str]] = None
    publish_manager_ids: Optional[List[str]] = None   # pt.293 — who may press Send (sales_report)
    upload_nudge_enabled: Optional[bool] = None       # pt.293 — "both files in — send?" reminder
    upload_nudge_minutes: Optional[int] = None


class SettingsPatch(BaseModel):
    smtp: Optional[SmtpPatch] = None
    schedulers: Optional[List[SchedulerPatch]] = None
    default_recipient: Optional[str] = None
    escalation_recipients: Optional[List[str]] = None
    security_mute_ids: Optional[List[str]] = None
    updated_by: Optional[str] = ""


@router.put("")
async def update_settings(patch: SettingsPatch, request: Request):
    payload = patch.dict(exclude_unset=True, exclude_none=False)
    # pt.293 — only SuperAdmin / admins may change who can send the Daily Sales report.
    if any(s.get("publish_manager_ids") is not None for s in (payload.get("schedulers") or [])):
        from helpers.session_auth import current_actor, actor_rank
        if actor_rank(current_actor(request) or {}) < 1000:
            raise HTTPException(status_code=403, detail="Only Super Admin can change who may send the Daily Sales report.")
    from helpers.email_settings import BLOCKED_REPORT_PHONES, normalize_phone_intl
    for s in (payload.get("schedulers") or []):
        if s.get("whatsapp_recipients") is not None:  # pt.516 — blocked manual numbers never come back
            s["whatsapp_recipients"] = [p for p in s["whatsapp_recipients"] if normalize_phone_intl(p) not in BLOCKED_REPORT_PHONES]
        if s.get("upload_nudge_minutes") is not None:
            s["upload_nudge_minutes"] = max(5, min(240, int(s["upload_nudge_minutes"])))
    # Drop the masked password if the UI re-sent it as bullets — caller
    # only sends `password` when actually changing it.
    if "smtp" in payload and (payload["smtp"] or {}).get("password", "").startswith("•"):
        del payload["smtp"]["password"]
    updated_by = payload.pop("updated_by", "") or ""
    new_state = await save_settings(payload, updated_by=updated_by)
    # Re-mask before responding
    smtp = dict(new_state.get("smtp") or {})
    if smtp.get("password"):
        smtp["password"] = "•" * 10
    out = dict(new_state)
    out["smtp"] = smtp
    return out


class TestSendBody(BaseModel):
    recipient: str
    subject: Optional[str] = None
    body_html: Optional[str] = None


@router.post("/test-send")
async def test_send(body: TestSendBody):
    """Synchronously send a one-off test email using the saved SMTP creds.
    Returns 200 on success or 500 with the actual SMTP error so the user
    can iterate on the password without guessing."""
    s = await get_settings()
    smtp = s.get("smtp") or {}
    host = smtp.get("host") or "smtp.office365.com"
    port = int(smtp.get("port") or 587)
    username = smtp.get("username") or ""
    password = smtp.get("password") or ""
    from_email = smtp.get("from_email") or username
    from_name = smtp.get("from_name") or "Nishka One"

    if not username or not password:
        raise HTTPException(
            status_code=400,
            detail="SMTP username + password must be saved before sending a test."
        )

    subject = body.subject or "Nishka One — SMTP test send"
    html = body.body_html or (
        f"<p>Hello,</p><p>This is a test email from <b>Nishka One</b> Email Settings.</p>"
        f"<p>Sent at <b>{datetime.now(timezone.utc).isoformat()} UTC</b>.</p>"
        f"<p>If you see this, your SMTP credentials are working.</p>"
    )

    msg = MIMEMultipart("alternative")
    msg["From"] = f"{from_name} <{from_email}>"
    msg["To"] = body.recipient
    msg["Subject"] = subject
    msg.attach(MIMEText(html, "html"))

    try:
        with smtplib.SMTP(host, port, timeout=20) as conn:
            if smtp.get("tls", True):
                conn.starttls()
            conn.login(username, password)
            conn.sendmail(from_email, [body.recipient], msg.as_string())
        await log_send(scheduler_key="test-send", status="ok",
                        recipient=body.recipient, subject=subject)
        return {"sent": True, "recipient": body.recipient}
    except Exception as e:
        await log_send(scheduler_key="test-send", status="failed",
                        recipient=body.recipient, subject=subject,
                        error=str(e))
        raise HTTPException(status_code=500, detail=f"SMTP error: {e}")


@router.get("/log")
async def recent_log(limit: int = 50):
    rows = await get_recent_log(limit=min(max(limit, 1), 100))
    return {"count": len(rows), "rows": rows}


@router.get("/security-recipients")
async def security_recipients():
    """pt.203 — who actually receives the screenshot/security alert emails:
    the shared oversight list, the muted employee ids, and the effective list
    after muting. Lets admins confirm someone (e.g. Keerthi #064) is off."""
    from routes.security import _security_alert_emails
    from routes.crm_wishing_report_scheduler import _oversight_emails
    from helpers.email_settings import get_security_mute_ids
    base = await _oversight_emails()
    muted_ids = await get_security_mute_ids()
    effective = await _security_alert_emails()
    muted = []
    if muted_ids:
        async for u in db.users.find({"employee_id": {"$in": muted_ids}},
                                     {"_id": 0, "employee_id": 1, "name": 1, "work_email": 1, "email": 1}):
            muted.append({"employee_id": u.get("employee_id"), "name": u.get("name"),
                          "email": (u.get("work_email") or u.get("email") or "")})
    return {"oversight_all": base, "muted_ids": muted_ids, "muted": muted, "effective": effective}


@router.get("/recipients-directory")
async def recipients_directory():
    """Lightweight employee + role directory for the recipient picker.
    Returns each active employee with their resolved email + best-effort
    international WhatsApp number."""
    employees = []
    roles_set = set()
    proj = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "email": 1,
            "work_email": 1, "mobile_number": 1, "branch_id": 1}
    cur = db.users.find({"is_active": {"$ne": False}}, proj).sort("employee_id", 1)
    async for u in cur:
        em = (u.get("work_email") or u.get("email") or "").strip()
        employees.append({
            "employee_id": u.get("employee_id"),
            "name": u.get("name"),
            "role": u.get("role"),
            "branch": u.get("branch_id"),
            "email": em if "@" in em else "",
            "mobile": normalize_phone_intl(u.get("mobile_number")) or "",
        })
        if u.get("role"):
            roles_set.add(u.get("role"))
    return {"employees": employees, "roles": sorted(roles_set)}


@router.get("/scheduler-health")
async def scheduler_health():
    """Per-scheduler last-send summary for the health badge."""
    pipeline = [
        {"$sort": {"sent_at": -1}},
        {"$group": {
            "_id": "$scheduler_key",
            "last_sent": {"$first": "$sent_at"},
            "status": {"$first": "$status"},
            "recipient": {"$first": "$recipient"},
        }},
    ]
    out = {}
    async for r in db.email_send_log.aggregate(pipeline):
        sa = r.get("last_sent")
        out[r["_id"]] = {
            "last_sent": sa.isoformat() if hasattr(sa, "isoformat") else sa,
            "status": r.get("status"),
            "recipient": r.get("recipient"),
        }
    return out


@router.post("/morning-brief/run-now")
async def run_morning_brief_now():
    """Manual fire of the Morning Spotlight Brief (bypasses the schedule).
    Useful for the 'Test it now' button on the portal page."""
    from routes.morning_brief_scheduler import fire_morning_brief
    return await fire_morning_brief(force=True)


@router.post("/weekly-radar/run-now")
async def run_weekly_radar_now():
    """Manual fire of the Weekly Stock Radar (bypasses the schedule)."""
    from routes.weekly_radar_scheduler import fire_weekly_radar
    return await fire_weekly_radar(force=True)


@router.post("/sales-report/run-now")
async def run_sales_report_now():
    """Manual fire of the Daily Sales Report PDF (bypasses the schedule)."""
    from routes.sales_report_scheduler import fire_sales_report
    return await fire_sales_report(force=True)
