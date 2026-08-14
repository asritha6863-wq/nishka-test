"""CRM Wisher Nudge — afternoon reminder for still-unwished VIP/Elite birthdays.

Once a day (default 16:00 UAE, admin-editable via crm_settings `wisher_nudge`) we
check each store for VIP/Elite customers whose birthday/anniversary is TODAY and
who have NOT been wished yet, and email that store's wishers (CRM users scoped to
the branch + the store director) a short "please wish them before end of day"
digest. The same data drives an in-app nudge banner (GET /api/crm/wisher-nudge).

In the preview pod (SAFETY_MODE) send_email self-suppresses; use
POST /api/crm/wisher-nudge/send-now to inspect a live run.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query

from database import db
from helpers.fire_claim import claim_fire, record_fire_result
from routes.crm import compute_vip_nudge, get_crm_settings, _require_admin
from routes.crm_wishing_report_scheduler import _director_for_branch, _email_for
from routes.email_service import send_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/crm/wisher-nudge", tags=["CRM-WisherNudge"])

UAE_OFFSET = timedelta(hours=4)
FIRE_LOG = "crm_wisher_nudge_fire_log"
_task = None
_OCC = {"birthday": "Birthday", "anniversary": "Anniversary"}


def _now_uae() -> datetime:
    return datetime.now(timezone.utc) + UAE_OFFSET


async def _branch_wishers(branch: str) -> dict:
    """{email: name} — store-scoped CRM users for the branch + the store director."""
    out = {}
    cur = db["users"].find(
        {"$or": [{"crm_branches": branch}, {"crm_branches": (branch or "").upper()}]},
        {"_id": 0, "employee_id": 1, "name": 1, "work_email": 1, "email": 1},
    )
    async for u in cur:
        em = (u.get("work_email") or u.get("email") or "").strip()
        if em:
            out[em] = u.get("name") or u.get("employee_id")
    _did, dem = await _director_for_branch(branch)
    if dem:
        out.setdefault(dem, "Store Director")
    return out


def _rows_html(items: list) -> str:
    rows = ""
    for p in items:
        tier = p.get("vip_tier") or ""
        badge = ('<span style="background:#FEF3C7;color:#B45309;border-radius:8px;padding:1px 7px;font-size:11px;font-weight:800">\u2605 Elite</span>'
                 if tier == "Elite" else
                 '<span style="background:#EDE9FE;color:#6D28D9;border-radius:8px;padding:1px 7px;font-size:11px;font-weight:800">VIP</span>')
        rows += (f'<tr><td style="padding:6px 10px;font-weight:700">{p.get("name")}</td>'
                 f'<td style="padding:6px 10px">{badge}</td>'
                 f'<td style="padding:6px 10px;color:#6B7280">{_OCC.get(p.get("occasion_type"), p.get("occasion_type"))}</td></tr>')
    return rows


def _wrap(branch: str, items: list) -> str:
    return (
        '<html><body style="font-family:Arial,sans-serif;color:#1F2937;line-height:1.55;padding:18px 0">'
        '<div style="max-width:600px;margin:0 auto">'
        '<h2 style="margin:0 0 4px;color:#9D174D">Nishka One \u00b7 Wisher Nudge</h2>'
        f'<div style="color:#6B7280;font-size:12px;margin-bottom:12px">{branch} \u00b7 {_now_uae().strftime("%d/%m/%Y %H:%M")} GST</div>'
        f'<div style="background:#FEF2F2;border:1px solid #FECACA;border-left:4px solid #EF4444;border-radius:10px;padding:12px 14px;margin-bottom:12px">'
        f'<b style="color:#B91C1C">{len(items)} VIP/Elite customer(s)</b> still to be wished today. A warm message before end of day will delight them.</div>'
        '<table style="border-collapse:collapse;font-size:13px;width:100%;border:1px solid #E5E7EB">'
        '<thead><tr style="background:#FDF2F8;color:#9D174D"><th style="padding:6px 10px;text-align:left">Customer</th>'
        '<th style="padding:6px 10px;text-align:left">Tier</th><th style="padding:6px 10px;text-align:left">Occasion</th></tr></thead>'
        f'<tbody>{_rows_html(items)}</tbody></table>'
        '<div style="color:#9CA3AF;font-size:11px;margin-top:14px;border-top:1px solid #E5E7EB;padding-top:10px">'
        'Open the CRM \u2192 Occasions to wish them. Tap the green <b>Mark</b> tick once you\'ve wished them.</div>'
        '</div></body></html>'
    )


async def build_nudge_recipients() -> dict:
    data = await compute_vip_nudge(None)
    recipients = []
    for s in data["stores"]:
        if not s["items"]:
            continue
        wishers = await _branch_wishers(s["branch"])
        for em, nm in wishers.items():
            recipients.append({
                "email": em, "name": nm, "branch": s["branch"], "count": s["count"],
                "subject": f"[Nishka] {s['branch']} \u2014 {s['count']} VIP/Elite still to wish today",
                "html": _wrap(s["branch"], s["items"]),
            })
    return {"total": data["total"], "stores": data["stores"], "recipients": recipients}


async def fire_nudge(force: bool = False) -> dict:
    day_key = _now_uae().strftime("%Y-%m-%d")
    settings = await get_crm_settings()
    cfg = settings.get("wisher_nudge") or {}
    if not (force or cfg.get("enabled", True)):
        return {"skipped": True, "reason": "wisher nudge disabled"}
    if not force and not await claim_fire(FIRE_LOG, "day_key", day_key):
        return {"skipped": True, "reason": "already fired today", "day_key": day_key}
    data = await build_nudge_recipients()
    if data["total"] == 0:
        if not force:
            await record_fire_result(FIRE_LOG, "day_key", day_key, [], True, "no unwished VIP/Elite today")
        return {"sent": 0, "total": 0, "reason": "no unwished VIP/Elite today"}
    sent, failures = 0, []
    for r in data["recipients"]:
        try:
            out = await send_email([r["email"]], r["subject"], r["html"])
            if out.get("success"):
                sent += 1
            else:
                failures.append({"to": r["email"], "error": out.get("error") or out.get("reason")})
        except Exception as e:
            failures.append({"to": r["email"], "error": str(e)})
    if not force:
        await record_fire_result(FIRE_LOG, "day_key", day_key,
                                 [r["email"] for r in data["recipients"]], sent > 0,
                                 "; ".join(str(f) for f in failures)[:300])
    logger.info(f"[wisher-nudge] fired: sent={sent}/{len(data['recipients'])} recipients, {data['total']} unwished VIP/Elite, failures={len(failures)}")
    return {"sent": sent, "total": data["total"], "recipients": len(data["recipients"]), "failures": failures}


async def _loop():
    logger.info("[wisher-nudge] daily scheduler started")
    while True:
        try:
            settings = await get_crm_settings()
            cfg = settings.get("wisher_nudge") or {}
            hour = int(cfg.get("hour_uae", 16))
            now = _now_uae()
            if cfg.get("enabled", True) and now.hour == hour and now.minute < 3:
                await fire_nudge(force=False)
        except Exception as e:
            logger.warning(f"[wisher-nudge] loop error: {e}")
        await asyncio.sleep(60)


def start_wisher_nudge_scheduler():
    global _task
    if _task is None:
        try:
            _task = asyncio.get_event_loop().create_task(_loop())
        except RuntimeError:
            _task = asyncio.ensure_future(_loop())


@router.get("/preview")
async def wisher_nudge_preview(employee_id: str = Query(...)):
    """Admin — see who would be nudged now (no send)."""
    await _require_admin(employee_id)
    d = await build_nudge_recipients()
    return {"total": d["total"], "stores": [{"branch": s["branch"], "count": s["count"]} for s in d["stores"]],
            "recipients": [{"email": r["email"], "name": r["name"], "branch": r["branch"]} for r in d["recipients"]]}


@router.post("/send-now")
async def wisher_nudge_send_now(data: dict):
    """Admin — fire the nudge immediately (bypasses the once-a-day claim)."""
    await _require_admin(str(data.get("employee_id") or ""))
    return await fire_nudge(force=True)
