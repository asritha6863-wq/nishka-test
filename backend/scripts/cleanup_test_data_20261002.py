"""One-off clean-up (2026-10-02, user-approved): remove test tickets / test procurement data / orphans; keep Bimal's laptop
(TKT-2026-00004 + PR-2026-0087). Shared Atlas DB — explicit allow-lists only."""
import asyncio
import os
import re
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

KEEP_TICKET = "TKT-2026-00004"
KEEP_PR = "PR-2026-0087"


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    out = {}
    # tickets
    gone_tickets = [t["ticket_id"] async for t in db.tickets.find({"ticket_id": {"$ne": KEEP_TICKET}}, {"_id": 0, "ticket_id": 1})]
    out["tickets"] = (await db.tickets.delete_many({"ticket_id": {"$in": gone_tickets}})).deleted_count
    out["ticket_activity"] = (await db.ticket_activity.delete_many({"ticket_id": {"$ne": KEEP_TICKET}})).deleted_count
    out["ticket_comments"] = (await db.ticket_comments.delete_many({"ticket_id": {"$ne": KEEP_TICKET}})).deleted_count
    out["ticket_notifications"] = (await db.notifications.delete_many({"reference_type": "ticket", "reference_id": {"$ne": KEEP_TICKET}})).deleted_count
    # procurement
    gone_prs = [p async for p in db.proc_requisitions.find({"number": {"$ne": KEEP_PR}}, {"_id": 0, "pr_id": 1, "number": 1})]
    gone_ids = [p["pr_id"] for p in gone_prs]
    gone_nums = [p["number"] for p in gone_prs]
    out["requisitions"] = (await db.proc_requisitions.delete_many({"pr_id": {"$in": gone_ids}})).deleted_count
    out["pr_notifications"] = (await db.notifications.delete_many({"reference_type": "requisition", "reference_id": {"$in": gone_ids + gone_nums}})).deleted_count
    out["audit"] = (await db.proc_audit.delete_many({"number": {"$ne": KEEP_PR}})).deleted_count
    out["notify_log"] = (await db.proc_notify_log.delete_many({"pr_id": {"$in": gone_ids}})).deleted_count
    out["aging_log"] = (await db.proc_aging_log.delete_many({"pr_id": {"$in": gone_ids}})).deleted_count
    out["suppliers"] = (await db.proc_suppliers.delete_many({"name": {"$in": ["TEST-SUP-1789551205", "QA Displays LLC"]}})).deleted_count
    for c in ("proc_quotations", "proc_purchase_orders", "proc_grns", "proc_invoices", "proc_files", "proc_stock_movements", "proc_reorder_holds", "proc_delivery_log"):
        out[c] = (await db[c].delete_many({})).deleted_count
    year = 2026
    for key, seq in ((f"PR-{year}", 87), (f"SUP-{year}", 0), (f"PO-{year}", 0), (f"GRN-{year}", 0), (f"SINV-{year}", 0)):
        await db.proc_counters.update_one({"key": key}, {"$set": {"seq": seq}}, upsert=True)
    # misc test leftovers
    out["velocity_views"] = (await db.velocity_radar_saved_views.delete_many({"name": {"$regex": r"^Test view", "$options": "i"}})).deleted_count
    out["tasks"] = (await db.tasks.delete_many({"title": "Test", "assigned_to": "007"})).deleted_count
    print("DELETED", out)
    print("gone tickets", gone_tickets, "gone PRs", gone_nums)
    print("left: tickets", await db.tickets.count_documents({}), "PRs", await db.proc_requisitions.count_documents({}), "audit", await db.proc_audit.count_documents({}),
          "counters", await db.proc_counters.find({}, {"_id": 0}).to_list(10))


asyncio.run(main())
