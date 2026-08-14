"""CRM Wisher Escalation — 6 PM second reminder to Store Directors + oversight.

If a VIP/Elite customer whose birthday/anniversary is TODAY is STILL not wished
by the escalation hour (default 18:00 UAE, admin-editable via crm_settings
`wisher_escalation`), we escalate: email each store's DIRECTOR their store's
still-unwished list, plus an all-stores roll-up to oversight (system admins +
CRM heads). This is the stronger, second reminder after the 4 PM Wisher Nudge
(which goes to the wishing team). The same data powers the red in-app
"escalation" banner (GET /api/crm/wisher-nudge -> escalation_active).

In the preview pod (SAFETY_MODE) the scheduler never starts and send_email
self-suppresses; use POST /api/crm/wisher-escalation/send-now to inspect a run.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query

from database import db
from helpers.fire_claim import claim_fire, record_fire_result
from routes.crm import compute_vip_nudge, get_crm_settings, _require_admin
from routes.crm_wishing_report_scheduler import _director_for_branch, _oversight_emails
from routes.email_service import send_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/crm/wisher-escalation", tags=["CRM-WisherEscalation"])

UAE_OFFSET = timedelta(hours=4)
FIRE_LOG = "crm_wisher_escalation_fire_log"
_task = None
_OCC = {"birthday": "Birthday", "anniversary": "Anniversary"}


def _now_uae() -> datetime:
    return datetime.now(timezone.utc) + UAE_OFFSET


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


def _store_block(branch: str, items: list) -> str:
    return (
        f'<div style="border:1px solid #E5E7EB;border-radius:10px;padding:12px;margin-bottom:12px">'
        f'<div style="font-size:14px;font-weight:800;color:#1F2937;margin-bottom:6px">{branch} \u00b7 {len(items)} pending</div>'
        '<table style="border-collapse:collapse;font-size:13px;width:100%;border:1px solid #E5E7EB">'
        '<thead><tr style="background:#FEF2F2;color:#991B1B"><th style="padding:6px 10px;text-align:left">Customer</th>'
        '<th style="padding:6px 10px;text-align:left">Tier</th><th style="padding:6px 10px;text-align:left">Occasion</th></tr></thead>'
        f'<tbody>{_rows_html(items)}</tbody></table></div>'
    )


def _wrap(scope_label: str, blocks: str, total: int) -> str:
    return (
        '<html><body style="font-family:Arial,sans-serif;color:#1F2937;line-height:1.55;padding:18px 0">'
        '<div style="max-width:620px;margin:0 auto">'
        '<h2 style="margin:0 0 4px;color:#B91C1C">Nishka One \u00b7 Wisher Escalation</h2>'
        f'<div style="color:#6B7280;font-size:12px;margin-bottom:12px">{scope_label} \u00b7 {_now_uae().strftime("%d/%m/%Y %H:%M")} GST</div>'
        f'<div style="background:#FEF2F2;border:1px solid #FCA5A5;border-left:4px solid #DC2626;border-radius:10px;padding:12px 14px;margin-bottom:14px">'
        f'<b style="color:#B91C1C">Second reminder \u2014 {total} VIP/Elite customer(s)</b> are STILL not wished at 6 PM. '
        'Please make sure they are greeted before the day ends.</div>'
        f'{blocks}'
        '<div style="color:#9CA3AF;font-size:11px;margin-top:14px;border-top:1px solid #E5E7EB;padding-top:10px">'
        'Open the CRM \u2192 Occasions to wish them. Tap the green <b>Mark</b> tick once they are wished.</div>'
        '</div></body></html>'
    )


async def build_escalation_recipients() -> dict:
    data = await compute_vip_nudge(None)
    active = [s for s in data["stores"] if s["items"]]
    recipients = []
    # 1) each store's director -> their store only
    for s in active:
        _did, em = await _director_for_branch(s["branch"])
        if not em:
            continue
        recipients.append({
            "email": em, "kind": "director", "branch": s["branch"], "count": s["count"],
            "subject": f"[Nishka] Escalation \u2014 {s['branch']}: {s['count']} VIP/Elite still unwished at 6 PM",
            "html": _wrap(f"{s['branch']} \u2014 still to wish", _store_block(s["branch"], s["items"]), s["count"]),
        })
    # 2) oversight (admins + CRM heads) -> all-stores roll-up
    if active:
        blocks = "".join(_store_block(s["branch"], s["items"]) for s in active)
        for em in await _oversight_emails():
            recipients.append({
                "email": em, "kind": "oversight", "branch": "ALL", "count": data["total"],
                "subject": f"[Nishka] Escalation roll-up \u2014 {data['total']} VIP/Elite still unwished at 6 PM",
                "html": _wrap("All stores \u2014 still to wish", blocks, data["total"]),
            })
    return {"total": data["total"], "stores": data["stores"], "recipients": recipients}


async def fire_escalation(force: bool = False) -> dict:
    day_key = _now_uae().strftime("%Y-%m-%d")
    settings = await get_crm_settings()
    cfg = settings.get("wisher_escalation") or {}
    if not (force or cfg.get("enabled", True)):
        return {"skipped": True, "reason": "wisher escalation disabled"}
    if not force and not await claim_fire(FIRE_LOG, "day_key", day_key):
        return {"skipped": True, "reason": "already fired today", "day_key": day_key}
    data = await build_escalation_recipients()
    if data["total"] == 0:
        if not force:
            await record_fire_result(FIRE_LOG, "day_key", day_key, [], True, "no unwished VIP/Elite at escalation time")
        return {"sent": 0, "total": 0, "reason": "no unwished VIP/Elite"}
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
    logger.info(f"[wisher-escalation] fired: sent={sent}/{len(data['recipients'])}, {data['total']} unwished VIP/Elite, failures={len(failures)}")
    return {"sent": sent, "total": data["total"], "recipients": len(data["recipients"]), "failures": failures}


async def _loop():
    logger.info("[wisher-escalation] daily scheduler started")
    while True:
        try:
            settings = await get_crm_settings()
            cfg = settings.get("wisher_escalation") or {}
            hour = int(cfg.get("hour_uae", 18))
            now = _now_uae()
            if cfg.get("enabled", True) and now.hour == hour and now.minute < 3:
                await fire_escalation(force=False)
        except Exception as e:
            logger.warning(f"[wisher-escalation] loop error: {e}")
        await asyncio.sleep(60)


def start_wisher_escalation_scheduler():
    global _task
    if _task is None:
        try:
            _task = asyncio.get_event_loop().create_task(_loop())
        except RuntimeError:
            _task = asyncio.ensure_future(_loop())


@router.get("/preview")
async def wisher_escalation_preview(employee_id: str = Query(...)):
    """Admin — see who would be escalated now (no send)."""
    await _require_admin(employee_id)
    d = await build_escalation_recipients()
    return {"total": d["total"],
            "stores": [{"branch": s["branch"], "count": s["count"]} for s in d["stores"] if s["items"]],
            "recipients": [{"email": r["email"], "kind": r["kind"], "branch": r["branch"]} for r in d["recipients"]]}


@router.post("/send-now")
async def wisher_escalation_send_now(data: dict):
    """Admin — fire the escalation immediately (bypasses the once-a-day claim)."""
    await _require_admin(str(data.get("employee_id") or ""))
    return await fire_escalation(force=True)
