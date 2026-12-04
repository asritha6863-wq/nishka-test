"""pt.610 Expo web — 'Seen by' on an @all message (everyone sees the list, the sender reminds), 'Pin and alert everyone', and a channel
notice written now and sent later (only its writer sees it waiting; edit / reschedule / cancel). QA 9011 (group admin), 9013 (member),
9001 (channel poster) in the QA fixture chats; nothing hard-deleted."""
import asyncio
import os
import sys
from datetime import datetime, timezone

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import t608_chat_mentions_privacy as t  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
FAILS = []
NOTICE = "Stock audit on Sunday — QA610 UI"


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:300]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


async def open_chat(b, eid, room):
    pg = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(t.PW)
    await pg.keyboard.press("Enter")
    await pg.locator("[data-testid='chat-home-btn']").first.wait_for(timeout=120000)
    await pg.goto(BASE + f"/chat/{room}", wait_until="domcontentloaded")
    await pg.locator("[data-testid='chat-room-name']").first.wait_for(timeout=120000)
    return pg, errs


async def hold(pg, loc):
    box = await loc.bounding_box()
    await pg.mouse.move(box["x"] + 20, box["y"] + 12)
    await pg.mouse.down()
    await pg.wait_for_timeout(700)
    await pg.mouse.up()


async def text_of(loc, want, secs=30):
    for _ in range(secs * 2):
        txt = (await loc.inner_text()).replace("\n", " ")
        if want in txt:
            return txt
        await asyncio.sleep(0.5)
    return txt


async def main():
    t.fixtures(False)
    t.db.chat_rooms.update_many({"room_id": {"$in": [t.GRP, t.CH]}}, {"$set": {"pinned": None}})
    t.db.chat_scheduled.update_many({"room_id": t.CH, "status": "waiting"}, {"$set": {"status": "cancelled"}})
    m = t.say(t.GRP, "9011", "@all submit the day-end cash sheet before 9 pm", mention_all=True).json()["message"]
    mid = m["message_id"]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg, errs = await open_chat(b, "9011", t.GRP)
        el = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        await el(f"chat-seen-{mid}").first.wait_for(timeout=60000)
        ok("sender: the @all message shows 'Seen by 0 of 2'", "Seen by 0 of 2" in await el(f"chat-seen-{mid}").first.inner_text())

        pg2, errs2 = await open_chat(b, "9013", t.GRP)
        el2 = lambda k: pg2.locator(f"[data-testid='{k}']")  # noqa: E731
        await el2(f"chat-seen-{mid}").first.wait_for(timeout=60000)
        ok("a member sees the count too", "Seen by 1 of 2" in await text_of(el2(f"chat-seen-{mid}").first, "Seen by 1 of 2"))
        await el2(f"chat-seen-{mid}").first.click()
        await el2("chat-msg-info").first.wait_for(timeout=30000)
        await el2("chat-seen-head").first.wait_for(timeout=30000)
        sheet = (await el2("chat-msg-info").first.inner_text()).replace("\n", " ")
        ok("a member opens the list: who has seen it and who has not, by name + #ID", "Seen by 1 of 2" in sheet and await el2("chat-seen-yes-9013").count() == 1 and await el2("chat-seen-no-9012").count() == 1
           and "#9013" in sheet and "#9012" in sheet and t.NAME["9012"] in sheet, sheet)
        ok("a member has no Remind button", await el2("chat-remind-btn").count() == 0)
        await pg2.screenshot(path="/tmp/610_seen_member.jpg", quality=40, type="jpeg")
        await pg2.mouse.click(195, 60)
        await el2("chat-msg-info").first.wait_for(state="detached", timeout=15000)
        await hold(pg2, el2(f"chat-msg-{mid}").first)
        await el2("chat-msg-actions").first.wait_for(timeout=15000)
        ok("a member's message menu: 'Seen by', no pin, no pin + alert", await el2("chat-action-seen").count() == 1 and await el2("chat-action-pin").count() == 0 and await el2("chat-action-pin-alert").count() == 0)
        await pg2.mouse.click(195, 60)

        ok("sender: the count follows as people open the chat", "Seen by 1 of 2" in await text_of(el(f"chat-seen-{mid}").first, "Seen by 1 of 2"))
        await el(f"chat-seen-{mid}").first.click()
        await el("chat-remind-btn").first.wait_for(timeout=30000)
        ok("sender: the list offers 'Remind 1 person'", "Remind 1 person" in await el("chat-remind-btn").first.inner_text())
        t.db.notifications.update_many({"reference_type": "chat", "reference_id": t.GRP, "is_read": False}, {"$set": {"is_read": True}})
        await el("chat-remind-btn").first.click()
        await el("chat-remind-note").first.wait_for(timeout=30000)
        ok("sender: the reminder goes to the one who has not seen it", "Reminder sent to 1 person" in await el("chat-remind-note").first.inner_text()
           and [x["notification_type"] for x in t.bells("9012", t.GRP)] == ["chat_mention"] and not t.bells("9013", t.GRP))
        ok("the button is gone after sending", await el("chat-remind-btn").count() == 0)
        await pg.screenshot(path="/tmp/610_seen_sender.jpg", quality=40, type="jpeg")
        await pg.mouse.click(195, 60)
        await el("chat-msg-info").first.wait_for(state="detached", timeout=15000)
        await el(f"chat-seen-{mid}").first.click()
        await el("chat-remind-wait").first.wait_for(timeout=30000)
        ok("opening the list again says a reminder already went out", "next one can go after" in await el("chat-remind-wait").first.inner_text())
        await pg.mouse.click(195, 60)
        await el("chat-msg-info").first.wait_for(state="detached", timeout=15000)

        t.db.notifications.update_many({"reference_type": "chat", "reference_id": t.GRP, "is_read": False}, {"$set": {"is_read": True}})
        await hold(pg, el(f"chat-msg-{mid}").first)
        await el("chat-action-pin-alert").first.wait_for(timeout=15000)
        ok("group admin: the menu offers 'Pin and alert everyone' next to 'Pin to the top'", "Pin and alert everyone" in await el("chat-action-pin-alert").first.inner_text() and await el("chat-action-pin").count() == 1)
        await el("chat-action-pin-alert").first.click()
        await el("chat-pinned-bar").first.wait_for(timeout=30000)
        await pg.wait_for_timeout(1500)
        got = {e: [x["notification_type"] for x in t.bells(e, t.GRP)] for e in ("9012", "9013")}
        ok("pin + alert: the message is pinned and every other member is rung", "cash sheet" in await el("chat-pinned-text").first.inner_text() and got["9012"] == ["chat_pin"], got)
        await hold(pg, el(f"chat-msg-{mid}").first)
        await el("chat-action-pin").first.wait_for(timeout=15000)
        ok("a pinned message offers only 'Unpin'", "Unpin" in await el("chat-action-pin").first.inner_text() and await el("chat-action-pin-alert").count() == 0)
        await el("chat-action-pin").first.click()
        await el("chat-pinned-bar").first.wait_for(state="detached", timeout=30000)
        await el("chat-input").first.fill("some text")
        await pg.wait_for_timeout(800)
        ok("groups have no 'send later' button", await el("chat-schedule-btn").count() == 0)

        pg3, errs3 = await open_chat(b, "9001", t.CH)
        el3 = lambda k: pg3.locator(f"[data-testid='{k}']")  # noqa: E731
        await el3("chat-input").first.wait_for(timeout=60000)
        ok("channel poster: no 'send later' button until something is written", await el3("chat-schedule-btn").count() == 0 and await el3("chat-scheduled-bar").count() == 0)
        await el3("chat-input").first.fill(NOTICE)
        await el3("chat-schedule-btn").first.click()
        await el3("chat-schedule-sheet").first.wait_for(timeout=15000)
        ok("the sheet opens with the notice and a time one hour ahead (UAE)", await el3("chat-schedule-text").first.input_value() == NOTICE and len(await el3("chat-schedule-date").first.input_value()) == 10
           and len(await el3("chat-schedule-time").first.input_value()) == 5 and "UAE time" in await el3("chat-schedule-sheet").first.inner_text())
        await el3("chat-schedule-time").first.fill("2599")
        await el3("chat-schedule-save").first.click()
        await el3("chat-schedule-error").first.wait_for(timeout=10000)
        ok("a wrong time is refused with a clear message", "HH:MM" in await el3("chat-schedule-error").first.inner_text())
        await el3("chat-schedule-date").first.fill("01012020")
        await el3("chat-schedule-time").first.fill("0900")
        await el3("chat-schedule-save").first.click()
        ok("a time already past is refused", "still to come" in await text_of(el3("chat-schedule-error").first, "still to come", 10))
        await el3("chat-schedule-chip-tomorrow").first.click()
        ok("'Tomorrow 09:00' fills the time", await el3("chat-schedule-time").first.input_value() == "09:00")
        await pg3.wait_for_timeout(5000)
        ok("typing is not reset while the chat refreshes behind the sheet", await el3("chat-schedule-time").first.input_value() == "09:00" and await el3("chat-schedule-text").first.input_value() == NOTICE)
        await pg3.screenshot(path="/tmp/610_schedule_sheet.jpg", quality=40, type="jpeg")
        await el3("chat-schedule-save").first.click()
        await el3("chat-scheduled-bar").first.wait_for(timeout=30000)
        bar = (await el3("chat-scheduled-bar").first.inner_text()).replace("\n", " ")
        doc = t.db.chat_scheduled.find_one({"room_id": t.CH, "by": "9001", "status": "waiting"}) or {}
        tomorrow = datetime.now(timezone.utc).timestamp() + 4 * 3600 + 86400
        want = datetime.fromtimestamp(tomorrow, timezone.utc).strftime("%Y-%m-%d") + "T05:00:00+00:00"
        ok("saved: 09:00 UAE tomorrow is stored as 05:00 UTC", doc.get("send_at") == want and doc.get("text") == NOTICE, (doc.get("send_at"), want))
        ok("the writer sees '1 notice waiting · next … 09:00'", "1 notice waiting" in bar and "09:00" in bar, bar)
        ok("the composer is cleared and nothing is in the channel yet", await el3("chat-input").first.input_value() == "" and NOTICE not in await el3("chat-room-screen").first.inner_text()
           and t.db.chat_messages.count_documents({"room_id": t.CH, "text": NOTICE}) == 0)

        pg4, errs4 = await open_chat(b, "9013", t.CH)
        await pg4.locator("[data-testid='chat-read-only']").first.wait_for(timeout=60000)
        ok("a reader sees no waiting notice and no 'send later'", await pg4.locator("[data-testid='chat-scheduled-bar']").count() == 0 and await pg4.locator("[data-testid='chat-schedule-btn']").count() == 0
           and NOTICE not in await pg4.locator("body").inner_text())

        sid = doc.get("schedule_id")
        await el3("chat-scheduled-bar").first.click()
        await el3("chat-scheduled-list").first.wait_for(timeout=15000)
        item = (await el3(f"chat-scheduled-item-{sid}").first.inner_text()).replace("\n", " ")
        ok("the list shows the notice, its time and 'only you can see these'", NOTICE in item and "09:00" in item and "UAE time" in item and "Only you can see these" in await el3("chat-scheduled-list").first.inner_text(), item)
        await pg3.screenshot(path="/tmp/610_scheduled_list.jpg", quality=40, type="jpeg")
        await el3(f"chat-scheduled-edit-{sid}").first.click()
        await el3("chat-schedule-sheet").first.wait_for(timeout=15000)
        ok("Edit opens the notice with its text and time", await el3("chat-schedule-text").first.input_value() == NOTICE and await el3("chat-schedule-time").first.input_value() == "09:00")
        await el3("chat-schedule-text").first.fill(NOTICE + " (10:30)")
        await el3("chat-schedule-time").first.fill("1030")
        await el3("chat-schedule-save").first.click()
        ok("rescheduled: the bar shows the new time", "10:30" in await text_of(el3("chat-scheduled-bar").first, "10:30"))
        doc = t.db.chat_scheduled.find_one({"schedule_id": sid}) or {}
        ok("…and the change is saved", doc.get("text") == NOTICE + " (10:30)" and doc.get("send_at", "").endswith("T06:30:00+00:00") and doc.get("status") == "waiting", doc.get("send_at"))
        ok("the list is still open under the bar after the change", await el3(f"chat-scheduled-item-{sid}").count() == 1 and "10:30" in await el3(f"chat-scheduled-item-{sid}").first.inner_text())
        await el3(f"chat-scheduled-cancel-{sid}").first.click()
        await el3("chat-scheduled-bar").first.wait_for(state="detached", timeout=30000)
        ok("Cancel takes the notice away (kept as cancelled, never sent)", (t.db.chat_scheduled.find_one({"schedule_id": sid}) or {}).get("status") == "cancelled")
        ok("no page errors", not (errs + errs2 + errs3 + errs4), (errs + errs2 + errs3 + errs4)[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    for mid_, e in t.SENT:
        if mid_:
            t.post(f"/chat/messages/{mid_}/delete", e)
    t.db.chat_scheduled.update_many({"room_id": t.CH, "status": "waiting"}, {"$set": {"status": "cancelled"}})
    t.db.chat_rooms.update_many({"room_id": {"$in": [t.GRP, t.CH]}}, {"$set": {"pinned": None}})
    t.fixtures(True)
    t.db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": t.QA}, "is_read": False}, {"$set": {"is_read": True}})
print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
