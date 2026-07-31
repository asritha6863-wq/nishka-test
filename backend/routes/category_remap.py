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
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Body, Query
from datetime import datetime, timezone
import io
import uuid
import logging

from database import db

router = APIRouter(prefix="/api/category-remap", tags=["Category Remap"])
logger = logging.getLogger(__name__)

JOBS_COL = "category_remap_jobs"
UNDO_COL = "category_remap_undo"
TEMPLATES_COL = "category_remap_templates"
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
    undo_map: dict = {}  # raw old category value -> [row _ids] (for one-click undo)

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
            undo_map.setdefault(row.get("category"), []).append(row["_id"])
            if len(ops) >= 1000:
                await db[SALES_COL].bulk_write(ops, ordered=False)
                ops = []
    if apply and ops:
        await db[SALES_COL].bulk_write(ops, ordered=False)

    out = {
        "matched_rows": matched,
        "total": fill_missing + overwrite_n,
        "fill_missing": fill_missing,
        "overwrite": overwrite_n,
        "unchanged": unchanged,
        "by_category": by_category,
        "sample": sample,
    }
    if apply:
        out["_undo_groups"] = [{"old": k, "ids": v} for k, v in undo_map.items()]
    return out


async def _store_and_preview(barcode_map, product_map, rows_read, overwrite,
                             file_name, requester_id, source="upload"):
    """Run a dry run, persist the mapping as a job, and return the response dict.
    Shared by the file-upload preview and the 'use template' flow."""
    result = await _compute(barcode_map, product_map, overwrite, apply=False)
    job_id = str(uuid.uuid4())
    await db[JOBS_COL].insert_one({
        "job_id": job_id,
        "file_name": file_name,
        "requester_id": requester_id,
        "source": source,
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
        "file_name": file_name,
        "mapping_rows": rows_read,
        "barcode_keys": len(barcode_map),
        "product_keys": len(product_map),
        "overwrite": overwrite,
        **result,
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
    return await _store_and_preview(barcode_map, product_map, rows_read, overwrite,
                                    file.filename, requester_id, source="upload")


@router.post("/templates/save")
async def save_template(payload: dict = Body(...)):
    """Save a previewed mapping (by job_id) as a reusable named template."""
    requester_id = payload.get("requester_id")
    await _require_admin(requester_id)
    name = (payload.get("name") or "").strip()
    job_id = (payload.get("job_id") or "").strip()
    if not name:
        raise HTTPException(400, "A template name is required.")
    job = await db[JOBS_COL].find_one({"job_id": job_id})
    if not job:
        raise HTTPException(404, "Preview not found — run a preview first, then save it as a template.")
    barcode_pairs = job.get("barcode_pairs", [])
    product_pairs = job.get("product_pairs", [])
    now = _now_iso()
    existing = await db[TEMPLATES_COL].find_one({"name_lower": name.lower()})
    doc = {
        "name": name,
        "name_lower": name.lower(),
        "barcode_pairs": barcode_pairs,
        "product_pairs": product_pairs,
        "barcode_keys": len(barcode_pairs),
        "product_keys": len(product_pairs),
        "source_file": job.get("file_name"),
        "updated_at": now,
        "updated_by": requester_id,
    }
    if existing:
        await db[TEMPLATES_COL].update_one({"_id": existing["_id"]}, {"$set": doc})
        return {"success": True, "updated": True, "template_id": existing["template_id"], "name": name}
    template_id = str(uuid.uuid4())
    doc.update({"template_id": template_id, "created_at": now, "created_by": requester_id,
                "last_used_at": None, "use_count": 0})
    await db[TEMPLATES_COL].insert_one(dict(doc))
    return {"success": True, "updated": False, "template_id": template_id, "name": name}


@router.get("/templates")
async def list_templates(requester_id: str = Query(...)):
    await _require_admin(requester_id)
    rows = []
    async for t in db[TEMPLATES_COL].find(
        {}, {"_id": 0, "barcode_pairs": 0, "product_pairs": 0}
    ).sort("updated_at", -1):
        rows.append(t)
    return {"templates": rows, "count": len(rows)}


@router.post("/templates/use")
async def use_template(payload: dict = Body(...)):
    """Load a saved template and run a fresh dry-run preview (returns a job_id
    the caller then Applies) — so recurring fixes need no re-upload."""
    requester_id = payload.get("requester_id")
    await _require_admin(requester_id)
    template_id = (payload.get("template_id") or "").strip()
    overwrite = bool(payload.get("overwrite", False))
    t = await db[TEMPLATES_COL].find_one({"template_id": template_id})
    if not t:
        raise HTTPException(404, "Template not found.")
    barcode_map = {k: v for k, v in t.get("barcode_pairs", [])}
    product_map = {k: v for k, v in t.get("product_pairs", [])}
    await db[TEMPLATES_COL].update_one({"template_id": template_id}, {
        "$set": {"last_used_at": _now_iso()},
        "$inc": {"use_count": 1},
    })
    return await _store_and_preview(barcode_map, product_map, -1, overwrite,
                                    "Template: " + (t.get("name") or ""), requester_id,
                                    source="template:" + template_id)


@router.post("/templates/delete")
async def delete_template(payload: dict = Body(...)):
    requester_id = payload.get("requester_id")
    await _require_admin(requester_id)
    template_id = (payload.get("template_id") or "").strip()
    res = await db[TEMPLATES_COL].delete_one({"template_id": template_id})
    return {"success": True, "deleted": res.deleted_count}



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
    undo_groups = result.pop("_undo_groups", [])
    # Store the before-state separately so a large change set never bloats the
    # job doc and can never be accidentally returned to the client.
    await db[UNDO_COL].update_one(
        {"job_id": job_id},
        {"$set": {"job_id": job_id, "groups": undo_groups, "created_at": _now_iso()}},
        upsert=True,
    )
    await db[JOBS_COL].update_one({"job_id": job_id}, {"$set": {
        "applied": True,
        "applied_at": _now_iso(),
        "applied_by": requester_id,
        "applied_overwrite": overwrite,
        "result": result,
        "undone": False,
    }})
    logger.info(f"Category remap {job_id} applied by {requester_id}: {result['total']} rows changed")
    return {"success": True, "job_id": job_id, "overwrite": overwrite, **result}


@router.get("/history")
async def history(requester_id: str = Query(...), limit: int = 50):
    """List applied re-maps (newest first). Only the newest not-yet-undone run
    is flagged can_undo (undo runs in reverse to stay safe)."""
    await _require_admin(requester_id)
    jobs = []
    async for j in db[JOBS_COL].find(
        {"applied": True},
        {"_id": 0, "barcode_pairs": 0, "product_pairs": 0, "preview": 0},
    ).sort("applied_at", -1).limit(min(max(limit, 1), 200)):
        jobs.append(j)
    latest_undoable = next((j["job_id"] for j in jobs if not j.get("undone")), None)
    for j in jobs:
        r = j.get("result") or {}
        j["rows_changed"] = r.get("total", 0)
        j["can_undo"] = (j["job_id"] == latest_undoable)
    return {"jobs": jobs, "count": len(jobs)}


@router.post("/undo")
async def undo(payload: dict = Body(...)):
    """One-click undo: restore every row a re-map changed to its previous
    category. Only the most recent non-undone run may be undone."""
    requester_id = payload.get("requester_id")
    await _require_admin(requester_id)
    job_id = (payload.get("job_id") or "").strip()
    job = await db[JOBS_COL].find_one({"job_id": job_id})
    if not job or not job.get("applied"):
        raise HTTPException(404, "Applied re-map job not found.")
    if job.get("undone"):
        raise HTTPException(400, "This re-map has already been undone.")
    newest = await db[JOBS_COL].find_one(
        {"applied": True, "undone": {"$ne": True}},
        sort=[("applied_at", -1)],
        projection={"_id": 0, "job_id": 1},
    )
    if not newest or newest.get("job_id") != job_id:
        raise HTTPException(400, "Undo runs in reverse — please undo the most recent re-map first.")
    undo_doc = await db[UNDO_COL].find_one({"job_id": job_id})
    if not undo_doc:
        raise HTTPException(404, "No undo data stored for this re-map (it predates undo support).")

    from pymongo import UpdateOne
    restored = 0
    ops = []
    for g in undo_doc.get("groups", []):
        old = g.get("old")
        for rid in g.get("ids", []):
            ops.append(UpdateOne({"_id": rid}, {"$set": {"category": old}}))
            restored += 1
            if len(ops) >= 1000:
                await db[SALES_COL].bulk_write(ops, ordered=False)
                ops = []
    if ops:
        await db[SALES_COL].bulk_write(ops, ordered=False)

    await db[JOBS_COL].update_one({"job_id": job_id}, {"$set": {
        "undone": True,
        "undone_at": _now_iso(),
        "undone_by": requester_id,
        "undone_rows": restored,
    }})
    logger.info(f"Category remap {job_id} UNDONE by {requester_id}: {restored} rows restored")
    return {"success": True, "job_id": job_id, "restored": restored}
