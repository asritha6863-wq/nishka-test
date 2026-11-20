"""pt.560 — every approved bill also gets a PO record (status 'billed', is_bill): a PO number + PDF marked 'Bill — not sent to the supplier',
linked to its invoice. It is never e-mailed / WhatsApped, has no approval chain and no GRN; the requester asks for the payment on it
(Payments card → Finance head approves → Accounts pays → the invoice is settled and the bill request clears). Counts in spend.
Backfill: scripts/pt560_bill_po_backfill.py."""
import uuid
from typing import Optional

from database import db
from helpers import proc_fx as fx

BILL_STATUS = "billed"


async def make(pr: dict, inv: dict, actor: dict, settings: dict, ts: Optional[str] = None) -> dict:
    """Insert the bill PO for an approved bill request + its invoice; returns the PO. ts = backfill date (the invoice's)."""
    from routes.procurement import _audit, _hist, _now, _r2, _who, next_number
    sup = await db.proc_suppliers.find_one({"supplier_id": inv.get("supplier_id")}, {"_id": 0}) if inv.get("supplier_id") else None
    sup = sup or {"name": inv.get("supplier_name") or "—"}
    bill = pr.get("bill") or {}
    sub, vat, cur = _r2(inv.get("subtotal")), _r2(inv.get("vat_amount")), inv.get("currency") or "AED"
    lines = [{"line_id": ln.get("line_id") or str(uuid.uuid4())[:8], "item_id": None, "description": ln.get("description") or "Bill", "brand": "", "model": "",
              "qty": 1.0, "unit": "bill", "unit_price": _r2(ln.get("total")), "total": _r2(ln.get("total")), "received_qty": 0.0, "rejected_qty": 0.0, "invoiced_qty": 1.0,
              "price_is_total": True} for ln in inv.get("lines") or []]
    ts = ts or _now()
    po = {
        "po_id": str(uuid.uuid4()), "number": await next_number("PO"), "pr_id": pr["pr_id"], "pr_number": pr["number"], "quote_id": None,
        "supplier_id": inv.get("supplier_id"),
        "supplier": {k: sup.get(k, "") for k in ("name", "code", "contact_person", "phone", "email", "address", "address2", "website", "trn", "iec_code", "payment_terms", "country", "tax_label")},
        "branch": pr["branch"], "requested_by": pr.get("requested_by"), "lines": lines, "subtotal": sub, "vat_pct": round(vat / sub * 100, 2) if sub else 0.0, "vat_amount": vat,
        "total": _r2(inv.get("total")), "currency": cur, "fx_per_aed": float(inv.get("fx_per_aed") or 1.0), "total_aed": inv.get("total_aed"),
        "payment_terms": "", "payment_condition": "", "with_weights": False, "company_seal": False, "category_name": pr.get("category_name") or "",
        "expected_delivery": None, "notes": f"Supplier bill {bill.get('bill_no') or inv.get('supplier_invoice_no') or ''} — approved through {pr['number']}; recorded as a PO for the books.",
        "status": BILL_STATUS, "is_bill": True,
        "bill": {"inv_id": inv["inv_id"], "inv_number": inv["number"], "bill_no": bill.get("bill_no") or inv.get("supplier_invoice_no") or "", "bill_date": bill.get("bill_date") or inv.get("invoice_date")},
        "issued_at": ts, "created_at": ts, "created_by": _who(actor), "history": [_hist(actor, "created", f"Bill PO for {inv['number']} · {pr['number']} — not sent to the supplier")],
        "valid_till": None, "credit_days": 0, "ref_no": "", "ref_date": None, "version": 0,
    }
    await db.proc_purchase_orders.insert_one(po)
    po.pop("_id", None)
    await _audit(actor, "po_created", "purchase_order", po["po_id"], po["number"], f"Bill PO · {sup.get('name')} · {fx.doc_money(po)} · {inv['number']}", pr["branch"])
    return po


def pdf_extras(po: dict, pr_doc: dict) -> Optional[dict]:
    """Bill PO PDF: red 'not sent' line, approvals from the request instead of signature boxes, bill no. / date as REF."""
    if not po.get("is_bill"):
        return None
    from routes.procurement import _fmt_date, _stage_label
    b = po.get("bill") or {}
    appr = [a for a in pr_doc.get("approvals") or [] if a.get("action") in ("approved", "issued")][-4:]
    signers = [{"label": _stage_label(a.get("stage")).replace(" approval", ""), "name": f"{(a.get('by') or {}).get('name') or ''}{' (on behalf)' if a.get('on_behalf') else ''} · {_fmt_date(a.get('at'))}"} for a in appr]
    return {"bill_note": f"BILL RECORD — NOT SENT TO THE SUPPLIER · supplier bill {b.get('bill_no') or '—'} · invoice {b.get('inv_number') or '—'} · approved through {po.get('pr_number')}",
            "signers": signers, "ref_no": b.get("bill_no") or "", "ref_date": _fmt_date(b.get("bill_date")) if b.get("bill_date") else "",
            "terms": ["This PO records a supplier bill that was already received and approved through the requisition chain. It is not an order to the supplier.",
                      "Payment is made against the linked supplier invoice."], "payment_condition": "", "company_seal": False, "seal": None}


async def backfill(actor: dict, apply: bool = False) -> list:
    """Approved / paid bill invoices without a PO → a bill PO dated like the invoice (oldest first). apply=False only lists them."""
    from routes.procurement import _hist, get_settings
    settings, out = await get_settings(), []
    async for inv in db.proc_invoices.find({"source": "bill_request", "po_id": {"$in": [None, ""]}, "status": {"$in": ["approved", "paid"]}}, {"_id": 0}).sort("created_at", 1):
        pr = await db.proc_requisitions.find_one({"pr_id": inv.get("pr_id")}, {"_id": 0})
        if not pr or pr.get("po_id"):
            continue
        row = {"invoice": inv["number"], "request": pr["number"], "supplier": inv.get("supplier_name"), "total": inv.get("total"), "currency": inv.get("currency") or "AED"}
        if apply:
            po = await make(pr, inv, actor, settings, ts=str(inv.get("created_at") or "") or None)
            await db.proc_invoices.update_one({"inv_id": inv["inv_id"]}, {"$set": {"po_id": po["po_id"], "po_number": po["number"]}})
            await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"po_id": po["po_id"], "po_number": po["number"]},
                                                                           "$push": {"history": _hist(actor, "bill_po_created", f"Bill PO {po['number']} recorded for {inv['number']}")}})
            row["po"] = po["number"]
        out.append(row)
    return out
