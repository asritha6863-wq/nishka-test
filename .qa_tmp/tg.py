import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    print(await db.walk_in_targets.distinct("branch"))
    print(await db.walk_in_logger_assignments.distinct("branch"))
    print(await db.walk_ins.distinct("branch"))
    print(await db.walk_in_live_entries.distinct("branch"))
asyncio.run(main())
