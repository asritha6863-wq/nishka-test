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
    since = now - timedelta(days=days)
    since_iso = since.isoformat()

    blocked = await db.security_events.find({"type": "identity_mismatch", "at": {"$gte": since_iso}}, {"_id": 0}).sort("at", -1).to_list(5000)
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

    new_devices = await db.sessions.find({"new_device": True, "created_at": {"$gte": since}}, {"_id": 0, "user_agent": 0}).sort("created_at", -1).to_list(500)
    names = {}
    ids = {d["employee_id"] for d in new_devices}
    if ids:
        async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1}):
            names[u["employee_id"]] = u.get("name", "")
    for d in new_devices:
        d["name"] = names.get(d["employee_id"], "")
        d["created_at"] = d["created_at"].isoformat() if isinstance(d.get("created_at"), datetime) else d.get("created_at")

    force = await db.audit_log.find({"action": {"$in": ["sessions_force_signout", "session_revoked", "sessions_revoked"]}, "timestamp": {"$gte": since}},
                                    {"_id": 0, "employee_id": 1, "action": 1, "details": 1, "timestamp": 1}).sort("timestamp", -1).to_list(500)
    for f in force:
        f["timestamp"] = f["timestamp"].isoformat() if isinstance(f.get("timestamp"), datetime) else f.get("timestamp")

    locks = await db.security_events.find({"type": "auto_lock", "at": {"$gte": since_iso}}, {"_id": 0}).sort("at", -1).to_list(200)
    geo_flags = await db.security_events.find({"type": "geo_login", "at": {"$gte": since_iso}}, {"_id": 0}).sort("at", -1).to_list(500)
    screenshots = await db.security_events.count_documents({"type": "screenshot_attempt", "at": {"$gte": since_iso}})
    logins = await db.sessions.count_documents({"created_at": {"$gte": since}})

    return {
        "days": days, "from": since.astimezone(UAE).strftime("%d/%m/%Y"), "to": now.astimezone(UAE).strftime("%d/%m/%Y"),
        "blocked_total": len(blocked), "blocked_people": len(offenders), "top_offenders": top,
        "new_devices": new_devices, "new_devices_total": len(new_devices),
        "force_signouts": force, "force_total": len([f for f in force if f["action"] == "sessions_force_signout"]),
        "revokes_total": len(force), "auto_locks": locks, "auto_locks_total": len(locks),
        "geo_flags": geo_flags, "geo_flags_total": len(geo_flags),
        "outside_uae_total": len([g for g in geo_flags if "outside_uae" in (g.get("geo_flags") or [])]),
        "screenshot_attempts": screenshots, "logins_total": logins,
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
