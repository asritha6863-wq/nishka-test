"""CRM Daily Wishing Report — evening email to each store's director.

Once a day (default 21:00 UAE) we email each store's director a recap of today's
birthday/anniversary greetings: how many customers to wish, how many were wished,
who is still pending (missed — no one wished them), and who did the wishing.

Scope: each store director gets ONLY their own store. Oversight (admins + CRM
heads with the `crm-admin` portal) get an all-stores roll-up.

Schedule lives in the `crm_settings` doc (`wishing_report.hour_uae`, admin-editable).
In the preview pod (SAFETY_MODE) the scheduler never starts and `send_email`
self-suppresses; use `POST /api/crm/wishing-report/send-now` to inspect a live run.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query

from database import db
from helpers.email_settings import official_email, get_escalation_recipients
from helpers.fire_claim import claim_fire, record_fire_result
from routes.crm import compute_wishing_report, get_crm_settings, _require_admin
from routes.email_service import send_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/crm/wishing-report", tags=["CRM-WishingReport"])

UAE_OFFSET = timedelta(hours=4)
FIRE_LOG = "crm_wishing_report_fire_log"
_task = None

_OCC_LABEL = {"birthday": "Birthday", "anniversary": "Anniversary"}


def _now_uae() -> datetime:
    return datetime.now(timezone.utc) + UAE_OFFSET


async def _email_for(employee_id: str) -> str:
    if not employee_id:
        return ""
    u = await db["users"].find_one({"employee_id": str(employee_id)}, {"_id": 0, "work_email": 1, "email": 1}) or {}
    return official_email(u)  # pt.174 — official company email only


async def _director_for_branch(branch: str):
    """Return (director_id, email) for a store from the branches collection."""
    if not branch:
        return "", ""
    b = await db["branches"].find_one(
        {"$or": [{"branch_id": branch}, {"name": branch}, {"branch_name": branch}]},
        {"_id": 0, "director_id": 1},
    ) or {}
    did = str(b.get("director_id") or "")
    return did, await _email_for(did)


async def _oversight_emails() -> list:
    """All-stores roll-up + CRM-escalation + security-spike recipients.
    pt.174 — the explicit 'Escalation Recipients' box (Email Settings) WINS when
    set; otherwise auto = system admins + true CRM heads (crm_view_all). Official
    company emails only — personal addresses are never used."""
    explicit = await get_escalation_recipients()
    if explicit:
        return sorted(set(explicit))
    emails = set()
    cur = db["users"].find(
        {"$or": [{"is_admin": True}, {"crm_view_all": True}]},
        {"_id": 0, "work_email": 1, "email": 1},
    )
    async for u in cur:
        em = official_email(u)
        if em:
            emails.add(em)
    return sorted(emails)


def _store_block(s: dict) -> str:
    pct = s.get("wished_pct", 0)
    bar_color = "#16A34A" if pct >= 90 else ("#D97706" if pct >= 50 else "#DC2626")
    pending_rows = ""
    for p in s.get("pending_list", []):
        tier = p.get("vip_tier") or ""
        tier_cell = ""
        if tier == "Elite":
            tier_cell = '<span style="background:#FEF3C7;color:#B45309;border-radius:8px;padding:1px 6px;font-size:11px;font-weight:700">★ Elite</span>'
        elif tier == "VIP":
            tier_cell = '<span style="background:#EDE9FE;color:#6D28D9;border-radius:8px;padding:1px 6px;font-size:11px;font-weight:700">VIP</span>'
        pending_rows += (
            f'<tr><td style="padding:5px 10px">{p.get("name")}</td>'
            f'<td style="padding:5px 10px">{tier_cell}</td>'
            f'<td style="padding:5px 10px">{_OCC_LABEL.get(p.get("occasion_type"), p.get("occasion_type"))}</td>'
            f'<td style="padding:5px 10px;color:#6B7280">{p.get("phone") or "—"}</td></tr>'
        )
    pending_tbl = (
        '<div style="margin-top:8px"><div style="font-size:12px;font-weight:700;color:#B91C1C;margin-bottom:4px">'
        f'⚠️ Not wished yet ({s.get("pending")}) — please follow up</div>'
        '<table style="border-collapse:collapse;font-size:12px;width:100%;max-width:560px;border:1px solid #FCA5A5">'
        '<thead><tr style="background:#FEF2F2;color:#991B1B"><th style="padding:6px 10px;text-align:left">Customer</th>'
        '<th style="padding:6px 10px;text-align:left">Tier</th>'
        '<th style="padding:6px 10px;text-align:left">Occasion</th><th style="padding:6px 10px;text-align:left">Phone</th></tr></thead>'
        f'<tbody>{pending_rows}</tbody></table></div>'
    ) if s.get("pending_list") else '<div style="margin-top:8px;color:#16A34A;font-weight:700;font-size:13px">✓ All customers wished today — great work!</div>'
    wishers = " · ".join(f'{w["by_name"]} ({w["count"]})' for w in s.get("wishers", [])) or "—"
    return (
        f'<div style="border:1px solid #E5E7EB;border-radius:10px;padding:14px;margin-bottom:14px">'
        f'<div style="font-size:15px;font-weight:800;color:#1F2937;margin-bottom:6px">{s.get("branch")}</div>'
        f'<div style="font-size:13px;color:#374151;margin-bottom:6px">'
        f'<b>{s.get("wished")}</b> of <b>{s.get("total")}</b> wished '
        f'<span style="color:{bar_color};font-weight:800">({pct}%)</span> · '
        f'<b style="color:#B91C1C">{s.get("pending")}</b> pending</div>'
        f'<div style="height:8px;background:#F3F4F6;border-radius:6px;overflow:hidden;max-width:520px">'
        f'<div style="height:8px;width:{pct}%;background:{bar_color}"></div></div>'
        f'<div style="font-size:11px;color:#6B7280;margin-top:6px">Wished by: {wishers}</div>'
        f'{pending_tbl}</div>'
    )


def _wrap(title: str, blocks: str) -> str:
    return (
        '<html><body style="font-family:Arial,sans-serif;color:#1F2937;line-height:1.55;padding:18px 0">'
        '<div style="max-width:640px;margin:0 auto">'
        '<h2 style="margin:0 0 4px;color:#9D174D">Nishka One · Daily Wishing Report</h2>'
        f'<div style="color:#6B7280;font-size:12px;margin-bottom:14px">{title} · {_now_uae().strftime("%d/%m/%Y %H:%M")} GST</div>'
        f'{blocks}'
        '<div style="color:#9CA3AF;font-size:11px;margin-top:16px;border-top:1px solid #E5E7EB;padding-top:10px">'
        'A customer is marked "wished" the moment the team taps Call or Wish in the CRM. '
        'Anyone still pending was not wished today — a quick belated message still delights them.</div>'
        '</div></body></html>'
    )


async def build_recipients() -> dict:
    """Compute today's per-store report and the per-director / oversight emails."""
    rep = await compute_wishing_report(None)
    stores = rep["stores"]
    recipients = []
    for s in stores:
        if s["total"] <= 0:
            continue
        did, em = await _director_for_branch(s["branch"])
        if not em:
            continue
        recipients.append({
            "email": em, "director_id": did, "branch": s["branch"], "kind": "director",
            "pending": s["pending"], "wished": s["wished"], "total": s["total"],
            "subject": f"[Nishka] {s['branch']} — {s['wished']}/{s['total']} customers wished today"
                       + (f", {s['pending']} pending" if s["pending"] else ""),
            "html": _wrap(f"{s['branch']} — today's greetings", _store_block(s)),
        })
    active_stores = [s for s in stores if s["total"] > 0]
    if active_stores:
        blocks = "".join(_store_block(s) for s in active_stores)
        tot = rep["totals"]
        for em in await _oversight_emails():
            recipients.append({
                "email": em, "kind": "oversight", "branch": "ALL",
                "pending": tot["pending"], "wished": tot["wished"], "total": tot["total"],
                "subject": f"[Nishka] Wishing roll-up — {tot['wished']}/{tot['total']} wished today, {tot['pending']} pending",
                "html": _wrap("All stores — today's greetings", blocks),
            })
    return {"totals": rep["totals"], "stores": stores, "recipients": recipients}


async def fire_report(force: bool = False) -> dict:
    day_key = _now_uae().strftime("%Y-%m-%d")
    settings = await get_crm_settings()
    cfg = settings.get("wishing_report") or {}
    if not (force or cfg.get("enabled", True)):
        return {"skipped": True, "reason": "wishing report disabled"}
    if not force and not await claim_fire(FIRE_LOG, "day_key", day_key):
        return {"skipped": True, "reason": "already fired/claimed today", "day_key": day_key}

    data = await build_recipients()
    if data["totals"]["total"] == 0:
        if not force:
            await record_fire_result(FIRE_LOG, "day_key", day_key, [], True, "no occasions today")
        return {"sent": 0, "total": 0, "reason": "no occasions today"}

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
    return {"sent": sent, "totals": data["totals"], "recipients": len(data["recipients"]), "failures": failures}


async def _loop():
    logger.info("[wishing-report] daily scheduler started")
    while True:
        try:
            settings = await get_crm_settings()
            cfg = settings.get("wishing_report") or {}
            hour = int(cfg.get("hour_uae", 21))
            now = _now_uae()
            if cfg.get("enabled", True) and now.hour == hour and now.minute < 3:
                await fire_report(force=False)
        except Exception as e:
            logger.warning(f"[wishing-report] loop error: {e}")
        await asyncio.sleep(60)


def start_wishing_report_scheduler():
    global _task
    if _task is None:
        try:
            _task = asyncio.get_event_loop().create_task(_loop())
        except RuntimeError:
            _task = asyncio.ensure_future(_loop())


@router.get("/preview")
async def wishing_report_preview(employee_id: str = Query(...)):
    """Admin: see exactly who would be emailed tonight and the per-store counts (no send)."""
    await _require_admin(employee_id)
    d = await build_recipients()
    return {
        "totals": d["totals"],
        "recipients": [{"email": r["email"], "kind": r["kind"], "branch": r.get("branch"),
                        "wished": r["wished"], "total": r["total"], "pending": r["pending"]} for r in d["recipients"]],
    }


@router.post("/send-now")
async def wishing_report_send_now(data: dict):
    """Admin: send the daily wishing report right now (suppressed in preview pod)."""
    await _require_admin(str(data.get("employee_id") or ""))
    return await fire_report(force=True)
