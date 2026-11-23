import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    async for u in db.users.find({"employee_id": {"$in": ["9001", "9011", "9013", "9002"]}}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "portal_access": 1}):
        print(u)
asyncio.run(main())
