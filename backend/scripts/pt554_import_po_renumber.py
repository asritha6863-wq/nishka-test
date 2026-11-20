"""pt.554 one-off (owner request, idempotent): the import POs move to the new series — Uday Jewellery PO-2026-0005 → PO-IMP-2026-0001,
Vaishnavi Gems (draft) PO-2026-0006 → PO-IMP-2026-0002; requisition, supplier link tokens and delivery log follow. The PO-IMP-2026 counter
is set to 2 so the next import PO gets 0003. The old local numbers are NOT reused (audit / notification logs keep them as history).
Run: cd /app/backend && python3 scripts/pt554_import_po_renumber.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as P  # noqa: E402

PAIRS = (("PO-2026-0005", "PO-IMP-2026-0001"), ("PO-2026-0006", "PO-IMP-2026-0002"))
ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.554)"}


async def renumber(OLD: str, NEW: str):
    po = await db.proc_purchase_orders.find_one({"number": {"$in": [OLD, NEW]}}, {"_id": 0, "po_id": 1, "pr_id": 1, "number": 1, "branch": 1})
    if not po:
        print("PO not found")
        return
    if po["number"] == OLD:
        if await db.proc_purchase_orders.count_documents({"number": NEW}):
            print(f"{NEW} already used by another PO — stopping")
            return
        note = f"Renumbered {OLD} → {NEW} (new import PO series)"
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"number": NEW, "renumbered_from": OLD, "updated_at": P._now()}, "$push": {"history": P._hist(ACTOR, "renumbered", note)}})
        await db.proc_requisitions.update_one({"pr_id": po["pr_id"], "po_number": OLD}, {"$set": {"po_number": NEW}, "$push": {"history": P._hist(ACTOR, "po_renumbered", note)}})
        await db.proc_po_ack_tokens.update_many({"po_id": po["po_id"]}, {"$set": {"number": NEW}})
        await db.proc_delivery_log.update_many({"number": OLD}, {"$set": {"number": NEW}})
        await P._audit(ACTOR, "po_renumbered", "purchase_order", po["po_id"], NEW, note, po.get("branch", ""))
        print(note)
    else:
        print(f"already {NEW}")


async def main():
    for old, new in PAIRS:
        await renumber(old, new)
    year_key = "PO-IMP-2026"
    c = await db.proc_counters.find_one({"key": year_key}, {"_id": 0})
    if not c or int(c.get("seq") or 0) < len(PAIRS):
        await db.proc_counters.update_one({"key": year_key}, {"$set": {"seq": len(PAIRS)}}, upsert=True)
    print("counter", await db.proc_counters.find_one({"key": year_key}, {"_id": 0}))


asyncio.run(main())
