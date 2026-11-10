"""pt.490 — CRM WhatsApp buttons send from Nishka's business number in one click (e& Nexus templates, see helpers/customer_wa_templates).

POST /api/crm/whatsapp/send       {kind: wish|offer|milestone|followup|lead, contact_id | lead_id, occasion_type?, text?, force?}
POST /api/crm/whatsapp/bulk-wish  {branch?, dry_run}   today's pending birthday / anniversary wishes
GET  /api/crm/whatsapp/jobs/{id}
GET  /api/crm/whatsapp/templates  approval status per template
"""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Body, HTTPException, Request

from database import db
from helpers.customer_wa_templates import CRM, fill
from helpers.email_settings import normalize_phone_intl
from helpers.session_auth import current_actor
from routes.crm import ACTIVITIES_COL, CONTACTS_COL, LEADS_COL, _assert_contact_in_scope, _deny_store_head

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/crm/whatsapp", tags=["CRM WhatsApp"])
LOG = "crm_whatsapp_log"
JOBS = "crm_whatsapp_jobs"
REPEAT_HOURS = 24


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _greet(c: dict) -> str:
    """'Mr Rajesh' / 'Ms Priya' / 'Rajesh' — same salutation rule as the CRM wish text."""
    nm = (c.get("name") or c.get("contact_name") or "").strip()
    words = [w for w in nm.split() if w.strip(".").upper() not in ("MR", "MRS", "MS", "MISS", "DR", "SHRI", "SMT")] or nm.split()
    first = words[0].title() if words else "Customer"
    g = (c.get("gender") or "").strip().lower()
    sal = "Mr" if g.startswith("m") else ("Ms" if g.startswith("f") else "")
    return f"{sal} {first}" if sal else first


def _store(c: dict) -> str:
    return (c.get("branch") or "").title() or "Jewellery"


async def _status(name: str) -> str:
    from routes.scheme_reminders import template_status
    return await template_status(name)


async def _send(phone: str, template: str, values: list, kind: str, eid: str, ref: dict) -> dict:
    from routes.whatsapp_delivery import log_send
    from routes.whatsapp_nexus import send_template
    res = await send_template(phone, template, values)
    try:
        await log_send(phone, fill(template, values), res, "routes.crm_whatsapp", {"module": "routes.crm_whatsapp", "kind": f"crm_{kind}", "by": eid, "contact_id": ref.get("contact_id")})
    except Exception as e:  # noqa: BLE001
        logger.warning("[crm-wa] send log failed: %s", e)
    if res.get("success"):
        await db[LOG].insert_one({"id": str(uuid.uuid4()), "kind": kind, "template": template, "by": eid, "at": _now(), "message_id": res.get("message_id"), **ref})
    return res


def _raise_for(res: dict):
    if res.get("suppressed"):
        raise HTTPException(status_code=409, detail={"code": "preview", "message": "Preview app — WhatsApp sending is switched off here. It sends on the live app."})
    if not res.get("success"):
        raise HTTPException(status_code=502, detail=f"WhatsApp did not accept the message: {res.get('error') or 'not sent'}")


async def _recent(ref: dict, kind: str):
    r = await db[LOG].find_one({**ref, "kind": kind, "at": {"$gte": _now() - timedelta(hours=REPEAT_HOURS)}}, {"_id": 0, "at": 1})
    return r.get("at") if r else None


async def _mark_wished(contact_id: str, otype: str, eid: str, name: str):
    year = str((_now() + timedelta(hours=4)).year)
    rec = {"by": eid, "by_name": name or eid, "at": _now().isoformat(), "channel": "whatsapp"}
    await db[CONTACTS_COL].update_one({"contact_id": contact_id}, {"$set": {f"wished.{otype}.{year}": rec}, "$unset": {f"call_attempts.{otype}.{year}": ""}})
    return rec


@router.get("/templates")
async def templates(request: Request):
    current_actor(request)
    return {k: {"name": v, "status": await _status(v)} for k, v in CRM.items()}


@router.post("/send")
async def send(request: Request, body: dict = Body(...)):
    me = current_actor(request)
    eid = str(me.get("employee_id") or "")
    kind = str(body.get("kind") or "")
    if kind not in ("wish", "offer", "milestone", "followup", "lead"):
        raise HTTPException(status_code=400, detail="kind must be wish, offer, milestone, followup or lead")
    if kind == "lead":
        return await _send_lead(me, body)
    c = await db[CONTACTS_COL].find_one({"contact_id": str(body.get("contact_id") or "")}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    await _assert_contact_in_scope(c, eid)
    if kind == "offer":
        await _deny_store_head(eid, "run VIP offers")
    phone = normalize_phone_intl(c.get("phone"))
    if not phone:
        raise HTTPException(status_code=400, detail="This customer has no mobile number")
    ref = {"contact_id": c["contact_id"]}
    if kind == "wish":
        otype = str(body.get("occasion_type") or "")
        if otype not in ("birthday", "anniversary"):
            raise HTTPException(status_code=400, detail="occasion_type must be birthday or anniversary")
        year = str((_now() + timedelta(hours=4)).year)
        done = (((c.get("wished") or {}).get(otype) or {}).get(year) or {})
        if done and not body.get("force"):
            raise HTTPException(status_code=409, detail={"code": "recent", "message": f"{_greet(c)} was already wished this year by {done.get('by_name') or 'the team'}."})
        template = CRM[f"{otype}_priority"] if (c.get("vip_tier") or "").strip() else CRM[otype]
        ref["occasion_type"] = otype
    else:
        template = CRM[kind]
        at = await _recent(ref, kind)
        if at and not body.get("force"):
            raise HTTPException(status_code=409, detail={"code": "recent", "message": f"This message already went to {_greet(c)} in the last 24 hours."})
    st = await _status(template)
    if st != "approved":
        raise HTTPException(status_code=409, detail={"code": "template", "status": st, "message": f"This WhatsApp message is {st.replace('_', ' ')} on WhatsApp (Meta review, usually minutes to a day)."})
    res = await _send(phone, template, [_greet(c), _store(c)], kind, eid, ref)
    _raise_for(res)
    out = {"success": True, "sent_at": _now().isoformat(), "template": template}
    if kind == "wish":
        out["wished"] = await _mark_wished(c["contact_id"], ref["occasion_type"], eid, me.get("name"))
    elif kind == "offer":
        from routes.crm import mark_offer_sent
        await mark_offer_sent(request, {"contact_id": c["contact_id"], "employee_id": eid, "channel": "whatsapp"})
    return out


async def _send_lead(me: dict, body: dict) -> dict:
    eid = str(me.get("employee_id") or "")
    lead = await db[LEADS_COL].find_one({"lead_id": str(body.get("lead_id") or "")}, {"_id": 0})
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    await _assert_contact_in_scope({"branch": lead.get("branch"), "created_by": lead.get("created_by")}, eid)
    phone = normalize_phone_intl(lead.get("whatsapp_number") or lead.get("contact_phone"))
    if not phone:
        raise HTTPException(status_code=400, detail="This lead has no mobile number")
    text = str(body.get("text") or "").strip()
    sent_as = None
    if text:  # free text works only inside the 24-hour chat window the customer opened
        from routes.whatsapp_delivery import log_send
        from routes.whatsapp_nexus import send_text
        res = await send_text(phone, text)
        try:
            await log_send(phone, text, res, "routes.crm_whatsapp", {"module": "routes.crm_whatsapp", "kind": "crm_lead_text", "by": eid})
        except Exception:  # noqa: BLE001
            pass
        if res.get("success"):
            sent_as = "text"
        elif res.get("suppressed") or res.get("http_status") != 409:
            _raise_for(res)
    if not sent_as:
        st = await _status(CRM["lead"])
        if st != "approved":
            raise HTTPException(status_code=409, detail={"code": "template", "status": st,
                                                         "message": ("No open 24-hour chat with this lead, and the " if text else "The ") + f"lead-reply message is {st.replace('_', ' ')} on WhatsApp (Meta review)."})
        res = await _send(phone, CRM["lead"], [_greet(lead), _store(lead)], "lead", eid, {"lead_id": lead["lead_id"]})
        _raise_for(res)
        sent_as = "template"
    await db[ACTIVITIES_COL].insert_one({"activity_id": f"A-{int(_now().timestamp() * 1000)}", "lead_id": lead["lead_id"], "type": "whatsapp",
                                         "title": "WhatsApp sent from Nishka's number" + (" (your message)" if sent_as == "text" else " (lead reply template)"),
                                         "notes": text if sent_as == "text" else "", "done_by": eid, "created_at": _now().isoformat()})
    return {"success": True, "sent_as": sent_as, "sent_at": _now().isoformat()}


async def _run_bulk(job_id: str, items: list, eid: str, name: str):
    sent = failed = 0
    errors: dict = {}
    for x in items:
        template = CRM[f"{x['occasion_type']}_priority"] if x.get("is_priority_wish") else CRM[x["occasion_type"]]
        try:
            res = await _send(normalize_phone_intl(x.get("phone")), template, [_greet(x), _store(x)], "wish", eid, {"contact_id": x["contact_id"], "occasion_type": x["occasion_type"]})
        except Exception as e:  # noqa: BLE001
            res = {"success": False, "error": str(e)[:120]}
        if res.get("success"):
            sent += 1
            await _mark_wished(x["contact_id"], x["occasion_type"], eid, name)
        else:
            failed += 1
            k = "preview — sending switched off" if res.get("suppressed") else str(res.get("error") or "not sent")[:120]
            errors[k] = errors.get(k, 0) + 1
        await db[JOBS].update_one({"job_id": job_id}, {"$set": {"sent": sent, "failed": failed, "errors": errors, "heartbeat": _now().isoformat()}})
        await asyncio.sleep(0.25)
    await db[JOBS].update_one({"job_id": job_id}, {"$set": {"status": "done", "finished_at": _now().isoformat()}})


@router.post("/bulk-wish")
async def bulk_wish(request: Request, body: dict = Body(default={})):
    me = current_actor(request)
    eid = str(me.get("employee_id") or "")
    from routes.crm import crm_occasions
    occ = await crm_occasions(employee_id=eid, days=0)
    branch = str(body.get("branch") or "").strip().upper()
    items = [x for x in occ.get("today") or [] if not x.get("wished") and normalize_phone_intl(x.get("phone")) and (not branch or (x.get("branch") or "—").upper() == branch)]
    statuses = {k: await _status(CRM[k]) for k in ("birthday", "birthday_priority", "anniversary", "anniversary_priority")}
    blocked = [x for x in items if statuses[f"{x['occasion_type']}_priority" if x.get("is_priority_wish") else x["occasion_type"]] != "approved"]
    if body.get("dry_run", True):
        return {"dry_run": True, "pending": len(items), "ready": len(items) - len(blocked), "templates": statuses}
    ready = [x for x in items if x not in blocked]
    if not ready:
        raise HTTPException(status_code=409 if blocked else 400, detail={"code": "template", "message": "The wish messages are still waiting for Meta approval."} if blocked else "Nobody left to wish today")
    job_id = str(uuid.uuid4())
    await db[JOBS].insert_one({"job_id": job_id, "by": eid, "branch": branch, "total": len(ready), "sent": 0, "failed": 0, "errors": {}, "status": "running",
                               "started_at": _now().isoformat(), "heartbeat": _now().isoformat()})
    asyncio.create_task(_run_bulk(job_id, ready, eid, me.get("name") or eid))
    return {"dry_run": False, "job_id": job_id, "queued": len(ready), "waiting_approval": len(blocked)}


@router.get("/jobs/{job_id}")
async def job(request: Request, job_id: str):
    current_actor(request)
    j = await db[JOBS].find_one({"job_id": job_id}, {"_id": 0})
    if not j:
        raise HTTPException(status_code=404, detail="Job not found")
    if j.get("status") == "running" and _now() - datetime.fromisoformat(j.get("heartbeat") or j["started_at"]) > timedelta(seconds=90):
        await db[JOBS].update_one({"job_id": job_id}, {"$set": {"status": "interrupted"}})
        j["status"] = "interrupted"
    return j
