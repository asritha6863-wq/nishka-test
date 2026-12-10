"""pt.635 — INDEPENDENT verification (testing agent).
Tests the behaviours from outside using the public API, in-process reminder calls (test_only=True),
and a brief portal screen check. QA accounts only (9001/9011/9012/9013), dates in 2031.
NEVER changes the role matrix, never deletes anything, cancels its own QA leaves at the end,
restores 9013.manager_id and 9012's user_rbac_overrides. Reminder runs always with test_only=True.
Run:  python3 /app/tests/_t635_independent.py  (~4 min, run alone — must not overlap with t635)."""
import asyncio
import io
import json
import sys
import zipfile
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t634_leave_docs_my_duty_friday as t4  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, FAILS, ok = u.db, u.BASE, u.FAILS, u.ok
API = BASE + "/api"
QA = ["9001", "9011", "9012", "9013"]
START = datetime.now(timezone.utc).replace(tzinfo=None)
UAE_TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
D0, D1, D2 = [(UAE_TODAY + timedelta(days=i)).isoformat() for i in range(3)]
PDF = t4.PDF
TICKET = [("ticket.pdf", PDF, "application/pdf")]
REPORT = "/leave/documents-report"


def login(e):
    return t4.login(e)


def ask_rt(h, lid, remind=True):
    return t4.post(f"/leave/{lid}/return-ticket", h, {"remind": remind})


def up_rt(h, lid):
    return requests.post(API + f"/leave/files?leave_id={lid}&kind=return_ticket", headers=h,
                         files={"file": ("rt.pdf", PDF, "application/pdf")}, timeout=120)


def send_leave(h, lt, day, with_ticket=True):
    ids = []
    if with_ticket:
        ids.append(t4.up(h, "ticket.pdf", PDF, "application/pdf").json()["file_id"])
    r = t4.ask(h, "9013", lt, day, ids=ids or None, reason="QA635IND test")
    assert r.status_code == 200, (r.status_code, t4.detail(r))
    return r.json()["leave_id"]


async def api_tests():
    Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")

    # 1. Module registry
    reg = next((m for m in t4.get("/modules-registry", Ad).json()["modules"] if m["key"] == "leave_documents"), {})
    ok("module registry has leave_documents (HR Management, actions view+export, default HR)",
       reg.get("label") == "Leave Documents Report" and reg.get("actions") == ["view", "export"]
       and reg.get("category") == "HR Management" and reg.get("default_roles") == ["hr"], reg)

    # 2. A pending QA leave with its ticket
    L1 = send_leave(St, "annual", "2031-08-04", True)

    # 3. Permissions on ask (employee/manager/director 403, no token 401, unknown 404)
    codes = [ask_rt(h, L1).status_code for h in (St, Mg, Dr)]
    anon = requests.post(API + f"/leave/{L1}/return-ticket", json={"remind": True}, timeout=60).status_code
    unknown = ask_rt(Ad, "LV-NOPE-NOT-A-LEAVE").status_code
    ok("ask return ticket: 9013/9011/9012 → 403; no token → 401; unknown leave → 404",
       codes == [403, 403, 403] and anon == 401 and unknown == 404, (codes, anon, unknown))

    # 4. Upload return ticket BEFORE HR asked → 400
    r_pre = up_rt(St, L1)
    ok("uploading return_ticket before HR asked is refused (400)",
       r_pre.status_code == 400 and "has not asked" in t4.detail(r_pre), (r_pre.status_code, t4.detail(r_pre)))

    # 5. HR asks with remind=True
    r_ask = ask_rt(Ad, L1, True)
    body = r_ask.json() if r_ask.status_code == 200 else {}
    saved = db.leave_requests.find_one({"leave_id": L1}).get("return_ticket") or {}
    ok("HR asks with remind=True: saved with asked_by=9001, remind=True, can_ask=False",
       r_ask.status_code == 200 and body.get("return_ticket", {}).get("asked") is True
       and body["return_ticket"]["remind"] is True and body["return_ticket"]["can_ask"] is False
       and saved.get("asked_by") == "9001", (r_ask.status_code, body, saved))

    # 6. Ask twice → 400
    r_twice = ask_rt(Ad, L1, False)
    ok("asking twice → 400 'already asked'",
       r_twice.status_code == 400 and "already asked" in t4.detail(r_twice), (r_twice.status_code, t4.detail(r_twice)))

    # 7. Employee uploads return_ticket
    r_up = up_rt(St, L1)
    ok("after HR asked, employee can upload return_ticket (kind=return_ticket)",
       r_up.status_code == 200 and r_up.json().get("kind") == "return_ticket", (r_up.status_code, r_up.json()))

    # 8. my leaves shows return_ticket block
    m = t4.mine(St, L1)
    ok("leave in my-requests carries return_ticket block with uploaded=True",
       m and m.get("return_ticket", {}).get("uploaded") is True
       and m["return_ticket"]["asked_by_name"] == "QA-ADMIN (TEST)", m.get("return_ticket"))

    # 9. Approval NOT blocked by missing return_ticket
    L2 = send_leave(St, "annual", "2031-08-05", True)
    r_ask2 = ask_rt(Ad, L2, False)
    r_appr = t4.act(Mg, L2, "approve")
    ok("return ticket NOT mandatory: an annual leave with its ticket attached and no return ticket CAN be approved",
       r_ask2.status_code == 200 and r_appr.status_code == 200
       and r_appr.json().get("status") == "approved", (r_ask2.status_code, r_appr.status_code, t4.detail(r_appr)))

    # 10. A decided request cannot be asked any more
    r_decided = ask_rt(Ad, L2, True)
    ok("asking on a decided (approved) leave → 400", r_decided.status_code == 400, r_decided.status_code)

    # 11. Return ticket is NOT the leave's own document
    L3 = send_leave(St, "unpaid", "2031-08-06", False)  # unpaid needs no document
    # replace with a bare annual leave (no ticket) via direct seed like t4.leave_doc
    LID_NODOC = "LV-QA635IND-NODOC"
    db.leave_requests.replace_one({"leave_id": LID_NODOC}, t4.leave_doc(LID_NODOC, "2031-08-07", "annual"), upsert=True)
    assert ask_rt(Ad, LID_NODOC, False).status_code == 200
    assert up_rt(St, LID_NODOC).status_code == 200
    w = t4.waiting(Mg, LID_NODOC)
    r_rej = t4.act(Mg, LID_NODOC, "approve")
    ok("annual leave whose only file is return_ticket still shows document.missing=True; approve refused (400)",
       w and w["document"]["missing"] is True and r_rej.status_code == 400
       and "No ticket or travel document is attached" in t4.detail(r_rej), (w and w.get("document"), r_rej.status_code))

    # 12. Reminder window (due)
    from routes import leave_doc_reminder as R
    due_vals = [R.due(datetime(2031, 3, 4, h, m)) for h, m in [(10, 59), (11, 0), (13, 59), (14, 0), (9, 0), (23, 0)]]
    ok("due() True only from 11:00 to 13:59 UAE",
       due_vals == [False, True, True, False, False, False] and R.REMIND_AT == (11, 0), due_vals)

    # 13. Reminder — same UAE day as ask: nothing reminded
    r_same = await R.send_reminders(D0, test_only=True)
    ok("reminder on the day the ticket was asked: nobody reminded",
       r_same["reminded"] == 0, r_same)

    # 14. Next day: L1 (upload done before approval? L1 has return_ticket uploaded → NOT reminded;
    #     LID_NODOC has return_ticket uploaded but document missing → reminded for document;
    #     L3 nothing asked, no doc needed → not reminded.
    n0 = db.notifications.count_documents({"recipient_employee_id": "9013",
                                           "notification_type": "leave_document_reminder",
                                           "created_at": {"$gte": START}})
    r_next = await R.send_reminders(D1, test_only=True)
    ids = {x["leave_id"]: (x["document"], x["return_ticket"]) for x in r_next["leaves"]}
    ok("next day: LID_NODOC reminded (document); L1 not reminded (return ticket uploaded); L3 not reminded (nothing asked, no doc needed)",
       LID_NODOC in ids and ids[LID_NODOC][0] is True and L1 not in ids and L3 not in ids, (ids, r_next["reminded"]))

    # 15. Second call same day sends nothing
    r_again = await R.send_reminders(D1, test_only=True)
    n_after = db.notifications.count_documents({"recipient_employee_id": "9013",
                                                "notification_type": "leave_document_reminder",
                                                "created_at": {"$gte": START}})
    ok("second call same day sends nothing", r_again["reminded"] == 0 and n_after == n0 + len(ids), (r_again, n0, n_after))

    # 16. Report access
    code_401 = requests.get(API + REPORT, timeout=60).status_code
    codes_403 = [t4.get(REPORT, h).status_code for h in (St, Mg, Dr)]
    r_ad = t4.get(REPORT, Ad)
    ok("report: no token 401; 9011/9012/9013 → 403; 9001 → 200",
       code_401 == 401 and codes_403 == [403, 403, 403] and r_ad.status_code == 200,
       (code_401, codes_403, r_ad.status_code))

    # 17. Data isolation: QA account sees only QA employees
    d = r_ad.json()
    ok("QA 9001 report lists only QA employees (data isolation)",
       d["can_export"] is True and d["can_ask"] is True and {r["employee_id"] for r in d["rows"]} <= set(QA)
       and d["total"] >= 1, (d["total"], {r["employee_id"] for r in d["rows"]}))

    # 18. Bad filters
    bad = [t4.get(REPORT, Ad, params=p).status_code
           for p in ({"date_from": "04/08/2031"}, {"docs": "everything"}, {"status": "open"}, {"leave_type": "maternity"})]
    ok("bad filters → 400", bad == [400, 400, 400, 400], bad)

    # 19. Exports as HR
    xl = t4.get(REPORT + "/export.xlsx", Ad, params={"date_from": "2031-08-01", "date_to": "2031-08-31"})
    zp = t4.get(REPORT + "/export.zip", Ad, params={"date_from": "2031-08-01", "date_to": "2031-08-31"})
    ok("HR can export Excel + ZIP",
       xl.status_code == 200 and "spreadsheetml" in xl.headers.get("content-type", "")
       and zp.status_code == 200 and zp.headers.get("content-type") == "application/zip"
       and "leave-documents.xlsx" in zipfile.ZipFile(io.BytesIO(zp.content)).namelist(),
       (xl.status_code, zp.status_code))

    # 20. ZIP with no documents → 400
    zp_none = t4.get(REPORT + "/export.zip", Ad, params={"docs": "none"})
    ok("ZIP with a list that has no document → 400",
       zp_none.status_code == 400 and "no document" in t4.detail(zp_none).lower(), (zp_none.status_code, t4.detail(zp_none)))

    # 21. Permission Center tick 9012 view-only
    p0 = (db.user_rbac_overrides.find_one({"employee_id": "9012"}, {"_id": 0}) or {}).get("permissions") or {}
    r_tick = t4.tick(Ad, "9012", {**p0, "leave_documents": ["view"]})
    held = t4.get("/users/9012/portal-access?requester_id=9012", Dr).json().get("held_actions", {}).get("leave_documents")
    seen = [t4.get(REPORT, Dr).status_code,
            t4.get(REPORT + "/export.xlsx", Dr).status_code,
            t4.get(REPORT + "/export.zip", Dr).status_code,
            ask_rt(Dr, L1).status_code]
    ok("tick view for 9012: report 200, xlsx 403, zip 403, ask_rt 403; held_actions=['view']",
       r_tick.status_code == 200 and held == ["view"] and seen == [200, 403, 403, 403]
       and t4.get(REPORT, Dr).json().get("can_export") is False, (held, seen))

    # 22. Add export tick
    t4.tick(Ad, "9012", {**p0, "leave_documents": ["view", "export"]})
    seen2 = [t4.get(REPORT + "/export.xlsx", Dr).status_code,
             t4.get(REPORT + "/export.zip", Dr, params={"date_from": "2031-08-01", "date_to": "2031-08-31"}).status_code]
    ok("tick view+export for 9012: xlsx 200, zip 200", seen2 == [200, 200], seen2)

    # 23. Untick → closes
    t4.tick(Ad, "9012", p0)
    after = [t4.get(REPORT, Dr).status_code, ask_rt(Dr, L1).status_code]
    ok("tick back to {}: report 403, ask_rt 403", after == [403, 403], after)

    # 24. Swap history — need the fixed QA rows
    from t635_leave_followups import swap_fixtures, SW
    shift = t4.get("/duty-roster/me?employee_id=9011", Mg).json()["shifts"][0]["shift_id"]
    swap_fixtures(shift)
    r_hist = t4.get("/duty-roster/swaps", St, params={"employee_id": "9013", "status": "history"})
    d_hist = r_hist.json()
    ids_hist = [s["swap_id"] for s in d_hist.get("swaps", [])]
    by = {s["swap_id"]: s for s in d_hist["swaps"]}
    ok("GET swaps?status=history: only decided swaps newest-first (A,B,C,D); E not listed",
       r_hist.status_code == 200 and ids_hist == [SW[k] for k in "ABCD"]
       and by[SW["A"]]["decision"]["step"] == "approved"
       and by[SW["A"]]["decision"]["by"] == "9012"
       and by[SW["B"]]["decision"]["reason"] == "QA635 not enough staff that day", (ids_hist, by.get(SW["A"], {}).get("decision")))

    r_open = t4.get("/duty-roster/swaps", St, params={"employee_id": "9013", "status": "pending"}).json()
    ok("status=pending returns only open ones (E) with decision null",
       [s["swap_id"] for s in r_open["swaps"]] == [SW["E"]] and r_open["swaps"][0]["decision"] is None,
       [s["swap_id"] for s in r_open["swaps"]])

    # 25. Someone else's history 403, no token 401
    other = t4.get("/duty-roster/swaps", St, params={"employee_id": "9011", "status": "history"}).status_code
    anon_sw = requests.get(API + "/duty-roster/swaps?employee_id=9013&status=history", timeout=60).status_code
    ok("someone else's history 403; no token 401", other == 403 and anon_sw == 401, (other, anon_sw))

    return p0


async def portal_check(errs):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        try:
            ctx, pg = await u.portal(b, "9001", errs)
            await pg.wait_for_selector(u.T("nav-leave-documents"), state="attached", timeout=120000)
            ok("portal · 9001 has nav-leave-documents", True)
            await u.go(pg, "leave-documents", u.T("ld-table"))
            has_table = await pg.locator(u.T("ld-table")).count() == 1
            has_excel = await pg.locator(u.T("ld-excel")).count() == 1
            has_zip = await pg.locator(u.T("ld-zip")).count() == 1
            ok("portal · leave-documents page opens with ld-table, ld-excel, ld-zip for HR",
               has_table and has_excel and has_zip, (has_table, has_excel, has_zip))
            await ctx.close()

            ctx, pg = await u.portal(b, "9012", errs)
            await pg.wait_for_timeout(3500)
            no_nav = await pg.locator(u.T("nav-leave-documents")).count()
            await pg.evaluate("navigate('leave-documents')")
            try:
                await pg.wait_for_selector(u.T("ld-denied"), timeout=20000)
                denied = True
            except Exception:  # noqa: BLE001
                denied = False
            ok("portal · 9012 (no tick) has no nav-leave-documents and gets ld-denied", no_nav == 0 and denied, (no_nav, denied))
            await ctx.close()
        finally:
            await b.close()


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")

    mgr0 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "manager_id": 1}).get("manager_id")
    rbac0 = {e: db.user_rbac_overrides.find_one({"employee_id": e}) for e in QA}
    real_before = (
        db.leave_requests.count_documents({"employee_id": {"$nin": QA}}),
        db.notifications.count_documents({"recipient_employee_id": {"$nin": QA},
                                          "notification_type": "leave_document_reminder"}),
    )
    await t4.clean()
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})
    errs = []
    try:
        await api_tests()
        try:
            await portal_check(errs)
        except Exception as e:  # noqa: BLE001
            ok("portal check ran", False, repr(e)[:400])
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        # Cancel the extra bare-seeded leave
        db.leave_requests.update_one({"leave_id": "LV-QA635IND-NODOC"},
                                     {"$set": {"status": "cancelled", "qa": "t635ind",
                                               "updated_at": datetime.now(timezone.utc)}})
        # Close open QA swap E created by fixtures
        now = datetime.now(timezone.utc).isoformat()
        db.duty_roster_swaps.update_one({"swap_id": "DRS-QA635E", "status": "pending_colleague"},
                                        {"$set": {"status": "cancelled", "cancelled_at": now},
                                         "$push": {"trail": {"step": "cancelled", "by": "9013",
                                                             "name": "QA-STAFF (TEST)", "at": now}}})
        await t4.clean()
        db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": mgr0}})
        for e, doc in rbac0.items():
            if doc:
                db.user_rbac_overrides.replace_one({"employee_id": e}, doc, upsert=True)
            else:
                db.user_rbac_overrides.update_one({"employee_id": e}, {"$set": {"permissions": {}}})
        real_after = (
            db.leave_requests.count_documents({"employee_id": {"$nin": QA}}),
            db.notifications.count_documents({"recipient_employee_id": {"$nin": QA},
                                              "notification_type": "leave_document_reminder"}),
        )
        ok("cleanup: QA pending leaves cancelled, manager_id restored, no real person touched",
           not db.leave_requests.count_documents({"employee_id": {"$in": QA}, "status": {"$in": ["pending", "approved"]}})
           and db.users.find_one({"employee_id": "9013"})["manager_id"] == mgr0
           and real_after == real_before, (real_before, real_after))
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
