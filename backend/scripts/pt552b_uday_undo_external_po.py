"""pt.552b one-off (owner request, idempotent): remove the outside PO number PO-2026/11/01 recorded on PR-2026-0162 (Uday Jewellery) so the
request is back at 'Approved' and Nishka One raises the PO itself (dated 10/11/2026 via po_date_preset, company seal, ornament types).
The selected Uday quotation stays selected. Run: cd /app/backend && python3 scripts/pt552b_uday_undo_external_po.py"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from routes import procurement as P  # noqa: E402

ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.552b)"}
PR_NO, EXT = "PR-2026-0162", "PO-2026/11/01"
NOTE = f"Outside PO number {EXT} removed on the owner's request — Nishka One raises the PO (dated 10/11/2026, with the company seal)"


async def main():
    pr = await db.proc_requisitions.find_one({"number": PR_NO}, {"_id": 0, "pr_id": 1, "status": 1, "po_id": 1, "external_po": 1, "branch": 1})
    if pr["status"] == "approved" and not pr.get("external_po"):
        print(PR_NO, "already back at Approved")
        return
    assert pr["status"] == "po_created" and not pr.get("po_id") and (pr.get("external_po") or {}).get("po_number") == EXT, pr
    await db.proc_requisitions.update_one({"pr_id": pr["pr_id"], "status": "po_created", "po_id": None},
                                          {"$set": {"status": "approved", "po_number": None, "updated_at": P._now(), "external_po_removed": {**pr["external_po"], "removed_at": P._now(), "removed_by": ACTOR}},
                                           "$unset": {"external_po": "", "po_created_at": ""}, "$push": {"history": P._hist(ACTOR, "external_po_removed", NOTE)}})
    await P._audit(ACTOR, "pr_external_po_removed", "requisition", pr["pr_id"], PR_NO, NOTE, pr.get("branch") or "")
    print(PR_NO, "→ approved; ready for Create PO")


asyncio.run(main())
