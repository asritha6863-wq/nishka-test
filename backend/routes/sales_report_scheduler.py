"""v213.125 — Daily Sales Report (PDF) dispatcher.

Emails (and WhatsApps a summary of) the turnover sales-report PDF for the
PREVIOUS full day. Configured from the centralized Email Settings page under
scheduler key 'sales_report' (fire-time, days/monthly-day, channels, recipients).

Scope is role-aware (user choice):
  • SuperAdmin / COO / Chairman / Admin, typed extra-emails, manual WhatsApp
    numbers          → WHOLE-COMPANY (all branches) PDF.
  • Directors / Managers (any branch-bound role) → only THEIR branch's PDF.

Channels:
  • Email  → PDF attached (reliable).
  • WhatsApp → short turnover/GP summary + a secure download link to the PDF
    (WhatsApp policy blocks arbitrary proactive media unless a doc-header template
    is approved; if `report_template_name` is set on the Engati config we send the
    real document, otherwise we send the summary + link).
"""
from helpers.resp_cache import cached  # pt.571
import os
import re
import base64
import secrets
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from database import db
from helpers.email_settings import (
    get_settings, get_scheduler, log_send, normalize_phone_intl,
)
from helpers.gp_expr import SAFE_GP_EXPR

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sales-report", tags=["Daily Sales Report"])

UAE_OFFSET = timedelta(hours=4)
CHECK_INTERVAL_SEC = 60
SALES_COL = "sales_invoices"
from helpers.fire_claim import claim_fire, already_fired, record_fire_result
from helpers.audit import log_audit

FIRE_LOG_COLLECTION = "sales_report_fire_log"
PDF_CACHE_COL = "sales_report_pdf_cache"
PUBLISH_COL = "sales_report_publish"          # pt.192 — human-gated send requests
# pt.293 — who may press "Send Daily Sales report" now lives in Email Settings
# (scheduler 'sales_report'.publish_manager_ids). Seeded with Tariq, Akhil, Javeed;
# the SuperAdmin account is always allowed.
PUBLISH_MANAGERS_DEFAULT = ["107", "192", "007"]
UPLOAD_NUDGE_LOG_COL = "sales_report_upload_nudge_log"   # pt.293 — "both files in, send?" reminder
UPLOAD_NUDGE_DEFAULT_MIN = 30
HO_EXCLUDE = ["HO", "HEAD OFFICE", "HEADOFFICE"]

_task = None


DELIVERY_STATUS_IDS = {"007"}   # pt.294 → pt.501: only 007 (+ superadmin role) see the Daily Sales WhatsApp send/read status


def _can_see_delivery(actor) -> bool:
    a = actor or {}
    return str(a.get("employee_id") or "") in DELIVERY_STATUS_IDS or (a.get("role") or "").lower() == "superadmin"


async def publish_manager_ids() -> list:
    cfg = await get_scheduler("sales_report")
    ids = [str(x).strip() for x in (cfg.get("publish_manager_ids") or []) if str(x).strip()]
    return ids or list(PUBLISH_MANAGERS_DEFAULT)


async def can_publish(employee_id) -> bool:
    eid = str(employee_id or "").strip()
    return bool(eid) and (eid.lower() == "superadmin" or eid in await publish_manager_ids())


async def _publish_people(ids: list) -> list:
    users = {u["employee_id"]: u async for u in db.users.find(
        {"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_active": 1})}
    return [{"employee_id": i, "name": (users.get(i) or {}).get("name") or i, "role": (users.get(i) or {}).get("role") or "",
             "is_active": (users.get(i) or {}).get("is_active") is not False} for i in ids]


async def _publish_denied(verb: str) -> str:
    names = ", ".join(f"{(p['name'] or '').split()[0].title()} ({p['employee_id']})" for p in await _publish_people(await publish_manager_ids()))
    return f"Only the Daily Sales report senders set in Email Settings — {names} — or Super Admin can {verb}."


def _now_uae() -> datetime:
    return datetime.utcnow() + UAE_OFFSET


def _yesterday_iso() -> str:
    return (_now_uae().date() - timedelta(days=1)).isoformat()


def _ddmmyyyy(iso: str) -> str:
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return iso


def _file_link(token: str) -> str | None:
    # pt.474 — the link must END IN .pdf: e& Nexus validates a DOCUMENT-header value by its extension and answers
    # TEMPLATE_PLACEHOLDER_CONTENT_INVALID otherwise (every daily report then fell back to Engati).
    base = (os.environ.get("PUBLIC_BASE_URL") or "").rstrip("/")
    return f"{base}/api/sales-report/file/{token}.pdf" if base else None


# ── Idempotency ──────────────────────────────────────────────────
async def _already_fired(day_key: str) -> bool:
    return await already_fired(FIRE_LOG_COLLECTION, "day_key", day_key)


async def _record_fire(day_key: str, recipients: list, success: bool, error: str = ""):
    await record_fire_result(FIRE_LOG_COLLECTION, "day_key", day_key, recipients, success, error)


# ── KPI for the summary (ties to the canonical GP formula) ───────
async def _day_kpis(day: str, branches: list) -> dict:
    match: dict = {"date": day, "branch": {"$nin": HO_EXCLUDE}}
    if branches:
        from routes.sales_dashboard import get_all_variants as _gav
        expanded: set = set()
        for b in branches:
            if b:
                expanded.update(_gav(str(b).strip().upper()))
        if expanded:
            match["branch"] = {"$in": list(expanded)}
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": None,
            "turnover": {"$sum": {"$ifNull": ["$net_amount", 0]}},
            "gp": {"$sum": SAFE_GP_EXPR},
            "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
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


# ── PDF cache (so WhatsApp can link to it) ───────────────────────
async def _cache_pdf(pdf_bytes: bytes, filename: str) -> str:
    token = secrets.token_urlsafe(16)
    await db[PDF_CACHE_COL].insert_one({
        "token": token,
        "filename": filename,
        "pdf_b64": base64.b64encode(pdf_bytes).decode(),
        "created_at": datetime.now(timezone.utc),
    })
    return token


@router.api_route("/file/{token}", methods=["GET", "HEAD"])
async def get_report_file(token: str):
    token = token[:-4] if token.lower().endswith(".pdf") else token  # pt.474 — links end in .pdf for Nexus/Meta
    doc = await db[PDF_CACHE_COL].find_one({"token": token}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Report not found or expired")
    pdf = base64.b64decode(doc["pdf_b64"])
    fn = doc.get("filename", "Sales_Report.pdf")
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{fn}"'})


# ── Recipient resolution (with role + branch scope) ──────────────
_GLOBAL_VIEW_ROLES = {"superadmin", "coo", "chairman", "hr", "md", "ceo"}


async def _resolve_scoped_recipients(cfg: dict) -> list:
    """Resolve a scheduler config's targeting into concrete recipients, each
    tagged with the EXACT branches their report should cover.

    Scope is resolved from the canonical branch helper
    (helpers.branch_scope.get_user_allowed_branches) — NOT the stale `users.branch`
    field (which is empty for every director, so the old code silently sent every
    director the whole-company report = wrong numbers + a privacy leak):
      • Global-view roles (superadmin/coo/chairman/hr/md/ceo), typed extra emails
        and manual WhatsApp numbers → WHOLE-COMPANY (all branches) report.
      • A store director/manager → a report covering ONLY the branch(es) they
        DIRECT / are assigned (e.g. 057 → MUSAFFAH+HAMDAN+SILVER-MUSSAFAH,
        012 → KARAMA). So each respective store director gets their own store.
      • A branch-restricted user with no resolvable branch is SKIPPED (never
        silently widened to all branches).
    """
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch as _nbr
    from helpers.alert_routing import stores_led_by
    from routes.sales_dashboard.core import get_inactive_branch_aliases
    inactive_norm = {_nbr(b) for b in await get_inactive_branch_aliases()}
    out: list = []
    seen: set = set()

    def _add(email, phone, branches, name=None, employee_id=None):
        branches = sorted(branches) if branches else []
        bkey = "|".join(branches)
        key = (email or "", phone or "", bkey)
        if key in seen:
            return
        seen.add(key)
        out.append({"email": email, "phone": phone,
                    "scope": "company" if not branches else "branch",
                    "branches": branches, "name": name, "employee_id": employee_id})

    # Typed extra emails → whole-company (leadership / external).
    for e in (cfg.get("recipients") or []):
        if isinstance(e, str) and "@" in e:
            _add(e.strip(), None, [])
    async def _branches_for(u: dict):
        """None = whole company · [] = nothing to send · [...] = only these ACTIVE stores.
        pt.293 — a store Director/Manager named in Branch Management gets ONLY the store(s) they lead there."""
        if (u.get("role") or "").lower() in _GLOBAL_VIEW_ROLES:
            return None
        led = await stores_led_by(u.get("employee_id"))
        allowed = sorted(led) if led else await get_user_allowed_branches(db, u.get("employee_id"))
        if allowed is None:
            return None
        return [b for b in allowed if _nbr(b) not in inactive_norm]

    eids = [str(x).strip() for x in (cfg.get("recipient_employee_ids") or []) if str(x).strip()]
    roles = [str(x).strip().lower() for x in (cfg.get("recipient_roles") or []) if str(x).strip()]
    proj = {"_id": 0, "employee_id": 1, "role": 1, "branch": 1, "name": 1,
            "email": 1, "work_email": 1, "mobile_number": 1, "is_active": 1}
    # Manual WhatsApp overrides → whole-company — pt.516: unless the number is a staff member's
    # (e.g. a store director) → that person's own store(s) only; already a named recipient → skipped.
    from helpers.email_settings import BLOCKED_REPORT_PHONES
    manual = [ph for ph in (normalize_phone_intl(p) for p in (cfg.get("whatsapp_recipients") or [])) if ph and ph not in BLOCKED_REPORT_PHONES]
    owners: dict = {}
    if manual:
        async for u in db.users.find({"is_active": {"$ne": False}, "mobile_number": {"$nin": [None, ""]}}, proj):
            ph = normalize_phone_intl(u.get("mobile_number"))
            if ph in manual:
                owners.setdefault(ph, u)
    for ph in manual:
        u = owners.get(ph)
        if not u:
            _add(None, ph, [])
            continue
        if u.get("employee_id") in eids or (u.get("role") or "").lower() in roles:
            continue
        br = await _branches_for(u)
        if br is None or br:
            _add(None, ph, br or [], name=u.get("name"), employee_id=u.get("employee_id"))
        else:
            logger.warning(f"[sales-report] skipping manual number of {u.get('employee_id')}: no active store in scope")

    if eids or roles:
        ors: list = []
        if eids:
            ors.append({"employee_id": {"$in": eids}})
        if roles:
            ors.append({"role": {"$in": roles}})
        async for u in db.users.find({"$or": ors}, proj):
            if u.get("is_active") is False:
                continue
            eid = u.get("employee_id")
            email = (u.get("work_email") or u.get("email") or "").strip() or None
            if email and "@" not in email:
                email = None
            phone = normalize_phone_intl(u.get("mobile_number"))
            if not email and not phone:
                continue
            br = await _branches_for(u)
            if br is None:
                _add(email, phone, [], name=u.get("name"), employee_id=eid)       # global view → whole company
            elif br:
                _add(email, phone, br, name=u.get("name"), employee_id=eid)       # store director/manager → their ACTIVE store(s)
            else:
                logger.warning(f"[sales-report] skipping {eid}: branch-restricted role with no active store in scope")
    return out


# ── Body builders ────────────────────────────────────────────────
def _margin(kpi: dict) -> float:
    return (kpi["gp"] / kpi["turnover"] * 100) if kpi.get("turnover") else 0.0


def _email_html(scope_name: str, day_disp: str, kpi: dict) -> str:
    return f"""<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;color:#111827;line-height:1.55;padding:18px 0">
  <div style="max-width:560px;margin:0 auto">
    <h2 style="margin:0 0 2px;color:#0F172A">Nishka One · Daily Sales Report</h2>
    <div style="color:#6B7280;font-size:12px;margin-bottom:12px">{scope_name} · {day_disp}</div>
    <table style="border-collapse:collapse;font-size:13px;width:100%;max-width:420px">
      <tr style="background:#0F172A;color:#fff"><th style="padding:8px 10px;text-align:left">Metric</th><th style="padding:8px 10px;text-align:right">Value</th></tr>
      <tr style="background:#F9FAFB"><td style="padding:7px 10px"><b>Turnover (AED)</b></td><td style="padding:7px 10px;text-align:right;font-family:monospace">{kpi['turnover']:,.0f}</td></tr>
      <tr><td style="padding:7px 10px"><b>Gross Profit (AED)</b></td><td style="padding:7px 10px;text-align:right;font-family:monospace">{kpi['gp']:,.0f}</td></tr>
      <tr style="background:#F9FAFB"><td style="padding:7px 10px"><b>Profit Margin</b></td><td style="padding:7px 10px;text-align:right;font-family:monospace">{_margin(kpi):.1f}%</td></tr>
      <tr><td style="padding:7px 10px"><b>Bills</b></td><td style="padding:7px 10px;text-align:right;font-family:monospace">{kpi['bills']:,.0f}</td></tr>
    </table>
    <p style="margin:14px 0 0">The full turnover breakdown (purity, targets, salespeople, trend) is attached as a PDF.</p>
    <div style="color:#9CA3AF;font-size:11px;margin-top:20px;border-top:1px solid #E5E7EB;padding-top:10px">Automated daily report · Nishka One · Generated {_now_uae().strftime('%d/%m/%Y %H:%M')} GST.</div>
  </div></body></html>"""


def _wa_text(scope_name: str, day_disp: str, kpi: dict, link: str | None) -> str:
    # IMPORTANT: WhatsApp/Meta REJECTS template body-variable values that contain
    # newlines (\n), tabs, or >4 consecutive spaces — the message is "accepted" by
    # Engati but silently never delivered (shows a pending clock in ConnectPanels).
    # So this MUST stay a single line, using " | " / " · " separators (same fix as
    # the walk-in report, v213.189). Do NOT reintroduce \n here.
    t = (f"*Nishka Daily Sales* — {scope_name} · {day_disp} | "
         f"Turnover: \u0110 {kpi['turnover']:,.0f} | "
         f"Gross Profit: \u0110 {kpi['gp']:,.0f} ({_margin(kpi):.1f}%) | "
         f"Bills: {kpi['bills']:,.0f}")
    t += (f" | Full PDF report: {link}" if link else " | Full PDF report has been emailed to you.")
    return t


async def _send_whatsapp(phone: str, text: str, link: str | None, filename: str) -> dict:
    """Prefer a real document attachment when a doc-header template is configured
    on the WhatsApp channel (`report_template_name`); otherwise send summary + link.
    pt.471 — every attempt is written to `whatsapp_send_log` with the provider that carried it
    (nexus / engati) so the Delivery boards can say "via Nexus" / "via Engati"."""
    try:
        from routes.whatsapp_engati import get_engati_config, send_engati_document
        cfg = await get_engati_config()
        doc_tmpl = (cfg or {}).get("report_template_name")
        if cfg and doc_tmpl and link:
            res = await send_engati_document(phone, link, filename, text, template_name=doc_tmpl, config=cfg)
            if res.get("success") and not res.get("provider"):
                res["provider"] = "engati"
            try:
                from routes.whatsapp_delivery import log_send as _wa_log
                await _wa_log(phone, text, res, "routes.sales_report_scheduler", {"module": "routes.sales_report_scheduler", "kind": "daily_sales_report_pdf"})
            except Exception as e:  # noqa: BLE001
                logger.warning("[sales-report] send log failed: %s", e)
            return res
    except Exception as e:
        logger.warning(f"[sales-report] doc WhatsApp failed, falling back to text+link: {e}")
    from routes.whatsapp_service import send_whatsapp_text
    res = await send_whatsapp_text(phone, text, context={"kind": "daily_sales_report_text"})
    if res.get("success") and not res.get("provider"):
        res["provider"] = "engati"
    return res


def _mask_phone(phone) -> str:
    p = str(phone or "")
    if len(p) <= 5:
        return p
    return p[:4] + "•" * (len(p) - 7) + p[-3:]


async def _seed_wa_sent(phone: str):
    """Record a baseline 'sent' (accepted-by-Engati) receipt so the recipient
    delivery-check has a row that a later delivered/read callback will upgrade."""
    try:
        from routes.whatsapp_engati import record_delivery_status, _norm_wa_phone
        await record_delivery_status({
            "phone": _norm_wa_phone(phone), "wamid": None, "status": "sent",
            "status_at": datetime.now(timezone.utc), "error": None,
        })
    except Exception as e:
        logger.warning(f"[sales-report] seed WA receipt failed: {e}")


def _alert_email_html(day_disp: str, flagged: list) -> str:
    items = "".join(
        f"<li style='margin:3px 0'><b>{f['name']}</b>"
        + (f" (#{f['employee_id']})" if f.get('employee_id') else "")
        + f" — {f['phone_masked']} · <span style='color:#B45309'>{f['status']}</span></li>"
        for f in flagged)
    return f"""<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;color:#111827;line-height:1.55;padding:16px 0">
  <div style="max-width:560px;margin:0 auto">
    <h2 style="margin:0 0 4px;color:#B91C1C">⚠ Daily Sales Report — delivery issue</h2>
    <div style="color:#6B7280;font-size:12px;margin-bottom:12px">Report for {day_disp} · Nishka One</div>
    <p style="margin:0 0 8px">{len(flagged)} leader(s) have <b>not confirmed receiving</b> today's WhatsApp sales report:</p>
    <ul style="margin:0 0 12px;padding-left:18px">{items}</ul>
    <p style="margin:0;color:#374151;font-size:13px">Open the portal → <b>Email Settings → Check recipients</b> to review, or use <b>Send test to #</b> to re-send to a single number.</p>
    <div style="color:#9CA3AF;font-size:11px;margin-top:18px;border-top:1px solid #E5E7EB;padding-top:10px">Automated delivery watch · Nishka One · {_now_uae().strftime('%d/%m/%Y %H:%M')} GST.</div>
  </div></body></html>"""


async def _alert_recipients(cfg: dict) -> list:
    """Who to ping when a report isn't delivered. Configurable via
    `delivery_alert_ids` (employee ids); defaults to the owner (007)."""
    ids = [str(x).strip() for x in (cfg.get("delivery_alert_ids") or ["007"]) if str(x).strip()]
    out = []
    if ids:
        proj = {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1, "work_email": 1, "email": 1}
        async for u in db.users.find({"employee_id": {"$in": ids}}, proj):
            em = (u.get("work_email") or u.get("email") or "").strip() or None
            if em and "@" not in em:
                em = None
            out.append({"employee_id": u.get("employee_id"), "name": u.get("name"),
                        "mobile": normalize_phone_intl(u.get("mobile_number")), "email": em})
    return out


async def _today_fire_since() -> str | None:
    """ISO timestamp (UTC, minus a 5-min buffer) of when TODAY's report fired —
    used to scope delivery receipts to the CURRENT day's send so a stale
    delivered/read from a previous day can't mask a fresh undelivered one."""
    day_key = _now_uae().strftime("%Y-%m-%d")
    fire = await db[FIRE_LOG_COLLECTION].find_one({"day_key": day_key})
    ran = (fire or {}).get("ran_at") or (fire or {}).get("claimed_at")
    if not ran:
        return None
    if getattr(ran, "tzinfo", None) is None:
        ran = ran.replace(tzinfo=timezone.utc)
    return (ran - timedelta(minutes=5)).isoformat()


async def _mark_delivery_audited(day_key: str, note: str):
    await db[FIRE_LOG_COLLECTION].update_one(
        {"day_key": day_key},
        {"$set": {"delivery_audit_done": True,
                  "delivery_audit_at": datetime.now(timezone.utc),
                  "delivery_audit_note": note}},
        upsert=True)


async def _run_delivery_audit(force: bool = False) -> dict:
    """Some minutes after the Daily Sales Report fires, check TRUE WhatsApp
    delivery for each recipient and ping the alert recipients (once/day) if
    anyone hasn't received it. Only meaningful once delivery receipts flow
    (ConnectPanels webhook configured); otherwise it stays quiet."""
    cfg = await get_scheduler("sales_report")
    if not force and not cfg.get("delivery_alert_enabled", True):
        return {"skipped": True, "reason": "delivery alert disabled"}

    day_key = _now_uae().strftime("%Y-%m-%d")
    fire = await db[FIRE_LOG_COLLECTION].find_one({"day_key": day_key})
    if not force:
        if not fire or not fire.get("success"):
            return {"skipped": True, "reason": "report not sent yet today"}
        if fire.get("delivery_audit_done"):
            return {"skipped": True, "reason": "already audited today"}
        offset = int(cfg.get("delivery_alert_offset_min") or 45)
        ran = fire.get("ran_at")
        if ran:
            if ran.tzinfo is None:
                ran = ran.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) < ran + timedelta(minutes=offset):
                return {"skipped": True, "reason": "waiting for delivery window"}

    channels = cfg.get("channels") or {}
    if not channels.get("whatsapp", False):
        if not force:
            await _mark_delivery_audited(day_key, "whatsapp channel off")
        return {"audited": True, "reason": "whatsapp channel off", "flagged": [], "alerted": False}

    from routes.whatsapp_engati import latest_status_for_phone, DELIVERY_RECEIPTS_COLLECTION
    # pt.266 — only REAL provider callbacks count as "receipts flowing". The
    # baseline 'sent' rows we seed ourselves on every send (wamid None) do not;
    # counting them made every recipient look undelivered 45 min after each
    # send → a daily false "NOT confirmed" alert → leaders re-sent the report
    # → duplicate WhatsApp messages.
    from routes.whatsapp_engati import real_receipts_count
    receipts_total = await real_receipts_count(30)
    if receipts_total == 0:
        if not force:
            await _mark_delivery_audited(day_key, "receipts_inactive")
        return {"audited": True, "receipts_active": False, "flagged": [], "alerted": False,
                "note": "Delivery receipts aren't flowing yet — e& Nexus must switch on message-status updates (delivered / read) for our WhatsApp number to enable this alert."}

    recips = await _resolve_scoped_recipients(cfg)
    since = await _today_fire_since()
    flagged = []
    for rc in recips:
        phone = rc.get("phone")
        if not phone:
            continue
        rec = await latest_status_for_phone(phone, since)
        st = (rec or {}).get("status") or "awaiting"
        if st not in ("delivered", "read"):
            flagged.append({"name": rc.get("name") or "(recipient)",
                            "employee_id": rc.get("employee_id"),
                            "phone_masked": _mask_phone(phone), "status": st})

    if not flagged:
        if not force:
            await _mark_delivery_audited(day_key, "all_delivered")
        return {"audited": True, "receipts_active": True, "flagged": [], "alerted": False,
                "note": "All WhatsApp recipients confirmed delivered/read. 🎉"}

    day_disp = _ddmmyyyy(_yesterday_iso())
    targets = await _alert_recipients(cfg)
    names_line = "; ".join(f"{f['name']} ({f['phone_masked']}, {f['status']})" for f in flagged)
    wa_msg = (f"⚠ Nishka Daily Sales delivery alert · report for {day_disp} — "
              f"{len(flagged)} leader(s) have NOT confirmed receiving today's WhatsApp report: {names_line}. "
              f"Open the portal → Email Settings → Check recipients to review / re-send.")
    email_html = _alert_email_html(day_disp, flagged)

    alerted = False
    suppressed = False
    for t in targets:
        if t.get("mobile"):
            try:
                res = await _send_whatsapp(t["mobile"], wa_msg, None, "")
                if res.get("suppressed"):
                    suppressed = True
                elif res.get("success"):
                    alerted = True
            except Exception as e:
                logger.warning(f"[delivery-audit] alert WA failed: {e}")
        if t.get("email"):
            try:
                from routes.email_service import send_email
                r = await send_email([t["email"]],
                                     f"⚠ Nishka — Daily Sales report NOT delivered to {len(flagged)} leader(s)",
                                     email_html)
                if r.get("success"):
                    alerted = True
            except Exception as e:
                logger.warning(f"[delivery-audit] alert email failed: {e}")

    await log_send(scheduler_key="sales_report", status="ok" if (alerted or suppressed) else "failed",
                   recipient="Delivery alert → " + (", ".join(
                       (t.get("name") or t.get("email") or t.get("mobile") or "?") for t in targets) or "(none)"),
                   subject="Daily Sales delivery alert",
                   error="" if (alerted or suppressed) else "no alert channel succeeded")
    if not force:
        await _mark_delivery_audited(day_key, f"alerted {len(flagged)} undelivered")
    return {"audited": True, "receipts_active": True, "flagged": flagged, "alerted": alerted,
            "suppressed": suppressed,
            "alert_recipients": [(t.get("name") or t.get("email") or t.get("mobile")) for t in targets],
            "message_preview": wa_msg}


# ── Fire ─────────────────────────────────────────────────────────
async def fire_sales_report(force: bool = False) -> dict:
    day_key = _now_uae().strftime("%Y-%m-%d")
    if not force and await _already_fired(day_key):
        return {"skipped": True, "reason": "already fired today", "day_key": day_key}

    cfg = await get_scheduler("sales_report")
    if not (force or cfg.get("enabled", False)):
        return {"skipped": True, "reason": "scheduler disabled"}

    channels = cfg.get("channels") or {"email": True, "whatsapp": False}
    do_email = bool(channels.get("email", True))
    do_whatsapp = bool(channels.get("whatsapp", False))

    recips = await _resolve_scoped_recipients(cfg)
    if not recips:
        return {"skipped": True, "reason": "no recipients configured"}

    yday = _yesterday_iso()
    yday_disp = _ddmmyyyy(yday)

    # A.a — skip "empty" days: if yesterday's sales Excel hasn't been imported
    # yet, don't send an AED-0 report. We deliberately do NOT record the fire, so
    # the loop keeps re-polling and the report goes out automatically the moment
    # the data lands. (force=True manual sends bypass this skip.)
    if not force and await db[SALES_COL].count_documents({"date": yday}) == 0:
        return {"skipped": True, "reason": f"no sales data for {yday} yet — will auto-retry", "day": yday}

    # Atomic claim — race-safe across the (now wider) retry window AND across the
    # preview + production pods (shared DB). Loser skips → no double-send.
    if not force and not await claim_fire(FIRE_LOG_COLLECTION, "day_key", day_key):
        return {"skipped": True, "reason": "already claimed (concurrent fire)", "day_key": day_key}

    # Build each distinct scope's PDF once, then fan out.
    from routes.scheduled_reports import build_pdf_for_job, _send_email_with_pdf
    pdf_cache: dict = {}

    async def _get_scope(scope_key: str, branches: list, scope_name: str):
        if scope_key in pdf_cache:
            return pdf_cache[scope_key]
        job = {"period": "custom", "from_date": yday, "to_date": yday,
               "label": f"Daily Sales · {scope_name} · {yday_disp}", "branches": branches}
        pdf_bytes, _pi = await build_pdf_for_job(job)
        kpi = await _day_kpis(yday, branches)
        sn = "AllBranches" if not branches else "_".join(b.replace(" ", "") for b in branches)[:60]
        filename = f"Sales_Report_{yday.replace('-', '')}_{sn}.pdf"
        token = await _cache_pdf(pdf_bytes, filename)
        pdf_cache[scope_key] = (pdf_bytes, filename, kpi, token, scope_name)
        return pdf_cache[scope_key]

    sent = 0
    wa_sent = 0
    failures: list = []
    wa_failures: list = []
    wa_results: list = []  # pt.192 — per-recipient WhatsApp receipt

    for rc in recips:
        branches = rc.get("branches") or []
        if not branches:
            scope_key, scope_name = "__company__", "All Branches"
        else:
            scope_key, scope_name = "branch::" + "|".join(branches), ", ".join(branches)
        try:
            pdf_bytes, filename, kpi, token, scope_name = await _get_scope(scope_key, branches, scope_name)
        except Exception as e:
            logger.exception(f"[sales-report] PDF build failed for {scope_key}: {e}")
            failures.append({"recipient": rc.get("email") or rc.get("phone"), "error": f"PDF build: {e}"})
            continue

        if do_email and rc.get("email"):
            subject = f"Nishka — Daily Sales Report ({scope_name}) · {yday_disp}"
            html = _email_html(scope_name, yday_disp, kpi)
            try:
                res = await _send_email_with_pdf([rc["email"]], subject, html, pdf_bytes, filename)
                ok = bool(res.get("success"))
                await log_send(scheduler_key="sales_report", status="ok" if ok else "failed",
                               recipient=rc["email"], subject=subject,
                               error="" if ok else str(res.get("error")))
                if ok:
                    sent += 1
                else:
                    failures.append({"recipient": rc["email"], "error": res.get("error")})
            except Exception as e:
                await log_send(scheduler_key="sales_report", status="failed",
                               recipient=rc["email"], subject=subject, error=str(e))
                failures.append({"recipient": rc["email"], "error": str(e)})

        if do_whatsapp and rc.get("phone"):
            link = _file_link(token)
            wa_text = _wa_text(scope_name, yday_disp, kpi, link)
            disp_name = rc.get("name") or rc.get("phone")
            try:
                res = await _send_whatsapp(rc["phone"], wa_text, link, filename)
                ok = bool(res.get("success"))
                suppressed = bool(res.get("suppressed"))
                provider = res.get("provider") if ok else None
                await log_send(scheduler_key="sales_report", status="ok" if ok else "failed",
                               recipient=f"WA {rc['phone']}", subject="Daily Sales Report",
                               error="" if ok else str(res.get("error")), provider=provider)
                if ok:
                    wa_sent += 1
                    await _seed_wa_sent(rc["phone"])
                    wa_results.append({"name": disp_name, "phone": rc["phone"], "status": "sent", "provider": provider})
                elif suppressed:
                    wa_results.append({"name": disp_name, "phone": rc["phone"], "status": "suppressed"})
                else:
                    wa_failures.append({"recipient": rc["phone"], "error": res.get("error")})
                    wa_results.append({"name": disp_name, "phone": rc["phone"], "status": "failed",
                                       "error": str(res.get("error") or res.get("reason") or "failed")})
            except Exception as e:
                await log_send(scheduler_key="sales_report", status="failed",
                               recipient=f"WA {rc['phone']}", subject="Daily Sales Report", error=str(e))
                wa_failures.append({"recipient": rc["phone"], "error": str(e)})
                wa_results.append({"name": disp_name, "phone": rc["phone"], "status": "failed", "error": str(e)})

    success = (sent > 0 or wa_sent > 0) and not failures and not wa_failures
    await _record_fire(day_key, [r.get("email") or f"WA {r.get('phone')}" for r in recips], success,
                       "; ".join(f["error"] for f in (failures + wa_failures) if f.get("error")))
    return {"sent": sent, "whatsapp_sent": wa_sent, "failures": failures,
            "whatsapp_failures": wa_failures, "wa_results": wa_results,
            "day": yday, "scopes": list(pdf_cache.keys()), "force": force}


# ── pt.192 — Human-gated publishing ──────────────────────────────
# The Daily Sales report used to auto-fire the moment the day's Excel first
# landed (after fire_time). Because Tariq uploads the Diamond and Gold files
# separately + runs "Fix Everything", the report went out on the FIRST
# (partial) file with a wrong turnover. It now fires ONLY when an authorized
# admin confirms completion: 'send_now' fires immediately; 'send_later' (or a
# cancel of the confirm dialog) schedules a 5-minute grace fire that the loop
# processes below. This survives restarts (state lives in Mongo).
class ConfirmSendBody(BaseModel):
    action: str  # 'send_now' | 'send_later'
    requested_by: str | None = None
    requested_by_name: str | None = None
    delay_minutes: int | None = 5
    resend: bool | None = False  # pt.266 — explicit "yes, send it AGAIN today"
    force_incomplete: bool | None = False  # pt.276 — explicit "send even though a file is missing"


async def report_readiness(day: str | None = None) -> dict:
    """pt.276 — the Daily Sales report covers BOTH files. Ready only when yesterday
    has rows from the Gold file AND the Diamond/Stone file (uploads are per file)."""
    yday = day or _yesterday_iso()
    gold = await db[SALES_COL].count_documents({"date": yday, "file_type": "gold"})
    diamond = await db[SALES_COL].count_documents({"date": yday, "file_type": "diamond_stone"})
    missing = [n for n, c in (("Gold", gold), ("Diamond/Stone", diamond)) if c == 0]
    last_by_type: dict = {}
    async for u in db["excel_uploads"].find({"file_type": {"$in": ["gold", "diamond_stone"]}}, {"_id": 0, "file_type": 1, "created_at": 1, "created_by": 1, "date_range": 1}).sort("created_at", -1).limit(20):
        last_by_type.setdefault(u["file_type"], u)
    return {
        "day": yday, "day_display": _ddmmyyyy(yday), "ready": not missing,
        "gold_rows": gold, "diamond_rows": diamond, "missing": missing,
        "last_uploads": last_by_type,
        "message": (f"Daily Sales report for {_ddmmyyyy(yday)} is ready — Gold ({gold} rows) and Diamond/Stone ({diamond} rows) both uploaded."
                    if not missing else
                    f"Not ready for {_ddmmyyyy(yday)}: {' and '.join(missing)} file{'s' if len(missing) > 1 else ''} not uploaded yet"
                    + (f" (Gold {gold} rows" if gold else "") + (f", Diamond/Stone {diamond} rows" if diamond and gold else (f" (Diamond/Stone {diamond} rows" if diamond else ""))
                    + (")" if (gold or diamond) else "") + ". Upload the missing file and run Fix Everything before sending."),
    }


@router.get("/readiness")
async def get_report_readiness(day: str | None = None):
    """Both-files check for yesterday (or `day`=YYYY-MM-DD to inspect another date)."""
    return await report_readiness(day if day and len(day) == 10 else None)


class PublishActionBody(BaseModel):
    requested_by: str | None = None
    requested_by_name: str | None = None


async def _run_and_record(day_key: str):
    """Run the report send and persist a per-recipient receipt on the publish
    doc. Called as a BACKGROUND task (send_now) or by the grace-timer loop
    (send_later) so a ~40s PDF build never blocks the request/event loop path."""
    try:
        res = await fire_sales_report(force=True)
        await db[PUBLISH_COL].update_one(
            {"day_key": day_key},
            {"$set": {"status": "sent", "sent_at": _now_uae().isoformat(),
                      "wa_results": res.get("wa_results", []),
                      "whatsapp_sent": res.get("whatsapp_sent", 0),
                      "recipients_total": len(res.get("wa_results", [])),
                      "result_day": res.get("day")}},
            upsert=True,
        )
        logger.info(f"[sales-report] send complete (day {day_key}, wa_sent={res.get('whatsapp_sent')})")
        return res
    except Exception as e:
        logger.exception(f"[sales-report] send failed (day {day_key}): {e}")
        await db[PUBLISH_COL].update_one(
            {"day_key": day_key},
            {"$set": {"status": "error", "error": str(e), "sent_at": _now_uae().isoformat()}},
            upsert=True,
        )


@router.post("/confirm-send")
async def confirm_send_daily_report(body: ConfirmSendBody):
    rb = (body.requested_by or "").strip()
    if rb and not await can_publish(rb):
        raise HTTPException(status_code=403, detail=await _publish_denied("send the Daily Sales report"))
    now = _now_uae()
    day_key = now.strftime("%Y-%m-%d")

    # pt.276 — never send a half-day report: both the Gold and the Diamond/Stone
    # files must be in for yesterday, unless the sender explicitly overrides.
    if body.action in ("send_now", "send_later") and not body.force_incomplete:
        ready = await report_readiness()
        if not ready["ready"]:
            raise HTTPException(status_code=409, detail={"code": "data_incomplete", "message": ready["message"],
                                                         "missing": ready["missing"], "day": ready["day_display"],
                                                         "gold_rows": ready["gold_rows"], "diamond_rows": ready["diamond_rows"]})
    elif body.force_incomplete:
        ready = await report_readiness()
        if not ready["ready"]:
            await log_audit(employee_id=rb or "system", action="daily_sales_report_forced_incomplete",
                            details=f"Daily Sales report for {ready['day_display']} {body.action} by {body.requested_by_name or rb} although {' and '.join(ready['missing'])} file(s) missing")

    if body.action == "send_now":
        # pt.266 — duplicate guard: the report already went out today (or is
        # going out right now) → refuse unless the caller explicitly re-sends.
        pub = await db[PUBLISH_COL].find_one({"day_key": day_key}, {"_id": 0})
        if pub and pub.get("status") == "sending":
            try:
                started = datetime.fromisoformat(pub.get("started_at"))
            except Exception:
                started = now - timedelta(hours=1)
            if now - started < timedelta(minutes=3):
                raise HTTPException(status_code=409, detail={
                    "code": "sending_in_progress",
                    "message": f"The Daily Sales report is being sent right now (started {started.strftime('%H:%M')} by {pub.get('requested_by_name') or pub.get('requested_by') or 'an admin'}). Please wait for the delivery receipt."})
        fire = await db[FIRE_LOG_COLLECTION].find_one({"day_key": day_key})
        if fire and fire.get("success") and not body.resend:
            ran = fire.get("ran_at")
            if ran is not None and getattr(ran, "tzinfo", None) is None:
                ran = ran.replace(tzinfo=timezone.utc)
            ran_uae = (ran + UAE_OFFSET).strftime("%H:%M") if ran else "earlier today"
            n = len(fire.get("recipients") or [])
            raise HTTPException(status_code=409, detail={
                "code": "already_sent_today",
                "message": f"Today's Daily Sales report was already sent at {ran_uae} (UAE) to {n} recipient{'s' if n != 1 else ''}"
                           + (f" by {pub.get('requested_by_name') or pub.get('requested_by')}" if pub and pub.get("requested_by") else "")
                           + ". Sending again will deliver a DUPLICATE WhatsApp to every leader.",
                "already_sent_at": ran_uae, "recipients": n})
        # Non-blocking: mark 'sending', run the build in the background, and let
        # the client poll /publish-status for the delivery receipt.
        await db[PUBLISH_COL].update_one(
            {"day_key": day_key},
            {"$set": {"day_key": day_key, "status": "sending", "requested_by": rb,
                      "requested_by_name": body.requested_by_name or rb,
                      "started_at": now.isoformat(), "resend": bool(body.resend),
                      "send_count": int((pub or {}).get("send_count") or 0) + 1},
             "$unset": {"fire_after": "", "wa_results": "", "error": ""}},
            upsert=True,
        )
        if body.resend:
            await log_audit(employee_id=rb or "system", action="daily_sales_report_resent",
                            details=f"Daily Sales report RE-SENT for {day_key} by {body.requested_by_name or rb} (send #{int((pub or {}).get('send_count') or 0) + 1})")
        asyncio.create_task(_run_and_record(day_key))
        return {"status": "sending", "day_key": day_key, "resend": bool(body.resend)}

    if body.action == "send_later":
        delay = max(1, int(body.delay_minutes or 5))
        fire_after = now + timedelta(minutes=delay)
        await db[PUBLISH_COL].update_one(
            {"day_key": day_key},
            {"$set": {"day_key": day_key, "status": "pending", "fire_after": fire_after.isoformat(),
                      "requested_by": rb, "requested_by_name": body.requested_by_name or rb,
                      "created_at": now.isoformat()},
             "$unset": {"wa_results": "", "error": ""}},
            upsert=True,
        )
        return {"status": "scheduled", "fire_after": fire_after.isoformat(), "delay_minutes": delay}

    raise HTTPException(status_code=400, detail="action must be 'send_now' or 'send_later'")


@router.post("/cancel-send")
async def cancel_send_daily_report(body: PublishActionBody):
    """Stop a scheduled (5-min grace) send before it fires."""
    rb = (body.requested_by or "").strip()
    if rb and not await can_publish(rb):
        raise HTTPException(status_code=403, detail=await _publish_denied("stop the Daily Sales report"))
    day_key = _now_uae().strftime("%Y-%m-%d")
    rec = await db[PUBLISH_COL].find_one({"day_key": day_key})
    if not rec or rec.get("status") != "pending":
        raise HTTPException(status_code=400, detail="There is no scheduled send to stop.")
    await db[PUBLISH_COL].update_one(
        {"day_key": day_key},
        {"$set": {"status": "canceled", "canceled_by": rb,
                  "canceled_by_name": body.requested_by_name or rb,
                  "canceled_at": _now_uae().isoformat()},
         "$unset": {"fire_after": ""}},
    )
    return {"status": "canceled"}


@router.get("/publish-status")
async def publish_status():
    day_key = _now_uae().strftime("%Y-%m-%d")
    rec = await db[PUBLISH_COL].find_one({"day_key": day_key}, {"_id": 0})
    return {"day_key": day_key, "already_fired": await _already_fired(day_key), "publish": rec}


@router.get("/publish-managers")
async def get_publish_managers(request: Request):
    """pt.293 — who may press Send (from Email Settings) + whether the caller may."""
    from helpers.session_auth import current_actor
    ids = await publish_manager_ids()
    actor = current_actor(request) or {}
    return {"ids": ids, "people": await _publish_people(ids),
            "can_send": await can_publish(actor.get("employee_id")),
            "default_ids": list(PUBLISH_MANAGERS_DEFAULT)}


def _parse_dt(v):
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


async def _run_upload_nudge(force: bool = False, dry_run: bool = False) -> dict:
    """pt.293 — once BOTH sales files for yesterday are in and nobody has pressed
    Send within `upload_nudge_minutes` of the second file, WhatsApp + in-app the
    uploader ("both files in — send the report?"). Falls back to the publish
    allow-list when the uploader can't send. Once per day."""
    cfg = await get_scheduler("sales_report")
    if not force and cfg.get("upload_nudge_enabled", True) is False:
        return {"skipped": True, "reason": "disabled"}
    minutes = int(cfg.get("upload_nudge_minutes") or UPLOAD_NUDGE_DEFAULT_MIN)
    now = _now_uae()
    day_key = now.strftime("%Y-%m-%d")
    log = await db[UPLOAD_NUDGE_LOG_COL].find_one({"day_key": day_key}, {"_id": 0})
    if log and log.get("done") and not force:
        return {"skipped": True, "reason": "already nudged today", "log": log}
    if await _already_fired(day_key):
        return {"skipped": True, "reason": "report already sent today"}
    pub = await db[PUBLISH_COL].find_one({"day_key": day_key}, {"_id": 0, "status": 1})
    if pub and pub.get("status") in ("sending", "pending"):
        return {"skipped": True, "reason": f"send already {pub['status']}"}
    ready = await report_readiness()
    if not ready["ready"]:
        return {"skipped": True, "reason": "files incomplete", "missing": ready["missing"]}
    yday = ready["day"]
    latest: dict = {}
    async for u in db["excel_uploads"].find(
        {"file_type": {"$in": ["gold", "diamond_stone"]}, "date_range.from": {"$lte": yday}, "date_range.to": {"$gte": yday}},
        {"_id": 0, "file_type": 1, "created_at": 1, "created_by": 1, "file_name": 1},
    ).sort("created_at", -1):
        latest.setdefault(u["file_type"], u)
    if len(latest) < 2:
        return {"skipped": True, "reason": "upload records not found for both files"}
    second = max(latest.values(), key=lambda u: _parse_dt(u.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc))
    at = _parse_dt(second.get("created_at"))
    due_at = (at + timedelta(minutes=minutes)) if at else None
    if not force and due_at and datetime.now(timezone.utc) < due_at:
        return {"skipped": True, "reason": "within grace window", "due_at_uae": (due_at + UAE_OFFSET).strftime("%H:%M"),
                "second_file": second.get("file_name"), "uploader": second.get("created_by")}
    uploader = str(second.get("created_by") or "").strip()
    managers = await publish_manager_ids()
    targets = [uploader] if uploader and uploader in managers else list(managers)
    base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
    link = f"{base}/api/portal?page=sales-analysis"
    text = (f"Nishka One: both sales files for {ready['day_display']} are in (Gold {ready['gold_rows']} rows · "
            f"Diamond/Stone {ready['diamond_rows']} rows) but the Daily Sales report hasn't been sent yet. "
            f"Open Sales Analysis and press Send Daily Sales Report: {link}")
    people = await _publish_people(targets)
    if dry_run:
        return {"dry_run": True, "would_nudge": people, "uploader": uploader, "second_file": second.get("file_name"),
                "second_file_at_uae": (at + UAE_OFFSET).strftime("%d/%m/%Y %H:%M") if at else None, "minutes": minutes, "message": text}
    from helpers.notifications import create_notification
    from routes.whatsapp_service import send_whatsapp_text
    results = []
    for p in people:
        eid = p["employee_id"]
        try:
            await create_notification(title="Send the Daily Sales report?", message=text, notification_type="sales_report_upload_nudge",
                                      recipient_employee_id=eid, reference_type="sales_report", reference_id=day_key)
        except Exception as e:
            logger.warning(f"[sales-report] upload nudge in-app failed for {eid}: {e}")
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "mobile_number": 1})
        phone = normalize_phone_intl((u or {}).get("mobile_number"))
        wa = "no mobile"
        if phone:
            try:
                res = await send_whatsapp_text(phone, text)
                wa = "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])
            except Exception as e:
                wa = f"failed: {e}"[:80]
        results.append({**p, "whatsapp": wa})
    await db[UPLOAD_NUDGE_LOG_COL].update_one(
        {"day_key": day_key},
        {"$set": {"day_key": day_key, "done": True, "ran_at": now.isoformat(), "uploader": uploader, "second_file": second.get("file_name"),
                  "minutes": minutes, "results": results, "manual": bool(force)}},
        upsert=True,
    )
    logger.info(f"[sales-report] upload nudge → {[r['employee_id'] for r in results]}")
    return {"nudged": results, "uploader": uploader, "second_file": second.get("file_name")}


@router.get("/upload-nudge/preview")
async def upload_nudge_preview(request: Request):
    """Dry-run of the 'both files in — send?' reminder (who would be pinged right now, or why not)."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request) or {}
    if not actor or not ((await can_publish(actor.get("employee_id"))) or actor_rank(actor) >= 1000):
        raise HTTPException(403, await _publish_denied("preview the upload reminder"))
    res = await _run_upload_nudge(force=True, dry_run=True)
    res["status_now"] = await _run_upload_nudge(force=False, dry_run=True)
    res["today_log"] = await db[UPLOAD_NUDGE_LOG_COL].find_one({"day_key": _now_uae().strftime("%Y-%m-%d")}, {"_id": 0})
    return res


async def _process_pending_publish():
    """Fire any 'send_later' request whose 5-minute grace window has elapsed."""
    pend = await db[PUBLISH_COL].find_one({"status": "pending"})
    if not pend:
        return
    try:
        due = datetime.fromisoformat(pend.get("fire_after")) <= _now_uae()
    except Exception:
        due = True
    if not due:
        return
    day_key = pend.get("day_key") or _now_uae().strftime("%Y-%m-%d")
    if await _already_fired(day_key):
        await db[PUBLISH_COL].update_one({"_id": pend["_id"]},
            {"$set": {"status": "sent", "note": "already fired", "sent_at": _now_uae().isoformat()}})
        return
    await db[PUBLISH_COL].update_one({"_id": pend["_id"]},
        {"$set": {"status": "sending", "started_at": _now_uae().isoformat()}})
    await _run_and_record(day_key)


# ── Loop + lifecycle ─────────────────────────────────────────────
async def _loop():
    logger.info("[sales-report] scheduler loop started (1-minute polling)")
    # TTL: auto-purge cached PDFs after 14 days.
    try:
        await db[PDF_CACHE_COL].create_index("created_at", expireAfterSeconds=14 * 24 * 3600)
    except Exception as e:
        logger.warning(f"[sales-report] TTL index create skipped: {e}")
    while True:
        try:
            # pt.192 — the Daily Sales report is NO LONGER auto-fired on the clock
            # or the moment data lands (that sent partial-data reports the instant
            # Tariq's first Excel file was uploaded). It now fires ONLY when an
            # authorized admin confirms completion via POST /confirm-send:
            # 'send_now' fires immediately; a cancel/'send_later' schedules a
            # 5-minute grace fire, processed here.
            await _process_pending_publish()
            # pt.293 — "both files in, nobody pressed Send" reminder (once/day, self-guarded)
            try:
                await _run_upload_nudge(force=False)
            except Exception as e:
                logger.error(f"[sales-report] upload nudge error: {e}")
            # Delivery watch — pings alert recipients if a sent report didn't
            # arrive. Self-guarded + idempotent (once/day), so poll every minute.
            try:
                await _run_delivery_audit(force=False)
            except Exception as e:
                logger.error(f"[sales-report] delivery audit error: {e}")
            # pt.269 — evening read-receipt nudge (self-guarded, once/day)
            try:
                await _run_read_nudge(force=False)
            except Exception as e:
                logger.error(f"[sales-report] read nudge error: {e}")
            # pt.270 — 21:00 escalation of still-unread leaders to Tariq/Javeed
            try:
                await _run_nudge_escalation(force=False)
            except Exception as e:
                logger.error(f"[sales-report] nudge escalation error: {e}")
            # pt.271 — Monday overstock alerts + six-store template reminder
            try:
                from routes.overstock_alerts_scheduler import tick_monday_schedulers
                await tick_monday_schedulers()
            except Exception as e:
                logger.error(f"[sales-report] monday schedulers error: {e}")
            # pt.322 — password policy go-live: flip DOB-default enforcement ON at 00:00 UAE on the date
            try:
                from routes.settings import password_policy_auto_enable
                pres = await password_policy_auto_enable()
                if pres.get("enabled"):
                    logger.info("[password-policy] DOB-default enforcement auto-enabled (go-live %s)", pres.get("go_live_date"))
            except Exception as e:
                logger.error(f"[sales-report] password policy auto-enable error: {e}")
            # pt.318 — 11:00 UAE WhatsApp flagged-numbers digest to IT (self-guarded, once/day)
            try:
                from routes.whatsapp_delivery import run_flagged_digest
                dres = await run_flagged_digest()
                if dres.get("sent"):
                    logger.info("[wa-digest] flagged digest sent to %s recipient(s) · %s number(s)", dres["sent"], dres["flagged"])
            except Exception as e:
                logger.error(f"[sales-report] wa flagged digest error: {e}")
        except Exception as e:
            logger.error(f"[sales-report] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_sales_report_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("[sales-report] scheduler task created")


@router.get("/preview")
async def preview():
    """Lightweight preview — yesterday's whole-company headline + the resolved
    recipients with the EXACT branch scope each will receive (so you can confirm
    branch-wise reports route to the right store director)."""
    cfg = await get_scheduler("sales_report")
    yday = _yesterday_iso()
    kpi = await _day_kpis(yday, [])
    recips = await _resolve_scoped_recipients(cfg)
    routing = [{
        "email": r.get("email"),
        "whatsapp": r.get("phone"),
        "scope": "All Branches" if not r.get("branches") else ", ".join(r["branches"]),
    } for r in recips]
    return {
        "day": yday, "day_display": _ddmmyyyy(yday),
        "whole_company_kpi": kpi,
        "recipient_count": len(recips),
        "email_recipients": [r["email"] for r in recips if r.get("email")],
        "whatsapp_recipients": [r["phone"] for r in recips if r.get("phone")],
        "routing": routing,
        "frequency": cfg.get("frequency", "weekly"),
        "enabled": cfg.get("enabled", False),
    }


class TestSendBody(BaseModel):
    phone: str | None = None
    employee_id: str | None = None


class DeliveryAuditBody(BaseModel):
    force: bool | None = True


@router.post("/delivery-audit")
async def delivery_audit(request: Request, body: DeliveryAuditBody | None = None):
    """Run the WhatsApp delivery watch now — flags recipients who haven't
    confirmed receiving today's report and (on production) pings the alert
    recipients. `force` (default true) bypasses the once/day + offset gates so
    leadership can check on-demand from the portal."""
    from helpers.session_auth import current_actor
    if not _can_see_delivery(current_actor(request)):  # pt.516
        raise HTTPException(403, "Only 007 or Super Admin can view the WhatsApp delivery status.")
    force = True if (body is None or body.force is None) else bool(body.force)
    return await _run_delivery_audit(force=force)


async def _recipient_delivery_rows(cfg: dict) -> tuple:
    """Per-recipient send + TRUE WhatsApp delivery status rows for today's Daily
    Sales Report (shared by /recipients-status and /tick-board)."""
    from routes.whatsapp_engati import latest_status_for_phone
    channels = cfg.get("channels") or {"email": True, "whatsapp": False}
    do_whatsapp = bool(channels.get("whatsapp", False))
    recips = await _resolve_scoped_recipients(cfg)
    since = await _today_fire_since()

    async def _row(rc: dict) -> dict:
        phone = rc.get("phone")
        entry = {
            "name": rc.get("name") or ("(external email)" if rc.get("email") else "(manual number)"),
            "employee_id": rc.get("employee_id"),
            "email": rc.get("email"),
            "_phone": phone,
            "phone_masked": _mask_phone(phone) if phone else None,
            "phone_valid": bool(phone and phone.startswith("+") and len(re.sub(r"\D", "", phone)) >= 10),
            "scope": "All Branches" if not rc.get("branches") else ", ".join(rc["branches"]),
            "whatsapp_target": bool(do_whatsapp and phone),
            "last_send_status": None,
            "last_send_at": None,
            "provider": None,
            "delivery_status": None,
            "delivery_at": None,
            "delivery_error": None,
        }
        if do_whatsapp and phone:
            log = await db.email_send_log.find_one(
                {"scheduler_key": "sales_report", "recipient": {"$regex": re.escape(phone)}},
                sort=[("sent_at", -1)])
            if log:
                entry["last_send_status"] = log.get("status")
                entry["provider"] = log.get("provider")
                sa = log.get("sent_at")
                entry["last_send_at"] = sa.isoformat() if hasattr(sa, "isoformat") else sa
            rec = await latest_status_for_phone(phone, since)
            if rec:
                entry["delivery_status"] = rec.get("status")
                entry["delivery_at"] = rec.get("status_at")
                entry["delivery_error"] = rec.get("error")
            else:
                entry["delivery_status"] = "awaiting" if log else "not_sent"
        return entry

    rows = list(await asyncio.gather(*(_row(rc) for rc in recips)))   # pt.571 — every recipient looked up side by side
    return do_whatsapp, rows, since


_TICK_ORDER = ("read", "delivered", "sent", "awaiting", "failed", "undelivered", "rejected", "not_sent")


def _tick_of(row: dict) -> str:
    st = row.get("delivery_status") or "not_sent"
    if row.get("last_send_status") and row["last_send_status"] != "ok" and st in ("awaiting", "not_sent"):
        return "failed"
    return st if st in _TICK_ORDER else "sent"


@router.get("/tick-board")
@cached("delivery", 30)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def tick_board(request: Request):
    """pt.268 — Live per-leader ✓ / ✓✓ / blue-✓✓ board for TODAY's Daily Sales
    Report WhatsApp send (leadership only). Auto-refreshed by the portal card and
    the app's Home card; ticks upgrade as ConnectPanels posts receipts."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    # pt.294 / pt.501 — WhatsApp send status is for 007 and the SuperAdmin account ONLY.
    if not _can_see_delivery(actor):
        raise HTTPException(403, "Only 007 or Super Admin can view the delivery board.")
    # pt.400 — Permission Center decides: WhatsApp Delivery module revoked → no board
    from helpers.permissions import verify_permission as _rbac_ok
    if not await _rbac_ok(str((actor or {}).get("employee_id") or ""), "whatsapp_delivery", "view"):
        raise HTTPException(403, "WhatsApp Delivery is not enabled for you (Permission Center)")
    from routes.whatsapp_engati import real_receipts_count
    cfg = await get_scheduler("sales_report")
    day_key = _now_uae().strftime("%Y-%m-%d")

    async def _scorecard():
        try:
            return await read_scorecard_cached(7)   # pt.271 — 🔥 streak badges per leader
        except Exception:
            return None
    # pt.571 — independent reads side by side
    (do_whatsapp, rows, since), fire, pub, nudge_log, _sc, ncfg, receipts_n = await asyncio.gather(
        _recipient_delivery_rows(cfg),
        db[FIRE_LOG_COLLECTION].find_one({"day_key": day_key}, {"_id": 0, "ran_at": 1, "claimed_at": 1}),
        db[PUBLISH_COL].find_one({"day_key": day_key}, {"_id": 0, "send_count": 1, "requested_by_name": 1, "status": 1}),
        db[NUDGE_LOG_COL].find_one({"day_key": day_key}, {"_id": 0}),
        _scorecard(), get_scheduler(NUDGE_KEY), real_receipts_count(30))
    nudge_log = nudge_log or {}
    ran = (fire or {}).get("ran_at") or (fire or {}).get("claimed_at")
    if ran is not None and getattr(ran, "tzinfo", None) is None:
        ran = ran.replace(tzinfo=timezone.utc)
    board = []
    nudged_by_id = {}
    for n in nudge_log.get("nudged") or []:
        if n.get("success") or n.get("suppressed"):
            nudged_by_id[n.get("employee_id") or n.get("phone_masked")] = n.get("at")
    if _sc is None:
        _sc, _streaks = {"receipts_active": False}, {}
    else:
        _streaks = {str(l.get("employee_id") or l.get("phone_masked")): l for l in (_sc.get("leaders") or [])}
    for r in rows:
        if not r.get("whatsapp_target"):
            continue
        _l = _streaks.get(str(r.get("employee_id") or r.get("phone_masked")), {})
        board.append({
            "name": r["name"], "employee_id": r.get("employee_id"), "phone_masked": r.get("phone_masked"),
            "scope": r.get("scope"), "tick": _tick_of(r), "at": r.get("delivery_at") or r.get("last_send_at"),
            "error": r.get("delivery_error"), "provider": r.get("provider"),
            "nudged_at": nudged_by_id.get(r.get("employee_id") or r.get("phone_masked")),
            "streak": int(_l.get("streak") or 0), "on_time_days": int(_l.get("on_time_days") or 0), "send_days": int(_l.get("send_days") or 0),
        })
    board.sort(key=lambda b: (_TICK_ORDER.index(b["tick"]) if b["tick"] in _TICK_ORDER else 9, b["name"] or ""))
    summary = {k: 0 for k in ("total", "read", "delivered", "sent", "awaiting", "failed")}
    summary["total"] = len(board)
    for b in board:
        t = b["tick"]
        key = "failed" if t in ("failed", "undelivered", "rejected") else ("awaiting" if t in ("awaiting", "not_sent") else t)
        summary[key] += 1
    summary["reached"] = summary["read"] + summary["delivered"]
    # pt.500 — the card is about the SALES date (yesterday), not today; before today's send the ticks are still the last send's
    last = None if ran else await db[PUBLISH_COL].find_one({"status": "sent", "day_key": {"$lt": day_key}}, {"_id": 0, "result_day": 1, "day_key": 1, "sent_at": 1, "requested_by_name": 1, "send_count": 1}, sort=[("day_key", -1)])
    # pt.501 — until today's report goes out the card IS the previous report (title, colours, sent time)
    showing_last = bool(last and last.get("result_day"))
    try:
        last_label = datetime.fromisoformat(str(last.get("sent_at"))).strftime("%d/%m %H:%M") if showing_last and last.get("sent_at") else ""   # stored as UAE time
    except ValueError:
        last_label = ""
    return {
        "day": _now_uae().strftime("%d/%m/%Y"),
        "report_date": _ddmmyyyy(last["result_day"]) if showing_last else _ddmmyyyy((pub or {}).get("result_day") or _yesterday_iso()),
        "next_report_date": _ddmmyyyy((pub or {}).get("result_day") or _yesterday_iso()),
        "showing_last": showing_last,
        "last_sent": {"report_date": _ddmmyyyy(last["result_day"]), "sent_at": last.get("sent_at"), "sent_label": last_label,
                      "sent_by": last.get("requested_by_name"), "send_count": int(last.get("send_count") or 1)} if showing_last else None,
        "whatsapp_enabled": do_whatsapp,
        "enabled": bool(cfg.get("enabled", True)),
        "fire_time_uae": cfg.get("fire_time_uae") or "",
        "report_sent_at": ran.isoformat() if ran else None,
        "send_count": int((pub or {}).get("send_count") or 0) or (1 if ran else 0),
        "sent_by": (pub or {}).get("requested_by_name"),
        "sending": (pub or {}).get("status") == "sending",
        "receipts_active": receipts_n > 0,
        "rows": board,
        "summary": summary,
        "nudge": {
            "enabled": bool(ncfg.get("enabled", False)),
            "fire_time_uae": ncfg.get("fire_time_uae") or "19:00",
            "mode": ncfg.get("nudge_mode") or "not_read",
            "done": bool(nudge_log.get("done")),
            "reason": nudge_log.get("reason"),
            "ran_at": nudge_log.get("ran_at"),
            "nudged_count": len(nudged_by_id),
            "can_nudge": (await can_publish(actor.get("employee_id"))) or actor_rank(actor) >= 1000,
            "escalation": {
                "enabled": bool(ncfg.get("enabled", False)) and bool(ncfg.get("escalation_enabled", True)),
                "time_uae": ncfg.get("escalation_time_uae") or "21:00",
                "ids": [str(x) for x in (ncfg.get("escalation_ids") or ESCALATION_DEFAULT_IDS)],
                "done": bool(nudge_log.get("escalation_done")),
                "reason": nudge_log.get("escalation_reason"),
                "at": nudge_log.get("escalation_at"),
                "unread_count": len(nudge_log.get("escalation_unread") or []),
            },
        },
    }


# ── pt.269 — Read-receipt nudge ──────────────────────────────────
NUDGE_LOG_COL = "sales_report_nudge_log"
NUDGE_KEY = "sales_report_nudge"
NUDGE_DEFAULT_MESSAGE = ("Hi {first_name}, gentle reminder from Nishka One — today's Daily Sales report (for {report_date}) "
                         "is waiting in your WhatsApp above. Please have a look when you get a moment. 🙏")
_NUDGE_ELIGIBLE = {"not_read": ("sent", "delivered", "awaiting"), "not_delivered": ("sent", "awaiting")}
NUDGE_MIN_GAP_MIN = 60   # never nudge within an hour of the report going out


def _first_name(name: str) -> str:
    parts = str(name or "").strip().split()
    return parts[0].title() if parts else "there"


def _nudge_due(cfg: dict, now: datetime) -> bool:
    days = cfg.get("days_of_week") or [0, 1, 2, 3, 4, 5, 6]
    if now.weekday() not in days:
        return False
    try:
        hh, mm = (cfg.get("fire_time_uae") or "19:00").split(":")
        return (now.hour, now.minute) >= (int(hh), int(mm))
    except Exception:
        return now.hour >= 19


async def _mark_nudge(day_key: str, reason: str, done: bool = True, extra: dict | None = None):
    await db[NUDGE_LOG_COL].update_one(
        {"day_key": day_key},
        {"$set": {"day_key": day_key, "done": done, "reason": reason, "ran_at": _now_uae().isoformat(), **(extra or {})}},
        upsert=True)


async def _run_read_nudge(force: bool = False, dry_run: bool = False, resend: bool = False, requested_by: str = "") -> dict:
    """Evening WhatsApp reminder to every Daily Sales recipient whose report still
    has no ✓✓ read (or, in 'not_delivered' mode, no delivery). Idempotent: one
    nudge per leader per day, one scheduled run per day, and it stays silent while
    real delivery receipts aren't flowing (we can't tell who has read)."""
    cfg = await get_scheduler(NUDGE_KEY)
    now = _now_uae()
    day_key = now.strftime("%Y-%m-%d")
    log = await db[NUDGE_LOG_COL].find_one({"day_key": day_key}, {"_id": 0}) or {}
    if not force:
        if not cfg.get("enabled", False):
            return {"skipped": True, "reason": "disabled"}
        if log.get("done"):
            return {"skipped": True, "reason": "already ran today"}
        if not _nudge_due(cfg, now):
            return {"skipped": True, "reason": "not due"}

    fire = await db[FIRE_LOG_COLLECTION].find_one({"day_key": day_key})
    if not fire or not fire.get("success"):
        return {"skipped": True, "reason": "report_not_sent", "note": "Today's Daily Sales report hasn't gone out yet — nothing to nudge about."}
    ran = fire.get("ran_at")
    if ran is not None and getattr(ran, "tzinfo", None) is None:
        ran = ran.replace(tzinfo=timezone.utc)
    if not force and ran and datetime.now(timezone.utc) < ran + timedelta(minutes=NUDGE_MIN_GAP_MIN):
        return {"skipped": True, "reason": "too_soon", "note": f"Report went out less than {NUDGE_MIN_GAP_MIN} min ago."}

    sales_cfg = await get_scheduler("sales_report")
    if not (sales_cfg.get("channels") or {}).get("whatsapp", False):
        if not force:
            await _mark_nudge(day_key, "whatsapp channel off")
        return {"skipped": True, "reason": "whatsapp_off", "note": "The Daily Sales WhatsApp channel is off."}

    from routes.whatsapp_engati import real_receipts_count
    if (await real_receipts_count(30)) == 0:
        if not force:
            await _mark_nudge(day_key, "receipts_inactive")
        return {"skipped": True, "reason": "receipts_inactive", "receipts_active": False,
                "note": "Delivery receipts aren't flowing yet, so we can't tell who has read the report. Once e& Nexus switches on message-status updates (delivered / read) for our WhatsApp number the nudge starts working automatically."}

    _do_wa, rows, _since = await _recipient_delivery_rows(sales_cfg)
    mode = cfg.get("nudge_mode") or "not_read"
    eligible = _NUDGE_ELIGIBLE.get(mode, _NUDGE_ELIGIBLE["not_read"])
    already = {(n.get("employee_id") or n.get("phone_masked")) for n in (log.get("nudged") or []) if n.get("success") or n.get("suppressed")}
    targets, skipped_already, up_to_date = [], [], []
    for r in rows:
        if not r.get("whatsapp_target") or not r.get("_phone"):
            continue
        tick = _tick_of(r)
        ident = r.get("employee_id") or r.get("phone_masked")
        if tick not in eligible:
            up_to_date.append({"name": r["name"], "employee_id": r.get("employee_id"), "tick": tick})
            continue
        if ident in already and not resend:
            skipped_already.append({"name": r["name"], "employee_id": r.get("employee_id"), "tick": tick})
            continue
        targets.append((r, tick))

    report_date = _ddmmyyyy(_yesterday_iso())
    tmpl = (cfg.get("nudge_message") or NUDGE_DEFAULT_MESSAGE).strip() or NUDGE_DEFAULT_MESSAGE
    preview = [{"name": r["name"], "employee_id": r.get("employee_id"), "phone_masked": r.get("phone_masked"), "tick": t,
                "message": tmpl.replace("{first_name}", _first_name(r["name"])).replace("{name}", r["name"]).replace("{report_date}", report_date)}
               for r, t in targets]
    if dry_run:
        return {"dry_run": True, "receipts_active": True, "mode": mode, "would_nudge": preview,
                "skipped_already_nudged": skipped_already, "up_to_date": up_to_date, "report_date": report_date}

    from routes.whatsapp_service import send_whatsapp_text
    results = []
    for (r, tick), p in zip(targets, preview):
        try:
            res = await send_whatsapp_text(r["_phone"], p["message"])
        except Exception as e:
            res = {"success": False, "error": str(e)}
        ok, sup = bool(res.get("success")), bool(res.get("suppressed"))
        results.append({"employee_id": r.get("employee_id"), "name": r["name"], "phone_masked": r.get("phone_masked"),
                        "status_before": tick, "success": ok, "suppressed": sup,
                        "error": None if (ok or sup) else (res.get("error") or res.get("reason") or "send failed"),
                        "at": now.isoformat(), "manual": bool(force)})
        await log_send(scheduler_key=NUDGE_KEY, status="ok" if (ok or sup) else "failed", recipient=r["_phone"],
                       subject=f"Daily Sales read nudge ({'manual' if force else 'scheduled'})",
                       error="" if (ok or sup) else (res.get("error") or res.get("reason") or "send failed"))
    sent_n = sum(1 for x in results if x["success"] or x["suppressed"])
    await db[NUDGE_LOG_COL].update_one(
        {"day_key": day_key},
        {"$set": {"day_key": day_key, "ran_at": now.isoformat(), "mode": mode, "receipts_active": True,
                  **({"done": True, "reason": f"nudged {sent_n} of {len(rows)}"} if not force else {"manual_by": requested_by, "manual_at": now.isoformat()})},
         "$push": {"nudged": {"$each": results}}},
        upsert=True)
    if force and results:
        try:
            await log_audit(employee_id=requested_by or "system", action="daily_sales_read_nudge_sent",
                            details=f"Manual read nudge → {sent_n} leader(s): " + ", ".join(x["name"] for x in results))
        except Exception:
            pass
    return {"receipts_active": True, "mode": mode, "nudged": results, "nudged_count": sent_n,
            "skipped_already_nudged": skipped_already, "up_to_date": up_to_date, "report_date": report_date,
            "suppressed": any(x["suppressed"] for x in results)}


_SCORECARD_CACHE: dict = {"ts": 0.0, "data": None}
_SCORECARD_TTL = 300.0


async def read_scorecard_cached(days: int = 7) -> dict:
    """pt.271 — 5-min memoised scorecard (≈63 receipt lookups) shared by the tick
    board, the personal streak strip and the radar."""
    import time as _t
    if days == 7 and _SCORECARD_CACHE["data"] is not None and (_t.time() - _SCORECARD_CACHE["ts"]) < _SCORECARD_TTL:
        return _SCORECARD_CACHE["data"]
    data = await read_scorecard(days)
    if days == 7:
        _SCORECARD_CACHE["ts"] = _t.time()
        _SCORECARD_CACHE["data"] = data
    return data


@router.get("/my-read-streak")
@cached("delivery", 60)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def my_read_streak(request: Request):
    """pt.271 — The signed-in leader's own Daily-Sales read discipline: today's
    tick, current on-time streak and this week's counts. `recipient:false` for
    anyone who doesn't receive the WhatsApp report (the Home strip hides)."""
    from helpers.session_auth import current_actor
    actor = current_actor(request)
    if not actor:
        raise HTTPException(401, "Sign in required")
    eid = str(actor.get("employee_id") or "")
    from routes.whatsapp_engati import real_read_count
    if (await real_read_count(30)) == 0:  # pt.516 — hidden until e& Nexus really sends read ticks (blue ✓✓)
        return {"recipient": False, "reason": "read_ticks_inactive"}
    sc = await read_scorecard_cached(7)
    me = next((l for l in sc.get("leaders") or [] if str(l.get("employee_id") or "") == eid), None)
    if not me:
        return {"recipient": False}
    sales_cfg = await get_scheduler("sales_report")
    _do_wa, rows, _since = await _recipient_delivery_rows(sales_cfg)
    row = next((r for r in rows if str(r.get("employee_id") or "") == eid), None)
    day_key = _now_uae().strftime("%Y-%m-%d")
    fire = await db[FIRE_LOG_COLLECTION].find_one({"day_key": day_key}, {"_id": 0, "ran_at": 1})
    tick = _tick_of(row) if row else "not_sent"
    n = me["send_days"]
    return {
        "recipient": True,
        "receipts_active": sc.get("receipts_active", False),
        "day": _now_uae().strftime("%d/%m/%Y"),
        "today": {"sent": bool(fire), "tick": tick, "read": tick == "read", "at": (row or {}).get("delivery_at"),
                  "on_time": bool(tick == "read" and (row or {}).get("delivery_at") and
                                  str((row or {}).get("delivery_at")) <= (datetime.strptime(day_key, "%Y-%m-%d").replace(tzinfo=timezone.utc) + timedelta(hours=19) - UAE_OFFSET).isoformat())},
        "streak": me["streak"], "on_time_days": me["on_time_days"], "read_days": me["read_days"], "send_days": n,
        "pct_on_time": int(round(100 * me["on_time_days"] / n)) if n else 0,
        "cutoff_hhmm": sc.get("cutoff_hhmm", "19:00"),
        "days": me["days"],
    }


class NudgeNowBody(BaseModel):
    dry_run: bool | None = False
    resend: bool | None = False


# ── pt.270 — 21:00 escalation to Tariq/Javeed + weekly read scorecard ─────────
ESCALATION_DEFAULT_IDS = ["007"]   # pt.502 — Javeed only (Tariq stopped 11/11/2026)


def _escalation_due(cfg: dict, now: datetime) -> bool:
    try:
        hh, mm = (cfg.get("escalation_time_uae") or "21:00").split(":")
        return (now.hour, now.minute) >= (int(hh), int(mm))
    except Exception:
        return now.hour >= 21


async def _escalation_targets(cfg: dict) -> list:
    ids = [str(x).strip() for x in (cfg.get("escalation_ids") or ESCALATION_DEFAULT_IDS) if str(x).strip()]
    return await _alert_recipients({"delivery_alert_ids": ids}) if ids else []


async def _run_nudge_escalation(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """21:00 UAE: if the read nudge ran today and leaders are STILL unread, ping the
    escalation recipients (Tariq/Javeed) once with the names. Silent while receipts
    aren't flowing, when the nudge never ran, or when everyone has read."""
    cfg = await get_scheduler(NUDGE_KEY)
    now = _now_uae()
    day_key = now.strftime("%Y-%m-%d")
    log = await db[NUDGE_LOG_COL].find_one({"day_key": day_key}, {"_id": 0}) or {}
    if not force:
        if not cfg.get("enabled", False) or not cfg.get("escalation_enabled", True):
            return {"skipped": True, "reason": "disabled"}
        if log.get("escalation_done"):
            return {"skipped": True, "reason": "already escalated today"}
        if not _escalation_due(cfg, now):
            return {"skipped": True, "reason": "not due"}

    fire = await db[FIRE_LOG_COLLECTION].find_one({"day_key": day_key})
    if not fire or not fire.get("success"):
        return {"skipped": True, "reason": "report_not_sent", "note": "Today's Daily Sales report hasn't gone out yet."}
    nudged_ok = [n for n in (log.get("nudged") or []) if n.get("success") or n.get("suppressed")]
    if not log.get("done") and not nudged_ok:
        if not force:
            await _mark_nudge(day_key, log.get("reason") or "nudge not run", done=bool(log.get("done")),
                              extra={"escalation_done": True, "escalation_reason": "nudge_not_run", "escalation_at": now.isoformat()})
        return {"skipped": True, "reason": "nudge_not_run", "note": "The 19:00 nudge hasn't run today — escalation only follows a nudge."}
    from routes.whatsapp_engati import real_receipts_count
    if (await real_receipts_count(30)) == 0:
        if not force:
            await _mark_nudge(day_key, log.get("reason") or "receipts_inactive", done=bool(log.get("done")),
                              extra={"escalation_done": True, "escalation_reason": "receipts_inactive", "escalation_at": now.isoformat()})
        return {"skipped": True, "reason": "receipts_inactive", "receipts_active": False,
                "note": "Delivery receipts aren't flowing yet — we can't tell who has read the report."}

    sales_cfg = await get_scheduler("sales_report")
    _do_wa, rows, _since = await _recipient_delivery_rows(sales_cfg)
    mode = cfg.get("nudge_mode") or "not_read"
    eligible = _NUDGE_ELIGIBLE.get(mode, _NUDGE_ELIGIBLE["not_read"])
    nudged_at = {(n.get("employee_id") or n.get("phone_masked")): n.get("at") for n in nudged_ok}
    unread = []
    for r in rows:
        if not r.get("whatsapp_target"):
            continue
        tick = _tick_of(r)
        if tick in eligible:
            ident = r.get("employee_id") or r.get("phone_masked")
            unread.append({"name": r["name"], "employee_id": r.get("employee_id"), "phone_masked": r.get("phone_masked"),
                           "tick": tick, "nudged_at": nudged_at.get(ident)})
    report_date = _ddmmyyyy(_yesterday_iso())
    targets = await _escalation_targets(cfg)
    if not unread:
        if not force:
            await _mark_nudge(day_key, log.get("reason") or "", done=bool(log.get("done")),
                              extra={"escalation_done": True, "escalation_reason": "all_read", "escalation_at": now.isoformat(), "escalation_unread": []})
        return {"skipped": True, "reason": "all_read", "receipts_active": True, "unread": [], "report_date": report_date,
                "note": "Everyone has read today's report — nothing to escalate. 🎉",
                "targets": [t.get("name") for t in targets]}

    def _nm(u):
        parts = str(u["name"] or "").split()
        short = " ".join(parts[:2]).title() if parts else "(leader)"
        extra = []
        if u.get("employee_id"):
            extra.append(f"#{u['employee_id']}")
        if u.get("nudged_at"):
            try:
                extra.append("nudged " + (datetime.fromisoformat(u["nudged_at"])).strftime("%H:%M"))
            except Exception:
                pass
        return short + (f" ({', '.join(extra)})" if extra else "")

    total_wa = sum(1 for r in rows if r.get("whatsapp_target"))
    label = "haven't opened" if mode == "not_read" else "haven't received"
    msg = (f"👀 Nishka Daily Sales read-check {cfg.get('escalation_time_uae') or '21:00'} · report for {report_date} — "
           f"{len(unread)} of {total_wa} leader(s) still {label} today's WhatsApp report: " + "; ".join(_nm(u) for u in unread)
           + ". Everyone else has read it. Open the portal → Email Settings → Delivery board to follow up.")
    if dry_run:
        return {"dry_run": True, "receipts_active": True, "unread": unread, "message": msg, "report_date": report_date,
                "targets": [{"name": t.get("name"), "employee_id": t.get("employee_id"), "phone_masked": _mask_phone(t.get("mobile")) if t.get("mobile") else None} for t in targets]}

    from routes.whatsapp_service import send_whatsapp_text
    results = []
    for t in targets:
        if not t.get("mobile"):
            results.append({"employee_id": t.get("employee_id"), "name": t.get("name"), "success": False, "suppressed": False, "error": "no mobile number"})
            continue
        try:
            res = await send_whatsapp_text(t["mobile"], msg)
        except Exception as e:
            res = {"success": False, "error": str(e)}
        ok, sup = bool(res.get("success")), bool(res.get("suppressed"))
        results.append({"employee_id": t.get("employee_id"), "name": t.get("name"), "phone_masked": _mask_phone(t["mobile"]),
                        "success": ok, "suppressed": sup, "error": None if (ok or sup) else (res.get("error") or res.get("reason") or "send failed")})
        await log_send(scheduler_key=NUDGE_KEY, status="ok" if (ok or sup) else "failed", recipient=t["mobile"],
                       subject=f"Read-nudge escalation ({len(unread)} unread)",
                       error="" if (ok or sup) else (res.get("error") or res.get("reason") or "send failed"))
    sent_n = sum(1 for x in results if x["success"] or x["suppressed"])
    await db[NUDGE_LOG_COL].update_one(
        {"day_key": day_key},
        {"$set": {"day_key": day_key,
                  **({"escalation_done": True} if not force else {"escalation_manual_by": requested_by}),
                  "escalation_reason": f"escalated {len(unread)} unread to {sent_n}",
                  "escalation_at": now.isoformat(), "escalation_unread": unread, "escalation_results": results}},
        upsert=True)
    return {"receipts_active": True, "unread": unread, "message": msg, "report_date": report_date, "results": results,
            "escalated_count": sent_n, "suppressed": any(x["suppressed"] for x in results)}


@router.post("/nudge-escalation-now")
async def nudge_escalation_now(request: Request, body: NudgeNowBody | None = None):
    """Run (or preview with dry_run) the 21:00 unread escalation right now."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    if not actor or not ((await can_publish(actor.get("employee_id"))) or actor_rank(actor) >= 1000):
        raise HTTPException(403, await _publish_denied("run the escalation"))
    return await _run_nudge_escalation(force=True, dry_run=bool(body and body.dry_run), requested_by=actor.get("employee_id") or "")


async def read_scorecard(days: int = 7) -> dict:
    """pt.270 — Per-leader read discipline for the Daily Sales WhatsApp report over
    the last `days` send-days: read? · read ON TIME (before the nudge hour on the
    send day) · current on-time streak. Powers the Monday Weekly Stock Radar section."""
    from routes.whatsapp_engati import latest_status_for_phone, real_receipts_count
    sales_cfg = await get_scheduler("sales_report")
    ncfg = await get_scheduler(NUDGE_KEY)
    try:
        cut_h, cut_m = [int(x) for x in (ncfg.get("fire_time_uae") or "19:00").split(":")]
    except Exception:
        cut_h, cut_m = 19, 0
    now = _now_uae()
    since_day = (now - timedelta(days=days)).strftime("%Y-%m-%d")
    fires = await db[FIRE_LOG_COLLECTION].find(
        {"day_key": {"$gte": since_day}, "success": True}, {"_id": 0, "day_key": 1, "ran_at": 1}).sort("day_key", 1).to_list(60)
    send_days = []
    for i, f in enumerate(fires):
        ran = f.get("ran_at")
        if not ran:
            continue
        if getattr(ran, "tzinfo", None) is None:
            ran = ran.replace(tzinfo=timezone.utc)
        nxt = None
        for g in fires[i + 1:]:
            if g.get("ran_at"):
                nxt = g["ran_at"] if getattr(g["ran_at"], "tzinfo", None) else g["ran_at"].replace(tzinfo=timezone.utc)
                break
        until = min(nxt, ran + timedelta(hours=24)) if nxt else ran + timedelta(hours=24)
        d = datetime.strptime(f["day_key"], "%Y-%m-%d")
        cutoff_utc = (d.replace(hour=cut_h, minute=cut_m, tzinfo=timezone.utc) - UAE_OFFSET)
        send_days.append({"day_key": f["day_key"], "since": (ran - timedelta(minutes=5)).isoformat(),
                          "until": until.isoformat(), "cutoff": cutoff_utc.isoformat()})
    receipts_active = (await real_receipts_count(30)) > 0
    recips = await _resolve_scoped_recipients(sales_cfg)
    leaders = []
    # pt.571 — all (leader × send-day) receipt lookups run side by side (was ~63 one after another)
    pairs = [(i, j) for i, rc in enumerate(recips) if rc.get("phone") for j in range(len(send_days))] if receipts_active else []
    found = dict(zip(pairs, await asyncio.gather(*(latest_status_for_phone(recips[i]["phone"], send_days[j]["since"], send_days[j]["until"]) for i, j in pairs))))
    for i, rc in enumerate(recips):
        phone = rc.get("phone")
        if not phone:
            continue
        per_day, read_n, on_time_n = [], 0, 0
        for j, sd in enumerate(send_days):
            rec = found.get((i, j))
            st = (rec or {}).get("status") or "no_data"
            at = (rec or {}).get("status_at")
            is_read = st == "read"
            on_time = bool(is_read and at and str(at) <= sd["cutoff"])
            read_n += 1 if is_read else 0
            on_time_n += 1 if on_time else 0
            per_day.append({"day": _ddmmyyyy(sd["day_key"]), "status": st, "read": is_read, "on_time": on_time, "at": at})
        streak = 0
        for pdy in reversed(per_day):
            if pdy["on_time"]:
                streak += 1
            else:
                break
        leaders.append({"name": rc.get("name") or "(recipient)", "employee_id": rc.get("employee_id"),
                        "phone_masked": _mask_phone(phone), "scope": "All Branches" if not rc.get("branches") else ", ".join(rc["branches"]),
                        "send_days": len(send_days), "read_days": read_n, "on_time_days": on_time_n, "streak": streak, "days": per_day})
    leaders.sort(key=lambda l: (-l["on_time_days"], -l["read_days"], l["name"]))
    return {"days_window": days, "send_days": [_ddmmyyyy(s["day_key"]) for s in send_days], "cutoff_hhmm": f"{cut_h:02d}:{cut_m:02d}",
            "receipts_active": receipts_active, "leaders": leaders,
            "generated_at": now.strftime("%d/%m/%Y %H:%M")}


@router.get("/read-scorecard")
async def read_scorecard_endpoint(request: Request, days: int = 7):
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    if not _can_see_delivery(actor):
        raise HTTPException(403, "Only 007 or Super Admin can view the read scorecard.")
    return await read_scorecard(max(1, min(int(days or 7), 31)))


def read_scorecard_html(sc: dict) -> str:
    """Email-safe HTML block for the Weekly Stock Radar."""
    if not sc.get("receipts_active"):
        return ('<div style="color:#92400E;background:#FFFBEB;border:1px solid #FDE68A;border-radius:6px;padding:8px 10px;font-size:12px">'
                'No read data yet — e& Nexus is not sending delivered / read updates yet, so read receipts aren\'t flowing. '
                'Once it is, this table shows who opened the Daily Sales report and how quickly.</div>')
    leaders = sc.get("leaders") or []
    if not leaders or not sc.get("send_days"):
        return '<div style="color:#6B7280;font-size:12px">No Daily Sales sends in the last 7 days.</div>'
    n = len(sc["send_days"])
    rows = ""
    for i, l in enumerate(leaders):
        pct = int(round(100 * l["on_time_days"] / n)) if n else 0
        color = "#15803D" if pct >= 80 else ("#B45309" if pct >= 50 else "#B91C1C")
        streak = f"🔥 {l['streak']}" if l["streak"] >= 3 else (str(l["streak"]) if l["streak"] else "—")
        dots = "".join(
            f'<span title="{d["day"]} · {d["status"]}" style="display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:3px;background:{"#22C55E" if d["on_time"] else ("#93C5FD" if d["read"] else "#E5E7EB")}"></span>'
            for d in l["days"])
        rows += (f'<tr style="background:{"#fff" if i % 2 == 0 else "#F8FAFC"}">'
                 f'<td style="padding:6px 10px;border-bottom:1px solid #F1F5F9">{l["name"]}'
                 + (f' <span style="color:#9CA3AF">#{l["employee_id"]}</span>' if l.get("employee_id") else "") + '</td>'
                 f'<td style="padding:6px 10px;text-align:right;border-bottom:1px solid #F1F5F9;color:{color};font-weight:700">{l["on_time_days"]}/{n} ({pct}%)</td>'
                 f'<td style="padding:6px 10px;text-align:right;border-bottom:1px solid #F1F5F9">{l["read_days"]}/{n}</td>'
                 f'<td style="padding:6px 10px;text-align:right;border-bottom:1px solid #F1F5F9">{streak}</td>'
                 f'<td style="padding:6px 10px;border-bottom:1px solid #F1F5F9;white-space:nowrap">{dots}</td></tr>')
    return (f'<table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:12px;width:100%;max-width:640px">'
            f'<thead><tr style="background:#0F766E;color:#fff">'
            f'<th style="padding:7px 10px;text-align:left">Leader</th>'
            f'<th style="padding:7px 10px;text-align:right">Read on time (by {sc.get("cutoff_hhmm", "19:00")})</th>'
            f'<th style="padding:7px 10px;text-align:right">Read</th>'
            f'<th style="padding:7px 10px;text-align:right">Streak</th>'
            f'<th style="padding:7px 10px;text-align:left">Last {n} sends</th>'
            f'</tr></thead><tbody>{rows}</tbody></table>'
            f'<div style="color:#9CA3AF;font-size:11px;margin-top:4px">● green = read before {sc.get("cutoff_hhmm", "19:00")} UAE on the send day · ● blue = read later · ● grey = not read. Streak = consecutive send-days read on time.</div>')


@router.post("/nudge-now")
async def nudge_now(request: Request, body: NudgeNowBody | None = None):
    """Send (or preview with dry_run) the read nudge right now — Tariq, Javeed or
    Super Admin only. Leaders already nudged today are skipped unless `resend`."""
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    if not actor or not ((await can_publish(actor.get("employee_id"))) or actor_rank(actor) >= 1000):
        raise HTTPException(403, await _publish_denied("send the read nudge"))
    dry = bool(body and body.dry_run)
    return await _run_read_nudge(force=True, dry_run=dry, resend=bool(body and body.resend),
                                 requested_by=actor.get("employee_id") or "")


@router.get("/nudge-status")
async def nudge_status(request: Request):
    from helpers.session_auth import current_actor, actor_rank
    actor = current_actor(request)
    if not _can_see_delivery(actor):
        raise HTTPException(403, "Only 007 or Super Admin can view the nudge status.")
    cfg = await get_scheduler(NUDGE_KEY)
    day_key = _now_uae().strftime("%Y-%m-%d")
    log = await db[NUDGE_LOG_COL].find_one({"day_key": day_key}, {"_id": 0}) or {}
    return {"day_key": day_key, "enabled": bool(cfg.get("enabled", False)), "fire_time_uae": cfg.get("fire_time_uae") or "19:00",
            "mode": cfg.get("nudge_mode") or "not_read", "message": cfg.get("nudge_message") or NUDGE_DEFAULT_MESSAGE,
            "today": log}


@router.get("/recipients-status")
async def recipients_status(request: Request):
    """Per-recipient send + TRUE WhatsApp delivery status for the Daily Sales
    Report. Lets leadership confirm each person (especially a newly-added one like
    Vibin) is actually RECEIVING it — not just 'accepted' by Engati. Delivery
    status upgrades (sent → delivered → read) once ConnectPanels posts callbacks
    to our delivery-webhook."""
    from routes.whatsapp_engati import get_engati_config
    from helpers.session_auth import current_actor
    if not _can_see_delivery(current_actor(request)):  # pt.516
        raise HTTPException(403, "Only 007 or Super Admin can view the WhatsApp delivery status.")
    cfg = await get_scheduler("sales_report")
    do_whatsapp, rows, _since = await _recipient_delivery_rows(cfg)
    for r in rows:
        r.pop("_phone", None)

    # Webhook readiness — pt.267: only REAL provider callbacks count (our own
    # seeded 'sent' rows and self-tests never do), so the setup box shows until
    # ConnectPanels really posts a status.
    from routes.whatsapp_engati import (real_receipts_count, last_real_receipt_at, webhook_public_url,
                                        WEBHOOK_INBOX_COLLECTION, CONNECTPANELS_SETUP_STEPS)
    receipts_total = await real_receipts_count(30)
    token = ((await get_engati_config()) or {}).get("webhook_token") or ""
    webhook_url = webhook_public_url(token)
    last_cb = await db[WEBHOOK_INBOX_COLLECTION].find_one({}, {"_id": 0, "received_at": 1, "parsed": 1, "test": 1, "token_ok": 1}, sort=[("received_at", -1)])
    return {
        "whatsapp_enabled": do_whatsapp,
        "recipients": rows,
        "receipts_total": receipts_total,
        "delivery_receipts_active": receipts_total > 0,
        "last_real_receipt_at": await last_real_receipt_at(),
        "webhook_last_callback": last_cb,
        "webhook_setup_steps": CONNECTPANELS_SETUP_STEPS,
        "delivery_webhook_url": webhook_url,
        "delivery_alert": {
            "enabled": bool(cfg.get("delivery_alert_enabled", True)),
            "ids": cfg.get("delivery_alert_ids") or ["007"],
            "offset_min": int(cfg.get("delivery_alert_offset_min") or 45),
        },
        "note": ("Delivery ✓✓ / read status appears here once e& Nexus sends message-status "
                 "updates to our WhatsApp callback URL. Until then, "
                 "'sent' means WhatsApp accepted the message (not a guarantee it reached the phone)."),
    }


@router.post("/test-send")
async def test_send(body: TestSendBody):
    """Send yesterday's Daily Sales Report to ONE WhatsApp number — so a newly-added
    recipient can be verified WITHOUT re-sending to the whole leadership group.
    The TEST is scoped EXACTLY like the real daily send: if the number belongs to a
    store director/manager, the PDF + summary cover ONLY their active store(s);
    global-view roles (and unresolved manual numbers) get the whole-company report.
    Logs to the Activity Log exactly like a normal send."""
    phone = normalize_phone_intl(body.phone) if body.phone else None
    name = None
    eid = None
    if body.employee_id:
        u = await db.users.find_one({"employee_id": str(body.employee_id).strip()},
                                    {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1})
        if u:
            eid = u.get("employee_id")
            name = u.get("name")
            if not phone:
                phone = normalize_phone_intl(u.get("mobile_number"))
    if not phone:
        raise HTTPException(400, "Enter a valid WhatsApp number (e.g. +9715xxxxxxxx), or an employee id who has a mobile number on file.")

    # If a raw phone was given (no employee_id), resolve the single ACTIVE user
    # who owns it so the TEST is scoped like the real send (a store director
    # sees only their store). Ambiguous / no match → whole-company (unchanged).
    if not eid:
        try:
            owners = []
            async for m in db.users.find(
                {"is_active": {"$ne": False}},
                {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1},
            ):
                if m.get("mobile_number") and normalize_phone_intl(m.get("mobile_number")) == phone:
                    owners.append(m)
            if len(owners) == 1:
                eid = owners[0].get("employee_id")
                name = name or owners[0].get("name")
        except Exception:
            pass

    # Resolve the recipient's branch scope (mirrors _resolve_scoped_recipients):
    # global-view role → whole company ([]); store director/manager → active store(s).
    scope_branches: list = []
    if eid:
        from helpers.branch_scope import get_user_allowed_branches, normalize_branch as _nbr
        from routes.sales_dashboard.core import get_inactive_branch_aliases
        allowed = await get_user_allowed_branches(db, eid)
        if allowed:
            inactive_norm = {_nbr(b) for b in await get_inactive_branch_aliases()}
            scope_branches = [b for b in allowed if _nbr(b) not in inactive_norm]
    scope_name = "All Branches" if not scope_branches else ", ".join(sorted(scope_branches))

    yday = _yesterday_iso()
    yday_disp = _ddmmyyyy(yday)
    from routes.scheduled_reports import build_pdf_for_job
    job = {"period": "custom", "from_date": yday, "to_date": yday,
           "label": f"Daily Sales · {scope_name} · {yday_disp} (TEST)", "branches": scope_branches}
    try:
        pdf_bytes, _pi = await build_pdf_for_job(job)
    except Exception as e:
        logger.exception(f"[sales-report] test PDF build failed: {e}")
        raise HTTPException(500, f"Could not build the report PDF: {e}")

    kpi = await _day_kpis(yday, scope_branches)
    sn = "AllBranches" if not scope_branches else "_".join(b.replace(" ", "") for b in scope_branches)[:60]
    filename = f"Sales_Report_{yday.replace('-', '')}_{sn}_TEST.pdf"
    token = await _cache_pdf(pdf_bytes, filename)
    link = _file_link(token)
    wa_text = "🧪 TEST · " + _wa_text(scope_name, yday_disp, kpi, link)

    res = await _send_whatsapp(phone, wa_text, link, filename)
    if res.get("suppressed"):
        return {"ok": False, "suppressed": True, "phone": phone, "name": name, "day": yday_disp,
                "scope": scope_name,
                "message": "Preview environment — the real WhatsApp send is suppressed here. On production this delivers to the number."}
    ok = bool(res.get("success"))
    if ok:
        await _seed_wa_sent(phone)
    await log_send(scheduler_key="sales_report", status="ok" if ok else "failed",
                   recipient=f"WA {phone} (TEST)", subject="Daily Sales Report (TEST)",
                   error="" if ok else str(res.get("error")))
    return {"ok": ok, "phone": phone, "name": name, "day": yday_disp, "scope": scope_name,
            "error": None if ok else str(res.get("error"))}
