"""One-time migration: fold legacy 'SAFARI MALL-SHARJAH' -> canonical 'SAFARI MALL'.

Run:  python scripts/migrate_safari_canonical.py            (DRY RUN, default)
      python scripts/migrate_safari_canonical.py --commit   (apply)
"""
import asyncio, os, sys
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

OLD_VALUES = ["SAFARI MALL-SHARJAH", "SAFARI MALL SHARJAH"]
NEW = "SAFARI MALL"
COMMIT = "--commit" in sys.argv

SCALAR = [
    ("sales_invoices", "branch"),
    ("employee_sales_targets", "branch"),
    ("walk_in_targets", "branch"),
    ("walk_ins", "branch"),
    ("walk_in_live_entries", "branch"),
    ("walk_outs", "branch"),
    ("users", "branch_id"),
]
ARRAY = [
    ("users", "assigned_branches"),
    ("users", "portal_branches"),
]


async def main():
    db = AsyncIOMotorClient(MONGO_URL)[DB_NAME]
    mode = "COMMIT" if COMMIT else "DRY-RUN"
    print(f"=== Safari canonical migration [{mode}]: {OLD_VALUES} -> {NEW!r} ===\n")

    # 1. scalar string fields
    for coll, field in SCALAR:
        q = {field: {"$in": OLD_VALUES}}
        n = await db[coll].count_documents(q)
        print(f"[scalar] {coll}.{field}: {n} docs")
        if n and COMMIT:
            try:
                r = await db[coll].update_many(q, {"$set": {field: NEW}})
                print(f"         -> modified {r.modified_count}")
            except Exception as e:
                print(f"         !! bulk failed ({e}); per-doc fallback")
                async for d in db[coll].find(q):
                    try:
                        await db[coll].update_one({"_id": d["_id"]}, {"$set": {field: NEW}})
                    except Exception as e2:
                        print(f"         !! skip {d.get('_id')}: {e2}")

    # 2. array fields: per-doc pull-old + add-new (dedup-safe)
    for coll, field in ARRAY:
        q = {field: {"$in": OLD_VALUES}}
        n = await db[coll].count_documents(q)
        print(f"[array]  {coll}.{field}: {n} docs")
        if n and COMMIT:
            async for d in db[coll].find(q, {field: 1}):
                arr = d.get(field) or []
                new_arr = [x for x in arr if x not in OLD_VALUES]
                if NEW not in new_arr:
                    new_arr.append(NEW)
                await db[coll].update_one({"_id": d["_id"]}, {"$set": {field: new_arr}})

    # 3. masters branch code (metadata.branch_id) -> canonical (code == name invariant)
    q = {"master_type": "branch", "metadata.branch_id": {"$in": OLD_VALUES}}
    n = await db.masters.count_documents(q)
    print(f"[masters] metadata.branch_id: {n} docs -> {NEW!r}")
    if n and COMMIT:
        await db.masters.update_many(q, {"$set": {"metadata.branch_id": NEW}})

    # 4. verification scan
    print("\n--- post-migration scan (should be 0 if committed) ---")
    for coll, field in SCALAR + ARRAY:
        n = await db[coll].count_documents({field: {"$in": OLD_VALUES}})
        if n:
            print(f"  REMAINING {coll}.{field}: {n}")
    mn = await db.masters.count_documents({"master_type": "branch", "metadata.branch_id": {"$in": OLD_VALUES}})
    if mn:
        print(f"  REMAINING masters.metadata.branch_id: {mn}")

    print("\nDone." + ("" if COMMIT else "  (dry run — pass --commit to apply)"))

asyncio.run(main())
