"""pt.593 — reproduce: after Start Work, does the ticket page + the list refresh without going home?"""
import asyncio
import os
import re
import sys

from playwright.async_api import async_playwright

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
TID = sys.argv[1] if len(sys.argv) > 1 else "TKT-QA593-01"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium")
        ctx = await b.new_context(viewport={"width": 430, "height": 900})
        pg = await ctx.new_page()
        pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await pg.goto(BASE + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=120000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
        for _ in range(90):
            await pg.wait_for_timeout(1000)
            if await pg.locator("input[type=password]").count() == 0:
                break
        await pg.wait_for_timeout(4000)
        print("home", pg.url)
        await pg.goto(BASE + "/tickets/" + TID, wait_until="domcontentloaded")
        await pg.wait_for_selector('[data-testid="start-ticket-btn"]', timeout=120000)
        print("start visible before:", await pg.locator('[data-testid="start-ticket-btn"]').count())
        await pg.locator('[data-testid="start-ticket-btn"]').click()
        await pg.wait_for_timeout(8000)
        print("start visible after:", await pg.locator('[data-testid="start-ticket-btn"]').count(), "| resolve btn:", await pg.locator('[data-testid="resolve-ticket-btn"]').count())
        body = await pg.locator("body").inner_text()
        print("status text has 'In Progress':", "In Progress" in body or "IN PROGRESS" in body.upper())
        await pg.screenshot(path="/tmp/r593.png")
        await b.close()

asyncio.run(main())
