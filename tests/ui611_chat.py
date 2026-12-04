"""pt.611 Expo web — 'Seen by' + Remind on an Important message, the sender's automatic nudge (composer + seen-by list), saved wordings
(two taps into the message box; mine / channel / company list) and a repeating channel notice. QA 9013 (plain member, sender), 9012 (member),
9001 (channel poster, admin), 9011 (second poster) in the QA fixture chats; nothing hard-deleted."""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import t608_chat_mentions_privacy as t  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
FAILS, TPL = [], []
MSG = "Vault closes at 8 pm today — QA611 UI"
NOTICE = "Send today's cash sheet before 9 pm — QA611 UI"
TITLE = "Cash sheet — QA611 UI"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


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


async def text_of(loc, want, secs=30):
    txt = ""
    for _ in range(secs * 2):
        txt = (await loc.inner_text()).replace("\n", " ")
        if want in txt:
            return txt
        await asyncio.sleep(0.5)
    return txt


async def until(fn, secs=30):
    for _ in range(secs * 2):
        v = fn()
        if v:
            return v
        await asyncio.sleep(0.5)
    return fn()


async def close_sheet(pg, testid):
    await pg.mouse.click(195, 40)
    await pg.locator(f"[data-testid='{testid}']").first.wait_for(state="detached", timeout=15000)


async def main():
    t.fixtures(False)
    t.db.chat_rooms.update_one({"room_id": t.CH}, {"$set": {"posters": ["9001", "9011"]}})
    t.db.chat_scheduled.update_many({"room_id": t.CH, "status": "waiting"}, {"$set": {"status": "cancelled"}})
    r = t.post(f"/chat/rooms/{t.CH}/templates", "9001", {"title": "Public holiday — QA611 UI", "text": "Stores are closed on the public holiday.", "scope": "company"})
    company = r.json()["template"]["template_id"]
    TPL.append(company)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg, errs = await open_chat(b, "9013", t.GRP)
        el = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        await el("chat-input").first.wait_for(timeout=60000)
        ok("group member: no nudge choice on an ordinary message, no saved wordings in a group", await el("chat-nudge-picker").count() == 0 and await el("chat-templates-btn").count() == 0)
        await el("chat-input").first.fill(MSG)
        await el("chat-important-toggle").first.click()
        await el("chat-nudge-picker").first.wait_for(timeout=10000)
        ok("marking a message Important offers the automatic nudge (off by default)", "Off" in await el("chat-nudge-hours-0").first.inner_text() and await el("chat-nudge-once").count() == 0)
        await el("chat-nudge-hours-2").first.click()
        await el("chat-nudge-thrice").first.wait_for(timeout=10000)
        ok("choosing hours offers 'Once' or 'Up to 3 times, every hour'", "Once" in await el("chat-nudge-once").first.inner_text() and "Up to 3 times, every hour" in await el("chat-nudge-thrice").first.inner_text())
        await el("chat-nudge-thrice").first.click()
        await pg.screenshot(path="/tmp/611_composer_nudge.jpg", quality=40, type="jpeg")
        await el("chat-send").first.click()
        m = await until(lambda: t.db.chat_messages.find_one({"room_id": t.GRP, "text": MSG, "deleted": {"$ne": True}}, {"_id": 0}))
        mid = (m or {}).get("message_id")
        t.SENT.append((mid, "9013"))
        ar = (m or {}).get("auto_remind") or {}
        ok("sent as Important with a nudge after 2 hours, up to 3 times", bool(m) and m.get("important") is True and (ar.get("hours"), ar.get("times"), ar.get("sent")) == (2, 3, 0), ar)
        await el(f"chat-seen-{mid}").first.wait_for(timeout=60000)
        ok("the Important message shows 'Seen by 0 of 2'; the nudge choice is gone from the composer", "Seen by 0 of 2" in await el(f"chat-seen-{mid}").first.inner_text() and await el("chat-nudge-picker").count() == 0)
        await el(f"chat-seen-{mid}").first.click()
        await el("chat-nudge-status").first.wait_for(timeout=30000)
        sheet = (await el("chat-msg-info").first.inner_text()).replace("\n", " ")
        ok("sender's list: who has not seen it, 'Remind 2 people' and the planned nudge '0 of 3 sent'", "Seen by 0 of 2" in sheet and "Remind 2 people" in sheet and "Automatic nudge" in sheet and "0 of 3 sent" in sheet
           and await el("chat-seen-no-9011").count() == 1 and await el("chat-seen-no-9012").count() == 1, sheet)
        await pg.screenshot(path="/tmp/611_seen_sender.jpg", quality=40, type="jpeg")
        await el("chat-nudge-stop").first.click()
        await el("chat-nudge-picker").first.wait_for(timeout=15000)
        ok("Stop ends the automatic nudge", "Automatic nudge stopped" in await el("chat-remind-note").first.inner_text() and await el("chat-nudge-status").count() == 0
           and (t.db.chat_messages.find_one({"message_id": mid}) or {}).get("auto_remind") is None)
        await el("chat-nudge-hours-1").first.click()
        await el("chat-nudge-save").first.click()
        await el("chat-nudge-status").first.wait_for(timeout=15000)
        ar = (t.db.chat_messages.find_one({"message_id": mid}) or {}).get("auto_remind") or {}
        ok("the sender sets it again from the list (1 hour, once)", (ar.get("hours"), ar.get("times")) == (1, 1) and "Automatic nudge set" in await el("chat-remind-note").first.inner_text()
           and "sent" not in await el("chat-nudge-status").first.inner_text(), ar)
        t.db.notifications.update_many({"reference_type": "chat", "reference_id": t.GRP, "is_read": False}, {"$set": {"is_read": True}})
        await el("chat-remind-btn").first.click()
        ok("Remind rings the two who have not seen it", "Reminder sent to 2 people" in await text_of(el("chat-remind-note").first, "Reminder sent")
           and [x["notification_type"] for x in t.bells("9011", t.GRP)] == ["chat_reminder"] and [x["notification_type"] for x in t.bells("9012", t.GRP)] == ["chat_reminder"])
        await close_sheet(pg, "chat-msg-info")
        await el(f"chat-seen-{mid}").first.click()
        await el("chat-remind-wait").first.wait_for(timeout=30000)
        ok("opening the list again says a reminder went out in the last hour", "in the last hour" in await el("chat-remind-wait").first.inner_text() and await el("chat-remind-btn").count() == 0)
        await close_sheet(pg, "chat-msg-info")

        pg2, errs2 = await open_chat(b, "9012", t.GRP)
        el2 = lambda k: pg2.locator(f"[data-testid='{k}']")  # noqa: E731
        await el2(f"chat-seen-{mid}").first.wait_for(timeout=60000)
        ok("a member sees the count on the Important message", "Seen by 1 of 2" in await text_of(el2(f"chat-seen-{mid}").first, "Seen by 1 of 2"))
        await el2(f"chat-seen-{mid}").first.click()
        await el2("chat-seen-head").first.wait_for(timeout=30000)
        ok("a member opens the list but has no Remind button and no nudge controls", await el2("chat-seen-yes-9012").count() == 1 and await el2("chat-seen-no-9011").count() == 1
           and await el2("chat-remind-btn").count() == 0 and await el2("chat-nudge-picker").count() == 0 and await el2("chat-nudge-status").count() == 0)
        await pg2.close()

        pg3, errs3 = await open_chat(b, "9001", t.CH)
        el3 = lambda k: pg3.locator(f"[data-testid='{k}']")  # noqa: E731
        await el3("chat-templates-btn").first.wait_for(timeout=60000)
        await el3("chat-input").first.fill(NOTICE)
        await el3("chat-templates-btn").first.click()
        await el3("chat-templates-sheet").first.wait_for(timeout=15000)
        await el3(f"chat-template-{company}").first.wait_for(timeout=15000)
        ok("channel poster: the saved wordings open with the company list", "company list" in (await el3("chat-templates-company").first.inner_text()).lower() and await el3(f"chat-template-edit-{company}").count() == 1)
        await el3("chat-template-new").first.click()
        await el3("chat-template-title").first.wait_for(timeout=10000)
        ok("'Save a new wording' starts from what is in the message box; an admin may choose all three lists", await el3("chat-template-text").first.input_value() == NOTICE
           and [await el3(f"chat-template-scope-{k}").count() for k in ("mine", "channel", "company")] == [1, 1, 1])
        await el3("chat-template-save").first.click()
        ok("a wording needs a short name", "short name" in await text_of(el3("chat-template-error").first, "short name", 10))
        await el3("chat-template-title").first.fill(TITLE)
        await el3("chat-template-scope-channel").first.click()
        await pg3.screenshot(path="/tmp/611_template_form.jpg", quality=40, type="jpeg")
        await el3("chat-template-save").first.click()
        doc = await until(lambda: t.db.chat_templates.find_one({"title": TITLE, "deleted": {"$ne": True}}, {"_id": 0}))
        tid = (doc or {}).get("template_id")
        TPL.append(tid)
        await el3(f"chat-template-{tid}").first.wait_for(timeout=15000)
        ok("saved for this channel's posters and listed under 'Shared in this channel'", (doc or {}).get("scope") == "channel" and doc.get("room_id") == t.CH and doc.get("text") == NOTICE
           and TITLE in await el3("chat-templates-channel").first.inner_text() and "shared in this channel" in (await el3("chat-templates-channel").first.inner_text()).lower())
        await pg3.screenshot(path="/tmp/611_templates.jpg", quality=40, type="jpeg")
        await el3("chat-templates-close").first.click()
        await el3("chat-templates-sheet").first.wait_for(state="detached", timeout=15000)
        await el3("chat-input").first.fill("")
        await el3("chat-templates-btn").first.click()
        await el3(f"chat-template-{tid}").first.click()
        await el3("chat-templates-sheet").first.wait_for(state="detached", timeout=15000)
        ok("two taps: the wording is in the message box, ready to send or schedule", await el3("chat-input").first.input_value() == NOTICE and await el3("chat-schedule-btn").count() == 1)

        await el3("chat-schedule-btn").first.click()
        await el3("chat-schedule-sheet").first.wait_for(timeout=15000)
        await el3("chat-schedule-chip-tomorrow").first.click()
        day = DAYS[(datetime.now(timezone.utc) + timedelta(hours=4, days=1)).weekday()]
        labels = [await el3(f"chat-schedule-repeat-{k}").first.inner_text() for k in ("once", "daily", "weekly")]
        ok("the notice can repeat: does not repeat · every day · every <weekday of its date>", labels == ["Does not repeat", "Every day", f"Every {day}"], labels)
        ok("no nudge choice until the notice is Important or @all", await el3("chat-nudge-picker").count() == 0)
        await el3("chat-schedule-repeat-daily").first.click()
        await el3("chat-schedule-important").first.click()
        await el3("chat-nudge-hours-1").first.click()
        await pg3.screenshot(path="/tmp/611_schedule_repeat.jpg", quality=40, type="jpeg")
        await el3("chat-schedule-save").first.click()
        await el3("chat-scheduled-bar").first.wait_for(timeout=30000)
        doc = t.db.chat_scheduled.find_one({"room_id": t.CH, "by": "9001", "status": "waiting"}) or {}
        sid = doc.get("schedule_id")
        ok("saved: every day at 09:00 UAE, Important, nudge after 1 hour", (doc.get("repeat"), doc.get("important"), doc.get("auto_remind_hours"), doc.get("auto_remind_times")) == ("daily", True, 1, 1)
           and doc.get("send_at", "").endswith("T05:00:00+00:00") and doc.get("text") == NOTICE, doc)
        await el3("chat-scheduled-bar").first.click()
        await el3(f"chat-scheduled-item-{sid}").first.wait_for(timeout=15000)
        item = (await el3(f"chat-scheduled-item-{sid}").first.inner_text()).replace("\n", " ")
        ok("the waiting list says when it goes next, that it repeats every day and its nudge; the button reads 'Stop notice'", "Next" in item and "Every day" in item and "Automatic nudge after 1 h" in item
           and "Stop notice" in await el3(f"chat-scheduled-cancel-{sid}").first.inner_text(), item)
        await pg3.screenshot(path="/tmp/611_scheduled_list.jpg", quality=40, type="jpeg")
        await el3(f"chat-scheduled-edit-{sid}").first.click()
        await el3("chat-schedule-sheet").first.wait_for(timeout=15000)
        await el3("chat-nudge-picker").first.wait_for(timeout=10000)
        await el3("chat-schedule-repeat-weekly").first.click()
        await el3("chat-schedule-save").first.click()
        ok("the writer changes it to every week", f"Every {day}" in await text_of(el3(f"chat-scheduled-repeat-{sid}").first, f"Every {day}")
           and (t.db.chat_scheduled.find_one({"schedule_id": sid}) or {}).get("repeat") == "weekly")
        await el3(f"chat-scheduled-cancel-{sid}").first.click()
        await el3("chat-scheduled-bar").first.wait_for(state="detached", timeout=30000)
        ok("'Stop notice' ends the repeating notice (kept as cancelled)", (t.db.chat_scheduled.find_one({"schedule_id": sid}) or {}).get("status") == "cancelled")

        pg4, errs4 = await open_chat(b, "9011", t.CH)
        el4 = lambda k: pg4.locator(f"[data-testid='{k}']")  # noqa: E731
        await el4("chat-templates-btn").first.wait_for(timeout=60000)
        await el4("chat-templates-btn").first.click()
        await el4(f"chat-template-{tid}").first.wait_for(timeout=15000)
        ok("another poster sees the channel's wording (his to change) and the company list (not his to change)", await el4(f"chat-template-edit-{tid}").count() == 1
           and await el4(f"chat-template-{company}").count() == 1 and await el4(f"chat-template-edit-{company}").count() == 0 and await el4(f"chat-template-remove-{company}").count() == 0)
        await el4(f"chat-template-edit-{tid}").first.click()
        await el4("chat-template-title").first.wait_for(timeout=10000)
        ok("changing a wording keeps its list; a poster who is not HR / admin is not offered the company list", await el4("chat-template-scope-channel").count() == 1
           and await el4("chat-template-scope-mine").count() == 0 and await el4("chat-template-scope-company").count() == 0)
        await el4("chat-template-title").first.fill(TITLE + " (8 pm)")
        await el4("chat-template-save").first.click()
        ok("the change shows in the list", TITLE + " (8 pm)" in await text_of(el4(f"chat-template-{tid}").first, "(8 pm)") and (t.db.chat_templates.find_one({"template_id": tid}) or {}).get("title") == TITLE + " (8 pm)")
        await el4("chat-template-new").first.click()
        await el4("chat-template-title").first.wait_for(timeout=10000)
        ok("a new wording by this poster: 'Only me' or 'This channel's posters'", [await el4(f"chat-template-scope-{k}").count() for k in ("mine", "channel", "company")] == [1, 1, 0])
        await el4("chat-template-back").first.click()
        await el4(f"chat-template-remove-{tid}").first.click()
        await el4(f"chat-template-{tid}").first.wait_for(state="detached", timeout=30000)
        kept = t.db.chat_templates.find_one({"template_id": tid}) or {}
        ok("Remove takes the wording off the list (hidden, not erased)", kept.get("deleted") is True and bool(kept.get("text")))
        ok("no page errors", not (errs + errs2 + errs3 + errs4), (errs + errs2 + errs3 + errs4)[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    for mid_, e in t.SENT:
        if mid_:
            t.post(f"/chat/messages/{mid_}/delete", e)
    now = datetime.now(timezone.utc).isoformat()
    t.db.chat_scheduled.update_many({"room_id": t.CH, "status": "waiting"}, {"$set": {"status": "cancelled"}})
    t.db.chat_templates.update_many({"template_id": {"$in": [x for x in TPL if x]}, "deleted": {"$ne": True}}, {"$set": {"deleted": True, "deleted_at": now, "deleted_by": "qa611"}})
    t.db.chat_rooms.update_one({"room_id": t.CH}, {"$set": {"posters": ["9001"]}})
    t.fixtures(True)
    t.db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": t.QA}, "is_read": False}, {"$set": {"is_read": True}})
print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
