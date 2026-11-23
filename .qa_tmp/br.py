import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1, "metadata.branch_id": 1, "metadata.address": 1, "metadata.phone": 1, "metadata.email": 1, "metadata.docs.trade_licence.number": 1, "metadata.code": 1}):
        md = m.get("metadata") or {}
        print(repr(m["value"]), md.get("branch_id"), "| addr:", (md.get("address") or "")[:50], "| ph:", md.get("phone"), "| em:", md.get("email"), "| TL:", ((md.get("docs") or {}).get("trade_licence") or {}).get("number"))
    print("--- db.branches")
    async for b in db.branches.find({}, {"_id": 0, "branch_id": 1, "name": 1, "address": 1, "phone": 1, "trn": 1}).limit(30):
        print(b)
    s = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "company_address": 1, "company_phone": 1, "company_trn": 1, "company_trade_licence": 1, "ho_branch": 1, "company_email": 1})
    print(s)
    from collections import Counter
    print(Counter(p.get("branch") for p in await db.proc_purchase_orders.find({}, {"_id": 0, "branch": 1}).to_list(500)))
asyncio.run(main())
