"""pt.605 UI seed — temp staff QA605U (HAMDAN) with 5 mistake tickets 27–30/11/2026 (IT + Finance Cash / Card pair counted once,
4 counted, the 4th fined AED 50). mistake_alert is pre-set so the hourly job never messages anyone. `--remove` cleans up."""
import asyncio
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402


async def main():
    await db.tickets.delete_many({"ticket_id": {"$regex": "^QA605U-"}})
    await db.users.delete_many({"employee_id": "QA605U"})
    if "--remove" in sys.argv:
        print("removed")
        return
    await db.users.insert_one({"employee_id": "QA605U", "name": "QA605 UI STAFF", "is_active": True, "role": "employee", "designation": "QA SEED", "branch_id": "HAMDAN"})
    base = {"status": "resolved", "store_id": "HAMDAN", "for_employee": {"employee_id": "QA605U", "name": "QA605 UI STAFF", "store_id": "HAMDAN"}, "created_by": "QA605U",
            "mistake_alert": {"state": "qa-seed"}}
    rows = [("T1", "ITH017", "JewelStep payment-mode correction", (27, 6)), ("T2", "FIN009", "Wrong Cash / Card / Tabby entry (payment mode)", (27, 8)),
            ("T3", "FIN005", "Card swiping machine error", (28, 6)), ("T4", "FIN001", "VAT invoice correction", (29, 6)), ("T5", "ITH016", "ERP / JewelStep data issue", (30, 6))]
    await db.tickets.insert_many([{**base, "ticket_id": f"QA605U-{t}", "type_code": c, "type_name": n, "title": f"QA605 {n}",
                                   "created_at": datetime(2026, 11, d, h, 0, tzinfo=timezone.utc)} for t, c, n, (d, h) in rows])
    print("seeded QA605U + 5 tickets")


asyncio.run(main())
