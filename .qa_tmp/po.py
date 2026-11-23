import asyncio, sys, json
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    for n in ("PO-2026-0018","PO-2026-0019"):
        po = await db.proc_purchase_orders.find_one({"number": n}, {"_id":0})
        if po: print(n, {k: po.get(k) for k in ("status","supplier","subtotal","vat_pct","vat_amount","total","total_aed","currency")}, [(l.get("unit_price"), l.get("qty"), l.get("total")) for l in po.get("lines",[])])
        print(sorted(po.keys()) if po else None)
    q = await db.proc_quotations.find_one({"quote_ref": {"$regex": "AFRA", "$options": "i"}}, {"_id":0})
    print("Q", {k: q.get(k) for k in ("subtotal","vat_amount","total","lines")} if q else None, sorted(q.keys()) if q else None)
asyncio.run(main())
