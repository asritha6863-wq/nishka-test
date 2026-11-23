import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db
from collections import Counter

ALLOWED = ['hr', 'coo', 'chairman', 'superadmin', 'it', 'md', 'director']


def sees(u):
    pa = u.get("portal_access") or []
    return u.get("is_admin") is True or ("procurement" in pa if pa else (u.get("role") in ALLOWED and u.get("role") != "director"))


async def main():
    act = Counter()
    async for pr in db.proc_requisitions.find({"created_at": {"$gte": "2026-10-01"}}, {"_id": 0, "history": 1}):
        for h in pr.get("history") or []:
            eid = (h.get("by") or {}).get("employee_id") if isinstance(h.get("by"), dict) else h.get("by_id") or h.get("employee_id")
            if eid and h.get("action") in ("approved", "returned", "rejected", "validated", "tech_validated", "finance_approved", "submitted", "created"):
                act[eid] += 1
    async for po in db.proc_purchase_orders.find({}, {"_id": 0, "history": 1}):
        for h in po.get("history") or []:
            eid = (h.get("by") or {}).get("employee_id") if isinstance(h.get("by"), dict) else None
            if eid: act[eid] += 1
    eids = [e for e in act if e not in ("system",)]
    async for u in db.users.find({"employee_id": {"$in": eids}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "portal_access": 1}):
        if not sees(u) and not u["employee_id"].startswith("90"):
            print(u["employee_id"], u.get("name"), u.get("role"), "portal sign-in:", u.get("is_admin") is True or u.get("role") in ALLOWED or bool(u.get("portal_access")), "actions:", act[u["employee_id"]])
asyncio.run(main())
