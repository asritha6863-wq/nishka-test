"""pt.609 admin portal — the sign-in lives in an HttpOnly cookie: after a real sign-in through the screen no script on the page can find
a token (not in document.cookie, not in page storage, not in any answer), the portal and the Procurement screens inside it still work,
a reload keeps the session and Logout ends it. QA admin 9001 only; changes nothing."""
import asyncio
import os
import re
import sys

from dotenv import load_dotenv
from playwright.async_api import async_playwright

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PW = os.environ["QA_ADMIN_PASSWORD"]
COOKIE = "nishka_portal_session"
FAILS = []
JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.")
STORES = """() => { const out = {}; for (const st of [localStorage, sessionStorage]) for (let i = 0; i < st.length; i += 1) { const k = st.key(i); out[k] = st.getItem(k); } return out; }"""


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:300]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


async def session_cookie(ctx):
    return next((c for c in await ctx.cookies() if c["name"] == COOKIE), None)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1440, "height": 800})
        pg = await ctx.new_page()
        errs, bodies = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))

        async def grab(res):
            if "/api/" in res.url and res.request.resource_type in ("fetch", "xhr"):
                try:
                    bodies.append((res.url, await res.text(), res.headers.get("x-refreshed-token")))
                except Exception:  # noqa: BLE001
                    pass
        pg.on("response", lambda r: asyncio.ensure_future(grab(r)))

        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.evaluate("() => { localStorage.setItem('portal_token', 'old.kept.token'); localStorage.setItem('portal_user', JSON.stringify({ employee_id: '9001', name: 'X', role: 'superadmin' })); }")
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector("#login-emp-id", state="visible", timeout=120000)
        st = await pg.evaluate(STORES)
        ok("a sign-in kept the old way is dropped and the sign-in screen opens", "portal_token" not in st and "portal_user" not in st and await pg.locator("#main-app").is_hidden(), list(st))

        await pg.fill("#login-emp-id", "9001")
        await pg.fill("#login-pwd", PW)
        await pg.click("#login-btn")
        await pg.wait_for_selector("#main-app", state="visible", timeout=120000)
        await pg.wait_for_timeout(4000)
        ok("signing in through the screen opens the portal", (await pg.inner_text("#user-name")).strip() != "")
        c = await session_cookie(ctx)
        ok("the browser holds the session as an HttpOnly + Secure cookie", bool(c) and c["httpOnly"] is True and c["secure"] is True and c["path"] == "/api", c and {k: c[k] for k in ("httpOnly", "secure", "path", "sameSite")})
        ok("a script cannot read it: document.cookie has no session", COOKIE not in await pg.evaluate("() => document.cookie"))
        st = await pg.evaluate(STORES)
        ok("nothing token-like is kept in page storage", "portal_token" not in st and not any(JWT.search(str(v) or "") for v in st.values()), [k for k, v in st.items() if JWT.search(str(v) or "")])
        leaks = [u for u, body, hdr in bodies if hdr or (c and c["value"] in body) or '"access_token"' in body and "notification" not in u]
        ok("no answer the page received carried the session token", not leaks, leaks[:3])
        ok("a script-made call cannot get the token back either", await pg.evaluate("""async () => { const r = await fetch('/api/auth/me'); const t = await r.text();
            return r.status === 200 && !/eyJ[\\w-]{8,}\\.eyJ/.test(t) && !r.headers.get('X-Refreshed-Token') && !r.headers.get('Set-Cookie'); }"""))
        ok("portal pages load their data with the cookie", await pg.evaluate("async () => (await fetch('/api/security/blocked-attempts/summary')).status") == 200)
        url = await pg.evaluate("async () => { await _refreshDownloadToken(); return authUrl('/api/employees/export'); }")
        ok("download links carry only the 5-minute download token", "_tk=" in url and (not c or c["value"] not in url), url[:80])
        await pg.screenshot(path="/tmp/609_portal.jpg", quality=40, type="jpeg")

        await pg.goto(BASE + "/api/portal?page=procurement&route=/", wait_until="domcontentloaded")
        await pg.wait_for_selector("[data-testid='procurement-frame']", timeout=120000)
        fr = None
        for _ in range(120):
            fr = next((f for f in pg.frames if "/api/procurement-portal" in f.url), None)
            if fr and await fr.evaluate("() => (document.body.innerText || '').length") > 200:
                break
            await pg.wait_for_timeout(500)
        body = await fr.evaluate("() => document.body.innerText") if fr else ""
        ok("Procurement screens inside the portal open on the same cookie", len(body) > 200 and "Signing you in" not in body and await pg.locator("#main-app").is_visible(), body[:200])
        ok("Procurement screens get their data", bool(fr) and await fr.evaluate("async () => (await fetch('/api/procurement/me', { headers: { 'X-Portal-Session': '1' } })).status") == 200)
        st = await pg.evaluate(STORES)
        ok("…and keep no token in page storage", "portal_token" not in st and not any(JWT.search(str(v) or "") for v in st.values()))
        await pg.screenshot(path="/tmp/609_proc.jpg", quality=40, type="jpeg")

        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector("#main-app", state="visible", timeout=120000)
        ok("a reload keeps the person signed in", await pg.evaluate("async () => (await fetch('/api/auth/me')).status") == 200)

        await pg.evaluate("() => logout()")
        await pg.wait_for_selector("#login-emp-id", state="visible", timeout=60000)
        await pg.wait_for_timeout(3000)
        ok("Logout removes the cookie", await session_cookie(ctx) is None)
        ok("…and the portal's calls are refused afterwards", await pg.evaluate("async () => (await fetch('/api/auth/me')).status") == 401)
        ok("the old session is dead on the server", bool(c) and (await ctx.request.get(BASE + "/api/auth/me", headers={"X-Portal-Session": "1", "Cookie": f"{COOKIE}={c['value']}"})).status == 401)
        ok("no page errors", not errs, errs[:3])
        await b.close()


asyncio.run(main())
print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
