"""pt.595 UI seed — QA mistakes for 9013 (3 warnings + 2 fines today) and TKT-QA595-UI-X (with IT 9001) for "Ask one more approval".
python3 seed595.py  → seed ·  python3 seed595.py --remove  → ALWAYS afterwards."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

IDS = [f"TKT-QA595-UI-M{i}" for i in range(1, 6)] + ["TKT-QA595-UI-X"]


async def remove():
    for t in IDS:
        for col in ("tickets", "ticket_activity", "ticket_comments"):
            await db[col].delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
        await db.approval_requests.delete_many({"ref": t})


async def main():
    await remove()
    if "--remove" in sys.argv:
        print("removed")
        return
    from routes.ticket_mistakes import mistake_types
    code = sorted(await mistake_types())[0]
    now = datetime.now(timezone.utc)
    base = {"description": "QA595 UI", "category": "it_hardware", "type_code": code, "type_name": "QA mistake", "priority": "medium", "is_test": True, "created_by": "9011",
            "created_by_name": "QA-MANAGER (TEST)", "store_id": "BARSHA", "store_name": "BARSHA", "status": "closed", "attachments": [],
            "for_employee": {"employee_id": "9013", "name": "QA-STAFF (TEST)", "store_id": "BARSHA"}}
    dates = [datetime(2026, 10, 2, 8, tzinfo=timezone.utc), datetime(2026, 10, 9, 8, tzinfo=timezone.utc), datetime(2026, 10, 16, 8, tzinfo=timezone.utc), now - timedelta(hours=3), now - timedelta(hours=2)]
    for i, d in enumerate(dates):
        await db.tickets.insert_one({**base, "ticket_id": IDS[i], "title": f"QA595 UI mistake {i + 1}", "created_at": d, "updated_at": d})
    await db.tickets.insert_one({**base, "ticket_id": "TKT-QA595-UI-X", "type_code": "ITH001", "type_name": "PRINTER ISSUE", "for_employee": None, "title": "QA595 UI new laptop",
                                 "status": "assigned", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)", "created_by": "9013", "created_by_name": "QA-STAFF (TEST)",
                                 "approved_at": now, "approved_by": "9011", "approved_by_name": "QA-MANAGER (TEST)", "created_at": now, "updated_at": now})
    print("seeded", IDS)


asyncio.run(main())
