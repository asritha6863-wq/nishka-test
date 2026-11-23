import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    for n in ("PO-2026-0018", "PO-2026-0004", "PO-2026-0013"):
        po = await db.proc_purchase_orders.find_one({"number": n}, {"_id": 0, "po_id": 1, "pr_id": 1, "pr_number": 1})
        print(n, po)
    u = await db.proc_settings.find_one({}, {"_id": 0, "quote_scanner_ids": 1})
    print(u)
asyncio.run(main())
