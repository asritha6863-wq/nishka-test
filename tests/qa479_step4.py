import asyncio
from playwright.async_api import async_playwright
from qa479_ui_common import new_page, shot

ASG = "0a1fe3e0-fcb5-430b-8338-1e89b462c215"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg = await new_page(b, "9013")
        try:
            await pg.locator('a[href="/assessments"]').first.click()
            await pg.wait_for_timeout(6000)
            card = pg.locator("div", has_text="QA-ROUTE-UI Monthly check-in").filter(has_text="Due").last
            body = await pg.inner_text("body")
            i = body.find("QA-ROUTE-UI")
            print("S4 my forms snippet:", body[max(0, i - 40): i + 260].replace("\n", " | "))
            print("S4 returned comment el:", await pg.locator(f'[data-testid="returned-comment-{ASG}"]').count())
            await shot(pg, "s4_myforms_returned")
            await pg.get_by_text("QA-ROUTE-UI Monthly check-in").first.click()
            await pg.wait_for_timeout(6000)
            print("S4 fill url:", pg.url)
            fb = await pg.inner_text("body")
            print("S4 fill body:", fb[:700].replace("\n", " | "))
            await shot(pg, "s4_fill")
            if "already submitted" in fb.lower():
                print("S4 BLOCKED: already submitted banner")
            # tap 4th star
            stars = pg.get_by_text("★")
            if await stars.count() == 0:
                stars = pg.get_by_text("☆")
            print("S4 stars:", await stars.count())
            if await stars.count() >= 4:
                await stars.nth(3).click()
            await pg.wait_for_timeout(500)
            await pg.get_by_text("Submit for Review").first.click()
            await pg.wait_for_timeout(6000)
            print("S4 after submit url:", pg.url)
            await shot(pg, "s4_after_submit")
            # back to assessments
            await pg.locator('a[href="/assessments"]').first.click()
            await pg.wait_for_timeout(5000)
            body = await pg.inner_text("body")
            i = body.find("QA-ROUTE-UI")
            print("S4 status after:", body[max(0, i - 40): i + 200].replace("\n", " | "))
            await shot(pg, "s4_status_after")
        except Exception as e:
            print("ERROR:", e)
            await shot(pg, "err_s4")
        await b.close()

asyncio.run(main())
