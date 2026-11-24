"""
CRM Customers — a simple, scalable customer directory for Nishka.

Storage: `customers` collection in Mongo (same DB as everything else).
Scale target: 30K+ customers with instant search.
Performance: indexed on mobile (unique), email, name_lower.
"""
from fastapi import APIRouter, HTTPException, UploadFile, File, Query, Body
from typing import Optional, List
from datetime import datetime, timezone
from pydantic import BaseModel, Field
import uuid
import io
import logging
import re

from database import db

router = APIRouter(prefix="/api/customers", tags=["CRM Customers"])
logger = logging.getLogger(__name__)

COL = "customers"
_INDEXES_BUILT = False


async def _ensure_indexes():
    """Lazily build indexes on first use."""
    global _INDEXES_BUILT
    if _INDEXES_BUILT:
        return
    try:
        await db[COL].create_index([("mobile", 1)], unique=True, sparse=True)
        await db[COL].create_index([("email", 1)], sparse=True)
        await db[COL].create_index([("name_lower", 1)])
        await db[COL].create_index([("tags", 1)])
        await db[COL].create_index([("created_at", -1)])
        _INDEXES_BUILT = True
    except Exception as e:
        logger.warning(f"customers index build warning: {e}")


# ---------------- models ----------------

class CustomerIn(BaseModel):
    name: str = Field(..., min_length=1)
    mobile: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    tags: Optional[List[str]] = None
    notes: Optional[str] = None


# ---------------- helpers ----------------

def _norm_mobile(m: Optional[str]) -> Optional[str]:
    if not m:
        return None
    # Strip everything except digits and leading +
    s = str(m).strip()
    s = re.sub(r"[^\d+]", "", s)
    return s or None


def _norm_email(e: Optional[str]) -> Optional[str]:
    if not e:
        return None
    s = str(e).strip().lower()
    return s if "@" in s else None


def _build_doc(c: dict) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    name = (c.get("name") or "").strip()
    return {
        "id": str(uuid.uuid4()),
        "name": name,
        "name_lower": name.lower(),
        "mobile": _norm_mobile(c.get("mobile")),
        "email": _norm_email(c.get("email")),
        "address": (c.get("address") or "").strip() or None,
        "city": (c.get("city") or "").strip() or None,
        "tags": c.get("tags") or [],
        "notes": (c.get("notes") or "").strip() or None,
        "created_at": now,
        "updated_at": now,
    }


# ---------------- routes ----------------

@router.get("")
async def list_customers(
    search: Optional[str] = Query(None, description="Search by name / mobile / email"),
    tag: Optional[str] = None,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=500),
):
    await _ensure_indexes()
    q: dict = {}
    if search:
        s = search.strip()
        if s:
            s_low = s.lower()
            # Use regex on name_lower + exact-ish on mobile/email
            q = {
                "$or": [
                    {"name_lower": {"$regex": re.escape(s_low)}},
                    {"mobile": {"$regex": re.escape(s)}},
                    {"email": {"$regex": re.escape(s_low)}},
                ]
            }
    if tag:
        q["tags"] = tag
    total = await db[COL].count_documents(q)
    skip = (page - 1) * limit
    items: list = []
    async for d in db[COL].find(q, {"_id": 0}).sort("created_at", -1).skip(skip).limit(limit):
        items.append(d)
    return {"total": total, "page": page, "limit": limit, "items": items}


@router.get("/stats")
async def customer_stats():
    await _ensure_indexes()
    total = await db[COL].count_documents({})
    with_mobile = await db[COL].count_documents({"mobile": {"$ne": None}})
    with_email = await db[COL].count_documents({"email": {"$ne": None}})
    # Top cities
    cities = []
    async for r in db[COL].aggregate([
        {"$match": {"city": {"$ne": None}}},
        {"$group": {"_id": "$city", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10},
    ]):
        cities.append({"city": r["_id"], "count": r["count"]})
    return {"total": total, "with_mobile": with_mobile, "with_email": with_email, "top_cities": cities}


@router.post("", status_code=201)
async def create_customer(c: CustomerIn):
    await _ensure_indexes()
    doc = _build_doc(c.dict())
    try:
        await db[COL].insert_one(doc.copy())
    except Exception as e:
        if "duplicate" in str(e).lower():
            raise HTTPException(409, f"Customer with mobile {doc['mobile']} already exists")
        raise HTTPException(500, str(e))
    doc.pop("_id", None)
    return doc


@router.get("/{cid}")
async def get_customer(cid: str):
    d = await db[COL].find_one({"id": cid}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Customer not found")
    return d


@router.put("/{cid}")
async def update_customer(cid: str, c: CustomerIn):
    updates = _build_doc(c.dict())
    updates.pop("id", None)
    updates.pop("created_at", None)
    r = await db[COL].update_one({"id": cid}, {"$set": updates})
    if r.matched_count == 0:
        raise HTTPException(404, "Customer not found")
    return {"message": "Updated", "id": cid}


@router.delete("/{cid}")
async def delete_customer(cid: str):
    r = await db[COL].delete_one({"id": cid})
    if r.deleted_count == 0:
        raise HTTPException(404, "Customer not found")
    return {"message": "Deleted", "id": cid}


# ---------------- bulk Excel upload ----------------

@router.post("/bulk-upload")
async def bulk_upload(file: UploadFile = File(...)):
    """Upload an Excel file of customers. Columns (case-insensitive): name, mobile, email, address, city, tags, notes."""
    await _ensure_indexes()
    if not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(400, "Please upload an .xlsx or .xls file")
    try:
        import openpyxl
    except ImportError:
        raise HTTPException(500, "openpyxl not installed")
    content = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as e:
        raise HTTPException(400, f"Could not read Excel: {e}")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(400, "Workbook is empty")
    header = [str(h or "").strip().lower() for h in rows[0]]

    def idx(name: str) -> int:
        for i, h in enumerate(header):
            if h == name or h == name.replace("_", " "):
                return i
        return -1

    col_name = idx("name")
    if col_name < 0:
        raise HTTPException(400, f"Excel must have a 'name' column. Found: {header}")
    col_mobile = idx("mobile") if idx("mobile") >= 0 else idx("phone")
    col_email = idx("email")
    col_address = idx("address")
    col_city = idx("city")
    col_tags = idx("tags")
    col_notes = idx("notes")

    inserted = 0
    updated = 0
    skipped = 0
    errors: list = []
    batch: list = []
    BATCH_SIZE = 500

    async def _flush(b: list):
        nonlocal inserted, updated
        if not b:
            return
        # Upsert by mobile (if present), else by email (if present), else just insert
        for doc in b:
            filt = None
            if doc.get("mobile"):
                filt = {"mobile": doc["mobile"]}
            elif doc.get("email"):
                filt = {"email": doc["email"]}
            if filt:
                r = await db[COL].update_one(filt, {"$set": {k: v for k, v in doc.items() if k not in ("id", "created_at")}, "$setOnInsert": {"id": doc["id"], "created_at": doc["created_at"]}}, upsert=True)
                if r.upserted_id is not None:
                    inserted += 1
                else:
                    updated += 1
            else:
                try:
                    await db[COL].insert_one(doc.copy())
                    inserted += 1
                except Exception:
                    pass

    for ri, row in enumerate(rows[1:], start=2):
        try:
            name = str(row[col_name] or "").strip()
            if not name:
                skipped += 1
                continue
            doc = _build_doc({
                "name": name,
                "mobile": row[col_mobile] if col_mobile >= 0 else None,
                "email": row[col_email] if col_email >= 0 else None,
                "address": row[col_address] if col_address >= 0 else None,
                "city": row[col_city] if col_city >= 0 else None,
                "tags": [t.strip() for t in str(row[col_tags]).split(",")] if (col_tags >= 0 and row[col_tags]) else [],
                "notes": row[col_notes] if col_notes >= 0 else None,
            })
            batch.append(doc)
            if len(batch) >= BATCH_SIZE:
                await _flush(batch)
                batch = []
        except Exception as e:
            errors.append({"row": ri, "error": str(e)})
    await _flush(batch)

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "errors": errors[:20],
        "error_count": len(errors),
        "total_rows": len(rows) - 1,
    }


@router.delete("/admin/clear-all")
async def clear_all_customers(confirm: str = Query(..., description="Must be 'YES-CLEAR-ALL'")):
    """Dangerous: wipes ALL customers. Requires confirm=YES-CLEAR-ALL."""
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586 — it also had no login check
    if confirm != "YES-CLEAR-ALL":
        raise HTTPException(400, "confirm must be 'YES-CLEAR-ALL'")
    r = await db[COL].delete_many({})
    return {"deleted": r.deleted_count}
