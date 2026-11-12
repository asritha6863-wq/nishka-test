"""pt.512 portal + public rating page UI (T1). Run: python3 /app/tests/ui_pt512_portal.py <BK> <FR> <RATING_URL>"""
import asyncio, sys, urllib.parse
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD, login  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
BK, FR, LINK = sys.argv[1:4]
API = f"{BASE_URL}/api/travel"
A = "qa512-a@example.com"
s = login()
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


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


async def txt(f, sel):
    loc = f.locator(sel)
    return await loc.first.inner_text() if await loc.count() else None


async def public_page(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    await pg.goto(LINK, wait_until="domcontentloaded")
    res("public page renders stars", await pg.locator("[data-testid='rating-star-5']").count() == 1 and await pg.locator("[data-testid='rating-comment']").count() == 1)
    res("public heading", "QA512 Hotel A" in (await pg.locator("h1").first.inner_text()))
    await pg.screenshot(path="/app/tests/pt512_public_rate.png", full_page=False)
    await pg.fill("[data-testid='rating-comment']", "TEST_ no stars")
    await pg.click("[data-testid='rating-submit']")
    await pg.wait_for_load_state("domcontentloaded")
    e = await txt(pg, "[data-testid='rating-error']")
    res("no stars -> rating-error, comment kept", bool(e) and await pg.input_value("[data-testid='rating-comment']") == "TEST_ no stars", e)
    await pg.click("label[for='s4']")  # CSS radio star
    res("star 4 checked", await pg.locator("[data-testid='rating-star-4']").is_checked())
    await pg.fill("[data-testid='rating-comment']", "TEST_ Clean rooms")
    await pg.click("[data-testid='rating-submit']")
    await pg.wait_for_selector("[data-testid='rating-thanks']", timeout=20000)
    res("rating-thanks", True, await pg.locator("body").inner_text())
    await pg.screenshot(path="/app/tests/pt512_public_thanks.png", full_page=False)
    sw = await pg.evaluate("document.documentElement.scrollWidth")
    res("mobile no horizontal overflow", sw <= 390, sw)
    await pg.goto(LINK, wait_until="domcontentloaded")
    res("re-open shows prior 4 stars checked", await pg.locator("[data-testid='rating-star-4']").is_checked())
    await ctx.close()


async def portal(b):
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
    await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE_URL)
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: print("PAGEERR", e))
    pg.on("dialog", lambda dlg: asyncio.ensure_future(dlg.accept()))
    await pg.goto(f"{BASE_URL}/api/procurement-portal/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(8000)
    # booked trip
    try:
        await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/requests/{BK}", wait_until="domcontentloaded")
        f = await frame(pg, "[data-testid='stay-card']")
        res("stay-card", f is not None)
        dts = await txt(f, "[data-testid='stay-dates']")
        res("stay-dates by 11:00", dts and "check-out" in dts and "by 11:00" in dts, dts)
        href = await f.locator("[data-testid='stay-map']").get_attribute("href")
        res("stay-map href", href == "https://maps.app.goo.gl/qa512", href)
        wa = await f.locator("[data-testid='stay-share-whatsapp']").get_attribute("href")
        dec = urllib.parse.unquote(wa or "")
        res("whatsapp share href", wa.startswith("https://wa.me/?text=") and "QA512 Hotel A" in dec and "QA512-SECRET-CONF" not in dec and "QA-STAFF" not in dec, dec)
        res("stay-rate hidden for 9001", await f.locator("[data-testid='stay-rate']").count() == 0)
        res("stay-ratings shows rating", "TEST_ Clean rooms" in (await txt(f, "[data-testid='stay-ratings']") or ""), await txt(f, "[data-testid='stay-ratings']"))
        await f.click("[data-testid='stay-share']")
        await pg.wait_for_timeout(1500)
        toast = await txt(f, "[data-testid='toast-stack']")
        clip = ""
        try:
            clip = await pg.evaluate("navigator.clipboard.readText()")
        except Exception as e:
            clip = f"ERR {e}"
        res("stay-share copies / toasts", ("copied" in (toast or "").lower()) or "QA512 Hotel A" in clip, f"{toast} || {clip[:120]}")
        w, t = await txt(f, "[data-testid='checkout-when']"), await txt(f, "[data-testid='checkout-text']")
        res("checkout-when", w and "09:00 UAE" in w, w)
        res("checkout-text", t and "Check-out by: 11:00" in t and "Nothing paid in advance" in t and "Rate your stay" in t, t)
        await f.locator("[data-testid='stay-card']").scroll_into_view_if_needed()
        await pg.screenshot(path="/app/tests/pt512_portal_stay.png", full_page=False)
        await f.click("[data-testid='checkout-send']")
        await pg.wait_for_timeout(5000)
        w2 = await txt(f, "[data-testid='checkout-when']")
        res("checkout-send -> Sent to QA-STAFF", w2 and "Sent" in w2 and "QA-STAFF" in w2, w2)
    except Exception as e:
        res("trip exception", False, str(e)[:300])
    # record modal checkout time on fresh trip
    try:
        d = s.get(f"{API}/requests/{FR}").json()
        rid = d["hotel_rfq"]["hotels"][0]["rfq_id"]
        await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/requests/{FR}", wait_until="domcontentloaded")
        f = await frame(pg, f"[data-testid='hotel-rfq-{rid}-record']")
        await f.click(f"[data-testid='hotel-rfq-{rid}-record']")
        await pg.wait_for_timeout(1500)
        res("record modal hotel-rec-checkout-time", await f.locator("[data-testid='hotel-rec-checkout-time']").count() == 1)
        await pg.keyboard.press("Escape")
    except Exception as e:
        res("record modal exception", False, str(e)[:300])
    # hotels page
    try:
        await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/hotels", wait_until="domcontentloaded")
        f = await frame(pg, f"[data-testid='hotel-row-{A}']")
        res("hotels row A", f is not None)
        await f.wait_for_timeout(1500)
        br = await txt(f, "[data-testid='hotel-best-rated']")
        res("hotel-best-rated card", br and "QA512 Hotel A" in br, br)
        st = await txt(f, f"[data-testid='hotel-row-{A}-stars']")
        res("row stars", st and "4" in st, st)
        res("best-rated pill", await f.locator(f"[data-testid='hotel-row-{A}-best-rated']").count() == 1)
        c0 = await txt(f, f"[data-testid='hotel-row-{A}-comment-0']")
        res("comment-0", c0 and "TEST_ Clean rooms" in c0, c0)
        await f.locator(f"[data-testid='hotel-row-{A}']").scroll_into_view_if_needed()
        await pg.screenshot(path="/app/tests/pt512_portal_hotels.png", full_page=False)
        ed = f.locator(f"[data-testid='hotel-row-{A}-edit']")
        if await ed.count():
            await ed.click()
            await pg.wait_for_timeout(1200)
            v = await f.input_value("[data-testid='hotel-edit-checkout-time']") if await f.locator("[data-testid='hotel-edit-checkout-time']").count() else None
            res("edit modal checkout time prefilled 11:00", v == "11:00", v)
            await pg.keyboard.press("Escape")
        else:
            res("row edit button", False)
    except Exception as e:
        res("hotels exception", False, str(e)[:300])
    try:
        await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/settings", wait_until="domcontentloaded")
        f = await frame(pg, "[data-testid='ts-checkout-hour']")
        res("settings ts-checkout-hour + enabled", f is not None and await f.locator("[data-testid='ts-checkout-enabled']").count() == 1)
        if f:
            await f.locator("[data-testid='ts-checkout-hour']").scroll_into_view_if_needed()
            await pg.screenshot(path="/app/tests/pt512_portal_settings.png", full_page=False)
    except Exception as e:
        res("settings exception", False, str(e)[:300])
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        for fn in (public_page, portal):
            try:
                await fn(b)
            except Exception as e:
                res(f"{fn.__name__} exception", False, str(e)[:400])
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} PASS")

if __name__ == "__main__":
    asyncio.run(main())
