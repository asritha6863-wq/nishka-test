import asyncio, sys, uuid
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
from routes import procurement_inbox as I
from routes import procurement_po_docs as d

PID, NUM = str(uuid.uuid4()), "PO-2099-9582"
sent = []
async def _noop(*a, **k): sent.append(a[:1]); return None
d.alerts.notify_people = _noop if hasattr(d.alerts, "notify_people") else None

async def main():
    # silence buyer-side notifications for this check
    orig_people = d.ack_people
    async def _none(*a, **k): return []
    d.ack_people = _none
    async def _cls(po, s, t):
        return {"intent": "confirm", "how": "rule", "delivery_date": "2026-11-30", "summary": "We confirm the order"}
    I.classify = _cls
    await db.proc_purchase_orders.insert_one({"po_id": PID, "number": NUM, "status": "issued", "branch": "HO", "lines": [], "history": [],
        "supplier": {"name": "QA-TEST-582 Supplier inbox", "email": "qa582@example.com"},
        "supplier_ack": {"status": "query", "at": "2026-11-23T09:00:00+00:00", "name": "x", "source": "link"}})
    try:
        r1 = await I.handle_mail({"subject": f"RE: {NUM}", "sender": "qa582@example.com", "sender_name": "QA", "text": "ok confirmed", "received": "2026-11-23T08:40:56Z"})
        p = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        print("older mail →", r1["status"], "| ack still", p["supplier_ack"]["status"], "| hist", p["history"][-1]["note"][:90] if p["history"] else None)
        r2 = await I.handle_mail({"subject": f"RE: {NUM}", "sender": "qa582@example.com", "sender_name": "QA", "text": "ok confirmed", "received": "2026-11-23T10:15:00Z"})
        p = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        a = p["supplier_ack"]
        print("newer mail →", r2["status"], "| ack", a["status"], a["source"], a["at"], "| updated_at", p.get("updated_at"))
        print("fresh(7d old)", I._fresh("2026-11-16T08:00:00Z"))
    finally:
        await db.proc_purchase_orders.delete_one({"po_id": PID})
        await db.proc_audit.delete_many({"po_id": PID}) if "proc_audit" in await db.list_collection_names() else None
        d.ack_people = orig_people
asyncio.run(main())
