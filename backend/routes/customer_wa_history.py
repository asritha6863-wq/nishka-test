"""pt.491 — WhatsApp history of ONE customer: every message Nishka's number sent them (scheme reminders — by hand and
automatic — and CRM wishes / offers / follow-ups / lead replies), with date, who sent it and whether it went out.

GET /api/customer-wa-history?invoice=<scheme invoice>   (Scheme Customers — same scope as the follow-up desk)
GET /api/customer-wa-history?contact_id=<CRM contact>   (CRM — same scope as the contact)
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from database import db
from helpers.email_settings import normalize_phone_intl
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api", tags=["Customer WhatsApp history"])

LABELS = {
    "scheme_overdue_reminder": "Scheme reminder · overdue", "scheme_due_soon_reminder": "Scheme reminder · due soon",
    "scheme_auto_pre": "Automatic reminder · before the due date", "scheme_auto_post": "Automatic reminder · still unpaid",
    "scheme_customer_nudge": "Automatic due reminder (old)", "scheme_overdue_nudge": "Automatic overdue reminder (old)", "scheme_payment_reminder_sample": "Scheme reminder · sample",
    "crm_wish": "Birthday / anniversary wish", "crm_offer": "VIP offer", "crm_milestone": "New collection invite", "crm_followup": "Follow-up message",
    "crm_lead": "Lead reply", "crm_lead_text": "Lead reply (typed message)",
}
_indexed = False
# only messages TO CUSTOMERS — a customer who is also staff never shows their internal alerts here
CUSTOMER_FACING = [{"source": {"$in": ["routes.scheme_reminders", "routes.crm_whatsapp"]}}, {"kind": {"$in": ["scheme_customer_nudge", "scheme_overdue_nudge"]}}]


def _aware(v):
    return v.replace(tzinfo=timezone.utc) if isinstance(v, datetime) and v.tzinfo is None else v


async def _customer(me: dict, invoice: Optional[str], contact_id: Optional[str]) -> dict:
    eid = str(me.get("employee_id") or "")
    if invoice:
        from routes.scheme_crm import followup_scope
        from routes.scheme_targets import COL
        sc = await followup_scope(me)
        if not sc.get("ok"):
            raise HTTPException(status_code=403, detail="Not permitted")
        d = await db[COL].find_one({"invoice_number": invoice, "source": "pos_report"}, {"_id": 0, "mobile": 1, "store_branch": 1, "customer_name": 1})
        if not d:
            raise HTTPException(status_code=404, detail="Scheme not found")
        if sc["allowed"] is not None and (d.get("store_branch") or "") not in sc["allowed"]:
            raise HTTPException(status_code=403, detail="That customer is outside your store")
        return {"phone": d.get("mobile"), "name": d.get("customer_name"), "invoice": invoice}
    if contact_id:
        from routes.crm import CONTACTS_COL, _assert_contact_in_scope
        c = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0})
        if not c:
            raise HTTPException(status_code=404, detail="Customer not found")
        await _assert_contact_in_scope(c, eid)
        return {"phone": c.get("phone"), "name": c.get("name"), "contact_id": contact_id}
    raise HTTPException(status_code=400, detail="invoice or contact_id is required")


@router.get("/customer-wa-history")
async def customer_wa_history(request: Request, invoice: Optional[str] = Query(None), contact_id: Optional[str] = Query(None), limit: int = Query(60, ge=1, le=200)):
    global _indexed
    from routes.whatsapp_delivery import SEND_LOG, _mask, _norm
    me = current_actor(request)
    cust = await _customer(me, invoice, contact_id)
    ph = _norm(normalize_phone_intl(cust["phone"]) or cust["phone"]) if cust.get("phone") else ""
    if not ph:
        return {"customer": cust.get("name"), "phone_masked": None, "items": [], "count": 0}
    if not _indexed:
        await db[SEND_LOG].create_index([("phone", 1), ("sent_at", -1)], name="wa_send_phone_at")
        _indexed = True
    rows = await db[SEND_LOG].find({"phone": ph, "$or": CUSTOMER_FACING}, {"_id": 0, "sent_at": 1, "message": 1, "success": 1, "suppressed": 1, "error": 1, "kind": 1, "label": 1, "source": 1, "by": 1}).sort("sent_at", -1).limit(limit).to_list(None)
    # scheme reminders sent before pt.491 carry no sender → the follow-up written at the same moment names them
    fups = []
    if invoice:
        from routes.scheme_crm import FOLLOWUPS
        fups = await db[FOLLOWUPS].find({"invoice_number": invoice, "channel": "whatsapp"}, {"_id": 0, "at": 1, "by": 1, "by_name": 1, "outcome": 1, "note": 1}).sort("at", -1).limit(100).to_list(None)
    ids = {r["by"] for r in rows if r.get("by") and r["by"] != "auto"}
    names = {u["employee_id"]: u.get("name") for u in await db.users.find({"employee_id": {"$in": sorted(ids)}}, {"_id": 0, "employee_id": 1, "name": 1}).to_list(None)} if ids else {}
    items = []
    for r in rows:
        at = r.get("sent_at")
        by, by_name = r.get("by"), None
        if by == "auto":
            by_name = "Automatic"
        elif by:
            by_name = names.get(by) or by
        elif at:
            t = datetime.fromisoformat(at)
            f = next((f for f in fups if f.get("outcome") == "reminder_sent" and isinstance(f.get("at"), datetime) and abs((_aware(f["at"]) - t).total_seconds()) < 120), None)
            if f:
                by, by_name = f.get("by"), ("Automatic" if f.get("by") == "auto" else f.get("by_name"))
        status = "sent" if r.get("success") else ("not sent — preview app" if r.get("suppressed") else "failed")
        items.append({"at": at, "label": LABELS.get(r.get("kind") or "") or r.get("label") or "WhatsApp message", "text": r.get("message"),
                      "by": by, "by_name": by_name, "status": status, "error": None if r.get("success") else r.get("error"), "channel": "nishka"})
    # staff who opened their OWN WhatsApp from the row and logged the outcome
    for f in fups:
        if f.get("outcome") == "reminder_sent":
            continue
        at = _aware(f.get("at"))
        items.append({"at": at.isoformat() if isinstance(at, datetime) else at, "label": "Staff's own WhatsApp (logged)", "text": f.get("note") or (f.get("outcome") or "").replace("_", " "),
                      "by": f.get("by"), "by_name": f.get("by_name"), "status": "logged", "error": None, "channel": "own"})
    items.sort(key=lambda x: str(x.get("at") or ""), reverse=True)
    week = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    return {"customer": cust.get("name"), "phone_masked": _mask(ph), "items": items[:limit], "count": len(items),
            "sent_last_7_days": sum(1 for i in items if i["status"] == "sent" and str(i.get("at") or "") >= week)}
