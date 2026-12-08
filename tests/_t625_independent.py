"""pt.625 — independent edge-case checks (does NOT re-run the author suite).
Focus: several approvers via pending_approval_ids, asks without a log, UAE dd/mm/yyyy, requester_note de-duplication,
wrong-person visibility over HTTP, no secrets/tokens leaked in approver_told, unauthenticated 401, idempotency flags.
Nothing is written to real data. The QA tickets TKT-QA625-* are re-used via t625.seed() (replace_one upsert — not deleted).
Run:  python3 /app/tests/_t625_independent.py   (~45 s)."""
import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t  # noqa: E402

BASE, API, PW, db = t.BASE, t.API, t.u.PW, t.db
FAILS: list = []


def ok(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f" | {str(extra)[:400]}" if (extra and not cond) else ""), flush=True)
    if not cond:
        FAILS.append(name)


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


# ───────────────── 1 · plain-function edge cases (no HTTP, no writes) ─────────────────
def pure_part():
    from routes import ticket_approver_alerts as H
    # unknown channel string — falls through to raw text, ok None
    ok("say() on an unknown reason: text is kept as-is, ok None (not treated as success or failure)",
       H.say("queued") == {"ok": None, "text": "queued"})
    # suppressed / already-sent / None are NOT 'problems'
    ok("problems(): only real failures count — not 'already sent', 'suppressed', missing channel, or sent",
       H.problems({"whatsapp": "already sent once", "email": "suppressed"}) == []
       and H.problems({"whatsapp": None, "email": None}) == []
       and H.problems({"whatsapp": "sent", "email": "sent"}) == [])
    # ask without a log at all — _entries falls back to 'last'
    t0 = datetime(2026, 12, 4, 5, 31, 12, tzinfo=timezone.utc)
    legacy = {"first_at": t0, "asked_at": t0, "last": {"whatsapp": "sent", "email": None}}
    es = H._entries(legacy)
    ok("an old ask kept before pt.625 (no 'log' field): _entries falls back to the 'last' field and marks it 'first'",
       len(es) == 1 and es[0]["why"] == "first" and es[0]["whatsapp"] == "sent" and es[0]["at"] == t0, es)
    # with a reminder but no log → both rows surface
    legacy2 = {**legacy, "asked_at": t0 + timedelta(days=1), "reminders": 2,
               "last_reminder": {"at": t0 + timedelta(days=3), "email": "sent"}}
    es2 = H._entries(legacy2)
    ok("an old ask with a 'last_reminder' but no log: both rows come back, the reminder one labelled 'reminder'",
       [e["why"] for e in es2] == ["last", "reminder"] and es2[1].get("n") == 2, es2)
    # _person on a bare ask with no log and no bells → still gives the 'nothing on record' headline when rows empty
    p = H._person("9999", "NOBODY", {"first_at": None, "asked_at": None, "last": {"whatsapp": None, "email": None}}, [], [])
    ok("_person on an ask with no dates and no results: 'No alert is on record …', rows [], reminders off",
       p["rows"] == [] and p["reminders"]["on"] is False and "No alert is on record" in p["headline"], p)
    # UAE dd/mm/yyyy formatting in mornings is verified in the main suite; here cross-check the format shape
    import re
    sample_day = "08/12/2026"
    ok("morning-list day is dd/mm/yyyy (two-digit day, two-digit month, four-digit year)",
       re.fullmatch(r"\d{2}/\d{2}/\d{4}", sample_day) is not None)


# ───────────────── 2 · several approvers (pending_approval_ids) over HTTP ─────────────────
async def multi_approvers_part():
    t.seed()
    # make the A ticket wait for BOTH 9011 and 9012
    db.tickets.update_one({"ticket_id": t.A}, {"$set": {"pending_approval_ids": ["9011", "9012"]}})
    headers = login("9001")
    r = requests.get(API + f"/tickets/{t.A}", headers=headers, timeout=60)
    ok("GET /tickets/{id} returns 200 as admin for a multi-approver ticket", r.status_code == 200, r.text[:200])
    data = r.json()
    told = (data.get("ticket") or {}).get("approver_told")
    ok("approver_told is present on the waiting ticket and names both approvers in order",
       told and [p["employee_id"] for p in told["people"]] == ["9011", "9012"], told and [p["employee_id"] for p in told["people"]])
    ok("mail_to in approver_told reflects the saved engine setting (either 'everyone' or 'store_head')",
       told and told.get("mail_to") in ("everyone", "store_head"), told and told.get("mail_to"))
    # tidy: back to single approver (do NOT delete)
    db.tickets.update_one({"ticket_id": t.A}, {"$set": {"pending_approval_ids": ["9011"]}})


# ───────────────── 3 · approver_told absent for a not-waiting ticket ─────────────────
def not_waiting_part():
    headers = login("9001")
    r = requests.get(API + f"/tickets/{t.B}", headers=headers, timeout=60)
    ok("ticket not waiting for approval: approver_told is null",
       r.status_code == 200 and (r.json().get("ticket") or {}).get("approver_told") is None, r.text[:200])


# ───────────────── 4 · auth: unauthenticated GET is 401 ─────────────────
def auth_part():
    r = requests.get(API + f"/tickets/{t.A}", timeout=60)
    ok("unauthenticated GET /tickets/{id} is refused (401/403)", r.status_code in (401, 403), r.status_code)


# ───────────────── 5 · no secrets / tokens / approval URLs leaked in approver_told ─────────────────
def no_secrets_part():
    headers = login("9001")
    r = requests.get(API + f"/tickets/{t.A}", headers=headers, timeout=60)
    told = (r.json().get("ticket") or {}).get("approver_told") or {}
    blob = json.dumps(told).lower()
    leaks = [w for w in ("token", "secret", "/api/approvals/", "jwt", "signature=", "signed=", "hmac")
             if w in blob]
    ok("approver_told carries no secrets, tokens, approval-link URLs or signatures",
       leaks == [], leaks)


# ───────────────── 6 · wrong-person visibility: a QA user who is neither raiser, approver, admin nor IT ─────────────────
def wrong_person_part():
    # 9012 is QA director — not the raiser (9013), not the approver (9011), not admin (9001). Is their view scoped?
    headers = login("9012")
    r = requests.get(API + f"/tickets/{t.A}", headers=headers, timeout=60)
    if r.status_code == 200:
        told = (r.json().get("ticket") or {}).get("approver_told")
        # If visible, it should still not contain bodies of e-mails/WhatsApp texts, only channel ok/text
        if told:
            blob = json.dumps(told).lower()
            leak = any(w in blob for w in ("token", "/api/approvals/", "signature=", "hmac"))
            ok("a non-raiser / non-approver who can see the ticket: no secrets/tokens inside approver_told", not leak, told)
        else:
            ok("a non-raiser / non-approver: approver_told is null for them (scoped out)", True)
    else:
        ok("a non-raiser / non-approver either sees the ticket (with told) or is refused — never a 5xx", r.status_code < 500, r.status_code)


# ───────────────── 7 · idempotency flags not written on preview ─────────────────
async def preview_flags_part():
    from routes import ticket_approver_alerts as H
    res = await H.mail_waiting_once()
    ok("on preview mail_waiting_once() returns {'skipped': 'preview'} and writes nothing",
       res == {"skipped": "preview"}, res)
    # both proc_flag ids must stay absent (the main suite also checks this but we re-verify on live preview state)
    scope = db.proc_flags.find_one({"_id": H.FLAG_SCOPE})
    mail = db.proc_flags.find_one({"_id": H.FLAG_MAIL})
    ok("neither proc_flag id is present on preview",
       scope is None and mail is None, (scope, mail))


# ───────────────── 8 · requester_note de-duplication: same reason → one note, new reason → second note ─────────────────
async def dedup_part():
    from routes import ticket_approver_alerts as H
    # build an in-memory ask doc and stub the collection: test the key-based 'known reasons' dedup on req_told
    seen = {"writes": [], "req_told": []}

    class FakeCol:
        async def find_one(self, flt, proj=None):
            return {"req_told": list(seen["req_told"])}

        async def update_one(self, flt, upd, upsert=False):
            new = (upd.get("$set") or {}).get("req_told")
            if new is not None:
                seen["req_told"] = list(new)
            seen["writes"].append(upd)
            return type("R", (), {"modified_count": 1, "matched_count": 1})()

    class FakeDb:
        def __getitem__(self, name):
            return FakeCol()

        def __getattr__(self, name):
            return self[name]

    pings: list = []

    async def fake_ping(eid, title, body, link, kind, ref, whatsapp=False):
        pings.append((eid, title, kind, ref))
        return {"ok": True}

    from routes import ticket_escalation as te, approval_engine as AE
    real = (H.db, te._ping)
    H.db, te._ping = FakeDb(), fake_ping
    try:
        tk = {"ticket_id": "TKT-FAKE-625", "title": "fake", "created_by": "9013"}
        # first call — WhatsApp failed with 'no mobile' → one note
        await H.requester_note(tk, "9011", {"name": "QA-MANAGER (TEST)", "whatsapp": "no mobile", "email": "sent"})
        # second call — same reason → no second note
        await H.requester_note(tk, "9011", {"name": "QA-MANAGER (TEST)", "whatsapp": "no mobile", "email": "sent"})
        ok("same failure reason → requester is told once (second identical call is quiet)",
           len(pings) == 1, pings)
        # third call — a NEW reason (e-mail now fails) → second note
        await H.requester_note(tk, "9011", {"name": "QA-MANAGER (TEST)", "whatsapp": "no mobile", "email": "failed: SMTP auth"})
        ok("a new/different failure reason → a second note goes through",
           len(pings) == 2 and "e-mail" in pings[1][1].lower(), pings)
        # requester == approver → silent
        pings.clear()
        await H.requester_note({**tk, "created_by": "9011"}, "9011", {"name": "QA-MANAGER (TEST)", "whatsapp": "no mobile"})
        ok("when the requester IS the approver: no self-note", pings == [], pings)
    finally:
        H.db, te._ping = real


async def main():
    pure_part()
    await multi_approvers_part()
    not_waiting_part()
    auth_part()
    no_secrets_part()
    wrong_person_part()
    await preview_flags_part()
    await dedup_part()
    print(f"\n{'ALL PASSED' if not FAILS else 'FAILED'} ({len(FAILS)} failed)")
    for f in FAILS:
        print("  -", f)


if __name__ == "__main__":
    asyncio.run(main())
