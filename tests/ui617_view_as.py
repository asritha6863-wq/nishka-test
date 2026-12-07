"""pt.617 portal + app — View As Staff (banner, view only, Exit), Training Access tab, Download Log, Training Status, Security Log tab.
QA only: 9001 (Super Admin) views as 9013; 9011 (manager) has no View As. The fixtures of t617 (TKT-QA617-*) are switched on for
the Training Status page and closed again; 9013 is added to the training list and removed again. Nothing is deleted.
Run:  python3 /app/tests/ui617_view_as.py   (~4 min, run with nohup; one suite at a time)."""
import asyncio
import sys
from datetime import datetime, timezone

from dotenv import dotenv_values
from playwright.async_api import async_playwright
from pymongo import MongoClient

sys.path.insert(0, "/app/tests")
import t617_view_as_training_admin as t617  # noqa: E402

env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
PW, FAILS, SS = env["QA_ADMIN_PASSWORD"], [], "/tmp/617_"
SHOWN = "() => getComputedStyle(document.getElementById('main-app')).display !== 'none'"


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:500]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


def T(i):
    return f"[data-testid='{i}']"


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


async def portal(b, eid, errs):
    ctx = await b.new_context(viewport={"width": 1366, "height": 800})
    pg = await ctx.new_page()
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_selector("#login-emp-id", state="visible", timeout=120000)
    await pg.fill("#login-emp-id", eid)
    await pg.fill("#login-pwd", PW)
    await pg.click("#login-btn")
    await pg.wait_for_function(SHOWN, timeout=120000)
    return ctx, pg


async def go(pg, page, sel):
    """Open a portal page; the landing page of a fresh sign-in may still be painting, so try again if it took the place."""
    for i in range(4):
        await pg.evaluate(f"navigate('{page}')")
        try:
            await pg.wait_for_selector(sel, timeout=30000)
            return
        except Exception:  # noqa: BLE001
            if i == 3:
                raise


async def portal_part(b, errs):
    ctx, pg = await portal(b, "9001", errs)
    await pg.wait_for_timeout(2500)
    ok("portal · Super Admin has View As Staff, Download Log and Training Status in the menu",
       await pg.locator(T("nav-view-as")).count() == 1 and await pg.locator(T("nav-download-log")).count() == 1 and await pg.locator(T("nav-training-status")).count() == 1)
    await go(pg, "view-as", T("va-search"))
    ok("View As page says: view only, not told, kept in the Security Log, 60 minutes", "nothing can be saved" in (await pg.inner_text(T("va-page"))) and "60 minutes" in (await pg.inner_text(T("va-rule"))))
    await pg.fill(T("va-search"), "QA")
    await pg.wait_for_selector(T("va-person-9013"), timeout=60000)
    ok("…search lists the person with both buttons", await pg.is_visible(T("va-open-portal-9013")) and await pg.is_visible(T("va-open-app-9013")) and await pg.locator(T("va-person-9001")).count() == 0)
    await pg.click(T("va-reason-0"))   # pt.619 — a view needs a reason
    await pg.screenshot(path=SS + "picker.jpg", quality=40, type="jpeg")
    await pg.click(T("va-open-portal-9013"))
    await pg.wait_for_selector(T("view-as-banner"), timeout=120000)
    await pg.wait_for_function(SHOWN, timeout=120000)
    await pg.wait_for_timeout(2500)
    txt = await pg.inner_text(T("view-as-banner"))
    ok("the portal reopens as the person, with the VIEW ONLY bar", "VIEW ONLY" in txt and "QA-STAFF (TEST)" in txt and "#9013" in txt and "QA-ADMIN" in txt and "min left" in txt and "nothing you do here is saved" in txt, txt)
    ok("…name and role in the top bar are the person's", (await pg.inner_text("#user-name")).strip() == "QA-STAFF (TEST)" and (await pg.inner_text("#user-role")).strip() == "EMPLOYEE")
    ok("…the menu is the person's: no Permission Center, no View As, no Security Log",
       await pg.locator(T("nav-permission-center")).count() == 0 and await pg.locator(T("nav-view-as")).count() == 0 and await pg.locator(T("nav-security-log")).count() == 0)
    me = await pg.evaluate("() => ({cu: currentUser.employee_id, seen: canSeeModule('permission-center')})")
    ok("…the page works as 9013", me == {"cu": "9013", "seen": False}, me)
    r = await pg.evaluate("() => fetch(API + '/training-admin/access').then(x => x.status)")
    ok("…admin data is closed to the view (403)", r == 403, r)
    await pg.screenshot(path=SS + "portal_view.jpg", quality=40, type="jpeg")
    before = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1})
    await pg.evaluate("document.body.click()")
    r = await pg.evaluate("() => fetch(API + '/users/9013/display-name', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({display_name: 'QA617 UI MUST NOT SAVE'})}).then(x => x.status)")
    await pg.wait_for_selector(T("view-as-flash"), state="visible", timeout=15000)
    ok("a change is refused and the red 'View only' note shows", r == 403 and "View only" in (await pg.inner_text(T("view-as-flash"))) and db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1}) == before, r)
    await pg.screenshot(path=SS + "portal_refused.jpg", quality=40, type="jpeg")
    pg2 = await ctx.new_page()
    await pg2.goto(BASE + "/api/portal", wait_until="domcontentloaded")
    await pg2.wait_for_function(SHOWN, timeout=120000)
    ok("another tab is still the admin's own portal", (await pg2.inner_text("#user-name")).strip() == "QA-ADMIN (TEST)" and await pg2.locator(T("view-as-banner")).count() == 0)
    await pg2.close()
    await pg.reload(wait_until="domcontentloaded")
    await pg.wait_for_function(SHOWN, timeout=120000)
    ok("a refresh keeps the view", await pg.locator(T("view-as-banner")).count() == 1 and (await pg.inner_text("#user-name")).strip() == "QA-STAFF (TEST)")
    # the Procurement / Travel screens (their own frame, their own calls) carry the same view
    seen = []

    async def on_resp(r):
        if "/api/procurement/" in r.url:
            body = ""
            try:
                body = (await r.text())[:200]
            except Exception:  # noqa: BLE001
                pass
            seen.append((r.request.method, r.url.split("/api/")[1][:60], r.status, bool(r.request.headers.get("x-view-as")), body))
    pg.on("response", lambda r: asyncio.ensure_future(on_resp(r)))
    await pg.evaluate("() => { _keepFrame('procurement', '/'); _keepShow('procurement'); }")
    for _ in range(40):
        if any(x[1].startswith("procurement/me") for x in seen):
            break
        await pg.wait_for_timeout(500)
    await pg.wait_for_timeout(1500)
    fr = [f for f in pg.frames if "procurement-portal" in f.url]
    who = await fr[0].evaluate("() => window.currentUser && window.currentUser.employee_id") if fr else None
    ok("the Procurement frame opens as the person and every call of it carries the view", bool(seen) and all(x[3] for x in seen) and who == "9013", (who, seen[:4]))
    st = await fr[0].evaluate("() => fetch('/api/procurement/requisitions', {method: 'POST', credentials: 'same-origin', headers: {'X-Portal-Session': '1', 'Content-Type': 'application/json', 'X-View-As': JSON.parse(sessionStorage.getItem('view_as')).grant}, body: '{}'}).then(x => x.status)") if fr else 0
    ok("…and a change from inside the frame is refused", st == 403, st)
    print("   frame calls:", [(x[0], x[1], x[2]) for x in seen[:6]], flush=True)
    await pg.screenshot(path=SS + "proc_frame.jpg", quality=40, type="jpeg")
    await pg.evaluate("() => { _keepReset(); }")
    await pg.click(T("view-as-exit"))
    await pg.wait_for_selector(T("va-history-table"), timeout=120000)
    ok("Exit view → back in the admin's own portal on the View As page", await pg.locator(T("view-as-banner")).count() == 0 and (await pg.inner_text("#user-name")).strip() == "QA-ADMIN (TEST)")
    row = await pg.inner_text(T("va-history-row-0"))
    ok("…the view is in the list: who, as whom, where, ended", "QA-ADMIN (TEST)" in row and "QA-STAFF (TEST)" in row and "Admin portal" in row and "Ended" in row and "min" in row, row)
    await pg.screenshot(path=SS + "history.jpg", quality=40, type="jpeg")

    # Permission Center → Training Access
    await go(pg, "permission-center", T("tab-training"))
    await pg.click(T("tab-training"))
    await pg.wait_for_selector(T("training-access-table"), timeout=90000)
    card = await pg.inner_text(T("training-access-card"))
    ok("Training Access tab: who plans, who has calendar + report", "plans the trainings" in card.lower() and "calendar" in card.lower() and "attendance report" in card.lower() and await pg.is_visible(T("training-access-row-9001"))
       and "Super Admin" in await pg.inner_text(T("training-access-row-9001")) and await pg.is_visible(T("training-access-change-planner")), card[:300])
    await pg.fill(T("training-access-pick"), "9013 — QA-STAFF (TEST)")
    await pg.click(T("training-access-add"))
    await pg.wait_for_selector(T("training-access-row-9013"), timeout=60000)
    ok("…add a person: on the list as 'Added here', with Remove", "Added here" in await pg.inner_text(T("training-access-row-9013")) and await pg.is_visible(T("training-access-remove-9013"))
       and "can now open" in await pg.inner_text(T("training-access-msg")) and "9013" in ((db.helpdesk_engine_settings.find_one({"key": "training"}) or {}).get("qa_viewers") or []))
    await pg.screenshot(path=SS + "training_access.jpg", quality=40, type="jpeg")
    await pg.click(T("training-access-remove-9013"))
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='training-access-row-9013']\")", timeout=60000)
    ok("…Remove takes the person off again", "no longer" in await pg.inner_text(T("training-access-msg")) and "9013" not in ((db.helpdesk_engine_settings.find_one({"key": "training"}) or {}).get("qa_viewers") or [])
       and "removed" in await pg.inner_text(T("training-access-log")))
    await pg.click(T("training-access-change-planner"))
    await pg.wait_for_selector(T("tp-pick"), timeout=60000)
    ok("…'Change the planner' opens the Training Planner page", await pg.is_visible(T("tp-save")))

    # Download Log
    await go(pg, "download-log", T("dlg-table"))
    total = int((await pg.inner_text(T("dlg-total"))).strip())
    body = await pg.inner_text(T("dlg-body"))
    ok("Download Log: files with who / which / when", total >= 6 and "Staff Attendance (one day)" in body and "Monthly Attendance Sheet" in body and "Training Attendance Report" in body and "QA-ADMIN (TEST)" in body
       and "while viewing as QA-DIRECTOR (TEST)" in body, (total, body[:300]))
    await pg.screenshot(path=SS + "download_log.jpg", quality=40, type="jpeg")
    await pg.select_option(T("dlg-kind"), "attendance_sheet")
    await pg.wait_for_function("() => { const r = [...document.querySelectorAll(\"[data-testid^='dlg-row-']\")]; return r.length && r.every(x => x.innerText.includes('Monthly Attendance Sheet')); }", timeout=60000)
    ok("…filter by file", True)
    await pg.fill(T("dlg-search"), "NOBODY-617")
    await pg.wait_for_selector(T("dlg-empty"), timeout=60000)
    ok("…search with no match says so", "No attendance file" in await pg.inner_text(T("dlg-empty")))

    # Training Status
    t617.fixtures(True)
    db.tickets.update_one({"ticket_id": t617.UP}, {"$set": {"training.reminded": [f"{t617.FAR}:am"], f"training.reminder_log.{t617.FAR}:am": {"at": "2031-03-14T06:00:20+00:00", "told": 2}}})
    await go(pg, "training-status", T("ts-upcoming"))
    up, pend, wait, sent = [await pg.inner_text(T(x)) for x in ("ts-upcoming-card", "ts-pending-card", "ts-waiting-card", "ts-sent-card")]
    chips = await pg.evaluate("() => { const r = [...document.querySelectorAll(\"[data-testid^='ts-upcoming-row-']\")].find(x => x.innerText.includes('TKT-QA617-UP')); return r ? [...r.querySelectorAll('[data-state]')].map(x => x.dataset.state + ':' + x.innerText) : []; }")
    ok("Training Status: the training to come with 10:00 sent and 18:00 to come", "QA617 upcoming training" in up and "QA Room 617" in up and len(chips) == 2 and chips[0].startswith("sent:") and "2 told" in chips[0]
       and chips[1].startswith("scheduled:") and "goes out 14/03/2031" in chips[1], chips)
    ok("…attendance still to mark, waiting for a plan, reminders sent", "QA617 attendance not marked" in pend and "1 day" in pend and "QA617 waiting for a plan" in wait and "4 days" in wait and "TKT-QA617-UP" in sent and "10:00 the day before" in sent)
    counts = [int((await pg.inner_text(T(x))).strip()) for x in ("ts-count-upcoming", "ts-count-sent", "ts-count-pending", "ts-count-waiting")]
    ok("…the four counters and the reminder clock line", all(c >= 1 for c in counts) and "10:00" in await pg.inner_text(T("ts-clock")) and "18:00" in await pg.inner_text(T("ts-clock")), counts)
    await pg.screenshot(path=SS + "training_status.jpg", quality=40, type="jpeg", full_page=True)
    t617.fixtures(False)
    await pg.click(T("ts-refresh"))
    await pg.wait_for_function("() => !document.body.innerText.includes('QA617 attendance not marked')", timeout=60000)
    ok("…Refresh drops finished tickets", True)

    # Security Log → View As Staff
    await go(pg, "security-log", T("sec-tab-viewas"))
    await pg.click(T("sec-tab-viewas"))
    await pg.wait_for_selector(T("sec-viewas-table"), timeout=90000)
    ok("Security Log has the View As Staff tab with every view", "QA-STAFF (TEST)" in await pg.inner_text(T("sec-viewas-row-0")) and int((await pg.inner_text(T("sec-viewas-total"))).strip()) >= 1)
    await pg.screenshot(path=SS + "security_log.jpg", quality=40, type="jpeg")
    await ctx.close()

    ctx, pg = await portal(b, "9011", errs)
    ok("portal · a manager has no View As Staff in the menu", await pg.locator(T("nav-view-as")).count() == 0)
    await pg.wait_for_timeout(2500)
    await go(pg, "view-as", T("va-denied"))
    ok("…and the page itself says it is only for Super Admin and 007", "only for Super Admin and 007" in await pg.inner_text(T("va-denied")))
    await ctx.close()


async def app_part(b, errs):
    ctx, pg = await app(b, "9001", errs)
    await pg.goto(BASE + "/profile", wait_until="domcontentloaded")
    await pg.locator(T("view-as-link")).first.wait_for(state="visible", timeout=120000)
    ok("app · Super Admin's profile has View As Staff", True)
    await pg.locator(T("view-as-link")).first.click()
    await pg.locator(T("view-as-search")).first.wait_for(state="visible", timeout=60000)
    ok("…the screen explains: view only, not told, Security Log", "nothing can be saved" in await pg.locator(T("view-as-rule")).first.inner_text())
    await pg.locator(T("view-as-search")).first.fill("9013")
    await pg.locator(T("view-as-person-9013")).first.wait_for(state="visible", timeout=60000)
    await pg.locator(T("view-as-reason-1")).first.click()   # pt.619 — a view needs a reason
    await pg.screenshot(path=SS + "app_picker.jpg", quality=40, type="jpeg")
    await pg.locator(T("view-as-start-9013")).first.click()
    await pg.locator(T("view-as-banner")).first.wait_for(state="visible", timeout=120000)
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    await pg.wait_for_timeout(2500)
    txt = await pg.locator(T("view-as-banner")).first.inner_text()
    ok("the app reopens as the person with the bar on top", "Viewing as QA-STAFF (TEST)" in txt and "#9013" in txt and "View only" in txt and "min left" in txt, txt)
    await pg.screenshot(path=SS + "app_view.jpg", quality=40, type="jpeg")
    kept = await pg.evaluate("() => JSON.parse(localStorage.getItem('user')).employee_id")
    ok("…the admin's own sign-in stays the saved one", kept == "9001", kept)
    r = await pg.evaluate("() => fetch('/api/user-rbac/9013').then(x => x.json()).then(d => d.employee_id + ':' + d.role)")
    ok("…calls answer as 9013", r == "9013:employee", r)
    before = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1})
    r = await pg.evaluate("() => fetch('/api/users/9013/display-name', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({display_name: 'QA617 APP MUST NOT SAVE'})}).then(x => x.json().then(d => x.status + ':' + d.code))")
    ok("…a change is refused (view only) and nothing is saved", r == "403:view_only" and db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1}) == before, r)
    await pg.goto(BASE + "/profile", wait_until="domcontentloaded")
    await pg.locator(T("view-as-profile-exit")).first.wait_for(state="visible", timeout=120000)
    prof = await pg.locator("body").inner_text()
    ok("a reload keeps the view; the profile is the person's, Sign Out became Exit view, no View As link",
       await pg.locator(T("view-as-banner")).count() >= 1 and "QA-STAFF" in prof and await pg.locator(T("view-as-link")).count() == 0 and "Exit view" in prof)
    await pg.screenshot(path=SS + "app_profile_view.jpg", quality=40, type="jpeg")
    await pg.locator(T("view-as-exit-btn")).first.click()
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='view-as-banner']\")", timeout=60000)
    await pg.goto(BASE + "/profile", wait_until="domcontentloaded")
    await pg.locator(T("view-as-link")).first.wait_for(state="visible", timeout=120000)
    ok("Exit view → the admin's own app again", "QA-ADMIN" in await pg.locator("body").inner_text() and await pg.locator(T("view-as-banner")).count() == 0
       and await pg.evaluate("() => localStorage.getItem('view_as')") is None)
    ev = db.security_events.find_one({"type": "view_as", "employee_id": "9001", "surface": "app"}, {"_id": 0}, sort=[("at", -1)])
    ok("…and the app view is in the Security Log, ended", ev and ev["target_id"] == "9013" and ev.get("ended_at") and (ev.get("requests") or 0) >= 1, ev)
    await pg.goto(BASE + "/view-as?eid=9012", wait_until="domcontentloaded")
    await pg.locator(T("view-as-person-9012")).first.wait_for(state="visible", timeout=120000)
    ok("a link with the person's ID opens the screen with the person found (the reason is still asked)", await pg.locator(T("view-as-banner")).count() == 0 and await pg.locator(T("view-as-reason-0")).count() >= 1)
    await ctx.close()

    # pt.618 — the same link where nobody is signed in to the staff app (on the live site the portal and the app are two sites)
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE + "/view-as?eid=9013", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    ok("signed out · the link asks to sign in (no 'only for Super Admin' note)", await pg.locator(T("view-as-denied")).count() == 0 and "/login" in pg.url, pg.url)
    await pg.locator("input").nth(0).fill("9001")
    await pg.locator("input").nth(1).fill(PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("view-as-person-9013")).first.wait_for(state="visible", timeout=120000)
    ok("…and the sign-in comes back to the screen with the person found", "/view-as" in pg.url, pg.url)
    await pg.locator(T("view-as-reason-0")).first.click()
    await pg.locator(T("view-as-start-9013")).first.click()
    await pg.locator(T("view-as-banner")).first.wait_for(state="visible", timeout=120000)
    txt = await pg.locator(T("view-as-banner")).first.inner_text()
    ok("…a reason and 'View as' open the app as the person", "QA-STAFF (TEST)" in txt and "#9013" in txt, txt)
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    await pg.wait_for_timeout(2500)
    await pg.screenshot(path=SS + "app_link_signed_out.jpg", quality=40, type="jpeg")
    await pg.locator(T("view-as-exit-btn")).first.click()
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='view-as-banner']\")", timeout=60000)
    await ctx.close()

    ctx, pg = await app(b, "9011", errs)
    await pg.goto(BASE + "/profile", wait_until="domcontentloaded")
    await pg.locator(T("active-sessions-link")).first.wait_for(state="visible", timeout=120000)
    ok("app · a manager has no View As Staff on the profile", await pg.locator(T("view-as-link")).count() == 0)
    await pg.goto(BASE + "/view-as", wait_until="domcontentloaded")
    await pg.locator(T("view-as-denied")).first.wait_for(state="visible", timeout=120000)
    note = await pg.locator(T("view-as-denied")).first.inner_text()
    ok("…and the screen is closed to him — it says who is signed in here", "QA-MANAGER (TEST)" in note and "#9011" in note and "only for Super Admin and 007" in note, note)
    await pg.screenshot(path=SS + "app_denied.jpg", quality=40, type="jpeg")
    await pg.locator(T("view-as-switch-account")).first.click()
    await pg.wait_for_function("() => location.pathname.indexOf('/login') === 0 && localStorage.getItem('post_login_route') === '/view-as' && !localStorage.getItem('user')", timeout=60000)
    ok("…'Sign in as yourself' signs him out and brings the sign-in screen, to come back here", True)
    await ctx.close()


async def main():
    errs = []
    async with async_playwright() as p:
        b = None
        try:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            await portal_part(b, errs)
            await app_part(b, errs)
            ok("no page errors in the portal or the app", not errs, errs[:3])
        except Exception as e:  # noqa: BLE001
            ok(f"suite ran to the end ({type(e).__name__})", False, e)
        finally:
            if b:
                await b.close()
            t617.fixtures(False)
            db.security_events.update_many({"type": "view_as", "employee_id": "9001", "ended_at": None}, {"$set": {"ended_at": datetime.now(timezone.utc).isoformat()}})   # a QA view left open by a broken run
            db.helpdesk_engine_settings.update_one({"key": "training"}, {"$pull": {"qa_viewers": "9013"}})
    ok("clean: no real person was ever viewed or added", db.security_events.count_documents({"type": "view_as", "target_id": {"$not": {"$regex": "^90"}}}) == 0
       and not ((db.helpdesk_engine_settings.find_one({"key": "training"}) or {}).get("viewers")))
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
