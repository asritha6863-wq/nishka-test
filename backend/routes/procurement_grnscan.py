"""pt.435 — Receive by photo. The store photographs / uploads the supplier's delivery note against an issued PO; the reader
(gpt-5.4-mini vision via the Emergent key) extracts the DN number, date and lines; they are matched to the open PO lines and the
goods-receipt quantities are pre-filled for the store to confirm (the normal POST /grn posts it, carrying `file_id`)."""
import base64
import json
import logging
import os
import re
import uuid

from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.concurrency import run_in_threadpool

from database import db
from routes import procurement_catalog as catalog
from routes.procurement import _audit, _ctx, _get_po
from routes.procurement_quotescan import IMAGE_EXT, MODEL, _date, _norm, _num, _s, _to_png_pages

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-grnscan"])
SYSTEM = (
    "You read supplier delivery notes, packing lists and delivery challans for a UAE jewellery retailer (the receiver is Nishka). "
    "Reply with ONE JSON object only — no prose, no markdown. Keys: doc_type (delivery_note|packing_list|invoice|other), supplier_name (the company that delivered), "
    "delivery_note_no (DN / challan / packing list number), delivery_date_raw (as printed), delivery_date (YYYY-MM-DD or null — UAE dates are DAY/MONTH/YEAR), "
    "po_reference (our PO number if printed, else null), lines: array of {description, brand, model, qty (number DELIVERED — not ordered), unit}, "
    "received_by_name (if a receiver signed), notes (≤ 20 words: shortages, damages, remarks), confidence (0-1). "
    "If the note shows both ordered and delivered quantities, qty is the DELIVERED one. Numbers plain. Use null when not visible. Skip headings and totals rows."
)
MIN_SCORE = 0.3
STOP = {"the", "and", "of", "for", "with", "x", "pcs", "pc", "nos", "no", "set", "sets", "box", "boxes", "cm", "mm", "kg", "g", "a", "an"}


def _tokens(*parts: str) -> set:
    out = set()
    for p in parts:
        for t in _norm(p or "").split():
            if len(t) > 1 and t not in STOP:
                out.add(t)
    return out


def _score(po_line: dict, dn_line: dict) -> float:
    a = _tokens(po_line.get("description"), po_line.get("brand"), po_line.get("model"))
    b = _tokens(dn_line.get("description"), dn_line.get("brand"), dn_line.get("model"))
    if not a or not b:
        return 0.0
    jac = len(a & b) / len(a | b)
    model = _norm(po_line.get("model") or "")
    bonus = 0.4 if model and len(model) > 2 and model in _norm(" ".join([dn_line.get("description") or "", dn_line.get("model") or ""])) else 0.0
    return min(1.0, jac + bonus)


def match_lines(po_lines: list, dn_lines: list) -> tuple:
    """Greedy best-score pairing of delivery-note lines to the PO lines. Lines already received in full still match (flagged
    `closed`, suggested 0) so the store sees 'already received' rather than 'not on this PO'."""
    pairs = sorted(((_score(p, d), i, j) for i, p in enumerate(po_lines) for j, d in enumerate(dn_lines)), key=lambda x: -x[0])
    used_p, used_d, hit = set(), set(), {}
    for sc, i, j in pairs:
        if sc < MIN_SCORE or i in used_p or j in used_d:
            continue
        used_p.add(i)
        used_d.add(j)
        hit[i] = (sc, dn_lines[j])
    rows = []
    for i, ln in enumerate(po_lines):
        remaining = round(float(ln["qty"]) - float(ln.get("received_qty") or 0), 3)
        row = {"line_id": ln["line_id"], "description": ln["description"], "brand": ln.get("brand") or "", "model": ln.get("model") or "", "unit": ln.get("unit") or "pcs",
               "ordered_qty": float(ln["qty"]), "received_qty": float(ln.get("received_qty") or 0), "remaining": remaining, "suggested_qty": 0.0, "match": None}
        if i in hit:
            sc, d = hit[i]
            dn_qty = float(d.get("qty") or 0)
            if remaining <= 0:
                row["match"] = {"description": d.get("description"), "qty": dn_qty, "unit": d.get("unit"), "score": round(sc, 2), "closed": True}
            else:
                row["suggested_qty"] = round(min(dn_qty, remaining), 3) if dn_qty > 0 else remaining
                row["match"] = {"description": d.get("description"), "qty": dn_qty, "unit": d.get("unit"), "score": round(sc, 2), "short": dn_qty > 0 and dn_qty < remaining - 1e-9, "over": dn_qty > remaining + 1e-9}
        elif remaining <= 0:
            row["match"] = {"description": None, "qty": 0, "unit": None, "score": 0, "closed": True}
        rows.append(row)
    unmatched = [d for j, d in enumerate(dn_lines) if j not in used_d]
    return rows, unmatched


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no json")
    d = json.loads(m.group(0))
    lines = []
    for ln in (d.get("lines") or [])[:80]:
        if isinstance(ln, dict) and _s(ln.get("description"), 200):
            lines.append({"description": _s(ln.get("description"), 200), "brand": _s(ln.get("brand"), 60), "model": _s(ln.get("model"), 80), "qty": _num(ln.get("qty")) or 0.0, "unit": _s(ln.get("unit"), 12) or "pcs"})
    dt = str(d.get("doc_type") or "other").lower().replace(" ", "_")
    return {"doc_type": dt if dt in ("delivery_note", "packing_list", "invoice", "other") else "other", "supplier_name": _s(d.get("supplier_name"), 120),
            "delivery_note_no": _s(d.get("delivery_note_no"), 60), "delivery_date": _date(d.get("delivery_date_raw"), d.get("delivery_date")), "po_reference": _s(d.get("po_reference"), 40),
            "received_by_name": _s(d.get("received_by_name"), 80), "notes": _s(d.get("notes"), 160), "confidence": _num(d.get("confidence")), "lines": lines}


async def _extract(pages: list) -> dict:
    from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent
    key = os.environ.get("EMERGENT_LLM_KEY")
    if not key:
        raise HTTPException(status_code=503, detail="Delivery-note scanning is not configured (EMERGENT_LLM_KEY missing)")
    chat = LlmChat(api_key=key, session_id=f"grnscan-{uuid.uuid4()}", system_message=SYSTEM).with_model(*MODEL)
    msg = UserMessage(text="Extract the delivery note fields and every delivered line from the attached page(s). Reply with the JSON object only.",
                      file_contents=[ImageContent(image_base64=base64.b64encode(p).decode()) for p in pages])
    try:
        text = await chat.send_message(msg)
    except Exception as e:  # noqa: BLE001
        logger.error("grnscan: model call failed: %s", e)
        raise HTTPException(status_code=502, detail="The reader could not process this photo right now — enter the quantities by hand or try again")
    try:
        return _parse(text if isinstance(text, str) else str(text))
    except Exception:  # noqa: BLE001
        logger.warning("grnscan: unparseable model reply: %s", str(text)[:300])
        raise HTTPException(status_code=422, detail="Couldn't read a delivery note in this photo — try a sharper picture of the whole note")


def _can_receive(po: dict, caps: dict) -> None:
    if not (caps["procurement"] or caps["manager"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the store manager or procurement can receive goods")
    if po["status"] not in ("issued", "partially_received"):
        raise HTTPException(status_code=400, detail="Goods can only be received against an issued purchase order")


@router.post("/purchase-orders/{po_id}/grn-scan")
async def grn_scan(po_id: str, request: Request, file: UploadFile = File(...)):
    """Photo / PDF of the delivery note → DN no, date, matched PO lines with suggested receive quantities.
    The file is stored (and attached to the request only when the GRN is actually posted with its file_id)."""
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    _can_receive(po, caps)
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in IMAGE_EXT | {"pdf", "heic", "heif"}:
        raise HTTPException(status_code=400, detail="Photograph the delivery note (jpg, png) or upload its PDF")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    pages = await run_in_threadpool(_to_png_pages, raw, ext)
    fields = await _extract(pages)
    rows, unmatched = match_lines(po["lines"], fields["lines"])
    await file.seek(0)
    doc = await catalog._store(file, actor, po.get("pr_id"))
    dup = None
    if fields["delivery_note_no"]:
        dup = await db.proc_grns.find_one({"po_id": po_id, "delivery_note_no": {"$regex": f"^{re.escape(fields['delivery_note_no'])}$", "$options": "i"}}, {"_id": 0, "number": 1, "received_at": 1})
    sup_ok = not fields["supplier_name"] or _norm(fields["supplier_name"]) in _norm(po["supplier"]["name"]) or _norm(po["supplier"]["name"]) in _norm(fields["supplier_name"]) or len(_tokens(fields["supplier_name"]) & _tokens(po["supplier"]["name"])) >= 1
    po_ref_ok = not fields["po_reference"] or _norm(po["number"]) in _norm(fields["po_reference"]) or _norm(fields["po_reference"]) in _norm(po["number"])
    await _audit(actor, "grn_scanned", "purchase_order", po_id, po["number"], f"DN {fields['delivery_note_no'] or '?'} · {len(fields['lines'])} line(s) · {sum(1 for r in rows if r['suggested_qty'] > 0)} matched", po.get("branch", ""))
    return {"file": catalog.public_file(doc), "po_id": po_id, "po_number": po["number"], "doc_type": fields["doc_type"], "supplier_name": fields["supplier_name"], "supplier_matches": sup_ok,
            "delivery_note_no": fields["delivery_note_no"], "received_at": fields["delivery_date"], "po_reference": fields["po_reference"], "po_reference_matches": po_ref_ok,
            "received_by_name": fields["received_by_name"], "notes": fields["notes"], "confidence": fields["confidence"], "pages_scanned": len(pages),
            "duplicate_of": ({"number": dup["number"], "received_at": dup.get("received_at")} if dup else None),
            "lines": rows, "unmatched": unmatched, "matched_count": sum(1 for r in rows if r["match"] and not r["match"].get("closed")),
            "closed_count": sum(1 for r in rows if r["match"] and r["match"].get("closed") and r["match"].get("description"))}
