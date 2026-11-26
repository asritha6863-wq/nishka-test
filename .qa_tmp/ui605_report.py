"""pt.605 — portal Fines report: store select lists every store, filter works, Excel downloads (seed605.py must be loaded)."""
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
        ctx = await b.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
        pg = await ctx.new_page()
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.fill("#login-emp-id", "9001"); await pg.fill("#login-pwd", PWD); await pg.press("#login-pwd", "Enter")
        await pg.wait_for_function("typeof currentUser!=='undefined' && currentUser && currentUser.employee_id", timeout=90000)
        await pg.evaluate("navigate('ticket-dashboard')")
        await t("tk-frep-card").wait_for(state="visible", timeout=90000)
        await t("tk-frep-from").fill("2026-11"); await t("tk-frep-to").fill("2026-11")
        await pg.evaluate("tkFineReport()"); await pg.wait_for_timeout(2500)
        opts = await t("tk-frep-store").locator("option").all_inner_texts()
        ok("store select lists every store", {"HAMDAN", "KARAMA", "BARSHA"} <= set(opts), opts)
        ok("QA605U row present", await t("tk-frep-emp-QA605U").count() == 1)
        ok("Finance card-swiping duplicate not counted (4 mistakes)", "4" in (await t("tk-frep-emp-QA605U").inner_text()).split("\t")[2] if await t("tk-frep-emp-QA605U").count() else False,
           await t("tk-frep-emp-QA605U").inner_text() if await t("tk-frep-emp-QA605U").count() else "")
        await t("tk-frep-store").select_option("KARAMA"); await pg.wait_for_timeout(2500)
        ok("KARAMA filter hides QA605U, selection kept", await t("tk-frep-emp-QA605U").count() == 0 and await t("tk-frep-store").input_value() == "KARAMA")
        await t("tk-frep-store").select_option(""); await pg.wait_for_timeout(2500)
        ok("All stores brings it back", await t("tk-frep-emp-QA605U").count() == 1)
        async with pg.expect_download() as dl:
            await t("tk-frep-excel").click()
        ok("Excel downloads", (await dl.value).suggested_filename.startswith("fines-report-2026-11-to-2026-11"), (await dl.value).suggested_filename)
        await t("tk-frep-card").scroll_into_view_if_needed()
        await pg.screenshot(path="/tmp/frep.png")
        ok("no page errors", not errs, errs)
        await b.close()


asyncio.run(main())
