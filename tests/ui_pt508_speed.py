"""pt.508 UI: Helpdesk → Approval speed (Expo web). Seeds 2 QA-508 tickets (QA accounts only), checks 9011 / 9001 / 9013, cleans up.
Run: python3 /app/tests/ui_pt508_speed.py"""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import dotenv_values, load_dotenv
from playwright.async_api import async_playwright
from pymongo import MongoClient

sys.path.insert(0, "/app/backend"); sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from routes.approval_engine import _hash  # noqa: E402
from _qa import BASE_URL, QA_PWD, login  # noqa: E402

ENV = dotenv_values("/app/backend/.env")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
A = BASE_URL + "/api"
OUT = []


def res(name, ok, info=""):
    OUT.append((name, ok)); print(("PASS " if ok else "FAIL ") + name, info)


async def signin(b, eid, vp):
    ctx = await b.new_context(viewport=vp)
    pg = await ctx.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(QA_PWD)
    await pg.keyboard.press("Enter")
    for _ in range(60):
        await pg.wait_for_timeout(1000)
        if "login" not in pg.url and await pg.locator("text=/Good (morning|afternoon|evening)|Welcome|Hi,/i").count():
            break
    return ctx, pg


async def hub(pg):
    await pg.goto(BASE_URL + "/modules/tickets-hub", wait_until="domcontentloaded")
    await pg.wait_for_timeout(8000)


async def main():
    seq0 = db.ticket_counters.find_one({"key": "TKT-2026"})["seq"]
    made = []
    try:
        staff = login("9013", QA_PWD)
        for t in ("speed UI A", "speed UI B"):
            r = staff.post(f"{A}/tickets?created_by=9013", json={"title": f"QA-508 {t}", "description": "QA-508 UI", "category": "it_hardware", "type_code": "ITH010", "store_id": "HAMDAN"})
            made.append(r.json()["ticket"]["ticket_id"])
        db.tickets.update_one({"ticket_id": made[0]}, {"$set": {"created_at": datetime.now(timezone.utc) - timedelta(hours=30)}})
        now = datetime.now(timezone.utc)
        db.approval_links.insert_one({"kind": "ticket", "ref": made[0], "sub": "", "employee_id": "9011", "channel": "email", "used_at": None, "token_hash": _hash("qa508-ui-" + made[0]),
                                      "created_at": now, "expires_at": now + timedelta(hours=48), "purge_at": now + timedelta(days=30)})
        r = requests.post(f"{A}/approve/qa508-ui-{made[0]}", data={"action": "approve"}); print("seed approve", r.status_code)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path=EXE)
            for eid, vp in (("9011", {"width": 1920, "height": 1080}), ("9001", {"width": 1920, "height": 1080}), ("9011", {"width": 390, "height": 844})):
                ctx, pg = await signin(b, eid, vp)
                tag = f"{eid}_{vp['width']}"
                await hub(pg)
                entry = pg.locator("[data-testid='approval-speed-entry']:visible")
                res(f"{tag} entry visible", await entry.count() > 0)
                if not await entry.count():
                    await pg.screenshot(path=f"/app/.screenshots/pt508_hub_{tag}.jpg", quality=40, type="jpeg"); await ctx.close(); continue
                await entry.first.click()
                await pg.wait_for_selector("[data-testid='approval-speed-screen']", timeout=30000)
                res(f"{tag} url", "/tickets/approval-speed" in pg.url, pg.url)
                await pg.wait_for_timeout(4000)
                for k in ("speed-days-7", "speed-days-30", "speed-days-90", "speed-avg-manager", "speed-avg-director", "speed-waiting-now"):
                    res(f"{tag} {k}", await pg.locator(f"[data-testid='{k}']:visible").count() > 0)
                if await pg.locator("[data-testid='speed-error']:visible").count():
                    res(f"{tag} no error", False, await pg.locator("[data-testid='speed-error']").inner_text())
                stats = {k: (await pg.locator(f"[data-testid='{k}']:visible").first.inner_text()).replace("\n", " ") for k in ("speed-avg-manager", "speed-avg-director", "speed-waiting-now")}
                print(tag, "stats", stats)
                stores = await pg.locator("[data-testid='speed-stores']:visible").count()
                print(tag, "store list shown:", bool(stores))
                if eid == "9011":
                    res(f"{tag} store list hidden for one store", stores == 0)
                cards = pg.locator("[data-testid^='speed-ticket-total-']:visible")
                n = await cards.count()
                txt0 = (await pg.locator("[data-testid='speed-ticket-0']:visible").first.inner_text()).replace("\n", " | ") if n else ""
                print(tag, "cards", n, "first:", txt0[:200])
                if eid == "9011":
                    res(f"{tag} slowest first is the 30h ticket", made[0] in txt0, txt0[:120])
                    chips = [(await pg.locator(f"[data-testid='speed-ticket-0-{c}']:visible").first.inner_text()).replace("\n", " ") if await pg.locator(f"[data-testid='speed-ticket-0-{c}']:visible").count() else None for c in ("manager", "director")]
                    print(tag, "chips", chips)
                    res(f"{tag} manager+director chips", all(chips), chips)
                await pg.screenshot(path=f"/app/.screenshots/pt508_speed_{tag}.jpg", quality=40, type="jpeg")
                # period switch
                await pg.locator("[data-testid='speed-days-90']:visible").first.click(); await pg.wait_for_timeout(3000)
                await pg.locator("[data-testid='speed-days-7']:visible").first.click(); await pg.wait_for_timeout(3000)
                res(f"{tag} period switch keeps list", await pg.locator("[data-testid^='speed-ticket-total-']:visible").count() > 0 or await pg.locator("[data-testid='speed-empty']:visible").count() > 0)
                if n and eid == "9011":
                    await pg.locator("[data-testid='speed-ticket-0']:visible").first.click(); await pg.wait_for_timeout(5000)
                    res(f"{tag} card opens ticket", f"/tickets/{made[0]}" in pg.url, pg.url)
                res(f"{tag} no page errors", not pg.errs, pg.errs[:2])
                await ctx.close()
            ctx, pg = await signin(b, "9013", {"width": 1920, "height": 1080})
            await hub(pg)
            res("9013 entry hidden", await pg.locator("[data-testid='approval-speed-entry']:visible").count() == 0)
            await pg.goto(BASE_URL + "/tickets/approval-speed", wait_until="domcontentloaded"); await pg.wait_for_timeout(6000)
            e = pg.locator("[data-testid='speed-error']:visible")
            print("9013 direct url error:", await e.inner_text() if await e.count() else None)
            await pg.screenshot(path="/app/.screenshots/pt508_speed_9013.jpg", quality=40, type="jpeg")
            await b.close()
    finally:
        db.tickets.delete_many({"ticket_id": {"$in": made}})
        for c in ("ticket_activity", "ticket_escalation_log", "ticket_comments"):
            db[c].delete_many({"ticket_id": {"$in": made}})
        db.notifications.delete_many({"reference_id": {"$in": made}})
        db.approval_links.delete_many({"ref": {"$in": made}})
        db.approval_requests.delete_many({"ref": {"$in": made}})
        db.ticket_counters.update_one({"key": "TKT-2026"}, {"$set": {"seq": seq0}})
        print("cleaned", made, seq0, "pass", sum(o for _, o in OUT), "/", len(OUT))


asyncio.run(main())
