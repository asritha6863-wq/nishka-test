"""pt.613 Expo web + portal — the planner picks the staff and sees a clash before saving, the training calendar (planner yes, handler no),
attendance finishes the ticket, an admin changes the planner in the portal (the unfinished ticket moves).
QA only: fixtures TKT-QA613-UI1 / UI2 (requester 9013 → handler 9011, QA stand-in planner 9012, QA admin 9001). Nothing is deleted."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import dotenv_values
from playwright.async_api import async_playwright
from pymongo import MongoClient

env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
PW, U1, U2, FAILS = env["QA_ADMIN_PASSWORD"], "TKT-QA613-UI1", "TKT-QA613-UI2", []
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
D1 = TODAY + timedelta(days=3)
PLAN = "Product training at the store, 10:00 to 13:00"
SS = "/tmp/613_"


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:500]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


def T(i):
    return f"[data-testid='{i}']"


def ddmm(d):
    return d.strftime("%d/%m/%Y")


def shown(d):
    return d.strftime("%a %d/%m/%Y")


def ticket(tid):
    return db.tickets.find_one({"ticket_id": tid}, {"_id": 0}) or {}


def seed(tid, n):
    now = datetime.now(timezone.utc)
    db.tickets.replace_one({"ticket_id": tid}, {
        "ticket_id": tid, "ticket_number": tid, "title": f"QA613 UI training {n}", "description": "qa — ignore", "category": "hr_admin", "routed_to_department": "HR Department",
        "department": "HR Department", "type_code": "HR007", "type_name": "Training request", "priority": "low", "status": "assigned", "store_id": "HAMDAN", "store_name": "HAMDAN", "created_by": "9013",
        "created_by_name": "QA-STAFF (TEST)", "assigned_to": "9011", "assigned_to_name": "QA-MANAGER (TEST)", "assigned_at": now, "created_at": now, "updated_at": now, "escalation_level": 1}, upsert=True)


def cleanup():
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": "", "qa_changes": ""}})
    db.tickets.update_many({"ticket_id": {"$in": [U1, U2]}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    db.notifications.update_many({"reference_id": {"$in": [U1, U2]}, "is_read": False}, {"$set": {"is_read": True}})
    db.notifications.update_many({"recipient_employee_id": {"$in": ["9011", "9012"]}, "notification_type": "ticket_training_planner", "is_read": False}, {"$set": {"is_read": True}})


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg._dlg, pg._errs = [], []
    pg.on("pageerror", lambda e: pg._errs.append(str(e)))

    async def on_dialog(d):
        pg._dlg.append(d.message)
        await d.accept()
    pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    return ctx, pg


async def open_ticket(pg, tid, sel):
    await pg.goto(BASE + f"/tickets/{tid}", wait_until="domcontentloaded")
    await pg.locator(T(sel)).first.wait_for(state="visible", timeout=90000)
    return lambda k: pg.locator(T(k))


async def text(loc):
    return (await loc.first.inner_text()).replace("\n", " ")


async def until(fn, secs=30):
    for _ in range(secs * 2):
        if fn():
            return True
        await asyncio.sleep(0.5)
    return False


async def add_staff(pg, box, q, eid):
    await pg.locator(T(f"{box}-search")).first.fill(q)
    await pg.locator(T(f"{box}-add-{eid}")).first.wait_for(timeout=30000)
    await pg.locator(T(f"{box}-add-{eid}")).first.click()


async def main():
    seed(U1, 1)
    seed(U2, 2)
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$set": {"qa_planner_id": "9012"}, "$unset": {"qa_changes": ""}}, upsert=True)
    tok = requests.post(f"{BASE}/api/login", json={"employee_id": "9011", "password": PW}, timeout=60).json()["access_token"]
    for t in (U1, U2):
        r = requests.post(f"{BASE}/api/tickets/{t}/training/escalate", json={"mode": "keep", "note": ""}, headers={"Authorization": f"Bearer {tok}"}, timeout=60)
        ok(f"fixture {t} escalated to the QA stand-in planner", r.status_code == 200 and ticket(t)["training"]["planner_id"] == "9012", r.text)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        errs = []

        # ── the planner: plan + staff + clash + calendar ──
        ctx, pg = await session(b, "9012")
        el = await open_ticket(pg, U2, "training-plan-open")
        await el("training-plan-open").first.click()
        await el("training-plan-form").first.wait_for(timeout=10000)
        await el("training-plan-date-input").first.fill(ddmm(D1))
        await el("training-plan-text").first.fill("Billing software class at HO")
        await el("training-plan-time-start").first.click()
        await el("training-plan-time-h-10").first.click()
        await el("training-plan-time-len-2").first.click()
        await el("training-plan-place").first.fill("HAMDAN")
        await pg.wait_for_timeout(1500)
        ok("no other training that day → no clash warning", await el("training-plan-clash").count() == 0)
        await el("training-plan-save").first.click()
        await el("training-plan-date").first.wait_for(timeout=30000)
        ok("a plan without staff is saved as before", ticket(U2)["training"]["plan"]["date"] == D1.isoformat() and await el("training-staff").count() == 0)

        el = await open_ticket(pg, U1, "training-plan-open")
        await el("training-plan-open").first.click()
        await el("training-plan-form").first.wait_for(timeout=10000)
        await el("training-plan-date-input").first.fill(ddmm(D1))
        try:
            await el("training-plan-clash").first.wait_for(timeout=20000)
        except Exception:  # noqa: BLE001
            pass
        clash = await text(el("training-plan-clash")) if await el("training-plan-clash").count() else ""
        ok("the form warns before saving: it overlaps another training of the same trainer", "Overlaps with QA613 UI training 2" in clash and "same trainer" in clash, clash)
        await el("training-plan-text").first.fill(PLAN)
        await el("training-plan-time-start").first.click()
        await el("training-plan-time-h-10").first.click()
        await el("training-plan-time-len-3").first.click()
        await el("training-plan-time-done").first.click()
        await el("training-plan-place").first.fill("HO training room")
        await add_staff(pg, "training-plan-staff", "qa-", "9013")
        await add_staff(pg, "training-plan-staff", "9001", "9001")
        found = await pg.locator("[data-testid^='training-plan-staff-add-']").count()
        ok("picked staff show as chips (name + ID); the search closes", await el("training-plan-staff-chip-9013").count() == 1 and "QA-ADMIN (TEST) #9001" in await text(el("training-plan-staff-chip-9001")) and found == 0, found)
        await pg.locator(T("training-plan-staff-search")).first.fill("qa-")
        await pg.wait_for_timeout(2500)
        ids = await pg.eval_on_selector_all("[data-testid^='training-plan-staff-add-']", "els => els.map(e => e.getAttribute('data-testid').split('-').pop())")
        ok("the search offers only QA accounts not yet picked", ids and set(ids) <= {"9011", "9012"}, ids)
        await pg.locator(T("training-plan-staff-search")).first.fill("")
        await pg.screenshot(path=SS + "plan_form.jpg", quality=40, type="jpeg")
        await el("training-plan-save").first.click()
        await el("training-staff").first.wait_for(timeout=30000)
        tr = ticket(U1)["training"]
        ok("saved: the card lists the staff to attend", tr["staff_ids"] == ["9013", "9001"] and "Staff to attend (2): QA-STAFF (TEST) #9013 · QA-ADMIN (TEST) #9001" in await text(el("training-staff"))
           and await text(el("training-plan-date")) == shown(D1), (tr.get("staff_ids"), await text(el("training-card"))))
        ok("before the training day there is no 'Mark attendance'", await el("training-attendance-open").count() == 0 and "Change the plan" in await text(el("training-plan-open")))
        await el("training-calendar-link").first.click()
        await pg.locator(T(f"training-cal-day-{D1.isoformat()}")).first.wait_for(timeout=60000)
        dayc = pg.locator(T(f"training-cal-day-{D1.isoformat()}"))
        dt = await text(dayc)
        ok("calendar: both trainings under that day, marked as a clash", shown(D1) in dt and "2 sessions overlap" in await text(pg.locator(T(f"training-cal-clash-{D1.isoformat()}")))
           and await dayc.locator(T(f"training-cal-item-{U1}")).count() == 1 and await dayc.locator(T(f"training-cal-item-{U2}")).count() == 1, dt)
        rowt = await text(pg.locator(T(f"training-cal-item-{U1}")))
        ok("a row shows the title, who asked, the store, the plan, the staff count and 'Planned'", all(x in rowt for x in ("QA613 UI training 1", "QA-STAFF (TEST)", "HAMDAN", PLAN, "2 staff"))
           and await text(pg.locator(T(f"training-cal-state-{U1}"))) == "Planned", rowt)
        await pg.screenshot(path=SS + "calendar.jpg", quality=40, type="jpeg")
        await pg.locator(T(f"training-cal-item-{U2}")).first.click()
        await pg.wait_for_url(f"**/tickets/{U2}", timeout=60000)
        await pg.locator(T("training-card") + ":visible").first.wait_for(timeout=60000)
        ok("a row opens its ticket", "Billing software class at HO" in await text(pg.locator(T("training-plan-note") + ":visible")), pg.url)
        await pg.goto(BASE + "/modules/tickets-hub", wait_until="domcontentloaded")
        await pg.locator(T("training-calendar-entry")).first.wait_for(timeout=90000)
        ok("Helpdesk shows 'Training calendar' to the planner", "Training calendar" in await text(pg.locator(T("training-calendar-entry"))))
        await pg.screenshot(path=SS + "hub_entry.jpg", quality=40, type="jpeg")

        # ── attendance on the training day ──
        db.tickets.update_one({"ticket_id": U1}, {"$set": {"training.plan.date": TODAY.isoformat()}})
        el = await open_ticket(pg, U1, "training-attendance-open")
        ok("on the training day: 'Mark attendance' next to 'Change the plan'", "Mark attendance" in await text(el("training-attendance-open")) and await el("training-plan-open").count() == 1)
        await el("training-attendance-open").first.click()
        await el("training-attendance-form").first.wait_for(timeout=10000)
        ok("the form lists the picked staff, nobody ticked yet", "0 OF 2" in (await text(el("training-attendance-form"))).upper() and await el("training-attend-9013").count() == 1 and await el("training-attend-9001").count() == 1)
        await el("training-attendance-save").first.click()
        ok("nobody ticked → told what to do", "Tick at least one person" in await text(el("training-attendance-error")) and not ticket(U1)["training"].get("attendance"))
        await el("training-attend-9013").first.click()
        ok("one ticked → 1 of 2", "1 OF 2" in (await text(el("training-attendance-form"))).upper())
        await pg.screenshot(path=SS + "attendance_form.jpg", quality=40, type="jpeg")
        await el("training-attendance-save").first.click()
        await el("training-attendance").first.wait_for(timeout=45000)
        t = ticket(U1)
        att = t["training"].get("attendance") or {}
        ok("asked to confirm, then saved: the ticket is finished with the record", any("Save the attendance and finish the ticket?" in d and "1 attended, 1 did not" in d for d in pg._dlg) and t["status"] == "pending_confirmation"
           and [x["employee_id"] for x in att.get("attended", [])] == ["9013"] and [x["employee_id"] for x in att.get("absent", [])] == ["9001"]
           and t.get("resolution_notes", "").startswith(f"Training held on {shown(TODAY)} — 1 attended of 2 invited"), (pg._dlg, t.get("status"), att, t.get("resolution_notes")))
        ok("the card shows who attended and who did not; no more buttons", "Attended (1 of 2 invited): QA-STAFF (TEST) #9013" in await text(el("training-attended")) and "Did not attend: QA-ADMIN (TEST) #9001" in await text(el("training-absent"))
           and [await el(k).count() for k in ("training-attendance-open", "training-plan-open", "training-staff")] == [0, 0, 0], await text(el("training-card")))
        await pg.screenshot(path=SS + "card_done.jpg", quality=40, type="jpeg")
        await pg.goto(BASE + "/tickets/training-calendar", wait_until="domcontentloaded")
        await pg.locator(T(f"training-cal-state-{U1}")).first.wait_for(timeout=60000)
        ok("calendar: today's training reads '1 of 2 attended'; the other day is no longer a clash", await text(pg.locator(T(f"training-cal-state-{U1}"))) == "1 of 2 attended"
           and "Today" in await text(pg.locator(T(f"training-cal-day-{TODAY.isoformat()}"))) and await pg.locator(T(f"training-cal-clash-{D1.isoformat()}")).count() == 0)
        errs += pg._errs
        await ctx.close()

        # ── the requester and the handler ──
        ctx, pg = await session(b, "9013")
        el = await open_ticket(pg, U1, "training-card")
        ok("requester: sees the attendance record on the ticket, no training buttons", "Attended (1 of 2 invited)" in await text(el("training-attended"))
           and [await el(k).count() for k in ("training-attendance-open", "training-plan-open", "training-calendar-link")] == [0, 0, 0])
        errs += pg._errs
        await ctx.close()
        ctx, pg = await session(b, "9011")
        await pg.goto(BASE + "/modules/tickets-hub", wait_until="domcontentloaded")
        await pg.get_by_text("My Tickets", exact=True).first.wait_for(timeout=90000)
        await pg.wait_for_timeout(4000)
        ok("handler: no 'Training calendar' in Helpdesk", await pg.locator(T("training-calendar-entry")).count() == 0)
        await pg.goto(BASE + "/tickets/training-calendar", wait_until="domcontentloaded")
        await pg.locator(T("training-cal-error")).first.wait_for(timeout=60000)
        ok("…and the page itself refuses her", "for the training planner, HR and admins" in await text(pg.locator(T("training-cal-error"))) and await pg.locator("[data-testid^='training-cal-item-']").count() == 0, await text(pg.locator(T("training-cal-error"))))
        el = await open_ticket(pg, U2, "training-card")
        ok("…on the ticket she sees the plan but no calendar link", await el("training-calendar-link").count() == 0 and await el("training-plan-date").count() == 1)
        errs += pg._errs
        await ctx.close()

        # ── portal: the admin picks another planner ──
        ctx = await b.new_context(viewport={"width": 1366, "height": 800})
        pg = await ctx.new_page()
        dlg = []

        async def on_dialog(d):
            dlg.append(d.message)
            await d.accept()
        pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector("#login-emp-id", state="visible", timeout=120000)
        await pg.fill("#login-emp-id", "9001")
        await pg.fill("#login-pwd", PW)
        await pg.click("#login-btn")
        await pg.wait_for_function("() => getComputedStyle(document.getElementById('main-app')).display !== 'none'", timeout=120000)
        await pg.evaluate("navigate('training-planner')")
        await pg.locator(T("tp-current-name")).first.wait_for(timeout=60000)
        page = await text(pg.locator(T("tp-page")))
        open_n = db.tickets.count_documents({"training.planner_id": "9012", "is_test": {"$ne": False}, "ticket_id": {"$regex": "^TKT-QA"}, "status": {"$nin": ["closed", "pending_confirmation", "resolved", "cancelled", "rejected"]}})
        ok("portal: the page names the planner, says it is the test stand-in and counts the unfinished tickets", await text(pg.locator(T("tp-current-name"))) == "QA-DIRECTOR (TEST)" and "this only changes the test stand-in" in page
           and f"{open_n} unfinished training ticket" in await text(pg.locator(T("tp-unfinished"))) and open_n >= 1, (page, open_n))
        opts = await pg.eval_on_selector_all("#tp-people option", "els => els.map(e => e.value)")
        ok("a QA admin is only offered QA accounts", opts and all(o.split(" — ")[0] in {"9001", "9011", "9012", "9013"} for o in opts), opts[:8])
        await pg.fill("#tp-pick", "nobody")
        await pg.click(T("tp-save"))
        ok("a name that is not on the list is refused", "Pick a person from the list" in await text(pg.locator(T("tp-msg"))) and not dlg)
        await pg.screenshot(path=SS + "portal_planner.jpg", quality=40, type="jpeg")
        await pg.fill("#tp-pick", "9011 — QA-MANAGER (TEST)")
        await pg.click(T("tp-save"))
        await until(lambda: ticket(U2)["training"]["planner_id"] == "9011", 40)
        await pg.wait_for_function("() => /now plans the trainings/.test(document.querySelector(\"[data-testid='tp-msg']\").textContent)", timeout=45000)
        st = db.helpdesk_engine_settings.find_one({"key": "training"}, {"_id": 0}) or {}
        ok("asked to confirm with the number that moves; saved", any("Make QA-MANAGER (TEST) the training planner?" in d and "will move from QA-DIRECTOR (TEST) to QA-MANAGER (TEST)" in d for d in dlg)
           and st.get("qa_planner_id") == "9011" and st.get("planner_id") is None and await text(pg.locator(T("tp-current-name"))) == "QA-MANAGER (TEST)", (dlg, st))
        ok("the unfinished ticket moved, the finished training stayed with the planner who held it", ticket(U2)["training"]["planner_id"] == "9011" and ticket(U1)["training"]["planner_id"] == "9012"
           and "moved over" in await text(pg.locator(T("tp-msg"))), await text(pg.locator(T("tp-msg"))))
        ok("the change is listed under 'Recent changes'", "QA-DIRECTOR (TEST) → QA-MANAGER (TEST)" in await text(pg.locator(T("tp-changes"))) and "QA-ADMIN (TEST)" in await text(pg.locator(T("tp-changes"))), await text(pg.locator(T("tp-changes"))))
        await pg.screenshot(path=SS + "portal_planner_saved.jpg", quality=40, type="jpeg")
        await ctx.close()
        ok("no page errors", not errs, errs[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    cleanup()
print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}", flush=True)
sys.exit(1 if FAILS else 0)
