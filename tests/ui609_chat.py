"""pt.609 Expo web — chat: no 'who can read this chat' line anywhere, @all for the group admin (not for a member), one pinned message at
the top that the admin can take down. QA 9011 (group admin) and 9013 (member) in the QA fixture group; nothing hard-deleted."""
import asyncio
import os
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import t608_chat_mentions_privacy as t  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
FAILS = []
BAD = ("super admin", "007", "can read", "only the people in this chat")


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:300]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


async def open_group(b, eid):
    pg = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(t.PW)
    await pg.keyboard.press("Enter")
    await pg.locator("[data-testid='chat-home-btn']").first.wait_for(timeout=120000)
    await pg.goto(BASE + f"/chat/{t.GRP}", wait_until="domcontentloaded")
    await pg.locator("[data-testid='chat-input']").first.wait_for(timeout=120000)
    return pg, errs


async def hold(pg, loc):
    box = await loc.bounding_box()
    await pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    await pg.mouse.down()
    await pg.wait_for_timeout(700)
    await pg.mouse.up()


async def main():
    t.fixtures(False)
    t.db.chat_rooms.update_one({"room_id": t.GRP}, {"$set": {"pinned": None}})
    first = t.say(t.GRP, "9013", "Gold rate board must be updated before opening").json()["message"]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg, errs = await open_group(b, "9011")
        el = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        await el(f"chat-msg-{first['message_id']}").first.wait_for(timeout=60000)
        txt = (await el("chat-room-screen").first.inner_text()).lower()
        ok("chat screen: no line about who else can read it", await el("chat-privacy-note").count() == 0 and not any(w in txt for w in BAD), txt[:200])

        await el("chat-input").first.fill("@a")
        await el("chat-mention-list").first.wait_for(timeout=15000)
        row = (await el("chat-mention-all").first.inner_text()).replace("\n", " ")
        ok("group admin: the @ list offers 'Everyone in this chat'", "Everyone in this chat" in row and "@all" in row, row)
        await el("chat-mention-all").first.click()
        ok("picking it writes @all", await el("chat-input").first.input_value() == "@all ", await el("chat-input").first.input_value())
        await el("chat-input").first.fill("@all stock count at 6 pm today")
        await el("chat-send").first.click()
        await el("chat-mention-tag-all").first.wait_for(timeout=30000)
        ok("the sent message shows @all highlighted", (await el("chat-mention-tag-all").first.inner_text()).lower() == "@all")
        last = t.db.chat_messages.find_one({"room_id": t.GRP, "sender_id": "9011"}, sort=[("created_at", -1)]) or {}
        t.SENT.append((last.get("message_id"), "9011"))
        ok("it is stored as a call to everyone", last.get("mention_all") is True)
        got = [e for e in ("9012", "9013") if [x["notification_type"] for x in t.bells(e, t.GRP, "chat_mention")] == ["chat_mention"]]
        ok("every other member got the 'mentioned everyone' bell", got == ["9012", "9013"], got)

        await hold(pg, el(f"chat-msg-{first['message_id']}").first)
        await el("chat-msg-actions").first.wait_for(timeout=15000)
        ok("group admin: the message menu offers 'Pin to the top'", "Pin to the top" in await el("chat-action-pin").first.inner_text())
        await el("chat-action-pin").first.click()
        await el("chat-pinned-bar").first.wait_for(timeout=30000)
        ok("the pinned message sits at the top of the chat", first["text"] in await el("chat-pinned-text").first.inner_text())
        top, inp = await el("chat-pinned-bar").first.bounding_box(), await el("chat-input").first.bounding_box()
        ok("…above the messages", top["y"] < 160 and top["y"] < inp["y"], top)
        await el("chat-pinned-bar").first.click()
        ok("tapping it shows who pinned", t.NAME["9011"] in await el("chat-pinned-by").first.inner_text())
        await pg.wait_for_timeout(600)
        await pg.screenshot(path="/tmp/609_chat_admin.jpg", quality=40, type="jpeg")

        pg2, errs2 = await open_group(b, "9013")
        el2 = lambda k: pg2.locator(f"[data-testid='{k}']")  # noqa: E731
        await el2("chat-pinned-bar").first.wait_for(timeout=60000)
        ok("a member sees the pinned message", first["text"] in await el2("chat-pinned-text").first.inner_text())
        ok("a member cannot take the pin down", await el2("chat-unpin-btn").count() == 0)
        await el2("chat-mention-tag-all").first.wait_for(timeout=30000)
        ok("a member sees @all highlighted as a call to them", True)
        await el2("chat-input").first.fill("@a")
        await pg2.wait_for_timeout(1500)
        ok("a member's @ list has no 'Everyone'", await el2("chat-mention-all").count() == 0)
        await el2("chat-input").first.fill("")
        await hold(pg2, el2(f"chat-msg-{first['message_id']}").first)
        await el2("chat-msg-actions").first.wait_for(timeout=15000)
        ok("a member's message menu has no pin", await el2("chat-action-pin").count() == 0)
        await pg2.keyboard.press("Escape")
        await pg2.goto(BASE + f"/chat/info?room={t.GRP}", wait_until="domcontentloaded")
        await el2("chat-info-member-9013").first.wait_for(timeout=60000)
        info = (await el2("chat-info-screen").first.inner_text()).lower()
        ok("chat info: no line about who else can read it", await el2("chat-info-privacy").count() == 0 and not any(w in info for w in BAD), info[:300])
        await pg2.screenshot(path="/tmp/609_chat_info.jpg", quality=40, type="jpeg")
        await pg2.goto(BASE + "/chat", wait_until="domcontentloaded")
        await el2(f"chat-room-{t.GRP}").first.wait_for(timeout=60000)
        lst = (await pg2.locator("body").inner_text()).lower()
        ok("chat list: no such line and no rules button for staff", not any(w in lst for w in BAD) and await el2("chat-admin-btn").count() == 0, lst[:200])

        await el("chat-unpin-btn").first.click()
        await el("chat-pinned-bar").first.wait_for(state="detached", timeout=30000)
        ok("the admin takes the pin down", (t.db.chat_rooms.find_one({"room_id": t.GRP}) or {}).get("pinned") is None)
        ok("no page errors", not errs and not errs2, (errs + errs2)[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    for mid, e in t.SENT:
        if mid:
            t.post(f"/chat/messages/{mid}/delete", e)
    t.db.chat_rooms.update_one({"room_id": t.GRP}, {"$set": {"pinned": None}})
    t.fixtures(True)
    t.db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": t.QA}, "is_read": False}, {"$set": {"is_read": True}})
print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
