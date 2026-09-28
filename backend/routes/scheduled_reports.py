"""
Scheduled Sales Reports — background worker + API.

Stores scheduled jobs in `scheduled_sales_reports` collection. A background loop
checks every minute for due jobs and emails the generated PDF.
"""
from fastapi import APIRouter, HTTPException, Body, Query
from typing import List, Optional
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field
import asyncio
import uuid
import logging

from database import db
from routes.email_service import get_email_config, send_email

router = APIRouter(prefix="/api/sales-dashboard", tags=["Scheduled Reports"])
logger = logging.getLogger(__name__)

COL = "scheduled_sales_reports"
UAE_OFFSET = timedelta(hours=4)  # Asia/Dubai = UTC+4 (no DST)


# ============ MODELS ============

class ScheduleReportRequest(BaseModel):
    scheduled_at_utc: Optional[str] = Field(None, description="ISO datetime in UTC (e.g. 2026-04-21T07:00:00Z). Use this OR scheduled_at_uae.")
    scheduled_at_uae: Optional[str] = Field(None, description="Local UAE time (e.g. 2026-04-21 11:00 or 2026-04-21T11:00:00). Converted to UTC internally.")
    recipient_employee_ids: Optional[List[str]] = None
    recipient_emails: Optional[List[str]] = None
    period: str = Field("year", description="year | month | custom")
    year: Optional[int] = None
    month: Optional[int] = None
    from_date: Optional[str] = None
    to_date: Optional[str] = None
    branches: Optional[List[str]] = None  # None = all
    format: str = Field("pdf", description="pdf or excel")
    label: Optional[str] = None
    note: Optional[str] = None
    # Recurrence
    recurrence: str = Field("once", description="once | daily | weekly | monthly")
    recurrence_day_of_week: Optional[int] = Field(None, description="0=Mon..6=Sun, only for weekly")
    recurrence_day_of_month: Optional[int] = Field(None, description="1-31, only for monthly (clamped)")


# ============ HELPERS ============

async def _resolve_recipient_emails(req: dict) -> List[str]:
    emails: List[str] = list(req.get("recipient_emails") or [])
    ids = req.get("recipient_employee_ids") or []
    if ids:
        async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "email": 1, "work_email": 1, "personal_email": 1}):
            e = u.get("email") or u.get("work_email") or u.get("personal_email")
            if e:
                emails.append(e)
    # De-dupe preserving order
    seen = set()
    out = []
    for e in emails:
        if e and e not in seen:
            seen.add(e)
            out.append(e)
    return out


async def build_pdf_for_job(job: dict):
    """Build the Sales Report PDF for a job dict; returns (pdf_bytes, period_info).

    job keys: period ('custom'|'month'|'year'), year, month, from_date, to_date,
    label, branches (branch scope). Reused by the on-demand scheduled reports,
    the Email-Settings 'sales_report' daily job AND the WhatsApp Daily Sales report.

    pt.298 (user request) — the WhatsApp / e-mail Daily Sales PDF must be THE SAME
    report the app produces from Sales & Turnover → Download PDF. Both now go
    through `routes.sales_dashboard.exports.build_export_direct` (the exact code
    path behind `/v2/export-report-direct`): same sections (Targets DTD/MTD/YTD,
    Branch-wise Performance, Gold Making / Studded Discount, Walk-ins, salesperson
    & category DTD/MTD/YTD, slow-pace bottom-5, purity tables, achievement
    trend, Promotion Expense …), same maths, same layout. Only differences: the
    cover label ("Daily Sales · <scope> · DD/MM/YYYY") and — for store-scoped
    sends — no whole-company benchmark overlay on the cover trend."""
    # Resolve a sender identity — pick a superadmin for role-based data access
    sa = await db.users.find_one({"role": "superadmin"}, {"_id": 0, "employee_id": 1})
    sender_emp_id = (sa or {}).get("employee_id") or "superadmin"

    from routes.sales_dashboard.exports import build_export_direct

    want_branches = sorted({(b or "").upper() for b in (job.get("branches") or []) if b})
    period = job.get("period", "year")
    from_date = job.get("from_date") if period == "custom" else None
    to_date = job.get("to_date") if period == "custom" else None
    if period == "custom" and from_date:
        year = int(from_date[:4])
        month = int(from_date[5:7])
    elif period == "month":
        year = int(job.get("year") or datetime.now(timezone.utc).year)
        month = int(job.get("month") or 0)
    else:
        year = int(job.get("year") or datetime.now(timezone.utc).year)
        month = 0

    pdf_bytes, _media, _filename = await build_export_direct(
        employee_id=sender_emp_id,
        format="pdf",
        year=year,
        month=month,
        branches=",".join(want_branches) if want_branches else None,
        article_type=None,
        lite=False,
        from_date=from_date,
        to_date=to_date,
        label_override=job.get("label"),
        benchmark_overlay=False,
    )

    # period_info for the e-mail subject / body (mirrors the PDF cover)
    if period == "custom":
        d_from, d_to = from_date or "", to_date or ""
    elif period == "month" and month:
        import calendar as _cal
        d_from, d_to = f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{_cal.monthrange(year, month)[1]:02d}"
    else:
        d_from, d_to = f"{year:04d}-01-01", f"{year:04d}-12-31"
    period_info = {
        "period": period,
        "label": job.get("label") or (f"{year}" if period == "year" else ""),
        "date_from": d_from,
        "date_to": d_to,
        "branches_selected": list(want_branches),
    }
    return pdf_bytes, period_info


async def _build_and_send(job: dict) -> dict:
    """Build PDF for the job and email it. Returns status dict."""
    pdf_bytes, period_info = await build_pdf_for_job(job)

    # Resolve recipients
    to_emails = await _resolve_recipient_emails(job)
    if not to_emails:
        return {"success": False, "error": "No recipients resolved"}

    # Email subject / body — show times in UAE local (UTC+4) since all recipients are in UAE
    uae_now = (datetime.now(timezone.utc) + UAE_OFFSET).strftime('%d/%m/%Y %H:%M')
    period_text = period_info.get("label", "")
    if period_info.get("date_from") and period_info.get("date_to"):
        def _dm(d):
            try:
                p = d.split("-"); return f"{p[2]}/{p[1]}/{p[0]}"
            except Exception:
                return d
        period_text += f" ({_dm(period_info['date_from'])} to {_dm(period_info['date_to'])})"
    subject = f"Nishka Jewellery — Sales Report ({period_text})"
    html = f"""
    <div style=\"font-family:Arial,Helvetica,sans-serif;color:#111827;\">
      <p>Hello,</p>
      <p>Please find attached the scheduled Nishka Jewellery sales report.</p>
      <table style=\"border-collapse:collapse;margin:10px 0;\">
        <tr><td style=\"padding:4px 10px;color:#6B7280;\">Period</td><td style=\"padding:4px 10px;\"><b>{period_text}</b></td></tr>
        <tr><td style=\"padding:4px 10px;color:#6B7280;\">Branches</td><td style=\"padding:4px 10px;\">{', '.join(period_info.get('branches_selected') or []) or 'All'}</td></tr>
        <tr><td style=\"padding:4px 10px;color:#6B7280;\">Generated</td><td style=\"padding:4px 10px;\">{uae_now} UAE</td></tr>
      </table>
      <p style=\"color:#6B7280;font-size:12px;\">This is an automated report from Nishka One.</p>
    </div>
    """

    # Reuse send_email but add an attachment — we need to do the attach inline here
    # Simplest: temporarily replicate send_email with attachment support
    result = await _send_email_with_pdf(to_emails, subject, html, pdf_bytes, filename=f"Sales_Report_{period_text.replace(' ','_').replace('/','-')}.pdf")
    return result


async def _send_email(to_emails: List[str], subject: str, html_body: str) -> dict:
    """Send a plain HTML email (no attachment) using configured SMTP."""
    import smtplib, ssl
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText

    config = await get_email_config()
    if not config.get("is_configured") or not config.get("sender_email") or not config.get("sender_password"):
        return {"success": False, "error": "Email not configured"}
    try:
        msg = MIMEMultipart()
        msg["Subject"] = subject
        msg["From"] = f"{config.get('sender_name', 'Nishka One')} <{config['sender_email']}>"
        msg["To"] = ", ".join(to_emails)
        msg.attach(MIMEText(html_body, "html"))

        def _send():
            context = ssl.create_default_context()
            with smtplib.SMTP(config["smtp_server"], config["smtp_port"], timeout=45) as server:
                if config.get("use_tls", True):
                    server.starttls(context=context)
                server.login(config["sender_email"], config["sender_password"])
                server.sendmail(config["sender_email"], to_emails, msg.as_string())

        await asyncio.to_thread(_send)
        await db["email_log"].insert_one({
            "to": to_emails, "subject": subject, "status": "sent",
            "has_attachment": False,
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": f"Sent to {len(to_emails)} recipients"}
    except smtplib.SMTPAuthenticationError:
        return {"success": False, "error": "SMTP authentication failed"}
    except Exception as e:
        logger.error(f"Plain email send error: {e}", exc_info=True)
        return {"success": False, "error": str(e)}


async def _send_email_with_pdf(to_emails: List[str], subject: str, html_body: str, pdf_bytes: bytes, filename: str) -> dict:
    """Send an email with a PDF attachment using configured SMTP."""
    import smtplib, ssl
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from email.mime.application import MIMEApplication

    config = await get_email_config()
    if not config.get("is_configured") or not config.get("sender_email") or not config.get("sender_password"):
        return {"success": False, "error": "Email not configured"}

    try:
        msg = MIMEMultipart()
        msg["Subject"] = subject
        msg["From"] = f"{config.get('sender_name', 'Nishka One')} <{config['sender_email']}>"
        msg["To"] = ", ".join(to_emails)
        msg.attach(MIMEText(html_body, "html"))

        part = MIMEApplication(pdf_bytes, _subtype="pdf")
        part.add_header("Content-Disposition", "attachment", filename=filename)
        msg.attach(part)

        def _send():
            context = ssl.create_default_context()
            with smtplib.SMTP(config["smtp_server"], config["smtp_port"], timeout=45) as server:
                if config.get("use_tls", True):
                    server.starttls(context=context)
                server.login(config["sender_email"], config["sender_password"])
                server.sendmail(config["sender_email"], to_emails, msg.as_string())

        await asyncio.to_thread(_send)

        await db["email_log"].insert_one({
            "to": to_emails,
            "subject": subject,
            "status": "sent",
            "has_attachment": True,
            "attachment_name": filename,
            "attachment_size_bytes": len(pdf_bytes),
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": f"Sent to {len(to_emails)} recipients"}
    except smtplib.SMTPAuthenticationError:
        return {"success": False, "error": "SMTP authentication failed"}
    except Exception as e:
        logger.error(f"Scheduled email send error: {e}", exc_info=True)
        return {"success": False, "error": str(e)}


# ============ BACKGROUND LOOP ============

_scheduler_task = None


def _compute_next_occurrence(utc_dt: datetime, recurrence: str, dow: Optional[int] = None, dom: Optional[int] = None) -> Optional[datetime]:
    """Return the next scheduled_at_utc given a recurrence rule and the previous run time."""
    if recurrence == "daily":
        return utc_dt + timedelta(days=1)
    if recurrence == "weekly":
        return utc_dt + timedelta(days=7)
    if recurrence == "monthly":
        # Same day next month, clamped
        y, m = utc_dt.year, utc_dt.month
        if m == 12:
            y, m = y + 1, 1
        else:
            m += 1
        # Last-day-of-month clamp
        import calendar
        day_limit = calendar.monthrange(y, m)[1]
        want_day = dom if dom else utc_dt.day
        day = min(want_day, day_limit)
        return utc_dt.replace(year=y, month=m, day=day)
    return None


async def _scheduler_loop():
    logger.info("Scheduled Reports: loop started (1-minute polling)")
    while True:
        try:
            now = datetime.now(timezone.utc).isoformat()
            cursor = db[COL].find({"status": "pending", "scheduled_at_utc": {"$lte": now}}, {"_id": 0})
            async for job in cursor:
                try:
                    logger.info(f"Scheduled Reports: firing job {job.get('id')} at {now}")
                    # Mark as running to prevent double-send
                    upd = await db[COL].update_one(
                        {"id": job["id"], "status": "pending"},
                        {"$set": {"status": "running", "started_at": now}}
                    )
                    if upd.modified_count == 0:
                        continue
                    result = await _build_and_send(job)
                    await db[COL].update_one(
                        {"id": job["id"]},
                        {"$set": {
                            "status": "sent" if result.get("success") else "failed",
                            "finished_at": datetime.now(timezone.utc).isoformat(),
                            "result": result,
                        }}
                    )
                    logger.info(f"Scheduled Reports: job {job.get('id')} result={result}")

                    # Auto-reschedule recurring jobs on success
                    rec = (job.get("recurrence") or "once").lower()
                    if result.get("success") and rec in ("daily", "weekly", "monthly"):
                        try:
                            prev_utc = datetime.fromisoformat(job["scheduled_at_utc"].replace("Z", "+00:00"))
                            next_utc = _compute_next_occurrence(prev_utc, rec, job.get("recurrence_day_of_week"), job.get("recurrence_day_of_month"))
                            if next_utc:
                                new_job = {k: v for k, v in job.items() if k not in ("id", "status", "started_at", "finished_at", "result", "created_at")}
                                new_job["id"] = str(uuid.uuid4())
                                new_job["status"] = "pending"
                                new_job["created_at"] = datetime.now(timezone.utc).isoformat()
                                new_job["scheduled_at_utc"] = next_utc.astimezone(timezone.utc).isoformat()
                                new_job["parent_job_id"] = job["id"]
                                await db[COL].insert_one(new_job.copy())
                                logger.info(f"Scheduled Reports: chained next {rec} occurrence {new_job['id']} at {new_job['scheduled_at_utc']}")
                        except Exception as ce:
                            logger.warning(f"Scheduled Reports: failed to chain recurring job: {ce}")
                except Exception as je:
                    logger.error(f"Scheduled Reports: job {job.get('id')} error: {je}", exc_info=True)
                    await db[COL].update_one(
                        {"id": job["id"]},
                        {"$set": {
                            "status": "failed",
                            "finished_at": datetime.now(timezone.utc).isoformat(),
                            "result": {"success": False, "error": str(je)}
                        }}
                    )
        except Exception as loop_e:
            logger.error(f"Scheduled Reports loop error: {loop_e}", exc_info=True)
        await asyncio.sleep(60)


def start_scheduler():
    global _scheduler_task
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(_scheduler_loop())
        logger.info("Scheduled Reports: background task created")


# ============ API ============

@router.post("/schedule-report")
async def schedule_report(req: ScheduleReportRequest):
    job = req.dict()
    # Accept UAE local time and convert to UTC internally
    if not job.get("scheduled_at_utc") and job.get("scheduled_at_uae"):
        s = job["scheduled_at_uae"].replace("T", " ").strip()
        # Accept "YYYY-MM-DD HH:MM" or "YYYY-MM-DD HH:MM:SS"
        try:
            if len(s) <= 16:
                s += ":00"
            dt_uae = datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
        except Exception:
            raise HTTPException(status_code=400, detail="scheduled_at_uae must be 'YYYY-MM-DD HH:MM' (UAE local)")
        dt_utc = dt_uae - UAE_OFFSET
        job["scheduled_at_utc"] = dt_utc.replace(tzinfo=timezone.utc).isoformat()
    if not job.get("scheduled_at_utc"):
        raise HTTPException(status_code=400, detail="Provide scheduled_at_utc or scheduled_at_uae")
    job["id"] = str(uuid.uuid4())
    job["status"] = "pending"
    job["created_at"] = datetime.now(timezone.utc).isoformat()
    await db[COL].insert_one(job.copy())
    job.pop("_id", None)
    # Show UAE time in response for friendliness
    try:
        utc_dt = datetime.fromisoformat(job["scheduled_at_utc"].replace("Z", "+00:00"))
        uae_str = (utc_dt + UAE_OFFSET).strftime("%d/%m/%Y %H:%M")
    except Exception:
        uae_str = None
    return {
        "message": "Scheduled",
        "id": job["id"],
        "scheduled_at_utc": job["scheduled_at_utc"],
        "scheduled_at_uae": uae_str,
    }


@router.get("/scheduled-reports")
async def list_scheduled():
    out = []
    async for j in db[COL].find({}, {"_id": 0}).sort("scheduled_at_utc", -1):
        out.append(j)
    return {"jobs": out}


@router.delete("/scheduled-report/{job_id}")
async def cancel_scheduled(job_id: str):
    res = await db[COL].update_one({"id": job_id, "status": "pending"}, {"$set": {"status": "cancelled"}})
    if res.modified_count == 0:
        raise HTTPException(status_code=404, detail="Job not found or already processed")
    return {"message": "Cancelled", "id": job_id}


@router.post("/scheduled-report/{job_id}/run-now")
async def run_now(job_id: str):
    """Manually trigger a scheduled job immediately (useful for dry-run testing)."""
    job = await db[COL].find_one({"id": job_id}, {"_id": 0})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    result = await _build_and_send(job)
    await db[COL].update_one(
        {"id": job_id},
        {"$set": {
            "status": "sent" if result.get("success") else "failed",
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "result": result,
            "manual_trigger": True,
        }}
    )
    return result


class PreviewReportRequest(BaseModel):
    employee_id: Optional[str] = Field(None, description="Send to this logged-in user's email (from DB)")
    email: Optional[str] = Field(None, description="Or send to this custom email directly")
    period: str = Field("year", description="year | month")
    year: Optional[int] = None
    month: Optional[int] = None
    branches: Optional[List[str]] = None
    label: Optional[str] = None


@router.post("/preview-report")
async def preview_report(req: PreviewReportRequest):
    """Send a single-recipient preview of the PDF to the logged-in user or a custom email."""
    to_email = (req.email or "").strip()
    if not to_email and req.employee_id:
        u = await db.users.find_one({"employee_id": req.employee_id}, {"_id": 0, "email": 1, "work_email": 1, "personal_email": 1, "name": 1})
        if not u:
            raise HTTPException(status_code=404, detail=f"User {req.employee_id} not found")
        to_email = u.get("email") or u.get("work_email") or u.get("personal_email") or ""
        if not to_email:
            raise HTTPException(status_code=400, detail=f"User {req.employee_id} has no email on file. Please update their profile or type a custom email.")
    if not to_email:
        raise HTTPException(status_code=400, detail="Provide either employee_id (of the current user) or a custom email")
    if "@" not in to_email:
        raise HTTPException(status_code=400, detail="Invalid email address")

    now = datetime.now(timezone.utc)
    job = {
        "recipient_emails": [to_email],
        "recipient_employee_ids": None,
        "period": req.period or "year",
        "year": req.year or now.year,
        "month": req.month,
        "branches": req.branches,
        "format": "pdf",
        "label": req.label or (f"{now.year} (YTD) - PREVIEW"),
        "note": "Single-recipient preview",
    }
    result = await _build_and_send(job)
    return {
        "success": result.get("success", False),
        "message": f"Preview sent to {to_email}" if result.get("success") else f"Failed: {result.get('error', 'unknown')}",
        "to": to_email,
    }
