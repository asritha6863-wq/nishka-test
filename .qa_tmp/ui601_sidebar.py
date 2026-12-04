"""pt.601 — portal sidebar hides travel-sub-settings when /api/travel/me caps.settings=false (9001 with intercepted response)."""
import asyncio, json, sys, requests
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": QA_PWD}, timeout=90).json()
        async def fake(route):
            r = await route.fetch(); d = await r.json(); d["caps"]["settings"] = False
            await route.fulfill(response=r, body=json.dumps(d))
        await ctx.route("**/api/travel/me", fake)
        pg = await ctx.new_page()
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector('[data-testid="nav-travel"]', timeout=90000)
        await pg.wait_for_timeout(8000)
        await pg.locator('[data-testid="nav-travel"]').click(); await pg.wait_for_timeout(1500)
        if not await pg.locator('#menu-travel').is_visible():
            await pg.locator('[data-testid="nav-travel"]').click(); await pg.wait_for_timeout(1500)
        subs = await pg.evaluate("() => Array.from(document.querySelectorAll('#menu-travel .sub-item')).filter(e=>e.offsetParent).map(e=>e.innerText)")
        print("visible subs:", subs)
        print("PASS" if "Settings" not in subs and len(subs) >= 5 else "FAIL", "travel-sub-settings hidden when caps.settings=false")
        await b.close()
asyncio.run(main())
