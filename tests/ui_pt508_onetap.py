"""pt.508 UI: one-tap /api/approve page on mobile (synthetic QA leave LV-QA508-UI-*, 9013 → approver 9011). Cleans up.
Run: python3 /app/tests/ui_pt508_onetap.py"""
import asyncio
import sys
import uuid
from datetime import datetime, timedelta, timezone

from dotenv import dotenv_values, load_dotenv
from playwright.async_api import async_playwright
from pymongo import MongoClient

sys.path.insert(0, "/app/backend"); sys.path.insert(0, "/app/backend/tests")
load_dotenv("/app/backend/.env")
from routes.approval_engine import _hash  # noqa: E402
from _qa import BASE_URL  # noqa: E402

ENV = dotenv_values("/app/backend/.env")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
T0 = datetime.utcnow() - timedelta(seconds=5)


async def main():
    lid = f"LV-QA508-UI-{uuid.uuid4().hex[:4]}"
    raw = "qa508-ui-" + uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    db.leave_requests.insert_one({"leave_id": lid, "employee_id": "9013", "employee_name": "QA-STAFF (TEST)", "branch_id": "HAMDAN", "leave_type": "annual", "start_date": "2026-12-27",
                                  "end_date": "2026-12-28", "days_count": 2, "reason": "QA-508 UI family visit", "status": "pending", "approver_id": "9011", "created_at": now})
    db.approval_links.insert_one({"kind": "leave", "ref": lid, "sub": "", "employee_id": "9011", "channel": "whatsapp", "used_at": None, "token_hash": _hash(raw),
                                  "created_at": now, "expires_at": now + timedelta(hours=24), "purge_at": now + timedelta(days=30)})
    u = f"{BASE_URL}/api/approve/{raw}"
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path=EXE)
            pg = await b.new_page(viewport={"width": 390, "height": 844})
            await pg.goto(u + "?a=approve"); await pg.wait_for_timeout(1500)
            print("approve page:", await pg.locator("[data-testid=approve-approve]").count(), (await pg.locator("h1").first.inner_text()))
            await pg.screenshot(path="/app/.screenshots/pt508_onetap_approve.jpg", quality=40, type="jpeg")
            await pg.goto(u + "?a=reject"); await pg.wait_for_timeout(1500)
            await pg.locator("[data-testid=approve-reject]").click(); await pg.wait_for_timeout(1200)
            need = await pg.locator("[data-testid=approve-need-note]").is_visible()
            print("empty reason → client note visible:", need, "status still", db.leave_requests.find_one({"leave_id": lid})["status"], "url", pg.url)
            await pg.fill("[data-testid=approve-note]", "QA-508 peak week, please move")
            await pg.locator("[data-testid=approve-reject]").click(); await pg.wait_for_timeout(3000)
            print("after reject:", (await pg.locator("h1").first.inner_text()), "|", await pg.locator("[data-testid=approve-done]").inner_text() if await pg.locator("[data-testid=approve-done]").count() else "")
            lv = db.leave_requests.find_one({"leave_id": lid})
            print("leave status", lv["status"], lv.get("rejection_reason"))
            await pg.screenshot(path="/app/.screenshots/pt508_onetap_rejected.jpg", quality=40, type="jpeg")
            await pg.goto(u); await pg.wait_for_timeout(1200)
            print("reopen:", await pg.locator("h1").first.inner_text())
            await b.close()
    finally:
        db.leave_requests.delete_many({"leave_id": lid}); db.attendance.delete_many({"leave_id": lid})
        db.approval_links.delete_many({"ref": lid}); db.approval_requests.delete_many({"ref": lid})
        db.notifications.delete_many({"reference_id": lid})
        db.notifications.delete_many({"recipient_employee_id": {"$in": ["9011", "9013"]}, "created_at": {"$gte": T0}})
        print("cleaned", lid)


asyncio.run(main())
