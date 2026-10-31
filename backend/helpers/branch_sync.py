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

    pt.451 — names are stored UPPER-CASE, and a spelling that already resolves to
    an existing store (any case, spacing, alias, active or not) NEVER creates a
    second master — 'Meenabazar' / 'HEADOFFICE' used to slip in as new stores."""
    bid = (branch_id or "").strip().upper()
    if not bid:
        return False
    value = (name or bid).strip().upper()
    if await find_branch_master(bid) or await find_branch_master(value):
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


def _ak(s) -> str:
    return "".join(ch for ch in str(s or "").upper() if ch.isalnum())


async def find_branch_master(spelling: str) -> dict | None:
    """pt.451 — the masters doc a spelling belongs to: by code, name, alias, spacing-free key or the
    canonical map ('AL KARAMA' → KARAMA). Active OR inactive. None when it is genuinely a new store."""
    raw = (spelling or "").strip().upper()
    if not raw:
        return None
    try:
        from routes.sales_dashboard.core import normalize_branch
        canon = normalize_branch(raw)
    except Exception:  # noqa: BLE001
        canon = raw
    keys = {_ak(raw), _ak(canon)}
    docs = await db.masters.find({"master_type": "branch"}).to_list(500)
    for m in docs:  # exact code / name first, so twins (MEENABAZAR vs MEENA BAZAR) resolve to themselves
        meta = m.get("metadata") or {}
        if raw in {str(m.get("value") or "").strip().upper(), str(meta.get("branch_id") or "").strip().upper()}:
            return m
    for m in docs:
        meta = m.get("metadata") or {}
        own = {_ak(m.get("value")), _ak(meta.get("branch_id"))} | {_ak(a) for a in (meta.get("aliases") or [])}
        own.discard("")
        if keys & own:
            return m
    return None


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
