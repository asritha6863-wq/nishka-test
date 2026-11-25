"""pt.599 UI seed — 2 suppliers missing contacts (QA599-UI-1 with an open PO PO-2099-9611, QA599-UI-2 missing only WhatsApp)
+ a scheme report file /app/.qa_tmp/QA599_scheme_check.xlsx (one payment dated today → the check warns).
python3 seed599.py  ·  python3 seed599.py --remove   (always remove after the UI test)"""
import asyncio
import copy
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

SUPS = ["QA599-UI-1", "QA599-UI-2"]


def report(newest_paid: str) -> bytes:
    import io
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["NISHKA JEWELLERY — INSTALLMENT REPORT"])
    ws.append(["Customer", "Scheme Name", "Sale Person", "Inst. Amt.", "Total Amt.", "Paid Amt.", "Bal. Amt.", "Invoice No.", "Status", "Branch Name",
               "Joining Dt.", "Payment Date", "Next Payment Date", "No. of Installment", "Mobile"])
    ws.append(["QA599 CUSTOMER A", "GOLD 11", "", 500, 5500, 1000, 4500, "QA599-INV-1", "Active", "KARAMA", "01/10/2026", "01/11/2026", "01/12/2026", "2/11", "0500000001"])
    ws.append(["QA599 CUSTOMER B", "GOLD 11", "", 300, 3300, 300, 3000, "QA599-INV-2", "Pending", "KARAMA", "20/11/2026", newest_paid, "20/12/2026", "1/11", "0500000002"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def remove():
    await db.proc_suppliers.delete_many({"supplier_id": {"$in": SUPS}})
    await db.proc_purchase_orders.delete_many({"po_id": "QA599-UI-PO"})


async def main():
    await remove()
    if "--remove" in sys.argv:
        print("removed"); return
    await db.proc_suppliers.insert_many([
        {"supplier_id": "QA599-UI-1", "name": "AAA QA599 Supplier One", "name_lc": "aaa qa599 supplier one", "code": "QA5991", "email": "", "phone": "", "is_active": True, "qa": True},
        {"supplier_id": "QA599-UI-2", "name": "AAA QA599 Supplier Two", "name_lc": "aaa qa599 supplier two", "code": "QA5992", "email": "two@qa599.test", "phone": "0501234567", "is_active": True, "qa": True}])
    tpl = await db.proc_purchase_orders.find_one({"status": "issued"}, {"_id": 0})
    po = copy.deepcopy(tpl)
    po.update({"po_id": "QA599-UI-PO", "number": "PO-2099-9611", "supplier_id": "QA599-UI-1", "history": [], "qa": True,
               "supplier": {**(tpl.get("supplier") or {}), "name": "AAA QA599 Supplier One", "email": "", "phone": "", "whatsapp": ""}})
    await db.proc_purchase_orders.insert_one(po)
    from datetime import timedelta
    from helpers.uae_date import uae_now
    open("/app/.qa_tmp/QA599_scheme_check.xlsx", "wb").write(report(uae_now().date().strftime("%d/%m/%Y")))
    print("seeded QA599-UI-1, QA599-UI-2, PO-2099-9611 and /app/.qa_tmp/QA599_scheme_check.xlsx", (uae_now().date() - timedelta(days=1)).isoformat())


asyncio.run(main())
