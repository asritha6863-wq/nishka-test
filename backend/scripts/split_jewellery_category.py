"""pt.321 — split the 'Jewellery & Stock (Gold / Diamond)' procurement category into Gold Stock (PO: Dinesh 058) and
Diamond Stock (PO: Jeby 114). Idempotent; the old category is hidden (not deleted) so historical requests keep their label.
Run: python scripts/split_jewellery_category.py"""
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
from routes.procurement_catalog import GOLD_STOCK_KEYWORDS, DIAMOND_STOCK_KEYWORDS  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
now = datetime.now(timezone.utc).isoformat()
old = db.proc_categories.find_one({"category_id": "jewellery"}, {"_id": 0}) or {}
owners = old.get("owner_ids") or ["006"]
NEW = [
    {"category_id": "gold_stock", "name": "Gold Stock (gold · silver · coins)", "icon": "gem", "color": "#B8860B", "keywords": GOLD_STOCK_KEYWORDS, "po_issuer_ids": ["058"], "sort": 9,
     "items": ["Gold jewellery stock", "Silver jewellery stock", "Gold coins / bars", "Findings / clasps", "Solder / alloy"]},
    {"category_id": "diamond_stock", "name": "Diamond Stock (diamond · gemstones · uncut)", "icon": "gem", "color": "#1D4ED8", "keywords": DIAMOND_STOCK_KEYWORDS, "po_issuer_ids": ["114"], "sort": 10,
     "items": ["Diamond jewellery stock", "Loose diamonds", "Gemstones"]},
]
for c in NEW:
    items = c.pop("items")
    db.proc_categories.update_one({"category_id": c["category_id"]},
                                  {"$setOnInsert": {**c, "default_type": "purchase", "owner_ids": owners, "owner_auto": bool(old.get("owner_auto")), "validator_ids": [],
                                                    "is_active": True, "seeded": True, "created_at": now, "created_by": "pt.321 split"}}, upsert=True)
    r = db.proc_items.update_many({"category": "jewellery", "name": {"$in": items}}, {"$set": {"category": c["category_id"], "updated_at": now}})
    print(c["category_id"], "ready · items moved:", r.modified_count)
db.proc_categories.update_one({"category_id": "other"}, {"$set": {"sort": 11}})
if old:
    db.proc_categories.update_one({"category_id": "jewellery"}, {"$set": {"is_active": False, "po_issuer_ids": [], "updated_at": now, "updated_by": "pt.321 split",
                                                                          "name": "Jewellery & Stock (old — use Gold Stock / Diamond Stock)"}})
    print("old 'jewellery' hidden · open PRs still on it:", db.proc_requisitions.count_documents({"category_id": "jewellery", "status": {"$nin": ["closed", "rejected", "cancelled"]}}))
print("stray items still on jewellery:", db.proc_items.count_documents({"category": "jewellery"}))
