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
import io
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
    label, branches (post-fetch branch filter). Reused by the on-demand scheduled
    reports AND the Email-Settings 'sales_report' daily job."""
    # Resolve a sender identity — pick a superadmin for role-based data access
    sa = await db.users.find_one({"role": "superadmin"}, {"_id": 0, "employee_id": 1})
    sender_emp_id = (sa or {}).get("employee_id") or "superadmin"

    # Call the dashboard function directly to get aggregated data
    from routes.sales_dashboard import get_dashboard_v2, _generate_pdf

    # Branch scope (from the job). When the job carries a branch filter we
    # pass it STRAIGHT INTO the dashboard so the ENTIRE kpi payload — the
    # headline KPIs AND the Gold Making Discount per-branch block — is
    # scoped to those branches. Previously the dashboard was fetched with
    # branch=None (whole company) and only a handful of top-level fields
    # were post-filtered, so a store director's report leaked the
    # company-wide KPI headline + a 5-branch Gold Making Discount table
    # (bug: "store director sunand 152 seeing all branch sales in the pdf").
    want_branches = set((b or "").upper() for b in (job.get("branches") or []) if b)
    _branch_arg = ",".join(sorted(want_branches)) if want_branches else None

    dash = await get_dashboard_v2(
        employee_id=sender_emp_id,
        period=job.get("period", "year"),
        year=job.get("year"),
        month=job.get("month"),
        from_date=job.get("from_date"),
        to_date=job.get("to_date"),
        branch=_branch_arg,
        article_type=None,
    )

    # Post-fetch branch filter — now defensive/no-op (the dashboard is
    # already DB-scoped above) but kept as a belt-and-braces guard.
    branch_breakdown = dash.get("branch_breakdown", []) or []
    salespeople = dash.get("salespeople", []) or []
    branch_gold_purity = dash.get("branch_gold_purity", {}) or {}
    branch_studded_articles = dash.get("branch_studded_articles", {}) or {}

    if want_branches:
        branch_breakdown = [b for b in branch_breakdown if (b.get("branch") or "").upper() in want_branches]
        salespeople = [sp for sp in salespeople if (sp.get("branch") or "").upper() in want_branches]
        branch_gold_purity = {k: v for k, v in branch_gold_purity.items() if (k or "").upper() in want_branches}
        branch_studded_articles = {k: v for k, v in branch_studded_articles.items() if (k or "").upper() in want_branches}

    # Build period_info for the PDF header (mirrors frontend payload)
    period_label = job.get("label") or str(job.get("year") or dash.get("date_from", "")[:4])
    # For "year" period, clamp date_to correctly:
    #  - Past year (e.g. 2025 when current year is 2026): show up to 31/12 of that year
    #  - Current year (YTD): show up to min(last_data_date, 31/12 of current year)
    eff_date_to = dash.get("date_to")
    if job.get("period", "year") == "year":
        try:
            sel_year = int(job.get("year") or (dash.get("date_from", "")[:4] or datetime.now(timezone.utc).year))
            current_year = datetime.now(timezone.utc).year
            year_end = f"{sel_year:04d}-12-31"
            last_dd = dash.get("last_data_date") or ""
            if sel_year < current_year:
                # Past year — always show through 31/12 of that year
                eff_date_to = year_end
            else:
                # Current/future year — cap at last data date, but no further than year-end
                if last_dd and last_dd <= year_end:
                    eff_date_to = last_dd
                else:
                    eff_date_to = year_end if not last_dd else min(last_dd, year_end)
        except Exception:
            pass
    period_info = {
        "period": job.get("period", "year"),
        "label": period_label,
        "date_from": dash.get("date_from"),
        "date_to": eff_date_to,
        "last_data_date": dash.get("last_data_date"),
        "branches_selected": list(want_branches) if want_branches else [b.get("branch", "") for b in branch_breakdown],
    }

    # Build name -> emp_id map (same logic as export endpoint)
    name_to_code = {}
    async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "first_name": 1, "last_name": 1}):
        eid = u.get("employee_id", "")
        if not eid:
            continue
        n = (u.get("name") or "").strip().upper()
        if n:
            name_to_code[n] = eid
        fn = (u.get("first_name") or "").strip().upper()
        ln = (u.get("last_name") or "").strip().upper()
        if fn and ln:
            name_to_code.setdefault(f"{fn} {ln}", eid)
        if fn:
            name_to_code.setdefault(fn, eid)

    # Also map SALES-DATA names → employee code via the robust resolver
    # (exact + admin alias + safe auto-match) so the daily report shows a code
    # even when the POS sales name differs from the employee name (e.g.
    # "BIBIN BABU" → "BIPIN BIPIN" / 168). Mirrors the manual export endpoint;
    # without this the daily PDF showed "-" for auto-matchable salespeople.
    try:
        from helpers.salesperson_match import resolve_salesperson_codes, normalize_person_name
        _sales_names = await db.sales_invoices.distinct("sales_person")
        _resolved = await resolve_salesperson_codes(db, [s for s in _sales_names if s and str(s).strip()])
        for _sp, _info in _resolved.items():
            if _info.get("code"):
                name_to_code[normalize_person_name(_sp)] = _info["code"]
                name_to_code[str(_sp).strip().upper()] = _info["code"]
    except Exception as _e:
        logger.warning(f"[sales-report] salesperson resolver failed: {_e}")

    # Build monthly trend (last 6 months)
    monthly_trend = []
    try:
        from datetime import date as _date
        from routes.sales_dashboard import get_all_variants as _gav
        end_s = period_info.get("date_to") or ""
        if end_s and len(end_s) >= 7:
            y, m = int(end_s[0:4]), int(end_s[5:7])
        else:
            t = _date.today()
            y, m = t.year, t.month
        months = []
        yy, mm = y, m
        for _ in range(6):
            months.append((yy, mm))
            mm -= 1
            if mm == 0:
                mm = 12
                yy -= 1
        months.reverse()
        from_prefix = f"{months[0][0]:04d}-{months[0][1]:02d}-01"
        to_prefix = f"{months[-1][0]:04d}-{months[-1][1]:02d}-31"
        # v213.38 (20/05/2026): same trend-respects-branch-filter fix as
        # the on-demand /v2/export-report endpoint. Without this the
        # scheduled email report for a HAMDAN director still carried the
        # whole-group sparkline.
        trend_match: dict = {"date": {"$gte": from_prefix, "$lte": to_prefix}}
        if want_branches:
            expanded_b: set = set()
            for bn in want_branches:
                if not bn:
                    continue
                expanded_b.update(_gav(str(bn).strip().upper()))
            if expanded_b:
                trend_match["branch"] = {"$in": list(expanded_b)}
        pipeline = [
            {"$match": trend_match},
            {"$group": {"_id": {"$substr": ["$date", 0, 7]}, "total": {"$sum": "$net_amount"}}},
        ]
        agg = {}
        async for row in db["sales_invoices"].aggregate(pipeline):
            agg[row["_id"]] = row.get("total", 0) or 0
        for (yy, mm) in months:
            key = f"{yy:04d}-{mm:02d}"
            monthly_trend.append({"label": _date(yy, mm, 1).strftime("%b %y"), "value": float(agg.get(key, 0) or 0)})
    except Exception as _te:
        logger.warning(f"scheduled report monthly trend failed: {_te}")

    # pt.31 — Promotion Expense (zero-making) summary incl. GROSS WEIGHT so the
    # printed report shows the grams given away on promo offers. Scoped to the
    # same period + branch filter as the report; None (section omitted) on error.
    promo_summary = None
    try:
        from routes.incentive_exemptions import build_promo_summary_for_pdf
        promo_summary = await build_promo_summary_for_pdf(
            sender_emp_id,
            year=job.get("year"),
            month=job.get("month"),
            date_from=job.get("from_date"),
            date_to=job.get("to_date"),
            branch=(",".join(want_branches) if want_branches else None),
        )
    except Exception as _pe:
        logger.warning(f"[sales-report] promo-expense summary failed: {_pe}")

    # 4-week Making % trend per branch — powers the sparkline in the Gold
    # Making Discount per-branch table's "4-Wk Trend" column. Mirrors the
    # on-demand export path (exports.py); without this the daily report's
    # "4-Wk Trend" column rendered empty for every branch.
    try:
        from routes.sales_dashboard import _gmd_making_pct_4w_trend
        _trend_branches = sorted(want_branches) if want_branches else None
        _trend_map = await _gmd_making_pct_4w_trend(
            end_date=(period_info.get("date_to") or ""),
            allowed_branches=_trend_branches,
        )
        _gmd_block = (dash.get("kpi") or {}).get("gold_making_discount") or {}
        for _br_row in (_gmd_block.get("by_branch") or []):
            _bname = (_br_row.get("branch") or "").upper().strip()
            _br_row["making_pct_4w"] = _trend_map.get(_bname, [])
    except Exception as _trd:
        logger.warning(f"[sales-report] making-pct 4w trend failed (non-fatal): {_trd}")

    # pt.294 — store-wise Walk-ins vs Bills block (same maths as the Walk-in Tracker),
    # scoped to the report's period + branches; None → section omitted.
    walkin_summary = None
    try:
        from routes.walk_ins import build_walkin_summary_for_pdf
        walkin_summary = await build_walkin_summary_for_pdf(
            period_info.get("date_from") or "", period_info.get("date_to") or "",
            sorted(want_branches) if want_branches else None)
    except Exception as _we:
        logger.warning(f"[sales-report] walk-in block failed (non-fatal): {_we}")

    # Generate the PDF (reportlab render is CPU-bound → run off the event loop
    # so a report send never freezes other requests). pt.192
    resp = await asyncio.to_thread(
        _generate_pdf,
        dash.get("kpi", {}),
        period_info,
        branch_breakdown,
        salespeople,
        branch_gold_purity,
        branch_studded_articles,
        name_to_code,
        monthly_trend,
        promo_expense=promo_summary,
        walkin_summary=walkin_summary,
    )
    buf = io.BytesIO()
    async for chunk in resp.body_iterator:
        buf.write(chunk if isinstance(chunk, bytes) else chunk.encode())
    pdf_bytes = buf.getvalue()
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
