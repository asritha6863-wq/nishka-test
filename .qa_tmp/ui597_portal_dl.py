import asyncio, json, sys, requests
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD
async def main():
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": QA_PWD}, timeout=90).json()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
        pg = await ctx.new_page()
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector('[data-testid="nav-tutorials"]', timeout=90000)
        await pg.locator('[data-testid="nav-tutorials"]').click()
        await pg.wait_for_selector('[data-testid="tu-table"]', timeout=90000)
        ctx.on('response', lambda r: print('RESP', r.status, r.url.split('_tk')[0][:110], r.headers.get('content-type')) if '/download' in r.url else None)
        ctx.on('requestfailed', lambda r: print('REQFAIL', r.url[:100], r.failure) if '/download' in r.url else None)
        await pg.select_option('[data-testid="tu-dl-lang-attendance"]', 'tl')
        for fmt in ["pdf", "pptx"]:
            got = []
            ctx.on("page", lambda np_: np_.on("download", lambda d: got.append(d)))
            await pg.locator(f'[data-testid="tu-dl-{fmt}-attendance"]').click()
            for _ in range(60):
                if got: break
                await pg.wait_for_timeout(1000)
            if got:
                path = await got[0].path(); import os
                print("PASS", fmt, got[0].suggested_filename, os.path.getsize(path), got[0].url.split('?')[0])
            else:
                print("FAIL", fmt, [x.url for x in ctx.pages])
        await pg.screenshot(path="/app/.screenshots/t597_portal_after_dl.jpeg", quality=40)
        await b.close()
asyncio.run(main())
