"""pt.395 one-off (idempotent) — store-head customer access + customer-data uploaders, per the owner (21/10/2026).
Run: cd /app/backend && python scripts/pt395_store_heads.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from database import db  # noqa: E402
from helpers.customer_access import DEFAULT_UPLOADERS, get_uploaders, set_uploaders  # noqa: E402

STORE_HEADS = {"170": "BARSHA", "178": "MUSAFFAH", "012": "KARAMA", "043": "SAFARI MALL", "152": "HAMDAN", "098": "MEENA BAZAR"}
REMOVE = ["057"]
MODULES = ["crm-admin", "scheme-customers"]


async def main():
    for eid, store in STORE_HEADS.items():
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "portal_access": 1})
        if not u:
            print("MISSING", eid)
            continue
        pa = [m for m in (u.get("portal_access") or []) if m not in MODULES] + MODULES
        await db.users.update_one({"employee_id": eid}, {"$set": {"crm_branches": [store], "crm_view_all": False, "customer_store_head": True, "portal_access": pa},
                                                         "$unset": {"crm_access_override": ""}})
        print(f"store head {eid} {u['name']}: {store} · portal {pa}")
    for eid in REMOVE:
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "portal_access": 1})
        if not u:
            continue
        pa = [m for m in (u.get("portal_access") or []) if m not in MODULES]
        await db.users.update_one({"employee_id": eid}, {"$set": {"crm_branches": [], "crm_view_all": False, "customer_store_head": False, "portal_access": pa}})
        print(f"removed customer access {eid} {u['name']} · portal {pa}")
    ids = await set_uploaders(DEFAULT_UPLOADERS, "pt395")
    for eid in ids:
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "role": 1, "portal_access": 1, "is_admin": 1})
        if not u:
            print("MISSING uploader", eid)
            continue
        upd = {"customer_store_head": False}
        pa = list(u.get("portal_access") or [])
        if pa or str(u.get("role") or "").lower() not in {"hr", "coo", "chairman", "superadmin", "it", "md"}:
            upd["portal_access"] = pa + [m for m in MODULES if m not in pa]
        if str(u.get("role") or "").lower() not in {"superadmin", "coo", "md", "chairman", "ceo", "hr"} and not u.get("is_admin"):
            upd["crm_view_all"] = True  # uploaders pick any store in the import modal and see the result
            upd["crm_access_override"] = "full"
        await db.users.update_one({"employee_id": eid}, {"$set": upd})
        print(f"uploader {eid} {u['name']} ({u.get('role')}) · {upd}")
    print("uploaders:", await get_uploaders())


asyncio.run(main())
