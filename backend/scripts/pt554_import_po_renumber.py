"""pt.554 one-off (owner request, idempotent): Uday Jewellery's import PO PO-2026-0005 becomes PO-IMP-2026-0001 (the first number of the new
import series); its requisition, supplier link token and delivery log follow. The PO-IMP-2026 counter is set to 1 so the next import PO
(Vaishnavi Gems) gets PO-IMP-2026-0002. Audit / notification logs keep the old number as history.
Run: cd /app/backend && python3 scripts/pt554_import_po_renumber.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as P  # noqa: E402

OLD, NEW = "PO-2026-0005", "PO-IMP-2026-0001"
ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.554)"}


async def main():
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
    year_key = "PO-IMP-2026"
    c = await db.proc_counters.find_one({"key": year_key}, {"_id": 0})
    if not c or int(c.get("seq") or 0) < 1:
        await db.proc_counters.update_one({"key": year_key}, {"$set": {"seq": 1}}, upsert=True)
    print("counter", await db.proc_counters.find_one({"key": year_key}, {"_id": 0}))


asyncio.run(main())
