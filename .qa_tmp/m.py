import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    async for m in db.masters.find({"master_type":"branch","value":{"$regex":"quoz","$options":"i"}},{"_id":0,"value":1,"metadata.aliases":1,"metadata.is_active":1}): print(m)
    print(await db.branches.find({"name":{"$regex":"quoz","$options":"i"}},{"_id":0,"name":1,"aliases":1}).to_list(5))
asyncio.run(main())
