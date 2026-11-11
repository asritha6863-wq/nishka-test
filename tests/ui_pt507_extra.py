"""pt.507 extra: (1) type days / person then click Save directly (blur re-render), (2) one-tap HTML page on mobile. QA only, cleaned."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import dotenv_values, load_dotenv
from playwright.async_api import async_playwright
from pymongo import MongoClient

sys.path.insert(0, "/app/backend"); sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from routes.ticket_quick_decide import _hash  # noqa: E402
from _qa import login as api_login  # noqa: E402

ENV = dotenv_values("/app/backend/.env")
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
PWD = ENV["QA_ADMIN_PASSWORD"]


async def main():
    seq0 = db.ticket_counters.find_one({"key": "TKT-2026"})["seq"]
    made, errs = [], []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        try:
            pg = await b.new_page(viewport={"width": 1920, "height": 1080})
            pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(f"{BASE}/api/portal", wait_until="domcontentloaded")
            await pg.wait_for_selector("#login-screen", timeout=30000)
            await pg.fill("#login-emp-id", ENV["QA_ADMIN_ID"]); await pg.fill("#login-pwd", PWD); await pg.evaluate("portalLogin()")
            await pg.wait_for_timeout(6000)
            await pg.evaluate("navigate('ticket-escalation')")
            await pg.wait_for_selector("[data-testid=tes-save]", timeout=30000)
            # A: type 4 in day-3 box, click Save straight away
            await pg.locator("[data-testid=tes-esc-days-0]").fill("4")
            await pg.locator("[data-testid=tes-save]").click()
            await pg.wait_for_timeout(2500)
            doc = db.ticket_store_flow_settings.find_one({"key": "main"})
            await pg.screenshot(path="/app/.screenshots/pt507_tes_days_save.jpg", quality=40, type="jpeg")
            print("A days→Save: msg=", repr(await pg.locator("[data-testid=tes-msg]").inner_text()), "saved=", bool(doc), doc and doc["escalation"])
            db.ticket_store_flow_settings.delete_many({"key": "main"})
            await pg.evaluate("navigate('ticket-escalation')"); await pg.wait_for_selector("[data-testid=tes-save]", timeout=30000)
            # B: type person in add box, click Save straight away
            await pg.locator("[data-testid=tes-add-esc-0]").fill("081")
            await pg.locator("[data-testid=tes-save]").click()
            await pg.wait_for_timeout(2500)
            doc = db.ticket_store_flow_settings.find_one({"key": "main"})
            print("B person→Save: msg=", repr(await pg.locator("[data-testid=tes-msg]").inner_text()), "saved=", bool(doc), doc and doc["escalation"])
            db.ticket_store_flow_settings.delete_many({"key": "main"})
            print("page errors:", errs)
            # C: one-tap page mobile
            staff = api_login("9013", PWD)
            t = staff.post(f"{BASE}/api/tickets?created_by=9013", json={"title": "QA-507 UI one tap", "description": "QA-507 one-tap UI check", "category": "it_hardware", "type_code": "ITH010", "store_id": "HAMDAN"}, timeout=60).json()["ticket"]
            tid = t["ticket_id"]; made.append(tid)
            now = datetime.now(timezone.utc)
            db.ticket_decide_tokens.insert_one({"token_hash": _hash("qa507-ui-mgr"), "ticket_id": tid, "employee_id": "9011", "created_at": now, "expires_at": now + timedelta(days=7), "used_at": None})
            m = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page()
            prod = ENV["PUBLIC_BASE_URL"].rstrip("/")
            hits = []

            async def _rw(route):  # PUBLIC_BASE_URL = production host; keep the test on preview
                hits.append(route.request.method + " " + route.request.url.split("?")[0][-40:])
                await route.continue_(url=route.request.url.replace(prod, BASE))
            await m.route(prod + "/**", _rw)
            await m.goto(f"{BASE}/api/ticket-decide/qa507-ui-mgr?a=reject")
            await m.screenshot(path="/app/.screenshots/pt507_onetap_reject.jpg", quality=40, type="jpeg")
            await m.locator("[data-testid=tdecide-reject]").click()  # empty note → client-side hint
            await m.wait_for_timeout(800)
            print("C need-note hint visible:", await m.locator("[data-testid=tdecide-need-note]").is_visible(), "url", m.url)
            await m.locator("[data-testid=tdecide-switch-approve]").click()
            await m.wait_for_selector("[data-testid=tdecide-approve]")
            await m.locator("[data-testid=tdecide-approve]").click()
            await m.wait_for_selector("[data-testid=tdecide-done]", timeout=30000)
            print("C done:", await m.locator("[data-testid=tdecide-done]").inner_text())
            await m.screenshot(path="/app/.screenshots/pt507_onetap_done.jpg", quality=40, type="jpeg")
            print("C rewritten prod requests:", hits)
            print("C pending now:", db.tickets.find_one({"ticket_id": tid})["pending_approval_by"])
        finally:
            db.ticket_store_flow_settings.delete_many({"key": "main"})
            if made:
                db.tickets.delete_many({"ticket_id": {"$in": made}})
                for c in ("ticket_activity", "ticket_escalation_log", "ticket_comments", "ticket_decide_tokens"):
                    db[c].delete_many({"ticket_id": {"$in": made}})
                db.notifications.delete_many({"reference_id": {"$in": made}})
                db.whatsapp_send_log.delete_many({"ticket_id": {"$in": made}})
            db.ticket_counters.update_one({"key": "TKT-2026"}, {"$set": {"seq": seq0}})
            await b.close()
    print("cleaned", made, seq0, db.ticket_store_flow_settings.count_documents({}), db.ticket_decide_tokens.count_documents({}))

asyncio.run(main())
