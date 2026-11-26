"""pt.604 Expo web test — HR panel Shared Mobiles tile + screen (9001), access for 9013. Switches off ONLY QA604UB."""
import asyncio, os, re, requests
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
R = []
def ok(n, c, x=""): R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x else ""), flush=True)


async def session(b, eid, st):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    async def guard(route):
        if route.request.method == "POST" and "QA604U" not in (route.request.post_data or ""):
            print("BLOCKED", route.request.post_data); return await route.abort()
        st["posts"].append(route.request.post_data); await route.continue_()
    await ctx.route("**/api/shared-mobiles/switch-off", guard)
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: st["errs"].append(str(e)))
    async def on_dialog(d):
        st["dialogs"].append((d.type, d.message))
        await (d.accept() if st["accept"] else d.dismiss())
    pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
    for _ in range(90):
        await pg.wait_for_timeout(1000)
        if await pg.locator("input[type=password]").count() == 0 and await pg.evaluate("()=>Object.keys(localStorage).some(k=>/token/i.test(k)&&localStorage.getItem(k))"):
            break
    await pg.wait_for_timeout(3000)
    print("logged in", eid, pg.url, flush=True)
    return ctx, pg


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        st = {"posts": [], "errs": [], "dialogs": [], "accept": False}
        ctx, pg = await session(b, "9001", st)
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/hr", wait_until="domcontentloaded")
        await t("hr-action-shared-mobiles").first.wait_for(timeout=90000)
        ok("tile visible for 9001", await t("hr-action-shared-mobiles").first.is_visible(), (await t("hr-action-shared-mobiles").first.inner_text()).replace("\n", " "))
        await pg.screenshot(path="/app/.qa_tmp/604_app_hr.png", quality=40, type="jpeg")
        await t("hr-action-shared-mobiles").first.click()
        await t("shared-mobiles-screen").first.wait_for(timeout=60000)
        await t("shared-mobiles-summary").first.wait_for(timeout=90000)
        ok("screen + title", "Shared mobiles" in await t("shared-mobiles-screen").first.inner_text())
        summ = await t("shared-mobiles-summary").first.inner_text(); print("summary:", summ)
        ok("summary format", re.match(r"\d+ numbers? on \d+ staff records", summ), summ)
        rows = await pg.locator("[data-testid^='shared-mobiles-row-']").evaluate_all("els=>els.map(e=>e.getAttribute('data-testid'))")
        print("rows:", rows)
        g = next((r.rsplit("-", 1)[1] for r in rows if r.startswith("shared-mobiles-row-QA604UB-")), None)
        ok("QA604 group present", g is not None and f"shared-mobiles-row-QA604UA-{g}" in rows)
        g7 = next((r.rsplit("-", 1)[1] for r in rows if r.startswith("shared-mobiles-row-007-")), None)
        ok("007 locked", g7 is not None and await t(f"shared-mobiles-locked-007-{g7}").count() == 1)
        ok("superadmin locked", g7 is not None and await t(f"shared-mobiles-locked-superadmin-{g7}").count() == 1)
        ok("002 switch-off present (not clicked)", g7 is not None and await t(f"shared-mobiles-switch-off-002-{g7}").count() == 1)
        ub = await t(f"shared-mobiles-row-QA604UB-{g}").first.inner_text(); print("UB row:", ub.replace("\n", " | "))
        ok("UB row details", "QA604 UI BRAVO" in ub and "Mobile number" in ub and "never" in ub)
        # locked text overflow check
        lk = t(f"shared-mobiles-locked-007-{g7}").first
        bb = await lk.bounding_box(); print("locked bbox:", bb)
        ok("locked text within viewport", bb and bb["x"] + bb["width"] <= 390)
        await pg.screenshot(path="/app/.qa_tmp/604_app_list.png", quality=40, type="jpeg")
        n_msg = len(set(r.rsplit("-", 1)[1] for r in rows))
        await t("shared-mobiles-mode-all").first.click(); await pg.wait_for_timeout(6000)
        summ_all = await t("shared-mobiles-summary").first.inner_text(); print("summary all:", summ_all)
        n_all = await pg.locator("[data-testid^='shared-mobiles-group-']").count()
        ok("all-mode groups >= messages", n_all >= n_msg, f"{n_all} vs {n_msg}")
        ok("'messages go here' hint in all mode", await pg.get_by_text("messages go here", exact=False).count() > 0)
        await t("shared-mobiles-mode-messages").first.click(); await pg.wait_for_timeout(6000)
        ok("back to messages summary", (await t("shared-mobiles-summary").first.inner_text()) == summ)
        rows = await pg.locator("[data-testid^='shared-mobiles-row-']").evaluate_all("els=>els.map(e=>e.getAttribute('data-testid'))")
        g = next((r.rsplit("-", 1)[1] for r in rows if r.startswith("shared-mobiles-row-QA604UB-")), None)
        # cancel first
        st["accept"] = False
        await t(f"shared-mobiles-switch-off-QA604UB-{g}").first.click(); await pg.wait_for_timeout(3000)
        print("dialogs:", st["dialogs"])
        ok("confirm dialog shown", st["dialogs"] and st["dialogs"][-1][0] == "confirm")
        ok("cancel sends no POST", not st["posts"])
        st["accept"] = True
        await t(f"shared-mobiles-switch-off-QA604UB-{g}").first.click()
        await t("shared-mobiles-note").first.wait_for(timeout=60000); await pg.wait_for_timeout(4000)
        note = await t("shared-mobiles-note").first.inner_text(); print("note:", note)
        ok("green note switched off", "switched off" in note and "QA604UB" in note)
        col = await t("shared-mobiles-note").first.evaluate("e=>getComputedStyle(e).color"); ok("note green", col == "rgb(4, 120, 87)", col)
        ok("POST once for UB", len(st["posts"]) == 1 and "QA604UB" in st["posts"][0], str(st["posts"]))
        rows2 = await pg.locator("[data-testid^='shared-mobiles-row-']").evaluate_all("els=>els.map(e=>e.getAttribute('data-testid'))")
        ok("QA604 group gone", not any("QA604U" in r for r in rows2))
        print("summary after:", await t("shared-mobiles-summary").first.inner_text())
        await pg.screenshot(path="/app/.qa_tmp/604_app_after.png", quality=40, type="jpeg")
        await t("shared-mobiles-back").first.click(); await pg.wait_for_timeout(4000)
        ok("back returns to HR", await t("hr-action-shared-mobiles").first.is_visible() if await t("hr-action-shared-mobiles").count() else False, pg.url)
        ok("no page errors (9001)", not st["errs"], str(st["errs"][:3]))
        await ctx.close()
        # 9013
        st2 = {"posts": [], "errs": [], "dialogs": [], "accept": False}
        ctx, pg = await session(b, "9013", st2)
        await pg.goto(BASE + "/hr", wait_until="domcontentloaded"); await pg.wait_for_timeout(15000)
        print("9013 url:", pg.url)
        ok("9013 no Shared Mobiles tile", await pg.locator("[data-testid='hr-action-shared-mobiles']").count() == 0)
        await pg.screenshot(path="/app/.qa_tmp/604_app_9013.png", quality=40, type="jpeg")
        await pg.goto(BASE + "/hr/shared-mobiles", wait_until="domcontentloaded"); await pg.wait_for_timeout(15000)
        err = pg.locator("[data-testid='shared-mobiles-error']")
        e = (await err.first.inner_text()) if await err.count() else ""
        print("9013 direct url error:", e, "| rows:", await pg.locator("[data-testid^='shared-mobiles-row-']").count())
        ok("9013 direct URL shows 403 message, no rows", "only for" in e and await pg.locator("[data-testid^='shared-mobiles-row-']").count() == 0)
        await ctx.close(); await b.close()
    # API access
    s = requests.Session(); r = s.post(BASE + "/api/login", json={"employee_id": "9013", "password": PWD}, timeout=90).json()
    a = s.get(BASE + "/api/shared-mobiles", headers={"Authorization": "Bearer " + r["access_token"]}, timeout=60)
    ok("API 9013 → 403", a.status_code == 403, a.text[:120])
    n = requests.get(BASE + "/api/shared-mobiles", timeout=60); ok("API signed-out → 401", n.status_code == 401, n.text[:120])
    print(f"\n{sum(c for _, c in R)}/{len(R)} passed")

asyncio.run(main())
