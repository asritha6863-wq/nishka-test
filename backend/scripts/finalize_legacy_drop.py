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

# Modules that db.module_permissions historically supplied. As of v213.145
# their effective per-role visibility is baked into DEFAULT_MODULE_PERMISSIONS
# and get_my_modules() no longer reads db.module_permissions, so the collection
# is droppable once the codebase below confirms it.
LEGACY_ONLY_MODULES = {"reports", "quarterly", "workflows", "incidents"}


async def _branch_sync_view_aware() -> bool:
    """True if helpers/branch_sync.py is VIEW-AWARE — i.e. its writers no-op
    when db.branches is a view (and the branch WRITERS route through masters).
    Converting db.branches to a read-only view is only safe once the RUNNING
    code (preview AND production — they share this DB) has the view-aware sync
    + view-safe writers, i.e. v213.145 must be deployed everywhere first.
    Otherwise an old sync/writer would crash trying to write to the view."""
    sync_path = os.path.join(BACKEND, "helpers", "branch_sync.py")
    try:
        with open(sync_path, encoding="utf-8") as f:
            src = f.read()
    except FileNotFoundError:
        return False
    return ("branches_is_view" in src) and ('"mode": "view"' in src)


async def _my_modules_independent_of_legacy_doc() -> bool:
    """True if get_my_modules() no longer READS db.module_permissions (the
    legacy doc). As of v213.145 the 4 legacy modules' effective per-role
    visibility is baked into DEFAULT_MODULE_PERMISSIONS, so the collection can
    be dropped with zero behavior change — but only once the running code no
    longer reads it."""
    perms_path = os.path.join(BACKEND, "routes", "permissions.py")
    try:
        with open(perms_path, encoding="utf-8") as f:
            src = f.read()
    except FileNotFoundError:
        return False
    import re
    m = re.search(r"async def get_my_modules\(.*?\n(?=@router|\Z)", src, re.S)
    body = m.group(0) if m else src
    # Strip comment-only lines so the docstring/comment mentioning the legacy
    # collection isn't mistaken for an actual DB access.
    code = "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("#"))
    if "module_permissions." in code:
        print("  ✗ get_my_modules() still ACCESSES db.module_permissions — "
              "ship the v213.145 retirement first.")
        return False
    print("  ✓ get_my_modules() no longer reads db.module_permissions — "
          "the legacy collection is droppable.")
    return True


async def convert_branches_to_view(execute: bool):
    print("\n[1/2] db.branches → read-only view over db.masters")
    if not await _branch_sync_view_aware():
        print("  ✗ BLOCKED: helpers/branch_sync.py is NOT view-aware. Deploy the "
              "v213.145 view-aware branch_sync + view-safe branch writers to "
              "PRODUCTION first (shared DB), then re-run.")
        return
    print("  ⚠ PREREQUISITE: PRODUCTION must already be redeployed with v213.145 "
          "(shared DB — old prod code would crash writing to a view).")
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
    if not await _my_modules_independent_of_legacy_doc():
        print("  ✗ BLOCKED: ship the v213.145 retirement (effective visibility "
              "baked into DEFAULT_MODULE_PERMISSIONS + get_my_modules stops "
              "reading the legacy doc) and REDEPLOY, then re-run.")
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
