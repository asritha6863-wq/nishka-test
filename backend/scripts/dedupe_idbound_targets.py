"""v213.152b (10/06/2026) — purge TEST junk + consolidate ALL id-bound
duplicate employee_sales_targets groups (one target per employee per month).

Survivor = (row at employee PROFILE branch, then HIGHEST gp, then most recent)
so a real target is never dropped for a 0/ghost. Backs up everything deleted.

  python -m scripts.dedupe_idbound_targets            (DRY RUN)
  python -m scripts.dedupe_idbound_targets --execute  (APPLY)
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv()
EXECUTE = "--execute" in sys.argv
COL = "employee_sales_targets"


def canon(b):
    return "".join(ch for ch in str(b or "").upper() if ch.isalnum())


def gp(r):
    try:
        return float(r.get("gp_target_amount") or 0)
    except Exception:
        return 0.0


async def main():
    c = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = c[os.environ["DB_NAME"]]
    mode = "EXECUTE" if EXECUTE else "DRY RUN"
    print(f"=== dedupe_idbound_targets [{mode}] ===")
    backup = {"ts": datetime.now(timezone.utc).isoformat(), "deleted": []}

    # 1) purge TEST junk
    junk = [d async for d in db[COL].find({"$or": [{"year": 2099}, {"assigned_by": "TEST"}]})]
    print(f"TEST junk rows: {len(junk)}")
    for d in junk:
        backup["deleted"].append(d)
        if EXECUTE:
            await db[COL].delete_one({"_id": d["_id"]})

    # 2) consolidate id-bound duplicate groups
    users = {u["employee_id"]: u async for u in db.users.find(
        {"employee_id": {"$ne": None}}, {"_id": 0, "employee_id": 1, "branch_id": 1})}
    pipe = [
        {"$match": {"employee_id": {"$exists": True, "$ne": None}, "year": {"$ne": 2099}}},
        {"$group": {"_id": {"id": "$employee_id", "y": "$year", "m": "$month"}, "n": {"$sum": 1}}},
        {"$match": {"n": {"$gt": 1}}},
    ]
    groups = [g async for g in db[COL].aggregate(pipe)]
    print(f"id-bound duplicate groups: {len(groups)}")
    deleted = 0
    for g in groups:
        eid, yy, mo = g["_id"]["id"], g["_id"]["y"], g["_id"]["m"]
        prof = canon((users.get(eid) or {}).get("branch_id"))
        rows = [r async for r in db[COL].find({"employee_id": eid, "year": yy, "month": mo})]
        rows.sort(key=lambda r: (1 if canon(r.get("branch")) == prof else 0, gp(r), str(r.get("updated_at") or "")), reverse=True)
        survivor, losers = rows[0], rows[1:]
        loser_desc = [(l.get("branch"), gp(l)) for l in losers]
        print(f"  {eid} {mo}/{yy}: KEEP {survivor.get('branch')}(gp={gp(survivor)}) DROP {loser_desc}")
        for l in losers:
            backup["deleted"].append(l)
            if EXECUTE:
                await db[COL].delete_one({"_id": l["_id"]})
                deleted += 1

    if EXECUTE:
        os.makedirs(os.path.join(os.path.dirname(__file__), "backups"), exist_ok=True)
        p = os.path.join(os.path.dirname(__file__), "backups",
                         f"idbound_dedupe_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.json")
        with open(p, "w") as f:
            json.dump(backup, f, default=str, indent=2)
        print(f"deleted total={len(junk) + deleted}  backup={p}")
    print(f"=== done [{mode}] ===")


if __name__ == "__main__":
    asyncio.run(main())
