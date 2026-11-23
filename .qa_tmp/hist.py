import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    for n in ("PO-2026-0018", "PO-2026-0004"):
        po = await db.proc_purchase_orders.find_one({"number": n}, {"_id": 0})
        print(n, po.get("quote_id"), [h["note"][:90] for h in po["history"] if h["action"] == "vat_corrected"], [(l["description"][:20], l.get("list_price"), l.get("discount"), l["unit_price"], l["total"]) for l in po["lines"]])
        q = await db.proc_quotations.find_one({"quote_id": po.get("quote_id")}, {"_id": 0, "subtotal": 1, "vat_amount": 1, "total": 1, "discount_total": 1})
        print("  quote", q)
        pr = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0, "vat_applies": 1, "lines.list_price": 1, "lines.discount": 1, "lines.est_total": 1})
        print("  pr", pr)
asyncio.run(main())
