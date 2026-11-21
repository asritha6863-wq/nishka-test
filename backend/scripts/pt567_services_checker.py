"""pt.567 (owner choice 21/11/2026): Tharique (107) = 'Checked and Verified by' for Services & Subscriptions POs; PO-2026-0008's approval step
(approved by Javeed on behalf of nobody) now names Tharique. Idempotent."""
import asyncio
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BY = {"employee_id": "system", "name": "Nishka One (owner request pt.567)"}


async def main():
    now = datetime.now(timezone.utc).isoformat()
    cat = await db.proc_categories.find_one({"category_id": "services"}, {"_id": 0, "po_checked_by_id": 1})
    if (cat or {}).get("po_checked_by_id") != "107":
        await db.proc_categories.update_one({"category_id": "services"}, {"$set": {"po_checked_by_id": "107", "updated_at": now, "updated_by": "system"}})
        await db.proc_audit.insert_one({"audit_id": str(uuid.uuid4()), "at": now, "by": BY, "action": "category_updated", "entity_type": "category", "entity_id": "services",
                                        "number": "", "note": "PO 'Checked and Verified by' = THARIQUE PONNAMBATH MADOLIL (107) — was not mapped", "branch": ""})
        print("category services: checker → 107")
    po = await db.proc_purchase_orders.find_one({"number": "PO-2026-0008"}, {"_id": 0, "po_id": 1, "approval": 1})
    steps = (po.get("approval") or {}).get("steps") or []
    if steps and steps[0].get("label") == "Checked and Verified by" and not steps[0].get("employee_id"):
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {
            "$set": {"approval.steps.0.employee_id": "107", "approval.steps.0.name": "THARIQUE PONNAMBATH MADOLIL", "updated_at": now},
            "$push": {"history": {"at": now, "by": BY, "action": "approval_fixed",
                                  "note": "Checked and Verified by = Tharique (Services & Subscriptions checker, set by the owner) — Javeed's approval on behalf now names him"}}})
        print("PO-2026-0008: checker step → Tharique")


asyncio.run(main())
