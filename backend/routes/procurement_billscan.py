"""pt.284 — Bill Photo Scan: read supplier, bill number, date and amounts off a photo / PDF (OpenAI gpt-5.4-mini via the Emergent key)."""
import io
import json
import logging
import os
import re
from typing import Optional

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from database import db
from helpers import object_storage
from routes.procurement_catalog import FILES, _ctx, _store, public_file

load_dotenv()
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-billscan"])

MODEL = ("openai", "gpt-5.4-mini")
IMAGE_EXT = {"jpg", "jpeg", "png", "webp"}
SYSTEM = (
    "You read supplier bills, tax invoices and receipts for a UAE jewellery retailer. Extract the fields and reply with ONE JSON object only, no prose, no markdown. "
    "Keys: supplier_name (string, the company that issued the bill — never the customer 'Nishka'), bill_no (string, invoice/bill/receipt number), "
    "bill_date_raw (the date exactly as printed), bill_date (YYYY-MM-DD or null — IMPORTANT: dates on UAE bills are DAY/MONTH/YEAR, so 03/09/2026 is 3 September 2026), "
    "amount_incl_vat (number, grand total payable), vat_amount (number or null), subtotal (number or null), "
    "currency (3-letter ISO code of the GRAND TOTAL / amount in words: '$' or 'USD' or 'Dollars' = USD, '₹' 'Rs' 'INR' 'Rupees' = INR, 'AED' 'Dhs' 'Dirhams' = AED; "
    "an Indian export invoice billed in dollars is USD even when a rupee taxable value is also printed; default AED only when no currency is shown), "
    "description (≤12 words, what the bill is for), trn (supplier tax registration number — UAE TRN or Indian GSTIN — or null), confidence (0-1), "
    "supplier (object about the ISSUER, never the buyer Nishka): address (street, building, area), city_line (city, PIN / PO box, state), country (country name, e.g. UAE, India), "
    "email, phone, website, contact_person, pan (Indian PAN or null), iec (Indian IEC code or null — when the bill says 'PAN/IEC' the same code is both), cin (or null), "
    "bank_name, bank_account (account number, digits only), bank_ifsc (Indian IFSC or null), bank_branch, bank_swift (or null), bank_iban (or null), bank_beneficiary (account name or null). "
    "Use null when a field is not visible. Numbers without thousands separators (7,00,742.03 → 700742.03)."
)
_CURRENCY_WORDS = {"$": "USD", "US$": "USD", "DOLLAR": "USD", "DOLLARS": "USD", "₹": "INR", "RS": "INR", "RS.": "INR", "RUPEES": "INR", "DHS": "AED", "DIRHAM": "AED", "DIRHAMS": "AED"}
SUPPLIER_KEYS = ("address", "city_line", "country", "email", "phone", "website", "contact_person", "pan", "iec", "cin", "bank_name", "bank_account", "bank_ifsc", "bank_branch",
                 "bank_swift", "bank_iban", "bank_beneficiary")


class ScanIn(BaseModel):
    file_id: Optional[str] = None


def _to_png_pages(data: bytes, ext: str) -> list:
    """PDF → first two pages as PNG bytes; images pass through (HEIC is transcoded)."""
    if ext == "pdf":
        import fitz  # PyMuPDF
        out = []
        with fitz.open(stream=data, filetype="pdf") as doc:
            for page in list(doc)[:2]:
                out.append(page.get_pixmap(dpi=150).tobytes("png"))
        return out
    if ext in ("heic", "heif"):
        try:
            from PIL import Image
            import pillow_heif  # noqa: F401
            pillow_heif.register_heif_opener()
            im = Image.open(io.BytesIO(data)).convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=85)
            return [buf.getvalue()]
        except Exception as e:  # pragma: no cover
            raise HTTPException(status_code=400, detail="HEIC photos can't be scanned here — take the photo as JPEG or upload a PDF") from e
    return [data]


def _currency(v) -> str:
    c = str(v or "").strip().upper()
    return _CURRENCY_WORDS.get(c, c[:3] if re.fullmatch(r"[A-Z]{3}", c[:3] or "") else "AED")


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no json")
    d = json.loads(m.group(0))

    def num(v):
        if v is None or v == "":
            return None
        try:
            return round(float(re.sub(r"[^\d.\-]", "", str(v))), 2)
        except Exception:
            return None
    out = {"supplier_name": (str(d.get("supplier_name") or "").strip()[:120] or None), "bill_no": (str(d.get("bill_no") or "").strip()[:60] or None),
           "bill_date": None, "amount_incl_vat": num(d.get("amount_incl_vat")), "vat_amount": num(d.get("vat_amount")), "subtotal": num(d.get("subtotal")),
           "currency": _currency(d.get("currency")), "description": (str(d.get("description") or "").strip()[:140] or None),
           "trn": (str(d.get("trn") or "").strip()[:30] or None), "confidence": num(d.get("confidence"))}
    bd = str(d.get("bill_date") or "").strip()
    raw = str(d.get("bill_date_raw") or "").strip()
    # a printed numeric date wins (DD/MM/YYYY in the UAE) — protects against the model flipping day and month
    mr = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$", raw)
    if mr and int(mr.group(1)) <= 31 and int(mr.group(2)) <= 12:
        out["bill_date"] = f"{mr.group(3)}-{mr.group(2).zfill(2)}-{mr.group(1).zfill(2)}"
    else:
        mm = re.match(r"^(\d{4})-(\d{2})-(\d{2})", bd) or None
        if mm:
            out["bill_date"] = mm.group(0)
        else:
            mm = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$", bd)
            if mm:
                out["bill_date"] = f"{mm.group(3)}-{mm.group(2).zfill(2)}-{mm.group(1).zfill(2)}"
    out["bill_date_raw"] = raw or None
    sup = d.get("supplier") if isinstance(d.get("supplier"), dict) else {}   # pt.555 — who to register: address, tax ids, bank
    out["supplier_details"] = {k: str(sup.get(k)).strip()[:160] for k in SUPPLIER_KEYS if sup.get(k) not in (None, "", "null")}
    if out["subtotal"] and out["amount_incl_vat"] and out["subtotal"] > out["amount_incl_vat"] * 1.05:   # e.g. a rupee taxable value on a dollar bill
        out["subtotal"] = None
    if out["amount_incl_vat"] is None and out["subtotal"] is not None:
        out["amount_incl_vat"] = round(out["subtotal"] + (out["vat_amount"] or 0), 2)
    return out


async def _extract(pages: list) -> dict:
    from helpers.vision_read import read_pages
    key = os.environ.get("EMERGENT_LLM_KEY")
    if not key:
        raise HTTPException(status_code=503, detail="Bill scanning is not configured (EMERGENT_LLM_KEY missing)")
    try:   # pt.580 — retried automatically
        text = await read_pages(SYSTEM, "Extract the bill fields from the attached image(s). Reply with the JSON object only.", pages, MODEL, "billscan")
    except Exception as e:
        logger.error(f"billscan: model call failed: {e}")
        raise HTTPException(status_code=502, detail="The scanner could not read this file right now — please type the bill details")
    try:
        return _parse(text if isinstance(text, str) else str(text))
    except Exception:
        logger.warning(f"billscan: unparseable model reply: {str(text)[:300]}")
        raise HTTPException(status_code=422, detail="Couldn't find bill details in this file — try a sharper photo of the whole bill")


async def _match_supplier(name: Optional[str]) -> Optional[dict]:
    if not name:
        return None
    key = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    if not key:
        return None
    from helpers.supplier_same import name_key   # pt.643 — 'PRO DYNAMICS' and 'Prodynamics' are one name
    sups = await db.proc_suppliers.find({"is_active": {"$ne": False}}, {"_id": 0, "supplier_id": 1, "name": 1, "aliases": 1}).to_list(500)
    nk = name_key(name)
    for s in sups:
        if nk and nk in {name_key(n) for n in [s.get("name")] + list(s.get("aliases") or [])}:
            return {"supplier_id": s["supplier_id"], "name": s["name"]}
    for s in sups:
        sk = re.sub(r"[^a-z0-9]+", " ", str(s.get("name") or "").lower()).strip()
        if sk and (sk == key or sk in key or key in sk):
            return {"supplier_id": s["supplier_id"], "name": s["name"]}
    return None


async def _scan_bytes(data: bytes, ext: str) -> dict:
    if ext not in IMAGE_EXT | {"pdf", "heic", "heif"}:
        raise HTTPException(status_code=400, detail="Scan a photo (jpg, png, webp) or a PDF of the bill")
    pages = await run_in_threadpool(_to_png_pages, data, ext)
    fields = await _extract(pages)
    fields["supplier_match"] = await _match_supplier(fields.get("supplier_name"))
    fields["pages_scanned"] = len(pages)
    return fields


@router.post("/bill-scan")
async def bill_scan(request: Request, body: ScanIn):
    """Scan an already-uploaded attachment (file_id) — same visibility rule as the file itself."""
    actor, settings, caps = await _ctx(request)
    doc = await db[FILES].find_one({"file_id": body.file_id or "", "deleted": {"$ne": True}}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Attachment not found")
    if doc["uploaded_by"]["employee_id"] != str(actor.get("employee_id")) and not (caps["admin"] or caps["procurement"] or caps["finance"]):
        if doc.get("pr_id"):
            from routes.procurement import _get_pr
            await _get_pr(doc["pr_id"], actor, caps)
        else:
            raise HTTPException(status_code=403, detail="This file belongs to another user")
    res = await run_in_threadpool(object_storage.get_object, doc["storage_path"])
    if not res:
        raise HTTPException(status_code=404, detail="File is not available in storage")
    ext = (doc["name"].rsplit(".", 1)[-1].lower() if "." in doc["name"] else "")
    out = await _scan_bytes(res[0], ext)
    from routes.procurement import _audit
    await _audit(actor, "bill_scanned", "file", body.file_id, doc["name"], f"{out.get('supplier_name') or '?'} · {out.get('bill_no') or '?'} · {out.get('amount_incl_vat') or '?'}", "")
    return {"file": public_file(doc), **out}


@router.post("/bill-scan/upload")
async def bill_scan_upload(request: Request, file: UploadFile = File(...)):
    """Upload + scan in one go (the form attaches the file AND pre-fills the bill block)."""
    actor, settings, caps = await _ctx(request)
    doc = await _store(file, actor, None)
    res = await run_in_threadpool(object_storage.get_object, doc["storage_path"])
    ext = (doc["name"].rsplit(".", 1)[-1].lower() if "." in doc["name"] else "")
    out = await _scan_bytes(res[0] if res else b"", ext)
    return {"file": public_file(doc), **out}
