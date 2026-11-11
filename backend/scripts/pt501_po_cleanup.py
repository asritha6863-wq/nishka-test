"""pt.501 — owner-approved one-off data fix (11/11/2026): cancel duplicate PR-2026-0150 · correct PR-2026-0087's ERP PO number 'PO' → 26PO00024.
Idempotent. Run: python3 backend/scripts/pt501_po_cleanup.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402

load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as p  # noqa: E402

ACTOR = {"employee_id": "superadmin", "name": "Super Admin (data fix approved by owner)"}


async def main():
    pr = await db.proc_requisitions.find_one({"number": "PR-2026-0150"}, {"_id": 0})
    if pr and pr["status"] == "approved" and not pr.get("po_id"):
        note = "Duplicate of PR-2026-0149 — same VBS quotation VBSMS/2026-27/PI/3, already ordered on PO-2026-0002"
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"status": "cancelled", "updated_at": p._now()}, "$push": {"history": p._hist(ACTOR, "cancelled", note)}})
        await p._audit(ACTOR, "pr_cancelled", "requisition", pr["pr_id"], pr["number"], note, pr["branch"])
        print("PR-2026-0150 cancelled")
    else:
        print("PR-2026-0150 skipped:", pr and pr["status"])
    pr = await db.proc_requisitions.find_one({"number": "PR-2026-0087"}, {"_id": 0})
    if pr and (pr.get("external_po") or {}).get("po_number") == "PO":
        note = "ERP PO number corrected: PO → 26PO00024 (as on the attached purchase order)"
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"external_po.po_number": "26PO00024", "po_number": "26PO00024", "updated_at": p._now()},
                                                                         "$push": {"history": p._hist(ACTOR, "external_po_corrected", note)}})
        if pr.get("ticket_id"):
            await db.tickets.update_one({"ticket_id": pr["ticket_id"], "linked_pr.po_number": "PO"}, {"$set": {"linked_pr.po_number": "26PO00024", "linked_pr.status_label": "PO 26PO00024 created"}})
        await p._audit(ACTOR, "external_po_corrected", "requisition", pr["pr_id"], pr["number"], note, pr["branch"])
        print("PR-2026-0087 PO number → 26PO00024")
    else:
        print("PR-2026-0087 skipped:", pr and (pr.get("external_po") or {}).get("po_number"))


asyncio.run(main())
