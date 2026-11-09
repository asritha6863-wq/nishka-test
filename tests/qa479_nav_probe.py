import asyncio
from playwright.async_api import async_playwright
from qa479_ui_common import new_page, shot, EXPO


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg = await new_page(b, "9011")
        tabs = await pg.locator('[role="tab"], a[href]').evaluate_all("els => els.map(e => (e.getAttribute('href')||'') + ':' + e.innerText.replace(/\\n/g,' '))")
        print("TABS/LINKS:", tabs[:30])
        for path in ["/assessments", "/(tabs)/assessments"]:
            await pg.goto(EXPO + path, wait_until="domcontentloaded")
            for i in range(15):
                await pg.wait_for_timeout(1000)
            print(path, "->", pg.url, "| 'To Review' in body:", "To Review" in await pg.inner_text("body"))
        # client-side push via expo-router link injection
        await pg.goto(EXPO + "/", wait_until="domcontentloaded")
        await pg.wait_for_timeout(8000)
        await pg.evaluate("""() => { window.history.pushState({}, '', '/assessments'); window.dispatchEvent(new PopStateEvent('popstate')); }""")
        await pg.wait_for_timeout(6000)
        body = await pg.inner_text("body")
        print("pushState ->", pg.url, "| My Forms:", "My Forms" in body, "| To Review:", "To Review" in body)
        await shot(pg, "s3_nav_probe")
        await b.close()

asyncio.run(main())
