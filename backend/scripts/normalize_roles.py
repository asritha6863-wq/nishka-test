"""
One-time fix: normalize uppercase user.role values to lowercase.

Several user records stored role as "EMPLOYEE"/"MANAGER"/"DIRECTOR" (uppercase),
which broke get_my_modules RBAC lookups (keyed lowercase) -> the user saw ZERO
modules, and rush-alert recipient matching ({"role": "manager"}) skipped them.
The whole system uses lowercase role keys, so we align the anomalous records.
"""
import asyncio
import os
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")


async def main():
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ["DB_NAME"]]

    cursor = db.users.find({}, {"_id": 1, "employee_id": 1, "name": 1, "role": 1})
    changed = []
    async for u in cursor:
        role = u.get("role")
        if isinstance(role, str) and role != role.lower():
            await db.users.update_one({"_id": u["_id"]}, {"$set": {"role": role.lower()}})
            changed.append(f"{u.get('employee_id')} ({u.get('name')}): {role} -> {role.lower()}")

    print(f"Normalized {len(changed)} user role(s):")
    for c in changed:
        print("  -", c)
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
