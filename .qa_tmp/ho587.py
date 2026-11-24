import asyncio, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
import routes.tickets as T
from routes.ticket_delete import delete_ticket
async def main():
    cat = await db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types": 1})
    typ = next(t for t in cat["types"] if t.get("code") not in ("ITH017", "ITH018"))
    base = {"employee_id": "9587", "name": "QA-HO (TEST 587)", "role": "employee", "branch_id": "HO", "department": "RESEARCH AND DEVELOPMENT", "is_active": True, "designation": "QA"}
    await db.users.insert_one(dict(base, manager_id="9001"))
    made = []
    try:
        for label, mgr in (("with manager 9001", "9001"), ("no manager", None)):
            await db.users.update_one({"employee_id": "9587"}, {"$set": {"manager_id": mgr}})
            body = T.TicketCreate(category="it_hardware", type_code=typ["code"], title="QA 587 approver check", description="QA approver routing check", priority="low", store_id="HO")
            r = await T.create_ticket(body, created_by="9587")
            tid = r.get("ticket_id") or (r.get("ticket") or {}).get("ticket_id")
            made.append(tid)
            t = await db.tickets.find_one({"ticket_id": tid}, {"_id": 0, "pending_approval_by": 1, "pending_approval_by_name": 1, "approval_route": 1, "status": 1, "store_flow": 1})
            print(label, "→", tid, t.get("status"), t.get("pending_approval_by"), t.get("pending_approval_by_name"), "|", t.get("approval_route"), "| store_flow:", bool(t.get("store_flow")))
        # on behalf: 9001 (superadmin) approves the 2nd (waiting for Riyas)
        r = await T.approve_ticket(made[1], approved_by="9001")
        t = await db.tickets.find_one({"ticket_id": made[1]}, {"_id": 0, "approved_on_behalf_of": 1, "approved_by_name": 1, "status": 1})
        print("on behalf →", t)
        a = await db.ticket_activity.find_one({"ticket_id": made[1], "action": "approved"}, {"_id": 0, "details": 1})
        print("activity:", a)
    finally:
        for tid in made:
            if tid:
                await delete_ticket(tid, {"employee_id": "qa", "name": "QA"}, "QA 587 check")
                await db.tickets_deleted.delete_many({"ticket_id": tid, "reason": "QA 587 check"})
        await db.users.delete_one({"employee_id": "9587"})
asyncio.run(main())
