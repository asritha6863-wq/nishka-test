"""CRM Store-Idle Nudge — daily email digest.

A transferred lead that sits at one store step (Designs Sent / Visit Scheduled /
Pricing / Closing) longer than its per-step threshold is "going cold". Once a day
(default 09:00 UAE) we email the responsible people a recap so hot buyers don't slip.

Recipients per run:
  • each store executive who OWNS idle leads → their own idle list
  • oversight (admins + anyone with the `crm-admin` portal) → the full list

Schedule + per-step thresholds live in the `crm_settings` doc (admin-editable in
the portal). In the preview pod (SAFETY_MODE) the scheduler never starts and
`send_email` self-suppresses, so this is a live-only sender; use the manual
`POST /api/crm/store-idle/send-digest` endpoint to inspect what WOULD be sent.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query

from database import db
from helpers.fire_claim import claim_fire, record_fire_result
from routes.crm import get_store_idle_leads, get_crm_settings, _require_admin, STAGE_LABELS
from routes.email_service import send_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/crm/store-idle", tags=["CRM-StoreIdle"])

UAE_OFFSET = timedelta(hours=4)
FIRE_LOG = "crm_store_idle_fire_log"
_task = None


def _now_uae() -> datetime:
    return datetime.now(timezone.utc) + UAE_OFFSET


async def _email_for(employee_id: str) -> str:
    if not employee_id:
        return ""
    u = await db["users"].find_one({"employee_id": str(employee_id)}, {"_id": 0, "work_email": 1, "email": 1}) or {}
    return (u.get("work_email") or u.get("email") or "").strip()


async def _oversight_emails() -> list:
    """Admins + anyone whose portal_access includes crm-admin."""
    emails = set()
    cur = db["users"].find(
        {"$or": [{"is_admin": True}, {"portal_access": "crm-admin"}]},
        {"_id": 0, "work_email": 1, "email": 1},
    )
    async for u in cur:
        em = (u.get("work_email") or u.get("email") or "").strip()
        if em:
            emails.add(em)
    return sorted(emails)


def _rows_html(leads: list) -> str:
    rows = ""
    for i, l in enumerate(leads):
        rows += (
            f'<tr style="background:{"#FFF7ED" if i % 2 else "#fff"}">'
            f'<td style="padding:7px 10px">{(l.get("title") or "-")}</td>'
            f'<td style="padding:7px 10px">{(l.get("contact_name") or "-")}</td>'
            f'<td style="padding:7px 10px">{(l.get("branch") or "-")}</td>'
            f'<td style="padding:7px 10px">{l.get("store_stage_label") or l.get("store_stage") or "-"}</td>'
            f'<td style="padding:7px 10px;text-align:center;font-weight:700;color:#DC2626">{l.get("idle_days")}d</td>'
            f'<td style="padding:7px 10px;text-align:center;color:#6B7280">{l.get("idle_threshold")}d</td>'
            f'<td style="padding:7px 10px;text-align:center;font-weight:700">{l.get("lead_score", 0)}</td>'
            f'</tr>'
        )
    return (
        '<table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:13px;width:100%;max-width:640px;border:1px solid #E5E7EB">'
        '<thead><tr style="background:#7C2D12;color:#fff">'
        '<th style="padding:8px 10px;text-align:left">Lead</th>'
        '<th style="padding:8px 10px;text-align:left">Customer</th>'
        '<th style="padding:8px 10px;text-align:left">Store</th>'
        '<th style="padding:8px 10px;text-align:left">Stuck at step</th>'
        '<th style="padding:8px 10px;text-align:center">Idle</th>'
        '<th style="padding:8px 10px;text-align:center">Limit</th>'
        '<th style="padding:8px 10px;text-align:center">Score</th>'
        f'</tr></thead><tbody>{rows}</tbody></table>'
    )


def _wrap(title: str, table: str) -> str:
    return (
        '<html><body style="font-family:Arial,sans-serif;color:#1F2937;line-height:1.55;padding:18px 0">'
        '<div style="max-width:680px;margin:0 auto">'
        '<h2 style="margin:0 0 4px;color:#7C2D12">Nishka One · Store-Idle Nudge</h2>'
        f'<div style="color:#6B7280;font-size:12px;margin-bottom:12px">{title} · {_now_uae().strftime("%d/%m/%Y %H:%M")} GST</div>'
        f'{table}'
        '<div style="color:#9CA3AF;font-size:11px;margin-top:20px;border-top:1px solid #E5E7EB;padding-top:10px">'
        'These transferred leads have sat at one store step past its limit. Move them forward (send designs, schedule the visit, quote, or close) so they don\'t go cold.</div>'
        '</div></body></html>'
    )


async def build_digest() -> dict:
    """Compute the per-recipient store-idle digest (no sending)."""
    res = await get_store_idle_leads(None)
    leads = res["leads"]
    if not leads:
        return {"total_idle": 0, "recipients": []}

    # group by owner
    by_owner: dict = {}
    for l in leads:
        by_owner.setdefault(str(l.get("assigned_to") or ""), []).append(l)

    recipients = []
    for owner_id, owner_leads in by_owner.items():
        em = await _email_for(owner_id)
        if em:
            recipients.append({
                "email": em, "employee_id": owner_id, "kind": "owner",
                "count": len(owner_leads),
                "subject": f"[Nishka] {len(owner_leads)} lead(s) waiting on you — going cold",
                "html": _wrap(f"Your leads stuck at a store step ({len(owner_leads)})", _rows_html(owner_leads)),
            })

    for em in await _oversight_emails():
        recipients.append({
            "email": em, "kind": "oversight", "count": len(leads),
            "subject": f"[Nishka] Store-idle digest — {len(leads)} lead(s) going cold",
            "html": _wrap(f"All store-idle leads ({len(leads)})", _rows_html(leads)),
        })

    return {"total_idle": len(leads), "recipients": recipients}


async def fire_digest(force: bool = False) -> dict:
    day_key = _now_uae().strftime("%Y-%m-%d")
    settings = await get_crm_settings()
    cfg = settings.get("store_idle_digest") or {}
    if not (force or cfg.get("enabled", True)):
        return {"skipped": True, "reason": "digest disabled"}
    if not force and not await claim_fire(FIRE_LOG, "day_key", day_key):
        return {"skipped": True, "reason": "already fired/claimed today", "day_key": day_key}

    digest = await build_digest()
    if digest["total_idle"] == 0:
        if not force:
            await record_fire_result(FIRE_LOG, "day_key", day_key, [], True, "no idle leads")
        return {"sent": 0, "total_idle": 0}

    sent, failures = 0, []
    for r in digest["recipients"]:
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
                                 [r["email"] for r in digest["recipients"]], sent > 0,
                                 "; ".join(str(f) for f in failures)[:300])
    return {"sent": sent, "total_idle": digest["total_idle"], "recipients": len(digest["recipients"]), "failures": failures}


async def _loop():
    logger.info("[store-idle] daily digest scheduler started")
    while True:
        try:
            settings = await get_crm_settings()
            cfg = settings.get("store_idle_digest") or {}
            hour = int(cfg.get("hour_uae", 9))
            now = _now_uae()
            if cfg.get("enabled", True) and now.hour == hour and now.minute < 3:
                await fire_digest(force=False)
        except Exception as e:
            logger.warning(f"[store-idle] loop error: {e}")
        await asyncio.sleep(60)


def start_store_idle_scheduler():
    global _task
    if _task is None:
        try:
            _task = asyncio.get_event_loop().create_task(_loop())
        except RuntimeError:
            _task = asyncio.ensure_future(_loop())


@router.get("/digest/preview")
async def digest_preview(employee_id: str = Query(...)):
    """Admin: see exactly who would be emailed and how many idle leads (no send)."""
    await _require_admin(employee_id)
    d = await build_digest()
    return {"total_idle": d["total_idle"],
            "recipients": [{"email": r["email"], "kind": r["kind"], "count": r["count"]} for r in d["recipients"]]}


@router.post("/send-digest")
async def send_digest_now(data: dict):
    """Admin: send the store-idle digest right now (respects SMTP config; suppressed in preview)."""
    await _require_admin(str(data.get("employee_id") or ""))
    return await fire_digest(force=True)
