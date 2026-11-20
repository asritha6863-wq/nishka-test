"""pt.554 — the supplier's signed & stamped PO copy, uploaded by the team from the PO page. Kept on record only (never blocks a goods
receipt). The supplier's acceptance is the e-mail link / e-mail reply confirmation (procurement_po_docs); when no confirmation is on the
PO yet, the uploaded signed copy records it as accepted."""
from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from database import db
from routes import procurement_catalog as catalog
from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who, can_manage_po
from routes.procurement_po_docs import EMAILABLE

router = APIRouter(prefix="/api/procurement", tags=["procurement-po-signed"])


async def can_upload_signed(po: dict, actor: dict, caps: dict, can_manage: bool = None) -> bool:
    if po.get("status") not in EMAILABLE:
        return False
    return bool(caps["procurement"] or caps["admin"] or (can_manage if can_manage is not None else await can_manage_po(po, actor, caps)))


@router.post("/purchase-orders/{po_id}/signed-copy")
async def upload_signed_copy(po_id: str, request: Request, file: UploadFile = File(...)):
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if po.get("status") not in EMAILABLE:
        raise HTTPException(status_code=400, detail="Send the PO to the supplier first — the signed copy is uploaded after the PO is issued")
    if not await can_upload_signed(po, actor, caps):
        raise HTTPException(status_code=403, detail="Only procurement, the person who raised this PO or the category's PO owner can upload the signed copy")
    await catalog.precheck(file)
    data = await file.read()
    ext = catalog._ext(file.filename or "")
    doc = await catalog.store_bytes(data, file.filename or f"signed-po.{ext}", file.content_type or "application/octet-stream", actor, po.get("pr_id"), ext=ext, kind="po_signed_copy")
    now, who = _now(), _who(actor)
    rec = {**catalog.public_file(doc), "version": int(po.get("version") or 0)}
    sets = {"updated_at": now}
    ack = po.get("supplier_ack") or {}
    if ack.get("status") == "confirmed":
        note = f"Supplier's signed & stamped PO uploaded ({doc['name']}) — already accepted {str(ack.get('at') or '')[:10]}"
    else:
        sup = po.get("supplier") or {}
        ack = {"status": "confirmed", "name": (sup.get("contact_person") or sup.get("name") or "Supplier")[:80], "delivery_date": str(po.get("expected_delivery") or "")[:10] or None,
               "note": "Signed & stamped PO copy uploaded", "at": now, "source": "signed_copy", "by": who, "file_id": doc["file_id"]}
        sets["supplier_ack"] = ack
        note = f"Supplier's signed & stamped PO uploaded ({doc['name']}) → recorded as accepted by the supplier"
    push = {"signed_copies": rec, "history": _hist(actor, "supplier_signed_copy", note)}
    if "supplier_ack" in sets:
        push["supplier_ack_history"] = ack
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": sets, "$push": push})
    await db.proc_requisitions.update_one({"pr_id": po.get("pr_id")}, {"$push": {"attachments": {**catalog.public_file(doc), "kind": "vendor_confirmation"},
                                                                                 "history": _hist(actor, "attachment_added", f"{doc['name']} (supplier's signed PO {po['number']})")}})
    await _audit(actor, "po_signed_copy", "purchase_order", po_id, po.get("number", ""), note, po.get("branch", ""))
    return {"ok": True, "file": rec, "supplier_ack": ack}
