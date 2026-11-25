"""pt.598 UI seed — PO-2099-9601 (draft, supplier without e-mail / mobile / WhatsApp) and PO-2099-9602 (issued, supplier e-mail bounced).
python3 seed598.py  ·  python3 seed598.py --remove   (always remove after the UI test)"""
import asyncio
import copy
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

POS = {"QA598-UI-D": ("PO-2099-9601", "draft", "QA598-UI-SUP-D"), "QA598-UI-B": ("PO-2099-9602", "issued", "QA598-UI-SUP-B")}


async def remove():
    await db.proc_purchase_orders.delete_many({"po_id": {"$in": list(POS)}})
    await db.proc_suppliers.delete_many({"supplier_id": {"$in": [v[2] for v in POS.values()]}})


async def main():
    await remove()
    if "--remove" in sys.argv:
        print("removed"); return
    tpl = await db.proc_purchase_orders.find_one({"status": "issued", "approval.status": "approved"}, {"_id": 0}) or \
        await db.proc_purchase_orders.find_one({"status": "issued"}, {"_id": 0})
    now = datetime.now(timezone.utc)
    for po_id, (num, status, sid) in POS.items():
        po = copy.deepcopy(tpl)
        bounced = status == "issued"
        sup = {"name": f"QA598 UI Supplier {num[-1]}", "email": "wrong.addr@qa598.test" if bounced else "", "phone": "0501112233" if bounced else "", "whatsapp": ""}
        po.update({"po_id": po_id, "number": num, "status": status, "supplier_id": sid, "history": [], "supplier_whatsapps": [], "qa": True, "payments": [],
                   "supplier": {**(tpl.get("supplier") or {}), **sup}, "supplier_ack": None, "supplier_ack_reminders": [],
                   "supplier_emails": [{"at": now, "to": "wrong.addr@qa598.test", "to_list": ["wrong.addr@qa598.test"], "status": "sent", "by": {"employee_id": "9001", "name": "QA ADMIN"}}] if bounced else []})
        for k in ("issued_at", "issued_by", "email_problem", "payment_due", "emailed_at", "emailed_to", "emailed_status"):
            po.pop(k, None)
        if status == "draft":
            po["approval"] = {**(tpl.get("approval") or {}), "status": "approved"}
        if bounced:
            po.update({"issued_at": now, "issued_by": {"employee_id": "9001", "name": "QA ADMIN"},
                       "email_problem": {"kind": "bounced", "to": "wrong.addr@qa598.test", "reason": "Your message to wrong.addr@qa598.test couldn't be delivered.", "at": now.isoformat()}})
        await db.proc_purchase_orders.insert_one(po)
        await db.proc_suppliers.insert_one({"supplier_id": sid, "name": sup["name"], "name_lc": sup["name"].lower(), "email": sup["email"], "phone": sup["phone"], "qa": True, "is_active": True})
        print("seeded", num, po_id, status)


asyncio.run(main())
