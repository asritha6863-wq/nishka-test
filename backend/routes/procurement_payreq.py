"""pt.443 — Payment requests on a purchase order: procurement asks Accounts (the Finance team in Settings) to pay an
advance / the balance / the full amount before or after delivery. Accounts gets WhatsApp + e-mail (PO PDF + proforma
attached) + in-app; when Accounts marks it paid, the buyer and the person who raised the request are told."""
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from database import db
from helpers import object_storage
from routes import procurement_alerts as alerts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-payments"])
COLL = "proc_payment_requests"
KINDS = {"advance": "Advance", "balance": "Balance", "full": "Full payment"}
PAYABLE_PO = ("issued", "partially_received", "received", "closed")


class PayReqIn(BaseModel):
    kind: str = "advance"
    pct: Optional[float] = None
    amount: Optional[float] = None
    note: Optional[str] = ""
    file_id: Optional[str] = None  # proforma / supplier payment request uploaded via POST /attachments


class PaidIn(BaseModel):
    payment_ref: Optional[str] = ""
    paid_at: Optional[str] = None
    note: Optional[str] = ""


class NoteIn(BaseModel):
    note: Optional[str] = ""


def _r2(v) -> float:
    return round(float(v or 0) + 1e-9, 2)


def _clean(r: dict) -> dict:
    r.pop("_id", None)
    return r


async def for_po(po: dict) -> dict:
    """List + money summary used by GET /purchase-orders/{id} and the PO page card."""
    rows = [_clean(r) async for r in db[COLL].find({"po_id": po["po_id"]}).sort("requested_at", 1)]
    total = _r2(po.get("total"))
    requested = _r2(sum(r["amount"] for r in rows if r["status"] == "requested"))
    paid = _r2(sum(r["amount"] for r in rows if r["status"] == "paid"))
    return {"rows": rows, "total": total, "requested": requested, "paid": paid, "remaining": _r2(max(0.0, total - requested - paid))}


def _wa_request(po: dict, rec: dict, who: str) -> str:
    link = alerts.po_link(po["po_id"])
    return (f"💳 Payment request {rec['number']} — {KINDS[rec['kind']]} AED {alerts._money(rec['amount'])}"
            f"{' (' + str(rec['pct']).rstrip('0').rstrip('.') + '% of PO)' if rec.get('pct') else ''} | {po['number']} · {po['supplier']['name']} · PO total AED {alerts._money(po.get('total'))}"
            f" | Raised by {who}{' — ' + rec['note'] if rec.get('note') else ''} | Mark it paid with the reference: {link}")


def _html_request(po: dict, rec: dict, who: str, settings: dict) -> str:
    rows = [("Payment request", rec["number"]), ("Type", KINDS[rec["kind"]] + (f" · {str(rec['pct']).rstrip('0').rstrip('.')}% of the PO" if rec.get("pct") else "")),
            ("Amount", f"AED {alerts._money(rec['amount'])}"), ("Purchase order", f"{po['number']} · total AED {alerts._money(po.get('total'))}"),
            ("Supplier", po["supplier"]["name"]), ("Store", po.get("branch", "")), ("Raised by", who), ("Note", rec.get("note") or "—")]
    lead = "Procurement asks Accounts to make this payment. The PO PDF" + (" and the supplier's document are" if rec.get("file") else " is") + " attached — once paid, open the PO and press “Mark paid” with the bank reference."
    return alerts._html(f"Payment request · {po['number']}", lead, rows, "Open the purchase order", alerts.po_link(po["po_id"]))


async def _finance_people(settings: dict) -> list:
    ids = [str(x) for x in (settings.get("finance_ids") or [])]
    people = await alerts._contacts({"employee_id": {"$in": ids}}) if ids else []
    if not people:
        raise HTTPException(status_code=400, detail="No Finance team is named in Procurement → Settings — add Accounts there first")
    return people


async def _attach(rec: dict, po: dict, settings: dict) -> list:
    from helpers.po_pdf import build_po_pdf
    from routes.procurement import po_pdf_context
    out = [(f"{po['number']}.pdf", build_po_pdf(await po_pdf_context(po, settings)), "application/pdf")]
    f = rec.get("file")
    if f:
        try:
            res = await run_in_threadpool(object_storage.get_object, f["storage_path"])
            if res:
                out.append((f["name"], res[0], f.get("content_type") or res[1]))
        except Exception as e:  # noqa: BLE001
            logger.warning("[payreq] proforma attachment skipped: %s", e)
    return out


async def _notify_finance(po: dict, rec: dict, actor: dict, settings: dict) -> list:
    from routes.email_service import send_email_with_attachments
    people = await _finance_people(settings)
    who = alerts._first((actor or {}).get("name") or "") or "Procurement"
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "history": 0, "lines": 0}) or {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch")}
    wa = _wa_request(po, rec, who)
    rows = await alerts._dispatch(kind="payment_request", pr=pr, people=people, wa_text=wa, subject="", html="", settings=settings, email=False,
                                  notif_title=f"Payment request {rec['number']} · {po['number']}", notif_type="procurement", po=po,
                                  notif_message=f"{KINDS[rec['kind']]} AED {alerts._money(rec['amount'])} to {po['supplier']['name']} — raised by {who}")
    if settings.get("notify_email", True):
        emails = [p["email"] for p in people if p.get("email")]
        if emails:
            try:
                res = await send_email_with_attachments(emails, f"Payment request {rec['number']} — {po['number']} · {po['supplier']['name']} · AED {alerts._money(rec['amount'])}",
                                                        _html_request(po, rec, who, settings), await _attach(rec, po, settings))
            except Exception as e:  # noqa: BLE001
                res = {"success": False, "error": str(e)}
            st = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else f"failed: {res.get('error') or 'unknown'}"
            for r in rows:
                if r["employee_id"] in {p["employee_id"] for p in people if p.get("email")}:
                    r["email"] = st
    return rows


@router.get("/purchase-orders/{po_id}/payment-requests")
async def list_payment_requests(po_id: str, request: Request):
    from routes.procurement import _ctx, _get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    return await for_po(po)


@router.post("/purchase-orders/{po_id}/payment-requests")
async def create_payment_request(po_id: str, body: PayReqIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who, next_number
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the procurement team or an admin can ask Accounts for a payment")
    po = await _get_po(po_id, actor, caps)
    if po["status"] not in PAYABLE_PO:
        raise HTTPException(status_code=400, detail="Payments can only be requested on an issued purchase order")
    if body.kind not in KINDS:
        raise HTTPException(status_code=400, detail="Payment type must be advance, balance or full")
    summary = await for_po(po)
    remaining = summary["remaining"]
    if remaining <= 0:
        raise HTTPException(status_code=400, detail="The whole PO amount is already requested or paid")
    pct = None
    if body.kind == "advance":
        if body.pct is not None and body.pct > 0:
            pct = _r2(body.pct)
            amount = _r2(summary["total"] * pct / 100)
        elif body.amount is not None and body.amount > 0:
            amount = _r2(body.amount)
        else:
            raise HTTPException(status_code=400, detail="Give the advance as a percentage of the PO or as an amount")
    elif body.kind == "balance":
        amount = _r2(body.amount) if body.amount is not None and body.amount > 0 else remaining
    else:
        if summary["requested"] or summary["paid"]:
            raise HTTPException(status_code=400, detail="A full payment is only possible when nothing has been requested yet — ask for the balance instead")
        amount = summary["total"]
    if amount <= 0:
        raise HTTPException(status_code=400, detail="The amount must be more than zero")
    if amount > remaining + 0.01:
        raise HTTPException(status_code=400, detail=f"AED {alerts._money(amount)} is more than what is left on this PO (AED {alerts._money(remaining)})")
    file = None
    if body.file_id:
        file = await db.proc_files.find_one({"file_id": body.file_id, "deleted": {"$ne": True}}, {"_id": 0, "file_id": 1, "name": 1, "storage_path": 1, "content_type": 1, "size": 1})
        if not file:
            raise HTTPException(status_code=404, detail="The attached document was not found — upload it again")
    rec = {"req_id": str(uuid.uuid4()), "number": await next_number("PAYRQ"), "po_id": po_id, "po_number": po["number"], "pr_id": po.get("pr_id"), "pr_number": po.get("pr_number"),
           "supplier_id": po.get("supplier_id"), "supplier_name": po["supplier"]["name"], "branch": po.get("branch"), "kind": body.kind, "pct": pct, "amount": amount,
           "po_total": summary["total"], "currency": po.get("currency", "AED"), "note": (body.note or "").strip()[:500], "file": file, "status": "requested",
           "requested_by": _who(actor), "requested_at": _now(), "paid_by": None, "paid_at": None, "payment_ref": "", "history": [_hist(actor, "requested", f"{KINDS[body.kind]} AED {alerts._money(amount)}")]}
    await db[COLL].insert_one(rec)
    label = f"{rec['number']} · {KINDS[body.kind]} AED {alerts._money(amount)}" + (f" ({str(pct).rstrip('0').rstrip('.')}%)" if pct else "")
    rows = await _notify_finance(po, rec, actor, settings)
    await db[COLL].update_one({"req_id": rec["req_id"]}, {"$set": {"notified": rows}})
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"history": _hist(actor, "payment_requested", f"{label} → Accounts ({', '.join(alerts._first(r.get('name')) for r in rows)})")}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_requested", "purchase_order", po_id, po["number"], label, po.get("branch", ""))
    return {"ok": True, "request": _clean(rec), "notified": rows, "payments": await for_po(po),
            "message": f"{label} sent to Accounts — {', '.join(alerts._first(r.get('name')) for r in rows) or 'nobody reachable'}"}


async def _get_req(req_id: str) -> dict:
    rec = await db[COLL].find_one({"req_id": req_id}, {"_id": 0})
    if not rec:
        raise HTTPException(status_code=404, detail="Payment request not found")
    return rec


@router.post("/payment-requests/{req_id}/paid")
async def mark_paid(req_id: str, body: PaidIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who
    actor, settings, caps = await _ctx(request)
    if not (caps["finance"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only Accounts (Finance team) or an admin can mark a payment as made")
    rec = await _get_req(req_id)
    if rec["status"] != "requested":
        raise HTTPException(status_code=400, detail=f"This request is already {rec['status']}")
    po = await _get_po(rec["po_id"], actor, caps)
    ref = (body.payment_ref or "").strip()[:120]
    if not ref:
        raise HTTPException(status_code=400, detail="Enter the bank / transfer reference")
    paid_at = (body.paid_at or "").strip() or _now()
    await db[COLL].update_one({"req_id": req_id}, {"$set": {"status": "paid", "paid_by": _who(actor), "paid_at": paid_at, "payment_ref": ref, "paid_note": (body.note or "").strip()[:300]},
                                                  "$push": {"history": _hist(actor, "paid", ref)}})
    label = f"{rec['number']} · {KINDS[rec['kind']]} AED {alerts._money(rec['amount'])} paid · ref {ref}"
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor, "payment_made", label)}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_made", "purchase_order", po["po_id"], po["number"], label, po.get("branch", ""))
    # tell the buyer (PO creator) and whoever raised the request
    ids = {str((rec.get("requested_by") or {}).get("employee_id") or ""), str((po.get("created_by") or {}).get("employee_id") or "")} - {""}
    people = await alerts._contacts({"employee_id": {"$in": list(ids)}}) if ids else []
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "history": 0, "lines": 0}) or {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch")}
    who = alerts._first((actor or {}).get("name") or "") or "Accounts"
    wa = (f"✅ Paid — {KINDS[rec['kind']]} AED {alerts._money(rec['amount'])} to {po['supplier']['name']} for {po['number']} | Ref {ref} · by {who}"
          f"{' — ' + body.note.strip() if (body.note or '').strip() else ''} | {alerts.po_link(po['po_id'])}")
    html = alerts._html(f"Payment made · {po['number']}", f"{who} (Accounts) has paid the supplier.",
                        [("Payment request", rec["number"]), ("Type", KINDS[rec["kind"]]), ("Amount", f"AED {alerts._money(rec['amount'])}"), ("Supplier", po["supplier"]["name"]),
                         ("Purchase order", po["number"]), ("Reference", ref), ("Note", (body.note or "").strip() or "—")], "Open the purchase order", alerts.po_link(po["po_id"]), tone="#2E7D32")
    rows = await alerts._dispatch(kind="payment_made", pr=pr, people=people, wa_text=wa, subject=f"Paid — {po['number']} · {KINDS[rec['kind']]} AED {alerts._money(rec['amount'])}", html=html,
                                  settings=settings, notif_title=f"Payment made · {po['number']}", notif_type="procurement", po=po, exclude_id=str(actor.get("employee_id")),
                                  notif_message=f"{KINDS[rec['kind']]} AED {alerts._money(rec['amount'])} paid to {po['supplier']['name']} · ref {ref}") if people else []
    return {"ok": True, "request": await _get_req(req_id), "notified": rows, "payments": await for_po(po), "message": f"Marked paid · {', '.join(alerts._first(r.get('name')) for r in rows) or 'nobody else to tell'} informed"}


@router.post("/payment-requests/{req_id}/cancel")
async def cancel_request(req_id: str, body: NoteIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now
    actor, settings, caps = await _ctx(request)
    rec = await _get_req(req_id)
    mine = str((rec.get("requested_by") or {}).get("employee_id")) == str(actor.get("employee_id"))
    if not (caps["procurement"] or caps["admin"] or caps["finance"] or mine):
        raise HTTPException(status_code=403, detail="Only procurement, Accounts or the person who raised it can withdraw a payment request")
    if rec["status"] != "requested":
        raise HTTPException(status_code=400, detail=f"This request is already {rec['status']}")
    po = await _get_po(rec["po_id"], actor, caps)
    note = (body.note or "").strip()[:300]
    await db[COLL].update_one({"req_id": req_id}, {"$set": {"status": "cancelled", "cancelled_at": _now(), "cancel_note": note}, "$push": {"history": _hist(actor, "cancelled", note)}})
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor, "payment_request_withdrawn", f"{rec['number']}{' — ' + note if note else ''}")}, "$set": {"updated_at": _now()}})
    await _audit(actor, "payment_request_withdrawn", "purchase_order", po["po_id"], po["number"], rec["number"], po.get("branch", ""))
    return {"ok": True, "request": await _get_req(req_id), "payments": await for_po(po)}


@router.get("/payment-requests")
async def list_all(request: Request, status: str = "requested", limit: int = 200):
    """Accounts' worklist (Supplier invoices page) — finance / procurement / admin; store heads see their own stores."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not (caps["finance"] or caps["procurement"] or caps["admin"] or caps["manager"]):
        raise HTTPException(status_code=403, detail="Payment requests are for Accounts and procurement")
    q = {} if status == "all" else {"status": status}
    if not caps["all_branches"]:
        q["branch"] = {"$in": [str(b).upper() for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b]}
    rows = [_clean(r) async for r in db[COLL].find(q).sort("requested_at", -1).limit(max(1, min(limit, 1000)))]
    return {"rows": rows, "can_pay": bool(caps["finance"] or caps["admin"]), "open_total": _r2(sum(r["amount"] for r in rows if r["status"] == "requested"))}
