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
import uuid
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Names that are never real salespeople — Excel header/validation artefacts.
JUNK_TARGET_NAMES = {
    "VALID", "INVALID", "#REF!", "#N/A", "#NAME?", "NULL", "NONE",
    "NA", "N/A", "TOTAL", "GRAND TOTAL", "TEST", "SELECT", "CHOOSE",
}

# Near-duplicate department names to merge: legacy value → canonical value.
# Employees on the legacy value are reassigned, then the legacy master removed.
MERGE_DEPARTMENTS = {
    "SALES": "RETAIL SALES",
}

# Near-duplicate BRANCH spellings to merge: legacy → canonical. Employees are
# reassigned, any directorship/managership is migrated onto the canonical branch
# (only when it lacks one), then the duplicate branch + master rows are removed.
MERGE_BRANCHES = {
    "HEADOFFICE": "HO",
    "HEAD OFFICE": "HO",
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


PERSON_NAME_FIELDS = ("name", "first_name", "middle_name", "last_name")


def one_space(v) -> str:
    """'SYAM KUMAR  K ' → 'SYAM KUMAR K'."""
    return " ".join(str(v or "").split())


async def tidy_person_names(db) -> list:
    """pt.621 — an employee's name keeps single spaces only. The Set-Targets / Performance / Payout roster is keyed by the name
    as stored, a person's targets by the name with single spaces: one doubled space (219 SYAM KUMAR, typed in the middle
    name) and the saved target attached to nobody. Only the spaces change; idempotent."""
    done = []
    q = {"$or": [{f: {"$regex": r"\s{2,}|^\s|\s$"}} for f in PERSON_NAME_FIELDS]}
    async for u in db.users.find(q, {"_id": 0, "employee_id": 1, **{f: 1 for f in PERSON_NAME_FIELDS}}):
        fix = {f: one_space(u[f]) for f in PERSON_NAME_FIELDS if isinstance(u.get(f), str) and u[f] != one_space(u[f])}
        if fix and u.get("employee_id"):
            await db.users.update_one({"employee_id": u["employee_id"]}, {"$set": fix})
            done.append(f"{u['employee_id']} {fix.get('name') or u.get('name')}")
    if done:
        from helpers.salesperson_match import clear_salesperson_match_cache
        clear_salesperson_match_cache()
    return done


async def run_data_hygiene(db) -> dict:
    """Run all hygiene passes. Returns a summary dict."""
    summary = {"junk_targets_deleted": 0, "duplicate_branches_deleted": 0,
               "departments_added": 0, "departments_merged": 0, "branches_merged": 0, "names_tidied": []}

    # --- 0. Doubled spaces in employee names (pt.621) ---
    try:
        summary["names_tidied"] = await tidy_person_names(db)
        if summary["names_tidied"]:
            logger.info(f"[data-hygiene] extra spaces removed from {len(summary['names_tidied'])} employee name(s): {summary['names_tidied'][:20]}")
    except Exception as e:
        logger.warning(f"[data-hygiene] name tidy failed: {e}")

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

    # --- 2b. Merge duplicate head-office branches (HEADOFFICE → HO) ---
    try:
        summary["branches_merged"] = await merge_branches(db)
    except Exception as e:
        logger.warning(f"[data-hygiene] branch merge failed: {e}")

    # --- 3. Department master reconciliation ---
    try:
        dept_summary = await reconcile_departments(db)
        summary["departments_added"] = dept_summary["added"]
        summary["departments_merged"] = dept_summary["merged"]
    except Exception as e:
        logger.warning(f"[data-hygiene] department reconciliation failed: {e}")

    return summary


async def merge_branches(db) -> int:
    """Fold legacy/duplicate branch spellings into the canonical branch
    (e.g. 'HEADOFFICE' / 'HEAD OFFICE' → 'HO'): reassign employees, migrate any
    directorship/managership onto the canonical branch when it lacks one, and
    remove the duplicate branch + master rows. Idempotent (no-op once clean)."""
    total = 0
    for legacy, canonical in MERGE_BRANCHES.items():
        legacy_u, canonical_u = legacy.upper(), canonical.upper()
        rx = {"$regex": f"^{legacy_u}$", "$options": "i"}

        # 1. Move employees stationed at the legacy branch → canonical.
        moved = await db.users.update_many({"branch_id": rx}, {"$set": {"branch_id": canonical_u}})
        if moved.modified_count:
            total += moved.modified_count
            logger.info(f"[data-hygiene] moved {moved.modified_count} employee(s) branch {legacy_u!r}->{canonical_u!r}")

        # 2. Fold assigned_branches arrays that reference the legacy branch.
        async for u in db.users.find({"assigned_branches": rx}, {"_id": 1, "assigned_branches": 1}):
            ab = [canonical_u if str(b).strip().upper() == legacy_u else b for b in (u.get("assigned_branches") or [])]
            ab = list(dict.fromkeys(ab))
            await db.users.update_one({"_id": u["_id"]}, {"$set": {"assigned_branches": ab}})

        # 3. Branch MASTER is the single source of truth — db.branches is a
        #    read-only VIEW on it. Migrate any directorship the legacy master
        #    holds onto the canonical master (only when it lacks one), then
        #    remove the legacy master; the branches view drops the duplicate.
        legacy_master = await db.masters.find_one({"master_type": "branch", "value": rx})
        if legacy_master:
            canon_master = await db.masters.find_one({"master_type": "branch", "value": {"$regex": f"^{canonical_u}$", "$options": "i"}})
            lmeta = legacy_master.get("metadata") or {}
            if canon_master:
                cmeta = canon_master.get("metadata") or {}
                mset = {}
                if not cmeta.get("director_id") and lmeta.get("director_id"):
                    mset["metadata.director_id"] = lmeta["director_id"]
                if not cmeta.get("manager_id") and lmeta.get("manager_id"):
                    mset["metadata.manager_id"] = lmeta["manager_id"]
                if mset:
                    await db.masters.update_one({"_id": canon_master["_id"]}, {"$set": mset})
                await db.masters.delete_many({"master_type": "branch", "value": rx})
                logger.info(f"[data-hygiene] merged branch master {legacy_u!r}->{canonical_u!r} (removed duplicate)")
            else:
                await db.masters.update_many(
                    {"master_type": "branch", "value": rx},
                    {"$set": {"value": canonical_u, "metadata.branch_id": canonical_u}},
                )
                logger.info(f"[data-hygiene] renamed branch master {legacy_u!r}->{canonical_u!r}")
    return total



async def reconcile_departments(db) -> dict:
    """Ensure the department master (masters.master_type='department') lists
    every department actually used by an active employee, and merge known
    near-duplicates (e.g. legacy "SALES" → "RETAIL SALES").

    Idempotent: only creates a master when one doesn't already exist
    (case-insensitive), and only removes a legacy master once its employees
    have been moved to the canonical value.
    """
    result = {"added": 0, "merged": 0}

    # Existing active+inactive masters keyed by UPPER(value).
    existing = {}
    async for m in db.masters.find({"master_type": "department"}):
        existing[str(m.get("value") or "").strip().upper()] = m

    # 3a. Merge near-duplicates first so we don't recreate the legacy value.
    for legacy, canonical in MERGE_DEPARTMENTS.items():
        legacy_u, canonical_u = legacy.upper(), canonical.upper()
        # Move any employees off the legacy department onto the canonical one.
        moved = await db.users.update_many(
            {"department": {"$regex": f"^{legacy_u}$", "$options": "i"}},
            {"$set": {"department": canonical_u}},
        )
        if moved.modified_count:
            logger.info(f"[data-hygiene] moved {moved.modified_count} employee(s) {legacy_u!r}→{canonical_u!r}")
        # Remove the legacy master if it exists.
        if legacy_u in existing:
            await db.masters.delete_one({"item_id": existing[legacy_u].get("item_id")})
            existing.pop(legacy_u, None)
            result["merged"] += 1
            logger.info(f"[data-hygiene] merged department master {legacy_u!r}→{canonical_u!r}")

    # 3b. Distinct department values on active employees.
    used = set()
    for d in await db.users.distinct("department", {"is_active": {"$ne": False}}):
        v = str(d or "").strip().upper()
        if len(v) >= 2 and v not in JUNK_TARGET_NAMES:
            used.add(v)

    # 3c. Create a master for any used department that's missing.
    for dept in sorted(used):
        if dept in existing:
            continue
        dept_id = str(uuid.uuid4())
        await db.masters.insert_one({
            "item_id": str(uuid.uuid4()),
            "master_type": "department",
            "value": dept,
            "metadata": {
                "department_id": dept_id,
                "hod_id": None,
                "is_active": True,
                "created_by": "data-hygiene",
            },
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        existing[dept] = {"value": dept}
        result["added"] += 1
        logger.info(f"[data-hygiene] added missing department master {dept!r}")

    return result
