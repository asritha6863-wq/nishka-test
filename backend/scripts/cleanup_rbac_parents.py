"""
One-time (idempotent) maintenance: make EVERY saved role's RBAC config
internally consistent.

THE PROBLEM (v213.141): some saved role docs in db.rbac_permissions had a
PARENT module key empty (e.g. sales_dashboard:[]) while its CHILD tiles were
granted (top_salespeople:[...]). Because the app gates the top-level module
card/tab on the parent key, those granted children were unreachable, and the
Permission Center matrix showed the parent as "—".

THIS SCRIPT scans ALL roles and, for any parent that is empty but has at least
one granted child, sets the parent to a minimal consistent grant:
    ['view'] (+ 'export' if any granted child exports).
It NEVER reduces an existing grant and NEVER touches roles that are already
consistent. Run again anytime — it only writes when something actually changes.

Usage:  cd /app/backend && python scripts/cleanup_rbac_parents.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import db  # noqa: E402

PARENT_CHILDREN = {
    "sales_dashboard": ["sales_turnover", "branch_performance", "branch_compare",
                        "top_salespeople", "sales_targets", "performance_review",
                        "incentive_audit"],
    "employees":       ["hr_employee_directory", "hr_departments",
                        "hr_create_employee", "hr_forms"],
    "helpdesk":        ["helpdesk_my_tickets", "helpdesk_pending",
                        "helpdesk_it_queue", "helpdesk_all"],
    "sop":             ["sop_library", "sop_daily", "sop_generate"],
    "task_management": ["task_my_tasks", "task_assign", "task_all"],
    "appraisals":      ["appraisals_self", "appraisals_manager", "appraisals_director"],
    "branches":        ["branch_view", "branch_assign"],
    "forms":           ["form_assignments", "responses"],
}


def _consistent(perms: dict):
    """Return (new_perms, list_of_change_strings)."""
    out = dict(perms)
    changes = []

    def granted(k):
        v = out.get(k, [])
        return isinstance(v, list) and len(v) > 0

    for parent, children in PARENT_CHILDREN.items():
        cur = out.get(parent, [])
        if (not isinstance(cur, list) or len(cur) == 0) and any(granted(c) for c in children):
            new = ["view"]
            if any("export" in (out.get(c) or []) for c in children):
                new.append("export")
            out[parent] = new
            changes.append(f"{parent}: [] -> {new}")
    return out, changes


async def main(apply: bool = True):
    docs = await db.rbac_permissions.find({}).to_list(1000)
    total_changes = 0
    print(f"Scanning {len(docs)} saved role RBAC docs...\n")
    for doc in docs:
        role = doc.get("role")
        perms = doc.get("permissions", {})
        if not isinstance(perms, dict):
            continue
        new_perms, changes = _consistent(perms)
        if changes:
            total_changes += len(changes)
            print(f"ROLE '{role}': {len(changes)} parent fix(es)")
            for c in changes:
                print(f"    {c}")
            if apply:
                await db.rbac_permissions.update_one(
                    {"role": role}, {"$set": {"permissions": new_perms}}
                )
        else:
            print(f"ROLE '{role}': already consistent")
    print(f"\nDone. {total_changes} parent grant(s) {'updated' if apply else '(dry-run)'}.")


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    asyncio.run(main(apply=not dry))
