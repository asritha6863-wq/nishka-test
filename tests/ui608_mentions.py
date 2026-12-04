"""pt.608 Expo web — 9011 in the QA fixture group: '@' mark in the chat list, picks a colleague from the @ list, sends, sees the highlighted
name; member lists show name + employee ID only. QA accounts only; nothing hard-deleted (soft delete + fixtures archived again)."""
import asyncio
import os
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import t608_chat_mentions_privacy as t  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


async def main():
    t.fixtures(False)
    t.say(t.GRP, "9012", f"@{t.NAME['9011']} can you confirm the delivery?", ["9011"])
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        el = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        await pg.goto(BASE + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=120000)
        await pg.locator("input").nth(0).fill("9011")
        await pg.locator("input").nth(1).fill(t.PW)
        await pg.keyboard.press("Enter")
        await el("chat-home-btn").first.wait_for(timeout=120000)
        await el("chat-home-btn").first.click()
        await el(f"chat-room-{t.GRP}").first.wait_for(timeout=60000)
        ok("chat list: '@' mark on the chat where I was mentioned", await el(f"chat-mentioned-{t.GRP}").count() > 0)
        await pg.screenshot(path="/tmp/608_list.jpg", quality=40, type="jpeg")
        await el(f"chat-room-{t.GRP}").first.click()
        await el("chat-input").first.wait_for(timeout=60000)
        await el("chat-mention-tag-9011").first.wait_for(timeout=30000)
        ok("the message that mentions me shows my name highlighted", (await el("chat-mention-tag-9011").first.inner_text()) == f"@{t.NAME['9011']}")
        await el("chat-input").first.fill("@QA-S")
        await el("chat-mention-list").first.wait_for(timeout=15000)
        row = (await el("chat-mention-9013").first.inner_text()).replace("\n", " ")
        ok("@ list offers the colleague by name + employee ID only", t.NAME["9013"] in row and "#9013" in row and await el("chat-mention-9011").count() == 0, row)
        await el("chat-mention-9013").first.click()
        ok("picking fills the name into the message", await el("chat-input").first.input_value() == f"@{t.NAME['9013']} ", await el("chat-input").first.input_value())
        ok("the @ list closes after picking", await el("chat-mention-list").count() == 0)
        await el("chat-input").first.fill(f"@{t.NAME['9013']} please count the trays")
        await el("chat-send").first.click()
        await el("chat-mention-tag-9013").first.wait_for(timeout=30000)
        await pg.wait_for_timeout(800)
        await pg.screenshot(path="/tmp/608_room.jpg", quality=40, type="jpeg")
        last = t.db.chat_messages.find_one({"room_id": t.GRP, "sender_id": "9011"}, sort=[("created_at", -1)]) or {}
        t.SENT.append((last.get("message_id"), "9011"))
        ok("the sent message carries the mention", [m["employee_id"] for m in last.get("mentions") or []] == ["9013"], last.get("mentions"))
        ok("the colleague got the 'mentioned you' bell", len(t.bells("9013", t.GRP, "chat_mention")) == 1)
        await el("chat-room-info-btn").first.click()
        await el("chat-info-member-9013").first.wait_for(timeout=30000)
        info = (await el("chat-info-screen").first.inner_text())
        who = t.db.users.find_one({"employee_id": "9013"}, {"_id": 0, "designation": 1, "branch_id": 1}) or {}
        hidden = [v for v in (who.get("designation"), who.get("branch_id")) if v and str(v) not in t.NAME["9013"]]
        ok("chat info: members by name + #ID, no job title or store", "#9013" in info and not any(str(v) in info for v in hidden), info[:300])
        await pg.screenshot(path="/tmp/608_info.jpg", quality=40, type="jpeg")
        await pg.goto(BASE + "/chat/new", wait_until="domcontentloaded")
        await el("chat-person-9013").first.wait_for(timeout=90000)
        row = (await el("chat-person-9013").first.inner_text()).replace("\n", " ")
        ok("new chat: a colleague is listed by name + #ID only", "#9013" in row and not any(str(v) in row for v in hidden), row)
        ok("no page errors", not errs, errs[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    for mid, e in t.SENT:
        if mid:
            t.post(f"/chat/messages/{mid}/delete", e)
    t.fixtures(True)
    t.db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": t.QA}, "is_read": False}, {"$set": {"is_read": True}})
print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
