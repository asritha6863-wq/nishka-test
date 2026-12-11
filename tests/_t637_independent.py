"""pt.637 — INDEPENDENT verification (testing agent).
Checks the behaviours of pt.637 from outside: HR morning summary, ticket-check on approval,
monthly frequent-swapper note, staff without an e-mail. Uses the public API, a handful of
in-process calls (all QA-only / test_only=True) and a short portal screen check. Does not
re-run the author suite; models /app/tests/_t636_independent.py.
Rules: QA accounts only (9001/9011/9012/9013); no real person is written; nothing is
deleted; QA contact fields end as None; reminder settings end back to the original; QA
leaves end cancelled; DRS-QA637-* parked; no tick(); no send_* without test_only=True.
Run:  python3 /app/tests/_t637_independent.py   (~2 min; alone — do not overlap with t637)."""
import asyncio
import json
import sys
from datetime import datetime, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t634_leave_docs_my_duty_friday as t4  # noqa: E402
import t637_hr_digest_approval_swaps_noemail as t7  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, ok = u.db, u.BASE, u.T, u.FAILS, u.ok
API = BASE + "/api"
QA = ["9001", "9011", "9012", "9013"]
CONTACT = t7.CONTACT
MOB = "+971500000637"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
START = datetime.now(timezone.utc).replace(tzinfo=None)


def mail_of(eid):
    from helpers.email_settings import _ALLOWED_DOMAINS
    return f"qa637ind.{eid}@{sorted(_ALLOWED_DOMAINS)[0]}"


def clear_contacts(eid):
    db.users.update_one({"employee_id": eid}, {"$set": {k: None for k in CONTACT}})


async def api_tests():
    from routes import duty_swap_alert as A
    from routes import leave_doc_reminder as R
    from routes import leave_hr_digest as H
    from routes import leave_ticket_check as TC

    Ad, Mg, Dr, St = t4.login("9001"), t4.login("9011"), t4.login("9012"), t4.login("9013")

    # 1 · leave_hr_digest.due() — 10:00 UAE with 3h catch-up
    d = [H.due(datetime(2031, 6, 10, h, m)) for (h, m) in [(9, 59), (10, 0), (12, 59), (13, 0)]]
    ok("leave_hr_digest.due(): false before 10:00, true 10:00..12:59 UAE, false 13:00+",
       d == [False, True, True, False] and R.HR_AT == (10, 0), d)

    # 2 · duty_swap_alert.due_month() — only 1st 10:00 .. 3rd 23:59 UAE, previous month
    pts = [(datetime(2031, 6, 1, 9, 59), None), (datetime(2031, 6, 1, 10, 0), "2031-05"),
           (datetime(2031, 6, 3, 23, 59), "2031-05"), (datetime(2031, 6, 4, 0, 0), None),
           (datetime(2032, 1, 1, 10, 0), "2031-12"), (datetime(2031, 6, 15, 10, 0), None)]
    got = [A.due_month(x) for x, _ in pts]
    ok("duty_swap_alert.due_month(): previous month only on the 1st 10:00 .. 3rd 23:59 UAE",
       got == [y for _, y in pts] and A.month_name("2031-05") == "May 2031", got)

    # 3 · in-process send_hr_digest with no QA waiting → skipped, idempotent
    # Re-key any earlier QA rows so they don't block the 'skipped' check
    db[H.SENT].update_many({"employee_id": {"$in": QA}, "key": {"$not": {"$regex": "#old"}}},
                           [{"$set": {"key": {"$concat": ["$key", "#old-", STAMP]}}}])
    # Make sure no QA leaves are flagged right now (author suite cleans but be safe)
    r0 = await H.send_hr_digest("2031-06-10", test_only=True)
    ok("send_hr_digest(day, test_only=True) with nothing waiting → {leaves:0, people:[], skipped}",
       r0.get("leaves") == 0 and r0.get("people") == [] and r0.get("skipped") == "nothing waiting", r0)

    # 4 · waiting(test_only=True) returns a list (may be empty)
    rows = await H.waiting(test_only=True)
    ok("leave_hr_digest.waiting(test_only=True) returns a list and never raises",
       isinstance(rows, list), type(rows).__name__)

    # 5 · send_frequent_notes with no QA swap in a month nobody reached 3 → skipped
    r_no = await A.send_frequent_notes("2029-01", test_only=True)
    ok("send_frequent_notes(month, test_only=True): nobody reached 3 → {people:0, notes:[], skipped}",
       r_no.get("people") == 0 and r_no.get("notes") == [] and "skipped" in r_no, r_no)

    # 6 · frequent_by_store on a QA month without swaps returns {}
    byst = await A.frequent_by_store("2029-01", test_only=True)
    ok("frequent_by_store returns {} when nothing qualifies", byst == {}, byst)

    # 7 · GET /signin-security/no-email — permissions + shape
    NE = "/signin-security/no-email"
    r_ad = t4.get(NE, Ad)
    r_mg = t4.get(NE, Mg).status_code
    r_st = t4.get(NE, St).status_code
    r_an = requests.get(API + NE, timeout=60).status_code
    j = r_ad.json() if r_ad.status_code == 200 else {}
    shape_ok = (r_ad.status_code == 200 and set(["count", "no_mobile", "rows", "email_first"]) <= set(j.keys())
                and isinstance(j["rows"], list) and j["count"] == len(j["rows"])
                and all({"employee_id", "name", "branch", "designation", "mobile", "mistyped"} <= set(r)
                        for r in j["rows"]))
    test_ids = set(db.users.distinct("employee_id", {"is_test_account": True}))
    only_qa = all(r["employee_id"] in test_ids for r in j.get("rows", []))
    ok("/signin-security/no-email: HR 200 shape ok; QA viewer sees only test accounts; manager/employee 403; anon 401",
       shape_ok and only_qa and (r_mg, r_st, r_an) == (403, 403, 401),
       (r_ad.status_code, r_mg, r_st, r_an, len(j.get("rows", []))))

    # 8 · GET /signin-security carries no_email mirror
    sec = t4.get("/signin-security", Ad).json()
    ok("GET /signin-security carries 'no_email' equal to the list count",
       sec.get("no_email") == j.get("count"), (sec.get("no_email"), j.get("count")))

    # 9 · PUT /signin-security/contact — bad / forbidden / real-person guard
    C = "/signin-security/contact/"
    r_bad = t4.put(C + "9012", Ad, {"email": "not-an-email"}).status_code
    r_emp = t4.put(C + "9012", St, {"email": "qa@example.com"}).status_code
    # QA account cannot change a real person — use invalid address so nothing is written anyway
    r_real = t4.put(C + "041", Ad, {"email": "not-an-email"}).status_code
    ok("PUT /signin-security/contact: invalid e-mail 400; employee 403; QA → real person refused (404/403), nothing written",
       r_bad == 400 and r_emp == 403 and r_real in (403, 404)
       and not db.signin_contact_fixes.count_documents({"employee_id": "041", "at": {"$gte": START.isoformat()}}),
       (r_bad, r_emp, r_real))

    # 10 · GET /leave/doc-reminders/settings carries approve_confirm; PUT permissions / validation
    CFG = "/leave/doc-reminders/settings"
    cfg_now = t4.get(CFG, Ad).json()
    emp_get = t4.get(CFG, St).status_code
    mg_put = t4.put(CFG, Mg, {"approve_confirm": False}).status_code
    ok("GET /leave/doc-reminders/settings carries approve_confirm (bool); employee GET 403; manager PUT 403",
       "approve_confirm" in cfg_now and isinstance(cfg_now["approve_confirm"], bool)
       and emp_get == 403 and mg_put == 403, (cfg_now.get("approve_confirm"), emp_get, mg_put))

    # 11 · PUT with approve_confirm only leaves the other fields untouched
    before = {k: cfg_now.get(k) for k in ("limit", "after_limit", "manager_list", "manager_whatsapp", "manager_email")}
    flipped = not cfg_now["approve_confirm"]
    r_flip = t4.put(CFG, Ad, {"approve_confirm": flipped})
    after = r_flip.json() if r_flip.status_code == 200 else {}
    ok("PUT with only approve_confirm flips the switch and keeps the other fields exactly as they were",
       r_flip.status_code == 200 and after.get("approve_confirm") == flipped
       and {k: after.get(k) for k in before} == before, (r_flip.status_code, after.get("approve_confirm")))
    # put back
    t4.put(CFG, Ad, {"approve_confirm": cfg_now["approve_confirm"]})

    # 12 · PUT omitting approve_confirm does not change it
    cur = t4.get(CFG, Ad).json()["approve_confirm"]
    base = {"limit": 2, "after_limit": "keep", "manager_list": True, "manager_whatsapp": True, "manager_email": True}
    t4.put(CFG, Ad, base)
    now = t4.get(CFG, Ad).json()
    ok("PUT without approve_confirm leaves it unchanged (= 'omitted = unchanged')",
       now["approve_confirm"] == cur, (cur, now["approve_confirm"]))

    # 13 · leave_ticket_check.for_approver() stamps ticket_check {state, reasons, confirm, …} on rows
    lv = db.leave_requests.find_one({"employee_id": {"$nin": QA}, "status": "pending"}, {"_id": 0}) or {}
    row = {"leave_id": lv.get("leave_id", "LV-TEST-X"), "employee_id": lv.get("employee_id", "9013"),
           "leave_type": lv.get("leave_type", "annual"), "start_date": lv.get("start_date", "2031-11-18"),
           "end_date": lv.get("end_date", "2031-11-19"), "status": "pending"}
    rows_in = [row]
    await TC.for_approver(rows_in)
    tc = rows_in[0].get("ticket_check") or {}
    ok("leave_ticket_check.for_approver() stamps ticket_check with {state, confirm, …}",
       isinstance(tc, dict) and "state" in tc and "confirm" in tc
       and tc["state"] in ("none", "unread", "ok", "mismatch"),
       {k: tc.get(k) for k in ("state", "confirm")})

    # 14 · GET /leave/pending-approvals/<approver> carries ticket_check on each row
    pa = requests.get(API + "/leave/pending-approvals/9011", headers=Mg, timeout=60)
    reqs = pa.json().get("requests", []) if pa.status_code == 200 else []
    ok("/api/leave/pending-approvals/<approver_id>: 200 and every row carries 'ticket_check' (or empty list ok)",
       pa.status_code == 200 and all("ticket_check" in r for r in reqs),
       (pa.status_code, len(reqs)))

    # 15 · Approve a leave without any ticket warning still works (regression).
    # Use an emergency leave (document rule 'none' by default) → no ticket check, no ticket_ack needed.
    lid = t7.t6.send(St, "emergency", "2031-09-04", "2031-09-04", [], reason="QA637 IND no-ticket")
    r_app = requests.post(f"{API}/leave/{lid}/action", headers=Mg,
                           json={"action": "approve"}, timeout=60)
    st_db = (db.leave_requests.find_one({"leave_id": lid}) or {}).get("status")
    ok("regression: POST /leave/<id>/action {action:'approve'} without ticket_ack still approves when there is no ticket warning",
       r_app.status_code == 200 and st_db == "approved", (r_app.status_code, st_db))

    # 16 · Pending-approvals row of the approved leave is no longer pending (consistency)
    pa2 = requests.get(API + "/leave/pending-approvals/9011", headers=Mg, timeout=60).json().get("requests", [])
    ok("approved leave leaves the manager's waiting list",
       not any(r.get("leave_id") == lid for r in pa2), lid)

    # 17 · scheduled_jobs references the two tick() entry points (sanity, no call)
    src = open("/app/backend/routes/scheduled_jobs.py").read()
    ok("scheduled_jobs.scheduler_loop wires leave_hr_digest.tick() and duty_swap_alert.tick()",
       "leave_hr_digest" in src and "duty_swap_alert" in src
       and "tick()" in src, "ok")

    # 18 · No QA digest/swap-alert row ever landed on a real person during this run
    told = db.notifications.count_documents({
        "created_at": {"$gte": START},
        "recipient_employee_id": {"$nin": QA},
        "notification_type": {"$in": [R.FLAG_KIND, A.KIND]}})
    ok("no real person received a QA digest / swap-alert notification during this run", told == 0, told)


async def portal_check(errs):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        try:
            ctx, pg = await u.portal(b, "9001", errs)
            # Leave Documents: Reminder settings card with ld-cfg-confirm
            await pg.wait_for_selector(T("nav-leave-documents"), state="attached", timeout=120000)
            await u.go(pg, "leave-documents", T("ld-table"))
            await pg.click(T("ld-cfg-toggle"))
            has_confirm = await pg.locator(T("ld-cfg-confirm")).count() == 1
            has_save = await pg.locator(T("ld-cfg-save")).count() == 1
            ok("portal · leave-documents: Reminder settings card has 'ld-cfg-confirm' and 'ld-cfg-save'",
               has_confirm and has_save, (has_confirm, has_save))
            await ctx.close()

            # Password Progress: pp-noemail-card
            ctx, pg = await u.portal(b, "9001", errs)
            await u.go(pg, "password-progress", T("pp-noemail-card"))
            has_card = await pg.locator(T("pp-noemail-card")).count() == 1
            has_count = await pg.locator(T("pp-noemail-count")).count() == 1
            has_jump = await pg.locator(T("pp-noemail-jump")).count() == 1
            ok("portal · password-progress: pp-noemail-card with pp-noemail-count and pp-noemail-jump",
               has_card and has_count and has_jump, (has_card, has_count, has_jump))
            await ctx.close()

            # Settings: ss-no-email + ss-no-email-link
            ctx, pg = await u.portal(b, "9001", errs)
            await u.go(pg, "settings", T("signin-security-card"))
            await pg.wait_for_selector(T("ss-no-email"), timeout=60000)
            has_line = await pg.locator(T("ss-no-email")).count() == 1
            has_link = await pg.locator(T("ss-no-email-link")).count() == 1
            ok("portal · settings → sign-in card shows 'ss-no-email' with 'ss-no-email-link'",
               has_line and has_link, (has_line, has_link))
            await ctx.close()
        finally:
            await b.close()


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    from routes.otp_auth import _safety_mode
    assert _safety_mode(), "this suite only runs where nothing is really sent (SAFETY_MODE)"

    # snapshot settings + QA contacts + 9013 manager
    cfg0 = db.leave_settings.find_one({"_id": "reminders"})
    contact0 = {e: {k: (db.users.find_one({"employee_id": e}) or {}).get(k) for k in CONTACT} for e in QA}
    mgr0 = (db.users.find_one({"employee_id": "9013"}) or {}).get("manager_id")

    # QA setup: clear contacts, make 9011 the approver of 9013
    for e in QA:
        clear_contacts(e)
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})
    await t4.clean()

    errs = []
    try:
        await api_tests()
        try:
            await portal_check(errs)
        except Exception as e:  # noqa: BLE001
            ok("portal check ran", False, repr(e)[:400])
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        # cancel any pending QA leaves this run created
        await t4.clean()
        # restore contact fields
        for e, c in contact0.items():
            db.users.update_one({"employee_id": e}, {"$set": c})
        # restore 9013 manager
        db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": mgr0}})
        # restore reminder settings
        if cfg0:
            db.leave_settings.replace_one({"_id": "reminders"}, cfg0)
        else:
            from routes import leave_doc_reminder as R
            db.leave_settings.update_one({"_id": "reminders"}, {"$unset": {k: "" for k in R.CFG_DEFAULT}})
        # park any QA637 swaps the imports touched
        db.duty_roster_swaps.update_many({"qa": "t637"}, {"$set": {"status": "qa_parked"}})
        # Make sure no QA login_otps dangle
        db.login_otps.update_many({"employee_id": {"$in": QA}, "used": False}, {"$set": {"used": True}})
        ok("cleanup: contacts restored, 9013 manager restored, reminder settings restored, QA swaps parked, QA leaves cancelled",
           {e: {k: (db.users.find_one({"employee_id": e}) or {}).get(k) for k in CONTACT} for e in QA} == contact0
           and (db.users.find_one({"employee_id": "9013"}) or {}).get("manager_id") == mgr0
           and not db.duty_roster_swaps.count_documents({"qa": "t637", "status": {"$ne": "qa_parked"}})
           and not db.leave_requests.count_documents({"employee_id": {"$in": QA}, "status": {"$in": ["pending", "approved"]}}),
           ())
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
