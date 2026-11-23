# pt.580 — Expo app (390x844) quote-scan review totals/discount/VAT, request detail VAT split, new request VAT split (write-guarded)
import asyncio, os, sys
from playwright.async_api import async_playwright

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
SCAN = sys.argv[1] if len(sys.argv) > 1 else "e73d647e-b935-4600-bffb-52454fa76f3d"
SS = "/app/.screenshots"
R, BLOCKED = [], []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    os.makedirs(SS, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get('PW_EXE') or None)
        ctx = await b.new_context(viewport={"width": 390, "height": 844})

        async def guard(route):
            rq = route.request
            url, m = rq.url.split("?")[0], rq.method
            if m in ("POST", "PUT", "PATCH", "DELETE") and "/api/" in url and not url.endswith("/api/login") \
                    and not any(x in url for x in ("/push", "/token", "/device", "/presence", "/heartbeat", "/logs", "/analytics", "/activity")):
                BLOCKED.append(f"{m} {url}"); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/**", guard)
        pg = await ctx.new_page()
        pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=150000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
        for _ in range(120):
            await pg.wait_for_timeout(1000)
            if await pg.evaluate("() => Object.keys(localStorage).some(k => /token/i.test(k) && localStorage.getItem(k))") and await pg.locator("input[type=password]").count() == 0:
                break
        await pg.wait_for_timeout(3000)
        print("logged in", pg.url, flush=True)
        t = lambda k: pg.locator(f'[data-testid="{k}"]')

        async def val(k):
            el = t(k).first
            if not await el.count():
                return None
            tag = await el.evaluate("e => e.tagName")
            return await el.input_value() if tag in ("INPUT", "TEXTAREA") else (await el.inner_text()).strip().replace("\n", " ")

        async def state(lbl):
            s = {k: await val(k) for k in ("quote-scan-line-total-0", "quote-scan-subtotal", "quote-scan-vat", "quote-scan-total")}
            s["mismatch"] = await t("quote-scan-total-mismatch").count()
            c = t("quote-scan-create").first
            s["create_disabled"] = (await c.get_attribute("aria-disabled")) == "true" if await c.count() else None
            print(lbl, s, flush=True)
            return s

        # quote scan review
        await pg.goto(f"{BASE_URL}/procurement/quote-scan?scan_id={SCAN}", wait_until="domcontentloaded")
        try:
            await t("quote-scan-line-price-0").first.wait_for(state="attached", timeout=150000)
            await pg.wait_for_timeout(2000)
            for k in ("quote-scan-line-price-0", "quote-scan-line-discount-0", "quote-scan-line-total-0", "quote-scan-subtotal", "quote-scan-vat-toggle",
                      "quote-scan-vat", "quote-scan-total", "quote-scan-final-amount", "quote-scan-discount-total"):
                print(k, "=>", repr(await val(k)), flush=True)
            s = await state("initial")
            ok("expo qs initial no mismatch", s["mismatch"] == 0 and s["create_disabled"] is False)
            await pg.screenshot(path=f"{SS}/pt580_expo_qs_1.jpeg", quality=40)
            await t("quote-scan-line-discount-0").first.fill("100"); await pg.wait_for_timeout(800)
            s = await state("discount 100")
            ok("expo qs mismatch shown + create disabled", s["mismatch"] == 1 and s["create_disabled"] is True, await val("quote-scan-total-mismatch"))
            await t("quote-scan-total-mismatch").first.scroll_into_view_if_needed()
            await pg.screenshot(path=f"{SS}/pt580_expo_qs_mismatch.jpeg", quality=40)
            await t("quote-scan-line-discount-0").first.fill(""); await pg.wait_for_timeout(800)
            s = await state("discount cleared")
            ok("expo qs fixed re-enables", s["mismatch"] == 0 and s["create_disabled"] is False)
            await t("quote-scan-vat-toggle").first.click(); await pg.wait_for_timeout(800)
            s = await state("VAT off")
            ok("expo qs VAT off -> vat 0 + mismatch", (s["quote-scan-vat"] or "").find("0.00") >= 0 and s["mismatch"] == 1)
            await t("quote-scan-vat-toggle").first.click(); await pg.wait_for_timeout(800)
            await state("VAT on")
        except Exception as e:
            ok("expo quote scan", False, str(e)[:200])
            await pg.screenshot(path=f"{SS}/pt580_expo_qs_fail.jpeg", quality=40)

        # request detail
        await pg.goto(f"{BASE_URL}/procurement/65294d19-b340-43a2-a879-20ccdc0bf2a6", wait_until="domcontentloaded")
        try:
            await t("pr-detail-vat-split").first.wait_for(state="attached", timeout=150000)
            await pg.wait_for_timeout(1500)
            vs, dc = await val("pr-detail-vat-split"), await val("pr-detail-discount-0")
            ok("expo pr vat split", "incl. VAT 5%" in (vs or ""), vs)
            ok("expo pr discount line", "less discount" in (dc or "") and "6,508" in (dc or ""), dc)
            await t("pr-detail-vat-split").first.scroll_into_view_if_needed()
            await pg.screenshot(path=f"{SS}/pt580_expo_pr.jpeg", quality=40)
        except Exception as e:
            ok("expo pr detail", False, str(e)[:200])
            await pg.screenshot(path=f"{SS}/pt580_expo_pr_fail.jpeg", quality=40)

        # new request
        await pg.goto(f"{BASE_URL}/procurement/new-requisition", wait_until="domcontentloaded")
        try:
            await t("pr-line-desc-0").first.wait_for(state="attached", timeout=150000)
            await pg.wait_for_timeout(1500)
            await t("pr-line-desc-0").first.fill("QA-TEST-580 expo line")
            await t("pr-line-qty-0").first.fill("2")
            await t("pr-line-price-0").first.fill("100")
            await pg.wait_for_timeout(1000)
            vs, tot = await val("pr-vat-split"), await val("pr-total")
            ok("expo new req vat split + total 210", "210" in (tot or "") and vs is not None, f"split={vs!r} total={tot!r}")
            await t("pr-total").first.scroll_into_view_if_needed()
            await pg.screenshot(path=f"{SS}/pt580_expo_newreq.jpeg", quality=40)
        except Exception as e:
            ok("expo new req", False, str(e)[:200])
            await pg.screenshot(path=f"{SS}/pt580_expo_newreq_fail.jpeg", quality=40)
        print("BLOCKED writes:", BLOCKED)
        print(f"{sum(R)}/{len(R)} passed")
        await b.close()

asyncio.run(main())
