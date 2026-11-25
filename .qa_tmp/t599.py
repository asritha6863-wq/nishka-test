"""pt.599 checks — supplier contact check (list + fill in the row, open POs updated) · scheme report check before saving (nothing written).
QA data only: temp supplier QA599-SUP + temp PO QA599-PO (PO-2099-9599); self-cleaning. The preview upload writes nothing."""
import asyncio
import copy
import io
import re
import sys
from datetime import datetime, timedelta, timezone

import httpx
from openpyxl import Workbook

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
SUP, PO = "QA599-SUP", "QA599-PO"
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def login(c, eid):
    return {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD})).json()["access_token"]}


async def clean():
    await db.proc_suppliers.delete_one({"supplier_id": SUP})
    await db.proc_purchase_orders.delete_one({"po_id": PO})


def report(newest_paid: str) -> bytes:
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


async def suppliers(c, A, S):
    await db.proc_suppliers.insert_one({"supplier_id": SUP, "name": "QA599 Contact Supplier", "name_lc": "qa599 contact supplier", "code": "QA599", "email": "", "phone": "", "is_active": True, "qa": True})
    tpl = await db.proc_purchase_orders.find_one({"status": "issued"}, {"_id": 0})
    po = copy.deepcopy(tpl)
    po.update({"po_id": PO, "number": "PO-2099-9599", "supplier_id": SUP, "history": [], "qa": True, "supplier": {**(tpl.get("supplier") or {}), "name": "QA599 Contact Supplier", "email": "", "phone": "", "whatsapp": ""}})
    await db.proc_purchase_orders.insert_one(po)
    r = await c.get(f"{BASE}/api/procurement/supplier-contacts/missing", headers=A)
    d = r.json()
    row = next((s for s in d.get("suppliers", []) if s["supplier_id"] == SUP), None)
    ok("list shows the supplier with all three missing + its open PO", r.status_code == 200 and row and row["missing"] == ["e-mail", "mobile", "WhatsApp"] and row["open_pos"] == 1 and d["can_edit"], str(row)[:200])
    ok("suppliers with open POs come first", d["suppliers"][0]["open_pos"] >= d["suppliers"][-1]["open_pos"])
    ok("summary counts add up", d["missing"] == len(d["suppliers"]) and d["by_missing"]["e-mail"] == sum(1 for s in d["suppliers"] if "e-mail" in s["missing"]))
    r = await c.put(f"{BASE}/api/procurement/supplier-contacts/{SUP}", headers=S, json={"email": "a@qa599.test"})
    ok("staff cannot fill contacts", r.status_code == 403, r.status_code)
    r = await c.put(f"{BASE}/api/procurement/supplier-contacts/{SUP}", headers=A, json={"email": "not an email"})
    ok("bad e-mail refused", r.status_code == 400, r.text[:120])
    r = await c.put(f"{BASE}/api/procurement/supplier-contacts/{SUP}", headers=A, json={"phone": "123"})
    ok("bad mobile refused", r.status_code == 400 and "mobile" in r.json()["detail"], r.text[:120])
    r = await c.put(f"{BASE}/api/procurement/supplier-contacts/{SUP}", headers=A, json={})
    ok("nothing new refused", r.status_code == 400)
    r = await c.put(f"{BASE}/api/procurement/supplier-contacts/{SUP}", headers=A, json={"email": "sales@qa599.test"})
    j = r.json()
    ok("e-mail only saved — still missing mobile + WhatsApp", r.status_code == 200 and j["supplier"]["missing"] == ["mobile", "WhatsApp"] and j["open_pos_updated"] == 1, j)
    p = await db.proc_purchase_orders.find_one({"po_id": PO})
    ok("open PO got the new e-mail + history", p["supplier"]["email"] == "sales@qa599.test" and p["history"][-1]["action"] == "supplier_contacts")
    r = await c.put(f"{BASE}/api/procurement/supplier-contacts/{SUP}", headers=A, json={"email": "sales@qa599.test", "phone": "050 123 4567", "whatsapp": "+971 55 765 4321"})
    ok("complete now", r.status_code == 200 and r.json()["supplier"]["missing"] == [], r.text[:200])
    r = await c.get(f"{BASE}/api/procurement/supplier-contacts/missing", headers=A)
    ok("no longer in the list", not any(s["supplier_id"] == SUP for s in r.json()["suppliers"]))
    r = await c.get(f"{BASE}/api/procurement/purchase-orders/{PO}", headers=A)
    ok("PO contacts complete", r.json()["supplier_contacts"]["missing"] == [], r.json().get("supplier_contacts"))


async def scheme(c, A):
    from helpers.uae_date import uae_now
    today = uae_now().date()
    yday = (today - timedelta(days=1)).strftime("%d/%m/%Y")
    n_batches = await db.scheme_upload_batches.count_documents({})
    for label, paid, expect_asof, expect_note in (("payment dated today", today.strftime("%d/%m/%Y"), (today - timedelta(days=1)).isoformat(), "upload day"),
                                                  ("payments till yesterday", yday, (today - timedelta(days=1)).isoformat(), None)):
        files = {"file": (f"QA599_{label.replace(' ', '_')}.xlsx", report(paid), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        r = await c.post(f"{BASE}/api/scheme-enrolments/upload?preview=true&uploaded_by=9001", headers=A, files=files)
        d = r.json()
        newest = "-".join(reversed(paid.split("/")))
        ok(f"check ({label}): newest paid date + saved-as-of", r.status_code == 200 and d.get("preview") and d["newest_paid_date"] == newest and d["report_as_of"] == expect_asof
           and d["rows"] == 2 and d["added"] == 2, str(d)[:300])
        ok(f"check ({label}): warning when capped", (any(expect_note in x for x in d["checks"]) if expect_note else not any("upload day" in x for x in d["checks"])), d.get("checks"))
        ok(f"check ({label}): last report shown", "previous" in d and (d["previous"] is None or "report_as_of" in d["previous"]))
    ok("nothing saved by the check", await db.scheme_upload_batches.count_documents({}) == n_batches and not await db.scheme_incentives.find_one({"invoice_number": "QA599-INV-1"}))
    files = {"file": ("QA599.xlsx", report(yday), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = await c.post(f"{BASE}/api/scheme-incentives/upload?preview=true&uploaded_by=9001", headers=A, files=files)
    ok("HR screen upload also checks first", r.status_code == 200 and r.json().get("preview") and r.json()["newest_paid_date"], r.text[:200])


async def main():
    await clean()
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            A, S = await login(c, "9001"), await login(c, "9013")
            for part in (suppliers(c, A, S), scheme(c, A)):
                try:
                    await part
                except Exception as e:  # noqa: BLE001
                    import traceback
                    traceback.print_exc()
                    ok("part crashed", False, repr(e))
    finally:
        await clean()
    print("FAILS:", FAILS)


asyncio.run(main())
