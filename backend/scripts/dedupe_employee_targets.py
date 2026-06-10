"""v213.147 — One-time dedupe of `employee_sales_targets`.

A salesperson must have exactly ONE target per (year, month). The unique index
is on (employee_name, branch, month, year), so when a salesperson changes
branch a STALE row under the old branch lingers — and the dashboard SUMS both
rows, inflating the displayed GP target (the user saved 36,200 but the screen
showed 41,200 = 36,200 + a stale 5,000 KARAMA row).

This script collapses every (employee_name, year, month) group with >1 row down
to the SINGLE most-recently-updated row, deleting the rest. It is idempotent and
safe to re-run.

Usage:
    python -m scripts.dedupe_employee_targets            # DRY RUN (default)
    python -m scripts.dedupe_employee_targets --execute  # actually delete
"""
import argparse
import asyncio
from collections import defaultdict

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import dotenv_values

_env = dotenv_values("/app/backend/.env")
COL = "employee_sales_targets"


def _ua(doc: dict) -> str:
    """Sortable updated_at string. `updated_at` is stored as either a datetime
    ('2026-06-04 11:41:01.7') or an ISO string ('2026-06-04T11:41:01.7'); unify
    the separator so same-instant rows compare chronologically, not by separator
    (' ' < 'T' would otherwise flip the order)."""
    return str(doc.get("updated_at") or "").replace(" ", "T")[:26]


async def main(execute: bool) -> None:
    client = AsyncIOMotorClient(_env["MONGO_URL"])
    db = client[_env["DB_NAME"]]

    groups: dict = defaultdict(list)
    async for d in db[COL].find({}):
        key = (
            (d.get("employee_name") or "").strip().upper(),
            int(d.get("year") or 0),
            int(d.get("month") or 0),
        )
        groups[key].append(d)

    dup_groups = {k: v for k, v in groups.items() if len(v) > 1}
    total_to_delete = 0
    print(f"{'EXECUTE' if execute else 'DRY-RUN'} — scanned {len(groups)} "
          f"(name,year,month) groups; {len(dup_groups)} have duplicates\n")

    for (name, yy, mm), docs in sorted(dup_groups.items()):
        # Keep the most-recently-updated row; delete the rest.
        docs_sorted = sorted(docs, key=_ua, reverse=True)
        keep = docs_sorted[0]
        drop = docs_sorted[1:]
        total_to_delete += len(drop)
        print(f"  {name} {yy}-{mm:02d}: keep branch={keep.get('branch')!r} "
              f"gp={keep.get('gp_target_amount')} (updated {_ua(keep)})")
        for d in drop:
            print(f"        drop branch={d.get('branch')!r} "
                  f"gp={d.get('gp_target_amount')} (updated {_ua(d)})")
            if execute:
                await db[COL].delete_one({"_id": d["_id"]})

    print(f"\n{'DELETED' if execute else 'WOULD DELETE'} {total_to_delete} "
          f"stale duplicate row(s).")
    if not execute and total_to_delete:
        print("Re-run with --execute to apply.")
    client.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true", help="actually delete rows")
    args = ap.parse_args()
    asyncio.run(main(args.execute))
