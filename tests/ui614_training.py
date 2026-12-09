"""pt.614 Expo web + portal — time / place / trainer on the training plan and the 'truly overlaps' warning, feedback from the staff who
attended, rebooking the staff who missed (an upcoming training · a new follow-up), the monthly attendance report with Excel + PDF, and
the optional last name in Employee Management.
QA only: fixtures TKT-QA614-UI1..UI3 (requester 9013 → handler 9011, QA stand-in planner 9012, QA admin 9001). Nothing real is touched;
the QA employee 9013 keeps its name (its name parts are put back at the end)."""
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
PW, U1, U2, U3, FAILS = env["QA_ADMIN_PASSWORD"], "TKT-QA614-UI1", "TKT-QA614-UI2", "TKT-QA614-UI3", []
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
D1 = TODAY + timedelta(days=3)
PLAN = "Product training for the new sales staff"
SS = "/tmp/614_"
TOK = {}
START = datetime.utcnow() - timedelta(seconds=5)


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:600]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


def T(i):
    return f"[data-testid='{i}']"


def shown(d):
    return d.strftime("%a %d/%m/%Y")


def ticket(tid):
    return db.tickets.find_one({"ticket_id": tid}, {"_id": 0}) or {}


def call(eid, method, path, **kw):
    if eid not in TOK:
        TOK[eid] = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PW}, timeout=60).json()["access_token"]
    return requests.request(method, f"{BASE}/api{path}", headers={"Authorization": f"Bearer {TOK[eid]}"}, timeout=90, **kw)


def seed(tid, n):
    now = datetime.now(timezone.utc)
    db.tickets.replace_one({"ticket_id": tid}, {
        "ticket_id": tid, "ticket_number": tid, "title": f"QA614 UI training {n}", "description": "qa — ignore", "category": "hr_admin", "routed_to_department": "HR Department",
        "department": "HR Department", "type_code": "HR007", "type_name": "Training request", "priority": "low", "status": "assigned", "store_id": "HAMDAN", "store_name": "HAMDAN", "created_by": "9013",
        "created_by_name": "QA-STAFF (TEST)", "assigned_to": "9011", "assigned_to_name": "QA-MANAGER (TEST)", "assigned_at": now, "created_at": now, "updated_at": now, "escalation_level": 1}, upsert=True)


def cleanup():
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": "", "qa_changes": ""}})
    ids = [U1, U2, U3] + [t["ticket_id"] for t in db.tickets.find({"parent_ticket_id": {"$in": [U1, U2, U3]}}, {"ticket_id": 1})]
    db.tickets.update_many({"ticket_id": {"$in": ids}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    db.notifications.update_many({"reference_id": {"$in": ids}, "is_read": False}, {"$set": {"is_read": True}})
    db.users.update_one({"employee_id": "9013"}, {"$set": {"first_name": "QA-STAFF", "middle_name": None, "last_name": "(TEST)", "name": "QA-STAFF (TEST)"}})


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
    """Visible text without the icon-font glyphs."""
    return "".join(c for c in (await loc.first.inner_text()).replace("\n", " ") if not 0xE000 <= ord(c) <= 0xF8FF).strip()


async def until(fn, secs=30):
    for _ in range(secs * 2):
        if fn():
            return True
        await asyncio.sleep(0.5)
    return False


async def gone(loc, secs=15):
    for _ in range(secs * 2):
        if await loc.count() == 0:
            return True
        await asyncio.sleep(0.5)
    return False


async def main():
    for i, t in enumerate((U1, U2, U3), start=1):
        seed(t, i)
    # answers of an earlier run on these QA fixtures are set aside (re-keyed), never deleted
    db.training_feedback.update_many({"ticket_id": {"$in": [U1, U2, U3]}}, [{"$set": {"ticket_id": {"$concat": ["$ticket_id", "#old-", datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")]}}}])
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$set": {"qa_planner_id": "9012"}, "$unset": {"qa_changes": ""}}, upsert=True)
    for t in (U1, U2, U3):
        r = call("9011", "POST", f"/tickets/{t}/training/escalate", json={"mode": "keep", "note": ""})
        ok(f"fixture {t} escalated to the QA stand-in planner", r.status_code == 200, r.text)
    # U3: a finished training with one person who missed and one answer — prepared over the API
    r1 = call("9012", "POST", f"/tickets/{U3}/training/plan", json={"date": TODAY.isoformat(), "start": "09:00", "end": "10:00", "place": "KARAMA", "plan": "Billing software refresher", "staff": ["9013", "9011"]})
    r2 = call("9012", "POST", f"/tickets/{U3}/training/attendance", json={"attended": ["9013"]})
    r3 = call("9013", "POST", f"/tickets/{U3}/training/feedback", json={"stars": 4, "comment": "Clear and practical"})
    ok("fixture UI3: planned with time and place, attendance saved, one answer given", [r1.status_code, r2.status_code, r3.status_code] == [200, 200, 200], (r1.text[:200], r2.text[:200], r3.text[:200]))

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        errs = []

        # ── the planner: time, place, trainer and the overlap warning ──
        ctx, pg = await session(b, "9012")
        el = await open_ticket(pg, U2, "training-plan-open")
        await el("training-plan-open").first.click()
        await el("training-plan-form").first.wait_for(timeout=10000)
        await el("training-plan-date-input").first.fill(D1.strftime("%d/%m/%Y"))
        await el("training-plan-save").first.click()
        ok("a time is needed", "Pick the start and the end time" in await text(el("training-plan-error")))
        await el("training-plan-time-start").first.click()
        await el("training-plan-time-h-10").first.click()
        ok("tapping the hour sets the start; the length chips wait for it", await text(el("training-plan-time-start")) == "10:00 am" and await text(el("training-plan-time-end")) == "Ends")
        await el("training-plan-time-len-2").first.click()
        ok("'2 hours' sets the end", await text(el("training-plan-time-end")) == "12:00 pm", await text(el("training-plan-time-end")))
        await el("training-plan-time-done").first.click()
        await el("training-plan-save").first.click()
        ok("a place is needed", "Enter the place of the training" in await text(el("training-plan-error")))
        await el("training-plan-place").first.fill("ham")
        await el("training-plan-place-opt-0").first.wait_for(timeout=20000)
        ok("typing offers the matching store", await text(el("training-plan-place-opt-0")) == "HAMDAN", await text(el("training-plan-place-opt-0")))
        await el("training-plan-place-opt-0").first.click()
        await el("training-plan-text").first.fill("Billing software class")
        await pg.screenshot(path=SS + "plan_form_time.jpg", quality=40, type="jpeg")
        await el("training-plan-save").first.click()
        await el("training-plan-when").first.wait_for(timeout=30000)
        pl = ticket(U2)["training"]["plan"]
        ok("saved: the card shows day, time and place", (pl["start"], pl["end"], pl["place"], pl["trainer"]) == ("10:00", "12:00", "HAMDAN", None) and await text(el("training-plan-date")) == shown(D1)
           and await text(el("training-plan-when")) == "10:00 am – 12:00 pm · HAMDAN", (pl, await text(el("training-plan-when"))))

        el = await open_ticket(pg, U1, "training-plan-open")
        await el("training-plan-open").first.click()
        await el("training-plan-form").first.wait_for(timeout=10000)
        await el("training-plan-date-input").first.fill(D1.strftime("%d/%m/%Y"))
        await el("training-plan-time-start").first.click()
        await el("training-plan-time-h-11").first.click()
        await el("training-plan-time-m-30").first.click()
        await el("training-plan-time-end").first.click()
        await el("training-plan-time-h-1").first.click()
        await el("training-plan-time-done").first.click()
        ok("start and end picked by hand: 11:30 am to 1:00 pm", await text(el("training-plan-time-start")) == "11:30 am" and await text(el("training-plan-time-end")) == "1:00 pm",
           (await text(el("training-plan-time-start")), await text(el("training-plan-time-end"))))
        await el("training-plan-place").first.fill("HO training room")
        await el("training-plan-clash").first.wait_for(timeout=20000)
        clash = await text(el("training-plan-clash"))
        ok("same trainer, overlapping time, another place → warned before saving", "Overlaps with QA614 UI training 2 (10:00 am – 12:00 pm at HAMDAN · QA-DIRECTOR (TEST)) — same trainer" in clash, clash)
        await el("training-plan-trainer-search").first.fill("9001")
        await el("training-plan-trainer-add-9001").first.wait_for(timeout=30000)
        await el("training-plan-trainer-add-9001").first.click()
        await el("training-plan-others").first.wait_for(timeout=20000)
        ok("another trainer at another place → no warning, only a note", await gone(el("training-plan-clash")) and "1 other training that day — no overlap" in await text(el("training-plan-others"))
           and "QA-ADMIN (TEST) #9001" in await text(el("training-plan-trainer-chip-9001")), await text(el("training-plan-others")))
        await el("training-plan-place").first.fill("hamdan")
        await el("training-plan-clash").first.wait_for(timeout=20000)
        ok("another trainer at the SAME place → warned (same place)", "— same place" in await text(el("training-plan-clash")), await text(el("training-plan-clash")))
        await pg.screenshot(path=SS + "plan_form_clash.jpg", quality=40, type="jpeg")
        await el("training-plan-place").first.fill("HO training room")
        await el("training-plan-others").first.wait_for(timeout=20000)
        await el("training-plan-text").first.fill(PLAN)
        for eid in ("9013", "9011"):
            await el("training-plan-staff-search").first.fill(eid)
            await el(f"training-plan-staff-add-{eid}").first.wait_for(timeout=30000)
            await el(f"training-plan-staff-add-{eid}").first.click()
        await el("training-plan-save").first.click()
        await el("training-plan-when").first.wait_for(timeout=30000)
        pl = ticket(U1)["training"]["plan"]
        ok("saved with the other trainer: on the card and on the plan", (pl["start"], pl["end"], pl["place"], pl["trainer"]) == ("11:30", "13:00", "HO training room", {"employee_id": "9001", "name": "QA-ADMIN (TEST)"})
           and await text(el("training-plan-when")) == "11:30 am – 1:00 pm · HO training room · Trainer: QA-ADMIN (TEST)", (pl, await text(el("training-plan-when"))))
        await pg.goto(BASE + "/tickets/training-calendar", wait_until="domcontentloaded")
        await pg.locator(T(f"training-cal-item-{U1}")).first.wait_for(timeout=60000)
        row = await text(pg.locator(T(f"training-cal-item-{U1}")))
        ok("calendar: both that day, in time order, no overlap marked", await pg.locator(T(f"training-cal-clash-{D1.isoformat()}")).count() == 0 and await pg.locator(T(f"training-cal-overlap-{U1}")).count() == 0
           and await text(pg.locator(T(f"training-cal-when-{U1}"))) == "11:30 am – 1:00 pm · HO training room" and await text(pg.locator(T(f"training-cal-when-{U2}"))) == "10:00 am – 12:00 pm · HAMDAN"
           and "Trainer: QA-ADMIN" in row, row)
        ids = await pg.eval_on_selector_all(f"[data-testid='training-cal-day-{D1.isoformat()}'] [data-testid^='training-cal-item-']", "els => els.map(e => e.getAttribute('data-testid').replace('training-cal-item-', ''))")
        ok("…the earlier session comes first", [i for i in ids if i in (U1, U2)] == [U2, U1], ids)
        r = call("9012", "POST", f"/tickets/{U1}/training/plan", json={"date": D1.isoformat(), "start": "11:30", "end": "13:00", "place": "Hamdan", "trainer": "9001", "plan": PLAN, "staff": ["9013", "9011"]})
        await pg.goto(BASE + "/tickets/training-calendar", wait_until="domcontentloaded")
        await pg.locator(T(f"training-cal-clash-{D1.isoformat()}")).first.wait_for(timeout=60000)
        ok("calendar: moved into the same place → '2 sessions overlap', each row says why", r.status_code == 200 and "2 sessions overlap" in await text(pg.locator(T(f"training-cal-clash-{D1.isoformat()}")))
           and await text(pg.locator(T(f"training-cal-overlap-{U1}"))) == "Overlaps — same place" and await text(pg.locator(T(f"training-cal-overlap-{U2}"))) == "Overlaps — same place")
        await pg.screenshot(path=SS + "calendar.jpg", quality=40, type="jpeg")

        # ── attendance → feedback is asked, the planner can rebook ──
        db.tickets.update_one({"ticket_id": U1}, {"$set": {"training.plan.date": TODAY.isoformat()}})
        el = await open_ticket(pg, U1, "training-attendance-open")
        await el("training-attendance-open").first.click()
        await el("training-attend-9013").first.click()
        await el("training-attendance-save").first.click()
        await el("training-attendance").first.wait_for(timeout=45000)
        await el("training-feedback-summary").first.wait_for(timeout=30000)
        asked = db.notifications.count_documents({"recipient_employee_id": "9013", "reference_id": U1, "notification_type": "ticket_training_feedback", "created_at": {"$gte": START}})
        ok("attendance saved: the attendee is asked for feedback once; the planner sees '0 of 1 answered' and who is awaited", asked == 1 and (await text(el("training-feedback-summary"))).upper() == "FEEDBACK · 0 OF 1 ANSWERED"
           and "Not answered yet: QA-STAFF (TEST)" in await text(el("training-feedback-waiting")) and await el("training-feedback-form").count() == 0, (asked, await text(el("training-feedback"))))
        ok("the planner is offered to rebook the one who missed", await text(el("training-rebook-open")) == "Rebook the 1 who missed", await text(el("training-rebook-open")))
        await el("training-rebook-open").first.click()
        await el(f"training-rebook-to-{U2}").first.wait_for(timeout=30000)
        ok("the sheet names who missed and lists his trainings still to come + 'New follow-up training'", "QA-MANAGER (TEST) #9011" in await text(el("training-rebook-who"))
           and f"{shown(D1)} · 10:00 am – 12:00 pm · HAMDAN" in await text(el(f"training-rebook-to-{U2}")) and await el("training-rebook-new").count() == 1 and await el(f"training-rebook-to-{U1}").count() == 0)
        await pg.screenshot(path=SS + "rebook_sheet.jpg", quality=40, type="jpeg")
        await el(f"training-rebook-to-{U2}").first.click()
        await el("training-rebooked").first.wait_for(timeout=45000)
        t1, t2 = ticket(U1), ticket(U2)
        ok("one tap: he is on the other training's list, the card records it, the button is gone", [x["employee_id"] for x in t2["training"]["plan"]["staff"]] == ["9011"] and t1["training"]["rebooked"][0]["to"] == U2
           and f"Rebooked: QA-MANAGER (TEST) → {U2}" in await text(el("training-rebooked")) and await gone(el("training-rebook-open")) and any("Rebooked" in d or U2 in d for d in pg._dlg), (t1["training"].get("rebooked"), pg._dlg))
        told = db.notifications.find_one({"recipient_employee_id": "9011", "reference_id": U2, "notification_type": "ticket_training_invite"}, sort=[("created_at", -1)]) or {}
        ok("he is told the day, time and place", f"You are now expected at the training on {shown(D1)}, 10:00 am – 12:00 pm at HAMDAN" in (told.get("message") or ""), told.get("message"))

        el = await open_ticket(pg, U3, "training-rebook-open")
        ok("planner on a rated training: average, the name and the comment", (await text(el("training-feedback-summary"))).upper() == "FEEDBACK · 4 OF 5 · 1 OF 1 ANSWERED"
           and "QA-STAFF (TEST) #9013" in await text(el("training-feedback-row-9013")) and "Clear and practical" in await text(el("training-feedback-row-9013")) and await el("training-feedback-waiting").count() == 0,
           await text(el("training-feedback")))
        await pg.screenshot(path=SS + "feedback_planner.jpg", quality=40, type="jpeg")
        await el("training-rebook-open").first.click()
        await el("training-rebook-new").first.wait_for(timeout=30000)
        await el("training-rebook-new").first.click()
        await el("training-rebooked").first.wait_for(timeout=45000)
        fu = (ticket(U3)["training"].get("rebooked") or [{}])[0].get("to") or ""
        new = ticket(fu)
        ok("'New follow-up training': a new training ticket for him, with the planner, waiting for a plan", fu.startswith("TKT-QA-FU-") and new.get("title") == "Follow-up: QA614 UI training 3" and new.get("assigned_to") == "9012"
           and new["training"]["plan"] is None and new["training"]["rebook_staff"] == [{"employee_id": "9011", "name": "QA-MANAGER (TEST)"}] and f"→ {fu}" in await text(el("training-rebooked")), (fu, new.get("title")))
        el = await open_ticket(pg, fu, "training-plan-open")
        ok("the follow-up ticket says for whom it is", f"For the staff who missed {U3}: QA-MANAGER (TEST) #9011" in await text(el("training-follow-up-staff")), await text(el("training-card")))
        await el("training-plan-open").first.click()
        await el("training-plan-form").first.wait_for(timeout=10000)
        ok("…and its plan form already lists him", await el("training-plan-staff-chip-9011").count() == 1)
        await pg.goto(BASE + "/tickets/training-calendar", wait_until="domcontentloaded")
        await pg.locator(T(f"training-cal-item-{fu}")).first.wait_for(timeout=60000)
        ok("calendar: the follow-up waits for a date; finished trainings show the rating; nobody is left to rebook", await pg.locator(f"[data-testid='training-cal-waiting'] [data-testid='training-cal-item-{fu}']").count() == 1
           and await text(pg.locator(T(f"training-cal-rating-{U3}"))) == "★ 4 (1)" and await pg.locator(T(f"training-cal-missed-{U3}")).count() == 0 and await pg.locator(T(f"training-cal-missed-{U1}")).count() == 0)

        # ── the monthly attendance report ──
        await pg.locator(T("training-report-link") + ":visible").first.click()
        await pg.locator(T(f"training-report-item-{U1}") + ":visible").first.wait_for(timeout=60000)
        v = lambda k: pg.locator(T(k) + ":visible")  # noqa: E731
        ok("report: this month, with totals", await text(v("training-report-month")) == TODAY.strftime("%B %Y") and int(await text(v("training-report-count").locator("div").first)) >= 2
           and "%" in await text(v("training-report-rate")), (await text(v("training-report-month")), await text(v("training-report-totals"))))
        ok("…a training lists who attended and who missed, with where he was rebooked", "Attended (1 of 2)" in await text(v(f"training-report-attended-{U1}")) and "QA-STAFF (TEST)" in await text(v(f"training-report-certs-{U1}"))
           and f"Missed (1): QA-MANAGER (TEST) → {U2}" in await text(v(f"training-report-missed-{U1}")) and f"→ {fu}" in await text(v(f"training-report-missed-{U3}"))
           and "★4" in await text(v(f"training-report-certs-{U3}")) and "Trainer: QA-ADMIN (TEST)" in await text(v(f"training-report-item-{U1}")), await text(v(f"training-report-item-{U1}")))
        ok("…and the count per employee; Excel and PDF are offered", "missed" in await text(v("training-report-person-9011")) and await v("training-report-xlsx").count() == 1 and await v("training-report-pdf").count() == 1)
        await pg.screenshot(path=SS + "report.jpg", quality=40, type="jpeg")
        await v("training-report-prev").first.click()
        prev = (TODAY.replace(day=1) - timedelta(days=1)).strftime("%B %Y")
        await pg.wait_for_function("(m) => [...document.querySelectorAll(\"[data-testid='training-report-month']\")].some(e => e.textContent === m)", arg=prev, timeout=30000)
        ok("…the month can be changed", await pg.locator(T(f"training-report-item-{U1}") + ":visible").count() == 0)
        errs += pg._errs
        await ctx.close()
        month = TODAY.strftime("%Y-%m")
        tk = call("9012", "POST", "/auth/download-token", json={"path_prefix": "/api/"}).json().get("download_token")
        x = requests.get(f"{BASE}/api/tickets/training/report.xlsx", params={"month": month, "_tk": tk}, timeout=90)
        f = requests.get(f"{BASE}/api/tickets/training/report.pdf", params={"month": month, "_tk": tk}, timeout=90)
        ok("downloads open with the app's download link: a real Excel and a real PDF", x.status_code == 200 and x.content[:2] == b"PK" and f"Training_Attendance_{month}.xlsx" in x.headers.get("content-disposition", "")
           and f.status_code == 200 and f.content[:5] == b"%PDF-", (x.status_code, f.status_code, x.text[:120] if x.status_code != 200 else ""))
        codes = [call(e, "GET", "/tickets/training/report").status_code for e in ("9011", "9013")] + [requests.get(f"{BASE}/api/tickets/training/report", timeout=60).status_code]
        ok("the report is closed to the handler and the requester (403) and to nobody signed in (401)", codes == [403, 403, 401], codes)

        # ── the attendee gives feedback ──
        ctx, pg = await session(b, "9013")
        el = await open_ticket(pg, U1, "training-feedback-form")
        ok("attendee: 'How was the training?' on the ticket; no list of others, no rebook", "HOW WAS THE TRAINING?" in (await text(el("training-feedback-form"))).upper() and await el("training-feedback-list").count() == 0
           and await el("training-rebook-open").count() == 0)
        await el("training-feedback-send").first.click()
        ok("a star is needed", "Tap a star first" in await text(el("training-feedback-error")))
        await el("training-feedback-star-4").first.click()
        await el("training-feedback-comment").first.fill("Good examples, a bit fast at the end")
        await pg.screenshot(path=SS + "feedback_form.jpg", quality=40, type="jpeg")
        await el("training-feedback-send").first.click()
        await el("training-feedback-mine").first.wait_for(timeout=30000)
        row = db.training_feedback.find_one({"ticket_id": U1, "employee_id": "9013"}, {"_id": 0}) or {}
        ok("sent: 'Your feedback' with the comment", (row.get("stars"), row.get("comment")) == (4, "Good examples, a bit fast at the end") and "Good examples" in await text(el("training-feedback-mine")), row)
        await el("training-feedback-edit").first.click()
        await el("training-feedback-star-5").first.click()
        await el("training-feedback-send").first.click()
        ok("it can be changed", await until(lambda: (db.training_feedback.find_one({"ticket_id": U1, "employee_id": "9013"}) or {}).get("stars") == 5, 20) and db.training_feedback.count_documents({"ticket_id": U1}) == 1)
        fbk = call("9012", "GET", f"/tickets/{U1}").json()["ticket"]["training_state"]["feedback"]
        told = db.notifications.count_documents({"recipient_employee_id": "9012", "reference_id": U1, "notification_type": "ticket_training_feedback", "created_at": {"$gte": START}})
        ok("the planner now has the answer with the name, and was told that all are in", (fbk["answered"], fbk["asked"], fbk["average"], fbk["rows"][0]["name"], fbk["rows"][0]["stars"]) == (1, 1, 5.0, "QA-STAFF (TEST)", 5) and told == 1, (fbk, told))
        mine = call("9011", "GET", f"/tickets/{U1}").json()["ticket"]["training_state"]["feedback"]
        ok("someone who missed sees no feedback at all", mine is None, mine)
        errs += pg._errs
        await ctx.close()

        # ── portal: the last name is optional in Employee Management ──
        r = call("9001", "PUT", "/employees/9013/full", json={"first_name": "QA-STAFF (TEST)", "middle_name": None, "last_name": None})
        u = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "name": 1, "first_name": 1, "last_name": 1}) or {}
        ok("an employee is saved without a last name (the name stays as it reads)", r.status_code == 200 and u == {"name": "QA-STAFF (TEST)", "first_name": "QA-STAFF (TEST)", "last_name": None}, (r.status_code, r.text[:200], u))
        r = call("9001", "PUT", "/employees/9013/full", json={"first_name": ""})
        ok("…the first name stays mandatory", r.status_code == 400 and "First Name" in r.text and "Last Name" not in r.text, r.text[:200])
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
        await pg.evaluate("navigate('users')")
        await pg.wait_for_selector(T("emp-add-btn"), timeout=90000)
        await pg.click(T("emp-add-btn"))
        await pg.wait_for_selector("#emp-last_name", timeout=30000)
        label = "el => el.closest('.form-group').querySelector('label').textContent"
        ok("portal · new employee: 'Last Name' is not marked as required, 'First Name' is", await pg.eval_on_selector("#emp-last_name", label) == "Last Name" and await pg.eval_on_selector("#emp-first_name", label) == "First Name *")
        await pg.evaluate("submitCreateEmployee()")
        await until(lambda: bool(dlg), 10)
        ok("…saving an empty form asks for the first name, not for a last name", any("Please fill required fields" in d and "First Name" in d and "Last Name" not in d for d in dlg), dlg)
        await pg.screenshot(path=SS + "portal_create.jpg", quality=40, type="jpeg")
        await pg.evaluate("closeEmployeeModal()")
        await pg.evaluate("editEmployee('9013')")
        await pg.wait_for_selector("#edit-last_name", timeout=60000)
        ok("portal · edit: an employee without a last name opens with it empty (not filled from the name)", await pg.input_value("#edit-first_name") == "QA-STAFF (TEST)" and await pg.input_value("#edit-last_name") == ""
           and await pg.eval_on_selector("#edit-last_name", label) == "Last Name", (await pg.input_value("#edit-first_name"), await pg.input_value("#edit-last_name")))
        await ctx.close()
        ok("no page errors", not errs, errs[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    cleanup()
print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}", flush=True)
sys.exit(1 if FAILS else 0)
