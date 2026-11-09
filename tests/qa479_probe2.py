import asyncio
from playwright.async_api import async_playwright
from qa479_ui_common import new_page
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg = await new_page(b, "9011", force_role="employee")
        await pg.wait_for_timeout(5000)
        print(await pg.locator('a[href]').evaluate_all("els => els.map(e => e.getAttribute('href'))"))
        print((await pg.evaluate("() => JSON.stringify(Object.keys(localStorage).map(k => [k, (localStorage.getItem(k)||'').slice(0,200)]))"))[:1500])
        await b.close()
asyncio.run(main())
