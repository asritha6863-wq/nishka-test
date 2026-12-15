"""pt.434 — Quotation scan → PO. A procurement member uploads a supplier quotation / proforma (PDF or photo) from the web app,
the mobile app or WhatsApp; the reader (OpenAI gpt-5.4-mini vision via the Emergent key) extracts supplier, lines and terms;
the person reviews / edits and creates request + quotation + PO in one go. Admins (superadmin / 007): the PO is created at once.
Everyone else: the request goes through the normal approval chain and the PO is raised automatically on final approval."""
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
from routes.procurement import (PR_STAGES, ConvertIn, PRLine, QuotationIn, QuoteLine, RequisitionIn, SupplierIn, _apply_quote_selection, _audit, _can_source, _clean,
                                _create_quotation, _ctx, _get_pr, _hist, _make_po, _now, _r2, _submit_fields, _who, create_requisition, get_settings, next_number,
                                quote_variance)
from routes.procurement_billscan import _match_supplier
from helpers import supplier_same as same  # pt.643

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
    "lines: array of {description, brand, model, qty (number), unit (pcs/kg/box/set…), unit_price (price per unit as printed, BEFORE any discount and before VAT), "
    "discount (the discount AMOUNT on this line for the whole quantity, or null — if only a percentage is printed put it in discount_pct), discount_pct (number or null), "
    "net_amount (the line amount AFTER the discount and before VAT)}, "
    "overall_discount (a discount on the whole document that is NOT already shown on the lines, as an amount, or null), "
    "subtotal (the amount after all discounts and before VAT, as printed, or null), vat_pct (number or null), vat_amount (number or null), "
    "vat_extra (true when the document says VAT is charged / added extra and the printed total does NOT include it), "
    "total (the FINAL amount printed — the grand total / amount payable), prices_include_vat (true only when the document says its prices / line amounts already INCLUDE VAT), notes (≤ 20 words: delivery, warranty, validity), confidence (0-1). "
    "Read the totals block at the end very carefully: discounts (also 'less', 'special price', 'offer'), VAT and the final amount. "
    "Numbers plain without thousands separators or currency symbols. Use null when a field is not visible. Keep every priced line; skip headings and subtotal rows."
)
VERIFY = ("Your first reading of this document does not add up: {problem}. First reading: {first}. Look at the page(s) again, very carefully: every line's "
          "unit price, quantity, discount and amount, any overall discount, the VAT and the FINAL amount. Reply with the corrected JSON object only (same keys).")
TOLERANCE = 1.0   # AED — rounding between the lines and the document's printed final amount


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
    unit_price: float = Field(ge=0)   # net price per unit (after any discount, before VAT)
    item_id: Optional[str] = None
    list_price: Optional[float] = Field(default=None, ge=0)   # pt.580 — supplier's price per unit before the discount
    discount: Optional[float] = Field(default=None, ge=0)     # pt.580 — discount on the whole line
    line_total: Optional[float] = Field(default=None, ge=0)   # pt.580 — net line amount (wins over qty × unit_price)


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
    vat_applies: Optional[bool] = None   # pt.580 — read off the document; the reviewer can switch it
    final_amount: Optional[float] = Field(default=None, ge=0)   # pt.580 — the document's final amount incl. VAT, as checked by the reviewer


class FromFileIn(BaseModel):
    file_id: str


class AttachLine(BaseModel):
    line_id: str                                              # the line of the EXISTING request this price is for
    unit_price: float = Field(default=0, ge=0)                # net price per unit (after any discount, before VAT)
    line_total: Optional[float] = Field(default=None, ge=0)   # lines priced as a whole
    list_price: Optional[float] = Field(default=None, ge=0)
    discount: Optional[float] = Field(default=None, ge=0)


class AttachIn(BaseModel):
    pr_id: str
    supplier: CreateSupplier
    quote_ref: Optional[str] = ""
    quote_date: Optional[str] = None
    valid_until: Optional[str] = None
    payment_terms: Optional[str] = ""
    delivery_days: Optional[int] = None
    expected_delivery: Optional[str] = None
    notes: Optional[str] = ""
    lines: List[AttachLine]
    create_po: Optional[bool] = False


# ─────────────────────────────── reading the document ───────────────────────────────
def _to_png_pages(data: bytes, ext: str) -> list:
    if ext == "pdf":
        import fitz  # PyMuPDF
        out = []
        with fitz.open(stream=data, filetype="pdf") as doc:
            for page in list(doc)[:4]:
                out.append(page.get_pixmap(dpi=160).tobytes("png"))   # pt.580 — sharper totals block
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


def _read_line(ln: dict) -> Optional[dict]:
    """pt.580 — list price × qty − discount = net amount (before VAT); the printed amount after discount wins."""
    desc = _s(ln.get("description"), 200)
    if not desc:
        return None
    qty = _num(ln.get("qty")) or 1.0
    lp = _num(ln.get("unit_price"))
    net = _num(ln.get("net_amount"))
    if net is None:
        net = _num(ln.get("total"))
    disc, dpct = _num(ln.get("discount")), _num(ln.get("discount_pct"))
    if lp is None:
        lp = round(net / qty, 4) if net is not None and qty else 0.0
    gross = _r2(qty * lp)
    if disc is None and dpct:
        disc = _r2(gross * dpct / 100)
    if net is None:
        net = _r2(gross - (disc or 0))
    if disc and abs(net - gross) <= 0.01:      # the amount column shows the price before the discount printed beside it
        net = _r2(gross - disc)
    elif net < gross - 0.01:                    # the printed amount is after a discount
        disc = _r2(gross - net)
    elif net > gross + 0.01:                    # the amount is the truth; the unit price was misread
        lp, disc = round(net / qty, 4), None
    else:
        disc = None
    return {"line_id": str(uuid.uuid4())[:8], "description": desc, "brand": _s(ln.get("brand"), 60), "model": _s(ln.get("model"), 80), "qty": qty,
            "unit": _s(ln.get("unit"), 12) or "pcs", "list_price": lp, "discount": disc if disc and disc > 0 else None, "total": _r2(net),
            "unit_price": _r2(net / qty) if qty else 0.0}


def _spread(lines: list, extra: float) -> None:
    """An overall document discount is shared over the lines (by amount) so the PO lines add up to the discounted total."""
    base = sum(l["total"] for l in lines)
    if extra <= 0 or base <= 0:
        return
    left = _r2(extra)
    for i, l in enumerate(lines):
        share = left if i == len(lines) - 1 else _r2(extra * l["total"] / base)
        left = _r2(left - share)
        l["discount"] = _r2((l.get("discount") or 0) + share)
        l["total"] = _r2(l["total"] - share)
        l["unit_price"] = _r2(l["total"] / l["qty"]) if l["qty"] else 0.0


def _ex_vat(lines: list, pct: float) -> None:
    f = 1 + pct / 100
    for l in lines:
        l["list_price"] = round(l["list_price"] / f, 4)
        l["total"] = _r2(l["total"] / f)
        if l.get("discount"):
            l["discount"] = _r2(_r2(l["list_price"] * l["qty"]) - l["total"])
        l["unit_price"] = _r2(l["total"] / l["qty"]) if l["qty"] else 0.0


def check_totals(lines: list, vat_pct: float, printed_total, printed_subtotal=None, vat_extra: bool = False) -> dict:
    """pt.580 — the lines (after discounts) + VAT must equal the document's final amount (incl. VAT)."""
    net = _r2(sum(float(l.get("total") or 0) for l in lines))
    vat = _r2(net * vat_pct / 100)
    incl = _r2(net + vat)
    notes, final = [], None
    if printed_total is not None:
        if abs(printed_total - incl) <= TOLERANCE:
            final = printed_total
        elif vat_pct > 0 and vat_extra and abs(printed_total - net) <= TOLERANCE:
            final = incl   # the document says VAT is charged extra ('5% VAT will be charged extra') → its total is before VAT
            notes.append(f"The document's total ({printed_total:,.2f}) is before VAT — it says VAT is charged extra, so {vat_pct:g}% VAT is added: {final:,.2f}")
        else:
            final = printed_total
    problem = None
    if final is None:
        problem = "The final amount could not be read from the document — type it in"
    elif abs(final - incl) > TOLERANCE:
        problem = f"The lines add up to {incl:,.2f}{' incl. VAT' if vat_pct > 0 else ''}, but the document's final amount is {final:,.2f} (difference {incl - final:+,.2f})"
        if vat_pct > 0 and abs(final - net) <= TOLERANCE:
            problem += (" — the lines equal the document's amount WITHOUT VAT and no VAT is printed: untick VAT if the supplier charges none, "
                        "or type the final amount incl. VAT if VAT is charged extra")
    disc_total = _r2(sum(float(l.get("discount") or 0) for l in lines))
    if printed_subtotal is not None and abs(printed_subtotal - net) > TOLERANCE and abs(printed_subtotal - net - disc_total) > TOLERANCE and not problem:
        notes.append(f"The document's subtotal is {printed_subtotal:,.2f}; the lines add up to {net:,.2f}")
    return {"lines_net": net, "discount_total": disc_total, "vat_pct": vat_pct, "vat_amount": vat,
            "total_incl_vat": incl, "doc_final": final, "printed_total": printed_total, "printed_subtotal": printed_subtotal, "vat_extra": vat_extra,
            "ok": problem is None, "problem": problem, "notes": notes}


def _parse(text: str, default_vat: float = 5.0) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no json")
    d = json.loads(m.group(0))
    lines = [x for x in (_read_line(ln) for ln in (d.get("lines") or [])[:60] if isinstance(ln, dict)) if x]
    od = _num(d.get("overall_discount"))
    if od and od > 0:
        _spread(lines, od)
    cur = (_s(d.get("currency"), 3) or "AED").upper()
    net = sum(l["total"] for l in lines)
    pct, vamt = _num(d.get("vat_pct")), _num(d.get("vat_amount"))
    if pct is None and vamt is not None:
        pct = 0.0 if vamt == 0 else (round(vamt / net * 100, 2) if net else default_vat)
        if pct and abs(pct - default_vat) <= 0.3:
            pct = default_vat
    if pct is None:
        pct = default_vat if (bool(d.get("vat_extra")) or cur == "AED") else 0.0
    printed, incl_vat = _num(d.get("total")), False
    if (pct and printed is not None and not d.get("vat_extra") and abs(printed - net) <= TOLERANCE
            and (d.get("prices_include_vat") or (vamt and abs(vamt - printed * pct / (100 + pct)) <= TOLERANCE))):
        _ex_vat(lines, pct)   # the printed prices already include VAT → lines before VAT, the PO adds the VAT back
        incl_vat = True
    chk = check_totals(lines, pct, printed, None if incl_vat else _num(d.get("subtotal")), bool(d.get("vat_extra")))
    if incl_vat:
        chk["notes"].append(f"The document's prices include {pct:g}% VAT — the lines are shown before VAT")
    elif pct and vamt is None and not d.get("vat_extra") and cur == "AED" and chk["ok"]:
        chk["notes"].append(f"No VAT is printed — {pct:g}% VAT added; untick VAT if this supplier does not charge it")
    dt = str(d.get("doc_type") or "other").lower().replace(" ", "_")
    return {"doc_type": dt if dt in DOC_TYPES else "other",
            "supplier": {"name": _s(d.get("supplier_name"), 120), "trn": _s(d.get("supplier_trn"), 30), "phone": _s(d.get("supplier_phone"), 40), "email": _s(d.get("supplier_email"), 80),
                         "address": _s(d.get("supplier_address"), 200), "contact_person": _s(d.get("contact_person"), 80)},
            "ref_no": _s(d.get("ref_no"), 60), "doc_date": _date(d.get("doc_date_raw"), d.get("doc_date")), "valid_until": _date(None, d.get("valid_until")),
            "payment_terms": _s(d.get("payment_terms"), 80), "delivery_days": int(_num(d.get("delivery_days")) or 0) or None, "currency": cur,
            "lines": lines, "subtotal": chk["lines_net"], "vat_pct": pct, "vat_amount": chk["vat_amount"], "total": chk["total_incl_vat"], "vat_applies": pct > 0,
            "check": chk, "prices_include_vat": bool(d.get("prices_include_vat")), "notes": _s(d.get("notes"), 160), "confidence": _num(d.get("confidence"))}


async def _extract(pages: list) -> dict:
    from helpers.vision_read import read_pages
    if not os.environ.get("EMERGENT_LLM_KEY"):
        raise HTTPException(status_code=503, detail="Quotation scanning is not configured (EMERGENT_LLM_KEY missing)")
    default_vat = float((await get_settings()).get("vat_pct") or 0)

    async def _read(prompt: str) -> str:
        try:   # pt.580 — retried automatically (a provider hiccup was surfacing as 'could not process this file')
            return await read_pages(SYSTEM, prompt, pages, MODEL, "quotescan")
        except Exception as e:  # noqa: BLE001
            logger.error("quotescan: model call failed: %s", e)
            raise HTTPException(status_code=502, detail="The reader could not process this file right now — please try again in a moment")
    text = await _read("Extract the document fields and every priced line from the attached page(s). Reply with the JSON object only.")
    try:
        first = _parse(text, default_vat)
    except Exception:  # noqa: BLE001
        logger.warning("quotescan: unparseable model reply: %s", str(text)[:300])
        raise HTTPException(status_code=422, detail="Couldn't find a quotation in this file — upload the supplier's quotation / proforma (PDF or a sharp photo)")
    if first["check"]["ok"]:
        return first
    # pt.580 — second, focused look when the numbers don't add up to the printed final amount
    brief = {"lines": [{k: l[k] for k in ("description", "qty", "list_price", "discount", "total")} for l in first["lines"]],
             "vat_pct": first["vat_pct"], "printed_total": first["check"]["printed_total"]}
    try:
        second = _parse(await _read(VERIFY.format(problem=first["check"]["problem"], first=json.dumps(brief))), default_vat)
    except HTTPException:
        return first
    except Exception:  # noqa: BLE001
        return first
    second["check"]["second_look"] = True
    return second if second["check"]["ok"] or not first["lines"] else first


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
    sup = fields["supplier"]   # pt.643 — an existing card is offered by name (spaces / capitals / LLC ignored), TRN, phone or company e-mail
    hit = await same.same_company(sup.get("name") or "", sup.get("trn") or "", sup.get("phone") or "", sup.get("email") or "") if not same.is_placeholder(sup.get("name")) else None
    fields["supplier_match"] = {"supplier_id": hit["supplier_id"], "name": hit["name"], "why": hit["why"]} if hit and hit["active"] else await _match_supplier(sup.get("name"))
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
async def quote_scan_upload(request: Request, file: UploadFile = File(...), via: str = "app", pr_id: str = ""):
    """Upload + read in one go → a pending scan the UI shows for review. `pr_id` = the quotation is for an EXISTING request
    (whoever sources that request may scan for it, also without the Scan-quotation page)."""
    actor, settings, caps = await _ctx(request)
    if pr_id:
        await _attach_pr(pr_id, actor, caps)
    else:
        await _gate(actor, caps, settings)
    doc = await catalog._store(file, actor, None)
    fields = await _scan_file(doc)
    return await _save_scan(doc, {**fields, "for_pr_id": pr_id or None}, actor, via if via in ("web", "app") else "app")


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


def _ensure_check(scan: dict) -> dict:
    """pt.580 — scans read before the discount / VAT check: derive the discount from 'price × qty' vs the line amount and check the totals."""
    if scan.get("check"):
        return scan
    lines = []
    for l in scan.get("lines") or []:
        x = _read_line({**l, "unit_price": l.get("unit_price"), "net_amount": l.get("total")})
        if x:
            lines.append({**x, "line_id": l.get("line_id") or x["line_id"], "item_match": l.get("item_match")})
    pct = 5.0 if (scan.get("vat_amount") or str(scan.get("currency") or "AED").upper() == "AED") else 0.0
    chk = check_totals(lines, pct, _num(scan.get("total")), _num(scan.get("subtotal")))
    return {**scan, "lines": lines, "check": chk, "vat_pct": pct, "vat_applies": pct > 0}


@router.get("/quote-scan/{scan_id}")
async def get_quote_scan(scan_id: str, request: Request, pr_id: str = ""):
    actor, settings, caps = await _ctx(request)
    head = await db[SCANS].find_one({"scan_id": scan_id}, {"_id": 0, "for_pr_id": 1, "status": 1}) or {}
    target = pr_id or head.get("for_pr_id") or ""
    pr = await _attach_pr(target, actor, caps) if target and head.get("status") == "pending" else None
    if not target:
        await _gate(actor, caps, settings)
    scan = _ensure_check(await _get_scan(scan_id, actor, caps))
    used = await already_used(scan.get("ref_no") or "", (scan.get("supplier") or {}).get("name") or "", (scan.get("supplier_match") or {}).get("supplier_id") or "") if scan.get("status") == "pending" else None
    if used and pr and used["pr_id"] == pr["pr_id"]:
        used = None
    return {**scan, "already_used": used, "already_used_text": _used_text(used) if used else "", "direct_po": bool(caps["admin"]), "default_branch": str(actor.get("branch_id") or settings.get("ho_branch") or "HO").upper(),
            "attach": _attach_view(pr, scan, settings) if pr else None}


@router.post("/quote-scan/{scan_id}/discard")
async def discard_quote_scan(scan_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    scan = await _get_scan(scan_id, actor, caps)
    if not scan.get("for_pr_id"):   # a scan made for one request belongs to whoever sources that request
        await _gate(actor, caps, settings)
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
    same.require_real_name(name)   # pt.643 — 'Subscription' is not who the quotation is from
    sup = await db.proc_suppliers.find_one({"name_lc": name.lower(), "merged_into": {"$in": [None, ""]}}, {"_id": 0})
    if not sup:   # the same company printed another way ('PRO DYNAMICS' / 'Prodynamics', same TRN) is the card already on the list
        hit = await same.same_company(name, body.trn or "", sure_only=True)
        sup = await db.proc_suppliers.find_one({"supplier_id": hit["supplier_id"]}, {"_id": 0}) if hit else None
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
    scan = _ensure_check(scan)
    if not body.lines:
        raise HTTPException(status_code=400, detail="Keep at least one line")
    check = await review_check(scan, body)
    if not check["ok"]:   # pt.580 — owner: blocked until the lines + VAT match the document's final amount
        raise HTTPException(status_code=400, detail=check["problem"])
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


# ─────────────────────────────── a scanned quotation on an EXISTING request ───────────────────────────────
async def _attach_pr(pr_id: str, actor: dict, caps: dict) -> dict:
    """The request a scanned quotation goes on: a purchase still open (in approval or approved) without a PO, opened by someone who sources it."""
    pr = await _get_pr(pr_id, actor, caps)
    if not _can_source(pr, caps, actor):
        raise HTTPException(status_code=403, detail="Only procurement, this request's Category Head or its PO owner can put a quotation on it")
    if (pr.get("request_type") or "purchase") != "purchase":
        raise HTTPException(status_code=400, detail="Quotations are for purchase requests")
    if pr.get("po_id") or (pr.get("external_po") or {}).get("po_number"):
        raise HTTPException(status_code=400, detail=f"{pr.get('number')} already has a purchase order")
    if pr["status"] not in (*PR_STAGES, "approved"):
        raise HTTPException(status_code=400, detail="Quotations can only be added to a submitted, open request")
    return pr


def _words(*parts) -> set:
    return {w for p in parts for w in _norm(p or "").split() if len(w) > 1}


def match_pr_lines(pr_lines: list, scan_lines: list) -> dict:
    """{request line_id: scanned line} — by shared words (description / brand / model); what is left pairs up in order when the counts agree."""
    left, out = list(range(len(scan_lines))), {}
    for ln in pr_lines:
        a = _words(ln.get("description"), ln.get("brand"), ln.get("model"))
        best, score = None, 0.0
        for j in left:
            b = _words(scan_lines[j].get("description"), scan_lines[j].get("brand"), scan_lines[j].get("model"))
            sc = len(a & b) / max(1, min(len(a), len(b)))
            if sc > score:
                best, score = j, sc
        if best is not None and score >= 0.34:
            out[ln["line_id"]] = scan_lines[best]
            left.remove(best)
    open_ = [ln for ln in pr_lines if ln["line_id"] not in out]
    if open_ and len(open_) == len(left):
        for ln, j in zip(open_, list(left)):
            out[ln["line_id"]] = scan_lines[j]
            left.remove(j)
    out["_unmatched"] = [scan_lines[j] for j in left]
    return out


def _attach_view(pr: dict, scan: dict, settings: dict) -> dict:
    """What the review screen shows in 'attach' mode: the request's own lines, each with the price read off the quotation."""
    m = match_pr_lines(pr.get("lines") or [], scan.get("lines") or [])
    rows = []
    for ln in pr.get("lines") or []:
        q = m.get(ln["line_id"])
        rows.append({"line_id": ln["line_id"], "description": ln.get("description"), "brand": ln.get("brand") or "", "model": ln.get("model") or "", "qty": ln.get("qty"), "unit": ln.get("unit") or "pcs",
                     "price_is_total": bool(ln.get("price_is_total")), "est_unit_price": ln.get("est_unit_price"), "est_total": ln.get("est_total"),
                     "quoted": {k: q.get(k) for k in ("description", "qty", "unit_price", "list_price", "discount", "total")} if q else None})
    return {"pr_id": pr["pr_id"], "number": pr.get("number"), "status": pr.get("status"), "branch": pr.get("branch"), "category_name": pr.get("category_name") or "",
            "currency": fx.norm(pr.get("currency")), "fx_per_aed": float(pr.get("fx_per_aed") or 1), "vat_pct": fx.vat_pct_for(pr, settings),
            "approved_total": pr.get("approved_est_total"), "est_total": pr.get("est_total"), "lines": rows,
            "unmatched": [{"description": x.get("description"), "total": x.get("total")} for x in m["_unmatched"]], "can_create_po": pr.get("status") == "approved"}


async def _fill_blanks(sup: dict, body: CreateSupplier, actor: dict) -> dict:
    """A registered supplier with gaps (phone / e-mail / TRN / address / contact) takes them from the reviewed quotation — nothing on file is overwritten."""
    add = {k: (getattr(body, k) or "").strip() for k in ("contact_person", "phone", "email", "address", "trn")}
    add = {k: v for k, v in add.items() if v and not str(sup.get(k) or "").strip()}
    if add:
        await db.proc_suppliers.update_one({"supplier_id": sup["supplier_id"]}, {"$set": {**add, "updated_at": _now()}})
        await _audit(actor, "supplier_updated", "supplier", sup["supplier_id"], sup.get("code") or "", "Filled from a scanned quotation: " + ", ".join(sorted(add)))
    return {**sup, **add}


@router.post("/quote-scan/{scan_id}/attach")
async def attach_scan(scan_id: str, body: AttachIn, request: Request):
    """Reviewed prices → a quotation on an EXISTING request (the file is attached, the quotation selected, the request re-priced).
    A quotation above the approved amount is allowed — the difference is returned and written to the history. `create_po` also raises
    the PO from it when the request is fully approved (its approvers are asked again when the total is higher)."""
    actor, settings, caps = await _ctx(request)
    pr = await _attach_pr(body.pr_id, actor, caps)
    scan = await _get_scan(scan_id, actor, caps)
    if scan["status"] != "pending":
        raise HTTPException(status_code=400, detail=f"This scan is already {scan['status']}" + (f" ({scan.get('po_number') or scan.get('pr_number')})" if scan.get("pr_number") else ""))
    if body.create_po and pr["status"] != "approved":
        raise HTTPException(status_code=400, detail=f"{pr['number']} can become a purchase order only once it is fully approved — attach the quotation for now")
    known = {ln["line_id"] for ln in pr["lines"]}
    lines = [l for l in body.lines if l.line_id in known and ((l.line_total or 0) > 0 or (l.unit_price or 0) > 0)]
    if not lines:
        raise HTTPException(status_code=400, detail="Type the quoted price for at least one item of the request")
    ref = (body.quote_ref or scan.get("ref_no") or "").strip()
    used = await already_used(ref, body.supplier.name or (scan.get("supplier") or {}).get("name") or "", body.supplier.supplier_id or "")
    if used and used["pr_id"] != pr["pr_id"]:
        raise HTTPException(status_code=409, detail=_used_text(used))
    if not await db[SCANS].find_one_and_update({"scan_id": scan_id, "status": "pending"}, {"$set": {"status": "creating", "updated_at": _now()}}):
        raise HTTPException(status_code=409, detail="This scan is being saved already — refresh in a moment")
    q = None
    try:
        sup = await _fill_blanks(await _supplier_for(body.supplier, actor, ref), body.supplier, actor)
        terms = (body.payment_terms or "").strip() or sup.get("payment_terms") or ""
        q = await _create_quotation(pr, sup, QuotationIn(supplier_id=sup["supplier_id"], quote_ref=ref, quote_date=body.quote_date or scan.get("doc_date"), valid_until=body.valid_until or scan.get("valid_until"),
                                                          delivery_days=body.delivery_days, payment_terms=terms, notes=(body.notes or "").strip() or "Read from the scanned quotation",
                                                          lines=[QuoteLine(line_id=l.line_id, unit_price=l.unit_price, line_total=l.line_total, list_price=l.list_price, discount=l.discount) for l in lines]), actor, settings)
        fdoc = await db[catalog.FILES].find_one({"file_id": scan["file_id"]}, {"_id": 0})
        if fdoc and not any(a.get("file_id") == scan["file_id"] for a in pr.get("attachments") or []):
            await db[catalog.FILES].update_one({"file_id": scan["file_id"]}, {"$set": {"pr_id": pr["pr_id"]}})
            await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"attachments": {**catalog.public_file(fdoc), "kind": "quote"}}})
        await _apply_quote_selection(pr, q, actor, "scanned quotation")
    finally:
        await db[SCANS].update_one({"scan_id": scan_id}, {"$set": {"status": "created", "mode": "attached", "pr_id": pr["pr_id"], "pr_number": pr["number"], "updated_at": _now()} if q
                                                         else {"status": "pending", "updated_at": _now()}})
    po, po_error = None, ""
    if body.create_po:
        expected = body.expected_delivery or ((datetime.now(timezone.utc) + timedelta(days=int(body.delivery_days))).date().isoformat() if body.delivery_days else None)
        try:
            fresh = await _get_pr(pr["pr_id"], actor, caps)
            po = await _make_po(fresh, ConvertIn(quote_id=q["quote_id"], expected_delivery=expected, payment_terms=terms, notes=(body.notes or "").strip()), actor, settings, q["quote_id"])
            await db[SCANS].update_one({"scan_id": scan_id}, {"$set": {"mode": "po_created", "po_id": po["po_id"], "po_number": po["number"], "updated_at": _now()}})
        except HTTPException as e:   # the quotation is on the request; the PO can still be raised from the request itself
            po_error = str(e.detail)
    out = await db.proc_requisitions.find_one({"pr_id": pr["pr_id"]}, {"_id": 0})
    return {"mode": "po_created" if po else "attached", "pr": _clean(out), "po": _clean(po) if po else None, "po_error": po_error,
            "quote": {"quote_id": q["quote_id"], "supplier_name": q["supplier_name"], "total": q["total"], "currency": q["currency"]}, "variance": quote_variance(out, q)}


def _net(ln: CreateLine) -> float:
    return _r2(ln.line_total) if ln.line_total is not None else _r2(ln.qty * ln.unit_price)


async def review_check(scan: dict, body: CreateIn) -> dict:
    """pt.580 — the reviewed lines (after discounts) + VAT against the document's final amount. Every scanned line kept → the totals
    must match (owner: blocked until they do). Some lines removed → a partial order of single items: no whole-document check."""
    settings = await get_settings()
    vat_on = body.vat_applies if body.vat_applies is not None else bool((scan.get("check") or {}).get("vat_pct", scan.get("vat_amount") or 0))
    pct = float(settings.get("vat_pct") or 0) if vat_on else 0.0
    final = body.final_amount if body.final_amount is not None else (scan.get("check") or {}).get("doc_final")
    for ln in body.lines:
        if ln.list_price is not None and abs(_r2(ln.list_price * ln.qty) - _r2(ln.discount or 0) - _net(ln)) > 0.05:
            less = f" less discount {ln.discount:,.2f}" if ln.discount else ""
            return {"ok": False, "problem": f"{ln.description}: {ln.list_price:,.2f} × {ln.qty:g}{less} does not equal the line amount {_net(ln):,.2f}", "vat_pct": pct}
    complete = len(body.lines) >= len(scan.get("lines") or [])
    chk = check_totals([{"total": _net(ln), "discount": ln.discount} for ln in body.lines], pct, final)
    chk.update({"complete": complete, "vat_pct": pct, "final_confirmed": final})
    if not complete:
        chk.update(ok=True, problem=None, notes=chk["notes"] + [f"Partial order: {len(body.lines)} of {len(scan.get('lines') or [])} line(s) — the document total is not compared"])
    return chk


async def _create_from_scan(scan: dict, body: CreateIn, actor: dict, settings: dict, caps: dict, request: Request) -> dict:
    scan_id = scan["scan_id"]
    check = await review_check(scan, body)
    sup = await _supplier_for(body.supplier, actor, body.quote_ref or scan.get("ref_no") or "")
    just = (body.justification or "").strip() or f"Supplier quotation {body.quote_ref or scan.get('ref_no') or ''} from {sup['name']} (scanned)".strip()
    # pt.545 — the request follows the supplier: UAE → AED, India / other → USD; unknown country → the currency read off the quotation
    cur = fx.supplier_currency(sup) or ("USD" if str(scan.get("currency") or "").upper() == "USD" else "AED")

    def _pr_line(l: CreateLine) -> PRLine:   # pt.580 — net price after discount; an uneven net / qty is kept as a whole-line price
        net = _net(l)
        even = abs(_r2(net / l.qty) * l.qty - net) < 0.005
        return PRLine(item_id=l.item_id or None, description=l.description, brand=l.brand or "", model=l.model or "", qty=l.qty, unit=l.unit or "pcs",
                      est_unit_price=_r2(net / l.qty) if even else round(net / l.qty, 4), price_is_total=not even, line_total=None if even else net,
                      list_price=l.list_price if l.discount else None, discount=l.discount or None)
    pr_in = RequisitionIn(branch=body.branch, department=body.department or "", needed_by=body.needed_by or None, justification=just, request_type="purchase", category_id=body.category_id or None,
                          attachment_ids=[scan["file_id"]], currency=cur, vat_applies=check["vat_pct"] > 0,
                          lines=[_pr_line(l) for l in body.lines])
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
                                                      lines=[QuoteLine(line_id=ln["line_id"], unit_price=_r2(ln.get("est_unit_price")), qty=float(ln["qty"]),
                                                                       line_total=_r2(ln["est_total"]) if ln.get("price_is_total") else None,
                                                                       list_price=ln.get("list_price"), discount=ln.get("discount")) for ln in pr["lines"]]), actor, settings)
    pr = await _apply_quote_selection(pr, q, actor, "scanned quotation")
    checked = (f"Checked against the document: {fx.money(check['total_incl_vat'], cur)} incl. VAT"
               + ("" if check.get("final_confirmed") == (scan.get("check") or {}).get("doc_final") else " (final amount typed by the reviewer)")) if check.get("complete") else "; ".join(check.get("notes") or [])
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"scan_check": {k: check.get(k) for k in ("complete", "lines_net", "discount_total", "vat_pct", "vat_amount", "total_incl_vat", "final_confirmed", "notes")}},
                                                             "$push": {"history": _hist(actor, "scan_totals_checked", checked)}})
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
    tot = f"{scan.get('currency') or 'AED'} {scan['total']:,.2f} incl. VAT" if scan.get("total") is not None else "total not read"   # pt.580
    kind = {"quotation": "quotation", "proforma": "proforma invoice", "purchase_order": "purchase order", "invoice": "invoice"}.get(scan["doc_type"], "document")
    direct = await _is_admin(emp["employee_id"])
    tail = "Review it and the PO is created at once" if direct else "Review it and it goes for approval — the PO is raised automatically when approved"
    if not (scan.get("check") or {}).get("ok", True):
        tail = f"⚠ {scan['check']['problem']} — correct it in the review. {tail}"
    used = await already_used(scan.get("ref_no") or "", scan["supplier"].get("name") or "", (scan.get("supplier_match") or {}).get("supplier_id") or "")
    if used:
        tail = f"⚠ {_used_text(used)} Review"
    return {"scan": scan, "reply": f"📄 Read your {kind}: {sup} · {len(scan['lines'])} line(s) · {tot}. {tail}: {review_link(scan['scan_id'])}"}


async def _is_admin(employee_id: str) -> bool:
    from routes.procurement import _caps
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1})
    return bool(u and _caps(u, await get_settings())["admin"])
