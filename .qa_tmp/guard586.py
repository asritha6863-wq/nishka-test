import asyncio, sys
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
from fastapi import HTTPException
import helpers.db_guard as G
import routes.tickets as T
import routes.ticket_delete as D

async def expect_block(label, coro):
    try:
        await coro; print("NOT BLOCKED ✗", label)
    except HTTPException as e:
        print("blocked ✓", label, "|", e.detail[:70])

async def main():
    c = db.qa_guard_586
    await c.insert_many([{"i": i} for i in range(12)])
    await expect_block("empty-filter delete_many", c.delete_many({}))
    G.PROTECTED.add("qa_guard_586")
    await expect_block("12 rows of a protected collection", c.delete_many({"i": {"$gte": 0}}))
    r = await c.delete_many({"i": {"$lt": 5}}); print("5 rows of a protected collection →", r.deleted_count)
    await expect_block("drop collection", c.drop())
    await expect_block("db.drop_collection", db.drop_collection("qa_guard_586"))
    G.PROTECTED.discard("qa_guard_586")
    await c.delete_many({"i": {"$gte": 0}}); print("left:", await c.count_documents({}))
    await db.tmp_qa586.insert_one({"x": 1}); await db.tmp_qa586.drop(); print("tmp_ drop ok")
    await c.insert_one({"x": 1}); await c.delete_one({"x": 1})
    # test tickets hidden
    base = {"status": "open", "category": "it_hardware", "created_by": "9001", "title": "[TEST] qa", "created_at": "2099-01-01T00:00:00+00:00"}
    await db.tickets.insert_one({**base, "ticket_id": "TEST-2099-00001", "is_test": True})
    n_bg = await db.tickets.count_documents({"status": "open"})
    tok = G.IN_REQUEST.set(True)
    try:
        f_req = await db.tickets.find({"status": "open", "title": "[TEST] qa"}).to_list(5)
        one = await db.tickets.find_one({"ticket_id": "TEST-2099-00001"})
        agg = await db.tickets.aggregate([{"$match": {"title": "[TEST] qa"}}]).to_list(5)
        dist = await db.tickets.distinct("ticket_id", {"title": "[TEST] qa"})
        opt = await db.tickets.find({"$or": [{"is_test": {"$ne": True}}, {"created_by": "9001"}], "title": "[TEST] qa"}).to_list(5)
    finally:
        G.IN_REQUEST.reset(tok)
    f_bg = await db.tickets.find({"title": "[TEST] qa"}).to_list(5)
    n_all = await db.tickets.count_documents({"title": "[TEST] qa"})
    print("request find:", len(f_req), "| by id:", bool(one), "| aggregate:", len(agg), "| distinct:", dist, "| opt-in list:", len(opt), "| background find:", len(f_bg), "| count:", n_all)
    await db.tickets.delete_one({"ticket_id": "TEST-2099-00001"})
    # test number + create as superadmin
    print("next TEST number:", await D.generate_test_number())
    await db.ticket_counters.update_one({"key": f"TEST-2026"}, {"$inc": {"seq": -1}})
asyncio.run(main())
