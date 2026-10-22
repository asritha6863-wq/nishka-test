"""pt.398 one-off — Riyas (132) override was saved before the newer modules were registered, so they still followed the
COO role default. The owner's instruction: only Sales Dashboard (view + export) — revoke every other registered module.
Idempotent: only adds explicit [] for registry keys missing from the override."""
import asyncio
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")

from database import db  # noqa: E402
from helpers.module_registry import get_module_registry, role_defaults_with_registry  # noqa: E402

EID = "132"


async def main():
    doc = await db.user_rbac_overrides.find_one({"employee_id": EID}) or {"employee_id": EID, "permissions": {}}
    perms = dict(doc.get("permissions") or {})
    user = await db.employees.find_one({"employee_id": EID}, {"role": 1})
    role_defaults = await role_defaults_with_registry((user or {}).get("role") or "coo")
    saved_role = await db.rbac_permissions.find_one({"role": (user or {}).get("role") or "coo"})
    if saved_role and saved_role.get("permissions"):
        role_defaults.update(saved_role["permissions"])
    added = []
    for m in await get_module_registry():
        k = m["rbac"]
        if k == "sales_dashboard" or k in perms:
            continue
        if role_defaults.get(k):
            perms[k] = []
            added.append(k)
    perms.setdefault("sales_dashboard", ["view", "export"])
    await db.user_rbac_overrides.update_one(
        {"employee_id": EID},
        {"$set": {"permissions": perms, "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": "pt398"}},
        upsert=True,
    )
    print(f"132 override: revoked {len(added)} role-inherited modules → {sorted(added)}")


if __name__ == "__main__":
    asyncio.run(main())
