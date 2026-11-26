"""pt.602 — supplier accepted / query e-mail: ONE mail, To = PO creator + requester, CC = the requesting department (line manager / HOD,
department head, category & dept heads), Vibin, the PO sender and the procurement team. WhatsApp / bells per person (faked here).
Temp PO QA602-PO copied from a real bill PO (PR-2026-0164 in preview); self-cleaning."""
import asyncio
import copy
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def main():
    import routes.email_service as es
    import routes.procurement_alerts as alerts
    import routes.whatsapp_service as ws
    from routes import procurement_po_docs as pd
    await db.proc_purchase_orders.delete_one({"po_id": "QA602-PO"})
    tpl = await db.proc_purchase_orders.find_one({"number": "PO-2026-0007"}, {"_id": 0})
    po = copy.deepcopy(tpl)
    po.update({"po_id": "QA602-PO", "number": "PO-2099-9602X", "history": [], "qa": True, "created_by": {"employee_id": "007", "name": "JAVEED"}, "supplier_ack": None})
    await db.proc_purchase_orders.insert_one(dict(po))
    mails, was, bells = [], [], []

    async def fake_mail(to, subject, html, cc=None, inline_images=None):
        mails.append((to, cc, subject))
        return {"success": True}

    async def fake_wa(mobile, text, context=None):
        was.append(context.get("employee_id"))
        return {"success": True}

    async def fake_bells(ids, *a, **k):
        bells.extend(ids)
    saved = (es.send_email, ws.send_whatsapp_text, alerts.create_bulk_notifications)
    es.send_email, ws.send_whatsapp_text, alerts.create_bulk_notifications = fake_mail, fake_wa, fake_bells
    try:
        settings = await (__import__("routes.procurement", fromlist=["get_settings"]).get_settings())
        people = await pd.ack_people(po, settings)
        ids = [p["employee_id"] for p in people]
        ok("requesting department is told (line manager 064 + dept / category head 005)", "064" in ids and "005" in ids and "213" in ids and "007" in ids, ids)
        await pd.apply_supplier_ack(po, "confirm", "QA Supplier", None, "", source="link")
    finally:
        es.send_email, ws.send_whatsapp_text, alerts.create_bulk_notifications = saved
    ok("ONE e-mail", len(mails) == 1, mails)
    if mails:
        to, cc, subj = mails[0]
        emails = {p["employee_id"]: p.get("email") for p in people}
        ok("To = creator + requester", set(to) == {e for k, e in emails.items() if k in ("007", "213") and e}, (to, emails.get("007"), emails.get("213")))
        ok("CC = everyone else told (incl. the department)", emails.get("064") in (cc or []) and emails.get("005") in (cc or []) and not set(to) & set(cc or []), cc)
        ok("subject", "Supplier accepted" in subj, subj)
    ok("WhatsApp + bell still per person", set(was) <= set(ids) and len(set(bells)) == len(set(ids)), (was, bells))
    log = await db.proc_notify_log.find_one({"po_id": "QA602-PO"}, sort=[("at", -1)])
    ok("log shows to / cc per person", log and all(r["email"].endswith("(to)") or r["email"].endswith("(cc)") or r["email"] == "no email" for r in log["recipients"]), log and log["recipients"][:3])
    await db.proc_purchase_orders.delete_one({"po_id": "QA602-PO"})
    await db.proc_notify_log.delete_many({"po_id": "QA602-PO"})
    print("FAILS:", FAILS)


asyncio.run(main())
