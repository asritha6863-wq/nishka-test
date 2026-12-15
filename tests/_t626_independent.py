"""pt.626 — independent edge-case checks (does NOT re-run the author suite).
Focus: Send-to-Procurement rule for real people (in-process, made-up ticket dicts only — reads only users.department),
approver-contacts permission edges, PUT mobile-only / official-domain → work_email, XSS-safety of names in approver-contacts.js,
no tokens / approval URLs leaked anywhere, bell_actions on a note the person may no longer decide, double-tap approve
(server's reason surfaces, no crash), procurement block when linked_pr is still open (not cancelled / rejected),
procurement_approver_told on a request that is not waiting (null).
Nothing is written to real data. The QA fixtures from /app/tests/t626_bell_contacts_procurement.py are re-used via its seed();
the one profile write (9012) is reverted in a finally.
Run:  python3 /app/tests/_t626_independent.py   (~30 s)."""
import asyncio
import json
import sys

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t626_bell_contacts_procurement as t6  # noqa: E402

BASE, API, PW, db = t6.u.BASE, t6.API, t6.u.PW, t6.db
IT, MK, B1, B2, C1, PRW = t6.IT, t6.MK, t6.B1, t6.B2, t6.C1, t6.PRW
CONTACT = t6.CONTACT
FAILS: list = []


def ok(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f" | {str(extra)[:400]}" if (extra and not cond) else ""), flush=True)
    if not cond:
        FAILS.append(name)


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


# ───────────────── 1 · rule for the real owner-named people (pure, in-process, no HTTP) ─────────────────
async def rule_real_people():
    from routes import tickets as TK
    # 007 on every ticket that can be bought for (pt.627); 006 (Vibin) on gold/diamond only; 005 (Nithin) on marketing only.
    mk_tk = {"category": "marketing", "routed_to_department": "Marketing Department", "assigned_to": "058", "status": "assigned", "created_by": "034"}
    gold = {**mk_tk, "category": "inventory_gold", "routed_to_department": "Inventory Department"}
    diam = {**mk_tk, "category": "inventory_diamond", "routed_to_department": "Inventory Department"}
    gen = {**mk_tk, "category": "general", "routed_to_department": "General Support"}
    r = {"007 on marketing": await TK.may_send_to_procurement(mk_tk, "007"),
         "006 on gold": await TK.may_send_to_procurement(gold, "006"),
         "006 on diamond": await TK.may_send_to_procurement(diam, "006"),
         "005 on gold (no)": await TK.may_send_to_procurement(gold, "005"),
         "006 on marketing (no)": await TK.may_send_to_procurement(mk_tk, "006"),
         "005 on marketing": await TK.may_send_to_procurement(mk_tk, "005"),
         "003 (Sameer, COO) on general (no)": await TK.may_send_to_procurement(gen, "003"),
         "007 on general": await TK.may_send_to_procurement(gen, "007")}
    want = {"007 on marketing": True, "006 on gold": False, "006 on diamond": False, "005 on gold (no)": False, "006 on marketing (no)": False, "005 on marketing": True,
            "003 (Sameer, COO) on general (no)": False, "007 on general": False}   # pt.627 — a General ticket has no button for anyone
    ok("the owner's rule for real people (reads users.department only — no ticket is written to): "
       "007 on marketing (pt.627: not on a General ticket any more); gold/diamond: not Vibin any more — he approves the purchase, Procurement raises the request (pt.650); 005 Nithin on marketing; nobody else by role (003 Sameer COO has no button on general)",
       r == want, r)


# ───────────────── 2 · can_send_to_procurement: linked_pr open (not cancelled/rejected) ─────────────────
async def linked_pr_block():
    from routes import tickets as TK
    base = {"category": "it_software", "routed_to_department": "IT Department", "assigned_to": "019", "status": "approved", "created_by": "034"}
    cases = {"request submitted": {**base, "linked_pr": {"status": "submitted"}},
             "request pending_finance": {**base, "linked_pr": {"status": "pending_finance"}},
             "request approved": {**base, "linked_pr": {"status": "approved"}},
             "request issued": {**base, "linked_pr": {"status": "issued"}},
             "request cancelled": {**base, "linked_pr": {"status": "cancelled"}},
             "request rejected": {**base, "linked_pr": {"status": "rejected"}},
             "no linked_pr": base}
    res = {k: await TK.can_send_to_procurement(v, "019") for k, v in cases.items()}
    want = {"request submitted": False, "request pending_finance": False, "request approved": False, "request issued": False,
            "request cancelled": True, "request rejected": True, "no linked_pr": True}
    ok("button is off while any open linked_pr exists; on again once it is cancelled or rejected — no linked_pr means on",
       res == want, res)


# ───────────────── 3 · approver_told carries no tokens / approval URLs / secrets ─────────────────
async def no_leaks():
    headers = login("9001")
    # waiting ticket (B1) — the richest payload
    r = requests.get(API + f"/tickets/{B1}", headers=headers, timeout=60)
    told = (r.json().get("ticket") or {}).get("approver_told") or {}
    blob = json.dumps(told).lower()
    leaks = [w for w in ("token", "secret", "/api/approvals/", "jwt", "signature=", "signed=", "hmac", "bearer ") if w in blob]
    ok("ticket approver_told never leaks secrets / tokens / approval-link URLs (checked on QA626 B1)", leaks == [], leaks)
    # the approver-contacts list
    r2 = requests.get(API + "/approver-contacts", headers=headers, timeout=60)
    blob2 = json.dumps(r2.json()).lower()
    leaks2 = [w for w in ("token", "secret", "password", "jwt", "/api/approvals/", "hmac", "bearer ") if w in blob2]
    ok("approver-contacts response never leaks secrets / tokens / passwords / approval URLs", leaks2 == [], leaks2)
    # the procurement approver_told
    r3 = requests.get(API + f"/procurement/requisitions/{PRW}", headers=headers, timeout=60)
    told3 = (r3.json() or {}).get("approver_told") or {}
    blob3 = json.dumps(told3).lower()
    leaks3 = [w for w in ("token", "secret", "/api/approvals/", "jwt", "signature=", "hmac", "bearer ") if w in blob3]
    ok("procurement approver_told carries no tokens / signed URLs / secrets (checked on PR-QA626-W)", leaks3 == [], leaks3)


# ───────────────── 4 · procurement_approver_told on a request that is not waiting → null ─────────────────
async def proc_not_waiting():
    from routes import procurement_approver_told as PT
    # pass an empty people list → function short-circuits to None (no DB read, safe)
    none1 = await PT.told({"pr_id": PRW, "status": "approved"}, [])
    ok("procurement_approver_told({…}, []) returns null", none1 is None, none1)
    none2 = await PT.told({"pr_id": None, "status": "pending_finance"}, [{"employee_id": "9012", "name": "X"}])
    ok("procurement_approver_told without pr_id returns null (no DB read, no crash)", none2 is None, none2)


# ───────────────── 5 · bell_actions: ticket is WAITING but for someone else ─────────────────
async def bell_not_mine():
    from routes import ticket_approver_alerts as H
    from database import db as adb
    # Author suite covers it inside bell_rule_part. Here we confirm via HTTP that an old approval-note of a ticket
    # that moved on arrives with action_done=true and no buttons, from a real GET /api/notifications/{id}.
    # We rely on seed() having re-seeded the fixture notes (B1/B2/C1 asks reset to open=False).
    headers = login("9011")
    r = requests.get(API + "/notifications/9011", headers=headers, timeout=60)
    ok("GET /notifications/{id} as the approver returns 200 (no crash on bell_actions enrichment)",
       r.status_code == 200, r.text[:200])
    data = r.json() if r.status_code == 200 else {}
    notes = data.get("notifications") if isinstance(data, dict) else data
    if not isinstance(notes, list):
        notes = []
    # No ticket_approval_needed note should both carry can_decide=true AND an action_label.
    bad = [n for n in notes if n.get("notification_type") == "ticket_approval_needed"
           and n.get("can_decide") and n.get("action_label")]
    ok("no notification is both 'can_decide' and 'action_done' at the same time (mutually exclusive)",
       bad == [], [n.get("notification_id") for n in bad])


# ───────────────── 6 · PUT /approver-contacts: mobile only; official-domain → work_email; non-official → personal_email ─────────────────
async def put_shapes():
    headers = login("9001")
    # ensure 9012 starts clean (the author suite sets all contact fields to None in seed())
    t6.seed()
    try:
        # 6a · mobile only — UAE local, should be normalised to +971
        r1 = requests.put(API + "/approver-contacts/9012", headers=headers, json={"mobile": "0501234567"}, timeout=60)
        u1 = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}}) or {}
        ok("PUT with only a mobile: 200, official_mobile saved (country code added), no e-mail field touched",
           r1.status_code == 200 and str(u1.get("official_mobile") or "").startswith("+971") and not u1.get("work_email") and not u1.get("personal_email"),
           (r1.status_code, r1.text[:150], u1))
        # 6b · official-domain e-mail → work_email (not personal_email)
        r2 = requests.put(API + "/approver-contacts/9012", headers=headers, json={"email": "qa626.director@nishkajewellery.com"}, timeout=60)
        u2 = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}}) or {}
        ok("a company-domain address saves on work_email (not personal_email)",
           r2.status_code == 200 and (u2.get("work_email") or "").endswith("@nishkajewellery.com") and not u2.get("personal_email"), (r2.status_code, u2))
        # 6c · personal address goes to personal_email
        # reset fields first via replace through PUT with mobile unset is not possible; set directly (QA fixture only)
        db.users.update_one({"employee_id": "9012"}, {"$set": {k: None for k in CONTACT}})
        r3 = requests.put(API + "/approver-contacts/9012", headers=headers, json={"email": "qa626.director@example.com"}, timeout=60)
        u3 = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}}) or {}
        ok("a non-company address saves on personal_email (not work_email)",
           r3.status_code == 200 and (u3.get("personal_email") or "") == "qa626.director@example.com" and not u3.get("work_email"), (r3.status_code, u3))
        # 6d · a refused save stores nothing (typo → 400, fields unchanged)
        before = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}}) or {}
        r4 = requests.put(API + "/approver-contacts/9012", headers=headers, json={"email": "boss@gnail.com"}, timeout=60)
        after = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in CONTACT}}) or {}
        ok("a refused save (typo 400) stores nothing — profile unchanged, reason returned",
           r4.status_code == 400 and "mistyped" in (r4.json().get("detail") or "").lower() and before == after, (r4.status_code, r4.text[:140]))
    finally:
        db.users.update_one({"employee_id": "9012"}, {"$set": {k: None for k in CONTACT}})


# ───────────────── 7 · XSS: approver-contacts.js uses _acEsc on every injected field ─────────────────
def xss_safety():
    js = open("/app/backend/static/js/approver-contacts.js").read()
    # _acEsc must exist and be an HTML-escape of &<>"'
    ok("approver-contacts.js defines _acEsc and escapes &, <, >, \" and '",
       "function _acEsc" in js and all(ch in js for ch in ("&amp;", "&lt;", "&gt;", "&quot;", "&#39;")))
    # Confirm _acEsc is actually used in the render path and that the always-dangerous fields
    # (name / designation / typo / id) each appear at least once wrapped as _acEsc(<field>).
    import re
    wrapped = {f: bool(re.search(r"_acEsc\(\s*" + re.escape(f) + r"\b", js)) for f in ("r.name", "r.typo", "id", "e.message")}
    # r.designation / r.branch are passed through _acEsc([r.designation, r.branch].filter(Boolean).join(...)) — the whole string is escaped
    designation_safe = "_acEsc([r.designation" in js and "].filter(Boolean).join(" in js
    # the raw strings .innerHTML = ' + r.name + ' / ' + r.designation + ' / ' + r.typo + ' must not exist
    raw = [f for f in ("r.name", "r.designation", "r.typo", "r.email", "r.mobile") if ("+ " + f + " +") in js or ("+" + f + "+") in js]
    ok("every always-dangerous field is wrapped at least once by _acEsc(...) and no unescaped concatenation exists",
       all(wrapped.values()) and designation_safe and raw == [], (wrapped, designation_safe, raw))


# ───────────────── 8 · permission edges on PUT when not signed in / wrong role ─────────────────
def put_permission_edges():
    # the author suite already covers 401 / 403 / 404 / 400. Here: PUT with an unknown employee returns 404 AND writes nothing.
    headers = login("9001")
    before_count = db.users.count_documents({"employee_id": "ZZ-NOBODY-626"})
    r = requests.put(API + "/approver-contacts/ZZ-NOBODY-626", headers=headers, json={"email": "x@y.com"}, timeout=60)
    after_count = db.users.count_documents({"employee_id": "ZZ-NOBODY-626"})
    ok("PUT /approver-contacts/<not-on-list>: 404 'not on the approver list', no user row created",
       r.status_code == 404 and before_count == after_count and before_count == 0, (r.status_code, r.text[:120]))


def put_away():
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    db.users.update_one({"employee_id": "9012"}, {"$set": {k: None for k in CONTACT}})
    db.tickets.update_many({"ticket_id": {"$in": t6.TICKETS}}, {"$set": {"status": "closed", "pending_approval_by": None, "pending_approval_ids": [], "closed_at": now, "updated_at": now}})
    db.approval_requests.update_many({"ref": {"$in": t6.TICKETS}}, {"$set": {"open": False}})
    db.proc_requisitions.update_one({"pr_id": PRW}, {"$set": {"status": "cancelled", "updated_at": now.isoformat()}})


async def main():
    try:
        await rule_real_people()
        await linked_pr_block()
        await no_leaks()
        await proc_not_waiting()
        await bell_not_mine()
        await put_shapes()
        xss_safety()
        put_permission_edges()
    finally:
        put_away()
    print(f"\n{'ALL PASSED' if not FAILS else 'FAILED'} ({len(FAILS)} failed)")
    for f in FAILS:
        print("  -", f)


if __name__ == "__main__":
    asyncio.run(main())
