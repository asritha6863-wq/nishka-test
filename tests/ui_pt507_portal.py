"""pt.507 portal: Store Ticket Escalation page (QA admin edit + save + restore; QA director view-only) + one-tap HTML page."""
import asyncio
from dotenv import dotenv_values
from playwright.async_api import async_playwright
from pymongo import MongoClient

ENV = dotenv_values("/app/backend/.env")
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
R = []


def ok(name, cond, extra=""):
    R.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, extra)


async def login(pg, eid, pwd):
    await pg.goto(f"{BASE}/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_selector("#login-screen", timeout=30000)
    await pg.fill("#login-emp-id", eid); await pg.fill("#login-pwd", pwd); await pg.evaluate("portalLogin()")
    await pg.wait_for_timeout(6000)


async def main():
    had = db.ticket_store_flow_settings.find_one({"key": "main"})
    errs = []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        try:
            pg = await b.new_page(viewport={"width": 1920, "height": 1080})
            pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await login(pg, ENV["QA_ADMIN_ID"], ENV["QA_ADMIN_PASSWORD"])
            nav = pg.locator("[data-testid=nav-ticket-escalation]")
            ok("nav item visible", await nav.count() and await nav.first.is_visible(), (await nav.first.inner_text()) if await nav.count() else "")
            await nav.first.click()
            await pg.wait_for_selector("[data-testid=tes-page] [data-testid=tes-save]", timeout=30000)
            for c in ("it_hardware", "finance", "marketing"):
                ok(f"cat {c} ticked", await pg.locator(f"[data-testid=tes-cat-{c}]").is_checked())
            for c, e in (("it_hardware", "019"), ("finance", "081"), ("marketing", "064")):
                ok(f"first chip {c}-{e}", await pg.locator(f"[data-testid=tes-first-row-{c}] [data-testid=tes-chip-first-{c}-{e}]").count() == 1)
                ok(f"add input {c}", await pg.locator(f"[data-testid=tes-add-first-{c}]").count() == 1)
            ok("esc day3 / day5", await pg.locator("[data-testid=tes-esc-days-0]").input_value() == "3" and await pg.locator("[data-testid=tes-esc-days-1]").input_value() == "5")
            ok("esc chips 107/007", await pg.locator("[data-testid=tes-chip-esc-0-107]").count() == 1 and await pg.locator("[data-testid=tes-chip-esc-1-007]").count() == 1)
            ok("esc controls", all([await pg.locator(f"[data-testid={t}]").count() for t in ("tes-add-esc-0", "tes-esc-remove-0", "tes-esc-add", "tes-skip-sundays", "tes-preview", "tes-reset", "tes-meta")]))
            ok("sundays ticked", await pg.locator("[data-testid=tes-skip-sundays]").is_checked())
            opts = await pg.locator("#tes-people option").count()
            ok("datalist has people", opts > 5, f"{opts} options; sample={await pg.locator('#tes-people option').first.get_attribute('value')}")
            pv = await pg.locator("[data-testid=tes-preview]").inner_text()
            print("preview:", pv)
            await pg.screenshot(path="/app/.screenshots/pt507_tes_admin.jpg", quality=40, type="jpeg")
            # edit: add 081 to day 3, untick Sundays
            inp = pg.locator("[data-testid=tes-add-esc-0]")
            await inp.fill("081"); await inp.dispatch_event("change")
            await pg.wait_for_timeout(500)
            ok("chip added 081 day3", await pg.locator("[data-testid=tes-chip-esc-0-081]").count() == 1)
            await pg.locator("[data-testid=tes-skip-sundays]").uncheck()
            await pg.wait_for_timeout(300)
            pv2 = await pg.locator("[data-testid=tes-preview]").inner_text()
            ok("preview live update", "Sundays counted" in pv2, pv2[-80:])
            # undo then redo
            await pg.locator("[data-testid=tes-reset]").click()
            await pg.wait_for_timeout(300)
            ok("undo restores", await pg.locator("[data-testid=tes-chip-esc-0-081]").count() == 0 and await pg.locator("[data-testid=tes-skip-sundays]").is_checked())
            inp = pg.locator("[data-testid=tes-add-esc-0]")
            await inp.fill("081"); await inp.dispatch_event("change")
            await pg.wait_for_timeout(300)
            await pg.locator("[data-testid=tes-skip-sundays]").uncheck()
            await pg.locator("[data-testid=tes-save]").click()
            await pg.wait_for_timeout(2500)
            msg = await pg.locator("[data-testid=tes-msg]").inner_text()
            ok("saved msg", msg.startswith("Saved"), msg)
            doc = db.ticket_store_flow_settings.find_one({"key": "main"}, {"_id": 0})
            ok("db saved", doc and doc["escalation"][0]["ids"] == ["107", "081"] and doc["skip_sundays"] is False, str(doc)[:200])
            ok("meta shows changer", "Last changed by" in await pg.locator("[data-testid=tes-meta]").inner_text())
            await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_timeout(5000)
            await pg.evaluate("navigate('ticket-escalation')")
            await pg.wait_for_selector("[data-testid=tes-page] [data-testid=tes-save]", timeout=30000)
            ok("reload keeps change", await pg.locator("[data-testid=tes-chip-esc-0-081]").count() == 1 and not await pg.locator("[data-testid=tes-skip-sundays]").is_checked())
            await pg.screenshot(path="/app/.screenshots/pt507_tes_saved.jpg", quality=40, type="jpeg")
            # invalid save: duplicate days → error message
            await pg.locator("[data-testid=tes-esc-days-1]").fill("3"); await pg.locator("[data-testid=tes-esc-days-1]").dispatch_event("change")
            await pg.locator("[data-testid=tes-save]").click(); await pg.wait_for_timeout(2000)
            ok("dup days error shown", "Not saved" in await pg.locator("[data-testid=tes-msg]").inner_text(), await pg.locator("[data-testid=tes-msg]").inner_text())
            # restore
            db.ticket_store_flow_settings.delete_many({"key": "main"})
            # ticket routing link
            await pg.evaluate("navigate('ticket-routing')")
            await pg.wait_for_selector("[data-testid=store-flow-rule-link]", timeout=30000)
            await pg.locator("[data-testid=store-flow-rule-link]").click()
            await pg.wait_for_selector("[data-testid=tes-page] [data-testid=tes-save]", timeout=30000)
            ok("routing link opens page, defaults back", await pg.locator("[data-testid=tes-chip-esc-0-081]").count() == 0 and await pg.locator("[data-testid=tes-skip-sundays]").is_checked())
            await pg.context.clear_cookies()
            # view-only director
            pg2 = await (await b.new_context(viewport={"width": 1920, "height": 1080})).new_page()
            pg2.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
            await login(pg2, "9012", ENV["QA_ADMIN_PASSWORD"])
            n2 = await pg2.locator("[data-testid=nav-ticket-escalation]").count()
            print("director nav item count:", n2, "url", pg2.url)
            try:
                await pg2.evaluate("navigate('ticket-escalation')")
                await pg2.wait_for_selector("[data-testid=tes-page] h3", timeout=20000)
                await pg2.wait_for_timeout(1500)
                ok("director readonly", await pg2.locator("[data-testid=tes-readonly]").count() == 1 and await pg2.locator("[data-testid=tes-save]").count() == 0)
                ok("director inputs disabled", await pg2.locator("[data-testid=tes-cat-finance]").is_disabled() and await pg2.locator("[data-testid=tes-add-esc-0]").count() == 0)
                await pg2.screenshot(path="/app/.screenshots/pt507_tes_director.jpg", quality=40, type="jpeg")
            except Exception as e:
                ok("director readonly", False, f"{e}; body={(await pg2.locator('body').inner_text())[:300]}")
        finally:
            if had is None:
                db.ticket_store_flow_settings.delete_many({"key": "main"})
            await b.close()
    print("page errors:", errs[:5])
    print(f"RESULT {sum(1 for _, v in R if v)}/{len(R)} passed; settings docs left: {db.ticket_store_flow_settings.count_documents({})}")

asyncio.run(main())
