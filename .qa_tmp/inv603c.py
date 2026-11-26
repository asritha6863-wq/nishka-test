import asyncio, os, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
from routes import procurement_alerts as alerts
from routes.procurement_po_docs import ack_people
from routes.procurement import get_settings
from motor.motor_asyncio import AsyncIOMotorClient
db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
async def main():
    s = await get_settings()
    print("po_ack_notify_ids", s.get("po_ack_notify_ids"), "procurement_ids", s.get("procurement_ids"))
    async for po in db.proc_purchase_orders.find({"number": {"$regex": "^PO-2026"}}, {"_id":0,"history":0}).sort("number",-1).limit(4):
        ppl = await ack_people(po, s)
        print(po["number"], [(p["employee_id"], (p.get("mobile") or "")[-4:]) for p in ppl])
asyncio.run(main())
