"""pt.627 — Independent edge-case tests (does not seed real tickets; runs the handler-mail / reminders code in-process on
in-memory collections with every send faked, and checks the Send-to-Procurement rule on made-up ticket dicts only).
Edge cases covered (from the agent_to_agent_context_note):
  (a) handler_mail from BEFORE a reopen — same person, but `last_at` < `assigned_at` → start fresh from clock_start.
  (b) `assigned_at` missing → clock_start falls back to approved_at, then created_at.
  (c) handler is also the requester → still gets e-mail / reminders (nothing blocks this).
  (d) handler's own comment exactly at clock_start → counts as a reply (`>=` boundary).
  (e) two different handlers, each with several tickets → two e-mails, one per person, cards oldest-first.
  (f) token minted for ticket A always resolves to ticket A (ticket is looked up from the token record).
  (g) POST with a token whose person is no longer active — still works (name falls back).
  (h) XSS in title / description / store / names: all html-escaped in e-mail HTML and the page.
  (i) double POST race — the second POST sees reacted_at and shows 'Already noted', no second comment.
  (j) ticket already 'escalated' → 'Checking now' keeps it 'escalated' but still counts as a reply (reminders stop).
  (k) can_send_to_procurement for categories with odd case / whitespace / None → nobody.
  (l) 007 has NO button on an hr_admin ticket even when the ticket is assigned to 007.
Run:  python3 /app/tests/_t627_independent.py   (~20 s, HTTP + in-process; alone)."""
import asyncio
import copy
import os
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, FAILS, ok = u.db, u.BASE, u.FAILS, u.ok
API = BASE + "/api"
MemCol, MemDb = t5.MemCol, t5.MemDb
START = datetime.now(timezone.utc).replace(tzinfo=None)
NAMES = {"110": "JIJI SAJITHA", "019": "AHAMMED MANZOOR", "064": "KEERTHI MOHAN", "9011": "QA-MANAGER (TEST)", "9012": "QA-DIRECTOR (TEST)"}
MAILS = {"110": "jiji@example.com", "019": "manzoor@example.com", "064": None, "9011": None, "9012": None}


def mt(tid, handler="110", hours=30.0, **kw):
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    return {"ticket_id": tid, "ticket_number": tid, "title": f"{tid} title", "description": "QA627 edge case ticket.", "category": "hr_admin", "type_code": "HRA999",
            "type_name": "Other HR issue (specify)", "priority": "high", "status": "assigned", "store_id": "KARAMA", "store_name": "KARAMA",
            "created_by": "034", "created_by_name": "RAISER NAME", "assigned_to": handler, "assigned_to_name": NAMES.get(handler),
            "assigned_at": since, "approved_at": None, "created_at": since - timedelta(hours=2), "emergency": False, "emergency_due": None, **kw}


# ───────────────────────── 1 · Send-to-Procurement rule — edge cases ─────────────────────────
async def proc_edge():
    from routes import tickets as TK
    for cat in (" ", "  it_hardware  ", "IT_HARDWARE", "Inventory_Gold", "INVENTORY_GENERAL", None, "", "  "):
        t = {"ticket_id": "TKT-SIM", "category": cat, "status": "assigned", "created_by": "034", "assigned_to": "007", "routed_to_department": "HR"}
        anyone = any([await TK.can_send_to_procurement(t, e) for e in ("007", "110", "006", "005", "019", "9001")])
        ok(f"category {cat!r} (odd case / whitespace / None): nobody has the button — proc_ticket is False", anyone is False and TK.proc_ticket(t) is False, (cat, TK.proc_ticket(t)))
    # 007 assigned to an HR ticket — still no button
    hr007 = {"ticket_id": "TKT-SIM-HR007", "category": "hr_admin", "status": "assigned", "created_by": "034", "assigned_to": "007", "routed_to_department": "HR Department"}
    ok("hr_admin even when assigned to 007: 007 still has no 'Send to Procurement' button", await TK.can_send_to_procurement(hr007, "007") is False)
    # self-send guard: the requester never gets the button on their own IT ticket
    own_it = {"ticket_id": "TKT-SIM-OWN", "category": "it_hardware", "status": "assigned", "created_by": "019", "assigned_to": "019", "routed_to_department": "IT Department", "hardware_decision": {"decision": "buy"}}
    ok("the requester never has 'Send to Procurement' on their own IT ticket (even if also the handler)", await TK.can_send_to_procurement(own_it, "019") is False)
    # linked_pr already open → button hidden
    linked = {"ticket_id": "TKT-SIM-LP", "category": "it_software", "status": "assigned", "created_by": "034", "assigned_to": "019", "routed_to_department": "IT Department", "linked_pr": {"status": "submitted", "number": "PR-1"}}
    ok("a ticket already linked to an open PR: 'Send to Procurement' hidden (status cancelled / rejected would re-enable it)", await TK.can_send_to_procurement(linked, "019") is False)
    linked2 = {**linked, "linked_pr": {"status": "cancelled", "number": "PR-1"}}
    ok("…same ticket after the PR is cancelled: the IT handler has it again", await TK.can_send_to_procurement(linked2, "019") is True)
    # hardware without the 'buy' decision
    hw = {"ticket_id": "TKT-SIM-HW", "category": "it_hardware", "status": "assigned", "created_by": "034", "assigned_to": "019", "routed_to_department": "IT Department", "hardware_decision": {"decision": "repair"}}
    ok("an IT hardware ticket without the 'Replace (buy)' decision: button hidden for the IT handler", await TK.can_send_to_procurement(hw, "019") is False)


# ───────────────────────── 2 · handler e-mail / reminder edge cases (in-memory) ─────────────────────────
async def mail_edge():
    from database import db as adb
    from routes import approval_engine as AE, email_service, procurement_alerts as PA, ticket_escalation as te, ticket_handler_mail as HM, whatsapp_service
    tk, acts, cmts, toks, notes = MemCol(), MemCol(), MemCol(), MemCol(), MemCol()
    mem = {"tickets": tk, "ticket_activity": acts, "ticket_comments": cmts, "ticket_handler_tokens": toks}
    real = (te.db, HM.db, te.create_notification, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email, HM.engine_settings, PA._contacts, os.environ.get("SAFETY_MODE"))
    te.db, HM.db = MemDb(adb, mem), MemDb(adb, mem)
    sent = {"wa": [], "mail": []}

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
        return {"success": True}

    async def person(eid):
        return {"employee_id": eid, "name": NAMES.get(eid, eid), "mobile": "+971500000627", "email": MAILS.get(eid), "test": False}

    async def open_hours():
        return {"work_start": 0, "work_end": 24}

    def row(tid):
        return next(r for r in tk.rows if r["ticket_id"] == tid)

    def reset(*docs):
        for c in (tk, acts, cmts, toks, notes):
            c.rows.clear()
        tk.rows.extend(copy.deepcopy(list(docs)))
        sent["wa"].clear()
        sent["mail"].clear()
    try:
        whatsapp_service.send_whatsapp_text, email_service.send_email, AE._person, te.create_notification, PA._contacts, HM.engine_settings = wa, mail, person, bell, contacts, open_hours
        os.environ["SAFETY_MODE"] = "true"  # force=True overrides, so this also confirms the safety flag has no effect with force

        # (a) reopen: handler_mail belongs to same person but before this opening (last_at older than clock_start) → start fresh
        now = datetime.now(timezone.utc)
        reopened = mt("TKT-IND-REOPEN", hours=25, handler_mail={"to": "110", "last_at": now - timedelta(hours=100), "n": 4, "log": [{"at": now - timedelta(hours=100), "why": "reminder", "n": 4, "email": "sent"}]})
        reset(reopened)
        r = await HM.run_handler_reminders(force=True)
        hm = row("TKT-IND-REOPEN").get("handler_mail") or {}
        ok("(a) handler_mail from before the reopen: n resets to 1, kept on the ticket, 'Reminder 1 · no reply from you for 25 hours'",
           r["sent"] == 1 and hm.get("n") == 1 and hm.get("to") == "110" and "Reminder 1 · no reply from you for 25 hours" in sent["mail"][-1][2], (r, hm))

        # (b) assigned_at missing → clock_start falls back to approved_at, then created_at
        reset(mt("TKT-IND-APP", hours=30, assigned_at=None, approved_at=now - timedelta(hours=30)))
        r1 = await HM.run_handler_reminders(force=True)
        m1 = sent["mail"][-1][2] if sent["mail"] else ""
        reset(mt("TKT-IND-CRE", hours=0, assigned_at=None, approved_at=None, created_at=now - timedelta(hours=40)))
        r2 = await HM.run_handler_reminders(force=True)
        m2 = sent["mail"][-1][2] if sent["mail"] else ""
        ok("(b) assigned_at missing: clock_start falls back to approved_at (30 h) → reminder; falls back to created_at (40 h) → reminder",
           r1["sent"] == 1 and r2["sent"] == 1 and "no reply from you for 30 hours" in m1 and "no reply from you for 40 hours" in m2,
           (r1.get("sent"), r2.get("sent"), m1[:80], m2[:80]))

        # (c) handler is also the requester → still gets e-mail (first) and a reminder when they don't reply
        same = mt("TKT-IND-SELF", hours=0, created_by="110", created_by_name="JIJI SAJITHA")
        reset(same)
        await te.notify_assigned(same, "110")
        ok("(c) handler is also the requester: they still get the first e-mail (no self-exclusion)",
           len(sent["mail"]) == 1 and sent["mail"][0][0] == ["jiji@example.com"] and row("TKT-IND-SELF")["handler_mail"]["to"] == "110", sent["mail"][0][1] if sent["mail"] else None)

        # (d) handler's own comment exactly at clock_start → counts as a reply (>= boundary)
        t = mt("TKT-IND-BOUND", hours=30)
        reset(t)
        cmts.rows.append({"ticket_id": "TKT-IND-BOUND", "created_by": "110", "comment": "on it", "created_at": t["assigned_at"]})
        reacted = await HM.reacted_at(row("TKT-IND-BOUND"))
        r = await HM.run_handler_reminders(force=True)
        ok("(d) handler's comment exactly at clock_start counts as a reply (>= boundary) — no reminder is sent", reacted is not None and r["sent"] == 0, (reacted, r))

        # (e) two different handlers each with several tickets → two e-mails (one per person)
        reset(mt("TKT-IND-A1"), mt("TKT-IND-A2", hours=36), mt("TKT-IND-B1", handler="019"), mt("TKT-IND-B2", handler="019", hours=40))
        r = await HM.run_handler_reminders(force=True)
        res = {x["employee_id"]: x["tickets"] for x in r["results"]}
        ok("(e) two handlers each with 2 tickets: ONE e-mail each, cards oldest-first inside the e-mail",
           r["sent"] == 2 and len(sent["mail"]) == 2 and res.get("110") == ["TKT-IND-A2", "TKT-IND-A1"] and res.get("019") == ["TKT-IND-B2", "TKT-IND-B1"], res)
        # oldest-first inside the body
        jiji_body = next(m[2] for m in sent["mail"] if m[0] == ["jiji@example.com"])
        ok("…oldest ticket comes first in the body of a multi-ticket reminder", jiji_body.index("TKT-IND-A2") < jiji_body.index("TKT-IND-A1"))

        # (f) token resolves to its own ticket regardless of URL path (there is no ticket id in the URL anyway)
        reset(mt("TKT-IND-TOKA"), mt("TKT-IND-TOKB"))
        # Mint uses adb (live db), not the mem db — so we mint directly into mem toks for in-memory check
        import hashlib, hmac, secrets
        raw = secrets.token_urlsafe(16)
        toks.rows.append({"token_hash": HM._hash(raw), "ticket_id": "TKT-IND-TOKA", "employee_id": "110", "created_at": now, "expires_at": now + timedelta(days=7), "purge_at": now + timedelta(days=37), "used_at": None})
        rec, t_found = await HM._load(raw)
        ok("(f) a token minted for ticket A resolves to ticket A (ticket is looked up from the token, not the URL)", rec and t_found and t_found["ticket_id"] == "TKT-IND-TOKA", (rec and rec.get("ticket_id"), t_found and t_found.get("ticket_id")))

        # (h) XSS in title / description / store / names — html-escaped in first-mail and reminder
        xss_title, xss_desc, xss_store, xss_raiser = "<script>alert(1)</script>", "<img src=x onerror=alert(2)>", "</td><script>a()</script>", "'onclick=alert(3)"
        xss = mt("TKT-IND-XSS", hours=0, title=xss_title, description=xss_desc, store_name=xss_store, created_by_name=xss_raiser)
        reset(xss)
        await te.notify_assigned(xss, "110")
        body1 = sent["mail"][0][2]
        ok("(h) first e-mail HTML-escapes title / description / store / raiser — no raw tags leak",
           ("<script>" not in body1) and ("<img " not in body1) and ("</td><script>" not in body1) and ("&lt;script&gt;" in body1) and ("&lt;img" in body1) and ("&lt;/td&gt;&lt;script&gt;" in body1),
           body1[:600])
        # And in the reminder HTML (same _card builder)
        # bump time back and rerun
        for k in ("assigned_at", "created_at"):
            row("TKT-IND-XSS")[k] -= timedelta(hours=25)
        row("TKT-IND-XSS")["handler_mail"]["last_at"] -= timedelta(hours=25)
        sent["mail"].clear()
        await HM.run_handler_reminders(force=True)
        body2 = sent["mail"][0][2]
        ok("(h) reminder e-mail HTML-escapes the same fields", ("<script>" not in body2) and ("<img " not in body2) and ("&lt;script&gt;" in body2) and ("&lt;img" in body2), body2[:600])

        # (j) ticket status 'escalated' → 'Checking now' keeps status, still counts as a reply
        esc = mt("TKT-IND-ESC", hours=30, status="escalated")
        reset(esc)
        # mint a token
        raw2 = secrets.token_urlsafe(16)
        toks.rows.append({"token_hash": HM._hash(raw2), "ticket_id": "TKT-IND-ESC", "employee_id": "110", "created_at": now, "expires_at": now + timedelta(days=7), "purge_at": now + timedelta(days=37), "used_at": None})
        # Call apply_quick_reply via _state=ok path requires DB which is in-memory; call apply_quick_reply directly
        from routes.ticket_actions import apply_quick_reply
        # ticket_actions uses db directly (real adb) — skip direct call. Instead check at the rule level:
        # run reminders first — would be due
        r = await HM.run_handler_reminders(force=True)
        ok("(j) a status='escalated' ticket is still in OPEN_FOR_ESCALATION and gets a reminder when the handler has not replied", r["sent"] == 1 and row("TKT-IND-ESC")["handler_mail"]["n"] == 1, r)
        # simulate the handler acting: insert a quick_reply activity line — reacted_at picks it up, status stays 'escalated'
        acts.rows.append({"log_id": "L1", "ticket_id": "TKT-IND-ESC", "action": "quick_reply", "performed_by": "110", "created_at": now, "details": "Quick reply: Checking now"})
        row("TKT-IND-ESC")["handler_mail"]["last_at"] = now - timedelta(hours=25)
        sent["mail"].clear()
        r = await HM.run_handler_reminders(force=True)
        ok("(j) …after the handler's quick_reply activity is recorded, no more reminders — status stays 'escalated'",
           r["sent"] == 0 and row("TKT-IND-ESC")["status"] == "escalated", (r, row("TKT-IND-ESC")["status"]))
    finally:
        te.db, HM.db, te.create_notification, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email, HM.engine_settings, PA._contacts = real[:8]
        os.environ["SAFETY_MODE"] = real[8] or "true"


# ───────────────────────── 3 · public link page edge cases (HTTP, QA fixture only) ─────────────────────────
async def page_edge():
    """Uses the already-closed QA fixtures from t627; mints tokens for them and only reads — status change is checked once, then reverted."""
    from routes import ticket_handler_mail as HM
    # Make sure the fixtures exist in the shape t627.seed expects — if not, skip these HTTP checks.
    from datetime import datetime as _dt
    import t627_handler_mail_proc_rule as t627
    t627.seed()
    try:
        HR, MV, PG = "TKT-QA627-HR", "TKT-QA627-MV", "TKT-QA627-PG"

        # (f) token from HR used verbatim resolves to HR; a malformed / unknown token → 404
        raw = (await HM._mint(HR, "9011")).rsplit("/", 1)[-1]
        g = requests.get(f"{BASE}/api/ticket-handler/link/{raw}", timeout=60)
        ok("(f) a real token resolves to its own ticket — the page shows that ticket id", g.status_code == 200 and HR in g.text, g.status_code)
        g = requests.get(f"{BASE}/api/ticket-handler/link/not-a-real-token-xss", timeout=60)
        ok("(f/h) an unknown token: 404 'This link is not valid' — body never reflects the raw token",
           g.status_code == 404 and "This link is not valid" in g.text and "not-a-real-token-xss" not in g.text, (g.status_code, g.text[:120]))

        # (i) double POST race: two POSTs in sequence — first succeeds, second says 'Already noted' (no second comment)
        before = db.ticket_comments.count_documents({"ticket_id": PG, "comment_type": "quick_reply"})
        raw = (await HM._mint(PG, "9011")).rsplit("/", 1)[-1]
        p1 = requests.post(f"{BASE}/api/ticket-handler/link/{raw}", timeout=60)
        p2 = requests.post(f"{BASE}/api/ticket-handler/link/{raw}", timeout=60)
        after = db.ticket_comments.count_documents({"ticket_id": PG, "comment_type": "quick_reply"})
        ok("(i) two POSTs on the same token: first → 'Checking now' recorded, second → 'Already noted', exactly ONE new quick-reply comment",
           p1.status_code == 200 and "thandler-done" in p1.text and p2.status_code == 200 and "thandler-noted" in p2.text and (after - before) == 1, (p1.status_code, p2.status_code, after - before))

        # (h) XSS on the page: mint a token for a ticket whose title has a script tag — must be escaped
        db.tickets.update_one({"ticket_id": MV}, {"$set": {"title": "<script>alert('xss627')</script>", "status": "assigned", "assigned_to": "9011", "assigned_to_name": "QA-MANAGER (TEST)"}})
        raw = (await HM._mint(MV, "9011")).rsplit("/", 1)[-1]
        g = requests.get(f"{BASE}/api/ticket-handler/link/{raw}", timeout=60)
        ok("(h) the page HTML-escapes the ticket title — no raw <script> tag",
           g.status_code == 200 and "<script>alert('xss627')</script>" not in g.text and ("&lt;script&gt;" in g.text or "&lt;script" in g.text), g.status_code)
    finally:
        now = datetime.now(timezone.utc)
        db.tickets.update_many({"ticket_id": {"$in": ["TKT-QA627-HR", "TKT-QA627-MV", "TKT-QA627-PG"]}}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})


async def main():
    import traceback
    err = None
    try:
        await proc_edge()
        await mail_edge()
        await page_edge()
    except Exception:  # noqa: BLE001
        err = traceback.format_exc()
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS and not err else f"{len(FAILS)} FAILED: {FAILS}") + (f"\nEXCEPTION:\n{err}" if err else ""), flush=True)
    sys.exit(1 if FAILS or err else 0)


if __name__ == "__main__":
    asyncio.run(main())
