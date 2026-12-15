"""pt.626 — (1) 'Send to Procurement' only for the IT team on IT tickets, 007 on every ticket, Vibin on gold / diamond, Nithin on
marketing (management / Super Admin accounts no longer by role) · (2) Approve / Reject a ticket from the notification list (confirm
first; Reject needs the reason) · (3) the requester also gets a WhatsApp when the approver could not be reached · (4) a purchase
request shows what its approvers were sent · (5) Approver Contacts: approvers with no e-mail / mobile, fixed in one place.
QA only: tickets TKT-QA626-IT / -MK / -B1 / -B2 / -C1 raised by 9013, request PR-QA626-W of 9011 waiting for 9012; 9001 Super Admin.
NOTHING IS DELETED and no real ticket, request or person is written to: sends run in-process on in-memory collections with every
send faked; real data is only read. Over HTTP only the QA fixtures are used (put back at the start, closed at the end); the
contact details typed for QA-DIRECTOR 9012 are taken off again at the end.
Run:  nohup python3 /app/tests/t626_bell_contacts_procurement.py > /tmp/t626.log 2>&1 &   (~5 min; alone)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/626_", u.ok
MemCol, MemDb, login = t5.MemCol, t5.MemDb, t5.login
API = BASE + "/api"
START = datetime.now(timezone.utc).replace(tzinfo=None)
NOW = datetime.now(timezone.utc)
IT, MK, B1, B2, C1 = "TKT-QA626-IT", "TKT-QA626-MK", "TKT-QA626-B1", "TKT-QA626-B2", "TKT-QA626-C1"
TICKETS = [IT, MK, B1, B2, C1]
PRW = "qa626-pr-w"
QA = ["9001", "9011", "9012", "9013"]
UAE = timedelta(hours=4)
CONTACT = ("official_mobile", "mobile_number", "personal_mobile", "work_email", "email", "personal_email")
NO_WA, NO_MAIL = "No mobile number on their profile", "No e-mail address on their profile"
MAIL, MOB = "qa626.director@example.com", "+971500000626"
DIR0 = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}}) or {}
MGR, DIR = {"employee_id": "9011", "name": "QA-MANAGER (TEST)"}, {"employee_id": "9012", "name": "QA-DIRECTOR (TEST)"}


def ddmm(d):
    return (d + UAE).strftime("%d/%m/%Y")


def seed():
    qa = {"category": "qa_test", "type_code": "QA", "type_name": "QA request", "routed_to_department": "QA-NOWHERE", "department": "QA-NOWHERE", "is_test": True, "qa": "t626"}
    docs = [t5.ticket_doc(IT, "QA626 new laptop", status="open", category="it_hardware", type_name="Request new laptop / mobile / device", routed_to_department="IT Department",
                          department="IT Department", hardware_decision={"decision": "buy", "label": "Replace (buy)"}, is_test=True, qa="t626"),
            t5.ticket_doc(MK, "QA626 shop banner", status="open", category="marketing", type_name="Marketing request", routed_to_department="Marketing Department",
                          department="Marketing Department", is_test=True, qa="t626"),
            t5.ticket_doc(B1, "QA626 approve from the bell", **qa), t5.ticket_doc(B2, "QA626 reject from the bell", **qa),
            t5.ticket_doc(C1, "QA626 two approvers", pending_approval_ids=["9011", "9012"], **qa)]
    for d in docs:
        db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)
    for tid, eid in ((B1, "9011"), (B2, "9011"), (C1, "9011"), (C1, "9012")):
        db.approval_requests.replace_one({"key": t5.key(tid, eid)}, {"key": t5.key(tid, eid), "kind": "ticket", "sub": "", "ref": tid, "employee_id": eid, "open": False, "qa": "t626"}, upsert=True)
    since = NOW - timedelta(days=2)
    line = {"line_id": "qa626l1", "item_id": None, "description": "QA626 display tray", "brand": "", "model": "", "qty": 2.0, "unit": "pcs", "est_unit_price": 150.0, "est_total": 300.0}
    db.proc_requisitions.replace_one({"pr_id": PRW}, {
        "pr_id": PRW, "number": "PR-QA626-W", "branch": "QA626 STORE", "category_id": None, "category_name": "", "request_type": "purchase", "requested_by": MGR, "created_by": MGR,
        "department": "QA", "for_department": "", "lines": [line], "est_total": 315.0, "currency": "AED", "priority": "normal", "justification": "QA626 approver alerts test", "attachments": [],
        "stages": ["pending_category_head", "pending_finance"], "approvals": [], "status": "pending_category_head", "category_owner_ids": ["9012"], "stage_entered_at": since.isoformat(),
        "history": [{"at": since.isoformat(), "by": MGR, "action": "created", "note": ""}], "created_at": since.isoformat(), "updated_at": since.isoformat(), "submitted_at": since.isoformat(), "qa": "t626"}, upsert=True)
    rc = [{"employee_id": "9012", "name": "QA-DIRECTOR (TEST)", "whatsapp": "no mobile", "email": "no email"}]
    for i, (kind, at, stage) in enumerate((("approval_needed", since + timedelta(minutes=1), "pending_category_head"), ("aging_approver", NOW - timedelta(hours=1), "pending_category_head"),
                                           ("approval_needed", since - timedelta(days=3), "pending_category_head"), ("approval_needed", since + timedelta(minutes=2), "pending_finance"))):
        db.proc_notify_log.replace_one({"log_id": f"qa626-log-{i}"}, {"log_id": f"qa626-log-{i}", "pr_id": PRW, "number": "PR-QA626-W", "branch": "QA626 STORE", "kind": kind, "stage": stage,
                                                                      "at": at.isoformat(), "recipients": rc, "message": "QA626", "subject": "QA626", "qa": "t626"}, upsert=True)
    db.notifications.replace_one({"notification_id": "qa626-bell-1"}, {
        "notification_id": "qa626-bell-1", "title": "Approval needed · PR-QA626-W", "message": "QA626", "notification_type": "proc_approval_needed", "recipient_employee_id": "9012",
        "reference_type": "requisition", "reference_id": PRW, "is_read": False, "created_at": (since + timedelta(minutes=1, seconds=2)).replace(tzinfo=None), "qa": "t626"}, upsert=True)
    db.users.update_one({"employee_id": "9012"}, {"$set": {k: None for k in CONTACT}})


# ───────────────────────── 1 · who has 'Send to Procurement' ─────────────────────────
async def rule_part():
    from routes import procurement as P, tickets as TK
    it = {"category": "it_hardware", "routed_to_department": "IT Department", "assigned_to": "019", "status": "assigned", "created_by": "034", "hardware_decision": {"decision": "buy"}}
    who = {e: await TK.may_send_to_procurement(it, e) for e in ("019", "113", "007", "003", "005", "006", "132", "superadmin", "9001", "9011", "")}
    ok("an IT ticket (Dilshana's laptop / mobile): the IT team — the assignee Manzoor (019) and IT staff (113) — and 007; NOT Mr. Sameer (003), Nithin, Vibin, Riyas or Super Admin",
       who == {"019": True, "113": True, "007": True, "003": False, "005": False, "006": False, "132": False, "superadmin": False, "9001": True, "9011": False, "": False}, who)

    async def can(cat, dept, assigned="058"):
        tk = {"category": cat, "routed_to_department": dept, "assigned_to": assigned}
        return sorted([e for e in ("003", "005", "006", "007", "019", "058", "113", "132", "superadmin", "9001") if await TK.may_send_to_procurement(tk, e)])
    got = {c: await can(c, d, a) for c, d, a in (("inventory_gold", "Inventory Department", "058"), ("inventory_diamond", "Inventory Department", "058"), ("marketing", "Marketing Department", "058"),
                                                 ("general", "General Support", "058"), ("hr_admin", "HR Department", "058"), ("it_software", "IT Department", "019"),
                                                 ("maintenance", "Maintenance Department", "105"), ("inventory_general", "Inventory Department", "006"), ("finance", "Finance Department", "081"),
                                                 ("operations", "Operations Department", "110"), ("investment", "Investment Department", "109"))}
    ok("marketing: Nithin (005) and 007 · maintenance: 007 only · HR, Finance, Operations, Investment, General: nobody (pt.627) · gold, diamond and general inventory: nobody sends them straight "
       "to Procurement any more — Vibin approves the purchase on the ticket first, then the person in Procurement who has it raises the request (pt.650, covered by t650)",
       got == {"inventory_gold": [], "inventory_diamond": [], "marketing": ["005", "007"], "general": [], "hr_admin": [],
               "it_software": ["007", "019", "113", "9001"], "maintenance": ["007"], "inventory_general": [], "finance": [], "operations": [], "investment": []}, got)
    st = {"closed": {**it, "status": "closed"}, "with procurement": {**it, "status": "pending_procurement"}, "request open": {**it, "linked_pr": {"status": "pending_finance"}},
          "request cancelled": {**it, "linked_pr": {"status": "cancelled"}}, "own ticket": {**it, "created_by": "019"}, "no decision": {**it, "hardware_decision": None},
          "repair": {**it, "hardware_decision": {"decision": "repair"}}, "software": {**it, "category": "it_software", "hardware_decision": None, "status": "approved"}, "as it is": it}
    res = {k: await TK.can_send_to_procurement(v, "019") for k, v in st.items()}
    ok("the button itself: only while the ticket is open, not already with Procurement, not the person's own ticket, and a hardware ticket decided 'Replace (buy)'",
       res == {"closed": False, "with procurement": False, "request open": False, "request cancelled": True, "own ticket": False, "no decision": False, "repair": False,
               "software": True, "as it is": True} and await TK.can_send_to_procurement(it, "003") is False, res)
    real = db.tickets.find_one({"ticket_id": "TKT-2026-00032"}, {"_id": 0, "attachments": 0})
    if real and real.get("status") in TK.PROC_OPEN and not real.get("linked_pr"):
        ok("the owner's case as it is in the data (TKT-2026-00032, Dilshana's mobile, approved by Sameer, with Manzoor): Sameer has no button, Manzoor and 007 have it",
           await TK.can_send_to_procurement(real, "003") is False and await TK.can_send_to_procurement(real, "019") is True and await TK.can_send_to_procurement(real, "007") is True)
    from routes import procurement_catalog as catalog
    cats = {c["category_id"] for c in await catalog.list_categories()}
    ok("a gold / diamond / marketing / maintenance ticket becomes a request in Gold Ornaments / Diamond Ornaments / Marketing & Advertising / Maintenance & Repairs (those categories exist)",
       P.TICKET_CATEGORY == {"inventory_gold": "gold_stock", "inventory_diamond": "diamond_stock", "marketing": "marketing", "maintenance": "maintenance"} and set(P.TICKET_CATEGORY.values()) <= cats, cats)


def rule_http(Ad, Mg, St):
    def flag(h, tid):
        r = requests.get(f"{API}/tickets/{tid}", headers=h, timeout=120)
        return r.status_code, (r.json().get("ticket") or {}).get("can_send_to_procurement") if r.status_code == 200 else r.text[:150]
    body = {"description": "QA626 laptop", "qty": 1, "est_unit_price": 100}
    send = lambda h, tid: requests.post(f"{API}/tickets/{tid}/send-to-procurement", headers=h or {}, json=body, timeout=120)   # noqa: E731
    f = {"it admin": flag(Ad, IT), "it manager": flag(Mg, IT), "it raiser": flag(St, IT), "marketing admin": flag(Ad, MK)}
    ok("the ticket says who has the button: QA-ADMIN (IT department) on the IT ticket — not the store manager, not the person who raised it; nobody of them on the marketing ticket",
       f == {"it admin": (200, True), "it manager": (200, False), "it raiser": (200, False), "marketing admin": (200, False)}, f)
    r = {"manager": send(Mg, IT), "raiser": send(St, IT), "super admin, marketing": send(Ad, MK), "no sign-in": send(None, IT)}
    ok("sending is refused on the server too: the store manager / the raiser on the IT ticket (403, 'Only the IT team…'), a Super Admin on a marketing ticket (403), no sign-in (401) — no request is made",
       {k: v.status_code for k, v in r.items()} == {"manager": 403, "raiser": 403, "super admin, marketing": 403, "no sign-in": 401}
       and r["manager"].json()["detail"] == "Only the IT team handling this ticket can send it to Procurement"
       and r["super admin, marketing"].json()["detail"] == "Your account cannot send this ticket to Procurement"
       and db.proc_requisitions.count_documents({"ticket_id": {"$in": TICKETS}}) == 0 and db.tickets.count_documents({"ticket_id": {"$in": [IT, MK]}, "status": "open"}) == 2,
       {k: (v.status_code, v.text[:120]) for k, v in r.items()})


# ───────────────────────── 2 · Approve / Reject from the bell — which notes get the buttons ─────────────────────────
async def bell_rule_part():
    from database import db as adb
    from routes import ticket_approver_alerts as H
    at = datetime(2026, 12, 8, 6, 30)
    tk = [{"ticket_id": "T-MINE", "status": "pending_approval", "pending_approval_by": "500", "pending_approval_by_name": "ME"},
          {"ticket_id": "T-TWO", "status": "pending_approval", "pending_approval_by": "600", "pending_approval_ids": ["600", "500"], "pending_approval_by_name": "OTHER"},
          {"ticket_id": "T-NEXT", "status": "pending_approval", "pending_approval_by": "700", "pending_approval_by_name": "STORE DIRECTOR"},
          {"ticket_id": "T-OK", "status": "assigned", "approved_by_name": "ME", "approved_at": at}, {"ticket_id": "T-NO", "status": "rejected", "approved_by_name": "BOSS", "approved_at": at},
          {"ticket_id": "T-OFF", "status": "cancelled"}]
    n = lambda i, ref, kind="ticket_approval_needed": {"notification_id": i, "notification_type": kind, "reference_id": ref}   # noqa: E731
    notes = [n("a", "T-MINE"), n("b", "T-MINE"), n("c", "T-TWO"), n("d", "T-NEXT"), n("e", "T-OK"), n("f", "T-NO"), n("g", "T-OFF"), n("h", "T-GONE"), n("i", "T-MINE", "ticket_assigned"),
         {"notification_id": "j", "notification_type": "ticket_approval_needed"}]
    real, H.db = H.db, MemDb(adb, {"tickets": MemCol(tk)})
    try:
        await H.bell_actions(notes, "500")
    finally:
        H.db = real
    g = {x["notification_id"]: (x.get("can_decide"), x.get("action_done"), x.get("action_label")) for x in notes}
    ok("Approve / Reject is offered on the newest note of a ticket still waiting for this person (also when several people are asked) — not on older notes of it, not on other kinds of note",
       g["a"] == (True, None, None) and g["b"] == (False, None, None) and g["c"] == (True, None, None) and g["i"] == (None, None, None) and g["j"] == (None, None, None), g)
    ok("a note whose ticket moved on says what happened: 'Now waiting for …' · 'Approved by … on 08/12/2026' · 'Rejected by … on …' · 'No longer waiting for approval' · 'This ticket no longer exists'",
       g["d"] == (None, True, "Now waiting for STORE DIRECTOR") and g["e"] == (None, True, "Approved by ME on 08/12/2026") and g["f"] == (None, True, "Rejected by BOSS on 08/12/2026")
       and g["g"] == (None, True, "No longer waiting for approval") and g["h"] == (None, True, "This ticket no longer exists"), g)


# ───────────────────────── 3 · the requester's WhatsApp — in memory, every send caught ─────────────────────────
async def requester_part():
    from database import db as adb
    from helpers import notifications as N
    from routes import approval_engine as AE, email_service, procurement_alerts as PA, ticket_approver_alerts as H, ticket_escalation as te, whatsapp_service
    reqs, links, notes = MemCol(), MemCol(), MemCol()
    real = (AE.db, N.db, H.db, PA._contacts, whatsapp_service.send_whatsapp_text, email_service.send_email)
    AE.db = MemDb(adb, {"approval_requests": reqs, "approval_links": links})
    N.db = MemDb(adb, {"notifications": notes})
    H.db = MemDb(adb, {"approval_requests": reqs, "notifications": notes, "approval_digest_log": MemCol()})
    sent = {"wa": [], "wa_ok": True}

    async def wa(mobile, text, **kw):
        sent["wa"].append((mobile, text, kw.get("context") or {}))
        return {"success": True} if sent["wa_ok"] else {"success": False, "error": "503 Service Unavailable"}

    async def mail(to, subject, body, **kw):
        return {"success": True}

    async def contacts(q, active_only=True):   # the requester 9013 has a mobile; the approver 9011 still has neither
        rows = await real[3](q, active_only)
        for r in rows:
            if r["employee_id"] == "9013":
                r["mobile"] = MOB
        return rows

    def told_notes():
        return [x for x in notes.rows if x["recipient_employee_id"] == "9013" and x["notification_type"] == "ticket_approver_not_reached"]
    try:
        whatsapp_service.send_whatsapp_text, email_service.send_email, PA._contacts = wa, mail, contacts
        t = db.tickets.find_one({"ticket_id": B1}, {"_id": 0})
        await te.notify_approver(t, "9011")
        w = sent["wa"][0] if sent["wa"] else ("", "", {})
        lead = ("Your ticket 'QA626 approve from the bell' waits for QA-MANAGER (TEST)'s approval, but WhatsApp — no mobile number on their profile; e-mail — no e-mail address on their profile. "
                "Only the app bell reached them — please remind them yourself. HR can correct the contact details on their profile.")
        ok("the approver could not be reached: the person who raised the ticket gets a WhatsApp as well as the app note — same words, with the link to the ticket",
           len(sent["wa"]) == 1 and w[0] == MOB and w[1] == f"⚠ Qa-Manager could not be reached by WhatsApp or e-mail · {B1} | {lead} | Open: {te.ticket_link(B1)}"
           and w[2].get("kind") == "ticket_approver_not_reached" and w[2].get("ticket_id") == B1 and w[2].get("employee_id") == "9013"
           and len(told_notes()) == 1 and told_notes()[0]["message"] == lead, w)
        ask = reqs.rows[0]
        who = (await H.told(t))["people"][0]
        ok("…it is kept on the ask and shown on the ticket: 'The person who raised it was told … WhatsApp: Sent'", ask["req_told_wa"] == "sent" and ask["req_told_at"]
           and who["requester"] == {"at": H._iso(ask["req_told_at"]), "whatsapp": {"ok": True, "text": "Sent"}}, who.get("requester"))
        await te.notify_approver(t, "9011")
        ok("asked again with the same problem: no second WhatsApp and no second note for the requester", len(sent["wa"]) == 1 and len(told_notes()) == 1 and len(reqs.rows[0]["log"]) == 2)
        ok("the approver raised the ticket himself: nobody is told", await H.requester_note({**t, "created_by": "9011"}, "9011", {"whatsapp": "no mobile", "email": "no email"}) is None
           and await H.requester_note(t, "9011", {"whatsapp": "sent", "email": "sent"}) is None and len(sent["wa"]) == 1)
        sent["wa_ok"] = False
        t2 = db.tickets.find_one({"ticket_id": B2}, {"_id": 0})
        await te.notify_approver(t2, "9011")
        who2 = (await H.told(t2))["people"][0]
        ok("the requester's WhatsApp fails: the app note still goes, and the ticket says the WhatsApp failed", len(sent["wa"]) == 2 and len(told_notes()) == 2
           and who2["requester"]["whatsapp"] == {"ok": False, "text": "Failed — WhatsApp service was down for a moment"}, who2.get("requester"))
        PA._contacts = real[3]
        t3 = db.tickets.find_one({"ticket_id": C1}, {"_id": 0})
        await te.notify_approver(t3, "9011")
        who3 = (await H.told(t3))["people"][0]
        ok("the requester has no mobile on the profile: app note only, and the ticket says so", len(sent["wa"]) == 2 and len(told_notes()) == 3
           and who3["requester"]["whatsapp"] == {"ok": False, "text": NO_WA}, who3.get("requester"))
    finally:
        AE.db, N.db, H.db, PA._contacts, whatsapp_service.send_whatsapp_text, email_service.send_email = real


# ───────────────────────── 4 · a purchase request: what its approvers were sent ─────────────────────────
async def proc_told_part():
    from database import db as adb
    from routes import procurement_approver_told as PT
    t0 = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)
    row = lambda e, name, w, m: {"employee_id": e, "name": name, "whatsapp": w, "email": m}   # noqa: E731
    log = lambda kind, at, rc, stage="pending_finance": {"pr_id": "mem-pr", "kind": kind, "stage": stage, "at": at.isoformat(), "recipients": rc}   # noqa: E731
    logs = [log("approval_needed", t0 - timedelta(days=3), [row("107", "ALPHA ONE", "sent", "sent")]),
            log("approval_needed", t0, [row("107", "ALPHA ONE", "sent", "sent (to)"), row("999", "BETA TWO", "no mobile", "no email")]),
            log("approval_needed", t0 + timedelta(days=1), [row("107", "ALPHA ONE", "same mobile as BETA TWO — sent once", "failed: SMTP auth: authentication failed (to)")]),
            log("aging_approver", t0 + timedelta(days=2), [row("107", "ALPHA ONE", "sent", "sent"), row("999", "BETA TWO", "suppressed", "suppressed (cc)")]),
            log("approval_needed", t0 + timedelta(hours=1), [row("107", "ALPHA ONE", "sent", "sent")], "pending_operations"),
            log("requester_approved_stage", t0 + timedelta(hours=2), [row("107", "ALPHA ONE", "sent", "sent")]),
            {**log("approval_needed", t0 + timedelta(hours=3), [row("107", "ALPHA ONE", "sent", "sent")]), "pr_id": "another"}]
    bell = lambda e, at, read=False, ref="mem-pr": {"recipient_employee_id": e, "reference_id": ref, "notification_type": "proc_approval_needed", "created_at": at.replace(tzinfo=None), "is_read": read}   # noqa: E731
    bells = [bell("107", t0 - timedelta(days=3)), bell("107", t0 + timedelta(seconds=2), True), bell("999", t0 + timedelta(seconds=3)), bell("107", t0, ref="another")]
    people = [{"employee_id": "107", "name": "ALPHA ONE"}, {"employee_id": "999", "name": "BETA TWO"}, {"employee_id": "555", "name": "GAMMA THREE"}]
    real, PT.db = PT.db, MemDb(adb, {"proc_notify_log": MemCol(logs), "notifications": MemCol(bells)})
    try:
        d = await PT.told({"pr_id": "mem-pr", "status": "pending_finance", "stage_since": t0.isoformat()}, people)
        none = await PT.told({"pr_id": "mem-pr", "status": "approved", "stage_since": None}, [])
    finally:
        PT.db = real
    a, b, c = d["people"]
    S, bad = {"ok": True, "text": "Sent"}, {"ok": False, "text": "Failed — E-mail mailbox login failed — IT must check the mailbox password"}
    ok("request · the approver's lines for the present step only (not an earlier visit to it, not another step, not another request): reached them / sent again / reminder",
       [(r["at"], r["what"]) for r in a["rows"]] == [(t0.isoformat(), "When the request reached them"), ((t0 + timedelta(days=1)).isoformat(), "Sent again"),
                                                    ((t0 + timedelta(days=2)).isoformat(), "Reminder — waiting too long")], a["rows"])
    ok("request · each line in plain words: Sent · 'Sent once — same mobile as …' · the failed e-mail with its reason · app bell Sent / No record",
       (a["rows"][0]["whatsapp"], a["rows"][0]["email"], a["rows"][0]["bell"]) == (S, S, S)
       and (a["rows"][1]["whatsapp"], a["rows"][1]["email"], a["rows"][1]["bell"]) == ({"ok": True, "text": "Sent once — same mobile as BETA TWO"}, bad, {"ok": None, "text": "No record"})
       and (a["rows"][2]["whatsapp"], a["rows"][2]["email"]) == (S, S), a["rows"])
    ok("request · 'Alpha was told by WhatsApp, e-mail and the app bell'; one bell note of this step, opened; no ticket-style e-mail reminder line",
       a["ok"] is True and a["headline"] == "Alpha was told by WhatsApp, e-mail and the app bell" and a["bell"]["count"] == 1 and a["bell"]["opened"] is True and a["reminders"] is None
       and a["requester"] is None and a["mornings"] == [], a)
    ok("request · an approver with no mobile and no e-mail: 'Only the app bell reached Beta' (a held-back reminder is not called a failure); one never told: 'No alert is on record…'",
       b["ok"] is False and b["headline"] == "Only the app bell reached Beta" and b["rows"][0]["whatsapp"] == {"ok": False, "text": NO_WA} and b["rows"][0]["email"] == {"ok": False, "text": NO_MAIL}
       and b["rows"][1]["whatsapp"] == {"ok": None, "text": "Held back — not sent"} and b["rows"][1]["email"] == {"ok": None, "text": "Held back — not sent"}
       and c["rows"] == [] and c["ok"] is False and c["headline"] == "No alert is on record for Gamma — use “Resend approval link” so they get it now" and none is None, (b, c))


def proc_told_http(Ad):
    r = requests.get(f"{API}/procurement/requisitions/{PRW}", headers=Ad, timeout=120)
    pr = r.json() if r.status_code == 200 else {}
    p = ((pr.get("approver_told") or {}).get("people") or [{}])[0]
    ok("request · PR-QA626-W waits for QA-DIRECTOR: the request itself carries the block — two lines of this step (not the earlier visit, not the next step), the bell note counted",
       r.status_code == 200 and [w["employee_id"] for w in pr.get("waiting_on") or []] == ["9012"] and p.get("employee_id") == "9012"
       and [x["what"] for x in p["rows"]] == ["When the request reached them", "Reminder — waiting too long"] and p["rows"][0]["whatsapp"] == {"ok": False, "text": NO_WA}
       and p["rows"][0]["email"] == {"ok": False, "text": NO_MAIL} and p["rows"][0]["bell"] == {"ok": True, "text": "Sent"} and p["bell"]["count"] == 1 and p["reminders"] is None
       and p["headline"] == "Only the app bell reached Qa-Director — WhatsApp: no mobile number on their profile; e-mail: no e-mail address on their profile", (r.status_code, p))
    ok("request · not signed in: the request cannot be read", requests.get(f"{API}/procurement/requisitions/{PRW}", timeout=60).status_code == 401)


# ───────────────────────── 5 · Approver Contacts ─────────────────────────
async def contacts_part():
    from helpers.permissions import verify_permission
    from routes import approver_contacts as AC, procurement as P, procurement_alerts as PA
    who = await AC.approvers()
    heads = {str(b[k]) for b in db.branches.find({"is_active": {"$ne": False}}, {"_id": 0, "manager_id": 1, "director_id": 1}) for k in ("manager_id", "director_id") if b.get(k)}
    ps = await P.get_settings()
    lists = [(str(e), lbl) for key, lbl in AC.PROC_LISTS for e in ps.get(key) or []]
    ts = db.travel_settings.find_one({}, {"_id": 0}) or {}
    lists += [(str(e), lbl) for key, lbl in AC.TRAVEL_LISTS for e in ts.get(key) or []]
    mgrs = {str(x) for k in ("manager_id", "hod_id") for x in db.users.distinct(k, {**AC.ACTIVE, "is_test_account": {"$ne": True}}) if x}
    ok("who counts as an approver: every store manager / director, every line manager / head, the purchase / payment / travel approvers from Settings, the category heads",
       heads and heads <= set(who) and all(who[h]["ticket"] for h in heads) and mgrs <= set(who) and all(e in who and lbl in who[e]["roles"] for e, lbl in lists)
       and any(r.startswith("Purchase requests — category head (") for r in who.get("006", {}).get("roles", [])) and len(lists) >= 3, (len(heads), len(mgrs), lists[:4]))
    rows, total = await AC.missing_rows()
    real = {x["employee_id"]: x for x in db.users.find({"employee_id": {"$in": list(who)}, **AC.ACTIVE, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1})}
    wrong = []
    for eid in real:
        c = (await PA._contacts({"employee_id": eid}) or [{}])[0]
        miss = [k for k in ("email", "mobile") if not c.get(k)]
        row = next((r for r in rows if r["employee_id"] == eid), None)
        if (row["missing"] if row else []) != miss or (row and (row["email"] or "") != (c.get("email") or "")) or (row and (row["mobile"] or "") != (c.get("mobile") or "")):
            wrong.append((eid, miss, row and row["missing"]))
    ok(f"the list is exactly the approvers the alerts cannot reach: checked against the alerts' own contact lookup for all {len(real)} real approvers ({len(rows)} have something missing); no test account, nobody who left",
       not wrong and total == len(real) and all(r["employee_id"] in real and r["missing"] and r["approves"] for r in rows) and rows == sorted(rows, key=lambda r: (-r["waiting"], r["name"])), wrong[:5])
    qa_rows, _ = await AC.missing_rows(with_test=True)
    q = {r["employee_id"]: r for r in qa_rows if r["employee_id"] in ("9011", "9012")}
    ok("a test account sees the QA approvers too (a real HR user does not): QA-MANAGER and QA-DIRECTOR — both details missing, tickets waiting for them counted",
       set(q) == {"9011", "9012"} and all(v["missing"] == ["email", "mobile"] and v["ticket_approver"] and v["waiting"] >= 1 for v in q.values())
       and q["9012"]["approves"] == ["A ticket is waiting for them"] and not any(r["employee_id"] in QA for r in rows), q)
    return await verify_permission("9011", "employees", "update")


def contacts_http(Ad, Mg, St):
    url = f"{API}/approver-contacts"
    codes = {"no sign-in": requests.get(url, timeout=60).status_code, "staff": requests.get(url, headers=St, timeout=60).status_code, "manager": requests.get(url, headers=Mg, timeout=60).status_code}
    r = requests.get(url, headers=Ad, timeout=120)
    d = r.json() if r.status_code == 200 else {}
    ids = [x["employee_id"] for x in d.get("rows") or []]
    ok("the list opens for the people who may edit employee records (HR / admins) only: 401 without sign-in, 403 for staff and a store manager",
       codes == {"no sign-in": 401, "staff": 403, "manager": 403} and r.status_code == 200 and d["count"] == len(ids) and "9012" in ids and "9011" in ids
       and d["ticket_count"] == sum(1 for x in d["rows"] if x["ticket_approver"]) and d["approvers"] >= d["count"], (codes, r.status_code, ids[:6]))
    put = lambda h, eid, body: requests.put(f"{url}/{eid}", headers=h or {}, json=body, timeout=120)   # noqa: E731
    bad = {"staff": put(St, "9012", {"email": MAIL}), "no sign-in": put(None, "9012", {"email": MAIL}), "nothing typed": put(Ad, "9012", {}), "not an approver": put(Ad, "9013", {"email": MAIL}),
           "mistyped": put(Ad, "9012", {"email": "qa626.director@gmial.com"}), "not an address": put(Ad, "9012", {"email": "qa626-director"}), "bad mobile": put(Ad, "9012", {"mobile": "+97150"})}
    now = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}})
    ok("saving is refused with the reason and nothing is stored: staff 403 · no sign-in 401 · nothing typed 400 · not on the list 404 · a mistyped address ('did you mean @gmail.com?') · not an address · a short mobile",
       {k: v.status_code for k, v in bad.items()} == {"staff": 403, "no sign-in": 401, "nothing typed": 400, "not an approver": 404, "mistyped": 400, "not an address": 400, "bad mobile": 400}
       and bad["mistyped"].json()["detail"] == "'qa626.director@gmial.com' looks mistyped — did you mean @gmail.com?" and "requires exactly" in bad["bad mobile"].json()["detail"]
       and not any(now.get(k) for k in CONTACT), ({k: (v.status_code, v.text[:90]) for k, v in bad.items()}, now))


# ───────────────────────── 6 · the screens ─────────────────────────
async def txt(pg, tid):
    return (await pg.locator(T(tid)).first.inner_text()).strip()


def note_id(tid):
    n = db.notifications.find_one({"recipient_employee_id": "9011", "notification_type": "ticket_approval_needed", "reference_id": tid, "created_at": {"$gte": START}}, sort=[("created_at", -1)])
    return n and n["notification_id"]


def bell_http(Mg, St):
    r = {t: requests.post(f"{API}/tickets/{t}/resend-approval", headers=St, json={}, timeout=120) for t in (B1, B2, C1)}
    lst = requests.get(f"{API}/notifications/9011", headers=Mg, timeout=120)
    notes = lst.json().get("notifications") or [] if lst.status_code == 200 else []
    mine = {t: [n for n in notes if n.get("reference_id") == t and n["notification_type"] == "ticket_approval_needed"] for t in (B1, B2, C1)}
    ok("three QA tickets reach QA-MANAGER's bell; his notification list marks the newest note of each as 'can decide' (older notes of the same ticket are not)",
       all(v.status_code == 200 for v in r.values()) and all(mine[t] and mine[t][0]["notification_id"] == note_id(t) and mine[t][0].get("can_decide") is True
                                                             and not any(n.get("can_decide") for n in mine[t][1:]) for t in mine), ({k: v.status_code for k, v in r.items()}, lst.status_code))
    ok("nobody else can read his list", requests.get(f"{API}/notifications/9011", headers=St, timeout=60).status_code == 403 and requests.get(f"{API}/notifications/9011", timeout=60).status_code == 401)


async def app_part(b, errs):
    ctx, pg = await u.app(b, "9011", errs)   # the approver, in his notification list
    n1, n2 = note_id(B1), note_id(B2)
    await pg.goto(f"{BASE}/notifications", wait_until="domcontentloaded")
    await pg.locator(T(f"notif-approve-{n1}")).first.wait_for(timeout=180000)
    ok("phone app · the notification of a waiting ticket has Approve and Reject on it", await pg.locator(T(f"notif-reject-{n1}")).count() == 1 and await pg.locator(T(f"notif-approve-{n2}")).count() == 1)
    await pg.locator(T(f"notif-approve-{n1}")).first.click()
    await pg.locator(T(f"notif-approve-yes-{n1}")).first.wait_for(timeout=20000)
    ask = await txt(pg, f"notif-decide-ask-{n1}")
    await pg.locator(T(f"notif-decide-cancel-{n1}")).first.click()
    await pg.locator(T(f"notif-approve-{n1}")).first.wait_for(timeout=20000)
    ok("phone app · Approve asks first — 'Approve this ticket?' — and Cancel changes nothing", ask == "Approve this ticket?" and db.tickets.find_one({"ticket_id": B1})["status"] == "pending_approval")
    await pg.locator(T(f"notif-approve-{n1}")).first.click()
    await pg.locator(T(f"notif-approve-yes-{n1}")).first.click()
    await pg.locator(T(f"notif-decided-{n1}")).first.wait_for(timeout=120000)
    done = await txt(pg, f"notif-decided-{n1}")
    t1 = db.tickets.find_one({"ticket_id": B1}, {"_id": 0})
    ok("phone app · 'Yes, approve' approves the ticket from the list: the note shows it in green, the buttons are gone, the ticket is approved under his name",
       done.startswith("✓") and "approved" in done.lower() and await pg.locator(T(f"notif-approve-{n1}")).count() == 0 and t1["status"] == "approved" and t1["approved_by"] == "9011", (done, t1["status"]))
    await pg.locator(T(f"notif-reject-{n2}")).first.click()
    await pg.locator(T(f"notif-reject-send-{n2}")).first.click()
    await pg.locator(T(f"notif-decide-error-{n2}")).first.wait_for(timeout=20000)
    err = await txt(pg, f"notif-decide-error-{n2}")
    ok("phone app · Reject needs the reason: without it 'Please type the reason for rejecting' and nothing changes", err == "Please type the reason for rejecting"
       and await txt(pg, f"notif-decide-ask-{n2}") == "Reject this ticket — why?" and db.tickets.find_one({"ticket_id": B2})["status"] == "pending_approval", err)
    await pg.locator(T(f"notif-reject-reason-{n2}")).first.fill("QA626 not needed this month")
    await pg.locator(T(f"notif-reject-send-{n2}")).first.click()
    await pg.locator(T(f"notif-decided-{n2}")).first.wait_for(timeout=120000)
    t2 = db.tickets.find_one({"ticket_id": B2}, {"_id": 0})
    ok("phone app · with the reason the ticket is rejected from the list — and the reason is kept on the ticket", await txt(pg, f"notif-decided-{n2}") == "✕ Rejected by you"
       and t2["status"] == "rejected" and t2["approved_by"] == "9011" and t2["resolution_notes"] == "QA626 not needed this month", (t2["status"], t2.get("resolution_notes")))
    await pg.screenshot(path=SS + "bell.jpg", quality=40, type="jpeg")
    await pg.goto(f"{BASE}/notifications", wait_until="domcontentloaded")
    await pg.locator(T(f"notif-decided-{n1}")).first.wait_for(timeout=180000)
    day = ddmm(datetime.now(timezone.utc))
    ok("phone app · opened again later, the notes say what happened: 'Approved by QA-MANAGER (TEST) on dd/mm/yyyy' / 'Rejected by …' — no buttons",
       await txt(pg, f"notif-decided-{n1}") == f"✓ Approved by QA-MANAGER (TEST) on {day}" and await txt(pg, f"notif-decided-{n2}") == f"✕ Rejected by QA-MANAGER (TEST) on {day}"
       and await pg.locator(T(f"notif-approve-{n1}")).count() == 0 and await pg.locator(T(f"notif-reject-{n2}")).count() == 0, await txt(pg, f"notif-decided-{n1}"))
    await pg.goto(f"{BASE}/tickets/{IT}", wait_until="domcontentloaded")
    await pg.get_by_text("QA626 new laptop").first.wait_for(timeout=180000)
    await pg.wait_for_timeout(4000)
    ok("phone app · the store manager opens the IT ticket: no 'Send to Procurement'", await pg.locator(T("send-to-procurement-btn")).count() == 0)
    await ctx.close()

    ctx, pg = await u.app(b, "9001", errs)   # IT department
    await pg.goto(f"{BASE}/tickets/{IT}", wait_until="domcontentloaded")
    await pg.locator(T("send-to-procurement-btn")).first.wait_for(timeout=180000)
    await pg.locator(T("send-to-procurement-btn")).first.click()
    await pg.locator(T("send-to-procurement-modal")).first.wait_for(timeout=30000)
    ok("phone app · the IT team has 'Send to Procurement' on the IT ticket and it opens the form", "Send to Procurement" in await txt(pg, "send-to-procurement-modal"))
    await pg.locator(T("send-to-procurement-close")).first.click()
    await pg.goto(f"{BASE}/tickets/{MK}", wait_until="domcontentloaded")
    await pg.get_by_text("QA626 shop banner").first.wait_for(timeout=180000)
    await pg.wait_for_timeout(4000)
    ok("phone app · a Super Admin on a marketing ticket: no 'Send to Procurement'", await pg.locator(T("send-to-procurement-btn")).count() == 0)
    await pg.goto(f"{BASE}/procurement/{PRW}", wait_until="domcontentloaded")
    await pg.locator(T("approver-told")).first.wait_for(timeout=180000)
    card = await txt(pg, "approver-told")
    ok("phone app · the purchase request shows 'What QA-DIRECTOR (TEST) was sent' with the result on top and the lines (no ticket-style reminder line)",
       "what qa-director (test) was sent" in card.lower() and (await txt(pg, "approver-told-headline-9012")).startswith("Only the app bell reached Qa-Director — WhatsApp: no mobile number")
       and await pg.locator("[data-testid^='approver-told-row-9012-']").count() == 2 and await txt(pg, "approver-told-wa-9012-0") == f"WhatsApp: {NO_WA}"
       and await txt(pg, "approver-told-bell-9012-0") == "App bell: Sent" and "Reminder — waiting too long" in await txt(pg, "approver-told-row-9012-1")
       and await pg.locator(T("approver-told-reminders-9012")).count() == 0 and "not opened yet" in await txt(pg, "approver-told-bell-summary-9012"), card[:300])
    await pg.locator(T("approver-told")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app_pr.jpg", quality=40, type="jpeg")
    await ctx.close()

    ctx, pg = await u.app(b, "9013", errs)   # the person who raised it
    await pg.goto(f"{BASE}/tickets/{C1}", wait_until="domcontentloaded")
    await pg.locator(T("approver-told-requester-9011")).first.wait_for(timeout=180000)
    line = await txt(pg, "approver-told-requester-9011")
    ok("phone app · the ticket tells its raiser that they were told the approver could not be reached, and how (app bell · WhatsApp: no mobile on their own profile)",
       line.startswith(f"The person who raised it was told on {ddmm(datetime.now(timezone.utc))}") and line.endswith(f"that they could not be reached — app bell · WhatsApp: {NO_WA}")
       and "The person who raised it was told on" in await txt(pg, "approver-told-requester-9012"), line)   # the link went to both approvers; neither could be reached
    await ctx.close()


async def portal_part(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    await pg.locator(T("nav-approver-contacts")).first.wait_for(timeout=120000)
    await pg.locator(T("approver-contacts-nav-badge")).first.wait_for(timeout=120000)
    n0 = int(await txt(pg, "approver-contacts-nav-badge"))
    await u.go(pg, "approver-contacts", T("ac-table"))
    count = await txt(pg, "ac-count")
    rows0 = await pg.locator("[data-testid^='ac-row-']").count()
    ok("portal · 'Approver Contacts' is in the menu under Employee Management with the number of approvers to fix; the page lists them", n0 == rows0 and count.startswith(f"{n0} of ")
       and count.endswith("approvers have something missing") and await pg.locator(T("ac-row-9012")).count() == 1 and await pg.locator(T("ac-row-9011")).count() == 1, (n0, rows0, count))
    ok("portal · each line: who, what they approve, tickets waiting for them now, and boxes only for what is missing",
       "QA-DIRECTOR (TEST)" in await txt(pg, "ac-row-9012") and await txt(pg, "ac-approves-9012") == "A ticket is waiting for them" and await txt(pg, "ac-waiting-9012") == "1 ticket"
       and await pg.locator(T("ac-email-9012")).is_enabled() and await pg.locator(T("ac-mobile-9012")).is_enabled(), await txt(pg, "ac-row-9012"))
    await pg.locator(T("ac-filter-tickets")).first.click()
    await pg.wait_for_timeout(500)
    tk_rows = await pg.locator("[data-testid^='ac-row-']").count()
    label = await txt(pg, "ac-filter-tickets")
    await pg.locator(T("ac-filter-all")).first.click()
    await pg.wait_for_timeout(500)
    ok("portal · 'Ticket approvers only' narrows the list to the people a ticket can wait for; 'Everyone who approves' brings all back", label == f"Ticket approvers only · {tk_rows}"
       and 0 < tk_rows <= rows0 and await pg.locator("[data-testid^='ac-row-']").count() == rows0 and await txt(pg, "ac-filter-all") == f"Everyone who approves · {rows0}", (label, tk_rows, rows0))
    await pg.locator(T("ac-save-9012")).first.click()
    await pg.wait_for_function("() => { const e = document.querySelector(\"[data-testid='ac-msg-9012']\"); return e && e.style.display !== 'none'; }", timeout=30000)
    m0 = await txt(pg, "ac-msg-9012")
    await pg.locator(T("ac-email-9012")).first.fill("qa626.director@gmial.com")
    await pg.locator(T("ac-save-9012")).first.click()
    await pg.wait_for_function("() => (document.querySelector(\"[data-testid='ac-msg-9012']\") || {}).textContent.includes('mistyped')", timeout=60000)
    m1 = await txt(pg, "ac-msg-9012")
    ok("portal · Save with nothing typed / with a mistyped address is refused on the line itself, in words", m0 == "Type the e-mail address or the mobile number first"
       and m1 == "'qa626.director@gmial.com' looks mistyped — did you mean @gmail.com?" and not db.users.find_one({"employee_id": "9012"}).get("personal_email"), (m0, m1))
    await pg.locator(T("ac-email-9012")).first.fill(MAIL)
    await pg.locator(T("ac-save-9012")).first.click()
    await pg.locator(T("ac-saved")).first.wait_for(timeout=60000)
    s1 = await txt(pg, "ac-saved")
    ok("portal · the e-mail alone is saved: the page says where the alerts now go and what is still missing; the line stays for the mobile, the e-mail box is filled and closed",
       s1 == f"✓ Saved — Qa-Director's approval alerts now go to {MAIL}. Still missing: mobile" and await pg.locator(T("ac-row-9012")).count() == 1
       and await pg.locator(T("ac-email-9012")).input_value() == MAIL and await pg.locator(T("ac-email-9012")).is_disabled() and await pg.locator(T("ac-mobile-9012")).is_enabled()
       and int(await txt(pg, "approver-contacts-nav-badge")) == n0, s1)
    await pg.locator(T("ac-mobile-9012")).first.fill("0500000626")
    await pg.locator(T("ac-save-9012")).first.click()
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='ac-row-9012']\")", timeout=60000)
    s2 = await txt(pg, "ac-saved")
    usr = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}})
    from routes import procurement_alerts as PA
    c = (await PA._contacts({"employee_id": "9012"}))[0]
    ok("portal · the mobile typed the local way (0500000626) is saved with the country code; the person is complete, leaves the list and the menu number goes down by one",
       s2 == f"✓ Saved — Qa-Director's approval alerts now go to {MAIL} and {MOB}" and int(await txt(pg, "approver-contacts-nav-badge")) == n0 - 1
       and await pg.locator("[data-testid^='ac-row-']").count() == rows0 - 1, (s2, usr))
    ok("portal · it is on the employee's profile (Personal Email — not a company address — and Official Mobile), and the alerts' own lookup now finds both",
       usr["personal_email"] == MAIL and usr["official_mobile"] == MOB and not usr.get("work_email") and c["email"] == MAIL and c["mobile"] == MOB, (usr, c))
    await pg.screenshot(path=SS + "contacts.jpg", quality=40, type="jpeg")
    r = requests.get(f"{API}/approver-contacts", headers=login("9001"), timeout=120).json()
    ok("portal · asked again, the server no longer lists QA-DIRECTOR; QA-MANAGER is still there", "9012" not in [x["employee_id"] for x in r["rows"]] and "9011" in [x["employee_id"] for x in r["rows"]])

    await u.go(pg, "ticket-dashboard", "#content")
    await pg.evaluate(f"tkOpen('{C1}')")
    await pg.locator(T("tk-desk-told-notes-9011")).first.wait_for(timeout=120000)
    notes = await txt(pg, "tk-desk-told-notes-9011")
    ok("portal · the ticket drawer also says the raiser was told that the approver could not be reached", f"The person who raised it was told on {ddmm(datetime.now(timezone.utc))}" in notes
       and f"that they could not be reached — app bell · WhatsApp: {NO_WA}" in notes, notes)

    st = {}
    route = f"/requisitions/{PRW}"
    await pg.goto(f"{BASE}/api/portal?page=procurement&route={route}", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("procurement-frame"), timeout=120000)
    for _ in range(240):
        st["fr"] = next((f for f in pg.frames if "/api/procurement-portal" in f.url and route in f.url), None)
        if st["fr"]:
            break
        await pg.wait_for_timeout(500)
    fr = st["fr"]
    await fr.locator(T("pr-approver-told")).first.wait_for(timeout=120000)
    card = (await fr.locator(T("pr-approver-told")).first.inner_text()).strip()
    g = lambda k: fr.locator(T(k)).first.inner_text()   # noqa: E731
    ok("portal · the request page (Procurement) has 'What QA-DIRECTOR (TEST) was sent': the result, both lines with WhatsApp / E-mail / App bell, the bell count",
       "what qa-director (test) was sent" in card.lower() and (await g("pr-told-headline-9012")).strip().startswith("⚠ Only the app bell reached Qa-Director — WhatsApp: no mobile number")
       and await fr.locator("[data-testid^='pr-told-row-9012-']").count() == 2 and (await g("pr-told-wa-9012-0")).strip() == f"WhatsApp: {NO_WA}"
       and (await g("pr-told-mail-9012-0")).strip() == f"E-mail: {NO_MAIL}" and (await g("pr-told-bell-9012-0")).strip() == "App bell: Sent"
       and "Reminder — waiting too long" in await g("pr-told-row-9012-1") and "App bell: 1 note" in await g("pr-told-bell-summary-9012")
       and ddmm(NOW - timedelta(days=2)) in await g("pr-told-row-9012-0"), card[:400])
    await fr.locator(T("pr-approver-told")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_pr.jpg", quality=40, type="jpeg")
    await ctx.close()


async def main():
    errs = []
    asks0 = db.approval_requests.count_documents({"ref": {"$nin": TICKETS}})
    prs0 = db.proc_requisitions.count_documents({"pr_id": {"$ne": PRW}})
    seed()
    try:
        await rule_part()
        await bell_rule_part()
        await requester_part()
        await proc_told_part()
        mgr_may = await contacts_part()
        ok("the in-process parts wrote nothing real: no bell, the QA asks still 'never asked'", db.notifications.count_documents({"reference_id": {"$in": TICKETS}, "created_at": {"$gte": START}}) == 0
           and "log" not in db.approval_requests.find_one({"key": t5.key(B1)}) and mgr_may is False)
        Ad, Mg, St = login("9001"), login("9011"), login("9013")
        rule_http(Ad, Mg, St)
        proc_told_http(Ad)
        contacts_http(Ad, Mg, St)
        bell_http(Mg, St)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            for part in (app_part, portal_part):
                try:
                    await part(b, errs)
                except Exception as e:  # noqa: BLE001
                    ok(f"the screen part '{part.__name__}' ran to the end", False, repr(e))
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc)
        db.users.update_one({"employee_id": "9012"}, {"$set": {k: DIR0.get(k) for k in CONTACT}})
        db.tickets.update_many({"ticket_id": {"$in": TICKETS}}, {"$set": {"status": "closed", "pending_approval_by": None, "pending_approval_ids": [], "closed_at": now, "updated_at": now}})
        db.approval_requests.update_many({"ref": {"$in": TICKETS}}, {"$set": {"open": False}})
        db.proc_requisitions.update_one({"pr_id": PRW}, {"$set": {"status": "cancelled", "updated_at": now.isoformat()}})
        told_real = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA},
                                                      "$or": [{"reference_id": {"$in": TICKETS + [PRW]}}, {"notification_type": {"$in": ["ticket_approval_needed", "ticket_approver_not_reached"]}}]})
        ok("clean-up: the QA tickets are closed, the QA request cancelled, QA-DIRECTOR's profile as before; no real person, ask, request or ticket was touched",
           db.tickets.count_documents({"ticket_id": {"$in": TICKETS}, "status": "closed"}) == 5 and db.proc_requisitions.find_one({"pr_id": PRW})["status"] == "cancelled"
           and db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}}) == DIR0 and told_real == 0
           and db.approval_requests.count_documents({"ref": {"$nin": TICKETS}}) == asks0 and db.proc_requisitions.count_documents({"pr_id": {"$ne": PRW}}) == prs0
           and db.proc_requisitions.count_documents({"ticket_id": {"$in": TICKETS}}) == 0, (told_real, asks0))
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
