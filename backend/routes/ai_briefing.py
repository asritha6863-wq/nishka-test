"""pt.461 — Morning AI briefing (Claude Sonnet 5.5), 10:00 UAE daily.

One company-wide note → directors / head office / SuperAdmins; one store note per store → that store's
manager(s) / director. Yesterday's sales vs the day before, month-to-date vs target, walk-ins, scheme
customers (due today / overdue / Direct), upload gaps. In-app notification always; WhatsApp when a provider
is live (SAFETY_MODE suppresses real sends). One briefing per scope per day unless force=1.
"""
import asyncio
import hmac
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from database import db
from helpers.ai_models import TEXT_MODEL, TEXT_MODEL_LABEL, llm_key, text_chat
from helpers.branch_scope import normalize_branch
from helpers.email_settings import normalize_phone_intl
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor
from helpers.uae_date import uae_now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ai/briefing", tags=["ai-briefing"])
cron_router = APIRouter(prefix="/api/cron", tags=["cron"])

COL = "ai_briefings"
COMPANY_ROLES = {"superadmin", "coo", "chairman", "md", "ceo"}  # anywhere
HO_EXCLUDED_ROLES = {"employee"}
STORE_ROLES = {"manager", "store_manager", "director", "cluster_director", "zonal_director"}
_SEEN: Dict[str, float] = {}

_SYS = """You write the 10:00 morning briefing for the management of Nishka Jewellery (UAE gold & diamond retail).
Write it as a WhatsApp message: plain text, no markdown headers, no bold markers, no tables. At most 900 characters.
Shape: one greeting line naming the scope and the date; then 4–6 lines each starting with "• " covering, in this order
when the data has them: yesterday's sales (net turnover, GP, bills; change vs the day before), month-to-date vs target
(achievement %, who is ahead / behind), walk-ins and conversion, scheme customers (due today, overdue count + AED,
Direct schemes), data gaps (a missing sales file or stale CRM); finish with ONE line "Focus today: …" that names the
single most useful action. Use ONLY the numbers in DATA — never invent or round away a figure; AED with thousands
separators; dates as DD/MM/YYYY. If a section has no data, skip it. Mention a store by name only when the data shows it.
Keep it warm, direct and short."""


# ── recipients ───────────────────────────────────────────────────────
def _mobile(u: Dict[str, Any]) -> str:
    raw = (u.get("official_mobile") or u.get("personal_mobile") or u.get("mobile_number") or "").strip()
    return normalize_phone_intl(raw) or "" if raw else ""


async def company_recipients() -> List[Dict[str, Any]]:
    out, seen = [], set()
    async for u in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1}):
        role = str(u.get("role") or "").lower()
        br = str(u.get("branch_id") or "").upper()
        ho = br in ("HO", "HEAD OFFICE", "")
        if not (role in COMPANY_ROLES or is_full_access(u["employee_id"], role) or (ho and role not in HO_EXCLUDED_ROLES and role)):
            continue
        if u["employee_id"] in seen:
            continue
        seen.add(u["employee_id"])
        out.append({"employee_id": u["employee_id"], "name": u.get("name") or "", "role": role, "mobile": _mobile(u)})
    return sorted(out, key=lambda r: r["employee_id"])


async def store_recipients() -> Dict[str, List[Dict[str, Any]]]:
    """branch → [manager / director of that store] (store-based management only; HO people get the company note)."""
    by: Dict[str, List[Dict[str, Any]]] = {}
    async for u in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "role": {"$in": sorted(STORE_ROLES)}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "crm_branches": 1, "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1}):
        br = normalize_branch(u.get("branch_id") or "")
        if not br or br in ("HO", "HEAD OFFICE"):
            continue
        stores = sorted({normalize_branch(b) for b in (u.get("crm_branches") or []) if b} | {br})
        for st in stores:
            by.setdefault(st, []).append({"employee_id": u["employee_id"], "name": u.get("name") or "", "role": str(u.get("role") or "").lower(), "mobile": _mobile(u)})
    return by


# ── data ─────────────────────────────────────────────────────────────
async def gather(scope: Optional[str], now: datetime) -> Dict[str, Any]:
    """scope None = company-wide; else one store. Reuses the assistant's branch-scoped data helpers."""
    from helpers.ai_sales_turnover import sales_turnover
    from helpers.ai_walk_ins import walk_ins
    from routes.ai_assistant import _scheme_customers
    from routes.ai_search import _branch_performance
    from routes.customer_access import store_digest_counts
    from routes.upload_alerts import crm_staleness, kinds_status

    allowed = [scope] if scope else None
    yesterday = (now - timedelta(days=1)).date().isoformat()

    async def safe(coro, label):
        try:
            return await coro
        except Exception as e:  # noqa: BLE001
            logger.warning("[ai-briefing] %s failed: %s", label, e)
            return {"error": f"{label} unavailable"}

    sales_y, mtd, perf, wi, scheme = await asyncio.gather(
        safe(sales_turnover({"date_ref": yesterday, "compare": "previous", "group_by": "branch" if not scope else None, "limit": 10}, now, allowed), "sales_yesterday"),
        safe(sales_turnover({"period": "month", "group_by": "branch" if not scope else None, "limit": 10}, now, allowed), "sales_mtd"),
        safe(_branch_performance({}, now.year, now.month, allowed), "branch_performance"),
        safe(walk_ins({"date_ref": "yesterday"}, now, allowed), "walk_ins"),
        safe(_scheme_customers({}, {scope} if scope else None, now), "scheme_customers"),
    )
    stores_for_due = [scope] if scope else [b async for b in _active_store_names()]
    due = await safe(store_digest_counts(stores_for_due), "scheme_due")
    files = await safe(kinds_status(yesterday), "sales_files")
    crm = await safe(crm_staleness(), "crm")
    missing = [k for k, n in (files or {}).items() if isinstance(n, int) and n == 0] if isinstance(files, dict) and "error" not in files else []
    return {"scope": scope or "ALL STORES", "date": now.strftime("%d/%m/%Y"), "yesterday": datetime.strptime(yesterday, "%Y-%m-%d").strftime("%d/%m/%Y"),
            "sales_yesterday": sales_y, "sales_month_to_date": mtd, "target_achievement_this_month": perf, "walk_ins_yesterday": wi,
            "scheme_customers": scheme, "scheme_due": due,
            "data_gaps": {"sales_files_missing_for_yesterday": missing, "crm_customer_data": crm}}


async def _active_store_names():
    from routes.ai_search import _active_branches
    for b in await _active_branches():
        if str(b).upper() not in ("HO", "HEAD OFFICE"):
            yield normalize_branch(b)


# ── compose + send ───────────────────────────────────────────────────
async def compose(data: Dict[str, Any], scope_label: str) -> str:
    import json
    from emergentintegrations.llm.chat import UserMessage
    chat = text_chat(f"briefing-{uuid.uuid4().hex[:8]}", _SYS)
    txt = await chat.send_message(UserMessage(text=f"Scope: {scope_label}. Today: {data['date']}. Yesterday: {data['yesterday']}.\n\nDATA (JSON):\n{json.dumps(data, default=str)[:50000]}"))
    return (txt or "").strip()


async def _deliver(text: str, recipients: List[Dict[str, Any]], title: str, briefing_id: str, extra: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """extra = {employee_id: line} — pt.533: a personal line added to that person's copy only (007's WhatsApp retry summary)."""
    from helpers.notifications import create_bulk_notifications
    from routes.whatsapp_service import send_whatsapp_text
    extra = {k: v for k, v in (extra or {}).items() if v}
    body = lambda eid: text + ("\n\n" + extra[eid] if eid in extra else "")  # noqa: E731
    groups: Dict[str, List[str]] = {}
    for r in recipients:
        groups.setdefault(body(r["employee_id"]), []).append(r["employee_id"])
    for msg, ids in groups.items():
        try:
            await create_bulk_notifications(ids, title, msg, "ai_briefing", "ai_briefing", briefing_id)
        except Exception as e:  # noqa: BLE001
            logger.warning("[ai-briefing] in-app notify failed: %s", e)
    out = []
    for r in recipients:
        wa: Dict[str, Any] = {"sent": False, "reason": "no mobile on file"}
        if r.get("mobile"):
            try:
                res = await send_whatsapp_text(r["mobile"], body(r["employee_id"]), context={"module": "routes.ai_briefing", "kind": "ai_briefing", "employee_id": r["employee_id"]})
                wa = {"sent": bool(res.get("success") or res.get("sent")), "suppressed": bool(res.get("suppressed")), "reason": res.get("error") or res.get("reason") or res.get("message")}
            except Exception as e:  # noqa: BLE001
                wa = {"sent": False, "reason": str(e)[:160]}
        out.append({**{k: r[k] for k in ("employee_id", "name", "role")}, "whatsapp": wa})
    return out


OWNER_ID = "007"


async def _owner_line(now: datetime) -> str:
    try:
        from helpers.wa_retry import yesterday_line
        return await yesterday_line(now)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ai-briefing] WhatsApp retry summary failed: %s", e)
        return ""


async def run_briefing(*, dry_run: bool = False, force: bool = False, only: Optional[str] = None, requested_by: str = "cron") -> Dict[str, Any]:
    from helpers import delivery_trial
    if not llm_key():
        return {"skipped": "LLM key missing"}
    from routes.ai_assistant import access_setting
    st = await access_setting()
    if not st.get("briefing_enabled", True) and not force:
        return {"skipped": "briefing switched off"}
    now = uae_now()
    today = now.date().isoformat()
    scopes: List[Optional[str]] = []
    stores = await store_recipients()
    if only is None:
        scopes = [None] + sorted(stores)
    elif only.lower() == "company":
        scopes = [None]
    else:
        scopes = [normalize_branch(only)]
    results = []
    for sc in scopes:
        key = sc or "company"
        if not force and not dry_run and await db[COL].find_one({"date": today, "scope": key, "dry_run": {"$ne": True}}, {"_id": 1}):
            results.append({"scope": key, "skipped": "already sent today"})
            continue
        recipients = await company_recipients() if sc is None else stores.get(sc, [])
        if not recipients and not dry_run:
            results.append({"scope": key, "skipped": "no recipients"})
            continue
        try:
            data = await gather(sc, now)
            text = await compose(data, "all stores (company-wide)" if sc is None else f"{sc} store")
        except Exception as e:  # noqa: BLE001
            logger.exception("[ai-briefing] %s failed: %s", key, e)
            results.append({"scope": key, "error": str(e)[:200]})
            continue
        title = f"Morning briefing {now.strftime('%d/%m')} — {'all stores' if sc is None else sc}"
        bid = f"brief-{today}-{key.lower().replace(' ', '-')}-{uuid.uuid4().hex[:4]}"
        owner_line = await _owner_line(now) if sc is None else ""  # pt.533 — 007 only: yesterday's WhatsApp failures / retries
        delivered = [] if dry_run else await _deliver(text, recipients, title, bid, {OWNER_ID: owner_line})
        doc = {"briefing_id": bid, "date": today, "scope": key, "title": title, "text": text, "data": data, "model": TEXT_MODEL[1], "owner_line": owner_line,
               "recipients": delivered if not dry_run else [{k: r[k] for k in ("employee_id", "name", "role")} for r in recipients],
               "dry_run": dry_run, "requested_by": requested_by, "created_at": datetime.now(timezone.utc).isoformat(),
               **({"trial": True} if delivery_trial.active() else {})}  # pt.531 — trial run: shown in the app only to the trial person / SuperAdmins
        await db[COL].insert_one(dict(doc))
        results.append({"scope": key, "briefing_id": bid, "chars": len(text), "recipients": len(recipients),
                        "whatsapp_sent": sum(1 for d in delivered if d["whatsapp"].get("sent")), "text": text, "owner_line": owner_line})
    return {"date": today, "dry_run": dry_run, "results": results, "model": TEXT_MODEL_LABEL}


# ── routes ───────────────────────────────────────────────────────────
async def _me(request: Request) -> Dict[str, Any]:
    me = current_actor(request)
    u = await db.users.find_one({"employee_id": str(me.get("employee_id") or "")}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "crm_branches": 1, "is_admin": 1, "is_active": 1})
    if not u or u.get("is_active") is False:
        raise HTTPException(status_code=401, detail="Please sign in again")
    return u


def _scopes_for(u: Dict[str, Any]) -> List[str]:
    role = str(u.get("role") or "").lower()
    br = normalize_branch(u.get("branch_id") or "")
    if is_full_access(u["employee_id"], role) or role in COMPANY_ROLES or br in ("HO", "HEAD OFFICE", ""):
        return ["company"]
    if role in STORE_ROLES:
        return sorted({normalize_branch(b) for b in (u.get("crm_branches") or []) if b} | {br})
    return []


@router.get("/latest")
async def latest(request: Request):
    """The newest briefing the asker is entitled to (company note for HO / directors, own store for store heads)."""
    u = await _me(request)
    scopes = _scopes_for(u)
    full = is_full_access(u["employee_id"], str(u.get("role") or ""))
    if not scopes:
        return {"briefing": None, "scopes": [], "can_manage": full}
    q = {"scope": {"$in": scopes}, "dry_run": {"$ne": True}, **({} if full else {"trial": {"$ne": True}})}
    d = await db[COL].find_one(q, {"_id": 0, "data": 0}, sort=[("created_at", -1)])
    if d:
        d["recipients"] = len(d.get("recipients") or [])
        line = d.pop("owner_line", "") or ""
        if line and u["employee_id"] == OWNER_ID:  # pt.533 — 007's copy carries the WhatsApp retry line
            d["text"] = f"{d.get('text') or ''}\n\n{line}"
    return {"briefing": d, "scopes": scopes, "can_manage": full, "model": TEXT_MODEL_LABEL}


@router.get("/history")
async def history(request: Request, limit: int = Query(30, ge=1, le=200)):
    u = await _me(request)
    if not is_full_access(u["employee_id"], str(u.get("role") or "")):
        raise HTTPException(status_code=403, detail="SuperAdmin only")
    rows = [r async for r in db[COL].find({}, {"_id": 0, "data": 0, "text": 0}).sort("created_at", -1).limit(limit)]
    for r in rows:
        r["recipients"] = len(r.get("recipients") or [])
    return {"rows": rows}


@router.post("/run")
async def run_now(request: Request, background: BackgroundTasks, dry_run: bool = Query(True), only: Optional[str] = Query(None),
                  force: bool = Query(False), wait: bool = Query(False)):
    """SuperAdmin: preview (dry_run, nothing sent, stored as dry_run) or send now. only=company | <STORE>.
    A real send of every scope takes 1–2 minutes (one Claude call per store), so it runs in the background and
    returns 202 — poll /history; `wait=true` keeps the old synchronous behaviour for single scopes / tests."""
    u = await _me(request)
    if not is_full_access(u["employee_id"], str(u.get("role") or "")):
        raise HTTPException(status_code=403, detail="SuperAdmin only")
    if dry_run or wait or only:
        return await run_briefing(dry_run=dry_run, force=force, only=only, requested_by=u["employee_id"])

    async def work():
        try:
            res = await run_briefing(dry_run=False, force=force, only=None, requested_by=u["employee_id"])
            logger.info("ai-briefing send-now by %s: %s", u["employee_id"], res.get("skipped") or [(r.get("scope"), r.get("skipped") or r.get("error") or r.get("whatsapp_sent")) for r in res.get("results", [])])
        except Exception as e:  # noqa: BLE001
            logger.exception("ai-briefing send-now failed: %s", e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "date": uae_now().date().isoformat(), "message": "Writing and sending the company note and one note per store — check History in a minute"}, status_code=202)


@router.get("/recipients")
async def recipients_preview(request: Request):
    u = await _me(request)
    if not is_full_access(u["employee_id"], str(u.get("role") or "")):
        raise HTTPException(status_code=403, detail="SuperAdmin only")
    comp = await company_recipients()
    stores = await store_recipients()
    return {"company": [{k: r[k] for k in ("employee_id", "name", "role")} | {"has_mobile": bool(r["mobile"])} for r in comp],
            "stores": {k: [{kk: r[kk] for kk in ("employee_id", "name", "role")} | {"has_mobile": bool(r["mobile"])} for r in v] for k, v in stores.items()}}


def _cron_auth(request: Request) -> None:
    secret = os.environ.get("WEBHOOK_CRON_SECRET") or ""
    auth = request.headers.get("authorization") or ""
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")


@cron_router.post("/ai-morning-briefing")
async def cron_ai_morning_briefing(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    _cron_auth(request)
    run_id = "ai-morning-briefing:" + (request.headers.get("x-webhook-id") or uae_now().strftime("%Y%m%dT%H%M"))
    if run_id in _SEEN:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)
    _SEEN[run_id] = uae_now().timestamp()

    async def work():
        try:
            res = await run_briefing()
            logger.info("ai-morning-briefing: %s", res.get("skipped") or [(r.get("scope"), r.get("skipped") or r.get("error") or r.get("whatsapp_sent")) for r in res.get("results", [])])
        except Exception as e:  # noqa: BLE001
            logger.exception("ai-morning-briefing failed: %s", e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)
