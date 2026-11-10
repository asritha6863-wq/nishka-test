"""pt.489/490 — one-click WhatsApp reminders to scheme customers, sent from Nishka's business number (e& Nexus templates).

Overdue / lapsed  → "was due on … call the store on <store phone>" (falls back to the first, phone-less template until the store phone is set)
Due soon / active → "a friendly reminder … is due on …" (needs the store phone)

POST /api/scheme-reminders/{invoice}/send   {force?}                         one customer (409 when reminded in the last 7 days)
POST /api/scheme-reminders/bulk             {branches?[], seller?, q?, dry_run}  every overdue customer in the picked stores
GET  /api/scheme-reminders/jobs/{job_id}                                     bulk progress
GET  /api/scheme-reminders/template                                          Meta approval status of the reminder templates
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
from helpers.customer_wa_templates import SCHEME_DUE_SOON, SCHEME_OVERDUE, fill
from helpers.email_settings import normalize_phone_intl
from helpers.permissions import verify_permission
from helpers.session_auth import current_actor
from routes.scheme_crm import FOLLOWUPS, _branch_filter, ensure_crm_fresh, followup_scope
from routes.scheme_targets import COL, _ddmm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scheme-reminders", tags=["Scheme reminders"])

TEMPLATE = "nishka_scheme_due_reminder"  # pt.489 — approved, no store phone
TEMPLATE_BODY = ("Dear {{1}},\n\nYour {{2}} instalment of AED {{3}} was due on {{4}}. Please pay at Nishka {{5}} at your earliest convenience.\n\n"
                 "If you have already paid, please ignore this message.\n\nThank you for saving with Nishka Jewellery.")
OVERDUE_STATES = ["overdue", "lapsed"]
SOON_STATES = ["due_soon", "active", "pending"]
RECENT_DAYS = 7
BULK_MAX = 3000
JOBS = "scheme_reminder_jobs"
FIELDS = {"_id": 0, "invoice_number": 1, "customer_name": 1, "mobile": 1, "scheme_type": 1, "store_branch": 1, "next_payment_date": 1,
          "first_installment_amount": 1, "crm": 1, "followup": 1}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(v):
    if isinstance(v, datetime) and v.tzinfo is None:
        return v.replace(tzinfo=timezone.utc)
    return v


async def template_status(name: str = TEMPLATE) -> str:
    from routes.whatsapp_nexus import _template_meta, get_nexus_config
    cfg = await get_nexus_config()
    if not cfg:
        return "not_configured"
    meta = await _template_meta(name, cfg.get("template_lang") or "en", cfg)
    return (meta or {}).get("status") or "missing"


async def store_phones() -> dict:
    """{canonical store: phone} from Branch Management (metadata.phone)."""
    out = {}
    async for m in db.masters.find({"master_type": "branch", "metadata.phone": {"$nin": [None, ""]}}, {"_id": 0, "value": 1, "metadata.phone": 1}):
        out[normalize_branch(str(m.get("value") or ""))] = str(m["metadata"]["phone"]).strip()
    return out


async def _scope(me: dict) -> dict:
    sc = await followup_scope(me)
    if not sc.get("ok") or not (sc["mode"] in ("management", "store_head") or await verify_permission(str(me.get("employee_id") or ""), "scheme_followup", "edit")):
        raise HTTPException(status_code=403, detail="Not permitted to send scheme reminders")
    return sc


def kind_of(d: dict) -> Optional[str]:
    """'overdue' | 'due_soon' | None (nothing to remind)."""
    crm = d.get("crm") or {}
    if not normalize_phone_intl(d.get("mobile")):
        return None
    if crm.get("state") in OVERDUE_STATES:
        return "overdue" if float(crm.get("amount_due") or 0) > 0 else None
    if crm.get("state") in SOON_STATES and d.get("next_payment_date") and float(d.get("first_installment_amount") or 0) > 0:
        return "due_soon"
    return None


async def _plan(d: dict, phones: dict, statuses: dict) -> dict:
    """Which template + values for this customer, or a reason it cannot be sent yet."""
    kind = kind_of(d)
    if not kind:
        return {"error": "nothing due", "code": "none"}
    store = (d.get("store_branch") or "").title()
    phone = phones.get(normalize_branch(d.get("store_branch") or "")) or ""
    first = (str(d.get("customer_name") or "Customer").strip().split() or ["Customer"])[0].title()
    scheme = (d.get("scheme_type") or "scheme").title()
    due = _ddmm(d.get("next_payment_date")) if d.get("next_payment_date") else "your due date"

    async def st(name):
        if name not in statuses:
            statuses[name] = await template_status(name)
        return statuses[name]
    if kind == "overdue":
        amount = f"{float((d.get('crm') or {}).get('amount_due') or 0):,.0f}"
        if phone and await st(SCHEME_OVERDUE) == "approved":
            return {"kind": kind, "template": SCHEME_OVERDUE, "values": [first, scheme, amount, due, store, phone]}
        if await st(TEMPLATE) == "approved":
            return {"kind": kind, "template": TEMPLATE, "values": [first, scheme, amount, due, store]}
        return {"error": f"the overdue reminder template is {statuses[TEMPLATE].replace('_', ' ')} on WhatsApp (Meta review)", "code": "template"}
    if not phone:
        return {"error": f"add {store}'s phone number in Branch Management first — the 'due soon' message tells the customer which number to call", "code": "phone"}
    s = await st(SCHEME_DUE_SOON)
    if s != "approved":
        return {"error": f"the 'due soon' template is {s.replace('_', ' ')} on WhatsApp (Meta review) — usually minutes to a day", "code": "template"}
    return {"kind": kind, "template": SCHEME_DUE_SOON, "values": [first, scheme, f"{float(d.get('first_installment_amount') or 0):,.0f}", due, store, phone]}


async def _send_one(d: dict, plan: dict, me: dict, tag: Optional[str] = None) -> dict:
    from routes.whatsapp_delivery import log_send
    from routes.whatsapp_nexus import send_template
    mobile = normalize_phone_intl(d.get("mobile"))
    res = await send_template(mobile, plan["template"], plan["values"])
    text = fill(plan["template"], plan["values"]) if plan["template"] != TEMPLATE else _fill_v1(plan["values"])
    try:
        await log_send(mobile, text, res, "routes.scheme_reminders", {"module": "routes.scheme_reminders", "kind": tag or f"scheme_{plan['kind']}_reminder",
                                                                       "by": str(me.get("employee_id") or ""), "invoice_number": d.get("invoice_number")})
    except Exception as e:  # noqa: BLE001
        logger.warning("[scheme-reminder] send log failed: %s", e)
    if not res.get("success"):
        return {"success": False, "suppressed": bool(res.get("suppressed")), "error": res.get("error") or res.get("reason") or "not sent"}
    now = _now()
    by, by_name = str(me.get("employee_id") or ""), str(me.get("name") or "")
    what = f"AED {plan['values'][2]} {'overdue' if plan['kind'] == 'overdue' else 'due ' + plan['values'][3]}"
    await db[FOLLOWUPS].insert_one({"followup_id": str(uuid.uuid4()), "invoice_number": d["invoice_number"], "customer": d.get("customer_name"), "branch": d.get("store_branch"),
                                    "channel": "whatsapp", "outcome": "reminder_sent", "note": f"{'Automatic ' if tag else ''}WhatsApp reminder sent from Nishka's number · {what}",
                                    "promised_date": None, "by": by, "by_name": by_name, "at": now})
    await db[COL].update_one({"invoice_number": d["invoice_number"]}, {"$set": {"followup.last_at": now, "followup.by": by, "followup.by_name": by_name, "followup.channel": "whatsapp",
                                                                                "followup.outcome": "reminder_sent", "followup.wa_reminder_at": now}, "$inc": {"followup.count": 1}})
    return {"success": True, "sent_at": now.isoformat(), "message_id": res.get("message_id"), "kind": plan["kind"], "template": plan["template"]}


def _fill_v1(values: list) -> str:
    t = TEMPLATE_BODY
    for i, v in enumerate(values, 1):
        t = t.replace("{{%d}}" % i, v)
    return t


@router.get("/template")
async def reminder_template(request: Request):
    await _scope(current_actor(request))
    return {"name": TEMPLATE, "status": await template_status(TEMPLATE), "body": TEMPLATE_BODY,
            "overdue_with_phone": await template_status(SCHEME_OVERDUE), "due_soon": await template_status(SCHEME_DUE_SOON),
            "store_phones": await store_phones()}


@router.post("/{invoice}/send")
async def send_reminder(request: Request, invoice: str, body: dict = Body(default={})):
    me = current_actor(request)
    sc = await _scope(me)
    d = await db[COL].find_one({"invoice_number": invoice, "source": "pos_report"}, FIELDS)
    if not d:
        raise HTTPException(status_code=404, detail="Scheme not found")
    if sc["allowed"] is not None and normalize_branch(d.get("store_branch") or "") not in sc["allowed"]:
        raise HTTPException(status_code=403, detail="That customer is outside your store")
    plan = await _plan(d, await store_phones(), {})
    if plan.get("code") == "none":
        raise HTTPException(status_code=400, detail="No reminder to send — nothing is due for this customer")
    last = _aware((d.get("followup") or {}).get("wa_reminder_at"))
    if isinstance(last, datetime) and _now() - last < timedelta(days=RECENT_DAYS) and not body.get("force"):
        raise HTTPException(status_code=409, detail={"code": "recent", "at": last.isoformat(), "message": f"A WhatsApp reminder already went to this customer on {last.astimezone(timezone(timedelta(hours=4))).strftime('%d/%m/%Y %H:%M')}."})
    if plan.get("error"):
        raise HTTPException(status_code=409, detail={"code": plan["code"], "message": "Not sent — " + plan["error"] + "."})
    out = await _send_one(d, plan, me)
    if out.get("suppressed"):
        raise HTTPException(status_code=409, detail={"code": "preview", "message": "Preview app — WhatsApp sending is switched off here. It sends on the live app."})
    if not out["success"]:
        raise HTTPException(status_code=502, detail=f"WhatsApp did not accept the reminder: {out['error']}")
    return out


def _bulk_query(sc: dict, body: dict) -> dict:
    q: dict = {"source": "pos_report", "crm.state": {"$in": OVERDUE_STATES}, "crm.amount_due": {"$gt": 0}, "mobile": {"$nin": [None, ""]}}
    picked = [normalize_branch(b) for b in (body.get("branches") or []) if str(b or "").strip()]
    if picked:  # pt.490 — the stores ticked in the Remind-all panel (always inside the caller's scope)
        allowed = sc["allowed"]
        stores = [b for b in picked if allowed is None or b in allowed]
        if not stores:
            raise HTTPException(status_code=403, detail="None of those stores are in your scope")
        q["store_branch"] = {"$in": stores}
    else:
        q.update(_branch_filter(sc["allowed"], (body.get("branch") or "").strip() or None))
    and_: list = []
    seller = str(body.get("seller") or "").strip()
    if seller:
        if seller.lower() == "direct":
            q["employee_id"] = {"$in": [None, ""]}
        else:
            and_.append({"$or": [{"employee_id": seller}, {"employee_name": {"$regex": f"^{re.escape(seller)}$", "$options": "i"}}]})
    search = str(body.get("q") or "").strip()
    if search:
        and_.append({"$or": search_or(search)})
    if and_:
        q["$and"] = and_
    return q


def search_or(text: str) -> list:
    """pt.490 — name / invoice / seller contains the text; a phone-like text matches the mobile's digits (050 280 0896, +971…, 896)."""
    rx = {"$regex": re.escape(text.strip()), "$options": "i"}
    ors = [{"customer_name": rx}, {"mobile": rx}, {"invoice_number": rx}, {"employee_name": rx}, {"scheme_type": rx}]
    digits = re.sub(r"\D", "", text)
    if digits and re.fullmatch(r"[\d\s+()-]+", text.strip()):
        digits = re.sub(r"^(00971|971|0)", "", digits) or digits
        # the last 3-4 digits of a mobile → numbers ENDING with them; longer → anywhere in the number
        ors.append({"mobile": {"$regex": re.escape(digits) + ("$" if len(digits) <= 4 else "")}})
        if len(digits) <= 4:
            ors = [o for o in ors if "mobile" not in o or o["mobile"].get("$regex", "").endswith("$")]
    return ors


async def _run_bulk(job_id: str, docs: list, me: dict):
    sent = failed = 0
    errors: dict = {}
    phones, statuses = await store_phones(), {}
    for d in docs:
        plan = await _plan(d, phones, statuses)
        try:
            r = {"success": False, "error": plan["error"]} if plan.get("error") else await _send_one(d, plan, me)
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
    cutoff = _now() - timedelta(days=RECENT_DAYS)
    fresh = {"$or": [{"followup.wa_reminder_at": {"$exists": False}}, {"followup.wa_reminder_at": {"$lt": cutoff}}]}
    if body.get("dry_run", True):
        # per-store counts for the Remind-all panel: every store in scope, whatever is ticked
        q_all = _bulk_query(sc, {**body, "branches": [], "branch": ""})
        per: dict = {}
        async for g in db[COL].aggregate([{"$match": q_all}, {"$group": {"_id": "$store_branch", "n": {"$sum": 1},
                                                                              "fresh": {"$sum": {"$cond": [{"$or": [{"$not": ["$followup.wa_reminder_at"]}, {"$lt": ["$followup.wa_reminder_at", cutoff]}]}, 1, 0]}}}}]):
            b = normalize_branch(g["_id"] or "") or "—"
            p = per.setdefault(b, {"eligible": 0, "recent": 0})
            p["eligible"] += g["fresh"]
            p["recent"] += g["n"] - g["fresh"]
        phones = await store_phones()
        q = _bulk_query(sc, body)
        total = await db[COL].count_documents(q)
        eligible = await db[COL].count_documents({**q, **fresh})
        last = await db["scheme_upload_batches"].find_one({}, {"_id": 0, "report_as_of": 1}, sort=[("uploaded_at", -1)]) or {}
        return {"dry_run": True, "eligible": eligible, "recent_skipped": total - eligible, "max_per_click": BULK_MAX, "report_as_of": last.get("report_as_of"),
                "template_status": await template_status(TEMPLATE), "overdue_with_phone": await template_status(SCHEME_OVERDUE),
                "stores": [{"store": b, **v, "phone": phones.get(b, "")} for b, v in sorted(per.items())]}
    q = _bulk_query(sc, body)
    if await template_status(TEMPLATE) != "approved" and await template_status(SCHEME_OVERDUE) != "approved":
        raise HTTPException(status_code=409, detail={"code": "template", "message": "The reminder template is waiting for Meta approval — try again once it is approved."})
    docs = await db[COL].find({**q, **fresh}, FIELDS).sort([("crm.amount_due", -1)]).limit(BULK_MAX).to_list(None)
    if not docs:
        raise HTTPException(status_code=400, detail="Nobody to remind — every overdue customer in those stores was reminded in the last 7 days")
    job_id = str(uuid.uuid4())
    await db[JOBS].insert_one({"job_id": job_id, "by": str(me.get("employee_id") or ""), "by_name": me.get("name"),
                               "filters": {k: body.get(k) for k in ("branches", "branch", "seller", "q")},
                               "total": len(docs), "sent": 0, "failed": 0, "errors": {}, "status": "running", "started_at": _now().isoformat(), "heartbeat": _now().isoformat()})
    asyncio.create_task(_run_bulk(job_id, docs, me))
    return {"dry_run": False, "job_id": job_id, "queued": len(docs)}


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
