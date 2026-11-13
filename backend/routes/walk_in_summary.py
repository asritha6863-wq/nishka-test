"""Walk-In Daily Summary — per-store daily digest to manager + director, and a
combined all-stores digest to the COO.

User request (04/06/2026): when store employees log walk-in entries, the store's
MANAGER and DIRECTOR should receive a daily summary (in-app + WhatsApp), with the
fire-time settable PER STORE by the store director. The COO receives a combined
report of all stores. Everything is controlled from Walk-In -> Settings.

Recipients are resolved through the `branches` master (`director_id` / `manager_id`)
PLUS normalized role matching against `users` (handles the MUSSAFAH/MUSAFFAH and
"AL KARAMA"/"KARAMA" branch-name inconsistencies via helpers.branch_scope).

⚠️ WhatsApp delivery is wired but only fires when Meta Cloud API keys are present
(routes.whatsapp_service.get_whatsapp_config). Until then it is a graceful no-op;
in-app notifications always work.
"""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from database import db
from helpers.branch_scope import normalize_branch
from helpers.notifications import create_bulk_notifications

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/walk-ins/daily-summary", tags=["Walk-In Daily Summary"])

UAE_OFFSET = timedelta(hours=4)
CHECK_INTERVAL_SEC = 60
SETTINGS_COLLECTION = "walk_in_summary_settings"
FIRE_LOG_COLLECTION = "walk_in_summary_fire_log"
FIRE_CLAIM_COLLECTION = "walk_in_summary_fire_claims"

DIRECTOR_ROLES = ["director", "cluster_director", "zonal_director"]
GLOBAL_EDIT_ROLES = ["superadmin", "coo"]
COO_ROLES = ["coo"]

DEFAULT_DAILY_SUMMARY = {
    "enabled": True,
    "channels": {"in_app": True, "whatsapp": True},
    "recipient_roles": ["director"],
    "default_send_time": "21:30",   # UAE HH:MM fallback when a store has no override
    "branch_send_times": {},        # { CANONICAL_BRANCH: "HH:MM" }
    "branch_channels": {},          # { CANONICAL_BRANCH: {"in_app": bool, "whatsapp": bool} } per-store override
    # recipient_ids: explicit employee_ids that receive the combined report.
    # When empty, falls back to ALL coo-role users (legacy behaviour).
    "coo": {"enabled": True, "send_time": "22:00", "mode": "combined", "recipient_ids": []},
    # WhatsApp multi-line APPROVED-template mode. When template_mode is on AND
    # the matching template name is set, that report is sent via the approved
    # ConnectPanels template (line-breaks live in the approved body; we pass
    # single-line values), instead of the WhatsApp-safe single-line text.
    "whatsapp": {"template_mode": False, "coo_template_name": "", "branch_template_name": "",
                 "combined_template_stores": ["KARAMA", "BARSHA", "MUSAFFAH", "HAMDAN", "SAFARI MALL"]},
}

_task = None


def _now_uae() -> datetime:
    return datetime.utcnow() + UAE_OFFSET


def _clean_phone(p: Optional[str]) -> str:
    if not p:
        return ""
    return "".join(ch for ch in str(p) if ch.isdigit())


# ── Settings persistence ─────────────────────────────────────────
async def get_summary_settings() -> dict:
    doc = await db[SETTINGS_COLLECTION].find_one({}, {"_id": 0})
    if not doc:
        return dict(DEFAULT_DAILY_SUMMARY)
    # Merge defaults so new keys appear for old saved docs.
    merged = dict(DEFAULT_DAILY_SUMMARY)
    merged.update(doc)
    merged["channels"] = {**DEFAULT_DAILY_SUMMARY["channels"], **(doc.get("channels") or {})}
    merged["coo"] = {**DEFAULT_DAILY_SUMMARY["coo"], **(doc.get("coo") or {})}
    merged["branch_send_times"] = doc.get("branch_send_times") or {}
    merged["branch_channels"] = doc.get("branch_channels") or {}
    merged["whatsapp"] = {**DEFAULT_DAILY_SUMMARY["whatsapp"], **(doc.get("whatsapp") or {})}
    return merged


async def _save_summary_settings(patch: dict):
    await db[SETTINGS_COLLECTION].update_one({}, {"$set": patch}, upsert=True)


def _effective_channels(settings: dict, canonical: str) -> dict:
    """Global channels merged with this store's per-branch override (if any).
    A store can independently turn WhatsApp / in-app on or off without
    affecting other stores or the global default."""
    base = {**DEFAULT_DAILY_SUMMARY["channels"], **(settings.get("channels") or {})}
    override = (settings.get("branch_channels") or {}).get(canonical) or {}
    for k in ("in_app", "whatsapp"):
        if override.get(k) is not None:
            base[k] = override[k]
    return base


# ── Branch master + recipient resolution ─────────────────────────
# Head Office is NEVER a retail store — it must never appear anywhere in the
# Walk-In Tracker (store list, daily summaries, COO report, entry pickers).
_NON_RETAIL_CANONICALS = {"HO", "HEAD OFFICE", "HEADOFFICE"}


async def _branch_master() -> List[dict]:
    """Canonical retail-store list for the Walk-In Tracker.

    Source of truth = the SAME branch master that Branch Management edits
    (``db.masters`` where ``master_type == "branch"``), so a manager/director
    changed there reflects here immediately and every retail store appears.
    Head Office and inactive stores are excluded. Display names fall back to the
    Title-Case ``branches`` collection when available (e.g. "Al Karama")."""
    display = {}
    async for b in db.branches.find({}, {"_id": 0, "name": 1, "branch_name": 1}):
        nm = b.get("name") or b.get("branch_name") or ""
        if nm:
            display[normalize_branch(nm)] = nm

    out, seen = [], set()
    async for b in db.masters.find({"master_type": "branch"}, {"_id": 0}):
        meta = b.get("metadata") or {}
        if meta.get("is_active") is False:
            continue
        value = b.get("value") or meta.get("branch_id") or ""
        canonical = normalize_branch(value)
        if not canonical or canonical in _NON_RETAIL_CANONICALS or canonical in seen:
            continue
        seen.add(canonical)
        out.append({
            "name": display.get(canonical) or meta.get("branch_name") or value,
            "canonical": canonical,
            "director_id": meta.get("director_id") or "",
            "manager_id": meta.get("manager_id") or "",
        })
    return out


async def _belongs_to_branch(emp_id: str, canonical: str) -> bool:
    """True only if the employee's ACTUAL posting (branch_id / assigned_branches),
    normalized, matches this branch. Used to validate branch-master IDs so a stale
    master entry (e.g. Hamdan.manager_id pointing at a KARAMA manager) cannot leak
    one branch's digest to another branch's staff."""
    if not emp_id:
        return False
    u = await db.users.find_one(
        {"employee_id": str(emp_id), "is_active": {"$ne": False}},
        {"_id": 0, "branch_id": 1, "assigned_branches": 1},
    )
    if not u:
        return False
    if normalize_branch(u.get("branch_id")) == canonical:
        return True
    return canonical in {normalize_branch(b) for b in (u.get("assigned_branches") or [])}


async def _resolve_recipient_ids(canonical: str, roles: List[str], branch_doc: dict) -> Dict[str, set]:
    """Return {role_group: set(employee_ids)} for a canonical branch.

    pt.291 — ONLY the store's Director + Manager as set in Branch Management
    (`branch_doc.director_id` / `manager_id`, from the same branch master).
    No users.branch_id scans: a store director never receives another store's
    summary. pt.303 — EXCEPTION: zonal / cluster directors get every store on their
    `assigned_branches` (user decision).
    """
    from helpers.alert_routing import active_ids, zonal_director_ids
    out: Dict[str, set] = {"manager": set(), "director": set()}
    if "manager" in roles:
        out["manager"] = await active_ids([branch_doc.get("manager_id")])
    if "director" in roles:
        # pt.303 — Zonal / Cluster Directors also receive every store on their assigned list
        out["director"] = await active_ids([branch_doc.get("director_id")]) | await zonal_director_ids(canonical)
    return out


async def _load_recipient_docs(employee_ids: List[str]) -> List[dict]:
    if not employee_ids:
        return []
    docs = await db.users.find(
        {"employee_id": {"$in": list(set(employee_ids))}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1, "work_phone": 1},
    ).to_list(200)
    return docs


async def _resolve_coo_recipient_docs(coo_cfg: dict) -> List[dict]:
    """Recipients of the combined all-stores report. When `recipient_ids` is
    set, send ONLY to those explicit employees; otherwise (pt.291) the
    company-wide trio — Chairman 001 · MD 002 · 007 — never every COO."""
    from helpers.alert_routing import COMPANY_WIDE_IDS
    recipient_ids = [str(x) for x in (coo_cfg.get("recipient_ids") or []) if x]
    return await _load_recipient_docs(recipient_ids or list(COMPANY_WIDE_IDS))


# ── Summary computation ──────────────────────────────────────────
async def _all_entries_today(date_str: str) -> List[dict]:
    return await db.walk_in_live_entries.find(
        {"date": date_str},
        {"_id": 0, "branch": 1, "group_size": 1, "category": 1},
    ).to_list(20000)


def _summarize(rows: List[dict]) -> dict:
    total_groups = len(rows)
    total_customers = sum(int(e.get("group_size") or 0) for e in rows)
    conv_groups = sum(1 for e in rows if e.get("category") == "purchase")
    conv_customers = sum(int(e.get("group_size") or 0) for e in rows if e.get("category") == "purchase")
    conv_rate = round(conv_groups / total_groups * 100) if total_groups else 0
    return {
        "walk_ins": total_groups,
        "customers": total_customers,
        "conversions": conv_groups,
        "conversion_customers": conv_customers,
        "conversion_rate": conv_rate,
    }


async def _bills_by_branch(date_str: str) -> Dict[str, dict]:
    """Net bill count (unique invoices, returns excluded) + amount per canonical
    branch for a date — the 'Bill Link' figures, sourced from sales_invoices."""
    pipeline = [
        {"$match": {"date": date_str, "is_return": {"$ne": True}}},
        {"$group": {"_id": "$branch",
                    "invoices": {"$addToSet": "$invoice_no"},
                    "amount": {"$sum": "$sales_amount"}}},
    ]
    out: Dict[str, dict] = {}
    for r in await db.sales_invoices.aggregate(pipeline).to_list(1000):
        canon = normalize_branch(r.get("_id"))
        e = out.setdefault(canon, {"bills": 0, "amount": 0.0})
        e["bills"] += len(r.get("invoices") or [])
        e["amount"] += r.get("amount") or 0
    return out


async def _walk_outs_by_branch(date_str: str) -> Dict[str, int]:
    """Count of walk-outs (lost-sale captures) per canonical branch for a date."""
    out: Dict[str, int] = {}
    async for r in db.walk_outs.aggregate([
        {"$match": {"date": date_str}},
        {"$group": {"_id": "$branch", "n": {"$sum": 1}}},
    ]):
        canon = normalize_branch(r.get("_id"))
        out[canon] = out.get(canon, 0) + int(r.get("n") or 0)
    return out


async def _latest_bill_date(on_or_before: datetime, lookback: int = 8) -> str:
    """Most recent date (<= the given day) that actually has net bills. Invoices
    are uploaded with a ~1-day lag, so 'yesterday' may have no bills yet at fire
    time; this falls back to the latest day that does so the Bill-Link figures
    are always real. Returns yesterday if nothing found in the window."""
    for i in range(lookback + 1):
        d = (on_or_before - timedelta(days=i)).strftime("%Y-%m-%d")
        if await db.sales_invoices.count_documents({"date": d, "is_return": {"$ne": True}}) > 0:
            return d
    return on_or_before.strftime("%Y-%m-%d")


def _branch_day_stats(rows: List[dict], bills_entry: Optional[dict]) -> dict:
    """Walk-in summary for a day + the store's net bill count & bill-conversion
    (bills / walk-in groups)."""
    s = _summarize(rows)
    bills = int((bills_entry or {}).get("bills", 0) or 0)
    s["bills"] = bills
    s["bill_amount"] = round((bills_entry or {}).get("amount", 0) or 0)
    s["bill_conv_rate"] = round(bills / s["walk_ins"] * 100) if s["walk_ins"] else 0
    return s


def _trend(today_n: int, yest_n: int) -> str:
    """Today's total walk-ins vs yesterday — is it growth or low?"""
    if today_n > yest_n:
        return f"▲ up vs {yest_n} yesterday"
    if today_n < yest_n:
        return f"▼ down vs {yest_n} yesterday"
    return f"▬ same as {yest_n} yesterday"


def _warn(conv_rate: int, walk_ins: int) -> str:
    """Notification triangle when a store had walk-ins but converted under 50%."""
    return " ⚠️" if walk_ins > 0 and conv_rate < 50 else ""


def _disp(date_str: str) -> str:
    return datetime.strptime(date_str, "%Y-%m-%d").strftime("%d/%m/%Y")


def _branch_report_message(label, today_wi, yest_wi, bill_disp, bs, walk_outs: int = 0) -> str:
    # WhatsApp template body parameters CANNOT contain line breaks/tabs — they
    # are silently dropped (verified live). So the whole report MUST be ONE line.
    return (
        f"*Walk-In & Bill Report - {label}* | "
        f"Today's walk-ins: {today_wi} ({_trend(today_wi, yest_wi)}) | "
        f"*Walk-Outs (lost):* {walk_outs} | "
        f"*Bill Link {bill_disp}:* {bs['walk_ins']} walk-ins • {bs['bills']} bills • "
        f"{bs['bill_conv_rate']}% conv{_warn(bs['bill_conv_rate'], bs['walk_ins'])}"
    )


async def _branch_report_data(canonical: str, now: datetime) -> dict:
    """Shared numbers for ONE store's report (single-line, multi-line in-app,
    and WhatsApp template params): today's walk-ins, yesterday's walk-ins (for
    the trend) and strict-calendar-yesterday's Bill-Link stats (with a
    bills_uploaded flag for the upload-lag case)."""
    yest = now - timedelta(days=1)
    t_date, y_date = now.strftime("%Y-%m-%d"), yest.strftime("%Y-%m-%d")
    bill_date = y_date  # strict calendar yesterday (per user request)
    t_rows = [e for e in await _all_entries_today(t_date) if normalize_branch(e.get("branch")) == canonical]
    y_rows = [e for e in await _all_entries_today(y_date) if normalize_branch(e.get("branch")) == canonical]
    b_bills_all = await _bills_by_branch(bill_date)
    bill_s = _branch_day_stats(y_rows, b_bills_all.get(canonical))
    wo_by = await _walk_outs_by_branch(t_date)
    return {
        "today_date": _disp(t_date), "bill_date": _disp(bill_date),
        "bills_uploaded": bool(b_bills_all),
        "today_wi": len(t_rows), "yest_wi": len(y_rows), "bill_s": bill_s,
        "walk_outs": wo_by.get(canonical, 0),
    }


def _branch_yesterday_line(data: dict) -> str:
    """Yesterday 'wi - bills - conv%' string, or a 'bills not uploaded yet'
    note when that day's bills aren't in the system yet."""
    bs = data["bill_s"]
    if data.get("bills_uploaded", True):
        return f"{bs['walk_ins']} walk-ins - {bs['bills']} bills - {bs['bill_conv_rate']}% conv"
    return f"{bs['walk_ins']} walk-ins - bills not uploaded yet"


def _branch_template_params(label: str, data: dict) -> List[str]:
    """6 single-line values for the approved per-store template body.
    {{1}} today date, {{2}} store, {{3}} today walk-ins+trend, {{4}} bill date,
    {{5}} store, {{6}} yesterday 'wi - bills - conv%'."""
    p = [
        data["today_date"], label,
        f"{data['today_wi']} walk-ins({_trend(data['today_wi'], data['yest_wi'])}) · {data.get('walk_outs', 0)} walk-outs",
        data["bill_date"], label, _branch_yesterday_line(data),
    ]
    return [_safe_param(x) for x in p]


def _branch_multiline_message(label: str, data: dict) -> str:
    """Readable multi-line per-store report for the in-app notification."""
    return "\n".join([
        "*Daily Walk-In Report*", "",
        f"*TODAY ({data['today_date']})*",
        f"{label}: {data['today_wi']} walk-ins({_trend(data['today_wi'], data['yest_wi'])})",
        f"Walk-Outs (lost sales): {data.get('walk_outs', 0)}",
        "", "*Walk-In & Bill Report*",
        f"*YESTERDAY ({data['bill_date']})*",
        f"{label}: {_branch_yesterday_line(data)}",
    ])


async def _build_branch_report(canonical: str, label: str, now: datetime) -> tuple:
    """(single-line message, today_stats, bill_stats) for one store — kept for
    the single-line fallback path and the /preview endpoint."""
    data = await _branch_report_data(canonical, now)
    today_s = {"walk_ins": data["today_wi"]}
    bill_s = data["bill_s"]
    msg = _branch_report_message(label, data["today_wi"], data["yest_wi"], data["bill_date"], bill_s, data.get("walk_outs", 0))
    return msg, today_s, bill_s


async def _build_coo_report(now: datetime) -> tuple:
    """(message, totals, bill_branch_count) for the combined leadership report —
    today's total walk-ins vs yesterday (growth/low), then the latest available
    day's Bill-Link totals + a compact per-store line (⚠️ on any store under 50%)."""
    master = await _branch_master()
    canon_set = {b["canonical"] for b in master}
    yest = now - timedelta(days=1)
    t_date, y_date = now.strftime("%Y-%m-%d"), yest.strftime("%Y-%m-%d")
    bill_date = await _latest_bill_date(yest)
    t_entries = await _all_entries_today(t_date)
    y_entries = await _all_entries_today(y_date)
    b_entries = await _all_entries_today(bill_date)
    b_bills = await _bills_by_branch(bill_date)

    t_total = sum(1 for e in t_entries if normalize_branch(e.get("branch")) in canon_set)
    y_total = sum(1 for e in y_entries if normalize_branch(e.get("branch")) in canon_set)

    pb = []
    b_tot_wi = b_tot_bills = 0
    for b in master:
        rows = [e for e in b_entries if normalize_branch(e.get("branch")) == b["canonical"]]
        s = _branch_day_stats(rows, b_bills.get(b["canonical"]))
        if s["walk_ins"] == 0 and s["bills"] == 0:
            continue
        pb.append((b["name"] or b["canonical"], s))
        b_tot_wi += s["walk_ins"]
        b_tot_bills += s["bills"]
    b_conv = round(b_tot_bills / b_tot_wi * 100) if b_tot_wi else 0

    wo_by = await _walk_outs_by_branch(t_date)
    wo_total = sum(v for k, v in wo_by.items() if k in canon_set)

    # WhatsApp template params can't contain line breaks — build ONE line.
    bits = [
        "*Walk-In & Bill Report - All Stores*",
        f"Today's walk-ins: {t_total} ({_trend(t_total, y_total)})",
        f"*Walk-Outs (lost):* {wo_total}",
        f"*Bill Link {_disp(bill_date)}:* Total {b_tot_wi} walk-ins • {b_tot_bills} bills • {b_conv}% conv{_warn(b_conv, b_tot_wi)}",
    ]
    for name, s in sorted(pb, key=lambda x: -x[1]["walk_ins"]):
        bits.append(f"{name} {s['walk_ins']}•{s['bills']}•{s['bill_conv_rate']}%{_warn(s['bill_conv_rate'], s['walk_ins'])}")
    if not pb:
        bits.append("No bill activity yet")
    company = {"walk_ins_today": t_total, "walk_ins_yest": y_total,
               "bill_date": bill_date, "bill_walk_ins": b_tot_wi,
               "bills": b_tot_bills, "conv": b_conv}
    return " | ".join(bits), company, len(pb)


# Fixed store order for the approved multi-line WhatsApp templates. The combined
# template body lists these 5 stores in THIS order under both the TODAY section
# ({{3}}..{{7}} = today walk-ins) and the YESTERDAY section ({{10}}..{{14}} =
# 'wi - bills - conv%'). Must match the store lines in the ConnectPanels-approved
# template body EXACTLY (a fixed-variable template can't reorder at runtime).
# v213.239 — slot 5 migrated SILVER-MUSSAFAH (now inactive) -> SAFARI MALL (now
# active) so Safari Mall walk-ins finally flow into the combined report. The
# ConnectPanels-approved template's 5th store LABEL must be renamed to match.
REPORT_STORES = ["KARAMA", "BARSHA", "MUSAFFAH", "HAMDAN", "SAFARI MALL"]

# Runtime throttle for the once-per-drift alert (see _maybe_check_drift).
_last_drift_check_ts = 0.0


async def _active_report_stores() -> List[str]:
    """Canonical ACTIVE retail stores from the branch master (excludes HO +
    inactive), in master order. Self-heals: a store added/removed/renamed in
    Branch Management is reflected here automatically."""
    return [b["canonical"] for b in await _branch_master()]


def _combined_template_stores(settings: dict) -> List[str]:
    """The ORDERED store slots the approved combined WhatsApp template covers.
    A fixed-variable approved template can't reorder at runtime, so this list
    must mirror the approved template body. Editable in settings; falls back to
    REPORT_STORES."""
    stores = (settings.get("whatsapp") or {}).get("combined_template_stores") or REPORT_STORES
    return [s for s in stores if s]


async def _detect_combined_store_drift(settings: dict) -> dict:
    """Compare the fixed WhatsApp template slots against the live active stores.
    DRIFT = a store changed in Branch Management but the approved template
    wasn't updated + re-approved. `missing_from_template` are ACTIVE stores NOT
    in the template — their walk-ins never reach the WhatsApp combined report
    (this is exactly the Safari Mall bug). `extra_in_template` are template
    slots for stores that are no longer active."""
    declared = _combined_template_stores(settings)
    active = await _active_report_stores()
    declared_set, active_set = set(declared), set(active)
    missing = [s for s in active if s not in declared_set]
    extra = [s for s in declared if s not in active_set]
    # pt.229 — recommend the SMALLEST change from the current approved template:
    # keep the existing slot order, drop any deactivated store, then append the
    # newly-active ones (e.g. the reopened SILVER-MUSSAFAH) at the end.
    recommended = [s for s in declared if s in active_set] + missing
    return {
        "has_drift": bool(missing or extra),
        "template_stores": declared,
        "active_stores": active,
        "missing_from_template": missing,
        "extra_in_template": extra,
        # The exact store list + WhatsApp variable count a re-approved template
        # should target, so a reopened store can be switched on safely once
        # ConnectPanels approves a matching template.
        "recommended_template_stores": recommended,
        "recommended_param_count": 2 * len(recommended) + 4,
    }


async def _alert_combined_store_drift(drift: dict, settings: dict):
    """Alert leadership (in-app + email) the FIRST time a distinct store drift
    is seen, so the fixed WhatsApp template is never silently out of date.
    Deduped by a signature stored on the settings doc; cleared when resolved."""
    wa = settings.get("whatsapp") or {}
    if not drift["has_drift"]:
        if wa.get("last_drift_signature"):
            await _save_summary_settings(
                {"whatsapp": {k: v for k, v in wa.items() if k != "last_drift_signature"}})
        return
    sig = "A:" + "|".join(sorted(drift["active_stores"])) + " T:" + "|".join(drift["template_stores"])
    if wa.get("last_drift_signature") == sig:
        return

    parts = []
    if drift["missing_from_template"]:
        parts.append("hidden from WhatsApp (active but NOT in the template): "
                     + ", ".join(drift["missing_from_template"]))
    if drift["extra_in_template"]:
        parts.append("template slot for a store no longer active: "
                     + ", ".join(drift["extra_in_template"]))
    title = "⚠️ Walk-In WhatsApp template out of date"
    message = (
        "Your active stores changed but the fixed combined WhatsApp template wasn't updated. "
        + " ; ".join(parts)
        + f". Active stores: {', '.join(drift['active_stores'])}. "
        + f"Template stores: {', '.join(drift['template_stores'])}. "
        + "Update + re-approve the combined template on ConnectPanels, then set the store list "
        + "in Walk-In → Settings. (The in-app report already shows all active stores.)"
    )
    ids: list = []
    try:
        from helpers.alert_routing import company_wide_ids
        ids = sorted(await company_wide_ids())
        if ids:
            await create_bulk_notifications(
                ids, title, message, "walk_in_template_drift",
                "walk_in_summary", "combined_store_drift")
    except Exception as e:
        logger.error(f"[walk-in-summary] drift in-app notify failed: {e}")
    try:
        docs = await db.users.find(
            {"employee_id": {"$in": ids}, "is_active": {"$ne": False}},
            {"_id": 0, "email": 1, "work_email": 1, "official_email": 1},
        ).to_list(200)
        emails = []
        for d in docs:
            em = d.get("email") or d.get("work_email") or d.get("official_email")
            if em and "@" in str(em):
                emails.append(str(em).strip())
        if emails:
            from routes.email_service import send_email
            html = (f"<div style='font-family:Arial,sans-serif;color:#1A1A1A'>"
                    f"<h3 style='color:#C04365;margin:0 0 8px'>{title}</h3>"
                    f"<p style='margin:0 0 8px'>{message}</p></div>")
            await send_email(sorted(set(emails)), title, html)
    except Exception as e:
        logger.error(f"[walk-in-summary] drift email failed: {e}")
    await _save_summary_settings({"whatsapp": {**wa, "last_drift_signature": sig}})


async def _maybe_check_drift(settings: dict):
    """Throttled (<= every 30 min) drift check + alert, called from the loop."""
    global _last_drift_check_ts
    import time as _t
    if _t.time() - _last_drift_check_ts < 1800:
        return
    _last_drift_check_ts = _t.time()
    try:
        drift = await _detect_combined_store_drift(settings)
        await _alert_combined_store_drift(drift, settings)
    except Exception as e:
        logger.error(f"[walk-in-summary] drift check failed: {e}")


def _safe_param(s) -> str:
    """WhatsApp template params: no newline/tab, no 4+ spaces, never empty."""
    s = str(s if s is not None else "").replace("\n", " ").replace("\t", " ").strip()
    while "    " in s:
        s = s.replace("    ", " ")
    return s or "0"


async def _coo_report_data(now: datetime, stores: List[str]) -> dict:
    """Per-store walk-in / bill numbers for the combined all-stores report.
    `stores` is the ordered list to compute — the in-app report may render more
    stores than the fixed WhatsApp template (active stores are appended)."""
    yest = now - timedelta(days=1)
    t_date, y_date = now.strftime("%Y-%m-%d"), yest.strftime("%Y-%m-%d")
    # YESTERDAY/Bill section = strict calendar yesterday. Bills upload with a
    # lag, so we flag bills_uploaded and render "bills not uploaded yet".
    bill_date = y_date
    t_entries = await _all_entries_today(t_date)
    y_entries = await _all_entries_today(y_date)
    b_entries = y_entries
    b_bills = await _bills_by_branch(bill_date)
    bills_uploaded = bool(b_bills)

    def wi(entries, store):
        return sum(1 for e in entries if normalize_branch(e.get("branch")) == store)

    today_ps = {s: wi(t_entries, s) for s in stores}
    yest_ps = {s: wi(y_entries, s) for s in stores}
    bill_ps = {}
    for s in stores:
        rows = [e for e in b_entries if normalize_branch(e.get("branch")) == s]
        bill_ps[s] = _branch_day_stats(rows, b_bills.get(s))
    wo_by = await _walk_outs_by_branch(t_date)
    walk_outs_ps = {s: wo_by.get(s, 0) for s in stores}

    return {
        "today_date": _disp(t_date), "bill_date": _disp(bill_date),
        "bills_uploaded": bills_uploaded,
        "stores": list(stores),
        "today_ps": today_ps, "yest_ps": yest_ps, "bill_ps": bill_ps,
        "walk_outs_ps": walk_outs_ps,
    }


def _coo_totals(data: dict, stores: List[str]) -> dict:
    """Self-consistent totals over a store SUBSET so each channel (fixed
    template vs dynamic in-app) sums only the stores it actually shows."""
    t_total = sum(data["today_ps"].get(s, 0) for s in stores)
    y_total = sum(data["yest_ps"].get(s, 0) for s in stores)
    wo_total = sum(data["walk_outs_ps"].get(s, 0) for s in stores)
    b_tot_wi = sum(data["bill_ps"][s]["walk_ins"] for s in stores if s in data["bill_ps"])
    b_tot_bills = sum(data["bill_ps"][s]["bills"] for s in stores if s in data["bill_ps"])
    b_conv = round(b_tot_bills / b_tot_wi * 100) if b_tot_wi else 0
    return {"t_total": t_total, "y_total": y_total, "walk_outs_total": wo_total,
            "b_tot_wi": b_tot_wi, "b_tot_bills": b_tot_bills, "b_conv": b_conv}


def _coo_template_params(data: dict, template_stores: List[str]) -> List[str]:
    """14 single-line values for the approved combined-report template body.
    {{1}} today date, {{2}} today total+trend, {{3}}-{{7}} per-store today
    walk-ins, {{8}} bill date, {{9}} yesterday total, {{10}}-{{14}} per-store
    yesterday 'wi - bills - conv%'. Order = template_stores (fixed slots)."""
    tot = _coo_totals(data, template_stores)
    p = [data["today_date"],
         f"{tot['t_total']} walk-ins({_trend(tot['t_total'], tot['y_total'])}) · {tot['walk_outs_total']} walk-outs"]
    p += [str(data["today_ps"].get(s, 0)) for s in template_stores]
    p.append(data["bill_date"])
    if data.get("bills_uploaded", True):
        p.append(f"{tot['b_tot_wi']} walk-ins - {tot['b_tot_bills']} bills - {tot['b_conv']}% conv")
        for s in template_stores:
            st = data["bill_ps"][s]
            p.append(f"{st['walk_ins']} - {st['bills']} - {st['bill_conv_rate']}%")
    else:
        p.append(f"{tot['b_tot_wi']} walk-ins - bills not uploaded yet")
        for s in template_stores:
            p.append(f"{data['bill_ps'][s]['walk_ins']} - pending")
    return [_safe_param(x) for x in p]


def _coo_multiline_message(data: dict, display_stores: List[str]) -> str:
    """Readable multi-line report for the in-app notification (no WhatsApp
    line-break constraints). Renders ALL active stores (self-heals) even when
    the fixed WhatsApp template lags behind."""
    tot = _coo_totals(data, display_stores)
    uploaded = data.get("bills_uploaded", True)
    lines = [
        "*Daily Walk-In Report — All Stores*", "",
        f"*TODAY ({data['today_date']})*",
        f"TOTAL: {tot['t_total']} walk-ins({_trend(tot['t_total'], tot['y_total'])})",
    ]
    lines += [f"- {s}: {data['today_ps'].get(s, 0)}" for s in display_stores]
    lines += ["", f"*Walk-Outs (lost sales) today: {tot['walk_outs_total']}*"]
    lines += [f"- {s}: {data.get('walk_outs_ps', {}).get(s, 0)}" for s in display_stores]
    lines += ["", "*Walk-In & Bill Report - All Stores*",
              f"*YESTERDAY ({data['bill_date']})*"]
    if uploaded:
        lines.append(f"TOTAL: {tot['b_tot_wi']} walk-ins - {tot['b_tot_bills']} bills - {tot['b_conv']}% conv")
        for s in display_stores:
            st = data["bill_ps"][s]
            lines.append(f"- {s}: {st['walk_ins']} - {st['bills']} - {st['bill_conv_rate']}%")
    else:
        lines.append(f"TOTAL: {tot['b_tot_wi']} walk-ins - bills not uploaded yet")
        for s in display_stores:
            lines.append(f"- {s}: {data['bill_ps'][s]['walk_ins']} - pending")
    return "\n".join(lines)


# ── Dispatch (in-app + WhatsApp) ─────────────────────────────────
async def _dispatch(recipient_docs: List[dict], title: str, message: str,
                    channels: dict, reference_id: str,
                    template_name: Optional[str] = None,
                    template_params: Optional[List[str]] = None) -> dict:
    emp_ids = [d["employee_id"] for d in recipient_docs]
    in_app_sent = 0
    wa_sent = 0
    wa_failed = 0
    if channels.get("in_app", True) and emp_ids:
        in_app_sent = await create_bulk_notifications(
            employee_ids=emp_ids,
            title=title,
            message=message,
            notification_type="walk_in_daily_summary",
            reference_type="walk_in_summary",
            reference_id=reference_id,
        )
    if channels.get("whatsapp", False):
        try:
            from helpers.email_settings import normalize_phone_intl
            if template_name and template_params:
                # Multi-line approved template: line breaks live in the APPROVED
                # template body, params are single-line values (WhatsApp-safe).
                from routes.whatsapp_engati import get_engati_config, send_engati_template
                cfg = await get_engati_config()
                lang = (cfg or {}).get("template_lang") or "en"
                namespace = (cfg or {}).get("namespace")
                tpl: dict = {
                    "name": template_name,
                    "language": {"code": lang, "policy": "deterministic"},
                    "components": [{"type": "body",
                                    "parameters": [{"type": "text", "text": p} for p in template_params]}],
                }
                if namespace:
                    tpl["namespace"] = namespace
                for d in recipient_docs:
                    phone = normalize_phone_intl(d.get("mobile_number") or d.get("work_phone"))
                    if not phone:
                        continue
                    res = await send_engati_template(phone, tpl, title=title, config=cfg)
                    if res.get("success"):
                        wa_sent += 1
                    else:
                        wa_failed += 1
            else:
                from routes.whatsapp_service import send_whatsapp_text
                for d in recipient_docs:
                    # UAE-aware normalisation: stored mobiles are messy
                    # ('0505...', '5xxxxxxxx', '+971...') — the engati sender only
                    # prepends '+', so we must produce a full E.164 number here.
                    phone = normalize_phone_intl(d.get("mobile_number") or d.get("work_phone"))
                    if not phone:
                        continue
                    # NO line breaks: WhatsApp silently drops free-form/template
                    # bodies that contain '\n'.
                    res = await send_whatsapp_text(phone, message)
                    if res.get("success"):
                        wa_sent += 1
                    else:
                        wa_failed += 1
        except Exception as e:
            logger.warning(f"[walk-in-summary] WhatsApp dispatch failed: {e}")
    return {"recipients": len(emp_ids), "recipient_ids": emp_ids, "in_app_sent": in_app_sent,
            "whatsapp_sent": wa_sent, "whatsapp_failed": wa_failed}


def _mask_phone(phone: str) -> str:
    """Keep the country code + last 3 digits visible, mask the middle so the
    UI can confirm a number without fully exposing it (e.g. +9715****896)."""
    if not phone:
        return ""
    if len(phone) <= 7:
        return phone
    return f"{phone[:5]}{'*' * (len(phone) - 8)}{phone[-3:]}"


async def _test_whatsapp_per_recipient(recipient_docs: List[dict], message: str) -> List[dict]:
    """Send a TEST WhatsApp to each recipient and return a PER-RECIPIENT
    delivery result (sent ✓ / failed ✗ / no_phone) so the UI can show exactly
    who is reachable. Regardless of the store's whatsapp toggle — the point is
    to verify delivery for each person."""
    from helpers.email_settings import normalize_phone_intl
    from routes.whatsapp_service import send_whatsapp_text

    results: List[dict] = []
    for d in recipient_docs:
        raw = d.get("mobile_number") or d.get("work_phone")
        phone = normalize_phone_intl(raw)
        base = {"employee_id": d.get("employee_id"), "name": d.get("name")}
        if not phone:
            results.append({**base, "phone": "", "status": "no_phone",
                            "detail": "No valid WhatsApp number on file."})
            continue
        try:
            res = await send_whatsapp_text(phone, message)
            if res.get("success"):
                results.append({**base, "phone": _mask_phone(phone), "status": "sent",
                                "detail": "Accepted for delivery."})
            else:
                results.append({**base, "phone": _mask_phone(phone), "status": "failed",
                                "detail": res.get("error") or "Provider rejected the message."})
        except Exception as e:  # noqa: BLE001
            results.append({**base, "phone": _mask_phone(phone), "status": "failed",
                            "detail": str(e)})
    return results


# ── Fire functions ───────────────────────────────────────────────
async def _record_fire(scope: str, key: str, fire_date: str, result: dict):
    await db[FIRE_LOG_COLLECTION].insert_one({
        "scope": scope, "key": key, "fire_date": fire_date,
        "result": result, "ran_at": datetime.now(timezone.utc).isoformat(),
    })


_claim_index_ready = False


async def _claim_fire(scope: str, key: str, fire_date: str) -> bool:
    """Atomically claim a (scope, key, date) send so concurrent scheduler ticks
    OR multiple live pods sharing this DB can't double-send the same report.
    Returns True only for the ONE caller that wins the claim."""
    global _claim_index_ready
    if not _claim_index_ready:
        try:
            await db[FIRE_CLAIM_COLLECTION].create_index(
                [("scope", 1), ("key", 1), ("fire_date", 1)], unique=True, name="uniq_claim")
        except Exception:  # noqa: BLE001
            pass
        _claim_index_ready = True
    try:
        await db[FIRE_CLAIM_COLLECTION].insert_one({
            "scope": scope, "key": key, "fire_date": fire_date,
            "claimed_at": datetime.now(timezone.utc).isoformat(),
        })
        return True
    except DuplicateKeyError:
        return False
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[walk-in-summary] claim error ({scope}/{key}): {e}")
        return False


async def _release_claim(scope: str, key: str, fire_date: str) -> None:
    try:
        await db[FIRE_CLAIM_COLLECTION].delete_one({"scope": scope, "key": key, "fire_date": fire_date})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[walk-in-summary] claim release error ({scope}/{key}): {e}")


LATE_CATCHUP_MINUTES = 60  # pt.303 — keep trying for an hour after the send time


def _within_catchup(now: datetime, hhmm: str, minutes: int = LATE_CATCHUP_MINUTES) -> bool:
    """True from the send time until `minutes` later (same day)."""
    parsed = _parse_hhmm(hhmm)
    if not parsed:
        return False
    hh, mm = parsed
    start = hh * 60 + mm
    cur = now.hour * 60 + now.minute
    return start <= cur < start + minutes


async def _today_walkin_counts(date_str: str) -> Dict[str, int]:
    """{CANONICAL_STORE: live walk-in groups logged today} — one cheap group query per tick."""
    out: Dict[str, int] = {}
    async for r in db.walk_in_live_entries.aggregate([
        {"$match": {"date": date_str}}, {"$group": {"_id": "$branch", "n": {"$sum": 1}}},
    ]):
        c = normalize_branch(r.get("_id") or "")
        if c:
            out[c] = out.get(c, 0) + int(r.get("n") or 0)
    return out


async def fire_branch_summary(canonical: str, force: bool = False) -> dict:
    """Send one store's daily summary to its manager(s) + director(s)."""
    settings = await get_summary_settings()
    if not (force or settings.get("enabled", True)):
        return {"skipped": True, "reason": "disabled"}

    now = _now_uae()
    fire_date = now.strftime("%Y-%m-%d")
    if not force and not await _claim_fire("branch", canonical, fire_date):
        return {"skipped": True, "reason": "already fired/claimed today"}

    master = await _branch_master()
    branch_doc = next((b for b in master if b["canonical"] == canonical), {"canonical": canonical, "name": canonical, "director_id": "", "manager_id": ""})
    label = branch_doc.get("name") or canonical

    roles = settings.get("recipient_roles") or ["director"]
    rec = await _resolve_recipient_ids(canonical, roles, branch_doc)
    all_ids = list(rec["manager"] | rec["director"])
    docs = await _load_recipient_docs(all_ids)

    data = await _branch_report_data(canonical, now)
    summ = {"walk_ins": data["today_wi"]}
    # Only auto-send a store summary when that store actually recorded walk-ins
    # today — avoids spamming the store's director with an empty digest.
    # Manual/test sends (force=True) still go through.
    if not force and summ["walk_ins"] == 0:
        # pt.303 — release the claim so the 60-min catch-up window (see _loop) can
        # send as soon as a late-logging store enters its walk-ins (Barsha 30/09
        # logged everything at 23:32, after the 23:15 send → nobody got it).
        await _release_claim("branch", canonical, fire_date)
        return {"branch": canonical, "label": label, "skipped": True, "reason": "no walk-ins recorded today"}
    title = f"Daily Walk-Ins — {label}"

    wa_cfg = settings.get("whatsapp") or {}
    use_tpl = bool(wa_cfg.get("template_mode") and wa_cfg.get("branch_template_name"))
    if use_tpl:
        msg = _branch_multiline_message(label, data)
        disp = await _dispatch(docs, title, msg, _effective_channels(settings, canonical),
                               f"{canonical}_{fire_date}",
                               template_name=wa_cfg["branch_template_name"],
                               template_params=_branch_template_params(label, data))
    else:
        msg = _branch_report_message(label, data["today_wi"], data["yest_wi"], data["bill_date"], data["bill_s"], data.get("walk_outs", 0))
        disp = await _dispatch(docs, title, msg, _effective_channels(settings, canonical), f"{canonical}_{fire_date}")
    result = {"branch": canonical, "label": label, "summary": summ, **disp}
    await _record_fire("branch", canonical, fire_date, result)
    return result


async def fire_coo_summary(force: bool = False) -> dict:
    """Send the combined all-stores summary to the COO."""
    settings = await get_summary_settings()
    coo_cfg = settings.get("coo") or {}
    if not (force or (settings.get("enabled", True) and coo_cfg.get("enabled", True))):
        return {"skipped": True, "reason": "coo disabled"}

    now = _now_uae()
    fire_date = now.strftime("%Y-%m-%d")
    if not force and not await _claim_fire("coo", "COO", fire_date):
        return {"skipped": True, "reason": "already fired/claimed today"}

    wa_cfg = settings.get("whatsapp") or {}
    use_tpl = bool(wa_cfg.get("template_mode") and wa_cfg.get("coo_template_name"))
    coo_docs = await _resolve_coo_recipient_docs(coo_cfg)

    if use_tpl:
        template_stores = _combined_template_stores(settings)
        active = await _active_report_stores()
        display_stores = template_stores + [s for s in active if s not in template_stores]
        data = await _coo_report_data(now, display_stores)
        in_app_msg = _coo_multiline_message(data, display_stores)
        tot = _coo_totals(data, template_stores)
        disp = await _dispatch(coo_docs, "Daily Walk-In Report — All Stores", in_app_msg,
                               settings.get("channels") or {}, f"COO_{fire_date}",
                               template_name=wa_cfg["coo_template_name"],
                               template_params=_coo_template_params(data, template_stores))
        company = {"walk_ins_today": tot["t_total"], "walk_ins_yest": tot["y_total"],
                   "bill_date": data["bill_date"], "bill_walk_ins": tot["b_tot_wi"],
                   "bills": tot["b_tot_bills"], "conv": tot["b_conv"]}
        n_branches = len(template_stores)
    else:
        msg, company, n_branches = await _build_coo_report(now)
        disp = await _dispatch(coo_docs, "Daily Walk-In Report — All Stores", msg,
                               settings.get("channels") or {}, f"COO_{fire_date}")
    result = {"scope": "coo", "company": company, "branches": n_branches, **disp}
    await _record_fire("coo", "COO", fire_date, result)
    return result


# ── Scheduler loop ───────────────────────────────────────────────
def _parse_hhmm(value) -> Optional[tuple]:
    """Parse a stored send-time into (hour, minute).

    Accepts every format that has leaked into the DB / UI: 'HH:MM',
    'HH.MM' (the time input uses a dot separator), and bare 'HH'
    (minute defaults to 0). Returns None when unparseable. This is the
    fix for the scheduler never firing — stored times were '23.00'/'23'
    while the old parser only split on ':' and crashed → never matched.
    """
    s = str(value or "").strip().replace(".", ":")
    if not s:
        return None
    if ":" not in s:
        s = s + ":00"
    try:
        parts = s.split(":")
        hh, mm = int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return None
    if 0 <= hh < 24 and 0 <= mm < 60:
        return hh, mm
    return None


def _time_matches(now: datetime, hhmm: str) -> bool:
    parsed = _parse_hhmm(hhmm)
    if not parsed:
        return False
    hh, mm = parsed
    return now.hour == hh and mm <= now.minute < mm + 2


async def _loop():
    logger.info("[walk-in-summary] scheduler loop started (1-minute polling)")
    while True:
        try:
            settings = await get_summary_settings()
            await _maybe_check_drift(settings)
            if settings.get("enabled", True):
                now = _now_uae()
                default_time = settings.get("default_send_time", "21:30")
                branch_times = settings.get("branch_send_times") or {}
                _counts = None
                for b in await _branch_master():
                    t = branch_times.get(b["canonical"]) or default_time
                    if _time_matches(now, t):
                        await fire_branch_summary(b["canonical"], force=False)
                    elif _within_catchup(now, t):
                        # pt.303 — late-logging catch-up: a store that had no walk-ins
                        # at its send time is retried every minute for an hour and
                        # fires as soon as entries appear (claim guards double-sends).
                        if _counts is None:
                            _counts = await _today_walkin_counts(now.strftime("%Y-%m-%d"))
                        if _counts.get(b["canonical"], 0) > 0:
                            await fire_branch_summary(b["canonical"], force=False)
                coo_cfg = settings.get("coo") or {}
                if coo_cfg.get("enabled", True) and _time_matches(now, coo_cfg.get("send_time", "22:00")):
                    await fire_coo_summary(force=False)
        except Exception as e:
            logger.error(f"[walk-in-summary] loop error: {e}")
        await asyncio.sleep(CHECK_INTERVAL_SEC)


def start_walk_in_summary_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())
    logger.info("[walk-in-summary] scheduler task created")


# ── Permissions ──────────────────────────────────────────────────
async def _get_role(employee_id: str) -> str:
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    return (u or {}).get("role", "") or ""


async def _can_edit_branch(employee_id: str, role: str, canonical: str, branch_doc: dict) -> bool:
    if role in GLOBAL_EDIT_ROLES:
        return True
    if role in DIRECTOR_ROLES:
        if str(branch_doc.get("director_id") or "") == str(employee_id):
            return True
        u = await db.users.find_one(
            {"employee_id": employee_id},
            {"_id": 0, "branch_id": 1, "assigned_branches": 1},
        )
        if u:
            bid = normalize_branch(u.get("branch_id"))
            assigned = {normalize_branch(b) for b in (u.get("assigned_branches") or [])}
            if bid == canonical or canonical in assigned:
                return True
    return False


# ── Endpoints ────────────────────────────────────────────────────
class GlobalSettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    channels: Optional[dict] = None
    recipient_roles: Optional[List[str]] = None
    default_send_time: Optional[str] = None
    coo: Optional[dict] = None
    whatsapp: Optional[dict] = None


class BranchTimeUpdate(BaseModel):
    branch: str
    send_time: str


class BranchChannelsUpdate(BaseModel):
    branch: str
    in_app: Optional[bool] = None
    whatsapp: Optional[bool] = None


@router.get("/settings")
async def get_settings_endpoint(employee_id: str = Query(...)):
    settings = await get_summary_settings()
    role = await _get_role(employee_id)
    master = await _branch_master()
    branch_times = settings.get("branch_send_times") or {}
    branch_channels = settings.get("branch_channels") or {}
    branches = []
    roles_cfg = settings.get("recipient_roles") or ["director"]
    for b in master:
        rec = await _resolve_recipient_ids(b["canonical"], roles_cfg, b)
        branches.append({
            "canonical": b["canonical"],
            "name": b["name"],
            "send_time": branch_times.get(b["canonical"]) or settings.get("default_send_time", "21:30"),
            "is_custom": b["canonical"] in branch_times,
            "channels": _effective_channels(settings, b["canonical"]),
            "channels_custom": b["canonical"] in branch_channels,
            "director_id": b["director_id"],
            "manager_id": b["manager_id"],
            "can_edit": await _can_edit_branch(employee_id, role, b["canonical"], b),
            # pt.293 — "who will receive this" (mirrors the live send path)
            "recipients": [{"employee_id": d.get("employee_id"), "name": d.get("name"), "has_phone": bool(d.get("mobile_number") or d.get("work_phone"))}
                           for d in await _load_recipient_docs(sorted(rec["manager"] | rec["director"]))],
        })
    coo_recipients = await _resolve_coo_recipient_docs(settings.get("coo") or {})
    return {
        "settings": {k: v for k, v in settings.items() if k != "branch_send_times"},
        "branches": branches,
        "coo_recipients": [{"employee_id": d.get("employee_id"), "name": d.get("name"), "has_phone": bool(d.get("mobile_number") or d.get("work_phone"))} for d in coo_recipients],
        "template_drift": await _detect_combined_store_drift(settings),
        "can_edit_global": role in GLOBAL_EDIT_ROLES,
        "your_role": role,
    }


@router.put("/settings")
async def update_settings_endpoint(update: GlobalSettingsUpdate, employee_id: str = Query(...)):
    role = await _get_role(employee_id)
    if role not in GLOBAL_EDIT_ROLES:
        raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can edit daily-summary settings.")
    patch = {k: v for k, v in update.dict().items() if v is not None}
    # Normalise any send-time the UI submits ('HH.MM' / bare 'HH') to HH:MM so
    # the scheduler's _time_matches can read it.
    if "default_send_time" in patch:
        p = _parse_hhmm(patch["default_send_time"])
        if p:
            patch["default_send_time"] = f"{p[0]:02d}:{p[1]:02d}"
    if "coo" in patch and isinstance(patch["coo"], dict) and patch["coo"].get("send_time"):
        p = _parse_hhmm(patch["coo"]["send_time"])
        if p:
            patch["coo"]["send_time"] = f"{p[0]:02d}:{p[1]:02d}"
    if patch:
        await _save_summary_settings(patch)
    return await get_summary_settings()


class AdoptCombinedReq(BaseModel):
    coo_template_name: str
    force: Optional[bool] = False


COMBINED_TEMPLATE_FOOTER = "Automated notification - please do not reply"


_STORE_LABELS = {"QUOZ": "AL QUOZ"}  # pt.465 — how the store reads on the WhatsApp line (keys stay canonical)


def _build_combined_template_body(stores: List[str]) -> str:
    """Body text for an N-store combined template, in the exact layout of the
    approved `nishka_walkin_combined_v2` (so only the store lines change).
    Variables: {{1}} today date, {{2}} today total, {{3..N+2}} per-store today,
    {{N+3}} bill date, {{N+4}} yesterday total, {{N+5..2N+4}} per-store yesterday."""
    n = len(stores)
    lines = ["🔔 Nishka One", "", "*Daily Walk-In Report — All Stores*", "", "*TODAY ({{1}})*", "TOTAL: {{2}}"]
    lines += [f"- {_STORE_LABELS.get(s, s)}: {{{{{i + 3}}}}}" for i, s in enumerate(stores)]
    lines += ["", "*Walk-In & Bill Report - All Stores*", f"*YESTERDAY ({{{{{n + 3}}}}})*", f"TOTAL: {{{{{n + 4}}}}}"]
    lines += [f"- {_STORE_LABELS.get(s, s)}: {{{{{n + 5 + i}}}}}" for i, s in enumerate(stores)]
    lines.append(COMBINED_TEMPLATE_FOOTER)
    return "\n".join(lines)


def _combined_template_examples(stores: List[str]) -> List[str]:
    today = _now_uae()
    y = today - timedelta(days=1)
    n = len(stores)
    ex = [today.strftime("%d/%m/%Y"), f"{40 + 6 * n} walk-ins(▲ 12%) · 3 walk-outs"]
    ex += [str(10 + 3 * i) for i in range(n)]
    ex += [y.strftime("%d/%m/%Y"), f"{80 + 9 * n} walk-ins - {40 + 5 * n} bills - 55% conv"]
    ex += [f"{20 + 2 * i} - {12 + i} - {50 + i}%" for i in range(n)]
    return ex


def _next_combined_template_name(existing: List[str], current: str) -> str:
    base = re.sub(r"_v\d+$", "", current or "nishka_walkin_combined") or "nishka_walkin_combined"
    m = re.search(r"_v(\d+)$", current or "")
    v = (int(m.group(1)) if m else 1) + 1
    names = set(existing)
    while f"{base}_v{v}" in names:
        v += 1
    return f"{base}_v{v}"


@router.get("/combined-template/proposal")
async def combined_template_proposal(employee_id: str = Query(...)):
    """pt.268 — Everything needed to move the combined WhatsApp report to the
    CURRENT active stores (e.g. 6 stores / 16 variables): the exact template
    body to submit in ConnectPanels, sample values, and a live check of the
    WABA for an approved template with the matching slot count."""
    role = await _get_role(employee_id)
    if role not in GLOBAL_EDIT_ROLES:
        raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can manage the combined WhatsApp template.")
    return await combined_template_status()


async def combined_template_status() -> dict:
    """pt.271 — auth-free core of the proposal (shared with the weekly reminder)."""
    settings = await get_summary_settings()
    wa = settings.get("whatsapp") or {}
    drift = await _detect_combined_store_drift(settings)
    stores = drift["recommended_template_stores"]
    expected = drift["recommended_param_count"]
    current_name = wa.get("coo_template_name") or ""

    waba = {"checked": False, "error": None, "templates": [], "ready": [], "pending": [], "suggested_status": "not_found"}
    names: List[str] = []
    try:
        from routes.whatsapp_engati import list_waba_templates
        tpls = await list_waba_templates()
        names = [t["name"] for t in tpls if t.get("name")]
        combined = [t for t in tpls if "walkin" in (t["name"] or "").lower() and "store" not in (t["name"] or "").lower()]
        waba["checked"] = True
        waba["templates"] = [{k: t[k] for k in ("name", "language", "status", "var_count")} for t in combined]
        waba["ready"] = [t["name"] for t in tpls if t["status"] == "approved" and t["var_count"] == expected
                         and t["name"] != current_name]
        waba["pending"] = [t["name"] for t in tpls if t["status"] not in ("approved", "rejected") and t["var_count"] == expected]
    except Exception as e:
        waba["error"] = str(e)[:200]
    suggested = _next_combined_template_name(names, current_name)
    if waba["checked"]:
        hit = next((t for t in waba["templates"] if t["name"] == suggested), None)
        waba["suggested_status"] = hit["status"] if hit else "not_found"
    return {
        "has_drift": drift["has_drift"],
        "current": {"coo_template_name": current_name, "stores": drift["template_stores"],
                    "param_count": 2 * len(drift["template_stores"]) + 4, "template_mode": bool(wa.get("template_mode"))},
        "recommended_stores": stores,
        "expected_param_count": expected,
        "suggested_name": suggested,
        "language": "en_US",
        "category": "UTILITY",
        "body_text": _build_combined_template_body(stores),
        "example_values": _combined_template_examples(stores),
        "waba": waba,
        "can_adopt": bool(waba["ready"]),
        "steps": [
            "ConnectPanels → Broadcast → Message Templates → Create template.",
            f"Name: {suggested} · Category: Utility · Language: English (US) — en_US.",
            "Paste the body text below EXACTLY (store labels + variable numbers matter).",
            "Fill the sample values, submit, and wait for Meta approval (usually minutes to a few hours).",
            "Come back here → Check again → Adopt: the app flips to the new template only when it shows as approved.",
        ],
    }


@router.post("/combined-template/adopt-active")
async def adopt_active_combined_template(req: AdoptCombinedReq, employee_id: str = Query(...)):
    """pt.229 — One-call ATOMIC 'switch on' for a re-approved combined WhatsApp
    template. Sets `combined_template_stores` = the current ACTIVE stores (so a
    reopened store like SILVER-MUSSAFAH is included) AND the new template name
    TOGETHER, so the variable count always matches the approved template body.
    pt.268: verifies against the live WABA list (approved + exact variable count)
    unless `force` is set — a mismatch would break every nightly send."""
    role = await _get_role(employee_id)
    if role not in GLOBAL_EDIT_ROLES:
        raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can switch the combined WhatsApp template.")
    return await adopt_combined_template(req.coo_template_name, employee_id, force=bool(req.force))


async def adopt_combined_template(name: str, actor: str, *, force: bool = False) -> dict:
    """pt.465 — shared by the endpoint above and the Nexus template watcher (auto-adopt once Meta approves)."""
    name = (name or "").strip()
    if not name:
        raise HTTPException(400, "coo_template_name is required (the newly-approved template name).")
    settings = await get_summary_settings()
    drift = await _detect_combined_store_drift(settings)
    recommended = drift["recommended_template_stores"]
    n = len(recommended)
    expected = 2 * n + 4
    verified = None
    if not force:
        try:
            from routes.whatsapp_engati import list_waba_templates
            tpls = await list_waba_templates()
        except Exception as e:
            raise HTTPException(502, f"Could not verify the template on the WhatsApp account ({str(e)[:120]}). Retry, or pass force=true to skip verification.")
        hit = next((t for t in tpls if t["name"] == name), None)
        if not hit:
            raise HTTPException(400, f"Template '{name}' does not exist on the WhatsApp Business account. Create + submit it first (see the proposal).")
        if hit["status"] != "approved":
            raise HTTPException(409, f"Template '{name}' is '{hit['status']}' — Meta has not approved it yet. Try again once it shows as approved.")
        if hit["var_count"] != expected:
            raise HTTPException(400, f"Template '{name}' has {hit['var_count']} variables but {n} active stores need exactly {expected}. Fix the body and re-submit.")
        if (hit.get("language") or "") not in ("", "en", "en_US"):
            raise HTTPException(400, f"Template '{name}' is registered in language '{hit['language']}' — the app sends English.")
        verified = {k: hit[k] for k in ("name", "language", "status", "var_count")}
    wa = {**(settings.get("whatsapp") or {})}
    previous = {"coo_template_name": wa.get("coo_template_name"), "combined_template_stores": wa.get("combined_template_stores")}
    wa["combined_template_stores"] = recommended
    wa["coo_template_name"] = name
    wa["template_mode"] = True
    wa.pop("last_drift_signature", None)
    await _save_summary_settings({"whatsapp": wa})
    try:
        from helpers.audit import log_audit
        await log_audit(actor, "combined_template_adopted",
                        f"from={previous} to={{'coo_template_name': '{name}', 'combined_template_stores': {recommended}}} "
                        f"verified={verified} force={bool(force)}")
    except Exception as e:
        logger.warning(f"[walk-in-summary] adopt audit failed: {e}")
    return {
        "ok": True,
        "combined_template_stores": recommended,
        "coo_template_name": name,
        "expected_param_count": expected,
        "verified": verified,
        "note": f"Combined report now covers {n} stores. The '{name}' template body must have exactly {expected} variables.",
    }


@router.put("/branch-time")
async def update_branch_time(update: BranchTimeUpdate, employee_id: str = Query(...)):
    role = await _get_role(employee_id)
    canonical = normalize_branch(update.branch)
    master = await _branch_master()
    branch_doc = next((b for b in master if b["canonical"] == canonical), None)
    if not branch_doc:
        raise HTTPException(404, f"Unknown branch '{update.branch}'")
    if not await _can_edit_branch(employee_id, role, canonical, branch_doc):
        raise HTTPException(403, "You can only set the time for stores you direct.")
    # Validate / normalise (accepts HH:MM, HH.MM and bare HH)
    parsed = _parse_hhmm(update.send_time)
    if not parsed:
        raise HTTPException(400, "send_time must be HH:MM (24h).")
    norm_time = f"{parsed[0]:02d}:{parsed[1]:02d}"
    settings = await get_summary_settings()
    branch_times = settings.get("branch_send_times") or {}
    branch_times[canonical] = norm_time
    await _save_summary_settings({"branch_send_times": branch_times})
    return {"branch": canonical, "send_time": norm_time, "message": "Send time updated."}


@router.put("/branch-channels")
async def update_branch_channels(update: BranchChannelsUpdate, employee_id: str = Query(...)):
    """Enable/disable WhatsApp or in-app for ONE store's daily summary."""
    role = await _get_role(employee_id)
    canonical = normalize_branch(update.branch)
    master = await _branch_master()
    branch_doc = next((b for b in master if b["canonical"] == canonical), None)
    if not branch_doc:
        raise HTTPException(404, f"Unknown branch '{update.branch}'")
    if not await _can_edit_branch(employee_id, role, canonical, branch_doc):
        raise HTTPException(403, "You can only change channels for stores you direct.")
    settings = await get_summary_settings()
    bc = settings.get("branch_channels") or {}
    cur = dict(bc.get(canonical) or {})
    if update.in_app is not None:
        cur["in_app"] = update.in_app
    if update.whatsapp is not None:
        cur["whatsapp"] = update.whatsapp
    bc[canonical] = cur
    await _save_summary_settings({"branch_channels": bc})
    return {"branch": canonical, "channels": _effective_channels({**settings, "branch_channels": bc}, canonical)}


@router.get("/recipient-candidates")
async def recipient_candidates(employee_id: str = Query(...)):
    """Management users who can be picked as recipients of the combined
    all-stores report (Chairman / COO / MD / directors)."""
    role = await _get_role(employee_id)
    if role not in GLOBAL_EDIT_ROLES:
        raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can manage recipients.")
    from helpers.email_settings import normalize_phone_intl
    allowed_roles = ["chairman", "coo", "md", "ceo", "director",
                     "cluster_director", "zonal_director", "superadmin"]
    docs = await db.users.find(
        {"role": {"$in": allowed_roles}, "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "mobile_number": 1, "work_phone": 1},
    ).to_list(400)
    role_rank = {r: i for i, r in enumerate(["chairman", "coo", "md", "ceo", "superadmin",
                                             "director", "cluster_director", "zonal_director"])}
    docs.sort(key=lambda d: (role_rank.get(d.get("role"), 99), d.get("name") or ""))
    return {"candidates": [{
        "employee_id": d["employee_id"], "name": d.get("name"), "role": d.get("role"),
        "has_phone": bool(normalize_phone_intl(d.get("mobile_number") or d.get("work_phone"))),
    } for d in docs]}


@router.get("/preview")
async def preview_endpoint(employee_id: str = Query(...), branch: Optional[str] = None):
    """Compute (without sending) the summary + resolved recipients for a branch,
    or the COO combined report when branch is omitted/COO."""
    settings = await get_summary_settings()
    now = _now_uae()
    if branch and branch.upper() != "COO":
        canonical = normalize_branch(branch)
        master = await _branch_master()
        branch_doc = next((b for b in master if b["canonical"] == canonical), {"canonical": canonical, "name": canonical, "director_id": "", "manager_id": ""})
        label = branch_doc.get("name") or canonical
        msg, summ, _y = await _build_branch_report(canonical, label, now)
        b_data = await _branch_report_data(canonical, now)
        wa_cfg = settings.get("whatsapp") or {}
        rec = await _resolve_recipient_ids(canonical, settings.get("recipient_roles") or ["director"], branch_doc)
        docs = await _load_recipient_docs(list(rec["manager"] | rec["director"]))
        return {
            "scope": "branch", "branch": canonical, "label": label,
            "summary": summ,
            "message": msg,
            "template_message": _branch_multiline_message(label, b_data),
            "template_params": _branch_template_params(label, b_data),
            "template_name": wa_cfg.get("branch_template_name") or "",
            "template_mode": bool(wa_cfg.get("template_mode")),
            "recipients": [{"employee_id": d["employee_id"], "name": d.get("name"),
                            "has_phone": bool(_clean_phone(d.get("mobile_number") or d.get("work_phone")))} for d in docs],
        }
    # COO preview
    coo_msg, company, _n = await _build_coo_report(now)
    coo_cfg = settings.get("coo") or {}
    wa_cfg = settings.get("whatsapp") or {}
    template_stores = _combined_template_stores(settings)
    active = await _active_report_stores()
    display_stores = template_stores + [s for s in active if s not in template_stores]
    coo_data = await _coo_report_data(now, display_stores)
    drift = await _detect_combined_store_drift(settings)
    rdocs = await _resolve_coo_recipient_docs(coo_cfg)
    recipients = [{"employee_id": d["employee_id"], "name": d.get("name"),
                   "has_phone": bool(_clean_phone(d.get("mobile_number") or d.get("work_phone")))} for d in rdocs]
    return {"scope": "coo", "company": company, "message": coo_msg,
            "template_message": _coo_multiline_message(coo_data, display_stores),
            "template_params": _coo_template_params(coo_data, template_stores),
            "template_name": wa_cfg.get("coo_template_name") or "",
            "template_mode": bool(wa_cfg.get("template_mode")),
            "template_drift": drift,
            "recipients": recipients,
            "uses_explicit_recipients": bool([x for x in (coo_cfg.get("recipient_ids") or []) if x])}


@router.post("/send-now")
async def send_now_endpoint(employee_id: str = Query(...), branch: Optional[str] = None):
    """Force-send a summary immediately (manager/director/coo). For testing or
    on-demand dispatch. Branch omitted/'COO' => COO combined."""
    role = await _get_role(employee_id)
    if branch and branch.upper() != "COO":
        canonical = normalize_branch(branch)
        master = await _branch_master()
        branch_doc = next((b for b in master if b["canonical"] == canonical), None)
        if not branch_doc:
            raise HTTPException(404, f"Unknown branch '{branch}'")
        if not await _can_edit_branch(employee_id, role, canonical, branch_doc):
            raise HTTPException(403, "Not authorized to send this store's summary.")
        return await fire_branch_summary(canonical, force=True)
    if role not in GLOBAL_EDIT_ROLES:
        raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can send the COO report.")
    return await fire_coo_summary(force=True)


@router.post("/test-whatsapp")
async def test_whatsapp_endpoint(employee_id: str = Query(...), branch: str = Query(...)):
    """Send a one-tap TEST WhatsApp to a store's daily-summary recipients
    (manager + director) and return a PER-RECIPIENT delivery status so the
    director can verify, before relying on it, that each person is reachable.

    This bypasses the store's WhatsApp on/off toggle on purpose — it's a
    delivery test. In-app is NOT sent (this only verifies WhatsApp)."""
    role = await _get_role(employee_id)
    canonical = normalize_branch(branch)
    master = await _branch_master()
    branch_doc = next((b for b in master if b["canonical"] == canonical), None)
    if not branch_doc:
        raise HTTPException(404, f"Unknown branch '{branch}'")
    if not await _can_edit_branch(employee_id, role, canonical, branch_doc):
        raise HTTPException(403, "You can only test stores you direct.")

    label = branch_doc.get("name") or canonical
    settings = await get_summary_settings()
    rec = await _resolve_recipient_ids(canonical, settings.get("recipient_roles") or ["manager", "director"], branch_doc)
    docs = await _load_recipient_docs(list(rec["manager"] | rec["director"]))

    now = _now_uae()
    message = (
        f"🔔 *Nishka One — TEST*\n"
        f"This is a test of the *{label}* Walk-In Daily Summary WhatsApp.\n"
        f"If you received this, your daily summary delivery is working.\n"
        f"Sent {now.strftime('%d/%m/%Y %H:%M')} (UAE)"
    )

    if not docs:
        return {"branch": canonical, "label": label, "results": [],
                "sent": 0, "failed": 0, "no_phone": 0, "sent_at": None,
                "message": "No manager/director is assigned to this store yet."}

    sent_at = datetime.now(timezone.utc).isoformat()
    results = await _test_whatsapp_per_recipient(docs, message)
    sent = sum(1 for r in results if r["status"] == "sent")
    failed = sum(1 for r in results if r["status"] == "failed")
    no_phone = sum(1 for r in results if r["status"] == "no_phone")
    return {"branch": canonical, "label": label, "results": results,
            "sent": sent, "failed": failed, "no_phone": no_phone, "sent_at": sent_at}


@router.get("/test-whatsapp/status")
async def test_whatsapp_status_endpoint(
    request: Request, employee_id: str = Query(...), branch: Optional[str] = None, since: Optional[str] = None
):
    """TRUE delivery status for the last manual send/test. Re-resolves recipients
    server-side (full phones never leave the server) and returns each one's best
    WhatsApp receipt (pending → sent → delivered → read, or failed) recorded by
    the Engati delivery webhook since `since` (the send timestamp). branch
    omitted/'COO' => the COO combined report's recipients. 'pending' = accepted
    by Engati but no delivered/read/failed receipt yet (or the webhook isn't
    wired)."""
    from helpers.email_settings import normalize_phone_intl
    from helpers.session_auth import current_actor
    from routes.whatsapp_delivery import can_see_delivery
    from routes.whatsapp_engati import latest_status_for_phone
    if not can_see_delivery(current_actor(request)):  # pt.516 — delivery status: 007 + SuperAdmin only
        raise HTTPException(403, "WhatsApp delivery status is only for 007 and Super Admin.")

    role = await _get_role(employee_id)
    settings = await get_summary_settings()
    if not branch or branch.upper() == "COO":
        if role not in GLOBAL_EDIT_ROLES:
            raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can view the COO delivery status.")
        docs = await _resolve_coo_recipient_docs(settings.get("coo") or {})
        scope, label = "COO", "All Stores"
    else:
        canonical = normalize_branch(branch)
        master = await _branch_master()
        branch_doc = next((b for b in master if b["canonical"] == canonical), None)
        if not branch_doc:
            raise HTTPException(404, f"Unknown branch '{branch}'")
        if not await _can_edit_branch(employee_id, role, canonical, branch_doc):
            raise HTTPException(403, "You can only view delivery status for stores you direct.")
        rec = await _resolve_recipient_ids(canonical, settings.get("recipient_roles") or ["manager", "director"], branch_doc)
        docs = await _load_recipient_docs(list(rec["manager"] | rec["director"]))
        scope, label = canonical, branch_doc.get("name") or canonical

    results = []
    for d in docs:
        phone = normalize_phone_intl(d.get("mobile_number") or d.get("work_phone"))
        base = {"employee_id": d.get("employee_id"), "name": d.get("name")}
        if not phone:
            results.append({**base, "phone": "", "delivery_status": "no_phone",
                            "status_at": None, "error": None})
            continue
        receipt = await latest_status_for_phone(phone, since)
        if not receipt:
            results.append({**base, "phone": _mask_phone(phone), "delivery_status": "pending",
                            "status_at": None, "error": None})
        else:
            results.append({**base, "phone": _mask_phone(phone),
                            "delivery_status": receipt.get("status"),
                            "status_at": receipt.get("status_at"),
                            "error": receipt.get("error")})
    counts = {}
    for r in results:
        counts[r["delivery_status"]] = counts.get(r["delivery_status"], 0) + 1
    return {"branch": scope, "label": label, "results": results, "counts": counts}



class TemplateTestRequest(BaseModel):
    scope: str = "coo"               # "coo" (combined) | "branch" (per-store)
    branch: Optional[str] = None     # canonical store for scope="branch"
    template_name: Optional[str] = None  # override the saved name (e.g. the current input)
    dry_run: bool = False            # True → build & return params WITHOUT sending


@router.post("/test-template")
async def test_template_endpoint(req: TemplateTestRequest, employee_id: str = Query(...)):
    """Send the ACTUAL multi-line APPROVED template to the REQUESTER's OWN WhatsApp
    so they can eyeball the layout before the nightly auto-send relies on it.

    scope="coo" → the 14-variable combined template (Leadership/COO, global-edit
    roles only); scope="branch" → the 6-variable per-store template for `branch`
    (must be a store the requester can edit). Only ever messages the requester.
    With dry_run=true it returns the params/payload without sending (safe preview).
    """
    role = await _get_role(employee_id)
    settings = await get_summary_settings()
    wa_cfg = settings.get("whatsapp") or {}
    now = _now_uae()

    from helpers.email_settings import normalize_phone_intl
    from routes.whatsapp_engati import get_engati_config, send_engati_template

    me = await db.users.find_one(
        {"employee_id": str(employee_id), "is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "mobile_number": 1, "work_phone": 1},
    )
    if not me:
        raise HTTPException(404, "Your user record was not found.")
    phone = normalize_phone_intl(me.get("mobile_number") or me.get("work_phone"))
    if not phone and not req.dry_run:
        raise HTTPException(400, "No WhatsApp number is saved on your profile.")

    if req.scope == "branch":
        canonical = normalize_branch(req.branch or REPORT_STORES[0])
        master = await _branch_master()
        branch_doc = next((b for b in master if b["canonical"] == canonical),
                          {"canonical": canonical, "name": canonical, "director_id": "", "manager_id": ""})
        if role not in GLOBAL_EDIT_ROLES and not await _can_edit_branch(employee_id, role, canonical, branch_doc):
            raise HTTPException(403, "You can only test stores you direct.")
        label = branch_doc.get("name") or canonical
        name = (req.template_name or wa_cfg.get("branch_template_name") or "").strip()
        if not name:
            raise HTTPException(400, "Enter the per-store template name first.")
        data = await _branch_report_data(canonical, now)
        params = _branch_template_params(label, data)
        title = f"TEST — {label} Daily Walk-In"
    else:
        if role not in GLOBAL_EDIT_ROLES:
            raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can test the combined template.")
        name = (req.template_name or wa_cfg.get("coo_template_name") or "").strip()
        if not name:
            raise HTTPException(400, "Enter the combined template name first.")
        _tpl_stores = _combined_template_stores(await get_summary_settings())
        data = await _coo_report_data(now, _tpl_stores)
        params = _coo_template_params(data, _tpl_stores)
        title = "TEST — Daily Walk-In Report (All Stores)"

    if req.dry_run:
        return {"scope": req.scope, "template_name": name, "to": _mask_phone(phone),
                "params": params, "dry_run": True}

    cfg = await get_engati_config()
    if not cfg:
        raise HTTPException(400, "WhatsApp (Engati) is not configured.")
    lang = (cfg or {}).get("template_lang") or "en"
    namespace = (cfg or {}).get("namespace")
    tpl: dict = {"name": name, "language": {"code": lang, "policy": "deterministic"},
                 "components": [{"type": "body",
                                 "parameters": [{"type": "text", "text": p} for p in params]}]}
    if namespace:
        tpl["namespace"] = namespace
    res = await send_engati_template(phone, tpl, title=title, config=cfg)
    accepted = bool(res.get("success"))
    return {
        "scope": req.scope, "template_name": name, "to": _mask_phone(phone),
        "params": params, "accepted": accepted,
        "detail": None if accepted else (res.get("error") or "Provider rejected the message."),
        "note": ("Accepted by Engati for delivery — if the template is approved it will "
                 "arrive on your WhatsApp. Use the delivery webhook for true receipts."),
    }


@router.get("/delivery-log")
async def delivery_log_endpoint(employee_id: str = Query(...), limit: int = 50, days: int = 7):
    """Recent WhatsApp delivery receipts (from the ConnectPanels status webhook),
    newest first, enriched with the recipient's name — so leadership can see
    delivered/read/failed per person instead of guessing. Global-edit roles only.
    Empty until the delivery webhook is configured in ConnectPanels."""
    role = await _get_role(employee_id)
    if role not in GLOBAL_EDIT_ROLES:
        raise HTTPException(403, f"Only {', '.join(GLOBAL_EDIT_ROLES)} can view the delivery log.")

    from routes.whatsapp_engati import DELIVERY_RECEIPTS_COLLECTION, _norm_wa_phone, get_engati_config

    days = max(1, min(days, 60))
    limit = max(1, min(limit, 200))
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    docs = await db[DELIVERY_RECEIPTS_COLLECTION].find(
        {"received_at": {"$gte": since}}, {"_id": 0}
    ).sort("received_at", -1).to_list(limit)

    phone_name: Dict[str, str] = {}
    async for u in db.users.find(
        {"is_active": {"$ne": False}}, {"_id": 0, "name": 1, "mobile_number": 1, "work_phone": 1}
    ):
        for ph in (u.get("mobile_number"), u.get("work_phone")):
            n = _norm_wa_phone(ph or "")
            if n:
                phone_name.setdefault(n, u.get("name"))

    items, counts = [], {}
    for d in docs:
        st = d.get("status") or "unknown"
        counts[st] = counts.get(st, 0) + 1
        items.append({
            "name": phone_name.get(_norm_wa_phone(d.get("phone") or ""), "—"),
            "phone": _mask_phone(d.get("phone") or ""),
            "status": st,
            "status_at": d.get("status_at"),
            "error": d.get("error"),
        })

    cfg = await get_engati_config()
    return {
        "items": items, "counts": counts, "days": days,
        "webhook_token": (cfg or {}).get("webhook_token") or "",
        "webhook_path": "/api/whatsapp/engati/delivery-webhook",
        "webhook_configured": bool((cfg or {}).get("webhook_token")),
        "has_receipts": bool(docs),
    }

