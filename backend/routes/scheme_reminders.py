"""pt.489 — one-click WhatsApp payment reminders to scheme customers, sent from Nishka's business number (e& Nexus template).

POST /api/scheme-reminders/{invoice}/send   {force?}            one customer (409 when reminded in the last 7 days)
POST /api/scheme-reminders/bulk             {branch?, seller?, q?, dry_run}   every overdue customer in the list (max 500 per click)
GET  /api/scheme-reminders/jobs/{job_id}                         bulk progress
GET  /api/scheme-reminders/template                              Meta approval status of the reminder template
"""
import asyncio
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Body, HTTPException, Request

from database import db
from helpers.branch_scope import normalize_branch
from helpers.email_settings import normalize_phone_intl
from helpers.permissions import verify_permission
from helpers.session_auth import current_actor
from routes.scheme_crm import FOLLOWUPS, _branch_filter, ensure_crm_fresh, followup_scope
from routes.scheme_targets import COL, _ddmm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scheme-reminders", tags=["Scheme reminders"])

TEMPLATE = "nishka_scheme_due_reminder"
TEMPLATE_BODY = ("Dear {{1}},\n\nYour {{2}} instalment of AED {{3}} was due on {{4}}. Please pay at Nishka {{5}} at your earliest convenience.\n\n"
                 "If you have already paid, please ignore this message.\n\nThank you for saving with Nishka Jewellery.")
REMIND_STATES = ["overdue", "lapsed"]
RECENT_DAYS = 7
BULK_MAX = 500
JOBS = "scheme_reminder_jobs"
FIELDS = {"_id": 0, "invoice_number": 1, "customer_name": 1, "mobile": 1, "scheme_type": 1, "store_branch": 1, "next_payment_date": 1, "crm": 1, "followup": 1}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(v):
    if isinstance(v, datetime) and v.tzinfo is None:
        return v.replace(tzinfo=timezone.utc)
    return v


async def template_status() -> str:
    from routes.whatsapp_nexus import _template_meta, get_nexus_config
    cfg = await get_nexus_config()
    if not cfg:
        return "not_configured"
    meta = await _template_meta(TEMPLATE, cfg.get("template_lang") or "en", cfg)
    return (meta or {}).get("status") or "missing"


async def _scope(me: dict) -> dict:
    sc = await followup_scope(me)
    if not sc.get("ok") or not (sc["mode"] in ("management", "store_head") or await verify_permission(str(me.get("employee_id") or ""), "scheme_followup", "edit")):
        raise HTTPException(status_code=403, detail="Not permitted to send scheme reminders")
    return sc


def _values(d: dict) -> list:
    first = (str(d.get("customer_name") or "Customer").strip().split() or ["Customer"])[0].title()
    return [first, (d.get("scheme_type") or "scheme").title(), f"{float((d.get('crm') or {}).get('amount_due') or 0):,.0f}",
            _ddmm(d.get("next_payment_date")) if d.get("next_payment_date") else "your due date", (d.get("store_branch") or "").title()]


def _text(values: list) -> str:
    t = TEMPLATE_BODY
    for i, v in enumerate(values, 1):
        t = t.replace("{{%d}}" % i, v)
    return t


def _eligible(d: dict) -> Optional[str]:
    crm = d.get("crm") or {}
    if crm.get("state") not in REMIND_STATES:
        return "not overdue"
    if float(crm.get("amount_due") or 0) <= 0:
        return "nothing due"
    if not normalize_phone_intl(d.get("mobile")):
        return "no mobile"
    return None


async def _send_one(d: dict, me: dict) -> dict:
    from routes.whatsapp_delivery import log_send
    from routes.whatsapp_nexus import send_template
    mobile = normalize_phone_intl(d.get("mobile"))
    values = _values(d)
    res = await send_template(mobile, TEMPLATE, values)
    text = _text(values)
    try:
        await log_send(mobile, text, res, "routes.scheme_reminders", {"module": "routes.scheme_reminders", "kind": "scheme_payment_reminder"})
    except Exception as e:  # noqa: BLE001
        logger.warning("[scheme-reminder] send log failed: %s", e)
    if not res.get("success"):
        return {"success": False, "suppressed": bool(res.get("suppressed")), "error": res.get("error") or res.get("reason") or "not sent"}
    now = _now()
    by, by_name = str(me.get("employee_id") or ""), str(me.get("name") or "")
    await db[FOLLOWUPS].insert_one({"followup_id": str(uuid.uuid4()), "invoice_number": d["invoice_number"], "customer": d.get("customer_name"), "branch": d.get("store_branch"),
                                    "channel": "whatsapp", "outcome": "reminder_sent", "note": f"WhatsApp reminder sent from Nishka's number · AED {values[2]} due",
                                    "promised_date": None, "by": by, "by_name": by_name, "at": now})
    await db[COL].update_one({"invoice_number": d["invoice_number"]}, {"$set": {"followup.last_at": now, "followup.by": by, "followup.by_name": by_name, "followup.channel": "whatsapp",
                                                                                "followup.outcome": "reminder_sent", "followup.wa_reminder_at": now}, "$inc": {"followup.count": 1}})
    return {"success": True, "sent_at": now.isoformat(), "message_id": res.get("message_id")}


@router.get("/template")
async def reminder_template(request: Request):
    await _scope(current_actor(request))
    return {"name": TEMPLATE, "status": await template_status(), "body": TEMPLATE_BODY}


@router.post("/{invoice}/send")
async def send_reminder(request: Request, invoice: str, body: dict = Body(default={})):
    me = current_actor(request)
    sc = await _scope(me)
    d = await db[COL].find_one({"invoice_number": invoice, "source": "pos_report"}, FIELDS)
    if not d:
        raise HTTPException(status_code=404, detail="Scheme not found")
    if sc["allowed"] is not None and normalize_branch(d.get("store_branch") or "") not in sc["allowed"]:
        raise HTTPException(status_code=403, detail="That customer is outside your store")
    why = _eligible(d)
    if why:
        raise HTTPException(status_code=400, detail=f"No reminder to send — {why}")
    last = _aware((d.get("followup") or {}).get("wa_reminder_at"))
    if isinstance(last, datetime) and _now() - last < timedelta(days=RECENT_DAYS) and not body.get("force"):
        raise HTTPException(status_code=409, detail={"code": "recent", "at": last.isoformat(), "message": f"A WhatsApp reminder already went to this customer on {last.astimezone(timezone(timedelta(hours=4))).strftime('%d/%m/%Y %H:%M')}."})
    st = await template_status()
    if st != "approved":
        raise HTTPException(status_code=409, detail={"code": "template", "status": st, "message": f"The reminder template is {st.replace('_', ' ')} on WhatsApp (Meta review) — it can be sent in one click once approved."})
    out = await _send_one(d, me)
    if out.get("suppressed"):
        raise HTTPException(status_code=409, detail={"code": "preview", "message": "Preview app — WhatsApp sending is switched off here. It sends on the live app."})
    if not out["success"]:
        raise HTTPException(status_code=502, detail=f"WhatsApp did not accept the reminder: {out['error']}")
    return out


def _bulk_query(sc: dict, body: dict) -> dict:
    q: dict = {"source": "pos_report", "crm.state": {"$in": REMIND_STATES}, "crm.amount_due": {"$gt": 0}, "mobile": {"$nin": [None, ""]},
               **_branch_filter(sc["allowed"], (body.get("branch") or "").strip() or None)}
    and_: list = []
    seller = str(body.get("seller") or "").strip()
    if seller:
        if seller.lower() == "direct":
            q["employee_id"] = {"$in": [None, ""]}
        else:
            and_.append({"$or": [{"employee_id": seller}, {"employee_name": {"$regex": f"^{re.escape(seller)}$", "$options": "i"}}]})
    search = str(body.get("q") or "").strip()
    if search:
        rx = {"$regex": re.escape(search), "$options": "i"}
        and_.append({"$or": [{"customer_name": rx}, {"mobile": rx}, {"invoice_number": rx}, {"employee_name": rx}]})
    if and_:
        q["$and"] = and_
    return q


async def _run_bulk(job_id: str, docs: list, me: dict):
    sent = failed = 0
    errors: dict = {}
    for d in docs:
        try:
            r = await _send_one(d, me)
        except Exception as e:  # noqa: BLE001
            r = {"success": False, "error": str(e)[:120]}
        if r.get("success"):
            sent += 1
        else:
            failed += 1
            k = "preview — sending switched off" if r.get("suppressed") else str(r.get("error") or "not sent")[:120]
            errors[k] = errors.get(k, 0) + 1
        if (sent + failed) % 5 == 0:
            await db[JOBS].update_one({"job_id": job_id}, {"$set": {"sent": sent, "failed": failed, "errors": errors, "heartbeat": _now().isoformat()}})
        await asyncio.sleep(0.25)
    await db[JOBS].update_one({"job_id": job_id}, {"$set": {"sent": sent, "failed": failed, "errors": errors, "status": "done", "finished_at": _now().isoformat()}})


@router.post("/bulk")
async def bulk_reminders(request: Request, body: dict = Body(default={})):
    me = current_actor(request)
    sc = await _scope(me)
    await ensure_crm_fresh()
    q = _bulk_query(sc, body)
    cutoff = _now() - timedelta(days=RECENT_DAYS)
    total = await db[COL].count_documents(q)
    fresh_q = {**q, "$or": [{"followup.wa_reminder_at": {"$exists": False}}, {"followup.wa_reminder_at": {"$lt": cutoff}}]}
    eligible = await db[COL].count_documents(fresh_q)
    st = await template_status()
    last = await db["scheme_upload_batches"].find_one({}, {"_id": 0, "report_as_of": 1}, sort=[("uploaded_at", -1)]) or {}
    out = {"eligible": eligible, "recent_skipped": total - eligible, "max_per_click": BULK_MAX, "template_status": st, "report_as_of": last.get("report_as_of")}
    if body.get("dry_run", True):
        return {**out, "dry_run": True}
    if st != "approved":
        raise HTTPException(status_code=409, detail={"code": "template", "status": st, "message": f"The reminder template is {st.replace('_', ' ')} on WhatsApp (Meta review) — try again once it is approved."})
    if not eligible:
        raise HTTPException(status_code=400, detail="Nobody to remind — every overdue customer in this list was reminded in the last 7 days")
    docs = await db[COL].find(fresh_q, FIELDS).sort([("crm.amount_due", -1)]).limit(BULK_MAX).to_list(None)
    job_id = str(uuid.uuid4())
    await db[JOBS].insert_one({"job_id": job_id, "by": str(me.get("employee_id") or ""), "by_name": me.get("name"), "filters": {k: body.get(k) for k in ("branch", "seller", "q")},
                               "total": len(docs), "sent": 0, "failed": 0, "errors": {}, "status": "running", "started_at": _now().isoformat(), "heartbeat": _now().isoformat()})
    asyncio.create_task(_run_bulk(job_id, docs, me))
    return {**out, "dry_run": False, "job_id": job_id, "queued": len(docs)}


@router.get("/jobs/{job_id}")
async def bulk_job(request: Request, job_id: str):
    await _scope(current_actor(request))
    j = await db[JOBS].find_one({"job_id": job_id}, {"_id": 0})
    if not j:
        raise HTTPException(status_code=404, detail="Reminder job not found")
    hb = j.get("heartbeat") or j.get("started_at")
    if j.get("status") == "running" and hb and _now() - datetime.fromisoformat(hb) > timedelta(seconds=90):
        # the server restarted mid-run: whoever was reminded keeps wa_reminder_at, so the next click continues with the rest
        await db[JOBS].update_one({"job_id": job_id}, {"$set": {"status": "interrupted"}})
        j["status"] = "interrupted"
    return j
