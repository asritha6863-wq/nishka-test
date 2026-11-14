"""pt.519 UI (T1): Expo — C3 PaymentApprovals Mark paid sheet requires a slip (QA PAYRQ from _pt517_ui_seed only; never confirms). Run: python3 /app/tests/ui_pt519_expo_pay.py PAYRQ-B"""
import asyncio, base64, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
REQ = sys.argv[1]
SLIP = "/tmp/qa519-slip.png"
open(SLIP, "wb").write(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


def T(i):
    return f"[data-testid='{i}']"


async def disabled(pg, sel):
    loc = pg.locator(sel).last
    return (await loc.get_attribute("aria-disabled")) == "true" or await loc.is_disabled()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        pg = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(10000)
        try:
            await pg.goto(BASE_URL + "/procurement", wait_until="domcontentloaded")
            await pg.locator(T("procurement-tab-approvals")).last.wait_for(state="visible", timeout=60000)
            await pg.locator(T("procurement-tab-approvals")).last.click(force=True)
            await pg.locator(T("pay-approvals")).last.wait_for(state="visible", timeout=40000)
            btn = pg.locator(T(f"pay-mark-btn-{REQ}")).last
            await btn.wait_for(state="visible", timeout=30000); await btn.scroll_into_view_if_needed(); await btn.click(force=True)
            await pg.locator(T("pay-mark-modal")).last.wait_for(state="visible", timeout=10000)
            mt = await pg.locator(T("pay-mark-modal")).last.inner_text()
            res("C3 sheet 'Payment slip (required)'", "Payment slip (required)" in mt, mt[:250])
            res("C3 three buttons", all([await pg.locator(T(f"pay-mark-slip-{k}")).count() for k in ("file", "photo", "camera")]))
            await pg.locator(T("pay-mark-ref")).last.fill("QA519-TT9")
            res("C3 confirm disabled w/ ref only", await disabled(pg, T("pay-sheet-confirm")))
            async with pg.expect_file_chooser(timeout=15000) as fc:
                await pg.locator(T("pay-mark-slip-file")).last.click(force=True)
            await (await fc.value).set_files(SLIP)
            await pg.locator(T("pay-mark-slip-name")).last.wait_for(state="visible", timeout=30000)
            res("C3 slip name shown", True, await pg.locator(T("pay-mark-slip-name")).last.inner_text())
            res("C3 confirm enabled after slip", not await disabled(pg, T("pay-sheet-confirm")))
            await pg.screenshot(path="/tmp/pt519_expo_paysheet.jpg", quality=40, type="jpeg")
            await pg.locator(T("pay-sheet-cancel")).last.click(force=True)
        except Exception as e:
            res("C3 flow", False, e); await pg.screenshot(path="/tmp/pt519_expo_pay_fail.jpg", quality=40, type="jpeg")
        res("no page errors", not errs, errs[:3])
        await b.close()
    print("TOTAL", sum(1 for _, o in OUT if o), "/", len(OUT))

asyncio.run(main())
