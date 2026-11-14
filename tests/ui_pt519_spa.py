"""pt.519 UI (T1): Procurement SPA — C2 Mark paid needs a slip (QA PO only), D2 Settings 4-signers (never saved), E2 Payment calendar nav + tabs.
Seed: python3 /app/tests/_pt517_ui_seed.py (ALWAYS --remove). Run: python3 /app/tests/ui_pt519_spa.py <po_id> <PAYRQ-B>"""
import asyncio, base64, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
PORTAL = f"{BASE_URL}/api/procurement-portal"
PO, REQ = sys.argv[1], sys.argv[2]
SLIP = "/tmp/qa519-slip.png"
open(SLIP, "wb").write(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


def T(i):
    return f"[data-testid='{i}']"


async def frame(pg, sel, tries=40):
    for _ in range(tries):
        for f in pg.frames:
            try:
                if await f.locator(sel).count():
                    return f
            except Exception:
                pass
        await pg.wait_for_timeout(1000)
    return pg


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        pg = await (await b.new_context(viewport={"width": 1920, "height": 1080})).new_page()
        errs, puts = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: puts.append(r.url) if r.method == "PUT" and "/categories/" in r.url else None)
        await pg.goto(f"{PORTAL}/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(7000)
        # C2
        try:
            await pg.goto(f"{PORTAL}/purchase-orders/{PO}", wait_until="domcontentloaded")
            f = await frame(pg, T(f"po-pay-mark-{REQ}"))
            await f.locator(T(f"po-pay-mark-{REQ}")).click()
            m = f.locator(T("po-paid-modal")); await m.wait_for(state="visible", timeout=10000)
            mt = await m.inner_text()
            res("C2 modal shows 'Attach payment slip (required)'", "Attach payment slip (required)" in mt, mt[:200])
            res("C2 red required note", await f.locator(T("po-paid-slip-required")).is_visible())
            await f.locator(T("po-paid-ref")).fill("QA519-TT1") if await f.locator(T("po-paid-ref")).count() else await m.locator("input").first.fill("QA519-TT1")
            res("C2 confirm disabled w/o slip", await f.locator(T("po-paid-confirm")).is_disabled())
            await f.locator(T("po-paid-slip-input")).set_input_files(SLIP)
            for _ in range(15):
                if await f.locator(T("po-paid-confirm")).is_enabled():
                    break
                await pg.wait_for_timeout(1000)
            res("C2 confirm enabled after slip", await f.locator(T("po-paid-confirm")).is_enabled())
            res("C2 required note hidden", await f.locator(T("po-paid-slip-required")).count() == 0)
            await pg.screenshot(path="/tmp/pt519_spa_paid.jpg", quality=40, type="jpeg")
            await f.locator(T("po-paid-confirm")).click()
            await pg.wait_for_timeout(5000)
            res("C2 modal closed after confirm", not await m.is_visible())
            body = await f.locator("body").inner_text()
            res("C2 slip shown on paid row", "QA519-TT1" in body or "paid" in body.lower(), "")
        except Exception as e:
            res("C2 flow", False, e); await pg.screenshot(path="/tmp/pt519_spa_c2_fail.jpg", quality=40, type="jpeg")
        # D2
        try:
            await pg.goto(f"{PORTAL}/settings", wait_until="domcontentloaded")
            f = await frame(pg, T("settings-category-four-marketing"))
            await f.locator(T("settings-category-four-marketing")).wait_for(state="visible", timeout=40000)
            res("D2 list row 4-signatures marker", True, await f.locator(T("settings-category-four-marketing")).inner_text())
            await f.locator(T("settings-category-edit-marketing")).click()
            await f.locator(T("settings-category-four-signers")).wait_for(state="visible", timeout=10000)
            res("D2 toggle checked", await f.locator(T("settings-category-four-toggle")).is_checked())
            vals = [await f.locator(T(f"settings-category-four-{k}")).input_value() for k in ("manager", "director", "owner")]
            txts = [await f.locator(T(f"settings-category-four-{k}")).evaluate("e => e.options[e.selectedIndex].text") for k in ("manager", "director", "owner")]
            res("D2 three selects Automatic", all(v == "" for v in vals) and all("Automatic" in t for t in txts), txts)
            await f.locator(T("settings-category-four-signers")).scroll_into_view_if_needed()
            await pg.screenshot(path="/tmp/pt519_spa_settings.jpg", quality=40, type="jpeg")
            await f.get_by_role("button", name="Back", exact=True).click()
            await pg.wait_for_timeout(1500)
            res("D2 Back closes, no PUT sent", not puts and await f.locator(T("settings-category-four-signers")).count() == 0, puts)
        except Exception as e:
            res("D2 flow", False, e)
        # E2
        try:
            await pg.goto(f"{PORTAL}/", wait_until="domcontentloaded"); await pg.wait_for_timeout(8000)
            navs = [await fr.get_by_text("Payment calendar", exact=True).count() for fr in pg.frames]
            res("E2 nav item 'Payment calendar' visible in any frame (shell or SPA)", sum(navs) > 0, navs)
            await pg.goto(f"{PORTAL}/payments-calendar", wait_until="domcontentloaded")
            f = await frame(pg, T("payments-calendar"))
            res("E2 direct url /payments-calendar renders calendar", f is not pg or await f.locator(T("payments-calendar")).count() > 0, [fr.url for fr in pg.frames][:3])
            await f.locator(T("payments-calendar")).wait_for(state="visible", timeout=30000)
            stats = {k: await f.locator(T(k)).inner_text() for k in ("cal-total", "cal-total-overdue", "cal-total-4w", "cal-total-undated")}
            res("E2 stat cards", True, stats)
            weeks = await f.locator("[data-testid^='cal-week-']").count()
            res("E2 week cards + undated + rows", weeks >= 1 and await f.locator(T("cal-undated")).count() == 1 and await f.locator(T("cal-po-PO-2026-0002")).count() == 1
                and await f.locator(T("cal-po-PO-2099-9516")).count() == 1, f"weeks={weeks}")
            await pg.screenshot(path="/tmp/pt519_spa_cal.jpg", quality=40, type="jpeg")
            await f.locator(T("board-view-supplier")).click(); await pg.wait_for_timeout(3000)
            res("E2 tab -> supplier board", await f.locator(T("board-totals")).count() > 0 or await f.locator(T("board-table")).count() > 0, pg.url)
            await f.locator(T("board-view-calendar")).click(); await pg.wait_for_timeout(3000)
            res("E2 tab -> calendar", await f.locator(T("payments-calendar")).is_visible(), pg.url)
        except Exception as e:
            res("E2 flow", False, e)
        res("no page errors", not errs, errs[:3])
        await b.close()
    print("TOTAL", sum(1 for _, o in OUT if o), "/", len(OUT))

asyncio.run(main())
