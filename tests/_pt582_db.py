# pt.582 — tiny DB helper for the QA PO only: `issue:<po_id>` sets status issued (QA-TEST-582 supplier POs only)
import asyncio, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from datetime import datetime, timezone
from database import db


async def main(cmd):
    op, po_id = cmd.split(":", 1)
    if op == "issue":
        r = await db.proc_purchase_orders.update_one({"po_id": po_id, "supplier.name": {"$regex": "^QA-TEST-582"}},
                                                     {"$set": {"status": "issued", "issued_at": datetime.now(timezone.utc).isoformat()}})
        print("ok" if r.matched_count == 1 else "no match")

asyncio.run(main(sys.argv[1]))
