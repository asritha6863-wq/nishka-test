"""pt.604 — portal 'Switched off here' + Enable again (QA604UB only, seeded + switched off beforehand)."""
import asyncio, os
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x and not c else ""), flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1600, "height": 1000})
        pg = await ctx.new_page()
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        async def guard(route):
            if "QA604U" not in (route.request.post_data or ""):
                return await route.abort()
            await route.continue_()
        await ctx.route("**/api/shared-mobiles/*", guard)
        pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.fill("#login-emp-id", "9001"); await pg.fill("#login-pwd", PWD); await pg.press("#login-pwd", "Enter")
        await pg.wait_for_function("typeof currentUser!=='undefined' && currentUser && currentUser.employee_id", timeout=90000)
        await pg.evaluate("navigate('users')")
        await t("emp-shared-mobiles-panel").wait_for(timeout=90000)
        cnt = await t("emp-shared-mobiles-count").inner_text()
        ok("header counts the switched-off record", "1 switched off here" in cnt, cnt)
        await t("emp-shared-mobiles-toggle").click()
        await t("emp-shared-off-QA604UB").wait_for(timeout=30000)
        txt = await t("emp-shared-off-QA604UB").inner_text()
        ok("switched-off row shows who / why", "QA604 UI BRAVO" in txt and "QA604 UI duplicate" in txt and "JIJI" in txt, txt)
        ok("MD 002 locked for an admin", await pg.locator("[data-testid^='emp-shared-locked-002-']").count() >= 1 and await pg.locator("[data-testid^='emp-shared-switch-off-002-']").count() == 0)
        lk = await pg.locator("[data-testid^='emp-shared-locked-007-']").first.inner_text()
        ok("short locked label", lk == "Locked — owner login", lk)
        await t("emp-shared-off-list").scroll_into_view_if_needed()
        await pg.screenshot(path="/tmp/shm_off.png")
        await t("emp-shared-enable-QA604UB").click()
        await pg.wait_for_timeout(4000)
        await t("emp-shared-mobiles-panel").wait_for(timeout=60000)
        if not await pg.locator("[data-testid^='emp-shared-row-']").count():
            await t("emp-shared-mobiles-toggle").click()
        await pg.wait_for_timeout(1500)
        ok("enabled: gone from switched-off list", await t("emp-shared-off-QA604UB").count() == 0)
        ok("enabled: QA604UB back in its shared group", await pg.locator("[data-testid^='emp-shared-row-QA604UB-']").count() == 1)
        ok("no page errors", not errs, errs)
        await b.close()


asyncio.run(main())
