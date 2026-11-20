"""pt.560 — documents on a supplier card (IEC, GJEPC membership, trade licence …) and on a purchase order (supporting certificates).
Files live in the procurement file store (catalog.store_bytes) and open through GET /api/procurement/files/{file_id}."""
from datetime import datetime, timezone

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from database import db

router = APIRouter(prefix="/api/procurement", tags=["procurement-docs"])
KINDS = {"iec": "IEC certificate", "gjepc": "GJEPC membership certificate", "trade_licence": "Trade licence", "tax": "Tax / GST certificate", "bank": "Bank letter", "other": "Other"}


def doc_entry(f: dict, kind: str, actor: dict) -> dict:
    return {"file_id": f["file_id"], "name": f["name"], "size": f.get("size"), "content_type": f.get("content_type"), "kind": kind if kind in KINDS else "other",
            "kind_label": KINDS.get(kind, "Other"), "at": datetime.now(timezone.utc).isoformat(),
            "by": {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or ""}}


@router.post("/suppliers/{supplier_id}/documents")
async def add_supplier_document(supplier_id: str, request: Request, file: UploadFile = File(...), kind: str = Form("other")):
    from routes.procurement import _ctx, _audit
    from routes.procurement_catalog import _store
    actor, settings, caps = await _ctx(request)
    if not (caps["supplier_editor"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only Procurement or the supplier editors can add documents to a supplier")
    sup = await db.proc_suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0, "name": 1})
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")
    entry = doc_entry(await _store(file, actor, None), kind, actor)
    await db.proc_suppliers.update_one({"supplier_id": supplier_id}, {"$push": {"documents": entry}})
    await _audit(actor, "supplier_document_added", "supplier", supplier_id, sup.get("name") or "", f"{entry['kind_label']} · {entry['name']}")
    return entry


@router.post("/purchase-orders/{po_id}/documents")
async def add_po_document(po_id: str, request: Request, file: UploadFile = File(...), kind: str = Form("other")):
    from routes.procurement import _ctx, _audit, _get_po, _hist, can_manage_po
    from routes.procurement_catalog import _store
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (await can_manage_po(po, actor, caps) or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the PO team can add documents to this purchase order")
    entry = doc_entry(await _store(file, actor, po["pr_id"]), kind, actor)
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"attachments": entry, "history": _hist(actor, "document_added", f"{entry['kind_label']} · {entry['name']}")}})
    await _audit(actor, "po_document_added", "purchase_order", po_id, po["number"], f"{entry['kind_label']} · {entry['name']}", po.get("branch") or "")
    return entry
