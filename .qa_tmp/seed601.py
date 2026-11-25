"""pt.601 UI seed — temp employee QA601U ('QA601 NEW JOINER') to copy access onto in Permission Center.
python3 seed601.py  ·  python3 seed601.py --remove   (removes the user, their overrides / pages and takes QA601U out of every Procurement + Travel list)"""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

T = "QA601U"


async def remove():
    await db.users.delete_one({"employee_id": T})
    await db.user_rbac_overrides.delete_one({"employee_id": T})
    await db.proc_page_access.delete_one({"employee_id": T})
    for coll in ("proc_settings", "travel_settings"):
        doc = await db[coll].find_one({"key": "main"}, {"_id": 0}) or {}
        upd = {k: [x for x in v if str(x) != T] for k, v in doc.items() if isinstance(v, list) and T in [str(x) for x in v]}
        rv = doc.get("request_viewers")
        if isinstance(rv, dict) and any(T in [str(x) for x in ids or []] for ids in rv.values()):
            upd["request_viewers"] = {c: [x for x in ids or [] if str(x) != T] for c, ids in rv.items()}
        if upd:
            await db[coll].update_one({"key": "main"}, {"$set": upd})
            print("cleaned", coll, list(upd))


async def main():
    await remove()
    if "--remove" in sys.argv:
        print("removed"); return
    tpl = await db.users.find_one({"employee_id": "9013"}, {"_id": 0})
    u = {**tpl, "employee_id": T, "name": "QA601 NEW JOINER", "portal_access": []}
    for k in ("mobile", "phone", "whatsapp_number", "email", "official_email", "personal_email"):
        u.pop(k, None)
    await db.users.insert_one(u)
    print("seeded", T)


asyncio.run(main())
