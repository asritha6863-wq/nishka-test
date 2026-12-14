"""pt.644 — the screens: the phone Home card follows a change made in the portal when the person comes back to the tab; the request
names who its 'Dept Head' step is and where that is set (portal + app); the chain strip is a bill's chain; Settings lists the
department heads. ONLY QA DATA (the t644 fixtures: seeded here, cancelled / switched off at the end).
Run:  python3 /app/tests/ui644_edit_keeps_route.py   (~2 min)."""
import asyncio
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t644_edit_keeps_route as t  # noqa: E402
import ui617_view_as as u  # noqa: E402
import ui641_quote_po_transfer_receipt as h  # noqa: E402

ok, FAILS, T, BASE, B = t.ok, t.FAILS, h.T, h.BASE, t.B
SHOT = "/tmp/ui644_"
ROW = "my-pr-inbox-row-PR-QA644-B"


async def txt(fr, tid):
    return (await fr.locator(T(tid)).first.inner_text()).replace("\n", " ")


async def app_part(b, errs, Ad):
    ctx, pg = await u.app(b, "9012", errs)   # the department head, on his phone / in his browser tab
    await pg.locator(T(ROW)).first.wait_for(timeout=120000)
    r0 = await txt(pg, ROW)
    ok("app Home · the department head has the store issue waiting: Issue · no supplier · 'Your step: Qa644 Dept Head'", "ISSUE" in r0.upper() and "No supplier yet" in r0 and "Your step: Qa644 Dept Head" in r0, r0)
    r = requests.put(f"{t.PROC}/requisitions/{B}", json=t.bill_body(), headers=Ad, timeout=90)   # … meanwhile it is edited in the portal
    await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")   # he comes back to this tab
    try:
        await pg.wait_for_function("([id]) => { const e = document.querySelector(`[data-testid='${id}']`); return e && e.innerText.includes('QA644 Legacy Partners'); }", arg=[ROW], timeout=45000)
    except Exception:  # noqa: BLE001
        pass
    r1 = await txt(pg, ROW)
    ok("app Home · back on the tab the card has re-loaded by itself: Bill · the supplier · the new amount · still his step", r.status_code == 200 and " BILL " in r1.upper() and " ISSUE " not in r1.upper() and "QA644 Legacy Partners" in r1 and "3,200" in r1
       and "No supplier yet" not in r1 and "Your step: Qa644 Dept Head" in r1, r1)
    await pg.locator(T(ROW)).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SHOT + "home.jpg", type="jpeg", quality=45)
    await pg.goto(f"{BASE}/procurement/{B}", wait_until="domcontentloaded")
    await pg.locator(T("pr-detail-head-step")).first.wait_for(timeout=120000)
    hs = await txt(pg, "pr-detail-head-step")
    ok("app · the request says who its 'Qa644 Dept Head' is and where that is set", "QA-DIRECTOR (TEST) (9012) is the head of QA644" in hs and "Masters → Departments → QA644 → HOD" in hs and "has no Category Head" in hs, hs)
    await ctx.close()


async def portal_part(b, errs):
    ctx, pg = await h.portal_login(b, "9001", errs)
    await pg.goto(BASE + "/api/portal?page=procurement&route=" + h.quote(f"/requisitions/{B}", safe=""), wait_until="domcontentloaded")
    fr = await h.get_proc_frame(pg, 90000)
    await fr.wait_for_selector(T("pr-head-step"), timeout=90000)
    chain, behalf, hs = await txt(fr, "approval-chain"), await txt(fr, "pr-on-behalf"), await txt(fr, "pr-head-step")
    ok("portal · the chain strip is a bill's chain: … Qa644 Dept Head → money steps → Bill approved → Bill cleared, no HO store",
       "Qa644 Dept Head" in chain and "HO store" not in chain and "Bill approved" in chain and "Bill cleared" in chain and (await txt(fr, "pr-type-badge")).lower() == "bill / expense approval", chain)
    ok("portal · the admin reads who the step waits on by name (no more 'the named approver')", "(Qa644 Dept Head approval) is waiting on QA-DIRECTOR (TEST) (9012)" in behalf and "named approver" not in behalf, behalf)
    ok("portal · 'Who is “Qa644 Dept Head” on this request?' — the head of QA644, set in Masters → Departments; the category's own head in Settings",
       hs.startswith("Who is “Qa644 Dept Head” on this request?") and "QA-DIRECTOR (TEST) (9012) is the head of QA644" in hs and "Masters → Departments → QA644 → HOD" in hs
       and "Procurement → Settings → Request categories → QA644 Services (test)" in hs, hs)
    hist = (await fr.locator(T("pr-detail")).first.inner_text() if await fr.locator(T("pr-detail")).count() else await fr.locator("body").inner_text()).replace("\n", " ")
    ok("portal · the history has the line 'approval steps updated … approval steps now: Line Manager → Qa644 Dept Head → …'", "approval steps now: Line Manager → Qa644 Dept Head → " in hist, hist[-400:])
    await pg.screenshot(path=SHOT + "detail.jpg", type="jpeg", quality=45)
    await pg.goto(BASE + "/api/portal?page=procurement&route=" + h.quote("/settings", safe=""), wait_until="domcontentloaded")
    fr = await h.get_proc_frame(pg, 90000)
    await fr.wait_for_selector(T("settings-dept-heads"), timeout=90000)
    await fr.wait_for_selector(T("settings-dept-head-ADMINISTRATION"), timeout=30000)
    heads, chain_card = await txt(fr, "settings-dept-heads"), await txt(fr, "settings-chain")
    ok("portal · Settings lists the department heads of today and says where both kinds of head are set", heads.startswith("Department heads today") and "ADMINISTRATION — " in heads and "Masters → Departments → HOD" in heads
       and "Category Heads are set on the Request categories card" in chain_card, heads[:300])
    await fr.locator(T("settings-dept-heads")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SHOT + "settings.jpg", type="jpeg", quality=45)
    await ctx.close()


async def main():
    t.seed()
    errs = []
    try:
        Ad = t.login("9001")
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await app_part(b, errs, Ad)
                await portal_part(b, errs)
            finally:
                await b.close()
    finally:
        t.finish()
    ok("no page errors on these screens", not errs, errs[:3])
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
