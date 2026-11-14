"""pt.517 UI (T1): Expo web — PaymentApprovals card (9012 reject-modal + approve 0001, 9011 mark paid 0002).
Seed: python3 /app/tests/_pt517_ui_seed.py (ALWAYS --remove). Run: python3 /app/tests/ui_pt517_expo.py"""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


def T(i):
    return f"[data-testid='{i}']"


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(10000)
    return ctx, pg, errs


async def txt(pg, sel):
    try:
        return await pg.locator(sel).last.inner_text(timeout=5000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"


async def click(pg, sel):
    loc = pg.locator(sel).last
    await loc.scroll_into_view_if_needed()
    await loc.click(force=True)


async def disabled(pg, sel):
    loc = pg.locator(sel).last
    a = await loc.get_attribute("aria-disabled")
    return a == "true" or await loc.is_disabled()


async def open_tab(pg):
    await pg.goto(BASE_URL + "/procurement", wait_until="domcontentloaded")
    await pg.locator(T("procurement-tab-approvals")).last.wait_for(state="visible", timeout=60000)
    await click(pg, T("procurement-tab-approvals"))
    await pg.locator(T("pay-approvals")).last.wait_for(state="visible", timeout=40000)


async def wait_gone(pg, sel, secs=30):
    for _ in range(secs):
        if await pg.locator(sel).count() == 0:
            return True
        await pg.wait_for_timeout(1000)
    return False


async def director(b):
    ctx, pg, errs = await session(b, "9012")
    try:
        await open_tab(pg)
        row = await txt(pg, T("pay-approve-PAYRQ-2026-0001"))
        res("9012 row 0001", "157.50" in row and "QA516 Supplier" in row and "PO-2099-9516" in row and "50%" in row, row)
        res("0003 not listed (rejected)", await pg.locator(T("pay-approve-PAYRQ-2026-0003")).count() == 0)
        await click(pg, T("pay-reject-btn-PAYRQ-2026-0001"))
        await pg.locator(T("pay-reject-modal")).last.wait_for(state="visible", timeout=10000)
        res("reject modal opens", True)
        res("confirm disabled empty", await disabled(pg, T("pay-sheet-confirm")))
        await pg.locator(T("pay-reject-note")).last.fill("ab")
        res("confirm disabled 2 chars", await disabled(pg, T("pay-sheet-confirm")))
        await pg.locator(T("pay-reject-note")).last.fill("abc")
        res("confirm enabled 3 chars", not await disabled(pg, T("pay-sheet-confirm")))
        await click(pg, T("pay-sheet-cancel"))
        res("cancel closes", await wait_gone(pg, T("pay-reject-note"), 5))
        await pg.screenshot(path="/app/tests/pt517_expo_9012.jpg", quality=40, type="jpeg")
        await click(pg, T("pay-approve-btn-PAYRQ-2026-0001"))
        gone = await wait_gone(pg, T("pay-approve-PAYRQ-2026-0001"), 30)
        res("approval msg", True, await txt(pg, T("pay-approvals-msg")))
        res("row leaves 9012 list", gone)
        res("no page errors", not errs, errs[:2])
    except Exception as e:
        res("9012 flow", False, e)
    await ctx.close()


async def manager(b):
    ctx, pg, errs = await session(b, "9011")
    try:
        await open_tab(pg)
        card = await txt(pg, T("pay-approvals"))
        res("9011 'to make' heading", "to make" in card.lower(), card[:200])
        res("pay-make 0002", await pg.locator(T("pay-make-PAYRQ-2026-0002")).count() >= 1, await txt(pg, T("pay-make-PAYRQ-2026-0002")))
        res("pay-make 0001 (after 9012 approved)", await pg.locator(T("pay-make-PAYRQ-2026-0001")).count() >= 1)
        await click(pg, T("pay-mark-btn-PAYRQ-2026-0002"))
        await pg.locator(T("pay-mark-modal")).last.wait_for(state="visible", timeout=10000)
        res("mark modal", True)
        res("confirm disabled no ref", await disabled(pg, T("pay-sheet-confirm")))
        await pg.locator(T("pay-mark-ref")).last.fill("QA517-TT8")
        res("confirm enabled with ref", not await disabled(pg, T("pay-sheet-confirm")))
        await pg.screenshot(path="/app/tests/pt517_expo_9011_modal.jpg", quality=40, type="jpeg")
        await click(pg, T("pay-sheet-confirm"))
        gone = await wait_gone(pg, T("pay-make-PAYRQ-2026-0002"), 30)
        m = await txt(pg, T("pay-approvals-msg"))
        res("marked paid msg", "paid" in m.lower(), m)
        res("row 0002 disappears", gone)
        await pg.screenshot(path="/app/tests/pt517_expo_9011.jpg", quality=40, type="jpeg")
        res("no page errors", not errs, errs[:2])
    except Exception as e:
        res("9011 flow", False, e)
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        await director(b)
        await manager(b)
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} passed")

asyncio.run(main())
