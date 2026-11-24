"""pt.593 QA seed — TKT-QA593-01 (assigned to QA admin 9001, raised by 9013, store BARSHA). --remove cleans."""
import asyncio
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

TIDS = ["TKT-QA593-01", "TKT-QA593-02"]


async def remove():
    for t in TIDS:
        await db.tickets.delete_many({"ticket_id": t})
        await db.ticket_activity.delete_many({"ticket_id": t})
        await db.ticket_comments.delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
        await db.ticket_confirm_tokens.delete_many({"ticket_id": t})


async def seed():
    await remove()
    now = datetime.now(timezone.utc)
    for t in TIDS:
        await db.tickets.insert_one({
            "ticket_id": t, "ticket_number": t, "title": f"QA593 printer not working ({t})", "description": "QA test ticket for pt.593.",
            "category": "it_hardware", "type_code": "ITH001", "type_name": "PRINTER ISSUE", "priority": "medium", "status": "assigned", "is_test": True,
            "created_by": "9013", "created_by_name": "QA-STAFF (TEST)", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)",
            "routed_to_department": "IT", "department": "IT", "store_id": "BARSHA", "store_name": "BARSHA", "created_at": now, "updated_at": now, "attachments": []})
    print("seeded", TIDS)


if __name__ == "__main__":
    asyncio.run(remove() if "--remove" in sys.argv else seed())
