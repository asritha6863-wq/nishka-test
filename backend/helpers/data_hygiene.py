"""Idempotent data-hygiene cleanup run on backend startup.

Fixes recurring data-quality issues without needing manual DB surgery:
  1. Junk salesperson target rows (e.g. employee_name == "VALID" — an Excel
     data-validation artefact that surfaced as a phantom salesperson in
     "Target vs Actual").
  2. Duplicate branch entries in the `masters` collection (e.g. two
     "SILVER-MUSSAFAH" rows). We keep the most complete entry (director +
     manager + a distinct branch_id) and drop the bare duplicates.

All operations are idempotent: re-running has no effect once clean.
"""
import logging

logger = logging.getLogger(__name__)

# Names that are never real salespeople — Excel header/validation artefacts.
JUNK_TARGET_NAMES = {
    "VALID", "INVALID", "#REF!", "#N/A", "#NAME?", "NULL", "NONE",
    "NA", "N/A", "TOTAL", "GRAND TOTAL", "TEST", "SELECT", "CHOOSE",
}


def _branch_completeness(doc: dict) -> tuple:
    """Sort key: higher = keep. Prefer entries with director, manager, a
    distinct branch_id, and an explicit created_at timestamp."""
    md = (doc.get("metadata") or {})
    has_dir = 1 if str(md.get("director_id") or "").strip() else 0
    has_mgr = 1 if str(md.get("manager_id") or "").strip() else 0
    bid = str(md.get("branch_id") or "").strip()
    distinct_bid = 1 if (bid and bid.upper() != str(doc.get("value") or "").strip().upper()) else 0
    has_created = 1 if doc.get("created_at") else 0
    return (has_dir + has_mgr, distinct_bid, has_created)


async def run_data_hygiene(db) -> dict:
    """Run all hygiene passes. Returns a summary dict."""
    summary = {"junk_targets_deleted": 0, "duplicate_branches_deleted": 0}

    # --- 1. Junk salesperson target rows ---
    try:
        # Case-insensitive exact match against the junk set.
        res = await db.employee_sales_targets.delete_many({
            "$expr": {"$in": [{"$toUpper": {"$trim": {"input": {"$ifNull": ["$employee_name", ""]}}}},
                              list(JUNK_TARGET_NAMES)]}
        })
        summary["junk_targets_deleted"] = res.deleted_count
        if res.deleted_count:
            logger.info(f"[data-hygiene] deleted {res.deleted_count} junk salesperson target row(s)")
    except Exception as e:
        logger.warning(f"[data-hygiene] junk-target cleanup failed: {e}")

    # --- 2. Duplicate branch entries in masters ---
    try:
        by_value: dict = {}
        async for d in db.masters.find({"master_type": "branch"}):
            key = str(d.get("value") or "").strip().upper()
            if not key:
                continue
            by_value.setdefault(key, []).append(d)
        deleted = 0
        for key, docs in by_value.items():
            if len(docs) < 2:
                continue
            # Keep the most complete; delete the rest.
            docs.sort(key=_branch_completeness, reverse=True)
            for stale in docs[1:]:
                await db.masters.delete_one({"_id": stale["_id"]})
                deleted += 1
                logger.info(f"[data-hygiene] removed duplicate branch master {key!r} ({stale.get('item_id')})")
        summary["duplicate_branches_deleted"] = deleted
    except Exception as e:
        logger.warning(f"[data-hygiene] branch-dedupe failed: {e}")

    return summary
