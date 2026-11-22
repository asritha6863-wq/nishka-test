"""pt.573 — desk portal Ticketing Dashboard 'Approval' column + Resend approval link (only TKT-QA572-UI-01 clicked). As 9001, then 9011."""
import asyncio
import json
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL as BASE, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R, BLOCKED, SENT = [], [], []
QA = {"TKT-QA572-UI-01", "TKT-QA572-UI-02", "TKT-QA572-UI-03"}


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def open_desk(b, eid):
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080})

    async def guard(route):
        rq = route.request
        url, m = rq.url.split("?")[0], rq.method
        if m == "POST" and url.endswith("/resend-approval"):
            tid = url.split("/tickets/")[1].split("/")[0]
            SENT.append(tid)
            if tid in QA:
                return await route.continue_()
            BLOCKED.append(f"{m} {url}"); return await route.abort()
        if m in ("POST", "PUT", "PATCH", "DELETE") and "/api/tickets" in url:
            BLOCKED.append(f"{m} {url}"); return await route.abort()
        return await route.continue_()
    await ctx.route("**/api/**", guard)
    pg = await ctx.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
    lr = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": QA_PWD}, timeout=120).json()
    await pg.goto(f"{BASE}/api/portal", wait_until="domcontentloaded")
    await pg.evaluate("([t,u]) => { localStorage.setItem('portal_token', t); localStorage.setItem('portal_user', u); }", [lr["access_token"], json.dumps(lr.get("user") or {})])
    await pg.goto(f"{BASE}/api/portal?page=ticket-dashboard", wait_until="domcontentloaded")
    await pg.get_by_text("All Tickets", exact=True).wait_for(timeout=150000)
    await pg.wait_for_timeout(2000)
    return ctx, pg


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx, pg = await open_desk(b, "9001")
        t = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        hdr = await pg.evaluate("() => { const h=[...document.querySelectorAll('h4')].find(x=>x.textContent.trim()==='All Tickets'); const tb=h&&h.nextElementSibling; return tb? [...tb.querySelectorAll('tr:first-child th')].map(x=>x.textContent):[] }")
        ok("last column 'Approval'", hdr and hdr[-1] == "Approval", str(hdr))
        for i in (1, 2, 3):
            tid = f"TKT-QA572-UI-0{i}"
            cell = await pg.evaluate(f"() => {{ const b=document.querySelector(\"[data-testid='tk-resend-{tid}']\"); return b? b.closest('td').innerText : null }}")
            ok(f"{tid} waiting + button", cell and "Waiting for QA-MANAGER (TEST)" in cell and "Resend approval link" in cell, str(cell))
        info = await pg.evaluate("""() => { const h=[...document.querySelectorAll('h4')].find(x=>x.textContent.trim()==='All Tickets'); const rows=[...h.nextElementSibling.querySelectorAll('tr')].slice(1);
            return rows.map(r => { const c=r.querySelectorAll('td'); return [c[0].innerText.trim(), c[5].innerText.trim(), c[c.length-1].innerText.trim()] }) }""")
        bad = [r for r in info if r[1] != "PENDING APPROVAL" and r[2]]
        ok("non-pending rows have empty cell", not bad, str(bad[:3]))
        print("  rows:", len(info), "pending w/ button:", sum(1 for r in info if 'Resend' in r[2]))
        btn = t("tk-resend-TKT-QA572-UI-01")
        await btn.scroll_into_view_if_needed()
        await btn.click()
        m = t("tk-resend-msg-TKT-QA572-UI-01")
        for _ in range(60):
            tx = await m.inner_text()
            if tx and tx != "Sending…":
                break
            await pg.wait_for_timeout(500)
        tx1 = await m.inner_text()
        ok("first resend → Fresh approval link sent", tx1.startswith("Fresh approval link sent to QA-MANAGER (TEST)"), tx1)
        await pg.screenshot(path=f"{SS}/pt573_desk_resend1.jpeg", quality=40)
        await btn.click()
        for _ in range(60):
            tx = await m.inner_text()
            if tx and tx != "Sending…" and tx != tx1:
                break
            await pg.wait_for_timeout(500)
        tx2 = await m.inner_text()
        col = await m.evaluate("e => getComputedStyle(e).color")
        ok("second → red 'just now'", "A fresh link went to QA-MANAGER (TEST) just now" in tx2 and "185, 28, 28" in col, f"{tx2} {col}")
        await pg.screenshot(path=f"{SS}/pt573_desk_resend2.jpeg", quality=40)
        ok("only QA UI-01 resend posted", SENT == ["TKT-QA572-UI-01", "TKT-QA572-UI-01"], str(SENT))
        ok("9001 no page errors", not pg.errs, str(pg.errs[:3]))
        await ctx.close()

        ctx, pg = await open_desk(b, "9011")
        t = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        await pg.wait_for_timeout(2000)
        has_rows = await pg.evaluate("() => document.body.innerText.includes('TKT-QA572-UI-01')")
        ok("9011 sees QA rows", has_rows)
        ok("9011 no resend buttons on own rows", all([await t(f"tk-resend-{x}").count() == 0 for x in QA]))
        ok("9011 pending box present", await t("tk-pending-count").count() == 1, await t("tk-pending-count").first.inner_text() if await t("tk-pending-count").count() else "")
        await pg.screenshot(path=f"{SS}/pt573_desk_9011.jpeg", quality=40)
        ok("9011 no page errors", not pg.errs, str(pg.errs[:3]))
        ok("no blocked writes", not BLOCKED, str(BLOCKED))
        await b.close()
    print(f"{sum(R)}/{len(R)} passed")


asyncio.run(main())
