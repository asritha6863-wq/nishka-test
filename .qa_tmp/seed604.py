"""pt.604 UI seed — temp staff QA604UA / QA604UB on one mobile (+971500000614) for the Shared mobiles screens. `--remove` cleans up."""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

IDS = ["QA604UA", "QA604UB"]


async def main():
    await db.users.delete_many({"employee_id": {"$in": IDS}})
    await db.audit_log.delete_many({"action": "shared_mobile_switch_off", "details": {"$regex": "QA604U"}})
    if "--remove" in sys.argv:
        print("removed")
        return
    base = {"is_active": True, "role": "employee", "designation": "QA SEED", "department": "QA", "branch_id": "HO"}
    await db.users.insert_many([{**base, "employee_id": "QA604UA", "name": "QA604 UI ALPHA", "official_mobile": "0500000614"},
                                {**base, "employee_id": "QA604UB", "name": "QA604 UI BRAVO", "mobile_number": "0500000614"}])
    print("seeded QA604UA + QA604UB on +971500000614")


asyncio.run(main())
