import asyncio, sys, inspect
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
import helpers.db_guard as G
import routes.tickets as T
async def main():
    await db.tickets.insert_one({"ticket_id": "TEST-2099-00007", "is_test": True, "status": "open", "category": "it_hardware", "created_by": "9001", "title": "[TEST] qa total", "created_at": "2099-01-01T00:00:00+00:00"})
    fn = [f for n, f in inspect.getmembers(T) if n == "get_tickets"][0]
    print(inspect.signature(fn))
    tok = G.IN_REQUEST.set(True)
    try:
        r = await fn(viewer_id="9001", created_by="9001", status=None, category=None, assigned_to=None, pending_approval_by=None, skip=0, limit=500) if "worklist" not in str(inspect.signature(fn)) else await fn(viewer_id="9001", created_by="9001", skip=0, limit=500, worklist=False)
        print("rows", len(r["tickets"]), "total", r["total"], "has test", any(t["ticket_id"].startswith("TEST-2099") for t in r["tickets"]))
    finally:
        G.IN_REQUEST.reset(tok)
        await db.tickets.delete_one({"ticket_id": "TEST-2099-00007"})
asyncio.run(main())
