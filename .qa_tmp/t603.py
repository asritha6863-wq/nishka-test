"""pt.603 — (1) one WhatsApp per mobile number even when several staff records share it, (2) a repeat ACCEPT tells nobody again,
(3) the ack page blocks a double tap, (4) supplier reminder e-mails CC the creator + requester + requesting department,
(5) the 'no confirmation' escalation reaches the department too (ONE e-mail To creator + requester). All sends faked; self-cleaning."""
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
    from routes.procurement import get_settings
    PID = "QA603-PO"
    await db.proc_purchase_orders.delete_one({"po_id": PID})
    tpl = await db.proc_purchase_orders.find_one({"number": "PO-2026-0007"}, {"_id": 0})
    po = copy.deepcopy(tpl)
    po.update({"po_id": PID, "number": "PO-2099-9603X", "history": [], "qa": True, "created_by": {"employee_id": "007", "name": "JAVEED"},
               "supplier_ack": None, "supplier_ack_history": [], "supplier_ack_reminders": [], "supplier_ack_escalated": None, "status": "issued",
               "supplier_emails": [{"at": "2026-01-01T06:00:00+00:00", "to": "qa-supplier@example.com", "status": "sent", "by": {"employee_id": "019", "name": "MANZOOR"}}]})
    po["supplier"] = {**(po.get("supplier") or {}), "email": "qa-supplier@example.com", "whatsapp": "971500000603", "phone": "971500000603"}
    await db.proc_purchase_orders.insert_one(dict(po))
    mails, was, bells, att = [], [], [], []

    async def fake_mail(to, subject, html, cc=None, inline_images=None):
        mails.append((to, cc, subject))
        return {"success": True}

    async def fake_att(to, subject, html, attachments, cc=None):
        att.append((to, cc, subject, html))
        return {"success": True}

    async def fake_wa(mobile, text, context=None):
        was.append((mobile, (context or {}).get("employee_id"), (context or {}).get("kind")))
        return {"success": True}

    async def fake_bells(ids, *a, **k):
        bells.extend(ids)
    saved = (es.send_email, es.send_email_with_attachments, ws.send_whatsapp_text, alerts.create_bulk_notifications)
    es.send_email, es.send_email_with_attachments, ws.send_whatsapp_text, alerts.create_bulk_notifications = fake_mail, fake_att, fake_wa, fake_bells
    try:
        settings = await get_settings()
        # 1 — three staff records on one mobile (002 · 007 · superadmin share it in this data)
        trio = await alerts._contacts({"employee_id": {"$in": ["002", "007", "superadmin"]}})
        same = {p["mobile"] for p in trio}
        ok("fixture: 3 records share one mobile", len(trio) == 3 and len(same) == 1, [(p["employee_id"], p["mobile"]) for p in trio])
        rows = await alerts._dispatch(kind="qa603", pr={"pr_id": "QA603-PR", "number": "QA603"}, people=trio, wa_text="QA603 hello", subject="QA603", html="<p>x</p>",
                                      settings=settings, notif_title="QA603", notif_type="qa603", email=False)
        ok("ONE WhatsApp to the shared mobile", len([w for w in was if w[2] == "qa603"]) == 1, was)
        ok("the other two are logged 'sent once'", sum(1 for r in rows if "sent once" in str(r["whatsapp"])) == 2, rows)
        ok("bell still reaches all three records", len([b for b in bells if b in ("002", "007", "superadmin")]) == 3, bells)
        # 2 — repeat ACCEPT
        was.clear(); mails.clear(); bells.clear()
        await pd.apply_supplier_ack(po, "confirm", "QA Supplier", None, "", source="link")
        first_wa, first_mail = len(was), len(mails)
        ok("first acceptance notifies (1 e-mail + WhatsApps)", first_mail == 1 and first_wa >= 1, (mails, was))
        ok("first acceptance: no mobile messaged twice", len({w[0] for w in was}) == len(was), was)
        fresh = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        for _ in range(2):   # supplier taps ACCEPT twice more / refreshes the page
            fresh = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
            await pd.apply_supplier_ack(fresh, "confirm", "QA Supplier", None, "", source="link")
        ok("repeat ACCEPT x2 sends nothing more", len(was) == first_wa and len(mails) == first_mail, (len(was), len(mails)))
        fresh = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0})
        reps = [h for h in fresh.get("history") or [] if h.get("action") == "supplier_repeat"]
        ok("repeats recorded on the PO history", len(reps) == 2 and "nobody re-notified" in reps[0].get("note", ""), reps)
        ok("acceptance recorded once", len(fresh.get("supplier_ack_history") or []) == 1, fresh.get("supplier_ack_history"))
        await pd.apply_supplier_ack(fresh, "query", "QA Supplier", None, "QA603 the amount differs", source="link")
        ok("a real change (query) still notifies", len(mails) == first_mail + 1, len(mails))
        # 3 — double tap on the page
        page = pd._ack_page("t", "<form method='post'><button>x</button></form>").body.decode()
        ok("ack page blocks a second submit", "dataset.sent" in page and "preventDefault" in page)
        # 4 — reminder e-mail CC
        await db.proc_purchase_orders.update_one({"po_id": PID}, {"$set": {"supplier_ack": None}})
        fresh = await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0, "history": 0})
        cc_people = await pd.chase_cc_people(fresh)
        cids = [p["employee_id"] for p in cc_people]
        ok("chase copies creator 007 + requester 213 + dept 064 / 005", all(i in cids for i in ("007", "213", "064", "005")), cids)
        was.clear()
        rec = await pd.send_ack_reminder(fresh, {**settings, "ack_chase_email": True, "ack_chase_whatsapp": True}, by="qa")
        ok("reminder e-mail went once to the supplier", len(att) == 1 and att[0][0], att)
        emails = {p["employee_id"]: p.get("email") for p in cc_people}
        if att:
            cc = att[0][1] or []
            ok("reminder CC = creator + requester + department", all(emails[i] in cc for i in ("007", "213", "064", "005") if emails.get(i)), (cc, emails))
            ok("e-mail footer names who is copied", "copied to" in att[0][3], "")
        ok("reminder record keeps cc + names", rec.get("cc") and len(rec.get("cc_names") or []) == len(rec["cc"]), rec)
        ok("WhatsApp chase only to the supplier (department not spammed)", [w[2] for w in was] == ["supplier_ack_chase"], was)
        hist = (await db.proc_purchase_orders.find_one({"po_id": PID}, {"_id": 0, "history": 1}))["history"]
        ok("PO history shows the cc", any(h.get("action") == "supplier_ack_reminder" and "(cc " in (h.get("note") or "") for h in hist), hist[-1:])
        # 5 — escalation
        mails.clear(); was.clear()
        esc = await pd.escalate_ack(fresh, settings, 3)
        ids = [p["employee_id"] for p in esc["people"]]
        ok("escalation reaches the department + creator + requester", all(i in ids for i in ("007", "213", "064", "005")), ids)
        ok("escalation = ONE e-mail", len(mails) == 1, mails)
        if mails:
            to, cc, subj = mails[0]
            em = {p["employee_id"]: p.get("email") for p in await alerts._contacts({"employee_id": {"$in": ids}})}
            ok("escalation To = creator + requester", set(to) == {em[i] for i in ("007", "213") if em.get(i)}, (to,))
            ok("escalation CC has the department", em.get("064") in (cc or []) and em.get("005") in (cc or []), cc)
        ok("escalation: no mobile messaged twice", len({w[0] for w in was}) == len(was), was)
    finally:
        es.send_email, es.send_email_with_attachments, ws.send_whatsapp_text, alerts.create_bulk_notifications = saved
        await db.proc_purchase_orders.delete_one({"po_id": PID})
        await db.proc_notify_log.delete_many({"$or": [{"po_id": PID}, {"pr_id": "QA603-PR"}]})
        await db.audit_logs.delete_many({"entity_id": PID})
    print("FAILS:", FAILS)


asyncio.run(main())
