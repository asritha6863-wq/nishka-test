"""pt.569 — owner: "Name a checker for the Maintenance category … is also Javeed 007" → Maintenance & Repairs 'Checked and Verified by' = 007.
Run once: cd /app/backend && python3 scripts/pt569_maintenance_checker.py  (idempotent; prints PO-2026-0011's signature boxes after)."""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as P  # noqa: E402
from routes.procurement_po_docs import signature_status  # noqa: E402


async def main():
    cat = await db.proc_categories.find_one({"category_id": "maintenance"}, {"_id": 0, "name": 1, "po_checked_by_id": 1})
    print("before:", cat)
    if str((cat or {}).get("po_checked_by_id") or "") != "007":
        await db.proc_categories.update_one({"category_id": "maintenance"}, {"$set": {"po_checked_by_id": "007", "updated_at": P._now(), "updated_by": "007"}})
        await P._audit({"employee_id": "007", "name": "JAVEED KERNDOLLY AZEEZ"}, "category_updated", "category", "maintenance", "Maintenance & Repairs",
                       "PO 'Checked and Verified by' set to JAVEED KERNDOLLY AZEEZ (007) — owner request pt.569")
    po = await db.proc_purchase_orders.find_one({"number": "PO-2026-0011"}, {"_id": 0})
    if po:
        st = await signature_status(po)
        print("PO-2026-0011:", po.get("status"), [(s["label"], s["name"], s["has_signature"]) for s in st["signers"]], "complete:", st["complete"])


asyncio.run(main())
