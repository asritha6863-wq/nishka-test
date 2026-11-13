"""pt.513c UI (T1, read-only): portal Hotels 'hotel & agency' inbox text, Travel settings 'Hotel & agency reply WhatsApp' (Bushara + Amina),
Expo /travel/hotels hotel-inbox-state. No Save / no lock-check / no inbox check. Run: python3 /app/tests/ui_pt513c.py"""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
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


async def portal(b):
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
    top = await ctx.new_page()
    errs = []
    top.on("pageerror", lambda e: errs.append(str(e)))
    await top.goto(f"{BASE_URL}/api/procurement-portal/", wait_until="domcontentloaded")
    await top.wait_for_selector("input", timeout=90000)
    await top.locator("input").nth(0).fill(QA_ID); await top.locator("input").nth(1).fill(QA_PWD); await top.keyboard.press("Enter")
    await top.wait_for_timeout(6000)
    try:
        await top.goto(f"{BASE_URL}/api/procurement-portal/travel/hotels", wait_until="domcontentloaded")
        pg = await frame(top, "[data-testid='hotel-inbox-state']")
        st = await pg.locator("[data-testid='hotel-inbox-state']").inner_text()
        res("portal hotel-inbox-state text", st.strip() == "Reading hotel & agency replies from nishkaone@nishkajewellery.com", st)
        await top.screenshot(path="/app/tests/pt513c_portal_hotels.jpg", full_page=False, quality=40, type="jpeg")
        await top.goto(f"{BASE_URL}/api/procurement-portal/travel/settings", wait_until="domcontentloaded")
        pg = await frame(top, "[data-testid^='ts-hotelalert']")
        block = await pg.evaluate("() => { const e = document.querySelector(\"[data-testid^='ts-hotelalert']\"); let p = e; for (let i=0;i<3 && p;i++) p = p.parentElement; return p ? p.innerText : ''; }")
        res("settings label 'Hotel & agency reply WhatsApp' + Bushara + Amina", "HOTEL & AGENCY REPLY WHATSAPP" in block.upper() and "BUSHARA" in block.upper() and "AMINA" in block.upper(), block[:300])
        res("settings old label gone", "\nHOTEL REPLY WHATSAPP" not in block.upper(), "")
        await pg.locator("[data-testid^='ts-hotelalert']").first.scroll_into_view_if_needed()
        await top.screenshot(path="/app/tests/pt513c_portal_settings.jpg", full_page=False, quality=40, type="jpeg")
    except Exception as e:  # noqa: BLE001
        res("portal flow exception", False, e)
    res("portal no page errors", not errs, errs[:3])
    await ctx.close()


async def expo(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(10000)
    try:
        await pg.goto(BASE_URL + "/travel/hotels", wait_until="domcontentloaded")
        await pg.wait_for_selector("[data-testid='hotel-inbox-state']", timeout=60000)
        st = await pg.locator("[data-testid='hotel-inbox-state']").inner_text()
        res("expo hotel-inbox-state text", st.strip() == "Reading hotel & agency replies from nishkaone@nishkajewellery.com", st)
        await pg.screenshot(path="/app/tests/pt513c_expo_hotels.jpg", full_page=False, quality=40, type="jpeg")
    except Exception as e:  # noqa: BLE001
        res("expo flow exception", False, e)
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
