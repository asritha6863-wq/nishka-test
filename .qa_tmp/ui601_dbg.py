import asyncio, json, sys
import requests
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        for eid in ["9001", "9013"]:
            ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
            lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": eid, "password": QA_PWD}, timeout=90).json()
            tok = lr["access_token"]
            me = requests.get(f"{BASE_URL}/api/travel/me", headers={"Authorization": f"Bearer {tok}"}, timeout=60)
            print(eid, "travel/me", me.status_code, str(me.json().get("caps") if me.ok else me.text)[:300])
            st = requests.get(f"{BASE_URL}/api/travel/settings", headers={"Authorization": f"Bearer {tok}"}, timeout=60)
            print(eid, "travel/settings", st.status_code, st.text[:200] if not st.ok else "ok")
            pg = await ctx.new_page()
            logs = []
            pg.on("console", lambda m: logs.append(m.text))
            pg.on("response", lambda r: logs.append(f"{r.status} {r.url}") if "/api/travel" in r.url else None)
            await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
            await pg.context.add_cookies([{"name": "nishka_portal_session", "value": tok, "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
            await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
            await pg.wait_for_timeout(15000)
            info = await pg.evaluate("() => { const n=document.querySelector('[data-testid=nav-travel]'); const s=document.getElementById('travel-sub-settings'); const m=document.getElementById('menu-travel'); return {nav: !!n, navVis: n? !!n.offsetParent:null, sub: s? s.style.display: 'none-el', menuCls: m? m.className: null, menuDisp: m? getComputedStyle(m).display:null}; }")
            print(eid, "portal", info)
            await pg.screenshot(path=f"/app/.screenshots/t601_dbg_portal_{eid}.jpeg", quality=40)
            sp = await ctx.new_page()
            sp.on("response", lambda r: logs.append(f"SPA {r.status} {r.url}") if "/api/" in r.url and "assets" not in r.url else None)
            await sp.goto(f"{BASE_URL}/api/procurement-portal/travel/settings", wait_until="domcontentloaded")
            await sp.wait_for_timeout(15000)
            body = await sp.locator("body").inner_text()
            print(eid, "SPA body:", body[:600].replace("\n", " | "))
            print("\n".join(l for l in logs if "travel" in l or "SPA" in l)[:2500])
            await sp.screenshot(path=f"/app/.screenshots/t601_dbg_spa_{eid}.jpeg", quality=40)
            await ctx.close()
        await b.close()

asyncio.run(main())
