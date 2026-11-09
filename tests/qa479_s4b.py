import asyncio
from playwright.async_api import async_playwright
from qa479_ui_common import new_page, shot
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg = await new_page(b, "9013")
        await pg.locator('a[href="/assessments"]').first.click()
        await pg.wait_for_timeout(6000)
        body = await pg.inner_text("body"); i = body.find("QA-ROUTE-UI")
        print("S4 status after resubmit:", body[max(0, i - 40): i + 200].replace("\n", " | "))
        await shot(pg, "s4_status_after")
        await b.close()
asyncio.run(main())
