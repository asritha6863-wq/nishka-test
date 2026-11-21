"""pt.434 — Quotation scan → PO. A procurement member uploads a supplier quotation / proforma (PDF or photo) from the web app,
the mobile app or WhatsApp; the reader (OpenAI gpt-5.4-mini vision via the Emergent key) extracts supplier, lines and terms;
the person reviews / edits and creates request + quotation + PO in one go. Admins (superadmin / 007): the PO is created at once.
Everyone else: the request goes through the normal approval chain and the PO is raised automatically on final approval."""
import base64
import io
import json
import logging
import mimetypes
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from database import db
from helpers import object_storage
from helpers import proc_fx as fx
from routes import procurement_alerts as alerts
from routes import procurement_catalog as catalog
from routes.procurement import (ConvertIn, PRLine, QuotationIn, QuoteLine, RequisitionIn, SupplierIn, _apply_quote_selection, _audit, _clean,
                                _create_quotation, _ctx, _hist, _make_po, _now, _r2, _submit_fields, _who, create_requisition, get_settings, next_number)
from routes.procurement_billscan import _match_supplier

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-quotescan"])
SCANS = "proc_quote_scans"
MODEL = ("openai", "gpt-5.4-mini")
IMAGE_EXT = {"jpg", "jpeg", "png", "webp"}
DOC_TYPES = ("quotation", "proforma", "purchase_order", "invoice", "other")
SYSTEM = (
    "You read supplier quotations, proforma invoices and purchase orders for a UAE jewellery retailer (the customer is Nishka). "
    "Reply with ONE JSON object only — no prose, no markdown. Keys: doc_type (quotation|proforma|purchase_order|invoice|other), "
    "supplier_name (the company that ISSUED the document — never the customer Nishka), supplier_trn, supplier_phone, supplier_email, supplier_address, contact_person, "
    "ref_no (quotation / proforma / PO number), doc_date_raw (date exactly as printed), doc_date (YYYY-MM-DD or null — UAE dates are DAY/MONTH/YEAR, so 03/09/2026 is 3 September 2026), "
    "valid_until (YYYY-MM-DD or null), payment_terms (string or null), delivery_days (integer or null), currency (3 letters, default AED), "
    "lines: array of {description, brand, model, qty (number), unit (pcs/kg/box/set…), unit_price (number as printed, before VAT), total (number)}, "
    "subtotal (number), vat_amount (number or null), total (grand total), prices_include_vat (true/false), notes (≤ 20 words: delivery, warranty, validity), confidence (0-1). "
    "Numbers plain without thousands separators or currency symbols. Use null when a field is not visible. Keep every priced line; skip headings and subtotal rows."
)


class CreateSupplier(BaseModel):
    supplier_id: Optional[str] = None
    name: Optional[str] = ""
    contact_person: Optional[str] = ""
    phone: Optional[str] = ""
    email: Optional[str] = ""
    address: Optional[str] = ""
    trn: Optional[str] = ""
    payment_terms: Optional[str] = ""


class CreateLine(BaseModel):
    description: str
    brand: Optional[str] = ""
    model: Optional[str] = ""
    qty: float = Field(gt=0)
    unit: Optional[str] = "pcs"
    unit_price: float = Field(ge=0)
    item_id: Optional[str] = None


class CreateIn(BaseModel):
    branch: str
    category_id: Optional[str] = None
    department: Optional[str] = ""
    needed_by: Optional[str] = None
    justification: Optional[str] = ""
    supplier: CreateSupplier
    quote_ref: Optional[str] = ""
    quote_date: Optional[str] = None
    valid_until: Optional[str] = None
    payment_terms: Optional[str] = ""
    delivery_days: Optional[int] = None
    expected_delivery: Optional[str] = None
    notes: Optional[str] = ""
    lines: List[CreateLine]


class FromFileIn(BaseModel):
    file_id: str


# ─────────────────────────────── reading the document ───────────────────────────────
def _to_png_pages(data: bytes, ext: str) -> list:
    if ext == "pdf":
        import fitz  # PyMuPDF
        out = []
        with fitz.open(stream=data, filetype="pdf") as doc:
            for page in list(doc)[:4]:
                out.append(page.get_pixmap(dpi=130).tobytes("png"))
        return out
    if ext in ("heic", "heif"):
        from PIL import Image
        import pillow_heif
        pillow_heif.register_heif_opener()
        im = Image.open(io.BytesIO(data)).convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=85)
        return [buf.getvalue()]
    return [data]


def _num(v):
    if v is None or v == "":
        return None
    try:
        return round(float(re.sub(r"[^0-9.\-]", "", str(v))), 2)
    except (TypeError, ValueError):
        return None


def _date(raw, iso) -> Optional[str]:
    mr = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$", str(raw or "").strip())
    if mr and int(mr.group(1)) <= 31 and int(mr.group(2)) <= 12:
        return f"{mr.group(3)}-{mr.group(2).zfill(2)}-{mr.group(1).zfill(2)}"
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(iso or "").strip())
    return m.group(0) if m else None


def _s(v, n: int) -> str:
    return (str(v).strip() if v is not None else "")[:n]


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no json")
    d = json.loads(m.group(0))
    lines = []
    for ln in (d.get("lines") or [])[:60]:
        if not isinstance(ln, dict):
            continue
        desc = _s(ln.get("description"), 200)
        if not desc:
            continue
        qty = _num(ln.get("qty")) or 1.0
        price = _num(ln.get("unit_price"))
        total = _num(ln.get("total"))
        if price is None and total is not None and qty:
            price = round(total / qty, 2)
        lines.append({"line_id": str(uuid.uuid4())[:8], "description": desc, "brand": _s(ln.get("brand"), 60), "model": _s(ln.get("model"), 80),
                      "qty": qty, "unit": _s(ln.get("unit"), 12) or "pcs", "unit_price": price if price is not None else 0.0, "total": total if total is not None else _r2(qty * (price or 0))})
    dt = str(d.get("doc_type") or "other").lower().replace(" ", "_")
    return {"doc_type": dt if dt in DOC_TYPES else "other",
            "supplier": {"name": _s(d.get("supplier_name"), 120), "trn": _s(d.get("supplier_trn"), 30), "phone": _s(d.get("supplier_phone"), 40), "email": _s(d.get("supplier_email"), 80),
                         "address": _s(d.get("supplier_address"), 200), "contact_person": _s(d.get("contact_person"), 80)},
            "ref_no": _s(d.get("ref_no"), 60), "doc_date": _date(d.get("doc_date_raw"), d.get("doc_date")), "valid_until": _date(None, d.get("valid_until")),
            "payment_terms": _s(d.get("payment_terms"), 80), "delivery_days": int(_num(d.get("delivery_days")) or 0) or None, "currency": (_s(d.get("currency"), 3) or "AED").upper(),
            "lines": lines, "subtotal": _num(d.get("subtotal")), "vat_amount": _num(d.get("vat_amount")), "total": _num(d.get("total")),
            "prices_include_vat": bool(d.get("prices_include_vat")), "notes": _s(d.get("notes"), 160), "confidence": _num(d.get("confidence"))}


async def _extract(pages: list) -> dict:
    from emergentintegrations.llm.chat import LlmChat, UserMessage, ImageContent
    key = os.environ.get("EMERGENT_LLM_KEY")
    if not key:
        raise HTTPException(status_code=503, detail="Quotation scanning is not configured (EMERGENT_LLM_KEY missing)")
    chat = LlmChat(api_key=key, session_id=f"quotescan-{uuid.uuid4()}", system_message=SYSTEM).with_model(*MODEL)
    msg = UserMessage(text="Extract the document fields and every priced line from the attached page(s). Reply with the JSON object only.",
                      file_contents=[ImageContent(image_base64=base64.b64encode(p).decode()) for p in pages])
    try:
        text = await chat.send_message(msg)
    except Exception as e:  # noqa: BLE001
        logger.error("quotescan: model call failed: %s", e)
        raise HTTPException(status_code=502, detail="The reader could not process this file right now — please try again in a moment")
    try:
        return _parse(text if isinstance(text, str) else str(text))
    except Exception:  # noqa: BLE001
        logger.warning("quotescan: unparseable model reply: %s", str(text)[:300])
        raise HTTPException(status_code=422, detail="Couldn't find a quotation in this file — upload the supplier's quotation / proforma (PDF or a sharp photo)")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


async def _match_items(lines: list) -> None:
    items = await db.proc_items.find({"is_active": {"$ne": False}}, {"_id": 0, "item_id": 1, "name": 1, "unit": 1}).to_list(1000)
    keyed = [(_norm(i.get("name")), i) for i in items if _norm(i.get("name"))]
    for ln in lines:
        d = _norm(ln["description"])
        hit = next((i for k, i in keyed if k == d), None) or next((i for k, i in keyed if len(k) > 3 and (k in d or d in k)), None)
        ln["item_match"] = {"item_id": hit["item_id"], "name": hit["name"]} if hit else None


async def _scan_file(doc: dict) -> dict:
    ext = (doc["name"].rsplit(".", 1)[-1].lower() if "." in doc["name"] else "")
    if ext not in IMAGE_EXT | {"pdf", "heic", "heif"}:
        raise HTTPException(status_code=400, detail="Scan a PDF or a photo (jpg, png, webp) of the quotation")
    res = await run_in_threadpool(object_storage.get_object, doc["storage_path"])
    if not res:
        raise HTTPException(status_code=404, detail="File is not available in storage")
    pages = await run_in_threadpool(_to_png_pages, res[0], ext)
    fields = await _extract(pages)
    fields["supplier_match"] = await _match_supplier(fields["supplier"].get("name"))
    await _match_items(fields["lines"])
    cats = await catalog.list_categories()
    fields["category_suggest"] = catalog.suggest_category(" ".join(l["description"] for l in fields["lines"]) + " " + fields.get("notes", ""), cats) or "other"
    fields["pages_scanned"] = len(pages)
    return fields


async def _save_scan(doc: dict, fields: dict, actor: dict, via: str) -> dict:
    scan = {"scan_id": str(uuid.uuid4()), "file_id": doc["file_id"], "file": catalog.public_file(doc), "via": via, "status": "pending",
            "created_by": _who(actor), "created_at": _now(), "updated_at": _now(), "pr_id": None, "pr_number": None, "po_id": None, "po_number": None, **fields}
    await db[SCANS].insert_one(scan)
    scan.pop("_id", None)
    await _audit(actor, "quote_scanned", "quote_scan", scan["scan_id"], scan.get("ref_no") or "", f"{scan['supplier'].get('name') or '?'} · {len(scan['lines'])} line(s) · {scan.get('currency')} {scan.get('total') or '?'} · via {via}", "")
    return scan


async def _gate(actor: dict, caps: dict, settings: dict) -> None:
    from routes.procurement_pages import page_ok
    if not await page_ok(actor, caps, settings, "/quote-scan"):  # pt.441 — procurement team + the named "Quote scanners" · pt.564 — or ticked per person
        raise HTTPException(status_code=403, detail="Quotation scanning is for the procurement team and the named quote scanners (Procurement → Settings)")


async def _get_scan(scan_id: str, actor: dict, caps: dict) -> dict:
    scan = await db[SCANS].find_one({"scan_id": scan_id}, {"_id": 0})
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan["created_by"]["employee_id"] != str(actor.get("employee_id")) and not caps["admin"]:
        raise HTTPException(status_code=403, detail="This scan belongs to another person")
    return scan


async def already_used(ref: str, supplier_name: str = "", supplier_id: str = "") -> Optional[dict]:
    """pt.499 — the same supplier quotation (quote ref + supplier) is already on a request that wasn't cancelled / rejected (with or
    without a live PO). Scanning it again is blocked — that is how one VBS quotation became three requests and three POs."""
    chars = re.sub(r"[^a-z0-9]", "", (ref or "").lower())
    sup_key = _norm(supplier_name)
    if len(chars) < 3 or not (sup_key or supplier_id):
        return None
    pattern = "^[^a-z0-9]*" + "[^a-z0-9]*".join(re.escape(c) for c in chars) + "[^a-z0-9]*$"
    async for q in db.proc_quotations.find({"quote_ref": {"$regex": pattern, "$options": "i"}}, {"_id": 0, "pr_id": 1, "supplier_id": 1, "supplier_name": 1, "quote_ref": 1}):
        if not ((supplier_id and q.get("supplier_id") == supplier_id) or (sup_key and _norm(q.get("supplier_name")) == sup_key)):
            continue
        pr = await db.proc_requisitions.find_one({"pr_id": q.get("pr_id"), "status": {"$nin": ["cancelled", "rejected"]}}, {"_id": 0, "pr_id": 1, "number": 1, "status": 1, "po_id": 1})
        if not pr:
            continue
        po = await db.proc_purchase_orders.find_one({"po_id": pr.get("po_id"), "status": {"$ne": "cancelled"}}, {"_id": 0, "po_id": 1, "number": 1, "status": 1}) if pr.get("po_id") else None
        return {"pr_id": pr["pr_id"], "pr_number": pr.get("number"), "pr_status": pr.get("status"), "po_id": (po or {}).get("po_id"), "po_number": (po or {}).get("number"),
                "quote_ref": q.get("quote_ref"), "supplier": q.get("supplier_name")}
    return None


def _used_text(u: dict) -> str:
    return (f"This quotation ({u.get('quote_ref')} · {u.get('supplier')}) is already on {u.get('pr_number')}" + (f" — purchase order {u['po_number']}" if u.get("po_number") else "")
            + ". Open that request instead; cancel it first if a new one is really needed.")


# ─────────────────────────────── endpoints ───────────────────────────────
@router.post("/quote-scan/upload")
async def quote_scan_upload(request: Request, file: UploadFile = File(...), via: str = "app"):
    """Upload + read in one go → a pending scan the UI shows for review."""
    actor, settings, caps = await _ctx(request)
    await _gate(actor, caps, settings)
    doc = await catalog._store(file, actor, None)
    fields = await _scan_file(doc)
    return await _save_scan(doc, fields, actor, via if via in ("web", "app") else "app")


@router.post("/quote-scan/from-file")
async def quote_scan_from_file(body: FromFileIn, request: Request):
    """Read an attachment that is already uploaded (file_id)."""
    actor, settings, caps = await _ctx(request)
    await _gate(actor, caps, settings)
    doc = await db[catalog.FILES].find_one({"file_id": body.file_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Attachment not found")
    fields = await _scan_file(doc)
    return await _save_scan(doc, fields, actor, "app")


@router.get("/quote-scan")
async def list_quote_scans(request: Request, status: str = "pending", limit: int = 30):
    """My scans (admins see everyone's) — pending ones are waiting to become a PO (WhatsApp hand-off lands here)."""
    actor, settings, caps = await _ctx(request)
    await _gate(actor, caps, settings)
    q = {"status": {"$in": status.split(",")}} if status else {}
    if not caps["admin"]:
        q["created_by.employee_id"] = str(actor.get("employee_id"))
    rows = await db[SCANS].find(q, {"_id": 0}).sort("created_at", -1).to_list(max(1, min(limit, 100)))
    return {"scans": rows, "direct_po": bool(caps["admin"])}


@router.get("/quote-scan/{scan_id}")
async def get_quote_scan(scan_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    await _gate(actor, caps, settings)
    scan = await _get_scan(scan_id, actor, caps)
    used = await already_used(scan.get("ref_no") or "", (scan.get("supplier") or {}).get("name") or "", (scan.get("supplier_match") or {}).get("supplier_id") or "") if scan.get("status") == "pending" else None
    return {**scan, "already_used": used, "already_used_text": _used_text(used) if used else "", "direct_po": bool(caps["admin"]), "default_branch": str(actor.get("branch_id") or settings.get("ho_branch") or "HO").upper()}


@router.post("/quote-scan/{scan_id}/discard")
async def discard_quote_scan(scan_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    await _gate(actor, caps, settings)
    scan = await _get_scan(scan_id, actor, caps)
    if scan["status"] != "pending":
        raise HTTPException(status_code=400, detail=f"This scan is already {scan['status']}")
    await db[SCANS].update_one({"scan_id": scan_id}, {"$set": {"status": "discarded", "updated_at": _now(), "discarded_by": _who(actor)}})
    # the uploaded file is not attached to anything — mark it deleted (same soft-delete the attachment endpoints use)
    await db[catalog.FILES].update_one({"file_id": scan["file_id"], "pr_id": None}, {"$set": {"deleted": True, "deleted_at": _now(), "deleted_by": _who(actor)}})
    return {"scan_id": scan_id, "status": "discarded"}


async def _supplier_for(body: CreateSupplier, actor: dict, ref: str) -> dict:
    if body.supplier_id:
        sup = await db.proc_suppliers.find_one({"supplier_id": body.supplier_id}, {"_id": 0})
        if not sup:
            raise HTTPException(status_code=404, detail="Supplier not found")
        return sup
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Who is the quotation from? Pick a supplier or type the name")
    sup = await db.proc_suppliers.find_one({"name_lc": name.lower()}, {"_id": 0})
    if sup:
        return sup
    sup = {**SupplierIn(name=name, contact_person=body.contact_person or "", phone=body.phone or "", email=body.email or "", address=body.address or "", trn=body.trn or "",
                        payment_terms=body.payment_terms or "30 days").model_dump(),
           "supplier_id": str(uuid.uuid4()), "code": await next_number("SUP"), "name": name, "name_lc": name.lower(), "created_at": _now(), "created_by": _who(actor), "source": "quote_scan"}
    await db.proc_suppliers.insert_one(sup)
    sup.pop("_id", None)
    await _audit(actor, "supplier_created", "supplier", sup["supplier_id"], sup["code"], f"{name} (added from scanned quotation {ref or ''})".strip())
    return sup


@router.post("/quote-scan/{scan_id}/create")
async def create_from_scan(scan_id: str, body: CreateIn, request: Request):
    """Reviewed values → request + quotation (selected) + PO. Admins: PO now. Others: normal approval chain, PO auto-raised on approval."""
    actor, settings, caps = await _ctx(request)
    await _gate(actor, caps, settings)
    scan = await _get_scan(scan_id, actor, caps)
    if scan["status"] != "pending":
        raise HTTPException(status_code=400, detail=f"This scan is already {scan['status']}" + (f" ({scan.get('po_number') or scan.get('pr_number')})" if scan.get("pr_number") else ""))
    if not body.lines:
        raise HTTPException(status_code=400, detail="Keep at least one line")
    used = await already_used(body.quote_ref or scan.get("ref_no") or "", body.supplier.name or (scan.get("supplier") or {}).get("name") or "", body.supplier.supplier_id or "")
    if used:  # pt.499 — never a second request / PO from the same supplier quotation
        raise HTTPException(status_code=409, detail=_used_text(used))
    # claim the scan first so a double tap / retry can never create two requests
    claimed = await db[SCANS].find_one_and_update({"scan_id": scan_id, "status": "pending"}, {"$set": {"status": "creating", "updated_at": _now()}})
    if not claimed:
        raise HTTPException(status_code=409, detail="This scan is being created already — refresh in a moment")
    try:
        return await _create_from_scan(scan, body, actor, settings, caps, request)
    except Exception:
        # roll the claim back: a request that already exists stays reachable from the scan; otherwise the scan is pending again
        made = await db.proc_requisitions.find_one({"quote_scan_id": scan_id}, {"_id": 0, "pr_id": 1, "number": 1})
        if made:
            await db[SCANS].update_one({"scan_id": scan_id}, {"$set": {"status": "created", "mode": "partial", "pr_id": made["pr_id"], "pr_number": made["number"], "updated_at": _now()}})
        else:
            await db[SCANS].update_one({"scan_id": scan_id}, {"$set": {"status": "pending", "updated_at": _now()}})
        raise


async def _create_from_scan(scan: dict, body: CreateIn, actor: dict, settings: dict, caps: dict, request: Request) -> dict:
    scan_id = scan["scan_id"]
    sup = await _supplier_for(body.supplier, actor, body.quote_ref or scan.get("ref_no") or "")
    just = (body.justification or "").strip() or f"Supplier quotation {body.quote_ref or scan.get('ref_no') or ''} from {sup['name']} (scanned)".strip()
    # pt.545 — the request follows the supplier: UAE → AED, India / other → USD; unknown country → the currency read off the quotation
    cur = fx.supplier_currency(sup) or ("USD" if str(scan.get("currency") or "").upper() == "USD" else "AED")
    pr_in = RequisitionIn(branch=body.branch, department=body.department or "", needed_by=body.needed_by or None, justification=just, request_type="purchase", category_id=body.category_id or None,
                          attachment_ids=[scan["file_id"]], currency=cur,
                          lines=[PRLine(item_id=l.item_id or None, description=l.description, brand=l.brand or "", model=l.model or "", qty=l.qty, unit=l.unit or "pcs", est_unit_price=l.unit_price) for l in body.lines])
    pr = await create_requisition(pr_in, request)
    pr_id = pr["pr_id"]
    terms = (body.payment_terms or "").strip() or sup.get("payment_terms") or ""
    expected = body.expected_delivery or None
    if not expected and body.delivery_days:
        expected = (datetime.now(timezone.utc) + timedelta(days=int(body.delivery_days))).date().isoformat()
    if not any(a.get("file_id") == scan["file_id"] for a in pr.get("attachments") or []):  # admin creating from a colleague's scan: claim the file explicitly
        fdoc = await db[catalog.FILES].find_one({"file_id": scan["file_id"]}, {"_id": 0})
        if fdoc:
            await db[catalog.FILES].update_one({"file_id": scan["file_id"]}, {"$set": {"pr_id": pr_id}})
            await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$push": {"attachments": {**catalog.public_file(fdoc), "kind": "quote"}}})
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"source": "quote_scan", "quote_scan_id": scan_id, "attachments.$[a].kind": "quote", "updated_at": _now()}},
                                          array_filters=[{"a.file_id": scan["file_id"]}])
    pr = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    q = await _create_quotation(pr, sup, QuotationIn(supplier_id=sup["supplier_id"], quote_ref=body.quote_ref or scan.get("ref_no") or "", quote_date=body.quote_date or scan.get("doc_date"),
                                                      valid_until=body.valid_until or scan.get("valid_until"), delivery_days=body.delivery_days, payment_terms=terms,
                                                      notes=(body.notes or "").strip() or "Read from the scanned quotation",
                                                      lines=[QuoteLine(line_id=ln["line_id"], unit_price=_r2(ln.get("est_unit_price")), qty=float(ln["qty"])) for ln in pr["lines"]]), actor, settings)
    pr = await _apply_quote_selection(pr, q, actor, "scanned quotation")
    conv = ConvertIn(quote_id=q["quote_id"], expected_delivery=expected, payment_terms=terms, notes=(body.notes or "").strip())
    ts = _now()
    if caps["admin"]:
        hist = _hist(actor, "auto_approved", "Scanned quotation by an admin — no approval needed, PO raised directly")
        approval = {"stage": "admin_direct", "stage_label": "Admin (scanned quotation)", "action": "approved", "by": _who(actor), "at": ts, "on_behalf": False, "note": "No approval chain — admin created the PO directly from the scanned quotation"}
        await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"status": "approved", "stages": [], "skipped_stages": [], "submitted_at": ts, "approved_at": ts, "approved_est_total": _r2(pr.get("est_total")), "updated_at": ts, "auto_po": False},
                                                                 "$push": {"history": hist, "approvals": approval}})
        pr = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
        po = await _make_po(pr, conv, actor, settings, q["quote_id"])
        await db[SCANS].update_one({"scan_id": scan_id}, {"$set": {"status": "created", "mode": "po_created", "pr_id": pr_id, "pr_number": pr["number"], "po_id": po["po_id"], "po_number": po["number"], "updated_at": ts}})
        from routes.procurement_paydue import suggest_due   # pt.568 — the issue box pre-fills the payment due date from the terms
        return {"mode": "po_created", "pr": await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0}), "po": {**_clean(po), "due_suggestion": suggest_due(po)}}
    upd, hist = await _submit_fields(pr, actor, settings)
    upd.update({"auto_po": True, "auto_po_terms": conv.model_dump()})
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": upd, "$push": {"history": {"$each": hist + [_hist(actor, "auto_po_armed", "Scanned quotation — the PO will be raised automatically once approved")]}}})
    fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    await _audit(actor, "pr_submitted", "requisition", pr_id, fresh["number"], f"from scanned quotation · {sup['name']} · AED {fresh['est_total']:,.2f}", fresh["branch"])
    await db[SCANS].update_one({"scan_id": scan_id}, {"$set": {"status": "created", "mode": "sent_for_approval", "pr_id": pr_id, "pr_number": fresh["number"], "updated_at": ts}})
    from routes.procurement import _after_submit, _stage_label
    alerts.kick(_after_submit(_clean(fresh), actor, settings))
    return {"mode": "sent_for_approval", "pr": _clean(fresh), "po": None, "next_stage": _stage_label(fresh["status"])}


async def auto_po_on_approval(pr: dict, actor: dict, settings: dict) -> Optional[dict]:
    """Called by the approval chain when a scanned-quotation request reaches `approved`."""
    try:
        terms = pr.get("auto_po_terms") or {}
        po = await _make_po(pr, ConvertIn(**{k: terms.get(k) for k in ("quote_id", "expected_delivery", "payment_terms", "notes")}), {"employee_id": "system", "name": "Nishka One"}, settings, pr.get("selected_quotation_id"))
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"history": _hist({"employee_id": "system", "name": "Nishka One"}, "po_auto_created", f"{po['number']} raised automatically from the scanned quotation")}})
        await db[SCANS].update_one({"pr_id": pr["pr_id"]}, {"$set": {"po_id": po["po_id"], "po_number": po["number"], "mode": "po_created", "updated_at": _now()}})
        who = await alerts.requester_contact(pr)
        issuers = await alerts._contacts({"employee_id": {"$in": await alerts.po_issuer_ids_for(pr.get("category_id"))}})   # pt.514 — the category's PO owner issues it
        people = list({p["employee_id"]: p for p in ([who] if who else []) + issuers}.values())
        alerts.kick(alerts.notify_people({**pr, "po_id": po["po_id"], "po_number": po["number"]}, "po_auto_created", people, actor, settings, po["number"]))
        return po
    except Exception as e:  # noqa: BLE001
        if isinstance(e, HTTPException) and e.status_code == 409:
            # pt.500 — the same quotation already has a live PO (or one is being raised): never a second PO, nobody is asked to raise one
            await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"history": _hist({"employee_id": "system", "name": "Nishka One"}, "po_auto_skipped", f"No automatic PO — {str(e.detail)[:200]}")}})
            return None
        logger.exception("quotescan: auto PO failed for %s", pr.get("number"))
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"history": _hist({"employee_id": "system", "name": "Nishka One"}, "po_auto_failed", f"Automatic PO failed ({str(e)[:120]}) — create it from the request")}})
        alerts.kick(alerts.notify_ready_for_po(pr, actor, settings))
        return None


# ─────────────────────────────── WhatsApp hand-off ───────────────────────────────
def review_link(scan_id: str) -> str:
    return alerts.quote_scan_link(scan_id)


async def is_procurement_member(employee_id: str) -> bool:
    """May this person scan quotations (WhatsApp hand-off)? Procurement team or a named quote scanner (pt.441)."""
    from routes.procurement import _caps
    u = await db.users.find_one({"employee_id": employee_id, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "role": 1, "department": 1, "is_admin": 1})
    return bool(u and _caps(u, await get_settings())["quote_scanner"])


async def from_whatsapp(emp: dict, data: bytes, ctype: str, ext: str) -> dict:
    """Store the file the procurement member sent, read it and return (scan | None, reply text)."""
    from starlette.datastructures import UploadFile as StarletteUploadFile
    actor = {"employee_id": emp["employee_id"], "name": emp["name"]}
    up = StarletteUploadFile(filename=f"quotation-whatsapp.{ext}", file=io.BytesIO(data), headers={"content-type": ctype or mimetypes.guess_type(f"x.{ext}")[0] or "application/octet-stream"})
    doc = await catalog._store(up, actor, None)
    try:
        fields = await _scan_file(doc)
    except HTTPException as e:
        return {"scan": None, "reply": f"I couldn't read that as a quotation ({e.detail}). Please send a clearer PDF / photo, or upload it in the app."}
    scan = await _save_scan(doc, fields, actor, "whatsapp")
    sup = scan["supplier"].get("name") or "supplier not read"
    tot = f"{scan.get('currency') or 'AED'} {scan['total']:,.2f}" if scan.get("total") is not None else "total not read"
    kind = {"quotation": "quotation", "proforma": "proforma invoice", "purchase_order": "purchase order", "invoice": "invoice"}.get(scan["doc_type"], "document")
    direct = await _is_admin(emp["employee_id"])
    tail = "Review it and the PO is created at once" if direct else "Review it and it goes for approval — the PO is raised automatically when approved"
    used = await already_used(scan.get("ref_no") or "", scan["supplier"].get("name") or "", (scan.get("supplier_match") or {}).get("supplier_id") or "")
    if used:
        tail = f"⚠ {_used_text(used)} Review"
    return {"scan": scan, "reply": f"📄 Read your {kind}: {sup} · {len(scan['lines'])} line(s) · {tot}. {tail}: {review_link(scan['scan_id'])}"}


async def _is_admin(employee_id: str) -> bool:
    from routes.procurement import _caps
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1})
    return bool(u and _caps(u, await get_settings())["admin"])
