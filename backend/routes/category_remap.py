"""
Category Re-map / Correction — data-hygiene tool (pt.67).

Upload a Barcode/Product → Category mapping sheet and back-fill / correct the
`category` field on historical sales_invoices rows. Two-step and non-destructive
by default:
  1) POST /preview  → parse the sheet, store the mapping as a job, run a DRY RUN
     and report how many rows WOULD change (fill-missing vs overwrite) + a sample.
  2) POST /apply    → apply the stored job to the DB and report what changed.

Matching: Barcode first (exact, case-insensitive), then Product name as a
fallback for rows the barcode didn't match. Fill-only-missing by default; an
`overwrite` flag also corrects rows that already have a different category.

Admin-only (SuperAdmin / HR). POST endpoints (never DELETE) so SAFETY_MODE
never blocks them.
"""
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Body
from datetime import datetime, timezone
import io
import uuid
import logging

from database import db

router = APIRouter(prefix="/api/category-remap", tags=["Category Remap"])
logger = logging.getLogger(__name__)

JOBS_COL = "category_remap_jobs"
SALES_COL = "sales_invoices"
ADMIN_ROLES = {"superadmin", "hr"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm(s) -> str:
    return str(s if s is not None else "").strip().upper()


async def _require_admin(requester_id: str):
    rid = (requester_id or "").strip()
    if not rid:
        raise HTTPException(400, "requester_id is required")
    u = await db.users.find_one({"employee_id": rid}, {"_id": 0, "role": 1, "is_admin": 1})
    if not u or not (u.get("is_admin") or u.get("role") in ADMIN_ROLES):
        raise HTTPException(403, "Access denied. SuperAdmin / HR role required.")


def _parse_mapping(content: bytes, filename: str):
    """Parse an .xlsx/.csv sheet → (barcode_map, product_map, rows_read)."""
    name = (filename or "").lower()
    rows = []
    if name.endswith(".csv"):
        import csv
        text = content.decode("utf-8-sig", errors="replace")
        rows = [r for r in csv.reader(io.StringIO(text))]
    else:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        for r in ws.iter_rows(values_only=True):
            rows.append(list(r))
        wb.close()

    if not rows or not rows[0]:
        raise HTTPException(400, "The sheet is empty.")

    header = [_norm(h) for h in rows[0]]

    def find_col(keys):
        for i, h in enumerate(header):
            for k in keys:
                if k in h:
                    return i
        return -1

    bc = find_col(["BARCODE", "BAR CODE"])
    pc = find_col(["PRODUCT", "ITEM", "DESCRIPTION"])
    cc = find_col(["CATEGORY"])
    if cc == -1:
        raise HTTPException(400, "Could not find a 'Category' column in the sheet header.")
    if bc == -1 and pc == -1:
        raise HTTPException(400, "Could not find a 'Barcode' or 'Product' column in the sheet header.")

    barcode_map, product_map = {}, {}
    for r in rows[1:]:
        if not r:
            continue
        cat = _norm(r[cc]) if cc < len(r) else ""
        if not cat:
            continue
        if bc != -1 and bc < len(r):
            b = _norm(r[bc])
            if b:
                barcode_map[b] = cat
        if pc != -1 and pc < len(r):
            p = _norm(r[pc])
            if p:
                product_map[p] = cat
    if not barcode_map and not product_map:
        raise HTTPException(400, "No usable rows found. Need a Category value plus a Barcode or Product.")
    return barcode_map, product_map, max(0, len(rows) - 1)


async def _compute(barcode_map: dict, product_map: dict, overwrite: bool, apply: bool = False):
    """Scan sales rows, resolve target category (barcode → product fallback),
    and either count (dry run) or write (apply) the changes."""
    from pymongo import UpdateOne

    proj = {"_id": 1, "barcode": 1, "product": 1, "category": 1}
    fill_missing = 0
    overwrite_n = 0
    unchanged = 0
    matched = 0
    by_category: dict = {}
    sample = []
    ops = []

    async for row in db[SALES_COL].find({}, proj):
        b = _norm(row.get("barcode"))
        p = _norm(row.get("product"))
        new_cat = (barcode_map.get(b) if b else None) or (product_map.get(p) if p else None)
        if not new_cat:
            continue
        matched += 1
        cur = _norm(row.get("category"))
        if not cur:
            kind = "fill_missing"
            fill_missing += 1
        elif cur != new_cat:
            if not overwrite:
                continue
            kind = "overwrite"
            overwrite_n += 1
        else:
            unchanged += 1
            continue
        by_category[new_cat] = by_category.get(new_cat, 0) + 1
        if len(sample) < 25:
            sample.append({
                "barcode": row.get("barcode"),
                "product": row.get("product"),
                "from": row.get("category") or "(blank)",
                "to": new_cat,
                "kind": kind,
            })
        if apply:
            ops.append(UpdateOne({"_id": row["_id"]}, {"$set": {"category": new_cat}}))
            if len(ops) >= 1000:
                await db[SALES_COL].bulk_write(ops, ordered=False)
                ops = []
    if apply and ops:
        await db[SALES_COL].bulk_write(ops, ordered=False)

    return {
        "matched_rows": matched,
        "total": fill_missing + overwrite_n,
        "fill_missing": fill_missing,
        "overwrite": overwrite_n,
        "unchanged": unchanged,
        "by_category": by_category,
        "sample": sample,
    }


@router.post("/preview")
async def preview(
    file: UploadFile = File(...),
    requester_id: str = Form(...),
    overwrite: bool = Form(False),
):
    await _require_admin(requester_id)
    content = await file.read()
    barcode_map, product_map, rows_read = _parse_mapping(content, file.filename or "")
    result = await _compute(barcode_map, product_map, overwrite, apply=False)

    job_id = str(uuid.uuid4())
    await db[JOBS_COL].insert_one({
        "job_id": job_id,
        "file_name": file.filename,
        "requester_id": requester_id,
        # Stored as pairs (not dicts) so barcode/product values with '.' or '$'
        # can never break Mongo field-name rules.
        "barcode_pairs": [[k, v] for k, v in barcode_map.items()],
        "product_pairs": [[k, v] for k, v in product_map.items()],
        "rows_read": rows_read,
        "overwrite": overwrite,
        "created_at": _now_iso(),
        "applied": False,
        "preview": result,
    })
    return {
        "success": True,
        "job_id": job_id,
        "file_name": file.filename,
        "mapping_rows": rows_read,
        "barcode_keys": len(barcode_map),
        "product_keys": len(product_map),
        "overwrite": overwrite,
        **result,
    }


@router.post("/apply")
async def apply(payload: dict = Body(...)):
    requester_id = payload.get("requester_id")
    await _require_admin(requester_id)
    job_id = (payload.get("job_id") or "").strip()
    overwrite = bool(payload.get("overwrite", False))
    job = await db[JOBS_COL].find_one({"job_id": job_id})
    if not job:
        raise HTTPException(404, "Remap job not found or expired. Please upload the sheet again.")
    if job.get("applied"):
        raise HTTPException(400, "This mapping has already been applied.")

    barcode_map = {k: v for k, v in job.get("barcode_pairs", [])}
    product_map = {k: v for k, v in job.get("product_pairs", [])}
    result = await _compute(barcode_map, product_map, overwrite, apply=True)

    await db[JOBS_COL].update_one({"job_id": job_id}, {"$set": {
        "applied": True,
        "applied_at": _now_iso(),
        "applied_by": requester_id,
        "applied_overwrite": overwrite,
        "result": result,
    }})
    logger.info(f"Category remap {job_id} applied by {requester_id}: {result['total']} rows changed")
    return {"success": True, "job_id": job_id, "overwrite": overwrite, **result}
