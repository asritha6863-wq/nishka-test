import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db


async def main():
    async for p in db.proc_purchase_orders.find({}, {"_id": 0, "history": 0}).sort("number", 1):
        pr = await db.proc_requisitions.find_one({"pr_id": p.get("pr_id")}, {"_id": 0, "number": 1, "est_total": 1, "approved_est_total": 1, "est_vat": 1, "vat_model": 1, "source": 1, "quote_scan_id": 1, "request_type": 1, "status": 1})
        s = await db.proc_quote_scans.find_one({"scan_id": (pr or {}).get("quote_scan_id")}, {"_id": 0, "subtotal": 1, "vat_amount": 1, "total": 1}) if pr and pr.get("quote_scan_id") else None
        print(p["number"], p.get("status"), p.get("currency"), (p.get("supplier") or {}).get("name", "")[:28], "| PO sub", p.get("subtotal"), "vat", p.get("vat_amount"), "tot", p.get("total"),
              "| PR", (pr or {}).get("number"), (pr or {}).get("request_type"), "est", (pr or {}).get("est_total"), "appr", (pr or {}).get("approved_est_total"),
              "| scan", (s or {}).get("subtotal"), (s or {}).get("vat_amount"), (s or {}).get("total"))
    print("--- requests by vat_model")
    async for pr in db.proc_requisitions.find({"vat_model": 2}, {"_id": 0, "number": 1, "status": 1, "request_type": 1, "currency": 1, "est_subtotal": 1, "est_vat": 1, "est_total": 1, "approved_est_total": 1, "est_total_fc": 1}).sort("number", 1):
        print(pr)
asyncio.run(main())
