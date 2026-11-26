"""pt.604 portal UI test — Shared mobile numbers panel in Employee Management (QA 9001). Switches off ONLY QA604UB."""
import asyncio, os, re, sys
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
R = []
def ok(n, c, x=""): R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x else ""), flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        pg = await ctx.new_page()
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        posts = []
        pg.on("request", lambda r: posts.append(r.post_data or "") if r.method == "POST" and "/shared-mobiles/switch-off" in r.url else None)
        # safety: block switch-off of anything not QA604U*
        async def guard(route):
            if route.request.method == "POST" and "QA604U" not in (route.request.post_data or ""):
                print("BLOCKED non-QA switch-off", route.request.post_data); return await route.abort()
            await route.continue_()
        await ctx.route("**/api/shared-mobiles/switch-off", guard)
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.fill("#login-emp-id", "9001"); await pg.fill("#login-pwd", PWD); await pg.press("#login-pwd", "Enter")
        await pg.wait_for_function("typeof currentUser!=='undefined' && currentUser && currentUser.employee_id", timeout=90000)
        ok("login 9001", True)
        await pg.evaluate("navigate('users')")
        await t("emp-shared-mobiles-panel").wait_for(timeout=90000)
        ok("panel visible", await t("emp-shared-mobiles-panel").is_visible())
        cnt_msg = (await t("emp-shared-mobiles-count").inner_text()).strip()
        print("count text (messages):", cnt_msg)
        ok("count text format", re.match(r"\d+ numbers? on \d+ staff records", cnt_msg), cnt_msg)
        ok("collapsed by default (no rows)", await pg.locator("[data-testid^='emp-shared-row-']").count() == 0)
        await t("emp-shared-mobiles-toggle").click()
        await pg.locator("[data-testid^='emp-shared-row-']").first.wait_for(timeout=30000)
        nums = await pg.locator("[data-testid^='emp-shared-number-']").all_inner_texts()
        print("numbers:", nums)
        gi = next((i for i, n in enumerate(nums) if n.strip() == "+971500000614"), None)
        ok("seed group +971500000614 present", gi is not None)
        rows = await pg.locator("[data-testid^='emp-shared-row-']").evaluate_all("els=>els.map(e=>e.getAttribute('data-testid'))")
        print("rows:", rows[:40])
        # 007/superadmin group
        g007 = next((r.rsplit("-", 1)[1] for r in rows if r.startswith("emp-shared-row-007-")), None)
        if g007 is not None:
            ok("007 locked", await t(f"emp-shared-locked-007-{g007}").count() == 1, await t(f"emp-shared-locked-007-{g007}").first.inner_text() if await t(f"emp-shared-locked-007-{g007}").count() else "")
            ok("007 no switch button", await t(f"emp-shared-switch-off-007-{g007}").count() == 0)
            sa = await t(f"emp-shared-locked-superadmin-{g007}").count()
            ok("superadmin locked in same group", sa == 1)
            ok("002 has switch-off button (not clicked)", await t(f"emp-shared-switch-off-002-{g007}").count() == 1)
            rowtxt = await t(f"emp-shared-row-002-{g007}").inner_text(); print("002 row:", rowtxt.replace("\n", " | "))
        else:
            ok("007 group present", False)
        ra = await t(f"emp-shared-row-QA604UA-{gi}").inner_text(); rb = await t(f"emp-shared-row-QA604UB-{gi}").inner_text()
        print("UA row:", ra.replace("\n", " | ")); print("UB row:", rb.replace("\n", " | "))
        ok("UA field Official mobile", "Official mobile" in ra); ok("UB field Mobile number", "Mobile number" in rb)
        ok("rows show role/designation/dept/branch", "QA SEED" in rb and "HO" in rb and "employee" in rb)
        ok("last on app 'never'", "never" in rb)
        await pg.screenshot(path="/app/.qa_tmp/604_portal_open.png", quality=40, type="jpeg")
        # mode toggle
        n_msg = len(nums)
        await t("emp-shared-mobiles-mode-all").click(); await pg.wait_for_timeout(4000)
        cnt_all = (await t("emp-shared-mobiles-count").inner_text()).strip(); nums_all = await pg.locator("[data-testid^='emp-shared-number-']").count()
        print("count text (all):", cnt_all)
        ok("all mode groups >= messages mode", nums_all >= n_msg, f"{nums_all} vs {n_msg}")
        tags = await pg.locator("td span", has_text=re.compile(r"^messages$")).count()
        ok("green messages tag shown in all mode", tags > 0, str(tags))
        bg = await t("emp-shared-mobiles-mode-all").evaluate("e=>getComputedStyle(e).backgroundColor"); ok("all chip highlighted", "157" in bg, bg)
        await t("emp-shared-mobiles-mode-messages").click(); await pg.wait_for_timeout(4000)
        ok("back to messages count", (await t("emp-shared-mobiles-count").inner_text()).strip() == cnt_msg)
        nums = await pg.locator("[data-testid^='emp-shared-number-']").all_inner_texts()
        gi = next((i for i, n in enumerate(nums) if n.strip() == "+971500000614"), None)
        # cancel prompt
        dlg = {"mode": "dismiss", "msgs": []}
        async def on_dialog(d):
            dlg["msgs"].append((d.type, d.message, d.default_value))
            if d.type == "prompt" and dlg["mode"] == "dismiss": await d.dismiss()
            else: await d.accept()
        pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
        await t(f"emp-shared-switch-off-QA604UB-{gi}").click(); await pg.wait_for_timeout(3000)
        print("dialogs:", dlg["msgs"])
        ok("prompt shown with prefilled reason", dlg["msgs"] and dlg["msgs"][0][0] == "prompt" and dlg["msgs"][0][2] == "Duplicate record — shares +971500000614", str(dlg["msgs"][:1]))
        ok("cancel sends no POST", len(posts) == 0)
        ok("cancel: group still there", await t(f"emp-shared-row-QA604UB-{gi}").count() == 1)
        # accept
        dlg["mode"] = "accept"; dlg["msgs"].clear()
        await t(f"emp-shared-switch-off-QA604UB-{gi}").click()
        toast = ""
        for _ in range(40):
            await pg.wait_for_timeout(1000)
            toast = await pg.evaluate("()=>Array.from(document.querySelectorAll('[class*=toast],[id*=toast]')).map(e=>e.textContent).join(' ')")
            if "switched off" in toast or any("switched off" in m[1] for m in dlg["msgs"] if m[0] == "alert"): break
        print("dialogs after accept:", dlg["msgs"]); print("toast:", toast[:300])
        ok("POST sent once for QA604UB", len(posts) == 1 and "QA604UB" in posts[0], str(posts))
        ok("success message 'switched off'", "switched off" in toast or any("switched off" in m[1] for m in dlg["msgs"]))
        await pg.screenshot(path="/app/.qa_tmp/604_portal_after.png", quality=40, type="jpeg")
        await t("emp-shared-mobiles-panel").wait_for(timeout=90000); await pg.wait_for_timeout(4000)
        nums2 = await pg.locator("[data-testid^='emp-shared-number-']").all_inner_texts()
        print("numbers after:", nums2, "count:", await t("emp-shared-mobiles-count").inner_text())
        ok("panel stays open after reload", len(nums2) > 0)
        ok("+971500000614 group gone", "+971500000614" not in [n.strip() for n in nums2])
        # inactive tab check
        inactive = pg.get_by_text(re.compile(r"^\s*Inactive"), exact=False)
        body = await pg.evaluate("()=>document.body.innerText")
        tabs = await pg.locator("button, .tab, [data-testid*='tab']").filter(has_text=re.compile("Inactive")).all()
        print("inactive tab candidates:", len(tabs))
        if tabs:
            await tabs[0].click(); await pg.wait_for_timeout(5000)
            # search box
            srch = pg.locator("input[placeholder*='Search' i]").first
            if await srch.count():
                await srch.fill("QA604"); await pg.wait_for_timeout(3000)
            body = await pg.evaluate("()=>document.body.innerText")
            ok("QA604UB listed under Inactive", "QA604UB" in body or "QA604 UI BRAVO" in body)
            ok("QA604UA not under Inactive", "QA604UA" not in body)
            await pg.screenshot(path="/app/.qa_tmp/604_portal_inactive.png", quality=40, type="jpeg")
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"\n{sum(c for _, c in R)}/{len(R)} passed")

asyncio.run(main())
