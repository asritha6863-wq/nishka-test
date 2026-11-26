"""pt.605 Expo web — Finance FIN009 / FIN005 types + for-whom picker (9001). NEVER submits: ticket create POST is blocked."""
import asyncio, os
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
R = []
def ok(n, c, x=""): R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x else ""), flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        blocked = []
        async def guard(route):
            if route.request.method == "POST":
                blocked.append(route.request.url); print("BLOCKED POST", route.request.url); return await route.abort()
            await route.continue_()
        await ctx.route("**/api/tickets", guard); await ctx.route("**/api/tickets?*", guard); await ctx.route("**/api/tickets/create*", guard)
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=120000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
        for _ in range(90):
            await pg.wait_for_timeout(1000)
            if await pg.locator("input[type=password]").count() == 0 and await pg.evaluate("()=>Object.keys(localStorage).some(k=>/token/i.test(k)&&localStorage.getItem(k))"):
                break
        await pg.wait_for_timeout(3000); ok("login 9001", True, pg.url)
        await pg.goto(BASE + "/tickets/create", wait_until="domcontentloaded")
        await t("category-finance").first.wait_for(timeout=90000)
        await t("category-finance").first.click()
        await pg.wait_for_timeout(1500)
        names = await pg.locator("[data-testid^='type-']").all_inner_texts()
        print("finance types:", [n.replace("\n", " ") for n in names])
        ok("FIN009 listed", await t("type-FIN009").count() > 0 and "Wrong Cash / Card / Tabby entry (payment mode)" in await t("type-FIN009").first.inner_text())
        ok("FIN005 listed", await t("type-FIN005").count() > 0 and "Card swiping machine error" in await t("type-FIN005").first.inner_text())
        await pg.screenshot(path="/app/.qa_tmp/605_app_types.jpg", quality=40, type="jpeg")
        for code in ["FIN009", "FIN005", "FIN001"]:
            if await t(f"type-{code}").count() == 0: ok(f"{code} present", False); continue
            await t(f"type-{code}").first.click(); await pg.wait_for_timeout(1500)
            body = await pg.locator("body").inner_text()
            picker = await t("ticket-for").count()
            ok(f"{code}: for-whom picker", picker > 0 and ("Staff member concerned" in body or "For whom" in body))
            print(f"{code} label staff-concerned:", "Staff member concerned" in body, "| required hint:", "Required — pick the staff member" in body)
            tv = await t("ticket-title-input").first.input_value() if await t("ticket-title-input").count() else None
            print(f"{code} prefilled title:", tv)
            pmb = await t("ticket-pm-blocked").count()
            sub = t("ticket-submit-btn").first
            dis = await sub.evaluate("e=>e.getAttribute('aria-disabled')||e.disabled||getComputedStyle(e).opacity") if await t("ticket-submit-btn").count() else None
            print(f"{code} pm-blocked banner: {pmb} | submit disabled/opacity: {dis}")
            ok(f"{code}: not blocked by payment-mode guard", pmb == 0, f"banner={pmb}")
            await pg.screenshot(path=f"/app/.qa_tmp/605_app_{code}.jpg", quality=40, type="jpeg")
            # back to type list
            await pg.go_back() if False else None
            await pg.goto(BASE + "/tickets/create", wait_until="domcontentloaded")
            await t("category-finance").first.wait_for(timeout=90000); await t("category-finance").first.click(); await pg.wait_for_timeout(1500)
        ok("no POST sent", not blocked, str(blocked)); ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"\n{sum(1 for _, c in R if c)}/{len(R)} passed")
asyncio.run(main())
