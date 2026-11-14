"""pt.518 UI (T1): Expo web — Paid vs unpaid board (9001 sees entry card + board, 9013 does not).
Seed: python3 /app/tests/_pt517_ui_seed.py (ALWAYS --remove). Run: python3 /app/tests/ui_pt518_expo.py"""
import asyncio, re, sys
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


async def overview(pg):
    await pg.goto(BASE_URL + "/procurement", wait_until="domcontentloaded")
    await pg.wait_for_timeout(12000)


async def admin(b):
    ctx, pg, errs = await session(b, "9001")
    try:
        await overview(pg)
        await pg.locator(T("procurement-payments-board")).last.wait_for(state="visible", timeout=40000)
        res("entry card 'Paid vs unpaid'", "paid vs unpaid" in (await txt(pg, T("procurement-payments-board"))).lower())
        await click(pg, T("procurement-payments-board"))
        await pg.locator(T("payments-board-screen")).last.wait_for(state="visible", timeout=30000)
        res("payments-board-screen", True)
        await pg.locator(T("payments-board-totals")).last.wait_for(state="visible", timeout=40000)
        res("totals", True, await txt(pg, T("payments-board-totals")))
        cards = await pg.locator("[data-testid^='board-supplier-']").evaluate_all("e => e.map(x => [x.dataset.testid, x.innerText.split('\\n')[0]])")
        idx = next((c[0].split("-")[-1] for c in cards if "QA516 Supplier" in c[1]), None)
        res("QA516 Supplier card", idx is not None, cards)
        await click(pg, T(f"board-toggle-{idx}"))
        await pg.locator(T("board-po-PO-2099-9516")).last.wait_for(state="visible", timeout=10000)
        pt = await txt(pg, T("board-po-PO-2099-9516"))
        res("PO row expanded", "PO-2099-9516" in pt, pt)
        res("amounts 2 decimals", re.search(r"\d+\.\d{2}\b", pt) is not None and re.search(r"\d+\.\d{1}\b(?!\d)", pt) is None, pt)
        await pg.screenshot(path="/app/tests/pt518_expo_board.jpg", quality=40, type="jpeg")
        await click(pg, T("payments-board-back"))
        await pg.wait_for_timeout(4000)
        back = await pg.locator(T("procurement-payments-board")).count()
        res("back button returns", back >= 1 and "payments-board" not in pg.url, pg.url)
        res("9001 no page errors", not errs, errs[:2])
    except Exception as e:
        res("9001 flow", False, e)
        await pg.screenshot(path="/app/tests/pt518_expo_fail.jpg", quality=40, type="jpeg")
    await ctx.close()


async def staff(b):
    ctx, pg, errs = await session(b, "9013")
    try:
        await overview(pg)
        n = await pg.locator(T("procurement-payments-board")).count()
        res("9013 no payments-board card", n == 0, pg.url)
        await pg.screenshot(path="/app/tests/pt518_expo_9013.jpg", quality=40, type="jpeg")
    except Exception as e:
        res("9013 flow", False, e)
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        await admin(b)
        await staff(b)
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} passed")

asyncio.run(main())
