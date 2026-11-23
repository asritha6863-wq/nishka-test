import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    po = await db.proc_purchase_orders.find_one({"number": "PO-2026-0004"}, {"_id": 0})
    print("version", po.get("version"), "supplier_copy", {k: v for k, v in (po.get("supplier_copy") or {}).items() if k != "history"})
    for h in po["history"]: print(h["at"][:16], h["action"], str(h.get("note"))[:100])
asyncio.run(main())
