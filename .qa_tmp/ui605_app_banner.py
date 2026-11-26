import asyncio, os
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        async def guard(route):
            if route.request.method == "POST": print("BLOCKED POST", route.request.url); return await route.abort()
            await route.continue_()
        await ctx.route("**/api/tickets**", guard)
        pg = await ctx.new_page(); t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/", wait_until="domcontentloaded"); await pg.wait_for_selector("input", timeout=120000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
        for _ in range(90):
            await pg.wait_for_timeout(1000)
            if await pg.locator("input[type=password]").count() == 0 and await pg.evaluate("()=>Object.keys(localStorage).some(k=>/token/i.test(k)&&localStorage.getItem(k))"): break
        await pg.wait_for_timeout(2000)
        await pg.goto(BASE + "/tickets/create", wait_until="domcontentloaded")
        await t("category-finance").first.wait_for(timeout=90000); await t("category-finance").first.click(); await pg.wait_for_timeout(1500)
        await t("type-FIN009").first.click(); await pg.wait_for_timeout(1500)
        print("picker field:", await t("ticket-for-field").count())
        await t("ticket-description-input").first.fill("Sold on card but entered as cash in JewelStep")
        await t("ticket-pm-blocked").first.scroll_into_view_if_needed()
        print("banner:", (await t("ticket-pm-blocked").first.inner_text()).replace("\n"," | "))
        print("submit aria-disabled:", await t("ticket-submit-btn").first.get_attribute("aria-disabled"))
        await pg.screenshot(path="/app/.qa_tmp/605_app_FIN009_blocked.jpg", quality=40, type="jpeg")
        # rename title without trigger words
        await t("ticket-title-input").first.fill("Wrong entry in POS")
        await t("ticket-description-input").first.fill("Sold by one method but recorded with another")
        await pg.wait_for_timeout(500)
        print("after neutral wording banner:", await t("ticket-pm-blocked").count(), "aria-disabled:", await t("ticket-submit-btn").first.get_attribute("aria-disabled"))
        await b.close()
asyncio.run(main())
