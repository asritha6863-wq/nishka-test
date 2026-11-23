import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
from collections import Counter

ALLOWED = {'hr', 'coo', 'chairman', 'superadmin', 'it', 'md', 'director'}


def portal_ok(u):
    return u.get("is_admin") is True or u.get("role") in ALLOWED or bool(u.get("portal_access"))


async def main():
    creators = Counter()
    async for pr in db.proc_requisitions.find({}, {"_id": 0, "requested_by.employee_id": 1, "created_by.employee_id": 1, "via": 1, "source": 1}):
        eid = (pr.get("requested_by") or pr.get("created_by") or {}).get("employee_id")
        creators[(eid, pr.get("via") or pr.get("source"))] += 1
    print("PR creators (eid, via):", creators.most_common(40))
    eids = {e for e, _ in creators}
    async for u in db.users.find({"employee_id": {"$in": list(eids)}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "portal_access": 1}):
        print(u["employee_id"], u.get("name", "")[:22], u.get("role"), "portal:", portal_ok(u), "proc in list:", "procurement" in (u.get("portal_access") or []), (u.get("portal_access") or [])[:6])
    # who has the procurement module turned on in the app (rbac override) but cannot open the portal
    n_total = await db.users.count_documents({"is_active": {"$ne": False}})
    print("active users", n_total)
    s = await db.proc_settings.find_one({}, {"_id": 0, "procurement_team_ids": 1, "accounts_ids": 1, "quote_scanner_ids": 1, "finance_head_ids": 1, "tech_validator_ids": 1})
    print(s)
    team = set()
    for v in (s or {}).values():
        if isinstance(v, list): team.update(map(str, v))
    async for u in db.users.find({"employee_id": {"$in": list(team)}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "portal_access": 1}):
        print("TEAM", u["employee_id"], u.get("name", "")[:22], u.get("role"), "portal:", portal_ok(u), "proc in list:", "procurement" in (u.get("portal_access") or []) or u.get("is_admin") is True or (not u.get("portal_access") and u.get("role") in ALLOWED - {"director"}))
asyncio.run(main())
