"""v213.116 — Weekly Stock Radar email dispatcher.

A weekly leadership email (defaults to Mondays 09:00 UAE) summarising the
last 7 days of trading vs the prior 7 days, plus the app's stock-velocity
"slow/dead" signal and a branch GP leaderboard.

Sections (all branches combined — user choice 2a):
  1. Headline KPIs — Turnover & GP this week vs prior week (▲/▼ %).
  2. 🐢 Slow / Dead Stock — products that sold in the 90-day window but went
     to ZERO in the last 30 days, ranked by money tied up.
  3. 🔥 Fast Movers — top products by sales value this week.
  4. 🏆 Branch leaderboard — each retail branch's weekly GP, ranked.

All configuration (enabled, fire-time, days, recipients) lives in the
centralized `email_settings` store under scheduler key `weekly_radar`, so
SuperAdmin manages recipients from the portal (user choice 1c) without a
redeploy. GP uses the canonical `SAFE_GP_EXPR` (making+stone formula with
the implausible-GP guard) so it ties to the rest of the app.
"""
import asyncio
import smtplib
import logging
from datetime import datetime, timedelta, timezone, date as _date
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from database import db
from helpers.email_settings import get_settings, get_scheduler, log_send, resolve_targets
from helpers.gp_expr import SAFE_GP_EXPR
from fastapi import APIRouter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/weekly-radar", tags=["Weekly Radar"])

UAE_OFFSET = timedelta(hours=4)
CHECK_INTERVAL_SEC = 60  # poll once per minute
from helpers.fire_claim import claim_fire, already_fired, record_fire_result

FIRE_LOG_COLLECTION = "weekly_radar_fire_log"
SALES_COL = "sales_invoices"
HO_EXCLUDE = ["HO", "HEAD OFFICE", "HEADOFFICE"]

_task = None


def _now_uae() -> datetime:
    return datetime.utcnow() + UAE_OFFSET


def _iso_week(d: datetime) -> str:
    iso = d.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


async def _already_fired_this_week(week_key: str) -> bool:
    return await already_fired(FIRE_LOG_COLLECTION, "week_key", week_key)


async def _record_fire(week_key: str, recipients: list, success: bool, error: str = ""):
    await record_fire_result(FIRE_LOG_COLLECTION, "week_key", week_key, recipients, success, error)


# ── Data helpers ─────────────────────────────────────────────────
async def _latest_data_date() -> str | None:
    doc = await db[SALES_COL].find_one(
        {"date": {"$ne": None}}, {"_id": 0, "date": 1}, sort=[("date", -1)]
    )
    return (doc or {}).get("date")


async def _window_kpis(date_from: str, date_to: str) -> dict:
    pipeline = [
        {"$match": {"date": {"$gte": date_from, "$lte": date_to},
                     "branch": {"$nin": HO_EXCLUDE}}},
        {"$group": {
            "_id": None,
            "turnover": {"$sum": {"$ifNull": ["$net_amount", 0]}},
            "gp": {"$sum": SAFE_GP_EXPR},
            "invoices": {"$addToSet": "$invoice_no"},
        }},
        {"$project": {"turnover": 1, "gp": 1, "bills": {"$size": "$invoices"}}},
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(1)
    if rows:
        r = rows[0]
        return {"turnover": r.get("turnover", 0) or 0,
                "gp": r.get("gp", 0) or 0,
                "bills": r.get("bills", 0) or 0}
    return {"turnover": 0, "gp": 0, "bills": 0}


async def _branch_leaderboard(date_from: str, date_to: str) -> list:
    pipeline = [
        {"$match": {"date": {"$gte": date_from, "$lte": date_to},
                     "branch": {"$nin": HO_EXCLUDE}}},
        {"$group": {
            "_id": "$branch",
            "turnover": {"$sum": {"$ifNull": ["$net_amount", 0]}},
            "gp": {"$sum": SAFE_GP_EXPR},
        }},
        {"$sort": {"gp": -1}},
    ]
    out = []
    async for r in db[SALES_COL].aggregate(pipeline):
        out.append({"branch": r.get("_id") or "—",
                    "turnover": r.get("turnover", 0) or 0,
                    "gp": r.get("gp", 0) or 0})
    return out


async def _fast_movers(date_from: str, date_to: str, limit: int = 10) -> list:
    pipeline = [
        {"$match": {"date": {"$gte": date_from, "$lte": date_to},
                     "branch": {"$nin": HO_EXCLUDE}, "is_return": {"$ne": True}}},
        {"$group": {
            "_id": {"$ifNull": ["$product", "$article_type"]},
            "amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
            "pcs": {"$sum": {"$ifNull": ["$pcs", 0]}},
        }},
        {"$sort": {"amount": -1}},
        {"$limit": limit},
    ]
    out = []
    async for r in db[SALES_COL].aggregate(pipeline):
        out.append({"product": r.get("_id") or "—",
                    "amount": r.get("amount", 0) or 0,
                    "pcs": int(r.get("pcs", 0) or 0)})
    return out


async def _stalled_stock(latest: str, limit: int = 10) -> list:
    """Products that sold in the trailing 90 days but went to ZERO pieces in
    the last 30 days — ranked by the money that's now sitting still."""
    latest_d = datetime.strptime(latest, "%Y-%m-%d").date()
    d90_from = (latest_d - timedelta(days=89)).isoformat()
    recent_cut = (latest_d - timedelta(days=29)).isoformat()
    pipeline = [
        {"$match": {"date": {"$gte": d90_from, "$lte": latest},
                     "branch": {"$nin": HO_EXCLUDE}, "is_return": {"$ne": True}}},
        {"$group": {
            "_id": {"product": {"$ifNull": ["$product", "$article_type"]},
                     "supplier": {"$ifNull": ["$supplier_name", "—"]}},
            "pcs90": {"$sum": {"$ifNull": ["$pcs", 0]}},
            "amt90": {"$sum": {"$ifNull": ["$net_amount", 0]}},
            "pcs30": {"$sum": {"$cond": [{"$gte": ["$date", recent_cut]},
                                          {"$ifNull": ["$pcs", 0]}, 0]}},
        }},
        {"$match": {"pcs30": {"$lte": 0}, "pcs90": {"$gte": 3}}},
        {"$sort": {"amt90": -1}},
        {"$limit": limit},
    ]
    out = []
    async for r in db[SALES_COL].aggregate(pipeline):
        gid = r.get("_id") or {}
        out.append({"product": gid.get("product") or "—",
                    "supplier": gid.get("supplier") or "—",
                    "pcs90": int(r.get("pcs90", 0) or 0),
                    "amount": r.get("amt90", 0) or 0})
    return out


# ── HTML builder ─────────────────────────────────────────────────
def _delta_badge(cur: float, prev: float) -> str:
    if prev <= 0:
        return '<span style="color:#6B7280">—</span>'
    pct = (cur - prev) / prev * 100
    if pct >= 0.05:
        return f'<span style="color:#16A34A;font-weight:700">▲ {pct:,.0f}%</span>'
    if pct <= -0.05:
        return f'<span style="color:#DC2626;font-weight:700">▼ {abs(pct):,.0f}%</span>'
    return '<span style="color:#6B7280">≈ 0%</span>'


async def _build_weekly_radar_html() -> tuple[str, str]:
    latest = await _latest_data_date()
    if not latest:
        subject = "[Nishka] Weekly Stock Radar — no sales data"
        return subject, "<p>No sales data is available yet.</p>"

    latest_d = datetime.strptime(latest, "%Y-%m-%d").date()
    tw_from = (latest_d - timedelta(days=6)).isoformat()      # this week (7d)
    tw_to = latest
    pw_from = (latest_d - timedelta(days=13)).isoformat()     # prior week (7d)
    pw_to = (latest_d - timedelta(days=7)).isoformat()

    this_kpi, prior_kpi, leaderboard, movers, stalled = await asyncio.gather(
        _window_kpis(tw_from, tw_to),
        _window_kpis(pw_from, pw_to),
        _branch_leaderboard(tw_from, tw_to),
        _fast_movers(tw_from, tw_to, limit=10),
        _stalled_stock(latest, limit=10),
    )

    def dfmt(s: str) -> str:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m")

    week_label = f"{dfmt(tw_from)}–{dfmt(tw_to)}/{latest_d.year}"
    subject = f"[Nishka] Weekly Stock Radar · {week_label}"

    # 1) KPI table
    kpi_table = f"""
    <table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:13px;width:100%;max-width:580px">
      <thead><tr style="background:#0F172A;color:#fff">
        <th style="padding:8px 10px;text-align:left">Metric</th>
        <th style="padding:8px 10px;text-align:right">This Week</th>
        <th style="padding:8px 10px;text-align:right">Prior Week</th>
        <th style="padding:8px 10px;text-align:right">Change</th>
      </tr></thead>
      <tbody>
        <tr style="background:#F9FAFB">
          <td style="padding:7px 10px"><b>Turnover (AED)</b></td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{this_kpi['turnover']:,.0f}</td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace;color:#6B7280">{prior_kpi['turnover']:,.0f}</td>
          <td style="padding:7px 10px;text-align:right">{_delta_badge(this_kpi['turnover'], prior_kpi['turnover'])}</td>
        </tr>
        <tr>
          <td style="padding:7px 10px"><b>Gross Profit (AED)</b></td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{this_kpi['gp']:,.0f}</td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace;color:#6B7280">{prior_kpi['gp']:,.0f}</td>
          <td style="padding:7px 10px;text-align:right">{_delta_badge(this_kpi['gp'], prior_kpi['gp'])}</td>
        </tr>
        <tr style="background:#F9FAFB">
          <td style="padding:7px 10px"><b>Bills</b></td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace">{this_kpi['bills']:,.0f}</td>
          <td style="padding:7px 10px;text-align:right;font-family:monospace;color:#6B7280">{prior_kpi['bills']:,.0f}</td>
          <td style="padding:7px 10px;text-align:right">{_delta_badge(this_kpi['bills'], prior_kpi['bills'])}</td>
        </tr>
      </tbody>
    </table>"""

    # 2) Slow / Dead stock
    if stalled:
        rows = "".join(
            f"""<tr style="background:{'#FFF7ED' if i % 2 else '#fff'}">
              <td style="padding:6px 10px">{s['product']}</td>
              <td style="padding:6px 10px;color:#6B7280;font-size:11px">{s['supplier']}</td>
              <td style="padding:6px 10px;text-align:right;font-family:monospace">{s['pcs90']:,}</td>
              <td style="padding:6px 10px;text-align:right;font-family:monospace">{s['amount']:,.0f}</td>
            </tr>""" for i, s in enumerate(stalled))
        stalled_html = f"""
        <table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:12px;width:100%;max-width:580px">
          <thead><tr style="background:#7C2D12;color:#fff">
            <th style="padding:7px 10px;text-align:left">Product</th>
            <th style="padding:7px 10px;text-align:left">Supplier</th>
            <th style="padding:7px 10px;text-align:right">Pcs (90d)</th>
            <th style="padding:7px 10px;text-align:right">AED (90d)</th>
          </tr></thead><tbody>{rows}</tbody>
        </table>
        <div style="color:#9CA3AF;font-size:11px;margin-top:4px">Sold in the last 90 days but ZERO pieces in the last 30 — money sitting still.</div>"""
    else:
        stalled_html = '<div style="color:#6B7280;font-size:12px">No stalled stock detected — everything that sold in the last 90 days is still moving. 👍</div>'

    # 3) Fast movers
    if movers:
        rows = "".join(
            f"""<tr style="background:{'#F0FDF4' if i % 2 else '#fff'}">
              <td style="padding:6px 10px">{m['product']}</td>
              <td style="padding:6px 10px;text-align:right;font-family:monospace">{m['pcs']:,}</td>
              <td style="padding:6px 10px;text-align:right;font-family:monospace">{m['amount']:,.0f}</td>
            </tr>""" for i, m in enumerate(movers))
        movers_html = f"""
        <table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:12px;width:100%;max-width:580px">
          <thead><tr style="background:#166534;color:#fff">
            <th style="padding:7px 10px;text-align:left">Product</th>
            <th style="padding:7px 10px;text-align:right">Pcs</th>
            <th style="padding:7px 10px;text-align:right">Sales (AED)</th>
          </tr></thead><tbody>{rows}</tbody>
        </table>"""
    else:
        movers_html = '<div style="color:#6B7280;font-size:12px">No sales recorded this week.</div>'

    # 4) Branch leaderboard
    if leaderboard:
        rows = "".join(
            f"""<tr style="background:{'#F9FAFB' if i % 2 else '#fff'}">
              <td style="padding:6px 10px"><b>#{i + 1}</b> {b['branch']}</td>
              <td style="padding:6px 10px;text-align:right;font-family:monospace">{b['turnover']:,.0f}</td>
              <td style="padding:6px 10px;text-align:right;font-family:monospace;font-weight:700">{b['gp']:,.0f}</td>
            </tr>""" for i, b in enumerate(leaderboard))
        leaderboard_html = f"""
        <table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:12px;width:100%;max-width:580px">
          <thead><tr style="background:#1E3A8A;color:#fff">
            <th style="padding:7px 10px;text-align:left">Branch</th>
            <th style="padding:7px 10px;text-align:right">Turnover (AED)</th>
            <th style="padding:7px 10px;text-align:right">GP (AED)</th>
          </tr></thead><tbody>{rows}</tbody>
        </table>"""
    else:
        leaderboard_html = '<div style="color:#6B7280;font-size:12px">No branch sales this week.</div>'

    def section(title: str, body: str) -> str:
        return (f'<div style="font-weight:700;color:#1F2937;margin:20px 0 8px;'
                f'font-size:15px">{title}</div>{body}')

    # pt.270 — Daily Sales read scorecard (who opened the WhatsApp report, how fast)
    try:
        from routes.sales_report_scheduler import read_scorecard, read_scorecard_html
        scorecard_html = read_scorecard_html(await read_scorecard(7))
    except Exception as _e:
        logger.warning(f"[weekly-radar] read scorecard skipped: {_e}")
        scorecard_html = '<div style="color:#6B7280;font-size:12px">Read scorecard unavailable this week.</div>'

    html = f"""<!doctype html>
<html><body style="font-family:Arial,sans-serif;color:#1F2937;line-height:1.55;padding:20px 0">
  <div style="max-width:640px;margin:0 auto">
    <h2 style="margin:0 0 4px;color:#0F172A">Nishka One · Weekly Stock Radar</h2>
    <div style="color:#6B7280;font-size:12px;margin-bottom:6px">Week {week_label} · all retail branches</div>
    {section("📊 Headline — This Week vs Prior Week", kpi_table)}
    {section("🐢 Slow / Dead Stock", stalled_html)}
    {section("🔥 Fast Movers (this week)", movers_html)}
    {section("🏆 Branch Leaderboard (this week, by GP)", leaderboard_html)}
    {section("👀 Daily Sales Read Scorecard (last 7 days)", scorecard_html)}
    <div style="color:#9CA3AF;font-size:11px;margin-top:24px;border-top:1px solid #E5E7EB;padding-top:10px">
      Auto-generated weekly radar · Nishka One · Data through {latest_d.strftime("%d/%m/%Y")} ·
      Generated {_now_uae().strftime("%d/%m/%Y %H:%M")} GST.
    </div>
  </div>
</body></html>"""
    return subject, html


async def _build_weekly_radar_whatsapp_text() -> str:
    """Compact plain-text headline of the weekly radar for WhatsApp."""
    latest = await _latest_data_date()
    if not latest:
        return "Weekly Stock Radar — no sales data yet."
    latest_d = datetime.strptime(latest, "%Y-%m-%d").date()
    tw_from = (latest_d - timedelta(days=6)).isoformat()
    tw_to = latest
    pw_from = (latest_d - timedelta(days=13)).isoformat()
    pw_to = (latest_d - timedelta(days=7)).isoformat()
    this_kpi, prior_kpi, leaderboard = await asyncio.gather(
        _window_kpis(tw_from, tw_to),
        _window_kpis(pw_from, pw_to),
        _branch_leaderboard(tw_from, tw_to),
    )

    def pct(cur, prev):
        if prev <= 0:
            return ""
        p = (cur - prev) / prev * 100
        return f" ({'▲' if p >= 0 else '▼'}{abs(p):,.0f}%)"

    def dfmt(s):
        return datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m")

    lead = " · ".join(
        f"{i + 1}. {b['branch']}: AED {b['gp']:,.0f}"
        for i, b in enumerate(leaderboard[:4])
    ) or "—"
    # Single line ONLY — WhatsApp drops template-var values containing newlines (see sales_report).
    return (
        f"*Weekly Stock Radar* — {dfmt(tw_from)}–{dfmt(tw_to)} | "
        f"This week vs prior: Turnover AED {this_kpi['turnover']:,.0f}{pct(this_kpi['turnover'], prior_kpi['turnover'])} · "
        f"GP AED {this_kpi['gp']:,.0f}{pct(this_kpi['gp'], prior_kpi['gp'])} · "
        f"Bills {this_kpi['bills']:,.0f} | "
        f"Branch GP leaderboard: {lead} | "
        f"Full radar (slow stock + fast movers) emailed — open the Nishka One app."
    )


# ── Fire + loop ──────────────────────────────────────────────────
async def fire_weekly_radar(force: bool = False) -> dict:
    """Send the weekly radar. Idempotent per ISO-week unless force=True."""
    week_key = _iso_week(_now_uae())
    if not force and await _already_fired_this_week(week_key):
        return {"skipped": True, "reason": "already fired this week", "week_key": week_key}

    settings = await get_settings()
    scheduler_cfg = await get_scheduler("weekly_radar")
    if not (force or scheduler_cfg.get("enabled", False)):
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

    # Atomic claim — prevents double-send across the 2-min poll window AND across
    # the preview + production pods (shared DB). Only one caller wins; loser skips.
    if not force and not await claim_fire(FIRE_LOG_COLLECTION, "week_key", week_key):
        return {"skipped": True, "reason": "already claimed (concurrent fire)", "week_key": week_key}

    try:
        subject, html = await _build_weekly_radar_html()
    except Exception as e:
        logger.exception(f"[weekly-radar] body build failed: {e}")
        await _record_fire(week_key, recipients, False, str(e))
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
                await log_send(scheduler_key="weekly_radar", status="failed",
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
                    await log_send(scheduler_key="weekly_radar", status="ok",
                                    recipient=to, subject=subject)
                    sent += 1
                except Exception as e:
                    await log_send(scheduler_key="weekly_radar", status="failed",
                                    recipient=to, subject=subject, error=str(e))
                    failures.append({"recipient": to, "error": str(e)})

    # ── WhatsApp (short headline) ────────────────────────────────
    if do_whatsapp and phones:
        try:
            wa_text = await _build_weekly_radar_whatsapp_text()
        except Exception as e:
            logger.exception(f"[weekly-radar] whatsapp text build failed: {e}")
            wa_text = "Weekly Stock Radar is ready — open the Nishka One app for details."
        from routes.whatsapp_service import send_whatsapp_text
        for ph in phones:
            try:
                res = await send_whatsapp_text(ph, wa_text)
                ok = bool(res.get("success"))
                await log_send(scheduler_key="weekly_radar",
                                status="ok" if ok else "failed",
                                recipient=f"WA {ph}", subject=subject,
                                error="" if ok else str(res.get("error")))
                if ok:
                    wa_sent += 1
                else:
                    wa_failures.append({"recipient": ph, "error": res.get("error")})
            except Exception as e:
                await log_send(scheduler_key="weekly_radar", status="failed",
                                recipient=f"WA {ph}", subject=subject, error=str(e))
                wa_failures.append({"recipient": ph, "error": str(e)})

    success = (sent > 0 or wa_sent > 0) and not failures and not wa_failures
    await _record_fire(week_key, recipients + [f"WA {p}" for p in phones], success,
                        "; ".join(f["error"] for f in (failures + wa_failures) if f.get("error")))
    return {"sent": sent, "failures": failures,
             "whatsapp_sent": wa_sent, "whatsapp_failures": wa_failures,
             "subject": subject, "week_key": week_key, "force": force}


async def _loop():
    logger.info("[weekly-radar] scheduler loop started (1-minute polling)")
    while True:
        try:
            settings = await get_settings()
            scheduler_cfg = next(
                (s for s in (settings.get("schedulers") or [])
                  if s.get("key") == "weekly_radar"),
                None,
            )
            if scheduler_cfg and scheduler_cfg.get("enabled", False):
                now = _now_uae()
                fire_time = scheduler_cfg.get("fire_time_uae", "09:00")
                try:
                    hh, mm = map(int, fire_time.split(":"))
                except Exception:
                    hh, mm = 9, 0
                allowed_days = scheduler_cfg.get("days_of_week") or [0]
                if (now.weekday() in allowed_days
                        and now.hour == hh
                        and mm <= now.minute < mm + 2):
                    await fire_weekly_radar(force=False)
        except Exception as e:
            logger.error(f"[weekly-radar] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_weekly_radar_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("[weekly-radar] scheduler task created")


@router.get("/preview")
async def preview():
    subject, html = await _build_weekly_radar_html()
    return {"subject": subject, "html": html}
