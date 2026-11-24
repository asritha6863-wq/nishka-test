import asyncio, sys, uuid
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
from routes import procurement_po_docs as d
import routes.email_service as es
import helpers.po_pdf as pp
import routes.procurement as P

PID, NUM = str(uuid.uuid4()), "PO-2099-9584"
async def fake_mail(*a, **k): return {"success": True}
async def fake_sig(po): return {"complete": True}
async def fake_ctx(po, s, with_images=True): return {}
async def fake_link(po, to): return "https://x/ack"
async def fake_nexus(po, phone, text): return "sent"
async def fake_copy(pr): return []
async def fake_team(pr, s): return []
async def fake_contacts(q, active_only=True): return []
async def fake_audit(*a, **k): return None
es.send_email_with_attachments = fake_mail
d.signature_status = fake_sig; d.require_signatures = lambda st, w: None
P.po_pdf_context = fake_ctx; pp.build_po_pdf = lambda ctx: b"%PDF"
d.mint_ack_link = fake_link; d._nexus_send = fake_nexus; d.po_copy_ids = fake_copy
d.alerts.po_team = fake_team; d.alerts._contacts = fake_contacts; P._audit = fake_audit
d._supplier_html = lambda *a, **k: "<p>x</p>"

async def main():
    await db.proc_purchase_orders.insert_one({"po_id": PID, "number": NUM, "status": "issued", "branch": "HO", "lines": [], "history": [], "version": 1,
        "supplier": {"name": "QA-TEST-584 Supplier", "email": "qa584@example.com", "phone": ""}, "supplier_id": "qa-sup-584"})
    try:
        actor = {"employee_id": "9001", "name": "QA"}
        po = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        r1 = await d.send_po_email(po, actor, {}, "qa584@example.com")
        p = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        print("no phone →", r1["whatsapp"], "| stored:", p["supplier_emails"][-1].get("whatsapp"), "| hist:", p["history"][-1]["note"][:80])
        await db.proc_purchase_orders.update_one({"po_id": PID}, {"$set": {"supplier.phone": "+971 50 123 4567"}})
        po = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        await asyncio.sleep(0.01)
        r2 = await d.send_po_email(po, actor, {}, "qa584@example.com")
        p = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        print("phone →", r2["whatsapp"], "| stored:", p["supplier_emails"][-1].get("whatsapp"), "| first still:", p["supplier_emails"][0].get("whatsapp", {}).get("status"), "| wa recs:", len(p.get("supplier_whatsapps") or []))
        r3 = await d.send_po_email(po, actor, {}, "qa584@example.com", wa_nudge=False)
        p = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        print("wa off →", r3.get("whatsapp"), "| stored:", p["supplier_emails"][-1].get("whatsapp"))
    finally:
        await db.proc_purchase_orders.delete_one({"po_id": PID})
        await db.proc_audit.delete_many({"number": NUM})
asyncio.run(main())
