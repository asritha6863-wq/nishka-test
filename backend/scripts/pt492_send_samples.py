"""pt.492 — one-off: send the 3 sample messages (3-days-before, 4-days-after, part-payment alert) to the owner 007 only.
Run with the backend's env and SAFETY_MODE=false. Prints the delivery result per message."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"), override=False)


async def main():
    from database import db
    from routes.otp_auth import _choose_otp_mobile
    from routes.scheme_auto_reminders import _template_plan
    from routes.scheme_part_payments import texts_for
    from routes.whatsapp_nexus import send_template
    from routes.whatsapp_service import send_whatsapp_text
    u = await db.users.find_one({"employee_id": "007"}, {"_id": 0, "password": 0})
    mob, _ = _choose_otp_mobile(u)
    assert mob and mob.replace(" ", "").endswith("0896"), mob
    first = (u.get("name") or "Javeed").split()[0].title()
    row = {"customer_name": first, "scheme_type": "GOLD SAVER", "store_branch": "KARAMA", "first_installment_amount": 200, "next_payment_date": "2026-12-25",
           "crm": {"amount_due": 200}}
    phones = {"KARAMA": "04 000 0000"}
    for kind in ("pre", "post"):
        plan = await _template_plan(row, kind, phones, {})
        res = await send_template(mob, plan["template"], plan["values"])
        print(kind, plan["template"], plan["values"], "→", {k: res.get(k) for k in ("success", "message_id", "error", "suppressed")})
    item = {"invoice_number": "KARIVF-2500000", "customer": "Sample Customer", "store": "KARAMA", "paid": 500.0, "inst": 200.0, "full": 2, "extra": 100.0, "times": 2.5}
    for t in texts_for(first, [item], "2026-11-10"):
        res = await send_whatsapp_text(mob, t, context={"module": "scheme_part_payment", "kind": "scheme_part_payment_sample", "employee_id": "007"})
        print("part →", {k: res.get(k) for k in ("success", "message_id", "error", "suppressed")}, "\n", t)


asyncio.run(main())
