"""pt.597 screenshot seed — QA tickets for 9013 (TKT-QA597-A waiting approval · B fixed, waiting confirmation · C with IT).
python3 seed597.py → seed · python3 seed597.py --remove (only these exact QA ids)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

IDS = ["TKT-QA597-A", "TKT-QA597-B", "TKT-QA597-C"]


async def remove():
    for t in IDS:
        for col in ("tickets", "ticket_activity", "ticket_comments", "ticket_confirm_tokens"):
            await db[col].delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
        await db.approval_requests.delete_many({"ref": t})


async def main():
    await remove()
    if "--remove" in sys.argv:
        print("removed")
        return
    now = datetime.now(timezone.utc)
    u = await db.users.find_one({"employee_id": "9013"}, {"_id": 0, "branch_id": 1, "branch": 1})
    store = (u or {}).get("branch_id") or (u or {}).get("branch") or "AL QUOZ"
    base = {"category": "it_hardware", "priority": "medium", "is_test": True, "attachments": [], "created_by": "9013", "created_by_name": "QA-STAFF (TEST)",
            "store_id": store, "store_name": store, "location": "POS Counter 2", "updated_at": now}
    await db.tickets.insert_one({**base, "ticket_id": IDS[0], "title": "Receipt printer not printing", "description": "The receipt printer at counter 2 shows a red light and does not print bills.",
                                 "type_code": "ITH001", "type_name": "PRINTER ISSUE", "status": "pending_approval", "created_at": now - timedelta(hours=2),
                                 "pending_approval_by": "9011", "pending_approval_by_name": "QA-MANAGER (TEST)",
                                 "store_flow": {"steps": [{"role": "manager", "label": "Store manager", "employee_id": "9011", "name": "QA-MANAGER (TEST)", "state": "waiting"},
                                                          {"role": "director", "label": "Store director", "employee_id": "9012", "name": "QA-DIRECTOR (TEST)", "state": "waiting"}], "current": 0, "test": True}})
    await db.tickets.insert_one({**base, "ticket_id": IDS[1], "title": "Barcode scanner not reading tags", "description": "The scanner beeps but the tag code does not appear in JewelStep.",
                                 "type_code": "ITH001", "type_name": "SCANNER ISSUE", "status": "pending_confirmation", "created_at": now - timedelta(days=2),
                                 "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)", "approved_by": "9011", "approved_by_name": "QA-MANAGER (TEST)", "approved_at": now - timedelta(days=2),
                                 "resolved_at": now - timedelta(hours=20), "resolved_by": "9001", "resolved_by_name": "QA-ADMIN (TEST)", "resolution_notes": "Scanner cable replaced and settings reset. Please test with 3 tags."})
    await db.tickets.insert_one({**base, "ticket_id": IDS[2], "title": "Wi-Fi slow in the back office", "description": "Pages take a long time to load on the office PC.",
                                 "type_code": "ITH001", "type_name": "NETWORK ISSUE", "status": "in_progress", "created_at": now - timedelta(days=1),
                                 "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)", "approved_by": "9011", "approved_by_name": "QA-MANAGER (TEST)", "approved_at": now - timedelta(hours=20)})
    print("seeded", store, IDS)


asyncio.run(main())
