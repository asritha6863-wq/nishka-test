"""pt.590 UI seed: python3 seed590.py seed | clean — a QA service PR + issued, not-accepted PO (QA-TEST-590 Supplier) for the SPA screens."""
import asyncio, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db

PR_ID, PO_ID = "qa590ui-pr", "qa590ui-po"


async def main(mode):
    if mode == "clean":
        po = await db.proc_purchase_orders.find_one({"po_id": PO_ID}, {"_id": 0, "po_id": 1})
        for g in await db.proc_grns.find({"po_id": PO_ID}, {"_id": 0, "grn_id": 1}).to_list(10):
            await db.proc_grns.delete_one({"grn_id": g["grn_id"]})
        if po:
            await db.proc_purchase_orders.delete_one({"po_id": PO_ID})
        await db.proc_requisitions.delete_one({"pr_id": PR_ID})
        print("cleaned")
        return
    await db.proc_requisitions.delete_one({"pr_id": PR_ID}); await db.proc_purchase_orders.delete_one({"po_id": PO_ID})
    await db.proc_requisitions.insert_one({"pr_id": PR_ID, "number": "PR-QA590-UI", "request_type": "purchase", "type_label": "Purchase", "status": "po_created", "branch": "HO", "po_id": PO_ID, "po_number": "PO-QA590-UI",
        "requested_by": {"employee_id": "9001", "name": "QA-ADMIN (TEST)"}, "supply_kind": "service", "category_id": "other", "category_name": "Other", "currency": "AED",
        "selected_supplier_id": "S590", "approved_est_total": 1050.0, "est_total": 1050.0, "approvals": [], "stages": [], "lines": [{"line_id": "L1", "description": "QA insurance policy", "qty": 1, "unit": "pcs", "est_unit_price": 1000, "est_total": 1000}],
        "history": [], "attachments": [], "created_at": "2026-11-21T09:00:00+00:00", "submitted_at": "2026-11-21T09:00:00+00:00", "approved_at": "2026-11-21T11:00:00+00:00"})
    await db.proc_purchase_orders.insert_one({"po_id": PO_ID, "number": "PO-QA590-UI", "pr_id": PR_ID, "pr_number": "PR-QA590-UI", "status": "issued", "branch": "HO", "supplier_id": "S590",
        "supplier": {"name": "QA-TEST-590 Supplier", "email": "qa590@example.com"}, "currency": "AED", "total": 1000.0, "total_aed": 1000.0, "subtotal": 952.38, "vat": 47.62,
        "lines": [{"line_id": "L1", "description": "QA insurance policy", "qty": 1, "unit": "pcs", "unit_price": 1000.0, "total": 1000.0, "received_qty": 0}],
        "requested_by": {"employee_id": "9001", "name": "QA-ADMIN (TEST)"}, "created_by": {"employee_id": "9001", "name": "QA-ADMIN (TEST)"},
        "approval": {"status": "approved", "steps": [], "current": None, "round": 1}, "history": [], "created_at": "2026-11-21T12:00:00+00:00", "issued_at": "2026-11-21T12:30:00+00:00"})
    print("seeded", PR_ID, PO_ID)

asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "seed"))
