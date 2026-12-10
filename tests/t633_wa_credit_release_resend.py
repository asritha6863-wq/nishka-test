"""pt.633 — (1) Message Log / delivery board: 'WhatsApp credit has run out, please top up' instead of the provider's code.
(2) The first message refused for no credit warns Super Admin, 007, the IT team and the Finance head by e-mail + app bell — once;
three accepted messages in a row = 'working again'; the next refusal warns again. (3) Requests ALREADY waiting at the Budget
Controller within AED 50,000 move on to the next approver. (4) 007 / Super Admin send the refused approval, roster and ticket
messages again: only what is still waiting, or everything as it was written.
NOTHING IS DELETED and no real person is written to: the warning and the resend run in-process on QA collections
(`qa633_send_log`, `qa633_wa_credit_state`) with the bell, the e-mail and the WhatsApp send faked; over HTTP only QA accounts
(9001 / 9011 / 9013), QA requests `qa633-pr-*`, QA tickets `TKT-QA633-*` and three QA rows `qa633-h*` in the send log (moved out
of every window at the end). The preview never sends (Safety Mode) — the resend over HTTP must say so and mark nothing.
Run:  nohup python3 /app/tests/t633_wa_credit_release_resend.py > /tmp/t633.log 2>&1 &   (~2 min; alone)."""
import asyncio
import sys
import uuid
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import t628_training_perms_handler as t8  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/633_", u.ok
API, get, post, login = t8.API, t8.get, t8.post, t5.login
START = datetime.now(timezone.utc).replace(tzinfo=None)
NOW = datetime.now(timezone.utc)
UAE = timedelta(hours=4)
QA = ["9001", "9011", "9012", "9013"]
NO_CREDIT = "WhatsApp credit has run out, please top up"
ERR = "ERROR_INSUFFICIENT_BALANCE"
QLOG, QSTATE = "qa633_send_log", "qa633_wa_credit_state"
W, X = "qa633-pr-w", "qa633-pr-x"                                                    # resend: waiting for 9012 · already approved
RA, RB, RC, RD, RE, RF = (f"qa633-pr-{c}" for c in "abcdef")                          # release
PRS = [W, X, RA, RB, RC, RD, RE, RF]
TA, TB, TC = "TKT-QA633-A", "TKT-QA633-B", "TKT-QA633-C"
H1, H2, H3 = "qa633-h1", "qa633-h2", "qa633-h3"
ST = {"employee_id": "9013", "name": "QA-STAFF (TEST)"}
PHONE = {e: "+97150000" + e for e in QA}
ddmm = lambda d: d.strftime("%d/%m")   # noqa: E731
TODAY = (NOW + UAE).date()


def pr_doc(pr_id, total, status, stages, **kw):
    ts = NOW.isoformat()
    return {"pr_id": pr_id, "number": "PR-QA633-" + pr_id[-1].upper(), "branch": "HO", "category_id": "it", "category_name": "IT & Electronics", "request_type": "purchase", "requested_by": ST,
            "created_by": ST, "department": "QA", "for_department": "", "lines": [{"line_id": "qa633l1", "item_id": None, "description": "QA633 label printer", "brand": "", "model": "", "qty": 1.0,
                                                                                    "unit": "pcs", "est_unit_price": total, "est_total": total}],
            "est_total": total, "currency": "AED", "priority": "normal", "justification": "QA633 test", "attachments": [], "stages": stages, "skipped_stages": ["pending_store_head"], "approvals": [],
            "status": status, "stage_entered_at": ts, "history": [{"at": ts, "by": ST, "action": "created", "note": ""}], "created_at": ts, "updated_at": ts, "submitted_at": ts, "qa": "t633", **kw}


def seed():
    chain = ["pending_category_head", "pending_budget", "pending_operations"]
    docs = [pr_doc(W, 4950.22, "pending_line_manager", ["pending_line_manager", "pending_operations"], line_manager_ids=["9012"]),
            pr_doc(X, 111.11, "approved", ["pending_line_manager", "pending_operations"], line_manager_ids=["9012"], approved_at=NOW.isoformat()),
            pr_doc(RA, 4950.22, "pending_budget", list(chain), category_owner_ids=["9012"], budget_approver_ids=["9012"]),
            pr_doc(RB, 60000.0, "pending_budget", list(chain), category_owner_ids=["9012"], budget_approver_ids=["9012"]),
            pr_doc(RC, 4000.0, "pending_budget", ["pending_category_head", "pending_budget"], category_owner_ids=["9012"], budget_approver_ids=["9012"]),
            pr_doc(RD, 3000.0, "pending_category_head", list(chain), category_owner_ids=["9012"], budget_approver_ids=["9012"]),
            pr_doc(RE, 3000.0, "pending_budget", [], budget_approver_ids=["9012"]),
            pr_doc(RF, 50000.0, "pending_budget", ["pending_budget", "pending_finance"], budget_approver_ids=["9012"])]
    for d in docs:
        db.proc_requisitions.replace_one({"pr_id": d["pr_id"]}, d, upsert=True)
    for d in (t5.ticket_doc(TA, "QA633 printer not printing", status="assigned", assigned_to="9011", assigned_to_name="QA-MANAGER (TEST)", qa="t633"),
              t5.ticket_doc(TB, "QA633 closed long ago", status="closed", qa="t633"), t5.ticket_doc(TC, "QA633 waiting for the manager", qa="t633")):
        db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)
    db.approval_requests.update_many({"kind": "ticket", "ref": {"$in": [TA, TB, TC]}}, {"$set": {"open": False}})


def row(tag, src, kind, eid, msg, hours=3.0, error=ERR, **kw):
    sent = (NOW - timedelta(hours=hours)).isoformat()
    return {"log_id": f"{tag}", "phone": PHONE[eid], "phone_masked": "+971••••••" + eid[-3:], "message": msg[:220], "sent_at": sent, "success": False, "suppressed": False, "error": error,
            "provider": "nexus", "source": src, "label": "QA633", "kind": kind, "employee_id": eid, "pr_id": None, "ticket_id": None, "qa": "t633", **kw}


def rows_for(run):
    """One outage: what was refused (and what must never be offered). → (rows, ids by short name)."""
    long_ask = ("🛒 Purchase · Approval needed · PR-QA633-W · HO | AED 4,950.22 incl. VAT · Normal priority · IT & Electronics | QA633 label printer × 1 pcs | Submitted by QA-STAFF (TEST) — "
                "the old printer at the counter prints half labels and the stickers peel off; the supplier confirmed stock for this week | Approve or reject: https://example.test/l/QA633aa")
    nudge = ("⏰ Purchase · Still waiting for you · PR-QA633-W · HO | AED 4,950.22 incl. VAT | QA633 label printer × 1 pcs — waiting 3 working days at Line Manager / HOD approval. "
             "QA-STAFF (TEST) asked again this morning because the counter cannot print labels | Approve or reject: https://example.test/l/QA633bb and more words here")
    wk_next = f"Duty roster changed · HAMDAN Mon {ddmm(TODAY - timedelta(days=2))}–Sun {ddmm(TODAY + timedelta(days=4))} — Mon {ddmm(TODAY - timedelta(days=2))}: OFF | Tue: 14:00-23:00"
    wk_past = f"Duty roster changed · HAMDAN Mon {ddmm(TODAY - timedelta(days=9))}–Sun {ddmm(TODAY - timedelta(days=3))} — Mon {ddmm(TODAY - timedelta(days=9))}: OFF | Tue: 10:00-19:00"
    n = lambda k: f"{run}-{k}"   # noqa: E731
    PA, DR, TE, AE = "routes.procurement_alerts", "routes.duty_roster", "routes.ticket_escalation", "routes.approval_engine"
    rows = [
        row(n("a1"), PA, "approval_needed", "9012", long_ask, 5, pr_id=W, full_text=long_ask),
        row(n("a2"), PA, "aging_approver", "9012", nudge, 2, pr_id=W),                                        # refused before the whole text was kept
        row(n("a3"), PA, "approval_needed", "9012", "🛒 Purchase · Approval needed · PR-QA633-X · HO | AED 111.11", 4, pr_id=X),
        row(n("a4"), PA, "requester_approved_stage", "9013", "✅ PR-QA633-W approved by the Store Head — now with the Line Manager", 4, pr_id=W),
        row(n("a5"), PA, "ready_for_po", "9011", "🧾 PR-QA633-X is fully approved — ready for the purchase order", 4, pr_id=X),
        row(n("r1"), DR, "duty_roster", "9013", wk_next, 3),
        row(n("r2"), DR, "duty_roster", "9013", wk_past, 3.5),
        row(n("r3"), DR, "attendance_punch_in_reminder", "9013", "Punch in reminder — Your AFTERNOON SHIFT shift starts now (14:00) — please punch in.", 3),
        row(n("r4"), DR, "duty_weekly_off_digest", "9013", f"Weekly-off digest · HAMDAN — 3 staff without a fixed weekly off until {ddmm(TODAY + timedelta(days=6))}", 3),
        row(n("t1"), TE, "ticket_assigned", "9011", f"🎫 New ticket assigned to you · {TA} · HAMDAN · QA633 printer not printing · MEDIUM", 6, ticket_id=TA),
        row(n("t2"), TE, "ticket_assigned", "9011", f"🎫 New ticket assigned to you · {TB} · HAMDAN · QA633 closed long ago · MEDIUM", 6, ticket_id=TB),
        row(n("t3"), AE, "ticket_approval_needed", "9011", f"🎫 Ticket awaiting your approval · {TC} · HAMDAN · QA633 waiting for the manager · MEDIUM", 3),
        row(n("t4"), AE, "ticket_approval_needed", "9012", f"🎫 Ticket awaiting your approval · {TC} · HAMDAN · QA633 waiting for the manager · MEDIUM", 3),
        row(n("t5"), TE, "helpdesk_daily_plan", "9011", f"📋 Your helpdesk plan · 1 open · 1. {TA} · HAMDAN · QA633 printer not printing · day 2", 1.5, ticket_id=TA),
        row(n("d1"), TE, "ticket_reply_nudge", "9011", f"💬 {TA} — the store is waiting for your reply since yesterday", 2.5, ticket_id=TA),
        row(n("d2"), TE, "ticket_reply_nudge", "9011", f"💬 {TA} — the store is waiting for your reply since yesterday", 1, ticket_id=TA),
        # never offered:
        row(n("s1"), "routes.signin_security", "signin_code", "9013", "(login code — not stored)", 2),
        row(n("o1"), "routes.sales_report_scheduler", "daily_sales", "9012", "Daily sales · HAMDAN · AED 1,000", 2),
        row(n("x1"), TE, "ticket_assigned", "9011", f"🎫 {TA} assigned — wrong number case", 2, error="MSISDN__LENGTH_NOT_MATCHED", ticket_id=TA),
        row(n("old"), PA, "approval_needed", "9012", "🛒 Purchase · Approval needed · PR-QA633-W · ten days ago", 24 * 10, pr_id=W),
        {**row(n("z1"), TE, "ticket_assigned", "9011", f"🎫 {TA} — preview", 2, error="safety_mode_preview", ticket_id=TA), "suppressed": True},
        {**row(n("y1"), TE, "ticket_escalated", "9011", f"⚠️ {TA} escalated — sent again already", 2, ticket_id=TA), "resent_at": NOW.isoformat(), "resent_by": "9001"},
    ]
    return rows, {r["log_id"].split("-")[-1]: r["log_id"] for r in rows}


def fresh_rows():
    """A new outage in the QA log: earlier runs' rows are marked 'sent again' (never removed)."""
    db[QLOG].update_many({"resent_at": None}, {"$set": {"resent_at": "qa-reset"}})
    rows, ids = rows_for("q" + uuid.uuid4().hex[:8])
    db[QLOG].insert_many([dict(r) for r in rows])
    return ids


class Sender:
    """Stands in for whatsapp_service.send_whatsapp_text: answers from `plan` (then success) and logs like the real one."""
    def __init__(self, wd, plan=()):
        self.wd, self.plan, self.sent = wd, list(plan), []

    async def __call__(self, phone, text, config=None, *, context=None):
        res = self.plan.pop(0) if self.plan else {"success": True, "message_id": "qa633", "provider": "nexus"}
        self.sent.append({"phone": phone, "text": text, "ctx": dict(context or {}), "res": res})
        await self.wd.log_send(phone, text, res, "", dict(context or {}))
        return res


# ───────────────────────── 1 · the words ─────────────────────────
def words_part():
    from routes import whatsapp_delivery as wd
    pr = wd.plain_reason
    ok("plain words: 'ERROR_INSUFFICIENT_BALANCE', the provider's long form and 'Insufficient credit' all read 'WhatsApp credit has run out, please top up'",
       all(pr(e) == NO_CREDIT for e in (ERR, "{'message': 'Payload Conflict', 'error': 'ERROR_INSUFFICIENT_BALANCE'}", "Payload Conflict: insufficient balance", "Insufficient credit on the account",
                                         "HTTP 402: Insufficient funds")), [pr(ERR)])
    ok("other reasons keep their own words (wrong number · template · provider down · rate card) — only 'insufficient balance / credit / funds' is the credit",
       pr("MSISDN__LENGTH_NOT_MATCHED").startswith("Mobile number") and pr("ERROR_TEMPLATE_NOT_AVAILABLE").startswith("The WhatsApp message template") and pr("502 Bad Gateway") == "WhatsApp service was down for a moment"
       and pr("ERROR_JOB_COST_RATE_CARD_NOT_AVAILABLE") == "ERROR_JOB_COST_RATE_CARD_NOT_AVAILABLE" and not wd.is_no_credit("Insufficient permissions") and not wd.is_no_credit("") and not wd.is_no_credit(None),
       [pr("MSISDN__LENGTH_NOT_MATCHED"), pr("ERROR_JOB_COST_RATE_CARD_NOT_AVAILABLE")])
    line = wd._digest_text([{"name": "QA", "employee_id": "9013", "phone_masked": "+971•••013", "tick": "failed", "error": ERR, "last_at": NOW.isoformat(), "label": "Helpdesk", "fails": 1, "sends": 1}], "QA", "x", "today")
    ok("the daily flagged-numbers digest says it in the same words", NO_CREDIT in line and "INSUFFICIENT" not in line, line)


# ───────────────────────── 2 · the warning ─────────────────────────
async def alert_part():
    from routes import whatsapp_credit as wc, whatsapp_delivery as wd, whatsapp_service as ws
    import helpers.notifications as hn
    import routes.email_service as es
    bells, mails, jobs = [], [], []

    async def bell(ids, title, message, notification_type, reference_type=None, reference_id=None):
        bells.append({"ids": list(ids), "title": title, "message": message, "type": notification_type, "ref": (reference_type, reference_id)})
        return len(ids)

    async def mail(to, subject, html, cc=None, inline_images=None):
        mails.append({"to": list(to), "subject": subject, "html": html})
        return {"success": True}

    async def people_with_mail():
        return [{"employee_id": "9001", "name": "QA-ADMIN (TEST)", "role": "superadmin", "mobile": None, "email": "qa-admin@example.test"},
                {"employee_id": "9012", "name": "QA-DIRECTOR (TEST)", "role": "director", "mobile": None, "email": None}]

    async def run_jobs():
        while jobs:
            await jobs.pop(0)

    keep = (hn.create_bulk_notifications, es.send_email, wc._kick, wc.STATE, wd.SEND_LOG, wc.recipients, ws._send_whatsapp_text, wc._live)
    hn.create_bulk_notifications, es.send_email, wc._kick, wc.STATE, wd.SEND_LOG = bell, mail, jobs.append, QSTATE, QLOG
    state = lambda: db[QSTATE].find_one({"_id": "main"}) or {}   # noqa: E731
    no, yes = {"success": False, "error": ERR, "provider": "nexus", "http_status": 409}, {"success": True, "message_id": "m1", "provider": "nexus"}
    try:
        live_now = await wc.recipients()
        wc._live = lambda: True
        real = await wc.recipients()
        wc._live = keep[7]
        ids = {p["employee_id"] for p in real}
        ok("who is warned on the live app: Super Admin, 007, the IT team (019, 113) and the Finance head (107) — no test account; a preview copy only reaches QA test accounts",
           {"007", "019", "113", "107", "superadmin"} <= ids and not ids & set(QA) and {p["employee_id"] for p in live_now} == {"9001"}, (sorted(ids), [p["employee_id"] for p in live_now]))

        db[QSTATE].replace_one({"_id": "main"}, {"_id": "main", "empty": False, "qa": "t633"}, upsert=True)
        wc._cache.update({"empty": None, "at": None})
        wc.recipients = people_with_mail
        await wc.note({"success": False, "suppressed": True, "reason": "safety_mode_preview"})
        await wc.note(yes)
        await wc.note({"success": False, "error": "MSISDN__LENGTH_NOT_MATCHED"})
        ok("a message that went, a wrong number and a preview-suppressed send change nothing and warn nobody", not jobs and not state().get("empty") and not bells)

        await wc.note(no)
        n_jobs = len(jobs)
        await run_jobs()
        s = state()
        b, m = (bells or [{}])[0], (mails or [{}])[0]
        ok("the first refused message → ONE warning at once: app bell to each person and one e-mail to those with an address",
           n_jobs == 1 and len(bells) == 1 and len(mails) == 1 and b["ids"] == ["9001", "9012"] and m["to"] == ["qa-admin@example.test"], (n_jobs, bells, [x["to"] for x in mails]))
        ok("the warning reads 'WhatsApp credit has run out, please top up' (bell title, e-mail heading and subject), says since when and that sign-in codes still come by e-mail; the bell opens the delivery board",
           b.get("title") == NO_CREDIT and b.get("type") == "wa_credit_empty" and b.get("ref", (0,))[0] == "wa_delivery" and "(UAE)" in b.get("message", "") and "sign-in codes still arrive by e-mail" in b["message"]
           and "please top up" in m.get("subject", "") and NO_CREDIT in m.get("html", "") and "This warning went to: Qa-Admin (Test), Qa-Director (Test)." in m["html"]
           and "INSUFFICIENT" not in b["message"] + m["html"], (b, m.get("subject")))
        ok("the state remembers it: empty since that moment, 1 refused, who was warned and how (bell sent · e-mail sent / no email)",
           s.get("empty") is True and s.get("refused") == 1 and s.get("since") and s.get("alerted_at")
           and [(a["employee_id"], a["bell"], a["email"]) for a in s.get("alerted") or []] == [("9001", "sent", "sent"), ("9012", "sent", "no email")], s)

        for _ in range(4):
            await wc.note(no)
        await wc.note({"success": True, "provider": "engati", "nexus_error": ERR})   # Engati carried it — Nexus is still dry
        await run_jobs()
        ok("more refused messages (also one the fallback provider carried) → no second warning; they are counted (6 so far)", len(bells) == 1 and len(mails) == 1 and state().get("refused") == 6, state())

        await wc.note(yes)
        await wc.note(yes)
        await wc.note(no)            # a free reply inside 24 h can still go through while the credit is empty
        await wc.note(yes)
        await wc.note(yes)
        await run_jobs()
        ok("two accepted messages, a refusal, two accepted again → still 'empty' and nobody is told anything (3 in a row are needed)", state().get("empty") is True and len(bells) == 1 and state().get("refused") == 7, state())
        await wc.note(yes)
        await run_jobs()
        s, b2 = state(), bells[-1]
        ok("the third accepted message in a row → 'WhatsApp is working again' (bell + e-mail), with how many were refused and where to send them again",
           s.get("empty") is False and s.get("restored_at") and len(bells) == 2 and len(mails) == 2 and b2["title"] == "WhatsApp is working again" and b2["type"] == "wa_credit_back"
           and "7 messages were refused" in b2["message"] and "Refused while the credit was empty" in b2["message"] and mails[-1]["subject"] == "[Nishka One] WhatsApp is working again", (s, b2))
        await wc.note(yes)
        await run_jobs()
        ok("accepted messages afterwards tell nobody again", len(bells) == 2)
        await wc.note(no)
        await run_jobs()
        s = state()
        ok("the credit runs out a second time → warned again, the count starts at 1", len(bells) == 3 and bells[-1]["title"] == NO_CREDIT and s.get("empty") is True and s.get("refused") == 1 and not s.get("restored_at"), s)

        # the real chokepoint: the provider's answer is faked, everything else is the real path
        db[QSTATE].replace_one({"_id": "main"}, {"_id": "main", "empty": False, "qa": "t633"}, upsert=True)
        wc._cache.update({"empty": None, "at": None})
        before = len(bells)

        async def refuse(phone, text, config=None):
            return dict(no)
        ws._send_whatsapp_text = refuse
        text = "🎫 New ticket assigned to you · " + TA + " · HAMDAN · QA633 printer not printing · MEDIUM | " + "the counter printer stops after every third label and shows a paper jam although the roll is new " * 3
        res = await ws.send_whatsapp_text(PHONE["9013"], text, context={"module": "routes.ticket_escalation", "kind": "ticket_assigned", "employee_id": "9013", "ticket_id": TA})
        code = await ws.send_whatsapp_text(PHONE["9013"], "Your Nishka One code is 123456", context={"module": "routes.signin_security", "kind": "signin_code", "employee_id": "9013"})
        await run_jobs()
        logged = db[QLOG].find_one({"phone": PHONE["9013"], "source": "routes.ticket_escalation", "sent_at": {"$gte": NOW.isoformat()}}, sort=[("sent_at", -1)]) or {}
        secret = db[QLOG].find_one({"phone": PHONE["9013"], "source": "routes.signin_security", "sent_at": {"$gte": NOW.isoformat()}}, sort=[("sent_at", -1)]) or {}
        ok("through the real send path: a refused alert warns the admins and its WHOLE text is kept in the log (the list still shows the first 220 characters)",
           res.get("success") is False and len(bells) == before + 1 and state().get("empty") is True and logged.get("no_credit") is True and logged.get("full_text") == text and len(logged.get("message") or "") == 220
           and len(text) > 300, (res, logged.get("no_credit"), len(logged.get("full_text") or "")))
        ok("a refused sign-in code is counted but its text is never kept", code.get("success") is False and secret.get("no_credit") is True and "full_text" not in secret and "123456" not in str(secret), secret)
        db[QLOG].update_many({"phone": PHONE["9013"], "sent_at": {"$gte": NOW.isoformat()}, "resent_at": None}, {"$set": {"resent_at": "qa-reset"}})
    finally:
        hn.create_bulk_notifications, es.send_email, wc._kick, wc.STATE, wd.SEND_LOG, wc.recipients, ws._send_whatsapp_text, wc._live = keep
        wc._cache.update({"empty": None, "at": None})
        db[QSTATE].replace_one({"_id": "main"}, {"_id": "main", "empty": False, "qa": "t633"}, upsert=True)


# ───────────────────────── 3 · requests waiting at the Budget Controller ─────────────────────────
async def release_part():
    from routes import procurement as P, procurement_alerts as PA, procurement_budget as BG
    told = []

    async def notify(pr, stage, actor, settings, reason="submitted"):
        told.append((pr["pr_id"], stage, (actor or {}).get("name"), reason))
        return []
    keep, PA.notify_stage = PA.notify_stage, notify
    s = {**await P.get_settings(), "budget_free_upto": 50000.0}
    doc = lambda i: db.proc_requisitions.find_one({"pr_id": i}) or {}   # noqa: E731
    ours = [RA, RB, RC, RD, RE, RF]
    audits0 = db.proc_audit.count_documents({"action": "pr_budget_released"})
    try:
        dry = await BG.release_budget_waits(only=ours, dry_run=True, settings=s)
        ok("a look first (dry run): three requests would move on, one stays, nothing is changed and nobody is told",
           sorted(m["pr_id"] for m in dry["moved"]) == [RA, RE, RF] and [k["pr_id"] for k in dry["kept"]] == [RC] and all(doc(i)["status"] == "pending_budget" for i in (RA, RC, RE, RF)) and not told, dry)
        res = await BG.release_budget_waits(only=ours, settings=s)
        a, e, f = doc(RA), doc(RE), doc(RF)
        ok("AED 4,950.22 waiting at the Budget Controller → moves on to Operations by itself; the step is listed as skipped with the reason, and the Operations approver is told",
           a["status"] == "pending_operations" and a["stages"] == ["pending_category_head", "pending_operations"] and "pending_budget" in a["skipped_stages"]
           and a["history"][-1]["action"] == "stage_skipped" and a["history"][-1]["note"] == "Budget Controller step skipped — requests up to AED 50,000 do not need it"
           and a["history"][-1]["by"]["name"] == "Nishka One" and (RA, "pending_operations", "Nishka One", "forwarded") in told, (a["status"], a["stages"], a["history"][-1], told))
        ok("exactly AED 50,000.00 moves on too (to Finance); an old request without a saved chain moves on to Operations",
           f["status"] == "pending_finance" and f["stages"] == ["pending_finance"] and e["status"] == "pending_operations" and (RF, "pending_finance", "Nishka One", "forwarded") in told
           and (RE, "pending_operations", "Nishka One", "forwarded") in told, (f["status"], e["status"], e.get("stages")))
        ok("AED 60,000 stays with the Budget Controller; a request whose LAST approval is the Budget Controller stays (nothing may approve itself); one still at the Category Head is not touched",
           doc(RB)["status"] == "pending_budget" and doc(RC)["status"] == "pending_budget" and "pending_budget" in doc(RC)["stages"] and doc(RD)["status"] == "pending_category_head"
           and "pending_budget" in doc(RD)["stages"] and [k["pr_id"] for k in res["kept"]] == [RC] and len(told) == 3, (doc(RB)["status"], doc(RC)["status"], doc(RD)["status"], res["kept"], told))
        ok("each move is in the activity log ('pr_budget_released', by Nishka One)", db.proc_audit.count_documents({"action": "pr_budget_released"}) == audits0 + 3
           and db.proc_audit.find_one({"action": "pr_budget_released", "entity_id": RA}, sort=[("at", -1)])["by"]["name"] == "Nishka One")
        again = await BG.release_budget_waits(only=ours, settings=s)
        ok("running it again moves nothing and tells nobody twice", not again["moved"] and len(told) == 3, again)
        off = await BG.release_budget_waits(only=[RB], settings={**s, "budget_free_upto": 0})
        ok("with no limit set in Settings nothing is released", not off["moved"] and not off["kept"] and doc(RB)["status"] == "pending_budget", off)
        real = await BG.release_budget_waits(dry_run=True)
        ok("the preview copy has no real request waiting there under the limit (the look over everything names QA requests only)", all(str(m["pr_id"]).startswith("qa") for m in real["moved"] + real["kept"]), real)
    finally:
        PA.notify_stage = keep


# ───────────────────────── 4 · sending again ─────────────────────────
async def resend_part():
    from routes import procurement_alerts as PA, ticket_escalation as TE, whatsapp_credit as wc, whatsapp_delivery as wd, whatsapp_service as ws
    keep = (wd.SEND_LOG, ws.send_whatsapp_text)
    wd.SEND_LOG = QLOG
    log = lambda i: db[QLOG].find_one({"log_id": i}) or {}   # noqa: E731
    try:
        ids = fresh_rows()
        rows = await wc.refused(7)
        got = {r["log_id"].split("-")[-1]: r["group"] for r in rows}
        ok("what counts as refused: 16 approval / roster / ticket messages of the last 7 days — never a sign-in code, a sales report, a wrong number, a preview-suppressed send, one sent again already or one older than the period",
           len(rows) == 16 and not set(got) & {"s1", "o1", "x1", "old", "z1", "y1"}, got)
        ok("the three kinds: purchase requests + every approval ask (7) · duty roster (4) · helpdesk tickets (5)",
           sorted(k for k, g in got.items() if g == "approval") == ["a1", "a2", "a3", "a4", "a5", "t3", "t4"] and sorted(k for k, g in got.items() if g == "roster") == ["r1", "r2", "r3", "r4"]
           and sorted(k for k, g in got.items() if g == "ticket") == ["d1", "d2", "t1", "t2", "t5"] and len(await wc.refused(14)) == 17, got)
        everything, waiting = wc.plan(rows, "all"), await wc.candidates("waiting", 7, rows)
        w = {c["log_id"].split("-")[-1]: [x.split("-")[-1] for x in c["covers"]] for c in waiting}
        ok("'everything': 15 messages — the same text refused twice to the same number goes once",
           len(everything) == 15 and next(c for c in everything if c["log_id"] == ids["d2"])["covers"] == [ids["d1"], ids["d2"]], len(everything))
        ok("'still waiting': 4 messages — the latest one per person and item: the purchase request still waiting for 9012 · next week's roster · the open ticket · the ticket still waiting for 9011's approval",
           w == {"a2": ["a1", "a2"], "r1": ["r1"], "d2": ["t1", "d1", "d2"], "t3": ["t3"]}, w)
        ok("not waiting any more: an approved request · a note to the requester · last week's roster · a punch-in reminder · a digest / daily plan · a closed ticket · an ask to someone who is not the approver",
           not set(w) & {"a3", "a4", "a5", "r2", "r3", "r4", "t2", "t4", "t5"})
        a1, a2, t1 = (next(c for c in everything if c["log_id"] == ids[k]) for k in ("a1", "a2", "t1"))
        cut = wc.text_of(a2)
        ok("as it was written: a message refused from now on goes out whole; one refused earlier (only its first 220 characters were kept) goes out up to the last whole word with a link to the request",
           wc.text_of(a1) == a1["full_text"] and len(a1["full_text"]) > 220 and cut.endswith("… | Open Nishka One for the rest: " + PA.pr_link(W))
           and "QA-STAFF (TEST) asked again this morning" in cut and "https://example.test" not in cut and wc.text_of(t1) == t1["message"], cut)
        half = wc.text_of({"group": "ticket", "ticket_id": TA, "message": ("QA633 " + "word " * 37 + "| Approve or reject: https://example.test/l/abcdefgh12345")[:220]})
        ok("a text cut in the middle of its link loses the half link and its label ('| Approve or reject: https://') and ends with the link to the ticket",
           half == "QA633 " + ("word " * 37).strip() + "… | Open Nishka One for the rest: " + TE.ticket_link(TA), half)

        # the credit is still empty → stops at once, nothing is marked
        no = {"success": False, "error": ERR, "provider": "nexus"}
        ws.send_whatsapp_text = s1 = Sender(wd, [no])
        r1 = await wc.resend_batch("waiting", 7, 25, "9001")
        ok("credit still empty: the first message is refused again → it stops at once, nothing is marked and the same four are offered again (the new refusal is not a fifth)",
           r1["stopped"] == "no_credit" and r1["sent"] == 0 and r1["left"] == 4 and len(s1.sent) == 1 and len(await wc.candidates("waiting", 7)) == 4 and len(await wc.refused(7)) == 16
           and not log(s1.sent[0]["ctx"]["resend_of"]).get("resent_at"), (r1, len(await wc.refused(7))))
        ws.send_whatsapp_text = s2 = Sender(wd, [{"success": True}, no])
        r2 = await wc.resend_batch("waiting", 7, 25, "9001")
        first = s2.sent[0]["ctx"]["resend_of"]
        ok("credit runs out half-way: what went stays marked ('sent again later' in the Message Log), the refused one is offered again",
           r2["stopped"] == "no_credit" and r2["sent"] == 1 and r2["left"] == 3 and log(first).get("resent_by") == "9001" and log(first).get("recovered") is True and len(await wc.candidates("waiting", 7)) == 3, r2)
        ws.send_whatsapp_text = s3 = Sender(wd, [{"success": False, "suppressed": True, "reason": "safety_mode_preview"}])
        r3 = await wc.resend_batch("waiting", 7, 25, "9001")
        ok("a server that never sends (preview): stops with 'preview', marks nothing", r3["stopped"] == "preview" and r3["sent"] == 0 and r3["left"] == 3 and len(s3.sent) == 1 and len(await wc.candidates("waiting", 7)) == 3, r3)

        # a clean outage again → the two buttons
        ids = fresh_rows()
        ws.send_whatsapp_text = s4 = Sender(wd)
        r4 = await wc.resend_batch("waiting", 7, 25, "9001")
        sent = {x["ctx"]["resend_of"].split("-")[-1]: x for x in s4.sent}
        ok("'Resend what is still waiting': 4 messages go, each to the number and with the text it was written for, logged under its own kind as a resend",
           r4 == {"mode": "waiting", "sent": 4, "held": 0, "muted": 0, "failed": 0, "stopped": None, "left": 0} and sorted(sent) == ["a2", "d2", "r1", "t3"]
           and sent["a2"]["phone"] == PHONE["9012"] and sent["a2"]["ctx"]["pr_id"] == W and sent["a2"]["ctx"]["module"] == "routes.procurement_alerts" and sent["a2"]["ctx"]["kind"] == "aging_approver"
           and sent["d2"]["ctx"]["ticket_id"] == TA and sent["r1"]["text"].startswith("Duty roster changed · HAMDAN") and sent["t3"]["phone"] == PHONE["9011"]
           and db[QLOG].count_documents({"resend_of": {"$in": [ids[k] for k in sent]}, "success": True}) == 4, (r4, sorted(sent)))
        ok("every refused row a message stood for is marked (who, when, which button) and reads 'sent again later'; the others are untouched",
           all(log(ids[k]).get("resent_by") == "9001" and log(ids[k]).get("resend_mode") == "waiting" and log(ids[k]).get("recovered") is True for k in ("a1", "a2", "r1", "t1", "d1", "d2", "t3"))
           and not any(log(ids[k]).get("resent_at") for k in ("a3", "a4", "a5", "r2", "r3", "r4", "t2", "t4", "t5")))
        r5 = await wc.resend_batch("waiting", 7, 25, "9001")
        ok("pressing it again sends nothing twice", r5["sent"] == 0 and r5["left"] == 0 and len(s4.sent) == 4, r5)

        left = await wc.candidates("all", 7)
        plan = [{"success": True}, {"success": True, "held": True, "message": "held"}, {"success": False, "suppressed": True, "reason": "muted_by_preference"}, {"success": False, "error": "MSISDN__LENGTH_NOT_MATCHED"}]
        ws.send_whatsapp_text = s5 = Sender(wd, plan)
        r6 = await wc.resend_batch("all", 7, 4, "9001")
        ok("'Resend everything refused' afterwards: the 9 that are left (nothing that already went), 4 per call here — 1 sent · 1 held for Tuesday (store head on a Monday) · 1 not sent because the person "
           "switched the alerts off · 1 wrong number; 5 to go", len(left) == 9 and r6 == {"mode": "all", "sent": 1, "held": 1, "muted": 1, "failed": 1, "stopped": None, "left": 5}, (len(left), r6))
        bad = s5.sent[3]["ctx"]["resend_of"]
        ok("the wrong number is kept on the row and not offered again", log(bad).get("resend_error") == "MSISDN__LENGTH_NOT_MATCHED" and log(bad).get("resent_at") and not log(bad).get("recovered"), log(bad))
        r7 = await wc.resend_batch("all", 7, 25, "9001")
        ok("the next call sends the other 5; then nothing is left in either list", r7["sent"] == 5 and r7["left"] == 0 and not await wc.candidates("all", 7) and not await wc.refused(7) and len(s5.sent) == 9, r7)
        texts = [x["text"] for x in s4.sent + s5.sent]
        ok("13 messages went in all, none twice, none a sign-in code / sales report / wrong-number row", len(texts) == 13 and len(set((x["phone"], x["text"]) for x in s4.sent + s5.sent)) == 13
           and not any("login code" in t or "Daily sales" in t or "wrong number case" in t for t in texts))
    finally:
        wd.SEND_LOG, ws.send_whatsapp_text = keep
        db[QLOG].update_many({"resent_at": None}, {"$set": {"resent_at": "qa-reset"}})


# ───────────────────────── 5 · over HTTP ─────────────────────────
def http_rows():
    wk_past = f"Duty roster changed · AL QUOZ Mon {ddmm(TODAY - timedelta(days=9))}–Sun {ddmm(TODAY - timedelta(days=3))} — Mon: OFF | Tue: 10:00-19:00"
    for r in (row(H1, "routes.ticket_escalation", "ticket_assigned", "9013", f"🎫 QA633 · {TA} · HAMDAN · QA633 printer not printing · MEDIUM", 0.5, ticket_id=TA, label="Ticket Escalation"),
              row(H2, "routes.duty_roster", "duty_roster", "9013", wk_past, 0.6, label="Duty Roster"),
              row(H3, "routes.signin_security", "signin_code", "9013", "(login code — not stored)", 0.4, label="Signin Security")):
        db.whatsapp_send_log.replace_one({"log_id": r["log_id"]}, {**r, "no_credit": True}, upsert=True)
    db.wa_credit_state.replace_one({"_id": "main"}, {"_id": "main", "empty": True, "since": (NOW - timedelta(hours=2)).isoformat(), "last_refused_at": (NOW - timedelta(minutes=24)).isoformat(),
                                                    "refused": 12, "ok_streak": 0, "alerted_at": (NOW - timedelta(hours=2)).isoformat(),
                                                    "alerted": [{"employee_id": "9001", "name": "QA-ADMIN (TEST)", "bell": "sent", "email": "no email"}], "qa": "t633"}, upsert=True)


def http_part(Ad, Mg):
    http_rows()
    r = get("/message-log/person/9013?days=1&channel=whatsapp", Ad)
    items = [i for i in (r.json().get("items") or []) if i["type"] in ("Ticket Escalation", "Duty Roster", "Sign-in code") and i["failed"]] if r.status_code == 200 else []
    ok("Message Log (QA-STAFF 9013): the three refused messages read 'WhatsApp credit has run out, please top up' — the provider's code is nowhere in the answer",
       r.status_code == 200 and len(items) == 3 and all(i["reason"] == NO_CREDIT and i["status"].startswith("Failed") for i in items) and "INSUFFICIENT" not in r.text, (r.status_code, [(i["type"], i["reason"]) for i in items]))
    r = get("/whatsapp/delivery/board?days=7&q=QA-STAFF&limit=1000", Ad)
    rows = {x["log_id"]: x for x in (r.json().get("rows") or [])} if r.status_code == 200 else {}
    ok("delivery board: the same words on the message and on the flagged number; the kept full text is not sent to the screen",
       rows.get(H1, {}).get("reason") == NO_CREDIT and rows.get(H2, {}).get("reason") == NO_CREDIT and "full_text" not in rows.get(H1, {"full_text": 1})
       and any(f.get("reason") == NO_CREDIT for f in r.json().get("flagged") or []), (r.status_code, rows.get(H1)))

    r = get("/whatsapp/credit/status?days=7", Ad)
    d = r.json() if r.status_code == 200 else {}
    shown = {x["log_id"]: x for x in d.get("rows") or []}
    ok("credit status (Super Admin): empty since two hours, 12 refused, who was warned; the warning list of this preview copy is the QA admin only",
       r.status_code == 200 and d.get("empty") is True and d.get("text") == NO_CREDIT and d.get("refused_since") == 12 and d.get("since") and [a["employee_id"] for a in d.get("alerted") or []] == ["9001"]
       and [p["employee_id"] for p in d.get("warn_list") or []] == ["9001"] and d.get("safety_mode") is True, (r.status_code, {k: d.get(k) for k in ("empty", "refused_since", "warn_list")}))
    ok("what was refused: 2 messages to 1 person (the sign-in code is not among them) — 1 helpdesk ticket still waiting, 1 roster of a week that is over",
       d.get("refused", {}).get("messages") == 2 and d["refused"]["people"] == 1 and d.get("all") == 2 and d.get("waiting") == 1 and set(shown) == {H1, H2} and shown[H1]["waiting"] is True
       and shown[H2]["waiting"] is False and shown[H1]["name"].startswith("QA-STAFF") and {g["key"]: (g["count"], g["waiting"]) for g in d.get("groups") or []} == {"approval": (0, 0), "roster": (1, 0), "ticket": (1, 1)},
       (d.get("refused"), d.get("all"), d.get("waiting"), d.get("groups"), list(shown)))
    codes = [get("/whatsapp/credit/status", Mg).status_code, post("/whatsapp/credit/resend", Mg, {"mode": "all"}).status_code, requests.get(API + "/whatsapp/credit/status", timeout=60).status_code,
             requests.post(API + "/whatsapp/credit/resend", json={"mode": "all"}, timeout=60).status_code, post("/whatsapp/credit/resend", Ad, {"mode": "some"}).status_code]
    ok("only 007 and Super Admin: a manager gets 403 on the status and on the resend, nobody signed in 401; an unknown choice is refused (400)", codes == [403, 403, 401, 401, 400], codes)
    r = post("/whatsapp/credit/resend", Ad, {"mode": "waiting", "days": 7})
    d2 = r.json() if r.status_code == 200 else {}
    after = db.whatsapp_send_log.find_one({"log_id": H1}) or {}
    ok("resend on the preview: it answers 'preview' (nothing is sent to staff from a test copy), sends 0 and marks nothing — the message is still offered",
       r.status_code == 200 and d2.get("stopped") == "preview" and d2.get("sent") == 0 and d2.get("left") == 1 and not after.get("resent_at")
       and get("/whatsapp/credit/status?days=7", Ad).json().get("waiting") == 1, (r.status_code, d2, after.get("resent_at")))


# ───────────────────────── 6 · the screens ─────────────────────────
async def screens(b, errs):
    el = lambda pg, i: pg.locator(T(i))   # noqa: E731
    ctx, pg = await t8.app_open(b, "9001", errs)
    await pg.goto(BASE + "/whatsapp-delivery", wait_until="domcontentloaded")
    await el(pg, "wa-credit-card").first.wait_for(timeout=120000)
    banner, detail, warned = [await el(pg, i).first.inner_text() for i in ("wa-credit-empty-title", "wa-credit-empty-detail", "wa-credit-warned")]
    ok("phone app · WhatsApp Delivery: a red banner 'WhatsApp credit has run out, please top up' — since when, how many refused, who was warned by e-mail and app bell",
       banner == NO_CREDIT and "12 messages so far" in detail and "Sign-in codes still arrive by e-mail" in detail and warned.startswith("Warned by e-mail and app bell: QA-ADMIN"), (banner, detail, warned))
    title, rng = await el(pg, "wa-credit-refused-title").first.inner_text(), await el(pg, "wa-credit-refused-range").first.inner_text()
    groups = [await el(pg, f"wa-credit-group-{k}").first.inner_text() for k in ("approval", "roster", "ticket")]
    b1, b2 = await el(pg, "wa-credit-resend-waiting").first.inner_text(), await el(pg, "wa-credit-resend-all").first.inner_text()
    ok("the card 'Refused while the credit was empty · 2': 2 messages to 1 person, the three kinds with their counts, and the two buttons with their numbers (still waiting 1 · everything 2)",
       title.endswith("· 2") and "2 messages to 1 person" in rng and "sign-in codes are never sent again" in rng and groups[0].startswith("0") and groups[1].startswith("1") and "0 still waiting" in groups[1]
       and groups[2].startswith("1") and "1 still waiting" in groups[2] and b1.endswith("· 1") and b2.endswith("· 2"), (title, rng, groups, b1, b2))
    await el(pg, "wa-credit-list-toggle").first.click()
    await el(pg, f"wa-credit-row-{H1}").first.wait_for(timeout=30000)
    r1, r2 = await el(pg, f"wa-credit-row-{H1}").first.inner_text(), await el(pg, f"wa-credit-row-{H2}").first.inner_text()
    ok("'Show the messages' lists them with who, when, the text and whether each is still waiting", "QA-STAFF" in r1 and "still waiting" in r1 and TA in r1 and "not waiting any more" in r2 and "Duty roster changed" in r2, (r1, r2))
    await pg.screenshot(path=SS + "credit_card.jpg", quality=40, type="jpeg")
    await el(pg, "wa-credit-resend-waiting").first.click()
    q = await el(pg, "wa-credit-confirm-text").first.inner_text()
    await el(pg, "wa-credit-confirm-cancel").first.click()
    gone = await el(pg, "wa-credit-confirm").count() == 0
    await el(pg, "wa-credit-resend-all").first.click()
    q2 = await el(pg, "wa-credit-confirm-text").first.inner_text()
    await el(pg, "wa-credit-confirm-cancel").first.click()
    await el(pg, "wa-credit-resend-waiting").first.click()
    await el(pg, "wa-credit-confirm-send").first.click()
    await el(pg, "wa-credit-result").first.wait_for(timeout=120000)
    res = await el(pg, "wa-credit-result").first.inner_text()
    ok("each button asks first ('Send 1 message again — only … still waiting' / 'Send all 2 refused messages again, each as it was written'); Cancel sends nothing; "
       "'Send now' on the preview answers that nothing is sent from a test copy", q.startswith("Send 1 message again — only for requests, tickets and rosters that are still waiting")
       and gone and q2.startswith("Send all 2 refused messages again, each as it was written") and res.startswith("Preview copy: nothing is sent to staff from here"), (q, gone, q2, res))
    await el(pg, f"wa-row-{H1}").first.wait_for(timeout=60000)
    line = await el(pg, f"wa-row-{H1}").first.inner_text()
    ok("the message list below says 'WhatsApp credit has run out, please top up' on the refused message — ERROR_INSUFFICIENT_BALANCE is nowhere on the screen",
       NO_CREDIT in line and "INSUFFICIENT" not in await pg.locator("body").inner_text(), line)

    await pg.goto(BASE + "/message-log", wait_until="domcontentloaded")
    await el(pg, "message-log-search").first.wait_for(timeout=120000)
    await el(pg, "message-log-search").first.fill("9013")
    await el(pg, "message-log-result-9013").first.click()
    await pg.locator("[data-testid^='message-log-reason-']").first.wait_for(timeout=120000)
    reasons = await pg.locator("[data-testid^='message-log-reason-']").all_inner_texts()
    body = await pg.locator("body").inner_text()
    await pg.screenshot(path=SS + "message_log.jpg", quality=40, type="jpeg")
    ok("phone app · Message Log of QA-STAFF: the failed WhatsApp messages give the reason 'WhatsApp credit has run out, please top up'", reasons.count(NO_CREDIT) >= 3 and "INSUFFICIENT" not in body, reasons[:5])
    await ctx.close()

    ctx, pg = await t8.app_open(b, "9011", errs)
    await pg.goto(BASE + "/whatsapp-delivery", wait_until="domcontentloaded")
    await el(pg, "wa-error").first.wait_for(timeout=120000)
    ok("a manager who opens the address sees 'only for 007 and Super Admin' — no credit card, no resend button", await el(pg, "wa-credit-card").count() == 0 and await el(pg, "wa-credit-resend-all").count() == 0)
    await ctx.close()

    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_timeout(2500)
    await u.go(pg, "message-log", T("ml-search"))
    await pg.fill("#ml-search", "9013")
    await pg.locator(T("ml-result-9013")).first.click()
    await pg.locator("[data-testid^='ml-reason-']").first.wait_for(timeout=120000)
    reasons = await pg.locator("[data-testid^='ml-reason-']").all_inner_texts()
    ok("portal · Message Log: the same words there", reasons.count(NO_CREDIT) >= 3 and "INSUFFICIENT" not in await pg.locator(T("ml-body")).inner_text(), reasons[:5])
    await ctx.close()


async def main():
    errs = []
    prs0 = db.proc_requisitions.count_documents({"pr_id": {"$nin": PRS}})
    budget0 = db.proc_requisitions.count_documents({"pr_id": {"$nin": PRS}, "status": "pending_budget"})
    log0 = db.whatsapp_send_log.count_documents({"qa": {"$ne": "t633"}, "resend_of": None})
    p0 = db.proc_settings.find_one({"key": "main"}) or {}
    try:
        words_part()
        seed()
        await alert_part()
        await release_part()
        await resend_part()
        Ad, Mg = login("9001"), login("9011")
        http_part(Ad, Mg)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await screens(b, errs)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e)[:300])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc)
        old = "2026-01-01T00:00:00+00:00"
        db.proc_requisitions.update_many({"pr_id": {"$in": PRS}}, {"$set": {"status": "cancelled", "updated_at": now.isoformat()}})
        db.tickets.update_many({"ticket_id": {"$in": [TA, TB, TC]}}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now, "pending_approval_by": None}})
        db.whatsapp_send_log.update_many({"$or": [{"log_id": {"$in": [H1, H2, H3]}}, {"resend_of": {"$in": [H1, H2, H3]}}]}, {"$set": {"sent_at": old, "resent_at": "qa", "qa": "t633"}})
        db.wa_credit_state.replace_one({"_id": "main"}, {"_id": "main", "empty": False, "qa": "t633"}, upsert=True)
        told = db.notifications.count_documents({"created_at": {"$gte": START}, "$or": [{"notification_type": {"$in": ["wa_credit_empty", "wa_credit_back"]}}, {"reference_id": {"$in": PRS}, "recipient_employee_id": {"$nin": QA}}]})
        ok("clean-up: the QA requests are cancelled and the QA tickets closed, the QA rows are out of every list, the credit state reads 'not empty'; no real request, setting, message or person was touched "
           "(no bell was written at all — the warning was faked)",
           db.proc_requisitions.count_documents({"pr_id": {"$in": PRS}, "status": "cancelled"}) == len(PRS) and db.proc_requisitions.count_documents({"pr_id": {"$nin": PRS}}) == prs0
           and db.proc_requisitions.count_documents({"pr_id": {"$nin": PRS}, "status": "pending_budget"}) == budget0 and db.whatsapp_send_log.count_documents({"qa": {"$ne": "t633"}, "resend_of": None}) == log0
           and db.whatsapp_send_log.count_documents({"sent_at": {"$gte": START.isoformat()}, "error": ERR}) == 0 and (db.proc_settings.find_one({"key": "main"}) or {}) == p0
           and not (db.wa_credit_state.find_one({"_id": "main"}) or {}).get("empty") and told == 0 and db[QLOG].count_documents({"resent_at": None}) == 0, told)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
