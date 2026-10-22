"""pt.395/396 — Customer-data access policy endpoints.

 - who may load customer data (CRM import + Scheme Installment Report) — GET/PUT /api/customer-data/uploaders
 - access audit trail (who viewed / exported which filtered customer list) — GET /api/customer-data/access-log
 - Store-head digest: 10:30 UAE WhatsApp with due-today / overdue counts + one-tap links — cron + status/run-now
 - Uploader reminder: nudge the loading staff when a store has had no CRM customer file for 7+ days — cron + status/run-now
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from database import db
from helpers.customer_access import (ACCESS_LOG, STORE_HEAD_FLAG, _is_admin, can_upload_customer_data, get_uploaders, is_store_head,
                                     set_uploaders, store_head_branches, uploader_names)
from helpers.email_settings import normalize_phone_intl
from helpers.notifications import create_bulk_notifications
from helpers.session_auth import actor_rank, current_actor

router = APIRouter(prefix="/api/customer-data", tags=["customer-data"])
cron_router = APIRouter(prefix="/api/cron", tags=["Cron"])
logger = logging.getLogger(__name__)
UAE = ZoneInfo("Asia/Dubai")
# portal.html: these roles see every module when their portal_access list is EMPTY (director is NOT one of them)
ROLE_BASED_PORTAL_ROLES = {"hr", "coo", "chairman", "superadmin", "it", "md"}
HO_ROLES = {"hr", "admin", "ceo", "md", "chairman", "coo", "superadmin"}
DIGEST_LOG = "store_head_digest_log"
UPLOADER_LOG = "crm_uploader_reminder_log"
CRM_FILE_STALE_DAYS = 7
_SEEN: Dict[str, float] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ho(me: dict) -> bool:
    return _is_admin(me) or actor_rank(me) >= 90 or str(me.get("role") or "").lower() in HO_ROLES


def _first(name: str) -> str:
    n = (str(name or "").strip().split() or [""])[0]
    return n[:1].upper() + n[1:].lower() if n else "there"


def _base_url() -> str:
    from routes.upload_alerts import _base_url as _b
    return _b()


def _ddmm(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if iso and len(iso) >= 10 else (iso or "—")


def _money(v) -> str:
    return f"{float(v or 0):,.0f}"


# ───────────────────────────── uploaders ─────────────────────────────
@router.get("/uploaders")
async def list_uploaders(request: Request):
    me = current_actor(request)
    eid = str(me.get("employee_id") or "")
    sh = await store_head_branches(eid)
    return {"uploaders": await uploader_names(), "can_upload": await can_upload_customer_data(me), "can_manage": _is_admin(me),
            "store_head": sh is not None, "store_branches": sorted(sh) if sh else [], "can_review": _ho(me)}


@router.put("/uploaders")
async def save_uploaders(request: Request, body: dict = Body(...)):
    me = current_actor(request)
    if not _is_admin(me):
        raise HTTPException(status_code=403, detail="Only an admin can change who uploads customer data")
    ids = body.get("ids") or []
    if not isinstance(ids, list):
        raise HTTPException(status_code=400, detail="ids must be a list of employee IDs")
    ids = [str(i).strip() for i in ids if str(i).strip()]
    found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1})}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=400, detail="Unknown employee ID(s): " + ", ".join(missing))
    heads = [i for i in ids if await is_store_head(i)]
    if heads:
        raise HTTPException(status_code=400, detail="Store heads are view-only and cannot be uploaders: " + ", ".join(heads))
    saved = await set_uploaders(ids, str(me.get("employee_id") or ""))
    # uploaders need the two portal modules to reach the upload controls — never shrink a role-based (empty-list) executive
    async for u in db.users.find({"employee_id": {"$in": saved}, STORE_HEAD_FLAG: {"$ne": True}}, {"_id": 0, "employee_id": 1, "role": 1, "portal_access": 1}):
        pa = list(u.get("portal_access") or [])
        if pa or str(u.get("role") or "").lower() not in ROLE_BASED_PORTAL_ROLES:
            await db.users.update_one({"employee_id": u["employee_id"]}, {"$addToSet": {"portal_access": {"$each": ["crm-admin", "scheme-customers"]}}})
    return {"uploaders": await uploader_names()}


# ───────────────────────────── access audit trail (pt.396) ─────────────────────────────
@router.get("/access-log")
async def access_log(request: Request, days: int = Query(30, ge=1, le=365), employee_id: Optional[str] = Query(None), module: Optional[str] = Query(None),
                     action: Optional[str] = Query(None), limit: int = Query(200, ge=1, le=2000)):
    """HO review: who viewed / exported which filtered customer list (store heads + store-scoped staff)."""
    me = current_actor(request)
    if not _ho(me):
        raise HTTPException(status_code=403, detail="Head office only")
    q: dict = {"at": {"$gte": (_now() - timedelta(days=days)).isoformat()}}
    if employee_id:
        q["employee_id"] = str(employee_id)
    if module in ("scheme", "crm"):
        q["module"] = module
    if action in ("view", "export"):
        q["action"] = action
    rows = [r async for r in db[ACCESS_LOG].find(q, {"_id": 0}).sort("at", -1).limit(limit)]
    summary = []
    async for g in db[ACCESS_LOG].aggregate([{"$match": q}, {"$group": {"_id": "$employee_id", "name": {"$last": "$name"}, "views": {"$sum": {"$cond": [{"$eq": ["$action", "view"]}, 1, 0]}},
                                                                     "exports": {"$sum": {"$cond": [{"$eq": ["$action", "export"]}, 1, 0]}}, "rows_exported": {"$sum": {"$cond": [{"$eq": ["$action", "export"]}, "$rows", 0]}},
                                                                     "last": {"$max": "$at"}, "stores": {"$addToSet": "$stores"}, "store_head": {"$max": "$store_head"}}},
                                              {"$sort": {"last": -1}}]):
        summary.append({"employee_id": g["_id"], "name": g.get("name") or "", "views": g["views"], "exports": g["exports"], "rows_exported": g["rows_exported"], "last": g["last"],
                        "stores": sorted({s for arr in g.get("stores") or [] for s in (arr or [])}), "store_head": bool(g.get("store_head"))})
    return {"days": days, "rows": rows, "summary": summary, "total": await db[ACCESS_LOG].count_documents(q)}


# ───────────────────────────── store-head digest (pt.396) ─────────────────────────────
async def _store_heads() -> list:
    out = []
    async for u in db.users.find({STORE_HEAD_FLAG: True, "is_active": {"$ne": False}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "crm_branches": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1}):
        stores = [str(b).upper() for b in (u.get("crm_branches") or []) if b]
        if stores:
            out.append({"employee_id": u["employee_id"], "name": u.get("name") or "", "stores": stores,
                        "mobile": normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile")) or ""})
    return sorted(out, key=lambda r: r["employee_id"])


async def store_digest_counts(stores: list) -> dict:
    from routes.scheme_payouts import COL, _fu_filter, _today_uae
    today = _today_uae().isoformat()
    base = {"source": "pos_report", "store_branch": {"$in": stores}}

    async def agg(extra: dict, amount_field: str) -> dict:
        g = [x async for x in db[COL].aggregate([{"$match": {**base, **extra}}, {"$group": {"_id": None, "n": {"$sum": 1}, "amount": {"$sum": {"$ifNull": [f"${amount_field}", 0]}}}}])]
        return {"n": g[0]["n"], "amount": round(float(g[0]["amount"] or 0), 2)} if g else {"n": 0, "amount": 0.0}

    import asyncio
    due_today, due_7d, overdue, lapsed, missed, paid_recent = await asyncio.gather(
        agg(_fu_filter("due_today", today), "first_installment_amount"), agg(_fu_filter("due_7d", today), "first_installment_amount"),
        agg({"crm.state": "overdue"}, "crm.amount_due"), agg({"crm.state": "lapsed"}, "crm.amount_due"),
        agg(_fu_filter("missed", today), "crm.amount_due"), agg(_fu_filter("paid_recent", today), "first_installment_amount"))
    return {"today": today, "stores": stores, "due_today": due_today, "due_7d": due_7d, "overdue": overdue, "lapsed": lapsed, "missed": missed, "paid_recent": paid_recent["n"]}


def build_digest_message(head: dict, c: dict) -> Optional[str]:
    if not (c["due_today"]["n"] or c["overdue"]["n"] or c["lapsed"]["n"] or c["missed"]["n"]):
        return None
    base = _base_url()
    store = " + ".join(head["stores"])
    lines = [f"Good morning {_first(head['name'])} — {store} scheme customers, {_ddmm(c['today'])}",
             f"Due today: {c['due_today']['n']} (AED {_money(c['due_today']['amount'])})" + (f" · next 7 days: {c['due_7d']['n']}" if c["due_7d"]["n"] else ""),
             f"Overdue: {c['overdue']['n']} (AED {_money(c['overdue']['amount'])} to collect)" + (f" · stopped 3+ months: {c['lapsed']['n']}" if c["lapsed"]["n"] else "")]
    if c["missed"]["n"]:
        lines.append(f"Promise missed: {c['missed']['n']} — promised to pay but still pending")
    if c.get("paid_recent"):
        lines.append(f"Paid since the last report: {c['paid_recent']}")
    lines.append(f"Due today list: {base}/api/portal?page=scheme-customers&fu=due_today")
    lines.append(f"Overdue list: {base}/api/portal?page=scheme-customers&state=overdue")
    return "\n".join(lines)


async def run_store_head_digest(dry_run: bool = False, force: bool = False, requested_by: str = "cron", only: Optional[str] = None, persist: bool = True) -> dict:
    import asyncio
    today = datetime.now(UAE).date().isoformat()
    res = {"at": _now().isoformat(), "date": today, "dry_run": dry_run, "recipients": [], "sent": 0, "skipped": []}
    heads = [h for h in await _store_heads() if not only or h["employee_id"] == only]
    if not heads:
        res["skipped"].append("no store heads configured")
    sent_today = {r["employee_id"] async for r in db[DIGEST_LOG].find({"date": today, "dry_run": False}, {"_id": 0, "employee_id": 1})}
    all_counts = await asyncio.gather(*[store_digest_counts(h["stores"]) for h in heads])  # heads in parallel — the HO panel waits on this
    for h, counts in zip(heads, all_counts):
        msg = build_digest_message(h, counts)
        entry = {**h, "counts": {k: v for k, v in counts.items() if k not in ("stores",)}, "message": msg, "whatsapp": None}
        if not msg:
            entry["whatsapp"] = "nothing due or overdue — skipped"
        elif not dry_run and not force and h["employee_id"] in sent_today:
            entry["whatsapp"] = "already sent today"
        elif dry_run:
            entry["whatsapp"] = "dry run" + (" (already sent today)" if h["employee_id"] in sent_today else "")
        else:
            if h["mobile"]:
                try:
                    from routes.whatsapp_service import send_whatsapp_text
                    r = await send_whatsapp_text(h["mobile"], msg, context={"module": "routes.customer_access", "kind": "store_head_digest", "employee_id": h["employee_id"]})
                    entry["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
                except Exception as e:  # noqa: BLE001
                    entry["whatsapp"] = f"failed: {e}"[:80]
            else:
                entry["whatsapp"] = "no mobile"
            await create_bulk_notifications([h["employee_id"]], f"{' + '.join(h['stores'])} scheme digest {_ddmm(today)}", msg, "store_head_digest",
                                            reference_type="scheme_digest", reference_id=today)
            await db[DIGEST_LOG].insert_one({"date": today, "employee_id": h["employee_id"], "stores": h["stores"], "dry_run": False, "at": _now().isoformat(),
                                             "whatsapp": entry["whatsapp"], "counts": entry["counts"], "requested_by": requested_by})
            res["sent"] += 1
        res["recipients"].append(entry)
    if persist:
        await db.settings.update_one({"setting_type": "store_head_digest_" + ("last_preview" if dry_run else "last_run")},
                                     {"$set": {"setting_type": "store_head_digest_" + ("last_preview" if dry_run else "last_run"), "run": res}}, upsert=True)
    return res


@router.get("/store-head-digest/status")
async def store_head_digest_status(request: Request):
    me = current_actor(request)
    if not _ho(me):
        raise HTTPException(status_code=403, detail="Head office only")
    today = datetime.now(UAE).date().isoformat()
    last = (await db.settings.find_one({"setting_type": "store_head_digest_last_run"}, {"_id": 0}) or {}).get("run")
    preview = await run_store_head_digest(dry_run=True, requested_by=str(me.get("employee_id") or ""), persist=False)  # read-only status: no side effects
    return {"schedule": "10:30 UAE daily", "today": today, "preview": preview, "last_run": last,
            "sent_today": [r["employee_id"] async for r in db[DIGEST_LOG].find({"date": today, "dry_run": False}, {"_id": 0, "employee_id": 1})]}


@router.post("/store-head-digest/run-now")
async def store_head_digest_run_now(request: Request, dry_run: bool = Query(True), force: bool = Query(False), only: Optional[str] = Query(None)):
    me = current_actor(request)
    if not _ho(me):
        raise HTTPException(status_code=403, detail="Head office only")
    return await run_store_head_digest(dry_run=dry_run, force=force, requested_by=str(me.get("employee_id") or ""), only=only)


# ───────────────────────────── uploader reminder (pt.396) ─────────────────────────────
async def crm_file_status() -> dict:
    """Per active store: when did the last CRM customer file arrive? Import log first; before logging existed, the newest contact."""
    stores = [b["branch_id"] async for b in db.branches.find({"is_active": {"$ne": False}, "branch_id": {"$nin": ["HO"]}}, {"_id": 0, "branch_id": 1})]
    last_log = {g["_id"]: g["at"] async for g in db["crm_import_log"].aggregate([{"$match": {"kind": "contacts", "branch": {"$ne": ""}}}, {"$group": {"_id": "$branch", "at": {"$max": "$at"}}}])}
    last_contact = {g["_id"]: g["at"] async for g in db["crm_contacts"].aggregate([{"$match": {"branch": {"$in": stores}}},
                                                                                     {"$group": {"_id": "$branch", "at": {"$max": {"$ifNull": ["$last_import_at", "$created_at"]}}}}])}
    out = []
    for s in sorted(stores):
        cands = [x for x in (last_log.get(s), last_contact.get(s)) if x]
        cands = [(x.isoformat() if isinstance(x, datetime) else str(x)) for x in cands]
        last = max(cands) if cands else None
        days = None
        if last:
            try:
                dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
                days = max(0, (_now() - (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))).days)
            except ValueError:
                days = None
        out.append({"store": s, "last_file": last, "days": days, "stale": days is None or days >= CRM_FILE_STALE_DAYS,
                    "customers": await db["crm_contacts"].count_documents({"branch": s})})
    return {"stores": out, "stale": [x for x in out if x["stale"]], "stale_after_days": CRM_FILE_STALE_DAYS}


async def uploader_reminder_recipients() -> list:
    """The people who actually load the files: configured uploaders who are not admins / HO executives (today: Bimal 081, Akhil 192)."""
    ids = await get_uploaders()
    rows = []
    async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1}):
        if u.get("is_admin") or str(u.get("role") or "").lower() in HO_ROLES | {"director", "zonal_director", "cluster_director"}:
            continue
        rows.append({"employee_id": u["employee_id"], "name": u.get("name") or "",
                     "mobile": normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile")) or ""})
    return sorted(rows, key=lambda r: r["employee_id"])


def build_uploader_message(st: dict) -> Optional[str]:
    stale = st["stale"]
    if not stale:
        return None
    lines = [f"Nishka One — CRM customer file missing for {len(stale)} store{'s' if len(stale) > 1 else ''} (7+ days)"]
    for x in stale:
        lines.append(f"• {x['store']}: " + (f"last file {_ddmm(x['last_file'][:10])} ({x['days']} days ago)" if x.get("last_file") else "no customer file yet") + f" · {x['customers']:,} customers on record")
    lines.append("Customers billed since then are not in CRM (no birthday / anniversary wishes, no scheme follow-up). Please export the customer file from POS and import it — uploads merge, nothing is removed.")
    lines.append(f"Import here: {_base_url()}/api/portal?page=crm-admin")
    return "\n".join(lines)


async def run_uploader_reminder(dry_run: bool = False, force: bool = False, requested_by: str = "cron") -> dict:
    st = await crm_file_status()
    msg = build_uploader_message(st)
    today = datetime.now(UAE).date().isoformat()
    res = {"at": _now().isoformat(), "date": today, "dry_run": dry_run, "status": st, "message": msg, "recipients": [], "sent": 0, "skipped": None}
    if not msg:
        res["skipped"] = "every store has a customer file within 7 days"
    elif not dry_run and not force and await db[UPLOADER_LOG].find_one({"dry_run": False, "at": {"$gte": (_now() - timedelta(days=CRM_FILE_STALE_DAYS)).isoformat()}}, {"_id": 1}):
        res["skipped"] = "already nudged in the last 7 days"
    else:
        people = await uploader_reminder_recipients()
        if not people:
            res["skipped"] = "no uploader staff configured (admins / HO are not nudged)"
        for p in people:
            if dry_run:
                p["whatsapp"] = "dry run"
            elif p["mobile"]:
                try:
                    from routes.whatsapp_service import send_whatsapp_text
                    r = await send_whatsapp_text(p["mobile"], msg, context={"module": "routes.customer_access", "kind": "crm_uploader_reminder", "employee_id": p["employee_id"]})
                    p["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
                except Exception as e:  # noqa: BLE001
                    p["whatsapp"] = f"failed: {e}"[:80]
                res["sent"] += 1
            else:
                p["whatsapp"] = "no mobile"
                res["sent"] += 1
        res["recipients"] = people
        if people and not dry_run:
            await create_bulk_notifications([p["employee_id"] for p in people], "CRM customer file missing for " + ", ".join(x["store"] for x in st["stale"]), msg,
                                            "crm_uploader_reminder", reference_type="crm_import", reference_id=today)
            await db[UPLOADER_LOG].insert_one({**res, "requested_by": requested_by})
            res.pop("_id", None)
    key = "crm_uploader_reminder_" + ("last_preview" if dry_run else ("last_run" if not res["skipped"] else "last_check"))  # a skipped run never hides the last real nudge
    await db.settings.update_one({"setting_type": key}, {"$set": {"setting_type": key, "run": res}}, upsert=True)
    return res


@router.get("/uploader-reminder/status")
async def uploader_reminder_status(request: Request):
    me = current_actor(request)
    if not (_ho(me) or await can_upload_customer_data(me)):
        raise HTTPException(status_code=403, detail="Uploaders / head office only")
    st = await crm_file_status()
    last = (await db.settings.find_one({"setting_type": "crm_uploader_reminder_last_run"}, {"_id": 0}) or {}).get("run")
    return {"schedule": "10:00 UAE daily check · at most one nudge per 7 days", "status": st, "would_send": build_uploader_message(st),
            "recipients": await uploader_reminder_recipients(), "last_run": last,
            "last_check": (await db.settings.find_one({"setting_type": "crm_uploader_reminder_last_check"}, {"_id": 0}) or {}).get("run"),
            "nudged_recently": bool(await db[UPLOADER_LOG].find_one({"dry_run": False, "at": {"$gte": (_now() - timedelta(days=CRM_FILE_STALE_DAYS)).isoformat()}}, {"_id": 1}))}


@router.post("/uploader-reminder/run-now")
async def uploader_reminder_run_now(request: Request, dry_run: bool = Query(True), force: bool = Query(False)):
    me = current_actor(request)
    if not _ho(me):
        raise HTTPException(status_code=403, detail="Head office only")
    return await run_uploader_reminder(dry_run=dry_run, force=force, requested_by=str(me.get("employee_id") or ""))


# ───────────────────────────── cron entry points ─────────────────────────────
def _cron(request: Request, name: str) -> Optional[JSONResponse]:
    from routes.upload_alerts import _cron_auth
    _cron_auth(request)
    run_id = f"{name}:" + (request.headers.get("x-webhook-id") or _now().strftime("%Y%m%dT%H%M"))
    now = _now().timestamp()
    for k in [k for k, v in _SEEN.items() if now - v > 86400]:
        _SEEN.pop(k, None)
    if run_id in _SEEN:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)
    _SEEN[run_id] = now
    return None


@cron_router.post("/store-head-digest")
async def cron_store_head_digest(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    dup = _cron(request, "store-head-digest")
    if dup:
        return dup

    async def work():
        try:
            res = await run_store_head_digest(dry_run=False)
            logger.info("store-head-digest: sent %s · %s", res.get("sent"), [(r["employee_id"], r["whatsapp"]) for r in res.get("recipients") or []])
        except Exception as e:  # noqa: BLE001
            logger.exception("store-head-digest failed: %s", e)

    background.add_task(work)
    return JSONResponse({"accepted": True}, status_code=202)


@cron_router.post("/crm-uploader-reminder")
async def cron_crm_uploader_reminder(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    dup = _cron(request, "crm-uploader-reminder")
    if dup:
        return dup

    async def work():
        try:
            res = await run_uploader_reminder(dry_run=False)
            logger.info("crm-uploader-reminder: %s", res.get("skipped") or f"sent to {res.get('sent')}")
        except Exception as e:  # noqa: BLE001
            logger.exception("crm-uploader-reminder failed: %s", e)

    background.add_task(work)
    return JSONResponse({"accepted": True}, status_code=202)
