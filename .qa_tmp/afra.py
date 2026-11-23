import asyncio, sys, json
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    async for s in db.proc_quote_scans.find({"supplier.name": {"$regex": "afra", "$options": "i"}}, {"_id": 0, "scan_id":1,"status":1,"lines":1,"subtotal":1,"vat_amount":1,"total":1,"prices_include_vat":1,"pr_number":1,"po_number":1,"created_at":1}):
        print(json.dumps(s, default=str)[:1500])
    async for p in db.proc_requisitions.find({"$or":[{"justification":{"$regex":"afra","$options":"i"}},{"selected_supplier_name":{"$regex":"afra","$options":"i"}}]}, {"_id":0,"number":1,"status":1,"est_total":1,"approved_est_total":1,"currency":1,"vat_applies":1,"lines.est_unit_price":1,"lines.qty":1,"po_number":1}):
        print("PR", json.dumps(p, default=str)[:800])
    async for po in db.proc_purchase_orders.find({"supplier_name":{"$regex":"afra","$options":"i"}}, {"_id":0,"number":1,"status":1,"subtotal":1,"vat_pct":1,"vat_amount":1,"total":1,"lines":1}):
        print("PO", json.dumps(po, default=str)[:1200])
asyncio.run(main())
