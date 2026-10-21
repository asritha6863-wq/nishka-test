"""pt.388 — Pending sales-upload alert.

Every day at 21:00 UAE: if yesterday's Gold / Diamond / Silver sales file has not been uploaded (no rows of that
kind for yesterday's sale date), WhatsApp + in-app the uploaders (everyone who uploaded a sales file in the last
30 days, plus any extra recipients saved in settings) listing exactly which files are missing. One alert per sale
date — the cron never repeats itself for the same day.
"""
import hmac
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from database import db
from helpers.email_settings import normalize_phone_intl
from helpers.notifications import create_bulk_notifications
from helpers.session_auth import actor_rank, current_actor

router = APIRouter(prefix="/api/excel-upload/pending-alert", tags=["Excel Upload"])
cron_router = APIRouter(prefix="/api/cron", tags=["Cron"])
logger = logging.getLogger(__name__)

SETTING = "pending_upload_alert"
LOG = "pending_upload_alert_log"
KINDS = {"gold": "Gold", "diamond": "Diamond", "silver": "Silver"}
UAE = ZoneInfo("Asia/Dubai")
_SEEN: Dict[str, float] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ddmm(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"


DEFAULT_RECIPIENTS = ["007", "107"]  # pt.389 (user decision) — ONLY these two get the 21:00 reminder unless changed in Sales Analysis


async def load_settings() -> dict:
    doc = await db.settings.find_one({"setting_type": SETTING}, {"_id": 0}) or {}
    rec = doc.get("recipients")
    return {"enabled": doc.get("enabled", True), "recipients": list(rec) if isinstance(rec, list) else list(DEFAULT_RECIPIENTS),
            "include_uploaders": bool(doc.get("include_uploaders", False)), "scheme_weekly_enabled": bool(doc.get("scheme_weekly_enabled", True)),
            "uploader_window_days": int(doc.get("uploader_window_days") or 30), "updated_at": doc.get("updated_at"), "updated_by": doc.get("updated_by")}


async def kinds_status(sale_date: str) -> dict:
    """{'gold': rows, 'diamond': rows, 'silver': rows} for one sale date."""
    from routes.excel_upload import SALES_COLLECTION, _KIND_EXPR
    out = {k: 0 for k in KINDS}
    async for g in db[SALES_COLLECTION].aggregate([{"$match": {"date": sale_date, "is_return": {"$ne": True}}},
                                                   {"$group": {"_id": _KIND_EXPR, "n": {"$sum": 1}}}]):
        out[g["_id"]] = g["n"]
    return out


async def recipients(cfg: Optional[dict] = None) -> list:
    """Explicit recipient list (default 007 + 107); recent uploaders only when `include_uploaders` is on."""
    from routes.excel_upload import UPLOAD_HISTORY
    cfg = cfg or await load_settings()
    ids = {str(x) for x in cfg["recipients"] if x}
    if cfg.get("include_uploaders"):
        since = (_now() - timedelta(days=cfg["uploader_window_days"])).isoformat()
        ids |= {str(x) for x in await db[UPLOAD_HISTORY].distinct("created_by", {"created_at": {"$gte": since}}) if x and str(x).upper() not in ("SUPERADMIN", "SYSTEM")}
    if not ids:
        return []
    rows = []
    async for u in db.users.find({"employee_id": {"$in": sorted(ids)}, "is_active": {"$ne": False}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "branch_id": 1}):
        rows.append({"employee_id": u["employee_id"], "name": u.get("name"), "branch": u.get("branch_id"),
                     "mobile": normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile")) or "",
                     "source": "listed" if u["employee_id"] in cfg["recipients"] else "uploader"})
    return sorted(rows, key=lambda r: (r["source"], r["employee_id"]))


CRM_STALE_DAYS = 10  # pt.391 — CRM customer data older than this is flagged in the 21:00 reminder


def _base_url() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


async def crm_staleness() -> dict:
    """When was CRM customer data last uploaded? Import log first; before logging existed, the newest contact's created_at."""
    last_at, source = None, None
    log = await db["crm_import_log"].find_one({"kind": "contacts"}, {"_id": 0, "at": 1, "branch": 1, "by": 1, "created": 1}, sort=[("at", -1)])
    if log and log.get("at"):
        last_at, source = str(log["at"]), "import"
    else:
        c = await db["crm_contacts"].find_one({"created_at": {"$ne": None}}, {"_id": 0, "created_at": 1}, sort=[("created_at", -1)])
        if c and c.get("created_at"):
            ca = c["created_at"]
            last_at, source = (ca.isoformat() if isinstance(ca, datetime) else str(ca)), "contacts"
    days = None
    if last_at:
        try:
            dt = datetime.fromisoformat(last_at.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            days = max(0, (_now() - dt).days)
        except ValueError:
            days = None
    return {"last_at": last_at, "days": days, "source": source, "stale": days is None or days >= CRM_STALE_DAYS, "stale_after_days": CRM_STALE_DAYS}


def build_message(sale_date: str, status: dict, crm: Optional[dict] = None) -> Optional[str]:
    missing = [KINDS[k] for k in KINDS if not status.get(k)]
    crm_stale = bool(crm and crm.get("stale"))
    if not missing and not crm_stale:
        return None
    base = _base_url()
    d = datetime.fromisoformat(sale_date)
    lines = []
    if missing:
        done = [f"{KINDS[k]} ✓ ({status[k]} rows)" for k in KINDS if status.get(k)]
        lines += [f"Nishka One — Sales upload PENDING for {_ddmm(sale_date)} ({d.strftime('%A')})",
                  f"Missing: {', '.join(missing)} file{'s' if len(missing) > 1 else ''} not uploaded yet."]
        if done:
            lines.append("Uploaded: " + " · ".join(done))
        lines.append("Please upload tonight so tomorrow's dashboards and daily report are complete.")
        lines.append(f"Upload here: {base}/api/portal?page=sales-analysis")
    else:
        lines.append("Nishka One — CRM customer data upload PENDING")
    if crm_stale:
        if crm.get("last_at"):
            lines.append(f"CRM customer data is {crm['days']} days old (last upload {_ddmm(str(crm['last_at'])[:10])}) — customers billed since then are not in CRM yet. Please import the latest customer file.")
        else:
            lines.append("CRM customer data has never been uploaded — please import the customer file.")
        lines.append(f"Import here: {base}/api/portal?page=crm-admin")
    return "\n".join(lines)


async def run_alert(dry_run: bool = False, sale_date: Optional[str] = None, force: bool = False, requested_by: str = "cron") -> dict:
    cfg = await load_settings()
    today = datetime.now(UAE).date()
    sale_date = sale_date or (today - timedelta(days=1)).isoformat()
    status = await kinds_status(sale_date)
    crm = await crm_staleness()
    msg = build_message(sale_date, status, crm)
    res = {"at": _now().isoformat(), "sale_date": sale_date, "status": status, "dry_run": dry_run, "enabled": cfg["enabled"], "crm": crm,
           "missing": [k for k in KINDS if not status.get(k)], "message": msg, "recipients": [], "sent": 0, "skipped": None}
    async def _skip(reason: str) -> dict:
        res["skipped"] = reason
        if not dry_run:  # a real cron run that skipped is still "the last run" for the Sales Analysis line
            await db.settings.update_one({"setting_type": SETTING + "_last_run"}, {"$set": {"setting_type": SETTING + "_last_run", "run": res}}, upsert=True)
        return res
    if not msg:
        return await _skip("all files uploaded · CRM data fresh")
    if not cfg["enabled"] and not dry_run:
        return await _skip("alert disabled in settings")
    if not dry_run and not force and await db[LOG].find_one({"sale_date": sale_date, "dry_run": False}, {"_id": 1}):
        return await _skip("already sent for this sale date")
    people = await recipients(cfg)
    if not dry_run:
        from routes.whatsapp_service import send_whatsapp_text
        for p in people:
            if p["mobile"]:
                try:
                    r = await send_whatsapp_text(p["mobile"], msg, context={"module": "routes.upload_alerts", "kind": "pending_upload", "employee_id": p["employee_id"]})
                    p["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
                except Exception as e:  # noqa: BLE001
                    p["whatsapp"] = f"failed: {e}"[:80]
            else:
                p["whatsapp"] = "no mobile"
            res["sent"] += 1
        if people:
            title = f"Sales upload pending — {_ddmm(sale_date)}" if res["missing"] else "CRM customer data upload pending"
            await create_bulk_notifications([p["employee_id"] for p in people], title, msg, "pending_upload_alert",
                                            reference_type="sales_upload", reference_id=sale_date)
    else:
        for p in people:
            p["whatsapp"] = "dry run"
    res["recipients"] = people
    await db[LOG].insert_one({**res, "requested_by": requested_by})
    res.pop("_id", None)
    # pt.389 — a dry-run preview must not hide the last REAL 21:00 send on the Sales Analysis line
    await db.settings.update_one({"setting_type": SETTING + ("_last_preview" if dry_run else "_last_run")},
                                 {"$set": {"setting_type": SETTING + ("_last_preview" if dry_run else "_last_run"), "run": res}}, upsert=True)
    return res


# ───────────── pt.391 — Monday 14:00 UAE: scheme Installment Report not uploaded this week ─────────────
SCHEME_LOG = "scheme_upload_reminder_log"


def _week_start_uae() -> datetime:
    """Monday 00:00 UAE of the current week, as an aware UTC datetime."""
    now_uae = datetime.now(UAE)
    monday = (now_uae - timedelta(days=now_uae.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return monday.astimezone(timezone.utc)


async def scheme_weekly_check() -> dict:
    from routes.scheme_payouts import scheme_upload_recency
    rec = await scheme_upload_recency(1)
    ws = _week_start_uae()
    last = rec.get("last")
    uploaded_this_week = False
    if last and last.get("uploaded_at"):
        try:
            uploaded_this_week = datetime.fromisoformat(last["uploaded_at"]) >= ws
        except ValueError:
            uploaded_this_week = False
    return {"week_start": ws.astimezone(UAE).date().isoformat(), "uploaded_this_week": uploaded_this_week, "last": last, "days_since_last": rec.get("days_since_last")}


def build_scheme_message(chk: dict) -> Optional[str]:
    if chk["uploaded_this_week"]:
        return None
    last = chk.get("last") or {}
    lines = ["Nishka One — Scheme Installment Report NOT uploaded this week"]
    if last.get("uploaded_at"):
        lines.append(f"Last upload: {_ddmm(str(last['uploaded_at'])[:10])} ({chk.get('days_since_last')} days ago) · report as of {_ddmm(str(last.get('report_as_of') or '')[:10]) if last.get('report_as_of') else '—'} · by {last.get('uploaded_by') or ''}")
    else:
        lines.append("No Installment Report has ever been uploaded.")
    lines.append("Scheme Customers, overdue reminders and the Monday payout sheet all run on this report — please export it from POS and upload today.")
    lines.append(f"Upload here: {_base_url()}/api/portal?page=scheme-customers")
    return "\n".join(lines)


async def run_scheme_weekly(dry_run: bool = False, force: bool = False, requested_by: str = "cron") -> dict:
    cfg = await load_settings()
    chk = await scheme_weekly_check()
    msg = build_scheme_message(chk)
    res = {"at": _now().isoformat(), "week_start": chk["week_start"], "dry_run": dry_run, "enabled": cfg["scheme_weekly_enabled"], "check": chk, "message": msg, "recipients": [], "sent": 0, "skipped": None}
    async def _skip(reason: str) -> dict:
        res["skipped"] = reason
        if not dry_run:
            await db.settings.update_one({"setting_type": SETTING + "_scheme_last_run"}, {"$set": {"setting_type": SETTING + "_scheme_last_run", "run": res}}, upsert=True)
        return res
    if not msg:
        return await _skip(f"report uploaded this week ({_ddmm(str(chk['last']['uploaded_at'])[:10])})")
    if not cfg["scheme_weekly_enabled"] and not dry_run:
        return await _skip("weekly scheme reminder disabled in settings")
    if not dry_run and not force and await db[SCHEME_LOG].find_one({"week_start": chk["week_start"], "dry_run": False}, {"_id": 1}):
        return await _skip("already sent this week")
    people = await recipients(cfg)
    if not dry_run:
        from routes.whatsapp_service import send_whatsapp_text
        for p in people:
            if p["mobile"]:
                try:
                    r = await send_whatsapp_text(p["mobile"], msg, context={"module": "routes.upload_alerts", "kind": "scheme_upload_weekly", "employee_id": p["employee_id"]})
                    p["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
                except Exception as e:  # noqa: BLE001
                    p["whatsapp"] = f"failed: {e}"[:80]
            else:
                p["whatsapp"] = "no mobile"
            res["sent"] += 1
        if people:
            await create_bulk_notifications([p["employee_id"] for p in people], "Scheme report not uploaded this week", msg, "scheme_upload_reminder",
                                            reference_type="scheme_upload", reference_id=chk["week_start"])
    else:
        for p in people:
            p["whatsapp"] = "dry run"
    res["recipients"] = people
    await db[SCHEME_LOG].insert_one({**res, "requested_by": requested_by})
    res.pop("_id", None)
    await db.settings.update_one({"setting_type": SETTING + ("_scheme_last_preview" if dry_run else "_scheme_last_run")},
                                 {"$set": {"setting_type": SETTING + ("_scheme_last_preview" if dry_run else "_scheme_last_run"), "run": res}}, upsert=True)
    return res


async def scheme_weekly_status() -> dict:
    cfg = await load_settings()
    chk = await scheme_weekly_check()
    last = (await db.settings.find_one({"setting_type": SETTING + "_scheme_last_run"}, {"_id": 0}) or {}).get("run")
    return {"enabled": cfg["scheme_weekly_enabled"], "schedule": "Monday 14:00 UAE", "check": chk, "would_send": build_scheme_message(chk), "last_run": last,
            "already_sent_this_week": bool(await db[SCHEME_LOG].find_one({"week_start": chk["week_start"], "dry_run": False}, {"_id": 1}))}


def _management(me: dict) -> bool:
    return actor_rank(me) >= 50 or (me.get("role") or "").lower() in {"manager", "director", "cluster_director", "zonal_director", "hr", "coo", "chairman", "md", "admin", "ceo"} or bool(me.get("is_admin"))


def _ho(me: dict) -> bool:
    return actor_rank(me) >= 90 or (me.get("role") or "").lower() in {"hr", "admin", "ceo", "md", "chairman", "coo"} or bool(me.get("is_admin"))


@router.get("/status")
async def status(request: Request):
    me = current_actor(request)
    if not _management(me):
        raise HTTPException(status_code=403, detail="Management only")
    cfg = await load_settings()
    today = datetime.now(UAE).date()
    y = (today - timedelta(days=1)).isoformat()
    st = await kinds_status(y)
    last = (await db.settings.find_one({"setting_type": SETTING + "_last_run"}, {"_id": 0}) or {}).get("run")
    last_preview = (await db.settings.find_one({"setting_type": SETTING + "_last_preview"}, {"_id": 0}) or {}).get("run")
    crm = await crm_staleness()
    return {"settings": cfg, "yesterday": y, "yesterday_status": st, "missing_now": [k for k in KINDS if not st.get(k)], "crm": crm,
            "would_send": build_message(y, st, crm), "recipients": await recipients(cfg), "last_run": last, "last_preview": last_preview, "schedule": "21:00 UAE daily",
            "already_sent_for_yesterday": bool(await db[LOG].find_one({"sale_date": y, "dry_run": False}, {"_id": 1})),
            "scheme_weekly": await scheme_weekly_status()}


@router.put("/settings")
async def put_settings(request: Request, body: dict):
    me = current_actor(request)
    if not _ho(me):
        raise HTTPException(status_code=403, detail="HO only")
    upd = {"setting_type": SETTING, "updated_at": _now().isoformat(), "updated_by": me.get("employee_id")}
    if "enabled" in body:
        upd["enabled"] = bool(body["enabled"])
    if "recipients" in body:
        ids = []
        for x in (body.get("recipients") or []):
            x = str(x).strip()
            if x.isdigit():
                x = x.zfill(3)
            if x and x not in ids:
                ids.append(x)
        known = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
        unknown = [x for x in ids if x not in known]
        if unknown:
            raise HTTPException(status_code=400, detail=f"Unknown / inactive employee ID: {', '.join(unknown)}")
        upd["recipients"] = ids
    if "include_uploaders" in body:
        upd["include_uploaders"] = bool(body["include_uploaders"])
    if "scheme_weekly_enabled" in body:
        upd["scheme_weekly_enabled"] = bool(body["scheme_weekly_enabled"])
    if "uploader_window_days" in body:
        try:
            upd["uploader_window_days"] = max(7, min(int(body["uploader_window_days"] or 30), 120))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="uploader_window_days must be a number")
    cur = await load_settings()
    if not ({**cur, **upd}.get("recipients")) and not {**cur, **upd}.get("include_uploaders"):
        raise HTTPException(status_code=400, detail="Keep at least one recipient (or turn on 'also notify recent uploaders') — otherwise nobody gets the 21:00 reminder")
    await db.settings.update_one({"setting_type": SETTING}, {"$set": upd}, upsert=True)
    return {"success": True, "settings": await load_settings()}


@router.post("/run")
async def run_now(request: Request, dry_run: bool = Query(True), sale_date: Optional[str] = Query(None), force: bool = Query(False)):
    me = current_actor(request)
    if not _management(me):
        raise HTTPException(status_code=403, detail="Management only")
    if not dry_run and not _ho(me):
        raise HTTPException(status_code=403, detail="Only HO can send the alert manually")
    return await run_alert(dry_run=dry_run, sale_date=sale_date, force=force, requested_by=str(me.get("employee_id") or ""))


@router.get("/scheme-weekly/status")
async def scheme_weekly_status_route(request: Request):
    me = current_actor(request)
    if not _management(me):
        raise HTTPException(status_code=403, detail="Management only")
    return {**(await scheme_weekly_status()), "recipients": await recipients()}


@router.post("/scheme-weekly/run")
async def scheme_weekly_run_now(request: Request, dry_run: bool = Query(True), force: bool = Query(False)):
    me = current_actor(request)
    if not _management(me):
        raise HTTPException(status_code=403, detail="Management only")
    if not dry_run and not _ho(me):
        raise HTTPException(status_code=403, detail="Only HO can send the reminder manually")
    return await run_scheme_weekly(dry_run=dry_run, force=force, requested_by=str(me.get("employee_id") or ""))


def _cron_auth(request: Request) -> None:
    secret = os.environ.get("WEBHOOK_CRON_SECRET") or ""
    auth = request.headers.get("authorization") or ""
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")


@cron_router.post("/scheme-upload-reminder")
async def cron_scheme_upload_reminder(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    _cron_auth(request)
    run_id = "scheme-upload-reminder:" + (request.headers.get("x-webhook-id") or _now().strftime("%Y%m%dT%H%M"))
    now = _now().timestamp()
    if run_id in _SEEN:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)
    _SEEN[run_id] = now

    async def work():
        try:
            res = await run_scheme_weekly(dry_run=False)
            logger.info("scheme-upload-reminder: %s", res.get("skipped") or f"sent to {res.get('sent')}")
        except Exception as e:  # noqa: BLE001
            logger.exception("scheme-upload-reminder failed: %s", e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)


@cron_router.post("/pending-upload-alert")
async def cron_pending_upload_alert(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    secret = os.environ.get("WEBHOOK_CRON_SECRET") or ""
    auth = request.headers.get("authorization") or ""
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    run_id = "pending-upload:" + (request.headers.get("x-webhook-id") or _now().strftime("%Y%m%dT%H%M"))
    now = _now().timestamp()
    for k in [k for k, v in _SEEN.items() if now - v > 86400]:
        _SEEN.pop(k, None)
    if run_id in _SEEN:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)
    _SEEN[run_id] = now

    async def work():
        try:
            res = await run_alert(dry_run=False)
            logger.info("[pending-upload] %s → missing %s, %s recipient(s), %s", run_id, res.get("missing"), len(res.get("recipients") or []), res.get("skipped") or "sent")
        except Exception as e:  # noqa: BLE001
            logger.error("[pending-upload] %s failed: %s", run_id, e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)
