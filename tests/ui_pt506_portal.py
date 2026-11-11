"""pt.506 portal: Ticket Routing page shows the store-flow rule note (read-only, QA admin)."""
import asyncio
from dotenv import dotenv_values
from playwright.async_api import async_playwright

ENV = dotenv_values("/app/backend/.env")
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        pg = await b.new_page(viewport={"width": 1920, "height": 1080})
        pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
        await pg.goto(f"{BASE}/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector("#login-screen", timeout=30000)
        await pg.fill("#login-emp-id", ENV["QA_ADMIN_ID"]); await pg.fill("#login-pwd", ENV["QA_ADMIN_PASSWORD"]); await pg.evaluate("portalLogin()")
        await pg.wait_for_timeout(6000)
        await pg.evaluate("navigate('ticket-routing')")
        await pg.wait_for_selector("[data-testid=store-flow-rule]", timeout=30000)
        txt = await pg.locator("[data-testid=store-flow-rule]").inner_text()
        print("PASS store-flow-rule" if "Tharique" in txt and "Javeed" in txt and "Sundays not counted" in txt else "FAIL", txt[:160])
        await pg.screenshot(path="/tmp/pt506_portal.jpg", quality=40, type="jpeg")
        await b.close()

asyncio.run(main())
