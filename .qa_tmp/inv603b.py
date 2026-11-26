import asyncio, os, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
from routes import procurement_alerts as alerts
from motor.motor_asyncio import AsyncIOMotorClient
db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
async def main():
    people = await alerts._contacts({})
    by = {}
    for p in people:
        if p.get("mobile"): by.setdefault(p["mobile"], []).append((p["employee_id"], p["name"], p.get("role")))
    d = {k[-4:]: v for k, v in by.items() if len(v) > 1}
    print("active users", len(people), "shared mobiles", len(d))
    for k, v in list(d.items())[:15]: print(k, v)
    print(await db.proc_purchase_orders.count_documents({}), "POs")
    async for po in db.proc_purchase_orders.find({"supplier_ack_history.1": {"$exists": True}}, {"_id":0,"number":1,"supplier_ack_history.at":1,"supplier_ack_history.status":1,"supplier_ack_history.source":1}).limit(10):
        print(po["number"], [(a.get("at","")[:19], a.get("status"), a.get("source")) for a in po["supplier_ack_history"]])
    n = 0
    async for l in db.proc_notify_log.find({"kind": "supplier_ack"}, {"_id":0,"po_number":1,"at":1}).sort("at",-1).limit(30):
        print(l.get("po_number"), l["at"][:19])
asyncio.run(main())
