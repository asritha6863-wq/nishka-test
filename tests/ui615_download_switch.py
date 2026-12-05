"""pt.615 portal — the 'Files (Excel / PDF)' switch in the Permission Center and the attendance sheet download it opens.
QA only: 9001 (admin) switches, 9013 (employee) downloads. 165 / 9012 are only LOOKED at. 9013's sheet tick is $set and $unset again."""
import asyncio
import sys

import requests
from dotenv import dotenv_values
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


def switch(access):
    tok = requests.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": PW}, timeout=60).json()["access_token"]
    return requests.put(f"{BASE}/api/user-rbac/9013/download-access", headers={"Authorization": f"Bearer {tok}"}, json={"access": access}, timeout=30)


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
            ok("Permission Center · an employee shows the Files box with Off / Monthly Attendance Sheet only / Every screen, Off active",
               [await on("off"), await on("attendance_sheet"), await on("all")] == ["1", "0", "0"] and "no files" in (await pg.inner_text(T("emp-download-note"))))
            ok("…while Off the Export box of the sheet is not ticked", await pg.is_checked(T("emp-perm-attendance_sheet-view")) and not await pg.is_checked(T("emp-perm-attendance_sheet-export")))
            await pg.click(T("emp-download-attendance_sheet"))
            await pg.wait_for_function("() => (document.querySelector(\"[data-testid='emp-download-attendance_sheet']\") || {dataset: {}}).dataset.on === '1'", timeout=60000)
            await pg.wait_for_timeout(500)
            note = await pg.inner_text(T("emp-download-note"))
            ok("…one tap on 'Monthly Attendance Sheet only' switches it on and says what it gives", [await on("off"), await on("all")] == ["0", "0"] and "attendance sheet Excel" in note and "Every other file stays off" in note, note)
            ok("…and the sheet's Export box is now ticked, no other Export box is", await pg.is_checked(T("emp-perm-attendance_sheet-export"))
               and await pg.evaluate("() => [...document.querySelectorAll(\"input[data-testid^='emp-perm-'][data-testid$='-export']\")].filter(x => x.checked).length") == 1)
            await pg.locator(T("emp-download-box")).scroll_into_view_if_needed()
            await pg.screenshot(path=SS + "switch_on.jpg", quality=40, type="jpeg")
            await pick(pg, "165")
            ok("Bushara (165) opens on 'Monthly Attendance Sheet only' without anyone switching it", [await on("off"), await on("attendance_sheet"), await on("all")] == ["0", "1", "0"])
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
            from openpyxl import load_workbook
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
            ok("no page errors in the portal", not errs, errs[:3])
        finally:
            if b:
                await b.close()
            switch("off")
            db.user_rbac_overrides.update_one({"employee_id": "9013"}, {"$unset": {"permissions.attendance_sheet": ""}})
    ok("clean: no real employee has a stored switch, 165 untouched", db.users.count_documents({"download_access": {"$exists": True}, "is_test_account": {"$ne": True}}) == 0)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}", flush=True)
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
