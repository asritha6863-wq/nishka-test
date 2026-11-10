"""pt.486 — one-time clean-up of branch spellings left by the AL QUOZ target upload (live DB).

  * branch_annual_targets: 'alquoz' → 'al quoz'; comparison columns 'new', 'oldbarsha 26', 'profit %' removed
  * walk_outs: 'QUOZ' → 'AL QUOZ'
Run:  python3 scripts/pt486_branch_cleanup.py [--apply]
"""
import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

JUNK = ["new", "oldbarsha 26", "profit %"]


async def main(apply: bool):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    n_alias = await db.branch_annual_targets.count_documents({"branch": "alquoz"})
    n_junk = await db.branch_annual_targets.count_documents({"branch": {"$in": JUNK}})
    n_wo = await db.walk_outs.count_documents({"branch": "QUOZ"})
    print(f"annual 'alquoz' rows: {n_alias} · junk column rows: {n_junk} · walk_outs 'QUOZ': {n_wo}")
    if not apply:
        print("dry run — pass --apply to write")
        return
    moved = 0
    async for d in db.branch_annual_targets.find({"branch": "alquoz"}):
        key = {"year": d["year"], "branch": "al quoz", "product": d["product"], "metric": d["metric"], "category": d["category"]}
        body = {k: v for k, v in d.items() if k != "_id"}
        body["branch"] = "al quoz"
        await db.branch_annual_targets.update_one(key, {"$set": body}, upsert=True)
        await db.branch_annual_targets.delete_one({"_id": d["_id"]})
        moved += 1
    r = await db.branch_annual_targets.delete_many({"branch": {"$in": JUNK}})
    w = await db.walk_outs.update_many({"branch": "QUOZ"}, {"$set": {"branch": "AL QUOZ"}})
    print(f"moved {moved} · deleted {r.deleted_count} junk rows · walk_outs fixed {w.modified_count}")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
