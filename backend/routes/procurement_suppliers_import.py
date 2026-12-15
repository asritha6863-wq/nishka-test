"""pt.378 — Supplier master import (Excel / CSV) for Procurement.
  GET  /api/procurement/suppliers/import-template.xlsx   → blank template with the recognised headers
  POST /api/procurement/suppliers/import?dry_run=1        → multipart `file`; headers are matched loosely (Supplier / Vendor / Name, TRN / VAT,
       Contact, Phone / Mobile, Email, Address, City, Website, Payment terms, Lead days, Category, Notes). Rows match an existing supplier
       by TRN (digits) or name (case-insensitive) → UPDATE fills blanks only; otherwise CREATE. dry_run returns the per-row plan."""
import csv
import io
import logging
import re
import uuid

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["Procurement"])

FIELDS = {
    "name": ("supplier name", "supplier", "vendor name", "vendor", "company", "name", "party"),
    "trn": ("trn", "vat no", "vat number", "vat", "tax registration", "tax no", "tax number", "trn no"),
    "contact_person": ("contact person", "contact name", "contact", "attn", "person", "sales person", "salesman"),
    "phone": ("phone", "mobile", "tel", "telephone", "contact no", "contact number", "mobile no", "whatsapp"),
    "email": ("email", "e-mail", "mail", "email id"),
    "address": ("address", "address 1", "address line 1", "location", "street"),
    "address2": ("address 2", "address line 2", "area", "city", "emirate", "country"),
    "website": ("website", "web", "url", "site"),
    "payment_terms": ("payment terms", "payment", "terms", "credit terms", "credit"),
    "lead_time_days": ("lead time", "lead days", "lead time days", "delivery days", "lead"),
    "categories": ("categories", "category", "type", "supplies", "products", "items supplied"),
    "notes": ("notes", "remarks", "comments", "note"),
    "rating": ("rating", "stars", "grade"),
}
TEMPLATE_HEADERS = ["Supplier name", "TRN", "Contact person", "Phone", "Email", "Address", "City / Emirate", "Website", "Payment terms", "Lead time (days)", "Categories", "Notes"]
MAX_ROWS = 2000


def _norm(h) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", str(h or "").strip().lower()).strip()


def _map_headers(headers: list) -> dict:
    """column index → field; exact normalised header first, then 'contains' — first column wins per field."""
    out, taken = {}, set()
    normed = [_norm(h) for h in headers]
    for field, names in FIELDS.items():
        for i, h in enumerate(normed):
            if i not in taken and h in names:
                out[i], _ = field, taken.add(i)
                break
        else:
            for i, h in enumerate(normed):
                if i not in taken and h and any(n in h for n in names if len(n) > 3):
                    out[i], _ = field, taken.add(i)
                    break
    return out


def _rows_from_upload(name: str, data: bytes) -> list:
    low = (name or "").lower()
    if low.endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = [["" if c is None else str(c).strip() for c in r] for r in ws.iter_rows(values_only=True)]
    elif low.endswith((".csv", ".txt")):
        text = data.decode("utf-8-sig", errors="replace")
        rows = [[str(c or "").strip() for c in r] for r in csv.reader(io.StringIO(text))]
    else:
        raise HTTPException(status_code=400, detail="Upload an Excel (.xlsx) or CSV file")
    rows = [r for r in rows if any(c for c in r)]
    if len(rows) < 2:
        raise HTTPException(status_code=400, detail="The file needs a header row and at least one supplier")
    return rows[: MAX_ROWS + 1]


def _digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def _record(headers_map: dict, row: list) -> dict:
    rec = {}
    for i, field in headers_map.items():
        v = row[i].strip() if i < len(row) and row[i] is not None else ""
        if not v:
            continue
        if field == "categories":
            rec[field] = [c.strip() for c in re.split(r"[,;/|]", v) if c.strip()][:20]
        elif field == "lead_time_days":
            d = _digits(v)
            if d:
                rec[field] = int(d)
        elif field == "rating":
            d = _digits(v)
            if d:
                rec[field] = max(0, min(5, int(d[0])))
        else:
            rec[field] = v[:300]
    return rec


async def plan_import(rows: list) -> dict:
    headers_map = _map_headers(rows[0])
    if "name" not in headers_map.values():
        raise HTTPException(status_code=400, detail=f"Could not find a supplier-name column. Headers seen: {', '.join(str(h) for h in rows[0] if h)[:200]}")
    from helpers import supplier_same as same   # pt.643 — one company, one card: spaces / capitals / LLC do not make a new supplier
    existing = await db.proc_suppliers.find({}, {"_id": 0, "supplier_id": 1, "name": 1, "name_lc": 1, "aliases": 1, "merged_into": 1, "trn": 1, "contact_person": 1, "phone": 1, "email": 1, "address": 1, "address2": 1, "website": 1, "payment_terms": 1, "lead_time_days": 1, "categories": 1, "notes": 1}).to_list(5000)
    by_id = {s["supplier_id"]: s for s in existing}
    card = lambda s: by_id.get(s.get("merged_into")) or s   # noqa: E731 — a merged-away card answers with the card it was merged into
    by_name = {k: card(s) for s in existing for k in same.keys(s)["names"]}
    by_trn = {_digits(s.get("trn")): card(s) for s in existing if _digits(s.get("trn"))}
    plan, seen, seen_trn = [], set(), set()
    for n, row in enumerate(rows[1:], start=2):
        rec = _record(headers_map, row)
        name = (rec.get("name") or "").strip()
        if not name:
            plan.append({"row": n, "name": "", "action": "skipped", "reason": "no supplier name"})
            continue
        if same.is_placeholder(name):
            plan.append({"row": n, "name": name, "action": "skipped", "reason": "not a company name — type the real seller"})
            continue
        key, trn = same.name_key(name) or name.lower(), _digits(rec.get("trn"))
        if key in seen or (trn and trn in seen_trn):
            plan.append({"row": n, "name": name, "action": "skipped", "reason": "duplicate row in the file" + (" (same TRN)" if trn and trn in seen_trn and key not in seen else "")})
            continue
        seen.add(key)
        if trn:
            seen_trn.add(trn)
        hit = by_trn.get(_digits(rec.get("trn"))) if _digits(rec.get("trn")) else None
        hit = hit or by_name.get(key)
        if hit:
            fills = {k: v for k, v in rec.items() if k != "name" and not hit.get(k)}
            plan.append({"row": n, "name": name, "action": "updated" if fills else "unchanged", "supplier_id": hit["supplier_id"], "existing": hit.get("name"),
                         "fills": fills, "reason": f"matches {hit.get('name')}" + (" by TRN" if _digits(rec.get("trn")) and by_trn.get(_digits(rec.get("trn"))) else " by name")})
        else:
            plan.append({"row": n, "name": name, "action": "created", "record": rec})
    counts = {k: sum(1 for p in plan if p["action"] == k) for k in ("created", "updated", "unchanged", "skipped")}
    return {"columns": {str(i): f for i, f in headers_map.items()}, "headers": [str(h) for h in rows[0]], "unmapped": [str(h) for i, h in enumerate(rows[0]) if h and i not in headers_map],
            "rows": len(rows) - 1, "counts": counts, "plan": plan}


@router.get("/suppliers/import-template.xlsx")
async def import_template(request: Request):
    from routes.procurement import _ctx
    await _ctx(request)
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Suppliers"
    ws.append(TEMPLATE_HEADERS)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="C04365")
    ws.append(["NORAH STATIONARY TRADING CO LLC", "100123456700003", "Rashid", "+971 50 000 0000", "sales@norah.ae", "Shop 4, Musaffah M-9", "Abu Dhabi", "", "cash", 3, "stationery", "example row — delete me"])
    for i, w in enumerate([36, 18, 20, 18, 28, 30, 18, 22, 16, 16, 24, 30], start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="supplier-import-template.xlsx"'})


@router.post("/suppliers/import")
async def import_suppliers(request: Request, dry_run: bool = Query(False)):
    from routes.procurement import _ctx, _who, _now, _audit, next_number, SupplierIn
    actor, settings, caps = await _ctx(request)
    if not caps["procurement"]:
        raise HTTPException(status_code=403, detail="Only procurement can import suppliers")
    form = await request.form()
    up = form.get("file")
    if up is None or not hasattr(up, "filename"):
        raise HTTPException(status_code=400, detail="Attach the Excel / CSV file as `file`")
    data = await up.read()
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 8 MB)")
    rows = _rows_from_upload(up.filename, data)
    out = await plan_import(rows)
    if dry_run:
        return out
    created = updated = 0
    for p in out["plan"]:
        if p["action"] == "created":
            rec = p["record"]
            doc = {**SupplierIn(**{k: v for k, v in rec.items() if k in SupplierIn.model_fields}).model_dump(), "supplier_id": str(uuid.uuid4()), "code": await next_number("SUP"),
                   "name": rec["name"], "name_lc": rec["name"].lower(), "created_at": _now(), "created_by": _who(actor), "source": "import"}
            await db.proc_suppliers.insert_one(doc)
            p["supplier_id"] = doc["supplier_id"]
            created += 1
        elif p["action"] == "updated":
            await db.proc_suppliers.update_one({"supplier_id": p["supplier_id"]}, {"$set": {**p["fills"], "updated_at": _now(), "updated_by": _who(actor)}})
            updated += 1
    await _audit(actor, "suppliers_imported", "supplier", "import", up.filename, f"{created} created · {updated} updated · {out['counts']['unchanged']} unchanged · {out['counts']['skipped']} skipped", "")
    return {**out, "created": created, "updated": updated, "file": up.filename}
