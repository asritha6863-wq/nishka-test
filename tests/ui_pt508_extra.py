"""pt.508 extra UI: one-tap page states (desktop + mobile, approve path, server-side empty reason, expired 410, unknown 404),
Approval speed back-one-tap + empty state + API 403/400, ticket create back-once as 9013. QA data only, self-cleaning.
Run: python3 /app/tests/ui_pt508_extra.py"""
import asyncio
import sys
import uuid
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
T0 = datetime.utcnow() - timedelta(seconds=5)
OUT = []


def res(name, ok, info=""):
    OUT.append((name, ok)); print(("PASS " if ok else "FAIL ") + name, info, flush=True)


def seed_leave(expired=False):
    lid = f"LV-QA508-UI-{uuid.uuid4().hex[:4]}"
    raw = "qa508-ui-" + uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    db.leave_requests.insert_one({"leave_id": lid, "employee_id": "9013", "employee_name": "QA-STAFF (TEST)", "branch_id": "HAMDAN", "leave_type": "annual", "start_date": "2026-12-27",
                                  "end_date": "2026-12-28", "days_count": 2, "reason": "QA-508 UI extra", "status": "pending", "approver_id": "9011", "created_at": now})
    exp = now - timedelta(hours=1) if expired else now + timedelta(hours=24)
    db.approval_links.insert_one({"kind": "leave", "ref": lid, "sub": "", "employee_id": "9011", "channel": "whatsapp", "used_at": None, "token_hash": _hash(raw),
                                  "created_at": now, "expires_at": exp, "purge_at": now + timedelta(days=30)})
    return lid, raw


async def layout(pg, tag, sel):
    box = await pg.evaluate(f"""() => {{ const b = document.querySelector("[data-testid='{sel}']"); if (!b) return null; const r = b.getBoundingClientRect();
        return {{w: r.width, x: r.x, vw: window.innerWidth, sw: document.documentElement.scrollWidth, fs: parseFloat(getComputedStyle(b).fontSize)}}; }}""")
    ok = bool(box) and box["sw"] <= box["vw"] + 1 and box["x"] >= 0 and box["x"] + box["w"] <= box["vw"] + 1 and box["fs"] >= 14
    res(f"{tag} layout {sel}", ok, box)


async def onetap(b):
    leaves = []
    try:
        for vp, tag in (({"width": 390, "height": 844}, "m390"), ({"width": 1920, "height": 1080}, "d1920")):
            lid, raw = seed_leave(); leaves.append(lid)
            u = f"{A}/approve/{raw}"
            pg = await b.new_page(viewport=vp)
            r = await pg.goto(u); await pg.wait_for_timeout(800)
            res(f"{tag} GET 200 + approve btn + switch-reject", r.status == 200 and await pg.locator("[data-testid=approve-approve]").count() == 1 and await pg.locator("[data-testid=approve-switch-reject]").count() == 1)
            await layout(pg, tag, "approve-approve")
            if tag == "m390":
                await pg.screenshot(path="/app/.screenshots/pt508x_m_approve.jpg", quality=40, type="jpeg")
            await pg.locator("[data-testid=approve-switch-reject]").click(); await pg.wait_for_timeout(800)
            res(f"{tag} switch→reject form", await pg.locator("[data-testid=approve-note]").count() == 1 and await pg.locator("[data-testid=approve-reject]").count() == 1 and await pg.locator("[data-testid=approve-switch-approve]").count() == 1)
            await layout(pg, tag, "approve-reject")
            # client-side guard
            await pg.locator("[data-testid=approve-reject]").click(); await pg.wait_for_timeout(800)
            res(f"{tag} empty reason client note", await pg.locator("[data-testid=approve-need-note]").is_visible() and db.leave_requests.find_one({"leave_id": lid})["status"] == "pending")
            # server-side guard (bypass JS)
            rr = requests.post(u, data={"action": "reject", "note": "  "})
            res(f"{tag} server empty reason 400 approve-error, not recorded", rr.status_code == 400 and "approve-error" in rr.text and db.leave_requests.find_one({"leave_id": lid})["status"] == "pending"
                and db.approval_links.find_one({"ref": lid})["used_at"] is None, rr.status_code)
            await pg.locator("[data-testid=approve-switch-approve]").click(); await pg.wait_for_timeout(800)
            await pg.locator("[data-testid=approve-approve]").click(); await pg.wait_for_timeout(3000)
            done = await pg.locator("[data-testid=approve-done]").count()
            st = db.leave_requests.find_one({"leave_id": lid})["status"]
            res(f"{tag} approve → approve-done, leave approved", done == 1 and st == "approved", st)
            if tag == "m390":
                await pg.screenshot(path="/app/.screenshots/pt508x_m_done.jpg", quality=40, type="jpeg")
            r = await pg.goto(u); await pg.wait_for_timeout(800)
            h1 = await pg.locator("h1").first.inner_text()
            res(f"{tag} reopen → approve-closed Already recorded", r.status == 410 and await pg.locator("[data-testid=approve-closed]").count() == 1 and "Already recorded" in h1, (r.status, h1))
            await pg.close()
        lid, raw = seed_leave(expired=True); leaves.append(lid)
        pg = await b.new_page(viewport={"width": 390, "height": 844})
        r = await pg.goto(f"{A}/approve/{raw}"); h1 = await pg.locator("h1").first.inner_text()
        res("expired → 410 'expired'", r.status == 410 and "expired" in h1.lower() and db.leave_requests.find_one({"leave_id": lid})["status"] == "pending", (r.status, h1))
        rp = requests.post(f"{A}/approve/{raw}", data={"action": "approve"})
        res("expired POST → 410 not recorded", rp.status_code == 410 and db.leave_requests.find_one({"leave_id": lid})["status"] == "pending", rp.status_code)
        r = await pg.goto(f"{A}/approve/qa508-nope-{uuid.uuid4().hex}"); h1 = await pg.locator("h1").first.inner_text()
        res("unknown token → 404", r.status == 404 and await pg.locator("[data-testid=approve-closed]").count() == 1, (r.status, h1))
        await pg.close()
    finally:
        for lid in leaves:
            db.leave_requests.delete_many({"leave_id": lid}); db.attendance.delete_many({"leave_id": lid})
            db.approval_links.delete_many({"ref": lid}); db.approval_requests.delete_many({"ref": lid})
            db.notifications.delete_many({"reference_id": lid})
        db.notifications.delete_many({"recipient_employee_id": {"$in": ["9011", "9013"]}, "created_at": {"$gte": T0}})
        print("cleaned leaves", leaves, flush=True)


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


async def speed(b):
    # API checks
    s13 = login("9013", QA_PWD); s11 = login("9011", QA_PWD)
    res("API 9013 → 403", s13.get(f"{A}/helpdesk/approval-speed?days=30").status_code == 403)
    res("API days=15 → 400", s11.get(f"{A}/helpdesk/approval-speed?days=15").status_code == 400)
    res("API no auth → 401", requests.get(f"{A}/helpdesk/approval-speed?days=30").status_code == 401)
    d7 = s11.get(f"{A}/helpdesk/approval-speed?days=7").json()
    n7 = len(d7.get("tickets") or [])
    print("9011 7d tickets:", n7, flush=True)
    ctx, pg = await signin(b, "9011", {"width": 390, "height": 844})
    await pg.goto(BASE_URL + "/modules/tickets-hub", wait_until="domcontentloaded"); await pg.wait_for_timeout(7000)
    await pg.locator("[data-testid='approval-speed-entry']:visible").first.click()
    await pg.wait_for_selector("[data-testid='approval-speed-screen']", timeout=30000); await pg.wait_for_timeout(3000)
    for d in (7, 90, 30, 7):
        await pg.locator(f"[data-testid='speed-days-{d}']").click(); await pg.wait_for_timeout(2500)
    err = await pg.locator("[data-testid='speed-error']:visible").count()
    emp = await pg.locator("[data-testid='speed-empty']:visible").count()
    res("chip switching no speed-error", err == 0)
    res("7d empty state matches API", (emp == 1) == (n7 == 0), f"api={n7} empty_shown={emp}")
    await pg.screenshot(path="/app/.screenshots/pt508x_speed_m.jpg", quality=40, type="jpeg")
    await pg.locator("[data-testid='back-button']:visible").first.click(); await pg.wait_for_timeout(2500)
    res("speed back ONE tap → tickets hub", "/modules/tickets-hub" in pg.url and await pg.locator("[data-testid='approval-speed-entry']:visible").count() > 0, pg.url)
    res("speed page errors none", not pg.errs, pg.errs[:2])
    await ctx.close()


async def create_back(b):
    seq0 = db.ticket_counters.find_one({"key": "TKT-2026"})["seq"]
    made = []
    try:
        ctx, pg = await signin(b, "9013", {"width": 390, "height": 844})
        await pg.goto(BASE_URL + "/modules/tickets-hub", wait_until="domcontentloaded"); await pg.wait_for_timeout(6000)
        await pg.locator("[data-testid='tickets-hub-add-btn']:visible").first.click(); await pg.wait_for_timeout(4000)
        print("create url", pg.url, flush=True)
        await pg.get_by_text("IT & Hardware", exact=True).first.click(); await pg.wait_for_timeout(1500)
        await pg.get_by_text("ITH010").first.click(); await pg.wait_for_timeout(1500)
        title = pg.get_by_placeholder("Brief description of the issue")
        await title.fill("QA-508 back-once check")
        await pg.get_by_placeholder("Provide detailed information", exact=False).fill("QA-508 UI regression — please ignore")
        await pg.get_by_text("Submit Ticket", exact=True).click()
        await pg.wait_for_selector("text=Ticket Created!", timeout=30000)
        t = db.tickets.find_one({"title": "QA-508 back-once check", "created_by": "9013"}, sort=[("created_at", -1)])
        if t:
            made.append(t["ticket_id"])
        res("ticket created via UI", bool(t), t and t["ticket_id"])
        await pg.locator("[data-testid='back-button']:visible").first.click(); await pg.wait_for_timeout(2500)
        res("after create, back ONCE leaves the form", "/tickets/create" not in pg.url, pg.url)
        res("create page errors none", not pg.errs, pg.errs[:2])
        await ctx.close()
    finally:
        for tid in made:
            for c in ("ticket_activity", "ticket_escalation_log", "ticket_comments"):
                db[c].delete_many({"ticket_id": tid})
            db.notifications.delete_many({"$or": [{"reference_id": tid}, {"ticket_id": tid}]})
            db.approval_links.delete_many({"ref": tid}); db.approval_requests.delete_many({"ref": tid})
            db.tickets.delete_one({"ticket_id": tid})
        db.ticket_counters.update_one({"key": "TKT-2026"}, {"$set": {"seq": seq0}})
        print("cleaned tickets", made, "seq", seq0, flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        only = sys.argv[1:]
        for fn in (onetap, speed, create_back):
            if only and fn.__name__ not in only:
                continue
            try:
                await fn(b)
            except Exception as e:  # noqa: BLE001
                res(f"{fn.__name__} crashed", False, repr(e)[:300])
        await b.close()
    print(f"RESULT {sum(ok for _, ok in OUT)}/{len(OUT)}", flush=True)


asyncio.run(main())
