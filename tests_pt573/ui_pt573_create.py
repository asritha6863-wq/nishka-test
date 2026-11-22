"""pt.573 — Expo web create-ticket device multi-select as 9013. Ticket POSTs are FULFILLED with fakes (never reach the server)."""
import asyncio
import json
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R, BLOCKED, POSTS = [], [], []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        cnt = {"n": 0}

        async def guard(route):
            rq = route.request
            url, m = rq.url.split("?")[0], rq.method
            if m == "POST" and url.endswith("/api/tickets") and "created_by=" in rq.url:
                cnt["n"] += 1
                POSTS.append(json.loads(rq.post_data or "{}"))
                return await route.fulfill(status=200, content_type="application/json",
                                           body=json.dumps({"success": True, "ticket": {"ticket_id": f"TKT-FAKE-0{cnt['n']}", "status": "pending_approval"}}))
            if m in ("POST", "PUT", "PATCH", "DELETE"):
                if url.endswith("/api/login") or url.endswith("/auth/download-token"):
                    return await route.continue_()
                if "/api/" in url and not any(x in url for x in ("/push", "/token", "/device", "/presence", "/heartbeat", "/logs", "/analytics", "/activity")):
                    BLOCKED.append(f"{m} {url}"); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/**", guard)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=150000)
        await pg.locator("input").nth(0).fill("9013"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        for _ in range(120):
            await pg.wait_for_timeout(1000)
            if await pg.evaluate("() => Object.keys(localStorage).some(k => /token/i.test(k) && localStorage.getItem(k))") and await pg.locator("input[type=password]").count() == 0:
                break
        await pg.wait_for_timeout(2000)
        t = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731

        async def open_form():
            await pg.goto(BASE_URL + "/tickets/create", wait_until="domcontentloaded")
            await pg.get_by_text("IT & Hardware", exact=False).first.wait_for(timeout=120000)
            await pg.get_by_text("IT & Hardware", exact=False).first.click()
            await t("type-ITH018").wait_for(timeout=60000)
            await t("type-ITH018").click()
            await t("ticket-device-request").wait_for(timeout=60000)
            await pg.wait_for_timeout(800)

        async def fill_common():
            await t("ticket-for-me").click(); await pg.wait_for_timeout(500)
            stores = pg.locator("[data-testid^='ticket-store-']")
            if await stores.count():
                await stores.first.click()

        async def submit_and_wait(nposts):
            await t("ticket-submit-btn").click()
            for _ in range(40):
                if len(POSTS) >= nposts and await t("view-created-ticket-btn").count():
                    break
                await pg.wait_for_timeout(500)
            await pg.wait_for_timeout(1000)

        # ---- 1) mobile + SIM, one ticket
        await open_form()
        body = await pg.evaluate("() => document.body.innerText")
        ok("label 'pick one or more'", "pick one or more" in body)
        await t("ticket-device-mobile").click(); await pg.wait_for_timeout(300)
        ok("1 device → no mode box", await t("ticket-device-mode").count() == 0)
        await t("ticket-device-sim").click(); await pg.wait_for_timeout(300)
        ok("2 devices → mode box", await t("ticket-device-mode").count() == 1)
        ok("SIM form shown", await t("sim-form").count() == 1)
        h1 = await t("ticket-device-mode-hint").inner_text()
        ok("hint one-ticket", "One ticket and one approval for Mobile phone + SIM card" in h1, h1)
        await t("ticket-device-mode-split").click(); await pg.wait_for_timeout(300)
        h2 = await t("ticket-device-mode-hint").inner_text()
        ok("hint split", h2.startswith("2 tickets (Mobile phone + SIM card)"), h2)
        await t("ticket-device-mode-one").click(); await pg.wait_for_timeout(300)
        # toggle off/on check
        await t("ticket-device-laptop").click(); await pg.wait_for_timeout(200)
        ok("3 devices title", "3 devices" in await t("ticket-device-mode").inner_text())
        await t("ticket-device-laptop").click(); await pg.wait_for_timeout(200)
        ok("untick laptop → 2 devices", "2 devices" in await t("ticket-device-mode").inner_text())
        await t("sim-use-data").click(); await t("sim-network-du").click()
        await fill_common()
        await pg.screenshot(path=f"{SS}/pt573_create_multi.jpeg", quality=40)
        await submit_and_wait(1)
        ok("ONE POST", len(POSTS) == 1, str(len(POSTS)))
        p0 = POSTS[0] if POSTS else {}
        ok("device_kinds [mobile,sim]", p0.get("device_kinds") == ["mobile", "sim"], str(p0.get("device_kinds")))
        ok("device_kind mobile", p0.get("device_kind") == "mobile")
        ok("sim_details present", isinstance(p0.get("sim_details"), dict) and p0["sim_details"].get("network") == "du", str(p0.get("sim_details")))
        body = await pg.evaluate("() => document.body.innerText")
        ok("success shows TKT-FAKE-01", "TKT-FAKE-01" in body, body[:300].replace("\n", " | "))
        await pg.screenshot(path=f"{SS}/pt573_create_one_done.jpeg", quality=40)

        # ---- 2) split
        POSTS.clear(); cnt["n"] = 0
        await open_form()
        await t("ticket-device-mobile").click(); await t("ticket-device-sim").click(); await pg.wait_for_timeout(300)
        await t("ticket-device-mode-split").click()
        await fill_common()
        await submit_and_wait(2)
        ok("TWO POSTs", len(POSTS) == 2, str(len(POSTS)))
        if len(POSTS) == 2:
            ok("first [mobile] no sim", POSTS[0].get("device_kinds") == ["mobile"] and not POSTS[0].get("sim_details"), str(POSTS[0].get("device_kinds")))
            ok("second [sim] with sim", POSTS[1].get("device_kinds") == ["sim"] and isinstance(POSTS[1].get("sim_details"), dict), str(POSTS[1].get("device_kinds")))
            print("  titles:", POSTS[0].get("title"), "|", POSTS[1].get("title"))
        body = await pg.evaluate("() => document.body.innerText")
        ok("split success msg", "Tickets TKT-FAKE-01, TKT-FAKE-02 have been created — one for each device" in body,
           [l for l in body.split("\n") if "TKT-FAKE" in l][:3])
        await pg.screenshot(path=f"{SS}/pt573_create_split_done.jpeg", quality=40)

        # ---- 3) single laptop
        POSTS.clear(); cnt["n"] = 0
        await open_form()
        await t("ticket-device-laptop").click(); await pg.wait_for_timeout(300)
        ok("single → no SIM form/no mode", await t("sim-form").count() == 0 and await t("ticket-device-mode").count() == 0)
        await fill_common()
        await submit_and_wait(1)
        ok("single ONE POST [laptop]", len(POSTS) == 1 and POSTS[0].get("device_kinds") == ["laptop"] and POSTS[0].get("device_kind") == "laptop" and not POSTS[0].get("sim_details"), str(POSTS[:1]))

        # ---- 4) none ticked → error
        POSTS.clear()
        await open_form()
        await fill_common()
        await t("ticket-submit-btn").click(); await pg.wait_for_timeout(1500)
        e = await t("ticket-form-error").inner_text() if await t("ticket-form-error").count() else ""
        ok("no device → error, no POST", "Device type" in e and not POSTS, e)

        ok("no blocked writes", not BLOCKED, str(BLOCKED))
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"{sum(R)}/{len(R)} passed")


asyncio.run(main())
