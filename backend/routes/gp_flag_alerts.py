"""pt.358 — Profit-warning (capped bill) alerts.

A bill the implausible-GP guard caps is NOT counted in GP or incentives until a
GP manager accepts it in Sales Analysis → Profit warnings. Two nudges make sure
that review happens before payout:
  • upload alert — right after a sales upload that leaves capped bills: the
    affected store's director(s) + HR (+ extra ids) get the list;
  • pre-payout reminder — from `reminder_day` of each month at `hour_uae`,
    once a day while last month still has open capped bills.
"""
import asyncio
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from database import db
from helpers.gp_expr import get_gp_plausible_ratio
from helpers.gp_flags import ddmm, month_range, open_capped_rows
from routes.procurement_alerts import UAE, _base_url, _contacts, _dispatch, _iso, _now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/gp-flags/alerts", tags=["GP flags"])
SETTINGS_ID = "gp_flag_alerts"
LOG = "gp_flag_alert_log"
DEFAULTS = {"enabled": True, "upload_alert": True, "reminder_day": 1, "hour_uae": 9, "extra_ids": [], "notify_hr": True}
_DIRECTOR_ROLES = ["director", "zonal_director"]
_MONTHS = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


async def get_settings() -> dict:
    doc = await db.app_settings.find_one({"_id": SETTINGS_ID}) or {}
    return {**DEFAULTS, **{k: v for k, v in doc.items() if k != "_id"}}


def _fix_link(batch_id: Optional[str]) -> str:
    base = f"{_base_url()}/api/portal?page=sales-analysis"
    return f"{base}&gp_batch={batch_id}" if batch_id else base


def _row_link(r: dict) -> str:
    """One-tap portal link → login → Profit warnings for the upload with THIS bill pre-selected for 'Count full profit'."""
    return f"{_fix_link(r.get('upload_batch_id'))}&trust_row={r.get('row_fingerprint') or ''}"


def _first(name: str) -> str:
    return (str(name or "").split() or ["there"])[0].title()


async def _recipients(branches: set, cfg: dict) -> list:
    """Store / zonal directors whose scope covers one of `branches` (tagged with the branches they cover),
    HR (role hr) and `extra_ids` chain-wide. [{employee_id, name, mobile, email, branches:set|None}]"""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    want = {normalize_branch(b) or b for b in branches if b}
    out, seen = [], set()

    def add(p, brs):
        if p["employee_id"] in seen:
            return
        seen.add(p["employee_id"])
        out.append({**p, "branches": brs})

    extra = [str(x) for x in (cfg.get("extra_ids") or []) if str(x)]
    for p in (await _contacts({"employee_id": {"$in": extra}}) if extra else []):
        add(p, None)
    if cfg.get("notify_hr", True):
        for p in await _contacts({"role": "hr"}):
            add(p, None)
    directors = await _contacts({"role": {"$in": _DIRECTOR_ROLES}})
    scopes = await asyncio.gather(*[get_user_allowed_branches(db, p["employee_id"]) for p in directors])
    for p, allowed in zip(directors, scopes):
        covered = want if allowed is None else ({normalize_branch(b) or b for b in allowed} & want)
        if covered:
            add(p, covered)
    return out


def _rows_for(rows: list, branches) -> list:
    if branches is None:
        return rows
    from helpers.branch_scope import normalize_branch
    return [r for r in rows if (normalize_branch(r.get("branch") or "") or r.get("branch")) in branches]


def _line(r: dict) -> str:
    return (f"{r.get('branch')} · {ddmm(r.get('date'))} · {r.get('invoice_no')} · {r.get('sales_person')} · sale AED {float(r.get('net_amount') or 0):,.2f} "
            f"· GP {r.get('gp_pct')}% → AED {float(r.get('excluded_profit') or 0):,.2f} not counted")


def _messages(rows: list, first: str, label: str, links: list, row_links: Optional[dict] = None) -> tuple:
    n = len(rows)
    row_links = row_links or {}
    excluded = round(sum(float(r.get("excluded_profit") or 0) for r in rows), 2)
    cap = round(get_gp_plausible_ratio() * 100)
    stores = sorted({r.get("branch") or "?" for r in rows})
    head = f"{n} profit warning{'s' if n != 1 else ''} to review — {label}"

    def wa_line(r):
        lk = row_links.get(r.get("row_fingerprint"))
        return _line(r) + (f" · Count full profit: {lk}" if lk else "")

    wa = (f"Hi {first}, {n} bill{'s' if n != 1 else ''} {label} ({', '.join(stores)}) exceed the {cap}% GP cap and are NOT counted in GP or incentives "
          f"until reviewed — AED {excluded:,.2f} excluded. | " + " | ".join(wa_line(r) for r in rows[:3])
          + (f" | +{n - 3} more" if n > 3 else "") + f" | Review all (Count full profit / leave capped): {links[0][1]}")
    trs = "".join(
        f"<tr style='background:{'#fff' if i % 2 else '#FAFAFA'}'><td style='padding:6px 8px'>{ddmm(r.get('date'))}</td><td style='padding:6px 8px'>{r.get('branch') or ''}</td>"
        f"<td style='padding:6px 8px;font-family:monospace'>{r.get('invoice_no') or ''}</td><td style='padding:6px 8px'>{r.get('sales_person') or ''}</td>"
        f"<td style='padding:6px 8px'>{(r.get('product') or '')[:40]}</td><td style='padding:6px 8px;text-align:right'>{float(r.get('net_amount') or 0):,.2f}</td>"
        f"<td style='padding:6px 8px;text-align:right'>{r.get('gp_pct')}%</td><td style='padding:6px 8px;text-align:right'><b>{float(r.get('excluded_profit') or 0):,.2f}</b></td>"
        f"<td style='padding:6px 8px;text-align:center'><a href='{_row_link(r)}' style='background:#2d6a4f;color:#fff;text-decoration:none;padding:4px 10px;border-radius:6px;font-size:11px;font-weight:700;white-space:nowrap'>Count full profit</a></td></tr>"
        for i, r in enumerate(rows[:60]))
    btns = "".join(f"<a href='{u}' style='background:#7A1E38;color:#fff;text-decoration:none;padding:9px 16px;border-radius:8px;font-weight:700;display:inline-block;margin:4px 6px 4px 0'>{t}</a>" for t, u in links)
    html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937;max-width:820px'><h2 style='color:#B45309;margin:0 0 8px'>{head}</h2>"
            f"<p>Hi {first}, the bills below have a GP above <b>{cap}%</b> of the sale, so the implausible-GP guard counts them as <b>0</b> in every report "
            f"and in the salesperson's incentive (<b>AED {excluded:,.2f}</b> excluded in total). Please review them before payout: "
            f"<b>Count full profit</b> if the bill is genuine (one tap per bill below — you will be asked to sign in), or leave it capped if the source row is wrong.</p>"
            f"<table style='border-collapse:collapse;font-size:12px;width:100%'><thead><tr style='background:#7A1E38;color:#fff'>"
            f"<th style='padding:6px 8px;text-align:left'>Date</th><th style='padding:6px 8px;text-align:left'>Store</th><th style='padding:6px 8px;text-align:left'>Invoice</th>"
            f"<th style='padding:6px 8px;text-align:left'>Salesperson</th><th style='padding:6px 8px;text-align:left'>Product</th><th style='padding:6px 8px'>Sale</th>"
            f"<th style='padding:6px 8px'>GP %</th><th style='padding:6px 8px'>Not counted</th><th style='padding:6px 8px'>Action</th></tr></thead><tbody>{trs}</tbody></table>"
            + (f"<p style='color:#6B7280;font-size:12px'>+{n - 60} more in the portal.</p>" if n > 60 else "")
            + f"<p>{btns}</p><p style='color:#6B7280;font-size:12px'>Auto-generated by Nishka One · Sales Analysis → Profit warnings. Directors can act on bills in their own stores; Finance / Javeed / Tharique on all.</p></div>")
    return head, wa, f"[Nishka One] {head}", html


def _links_for(rows: list) -> list:
    batches = []
    for r in rows:
        b = r.get("upload_batch_id")
        if b and b not in batches:
            batches.append(b)
    if not batches:
        return [("Open Sales Analysis", _fix_link(None))]
    return [(f"Review upload {b}", _fix_link(b)) for b in batches[:6]]


async def _send(rows: list, label: str, kind: str, ref_id: str, cfg: dict, dry_run: bool = False, requested_by: str = "") -> dict:
    from routes.procurement import get_settings as _proc_settings
    from routes.procurement_alerts import short_link
    people = await _recipients({r.get("branch") for r in rows}, cfg)
    previews, sent = [], []
    settings = None if dry_run else await _proc_settings()
    short: dict = {}

    async def links_for_wa(mine: list) -> dict:
        # WhatsApp-friendly short "Count full profit" links for the first 3 bills (long links in dry-run previews)
        out = {}
        for r in mine[:3]:
            fp = r.get("row_fingerprint")
            if not fp:
                continue
            if fp not in short:
                short[fp] = _row_link(r) if dry_run else await short_link(_row_link(r))
            out[fp] = short[fp]
        return out

    for p in people:
        mine = _rows_for(rows, p["branches"])
        if not mine:
            continue
        links = _links_for(mine)
        head, wa, subject, html = _messages(mine, _first(p.get("name")), label, links, await links_for_wa(mine))
        if dry_run:
            previews.append({"employee_id": p["employee_id"], "name": p["name"], "role": p.get("role"), "has_mobile": bool(p.get("mobile")), "has_email": bool(p.get("email")),
                             "branches": sorted(p["branches"]) if p["branches"] is not None else "all", "bills": len(mine), "message": wa})
            continue
        sent += await _dispatch(kind=kind, pr={"pr_id": None, "number": ref_id, "branch": ", ".join(sorted({r.get("branch") or "" for r in mine}))}, people=[p],
                                wa_text=wa, subject=subject, html=html, settings=settings,
                                notif_title=head, notif_type="gp_flags_review", ref=("gp_flags", ref_id),
                                notif_message=f"{len(mine)} capped bill{'s' if len(mine) != 1 else ''} · AED {sum(float(r.get('excluded_profit') or 0) for r in mine):,.2f} not counted until reviewed")
    if dry_run:
        return {"dry_run": True, "kind": kind, "label": label, "bills": len(rows), "would_notify": previews}
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": kind, "ref": ref_id, "label": label, "at": _iso(_now()), "by": requested_by or "system",
                              "bills": len(rows), "excluded": round(sum(float(r.get("excluded_profit") or 0) for r in rows), 2), "recipients": sent})
    return {"kind": kind, "label": label, "bills": len(rows), "sent": len(sent), "recipients": sent}


async def run_upload_alert(batch_id: str, requested_by: str = "") -> dict:
    cfg = await get_settings()
    if not cfg.get("enabled", True) or not cfg.get("upload_alert", True):
        return {"skipped": True, "reason": "disabled"}
    rows = await open_capped_rows({"upload_batch_id": batch_id})
    if not rows:
        return {"skipped": True, "reason": "no open capped bills in this upload"}
    hist = await db.excel_uploads.find_one({"upload_id": batch_id}, {"_id": 0, "file_name": 1}) or {}
    label = f"in today's upload {hist.get('file_name') or batch_id}"
    try:
        return await _send(rows, label, "gp_flags_upload", batch_id, cfg, requested_by=requested_by)
    except Exception as e:  # noqa: BLE001
        logger.error("[gp-flags] upload alert failed for %s: %s", batch_id, e)
        return {"error": str(e)}


def _prev_month(now_uae) -> tuple:
    y, m = now_uae.year, now_uae.month - 1
    return (y - 1, 12) if m == 0 else (y, m)


async def run_prepayout_reminder(force: bool = False, dry_run: bool = False, requested_by: str = "", year: Optional[int] = None, month: Optional[int] = None) -> dict:
    cfg = await get_settings()
    now_uae = _now() + UAE
    today = now_uae.strftime("%Y-%m-%d")
    if year is None or month is None:
        year, month = _prev_month(now_uae)
    if not force:
        if not cfg.get("enabled", True):
            return {"skipped": True, "reason": "disabled"}
        if now_uae.day < int(cfg.get("reminder_day") or 1) or now_uae.hour < int(cfg.get("hour_uae") or 9):
            return {"skipped": True, "reason": "before reminder day/time"}
        if (cfg.get("last_run") or {}).get("date") == today:
            return {"skipped": True, "reason": "already ran today"}
    frm, to = month_range(year, month)
    rows = await open_capped_rows({"date": {"$gte": frm, "$lte": to}})
    label = f"for {_MONTHS[month]} {year} (payout review)"
    if not rows:
        if not force:
            await db.app_settings.update_one({"_id": SETTINGS_ID}, {"$set": {"last_run": {"date": today, "at": _iso(_now()), "bills": 0, "sent": 0}}}, upsert=True)
        return {"skipped": True, "reason": f"no open capped bills {label}", "year": year, "month": month}
    res = await _send(rows, label, "gp_flags_prepayout", f"{year}-{month:02d}", cfg, dry_run=dry_run, requested_by=requested_by)
    if not dry_run and not force:
        await db.app_settings.update_one({"_id": SETTINGS_ID}, {"$set": {"last_run": {"date": today, "at": _iso(_now()), "bills": len(rows), "sent": res.get("sent", 0)}}}, upsert=True)
    return {**res, "year": year, "month": month}


_task = None


async def _loop():
    import asyncio
    logger.info("[gp-flags] pre-payout reminder scheduler started")
    await asyncio.sleep(200)
    while True:
        try:
            res = await run_prepayout_reminder()
            if res.get("sent"):
                logger.info("[gp-flags] pre-payout reminder sent to %s recipient(s)", res["sent"])
        except Exception as e:  # noqa: BLE001
            logger.error("[gp-flags] loop error: %s", e)
        await asyncio.sleep(600)


def start_gp_flag_alert_scheduler():
    import asyncio
    global _task
    _task = asyncio.ensure_future(_loop())


async def _manager(request: Request) -> dict:
    from routes.excel_upload import _can_trust_gp
    from helpers.session_auth import current_actor
    try:
        return await _can_trust_gp(request)
    except HTTPException:
        actor = dict(current_actor(request) or {})
        if (actor.get("role") or "").lower() == "hr":
            return actor
        raise HTTPException(status_code=403, detail="Only GP managers (Tharique, Javeed, Finance, admins) or HR can manage profit-warning alerts")


class SettingsIn(BaseModel):
    enabled: Optional[bool] = None
    upload_alert: Optional[bool] = None
    reminder_day: Optional[int] = None
    hour_uae: Optional[int] = None
    extra_ids: Optional[list] = None
    notify_hr: Optional[bool] = None


async def _open_summary(year: int, month: int) -> dict:
    frm, to = month_range(year, month)
    rows = await open_capped_rows({"date": {"$gte": frm, "$lte": to}})
    by_branch: dict = {}
    for r in rows:
        b = by_branch.setdefault(r.get("branch") or "?", {"count": 0, "excluded_gp": 0.0})
        b["count"] += 1
        b["excluded_gp"] = round(b["excluded_gp"] + float(r.get("excluded_profit") or 0), 2)
    return {"year": year, "month": month, "label": f"{_MONTHS[month]} {year}", "count": len(rows),
            "excluded_gp": round(sum(float(r.get("excluded_profit") or 0) for r in rows), 2), "by_branch": by_branch}


@router.get("/settings")
async def alert_settings(request: Request):
    await _manager(request)
    cfg = await get_settings()
    now_uae = _now() + UAE
    py, pm = _prev_month(now_uae)
    branches = set(await db.sales_invoices.distinct("branch", {"date": {"$gte": month_range(py, pm)[0]}}))
    people, last, open_prev, open_cur = await asyncio.gather(
        _recipients(branches, cfg),
        db[LOG].find_one({}, {"_id": 0, "kind": 1, "label": 1, "at": 1, "by": 1, "bills": 1, "recipients": 1}, sort=[("at", -1)]),
        _open_summary(py, pm),
        _open_summary(now_uae.year, now_uae.month),
    )
    return {"settings": cfg, "recipients": [{"employee_id": p["employee_id"], "name": p["name"], "role": p.get("role"), "has_mobile": bool(p.get("mobile")), "has_email": bool(p.get("email")),
                                            "branches": sorted(p["branches"]) if p["branches"] is not None else "all"} for p in people],
            "open_previous_month": open_prev, "open_current_month": open_cur,
            "last_alert": last, "cap_pct": round(get_gp_plausible_ratio() * 100, 1)}


@router.put("/settings")
async def save_alert_settings(body: SettingsIn, request: Request):
    actor = await _manager(request)
    upd: dict = {}
    if body.enabled is not None:
        upd["enabled"] = bool(body.enabled)
    if body.upload_alert is not None:
        upd["upload_alert"] = bool(body.upload_alert)
    if body.notify_hr is not None:
        upd["notify_hr"] = bool(body.notify_hr)
    if body.reminder_day is not None:
        if not 1 <= int(body.reminder_day) <= 28:
            raise HTTPException(status_code=400, detail="Reminder day must be between 1 and 28")
        upd["reminder_day"] = int(body.reminder_day)
    if body.hour_uae is not None:
        if not 6 <= int(body.hour_uae) <= 20:
            raise HTTPException(status_code=400, detail="Hour must be between 06 and 20 (UAE)")
        upd["hour_uae"] = int(body.hour_uae)
    if body.extra_ids is not None:
        ids = [str(x).strip() for x in body.extra_ids if str(x).strip()]
        known = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1})}
        bad = [i for i in ids if i not in known]
        if bad:
            raise HTTPException(status_code=400, detail=f"Unknown employee id(s): {', '.join(bad)}")
        upd["extra_ids"] = ids
    if upd:
        upd["updated_at"] = _iso(_now())
        upd["updated_by"] = str(actor.get("employee_id") or "")
        await db.app_settings.update_one({"_id": SETTINGS_ID}, {"$set": upd}, upsert=True)
    return {"settings": await get_settings()}


@router.post("/run")
async def run_now(request: Request, dry_run: bool = Query(True), year: Optional[int] = Query(None), month: Optional[int] = Query(None, ge=1, le=12),
                  batch_id: Optional[str] = Query(None)):
    """dry_run=true → preview per recipient. batch_id → re-send the upload alert for that upload; else the pre-payout reminder (default: last month)."""
    actor = await _manager(request)
    by = str(actor.get("employee_id") or "")
    if batch_id:
        if dry_run:
            rows = await open_capped_rows({"upload_batch_id": batch_id})
            if not rows:
                return {"dry_run": True, "bills": 0, "would_notify": []}
            return await _send(rows, f"in upload {batch_id}", "gp_flags_upload", batch_id, await get_settings(), dry_run=True)
        return await run_upload_alert(batch_id, requested_by=by)
    return await run_prepayout_reminder(force=True, dry_run=dry_run, requested_by=by, year=year, month=month)


@router.get("/log")
async def alert_log(request: Request, limit: int = Query(20, ge=1, le=100)):
    from routes.whatsapp_delivery import _connection_block, can_see_delivery, receipts_connected
    actor = await _manager(request)
    items = await db[LOG].find({}, {"_id": 0}, sort=[("at", -1)]).to_list(limit)
    conn = await _attach_ticks(items) if can_see_delivery(actor) else await receipts_connected()  # pt.516
    return {"items": items, "connection": await _connection_block(conn, actor)}


_TICK_WINDOW_S = 300


async def _attach_ticks(items: list) -> dict:
    """Pair each alert's WhatsApp sends (whatsapp_send_log: same kind + employee_id, sent just before the log entry) with the
    provider's delivery / read receipts → recipient['tick'] = read · delivered · sent · awaiting · failed · suppressed · no mobile."""
    from datetime import datetime, timedelta
    from routes.whatsapp_delivery import SEND_LOG, receipts_connected, ticks_for
    conn = await receipts_connected()
    if not items:
        return conn
    since = min(it["at"] for it in items if it.get("at"))
    since = (datetime.fromisoformat(since) - timedelta(seconds=_TICK_WINDOW_S)).isoformat()
    rows = await db[SEND_LOG].find({"kind": {"$in": sorted({it.get("kind") for it in items if it.get("kind")})}, "sent_at": {"$gte": since}}, {"_id": 0, "message": 0}).to_list(2000)
    rows = await ticks_for(rows, conn["connected"])
    for it in items:
        at = it.get("at") or ""
        lo = (datetime.fromisoformat(at) - timedelta(seconds=_TICK_WINDOW_S)).isoformat() if at else ""
        for r in it.get("recipients") or []:
            wa = str(r.get("whatsapp") or "")
            if wa == "no mobile" or not wa:
                r["tick"] = "no mobile"
                continue
            mine = [s for s in rows if s.get("kind") == it.get("kind") and str(s.get("employee_id")) == str(r.get("employee_id")) and lo <= s["sent_at"] <= at]
            best = max(mine, key=lambda s: s["sent_at"]) if mine else None
            r["tick"] = best["tick"] if best else ("suppressed" if wa == "suppressed" else "failed" if wa.startswith("failed") else "sent")
            r["tick_at"] = best.get("tick_at") if best else None
            r["tick_error"] = (best.get("tick_error") or best.get("error")) if best else (wa if wa.startswith("failed") else None)
    return conn
