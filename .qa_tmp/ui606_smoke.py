"""pt.606 Expo web smoke — 9013 opens Nishka Chat, a QA one-to-one with 9011, sends a message. QA-only; cleans up."""
import asyncio, os, sys, requests
from dotenv import load_dotenv
from playwright.async_api import async_playwright
from pymongo import MongoClient
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
QA = ["9001", "9011", "9012", "9013"]
R = []
def ok(n, c, x=""): R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x else ""), flush=True)


def tok(e):
    return {"Authorization": "Bearer " + requests.post(BASE + "/api/login", json={"employee_id": e, "password": PWD}, timeout=60).json()["access_token"]}


def cleanup():
    rids = [r["room_id"] for r in db.chat_rooms.find({"kind": {"$in": ["dm", "group", "channel"]}, "created_by": {"$in": QA},
                                                      "members": {"$not": {"$elemMatch": {"$nin": QA}}}}, {"room_id": 1})]
    if rids:
        for c in ("chat_messages", "chat_reads", "chat_files", "chat_reviews"):
            db[c].delete_many({"room_id": {"$in": rids}})
        db.chat_rooms.delete_many({"room_id": {"$in": rids}})
        db.notifications.delete_many({"reference_type": "chat", "reference_id": {"$in": rids}, "recipient_employee_id": {"$in": QA}})


async def main():
    h11 = tok("9011")
    rid = requests.post(BASE + "/api/chat/rooms/dm", headers=h11, json={"colleague_id": "9013"}, timeout=60).json()["room_id"]
    for t in ("Good morning 👋", "Can you check the stock count today?"):
        requests.post(f"{BASE}/api/chat/rooms/{rid}/messages", headers=h11, json={"text": t}, timeout=60)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=120000)
        await pg.locator("input").nth(0).fill("9013"); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
        for _ in range(90):
            await pg.wait_for_timeout(1000)
            if await pg.locator("input[type=password]").count() == 0 and await pg.evaluate("()=>Object.keys(localStorage).some(k=>/token/i.test(k)&&localStorage.getItem(k))"):
                break
        await t("chat-home-btn").first.wait_for(timeout=90000)
        await pg.wait_for_timeout(2500)
        ok("home chat button with unread badge", await t("chat-home-unread").count() > 0)
        await pg.screenshot(path="/app/.qa_tmp/606_home.jpg", quality=40, type="jpeg")
        await t("chat-home-btn").first.click()
        await t(f"chat-room-{rid}").first.wait_for(timeout=60000)
        ok("chat list shows the QA one-to-one with unread", await t(f"chat-unread-{rid}").count() > 0)
        await pg.screenshot(path="/app/.qa_tmp/606_list.jpg", quality=40, type="jpeg")
        await t(f"chat-room-{rid}").first.click()
        await t("chat-input").first.wait_for(timeout=60000)
        await pg.wait_for_timeout(1500)
        ok("conversation shows the messages", await pg.get_by_text("Can you check the stock count today?").count() > 0)
        await t("chat-input").first.fill("On it — will share by noon ✅")
        await t("chat-send").first.click()
        await pg.wait_for_timeout(2500)
        ok("sent message appears", await pg.get_by_text("On it — will share by noon ✅").count() > 0)
        await pg.screenshot(path="/app/.qa_tmp/606_room.jpg", quality=40, type="jpeg")
        ok("no page errors", not errs, errs[:3])
        await b.close()


try:
    asyncio.run(main())
finally:
    cleanup()
print("FAILS:", [n for n, c in R if not c])
sys.exit(0 if all(c for _, c in R) else 1)
