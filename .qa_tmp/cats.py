import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    async for c in db.proc_categories.find({}, {"_id": 0, "category_id": 1, "name": 1, "owner_ids": 1, "po_issuer_ids": 1, "validator_ids": 1, "is_active": 1, "default_type": 1}):
        print(c)
    s = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "pay_approver_ids": 1, "payer_ids": 1, "procurement_ids": 1, "settings_editor_ids": 1})
    print(s)
asyncio.run(main())
