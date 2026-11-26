import asyncio, os
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
async def main():
    po = await db.proc_purchase_orders.find_one({"number": "PO-2026-0025"}, {"_id":0,"po_id":1,"pr_id":1,"created_by":1,"requested_by":1,"supplier_ack":1,"supplier_ack_history":1,"status":1})
    print(po)
    if po:
        async for l in db.proc_notify_log.find({"po_id": po["po_id"]}, {"_id":0,"kind":1,"at":1,"recipients":1}).sort("at",1):
            print(l["kind"], l["at"], [(r["employee_id"], r["name"], r["whatsapp"], r["email"]) for r in l["recipients"]])
    print(await db.list_collection_names(filter={"name": {"$regex": "notif"}}))
asyncio.run(main())
