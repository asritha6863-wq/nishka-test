"""pt.513 UI (T1): portal Hotels mailbox lock + Travel settings 'Hotel reply WhatsApp'; Expo /travel/hotels LockLine. Run: python3 /app/tests/ui_pt513.py"""
import asyncio, sys
import pymongo
from dotenv import dotenv_values
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
ENV = dotenv_values("/app/backend/.env")
DB = pymongo.MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:400].replace("\n", " | "), flush=True)


async def frame(pg, sel, tries=60):
    for _ in range(tries):
        for f in pg.frames:
            try:
                if await f.locator(sel).count():
                    return f
            except Exception:
                pass
        await pg.wait_for_timeout(1000)
    return None


def snap():
    d = DB.travel_settings.find_one({}, {"_id": 0}) or {}
    return {k: v for k, v in d.items() if k not in ("updated_at", "updated_by")}


async def portal(b):
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
    await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE_URL)
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(f"{BASE_URL}/api/procurement-portal/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(6000)
    top = pg
    try:
        await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/hotels", wait_until="domcontentloaded")
        pg = await frame(pg, "[data-testid='mailbox-lock']")
        res("portal mailbox-lock visible", pg is not None)
        st0 = await pg.locator("[data-testid='mailbox-lock-state']").inner_text()
        res("portal lock state before", bool(st0), st0)
        await pg.click("[data-testid='mailbox-lock-check']")
        await pg.wait_for_timeout(1000)
        await pg.wait_for_function("() => !document.querySelector(\"[data-testid='mailbox-lock-check']\").disabled", timeout=90000)
        await pg.wait_for_timeout(2500)
        st = await pg.locator("[data-testid='mailbox-lock-state']").inner_text()
        res("portal state text 'Not locked yet'", st.startswith("Not locked yet — the app can also open other company inboxes") and "***@nishkajewellery.com" in st, st)
        res("portal steps visible", await pg.locator("[data-testid='mailbox-lock-steps']").is_visible())
        cmds = (await pg.locator("[data-testid='mailbox-lock-commands']").inner_text()).strip().split("\n")
        res("portal 5 command lines", len(cmds) == 5 and cmds[0] == "Connect-ExchangeOnline" and "nishkaone@nishkajewellery.com" in "\n".join(cmds), cmds)
        await pg.click("[data-testid='mailbox-lock-copy']")
        await pg.wait_for_timeout(800)
        clip = await pg.evaluate("navigator.clipboard.readText()")
        res("portal copy -> clipboard has lines", clip.strip() == "\n".join(cmds), clip[:80])
        steps = await pg.locator("[data-testid='mailbox-lock-steps']").inner_text()
        res("portal step 2 lists Entra roles", "Mail.Read" in steps, steps[-200:])
        await pg.locator("[data-testid='mailbox-lock']").scroll_into_view_if_needed()
        await top.screenshot(path="/app/tests/pt513_portal_hotels.png", full_page=False, quality=40, type="jpeg")
        # settings
        before = snap()
        await top.goto(f"{BASE_URL}/api/procurement-portal/travel/settings", wait_until="domcontentloaded")
        pg = await frame(top, "[data-testid='ts-save']")
        loc = pg.locator("[data-testid^='ts-hotelalert']")
        res("settings ts-hotelalert present", await loc.count() > 0, await loc.count())
        ids = await pg.evaluate("() => Array.from(document.querySelectorAll(\"[data-testid^='ts-hotelalert']\")).map(e => e.getAttribute('data-testid'))")
        print("hotelalert testids", ids)
        block = await pg.evaluate("() => { const e = document.querySelector(\"[data-testid^='ts-hotelalert']\"); let p = e; for (let i=0;i<4 && p;i++) p = p.parentElement; return p ? p.innerText : ''; }")
        res("settings shows Bushara + Amina under Hotel reply WhatsApp", "Hotel reply WhatsApp" in block and "BUSHARA" in block.upper() and "AMINA" in block.upper(), block[:300])
        await loc.first.scroll_into_view_if_needed()
        await top.screenshot(path="/app/tests/pt513_portal_settings.png", full_page=False, quality=40, type="jpeg")
        await pg.click("[data-testid='ts-save']")
        await pg.wait_for_timeout(4000)
        after = snap()
        diff = [k for k in set(before) | set(after) if before.get(k) != after.get(k)]
        res("save keeps hotel_reply_alert_ids ['165','187']", after.get("hotel_reply_alert_ids") == ["165", "187"], after.get("hotel_reply_alert_ids"))
        res("save changes no other settings", not diff, diff)
    except Exception as e:  # noqa: BLE001
        res("portal flow exception", False, e)
        await top.screenshot(path="/app/tests/pt513_portal_err.png", full_page=False, quality=40, type="jpeg")
    res("portal no page errors", not errs, errs[:3])
    await ctx.close()


async def expo(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda dlg: asyncio.ensure_future(dlg.accept()))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(10000)
    try:
        await pg.goto(BASE_URL + "/travel/hotels", wait_until="domcontentloaded")
        await pg.wait_for_selector("[data-testid='hotel-inbox-card'] [data-testid='mailbox-lock']", timeout=60000)
        res("expo mailbox-lock inside hotel-inbox-card", True)
        st0 = await pg.locator("[data-testid='mailbox-lock-state']").inner_text()
        print("expo before:", st0)
        await pg.click("[data-testid='mailbox-lock-check']")
        await pg.wait_for_timeout(15000)
        st = await pg.locator("[data-testid='mailbox-lock-state']").inner_text()
        res("expo state 'Not locked yet …'", st.startswith("Not locked yet"), st)
        await pg.screenshot(path="/app/tests/pt513_expo_hotels.png", full_page=False, quality=40, type="jpeg")
    except Exception as e:  # noqa: BLE001
        res("expo flow exception", False, e)
        await pg.screenshot(path="/app/tests/pt513_expo_err.png", full_page=False, quality=40, type="jpeg")
    res("expo no page errors", not errs, errs[:3])
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        await portal(b)
        await expo(b)
        await b.close()
    print(f"{sum(1 for _, ok in OUT if ok)}/{len(OUT)} passed")

asyncio.run(main())
