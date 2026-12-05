"""pt.612 Expo web — training ticket: the handler escalates to the Learning & Development planner (keeps the ticket), the planner adds the
training date + plan, the requester sees it on the ticket and in My Tickets, the handler hands the ticket over later.
QA only: fixture TKT-QA612-UI (requester 9013 → handler 9011, QA stand-in planner 9001, store head 9012). Nothing is deleted."""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

from dotenv import dotenv_values
from playwright.async_api import async_playwright
from pymongo import MongoClient

env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
PW, TID, FAILS = env["QA_ADMIN_PASSWORD"], "TKT-QA612-UI", []
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
PLAN = "Product training at HO meeting room, 10:00 to 13:00, for the 3 new sales staff"
SS = "/tmp/612_"


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:400]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


def T(i):
    return f"[data-testid='{i}']"


def ddmm(d):
    return d.strftime("%d/%m/%Y")


def shown(d):
    return d.strftime("%a %d/%m/%Y")


def ticket():
    return db.tickets.find_one({"ticket_id": TID}, {"_id": 0}) or {}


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


async def open_ticket(pg, sel):
    await pg.goto(BASE + f"/tickets/{TID}", wait_until="domcontentloaded")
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


async def main():
    now = datetime.now(timezone.utc)
    db.tickets.replace_one({"ticket_id": TID}, {
        "ticket_id": TID, "ticket_number": TID, "title": "QA612 product training for new joiners", "description": "qa — ignore", "category": "hr_admin", "routed_to_department": "HR Department",
        "department": "HR Department", "type_code": "HR007", "type_name": "Training request", "priority": "low", "status": "assigned", "store_id": "HAMDAN", "store_name": "HAMDAN", "created_by": "9013",
        "created_by_name": "QA-STAFF (TEST)", "assigned_to": "9011", "assigned_to_name": "QA-MANAGER (TEST)", "assigned_at": now, "created_at": now, "updated_at": now, "escalation_level": 1}, upsert=True)
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$set": {"qa_planner_id": "9001"}}, upsert=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])

        ctx, pg = await session(b, "9011")
        el = await open_ticket(pg, "training-escalate-open")
        ok("handler: 'Escalate to <planner> — training' sits on the training ticket, next to the usual loop-in / hand-over", "Escalate to Qa-admin — training" in await text(el("training-escalate-open"))
           and await el("handoff-open").count() == 1 and await el("training-card").count() == 0, await text(el("training-escalate-open")))
        await el("training-escalate-open").first.click()
        await el("training-escalate-modal").first.wait_for(timeout=15000)
        await pg.wait_for_timeout(1500)   # the sheet slides in
        sheet = await text(el("training-escalate-modal"))
        ok("the sheet offers both ways and says who is told", "takes it over — you keep following" in sheet and "You keep the ticket" in sheet and "store head or manager" in sheet and "Escalate to Qa-admin" in await text(el("training-escalate-send")), sheet)
        box = await el("training-escalate-send").first.bounding_box()
        ok("the Escalate button is fully on the screen", box and box["y"] + box["height"] <= 844, box)
        await pg.screenshot(path=SS + "escalate_sheet.jpg", quality=40, type="jpeg")
        await el("training-mode-keep").first.click()
        await el("training-escalate-note").first.fill("3 new sales staff need product training")
        await el("training-escalate-send").first.click()
        await el("training-card").first.wait_for(timeout=30000)
        tr = ticket().get("training") or {}
        ok("escalated: the handler keeps the ticket, the planner is asked", tr.get("mode") == "keep" and tr.get("planner_id") == "9001" and ticket().get("assigned_to") == "9011" and any("Escalated" in d for d in pg._dlg), (tr, pg._dlg))
        ok("the card says who has it and that the plan is awaited", "QA-ADMIN (TEST)" in await text(el("training-with")) and "QA-MANAGER (TEST) keeps the ticket" in await text(el("training-with"))
           and "Waiting for Qa-admin" in await text(el("training-plan-waiting")) and "3 new sales staff" in await text(el("training-escalate-said")), await text(el("training-card")))
        loop = await text(el("training-loop"))
        ok("…and who is in the loop", "QA-STAFF (TEST) (Raised the ticket)" in loop and "QA-MANAGER (TEST) (Handler)" in loop and "QA-DIRECTOR (TEST) (Store head)" in loop, loop)
        ok("the handler can still hand it over later; she has no plan form; the button to escalate is gone", await el("training-handover-later").count() == 1 and await el("training-plan-open").count() == 0
           and await el("training-escalate-open").count() == 0 and await el("looped-in-9001").count() == 1)
        await pg.screenshot(path=SS + "card_waiting.jpg", quality=40, type="jpeg")
        errs = list(pg._errs)
        await ctx.close()

        ctx, pg = await session(b, "9001")
        el = await open_ticket(pg, "training-plan-open")
        ok("planner: 'Add the training date and plan'", "Add the training date and plan" in await text(el("training-plan-open")) and await el("training-handover-later").count() == 0)
        await el("training-plan-open").first.click()
        await el("training-plan-form").first.wait_for(timeout=10000)
        await el("training-plan-save").first.click()
        ok("a date is needed", "DD/MM/YYYY" in await text(el("training-plan-error")))
        await el("training-plan-date-input").first.fill(ddmm(TODAY - timedelta(days=1)))
        await el("training-plan-text").first.fill(PLAN)
        await el("training-plan-time-start").first.click()
        await el("training-plan-time-h-10").first.click()
        await el("training-plan-time-len-2").first.click()
        await el("training-plan-place").first.fill("HAMDAN")
        await el("training-plan-save").first.click()
        await until(lambda: False, 2)
        ok("a past date is refused with a clear message", "cannot be in the past" in await text(el("training-plan-error")) and not (ticket().get("training") or {}).get("plan"), await text(el("training-plan-error")))
        d1 = TODAY + timedelta(days=3)
        await el("training-plan-date-input").first.fill(ddmm(d1))
        await pg.screenshot(path=SS + "plan_form.jpg", quality=40, type="jpeg")
        await el("training-plan-save").first.click()
        await el("training-plan-date").first.wait_for(timeout=30000)
        pl = (ticket().get("training") or {}).get("plan") or {}
        ok("saved: the card shows the day and the plan; the button now reads 'Change the plan'", pl.get("date") == d1.isoformat() and pl.get("note") == PLAN and await text(el("training-plan-date")) == shown(d1)
           and await text(el("training-plan-note")) == PLAN and "Change the plan" in await text(el("training-plan-open")) and await el("training-plan-form").count() == 0, (pl, await text(el("training-card"))))
        await pg.screenshot(path=SS + "card_planned.jpg", quality=40, type="jpeg")
        errs += pg._errs
        await ctx.close()

        ctx, pg = await session(b, "9013")
        el = await open_ticket(pg, "training-card")
        ok("requester: sees who plans it, the day and the plan — and no buttons", await text(el("training-plan-date")) == shown(d1) and PLAN in await text(el("training-plan-note")) and "QA-ADMIN (TEST)" in await text(el("training-with"))
           and [await el(k).count() for k in ("training-plan-open", "training-handover-later", "training-escalate-open", "handoff-open")] == [0, 0, 0, 0], await text(el("training-card")))
        bell = db.notifications.find_one({"recipient_employee_id": "9013", "reference_id": TID, "notification_type": "ticket_training_plan"}, sort=[("created_at", -1)]) or {}
        ok("…and got the alert 'Your training is planned for <day>'", bell.get("message", "").startswith(f"Your training is planned for {shown(d1)}"), bell)
        await pg.goto(BASE + "/modules/tickets-hub", wait_until="domcontentloaded")
        await pg.get_by_text("My Tickets", exact=True).first.wait_for(timeout=90000)
        await pg.get_by_text("My Tickets", exact=True).first.click()
        await pg.locator(T("ticket-search-input")).first.wait_for(timeout=30000)
        await pg.locator(T("ticket-search-input")).first.type(TID, delay=20)
        line = pg.locator(T(f"ticket-training-{TID}"))
        try:
            await line.first.wait_for(timeout=30000)
        except Exception:  # noqa: BLE001
            pass
        ok("My Tickets shows 'Training planned for <day>' on the ticket", await line.count() >= 1 and f"Training planned for {shown(d1)}" in await text(line), await pg.locator("body").inner_text() if not await line.count() else await text(line))
        await pg.screenshot(path=SS + "hub.jpg", quality=40, type="jpeg")
        errs += pg._errs
        await ctx.close()

        ctx, pg = await session(b, "9011")
        el = await open_ticket(pg, "training-handover-later")
        ok("handler: sees the plan and 'Hand the ticket over to <planner>'", await text(el("training-plan-date")) == shown(d1) and "Hand the ticket over to Qa-admin" in await text(el("training-handover-later")))
        await el("training-handover-later").first.click()
        await until(lambda: ticket().get("assigned_to") == "9001")
        await el("training-handover-later").first.wait_for(state="detached", timeout=30000)
        t = ticket()
        ok("handed over: the planner handles the ticket, the plan stays, she keeps following", t.get("assigned_to") == "9001" and t["training"]["mode"] == "hand_over" and t["training"]["plan"]["date"] == d1.isoformat()
           and "Qa-admin handles the ticket" in await text(el("training-with")) and any("Hand the ticket over to Qa-admin?" in d for d in pg._dlg) and "9011" in t["training"]["loop_ids"], (t.get("assigned_to"), pg._dlg))
        errs += pg._errs
        await ctx.close()
        ok("no page errors", not errs, errs[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    db.tickets.update_one({"ticket_id": TID}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": ""}})
    db.notifications.update_many({"reference_id": TID, "is_read": False}, {"$set": {"is_read": True}})
print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
