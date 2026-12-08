"""pt.625 — ticket approvals: every approver gets the approval e-mail · the ticket shows what its approver was sent (WhatsApp /
e-mail / app bell, when, did it go) · an app note to the requester when the approver could not be reached · once after deploy:
the setting is switched to 'every approver' and the tickets waiting now get one fresh e-mail.
QA only: tickets TKT-QA625-A / -B / -C raised by 9013 (QA-STAFF), waiting for 9011 (QA-MANAGER); 9001 Super Admin.
NOTHING IS DELETED and no real ticket, ask or person is written to: the sending code runs in-process on in-memory collections
with every send faked; the one-time job runs on made-up tickets in memory; over HTTP only the QA tickets are used (their asks
are put back to 'never asked' at the start and closed at the end).
Run:  nohup python3 /app/tests/t625_approver_told.py > /tmp/t625.log 2>&1 &   (~3 min; alone)."""
import asyncio
import copy
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright
from pymongo.errors import DuplicateKeyError

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/625_", u.ok
API = BASE + "/api"
START = datetime.now(timezone.utc).replace(tzinfo=None)   # notifications keep a plain UTC date
A, B, C = "TKT-QA625-A", "TKT-QA625-B", "TKT-QA625-C"
QA = ["9001", "9011", "9012", "9013"]
UAE = timedelta(hours=4)
NO_WA, NO_MAIL = "No mobile number on their profile", "No e-mail address on their profile"


def key(tid, eid="9011"):
    return f"ticket:{tid}::{eid}"


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": u.PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def ticket_doc(tid, title, status="pending_approval", **kw):
    now = datetime.now(timezone.utc)
    return {"ticket_id": tid, "ticket_number": tid, "title": title, "description": "QA625 — approver alerts test", "category": "general", "type_code": "GEN001", "type_name": "General query",
            "priority": "medium", "status": status, "routed_to_department": "General Support", "department": "General Support", "store_id": "HAMDAN", "store_name": "HAMDAN",
            "device_id": None, "device_name": None, "created_by": "9013", "created_by_name": "QA-STAFF (TEST)",
            "pending_approval_by": "9011" if status == "pending_approval" else None, "pending_approval_by_name": "QA-MANAGER (TEST)" if status == "pending_approval" else None,
            "approved_by": None, "approved_by_name": None, "approved_at": None, "assigned_to": None, "assigned_to_name": None, "assigned_by": None, "assigned_at": None,
            "escalation_level": 0, "escalation_history": [], "sla_response_due": now + timedelta(hours=8), "sla_resolution_due": now + timedelta(hours=72), "sla_breached": False,
            "created_at": now - timedelta(days=4), "updated_at": now, "first_response_at": None, "resolved_at": None, "closed_at": None, "resolution_notes": None, "root_cause": None,
            "store_confirmed": False, "store_confirmed_at": None, "store_feedback": None, "store_rating": None, "attachments": [], "tags": [], "emergency": False, "emergency_due": None,
            "qa": "t625", **kw}


def seed():
    """The QA tickets back at their start (same ids every run — replaced, never removed); their asks back to 'never asked'."""
    now = datetime.now(timezone.utc)
    for d in (ticket_doc(A, "QA625 hostinger plan"), ticket_doc(B, "QA625 already with the department", status="open"), ticket_doc(C, "QA625 waiting four days")):
        db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)
    blank = {"kind": "ticket", "sub": "", "employee_id": "9011", "open": False, "qa": "t625"}
    db.approval_requests.replace_one({"key": key(A)}, {**blank, "key": key(A), "ref": A}, upsert=True)
    t0 = now - timedelta(days=4)
    log = [{"at": t0, "why": "first", "whatsapp": "sent", "email": None, "bell": "sent"},
           {"at": t0 + timedelta(days=1), "why": "resend", "whatsapp": "already sent once", "email": "sent", "bell": "sent"},
           {"at": t0 + timedelta(days=3), "why": "reminder", "n": 1, "email": "sent"},
           {"at": now - timedelta(hours=1), "why": "reminder", "n": 2, "email": "failed: SMTP auth: authentication failed"}]
    db.approval_requests.replace_one({"key": key(C)}, {**blank, "key": key(C), "ref": C, "open": True, "mail": True, "reminders": 2, "first_at": t0, "asked_at": t0 + timedelta(days=1),
                                                       "email_at": now - timedelta(hours=1), "wa_at": t0, "last": {"employee_id": "9011", "whatsapp": "already sent once", "email": "sent"}, "log": log}, upsert=True)


# ───────────────────────── in-memory stand-ins ─────────────────────────
def _vals(doc, path):
    cur = [doc]
    for part in path.split("."):
        nxt = []
        for c in cur:
            if isinstance(c, list):
                nxt += [x[part] for x in c if isinstance(x, dict) and part in x]
            elif isinstance(c, dict) and part in c:
                nxt.append(c[part])
        cur = nxt
    return [x for v in cur for x in (v if isinstance(v, list) else [v])]


def _match(doc, flt):
    for k, cond in (flt or {}).items():
        have = _vals(doc, k)
        if isinstance(cond, dict) and cond and all(str(o).startswith("$") for o in cond):
            for op, arg in cond.items():
                if ((op == "$ne" and arg in have) or (op == "$in" and not any(x in arg for x in have)) or (op == "$nin" and any(x in arg for x in have))
                        or (op == "$gte" and not any(x is not None and x >= arg for x in have))):
                    return False
        elif cond is None:
            if any(x is not None for x in have):
                return False
        elif cond not in have:
            return False
    return True


class Cur:
    def __init__(self, rows):
        self.rows = rows

    def sort(self, k, d=1):
        self.rows.sort(key=lambda r: r.get(k), reverse=d == -1)
        return self

    def limit(self, n):
        self.rows = self.rows[:n]
        return self

    async def to_list(self, n=None):
        return self.rows[:n] if n else self.rows

    def __aiter__(self):
        self._it = iter(self.rows)
        return self

    async def __anext__(self):
        try:
            return next(self._it)
        except StopIteration:
            raise StopAsyncIteration from None


class Done:
    def __init__(self, n):
        self.modified_count = self.matched_count = n


class MemCol:
    """One collection in memory — the operators the approval code uses."""
    def __init__(self, rows=()):
        self.rows = [copy.deepcopy(r) for r in rows]

    def find(self, flt=None, *_a, **_k):
        return Cur([copy.deepcopy(r) for r in self.rows if _match(r, flt)])

    async def find_one(self, flt=None, *_a, **_k):
        return next((copy.deepcopy(r) for r in self.rows if _match(r, flt)), None)

    async def count_documents(self, flt=None):
        return sum(1 for r in self.rows if _match(r, flt))

    async def create_index(self, *_a, **_k):
        return None

    async def insert_one(self, doc):
        if "_id" in doc and any(r.get("_id") == doc["_id"] for r in self.rows):
            raise DuplicateKeyError("duplicate _id")
        self.rows.append(copy.deepcopy(doc))

    def _apply(self, hit, upd):
        hit.update(copy.deepcopy(upd.get("$set") or {}))
        for k, v in (upd.get("$inc") or {}).items():
            hit[k] = (hit.get(k) or 0) + v
        for k, v in (upd.get("$push") or {}).items():
            many = isinstance(v, dict) and "$each" in v
            hit[k] = (hit.get(k) or []) + copy.deepcopy(v["$each"] if many else [v])
            if many and v.get("$slice", 0) < 0:
                hit[k] = hit[k][v["$slice"]:]

    async def update_one(self, flt, upd, upsert=False):
        hit = next((r for r in self.rows if _match(r, flt)), None)
        if hit is None:
            if not upsert:
                return Done(0)
            hit = {k: v for k, v in flt.items() if not isinstance(v, dict)}
            hit.update(copy.deepcopy(upd.get("$setOnInsert") or {}))
            self.rows.append(hit)
        self._apply(hit, upd)
        return Done(1)

    async def update_many(self, flt, upd):
        hits = [r for r in self.rows if _match(r, flt)]
        for h in hits:
            self._apply(h, upd)
        return Done(len(hits))


class MemDb:
    """The real database for what is only read; the named collections live in memory."""
    def __init__(self, real, mem):
        self._real, self._mem = real, mem

    def __getitem__(self, name):
        return self._mem[name] if name in self._mem else self._real[name]

    def __getattr__(self, name):
        return self[name]


# ───────────────────────── 1 · plain functions ─────────────────────────
def plain_part():
    from routes import ticket_approver_alerts as H
    got = {v: H.say(v) for v in (None, "sent", "already sent once", "no mobile", "no email", "suppressed", "failed: 503 Service Unavailable", "failed: SMTP auth: authentication failed")}
    ok("each result in plain words: sent · not sent · no mobile number · no e-mail address · held back · failed with the reason", got[None] == {"ok": None, "text": "Not sent"}
       and got["sent"] == {"ok": True, "text": "Sent"} and got["already sent once"] == {"ok": None, "text": "Not sent again — WhatsApp goes once per ticket"}
       and got["no mobile"] == {"ok": False, "text": NO_WA} and got["no email"] == {"ok": False, "text": NO_MAIL} and got["suppressed"] == {"ok": None, "text": "Held back — not sent"}
       and got["failed: 503 Service Unavailable"] == {"ok": False, "text": "Failed — WhatsApp service was down for a moment"}
       and got["failed: SMTP auth: authentication failed"] == {"ok": False, "text": "Failed — E-mail mailbox login failed — IT must check the mailbox password"}, got)
    ok("what counts as 'not reached': no mobile / no e-mail / a failed send — not 'already sent', 'held back' or a channel that was not used",
       H.problems({"whatsapp": "no mobile", "email": "no email"}) == [("WhatsApp", "no mobile number on their profile"), ("e-mail", "no e-mail address on their profile")]
       and H.problems({"whatsapp": "sent", "email": "failed: SMTP auth: authentication failed"}) == [("e-mail", "failed — E-mail mailbox login failed — IT must check the mailbox password")]
       and H.problems({"whatsapp": "already sent once", "email": "suppressed"}) == [] and H.problems({"whatsapp": None, "email": "sent"}) == [] and H.problems({}) == [])

    # the owner's own case, as the ask is kept on live today (from before this change): Javeed asked on 04/12/2026 09:31 UAE, WhatsApp only
    t0 = datetime(2026, 12, 4, 5, 31, 12)
    old = {"key": "ticket:TKT-2026-00056::007", "first_at": t0, "asked_at": t0, "wa_at": t0, "email_at": None, "mail": False, "open": True, "reminders": 0, "last": {"whatsapp": "sent", "email": None}}
    p = H._person("007", "JAVEED KERNDOLLY AZEEZ", old, [{"created_at": t0 + timedelta(seconds=1), "is_read": False}], [{"day": "05/12/2026", "ok": True, "text": "Sent"}])
    ok("the owner's case (an ask kept before this change): one line '04/12/2026 09:31 · When the ticket reached them' — WhatsApp Sent · E-mail Not sent · App bell Sent",
       len(p["rows"]) == 1 and p["rows"][0] == {"at": "2026-12-04T05:31:12+00:00", "what": "When the ticket reached them", "whatsapp": {"ok": True, "text": "Sent"},
                                                "email": {"ok": None, "text": "Not sent"}, "bell": {"ok": True, "text": "Sent"}}, p["rows"])
    ok("…'Javeed was told by WhatsApp and the app bell'; bell not opened yet; no e-mail reminder (the e-mail never went); the morning list is shown",
       p["ok"] is True and p["headline"] == "Javeed was told by WhatsApp and the app bell" and p["bell"] == {"count": 1, "last_at": "2026-12-04T05:31:13+00:00", "opened": False}
       and p["reminders"] == {"on": False, "sent": 0, "next_after": None} and p["mornings"] == [{"day": "05/12/2026", "ok": True, "text": "Sent"}], p)
    p = H._person("007", "JAVEED KERNDOLLY AZEEZ", {**old, "last": {"whatsapp": "failed: 503 Service Unavailable", "email": None}}, [], [])
    ok("…had WhatsApp failed and no bell been made: 'Nothing reached Javeed — WhatsApp: failed — WhatsApp service was down for a moment', app bell 'No record'",
       p["ok"] is False and p["headline"] == "Nothing reached Javeed — WhatsApp: failed — WhatsApp service was down for a moment" and p["rows"][0]["bell"] == {"ok": None, "text": "No record"}
       and p["bell"] is None, p["headline"])
    p = H._person("9011", "QA-MANAGER (TEST)", None, [], [])
    ok("nobody was ever asked: 'No alert is on record … use “Resend approval link”'", p["ok"] is False and p["rows"] == []
       and p["headline"] == "No alert is on record for Qa-Manager — use “Resend approval link” so they get it now" and p["reminders"]["on"] is False, p["headline"])
    e = datetime(2026, 12, 6, 6, 0, 0)
    asked = {"first_at": t0, "asked_at": t0, "email_at": e, "mail": True, "reminders": 1,
             "log": [{"at": t0, "why": "first", "whatsapp": "no mobile", "email": "sent", "bell": "sent"}, {"at": e, "why": "reminder", "n": 1, "email": "sent"}]}
    p = H._person("9011", "QA-MANAGER (TEST)", asked, [], [])
    ok("a kept log: reminder lines show the e-mail only ('Automatic e-mail reminder #1'); the next reminder is 48 hours after the last e-mail; a missing mobile is named",
       [r["what"] for r in p["rows"]] == ["When the ticket reached them", "Automatic e-mail reminder #1"] and p["rows"][1]["whatsapp"] is None and p["rows"][1]["bell"] is None
       and p["rows"][1]["email"] == {"ok": True, "text": "Sent"} and p["reminders"] == {"on": True, "sent": 1, "next_after": "2026-12-08T06:00:00+00:00"}
       and p["headline"] == "Qa-Manager was told by e-mail and the app bell — WhatsApp: no mobile number on their profile" and p["ok"] is True, p)


# ───────────────────────── 2 · who gets the e-mail (the send itself is caught) ─────────────────────────
async def scope_part():
    from routes import approval_engine as AE, ticket_escalation as te
    got = []

    async def fake(kind, ref, eid, **kw):
        got.append((eid, kw.get("whatsapp"), kw.get("email")))
        return {"employee_id": eid}
    real = (AE.request, te.engine_settings)
    AE.request = fake
    try:
        s = await te.engine_settings()
        b = db.branches.find_one({"branch_id": "HAMDAN"}, {"_id": 0, "manager_id": 1, "director_id": 1})
        base = {"ticket_id": "TKT-SIM", "title": "hostinger plan", "created_by": "204", "created_by_name": "ASRITHA", "routed_to_department": "IT"}
        await te.notify_approver({**base, "store_id": "HO"}, "007")
        await te.notify_approver({**base, "store_id": "HAMDAN"}, str(b["manager_id"]))
        await te.notify_approver({**base, "store_id": "HAMDAN"}, str(b["director_id"]))
        ok("the setting is now 'every approver': a manager at HO (the owner's case), a store manager → WhatsApp + e-mail; the store head → e-mail (no WhatsApp, as before)",
           s["approval_email_scope"] == "everyone" and te.DEFAULT_ENGINE["approval_email_scope"] == "everyone"
           and got == [("007", True, True), (str(b["manager_id"]), True, True), (str(b["director_id"]), False, True)], (s["approval_email_scope"], got))
        got.clear()

        async def only_heads():
            return {**s, "approval_email_scope": "store_head"}
        te.engine_settings = only_heads
        await te.notify_approver({**base, "store_id": "HO"}, "007")
        await te.notify_approver({**base, "store_id": "HAMDAN"}, str(b["director_id"]))
        ok("…and 'the store head only' can still be chosen in the portal: then the others get WhatsApp without the e-mail", got == [("007", True, False), (str(b["director_id"]), False, True)], got)
    finally:
        AE.request, te.engine_settings = real
    r = requests.get(API + "/tickets/escalation/settings", headers=login("9001"), timeout=60)
    ok("the helpdesk settings answer 'everyone' for the approval e-mail", r.status_code == 200 and r.json()["approval_email_scope"] == "everyone" and r.json()["store_head_whatsapp"] is False, r.text[:200])


# ───────────────────────── 3 · asking, the kept log, the requester's note, reminders — all in memory ─────────────────────────
async def flow_part():
    from database import db as adb
    from helpers import notifications as N
    from routes import approval_engine as AE, email_service, ticket_approver_alerts as H, ticket_escalation as te, whatsapp_service
    reqs, links, notes, digest = MemCol(), MemCol(), MemCol(), MemCol()
    real = (AE.db, N.db, H.db, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email)
    AE.db = MemDb(adb, {"approval_requests": reqs, "approval_links": links})
    N.db = MemDb(adb, {"notifications": notes})
    H.db = MemDb(adb, {"approval_requests": reqs, "notifications": notes, "approval_digest_log": digest})
    sent = {"wa": [], "mail": [], "mail_ok": True}

    async def wa(mobile, text, **kw):
        sent["wa"].append((mobile, text, kw.get("context") or {}))
        return {"success": True}

    async def mail(to, subject, body, **kw):
        sent["mail"].append((to, subject))
        return {"success": True} if sent["mail_ok"] else {"success": False, "error": "SMTP auth: authentication failed"}

    def to(eid, kind):
        return [n for n in notes.rows if n["recipient_employee_id"] == eid and n["notification_type"] == kind]
    try:
        whatsapp_service.send_whatsapp_text, email_service.send_email = wa, mail
        t = db.tickets.find_one({"ticket_id": A}, {"_id": 0})
        before = await H.told(t)
        ok("a waiting ticket nobody was told about yet: the block says so", before["mail_to"] == "everyone" and len(before["people"]) == 1 and before["people"][0]["rows"] == []
           and before["people"][0]["name"] == "QA-MANAGER (TEST)" and "No alert is on record for Qa-Manager" in before["people"][0]["headline"], before)
        ok("a ticket that is not waiting for approval has no block", await H.told(db.tickets.find_one({"ticket_id": B}, {"_id": 0})) is None)

        # the approver has no mobile and no e-mail (QA accounts have neither)
        rows = await te.notify_approver(t, "9011")
        ask = reqs.rows[0]
        ok("the approver has no mobile and no e-mail: asked by WhatsApp + e-mail (both could not go) + the app bell; the result is kept in the ask's log",
           rows == [{"employee_id": "9011", "name": "QA-MANAGER (TEST)", "whatsapp": "no mobile", "email": "no email", "store_head": False}] and len(reqs.rows) == 1 and ask["key"] == key(A)
           and ask["mail"] is True and [{k: v for k, v in e.items() if k != "at"} for e in ask["log"]] == [{"why": "first", "whatsapp": "no mobile", "email": "no email", "bell": "sent"}]
           and ask["log"][0]["at"] == ask["first_at"] == ask["asked_at"] and sent["wa"] == [] and sent["mail"] == [] and len(to("9011", "ticket_approval_needed")) == 1, (rows, ask.get("log")))
        note = to("9013", "ticket_approver_not_reached")
        ok("…the person who raised it gets an app note: who could not be reached, why, and that only the app bell reached them", len(note) == 1
           and note[0]["title"] == f"⚠ Qa-Manager could not be reached by WhatsApp or e-mail · {A}" and note[0]["reference_id"] == A and note[0]["reference_type"] == "ticket"
           and note[0]["message"] == ("Your ticket 'QA625 hostinger plan' waits for QA-MANAGER (TEST)'s approval, but WhatsApp — no mobile number on their profile; "
                                      "e-mail — no e-mail address on their profile. Only the app bell reached them — please remind them yourself. HR can correct the contact details on their profile."),
           note[:1])
        rows = await te.notify_approver(t, "9011")
        ok("asked again with the same problem: kept as 'Asked again'; the requester is NOT told a second time", rows[0]["whatsapp"] == "already sent once" and rows[0]["email"] == "no email"
           and [e["why"] for e in reqs.rows[0]["log"]] == ["first", "again"] and len(to("9013", "ticket_approver_not_reached")) == 1 and len(to("9011", "ticket_approval_needed")) == 2
           and reqs.rows[0]["first_at"] == ask["first_at"], rows)

        # now the approver has a mobile and an e-mail
        async def person(eid):
            return {"employee_id": eid, "name": "QA-MANAGER (TEST)", "mobile": "+971500000625", "email": "qa625-manager@example.com", "test": True}
        AE._person = person
        rows = await te.notify_approver(t, "9011", resend=True)
        ctx = (sent["wa"] or [[None, "", {}]])[0][2]
        ok("with a mobile and an e-mail, 'Resend approval link': WhatsApp + e-mail + bell all go; the WhatsApp is filed under the ticket (so it shows in the ticket's WhatsApp alerts)",
           rows[0]["whatsapp"] == "sent" and rows[0]["email"] == "sent" and len(sent["wa"]) == 1 and sent["wa"][0][0] == "+971500000625" and f"🎫 Ticket awaiting your approval · {A}" in sent["wa"][0][1]
           and ctx.get("ticket_id") == A and ctx.get("kind") == "ticket_approval_needed" and ctx.get("employee_id") == "9011"
           and sent["mail"] == [(["qa625-manager@example.com"], f"[Nishka One] 🎫 Ticket awaiting your approval · {A} · HAMDAN · General query · MEDIUM")]
           and reqs.rows[0]["log"][-1]["why"] == "resend" and len(to("9013", "ticket_approver_not_reached")) == 1, (rows, sent["mail"], ctx))
        d = (await H.told(t))["people"][0]
        ok("the block now: three lines — reached them / asked again / link sent again — each with WhatsApp, e-mail and app bell", [r["what"] for r in d["rows"]] == ["When the ticket reached them", "Asked again", "Link sent again"]
           and (d["rows"][0]["whatsapp"], d["rows"][0]["email"], d["rows"][0]["bell"]) == ({"ok": False, "text": NO_WA}, {"ok": False, "text": NO_MAIL}, {"ok": True, "text": "Sent"})
           and d["rows"][1]["whatsapp"] == {"ok": None, "text": "Not sent again — WhatsApp goes once per ticket"}
           and all(d["rows"][2][k] == {"ok": True, "text": "Sent"} for k in ("whatsapp", "email", "bell")), d["rows"])
        due = (reqs.rows[0]["email_at"] + timedelta(hours=48)).isoformat()
        ok("…'Qa-Manager was told by WhatsApp, e-mail and the app bell'; 3 bell notes, not opened; e-mail reminder on, next 48 hours after the e-mail", d["ok"] is True
           and d["headline"] == "Qa-Manager was told by WhatsApp, e-mail and the app bell" and d["bell"]["count"] == 3 and d["bell"]["opened"] is False
           and d["reminders"] == {"on": True, "sent": 0, "next_after": due} and d["mornings"] == [], (d["headline"], d["bell"], d["reminders"]))

        # the e-mail fails
        sent["mail_ok"] = False
        rows = await te.notify_approver(t, "9011")
        note = to("9013", "ticket_approver_not_reached")
        ok("the e-mail fails later (mailbox login): the requester gets a new note with that reason — and is told WhatsApp and e-mail did reach them before",
           rows[0]["email"] == "failed: SMTP auth: authentication failed" and len(note) == 2 and note[1]["title"] == f"⚠ Qa-Manager could not be reached by e-mail · {A}"
           and "e-mail — failed — E-mail mailbox login failed — IT must check the mailbox password" in note[1]["message"]
           and "They did get it by WhatsApp and e-mail and the app bell." in note[1]["message"], (rows, note[-1:]))
        d = (await H.told(t))["people"][0]
        ok("…and the block names it: '… — e-mail: failed — E-mail mailbox login failed …'", d["headline"] == ("Qa-Manager was told by WhatsApp, e-mail and the app bell — "
           "e-mail: failed — E-mail mailbox login failed — IT must check the mailbox password") and d["rows"][-1]["email"]["ok"] is False, d["headline"])

        # 48 hours later: the automatic e-mail reminder
        sent["mail_ok"] = True
        n_mail = len(sent["mail"])
        res0 = await AE.run_reminders(force=True)
        reqs.rows[0]["email_at"] = datetime.now(timezone.utc) - timedelta(hours=49)
        res = await AE.run_reminders(force=True)
        last = reqs.rows[0]["log"][-1]
        d = (await H.told(t))["people"][0]
        ok("no reminder before 48 hours; after 48 hours the automatic e-mail reminder goes, is kept in the log and shown as 'Automatic e-mail reminder #1' (e-mail only)",
           res0["sent"] == 0 and res["sent"] == 1 and len(sent["mail"]) == n_mail + 1 and sent["mail"][-1][1].startswith("[Nishka One] ⏳ Reminder · 🎫 Ticket awaiting your approval")
           and {k: v for k, v in last.items() if k != "at"} == {"why": "reminder", "n": 1, "email": "sent"} and reqs.rows[0]["reminders"] == 1
           and d["rows"][-1]["what"] == "Automatic e-mail reminder #1" and d["rows"][-1]["whatsapp"] is None and d["rows"][-1]["email"] == {"ok": True, "text": "Sent"}
           and d["reminders"]["sent"] == 1 and len(reqs.rows[0]["log"]) == 5, (res0, res, last))

        # the 10:00 morning WhatsApp list
        day = lambda dt: (dt + UAE).date().isoformat()   # noqa: E731
        f = reqs.rows[0]["first_at"]
        digest.rows += [{"day": day(f - timedelta(days=1)), "recipients": [{"employee_id": "9011", "whatsapp": "sent"}]},
                        {"day": day(f), "recipients": [{"employee_id": "9011", "whatsapp": "sent"}, {"employee_id": "9012", "whatsapp": "sent"}]},
                        {"day": day(f + timedelta(days=1)), "recipients": [{"employee_id": "9011", "whatsapp": "failed: 503 Service Unavailable"}]},
                        {"day": day(f + timedelta(days=2)), "recipients": [{"employee_id": "9012", "whatsapp": "sent"}]}]
        d = (await H.told(t))["people"][0]
        dd = lambda dt: (dt + UAE).strftime("%d/%m/%Y")   # noqa: E731
        ok("the days their 10:00 morning WhatsApp list went since the ticket reached them (newest first, not the days before, not other people's)",
           d["mornings"] == [{"day": dd(f + timedelta(days=1)), "ok": False, "text": "Failed — WhatsApp service was down for a moment"}, {"day": dd(f), "ok": True, "text": "Sent"}], d["mornings"])
        two = await H.told({**t, "pending_approval_ids": ["9011", "9012"]})
        ok("a ticket waiting for several people: one part per person", [p["employee_id"] for p in two["people"]] == ["9011", "9012"] and two["people"][1]["rows"] == []
           and two["people"][1]["name"] == "QA-DIRECTOR (TEST)" and len(two["people"][0]["rows"]) == 5, [p["headline"] for p in two["people"]])
        ok("only the newest 8 lines are shown", len(H._person("9011", "X", {"log": [{"at": f + timedelta(minutes=i), "why": "again", "email": "sent"} for i in range(12)]}, [], [])["rows"]) == 8)
    finally:
        AE.db, N.db, H.db, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email = real


# ───────────────────────── 4 · once after deploy — made-up tickets, in memory, the send caught ─────────────────────────
async def once_part():
    from database import db as adb
    from routes import ticket_approver_alerts as H, ticket_escalation as te

    def tk(i, who, **kw):
        return {"ticket_id": f"TKT-M-{i}", "title": f"made-up {i}", "status": "pending_approval", "created_by": "204", "created_by_name": "ASRITHA", "pending_approval_by": who,
                "created_at": datetime(2026, 12, 4, 5, 31), "routed_to_department": "IT", **kw}

    def ask(i, who, **kw):
        return {"key": f"ticket:TKT-M-{i}::{who}", "kind": "ticket", "ref": f"TKT-M-{i}", "employee_id": who, "open": True, **kw}
    tickets = MemCol([tk(1, "007"), tk(2, "152"), tk(3, "017"), tk(4, "113"), tk(5, "003", is_test=True), tk(6, "110", status="open"), tk(7, "003", pending_approval_ids=["003", "043"])])
    asks = MemCol([ask(1, "007", mail=False), ask(2, "152", mail=True), ask(4, "113"), ask(7, "003", mail=False), ask(7, "043", mail=True)])
    flags, sett = MemCol(), MemCol([{"key": "main", "approval_email_scope": "store_head", "nudge_hours": 6, "updated_by": "someone"}])
    calls = []

    async def notify(t, who, lead=None, resend=False):
        calls.append((t["ticket_id"], who, t["pending_approval_by"], lead, resend))
        return [{"employee_id": who, "whatsapp": "already sent once", "email": "sent"}]
    real = (H.db, H._live, te.notify_approver)
    H.db, te.notify_approver = MemDb(adb, {"tickets": tickets, "approval_requests": asks, "proc_flags": flags, "helpdesk_engine_settings": sett}), notify
    try:
        r = await H.mail_waiting_once(datetime(2026, 12, 9, 7, 0, tzinfo=timezone.utc))
        ok("on the preview nothing happens at all (the setting, the flags and every ticket are left alone)", r == {"skipped": "preview"} and flags.rows == [] and calls == []
           and sett.rows[0]["approval_email_scope"] == "store_head")
        H._live = lambda: True
        r = await H.mail_waiting_once(datetime(2026, 12, 8, 18, 30, tzinfo=timezone.utc))   # 22:30 UAE
        s = sett.rows[0]
        ok("live, in the evening: the setting is switched to 'every approver' straight away (other settings untouched); no e-mail goes at night", r == {"scope": "everyone", "skipped": "outside 10:00–19:00 UAE / Sunday"}
           and s["approval_email_scope"] == "everyone" and s["nudge_hours"] == 6 and s["updated_by"] == "007 (owner choice pt.625: approval e-mail to every approver)"
           and [f["_id"] for f in flags.rows] == ["pt625_approval_mail_everyone"] and calls == [], (r, s))
        r = await H.mail_waiting_once(datetime(2026, 12, 13, 7, 0, tzinfo=timezone.utc))    # a Sunday
        ok("a Sunday: still nothing sent", r == {"skipped": "outside 10:00–19:00 UAE / Sunday"} and calls == [], r)
        sett.rows[0]["approval_email_scope"] = "store_head"   # somebody chooses 'store head only' again afterwards
        r = await H.mail_waiting_once(datetime(2026, 12, 9, 7, 0, tzinfo=timezone.utc))     # Wednesday 11:00 UAE
        who = [(c[0], c[1]) for c in calls]
        ok("the next working morning: one fresh e-mail for each approver of a waiting ticket who was asked without the e-mail or never asked — "
           "not those who already get it, not test tickets, not tickets that are no longer waiting", who == [("TKT-M-1", "007"), ("TKT-M-3", "017"), ("TKT-M-7", "003")]
           and r["sent"] == 3 and [x["ticket_id"] for x in r["rows"]] == ["TKT-M-1", "TKT-M-3", "TKT-M-7"] and all(c[2] == c[1] and c[4] is False for c in calls), who)
        ok("…the e-mail says who raised it, when, and that it is still waiting", calls[0][3] == "ASRITHA raised 'made-up 1' on 04/12/2026 — it is still waiting for your approval before IT picks it up.", calls[0][3])
        ok("…what went is kept with the flag, and a later choice of 'store head only' in the portal is NOT switched back", flags.rows[1]["_id"] == "pt625_mail_waiting_approvers"
           and len(flags.rows[1]["rows"]) == 3 and sett.rows[0]["approval_email_scope"] == "store_head", flags.rows[1])
        n = len(calls)
        r = await H.mail_waiting_once(datetime(2026, 12, 10, 7, 0, tzinfo=timezone.utc))
        ok("it happens once: the next hour / day / server sends nothing more", r == {} and len(calls) == n and len(flags.rows) == 2, r)
    finally:
        H.db, H._live, te.notify_approver = real
    ok("the real preview data has no trace of it (no flag, the saved setting unchanged)", db.proc_flags.count_documents({"_id": {"$in": ["pt625_approval_mail_everyone", "pt625_mail_waiting_approvers"]}}) == 0)


# ───────────────────────── 5 · over HTTP, QA tickets only ─────────────────────────
def http_part(Ad, Mg, St):
    def told(h, tid):
        r = requests.get(f"{API}/tickets/{tid}", headers=h, timeout=120)
        return r.status_code, (r.json().get("ticket") or {}).get("approver_told") if r.status_code == 200 else r.text[:200]
    c0, t0 = told(St, A)
    cb, tb = told(St, B)
    ok("the ticket itself carries the block: a waiting ticket nobody was told about says so; a ticket that is not waiting has none", c0 == 200 and len(t0["people"]) == 1
       and t0["people"][0]["rows"] == [] and t0["people"][0]["ok"] is False and "No alert is on record for Qa-Manager" in t0["people"][0]["headline"] and cb == 200 and tb is None, (c0, t0, tb))
    bells0 = db.notifications.count_documents({"recipient_employee_id": "9011", "notification_type": "ticket_approval_needed", "reference_id": A})
    notes0 = db.notifications.count_documents({"recipient_employee_id": "9013", "notification_type": "ticket_approver_not_reached", "reference_id": A})
    r = requests.post(f"{API}/tickets/{A}/resend-approval", headers=St, json={}, timeout=120)
    row = (r.json().get("row") or {}) if r.status_code == 200 else {}
    ok("'Resend approval link' (the requester, 9013): the QA approver has no mobile and no e-mail — only the app bell goes, and the answer says so", r.status_code == 200
       and row.get("whatsapp") == "no mobile" and row.get("email") == "no email" and r.json()["message"] == "Fresh approval link sent to QA-MANAGER (TEST) — app bell", r.text[:300])
    c1, t1 = told(Mg, A)
    p = (t1 or {"people": [{}]})["people"][0]
    one = (p.get("rows") or [{}])[0]
    ok("…the ticket now shows it (also to the approver himself): 'Link sent again' — WhatsApp: no mobile number · E-mail: no e-mail address · App bell: Sent", c1 == 200 and len(p["rows"]) == 1
       and one["what"] == "Link sent again" and one["whatsapp"] == {"ok": False, "text": NO_WA} and one["email"] == {"ok": False, "text": NO_MAIL} and one["bell"] == {"ok": True, "text": "Sent"}
       and one["at"] >= START.isoformat(), p)
    ok("…'Only the app bell reached Qa-Manager — WhatsApp: …; e-mail: …'; one more bell note for the approver, not opened; e-mail reminders are on for them now", p["ok"] is False
       and p["headline"] == "Only the app bell reached Qa-Manager — WhatsApp: no mobile number on their profile; e-mail: no e-mail address on their profile"
       and p["bell"]["count"] == bells0 + 1 and p["bell"]["opened"] is False and p["reminders"]["on"] is True and p["reminders"]["next_after"] > one["at"] and t1["mail_to"] == "everyone", p)
    n = list(db.notifications.find({"recipient_employee_id": "9013", "notification_type": "ticket_approver_not_reached", "reference_id": A}, {"_id": 0}).sort("created_at", -1))
    ok("…and the requester (9013) got one app note 'Qa-Manager could not be reached by WhatsApp or e-mail'", len(n) == notes0 + 1 and n[0]["created_at"] >= START
       and n[0]["title"] == f"⚠ Qa-Manager could not be reached by WhatsApp or e-mail · {A}" and "Only the app bell reached them — please remind them yourself." in n[0]["message"], n[:1])
    r2 = requests.post(f"{API}/tickets/{A}/resend-approval", headers=Ad, json={}, timeout=120)
    ok("a second resend within 10 minutes is refused (429) and adds nothing", r2.status_code == 429 and len(told(Ad, A)[1]["people"][0]["rows"]) == 1
       and db.notifications.count_documents({"recipient_employee_id": "9013", "notification_type": "ticket_approver_not_reached", "reference_id": A}) == notes0 + 1, r2.text[:150])
    cc, tc = told(Ad, C)
    p = tc["people"][0]
    ok("a ticket waiting four days with a kept log (PR…-C): four lines in order, the failed reminder named, two reminders counted", cc == 200
       and [x["what"] for x in p["rows"]] == ["When the ticket reached them", "Link sent again", "Automatic e-mail reminder #1", "Automatic e-mail reminder #2"]
       and p["rows"][0]["email"] == {"ok": None, "text": "Not sent"} and p["rows"][3]["email"] == {"ok": False, "text": "Failed — E-mail mailbox login failed — IT must check the mailbox password"}
       and p["headline"] == "Qa-Manager was told by WhatsApp, e-mail and the app bell" and p["reminders"]["sent"] == 2 and p["ok"] is True, p)
    ok("not signed in: the ticket cannot be read (401)", requests.get(f"{API}/tickets/{A}", timeout=60).status_code == 401)


# ───────────────────────── 6 · the screens ─────────────────────────
async def txt(pg, tid):
    return (await pg.locator(T(tid)).first.inner_text()).strip()


async def app_part(b, errs):
    ctx, pg = await u.app(b, "9011", errs)   # the approver himself — the owner's case
    await pg.goto(f"{BASE}/tickets/{C}", wait_until="domcontentloaded")
    await pg.locator(T("approver-told")).first.wait_for(timeout=180000)
    card = await txt(pg, "approver-told")
    ok("phone app · the approver opens the waiting ticket: 'What QA-MANAGER (TEST) was sent' with the result on top", "what qa-manager (test) was sent" in card.lower()
       and await txt(pg, "approver-told-headline-9011") == "Qa-Manager was told by WhatsApp, e-mail and the app bell", card[:200])
    n0 = await pg.locator("[data-testid^='approver-told-row-9011-']").count()
    more = await txt(pg, "approver-told-more-9011")
    await pg.locator(T("approver-told-more-9011")).first.click()
    await pg.wait_for_timeout(600)
    n1 = await pg.locator("[data-testid^='approver-told-row-9011-']").count()
    ok("phone app · the two latest lines first; 'Show all 4 times they were told' opens the rest", n0 == 2 and more == "Show all 4 times they were told" and n1 == 4
       and await txt(pg, "approver-told-more-9011") == "Show the latest only", (n0, more, n1))
    r0, r3 = await txt(pg, "approver-told-row-9011-0"), await txt(pg, "approver-told-row-9011-3")
    ok("phone app · each line: date and time, what it was, and WhatsApp / E-mail / App bell with the result (a reminder shows the e-mail only)",
       "When the ticket reached them" in r0 and await txt(pg, "approver-told-wa-9011-0") == "WhatsApp: Sent" and await txt(pg, "approver-told-mail-9011-0") == "E-mail: Not sent"
       and await txt(pg, "approver-told-bell-9011-0") == "App bell: Sent" and "Automatic e-mail reminder #2" in r3
       and await txt(pg, "approver-told-mail-9011-3") == "E-mail: Failed — E-mail mailbox login failed — IT must check the mailbox password"
       and await pg.locator(T("approver-told-wa-9011-3")).count() == 0 and await pg.locator(T("approver-told-bell-9011-3")).count() == 0
       and (datetime.now(timezone.utc) + UAE - timedelta(days=4)).strftime("%d/%m/%Y") in r0, (r0, r3))
    rem = await txt(pg, "approver-told-reminders-9011")
    ok("phone app · the reminder rule is spelled out: every 48 hours, 2 sent, when the next one is due", rem.startswith("E-mail reminder every 48 hours (09:00–18:00, Mon–Sat) · 2 sent · next after ")
       and (datetime.now(timezone.utc) + UAE + timedelta(hours=47)).strftime("%d/%m/%Y") in rem, rem)
    await pg.locator(T("approver-told")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app.jpg", quality=40, type="jpeg")
    await ctx.close()

    ctx, pg = await u.app(b, "9013", errs)   # the person who raised it
    await pg.goto(f"{BASE}/tickets/{A}", wait_until="domcontentloaded")
    await pg.locator(T("approver-told")).first.wait_for(timeout=180000)
    ok("phone app · the requester sees it too, with the warning when only the bell reached the approver, next to 'Resend approval link'",
       await txt(pg, "approver-told-headline-9011") == "Only the app bell reached Qa-Manager — WhatsApp: no mobile number on their profile; e-mail: no e-mail address on their profile"
       and await txt(pg, "approver-told-wa-9011-0") == f"WhatsApp: {NO_WA}" and await txt(pg, "approver-told-mail-9011-0") == f"E-mail: {NO_MAIL}"
       and "not opened yet" in await txt(pg, "approver-told-bell-summary-9011") and await pg.locator(T("ticket-resend-approval-btn")).count() == 1
       and await pg.locator(T("approver-told-more-9011")).count() == 0, await txt(pg, "approver-told"))
    await pg.locator(T("approver-told")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app_warn.jpg", quality=40, type="jpeg")
    await pg.goto(f"{BASE}/tickets/{B}", wait_until="domcontentloaded")
    await pg.wait_for_timeout(9000)
    ok("phone app · a ticket that is not waiting for approval has no such card", await pg.locator(T("approver-told")).count() == 0 and "QA625 already with the department" in await pg.inner_text("body"))
    await pg.goto(f"{BASE}/notifications", wait_until="domcontentloaded")
    await pg.wait_for_timeout(6000)
    body = await pg.inner_text("body")
    ok("phone app · the requester's bell has the note 'Qa-Manager could not be reached by WhatsApp or e-mail'", f"Qa-Manager could not be reached by WhatsApp or e-mail · {A}" in body, body[:300])
    await ctx.close()


async def portal_part(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    await u.go(pg, "ticket-routing", T("eng-approval-mail"))
    opts = await pg.eval_on_selector(T("eng-approval-mail"), "e => [e.value, ...[...e.options].map(o => o.textContent)]")
    ok("portal · Ticket Routing Settings → Helpdesk engine settings: 'Approval e-mail goes to' shows 'Every approver' (the store head only can still be chosen)",
       opts == ["everyone", "Every approver", "The store head only"], opts)
    await u.go(pg, "ticket-dashboard", "#content")
    await pg.evaluate(f"tkOpen('{C}')")
    await pg.locator(T("tk-desk-told")).first.wait_for(timeout=120000)
    sec = await txt(pg, "tk-desk-told")
    rows = await pg.locator("[data-testid^='tk-desk-told-row-9011-']").count()
    ok("portal · the ticket drawer has 'What QA-MANAGER (TEST) was sent' with the result, all four lines and the reminder rule", "what qa-manager (test) was sent" in sec.lower()
       and await txt(pg, "tk-desk-told-headline-9011") == "✓ Qa-Manager was told by WhatsApp, e-mail and the app bell" and rows == 4
       and await txt(pg, "tk-desk-told-wa-9011-0") == "WhatsApp: Sent" and await txt(pg, "tk-desk-told-mail-9011-3") == "E-mail: Failed — E-mail mailbox login failed — IT must check the mailbox password"
       and "E-mail reminder every 48 hours (09:00–18:00, Mon–Sat) · 2 sent · next after " in await txt(pg, "tk-desk-told-notes-9011")
       and (datetime.now(timezone.utc) + UAE - timedelta(days=4)).strftime("%d/%m/%Y") in await txt(pg, "tk-desk-told-row-9011-0"), sec[:400])
    await pg.locator(T("tk-desk-told")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal.jpg", quality=40, type="jpeg")
    await pg.evaluate(f"tkOpen('{A}')")
    await pg.wait_for_function("() => { const e = document.querySelector(\"[data-testid='tk-desk-told-headline-9011']\"); return e && e.innerText.includes('Only the app bell'); }", timeout=120000)
    ok("portal · a ticket whose approver was not reached shows the warning in red", (await txt(pg, "tk-desk-told-headline-9011")).startswith("⚠ Only the app bell reached Qa-Manager")
       and "No mobile number on their profile" in await txt(pg, "tk-desk-told-wa-9011-0"))
    await pg.evaluate(f"tkOpen('{B}')")
    await pg.locator(T("tk-desk-waiting")).first.wait_for(timeout=120000)
    await pg.wait_for_timeout(1500)
    ok("portal · a ticket that is not waiting for approval has no such part", await pg.locator(T("tk-desk-told")).count() == 0 and B in await txt(pg, "tk-desk-id"))
    await ctx.close()


async def main():
    errs = []
    set0 = db.helpdesk_engine_settings.find_one({"key": "main"})
    n_asks = db.approval_requests.count_documents({"ref": {"$nin": [A, B, C]}})
    logs0 = db.approval_requests.count_documents({"ref": {"$nin": [A, B, C]}, "req_told": {"$exists": True}})
    seed()
    try:
        plain_part()
        await scope_part()
        await flow_part()
        await once_part()
        ok("the in-process parts wrote nothing real: the QA ask is still 'never asked', no bell was made", "log" not in db.approval_requests.find_one({"key": key(A)})
           and db.notifications.count_documents({"reference_id": {"$in": [A, B, C]}, "created_at": {"$gte": START}}) == 0)
        http_part(login("9001"), login("9011"), login("9013"))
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
        db.tickets.update_many({"ticket_id": {"$in": [A, B, C]}}, {"$set": {"status": "closed", "pending_approval_by": None, "closed_at": now, "updated_at": now}})
        db.approval_requests.update_many({"ref": {"$in": [A, B, C]}}, {"$set": {"open": False}})
        real_told = db.notifications.count_documents({"notification_type": {"$in": ["ticket_approval_needed", "ticket_approver_not_reached"]}, "created_at": {"$gte": START},
                                                      "recipient_employee_id": {"$nin": QA}})
        ok("clean-up: the QA tickets are closed and their asks switched off; no real ask, setting or person was touched",
           db.tickets.count_documents({"ticket_id": {"$in": [A, B, C]}, "status": "closed"}) == 3 and db.approval_requests.count_documents({"ref": {"$in": [A, B, C]}, "open": True}) == 0
           and db.approval_requests.count_documents({"ref": {"$nin": [A, B, C]}}) == n_asks and db.approval_requests.count_documents({"ref": {"$nin": [A, B, C]}, "req_told": {"$exists": True}}) == logs0
           and db.helpdesk_engine_settings.find_one({"key": "main"}) == set0 and real_told == 0, real_told)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
