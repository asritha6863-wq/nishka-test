# ruff: noqa: E501
"""pt.283 — Procurement request categories, catalogue chips and attachments.

* `proc_categories` — IT, Stationery, Packaging, Uniforms, Marketing … each with keywords
  (auto-suggest from what the requester types), an optional OWNER list (adds a
  "Category Head" approval after Store Head — IT → IT Director, Marketing → Marketing
  Director, Jewellery/stock → SCM Director, Uniforms → HR) and a default request type.
* `proc_items` — the catalogue; seeded with common items per category so the app can
  show one-tap chips (Mouse, Invoice roll 80mm, Name badge, Tie …). Free text still works.
* `proc_files` — attachments (bill PDF / photo) kept in Emergent Object Storage; the
  backend is the only client, reads go through /api/procurement/files/{file_id}.
"""
import mimetypes
import os
import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel

from database import db
from helpers import object_storage
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api/procurement", tags=["Procurement"])

CATEGORIES = "proc_categories"
FILES = "proc_files"
MAX_FILE_MB = 10
ALLOWED_EXT = {"pdf", "jpg", "jpeg", "png", "webp", "heic", "heif", "xlsx", "xls", "docx"}

GOLD_STOCK_KEYWORDS = ["gold", "silver", "platinum", "jewellery", "jewelry", "bangle", "ring", "necklace", "chain", "pendant", "earring", "bracelet", "coin", "bar", "stock",
                       "22k", "18k", "21k", "916", "karat", "mangalsutra", "anklet", "nose pin", "findings", "clasp", "solder", "alloy", "gold stock", "silver stock"]
DIAMOND_STOCK_KEYWORDS = ["diamond", "dmd", "diamonds", "solitaire", "carat", "ct", "stone", "gemstone", "gemstones", "uncut", "polki", "cz", "precious stone", "loose diamond",
                          "diamond stock", "diamond jewellery", "diamond ring", "diamond necklace", "diamond pendant", "diamond earring", "diamond bangle", "diamond bracelet"]
ORNAMENTS_NAME = "Diamond Ornaments"   # pt.552 — was 'Diamond Stock'; one request mixes gold / studded / silver / platinum, each line says which
PROJECT_KEYWORDS = ["project", "fit-out", "fitout", "fit out", "new store", "store opening", "interior", "joinery", "renovation"]

SEED_CATEGORIES = [
    {"category_id": "it", "name": "IT & Electronics", "icon": "laptop", "color": "#0F6E9E", "default_type": "purchase",
     "keywords": ["laptop", "computer", "desktop", "printer", "toner", "cartridge", "mouse", "keyboard", "monitor", "scanner", "barcode", "pos", "cable", "hdmi", "usb", "router", "wifi", "ups", "cctv", "camera", "phone", "mobile", "tablet", "software", "licence", "license", "hard disk", "ssd", "ram", "charger", "adapter", "sim", "headset", "speaker", "projector", "server"],
     "owner_hint": {"designation": r"\bIT\b|INFORMATION TECH", "department": r"^IT$|INFORMATION TECH"}},
    {"category_id": "stationery", "name": "Stationery & Printing", "icon": "file-text", "color": "#B45309", "default_type": "issue",
     "keywords": ["a4", "a3", "paper", "invoice roll", "thermal roll", "receipt roll", "roll", "pen", "marker", "stapler", "staple", "pin", "clip", "file", "folder", "envelope", "form", "voucher", "voucher book", "visiting card", "business card", "letterhead", "notebook", "notepad", "tape", "sticker", "label", "printing", "print", "xerox", "photocopy", "tag", "stamp", "ink", "calculator", "punch", "register", "diary", "highlighter", "glue", "scissors"]},
    {"category_id": "packaging", "name": "Packaging & Display", "icon": "package", "color": "#7C3AED", "default_type": "purchase",
     "keywords": ["gift box", "box", "pouch", "carry bag", "bag", "jewellery box", "jewelry box", "ring box", "bangle box", "necklace box", "tray", "display", "stand", "bust", "velvet", "tissue paper", "ribbon", "polish cloth", "polishing cloth", "wrapping", "packing", "bubble", "carton", "insert", "cushion"]},
    {"category_id": "uniforms", "name": "Uniforms & Accessories", "icon": "shirt", "color": "#0F766E", "default_type": "issue",
     "keywords": ["uniform", "badge", "name badge", "name tag", "tie", "scarf", "shirt", "blazer", "apron", "id card", "lanyard", "shoes", "coat", "hijab", "abaya", "trouser", "gloves", "cap"],
     "owner_hint": {"role": "hr", "designation": r"HUMAN RESOURCE|\bHR\b"}},
    {"category_id": "marketing", "name": "Marketing & Advertising", "icon": "megaphone", "color": "#C04365", "default_type": "bill",
     "keywords": ["advertisement", "advertising", "advert", "ad bill", "banner", "hoarding", "flex", "standee", "brochure", "flyer", "leaflet", "poster", "campaign", "social media", "instagram", "facebook", "google ads", "radio", "tv", "newspaper", "magazine", "photoshoot", "photo shoot", "video", "influencer", "sponsorship", "event", "exhibition", "promotion", "promo", "gift voucher", "loyalty", "sms campaign", "agency"],
     "owner_hint": {"designation": r"MARKETING", "department": r"MARKETING|BRAND"}},
    {"category_id": "maintenance", "name": "Maintenance & Repairs", "icon": "wrench", "color": "#4B5563", "default_type": "purchase",
     "keywords": ["repair", "maintenance", "ac", "air condition", "a/c", "light", "bulb", "led", "tube light", "lock", "safe", "plumbing", "paint", "painting", "electrician", "carpenter", "glass", "door", "signage", "generator", "fire extinguisher", "alarm", "pest control", "civil work", "tiles", "false ceiling", "shutter"]},
    {"category_id": "cleaning", "name": "Cleaning & Pantry", "icon": "sparkles", "color": "#15803D", "default_type": "purchase",
     "keywords": ["cleaning", "tissue", "detergent", "soap", "sanitizer", "sanitiser", "mop", "broom", "dustbin", "garbage bag", "bin liner", "water", "tea", "coffee", "sugar", "milk", "cups", "paper cup", "pantry", "snacks", "biscuit", "dates", "air freshener", "hand wash", "toilet roll", "wipes", "gloves", "sponge", "brush", "floor cleaner", "glass cleaner"]},
    {"category_id": "furniture", "name": "Projects & Furniture", "icon": "armchair", "color": "#92400E", "default_type": "purchase",
     "keywords": ["chair", "table", "desk", "cabinet", "shelf", "shelving", "counter", "showcase", "sofa", "mirror", "carpet", "curtain", "fixture", "stool", "locker", "rack", "drawer", "partition", "workstation"] + PROJECT_KEYWORDS},
    {"category_id": "services", "name": "Services & Subscriptions", "icon": "briefcase", "color": "#1D4ED8", "default_type": "bill",
     "keywords": ["subscription", "courier", "internet", "telephone", "du", "etisalat", "insurance", "licence renewal", "license renewal", "trade license", "audit", "consultant", "legal", "training", "transport", "delivery", "amc", "maintenance contract", "software subscription", "domain", "hosting", "cloud", "saas", "visa", "typing", "attestation", "translation", "security guard", "valet", "parking", "dewa", "sewa", "addc", "utility", "rent", "membership"]},
    # pt.321 — stock split so the gold buyer and the diamond buyer each get only their own requests
    {"category_id": "gold_stock", "name": "Gold Stock (gold · silver · coins)", "icon": "gem", "color": "#B8860B", "default_type": "purchase",
     "keywords": GOLD_STOCK_KEYWORDS, "owner_hint": {"designation": r"SUPPLY CHAIN|\bSCM\b", "department": r"SUPPLY CHAIN"}},
    {"category_id": "diamond_stock", "name": ORNAMENTS_NAME, "icon": "gem", "color": "#1D4ED8", "default_type": "purchase",
     "keywords": DIAMOND_STOCK_KEYWORDS, "owner_hint": {"designation": r"SUPPLY CHAIN|\bSCM\b", "department": r"SUPPLY CHAIN"}},
    {"category_id": "other", "name": "Other", "icon": "more-horizontal", "color": "#6B7280", "default_type": "purchase", "keywords": []},
]

SEED_ITEMS = {
    "it": [("Wireless mouse", "pcs"), ("Keyboard", "pcs"), ("Barcode scanner", "pcs"), ("Thermal receipt printer", "pcs"), ("Laser printer toner", "pcs"), ("Laptop", "pcs"), ("Desktop computer", "pcs"), ("Monitor 24\"", "pcs"), ("UPS 1 kVA", "pcs"), ("HDMI cable", "pcs"), ("USB cable", "pcs"), ("Wi-Fi router", "pcs"), ("CCTV camera", "pcs"), ("Mobile phone", "pcs"), ("Headset", "pcs"), ("Power adapter / charger", "pcs")],
    "stationery": [("A4 paper ream", "pack"), ("Invoice roll 80mm (thermal)", "roll"), ("Invoice roll 57mm (thermal)", "roll"), ("Ball pen (blue)", "pcs"), ("Permanent marker", "pcs"), ("Stapler", "pcs"), ("Staple pins", "box"), ("Box file", "pcs"), ("Envelopes (A4)", "pack"), ("Visiting cards", "box"), ("Letterhead", "pack"), ("Notebook", "pcs"), ("Cello tape", "roll"), ("Price tags / stickers", "pack"), ("Voucher book", "pcs"), ("Calculator", "pcs"), ("Highlighter", "pcs"), ("Paper clips", "box")],
    "packaging": [("Gift box — small", "pcs"), ("Gift box — medium", "pcs"), ("Gift box — large", "pcs"), ("Ring box", "pcs"), ("Bangle box", "pcs"), ("Necklace box", "pcs"), ("Velvet pouch", "pcs"), ("Carry bag — small", "pcs"), ("Carry bag — large", "pcs"), ("Tissue paper", "pack"), ("Ribbon", "roll"), ("Polishing cloth", "pcs"), ("Display tray", "pcs"), ("Ring display stand", "pcs"), ("Necklace bust", "pcs")],
    "uniforms": [("Uniform set", "set"), ("Name badge", "pcs"), ("Tie", "pcs"), ("Scarf", "pcs"), ("Blazer", "pcs"), ("Shirt", "pcs"), ("ID card", "pcs"), ("Lanyard", "pcs"), ("Apron", "pcs")],
    "marketing": [("Advertisement — newspaper", "pcs"), ("Advertisement — radio", "pcs"), ("Social media campaign", "pcs"), ("Banner / flex", "pcs"), ("Standee", "pcs"), ("Brochure", "pack"), ("Flyer / leaflet", "pack"), ("Poster", "pcs"), ("Photoshoot", "pcs"), ("Video production", "pcs"), ("Hoarding", "pcs"), ("Event sponsorship", "pcs")],
    "maintenance": [("AC service", "pcs"), ("LED bulb", "pcs"), ("Tube light", "pcs"), ("Door lock", "pcs"), ("Safe repair", "pcs"), ("Plumbing repair", "pcs"), ("Painting work", "pcs"), ("Electrical repair", "pcs"), ("Glass replacement", "pcs"), ("Signage repair", "pcs"), ("Fire extinguisher refill", "pcs"), ("Pest control", "pcs")],
    "cleaning": [("Tissue box", "box"), ("Toilet roll", "pack"), ("Hand wash", "litre"), ("Sanitizer", "litre"), ("Floor cleaner", "litre"), ("Glass cleaner", "litre"), ("Garbage bags", "roll"), ("Mop", "pcs"), ("Broom", "pcs"), ("Drinking water 5 gal", "pcs"), ("Tea", "pack"), ("Coffee", "pack"), ("Sugar", "kg"), ("Milk", "litre"), ("Paper cups", "pack"), ("Air freshener", "pcs")],
    "furniture": [("Office chair", "pcs"), ("Visitor chair", "pcs"), ("Desk / table", "pcs"), ("Filing cabinet", "pcs"), ("Shelf / rack", "pcs"), ("Display counter", "pcs"), ("Showcase", "pcs"), ("Mirror", "pcs"), ("Stool", "pcs"), ("Locker", "pcs")],
    "services": [("Courier", "pcs"), ("Internet / telephone bill", "pcs"), ("Software subscription", "pcs"), ("Insurance", "pcs"), ("Trade licence renewal", "pcs"), ("Training", "pcs"), ("Transport / delivery", "pcs"), ("AMC (maintenance contract)", "pcs"), ("Consultant fee", "pcs"), ("Security services", "pcs"), ("Utility bill (DEWA / ADDC)", "pcs")],
    "gold_stock": [("Gold ornaments", "g"), ("Silver ornaments", "g"), ("Gold coins / bars", "g"), ("Findings / clasps", "pcs"), ("Solder / alloy", "g")],
    "diamond_stock": [("Diamond ornaments", "pcs"), ("Platinum ornaments", "g"), ("Loose diamonds", "ct"), ("Gemstones", "ct")],
}

_seeded = {"done": False}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _auto_owner(hint: Optional[dict]) -> list:
    """Exactly-one leadership match by role / designation / department → seeded owner, flagged as auto-detected."""
    if not hint:
        return []
    ors = []
    if hint.get("role"):
        ors.append({"role": hint["role"]})
    if hint.get("designation"):
        ors.append({"designation": {"$regex": hint["designation"], "$options": "i"}, "role": {"$in": ["coo", "director", "hod", "chairman", "md"]}})
    if hint.get("department"):
        ors.append({"department": {"$regex": hint["department"], "$options": "i"}, "role": {"$in": ["coo", "director", "hod"]}})
    rows = await db.users.find({"$or": ors, "is_active": {"$ne": False}, "employment_status": {"$nin": ["RESIGNED", "TERMINATED"]}}, {"_id": 0, "employee_id": 1}).to_list(10)
    return [str(rows[0]["employee_id"])] if len(rows) == 1 else []


async def ensure_seed() -> None:
    """Seed categories (once) and catalogue chips (only while the items master is empty)."""
    if _seeded["done"]:
        return
    if await db[CATEGORIES].count_documents({}) == 0:
        docs = []
        for i, c in enumerate(SEED_CATEGORIES):
            owners = await _auto_owner(c.get("owner_hint"))
            docs.append({"category_id": c["category_id"], "name": c["name"], "icon": c["icon"], "color": c["color"], "default_type": c["default_type"],
                         "keywords": c["keywords"], "owner_ids": owners, "owner_auto": bool(owners), "sort": i, "is_active": True, "seeded": True, "created_at": _now()})
        await db[CATEGORIES].insert_many(docs)
    if await db.proc_items.count_documents({}) == 0:
        docs, n = [], 0
        for cat, items in SEED_ITEMS.items():
            for name, unit in items:
                n += 1
                docs.append({"item_id": str(uuid.uuid4()), "code": f"CAT-{n:03d}", "name": name, "name_lc": name.lower(), "category": cat, "unit": unit,
                             "default_price": 0, "reorder_level": 0, "is_active": True, "seeded": True, "created_at": _now(), "created_by": {"employee_id": "system", "name": "Nishka One"}})
        if docs:
            await db.proc_items.insert_many(docs)
    await _pt583_gold_ornaments()
    _seeded["done"] = True


async def _pt583_gold_ornaments() -> None:
    """pt.583 — owner: 'Gold Stock (ORNAMENTS)' is back on as Gold Ornaments — Vibin approves, Dinesh issues, PO checked like Diamond Ornaments. Once."""
    from pymongo.errors import DuplicateKeyError
    try:
        await db.proc_flags.insert_one({"_id": "pt583_gold_ornaments", "at": _now()})
    except DuplicateKeyError:
        return
    g = await db[CATEGORIES].find_one({"category_id": "gold_stock"}, {"_id": 0})
    if not g:
        return
    d = await db[CATEGORIES].find_one({"category_id": "diamond_stock"}, {"_id": 0}) or {}
    upd = {"name": "Gold Ornaments", "is_active": True, "updated_at": _now(), "updated_by": "pt.583"}
    if not g.get("owner_ids"):
        upd["owner_ids"] = d.get("owner_ids") or ["006"]
    for k in ("po_checked_by_id", "po_approved_by_id"):
        if not g.get(k) and d.get(k):
            upd[k] = d[k]
    await db[CATEGORIES].update_one({"category_id": "gold_stock"}, {"$set": upd})
    await db[CATEGORIES].update_one({"category_id": "jewellery", "name": {"$regex": "Gold Stock"}}, {"$set": {"name": "Jewellery & Stock (old — use Gold Ornaments / Diamond Ornaments)"}})
    from routes.procurement import _audit
    await _audit({"employee_id": "system", "name": "Nishka One"}, "category_updated", "category", "gold_stock", "",
                 f"renamed '{g.get('name')}' → 'Gold Ornaments' and switched on (Vibin approves, Dinesh issues, PO checked like Diamond Ornaments)", "")


async def list_categories(include_inactive: bool = False) -> list:
    await ensure_seed()
    q = {} if include_inactive else {"is_active": {"$ne": False}}
    rows = await db[CATEGORIES].find(q, {"_id": 0}).sort("sort", 1).to_list(100)
    ids = sorted({o for r in rows for o in (r.get("owner_ids") or []) + (r.get("validator_ids") or []) + (r.get("po_issuer_ids") or [])})
    people = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1})} if ids else {}
    for r in rows:
        r["owners"] = [people.get(o, {"employee_id": o, "name": o}) for o in (r.get("owner_ids") or [])]
        r["validators"] = [people.get(o, {"employee_id": o, "name": o}) for o in (r.get("validator_ids") or [])]
        # pt.320 — who raises the PO for this category (empty → the Procurement team in Settings)
        r["po_issuers"] = [people.get(o, {"employee_id": o, "name": o}) for o in (r.get("po_issuer_ids") or [])]
    return rows


async def get_category(category_id: str) -> Optional[dict]:
    await ensure_seed()
    return await db[CATEGORIES].find_one({"category_id": (category_id or "").strip().lower()}, {"_id": 0})


def suggest_category(text: str, categories: list) -> Optional[str]:
    """Longest keyword hit wins (so 'invoice roll' beats 'roll', 'gift box' beats 'box'); plurals ('rolls', 'boxes') match too."""
    t = f" {re.sub(r'[^a-z0-9]+', ' ', (text or '').lower())} "
    best, best_len = None, 0
    for c in categories:
        for k in c.get("keywords") or []:
            kk = re.sub(r"[^a-z0-9]+", " ", k.lower()).strip()
            if kk and re.search(rf"(?<![a-z0-9]){re.escape(kk)}(?:e?s)?(?![a-z0-9])", t) and len(kk) > best_len:
                best, best_len = c["category_id"], len(kk)
    return best


# ─────────────────────────────── routes: categories ───────────────────────────────
class CategoryIn(BaseModel):
    name: str
    keywords: Optional[List[str]] = None
    owner_ids: Optional[List[str]] = None
    validator_ids: Optional[List[str]] = None  # pt.313 — technical validation before the Category Head (e.g. IT assistant)
    po_issuer_ids: Optional[List[str]] = None  # pt.320 — who raises the PO for this category (empty → Procurement team)
    po_checked_by_id: Optional[str] = None  # pt.342 — fixed "Checked and Verified by" on the PO PDF ("" → from the approval chain)
    po_approved_by_id: Optional[str] = None  # pt.342 — fixed "Approved by" on the PO PDF
    po_four_signers: Optional[bool] = None    # pt.519 — 4 boxes: Prepared · Line Manager · Director · Owner (SuperAdmin / 007 only)
    po_line_manager_id: Optional[str] = None  # "" → the creator's manager
    po_director_id: Optional[str] = None      # "" → the creator's director
    po_owner_id: Optional[str] = None         # "" → 007
    default_type: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    is_active: Optional[bool] = None
    sort: Optional[int] = None


async def _ctx(request: Request):
    from routes.procurement import _ctx as pctx
    return await pctx(request)


@router.get("/categories")
async def categories(request: Request, include_inactive: bool = False):
    actor, settings, caps = await _ctx(request)
    return {"categories": await list_categories(include_inactive and (caps["admin"] or caps["procurement"])), "can_manage": bool(caps["admin"] or caps["procurement"])}


@router.get("/categories/suggest")
async def categories_suggest(request: Request, q: str = Query("")):
    await _ctx(request)
    cats = await list_categories()
    cid = suggest_category(q, cats)
    return {"category_id": cid, "category": next((c for c in cats if c["category_id"] == cid), None)}


@router.post("/categories")
async def create_category(body: CategoryIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["admin"] or caps["procurement"]):
        raise HTTPException(status_code=403, detail="Only procurement or admin can add categories")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Category name is required")
    cid = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or str(uuid.uuid4())[:8]
    if await db[CATEGORIES].find_one({"category_id": cid}):
        raise HTTPException(status_code=409, detail=f"Category '{name}' already exists")
    n = await db[CATEGORIES].count_documents({})
    doc = {"category_id": cid, "name": name, "icon": body.icon or "tag", "color": body.color or "#6B7280", "default_type": body.default_type or "purchase",
           "keywords": [k.strip().lower() for k in (body.keywords or []) if k.strip()], "owner_ids": [str(x) for x in (body.owner_ids or [])], "validator_ids": [str(x) for x in (body.validator_ids or [])], "po_issuer_ids": [str(x) for x in (body.po_issuer_ids or [])], "owner_auto": False,
           "po_checked_by_id": str(body.po_checked_by_id or ""), "po_approved_by_id": str(body.po_approved_by_id or ""),
           "sort": body.sort if body.sort is not None else n, "is_active": True, "seeded": False, "created_at": _now(), "created_by": actor.get("employee_id")}
    await db[CATEGORIES].insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/categories/{category_id}")
async def update_category(category_id: str, body: CategoryIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["admin"] or caps["procurement"]):
        raise HTTPException(status_code=403, detail="Only procurement or admin can edit categories")
    existing = await db[CATEGORIES].find_one({"category_id": category_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Category not found")
    from routes.procurement import FOUR_SIGN_FIELDS, four_signers_on
    four = {}
    if body.po_four_signers is not None and bool(body.po_four_signers) != four_signers_on(existing):
        four["po_four_signers"] = bool(body.po_four_signers)
    for k in FOUR_SIGN_FIELDS:
        v = getattr(body, k)
        if v is not None and str(v or "") != str(existing.get(k) or ""):
            four[k] = str(v or "")
    if four and not (str(actor.get("employee_id")) == "007" or str(actor.get("role") or "").lower() == "superadmin"):
        raise HTTPException(status_code=403, detail="Only SuperAdmin or 007 can change the 4-signature PO setting")
    upd = {"name": body.name.strip(), "updated_at": _now(), "updated_by": actor.get("employee_id"), **four}
    if body.keywords is not None:
        upd["keywords"] = [k.strip().lower() for k in body.keywords if k.strip()]
    if body.owner_ids is not None:
        upd["owner_ids"] = [str(x) for x in body.owner_ids]
    if body.validator_ids is not None:
        upd["validator_ids"] = [str(x) for x in body.validator_ids]
        upd["owner_auto"] = False
    if body.po_issuer_ids is not None:
        upd["po_issuer_ids"] = [str(x) for x in body.po_issuer_ids]
    for k in ("po_checked_by_id", "po_approved_by_id"):
        if getattr(body, k) is not None:
            upd[k] = str(getattr(body, k) or "")
    for k in ("default_type", "icon", "color", "is_active", "sort"):
        v = getattr(body, k)
        if v is not None:
            upd[k] = v
    await db[CATEGORIES].update_one({"category_id": category_id}, {"$set": upd})
    return await db[CATEGORIES].find_one({"category_id": category_id}, {"_id": 0})


@router.get("/categories/{category_id}/usual-suppliers")
async def usual_suppliers(category_id: str, request: Request, limit: int = 5):
    """pt.322 — suppliers most often used on purchase orders for this category (reorder shortcut)."""
    await _ctx(request)
    pr_ids = [p["pr_id"] async for p in db.proc_requisitions.find({"category_id": category_id}, {"_id": 0, "pr_id": 1})]
    if not pr_ids:
        return {"category_id": category_id, "suppliers": []}
    rows = await db.proc_purchase_orders.aggregate([
        {"$match": {"pr_id": {"$in": pr_ids}, "status": {"$nin": ["draft", "cancelled"]}, "supplier.name": {"$nin": [None, ""]}}},
        {"$group": {"_id": {"id": {"$ifNull": ["$supplier.supplier_id", ""]}, "name": "$supplier.name"}, "n": {"$sum": 1}, "value": {"$sum": {"$ifNull": ["$total", 0]}}, "last_at": {"$max": "$created_at"}}},
        {"$sort": {"n": -1, "last_at": -1}}, {"$limit": max(1, min(int(limit or 5), 10))},
    ]).to_list(10)
    return {"category_id": category_id, "suppliers": [{"supplier_id": r["_id"]["id"] or None, "name": r["_id"]["name"], "orders": r["n"], "value": round(r.get("value") or 0, 2), "last_at": r.get("last_at")} for r in rows]}


@router.get("/catalogue")
async def catalogue(request: Request, category_id: Optional[str] = None):
    """Catalogue chips grouped by category (active items only)."""
    await _ctx(request)
    await ensure_seed()
    q = {"is_active": {"$ne": False}}
    if category_id:
        q["category"] = category_id
    rows = await db.proc_items.find(q, {"_id": 0, "item_id": 1, "code": 1, "name": 1, "category": 1, "unit": 1, "default_price": 1}).sort([("category", 1), ("name", 1)]).to_list(2000)
    grouped: dict = {}
    for r in rows:
        grouped.setdefault(r.get("category") or "other", []).append(r)
    return {"items": rows, "by_category": grouped}


# ─────────────────────────────── routes: attachments ───────────────────────────────
def _ext(name: str) -> str:
    return (name.rsplit(".", 1)[-1].lower() if "." in name else "")


async def precheck(file: UploadFile) -> None:
    """pt.378 — validate type / size / emptiness BEFORE side effects (quick quote + supplier creation), without storing; rewinds the stream."""
    ext = _ext(file.filename or "")
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"'{ext or 'no extension'}' files are not allowed — upload a PDF or a photo (jpg, png, webp, heic)")
    data = await file.read()
    await file.seek(0)
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {MAX_FILE_MB} MB")
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")


async def _store(file: UploadFile, actor: dict, pr_id: Optional[str]) -> dict:
    ext = _ext(file.filename or "")
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"'{ext or 'no extension'}' files are not allowed — upload a PDF or a photo (jpg, png, webp, heic)")
    data = await file.read()
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {MAX_FILE_MB} MB")
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    ctype = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "application/octet-stream"
    return await store_bytes(data, (file.filename or f"file.{ext}"), ctype, actor, pr_id, ext=ext)


async def store_bytes(data: bytes, name: str, ctype: str, actor: dict, pr_id: Optional[str], ext: str = "", kind: str = "") -> dict:
    """pt.436 — store generated bytes (stamped delivery proof, signature PNG) as a procurement file."""
    ext = ext or _ext(name) or "bin"
    file_id = str(uuid.uuid4())
    path = f"{object_storage.APP_NAME}/procurement/{pr_id or 'unattached'}/{file_id}.{ext}"
    stored = await run_in_threadpool(object_storage.put_object, path, data, ctype)
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable right now — save the request without the file and attach it later")
    doc = {"file_id": file_id, "name": name[:140], "size": len(data), "content_type": ctype, "storage_path": stored.get("path") or path,
           "pr_id": pr_id, "uploaded_by": {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or actor.get("display_name") or ""},
           "at": _now(), "deleted": False}
    if kind:
        doc["kind"] = kind
    await db[FILES].insert_one(doc)
    doc.pop("_id", None)
    return doc


def public_file(doc: dict) -> dict:
    return {k: doc.get(k) for k in ("file_id", "name", "size", "content_type", "uploaded_by", "at")}


@router.post("/attachments")
async def upload_unattached(request: Request, file: UploadFile = File(...)):
    """Upload BEFORE the requisition exists (New requisition form); pass the file_id in `attachment_ids` on create."""
    actor, settings, caps = await _ctx(request)
    return public_file(await _store(file, actor, None))


ATTACHMENT_KINDS = ("other", "quote", "po", "vendor_confirmation", "delivery_note", "invoice", "payment_proof")


@router.post("/requisitions/{pr_id}/attachments")
async def upload_to_requisition(pr_id: str, request: Request, file: UploadFile = File(...), kind: str = "other"):
    from routes.procurement import _get_pr, _hist, _audit, PR_STAGES, POST_APPROVAL, _can_source
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    owner = pr["requested_by"]["employee_id"] == str(actor.get("employee_id"))
    if not (owner or caps["procurement"] or caps["admin"] or caps["finance"] or _can_source(pr, caps, actor)):
        raise HTTPException(status_code=403, detail="Only the requester, procurement, the Category Head or finance can attach files")
    if pr["status"] not in ("draft", *PR_STAGES, *POST_APPROVAL):
        raise HTTPException(status_code=400, detail="This requisition is closed — files can no longer be attached")
    kind = kind if kind in ATTACHMENT_KINDS else "other"
    doc = await _store(file, actor, pr_id)
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$push": {"attachments": {**public_file(doc), "kind": kind}, "history": _hist(actor, "attachment_added", f"{doc['name']}" + (f" ({kind.replace('_', ' ')})" if kind != "other" else ""))}, "$set": {"updated_at": _now()}})
    await _audit(actor, "attachment_added", "requisition", pr_id, pr["number"], doc["name"], pr["branch"])
    return public_file(doc)


@router.delete("/requisitions/{pr_id}/attachments/{file_id}")
async def remove_attachment(pr_id: str, file_id: str, request: Request):
    from routes.procurement import _get_pr, _hist, PR_STAGES
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    owner = pr["requested_by"]["employee_id"] == str(actor.get("employee_id"))
    if not (owner or caps["procurement"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the requester or procurement can remove attachments")
    if pr["status"] not in ("draft", *PR_STAGES):
        raise HTTPException(status_code=400, detail="Attachments can only be removed while the requisition is open")
    att = next((a for a in pr.get("attachments") or [] if a.get("file_id") == file_id), None)
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$pull": {"attachments": {"file_id": file_id}}, "$push": {"history": _hist(actor, "attachment_removed", att.get("name", ""))}})
    await db[FILES].update_one({"file_id": file_id}, {"$set": {"deleted": True, "deleted_at": _now()}})
    return {"ok": True}


@router.get("/files/{file_id}")
async def download_file(file_id: str, request: Request, download: int = 0):
    """Streams an attachment. Session header or a short-lived `?_tk=` download token (browser open)."""
    from routes.procurement import _get_pr
    actor, settings, caps = await _ctx(request)
    doc = await db[FILES].find_one({"file_id": file_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="File not found")
    if doc.get("pr_id"):
        await _get_pr(doc["pr_id"], actor, caps)  # same visibility rule as the requisition
    elif doc["uploaded_by"]["employee_id"] != str(actor.get("employee_id")) and not (caps["admin"] or caps["procurement"] or caps["finance"]) \
            and not await db.proc_suppliers.find_one({"documents.file_id": file_id}, {"_id": 1}):   # pt.560 — supplier-card documents open like the card
        raise HTTPException(status_code=403, detail="This file belongs to another user")
    res = await run_in_threadpool(object_storage.get_object, doc["storage_path"])
    if not res:
        raise HTTPException(status_code=404, detail="File is not available in storage")
    content, ctype = res
    disp = "attachment" if download else "inline"
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", doc["name"])
    return Response(content=content, media_type=doc.get("content_type") or ctype, headers={"Content-Disposition": f'{disp}; filename="{safe}"', "Cache-Control": "private, max-age=300"})


async def claim_attachments(file_ids: list, pr_id: str, actor: dict) -> list:
    """Move 'unattached' uploads (from the form) onto a freshly created requisition."""
    ids = [str(x) for x in (file_ids or []) if str(x)]
    if not ids:
        return []
    docs = await db[FILES].find({"file_id": {"$in": ids}, "deleted": {"$ne": True}, "pr_id": None, "uploaded_by.employee_id": str(actor.get("employee_id"))}, {"_id": 0}).to_list(50)
    if docs:
        await db[FILES].update_many({"file_id": {"$in": [d["file_id"] for d in docs]}}, {"$set": {"pr_id": pr_id}})
    return [public_file(d) for d in docs]
