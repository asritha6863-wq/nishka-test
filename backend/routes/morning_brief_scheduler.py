"""v213.77 — Morning Spotlight Brief scheduler.

Daily configurable-time email (defaults to 13:00 UAE so leadership reads
it AFTER the morning Excel upload). Body = 3 spotlight bullets + a tiny
DTD KPI table. Pure inline HTML, no PDF attachment.

Reads all configuration from the centralized `email_settings` store
(`/api/email-settings`) so SuperAdmin can change fire-time, recipients
and enabled-flag from the portal without redeploy.
"""
import asyncio
import smtplib
import logging
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from database import db
from helpers.email_settings import get_settings, get_scheduler, log_send, resolve_targets
from fastapi import APIRouter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/morning-brief", tags=["Morning Brief"])

UAE_OFFSET = timedelta(hours=4)
CHECK_INTERVAL_SEC = 60  # poll once per minute
from helpers.fire_claim import claim_fire, already_fired, record_fire_result

FIRE_LOG_COLLECTION = "morning_brief_fire_log"

_task = None


def _now_uae() -> datetime:
    return datetime.utcnow() + UAE_OFFSET


async def _already_fired_today(fire_date: str) -> bool:
    return await already_fired(FIRE_LOG_COLLECTION, "fire_date", fire_date)


async def _record_fire(fire_date: str, recipients: list, success: bool, error: str = ""):
    await record_fire_result(FIRE_LOG_COLLECTION, "fire_date", fire_date, recipients, success, error)


async def _build_morning_brief_html() -> tuple[str, str]:
    """Returns (subject, html_body).

    Subject is FIXED per user preference 2b. Body = bullets + DTD KPI table.
    Uses 'today' as the DTD range and the natural-month + YTD as compares.
    """
    # 2b — report YESTERDAY (the sales data uploaded today), not today.
    today = _now_uae().date() - timedelta(days=1)
    date_str = today.strftime("%d/%m/%Y")
    subject = f"[Nishka] Daily Brief · {date_str}"

    # Import here to avoid circular import on module load.
    from routes.sales_dashboard import (
        _salesperson_periodicity_breakdown,
        _category_periodicity_breakdown,
    )
    from routes.reports import branch_targets_comprehensive

    # Run all aggregations in parallel for one snapshot.
    yyyy = today.year
    mm = today.month
    dd_iso = today.isoformat()
    cats, sps, btc_natural = await asyncio.gather(
        _category_periodicity_breakdown(year=yyyy, month=mm,
                                          date_from=dd_iso, date_to=dd_iso),
        _salesperson_periodicity_breakdown(year=yyyy, month=mm,
                                            date_from=dd_iso, date_to=dd_iso,
                                            allowed_branches=None),
        branch_targets_comprehensive(year=yyyy, month=mm,
                                       employee_id="superadmin"),
    )

    # ── Spotlight bullets (reuses the v213.76 heuristics inline) ──
    def _spotlight() -> list:
        lines = []
        dtd_days = 1
        ytd_days = today.timetuple().tm_yday or 1
        # Category over-performance
        for c in (cats or []):
            ytd_gp = (c.get("ytd") or {}).get("gp", 0) or 0
            dtd_gp = (c.get("dtd") or {}).get("gp", 0) or 0
            if ytd_gp <= 0 or dtd_gp <= 0:
                continue
            ratio = (dtd_gp / dtd_days) / (ytd_gp / ytd_days)
            if ratio < 1.2:
                continue
            lines.append((ratio,
                f"<b>{c.get('label') or c.get('category')}</b> ran at "
                f"<b>{ratio:.1f}×</b> its YTD pace yesterday "
                f"(AED {dtd_gp:,.0f} GP vs AED {(ytd_gp/ytd_days):,.0f}/day YTD)."))
        # Top salesperson today
        best_sp = max(
            (((sp.get("dtd") or {}).get("gp", 0) or 0, sp) for sp in (sps or [])),
            key=lambda t: t[0],
        ) if sps else None
        if best_sp and best_sp[0] > 0:
            sp = best_sp[1]
            lines.append((best_sp[0] / 1000,
                f"Top single-seller yesterday: <b>{(sp.get('sales_person') or '').title()}</b> "
                f"({(sp.get('branch') or '').title()}) — AED "
                f"{(sp.get('dtd') or {}).get('gp', 0):,.0f} GP."))
        # Branch lead vs second
        br_today = []
        for br in (btc_natural.get("branches") or []):
            # Use natural mtd as the "today-ish" proxy if dtd missing
            v = (br.get("mtd") or {}).get("sales", {}).get("actual", 0) or 0
            if v > 0:
                br_today.append(((br.get("branch") or "").title(), v))
        if len(br_today) >= 2:
            br_today.sort(key=lambda x: -x[1])
            top, second = br_today[0], br_today[1]
            if second[1] > 0 and (edge := top[1] / second[1]) >= 1.2:
                lines.append((edge,
                    f"<b>{top[0]}</b> is leading <b>{second[0]}</b> by "
                    f"<b>{(edge-1)*100:.0f}%</b> on MTD sales "
                    f"(AED {top[1]:,.0f} vs AED {second[1]:,.0f})."))
        lines.sort(key=lambda t: -t[0])
        return [s for _, s in lines[:3]]

    bullets = _spotlight()
    bullets_html = "".join(f"<li>{b}</li>" for b in bullets) if bullets else \
        "<li>No standout movers yesterday — operations on track across all branches.</li>"

    # ── Tiny DTD KPI table (companywide DTD vs MTD vs YTD totals) ──
    dtd_total_sales = sum((c.get("dtd") or {}).get("sales", 0) or 0 for c in cats)
    dtd_total_gp    = sum((c.get("dtd") or {}).get("gp", 0) or 0    for c in cats)
    mtd_total_sales = sum((c.get("mtd") or {}).get("sales", 0) or 0 for c in cats)
    mtd_total_gp    = sum((c.get("mtd") or {}).get("gp", 0) or 0    for c in cats)
    ytd_total_sales = sum((c.get("ytd") or {}).get("sales", 0) or 0 for c in cats)
    ytd_total_gp    = sum((c.get("ytd") or {}).get("gp", 0) or 0    for c in cats)

    kpi_table = f"""
    <table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:13px;width:100%;max-width:580px">
      <thead>
        <tr style="background:#0F172A;color:#fff">
          <th style="padding:8px 10px;text-align:left">Period</th>
          <th style="padding:8px 10px;text-align:right">Sales (AED)</th>
          <th style="padding:8px 10px;text-align:right">Gross Profit (AED)</th>
        </tr>
      </thead>
      <tbody>
        <tr style="background:#F9FAFB">
          <td style="padding:7px 10px"><b>Yesterday</b> · {date_str}</td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{dtd_total_sales:>15,.0f}</td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{dtd_total_gp:>15,.0f}</td>
        </tr>
        <tr>
          <td style="padding:7px 10px"><b>MTD</b></td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{mtd_total_sales:>15,.0f}</td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{mtd_total_gp:>15,.0f}</td>
        </tr>
        <tr style="background:#F9FAFB">
          <td style="padding:7px 10px"><b>YTD</b></td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{ytd_total_sales:>15,.0f}</td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{ytd_total_gp:>15,.0f}</td>
        </tr>
      </tbody>
    </table>
    """

    html = f"""<!doctype html>
<html><body style="font-family:Arial,sans-serif;color:#1F2937;line-height:1.55;padding:20px 0">
  <div style="max-width:620px;margin:0 auto">
    <h2 style="margin:0 0 4px;color:#0F172A">Nishka One · Daily Brief</h2>
    <div style="color:#6B7280;font-size:12px;margin-bottom:18px">{date_str}</div>

    <div style="background:#FFF7ED;border-left:4px solid #F59E0B;padding:12px 14px;margin-bottom:16px;border-radius:0 6px 6px 0">
      <div style="font-weight:700;color:#7C2D12;margin-bottom:4px">⚡ Smart Variance Spotlight</div>
      <ul style="margin:0;padding-left:20px;color:#0F172A">{bullets_html}</ul>
    </div>

    <div style="font-weight:700;color:#1F2937;margin:14px 0 6px">Yesterday vs Month vs Year</div>
    {kpi_table}

    <div style="color:#9CA3AF;font-size:11px;margin-top:22px;border-top:1px solid #E5E7EB;padding-top:10px">
      Auto-generated daily brief · Nishka One ·
      Snapshot generated {_now_uae().strftime("%d/%m/%Y %H:%M")} GST.
    </div>
  </div>
</body></html>"""
    return subject, html


async def _build_morning_brief_whatsapp_text() -> str:
    """Compact plain-text headline of the daily brief for WhatsApp."""
    today = _now_uae().date() - timedelta(days=1)   # 2b — report YESTERDAY
    date_str = today.strftime("%d/%m/%Y")
    from routes.sales_dashboard import _category_periodicity_breakdown
    dd_iso = today.isoformat()
    cats = await _category_periodicity_breakdown(
        year=today.year, month=today.month, date_from=dd_iso, date_to=dd_iso)
    dtd_sales = sum((c.get("dtd") or {}).get("sales", 0) or 0 for c in (cats or []))
    dtd_gp    = sum((c.get("dtd") or {}).get("gp", 0) or 0    for c in (cats or []))
    mtd_sales = sum((c.get("mtd") or {}).get("sales", 0) or 0 for c in (cats or []))
    mtd_gp    = sum((c.get("mtd") or {}).get("gp", 0) or 0    for c in (cats or []))
    # Single line ONLY — WhatsApp drops template-var values containing newlines (see sales_report).
    return (
        f"*Daily Sales Brief* — {date_str} | "
        f"Yesterday ({date_str}): Sales AED {dtd_sales:,.0f} · GP AED {dtd_gp:,.0f} | "
        f"Month-to-date: Sales AED {mtd_sales:,.0f} · GP AED {mtd_gp:,.0f} | "
        f"Full breakdown emailed to leadership — open the Nishka One app for details."
    )


async def fire_morning_brief(force: bool = False) -> dict:
    """Send the brief. Returns a summary. Idempotent per fire-date unless
    `force=True`."""
    fire_date = _now_uae().strftime("%Y-%m-%d")
    if not force and await _already_fired_today(fire_date):
        return {"skipped": True, "reason": "already fired today",
                 "fire_date": fire_date}

    settings = await get_settings()
    scheduler_cfg = await get_scheduler("morning_brief")
    if not (force or scheduler_cfg.get("enabled", True)):
        return {"skipped": True, "reason": "scheduler disabled"}

    channels = scheduler_cfg.get("channels") or {"email": True, "whatsapp": False}
    do_email = bool(channels.get("email", True))
    do_whatsapp = bool(channels.get("whatsapp", False))

    targets = await resolve_targets(scheduler_cfg)
    recipients = targets["emails"]
    if do_email and not recipients:
        default_rcpt = settings.get("default_recipient")
        if default_rcpt:
            recipients = [default_rcpt]
    phones = targets["phones"]

    if not (do_email and recipients) and not (do_whatsapp and phones):
        return {"skipped": True, "reason": "no channels/recipients configured"}

    # 2b — the brief reports YESTERDAY's sales (the data uploaded today). Don't
    # fire until yesterday's sales Excel is imported; skip WITHOUT claiming so the
    # loop auto-sends once the data lands. (force=True bypasses.)
    yref = (_now_uae().date() - timedelta(days=1)).isoformat()
    if not force and await db["sales_invoices"].count_documents({"date": yref}) == 0:
        return {"skipped": True, "reason": f"no sales data for {yref} yet — will auto-retry", "day": yref}

    # Atomic claim — prevents double-send across the 2-min poll window AND across
    # the preview + production pods (shared DB). Only one caller wins; loser skips.
    if not force and not await claim_fire(FIRE_LOG_COLLECTION, "fire_date", fire_date):
        return {"skipped": True, "reason": "already claimed (concurrent fire)", "fire_date": fire_date}

    try:
        subject, html = await _build_morning_brief_html()
    except Exception as e:
        logger.exception(f"[morning-brief] body build failed: {e}")
        await _record_fire(fire_date, recipients, False, str(e))
        return {"sent": 0, "failed": True, "error": str(e)}

    sent = 0
    failures: list = []
    wa_sent = 0
    wa_failures: list = []

    # ── Email ────────────────────────────────────────────────────
    if do_email and recipients:
        smtp = settings.get("smtp") or {}
        username = smtp.get("username") or ""
        password = smtp.get("password") or ""
        if not username or not password:
            msg = "SMTP credentials not configured"
            for r in recipients:
                await log_send(scheduler_key="morning_brief", status="failed",
                                recipient=r, subject="", error=msg)
            failures.append({"recipient": "email", "error": msg})
        else:
            host = smtp.get("host") or "smtp.office365.com"
            port = int(smtp.get("port") or 587)
            from_email = smtp.get("from_email") or username
            from_name = smtp.get("from_name") or "Nishka One"
            use_tls = bool(smtp.get("tls", True))
            for to in recipients:
                msg = MIMEMultipart("alternative")
                msg["From"] = f"{from_name} <{from_email}>"
                msg["To"] = to
                msg["Subject"] = subject
                msg.attach(MIMEText(html, "html"))
                try:
                    with smtplib.SMTP(host, port, timeout=25) as conn:
                        if use_tls:
                            conn.starttls()
                        conn.login(username, password)
                        conn.sendmail(from_email, [to], msg.as_string())
                    await log_send(scheduler_key="morning_brief", status="ok",
                                    recipient=to, subject=subject)
                    sent += 1
                except Exception as e:
                    await log_send(scheduler_key="morning_brief", status="failed",
                                    recipient=to, subject=subject, error=str(e))
                    failures.append({"recipient": to, "error": str(e)})

    # ── WhatsApp (short headline) ────────────────────────────────
    if do_whatsapp and phones:
        try:
            wa_text = await _build_morning_brief_whatsapp_text()
        except Exception as e:
            logger.exception(f"[morning-brief] whatsapp text build failed: {e}")
            wa_text = f"Daily Sales Brief — {_now_uae().strftime('%d/%m/%Y')}. Open the Nishka One app for details."
        from routes.whatsapp_service import send_whatsapp_text
        for ph in phones:
            try:
                res = await send_whatsapp_text(ph, wa_text)
                ok = bool(res.get("success"))
                await log_send(scheduler_key="morning_brief",
                                status="ok" if ok else "failed",
                                recipient=f"WA {ph}", subject=subject,
                                error="" if ok else str(res.get("error")))
                if ok:
                    wa_sent += 1
                else:
                    wa_failures.append({"recipient": ph, "error": res.get("error")})
            except Exception as e:
                await log_send(scheduler_key="morning_brief", status="failed",
                                recipient=f"WA {ph}", subject=subject, error=str(e))
                wa_failures.append({"recipient": ph, "error": str(e)})

    success = (sent > 0 or wa_sent > 0) and not failures and not wa_failures
    await _record_fire(fire_date, recipients + [f"WA {p}" for p in phones], success,
                        "; ".join(f["error"] for f in (failures + wa_failures) if f.get("error")))
    # pt.410 — leaders' pinned Ask Nishka questions ride along with the brief (one WhatsApp each, once per day)
    pinned = {}
    try:
        from routes.ai_search import send_pinned_briefs
        pinned = await send_pinned_briefs(fire_date)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[morning-brief] pinned Ask Nishka briefs failed: {e}")
    return {"sent": sent, "failures": failures,
             "whatsapp_sent": wa_sent, "whatsapp_failures": wa_failures,
             "pinned_briefs": pinned,
             "subject": subject, "fire_date": fire_date, "force": force}


# ── Background loop ──────────────────────────────────────────────
async def _loop():
    logger.info("[morning-brief] scheduler loop started (1-minute polling)")
    while True:
        try:
            settings = await get_settings()
            scheduler_cfg = next(
                (s for s in (settings.get("schedulers") or [])
                  if s.get("key") == "morning_brief"),
                None,
            )
            if scheduler_cfg and scheduler_cfg.get("enabled", True):
                now = _now_uae()
                fire_time = scheduler_cfg.get("fire_time_uae", "13:00")
                try:
                    hh, mm = fire_time.split(":")
                    hh = int(hh)
                    mm = int(mm)
                except Exception:
                    hh, mm = 13, 0
                allowed_days = scheduler_cfg.get("days_of_week") or list(range(7))
                # Day-of-week guard. Python weekday(): Mon=0..Sun=6
                # 2b — fire at OR AFTER fire-time and keep polling until it
                # actually sends (it skips, without claiming, while yesterday's
                # data is missing, then auto-sends once the Excel lands).
                at_or_after = now.hour > hh or (now.hour == hh and now.minute >= mm)
                fired = await _already_fired_today(now.strftime("%Y-%m-%d"))
                if now.weekday() in allowed_days and at_or_after and not fired:
                    await fire_morning_brief(force=False)
        except Exception as e:
            logger.error(f"[morning-brief] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_morning_brief_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("[morning-brief] scheduler task created")


# Expose preview for the portal "View today's draft" button.
@router.get("/preview")
async def preview():
    subject, html = await _build_morning_brief_html()
    return {"subject": subject, "html": html}
