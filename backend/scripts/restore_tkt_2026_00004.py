"""One-off (2026-10-04): re-create Helpdesk ticket TKT-2026-00004 (Bimal's laptop request → PR-2026-0087).
The record was deleted by the iter459 QA cleanup after the count-based ticket numbering re-issued its number to a test
ticket. Fields are rebuilt from PR-2026-0087 + the known routing; timestamps before the PR are approximate."""
import asyncio
import os
import uuid
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    tid = "TKT-2026-00004"
    if await db.tickets.find_one({"ticket_id": tid}):
        print("already present — nothing to do")
        return
    pr = await db.proc_requisitions.find_one({"number": "PR-2026-0087"}, {"_id": 0})
    assert pr and pr.get("ticket_id") == tid
    users = {u["employee_id"]: u.get("name") async for u in db.users.find({"employee_id": {"$in": ["081", "107", "019", "113", "007"]}}, {"_id": 0, "employee_id": 1, "name": 1})}
    store = await db.branches.find_one({"branch_id": "HO"}, {"_id": 0, "name": 1}) or {}
    created = datetime(2026, 10, 2, 10, 45, tzinfo=timezone.utc)   # ≈ 30 min before IT raised the PR at 11:15 UTC
    approved = created + timedelta(minutes=10)
    pr_created = datetime.fromisoformat(pr["created_at"])
    pr_updated = datetime.fromisoformat(pr["updated_at"])
    note = ("Record re-created on 04/10/2026 by the Nishka One maintainers: the original ticket document was removed by a QA clean-up "
            "after the ticket-numbering bug re-issued this number to a test ticket. Content rebuilt from purchase request PR-2026-0087; "
            "timestamps before the PR are approximate.")
    doc = {
        "ticket_id": tid, "ticket_number": tid,
        "title": "Laptop required — Accounts (Bimal)",
        "description": "New laptop required for the Accounts team — purchase, not a repair (see PR-2026-0087).\n\n" + note,
        "category": "it_hardware", "type_code": "ITH009", "type_name": "Computer/Laptop issue", "priority": "medium",
        "status": "pending_procurement",
        "routed_to_department": "IT Department", "department": "IT Department",
        "store_id": "HO", "store_name": store.get("name") or "HO",
        "device_id": None, "device_name": "Laptop",
        "created_by": "081", "created_by_name": users.get("081") or "BIMAL KALARICKAL CHANDY",
        "pending_approval_by": None, "pending_approval_by_name": None,
        "approved_by": "107", "approved_by_name": users.get("107") or "THARIQUE PONNAMBATH MADOLIL", "approved_at": approved,
        "assigned_to": "019", "assigned_to_name": users.get("019") or "AHAMMED MANZOOR MANNARAKKAL PURAYA", "assigned_by": "system", "assigned_at": approved,
        "escalation_level": 1, "escalation_history": [{"level": 1, "employee_id": "019", "employee_name": users.get("019"), "assigned_at": approved.isoformat()}],
        "sla_response_due": created + timedelta(hours=4), "sla_resolution_due": created + timedelta(hours=24), "sla_breached": False,
        "created_at": created, "updated_at": pr_updated, "first_response_at": approved, "resolved_at": None, "closed_at": None,
        "resolution_notes": None, "root_cause": None, "store_confirmed": False, "store_confirmed_at": None, "store_feedback": None, "store_rating": None,
        "attachments": [], "tags": [],
        "linked_pr": {"pr_id": pr["pr_id"], "number": pr["number"], "status": pr["status"], "status_label": "Awaiting Operations Head approval", "est_total": float(pr.get("est_total") or 0),
                      "po_number": pr.get("po_number"), "note": "", "updated_at": pr["updated_at"]},
        "restored": {"at": datetime.now(timezone.utc).isoformat(), "reason": note, "source": "PR-2026-0087"},
    }
    await db.tickets.insert_one(doc)
    sysrow = {"performed_by": "system", "performed_by_name": "Nishka One"}
    rows = [
        {"action": "created", "old_value": None, "new_value": "pending_approval", "performed_by": "081", "performed_by_name": doc["created_by_name"], "details": "Ticket created: Laptop required — Accounts (Bimal)", "created_at": created},
        {"action": "approved", "old_value": "pending_approval", "new_value": "assigned", "performed_by": "107", "performed_by_name": doc["approved_by_name"], "details": f"Approved by HOD; assigned to {doc['assigned_to_name']}", "created_at": approved},
        {"action": "procurement_created", "old_value": "", "new_value": "pending_line_manager", "performed_by": "113", "performed_by_name": users.get("113"), "details": "PR-2026-0087: Awaiting Line Manager / HOD approval", "created_at": pr_created},
    ]
    labels = {"approved:pending_line_manager": "Awaiting Store Head approval", "approved:pending_store_head": "Awaiting Category Head approval",
              "approved:pending_category_head": "Awaiting Budget Controller approval", "approved:pending_budget": "Awaiting Operations Head approval"}
    for h in pr.get("history") or []:
        if h["action"] in labels:
            rows.append({"action": "procurement_stage", "old_value": "", "new_value": h["action"].split(":")[1], "performed_by": h["by"]["employee_id"], "performed_by_name": h["by"]["name"],
                         "details": f"PR-2026-0087: {labels[h['action']]}" + (f' — "{h["note"]}"' if h.get("note") else ""), "created_at": datetime.fromisoformat(h["at"])})
    rows.append({"action": "restored", "old_value": "", "new_value": "pending_procurement", **sysrow, "details": note, "created_at": datetime.now(timezone.utc)})
    await db.ticket_activity.insert_many([{"log_id": str(uuid.uuid4()), "ticket_id": tid, **r} for r in rows])
    print("restored", tid, "activity rows:", len(rows))


asyncio.run(main())
