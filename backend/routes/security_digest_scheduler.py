"""Weekly Security Digest — Monday morning email to admins/HR.

Covers the previous 7 days: blocked impersonation attempts (+ top offenders),
new-device sign-ins, force sign-outs / session revokes, security auto-locks
and screenshot attempts. Follows the shared scheduler framework (Email
Settings → schedulers, `weekly_security_digest`), fire-claim idempotency per
ISO week, SAFETY_MODE suppression via routes.email_service.send_email.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from database import db
from helpers.email_settings import get_settings, get_scheduler, log_send, resolve_targets
from helpers.fire_claim import claim_fire, already_fired, record_fire_result
from helpers.session_auth import current_actor, actor_rank

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/security-digest", tags=["Weekly Security Digest"])

CHECK_INTERVAL_SEC = 60
FIRE_LOG_COLLECTION = "security_digest_fire_log"
SCHED_KEY = "weekly_security_digest"
UAE = timezone(timedelta(hours=4))
_task = None


def _now_uae() -> datetime:
    return datetime.now(UAE)


def _week_key(d: datetime) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def _fmt(iso) -> str:
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(UAE).strftime("%d/%m %H:%M")
    except Exception:
        return "—"


def _esc(v) -> str:
    return str(v if v is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def collect_stats(days: int = 7) -> dict:
    now = datetime.now(timezone.utc)
    return await collect_stats_range(now - timedelta(days=days), now, days)


async def collect_stats_range(since: datetime, now: datetime, days: int) -> dict:
    since_iso = since.isoformat()
    now_iso = now.isoformat()

    blocked = await db.security_events.find({"type": "identity_mismatch", "at": {"$gte": since_iso, "$lt": now_iso}}, {"_id": 0}).sort("at", -1).to_list(5000)
    offenders: dict = {}
    for r in blocked:
        k = r.get("employee_id") or "?"
        o = offenders.setdefault(k, {"employee_id": k, "name": r.get("name") or "", "role": r.get("role") or "", "count": 0, "claimed": set()})
        o["count"] += 1
        if r.get("claimed_value"):
            o["claimed"].add(r["claimed_value"])
    top = sorted(offenders.values(), key=lambda o: -o["count"])[:8]
    for o in top:
        o["claimed"] = ", ".join(sorted(o["claimed"]))[:80]

    new_devices = await db.sessions.find({"new_device": True, "created_at": {"$gte": since, "$lt": now}}, {"_id": 0, "user_agent": 0}).sort("created_at", -1).to_list(500)
    names = {}
    ids = {d["employee_id"] for d in new_devices}
    if ids:
        async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1}):
            names[u["employee_id"]] = u.get("name", "")
    for d in new_devices:
        d["name"] = names.get(d["employee_id"], "")
        d["created_at"] = d["created_at"].isoformat() if isinstance(d.get("created_at"), datetime) else d.get("created_at")

    force = await db.audit_log.find({"action": {"$in": ["sessions_force_signout", "session_revoked", "sessions_revoked"]}, "timestamp": {"$gte": since, "$lt": now}},
                                    {"_id": 0, "employee_id": 1, "action": 1, "details": 1, "timestamp": 1}).sort("timestamp", -1).to_list(500)
    for f in force:
        f["timestamp"] = f["timestamp"].isoformat() if isinstance(f.get("timestamp"), datetime) else f.get("timestamp")

    locks = await db.security_events.find({"type": "auto_lock", "at": {"$gte": since_iso, "$lt": now_iso}}, {"_id": 0}).sort("at", -1).to_list(200)
    geo_flags = await db.security_events.find({"type": "geo_login", "at": {"$gte": since_iso, "$lt": now_iso}}, {"_id": 0}).sort("at", -1).to_list(500)
    screenshots = await db.security_events.count_documents({"type": "screenshot_attempt", "at": {"$gte": since_iso, "$lt": now_iso}})
    logins = await db.sessions.count_documents({"created_at": {"$gte": since, "$lt": now}})
    # daily series (UAE dates) for the monthly trend chart
    daily: dict = {}
    def _bump(iso, key):
        try:
            d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            day = d.astimezone(UAE).strftime("%d/%m")
            daily.setdefault(day, {"blocked": 0, "devices": 0, "geo": 0, "locks": 0})[key] += 1
        except Exception:
            pass
    for r in blocked: _bump(r.get("at"), "blocked")
    for d in new_devices: _bump(d.get("created_at"), "devices")
    for g in geo_flags: _bump(g.get("at"), "geo")
    for l in locks: _bump(l.get("at"), "locks")
    cur = since.astimezone(UAE).replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.astimezone(UAE)
    series = []
    while cur <= end and len(series) < 62:
        k = cur.strftime("%d/%m")
        series.append({"day": k, **daily.get(k, {"blocked": 0, "devices": 0, "geo": 0, "locks": 0})})
        cur += timedelta(days=1)

    return {
        "days": days, "from": since.astimezone(UAE).strftime("%d/%m/%Y"), "to": now.astimezone(UAE).strftime("%d/%m/%Y"),
        "blocked_total": len(blocked), "blocked_people": len(offenders), "top_offenders": top,
        "new_devices": new_devices, "new_devices_total": len(new_devices),
        "force_signouts": force, "force_total": len([f for f in force if f["action"] == "sessions_force_signout"]),
        "revokes_total": len(force), "auto_locks": locks, "auto_locks_total": len(locks),
        "geo_flags": geo_flags, "geo_flags_total": len(geo_flags),
        "outside_uae_total": len([g for g in geo_flags if "outside_uae" in (g.get("geo_flags") or [])]),
        "screenshot_attempts": screenshots, "logins_total": logins, "daily": series,
    }


def _tile(label: str, value, color: str) -> str:
    return (f'<td style="padding:6px"><div style="background:#fff;border:1px solid #E5E7EB;border-top:4px solid {color};border-radius:10px;padding:12px 14px">'
            f'<div style="font-size:11px;color:#6B7280;text-transform:uppercase;letter-spacing:.4px">{label}</div>'
            f'<div style="font-size:26px;font-weight:800;color:#0F172A;margin-top:2px">{value}</div></div></td>')


def build_html(st: dict) -> tuple:
    subject = (f"[Nishka One Security] Weekly digest {st['from']}–{st['to']}: "
               f"{st['blocked_total']} blocked · {st['new_devices_total']} new devices · {st['force_total']} force sign-outs"
               + (f" · {st['auto_locks_total']} auto-locks" if st['auto_locks_total'] else "")
               + (f" · {st['geo_flags_total']} location flags" if st.get('geo_flags_total') else ""))
    tiles = ("<table style='border-collapse:separate;width:100%'><tr>"
             + _tile("Blocked attempts", st["blocked_total"], "#EF4444")
             + _tile("People involved", st["blocked_people"], "#F97316")
             + _tile("New devices", st["new_devices_total"], "#0EA5E9")
             + _tile("Location flags", st.get("geo_flags_total", 0), "#0D9488")
             + _tile("Force sign-outs", st["force_total"], "#8B5CF6")
             + _tile("Auto-locks", st["auto_locks_total"], "#B91C1C")
             + "</tr></table>")

    def table(headers, rows_html, empty):
        if not rows_html:
            return f"<div style='color:#6B7280;font-size:13px;padding:10px 0'>{empty}</div>"
        th = "".join(f'<th style="padding:8px 10px;text-align:left">{h}</th>' for h in headers)
        return (f'<table style="border-collapse:collapse;font-size:12px;width:100%"><thead><tr style="background:#0F172A;color:#fff">{th}</tr></thead>'
                f'<tbody>{rows_html}</tbody></table>')

    off_rows = "".join(
        f'<tr style="background:{"#fff" if i % 2 else "#F9FAFB"}"><td style="padding:6px 10px"><b>{_esc(o["name"] or "Unknown")}</b> <span style="color:#9CA3AF">{_esc(o["employee_id"])}{" · " + _esc(o["role"]) if o["role"] else ""}</span></td>'
        f'<td style="padding:6px 10px;text-align:center"><span style="background:#FEE2E2;color:#B91C1C;border-radius:10px;padding:2px 10px;font-weight:800">{o["count"]}</span></td>'
        f'<td style="padding:6px 10px;color:#475569">{_esc(o["claimed"]) or "—"}</td></tr>'
        for i, o in enumerate(st["top_offenders"]))
    dev_rows = "".join(
        f'<tr style="background:{"#fff" if i % 2 else "#F9FAFB"}"><td style="padding:6px 10px">{_fmt(d.get("created_at"))}</td>'
        f'<td style="padding:6px 10px"><b>{_esc(d.get("name") or "")}</b> <span style="color:#9CA3AF">{_esc(d.get("employee_id"))}</span></td>'
        f'<td style="padding:6px 10px">{_esc(d.get("device_label") or "—")}</td><td style="padding:6px 10px;color:#6B7280">{_esc(d.get("ip") or "—")}</td></tr>'
        for i, d in enumerate(st["new_devices"][:25]))
    force_rows = "".join(
        f'<tr style="background:{"#fff" if i % 2 else "#F9FAFB"}"><td style="padding:6px 10px">{_fmt(f.get("timestamp"))}</td>'
        f'<td style="padding:6px 10px">{_esc(f.get("employee_id"))}</td><td style="padding:6px 10px;color:#475569">{_esc(f.get("details") or f.get("action"))}</td></tr>'
        for i, f in enumerate(st["force_signouts"][:25]))
    def _place(g):
        g = g or {}
        return ", ".join([x for x in (g.get("city"), g.get("country")) if x and x not in ("Unknown", "Local")]) or "unknown place"
    geo_rows = "".join(
        f'<tr style="background:{"#fff" if i % 2 else "#F9FAFB"}"><td style="padding:6px 10px">{_fmt(g.get("at"))}</td>'
        f'<td style="padding:6px 10px"><b>{_esc(g.get("name") or "")}</b> <span style="color:#9CA3AF">{_esc(g.get("employee_id"))}</span></td>'
        f'<td style="padding:6px 10px"><span style="background:{"#FEE2E2;color:#B91C1C" if "outside_uae" in (g.get("geo_flags") or []) else "#E0F2FE;color:#075985"};border-radius:10px;padding:2px 8px;font-weight:700">{"Outside UAE" if "outside_uae" in (g.get("geo_flags") or []) else "New city"}</span></td>'
        f'<td style="padding:6px 10px">{_esc(_place(g.get("geo")))}</td><td style="padding:6px 10px;color:#6B7280">{_esc(g.get("device_label") or "—")} · {_esc(g.get("ip") or "—")}</td></tr>'
        for i, g in enumerate(st.get("geo_flags", [])[:25]))
    lock_rows = "".join(
        f'<tr style="background:{"#fff" if i % 2 else "#F9FAFB"}"><td style="padding:6px 10px">{_fmt(l.get("at"))}</td>'
        f'<td style="padding:6px 10px"><b>{_esc(l.get("name") or "")}</b> <span style="color:#9CA3AF">{_esc(l.get("employee_id"))}</span></td>'
        f'<td style="padding:6px 10px">{l.get("attempts")} attempts · locked until {_fmt(l.get("locked_until"))}</td></tr>'
        for i, l in enumerate(st["auto_locks"][:25]))

    html = f"""<!doctype html><html><body style="font-family:Arial,sans-serif;color:#1F2937;background:#F3F4F6;padding:20px 0">
  <div style="max-width:720px;margin:0 auto;background:#fff;border-radius:14px;padding:24px;border:1px solid #E5E7EB">
    <h2 style="margin:0 0 4px;color:#0F172A">🛡️ Nishka One · Weekly Security Digest</h2>
    <div style="color:#6B7280;font-size:12px;margin-bottom:14px">{st['from']} – {st['to']} (GST) · {st['logins_total']} sign-ins · {st['screenshot_attempts']} screenshot attempts logged</div>
    {tiles}
    <h3 style="margin:22px 0 8px;color:#B91C1C">Blocked impersonation attempts — top people</h3>
    {table(["Who", "Blocked", "Tried to act as"], off_rows, "✅ Nobody tried to act as another user this week.")}
    <h3 style="margin:22px 0 8px;color:#0369A1">New-device sign-ins</h3>
    {table(["When", "Who", "Device", "IP"], dev_rows, "No sign-ins from previously unseen devices.")}
    <h3 style="margin:22px 0 8px;color:#0F766E">Location flags — outside UAE / new city</h3>
    {table(["When", "Who", "Flag", "Where", "Device · IP"], geo_rows, "All sign-ins came from known locations inside the UAE.")}
    <h3 style="margin:22px 0 8px;color:#6D28D9">Force sign-outs &amp; session revokes</h3>
    {table(["When", "By", "What"], force_rows, "No sessions were force-signed-out.")}
    <h3 style="margin:22px 0 8px;color:#B91C1C">Security auto-locks</h3>
    {table(["When", "Who", "Detail"], lock_rows, "No accounts were auto-locked.")}
    <div style="color:#9CA3AF;font-size:11px;margin-top:22px;border-top:1px solid #E5E7EB;padding-top:10px">
      Auto-generated every Monday by Nishka One · Full detail: Admin Portal → Security Log → Blocked Attempts · Employee Management → Sessions.
    </div>
  </div>
</body></html>"""
    return subject, html


async def _recipients(cfg: dict) -> list:
    from routes.security import _security_alert_emails
    emails = set(e.lower() for e in await _security_alert_emails())
    try:
        emails |= set(e.lower() for e in (await resolve_targets(cfg))["emails"])
    except Exception as e:
        logger.warning(f"[security-digest] resolve_targets failed: {e}")
    return sorted(emails)


async def fire_security_digest(force: bool = False) -> dict:
    week_key = _week_key(_now_uae())
    if not force and await already_fired(FIRE_LOG_COLLECTION, "week_key", week_key):
        return {"skipped": True, "reason": "already fired this week", "week_key": week_key}
    cfg = await get_scheduler(SCHED_KEY)
    if not (force or cfg.get("enabled", False)):
        return {"skipped": True, "reason": "scheduler disabled"}
    recipients = await _recipients(cfg)
    if not recipients:
        settings = await get_settings()
        if settings.get("default_recipient"):
            recipients = [settings["default_recipient"]]
    if not recipients:
        return {"skipped": True, "reason": "no recipients configured"}
    if not force and not await claim_fire(FIRE_LOG_COLLECTION, "week_key", week_key):
        return {"skipped": True, "reason": "already claimed (concurrent fire)", "week_key": week_key}

    stats = await collect_stats(7)
    subject, html = build_html(stats)
    from routes.email_service import send_email
    res = await send_email(recipients, subject, html)
    status = "ok" if res.get("success") else ("suppressed" if res.get("suppressed") else "failed")
    for to in recipients:
        await log_send(scheduler_key=SCHED_KEY, status=status, recipient=to, subject=subject, error="" if res.get("success") else str(res.get("error") or res.get("reason") or ""))
    await record_fire_result(FIRE_LOG_COLLECTION, "week_key", week_key, recipients, bool(res.get("success")), str(res.get("error") or res.get("reason") or ""))
    return {"sent": len(recipients) if res.get("success") else 0, "status": status, "suppressed": bool(res.get("suppressed")),
            "error": res.get("error"), "recipients": recipients, "subject": subject, "week_key": week_key, "force": force,
            "stats": {k: v for k, v in stats.items() if not isinstance(v, list)}}


async def _loop():
    logger.info("[security-digest] scheduler loop started (1-minute polling)")
    while True:
        try:
            cfg = await get_scheduler(SCHED_KEY)
            if cfg and cfg.get("enabled", False):
                now = _now_uae()
                try:
                    hh, mm = map(int, (cfg.get("fire_time_uae") or "09:00").split(":"))
                except Exception:
                    hh, mm = 9, 0
                allowed_days = cfg.get("days_of_week") or [0]
                if now.weekday() in allowed_days and now.hour == hh and mm <= now.minute < mm + 2:
                    await fire_security_digest(force=False)
        except Exception as e:
            logger.error(f"[security-digest] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_security_digest_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("[security-digest] scheduler task created")


def _require_security_admin(request: Request) -> dict:
    actor = current_actor(request)
    if actor_rank(actor) < 1000 and (actor.get("role") or "").lower() not in ("hr", "coo", "chairman", "md"):
        raise HTTPException(status_code=403, detail="Only admins / HR can use the security digest")
    return actor


@router.get("/preview")
async def preview(request: Request, days: int = 7):
    _require_security_admin(request)
    stats = await collect_stats(max(1, min(days, 90)))
    subject, html = build_html(stats)
    cfg = await get_scheduler(SCHED_KEY)
    return {"subject": subject, "html": html, "stats": {k: v for k, v in stats.items() if not isinstance(v, list)},
            "recipients": await _recipients(cfg), "schedule": {"enabled": cfg.get("enabled"), "fire_time_uae": cfg.get("fire_time_uae"), "days_of_week": cfg.get("days_of_week")}}


@router.post("/run-now")
async def run_now(request: Request):
    _require_security_admin(request)
    return await fire_security_digest(force=True)


# ═══════════════════════════════════════════════════════════════════════════
# Monthly Security Report (PDF) — Chairman & COO, 1st of the month 09:00 UAE
# ═══════════════════════════════════════════════════════════════════════════
MONTHLY_KEY = "monthly_security_report"
MONTHLY_FIRE_LOG = "security_monthly_fire_log"
_BRAND = "#8B1A3A"


def _month_bounds(month: str) -> tuple:
    """'YYYY-MM' → (since_utc, until_utc, label) covering that UAE calendar month."""
    y, m = [int(x) for x in month.split("-")]
    start = datetime(y, m, 1, tzinfo=UAE)
    end = datetime(y + (m == 12), 1 if m == 12 else m + 1, 1, tzinfo=UAE)
    now = datetime.now(timezone.utc)
    until = min(end.astimezone(timezone.utc), now)
    return start.astimezone(timezone.utc), until, start.strftime("%B %Y")


def _prev_month(now_uae: datetime) -> str:
    first = now_uae.replace(day=1)
    prev = first - timedelta(days=1)
    return prev.strftime("%Y-%m")


def build_monthly_pdf(st: dict, month_label: str) -> bytes:
    import io
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    from reportlab.graphics.shapes import Drawing, String
    from reportlab.graphics.charts.barcharts import VerticalBarChart

    styles = getSampleStyleSheet()
    brand = colors.HexColor(_BRAND)
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=20, textColor=colors.white, leading=24)
    sub = ParagraphStyle("S", parent=styles["Normal"], fontSize=10, textColor=colors.HexColor("#F3E8EC"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12.5, textColor=colors.HexColor("#1A1A2E"), spaceBefore=14, spaceAfter=6, keepWithNext=True)
    body = ParagraphStyle("B", parent=styles["Normal"], fontSize=9, leading=12, textColor=colors.HexColor("#1F2937"))
    small = ParagraphStyle("Sm", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#6B7280"))
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#111827"))
    tile_l = ParagraphStyle("TL", parent=styles["Normal"], fontSize=7.5, textColor=colors.HexColor("#6B7280"), alignment=1)
    tile_v = ParagraphStyle("TV", parent=styles["Normal"], fontSize=17, fontName="Helvetica-Bold", textColor=brand, alignment=1, leading=20)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                            title=f"Nishka One Security Report — {month_label}", author="Nishka One")
    W = A4[0] - 28 * mm
    el = []

    band = Table([[Paragraph("NISHKA ONE · Monthly Security Report", title)], [Paragraph(f"{month_label} · {st['from']} – {st['to']} (GST) · Prepared for the Chairman &amp; COO · Confidential", sub)]], colWidths=[W])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), brand), ("LEFTPADDING", (0, 0), (-1, -1), 14), ("TOPPADDING", (0, 0), (0, 0), 12), ("BOTTOMPADDING", (0, -1), (-1, -1), 12)]))
    el += [band, Spacer(1, 10)]

    tiles = [("Sign-ins", st["logins_total"]), ("Blocked attempts", st["blocked_total"]), ("People blocked", st["blocked_people"]),
             ("New devices", st["new_devices_total"]), ("Location flags", st.get("geo_flags_total", 0)), ("Force sign-outs", st["force_total"]),
             ("Auto-locks", st["auto_locks_total"]), ("Screenshot attempts", st["screenshot_attempts"])]
    tile_rows = [[[Paragraph(str(v), tile_v), Paragraph(l, tile_l)] for l, v in tiles[i:i + 4]] for i in range(0, 8, 4)]
    tt = Table(tile_rows, colWidths=[W / 4] * 4, rowHeights=[46, 46])
    tt.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, brand), ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5D4DA")),
                            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FBF7F8")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    el += [tt, Spacer(1, 8)]

    quiet = not (st["blocked_total"] or st["new_devices_total"] or st.get("geo_flags_total") or st["auto_locks_total"])
    verdict = ("A quiet month: no impersonation attempts, unknown devices, foreign sign-ins or auto-locks were recorded."
               if quiet else
               f"{st['blocked_total']} request(s) were refused because the caller tried to act as someone else ({st['blocked_people']} people involved), "
               f"{st['new_devices_total']} sign-in(s) came from devices never used before, {st.get('geo_flags_total', 0)} from unexpected locations "
               f"({st.get('outside_uae_total', 0)} outside the UAE), and {st['auto_locks_total']} account(s) were auto-locked. Every one of these was blocked or the owner was notified — "
               "nothing here indicates data was exposed.")
    el += [Paragraph("Executive summary", h2), Paragraph(verdict, body)]

    # trend chart
    series = st.get("daily") or []
    if series and not quiet:
        el.append(Paragraph("Daily trend — blocked attempts / new devices / location flags", h2))
        dw = Drawing(W, 150)
        ch = VerticalBarChart()
        ch.x, ch.y, ch.width, ch.height = 30, 22, W - 40, 110
        ch.data = [[d["blocked"] for d in series], [d["devices"] for d in series], [d["geo"] for d in series]]
        ch.categoryAxis.categoryNames = [d["day"] if (i % max(1, len(series) // 15) == 0) else "" for i, d in enumerate(series)]
        ch.categoryAxis.labels.fontSize = 6
        ch.categoryAxis.labels.angle = 0
        ch.valueAxis.labels.fontSize = 6
        ch.valueAxis.valueMin = 0
        ch.groupSpacing = 4
        ch.barSpacing = 0.5
        ch.bars[0].fillColor = colors.HexColor("#DC2626")
        ch.bars[1].fillColor = colors.HexColor("#0284C7")
        ch.bars[2].fillColor = colors.HexColor("#0F766E")
        for i in range(3):
            ch.bars[i].strokeColor = None
        dw.add(ch)
        dw.add(String(30, 140, "■ blocked", fontSize=7, fillColor=colors.HexColor("#DC2626")))
        dw.add(String(80, 140, "■ new devices", fontSize=7, fillColor=colors.HexColor("#0284C7")))
        dw.add(String(150, 140, "■ location flags", fontSize=7, fillColor=colors.HexColor("#0F766E")))
        el.append(dw)

    def tbl(headers, rows, widths):
        data = [[Paragraph(f"<font color='white'><b>{h}</b></font>", cell) for h in headers]] + [[Paragraph(_esc(c), cell) for c in r] for r in rows]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), brand),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9FB")]),
                               ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E5E7EB")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def _place(g):
        g = g or {}
        return ", ".join([x for x in (g.get("city"), g.get("country")) if x and x not in ("Unknown", "Local")]) or "unknown place"

    el.append(Paragraph("Blocked impersonation attempts — by person", h2))
    if st["top_offenders"]:
        el.append(tbl(["Who", "Role", "Blocked", "Tried to act as"], [[f"{o['name'] or 'Unknown'} ({o['employee_id']})", o["role"], str(o["count"]), o["claimed"] or "—"] for o in st["top_offenders"]], [W * 0.38, W * 0.14, W * 0.12, W * 0.36]))
    else:
        el.append(Paragraph("None recorded.", small))

    el.append(Paragraph("New-device sign-ins", h2))
    if st["new_devices"]:
        el.append(tbl(["When", "Who", "Device", "Where / IP"], [[_fmt(d.get("created_at")), f"{d.get('name') or ''} ({d.get('employee_id')})", d.get("device_label") or "—", f"{_place(d.get('geo'))} · {d.get('ip') or ''}"] for d in st["new_devices"][:40]], [W * 0.13, W * 0.32, W * 0.27, W * 0.28]))
    else:
        el.append(Paragraph("No sign-ins from previously unseen devices.", small))

    el.append(Paragraph("Location flags — outside UAE / new city", h2))
    if st.get("geo_flags"):
        el.append(tbl(["When", "Who", "Flag", "Where", "Device"], [[_fmt(g.get("at")), f"{g.get('name') or ''} ({g.get('employee_id')})", "Outside UAE" if "outside_uae" in (g.get("geo_flags") or []) else "New city", _place(g.get("geo")), g.get("device_label") or "—"] for g in st["geo_flags"][:40]], [W * 0.13, W * 0.3, W * 0.13, W * 0.22, W * 0.22]))
    else:
        el.append(Paragraph("All sign-ins came from known locations inside the UAE.", small))

    el.append(Paragraph("Force sign-outs & session revokes", h2))
    if st["force_signouts"]:
        el.append(tbl(["When", "By", "What"], [[_fmt(f.get("timestamp")), f.get("employee_id") or "", f.get("details") or f.get("action") or ""] for f in st["force_signouts"][:40]], [W * 0.14, W * 0.14, W * 0.72]))
    else:
        el.append(Paragraph("No sessions were force-signed-out.", small))

    el.append(Paragraph("Security auto-locks", h2))
    if st["auto_locks"]:
        el.append(tbl(["When", "Who", "Detail"], [[_fmt(l.get("at")), f"{l.get('name') or ''} ({l.get('employee_id')})", f"{l.get('attempts')} blocked attempts · locked until {_fmt(l.get('locked_until'))}"] for l in st["auto_locks"][:40]], [W * 0.14, W * 0.36, W * 0.5]))
    else:
        el.append(Paragraph("No accounts were auto-locked.", small))

    el += [Spacer(1, 12), Paragraph("How to read this: every request to Nishka One carries a signed session; when a request claims another person's identity and the caller does not outrank them it is refused and logged. "
                                    "Owners are nudged on WhatsApp for unknown devices and unexpected locations; repeated impersonation attempts lock the account and alert HR. "
                                    "Live detail: Admin Portal → Security Log.", small)]

    def _footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#9CA3AF"))
        canvas.drawString(14 * mm, 8 * mm, f"Nishka One · Monthly Security Report · {month_label} · Confidential")
        canvas.drawRightString(A4[0] - 14 * mm, 8 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(el, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


async def build_monthly_report(month: str) -> tuple:
    since, until, label = _month_bounds(month)
    st = await collect_stats_range(since, until, max(1, (until - since).days or 1))
    return build_monthly_pdf(st, label), st, label


async def _monthly_recipients(cfg: dict) -> list:
    emails = []
    try:
        emails = list((await resolve_targets(cfg))["emails"])
    except Exception as e:
        logger.warning(f"[security-monthly] resolve_targets failed: {e}")
    if not emails:
        from routes.security import _security_alert_emails
        emails = await _security_alert_emails()
    return sorted(set(e.lower() for e in emails))


async def fire_monthly_report(month: str = None, force: bool = False) -> dict:
    now_uae = _now_uae()
    month = month or _prev_month(now_uae)
    if not force and await already_fired(MONTHLY_FIRE_LOG, "month", month):
        return {"skipped": True, "reason": "already sent for this month", "month": month}
    cfg = await get_scheduler(MONTHLY_KEY)
    if not (force or cfg.get("enabled", False)):
        return {"skipped": True, "reason": "scheduler disabled"}
    recipients = await _monthly_recipients(cfg)
    if not recipients:
        return {"skipped": True, "reason": "no recipients configured", "month": month}
    if not force and not await claim_fire(MONTHLY_FIRE_LOG, "month", month):
        return {"skipped": True, "reason": "already claimed", "month": month}
    pdf, st, label = await build_monthly_report(month)
    subject = f"[Nishka One] Monthly Security Report — {label}"
    html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937'><h2 style='color:{_BRAND};margin:0 0 6px'>Nishka One · Monthly Security Report — {label}</h2>"
            f"<p>Please find the month-end security report attached. Headline: <b>{st['blocked_total']}</b> blocked impersonation attempts ({st['blocked_people']} people), "
            f"<b>{st['new_devices_total']}</b> new-device sign-ins, <b>{st.get('geo_flags_total', 0)}</b> location flags, <b>{st['force_total']}</b> force sign-outs, <b>{st['auto_locks_total']}</b> auto-locks across {st['logins_total']} sign-ins.</p>"
            f"<p style='color:#6B7280;font-size:12px'>Auto-generated by Nishka One on the 1st of each month. Live detail: Admin Portal → Security Log.</p></div>")
    from routes.email_service import send_email_with_attachments
    res = await send_email_with_attachments(recipients, subject, html, [(f"Nishka_Security_Report_{month}.pdf", pdf, "application/pdf")])
    status = "ok" if res.get("success") else ("suppressed" if res.get("suppressed") else "failed")
    for to in recipients:
        await log_send(scheduler_key=MONTHLY_KEY, status=status, recipient=to, subject=subject, error="" if res.get("success") else str(res.get("error") or res.get("reason") or ""))
    await record_fire_result(MONTHLY_FIRE_LOG, "month", month, recipients, bool(res.get("success")), str(res.get("error") or res.get("reason") or ""))
    return {"sent": len(recipients) if res.get("success") else 0, "status": status, "suppressed": bool(res.get("suppressed")), "error": res.get("error"),
            "recipients": recipients, "subject": subject, "month": month, "pdf_bytes": len(pdf), "force": force,
            "stats": {k: v for k, v in st.items() if not isinstance(v, list)}}


async def _monthly_loop():
    logger.info("[security-monthly] scheduler loop started (1-minute polling)")
    while True:
        try:
            cfg = await get_scheduler(MONTHLY_KEY)
            if cfg and cfg.get("enabled", False):
                now = _now_uae()
                try:
                    hh, mm = map(int, (cfg.get("fire_time_uae") or "09:00").split(":"))
                except Exception:
                    hh, mm = 9, 0
                dom = int(cfg.get("day_of_month") or 1)
                if now.day == dom and now.hour == hh and mm <= now.minute < mm + 2:
                    await fire_monthly_report(force=False)
        except Exception as e:
            logger.error(f"[security-monthly] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_monthly_security_report_scheduler():
    asyncio.ensure_future(_monthly_loop())
    logger.info("[security-monthly] scheduler task created")


# pt.251 — Travel window "ends today" nudge, daily 09:00 UAE
TRAVEL_NUDGE_HOUR, TRAVEL_NUDGE_MINUTE = 9, 0


async def _travel_nudge_loop():
    logger.info("[travel-nudge] scheduler loop started (1-minute polling, 09:00 UAE)")
    while True:
        try:
            now = _now_uae()
            if now.hour == TRAVEL_NUDGE_HOUR and TRAVEL_NUDGE_MINUTE <= now.minute < TRAVEL_NUDGE_MINUTE + 2:
                from helpers.security_alerts import fire_travel_ending_nudges
                res = await fire_travel_ending_nudges(force=False)
                if res.get("notified"):
                    logger.info(f"[travel-nudge] {res}")
        except Exception as e:
            logger.error(f"[travel-nudge] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_travel_nudge_scheduler():
    asyncio.ensure_future(_travel_nudge_loop())
    logger.info("[travel-nudge] scheduler task created")


# pt.257 — account locks still open after 24h → HR reminder (checked hourly)
async def _lock_reminder_loop():
    logger.info("[lock-reminder] scheduler loop started (hourly)")
    await asyncio.sleep(90)
    while True:
        try:
            from helpers.security_alerts import remind_open_locks
            res = await remind_open_locks()
            if res.get("due"):
                logger.info(f"[lock-reminder] {res}")
        except Exception as e:
            logger.error(f"[lock-reminder] loop error: {e}")
        await asyncio.sleep(3600)


def start_lock_reminder_scheduler():
    asyncio.ensure_future(_lock_reminder_loop())
    logger.info("[lock-reminder] scheduler task created")


def _valid_month(m: str) -> bool:
    import re as _re
    return bool(_re.match(r"^\d{4}-(0[1-9]|1[0-2])$", m or ""))


@router.get("/monthly-pdf")
async def monthly_pdf(request: Request, month: str = ""):
    """Branded month-end PDF (default: previous month). Admins / HR / COO / MD / Chairman."""
    _require_security_admin(request)
    from fastapi.responses import Response
    month = month or _prev_month(_now_uae())
    if not _valid_month(month):
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    pdf, st, label = await build_monthly_report(month)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="Nishka_Security_Report_{month}.pdf"'})


@router.get("/monthly/preview")
async def monthly_preview(request: Request, month: str = ""):
    _require_security_admin(request)
    month = month or _prev_month(_now_uae())
    if not _valid_month(month):
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    since, until, label = _month_bounds(month)
    st = await collect_stats_range(since, until, max(1, (until - since).days or 1))
    cfg = await get_scheduler(MONTHLY_KEY)
    return {"month": month, "label": label, "stats": {k: v for k, v in st.items() if k != "daily" and not isinstance(v, list)}, "daily": st.get("daily", []),
            "recipients": await _monthly_recipients(cfg),
            "schedule": {"enabled": cfg.get("enabled"), "fire_time_uae": cfg.get("fire_time_uae"), "day_of_month": cfg.get("day_of_month", 1)}}


@router.post("/monthly/send-now")
async def monthly_send_now(request: Request, month: str = ""):
    _require_security_admin(request)
    month = month or _prev_month(_now_uae())
    if not _valid_month(month):
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    return await fire_monthly_report(month=month, force=True)


# ═══════════════════════════════════════════════════════════════════════════
# pt.254 — Daily Sign-in Digest (COO, 08:00 UAE): yesterday's sign-ins by
# person / device / browser / location + failed password attempts.
# ═══════════════════════════════════════════════════════════════════════════
DAILY_KEY = "daily_signin_digest"
DAILY_FIRE_LOG = "security_daily_fire_log"
_DAILY_ROW_CAP = 400


def _day_bounds(day: str) -> tuple:
    """'YYYY-MM-DD' (UAE calendar day) → (since_utc, until_utc, label)."""
    d = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=UAE)
    return d.astimezone(timezone.utc), (d + timedelta(days=1)).astimezone(timezone.utc), d.strftime("%A, %d/%m/%Y")  # date-fmt-ok


def _yesterday_uae() -> str:
    return (_now_uae() - timedelta(days=1)).strftime("%Y-%m-%d")


def _valid_day(day: str) -> bool:
    try:
        datetime.strptime(day, "%Y-%m-%d")
        return True
    except Exception:
        return False


def _esc(s) -> str:
    return str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def collect_daily_signins(day: str) -> dict:
    from helpers.security_alerts import _browser, _channel, _place
    since, until, label = _day_bounds(day)
    q = {"created_at": {"$gte": since.replace(tzinfo=None), "$lt": until.replace(tzinfo=None)}}
    sessions = await db.sessions.find(q, {"_id": 0, "employee_id": 1, "created_at": 1, "device_label": 1, "user_agent": 1, "platform": 1,
                                         "ip": 1, "geo": 1, "flags": 1, "via": 1, "login_email": 1, "new_device": 1}).sort("created_at", 1).to_list(5000)
    ids = sorted({s["employee_id"] for s in sessions})
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "branch": 1})}
    people: dict = {}
    st = {"logins": 0, "people": 0, "new_devices": 0, "outside_uae": 0, "new_city": 0, "portal": 0, "app": 0, "failed_attempts": 0, "failed_people": 0, "emailed": 0}
    for s in sessions:
        if s.get("via") == "password-change":
            continue
        u = users.get(s["employee_id"], {})
        flags = [f for f in (s.get("flags") or []) if f in ("new_device", "outside_uae", "new_city", "recent_travel")]
        ch = _channel(s)
        at = s["created_at"]
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        row = {"time": at.astimezone(UAE).strftime("%H:%M"), "channel": ch, "device": s.get("device_label") or "Unknown device",
               "browser": _browser(s), "place": _place(s), "country": (s.get("geo") or {}).get("country") or "", "ip": s.get("ip") or "",
               "flags": flags, "via": s.get("via") or "", "email": (s.get("login_email") or {}).get("status") or "—"}
        p = people.setdefault(s["employee_id"], {"employee_id": s["employee_id"], "name": u.get("name") or "Unknown", "role": u.get("role") or "",
                                                 "branch": u.get("branch_id") or u.get("branch") or "", "rows": []})
        p["rows"].append(row)
        st["logins"] += 1
        st["new_devices"] += "new_device" in flags
        st["outside_uae"] += "outside_uae" in flags
        st["new_city"] += "new_city" in flags
        st["portal"] += ch.startswith("Admin Portal")
        st["app"] += ch == "Nishka One app"
        st["emailed"] += row["email"] in ("sent",)
    st["people"] = len(people)
    fails: dict = {}
    async for a in db.audit_log.find({"action": "login_failed", "timestamp": {"$gte": since.replace(tzinfo=None), "$lt": until.replace(tzinfo=None)}},
                                     {"_id": 0, "employee_id": 1, "timestamp": 1, "ip_address": 1}):
        f = fails.setdefault(a["employee_id"], {"employee_id": a["employee_id"], "count": 0, "last": None, "ip": ""})
        f["count"] += 1
        ts = a.get("timestamp")
        if isinstance(ts, datetime):
            ts = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
            if not f["last"] or ts > f["last"]:
                f["last"], f["ip"] = ts, a.get("ip_address") or ""
    fail_ids = [k for k in fails if k not in users]
    if fail_ids:
        async for u in db.users.find({"employee_id": {"$in": fail_ids}}, {"_id": 0, "employee_id": 1, "name": 1}):
            users[u["employee_id"]] = u
    fail_rows = []
    for f in sorted(fails.values(), key=lambda x: -x["count"]):
        fail_rows.append({**f, "name": users.get(f["employee_id"], {}).get("name") or ("Unknown ID" if f["employee_id"] not in users else ""),
                          "last": f["last"].astimezone(UAE).strftime("%H:%M") if f["last"] else "—"})
    st["failed_attempts"] = sum(f["count"] for f in fail_rows)
    st["failed_people"] = len(fail_rows)
    # pt.255 — "worth a look": 2+ countries in one day, or 3+ new devices in one day
    anomalies = []
    for p in people.values():
        countries = sorted({r["country"] for r in p["rows"] if r["country"] and r["country"] not in ("Unknown", "Local")})
        new_devs = sum(1 for r in p["rows"] if "new_device" in r["flags"])
        reasons = []
        if len(countries) >= 2:
            reasons.append(f"{len(countries)} countries ({', '.join(countries)})")
        if new_devs >= 3:
            reasons.append(f"{new_devs} new devices")
        if reasons:
            anomalies.append({"employee_id": p["employee_id"], "name": p["name"], "role": p.get("role", ""), "reasons": reasons,
                              "countries": countries, "new_devices": new_devs, "logins": len(p["rows"])})
        p["worth_a_look"] = bool(reasons)
    anomalies.sort(key=lambda a: (-len(a["reasons"]), -a["new_devices"], a["name"]))
    st["anomalies"] = len(anomalies)
    people_sorted = sorted(people.values(), key=lambda p: (not p["worth_a_look"], -len(p["rows"]), p["name"]))
    return {"day": day, "label": label, "stats": st, "people": people_sorted, "failed": fail_rows, "anomalies": anomalies}


_NO_FLAG = "<span style='color:#9CA3AF'>—</span>"


def _portal_lock_link(employee_id: str) -> str:
    import os
    base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
    return f"{base}/api/portal?page=security-log&lock={employee_id}"


def _lock_link_html(employee_id: str) -> str:
    return (f" <a href='{_portal_lock_link(employee_id)}' style='color:#B91C1C;font-weight:700;font-size:12px;text-decoration:none;"
            f"border:1px solid #FCA5A5;border-radius:999px;padding:1px 9px;background:#FEF2F2;white-space:nowrap'>&#128274; Lock this account</a>")
_FLAG_HTML = {"new_device": ("New device", "#B45309", "#FEF3C7"), "outside_uae": ("Outside UAE", "#B91C1C", "#FEE2E2"),
              "new_city": ("New city", "#075985", "#E0F2FE"), "recent_travel": ("Recently travelling", "#0F766E", "#F0FDFA")}


def build_daily_digest_html(data: dict) -> str:
    st, label = data["stats"], data["label"]

    def tile(v, lbl, col="#1F2937"):
        return (f"<td style='padding:4px'><div style='background:#F9FAFB;border:1px solid #E5E7EB;border-radius:10px;padding:10px 12px;text-align:center'>"
                f"<div style='font-size:22px;font-weight:800;color:{col}'>{v}</div><div style='font-size:11px;color:#6B7280;text-transform:uppercase;letter-spacing:.5px'>{lbl}</div></div></td>")

    tiles = tile(st["logins"], "sign-ins") + tile(st["people"], "people") + tile(st["new_devices"], "new devices", "#B45309" if st["new_devices"] else "#1F2937") \
        + tile(st["outside_uae"], "outside UAE", "#B91C1C" if st["outside_uae"] else "#1F2937") + tile(st["failed_attempts"], "failed attempts", "#B91C1C" if st["failed_attempts"] else "#1F2937")
    anomalies = data.get("anomalies") or []
    if anomalies:
        items = "".join(f"<li style='margin:5px 0'><b>{_esc(a['name'])}</b> <span style='color:#6B7280'>{_esc(a['employee_id'])}</span> — {' · '.join(_esc(r) for r in a['reasons'])}{_lock_link_html(a['employee_id'])}</li>" for a in anomalies[:12])
        look = (f"<div style='background:#FFFBEB;border:1px solid #F59E0B;border-radius:10px;padding:10px 14px;margin:0 0 12px'>"
                f"<div style='color:#92400E;font-weight:800;font-size:13px'>&#9888; Worth a look — {len(anomalies)} {'person' if len(anomalies) == 1 else 'people'}</div>"
                f"<ul style='margin:6px 0 0;padding-left:18px;color:#78350F;font-size:13px'>{items}</ul>"
                f"{('<div style=' + chr(39) + 'color:#92400E;font-size:11px;margin-top:4px' + chr(39) + '>+' + str(len(anomalies) - 12) + ' more in the table below</div>') if len(anomalies) > 12 else ''}"
                f"<div style='color:#92400E;font-size:11px;margin-top:6px'>Rule: signed in from two or more countries, or 3+ new devices, in one day. Declared travel does not raise a flag. "
                f"<b>Lock this account</b> opens the Admin Portal with that person ready to lock (blocks sign-in + signs out every device; HR can unlock).</div></div>")
    else:
        look = ("<div style='background:#F0FDF4;border:1px solid #86EFAC;border-radius:10px;padding:9px 14px;margin:0 0 12px;color:#166534;font-size:13px'>"
                "&#10003; Nothing unusual — nobody signed in from two countries or 3+ new devices.</div>")
    rows_html, shown = [], 0
    for p in data["people"]:
        who = f"<b>{_esc(p['name'])}</b> <span style='color:#6B7280'>{_esc(p['employee_id'])}{(' · ' + _esc(p['role']).upper()) if p.get('role') else ''}{(' · ' + _esc(p['branch'])) if p.get('branch') else ''}</span>" \
              + ((" <span style='background:#FEF3C7;color:#92400E;border-radius:999px;padding:1px 8px;font-size:10px;font-weight:700'>&#9888; worth a look</span>" + _lock_link_html(p["employee_id"])) if p.get("worth_a_look") else "")
        rows_html.append(f"<tr><td colspan='6' style='padding:10px 8px 4px;font-size:13px;border-top:2px solid #E5E7EB'>{who} <span style='color:#9CA3AF;font-size:11px'>· {len(p['rows'])} sign-in{'s' if len(p['rows']) != 1 else ''}</span></td></tr>")
        for r in p["rows"]:
            if shown >= _DAILY_ROW_CAP:
                break
            badges = "".join(f"<span style='display:inline-block;background:{bg};color:{fg};border-radius:999px;padding:1px 7px;font-size:10px;font-weight:700;margin-right:4px'>{lbl}</span>"
                             for f in r["flags"] for lbl, fg, bg in [_FLAG_HTML[f]])
            rows_html.append(
                f"<tr style='font-size:12px;color:#374151'><td style='padding:4px 8px;white-space:nowrap;font-weight:700'>{r['time']}</td>"
                f"<td style='padding:4px 8px'>{_esc(r['channel'])}</td><td style='padding:4px 8px'>{_esc(r['device'])}</td>"
                f"<td style='padding:4px 8px'>{_esc(r['browser'])}</td><td style='padding:4px 8px'>{_esc(r['place'])}<div style='color:#9CA3AF;font-size:10px'>{_esc(r['ip'])}</div></td>"
                f"<td style='padding:4px 8px'>{badges or _NO_FLAG}</td></tr>")
            shown += 1
    if not rows_html:
        rows_html.append("<tr><td colspan='6' style='padding:14px;text-align:center;color:#6B7280'>No sign-ins on this day.</td></tr>")
    if st["logins"] > shown:
        rows_html.append(f"<tr><td colspan='6' style='padding:8px;color:#9CA3AF;font-size:11px'>Showing {shown} of {st['logins']} sign-ins — full list in Admin Portal → Security Log.</td></tr>")
    fail_html = ""
    if data["failed"]:
        frows = "".join(f"<tr style='font-size:12px;color:#374151'><td style='padding:4px 8px'><b>{_esc(f['name'])}</b> <span style='color:#6B7280'>{_esc(f['employee_id'])}</span></td>"
                        f"<td style='padding:4px 8px;text-align:center;font-weight:700;color:#B91C1C'>{f['count']}</td><td style='padding:4px 8px'>{f['last']}</td><td style='padding:4px 8px;color:#6B7280'>{_esc(f['ip'])}</td></tr>"
                        for f in data["failed"][:50])
        fail_html = (f"<h3 style='margin:18px 0 6px;color:#B91C1C;font-size:14px'>Failed password attempts</h3>"
                     f"<table style='border-collapse:collapse;width:100%'><tr style='background:#FEF2F2;color:#991B1B;font-size:11px;text-align:left'><th style='padding:5px 8px'>Account</th><th style='padding:5px 8px;text-align:center'>Attempts</th><th style='padding:5px 8px'>Last</th><th style='padding:5px 8px'>IP</th></tr>{frows}</table>")
    return (f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:760px;margin:0 auto;border:1px solid #E5E7EB;border-radius:12px;overflow:hidden'>"
            f"<div style='background:{_BRAND};color:#fff;padding:14px 18px'><div style='font-size:12px;letter-spacing:1px;font-weight:700;opacity:.85'>NISHKA ONE · SECURITY</div>"
            f"<div style='font-size:18px;font-weight:800;margin-top:2px'>Daily Sign-in Digest — {label}</div></div>"
            f"<div style='padding:16px 18px'>{look}"
            f"<table style='width:100%;border-collapse:separate;border-spacing:0'><tr>{tiles}</tr></table>"
            f"<p style='margin:10px 0 0;color:#6B7280;font-size:12px'>{st['portal']} via Admin Portal · {st['app']} via the app · {st['new_city']} new-city sign-in{'s' if st['new_city'] != 1 else ''}. Each sign-in also e-mailed its owner.</p>"
            f"<h3 style='margin:18px 0 6px;color:#1F2937;font-size:14px'>Sign-ins by person</h3>"
            f"<table style='border-collapse:collapse;width:100%'><tr style='background:#F3F4F6;color:#6B7280;font-size:11px;text-align:left'>"
            f"<th style='padding:5px 8px'>Time</th><th style='padding:5px 8px'>Channel</th><th style='padding:5px 8px'>Device</th><th style='padding:5px 8px'>Browser / app</th><th style='padding:5px 8px'>Location</th><th style='padding:5px 8px'>Flags</th></tr>"
            f"{''.join(rows_html)}</table>{fail_html}"
            f"<p style='margin:16px 0 0;color:#9CA3AF;font-size:11px'>Times are UAE (GST). Auto-generated by Nishka One every morning. Live detail: Admin Portal → Security Log.</p>"
            f"</div></div>")


async def _daily_recipients(cfg: dict) -> list:
    emails = []
    try:
        emails = list((await resolve_targets(cfg))["emails"])
    except Exception as e:
        logger.warning(f"[signin-digest] resolve_targets failed: {e}")
    if not emails:
        from helpers.email_settings import official_email
        u = await db.users.find_one({"employee_id": "007"}, {"_id": 0, "work_email": 1, "email": 1})
        em = official_email(u or {})
        if em:
            emails = [em]
    return sorted(set(e.lower() for e in emails))


async def fire_daily_signin_digest(day: str = None, force: bool = False) -> dict:
    day = day or _yesterday_uae()
    if not force and await already_fired(DAILY_FIRE_LOG, "day", day):
        return {"skipped": True, "reason": "already sent for this day", "day": day}
    cfg = await get_scheduler(DAILY_KEY)
    if not (force or cfg.get("enabled", False)):
        return {"skipped": True, "reason": "scheduler disabled", "day": day}
    recipients = await _daily_recipients(cfg)
    if not recipients:
        return {"skipped": True, "reason": "no recipients configured", "day": day}
    if not force and not await claim_fire(DAILY_FIRE_LOG, "day", day):
        return {"skipped": True, "reason": "already claimed", "day": day}
    data = await collect_daily_signins(day)
    st = data["stats"]
    subject = f"[Nishka One] {('⚠ ' + str(st['anomalies']) + ' worth a look · ') if st.get('anomalies') else ''}Sign-ins {data['label']} — {st['logins']} sign-in{'s' if st['logins'] != 1 else ''}, {st['people']} people" \
              + (f", {st['new_devices']} new device{'s' if st['new_devices'] != 1 else ''}" if st['new_devices'] else "") \
              + (f", {st['failed_attempts']} failed" if st['failed_attempts'] else "")
    from routes.email_service import send_email
    res = await send_email(recipients, subject, build_daily_digest_html(data))
    status = "ok" if res.get("success") else ("suppressed" if res.get("suppressed") else "failed")
    for to in recipients:
        await log_send(scheduler_key=DAILY_KEY, status=status, recipient=to, subject=subject, error="" if res.get("success") else str(res.get("error") or res.get("reason") or ""))
    await record_fire_result(DAILY_FIRE_LOG, "day", day, recipients, bool(res.get("success")), str(res.get("error") or res.get("reason") or ""))
    return {"sent": len(recipients) if res.get("success") else 0, "status": status, "suppressed": bool(res.get("suppressed")), "error": res.get("error"),
            "recipients": recipients, "subject": subject, "day": day, "force": force, "stats": st}


async def _daily_loop():
    logger.info("[signin-digest] scheduler loop started (1-minute polling)")
    while True:
        try:
            cfg = await get_scheduler(DAILY_KEY)
            if cfg and cfg.get("enabled", False):
                now = _now_uae()
                try:
                    hh, mm = map(int, (cfg.get("fire_time_uae") or "08:00").split(":"))
                except Exception:
                    hh, mm = 8, 0
                dows = cfg.get("days_of_week") or [0, 1, 2, 3, 4, 5, 6]
                if now.weekday() in dows and now.hour == hh and mm <= now.minute < mm + 2:
                    await fire_daily_signin_digest(force=False)
        except Exception as e:
            logger.error(f"[signin-digest] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_daily_signin_digest_scheduler():
    asyncio.ensure_future(_daily_loop())
    logger.info("[signin-digest] scheduler task created")


@router.get("/daily/preview")
async def daily_preview(request: Request, day: str = ""):
    _require_security_admin(request)
    day = day or _yesterday_uae()
    if not _valid_day(day):
        raise HTTPException(status_code=400, detail="day must be YYYY-MM-DD")
    data = await collect_daily_signins(day)
    cfg = await get_scheduler(DAILY_KEY)
    return {"day": day, "label": data["label"], "stats": data["stats"], "people": data["people"], "failed": data["failed"],
            "anomalies": data.get("anomalies", []), "html": build_daily_digest_html(data), "recipients": await _daily_recipients(cfg),
            "schedule": {"enabled": cfg.get("enabled"), "fire_time_uae": cfg.get("fire_time_uae"), "days_of_week": cfg.get("days_of_week")}}


@router.post("/daily/send-now")
async def daily_send_now(request: Request, day: str = ""):
    _require_security_admin(request)
    day = day or _yesterday_uae()
    if not _valid_day(day):
        raise HTTPException(status_code=400, detail="day must be YYYY-MM-DD")
    return await fire_daily_signin_digest(day=day, force=True)
