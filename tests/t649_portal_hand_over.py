"""pt.649 — 'Hand over to another department' on the portal's ticket panel (Ticketing Dashboard → a ticket → Actions): the
same hand-over as in the app — the other department's Level 1 / Level 2 person becomes the handler, the ticket moves under that
department and escalates by its levels; only admins and Mr. Javeed, only open tickets, never a payment-mode correction.
ONLY QA DATA: four tickets TKT-QA649-… raised by a QA account (same ids every run — replaced, closed at the end, never
removed); a QA ticket is only ever offered to QA accounts. Real routing is only read.
Run:  python3 /app/tests/t649_portal_hand_over.py   (~1 min)."""
import asyncio
import sys
from datetime import datetime, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402
import ui641_quote_po_transfer_receipt as h  # noqa: E402

db, BASE, login, T = u.db, u.BASE, t5.login, h.T
API = BASE + "/api"
START = datetime.now(timezone.utc)
A, B, C, D = (f"TKT-QA649-{x}" for x in "ABCD")   # A, B open with 9011 · C closed · D a payment-mode correction (fixed owner)
TICKETS = [A, B, C, D]
FAILS = []
NOTE = "QA649 purity typed wrongly in the software"


def ok(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" | {str(info)[:1100]}"), flush=True)
    if not cond:
        FAILS.append(name)


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


def tk(i):
    return db.tickets.find_one({"ticket_id": i}, {"_id": 0}) or {}


def seed():
    gold = {"category": "inventory_gold", "type_code": "INVG004", "type_name": "Gold purity issue", "routed_to_department": "Inventory Department", "department": "Inventory Department",
            "pending_approval_by": None, "pending_approval_by_name": None, "assigned_to": "9011", "assigned_to_name": "QA-MANAGER (TEST)", "qa": "t649"}
    for d in (t5.ticket_doc(A, "QA649 old gold purity issue", "escalated", **gold, escalation_level=2), t5.ticket_doc(B, "QA649 second purity issue", "assigned", **gold),
              t5.ticket_doc(C, "QA649 closed purity issue", "closed", **gold), t5.ticket_doc(D, "QA649 payment-mode correction", "in_progress", **gold, fixed_owner=True)):
        db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)


def finish():
    now = datetime.now(timezone.utc)
    db.tickets.update_many({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "closed"}}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})


def desk(hd, tid):
    r = requests.get(f"{API}/ticket-desk/{tid}", headers=hd, timeout=60)
    return r.status_code, J(r)


async def rule_part():
    from routes.ticket_desk import _hand_over_to
    real = db.users.find_one({"is_test_account": {"$ne": True}, "is_active": {"$ne": False}, "role": "employee"}, {"_id": 0, "employee_id": 1})
    gold = db.ticket_routing_settings.find_one({"category": "inventory_gold"}, {"_id": 0}) or {}
    it = db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}
    if not (real and gold.get("level_1") and it.get("level_1")):
        return
    owner = str(gold["level_1"]["employee_id"])   # read only — the reported case: a gold ticket with its Level 1, to be sent to IT
    deps = {d["category"]: d for d in await _hand_over_to({"created_by": real["employee_id"], "assigned_to": owner, "category": "inventory_gold"})}
    it_people = [(p["employee_id"], p["level"]) for p in deps.get("it_hardware", {}).get("people") or []]
    ok("the reported case: a real gold ticket can be handed over to IT & Hardware — its Level 1 and Level 2 are offered; the person who has it now is not on the list",
       it_people[:1] == [(str(it["level_1"]["employee_id"]), 1)] and all(lvl in (1, 2) for _e, lvl in it_people) and deps["it_hardware"]["name"] == "IT & Hardware"
       and owner not in [p["employee_id"] for p in deps.get("inventory_gold", {}).get("people") or []] and not any(c.startswith("qa") for c in deps if c == "qa_test"), (it_people, list(deps)))


def api_part(Ad, Mg, St):
    code, d = desk(Ad, A)
    deps = d.get("departments") or []
    ids = [p["employee_id"] for x in deps for p in x["people"]]
    ok("an admin's ticket panel carries 'hand over': allowed on an open ticket, with the departments and their people — a QA ticket only offers QA accounts, never the present handler",
       code == 200 and d.get("can_act") is True and (d.get("actions") or {}).get("hand_over") == {"ok": True, "why": ""} and [x["category"] for x in deps] == ["qa_test"] and "9012" in ids and "9011" not in ids
       and all(i.startswith("90") for i in ids), (code, d.get("actions"), deps))
    c1, d1 = desk(Ad, C)
    c2, d2 = desk(Ad, D)
    ok("not on a closed ticket, never on a payment-mode correction — each with the reason", (d1.get("actions") or {}).get("hand_over") == {"ok": False, "why": "Only open tickets can be handed over to another department"}
       and d1.get("departments") == [] and (d2.get("actions") or {}).get("hand_over") == {"ok": False, "why": "Payment-mode corrections stay with the fixed IT owner"} and d2.get("departments") == [],
       (d1.get("actions"), d2.get("actions")))
    c3, d3 = desk(Mg, A)
    ok("someone who is not an admin gets no list of people to hand over to", c3 == 403 or (d3.get("can_act") is False and d3.get("departments") == []), (c3, d3.get("can_act"), d3.get("departments")))
    body = {"target_id": "9012", "category": "qa_test", "note": NOTE}
    no = requests.post(f"{API}/tickets/{B}/hand-over", json=body, headers=St, timeout=60)   # the person who raised it
    out = requests.post(f"{API}/tickets/{B}/hand-over", json=body, timeout=60)
    bad = requests.post(f"{API}/tickets/{B}/hand-over", json={**body, "target_id": "019"}, headers=Ad, timeout=60)   # not a person of that department's list
    shut = requests.post(f"{API}/tickets/{C}/hand-over", json=body, headers=Ad, timeout=60)
    pm = requests.post(f"{API}/tickets/{D}/hand-over", json=body, headers=Ad, timeout=60)
    ok("the hand-over itself is refused for the person who raised the ticket, anyone signed out, a person who is not on the department's list, a closed ticket and a payment-mode correction — nothing moves",
       no.status_code == 403 and out.status_code in (401, 403) and bad.status_code == 400 and "Pick a person from the department list" in J(bad).get("detail", "") and shut.status_code == 400 and pm.status_code == 400
       and all(tk(i).get("assigned_to") == "9011" and tk(i).get("category") == "inventory_gold" for i in TICKETS), [x.status_code for x in (no, out, bad, shut, pm)])
    r = requests.post(f"{API}/tickets/{B}/hand-over", json=body, headers=Ad, timeout=120)
    t, last = tk(B), (tk(B).get("handovers") or [{}])[-1]
    ok("an admin hands it over: the answer says to whom; the other department's person is the handler ('assigned', Level 1 again), the ticket sits under that department, and who / from / to / why is on the ticket",
       r.status_code == 200 and J(r).get("message") == "Handed over to QA-DIRECTOR (TEST) (QA test team) — they have been told" and (t.get("assigned_to"), t.get("status"), t.get("category"), t.get("escalation_level")) == ("9012", "assigned", "qa_test", 1)
       and t.get("department") == t.get("routed_to_department") == "QA test team" and (last.get("assigned_to"), last.get("category"), last.get("to"), last.get("by"), last.get("note")) == ("9011", "inventory_gold", "9012", "9001", NOTE),
       (r.status_code, J(r).get("message"), {k: t.get(k) for k in ("assigned_to", "status", "category", "department")}, last))


async def txt(pg, tid):
    return (await pg.locator(T(tid)).first.inner_text()).replace("\n", " ").strip()


async def portal_part(b, errs):
    ctx, pg = await h.portal_login(b, "9001", errs)
    asked = []

    pg.on("dialog", lambda dlg: asked.append(dlg.message))   # the sign-in helper already answers OK to every question
    await pg.wait_for_timeout(2500)
    await u.go(pg, "ticket-dashboard", T("tk-dash"))
    intro = await txt(pg, "tk-dash")
    await pg.evaluate(f"tkOpen('{A}')")
    await pg.locator(T("tk-desk-ho")).first.wait_for(timeout=120000)
    groups = await pg.evaluate("[...document.querySelectorAll('#tk-desk-ho optgroup')].map(g => [g.label, [...g.querySelectorAll('option')].map(o => o.textContent)])")
    hint, with0 = await txt(pg, "tk-desk-hand-over-hint"), await txt(pg, "tk-desk-waiting")
    await pg.locator(T("tk-desk-hand-over")).scroll_into_view_if_needed()
    await pg.screenshot(path="/tmp/ui649_panel.jpg", type="jpeg", quality=40)
    ok("portal · the ticket panel has 'Hand over to another department…' under Reassign: the departments with their people and levels, and what a hand-over means",
       "hand over to another department" in intro and [g[0] for g in groups] == ["QA test team"] and any("QA-DIRECTOR (TEST) (9012) · Level 1" in o for o in groups[0][1]) and not any("(9011)" in o for o in groups[0][1])
       and "That department becomes the owner" in hint and "QA-MANAGER (TEST)" in with0, (groups, hint, with0))
    await pg.click(T("tk-desk-hand-over"))
    await pg.locator(T("tk-desk-msg")).first.wait_for(timeout=60000)
    ok("portal · 'Hand over' without picking anyone → asked to pick; nothing moves", "Pick the department and the person" in await txt(pg, "tk-desk-msg") and tk(A).get("assigned_to") == "9011" and not asked, await txt(pg, "tk-desk-msg"))
    await pg.fill(T("tk-desk-note"), NOTE)
    await pg.select_option(T("tk-desk-ho"), "9012")
    await pg.click(T("tk-desk-hand-over"))
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && e.innerText.includes('Handed over to'); }", arg=T("tk-desk-msg"), timeout=90000)
    msg, with1, t = await txt(pg, "tk-desk-msg"), await txt(pg, "tk-desk-waiting"), tk(A)
    log = db.ticket_activity.find_one({"ticket_id": A, "action": "handed_over"}, sort=[("created_at", -1)]) or {}
    await pg.screenshot(path="/tmp/ui649_done.jpg", type="jpeg", quality=40)
    ok("portal · pick the person, type a note, Hand over (asked to confirm) → the panel says to whom and now shows the ticket waiting with them; the ticket is theirs, under their department, with the note in its activity",
       len(asked) == 1 and "Hand this ticket over to QA-DIRECTOR (TEST) (QA test team)?" in asked[0] and msg == "Handed over to QA-DIRECTOR (TEST) (QA test team) — they have been told" and "QA-DIRECTOR (TEST)" in with1
       and (t.get("assigned_to"), t.get("status"), t.get("category"), t.get("escalation_level"), t.get("department")) == ("9012", "assigned", "qa_test", 1, "QA test team")
       and log.get("performed_by") == "9001" and str(log.get("details")).upper() == f"Handed over from QA-MANAGER (TEST) to QA-DIRECTOR (TEST) (QA test team): {NOTE}".upper(), (asked, msg, with1, log.get("details")))   # the portal types in capitals
    after = await pg.evaluate("[...document.querySelectorAll('#tk-desk-ho option')].map(o => o.value)")
    ok("portal · the list no longer offers the new handler (the old one is back on it)", "9012" not in after and "9011" in after, after)
    for tid, why in ((C, "Hand over: Only open tickets can be handed over to another department"), (D, "Hand over: Payment-mode corrections stay with the fixed IT owner")):
        await pg.evaluate(f"tkOpen('{tid}')")
        await pg.wait_for_function("(a) => { const e = document.querySelector(a[0]); return e && e.innerText.includes(a[1]); }", arg=[T("tk-desk-id"), tid], timeout=60000)
        await pg.locator(T("tk-desk-hand-over-why")).first.wait_for(timeout=60000)
        ok(f"portal · {'a closed ticket' if tid == C else 'a payment-mode correction'}: no hand-over box — the reason is shown instead", await txt(pg, "tk-desk-hand-over-why") == why
           and not await pg.locator(T("tk-desk-ho")).count(), await txt(pg, "tk-desk-hand-over-why"))
    await ctx.close()


async def main():
    routing0 = list(db.ticket_routing_settings.find({}, {"_id": 0}))
    seed()
    errs = []
    try:
        await rule_part()
        api_part(login("9001"), login("9011"), login("9013"))
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await portal_part(b, errs)
            finally:
                await b.close()
    finally:
        finish()
    ok("no page errors on the dashboard", not errs, errs[:3])
    real = db.notifications.count_documents({"reference_id": {"$in": TICKETS}, "created_at": {"$gte": START.replace(tzinfo=None)}, "recipient_employee_id": {"$not": {"$regex": "^90\\d\\d$"}}})
    ok("left behind: the QA tickets closed; the routing levels untouched; no real person was told about a QA ticket",
       not db.tickets.count_documents({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "closed"}}) and list(db.ticket_routing_settings.find({}, {"_id": 0})) == routing0 and real == 0, real)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
