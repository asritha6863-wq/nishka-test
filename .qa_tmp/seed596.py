"""pt.596 UI seed — TKT-QA596-UI-X (with IT 9001, ask several approvers) · TKT-QA596-UI-H (waiting 80 h → store head stage) ·
TKT-QA596-UI-E (escalated to Javeed, stays open). All raised by QA 9013 at BARSHA.
python3 seed596.py  → seed ·  python3 seed596.py --remove  → ALWAYS afterwards (only these exact QA ticket ids are touched)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

IDS = ["TKT-QA596-UI-X", "TKT-QA596-UI-H", "TKT-QA596-UI-E"]


async def remove():
    for t in IDS:
        for col in ("tickets", "ticket_activity", "ticket_comments", "ticket_confirm_tokens", "ticket_confirm_fines"):
            await db[col].delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
        await db.approval_requests.delete_many({"ref": t})


async def main():
    await remove()
    if "--remove" in sys.argv:
        print("removed")
        return
    now = datetime.now(timezone.utc)
    base = {"description": "QA596 UI", "category": "it_hardware", "type_code": "ITH001", "type_name": "PRINTER ISSUE", "priority": "medium", "is_test": True, "attachments": [],
            "created_by": "9013", "created_by_name": "QA-STAFF (TEST)", "store_id": "BARSHA", "store_name": "BARSHA", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)",
            "approved_at": now - timedelta(days=8), "approved_by": "9011", "approved_by_name": "QA-MANAGER (TEST)", "created_at": now - timedelta(days=8), "updated_at": now}
    await db.tickets.insert_one({**base, "ticket_id": IDS[0], "title": "QA596 UI costly laptop", "status": "assigned"})
    done = {"resolved_by": "9001", "resolved_by_name": "QA-ADMIN (TEST)", "resolution_notes": "Printer driver reinstalled", "status": "pending_confirmation"}
    await db.tickets.insert_one({**base, **done, "ticket_id": IDS[1], "title": "QA596 UI printer (store head stage)", "resolved_at": now - timedelta(hours=80),
                                 "confirm_mail_stages": {"first": now.isoformat(), "store2": now.isoformat(), "store3": now.isoformat(), "head1": now.isoformat()}})
    await db.tickets.insert_one({**base, **done, "ticket_id": IDS[2], "title": "QA596 UI printer (escalated)", "resolved_at": now - timedelta(hours=160),
                                 "confirm_mail_stages": {k: now.isoformat() for k in ("first", "store2", "store3", "head1", "head2", "head3", "escalate")}})
    print("seeded", IDS)


asyncio.run(main())
