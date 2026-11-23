import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    async for u in db.users.find({"branch_id": {"$regex": "quoz", "$options": "i"}, "is_active": {"$ne": False}}, {"_id":0,"employee_id":1,"branch_id":1,"role":1}): print(u)
asyncio.run(main())
