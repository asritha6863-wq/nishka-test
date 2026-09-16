import os, sys, asyncio
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
from motor.motor_asyncio import AsyncIOMotorClient


async def main():
    db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
    rows = await db.module_registry.find({}, {'_id': 0, 'key': 1, 'label': 1, 'category': 1, 'route': 1}).to_list(200)
    print('persisted discovered:', len(rows))
    for r in rows:
        print('  ', r)
    from helpers.module_registry import scan_portal_modules, scan_frontend_modules
    pm = scan_portal_modules()
    other = [m for m in pm if m['category'] == 'Other']
    print('portal nav modules:', len(pm), 'Other:', len(other))
    print([m['key'] for m in other])
    print('fresh frontend scan:', [(m['key'], m['route']) for m in scan_frontend_modules()])

asyncio.run(main())
