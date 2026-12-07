"""pt.619 portal + app — the reason before a view · the staff app in ONE click from the portal (no second sign-in, view only, the
tab closes on Exit) · Download Log as Excel · Branch Management warns about a store head who has left.
QA only: 9001 (Super Admin) views as 9013. The head-check warning is shown with a made-up answer in the browser — no record is touched.
Run:  python3 /app/tests/ui619_one_click.py   (~2.5 min, run with nohup; one suite at a time)."""
import asyncio
import sys
from datetime import datetime, timezone

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import ui617_view_as as u  # noqa: E402

db, BASE, T, ok, FAILS, SS = u.db, u.BASE, u.T, u.ok, u.FAILS, "/tmp/619_"
GONE = "() => !document.querySelector(\"[data-testid='view-as-banner']\")"


async def portal_part(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    codes = []

    async def on_resp(r):
        if r.url.endswith("/api/view-as/handoff") and r.status == 200:
            codes.append((await r.json()).get("code"))
    pg.on("response", lambda r: asyncio.ensure_future(on_resp(r)))
    await u.go(pg, "view-as", T("va-search"))
    box = await pg.inner_text(T("va-reason-box"))
    ok("View As page asks 'Why are you viewing?' first, with ready reasons and a box for your own", "Why are you viewing" in box and await pg.locator("[data-testid^='va-reason-']:not([data-testid='va-reason-box']):not([data-testid='va-reason-own'])").count() >= 4
       and await pg.is_visible(T("va-reason-own")), box[:200])
    await pg.fill(T("va-search"), "QA")
    await pg.wait_for_selector(T("va-person-9013"), timeout=60000)
    views = db.security_events.count_documents({"type": "view_as", "employee_id": "9001"})
    await pg.click(T("va-open-portal-9013"))
    await pg.wait_for_function("() => /why you are viewing/i.test(document.querySelector(\"[data-testid='va-msg']\").textContent)", timeout=15000)
    ok("without a reason nothing opens — the page says to pick one", await pg.locator(T("view-as-banner")).count() == 0 and db.security_events.count_documents({"type": "view_as", "employee_id": "9001"}) == views)
    await pg.click(T("va-reason-2"))
    ok("a ready reason is picked with one click", await pg.get_attribute(T("va-reason-2"), "aria-pressed") == "true" and await pg.get_attribute(T("va-reason-0"), "aria-pressed") == "false")
    await pg.fill(T("va-reason-own"), "QA619 own words: store asked for help")
    ok("…typing your own reason takes its place", await pg.get_attribute(T("va-reason-2"), "aria-pressed") == "false")
    await pg.screenshot(path=SS + "reason.jpg", quality=40, type="jpeg")

    # one click: the staff app as the person, no sign-in there
    async with ctx.expect_page() as opened:
        await pg.click(T("va-open-app-9013"))
    tab = await opened.value
    tab.on("pageerror", lambda e: errs.append(str(e)))
    await tab.locator(T("view-as-banner")).first.wait_for(state="visible", timeout=120000)
    await tab.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    await tab.wait_for_timeout(2500)
    txt = await tab.locator(T("view-as-banner")).first.inner_text()
    ok("ONE click: the staff app opens in a new tab as the person — no sign-in asked", "Viewing as QA-STAFF (TEST)" in txt and "#9013" in txt and "View only" in txt and "/login" not in tab.url and "code=" not in tab.url, (txt, tab.url))
    st = await tab.evaluate("() => ({user: localStorage.getItem('user'), tok: localStorage.getItem('nishka_session_token'), va: !!JSON.parse(localStorage.getItem('view_as') || '{}').token})")
    ok("…that tab holds no sign-in of the admin, only the view", st == {"user": None, "tok": None, "va": True}, st)
    r = await tab.evaluate("() => fetch('/api/user-rbac/9013').then(x => x.json()).then(d => d.employee_id + ':' + d.role)")
    ok("…calls answer as 9013", r == "9013:employee", r)
    before = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1})
    r = await tab.evaluate("() => fetch('/api/users/9013/display-name', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({display_name: 'QA619 UI MUST NOT SAVE'})}).then(x => x.json().then(d => x.status + ':' + d.code))")
    ok("…a change is refused (view only) and nothing is saved", r == "403:view_only" and db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1}) == before, r)
    r = await tab.evaluate("""() => new Promise(done => { const v = JSON.parse(localStorage.getItem('view_as')), x = new XMLHttpRequest();   // a plain call: the app adds the view to every fetch
        x.open('GET', '/api/training-admin/access'); x.setRequestHeader('Authorization', 'Bearer ' + v.token); x.onload = () => done(x.status + ':' + JSON.parse(x.responseText).code); x.send(); })""")
    ok("…its token alone opens nothing as the admin", r == "403:view_as_ended", r)
    await tab.screenshot(path=SS + "one_click_app.jpg", quality=40, type="jpeg")
    await tab.reload(wait_until="domcontentloaded")
    await tab.locator(T("view-as-banner")).first.wait_for(state="visible", timeout=120000)
    ok("a reload keeps the view", "QA-STAFF (TEST)" in await tab.locator(T("view-as-banner")).first.inner_text())
    msg = await pg.inner_text(T("va-msg"))
    ok("the portal says the app opened as this person; the reason box is empty again", "opened in a new tab as this person" in msg and await pg.input_value(T("va-reason-own")) == "", msg)
    await pg.select_option(T("va-history-days"), "7")
    await pg.wait_for_function("() => { const r = document.querySelector(\"[data-testid='va-history-row-0']\"); return r && /Open now/.test(r.innerText) && /one click/.test(r.innerText); }", timeout=60000)
    row = await pg.inner_text(T("va-history-row-0"))
    ok("'Who viewed as whom' shows it: why, staff app, one click, open now", "QA619 own words: store asked for help" in row and "Staff app" in row and "one click from the portal" in row and "Open now" in row, row)
    async with tab.expect_event("close", timeout=60000):
        await tab.locator(T("view-as-exit-btn")).first.click()
    ok("Exit view closes the tab the portal opened", tab.is_closed())
    ev = db.security_events.find_one({"type": "view_as", "employee_id": "9001", "one_click": True}, {"_id": 0}, sort=[("at", -1)])
    ok("…and the view is ended in the Security Log, with the reason", ev and ev.get("ended_at") and ev.get("reason") == "QA619 own words: store asked for help" and ev.get("target_id") == "9013" and (ev.get("requests") or 0) >= 1, ev)
    old = await ctx.new_page()
    await old.goto(f"{BASE}/view-as?code={codes[0] if codes else 'x'}", wait_until="domcontentloaded")
    await old.locator(T("view-as-link-dead")).first.wait_for(state="visible", timeout=120000)
    ok("the same link a second time opens nothing: 'expired or already used'", bool(codes) and "already used" in await old.locator(T("view-as-link-dead")).first.inner_text() and await old.locator(T("view-as-banner")).count() == 0)
    await old.screenshot(path=SS + "link_dead.jpg", quality=40, type="jpeg")
    await old.close()

    # the portal view carries the reason too; the Security Log tab shows it
    await pg.click(T("va-reason-4"))
    await pg.click(T("va-open-portal-9013"))
    await pg.wait_for_selector(T("view-as-banner"), timeout=120000)
    await pg.wait_for_function(u.SHOWN, timeout=120000)
    await pg.click(T("view-as-exit"))
    await pg.wait_for_selector(T("va-history-table"), timeout=120000)
    row = await pg.inner_text(T("va-history-row-0"))
    ok("a portal view keeps its ready reason", "Training or demonstration" in row and "Admin portal" in row and "Ended" in row, row)
    await pg.screenshot(path=SS + "history.jpg", quality=40, type="jpeg")
    await pg.evaluate("_secTab = 'viewas'")
    await u.go(pg, "security-log", T("sec-viewas-table"))
    ok("Security Log → View As Staff has the 'Why' column", "WHY" in (await pg.inner_text(T("sec-viewas-table"))).upper() and "Training or demonstration" in await pg.inner_text(T("sec-viewas-why-0"))
       and "one click from the portal" in await pg.inner_text(T("sec-viewas-table")))

    # Download Log → Excel of the log
    await u.go(pg, "download-log", T("dlg-export-box"))
    month = (datetime.now(timezone.utc)).strftime("%Y-%m")
    opts = await pg.evaluate("() => [document.getElementById('dlg-export-from').options.length, document.getElementById('dlg-export-from').value, document.getElementById('dlg-export-to').value]")
    ok("Download Log has 'Excel file of the log' with From / To months (24 to choose, this month first)", opts[0] == 24 and opts[1] == opts[2] and opts[1][:4] in (month[:4], str(int(month[:4]) + 1)), opts)
    n = db.download_log.count_documents({"kind": "download_log", "employee_id": "9001"})
    await pg.click(T("dlg-export-btn"))
    for _ in range(40):
        if db.download_log.count_documents({"kind": "download_log", "employee_id": "9001"}) > n:
            break
        await pg.wait_for_timeout(500)
    ok("'Download Excel' takes the file out — and that is written in the log", db.download_log.count_documents({"kind": "download_log", "employee_id": "9001"}) == n + 1 and "downloading" in await pg.inner_text(T("dlg-export-msg")))
    await pg.wait_for_function("() => /Download Log \\(Excel\\)/.test(document.querySelector(\"[data-testid='dlg-body']\").innerText)", timeout=60000)
    ok("…the page lists it as a file of its own", int((await pg.inner_text(T("dlg-count-download_log"))).strip()) >= 1)
    await pg.screenshot(path=SS + "download_log.jpg", quality=40, type="jpeg")

    # Branch Management — a head who has left (the answer is made up in the browser; no record is touched)
    await u.go(pg, "branches-admin", T("br-row-HAMDAN"))
    real = (await pg.evaluate("() => fetch(API + '/branches/head-check').then(x => x.json())"))["total"]
    ok("Branch Management: no warning when every store head is still on the staff list", (await pg.locator(T("br-head-left-banner")).count() == 0) == (real == 0), real)
    await pg.route("**/api/branches/head-check", lambda route: route.fulfill(json={"total": 2, "issues": [
        {"branch_id": "HAMDAN", "branch": "HAMDAN", "slot": "Director", "employee_id": "QA-LEFT", "name": "QA EX-DIRECTOR", "why": "left"},
        {"branch_id": "KARAMA", "branch": "KARAMA", "slot": "Manager", "employee_id": "QA-GONE", "name": "", "why": "missing"}]}))
    await pg.evaluate("_brRefresh()")
    await pg.wait_for_selector(T("br-head-left-banner"), timeout=60000)
    banner = await pg.inner_text(T("br-head-left-banner"))
    ok("…a head who has left: red warning on top naming the store, the post and the person", "2 store heads named here have left" in banner and "HAMDAN · Director: QA EX-DIRECTOR (QA-LEFT)" in banner and "KARAMA · Manager" in banner, banner)
    ok("…and on the store itself: 'has left — choose a new Director'", "QA EX-DIRECTOR" in await pg.inner_text(T("br-head-left-HAMDAN-director")) and "has left — choose a new Director" in await pg.inner_text(T("br-head-left-HAMDAN-director"))
       and "is not on the staff list — choose a new Manager" in await pg.inner_text(T("br-head-left-KARAMA-manager")) and await pg.is_visible(T("br-edit-HAMDAN")))
    await pg.screenshot(path=SS + "head_left.jpg", quality=40, type="jpeg")
    await pg.unroute("**/api/branches/head-check")
    await ctx.close()


async def app_part(b, errs):
    ctx, pg = await u.app(b, "9001", errs)
    await pg.goto(BASE + "/view-as", wait_until="domcontentloaded")
    await pg.locator(T("view-as-search")).first.wait_for(state="visible", timeout=120000)
    ok("app · the screen asks why first: ready reasons + your own", await pg.locator(T("view-as-reason-0")).count() >= 1 and await pg.locator(T("view-as-reason-own")).count() >= 1)
    await pg.locator(T("view-as-search")).first.fill("9013")
    await pg.locator(T("view-as-start-9013")).first.wait_for(state="visible", timeout=60000)
    await pg.locator(T("view-as-start-9013")).first.click()
    await pg.locator(T("view-as-error")).first.wait_for(state="visible", timeout=30000)
    ok("app · 'View as' without a reason opens nothing", "why you are viewing" in await pg.locator(T("view-as-error")).first.inner_text() and await pg.locator(T("view-as-banner")).count() == 0)
    await pg.locator(T("view-as-reason-own")).first.fill("QA619 app: typed reason")
    await pg.screenshot(path=SS + "app_reason.jpg", quality=40, type="jpeg")
    await pg.locator(T("view-as-start-9013")).first.click()
    await pg.locator(T("view-as-banner")).first.wait_for(state="visible", timeout=120000)
    ev = db.security_events.find_one({"type": "view_as", "employee_id": "9001", "surface": "app"}, {"_id": 0}, sort=[("at", -1)])
    ok("app · with a typed reason the view opens and the reason is kept", ev and ev.get("reason") == "QA619 app: typed reason" and not ev.get("one_click"), ev)
    await pg.locator(T("view-as-exit-btn")).first.click()
    await pg.wait_for_function(GONE, timeout=60000)
    await pg.wait_for_timeout(1500)
    ok("app · Exit view → the admin's own app again (still signed in)", await pg.evaluate("() => JSON.parse(localStorage.getItem('user')).employee_id") == "9001" and "/login" not in pg.url, pg.url)

    # one click while the admin is signed in to the staff app in this browser too: his own sign-in is left alone
    A = u.t617.login("9001")
    code = u.t617.js(u.t617.post("/view-as/handoff", A, {"employee_id": "9012", "reason": "QA619 one click beside own sign-in"}))["code"]
    await pg.goto(f"{BASE}/view-as?code={code}", wait_until="domcontentloaded")
    await pg.locator(T("view-as-banner")).first.wait_for(state="visible", timeout=120000)
    txt = await pg.locator(T("view-as-banner")).first.inner_text()
    kept = await pg.evaluate("() => JSON.parse(localStorage.getItem('user')).employee_id + ':' + !!localStorage.getItem('nishka_session_token')")
    ok("one click where the admin is signed in too: the view opens, his own sign-in stays", "QA-DIRECTOR (TEST)" in txt and kept == "9001:true", (txt, kept))
    await pg.locator(T("view-as-exit-btn")).first.click()
    await pg.wait_for_function(GONE, timeout=60000)
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    ok("…Exit view (the tab cannot close itself here) → his own app, still signed in", "/login" not in pg.url and await pg.evaluate("() => JSON.parse(localStorage.getItem('user')).employee_id") == "9001"
       and await pg.evaluate("() => localStorage.getItem('view_as')") is None, pg.url)
    r = await pg.evaluate("() => fetch('/api/users/9001').then(x => x.status)")
    ok("…and his own calls work again", r == 200, r)
    await ctx.close()

    # nobody signed in, the tab not opened by the portal: Exit view lands on the sign-in screen
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    code = u.t617.js(u.t617.post("/view-as/handoff", A, {"employee_id": "9013", "reason": "QA619 one click, signed out"}))["code"]
    await pg.goto(f"{BASE}/view-as?code={code}", wait_until="domcontentloaded")
    await pg.locator(T("view-as-banner")).first.wait_for(state="visible", timeout=120000)
    await pg.locator(T("view-as-exit-btn")).first.click()
    await pg.wait_for_function("() => location.pathname.indexOf('/login') === 0", timeout=60000)
    ok("signed out · Exit view shows the sign-in screen (no half-open home page)", await pg.locator("input").count() >= 2 and await pg.evaluate("() => localStorage.getItem('view_as')") is None)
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
            db.security_events.update_many({"type": "view_as", "employee_id": "9001", "ended_at": None}, {"$set": {"ended_at": datetime.now(timezone.utc).isoformat()}})   # a QA view left open by a broken run
    ok("clean: no real person was ever viewed", db.security_events.count_documents({"type": "view_as", "target_id": {"$not": {"$regex": "^90"}}}) == 0)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
