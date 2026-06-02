"""One-off investigation of data-hygiene issues (junk salesperson, dup branches, departments)."""
import asyncio
import os
from collections import Counter
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]


async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    print("=" * 70)
    print("1) 'VALID' junk salesperson search")
    print("=" * 70)
    # sales_invoices salesperson field name?
    sample = await db.sales_invoices.find_one({})
    if sample:
        sp_keys = [k for k in sample.keys() if 'sales' in k.lower() or 'person' in k.lower() or 'name' in k.lower() or 'staff' in k.lower()]
        print("sales_invoices candidate name keys:", sp_keys)
    for fld in ["sales_person", "salesperson", "sales_name", "staff_name", "employee_name", "sales_person_name"]:
        cnt = await db.sales_invoices.count_documents({fld: {"$regex": "VALID", "$options": "i"}})
        if cnt:
            print(f"  sales_invoices.{fld} =~ VALID : {cnt} docs")
            # show distinct values
            vals = await db.sales_invoices.distinct(fld, {fld: {"$regex": "VALID", "$options": "i"}})
            print("    distinct:", vals[:20])
    # also exact 'VALID'
    for fld in ["sales_person", "salesperson", "sales_name", "employee_name"]:
        cnt = await db.sales_invoices.count_documents({fld: "VALID"})
        if cnt:
            print(f"  EXACT sales_invoices.{fld} == 'VALID' : {cnt}")
    # employee_sales_targets
    for fld in ["employee_name", "sales_name", "name"]:
        cnt = await db.employee_sales_targets.count_documents({fld: {"$regex": "VALID", "$options": "i"}})
        if cnt:
            vals = await db.employee_sales_targets.distinct(fld, {fld: {"$regex": "VALID", "$options": "i"}})
            print(f"  employee_sales_targets.{fld} =~ VALID : {cnt} -> {vals[:20]}")
    # salesperson_aliases
    cnt = await db.salesperson_aliases.count_documents({})
    print(f"  salesperson_aliases total: {cnt}")
    vals = await db.salesperson_aliases.distinct("sales_name", {"sales_name": {"$regex": "VALID", "$options": "i"}})
    if vals:
        print("    aliases =~ VALID:", vals)

    print()
    print("=" * 70)
    print("2) Branches — look for duplicate 'mussafah silver' / dups")
    print("=" * 70)
    # branches may live in 'branches' or 'masters' (type=branch)
    bc = await db.branches.count_documents({})
    print(f"  branches collection count: {bc}")
    if bc:
        async for b in db.branches.find({}, {"_id": 0}):
            print("    branch:", {k: b.get(k) for k in ('branch_id', 'name', 'id', 'is_active') if k in b})
    mc = await db.masters.count_documents({"type": "branch"})
    print(f"  masters(type=branch) count: {mc}")
    if mc:
        names = []
        async for m in db.masters.find({"type": "branch"}, {"_id": 0}):
            names.append(m.get("name") or m.get("value") or m.get("label"))
            print("    master-branch:", {k: m.get(k) for k in ('id', 'name', 'value', 'label', 'metadata', 'is_active') if k in m})
        dup = [k for k, v in Counter([str(n).strip().lower() for n in names if n]).items() if v > 1]
        print("  DUP branch names (lowercased):", dup)
    # distinct branch values in sales_invoices
    inv_branches = await db.sales_invoices.distinct("branch")
    print("  sales_invoices distinct branch:", sorted([str(x) for x in inv_branches]))

    print()
    print("=" * 70)
    print("3) Departments — DB vs distinct in users")
    print("=" * 70)
    dc = await db.departments.count_documents({}) if 'departments' in await db.list_collection_names() else 0
    print(f"  departments collection count: {dc}")
    if dc:
        async for d in db.departments.find({}, {"_id": 0}):
            print("    dept:", {k: d.get(k) for k in ('id', 'name', 'value', 'is_active') if k in d})
    mdc = await db.masters.count_documents({"type": "department"})
    print(f"  masters(type=department) count: {mdc}")
    if mdc:
        async for m in db.masters.find({"type": "department"}, {"_id": 0}):
            print("    master-dept:", m.get("name") or m.get("value"))
    user_depts = await db.users.distinct("department")
    print("  users distinct department:", sorted([str(x) for x in user_depts if x]))

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
