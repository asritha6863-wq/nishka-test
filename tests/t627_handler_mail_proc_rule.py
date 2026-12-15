"""pt.627 — (1) 'Send to Procurement' only on tickets where something can be bought: IT, gold, diamond, marketing, and (007 only)
maintenance / general inventory — never on HR, Finance, Operations, Investment or General tickets, for anyone.
(2) The person a ticket lands on gets an e-mail with the WhatsApp + bell, then a reminder e-mail every 24 hours until they react
(anything they do on the ticket in the app or the portal, or 'Checking now' in the e-mail).
NOTHING IS DELETED and no real ticket or person is written to: the sending code runs in-process on in-memory collections with every
send faked; over HTTP only the QA tickets TKT-QA627-HR / -MV / -PG are used (put back at the start, closed at the end).
Run:  nohup python3 /app/tests/t627_handler_mail_proc_rule.py > /tmp/t627.log 2>&1 &   (~2 min; alone)."""
import asyncio
import copy
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/627_", u.ok
API = BASE + "/api"
MemCol, MemDb, login = t5.MemCol, t5.MemDb, t5.login
START = datetime.now(timezone.utc).replace(tzinfo=None)
HR, MV, PG = "TKT-QA627-HR", "TKT-QA627-MV", "TKT-QA627-PG"
TICKETS = [HR, MV, PG]
QA = ["9001", "9011", "9012", "9013"]
NAMES = {"110": "JIJI SAJITHA", "019": "AHAMMED MANZOOR", "064": "KEERTHI MOHAN"}
MAILS = {"110": "jiji@example.com", "019": "manzoor@example.com", "064": None}
BODIES = {}


def seed():
    now = datetime.now(timezone.utc)
    for tid, title in ((HR, "QA627 could not save targets"), (MV, "QA627 moved to someone else"), (PG, "QA627 the page behind the button")):
        d = t5.ticket_doc(tid, title, status="assigned", category="hr_admin", type_code="HRA999", type_name="Other HR issue (specify)", routed_to_department="HR Department",
                          department="HR Department", assigned_to="9011", assigned_to_name="QA-MANAGER (TEST)", assigned_by="9001", assigned_at=now - timedelta(seconds=5),
                          approved_at=now - timedelta(seconds=5), is_test=True, qa="t627")
        db.tickets.replace_one({"ticket_id": tid}, d, upsert=True)


def mt(tid, handler="110", hours=30.0, **kw):
    """A made-up ticket for the in-memory parts — with `handler` for `hours`."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    return {"ticket_id": tid, "ticket_number": tid, "title": f"{tid} card machine", "description": "The card machine shows the wrong name.", "category": "hr_admin", "type_code": "HRA999",
            "type_name": "Other HR issue (specify)", "priority": "high", "status": "assigned", "store_id": "KARAMA", "store_name": "KARAMA", "created_by": "034", "created_by_name": "RAISER NAME",
            "assigned_to": handler, "assigned_to_name": NAMES.get(handler), "assigned_at": since, "approved_at": None, "created_at": since - timedelta(hours=2), "emergency": False,
            "emergency_due": None, **kw}


def act(tid, by, action, hours_ago, **kw):
    return {"log_id": f"{tid}-{action}-{by}", "ticket_id": tid, "action": action, "performed_by": by, "performed_by_name": by, "details": action,
            "created_at": datetime.now(timezone.utc) - timedelta(hours=hours_ago), **kw}


def strip(log):
    return [{k: v for k, v in e.items() if k not in ("at", "whatsapp")} for e in log or []]   # pt.628 — the first entry also keeps how the WhatsApp went


# ───────────────────────── 1 · who has 'Send to Procurement' — and on which tickets ─────────────────────────
async def rule_part():
    from routes import tickets as TK
    hr = {"ticket_id": "TKT-SIM-46", "category": "hr_admin", "routed_to_department": "HR Department", "assigned_to": "110", "status": "in_progress", "created_by": "034"}
    who = {e: await TK.can_send_to_procurement(hr, e) for e in ("007", "110", "107", "003", "005", "006", "019", "113", "9001", "superadmin")}
    ok("the owner's case (an HR ticket with Jiji, opened by 007): nobody has 'Send to Procurement' — not 007, not Jiji, not HR, not IT, not Super Admin",
       not any(who.values()) and TK.proc_ticket(hr) is False, who)
    kinds = {c: TK.proc_ticket({"category": c}) for c in ("it_hardware", "it_software", "inventory_gold", "inventory_diamond", "marketing", "maintenance", "inventory_general",
                                                         "hr_admin", "finance", "operations", "investment", "general", "new_sim_card/e_sim", "", None)}
    ok("which tickets can be sent to Procurement at all: IT, gold, diamond, marketing, maintenance, general inventory — not HR, Finance, Operations, Investment, General",
       kinds == {"it_hardware": True, "it_software": True, "inventory_gold": True, "inventory_diamond": True, "marketing": True, "maintenance": True, "inventory_general": True,
                 "hr_admin": False, "finance": False, "operations": False, "investment": False, "general": False, "new_sim_card/e_sim": False, "": False, None: False}, kinds)

    async def can(cat, dept, assigned):
        tk = {"category": cat, "routed_to_department": dept, "assigned_to": assigned, "status": "assigned", "created_by": "034"}
        return sorted([e for e in ("003", "005", "006", "007", "019", "058", "081", "105", "110", "113", "9001") if await TK.can_send_to_procurement(tk, e)])
    got = {c: await can(c, d, a) for c, d, a in (("maintenance", "Maintenance Department", "105"), ("inventory_general", "Inventory Department", "006"), ("inventory_gold", "Inventory Department", "058"),
                                                 ("inventory_diamond", "Inventory Department", "114"), ("marketing", "Marketing Department", "064"), ("it_software", "IT Department", "019"),
                                                 ("finance", "Finance Department", "081"), ("general", "General Support", "110"), ("operations", "Operations Department", "110"))}
    ok("maintenance: 007 only (not the person handling it) · marketing: Nithin + 007 · IT: the IT team + 007 · Finance / General / Operations: nobody · gold / diamond / general inventory: nobody "
       "straight away — Vibin approves the purchase on the ticket, then the person in Procurement who has it raises the request (pt.650, covered by t650)",
       got == {"maintenance": ["007"], "inventory_general": [], "inventory_gold": [], "inventory_diamond": [], "marketing": ["005", "007"],
               "it_software": ["007", "019", "113", "9001"], "finance": [], "general": [], "operations": []}, got)


def rule_http(Ad, Mg):
    body = {"description": "QA627 nothing to buy", "qty": 1, "est_unit_price": 100}
    flags = {k: (requests.get(f"{API}/tickets/{HR}", headers=h, timeout=120).json().get("ticket") or {}).get("can_send_to_procurement") for k, h in (("super admin", Ad), ("handler", Mg))}
    r = {k: requests.post(f"{API}/tickets/{HR}/send-to-procurement", headers=h, json=body, timeout=120) for k, h in (("super admin", Ad), ("handler", Mg))}
    ok("over the API, an HR ticket: the ticket says 'no button' to a Super Admin and to its handler, and sending is refused (403 'This kind of ticket cannot be sent to Procurement') — no request is made",
       flags == {"super admin": False, "handler": False} and all(v.status_code == 403 and v.json()["detail"] == "This kind of ticket cannot be sent to Procurement" for v in r.values())
       and db.proc_requisitions.count_documents({"ticket_id": {"$in": TICKETS}}) == 0 and db.tickets.find_one({"ticket_id": HR})["status"] == "assigned",
       (flags, {k: (v.status_code, v.text[:120]) for k, v in r.items()}))


# ───────────────────────── 2 · the handler's e-mail and the 24-hourly reminders — all in memory, every send faked ─────────────────────────
async def mail_part():
    from database import db as adb
    from routes import approval_engine as AE, email_service, procurement_alerts as PA, ticket_escalation as te, ticket_handler_mail as HM, whatsapp_service
    tk, acts, cmts, toks, notes = MemCol(), MemCol(), MemCol(), MemCol(), MemCol()
    mem = {"tickets": tk, "ticket_activity": acts, "ticket_comments": cmts, "ticket_handler_tokens": toks}
    real = (te.db, HM.db, te.create_notification, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email, HM.engine_settings, PA._contacts, os.environ.get("SAFETY_MODE"))
    te.db, HM.db = MemDb(adb, mem), MemDb(adb, mem)
    sent = {"wa": [], "mail": [], "mail_ok": True}

    async def bell(**kw):
        notes.rows.append(kw)

    async def contacts(q, active_only=True):
        eid = str(q.get("employee_id"))
        return [{"employee_id": eid, "name": NAMES.get(eid, eid), "role": "hr", "mobile": "+971500000627", "email": MAILS.get(eid)}]

    async def wa(mobile, text, **kw):
        sent["wa"].append((mobile, text))
        return {"success": True}

    async def mail(to, subject, body, **kw):
        sent["mail"].append((to, subject, body))
        return {"success": True} if sent["mail_ok"] else {"success": False, "error": "SMTP auth: authentication failed"}

    async def person(eid):
        return {"employee_id": eid, "name": NAMES.get(eid, eid), "mobile": "+971500000627", "email": MAILS.get(eid), "test": False}

    def row(tid):
        return next(r for r in tk.rows if r["ticket_id"] == tid)

    def reset(*docs):
        for c in (tk, acts, cmts, toks, notes):
            c.rows.clear()
        tk.rows.extend(copy.deepcopy(list(docs)))
        sent["wa"].clear()
        sent["mail"].clear()

    def older(tid, hours):
        """One more day has passed: every date of the ticket moves back."""
        r, d = row(tid), timedelta(hours=hours)
        for k in ("assigned_at", "created_at"):
            r[k] -= d
        r["handler_mail"]["last_at"] -= d
        for a in acts.rows:
            if a["ticket_id"] == tid:
                a["created_at"] -= d
    try:
        whatsapp_service.send_whatsapp_text, email_service.send_email, AE._person, te.create_notification, PA._contacts = wa, mail, person, bell, contacts

        # a · a new ticket lands on the handler
        t1 = mt("TKT-M1", hours=0)
        reset(t1)
        rows = await te.notify_assigned(t1, "110")
        to, subject, body = (sent["mail"] or [(None, "", "")])[0]
        BODIES["first"] = body
        link = (re.findall(r"href='([^']*/api/ticket-handler/link/[^']+)'", body) or [""])[0]
        raw = link.rsplit("/", 1)[-1]
        ok("a new ticket lands on its handler: ONE e-mail to them, with the WhatsApp and the app bell — '[Nishka One] 🎫 New ticket assigned to you · TKT-M1'",
           len(sent["mail"]) == 1 and to == ["jiji@example.com"] and subject == "[Nishka One] 🎫 New ticket assigned to you · TKT-M1" and len(sent["wa"]) == 1
           and rows[0]["whatsapp"] == "sent" and rows[0]["email"] == "sent" and len([n for n in notes.rows if n["recipient_employee_id"] == "110" and n["notification_type"] == "ticket_assigned"]) == 1,
           (subject, to, rows))
        ok("…the e-mail names the ticket, the store, what it is about, who raised it; has '✓ Checking now' and 'Open the ticket'; and says a reminder comes every 24 hours until they reply",
           all(x in body for x in ("TKT-M1 card machine", "KARAMA", "Other HR issue (specify)", "RAISER NAME", "HIGH", "✓ Checking now", "Open the ticket", "/tickets/TKT-M1",
                                   "Until then a reminder comes every 24 hours", "RAISER NAME raised it at KARAMA. It is with you now.")) and bool(raw), body[:300])
        ok("…the button's link is kept hashed, for that ticket and that person only", len(toks.rows) == 1 and toks.rows[0]["ticket_id"] == "TKT-M1" and toks.rows[0]["employee_id"] == "110"
           and toks.rows[0]["token_hash"] == HM._hash(raw) and raw not in str(toks.rows) and toks.rows[0]["used_at"] is None, toks.rows)
        hm = row("TKT-M1").get("handler_mail") or {}
        ok("…the ticket keeps what went (first e-mail: sent) and its Activity says 'JIJI SAJITHA notified (WhatsApp sent + in-app) · E-mail: Sent'",
           hm.get("to") == "110" and hm.get("n") == 0 and strip(hm.get("log")) == [{"why": "first", "email": "sent"}]
           and [a["details"] for a in acts.rows if a["action"] == "assignee_notified"] == ["JIJI SAJITHA notified (WhatsApp sent + in-app) · E-mail: Sent"], (hm, [a["details"] for a in acts.rows]))
        t2 = mt("TKT-M2", hours=0, emergency=True, emergency_due=(datetime.now(timezone.utc) + timedelta(hours=24)).isoformat())
        reset(t2)
        await te.notify_assigned(t2, "110")
        ok("an emergency ticket says so in the subject and gives the 'resolve by' time", sent["mail"][0][1] == "[Nishka One] 🎫 New ticket assigned to you · TKT-M2 · EMERGENCY"
           and "It is with you now — emergency, resolve by " in sent["mail"][0][2] and "HIGH · EMERGENCY" in sent["mail"][0][2], sent["mail"][0][1])
        t3 = mt("TKT-M3", handler="064", hours=0)
        reset(t3)
        rows = await te.notify_assigned(t3, "064")
        ok("a handler with no e-mail address: nothing is mailed, WhatsApp + bell still go, and the Activity names it ('E-mail: No e-mail address on their profile')",
           sent["mail"] == [] and len(sent["wa"]) == 1 and rows[0]["email"] == "no email" and strip(row("TKT-M3")["handler_mail"]["log"]) == [{"why": "first", "email": "no email"}]
           and acts.rows[-1]["details"] == "KEERTHI MOHAN notified (WhatsApp sent + in-app) · E-mail: No e-mail address on their profile" and toks.rows == [], (rows, acts.rows[-1]["details"]))

        # b · the reminder every 24 hours
        reset(t1)
        await te.notify_assigned(t1, "110")
        sent["mail"].clear()
        older("TKT-M1", 23)
        r = await HM.run_handler_reminders(force=True)
        ok("23 hours later, no reply: no reminder yet", r["sent"] == 0 and r["results"] == [] and sent["mail"] == [] and r["checked"] == 1, r)
        older("TKT-M1", 1.1)
        r = await HM.run_handler_reminders(force=True)
        subject, body = (sent["mail"] or [(None, "", "")])[0][1:]
        BODIES["reminder1"] = body
        hm = row("TKT-M1")["handler_mail"]
        ok("24 hours after the first e-mail, still no reply: a reminder e-mail — '[Nishka One] ⏳ Reminder · TKT-M1 is waiting for your reply', 'Reminder 1 · no reply from you for 24 hours'",
           r["sent"] == 1 and len(sent["mail"]) == 1 and sent["mail"][0][0] == ["jiji@example.com"] and subject == "[Nishka One] ⏳ Reminder · TKT-M1 is waiting for your reply"
           and "Reminder 1 · no reply from you for 24 hours" in body and "You have not replied on this ticket yet." in body and "/api/ticket-handler/link/" in body and len(sent["wa"]) == 1,
           (r, subject))
        ok("…kept on the ticket (reminder 1: sent) and written in its Activity — 'Reminder e-mail 1 to JIJI SAJITHA — no reply for 24 hours · Sent' (by the system, so it is not a reply)",
           hm["n"] == 1 and strip(hm["log"]) == [{"why": "first", "email": "sent"}, {"why": "reminder", "n": 1, "email": "sent"}]
           and [(a["details"], a["performed_by"]) for a in acts.rows if a["action"] == "handler_reminder"] == [("Reminder e-mail 1 to JIJI SAJITHA — no reply for 24 hours · Sent", "system")], hm)
        r = await HM.run_handler_reminders(force=True)
        ok("the next hourly run: nothing more (one reminder per 24 hours)", r["sent"] == 0 and len(sent["mail"]) == 1, r)
        older("TKT-M1", 24.1)
        r = await HM.run_handler_reminders(force=True)
        ok("another 24 hours, still nothing done: 'Reminder 2 · no reply from you for 2 days' — and so on, every 24 hours", r["sent"] == 1 and len(sent["mail"]) == 2
           and "Reminder 2 · no reply from you for 2 days" in sent["mail"][1][2] and row("TKT-M1")["handler_mail"]["n"] == 2, r)

        # c · what stops it — and what does not
        acts.rows.append(act("TKT-M1", "110", "status_changed", 0))
        older("TKT-M1", 24.1)
        r = await HM.run_handler_reminders(force=True)
        ok("the handler does something on the ticket (app or portal — here: changes the status): the reminders stop", r["sent"] == 0 and len(sent["mail"]) == 2 and r["results"] == [], r)

        docs = [mt("TKT-R1"), mt("TKT-R2"), mt("TKT-R3"), mt("TKT-R4"), mt("TKT-N1", hours=26), mt("TKT-N2", hours=40), mt("TKT-N3", hours=72),
                mt("TKT-S1", status="resolved"), mt("TKT-S2", status="pending_approval"), mt("TKT-S3", status="pending_procurement"), mt("TKT-S4", status="closed"),
                mt("TKT-S5", status="pending_confirmation"), mt("TKT-NA", assigned_to=None), mt("TKT-FR", hours=5), mt("TKT-QA", created_by="9013")]
        reset(*docs)
        acts.rows += [act("TKT-R1", "110", "status_changed", 3), act("TKT-R3", "110", "quick_reply", 1), act("TKT-R4", "110", "hardware_decision", 2),
                      act("TKT-N1", "007", "nudged", 2), act("TKT-N1", "system", "reply_nudge", 1), act("TKT-N2", "110", "approved", 40), act("TKT-N3", "110", "status_changed", 200)]
        acts.rows[2]["created_at"] = acts.rows[2]["created_at"].isoformat()   # some old activity lines keep the date as text
        cmts.rows += [{"ticket_id": "TKT-R2", "created_by": "110", "comment": "on it", "created_at": datetime.now(timezone.utc) - timedelta(hours=4)},
                      {"ticket_id": "TKT-N1", "created_by": "007", "comment": "why is this pending?", "created_at": datetime.now(timezone.utc) - timedelta(hours=4)}]
        r = await HM.run_handler_reminders(force=True)
        got = r["results"][0] if r["results"] else {}
        body = (sent["mail"] or [(None, "", "")])[0][2]
        BODIES["reminder3"] = body
        ok("what counts as a reply: the handler's own status change, comment, quick reply or decision (also when the date is kept as text). What does NOT: somebody else's comment, "
           "an admin's or the system's reminder, the handler's own approval before it reached them, something they did before it reached them",
           len(r["results"]) == 1 and got.get("employee_id") == "110" and got.get("tickets") == ["TKT-N3", "TKT-N2", "TKT-N1"], r["results"])
        ok("tickets that are not open with a handler get nothing: resolved, waiting for approval, with Procurement, closed, waiting for the store, nobody assigned, with them for only 5 hours; "
           "and a QA account's ticket never reaches a real person", all("handler_mail" not in row(x) for x in ("TKT-R1", "TKT-R2", "TKT-R3", "TKT-R4", "TKT-S1", "TKT-S2", "TKT-S3", "TKT-S4", "TKT-S5",
                                                                                                           "TKT-NA", "TKT-FR", "TKT-QA")) and r["checked"] == 9, r["checked"])
        links = set(re.findall(r"/api/ticket-handler/link/([^']+)'", body))
        ok("several tickets of the same person due in the same hour go as ONE e-mail — 'Reminder · 3 tickets are waiting for your reply' — each ticket with its own two buttons, oldest first",
           r["sent"] == 1 and len(sent["mail"]) == 1 and sent["mail"][0][1] == "[Nishka One] ⏳ Reminder · 3 tickets are waiting for your reply" and len(links) == 3 and len(toks.rows) == 3
           and body.index("TKT-N3 card machine") < body.index("TKT-N2 card machine") < body.index("TKT-N1 card machine") and body.count("✓ Checking now") == 3
           and "You have not replied on these tickets yet." in body, sent["mail"][0][1] if sent["mail"] else r)
        ok("…tickets from before this change count from when they reached the handler: 'Reminder 1 · no reply from you for 3 days' / '40 hours' / '26 hours'; each is kept and logged",
           all(x in body for x in ("Reminder 1 · no reply from you for 3 days", "Reminder 1 · no reply from you for 40 hours", "Reminder 1 · no reply from you for 26 hours"))
           and all(row(x)["handler_mail"]["n"] == 1 and row(x)["handler_mail"]["to"] == "110" for x in ("TKT-N1", "TKT-N2", "TKT-N3"))
           and len([a for a in acts.rows if a["action"] == "handler_reminder"]) == 3, body[:200])

        # d · several people · no address · a failed send · a ticket that moved / was reopened
        moved = mt("TKT-V1", handler="019", hours=25, handler_mail={"to": "110", "last_at": datetime.now(timezone.utc) - timedelta(hours=50), "n": 2, "log": []})
        reopened = mt("TKT-V2", hours=2, handler_mail={"to": "110", "last_at": datetime.now(timezone.utc) - timedelta(hours=30), "n": 3, "log": []})
        reset(mt("TKT-P1"), mt("TKT-P2", handler="019"), mt("TKT-P3", handler="064"), moved, reopened)
        r = await HM.run_handler_reminders(force=True)
        res = {x["employee_id"]: (x["tickets"], x["email"]) for x in r["results"]}
        ok("each person gets their own e-mail; a handler without an e-mail address gets none (kept on the ticket, no Activity line)",
           res == {"110": (["TKT-P1"], "sent"), "019": (["TKT-P2", "TKT-V1"], "sent"), "064": (["TKT-P3"], "no email")} and r["sent"] == 2
           and sorted(m[0][0] for m in sent["mail"]) == ["jiji@example.com", "manzoor@example.com"] and strip(row("TKT-P3")["handler_mail"]["log"]) == [{"why": "reminder", "n": 1, "email": "no email"}]
           and not [a for a in acts.rows if a["ticket_id"] == "TKT-P3"], res)
        ok("a ticket moved to another person starts again with them (Reminder 1, 24 hours after it reached them — nothing more to the first person); a reopened ticket waits 24 hours from the reopening",
           row("TKT-V1")["handler_mail"]["to"] == "019" and row("TKT-V1")["handler_mail"]["n"] == 1 and row("TKT-V2")["handler_mail"]["n"] == 3
           and "Reminder 1 · no reply from you for 25 hours" in next(m[2] for m in sent["mail"] if m[0] == ["manzoor@example.com"]), row("TKT-V1")["handler_mail"])
        reset(mt("TKT-F1"))
        sent["mail_ok"] = False
        r = await HM.run_handler_reminders(force=True)
        sent["mail_ok"] = True
        ok("the mailbox refuses the e-mail: the Activity says why ('… · Failed — E-mail mailbox login failed — IT must check the mailbox password') and it is tried again 24 hours later",
           r["sent"] == 0 and r["results"][0]["email"].startswith("failed") and row("TKT-F1")["handler_mail"]["n"] == 1
           and acts.rows[-1]["details"] == "Reminder e-mail 1 to JIJI SAJITHA — no reply for 30 hours · Failed — E-mail mailbox login failed — IT must check the mailbox password", r["results"])

        # e · dry run · working hours · the preview
        reset(mt("TKT-D1"))
        r = await HM.run_handler_reminders(force=True, dry_run=True)
        ok("a dry run only lists who would be reminded — nothing is sent or written", r["results"] == [{"employee_id": "110", "name": "JIJI SAJITHA", "tickets": ["TKT-D1"], "action": "would_remind"}]
           and sent["mail"] == [] and "handler_mail" not in row("TKT-D1") and acts.rows == [] and toks.rows == [], r)
        os.environ["SAFETY_MODE"] = "true"
        r = await HM.run_handler_reminders()
        ok("on the preview the hourly job does nothing by itself (a copy of the data must not write to people)", r == {"skipped": "preview", "sent": 0} and sent["mail"] == [], r)
        os.environ["SAFETY_MODE"] = "false"

        async def closed_hours():
            return {"work_start": 0, "work_end": 0}

        async def open_hours():
            return {"work_start": 0, "work_end": 24}
        HM.engine_settings = closed_hours
        r = await HM.run_handler_reminders()
        HM.engine_settings = open_hours
        r2 = await HM.run_handler_reminders()
        ok("on the live server it runs only inside the helpdesk working hours (Ticket Routing → engine settings), like the other ticket reminders",
           r == {"skipped": "outside 00:00–00:00 UAE", "sent": 0} and r2["sent"] == 1 and len(sent["mail"]) == 1 and row("TKT-D1")["handler_mail"]["n"] == 1, (r, r2.get("sent")))
    finally:
        te.db, HM.db, te.create_notification, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email, HM.engine_settings, PA._contacts = real[:8]
        os.environ["SAFETY_MODE"] = real[8] or "true"


# ───────────────────────── 3 · the page behind 'Checking now' — over HTTP, QA tickets only ─────────────────────────
async def page_part(Ad):
    from routes import ticket_handler_mail as HM
    path = lambda link: BASE + "/api/ticket-handler/link/" + link.rsplit("/", 1)[-1]   # noqa: E731
    url = path(await HM._mint(HR, "9011"))
    g = requests.get(url, timeout=120)
    before = db.tickets.find_one({"ticket_id": HR}, {"_id": 0})
    ok("the button opens a page without sign-in: the ticket, 'Replying as QA-MANAGER (TEST)' and one button — opening it changes nothing (mail scanners open links too)",
       g.status_code == 200 and all(x in g.text for x in ("QA627 could not save targets", "Replying as <b>QA-MANAGER (TEST)</b>", "data-testid='thandler-checking'", HR))
       and before["status"] == "assigned" and db.ticket_comments.count_documents({"ticket_id": HR, "created_at": {"$gte": START}}) == 0 and await HM.reacted_at(before) is None, (g.status_code, g.text[-300:]))
    p = requests.post(url, timeout=120)
    after = db.tickets.find_one({"ticket_id": HR}, {"_id": 0})
    c = list(db.ticket_comments.find({"ticket_id": HR, "created_at": {"$gte": START}}, {"_id": 0}))
    a = list(db.ticket_activity.find({"ticket_id": HR, "created_at": {"$gte": START}, "action": "quick_reply"}, {"_id": 0}))
    ok("pressing 'Checking now': the ticket goes to In progress under the handler's name, the comment 'Checking now — from the e-mail' is posted, the person who raised it is told in the app",
       p.status_code == 200 and "data-testid='thandler-done'" in p.text and "QA-STAFF (TEST) has been told" in p.text and after["status"] == "in_progress" and after.get("started_by") == "9011"
       and len(c) == 1 and c[0]["comment"] == "Checking now — from the e-mail" and c[0]["created_by"] == "9011" and c[0]["comment_type"] == "quick_reply" and len(a) == 1 and a[0]["performed_by"] == "9011"
       and db.notifications.count_documents({"recipient_employee_id": "9013", "reference_id": HR, "notification_type": "ticket_quick_reply", "created_at": {"$gte": START}}) == 1,
       (p.status_code, after["status"], c))
    ok("…and that counts as the reply: no more reminders for this ticket", await HM.reacted_at(after) is not None)
    g2, p2 = requests.get(url, timeout=120), requests.post(url, timeout=120)
    ok("the same button again (or a second tap): 'Already noted' — no second comment", g2.status_code == 200 and "data-testid='thandler-noted'" in g2.text and "data-testid='thandler-noted'" in p2.text
       and db.ticket_comments.count_documents({"ticket_id": HR, "created_at": {"$gte": START}}) == 1, (g2.status_code, p2.status_code))

    old = path(await HM._mint(MV, "9011"))
    r = requests.post(f"{API}/ticket-desk/{MV}/reassign", headers=Ad, json={"to": "9012", "note": "QA627"}, timeout=120)
    t = db.tickets.find_one({"ticket_id": MV}, {"_id": 0})
    told = [x["details"] for x in db.ticket_activity.find({"ticket_id": MV, "created_at": {"$gte": START}, "action": "assignee_notified"}, {"_id": 0})]
    ok("a ticket reassigned in the portal: the new handler is told the same way — here a QA account without mobile or e-mail, so the Activity says exactly that",
       r.status_code == 200 and t["assigned_to"] == "9012" and (t.get("handler_mail") or {}).get("to") == "9012" and strip(t["handler_mail"]["log"]) == [{"why": "first", "email": "no email"}]
       and told == ["QA-DIRECTOR (TEST) notified (WhatsApp no mobile + in-app) · E-mail: No e-mail address on their profile"], (r.status_code, r.text[:150], told))
    g = requests.get(old, timeout=120)
    ok("the first handler's button no longer works: 'This ticket is with someone else now … QA-DIRECTOR (TEST)' (410) — and a POST does nothing",
       g.status_code == 410 and "This ticket is with someone else now" in g.text and "QA-DIRECTOR (TEST)" in g.text and requests.post(old, timeout=120).status_code == 410
       and db.ticket_comments.count_documents({"ticket_id": MV, "created_at": {"$gte": START}}) == 0, g.status_code)
    new = path(await HM._mint(MV, "9012"))
    db.tickets.update_one({"ticket_id": MV}, {"$set": {"status": "closed"}})
    g = requests.get(new, timeout=120)
    db.tickets.update_one({"ticket_id": MV}, {"$set": {"status": "assigned"}})
    db.ticket_handler_tokens.update_one({"token_hash": HM._hash(new.rsplit("/", 1)[-1])}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    g3, bad = requests.get(new, timeout=120), requests.get(BASE + "/api/ticket-handler/link/not-a-real-link", timeout=120)
    ok("a closed ticket: 'Nothing more to do' (410) · a link older than 7 days: 'This link has expired' (410) · a made-up link: 'This link is not valid' (404)",
       g.status_code == 410 and "Nothing more to do" in g.text and g3.status_code == 410 and "This link has expired" in g3.text and bad.status_code == 404 and "This link is not valid" in bad.text
       and requests.post(new, timeout=120).status_code == 410 and db.tickets.find_one({"ticket_id": MV})["status"] == "assigned", (g.status_code, g3.status_code, bad.status_code))
    q = requests.post(f"{API}/tickets/{MV}/quick-reply", headers=Ad, json={"key": "checking", "note": "QA627"}, timeout=120)
    bad = requests.post(f"{API}/tickets/{MV}/quick-reply", headers=Ad, json={"key": "nope"}, timeout=120)
    ok("the quick replies in the app still work as before (the same code is behind the e-mail button): 'Checking now' → In progress, comment posted; an unknown reply → 404",
       q.status_code == 200 and q.json()["status"] == "in_progress" and q.json()["reply"] == "Checking now" and bad.status_code == 404
       and db.ticket_comments.count_documents({"ticket_id": MV, "comment": "Checking now — QA627", "created_by": "9001", "created_at": {"$gte": START}}) == 1, (q.status_code, q.text[:150], bad.status_code))


async def screen_part(b, errs):
    from routes import ticket_handler_mail as HM
    ctx = await b.new_context(viewport={"width": 720, "height": 900})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    n = {}
    for k in ("first", "reminder3"):
        await pg.set_content(f"<body style='margin:24px;background:#F8FAFC'>{BODIES.get(k) or 'missing'}</body>")
        await pg.screenshot(path=f"{SS}mail_{k}.jpg", quality=50, type="jpeg", full_page=True)
        n[k] = (await pg.locator(T("hmail-checking")).count(), await pg.locator(T("hmail-open")).count())
    ok("the e-mails render: the first one has one ticket with its two buttons, the grouped reminder three tickets with two buttons each", n == {"first": (1, 1), "reminder3": (3, 3)}, n)
    link = await HM._mint(PG, "9011")
    await pg.set_viewport_size({"width": 420, "height": 800})
    await pg.goto(BASE + "/api/ticket-handler/link/" + link.rsplit("/", 1)[-1], wait_until="domcontentloaded")
    await pg.locator(T("thandler-checking")).first.wait_for(timeout=60000)
    await pg.screenshot(path=SS + "page.jpg", quality=50, type="jpeg")
    await pg.locator(T("thandler-checking")).first.click()
    await pg.locator(T("thandler-done")).first.wait_for(timeout=60000)
    done = await pg.locator(T("thandler-done")).first.inner_text()
    ok("in a browser: the page, one tap on 'Checking now', then 'QA-STAFF (TEST) has been told that you are checking … The reminders for this ticket have stopped.'",
       done == f"QA-STAFF (TEST) has been told that you are checking {PG}. The reminders for this ticket have stopped." and db.tickets.find_one({"ticket_id": PG})["status"] == "in_progress", done)
    await pg.screenshot(path=SS + "page_done.jpg", quality=50, type="jpeg")
    await ctx.close()

    ctx, pg = await u.app(b, "9001", errs)   # Super Admin on the HR ticket
    await pg.goto(f"{BASE}/tickets/{HR}", wait_until="domcontentloaded")
    await pg.get_by_text("QA627 could not save targets").first.wait_for(timeout=180000)
    await pg.wait_for_timeout(5000)
    ok("phone app · an HR ticket has no 'Send to Procurement' (Super Admin)", await pg.locator(T("send-to-procurement-btn")).count() == 0)
    await pg.screenshot(path=SS + "app_hr.jpg", quality=40, type="jpeg")
    await pg.get_by_text("Activity", exact=True).first.click()
    await pg.get_by_text("Quick reply: Checking now — from the e-mail").first.wait_for(timeout=60000)
    ok("phone app · the ticket's Activity shows the reply made from the e-mail", True)
    await ctx.close()


async def main():
    errs = []
    marks0 = db.tickets.count_documents({"ticket_id": {"$nin": TICKETS}, "handler_mail": {"$exists": True}})
    acts0 = db.ticket_activity.count_documents({"ticket_id": {"$nin": TICKETS}, "action": "handler_reminder"})
    toks0 = db.ticket_handler_tokens.count_documents({"ticket_id": {"$nin": TICKETS}})
    seed()
    try:
        await rule_part()
        Ad, Mg = login("9001"), login("9011")
        rule_http(Ad, Mg)
        await mail_part()
        ok("the in-memory part wrote nothing real: no ticket was marked, no reminder line, no link, no bell", db.tickets.count_documents({"handler_mail": {"$exists": True}}) == marks0
           and db.ticket_activity.count_documents({"action": "handler_reminder"}) == acts0 and db.ticket_handler_tokens.count_documents({"ticket_id": {"$nin": TICKETS}}) == toks0
           and db.notifications.count_documents({"reference_id": {"$regex": "^TKT-(M|R|N|S|P|V|F|D)[0-9]"}}) == 0)
        await page_part(Ad)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await screen_part(b, errs)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e))
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc)
        db.tickets.update_many({"ticket_id": {"$in": TICKETS}}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})
        told_real = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}, "reference_id": {"$in": TICKETS}})
        ok("clean-up: the QA tickets are closed; no real ticket, person or request was touched",
           db.tickets.count_documents({"ticket_id": {"$in": TICKETS}, "status": "closed"}) == 3 and told_real == 0 and db.proc_requisitions.count_documents({"ticket_id": {"$in": TICKETS}}) == 0
           and db.tickets.count_documents({"ticket_id": {"$nin": TICKETS}, "handler_mail": {"$exists": True}}) == marks0
           and db.ticket_activity.count_documents({"ticket_id": {"$nin": TICKETS}, "action": "handler_reminder"}) == acts0
           and db.ticket_handler_tokens.count_documents({"ticket_id": {"$nin": TICKETS}}) == toks0, told_real)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
