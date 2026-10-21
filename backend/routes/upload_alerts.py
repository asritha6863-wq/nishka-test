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
            "include_uploaders": bool(doc.get("include_uploaders", False)),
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


def build_message(sale_date: str, status: dict) -> Optional[str]:
    missing = [KINDS[k] for k in KINDS if not status.get(k)]
    if not missing:
        return None
    done = [f"{KINDS[k]} ✓ ({status[k]} rows)" for k in KINDS if status.get(k)]
    base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
    d = datetime.fromisoformat(sale_date)
    lines = [f"Nishka One — Sales upload PENDING for {_ddmm(sale_date)} ({d.strftime('%A')})",
             f"Missing: {', '.join(missing)} file{'s' if len(missing) > 1 else ''} not uploaded yet."]
    if done:
        lines.append("Uploaded: " + " · ".join(done))
    lines.append("Please upload tonight so tomorrow's dashboards and daily report are complete.")
    lines.append(f"Upload here: {base}/api/portal?page=sales-analysis")
    return "\n".join(lines)


async def run_alert(dry_run: bool = False, sale_date: Optional[str] = None, force: bool = False, requested_by: str = "cron") -> dict:
    cfg = await load_settings()
    today = datetime.now(UAE).date()
    sale_date = sale_date or (today - timedelta(days=1)).isoformat()
    status = await kinds_status(sale_date)
    msg = build_message(sale_date, status)
    res = {"at": _now().isoformat(), "sale_date": sale_date, "status": status, "dry_run": dry_run, "enabled": cfg["enabled"],
           "missing": [k for k in KINDS if not status.get(k)], "message": msg, "recipients": [], "sent": 0, "skipped": None}
    if not msg:
        res["skipped"] = "all files uploaded"
        return res
    if not cfg["enabled"] and not dry_run:
        res["skipped"] = "alert disabled in settings"
        return res
    if not dry_run and not force and await db[LOG].find_one({"sale_date": sale_date, "dry_run": False}, {"_id": 1}):
        res["skipped"] = "already sent for this sale date"
        return res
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
            await create_bulk_notifications([p["employee_id"] for p in people], f"Sales upload pending — {_ddmm(sale_date)}", msg, "pending_upload_alert",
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
    return {"settings": cfg, "yesterday": y, "yesterday_status": st, "missing_now": [k for k in KINDS if not st.get(k)],
            "would_send": build_message(y, st), "recipients": await recipients(cfg), "last_run": last, "last_preview": last_preview, "schedule": "21:00 UAE daily",
            "already_sent_for_yesterday": bool(await db[LOG].find_one({"sale_date": y, "dry_run": False}, {"_id": 1}))}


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
