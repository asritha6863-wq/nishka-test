"""pt.573 — Expo web ticket screen TKT-QA573-UI-01 (mobile + SIM) as 9001: SIM package card + multi-line Send to Procurement (POST FULFILLED fake)."""
import asyncio
import json
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
TK = "TKT-QA573-UI-01"
R, BLOCKED, SENT, DLG = [], [], [], []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})

        async def guard(route):
            rq = route.request
            url, m = rq.url.split("?")[0], rq.method
            if m == "POST" and url.endswith(f"/api/tickets/{TK}/send-to-procurement"):
                SENT.append(json.loads(rq.post_data or "{}"))
                return await route.fulfill(status=200, content_type="application/json",
                                           body=json.dumps({"success": True, "message": "Purchase Request PR-FAKE raised"}))
            if m in ("POST", "PUT", "PATCH", "DELETE"):
                if url.endswith("/api/login") or url.endswith("/auth/download-token"):
                    return await route.continue_()
                if "/api/" in url and not any(x in url for x in ("/push", "/token", "/device", "/presence", "/heartbeat", "/logs", "/analytics", "/activity", "/mark-read", "/seen")):
                    BLOCKED.append(f"{m} {url}"); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/**", guard)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))

        async def on_dlg(d):
            DLG.append(d.message); await d.accept()
        pg.on("dialog", lambda d: asyncio.ensure_future(on_dlg(d)))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=150000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        for _ in range(120):
            await pg.wait_for_timeout(1000)
            if await pg.evaluate("() => Object.keys(localStorage).some(k => /token/i.test(k) && localStorage.getItem(k))") and await pg.locator("input[type=password]").count() == 0:
                break
        await pg.wait_for_timeout(2000)
        t = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        await pg.goto(f"{BASE_URL}/tickets/{TK}", wait_until="domcontentloaded")
        try:
            await t("send-to-procurement-btn").first.wait_for(timeout=120000)
        except Exception:
            await pg.screenshot(path=f"{SS}/pt573_tk_fail.jpeg", quality=40)
            print((await pg.evaluate("() => document.body.innerText"))[:1000]); raise
        await pg.wait_for_timeout(2000)
        ok("SIM package card shown", await t("sim-package-card").count() >= 1)
        await t("sim-package-card").first.scroll_into_view_if_needed() if await t("sim-package-card").count() else None
        await pg.screenshot(path=f"{SS}/pt573_tk_sim.jpeg", quality=40)
        await t("send-to-procurement-btn").first.click()
        await t("send-to-procurement-lines").wait_for(timeout=30000)
        await pg.wait_for_timeout(500)
        d0 = await t("send-to-procurement-line-desc-0").input_value()
        d1 = await t("send-to-procurement-line-desc-1").input_value()
        ok("line 0 Mobile phone", d0 == "Mobile phone", d0)
        ok("line 1 SIM card — …", d1.startswith("SIM card"), d1)
        ok("exactly 2 rows", await pg.locator("[data-testid^='send-to-procurement-line-desc-']").count() == 2)
        ok("no single desc field", await t("send-to-procurement-desc").count() == 0)
        ok("qty default 1", await t("send-to-procurement-line-qty-0").input_value() == "1")
        # missing price
        await t("send-to-procurement-line-price-0").fill("2500")
        await t("send-to-procurement-submit").click(); await pg.wait_for_timeout(1500)
        ok("missing price error", any("An estimated unit price (AED) is needed for each item" in m for m in DLG) and not SENT, str(DLG))
        await t("send-to-procurement-line-price-1").fill("50")
        await t("send-to-procurement-line-qty-1").fill("2")
        await pg.wait_for_timeout(300)
        tot = await t("send-to-procurement-lines-total").inner_text()
        ok("total 2,600", "2,600" in tot, tot)
        await t("send-to-procurement-line-qty-1").fill("1"); await pg.wait_for_timeout(300)
        tot = await t("send-to-procurement-lines-total").inner_text()
        ok("total 2,550", "2,550" in tot, tot)
        await pg.screenshot(path=f"{SS}/pt573_tk_modal.jpeg", quality=40)
        # remove: check disabled when 1 left (on a copy flow: remove row 1, check, can't re-add -> close/reopen)
        vis = await t("send-to-procurement-line-remove-1").evaluate("e => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), window.innerWidth]; }")
        ok("remove btn inside viewport (390px)", vis[1] <= vis[2], str(vis))
        await t("send-to-procurement-line-remove-1").dispatch_event("click"); await pg.wait_for_timeout(300)
        n = await pg.locator("[data-testid^='send-to-procurement-line-desc-']").count()
        ok("remove → 1 row", n == 1, str(n))
        dis = await t("send-to-procurement-line-remove-0").evaluate("e => e.getAttribute('aria-disabled') || String(e.disabled || '') || getComputedStyle(e).opacity")
        await t("send-to-procurement-line-remove-0").dispatch_event("click"); await pg.wait_for_timeout(300)
        ok("last row not removable", await pg.locator("[data-testid^='send-to-procurement-line-desc-']").count() == 1, dis)
        # close + reopen → 2 rows again?
        await t("send-to-procurement-close").click(); await pg.wait_for_timeout(500)
        await t("send-to-procurement-btn").first.click(); await pg.wait_for_timeout(800)
        n2 = await pg.locator("[data-testid^='send-to-procurement-line-desc-']").count()
        print("  rows after reopen:", n2)
        if n2 < 2:
            # reload page to reset lines
            await pg.reload(wait_until="domcontentloaded")
            await t("send-to-procurement-btn").first.wait_for(timeout=120000); await pg.wait_for_timeout(1500)
            await t("send-to-procurement-btn").first.click(); await t("send-to-procurement-lines").wait_for(timeout=30000)
        await t("send-to-procurement-line-price-0").fill("2500")
        await t("send-to-procurement-line-price-1").fill("50")
        DLG.clear()
        await t("send-to-procurement-submit").click()
        for _ in range(20):
            if SENT:
                break
            await pg.wait_for_timeout(500)
        await pg.wait_for_timeout(1500)
        body = SENT[-1] if SENT else {}
        print("  body:", body)
        ls = body.get("lines") or []
        ok("POST lines ×2", len(ls) == 2 and all(set(x) >= {"description", "qty", "est_unit_price"} for x in ls), str(ls))
        ok("values", len(ls) == 2 and ls[0]["est_unit_price"] == 2500 and ls[1]["est_unit_price"] == 50 and ls[0]["qty"] == 1 and ls[0]["description"] == "Mobile phone")
        ok("no single description field", "description" not in body and "est_unit_price" not in body)
        ok("success alert PR-FAKE", any("PR-FAKE" in m for m in DLG), str(DLG))
        ok("modal closed", await t("send-to-procurement-modal").count() == 0 or not await t("send-to-procurement-modal").is_visible())
        ok("no blocked writes", not BLOCKED, str(BLOCKED))
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"{sum(R)}/{len(R)} passed")


asyncio.run(main())
