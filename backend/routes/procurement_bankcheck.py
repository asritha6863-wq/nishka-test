"""pt.556 — bank-details check on bills: the bank printed on a scanned bill vs the supplier's card. A difference warns the payer, e-mails
the alert address(es) in Procurement Settings (default nishkaone@nishkajewellery.com) and locks 'Mark paid' until the payer confirms the
new details with the supplier by phone; the confirmed details then replace the card's (old ones kept in supplier.bank_history)."""
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from helpers import bank_check

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-bankcheck"])
SUP_PROJ = {"_id": 0, "supplier_id": 1, "name": 1, "code": 1, **{k: 1 for k in bank_check.KEYS}}


async def _card(supplier_id: Optional[str]) -> Optional[dict]:
    return await db.proc_suppliers.find_one({"supplier_id": supplier_id}, SUP_PROJ) if supplier_id else None


async def state(supplier_id: Optional[str], bill_bank: Optional[dict], verified: Optional[dict] = None) -> dict:
    """{diff[], card{}, bill{}, verified, needs_check} — needs_check = differs and not yet confirmed by phone."""
    card = await _card(supplier_id)
    d = bank_check.diff(card, bill_bank) if card else []
    return {"diff": d, "card": bank_check.clean(card), "bill": bank_check.clean(bill_bank), "supplier": (card or {}).get("name"), "verified": verified,
            "needs_check": bool(d) and not verified}


async def alert_mismatch(inv: dict, settings: dict) -> None:
    """One e-mail per invoice to the bank-alert address(es) when the bill's bank differs from the card."""
    from routes.email_service import send_email
    from routes.procurement_alerts import _base_url, _html
    st = await state(inv.get("supplier_id"), inv.get("bank_on_bill"))
    to = [str(x).strip() for x in (settings.get("bank_alert_emails") or []) if "@" in str(x)]
    if not st["diff"] or not to:
        return
    head = f"⚠ Bank details changed · {inv.get('supplier_name')} · {inv.get('number')}"
    rows = [("Supplier", inv.get("supplier_name") or "—"), ("Bill", f"{inv.get('supplier_invoice_no')} · {inv.get('pr_number')}"),
            ("Amount", f"{inv.get('currency') or 'AED'} {float(inv.get('total') or 0):,.2f}")] + [(f"{x['label']} — on the card", x["card"]) for x in st["diff"]] + \
        [(f"{x['label']} — on this bill", x["bill"]) for x in st["diff"]]
    lead = "The bank on this bill does not match the supplier's card. The payer must confirm the new details with the supplier by phone before paying."
    try:
        r = await send_email(to, f"[Nishka One] {head}", _html(head, lead, rows, "Open the invoice", f"{_base_url()}/api/portal?page=procurement&route=/invoices/{inv['inv_id']}", "#C1121F"))
        status = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
    except Exception as e:  # noqa: BLE001
        status = f"failed: {e}"
    await db.proc_invoices.update_one({"inv_id": inv["inv_id"]}, {"$set": {"bank_alert": {"to": to, "status": status, "diff": st["diff"]}}})


class VerifyIn(BaseModel):
    note: str = Field(min_length=3, max_length=300)   # who confirmed it, on which number
    update_card: bool = True


@router.post("/invoices/{inv_id}/bank-verify")
async def verify_bank(inv_id: str, body: VerifyIn, request: Request):
    from routes.procurement import _audit, _ctx, _get_inv, _hist, _now, _who, get_invoice
    actor, settings, caps = await _ctx(request)
    if not caps["payer"]:
        raise HTTPException(status_code=403, detail="Only the payers in Procurement Settings confirm bank details")
    inv = await _get_inv(inv_id, actor, caps)
    st = await state(inv.get("supplier_id"), inv.get("bank_on_bill"), inv.get("bank_verified"))
    if not st["diff"]:
        raise HTTPException(status_code=400, detail="The bank on this bill matches the supplier's card — nothing to confirm")
    who, now = _who(actor), _now()
    ver = {"by": who, "at": now, "note": body.note.strip(), "diff": st["diff"], "card_updated": bool(body.update_card)}
    note = f"Bank details confirmed with the supplier by phone — {body.note.strip()}" + (" · supplier card updated" if body.update_card else "")
    await db.proc_invoices.update_one({"inv_id": inv_id}, {"$set": {"bank_verified": ver, "updated_at": now}, "$push": {"history": _hist(actor, "bank_verified", note)}})
    if body.update_card:
        new = {k: v for k, v in st["bill"].items() if k in bank_check.KEYS}
        await db.proc_suppliers.update_one({"supplier_id": inv["supplier_id"]}, {"$set": {**new, "updated_at": now, "updated_by": who},
                                                                                 "$push": {"bank_history": {"at": now, "by": who, "old": st["card"], "new": new, "source": inv.get("number"), "note": body.note.strip()}}})
        await _audit(actor, "supplier_bank_updated", "supplier", inv["supplier_id"], "", f"From bill {inv.get('supplier_invoice_no')} ({inv.get('number')}) — " +
                     "; ".join(f"{x['label']} {x['card']} → {x['bill']}" for x in st["diff"]))
    await _audit(actor, "invoice_bank_verified", "invoice", inv_id, inv.get("number", ""), note, inv.get("branch", ""))
    return await get_invoice(inv_id, request)
