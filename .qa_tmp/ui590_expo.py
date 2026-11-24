"""pt.590 Expo web UI (9001): new requisition supply chips + error; procurement index 'Confirm service received'. All writes blocked."""
import asyncio, os
from playwright.async_api import async_playwright

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
SS = "/app/.screenshots"
R, BLOCKED, SUBMITS = [], [], []


def ok(n, c, x=""):
    R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n, str(x)[:300], flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})

        async def guard(route):
            rq = route.request
            url, m = rq.url.split("?")[0], rq.method
            if m in ("POST", "PUT", "PATCH", "DELETE"):
                if any(x in url for x in ("/api/login", "/token", "/presence", "/heartbeat", "/logs", "/seen", "/views")):
                    return await route.continue_()
                if "/requisitions" in url:
                    SUBMITS.append(url)
                BLOCKED.append(f"{m} {url}"); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/**", guard)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
        await pg.goto(BASE + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=150000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
        for _ in range(120):
            await pg.wait_for_timeout(1000)
            if await pg.evaluate("() => Object.keys(localStorage).some(k => /token/i.test(k) && localStorage.getItem(k))") and await pg.locator("input[type=password]").count() == 0:
                break
        await pg.wait_for_timeout(3000)
        print("logged in", pg.url)
        t = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731

        try:
            await pg.goto(BASE + "/procurement/new-requisition", wait_until="domcontentloaded")
            await t("pr-type-purchase").wait_for(timeout=120000)
            await t("pr-type-purchase").click()
            await pg.wait_for_timeout(1000)
            await t("pr-supply-kind").wait_for(timeout=30000)
            bd = await pg.evaluate("() => document.body.innerText")
            ok("Expo 'Goods or service? *' label", "Goods or service?" in bd)
            ok("Expo chips goods/service", await t("pr-supply-goods").count() == 1 and await t("pr-supply-service").count() == 1)
            await t("pr-line-desc-0").fill("QA590 expo line (not submitted)")
            await pg.screenshot(path=f"{SS}/pt590_expo_new.jpeg", quality=40)
            await t("pr-submit").click()
            await pg.wait_for_timeout(2000)
            bd = await pg.evaluate("() => document.body.innerText")
            ok("Expo submit w/o pick → error", "Is this goods or a service?" in bd, [l for l in bd.split("\n") if "goods" in l.lower()][:4])
            ok("no submit request sent", not SUBMITS, SUBMITS)
            await pg.screenshot(path=f"{SS}/pt590_expo_err.jpeg", quality=40)
            await t("pr-supply-service").click()
            await pg.wait_for_timeout(800)
            bd = await pg.evaluate("() => document.body.innerText")
            ok("Expo service hint", "nothing goes into stock" in bd)
        except Exception as ex:
            ok("Expo new requisition", False, ex)

        try:
            await pg.goto(BASE + "/procurement", wait_until="domcontentloaded")
            found = ""
            for _ in range(90):
                await pg.wait_for_timeout(1000)
                bd = await pg.evaluate("() => document.body.innerText")
                if "PR-QA590-UI" in bd:
                    found = bd; break
            try:
                await pg.get_by_text("Approvals", exact=True).first.click()
                for _ in range(60):
                    await pg.wait_for_timeout(1000)
                    found = await pg.evaluate("() => document.body.innerText")
                    if "Confirm service received" in found or found.count("PR-QA590-UI") > 0 and "→" in found:
                        break
                await pg.wait_for_timeout(2000)
                found = await pg.evaluate("() => document.body.innerText")
            except Exception as ex2:
                print("tab click", ex2)
            line = [l for l in found.split("\n") if "→" in l and ("service" in l.lower() or "goods" in l.lower())]
            import re
            occ = [found[m.start(): m.start() + 160].replace("\n", " | ") for m in re.finditer("PR-QA590-UI", found)]
            print("OCC", occ)
            idx = max(0, found.find("PR-QA590-UI · "))
            ok("Expo index row 'Confirm service received'", any("Confirm service received" in o for o in occ), found[idx: idx + 200].replace("\n", " | "))
            await pg.screenshot(path=f"{SS}/pt590_expo_index.jpeg", quality=40)
        except Exception as ex:
            ok("Expo index", False, ex)

        try:
            await pg.goto(BASE + "/procurement/qa590ui-pr", wait_until="domcontentloaded")
            bd = ""
            for _ in range(90):
                await pg.wait_for_timeout(1000)
                bd = await pg.evaluate("() => document.body.innerText")
                if "PR-QA590-UI" in bd:
                    break
            await pg.wait_for_timeout(2000)
            bd = await pg.evaluate("() => document.body.innerText")
            print("EXPO PR lines:", [l for l in bd.split("\n") if any(w in l.lower() for w in ("service", "goods", "lock", "accepted"))][:15])
            await pg.screenshot(path=f"{SS}/pt590_expo_pr.jpeg", quality=40)
        except Exception as ex:
            ok("Expo PR detail", False, ex)
        await b.close()
    print("BLOCKED", BLOCKED[:10]); print("PAGEERRORS", errs[:5])
    print("FAILS:", [n for n, c in R if not c])

asyncio.run(main())
