import asyncio, os
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

async def main():
    db = AsyncIOMotorClient(MONGO_URL)[DB_NAME]

    print("=== MASTERS (branch) entries containing SAFARI ===")
    async for m in db.masters.find({"master_type": "branch", "value": {"$regex": "SAFARI", "$options": "i"}}):
        print(" value=", repr(m.get("value")), "| label=", repr(m.get("label")),
              "| metadata=", m.get("metadata"))

    print("\n=== BRANCHES (view) containing SAFARI ===")
    async for b in db.branches.find({"name": {"$regex": "SAFARI", "$options": "i"}}):
        print(" name=", repr(b.get("name")), "| status=", b.get("status"),
              "| manager_id=", b.get("manager_id"), "| director_id=", b.get("director_id"))

    print("\n=== sales_invoices distinct branch values (SAFARI variants) + counts ===")
    pipeline = [
        {"$match": {"branch": {"$regex": "SAFARI", "$options": "i"}}},
        {"$group": {"_id": "$branch", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    async for r in db.sales_invoices.aggregate(pipeline):
        print(" branch=", repr(r["_id"]), "| rows=", r["count"])

    print("\n=== sales_invoices ALL distinct branch values (for context) ===")
    vals = await db.sales_invoices.distinct("branch")
    print(sorted([str(v) for v in vals]))

    print("\n=== users referencing SAFARI (branch_id / assigned_branches / portal_branches) ===")
    q = {"$or": [
        {"branch_id": {"$regex": "SAFARI", "$options": "i"}},
        {"assigned_branches": {"$regex": "SAFARI", "$options": "i"}},
        {"portal_branches": {"$regex": "SAFARI", "$options": "i"}},
    ]}
    async for u in db.users.find(q, {"employee_id": 1, "name": 1, "branch_id": 1, "assigned_branches": 1, "portal_branches": 1}):
        print(" id=", u.get("employee_id"), u.get("name"),
              "| branch_id=", repr(u.get("branch_id")),
              "| assigned=", u.get("assigned_branches"),
              "| portal=", u.get("portal_branches"))

    print("\n=== employee_sales_targets SAFARI variants ===")
    async for r in db.employee_sales_targets.aggregate([
        {"$match": {"branch": {"$regex": "SAFARI", "$options": "i"}}},
        {"$group": {"_id": "$branch", "count": {"$sum": 1}}},
    ]):
        print(" branch=", repr(r["_id"]), "| rows=", r["count"])

    print("\n=== walk-in related SAFARI variants ===")
    for coll in ["walk_ins", "walk_in_live_entries", "walk_in_targets", "walk_outs"]:
        try:
            vals = await db[coll].distinct("branch")
            saf = [v for v in vals if v and "SAFARI" in str(v).upper()]
            if saf:
                print(f" {coll}:", saf)
        except Exception as e:
            print(f" {coll}: err {e}")

asyncio.run(main())
