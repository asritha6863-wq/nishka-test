#!/usr/bin/env python3
"""
P2 — Legacy-table finalization (db.branches → view, drop db.module_permissions).

⚠️  READ THIS FIRST — WHY THIS IS A SEPARATE, GATED SCRIPT ⚠️
------------------------------------------------------------------
Preview and PRODUCTION SHARE the same MongoDB Atlas database. The single
source of truth for branches is ALREADY `db.masters` — `db.branches` is an
auto-maintained MIRROR kept in sync by `helpers/branch_sync.py` (it runs on
server startup AND on every Branch-Management edit via `routes/masters.py`).

That means the *intent* of P2 (no divergence, one source of truth) is already
achieved. What remains is only the PHYSICAL removal of the legacy collections.
This CANNOT be done safely "in place" while production still runs code that
reads/writes these collections, because:

  • `branch_sync` itself WRITES to `db.branches` (upsert + delete_many) on
    startup and on every masters change. If `db.branches` becomes a read-only
    VIEW, that sync will throw wherever the code still runs (preview now, and
    production after any redeploy that still contains branch_sync).
  • A handful of admin/DR endpoints also write to `db.branches`
    (`/excel/upload-employees` auto-create, `/admin/standardize-branches`,
    `/migrate-data`).  A view is read-only, so those would 500.
  • Dropping `db.module_permissions` removes the 4 NON-RBAC modules it still
    serves (reports / quarterly / workflows / incidents). Those must be modeled
    in RBAC first, or users lose access to them.

SAFE SEQUENCE (run in this order):
  1. Ship the code that (a) removes `branch_sync` + refactors the ~4 branch
     writers to write to `db.masters`, and (b) models the 4 legacy modules in
     RBAC (rbac_permissions) so `module_permissions` is no longer read.
  2. REDEPLOY production with that code.
  3. THEN run this script with `--execute` to physically convert/drop.

By default this script runs in DRY-RUN mode and only REPORTS what it would do.
Pass `--execute` to actually perform the changes (still guarded by the
readiness checks below).

Usage:
    python -m scripts.finalize_legacy_drop                 # dry-run report
    python -m scripts.finalize_legacy_drop --execute       # perform (gated)
"""
import asyncio
import os
import sys

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from database import db  # noqa: E402

# Modules that db.module_permissions still uniquely supplies (NOT yet modeled
# in RBAC). Drop is blocked until these are present in rbac_permissions.
LEGACY_ONLY_MODULES = {"reports", "quarterly", "workflows", "incidents"}


async def _branch_sync_still_active() -> bool:
    """True if the running codebase still wires branch_sync to db.branches.
    A view conversion is unsafe while this is true."""
    masters_src = ""
    sync_path = os.path.join(BACKEND, "helpers", "branch_sync.py")
    masters_path = os.path.join(BACKEND, "routes", "masters.py")
    try:
        with open(masters_path, encoding="utf-8") as f:
            masters_src = f.read()
    except FileNotFoundError:
        pass
    sync_exists = os.path.exists(sync_path)
    sync_wired = "sync_branches_from_masters" in masters_src
    return sync_exists and sync_wired


async def _rbac_covers_legacy_modules() -> bool:
    """True if every legacy-only module appears in at least one role's RBAC."""
    seen: set = set()
    async for r in db.rbac_permissions.find({}, {"_id": 0, "permissions": 1}):
        perms = r.get("permissions") or {}
        seen |= {k for k in perms.keys()}
    missing = LEGACY_ONLY_MODULES - seen
    if missing:
        print(f"  ✗ RBAC does not yet model legacy modules: {sorted(missing)}")
        return False
    print("  ✓ RBAC models all legacy modules — module_permissions is droppable.")
    return True


async def convert_branches_to_view(execute: bool):
    print("\n[1/2] db.branches → read-only view over db.masters")
    if await _branch_sync_still_active():
        print("  ✗ BLOCKED: branch_sync is still active (helpers/branch_sync.py is "
              "wired into routes/masters.py). Remove branch_sync + refactor the "
              "branch writers to db.masters, REDEPLOY, then re-run. (A view is "
              "read-only; an active sync would crash.)")
        return
    pipeline = [
        {"$match": {"master_type": "branch"}},
        {"$project": {
            "_id": 0,
            "branch_id": {"$ifNull": ["$metadata.branch_id", "$value"]},
            "name": "$value",
            "branch_name": "$value",
            "director_id": "$metadata.director_id",
            "manager_id": "$metadata.manager_id",
            "location": "$metadata.location",
            "status": {"$cond": [{"$eq": ["$metadata.is_active", False]}, "inactive", "active"]},
        }},
    ]
    if not execute:
        print("  • DRY-RUN: would drop the db.branches collection and create a "
              "view `branches` viewOn `masters` with the branch-shape pipeline.")
        return
    names = await db.list_collection_names()
    if "branches" in names:
        await db.drop_collection("branches")
    await db.command({"create": "branches", "viewOn": "masters", "pipeline": pipeline})
    print("  ✓ db.branches is now a VIEW derived from db.masters.")


async def drop_module_permissions(execute: bool):
    print("\n[2/2] drop db.module_permissions")
    if not await _rbac_covers_legacy_modules():
        print("  ✗ BLOCKED: model reports/quarterly/workflows/incidents in RBAC "
              "first (so /my-modules keeps serving them), then re-run.")
        return
    if not execute:
        print("  • DRY-RUN: would drop the db.module_permissions collection.")
        return
    await db.drop_collection("module_permissions")
    print("  ✓ db.module_permissions dropped.")


async def main():
    execute = "--execute" in sys.argv
    print("=" * 70)
    print(f"P2 finalize — mode: {'EXECUTE' if execute else 'DRY-RUN (report only)'}")
    print("=" * 70)
    await convert_branches_to_view(execute)
    await drop_module_permissions(execute)
    print("\nDone." + ("" if execute else "  (no changes made — pass --execute to apply)"))


if __name__ == "__main__":
    asyncio.run(main())
