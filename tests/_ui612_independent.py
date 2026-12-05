"""pt.612 — independent UI smoke at 390x844: layout check only for the
escalate sheet, the plan form and the training card (button labels not cut).

Uses a fresh QA fixture TKT-QA612-UI-IND (requester 9013, handler 9011,
QA stand-in planner 9001). Nothing is deleted."""
import asyncio, os, sys
from datetime import datetime, timedelta, timezone
from dotenv import dotenv_values
from pymongo import MongoClient
from playwright.async_api import async_playwright

env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
PW = env["QA_ADMIN_PASSWORD"]
TID = "TKT-QA612-UI-IND"
UAE_TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
FAILS = []


def ok(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" | {str(extra)[:300]}"), flush=True)
    if not cond:
        FAILS.append(name)


def T(i):
    return f"[data-testid='{i}']"


def seed():
    now = datetime.now(timezone.utc)
    db.tickets.replace_one({"ticket_id": TID}, {
        "ticket_id": TID, "ticket_number": TID,
        "title": "QA612 UI-IND training",
        "description": "qa — ignore",
        "category": "hr_admin", "routed_to_department": "HR Department",
        "department": "HR Department", "type_code": "HR007",
        "type_name": "Training request", "priority": "low", "status": "assigned",
        "store_id": "HAMDAN", "store_name": "HAMDAN",
        "created_by": "9013", "created_by_name": "QA-STAFF (TEST)",
        "assigned_to": "9011", "assigned_to_name": "QA-MANAGER (TEST)",
        "assigned_at": now, "created_at": now, "updated_at": now,
        "escalation_level": 1,
    }, upsert=True)
    db.helpdesk_engine_settings.update_one({"key": "training"},
        {"$set": {"qa_planner_id": "9001"}}, upsert=True)


def cleanup(prev):
    db.tickets.update_one({"ticket_id": TID},
        {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    db.notifications.update_many({"reference_id": TID, "is_read": False},
                                 {"$set": {"is_read": True}})
    # (main agent) always unset — a QA stand-in left by an earlier run must never be "restored"
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": ""}})


async def sign_in(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg._dlg = []
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    await pg.goto(f"{BASE}/tickets/{TID}", wait_until="domcontentloaded")
    await pg.wait_for_timeout(5000)
    return ctx, pg


async def check_in_viewport(pg, testid, name, vw_h=844):
    """Check element exists and fits in viewport (no horizontal cut)."""
    el = pg.locator(T(testid)).first
    try:
        await el.wait_for(timeout=15000, state="visible")
    except Exception as e:
        ok(f"{name}: visible", False, str(e)[:160])
        return False
    box = await el.bounding_box()
    if not box:
        ok(f"{name}: has bounding box", False)
        return False
    fits_x = box["x"] >= 0 and (box["x"] + box["width"]) <= 390 + 1
    ok(f"{name}: fits horizontally (x={box['x']:.0f}, w={box['width']:.0f})", fits_x, box)
    return True


async def label_not_cut(pg, testid, name):
    """Make sure visible text is not empty and does not end with … (ellipsis)."""
    el = pg.locator(T(testid)).first
    try:
        txt = (await el.inner_text(timeout=5000)).strip()
    except Exception:
        txt = ""
    cut = txt.endswith("…") or txt.endswith("...")
    ok(f"{name}: label '{txt[:40]}' not cut", bool(txt) and not cut, txt)


async def main():
    prev = (db.helpdesk_engine_settings.find_one({"key": "training"}) or {}).get("qa_planner_id")
    seed()
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(headless=True, executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            # Session A: Handler 9011 — escalate modal
            ctx, pg = await sign_in(b, "9011")
            await check_in_viewport(pg, "training-escalate-open", "escalate button")
            await label_not_cut(pg, "training-escalate-open", "escalate button")
            await pg.locator(T("training-escalate-open")).first.click()
            await pg.wait_for_timeout(1500)
            for tid in ("training-escalate-modal", "training-mode-hand_over",
                        "training-mode-keep", "training-escalate-note",
                        "training-escalate-send", "training-escalate-close"):
                await check_in_viewport(pg, tid, f"escalate modal → {tid}")
            await label_not_cut(pg, "training-escalate-send", "send button")
            await label_not_cut(pg, "training-escalate-close", "close button")
            # Pick keep and send
            await pg.locator(T("training-mode-keep")).first.click()
            await pg.locator(T("training-escalate-note")).first.fill("UI-IND note")
            await pg.locator(T("training-escalate-send")).first.click()
            await pg.wait_for_timeout(4000)
            # Card visible
            await check_in_viewport(pg, "training-card", "training card")
            await check_in_viewport(pg, "training-with", "training-with")
            await check_in_viewport(pg, "training-escalate-said", "training-escalate-said")
            await check_in_viewport(pg, "training-plan-waiting", "training-plan-waiting")
            await check_in_viewport(pg, "training-loop", "training-loop")
            await check_in_viewport(pg, "training-handover-later", "handover-later link")
            await ctx.close()

            # Session B: Planner 9001 — plan form
            ctx, pg = await sign_in(b, "9001")
            await check_in_viewport(pg, "training-plan-open", "plan open button")
            await label_not_cut(pg, "training-plan-open", "plan open")
            await pg.locator(T("training-plan-open")).first.click()
            await pg.wait_for_timeout(1500)
            for tid in ("training-plan-form", "training-plan-date-input",
                        "training-plan-text", "training-plan-cancel",
                        "training-plan-save"):
                await check_in_viewport(pg, tid, f"plan form → {tid}")
            await label_not_cut(pg, "training-plan-save", "plan save")
            await label_not_cut(pg, "training-plan-cancel", "plan cancel")
            # Save a valid plan
            await pg.locator(T("training-plan-date-input")).first.fill(
                (UAE_TODAY + timedelta(days=2)).strftime("%d/%m/%Y"))
            await pg.locator(T("training-plan-text")).first.fill(
                "QA-IND: product training at HO, 10:00–13:00")
            await pg.locator(T("training-plan-time-start")).first.click()   # pt.614 — time and place are part of the plan
            await pg.locator(T("training-plan-time-h-10")).first.click()
            await pg.locator(T("training-plan-time-len-2")).first.click()
            await pg.locator(T("training-plan-place")).first.fill("HO")
            await pg.locator(T("training-plan-save")).first.click()
            await pg.wait_for_timeout(4000)
            await check_in_viewport(pg, "training-plan", "training-plan (after save)")
            await check_in_viewport(pg, "training-plan-date", "training-plan-date")
            await check_in_viewport(pg, "training-plan-note", "training-plan-note")
            await ctx.close()

            # Session C: Requester 9013 — card without buttons
            ctx, pg = await sign_in(b, "9013")
            await check_in_viewport(pg, "training-card", "requester sees card")
            no_esc = await pg.locator(T("training-escalate-open")).count()
            no_plan = await pg.locator(T("training-plan-open")).count()
            no_handover = await pg.locator(T("training-handover-later")).count()
            ok("requester has NO escalate button", no_esc == 0, no_esc)
            ok("requester has NO plan-open button", no_plan == 0, no_plan)
            ok("requester has NO handover-later link", no_handover == 0, no_handover)
            await ctx.close()
            await b.close()
    finally:
        cleanup(prev)

    total = len(FAILS)
    print(f"\n{'ALL PASS' if total == 0 else f'{total} FAILS: {FAILS}'}", flush=True)
    sys.exit(0 if total == 0 else 1)


if __name__ == "__main__":
    asyncio.run(main())
