"""pt.599 — admin portal Scheme Customers: upload check card (newest paid date / as-of / previous) → Cancel. Never saves (non-preview upload POSTs are aborted)."""
import asyncio
import datetime as dt
import json
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R = []
F = "/app/.qa_tmp/QA599_scheme_check.xlsx"


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    today = (dt.datetime.utcnow() + dt.timedelta(hours=4)).date()
    T, Y = today.strftime("%d/%m/%Y"), (today - dt.timedelta(days=1)).strftime("%d/%m/%Y")
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": QA_PWD}, timeout=90).json()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        pg = await ctx.new_page()
        errs, ups, blocked = [], [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: (print("DIALOG:", d.message), asyncio.ensure_future(d.dismiss())))
        async def guard(route):
            r = route.request
            if r.method == "POST" and "/upload" in r.url:
                ups.append(r.url)
                if "preview=true" not in r.url:
                    blocked.append(r.url); print("BLOCKED", r.url); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/**", guard)
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector('[data-testid="nav-dashboard"], [data-testid="nav-tutorials"]', timeout=90000)
        await pg.evaluate("() => navigate('scheme-customers')")
        await pg.wait_for_selector('#scu-file', state="attached", timeout=120000)
        await pg.wait_for_selector('[data-testid="scu-upload-history"]', timeout=60000)
        await pg.wait_for_timeout(1500)
        hist0 = await pg.locator('#scu-hist-body tr').count()
        hist0_txt = await pg.locator('#scu-hist-body').inner_text()
        btn = pg.locator('[data-testid="scu-upload-btn"]')
        ok("upload btn disabled before file", await btn.is_disabled())
        await pg.set_input_files('#scu-file', F)
        await pg.wait_for_timeout(300)
        ok("drop shows filename", "QA599_scheme_check.xlsx" in await pg.locator('#scu-drop').inner_text())
        await btn.click()
        seen_checking = False
        for _ in range(40):
            t = await btn.inner_text()
            if "Checking" in t: seen_checking = True
            if await pg.locator('[data-testid="scu-check"]').count(): break
            await pg.wait_for_timeout(250)
        ok("button shows Checking…", seen_checking)
        await pg.wait_for_selector('[data-testid="scu-check"]', timeout=90000)
        g = lambda k: pg.locator(f'[data-testid="scu-check-{k}"]').inner_text()
        newest, asof, prev, rows = await g("newest"), await g("asof"), await g("prev"), await g("rows")
        warn = await g("warnings") if await pg.locator('[data-testid="scu-check-warnings"]').count() else ""
        print("newest:", newest, "| asof:", asof, "| prev:", prev, "| rows:", rows, "| warn:", warn)
        ok("newest = today", T in newest, newest)
        ok("as of = yesterday", Y in asof, asof)
        ok("prev shown", prev.startswith("as of ") or prev == "none yet", prev)
        ok("rows 2 · new 2", rows.startswith("2") and "new 2" in rows, rows)
        ok("warning mentions today/day before", "today" in warn.lower() and "day before" in warn.lower(), warn)
        ok("save + cancel buttons", await pg.locator('[data-testid="scu-check-save"]').count() == 1 and await pg.locator('[data-testid="scu-check-cancel"]').count() == 1)
        ok("main btn text after check", "Checked" in await btn.inner_text(), await btn.inner_text())
        await pg.locator('[data-testid="scu-check"]').scroll_into_view_if_needed()
        await pg.screenshot(path=f"{SS}/t599_portal_check.jpeg", quality=40)
        h1 = await pg.locator('#scu-hist-body').inner_text()
        ok("history unchanged after check", h1 == hist0_txt)
        await pg.locator('[data-testid="scu-check-cancel"]').click(); await pg.wait_for_timeout(500)
        ok("card gone after cancel", await pg.locator('[data-testid="scu-check"]').count() == 0)
        ok("file input reset", await pg.evaluate("() => document.getElementById('scu-file').files.length") == 0)
        ok("drop text reset", "Click to select" in await pg.locator('#scu-drop').inner_text())
        ok("upload btn disabled again", await btn.is_disabled())
        await pg.evaluate("() => navigate('scheme-customers')")
        await pg.wait_for_selector('[data-testid="scu-upload-history"]', timeout=60000); await pg.wait_for_timeout(1500)
        h2 = await pg.locator('#scu-hist-body').inner_text()
        ok("no new upload in history (reload)", h2 == hist0_txt and "QA599" not in h2, f"{hist0} rows")
        # edge: pick a file again while check card visible → is the card cleared?
        await pg.set_input_files('#scu-file', F); await btn.click()
        await pg.wait_for_selector('[data-testid="scu-check"]', timeout=90000)
        await pg.set_input_files('#scu-file', F); await pg.wait_for_timeout(400)
        still = await pg.locator('[data-testid="scu-check"]').count()
        print("EDGE: re-picking a file while the check card is shown — card still shown:", bool(still), "| btn enabled:", await btn.is_enabled())
        await pg.locator('[data-testid="scu-check-cancel"]').click() if still else None
        ok("only preview upload POSTs sent", not blocked and all("preview=true" in u for u in ups), str(ups))
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")


asyncio.run(main())
