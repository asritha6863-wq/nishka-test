import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
async def main():
    async for u in db.users.find({"employee_id": {"$in": ["007", "019", "110", "133", "165", "superadmin", "187", "003", "042"]}}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "portal_access": 1}):
        pa = u.get("portal_access") or []
        print(u["employee_id"], u.get("role"), u.get("is_admin"), "procurement" in pa, "travel" in pa, len(pa))
    ALLOWED = ['hr', 'coo', 'chairman', 'superadmin', 'it', 'md', 'director']
    n_portal = n_proc = 0
    async for u in db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "portal_access": 1}):
        pa = u.get("portal_access") or []
        can = u.get("is_admin") is True or u.get("role") in ALLOWED or bool(pa)
        sees = u.get("is_admin") is True or ("procurement" in pa if pa else (u.get("role") in ALLOWED and u.get("role") != "director"))
        n_portal += can; n_proc += sees
    print("portal users", n_portal, "who see Procurement in portal", n_proc)
asyncio.run(main())
