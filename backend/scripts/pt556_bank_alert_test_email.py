"""pt.556 — sends ONE real TEST bank-mismatch alert to the bank-alert address(es) through the live alert code (owner asked for one test e-mail).
Fake supplier card + fake invoice (nothing is read from or written to the database). Run: cd /app/backend && python3 scripts/pt556_bank_alert_test_email.py"""
import asyncio
import os
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
os.environ["SAFETY_MODE"] = "false"   # this script only
from routes import procurement as P  # noqa: E402
from routes import procurement_bankcheck as BC  # noqa: E402


async def main():
    async def fake_card(_sid):
        return {"supplier_id": "TEST", "name": "TEST SUPPLIER (not real)", "bank_name": "State Bank of India", "bank_account": "62456097398", "bank_ifsc": "SBIN0020633"}
    BC._card = fake_card
    sent = {}

    class _Inv:
        async def update_one(self, _q, upd):
            sent.update(upd["$set"]["bank_alert"])
    BC.db = type("D", (), {"proc_invoices": _Inv()})()
    inv = {"inv_id": "TEST", "number": "TEST — please ignore", "supplier_id": "TEST", "supplier_name": "TEST SUPPLIER (not real)", "supplier_invoice_no": "TEST-001",
           "pr_number": "TEST", "currency": "USD", "total": 1.00, "bank_on_bill": {"bank_name": "HDFC Bank", "bank_account": "50100999888", "bank_ifsc": "HDFC0001234"}}
    await BC.alert_mismatch(inv, await P.get_settings())
    print(sent)


asyncio.run(main())
