"""
Branch single-source-of-truth sync.

`db.masters` (master_type="branch") is the AUTHORITATIVE branch list — the
admin-managed source, and the format the operational data (walk_ins,
employee_sales_targets, etc.) actually uses (uppercase canonical codes).

`db.branches` is the LEGACY operational table that 13 route files still read
(branch lists, director→branch privacy scoping, counts, ticket routing, etc.).
Historically it drifted out of sync with `db.masters` (e.g. "AL Karama" vs
"KARAMA"), which silently broke lookups.

This module makes `db.branches` a faithful, derived MIRROR of `db.masters` so
the two can never diverge again. It is the safe deprecation path: every existing
`db.branches` read keeps working, but the data now comes 1:1 from the single
source of truth. (A future change can drop `db.branches` entirely once all
readers are migrated to a masters-backed accessor.)
"""
from datetime import datetime, timezone

from database import db


def _master_to_branch_doc(m: dict) -> dict:
    md = m.get("metadata") or {}
    branch_id = md.get("branch_id") or m.get("value")
    return {
        "branch_id": branch_id,
        "name": m.get("value"),
        "branch_name": m.get("value"),
        "director_id": md.get("director_id"),
        "manager_id": md.get("manager_id"),
        "location": md.get("location"),
        "status": "active" if md.get("is_active", True) else "inactive",
    }


async def sync_branches_from_masters() -> dict:
    """Rebuild db.branches as an exact mirror of db.masters branch entries.
    Idempotent. Upserts current branches and removes stale ones."""
    masters = await db.masters.find({"master_type": "branch"}).to_list(1000)
    now = datetime.now(timezone.utc).isoformat()
    seen = []
    for m in masters:
        doc = _master_to_branch_doc(m)
        bid = doc["branch_id"]
        if not bid:
            continue
        seen.append(bid)
        await db.branches.update_one(
            {"branch_id": bid},
            {"$set": doc, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
    # Drop any legacy db.branches doc that no longer maps to a master entry.
    if seen:
        await db.branches.delete_many({"branch_id": {"$nin": seen}})
    return {"synced": len(seen), "branches": sorted(seen)}
