"""pt.615 / pt.616 portal + app — the 'Files (Excel / PDF)' switch in the Permission Center and the attendance Excel files it opens:
Monthly Attendance Sheet (QA employee 9013) and Staff Attendance (QA store manager 9011, portal and Expo web).
QA only: 9001 (admin) switches. 165 / 9012 are only LOOKED at. 9013's sheet tick is $set and $unset again, both switches end on off."""
import asyncio
import sys

import requests
from dotenv import dotenv_values
from openpyxl import load_workbook
from playwright.async_api import async_playwright
from pymongo import MongoClient

env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
PW, FAILS, SS = env["QA_ADMIN_PASSWORD"], [], "/tmp/615_"


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:500]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


def T(i):
    return f"[data-testid='{i}']"


def switch(access, eid="9013"):
    tok = requests.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": PW}, timeout=60).json()["access_token"]
    return requests.put(f"{BASE}/api/user-rbac/{eid}/download-access", headers={"Authorization": f"Bearer {tok}"}, json={"access": access}, timeout=30)


async def app(b, eid, errs):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    return ctx, pg


async def board_page(pg):
    """Portal: open Staff Attendance and wait until the day is painted."""
    await pg.evaluate("navigate('attendance-board')")
    await pg.wait_for_selector(T("ab-tile-total"), timeout=120000)
    await pg.wait_for_timeout(1200)


async def portal(b, eid, errs):
    ctx = await b.new_context(viewport={"width": 1366, "height": 800}, accept_downloads=True)
    pg = await ctx.new_page()
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_selector("#login-emp-id", state="visible", timeout=120000)
    await pg.fill("#login-emp-id", eid)
    await pg.fill("#login-pwd", PW)
    await pg.click("#login-btn")
    await pg.wait_for_function("() => getComputedStyle(document.getElementById('main-app')).display !== 'none'", timeout=120000)
    return ctx, pg


async def pick(pg, eid):
    await pg.evaluate(f"_upcPickEmp('{eid}', '{eid}')")
    await pg.wait_for_function(f"() => {{ const b = document.querySelector(\"[data-testid='emp-download-box']\"); const t = document.querySelector(\"[data-testid='emp-perm-table']\"); return b && t && document.getElementById('upc-emp').value === '{eid}'; }}", timeout=60000)
    await pg.wait_for_timeout(600)


async def main():
    errs = []
    assert "attendance_sheet" not in ((db.user_rbac_overrides.find_one({"employee_id": "9013"}, {"_id": 0, "permissions": 1}) or {}).get("permissions") or {})
    switch("off")
    switch("off", "9011")
    db.user_rbac_overrides.update_one({"employee_id": "9013"}, {"$set": {"permissions.attendance_sheet": ["view"]}})
    async with async_playwright() as p:
        b = None
        try:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            ctx, pg = await portal(b, "9001", errs)
            await pg.evaluate("navigate('permission-center')")
            await pg.wait_for_selector(T("tab-employee"), timeout=90000)
            await pg.click(T("tab-employee"))
            await pg.wait_for_selector("#upc-emp-search", timeout=60000)
            await pick(pg, "9013")
            on = lambda k: pg.get_attribute(T("emp-download-" + k), "data-on")  # noqa: E731
            ok("Permission Center · an employee shows the Files box with Off / Attendance pages only / Every screen, Off active",
               [await on("off"), await on("attendance_sheet"), await on("all")] == ["1", "0", "0"] and "no files" in (await pg.inner_text(T("emp-download-note")))
               and (await pg.inner_text(T("emp-download-attendance_sheet"))).strip() == "Attendance pages only")
            ok("…while Off the Export box of the sheet is not ticked", await pg.is_checked(T("emp-perm-attendance_sheet-view")) and not await pg.is_checked(T("emp-perm-attendance_sheet-export")))
            await pg.click(T("emp-download-attendance_sheet"))
            await pg.wait_for_function("() => (document.querySelector(\"[data-testid='emp-download-attendance_sheet']\") || {dataset: {}}).dataset.on === '1'", timeout=60000)
            await pg.wait_for_timeout(500)
            note = await pg.inner_text(T("emp-download-note"))
            ok("…one tap on 'Attendance pages only' switches it on and says what it gives", [await on("off"), await on("all")] == ["0", "0"] and "Staff Attendance" in note and "Monthly Attendance Sheet" in note and "Every other file stays off" in note, note)
            ok("…and the sheet's Export box is now ticked, no other Export box is", await pg.is_checked(T("emp-perm-attendance_sheet-export"))
               and await pg.evaluate("() => [...document.querySelectorAll(\"input[data-testid^='emp-perm-'][data-testid$='-export']\")].filter(x => x.checked).length") == 1)
            await pg.locator(T("emp-download-box")).scroll_into_view_if_needed()
            await pg.screenshot(path=SS + "switch_on.jpg", quality=40, type="jpeg")
            await pick(pg, "165")
            ok("Bushara (165) opens on 'Attendance pages only' without anyone switching it", [await on("off"), await on("attendance_sheet"), await on("all")] == ["0", "1", "0"])
            await pg.screenshot(path=SS + "bushara.jpg", quality=40, type="jpeg")
            await pick(pg, "9012")
            ok("a director shows 'On through the role' and no switch", await pg.is_visible(T("emp-download-by-role")) and await pg.locator(T("emp-download-off")).count() == 0)
            await ctx.close()

            ctx, pg = await portal(b, "9013", errs)
            await pg.evaluate("navigate('attendance-sheet')")
            await pg.wait_for_selector(T("as-export"), timeout=120000)
            await pg.wait_for_timeout(1500)
            ok("the employee sees 'Download to Excel' on the Monthly Attendance Sheet", await pg.is_visible(T("as-export")) and (await pg.inner_text(T("as-export"))).strip() == "Download to Excel")
            async with pg.expect_download(timeout=120000) as got:
                await pg.click(T("as-export"))
            d = await got.value
            path = await d.path()
            ok("…and the Excel file arrives", d.suggested_filename.startswith("attendance-") and d.suggested_filename.endswith(".xlsx") and load_workbook(open(path, "rb")).active.title == "Attendance", d.suggested_filename)
            await pg.screenshot(path=SS + "sheet.jpg", quality=40, type="jpeg")
            switch("off")
            await pg.reload(wait_until="domcontentloaded")
            await pg.wait_for_function("() => getComputedStyle(document.getElementById('main-app')).display !== 'none'", timeout=120000)
            await pg.evaluate("navigate('attendance-sheet')")
            await pg.wait_for_selector(T("as-late-rules"), timeout=120000)
            gone = True
            try:   # the portal re-reads the rights on load and every 45 s, then repaints the page
                await pg.wait_for_function("() => !document.querySelector(\"[data-testid='as-export']\") && !!document.querySelector(\"[data-testid='as-late-rules']\")", timeout=70000)
            except Exception:  # noqa: BLE001
                gone = False
            ok("switched off again: the button is gone for him", gone)
            r = await pg.evaluate("() => fetch('/api/attendance-sheet/export?month=' + window._as.month).then(x => x.status)")
            ok("…and the server refuses the file (403)", r == 403, r)

            # ── pt.616 — Staff Attendance: the Excel a store manager (downloads off by role) gets through the switch
            await ctx.close()
            ctx, pg = await portal(b, "9011", errs)
            await board_page(pg)
            ok("Staff Attendance · switch off: the store manager sees the board but no Excel button", not await pg.is_visible(T("ab-excel")))
            switch("attendance_sheet", "9011")
            await pg.click(T("ab-refresh"))
            await pg.wait_for_function("() => { const x = document.querySelector(\"[data-testid='ab-excel']\"); return x && x.hasAttribute('data-dl-ok') && getComputedStyle(x).display !== 'none'; }", timeout=60000)
            ok("…switched to 'Attendance pages only': the Excel button shows after a refresh", await pg.is_visible(T("ab-excel")))
            async with pg.expect_download(timeout=120000) as got:
                await pg.click(T("ab-excel"))
            d = await got.value
            ws = load_workbook(open(await d.path(), "rb")).active
            ok("…and the Staff Attendance Excel arrives", d.suggested_filename.startswith("Staff-Attendance-") and d.suggested_filename.endswith(".xlsx") and "Staff attendance" in str(ws["A1"].value), d.suggested_filename)
            await pg.screenshot(path=SS + "board.jpg", quality=40, type="jpeg")
            actx, apg = await app(b, "9011", errs)
            await apg.goto(BASE + "/attendance/board", wait_until="domcontentloaded")
            await apg.locator(T("board-tile-total")).first.wait_for(state="visible", timeout=120000)
            shown = True
            try:
                await apg.locator(T("board-excel-btn")).first.wait_for(state="visible", timeout=30000)
            except Exception:  # noqa: BLE001
                shown = False
            ok("…the app's Staff Attendance screen shows him the Excel button too", shown)
            await apg.screenshot(path=SS + "app_board.jpg", quality=40, type="jpeg")
            switch("off", "9011")
            await apg.reload(wait_until="domcontentloaded")
            await apg.locator(T("board-tile-total")).first.wait_for(state="visible", timeout=120000)
            await apg.wait_for_timeout(2500)
            ok("…switched off: the app hides the button again", await apg.locator(T("board-excel-btn")).count() == 0)
            await actx.close()
            await pg.click(T("ab-refresh"))
            hidden = True
            try:
                await pg.wait_for_function("() => { const x = document.querySelector(\"[data-testid='ab-excel']\"); return x && getComputedStyle(x).display === 'none'; }", timeout=60000)
            except Exception:  # noqa: BLE001
                hidden = False
            ok("…and the portal hides it again after a refresh", hidden)
            r = await pg.evaluate("() => fetch(document.querySelector(\"[data-testid='ab-excel']\").getAttribute('href')).then(x => x.status)")
            ok("…and the server refuses the file (403)", r == 403, r)
            ok("no page errors in the portal or the app", not errs, errs[:3])
        finally:
            if b:
                await b.close()
            switch("off")
            switch("off", "9011")
            db.user_rbac_overrides.update_one({"employee_id": "9013"}, {"$unset": {"permissions.attendance_sheet": ""}})
    ok("clean: no real employee has a stored switch, 165 untouched", db.users.count_documents({"download_access": {"$exists": True}, "is_test_account": {"$ne": True}}) == 0)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}", flush=True)
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
