"""pt.573 — Expo Home 'My requisitions' fast approve as 9011 on PR-QA572-UI-01 (QA record) — real approve, only that PR allowed."""
import asyncio
import sys
import time

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
N = "PR-QA572-UI-01"
R, BLOCKED, DLG, CALLS = [], [], [], []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    import json
    pr1 = json.load(open("/tmp/seed573_ids.json"))["pr1"]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})

        async def guard(route):
            rq = route.request
            url, m = rq.url.split("?")[0], rq.method
            if m == "POST" and url.endswith(f"/api/procurement/requisitions/{pr1}/approve"):
                return await route.continue_()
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
        pg.on("dialog", lambda d: (DLG.append((time.time(), d.message)), asyncio.ensure_future(d.accept())))
        T = {}

        def on_req(rq):
            if "/approve" in rq.url and rq.method == "POST":
                T["start"] = time.time(); CALLS.append(rq.url)

        async def on_resp(rs):
            if "/approve" in rs.url and rs.request.method == "POST":
                T["end"] = time.time()
                try:
                    T["body"] = await rs.json()
                except Exception:
                    T["body"] = await rs.text()
            if "/my-summary" in rs.url and T.get("end"):
                T.setdefault("refresh", time.time())
        pg.on("request", on_req)
        pg.on("response", lambda rs: asyncio.ensure_future(on_resp(rs)))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=150000)
        await pg.locator("input").nth(0).fill("9011"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        t = lambda k: pg.locator(f"[data-testid='{k}']")  # noqa: E731
        try:
            await t(f"my-pr-approve-{N}").first.wait_for(timeout=150000)
        except Exception:
            await pg.screenshot(path=f"{SS}/pt573_home_fail.jpeg", quality=40)
            print((await pg.evaluate("() => document.body.innerText"))[:1200]); raise
        await pg.wait_for_timeout(1500)
        await t(f"my-pr-approve-{N}").first.scroll_into_view_if_needed()
        await pg.screenshot(path=f"{SS}/pt573_home_card.jpeg", quality=40)
        await t(f"my-pr-approve-{N}").first.click()
        await t("my-pr-action-modal").wait_for(timeout=20000)
        await t("my-pr-action-note").fill("QA573 fast approve")
        await t("my-pr-action-confirm").click()
        for _ in range(60):
            if DLG:
                break
            await pg.wait_for_timeout(250)
        await pg.wait_for_timeout(3000)
        ok("POST went to ?brief=1", CALLS and CALLS[0].endswith("/approve?brief=1"), str(CALLS))
        dt = (T.get("end", 0) - T.get("start", 0))
        print(f"  approve call {dt:.2f}s; alert after {(DLG[0][0] - T['start']) if DLG else -1:.2f}s")
        bd = T.get("body") or {}
        ok("short reply", isinstance(bd, dict) and bd.get("brief") is True and set(bd) >= {"pr_id", "number", "status", "status_label", "stage_label", "inv_number"} and "lines" not in bd, str(bd)[:300])
        ok("message 'approved — now waiting for'", DLG and DLG[0][1].startswith(f"{N} approved — now waiting for"), str(DLG))
        ok("modal closed", await t("my-pr-action-modal").count() == 0 or not await t("my-pr-action-modal").first.is_visible())
        await pg.wait_for_timeout(6000)
        ok("card refreshed (row gone / no approve btn)", await t(f"my-pr-approve-{N}").count() == 0)
        print("  refresh after approve:", (T.get("refresh", 0) - T.get("end", 0)))
        await pg.screenshot(path=f"{SS}/pt573_home_after.jpeg", quality=40)
        ok("no blocked writes", not BLOCKED, str(BLOCKED))
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"{sum(R)}/{len(R)} passed")


asyncio.run(main())
