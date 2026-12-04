"""pt.601 UI — Travel settings lock. step: admin_view | staff | admin_add | admin_remove"""
import asyncio
import json
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R = []
STEP = sys.argv[1]
ST = sys.argv[2] if len(sys.argv) > 2 else "9011"


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def signin(ctx, eid):
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": eid, "password": QA_PWD}, timeout=90).json()
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: print("PAGEERROR", e))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
    await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
    return pg


async def frame_of(pg):
    for _ in range(60):
        for f in pg.frames:
            if "procurement-portal" in f.url:
                return f
        await pg.wait_for_timeout(1000)
    return None


async def portal_settings(pg, who):
    await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_selector('[data-testid="nav-travel"]', timeout=40000)
    await pg.wait_for_timeout(8000)
    await pg.locator('[data-testid="nav-travel"]').click()
    await pg.wait_for_timeout(1500)
    if not await pg.locator('#menu-travel').is_visible():
        await pg.locator('[data-testid="nav-travel"]').click()
        await pg.wait_for_timeout(1500)
    vis = await pg.locator('[data-testid="travel-sub-settings"]').is_visible()
    return vis


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        if STEP.startswith("admin"):
            pg = await signin(ctx, "9001")
            vis = await portal_settings(pg, "9001")
            ok("9001 sees travel-sub-settings", vis)
            await pg.locator('[data-testid="travel-sub-settings"]').click()
            fr = await frame_of(pg)
            ok("travel iframe", fr is not None)
            await fr.wait_for_selector('[data-testid="ts-access"]', timeout=90000)
            # card above Who is who
            order = await fr.evaluate("() => { const a=document.querySelector('[data-testid=ts-access]'), p=document.querySelector('[data-testid=ts-people]'); return !!(a&&p&&(a.compareDocumentPosition(p)&Node.DOCUMENT_POSITION_FOLLOWING)); }")
            ok("ts-access above ts-people", order)
            txt = await fr.locator('[data-testid="ts-access"]').first.inner_text()
            ok("card title", "WHO CAN OPEN TRAVEL SETTINGS" in txt.upper(), txt[:200].replace("\n", " | "))
            srch = fr.locator('[data-testid="ts-access-search"]')
            ok("admin picker editable", await srch.count() == 1)
            await pg.screenshot(path=f"{SS}/t601_ts_{STEP}.jpeg", quality=40)
            if STEP == "admin_add":
                await srch.fill(ST)
                await fr.wait_for_selector(f'[data-testid="ts-access-hit-{ST}"]', timeout=30000)
                await fr.locator(f'[data-testid="ts-access-hit-{ST}"]').click()
                ok("chip {ST}", await fr.locator(f'[data-testid="ts-access-chip-{ST}"]').count() == 1)
                await fr.locator('[data-testid="ts-save"]').click()
                await fr.wait_for_selector("text=Travel settings saved", timeout=30000)
                ok("saved toast", True)
            if STEP == "admin_remove":
                if await fr.locator(f'[data-testid="ts-access-remove-{ST}"]').count():
                    await fr.locator(f'[data-testid="ts-access-remove-{ST}"]').click()
                    await fr.locator('[data-testid="ts-save"]').click()
                    await fr.wait_for_selector("text=Travel settings saved", timeout=30000)
                    ok("removed + saved", True)
                else:
                    ok("{ST} chip present to remove", False)
            await pg.wait_for_timeout(1500)
            await pg.screenshot(path=f"{SS}/t601_ts_{STEP}_end.jpeg", quality=40)
        else:  # staff {ST}
            pg = await signin(ctx, ST)
            try:
                vis = await portal_settings(pg, ST)
                ok(f"{ST} travel-sub-settings visible={vis} (expected={STEP=='staff_in'})", vis == (STEP == "staff_in"))
                subs = await pg.evaluate("() => Array.from(document.querySelectorAll('#menu-travel .sub-item')).filter(e=>e.offsetParent).map(e=>e.innerText)")
                print("visible travel subs:", subs)
            except Exception as e:
                ok("{ST} portal travel nav", False, str(e)[:200])
            sp = await ctx.new_page()
            await sp.goto(f"{BASE_URL}/api/procurement-portal/travel/settings?embed=1", wait_until="domcontentloaded")
            if STEP == "staff_out":
                try:
                    await sp.wait_for_selector('[data-testid="ts-locked"]', timeout=60000)
                    t = await sp.locator('[data-testid="ts-locked"]').inner_text()
                    ok("ts-locked notice", "only for admins" in t, t)
                    ok("no spinner left", await sp.locator("text=Loading").count() == 0)
                except Exception as e:
                    ok("ts-locked notice", False, str(e)[:200])
                nav = await sp.evaluate("() => Array.from(document.querySelectorAll('a[href*=\"/travel/settings\"]')).filter(e=>e.offsetParent).map(e=>e.innerText)")
                ok("SPA settings link hidden", not nav, str(nav))
            else:
                await sp.wait_for_selector('[data-testid="ts-access"]', timeout=60000)
                ok("ts-save present (editable)", await sp.locator('[data-testid="ts-save"]').count() == 1)
                ok("no read-only notice", await sp.locator('[data-testid="ts-readonly"]').count() == 0)
                ok("ts-access disabled (no search)", await sp.locator('[data-testid="ts-access-search"]').count() == 0)
                ok("ts-access shows {ST} chip", await sp.locator(f'[data-testid="ts-access-chip-{ST}"]').count() == 1)
                ok("no remove btn on chip", await sp.locator(f'[data-testid="ts-access-remove-{ST}"]').count() == 0)
                ok("other pickers editable", await sp.locator('[data-testid="ts-ops-search"]').count() == 1)
                nav = await sp.evaluate("() => Array.from(document.querySelectorAll('a[href*=\"/travel/settings\"]')).filter(e=>e.offsetParent).map(e=>e.innerText)")
                ok("SPA settings link shown", bool(nav), str(nav))
            await sp.screenshot(path=f"{SS}/t601_ts_{STEP}.jpeg", quality=40)
        await b.close()
    print(f"\n{sum(R)}/{len(R)} passed")


asyncio.run(main())
