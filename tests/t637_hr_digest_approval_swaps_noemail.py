"""pt.637 — (1) HR morning summary: every leave request needing HR's decision in ONE e-mail + one short app note at 10:00 UAE, no
note per request any more. (2) Ticket check on approval: the approver's list and approval screen carry the ticket date warning HR
sees; 'Approve anyway' is confirmed when HR's setting asks for it; an approval despite the warning is kept for HR. (3) Monthly
frequent-swapper note (1st, 10:00 UAE): store managers + Store Directors for their store(s), HR for all — app note + WhatsApp +
e-mail. (4) Staff without an e-mail: list for HR on Password Progress, add the address there and the codes go by e-mail.
QA only: 9001 Super Admin (HR rights), 9011 manager of HAMDAN (approver), 9012 Store Director, 9013 employee. Contact details are
typed for QA accounts for the run and put back; the reminder settings are put back; QA leaves (2031) end cancelled; QA swaps
DRS-QA637-* (05/2031 + 06/2031) are kept and end parked ('qa_parked'). Summaries, reminders and swap notes run in-process for QA
accounts only (`test_only=True`). THE SUITE DELETES NOTHING and writes to no real person. The preview never sends (SAFETY_MODE).
Run:  nohup python3 /app/tests/t637_hr_digest_approval_swaps_noemail.py > /tmp/t637.log 2>&1 &   (~5 min; alone)."""
import asyncio
import json
import re
import sys
from datetime import datetime, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t634_leave_docs_my_duty_friday as t4  # noqa: E402
import t636_codes_limits_tickets_swaps as t6  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/637_", u.ok
API = BASE + "/api"
get, post, put, up, act, detail, PNG = t4.get, t4.post, t4.put, t4.up, t4.act, t4.detail, t4.PNG
QA, D, CFG, REPORT, CONTACT, MOB, START, STAMP, UAE_TODAY = t6.QA, t6.D, t6.CFG, t6.REPORT, t6.CONTACT, t6.MOB, t6.START, t6.STAMP, t6.UAE_TODAY
bells, last_bell, contact, mail, file_of, wait_read, row_of = t6.bells, t6.last_bell, t6.contact, t6.mail, t6.file_of, t6.wait_read, t6.row_of
LA, LB, LC = "LV-QA637-A", "LV-QA637-B", "LV-QA637-C"
BASE_CFG = {"limit": 2, "after_limit": "keep", "manager_list": False, "manager_whatsapp": True, "manager_email": True}
WHO = t6.WHO
SWAPS = [  # id, branch, requester, colleague, day, status
    ("1", "HAMDAN", "9013", "9011", "2031-05-05", "approved"), ("2", "HAMDAN", "9013", "9011", "2031-05-12", "approved"), ("3", "HAMDAN", "9013", "9011", "2031-05-19", "approved"),
    ("4", "HAMDAN", "9012", "9013", "2031-05-21", "approved"), ("5", "HAMDAN", "9013", "9011", "2031-05-26", "rejected"), ("6", "QA637 STORE", "9012", "9001", "2031-05-06", "approved"),
    ("7", "QA637 STORE", "9012", "9001", "2031-05-13", "approved"), ("8", "QA637 STORE", "9012", "9001", "2031-05-20", "approved"), ("9", "HAMDAN", "9013", "9011", "2031-06-02", "approved")]


def dmy(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def travel_url(fid):
    return f"/leave/files/{fid}/travel-dates"


def ticket_leave(St, Ad, a, b, dep, ret):
    """An annual leave of 9013 with a (tiny, unreadable) ticket picture whose travel dates HR typed — no reader call needed."""
    lid = t6.send(St, "annual", a, b, [("ticket.png", PNG, "image/png")], reason="QA637 test request")
    fid = file_of(lid)["file_id"]
    wait_read(fid)
    r = put(travel_url(fid), Ad, {"departure": dep, "return_date": ret or ""})
    assert r.status_code == 200, (r.status_code, detail(r))
    return lid


# ───────────────────────── 1 · HR's one morning summary ─────────────────────────
async def digest_part(Ad, Mg, St):
    from routes import leave_doc_reminder as R
    from routes import leave_hr_digest as H
    put(CFG, Ad, BASE_CFG)
    db[H.SENT].update_many({"employee_id": {"$in": QA}, "key": {"$not": {"$regex": "#old"}}}, [{"$set": {"key": {"$concat": ["$key", "#old-", STAMP]}}}])   # earlier runs of this suite (same days)
    hr_qa = sorted(await R._hr_people(True))
    r0 = await H.send_hr_digest(D[1], test_only=True)
    ok("no request is waiting for HR: no summary is sent (no e-mail, no note)", r0 == {"day": D[1], "leaves": 0, "people": [], "skipped": "nothing waiting"} and hr_qa == ["9001"], (r0, hr_qa))

    t6.seed_leave(LA, "2031-07-09", "sick")     # sick fixtures stay before 01/08/2031 (t635)
    t6.seed_leave(LB, "2031-10-14", "annual")
    t6.seed_leave(LC, "2031-10-21", "annual")
    a = [up(St, "ticket.png", PNG, "image/png", leave_id=LC).status_code, post(f"/leave/{LC}/return-ticket", Ad, {"remind": True}).status_code]
    f0 = {e: bells(e, R.FLAG_KIND) for e in QA}
    r1 = await R.send_reminders(D[1], test_only=True)
    r2 = await R.send_reminders(D[2], test_only=True)
    ok("the reminder limit (2) is reached for three requests — two without their document, one whose asked return ticket is not there: flagged, and HR gets NO note per request any more",
       a == [200, 200] and r1["reminded"] == 3 and set(r2.get("flagged") or []) == {LA, LB, LC} and {e: bells(e, R.FLAG_KIND) for e in QA} == f0, (a, r1, r2))
    rows = await H.waiting(test_only=True)
    rep = get(REPORT, Ad, params={"docs": "flagged"}).json()
    ok("the summary lists exactly the requests the report shows as 'Needs HR decision' — who, the leave, what is still missing, reminders sent, since when, the approver",
       [x["leave_id"] for x in rows] == [LA, LB, LC] and {x["leave_id"] for x in rep["rows"]} == {LA, LB, LC} and rep["summary"]["needs_hr"] == 3
       and rows[0] == {"leave_id": LA, "employee_id": "9013", "employee_name": "QA-STAFF (TEST)", "branch": "AL QUOZ", "span": "sick leave 09/07/2031 → 09/07/2031", "start_date": "2031-07-09",
                       "missing": "Medical certificate", "reminders": 2, "flagged_day": UAE_TODAY.isoformat(), "approver_name": "QA-MANAGER (TEST)"}
       and rows[1]["missing"] == "Ticket or travel document" and rows[2]["missing"] == "Return ticket (asked by HR, not mandatory)", rows)

    r3 = await H.send_hr_digest(D[3], test_only=True)
    note = last_bell("9001", R.FLAG_KIND)
    ok("10:00 run: each HR person gets ONE short app note for all of them (HR has no e-mail on the profile here → app note only), nobody else gets anything",
       r3 == {"day": D[3], "leaves": 3, "people": [{"employee_id": "9001", "channels": ["app"]}]} and bells("9001", R.FLAG_KIND) == f0["9001"] + 1
       and all(bells(e, R.FLAG_KIND) == f0[e] for e in QA if e != "9001"), r3)
    ok("…the note: how many need a decision, who (with the leave), and where the list is",
       note.get("title") == "Leaves need HR decision" and str(note.get("message")) == (
           "3 leave requests need your decision — the document is still missing after the reminders: QA-STAFF (TEST) (sick leave 09/07/2031 → 09/07/2031); "
           "QA-STAFF (TEST) (annual leave 14/10/2031 → 14/10/2031); QA-STAFF (TEST) (annual leave 21/10/2031 → 21/10/2031). "
           "The full list is in the portal → Attendance Settings → Leave Documents → 'Needs HR decision'."), note.get("message"))
    r4 = await H.send_hr_digest(D[3], test_only=True)
    ok("once per HR person per day: a second run the same day sends nothing", r4["people"] == [] and r4["leaves"] == 3 and bells("9001", R.FLAG_KIND) == f0["9001"] + 1, r4)

    contact("9001", work_email=mail("9001"))
    c = [up(St, "certificate.png", PNG, "image/png", leave_id=LA).status_code, act(Mg, LB, "reject", "QA637 — not possible on these dates").status_code]
    r5 = await H.send_hr_digest(D[4], test_only=True)
    note = last_bell("9001", R.FLAG_KIND)
    left = await H.waiting(test_only=True)
    ok("next morning: the request whose certificate arrived and the one that was rejected are off the summary; with an e-mail on HR's profile it goes as ONE e-mail + the one app note",
       c == [200, 200] and r5 == {"day": D[4], "leaves": 1, "people": [{"employee_id": "9001", "channels": ["email", "app"]}]} and [x["leave_id"] for x in left] == [LC]
       and str(note.get("message")).startswith("1 leave request needs your decision — ") and "The full list is in your e-mail and in the portal" in str(note.get("message")), (c, r5, note.get("message")))
    cfg = await R.settings()
    html, subj = H.digest_mail("Qa-Admin", rows, cfg, D[3]), H.digest_subject(rows, D[3])
    ok("the e-mail: subject with the number and the day; one table row per request (employee + ID + store, leave, what is missing, reminders, since when, approver); what happens to the employee; where to decide",
       subj == f"[Nishka One] 3 leave requests need HR decision — {dmy(D[3])}" and H.digest_subject(left, D[4]) == f"[Nishka One] 1 leave request needs HR decision — {dmy(D[4])}"
       and html.count("<tr><td") == 3 and all(x in html for x in ("Hi Qa-Admin", "QA-STAFF (TEST)", "9013 · AL QUOZ", "sick leave 09/07/2031 → 09/07/2031", "Medical certificate", "Ticket or travel document",
                                                               "Return ticket (asked by HR, not mandatory)", "2 sent", dmy(UAE_TODAY.isoformat()), "QA-MANAGER (TEST)", "after 2 reminders or more",
                                                               "The employees are still reminded every day.", "Needs HR decision"))
       and "The employees are no longer reminded." in H.digest_mail("X", rows, {**cfg, "after_limit": "stop"}, D[3]), subj)
    src = open("/app/backend/routes/scheduled_jobs.py").read()
    ok("it runs from the server's own clock at 10:00 UAE (made up for up to 3 hours after a restart), once a day",
       [H.due(datetime(2031, 1, 6, 9, 59)), H.due(datetime(2031, 1, 6, 10, 0)), H.due(datetime(2031, 1, 6, 12, 59)), H.due(datetime(2031, 1, 6, 13, 0))] == [False, True, True, False]
       and R.HR_AT == (10, 0) and "await leave_hr_digest.tick()" in src and "await duty_swap_alert.tick()" in src and get(CFG, Ad).json().get("hr_time") == "10:00")
    ok("no real HR person was sent a summary by the QA runs", not db[H.SENT].count_documents({"employee_id": {"$nin": QA}, "at": {"$gte": START.isoformat() + "+00:00"}})
       and not db.notifications.count_documents({"notification_type": R.FLAG_KIND, "created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}}))
    contact("9001")


# ───────────────────────── 2 · the ticket date warning for the approver ─────────────────────────
async def approval_part(Ad, Mg, St):
    from routes import approval_adapters as AA
    L1 = ticket_leave(St, Ad, "2031-11-18", "2031-11-19", "2031-11-04", "2031-11-06")
    L2 = ticket_leave(St, Ad, "2031-12-02", "2031-12-04", "2031-12-02", "2031-12-04")
    L3 = ticket_leave(St, Ad, "2031-11-25", "2031-11-25", "2031-11-20", None)
    L4 = ticket_leave(St, Ad, "2031-11-27", "2031-11-27", "2031-11-27", "2031-12-05")
    L5 = ticket_leave(St, Ad, "2031-12-09", "2031-12-09", "2031-12-01", None)
    L6 = t6.send(St, "annual", "2031-12-16", "2031-12-16", [("ticket.png", PNG, "image/png")], reason="QA637 test request")
    wait_read(file_of(L6)["file_id"])
    w1, w2, w6 = t4.waiting(Mg, L1), t4.waiting(Mg, L2), t4.waiting(Mg, L6)
    ok("the approver's waiting list carries the ticket check HR sees: travel outside the leave = 'mismatch' with the reasons, and 'Approve anyway' is to be confirmed",
       w1["ticket_check"] == {"state": "mismatch", "departure": "2031-11-04", "return": "2031-11-06", "text": "Ticket: departs 04/11/2031, returns 06/11/2031",
                              "reasons": ["departure 04/11/2031 is 14 days before the leave starts", "return 06/11/2031 is before the leave starts"], "confirm": True}, w1.get("ticket_check"))
    ok("…a ticket inside the leave is 'ok' (nothing to confirm); a ticket that could not be read says so (nothing to confirm); HR sees the same on its list of all waiting requests",
       w2["ticket_check"]["state"] == "ok" and w2["ticket_check"]["confirm"] is False and w6["ticket_check"]["state"] == "unread" and w6["ticket_check"]["confirm"] is False
       and "by eye" in w6["ticket_check"]["text"] and t4.waiting(Ad, L1, eid="9001")["ticket_check"]["state"] == "mismatch", (w2["ticket_check"], w6["ticket_check"]))
    ok("the employee's own list still carries no ticket check", "ticket_check" not in (t4.mine(St, L1) or {"ticket_check": 1}))

    a = put(CFG, Ad, BASE_CFG).json()
    b = put(CFG, Ad, {**BASE_CFG, "approve_confirm": False}).json()
    wb = t4.waiting(Mg, L1)["ticket_check"]
    c = put(CFG, Ad, BASE_CFG).json()
    d = put(CFG, Ad, {**BASE_CFG, "approve_confirm": True}).json()
    e = put(CFG, Mg, {**BASE_CFG, "approve_confirm": False}).status_code
    hist = (db.leave_settings.find_one({"_id": "reminders"}) or {}).get("history") or [{}]
    ok("HR's setting 'the approving manager must confirm Approve anyway' (on to start with): switched off, the warning stays but nothing is to be confirmed; a save that does not name it leaves it as it is; "
       "only HR changes it (manager 403); the change is kept in the history",
       a["approve_confirm"] is True and b["approve_confirm"] is False and wb["state"] == "mismatch" and wb["confirm"] is False and c["approve_confirm"] is False and d["approve_confirm"] is True and e == 403
       and hist[-1]["from"]["approve_confirm"] is False and hist[-1]["to"]["approve_confirm"] is True, (a, b, wb, c, d, e))

    s1 = dict((await AA._l_sum(db.leave_requests.find_one({"leave_id": L1}, {"_id": 0}), ""))["rows"])
    s2 = dict((await AA._l_sum(db.leave_requests.find_one({"leave_id": L2}, {"_id": 0}), ""))["rows"])
    s6 = dict((await AA._l_sum(db.leave_requests.find_one({"leave_id": L6}, {"_id": 0}), ""))["rows"])
    ok("the approval page of the e-mail / WhatsApp link shows it too: 'Ticket dates: DIFFER from the leave — … Please check before you approve.' (or '… within the leave'; nothing for an unread ticket)",
       s1.get("Ticket dates") == "DIFFER from the leave — departure 04/11/2031 is 14 days before the leave starts; return 06/11/2031 is before the leave starts. Please check before you approve."
       and s2.get("Ticket dates") == "departs 02/12/2031, returns 04/12/2031 — within the leave" and "Ticket dates" not in s6, (s1.get("Ticket dates"), s2.get("Ticket dates")))

    r2 = act(Mg, L2, "approve")
    r3 = post(f"/leave/{L3}/action", Mg, {"action": "approve", "ticket_ack": True})
    await AA._l_act(db.leave_requests.find_one({"leave_id": L4}, {"_id": 0}), "9011", "approve")
    l2, l3, l4 = (db.leave_requests.find_one({"leave_id": x}) for x in (L2, L3, L4))
    ok("approving a leave whose ticket fits keeps nothing extra; approving one whose dates differ is never blocked and is kept for HR — who approved, when, the reasons, and that 'Approve anyway' was confirmed",
       r2.status_code == 200 and l2["status"] == "approved" and "ticket_warning" not in l2 and r3.status_code == 200 and l3["status"] == "approved"
       and {k: l3["ticket_warning"].get(k) for k in ("reasons", "departure", "return", "by", "by_name", "day", "confirmed", "via")} == {
           "reasons": ["departure 20/11/2031 is 5 days before the leave starts"], "departure": "2031-11-20", "return": None, "by": "9011", "by_name": "QA-MANAGER (TEST)",
           "day": UAE_TODAY.isoformat(), "confirmed": True, "via": "app"}, (r2.status_code, r3.status_code, l3.get("ticket_warning")))
    ok("…approved from the e-mail / WhatsApp approval page (where the warning is in the summary): kept as approved 'from the link'",
       l4["status"] == "approved" and l4["ticket_warning"]["via"] == "link" and l4["ticket_warning"]["confirmed"] is False
       and l4["ticket_warning"]["reasons"] == ["return 05/12/2031 is 8 days after the leave ends"], l4.get("ticket_warning"))
    rows = {x: row_of(Ad, x) for x in (L1, L2, L3, L4)}
    ok("Leave Documents report (HR): the approved-with-warning requests say who approved and how; a waiting or a fitting one has no such line",
       rows[L3]["ticket_warning"] == {"by_name": "QA-MANAGER (TEST)", "day": UAE_TODAY.isoformat(), "confirmed": True, "via": "app"} and rows[L4]["ticket_warning"]["via"] == "link"
       and rows[L1]["ticket_warning"] is None and rows[L2]["ticket_warning"] is None and rows[L3]["ticket_check"]["state"] == "mismatch", {k: v["ticket_warning"] for k, v in rows.items()})
    return L1, L5


# ───────────────────────── 3 · monthly frequent-swapper note ─────────────────────────
def swap_fixtures():
    for n, branch, a, b, day, st in SWAPS:
        db.duty_roster_swaps.replace_one({"swap_id": f"DRS-QA637-{n}"}, {
            "swap_id": f"DRS-QA637-{n}", "branch": branch, "requester": a, "requester_name": WHO[a], "colleague": b, "colleague_name": WHO[b], "my_date": day, "their_date": day,
            "roster_ids": ["DR-QA637"], "before": {"my_date": {a: "OFF", b: "OFF"}, "their_date": {a: "OFF", b: "OFF"}}, "after": {"my_date": {a: "OFF", b: "OFF"}, "their_date": {a: "OFF", b: "OFF"}},
            "reason": "QA637 monthly note fixture", "status": st, "requested_at": "2025-02-01T08:00:00+00:00", "trail": [{"step": "requested", "by": a, "name": WHO[a], "at": "2025-02-01T08:00:00+00:00"}], "qa": "t637"}, upsert=True)


async def swap_part():
    from routes import duty_swap_alert as A
    swap_fixtures()
    db[A.SENT].update_many({"employee_id": {"$in": QA}, "key": {"$not": {"$regex": "#old"}}}, [{"$set": {"key": {"$concat": ["$key", "#old-", STAMP]}}}])
    contact("9011", work_email=mail("9011"), official_mobile=MOB)
    by = await A.frequent_by_store("2031-05", test_only=True)
    ok("last month's frequent swappers per store: 3 or more approved swaps there (both people of a swap count; a rejected swap does not), most swaps first",
       {b: [(p["employee_id"], p["swaps"]) for p in ps] for b, ps in by.items()} == {"HAMDAN": [("9013", 4), ("9011", 3)], "QA637 STORE": [("9012", 3), ("9001", 3)]}, by)
    who = await A.recipients(list(by), test_only=True)
    ok("who gets the note: the store's manager and its Store Director for that store, HR for every store — not the employee", who == {"9011": ["HAMDAN"], "9012": ["HAMDAN"], "9001": ["HAMDAN", "QA637 STORE"]}, who)
    n0 = {e: bells(e, A.KIND) for e in QA}
    r = await A.send_frequent_notes("2031-05", test_only=True)
    notes = {x["employee_id"]: x for x in r["notes"]}
    m, d, h = last_bell("9011", A.KIND), last_bell("9012", A.KIND), last_bell("9001", A.KIND)
    one = "In May 2031, 2 people at HAMDAN swapped duty 3 or more times: QA-STAFF (TEST) (4 swaps), QA-MANAGER (TEST) (3 swaps). Details: Duty Roster → Swap summary."
    ok("the monthly note names the staff of the manager's own store with their number of swaps; the Store Director gets the same for the store",
       m.get("title") == "Frequent duty swaps — May 2031" and m.get("message") == one and d.get("message") == one and notes["9011"]["stores"] == ["HAMDAN"] and r["people"] == 4, (m.get("message"), r))
    ok("…HR gets one note covering every store",
       h.get("message") == ("In May 2031, 4 people swapped duty 3 or more times — HAMDAN: QA-STAFF (TEST) (4 swaps), QA-MANAGER (TEST) (3 swaps); "
                            "QA637 STORE: QA-DIRECTOR (TEST) (3 swaps), QA-ADMIN (TEST) (3 swaps). Details: Duty Roster → Swap summary.") and notes["9001"]["stores"] == ["HAMDAN", "QA637 STORE"], h.get("message"))
    ok("…sent as app note + WhatsApp + e-mail where the person has a mobile and an e-mail on the profile (app note only otherwise); one note per person, none for the employee",
       notes["9011"]["channels"] == ["app", "whatsapp", "email"] and notes["9012"]["channels"] == ["app"] and notes["9001"]["channels"] == ["app"] and set(notes) == {"9011", "9012", "9001"}
       and {e: bells(e, A.KIND) - n0[e] for e in QA} == {"9001": 1, "9011": 1, "9012": 1, "9013": 0}, r["notes"])
    html = A.note_mail("Qa-Manager", "2031-05", {"HAMDAN": by["HAMDAN"]})
    ok("…the e-mail lists the store with each person and their swaps", all(x in html for x in ("FREQUENT DUTY SWAPS · MAY 2031", "Hi Qa-Manager", "HAMDAN", "QA-STAFF (TEST)", "4 swaps", "QA-MANAGER (TEST)", "3 swaps",
                                                                                           "3 or more times in May 2031", "Swap summary")) and "QA637 STORE" not in html)
    r2 = await A.send_frequent_notes("2031-05", test_only=True)
    r3 = await A.send_frequent_notes("2031-06", test_only=True)
    ok("once per person per month: a second run sends nothing; a month in which nobody reached 3 swaps sends nothing at all",
       r2["notes"] == [] and r3 == {"month": "2031-06", "people": 0, "notes": [], "skipped": "nobody swapped 3 or more times"} and {e: bells(e, A.KIND) - n0[e] for e in QA}["9011"] == 1, (r2, r3))
    ok("it goes out on the 1st of the month at 10:00 UAE about the month before (made up until the 3rd after a stop), never later in the month",
       [A.due_month(datetime(2031, 6, 1, 9, 59)), A.due_month(datetime(2031, 6, 1, 10, 0)), A.due_month(datetime(2031, 6, 3, 23, 59)), A.due_month(datetime(2031, 6, 4, 0, 0)),
        A.due_month(datetime(2031, 6, 20, 12, 0)), A.due_month(datetime(2032, 1, 1, 10, 0))] == [None, "2031-05", "2031-05", None, None, "2031-12"] and A.month_name("2031-12") == "December 2031")
    real = await A.frequent_by_store("2031-05")
    ok("QA swaps never count for real stores, and no real person was sent a note by the QA runs", real == {} and not db[A.SENT].count_documents({"employee_id": {"$nin": QA}, "at": {"$gte": START.isoformat() + "+00:00"}})
       and not db.notifications.count_documents({"notification_type": A.KIND, "created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}}), real)
    contact("9011")


# ───────────────────────── 4 · staff without an e-mail ─────────────────────────
async def noemail_part(Ad, Mg, St):
    from helpers.security_alerts import EMAIL_TYPO_DOMAINS
    NE = "/signin-security/no-email"
    for e in QA:
        contact(e)
    contact("9012", official_mobile=MOB)
    d0 = get(NE, Ad).json()
    rows = {x["employee_id"]: x for x in d0["rows"]}
    test_ids = set(db.users.distinct("employee_id", {"is_test_account": True}))
    ok("HR's list of active staff with no e-mail on file: name, store, designation and where their sign-in code goes today (the WhatsApp number, or nowhere)",
       set(QA) <= set(rows) and d0["count"] == len(d0["rows"]) and d0["email_first"] is True and rows["9012"]["mobile"] == MOB and rows["9011"]["mobile"] == ""
       and d0["no_mobile"] == sum(1 for x in d0["rows"] if not x["mobile"]) and rows["9013"] == {"employee_id": "9013", "name": "QA-STAFF (TEST)", "branch": "AL QUOZ", "department": rows["9013"]["department"],
                                                                                         "designation": "SALES EXECUTIVE", "mobile": "", "mistyped": ""}, d0)
    ok("a QA viewer only ever sees QA accounts on it; the sign-in settings carry the same number", set(rows) <= test_ids and get("/signin-security", Ad).json().get("no_email") == d0["count"], sorted(rows))
    r = [get(NE, St).status_code, get(NE, Mg).status_code, requests.get(API + NE, timeout=60).status_code]
    ok("only HR / IT / administrators open it (employee 403, store manager 403, signed out 401)", r == [403, 403, 401], r)

    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    o1 = requests.post(API + "/auth/otp/request", json={"employee_id": "9012"}, timeout=60).json()
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    C = "/signin-security/contact/"
    bad = [put(C + "9012", Ad, {"email": "not-an-email"}).status_code, put(C + "9012", St, {"email": mail("9012")}).status_code, put(C + "041", Ad, {"email": "not-an-email"}).status_code]
    s = put(C + "9012", Ad, {"email": mail("9012")})
    o2 = requests.post(API + "/auth/otp/request", json={"employee_id": "9012"}, timeout=60).json()
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    d1 = get(NE, Ad).json()
    ok("HR types the e-mail for a person: saved on the profile, the person leaves the list, and their next sign-in code goes by e-mail instead of WhatsApp",
       o1.get("channel") == "whatsapp" and s.status_code == 200 and s.json()["email_used"] == mail("9012") and db.users.find_one({"employee_id": "9012"})["work_email"] == mail("9012")
       and o2.get("channel") == "email" and "9012" not in {x["employee_id"] for x in d1["rows"]} and d1["count"] == d0["count"] - 1 and get("/signin-security", Ad).json()["no_email"] == d0["count"] - 1,
       (o1.get("channel"), s.status_code, o2.get("channel"), d1["count"]))
    ok("an address that is not an e-mail is refused (400); an employee cannot save one (403); a QA account can never change a real person (404, nothing written)", bad == [400, 403, 404], bad)
    typo = f"qa637.9013@{next(iter(EMAIL_TYPO_DOMAINS))}"
    s2 = put(C + "9013", Ad, {"email": typo})
    row = next((x for x in get(NE, Ad).json()["rows"] if x["employee_id"] == "9013"), {})
    ok("an address with a mistyped domain is saved but does not count: the person stays on the list with 'looks mistyped: …'", s2.status_code == 200 and s2.json()["email_used"] == "" and row.get("mistyped") == typo, (s2.json(), row))
    return typo


# ───────────────────────── 5 · screens ─────────────────────────
async def app_screens(b, errs, Ad, L1, L5):
    ctx, pg = await u.app(b, "9011", errs)
    await pg.goto(f"{BASE}/attendance/team", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("team-tab-leaves"), timeout=120000)
    await pg.click(T("team-tab-leaves"))
    await pg.wait_for_selector(T(f"leave-ticket-flag-{L1}"), timeout=60000)
    await pg.locator(T(f"leave-ticket-flag-{L1}")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app_team.jpg", quality=40, type="jpeg")
    ok("app · Team → Leave Requests: a waiting request whose ticket dates differ is marked 'Ticket dates differ from the leave — check before approving'",
       await t4.txt(pg, f"leave-ticket-flag-{L1}") == "Ticket dates differ from the leave — check before approving" and await t4.n_of(pg, T(f"leave-ticket-flag-{L5}")) == 1)
    await pg.goto(f"{BASE}/attendance/approve/{L1}", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("ticket-check-card"), timeout=120000)
    await pg.locator(T("ticket-check-card")).scroll_into_view_if_needed()
    card = await t4.txt(pg, "ticket-check-card")
    await pg.screenshot(path=SS + "app_approve.jpg", quality=40, type="jpeg")
    ok("app · approval screen: a red 'Ticket dates differ from the leave' card above the buttons with the reasons, the ticket's dates and the leave's dates; Approve stays usable",
       await t4.txt(pg, "ticket-check-title") == "Ticket dates differ from the leave" and "Departure 04/11/2031 is 14 days before the leave starts" in await t4.txt(pg, "ticket-check-reason-0")
       and "Return 06/11/2031 is before the leave starts" in await t4.txt(pg, "ticket-check-reason-1") and "Ticket: departs 04/11/2031, returns 06/11/2031 · leave 18/11/2031 → 19/11/2031" in card
       and "You can still approve" in card and await pg.locator(T("approve-btn")).first.get_attribute("aria-disabled") != "true", card)
    await pg.locator(T("approve-btn")).first.click()
    await pg.wait_for_selector(T("confirm-sheet"), timeout=30000)
    sheet = [await t4.txt(pg, "confirm-sheet-title"), await t4.txt(pg, "confirm-sheet-lead"), await t4.txt(pg, "confirm-sheet-tail"), await t4.txt(pg, "confirm-sheet-ok"), await t4.txt(pg, "confirm-sheet-cancel")]
    await pg.screenshot(path=SS + "app_confirm.jpg", quality=40, type="jpeg")
    await pg.click(T("confirm-sheet-cancel"))
    await pg.wait_for_timeout(1500)
    ok("app · Approve asks first: 'Ticket dates differ from the leave' with the reasons and the buttons 'Go back' / 'Approve anyway'; 'Go back' approves nothing",
       sheet[0] == "Ticket dates differ from the leave" and sheet[1] == "Departure 04/11/2031 is 14 days before the leave starts; return 06/11/2031 is before the leave starts."
       and "Approve the leave anyway?" in sheet[2] and sheet[3:] == ["Approve anyway", "Go back"] and not await t4.n_of(pg, T("confirm-sheet"))
       and db.leave_requests.find_one({"leave_id": L1})["status"] == "pending", sheet)
    await pg.locator(T("approve-btn")).first.click()
    await pg.wait_for_selector(T("confirm-sheet-ok"), timeout=30000)
    await pg.click(T("confirm-sheet-ok"))
    for _ in range(60):
        if db.leave_requests.find_one({"leave_id": L1})["status"] == "approved":
            break
        await pg.wait_for_timeout(500)
    l1 = db.leave_requests.find_one({"leave_id": L1})
    ok("app · 'Approve anyway' approves the leave and it is kept that the manager confirmed the warning",
       l1["status"] == "approved" and l1.get("ticket_warning", {}).get("confirmed") is True and l1["ticket_warning"]["via"] == "app" and l1["ticket_warning"]["by"] == "9011", l1.get("ticket_warning"))
    put(CFG, Ad, {**BASE_CFG, "approve_confirm": False})
    await pg.goto(f"{BASE}/attendance/approve/{L5}", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("ticket-check-card"), timeout=120000)
    seen = await t4.txt(pg, "ticket-check-reason-0")
    await pg.locator(T("approve-btn")).first.click()
    for _ in range(60):
        if db.leave_requests.find_one({"leave_id": L5})["status"] == "approved":
            break
        await pg.wait_for_timeout(500)
    l5 = db.leave_requests.find_one({"leave_id": L5})
    put(CFG, Ad, {**BASE_CFG, "approve_confirm": True})
    ok("app · with HR's setting off the warning is still shown, and Approve approves as usual (no extra question) — kept as approved with the warning, not confirmed",
       "Departure 01/12/2031 is 8 days before the leave starts" in seen and l5["status"] == "approved" and l5.get("ticket_warning", {}).get("confirmed") is False and not await t4.n_of(pg, T("confirm-sheet")),
       (seen, l5.get("ticket_warning")))
    await ctx.close()


async def portal_screens(b, errs, Ad, L1, typo):
    from routes import leave_doc_reminder as R
    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_selector(T("nav-leave-documents"), state="attached", timeout=120000)
    await u.go(pg, "leave-documents", T("ld-table"))
    await pg.wait_for_selector(T(f"ld-tw-{L1}"), timeout=60000)
    await pg.locator(T(f"ld-tw-{L1}")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_report.jpg", quality=40, type="jpeg")
    ok("portal · Leave Documents: the approved leave whose ticket dates differ says 'Approved by … on … with this warning — confirmed “Approve anyway”'",
       await t4.txt(pg, f"ld-tw-{L1}") == f"Approved by QA-MANAGER (TEST) on {dmy(UAE_TODAY.isoformat())} with this warning — confirmed “Approve anyway”", await t4.txt(pg, f"ld-tw-{L1}"))
    await pg.click(T("ld-cfg-toggle"))
    now_txt, hr_txt = await t4.txt(pg, "ld-cfg-now"), await t4.txt(pg, "ld-cfg-hr")
    was = await pg.is_checked(T("ld-cfg-confirm"))
    await pg.uncheck(T("ld-cfg-confirm"))
    await pg.click(T("ld-cfg-save"))
    await pg.wait_for_function("() => document.querySelector(\"[data-testid='ld-msg']\").innerText.includes('Reminder settings saved')", timeout=60000)
    cfg = await R.settings()
    await pg.locator(T("ld-cfg-confirm")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_settings.jpg", quality=40, type="jpeg")
    put(CFG, Ad, {**BASE_CFG, "approve_confirm": True})
    ok("portal · Reminder settings: 'HR summary e-mail at 10:00' on the line, the explanation 'one e-mail and one app note at 10:00 … instead of a note for each request', "
       "and the switch 'The approving manager must confirm “Approve anyway”' (ticked) — unticked and saved it is stored",
       "HR summary e-mail at 10:00" in now_txt and "one e-mail and one app note at 10:00" in hr_txt and "instead of a note for each request" in hr_txt and was is True
       and cfg["approve_confirm"] is False and cfg["limit"] == 2 and not await pg.is_checked(T("ld-cfg-confirm")), (now_txt, hr_txt, cfg))

    await u.go(pg, "password-progress", T("pp-noemail-card"))
    await pg.wait_for_selector(T("pp-noemail-row-9013"), timeout=60000)
    await pg.locator(T("pp-noemail-card")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_noemail.jpg", quality=40, type="jpeg")
    n0, jump = await t4.txt(pg, "pp-noemail-count"), await t4.txt(pg, "pp-noemail-jump")
    ok("portal · Password Progress → 'Staff without an e-mail': how many, and per person where the code goes today — 'No mobile either — cannot get a code', or the mistyped address on file (ready to correct)",
       re.search(r"· \d+ (person|people)", n0) and re.match(r"^\d+ staff ha(s|ve) no e-mail on file — their sign-in codes still go by WhatsApp\. Show them ↓$", jump.strip())
       and "No mobile either — cannot get a code" in await t4.txt(pg, "pp-noemail-to-9011") and f"looks mistyped: {typo}" in await t4.txt(pg, "pp-noemail-typo-9013")
       and await pg.input_value(T("pp-noemail-input-9013")) == typo and not await t4.n_of(pg, T("pp-noemail-row-9012")) and "QA-STAFF (TEST)" in await t4.txt(pg, "pp-noemail-row-9013"), n0)
    await pg.fill(T("pp-noemail-input-9013"), "")
    await pg.click(T("pp-noemail-save-9013"))
    empty = await t4.txt(pg, "pp-noemail-msg")
    await pg.fill(T("pp-noemail-input-9013"), mail("9013"))
    await pg.click(T("pp-noemail-save-9013"))
    await pg.wait_for_selector(T("pp-noemail-saved"), timeout=60000)
    saved = await t4.txt(pg, "pp-noemail-saved")
    ok("portal · typing the address and Save: 'Saved ✓ …’s sign-in codes now go by e-mail to …', the person leaves the list and the count goes down (an empty box is not saved)",
       "Type the e-mail address first" in empty and saved == f"Saved ✓ QA-STAFF (TEST)’s sign-in codes now go by e-mail to {mail('9013')}" and not await t4.n_of(pg, T("pp-noemail-row-9013"))
       and await t4.n_of(pg, T("pp-noemail-row-9011")) == 1 and int(re.search(r"\d+", await t4.txt(pg, "pp-noemail-count")).group()) == int(re.search(r"\d+", n0).group()) - 1
       and db.users.find_one({"employee_id": "9013"})["work_email"] == mail("9013"), (empty, saved))
    await u.go(pg, "settings", T("signin-security-card"))
    await pg.wait_for_selector(T("ss-no-email"), timeout=60000)
    line = await t4.txt(pg, "ss-no-email")
    await pg.wait_for_function("() => !['lockout-fields', 'password-policy-fields', 'session-fields', 'doc-expiry-fields'].some(i => { const e = document.getElementById(i); return e && e.innerText.includes('Loading'); })", timeout=60000)
    await pg.wait_for_timeout(1500)
    await pg.click(T("ss-no-email-link"))
    await pg.wait_for_selector(T("pp-noemail-row-9011"), timeout=60000)
    await pg.wait_for_timeout(800)
    in_view = await pg.evaluate("() => { const r = document.querySelector(\"[data-testid='pp-noemail-card']\").getBoundingClientRect(); return r.top < window.innerHeight && r.bottom > 0; }")
    ok("portal · Settings → sign-in codes says how many active staff have no e-mail on file ('their codes still go by WhatsApp') with a link that opens the list",
       re.match(r"^\d+ active staff ha(s|ve) no e-mail on file — their codes still go by WhatsApp\. Show the list →$", line.strip()) is not None and in_view is True, (line, in_view))
    await ctx.close()


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    from routes import duty_swap_alert as A
    from routes import leave_doc_reminder as R
    from routes import leave_hr_digest as H
    from routes.otp_auth import _safety_mode
    assert _safety_mode(), "this suite only runs where nothing is really sent (SAFETY_MODE)"
    errs = []
    mgr0 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "manager_id": 1}).get("manager_id")
    contact0 = {e: {k: (db.users.find_one({"employee_id": e}) or {}).get(k) for k in CONTACT} for e in QA}
    cfg0 = db.leave_settings.find_one({"_id": "reminders"})
    real = lambda: (db.leave_requests.count_documents({"employee_id": {"$nin": QA}}), db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "ticket_warning": {"$exists": True}}),   # noqa: E731
                    db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "doc_reminder": {"$exists": True}}), db.leave_files.count_documents({"employee_id": {"$nin": QA}}),
                    db.duty_roster_swaps.count_documents({"qa": {"$nin": ["t635", "t636", "t637"]}}), db.login_otps.count_documents({"employee_id": {"$nin": QA}, "created_at": {"$gte": START}}),
                    json.dumps(list(db.users.find({"is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1, **{k: 1 for k in CONTACT}}).sort("employee_id", 1)), default=str))
    real0 = real()
    await t4.clean()
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})
    try:
        Ad, Mg, St = t4.login("9001"), t4.login("9011"), t4.login("9013")
        await digest_part(Ad, Mg, St)
        L1, L5 = await approval_part(Ad, Mg, St)
        await swap_part()
        typo = await noemail_part(Ad, Mg, St)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            for part in (lambda: app_screens(b, errs, Ad, L1, L5), lambda: portal_screens(b, errs, Ad, L1, typo)):
                try:
                    await part()
                except Exception as e:  # noqa: BLE001
                    ok("a screen part ran to the end", False, repr(e)[:600])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        told = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA},
                                                 "notification_type": {"$in": [R.KIND, R.FLAG_KIND, R.LIST_KIND, A.KIND, "leave_document_added", "leave_return_ticket_asked"]}})
        await t4.clean()
        for e, c in contact0.items():
            db.users.update_one({"employee_id": e}, {"$set": c})
        db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": mgr0}})
        if cfg0:
            db.leave_settings.replace_one({"_id": "reminders"}, cfg0)
        else:   # no saved settings before the run → the standard ones after it (the history of the QA changes stays)
            db.leave_settings.update_one({"_id": "reminders"}, {"$unset": {k: "" for k in R.CFG_DEFAULT}})
        db.duty_roster_swaps.update_many({"qa": "t637"}, {"$set": {"status": "qa_parked", "parked_at": datetime.now(timezone.utc).isoformat()}})   # out of every swap list, history and summary
        db.login_otps.update_many({"employee_id": {"$in": QA}, "used": False}, {"$set": {"used": True}})
        ok("clean-up: the QA leave requests are cancelled, the QA accounts' contact details, 9013's manager and the reminder settings are as before, the QA swaps are parked; "
           "no real person was summarised, noted, listed, reminded or changed",
           not db.leave_requests.count_documents({"employee_id": {"$in": QA}, "status": {"$in": ["pending", "approved"]}})
           and {e: {k: (db.users.find_one({"employee_id": e}) or {}).get(k) for k in CONTACT} for e in QA} == contact0 and db.users.find_one({"employee_id": "9013"})["manager_id"] == mgr0
           and (await R.settings()) == ({k: cfg0.get(k, v) for k, v in R.CFG_DEFAULT.items()} if cfg0 else R.CFG_DEFAULT)
           and not db.duty_roster_swaps.count_documents({"qa": "t637", "status": {"$ne": "qa_parked"}}) and told == 0 and real() == real0
           and not db[H.SENT].count_documents({"employee_id": {"$nin": QA}, "at": {"$gte": START.isoformat() + "+00:00"}}), (told, [a == b for a, b in zip(real(), real0)]))
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
