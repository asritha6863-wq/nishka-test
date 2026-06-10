"""
Branch single-source-of-truth sync.

`db.masters` (master_type="branch") is the AUTHORITATIVE branch list — the
admin-managed source, and the format the operational data (walk_ins,
employee_sales_targets, etc.) actually uses (uppercase canonical codes).

`db.branches` is the LEGACY operational table that many route files still read
(branch lists, director→branch privacy scoping, counts, ticket routing, etc.).
Historically it drifted out of sync with `db.masters` (e.g. "AL Karama" vs
"KARAMA"), which silently broke lookups.

This module makes `db.branches` a faithful, derived MIRROR of `db.masters` so
the two can never diverge again, AND it is now VIEW-AWARE so the legacy
collection can be physically retired without a code change:

  • While `db.branches` is a real COLLECTION, `sync_branches_from_masters()`
    keeps it mirrored from masters (status quo).
  • Once `db.branches` is converted into a read-only MongoDB VIEW over
    `db.masters` (see scripts/finalize_legacy_drop.py), every writer here
    becomes a NO-OP — a view is read-only, so writing would error. The view
    already returns the exact same doc shape, so every reader keeps working.

This is the safe deprecation path: writers go to the single source of truth
(`db.masters`); readers keep using `db.branches` (collection now, view later).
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


async def branches_is_view() -> bool:
    """True if `db.branches` has been converted to a read-only MongoDB view.
    When true, every db.branches WRITE must be skipped (views are read-only)."""
    try:
        res = await db.command({"listCollections": 1, "filter": {"name": "branches"}})
        batch = (res.get("cursor") or {}).get("firstBatch") or []
        return bool(batch) and batch[0].get("type") == "view"
    except Exception:
        return False


async def ensure_branch_master(branch_id: str, name: str | None = None) -> bool:
    """Upsert a branch entry into `db.masters` (the single source of truth).

    Use this anywhere code previously inserted a NEW branch into db.branches —
    write to masters instead, then call `sync_branches_from_masters()` so the
    legacy mirror reflects it (a no-op once db.branches is a view, because the
    view derives from masters automatically)."""
    bid = (branch_id or "").strip()
    if not bid:
        return False
    value = (name or bid).strip()
    existing = await db.masters.find_one({"master_type": "branch", "metadata.branch_id": bid})
    if existing:
        return False
    import uuid
    await db.masters.insert_one({
        "item_id": str(uuid.uuid4()),
        "master_type": "branch",
        "value": value,
        "metadata": {
            "branch_id": bid,
            "location": "UAE",
            "city": "",
            "country": "",
            "manager_id": None,
            "director_id": None,
            "is_active": True,
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return True


async def sync_branches_from_masters() -> dict:
    """Rebuild db.branches as an exact mirror of db.masters branch entries.
    Idempotent. Upserts current branches and removes stale ones.

    NO-OP when db.branches is a VIEW (it then derives from masters live, and a
    view is read-only so any write would raise)."""
    if await branches_is_view():
        masters_count = await db.masters.count_documents({"master_type": "branch"})
        return {"synced": masters_count, "branches": [], "mode": "view"}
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
    return {"synced": len(seen), "branches": sorted(seen), "mode": "collection"}
