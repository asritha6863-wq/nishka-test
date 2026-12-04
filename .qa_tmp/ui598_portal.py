"""pt.598 — admin portal: locked manual + tutorials quiz/joiner cards. Never presses tu-lang-* or tu-joiner-send."""
import asyncio
import json
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R = []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def open_portal(b, eid):
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": eid, "password": QA_PWD}, timeout=90).json()
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
    pg = await ctx.new_page()
    pg.errs, pg.dialogs, pg.trans, pg.sends = [], [], [], []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.on("dialog", lambda d: (pg.dialogs.append(d.message), print("DIALOG:", d.message[:200]), asyncio.ensure_future(d.dismiss())))
    pg.on("request", lambda r: pg.trans.append(r.url) if "/tutorials/admin/translate" in r.url else (pg.sends.append((r.url, r.post_data)) if ("joiner" in r.url and r.method == "POST") else None))
    await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
    await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
    await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_timeout(8000)
    return ctx, pg, lr["access_token"]


async def admin(b):
    ctx, pg, tok = await open_portal(b, "9001")
    await pg.wait_for_selector('[data-testid="nav-manual"]', timeout=90000)
    ok("nav-manual shown", "Manual / Help" in await pg.locator('[data-testid="nav-manual"]').inner_text())
    await pg.locator('[data-testid="nav-manual"]').click(); await pg.wait_for_timeout(10000)
    body = await pg.evaluate("() => (document.querySelector('#main-content, .main-content, main') || document.body).innerText")
    ok("manual renders (no Module unavailable, has content)", "Module unavailable" not in body and len(body) > 2000 and not await pg.locator('[data-testid="manual-locked"]').count(), f"len={len(body)} {body[:150]!r}")
    await pg.screenshot(path=f"{SS}/t598_portal_manual.jpeg", quality=40)
    r1 = requests.get(f"{BASE_URL}/api/portal-assets/manual.js", timeout=60)
    r2 = requests.get(f"{BASE_URL}/api/portal-manual.js", headers={"Authorization": f"Bearer {tok}"}, timeout=60)
    r3 = requests.get(f"{BASE_URL}/api/portal-manual.js", timeout=60)
    ok("public manual.js 404", r1.status_code == 404, str(r1.status_code))
    ok("portal-manual.js with admin token = JS", r2.status_code == 200 and "renderManual" in r2.text, f"{r2.status_code} {r2.headers.get('content-type')} {len(r2.text)}")
    ok("portal-manual.js no token rejected", r3.status_code in (401, 403), str(r3.status_code))
    # tutorials
    await pg.locator('[data-testid="nav-tutorials"]').click()
    await pg.wait_for_selector('[data-testid="tu-table"]', timeout=90000); await pg.wait_for_timeout(3000)
    rows = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tu-row-\"]')).map(e=>e.getAttribute('data-testid').slice(7))")
    ok("8 guides", len(rows) == 8, str(rows))
    hdr = await pg.locator('[data-testid="tu-table"]').inner_text()
    ok("column Quiz all right / taken", "Quiz all right / taken" in hdr.replace("\n", " ") or "Quiz all right" in hdr, hdr[:300].replace("\n", " | "))
    print("travel quiz link:", await pg.locator('[data-testid="tu-quiz-travel"]').inner_text())
    await pg.screenshot(path=f"{SS}/t598_portal_table.jpeg", quality=40)
    await pg.locator('[data-testid="tu-quiz-travel"]').click()
    await pg.wait_for_selector('[data-testid="tu-quiz-card"]', timeout=30000); await pg.wait_for_timeout(1500)
    card = await pg.locator('[data-testid="tu-quiz-card"]').inner_text()
    qn = await pg.locator('[data-testid^="tu-quiz-q-"]').count()
    ok("quiz card 3 questions", qn == 3, str(qn))
    print("QUIZ CARD:", card.replace("\n", " | ")[:900])
    ppl = await pg.locator('[data-testid="tu-quiz-people"]').inner_text() if await pg.locator('[data-testid="tu-quiz-people"]').count() else ""
    ok("people list 9013 2/3 + missed", "9013" in ppl and "2/3" in ppl.replace(" ", "") and "missed" in ppl.lower(), ppl.replace("\n", " | "))
    await pg.locator('[data-testid="tu-quiz-card"]').scroll_into_view_if_needed()
    await pg.screenshot(path=f"{SS}/t598_portal_quiz.jpeg", quality=40)
    # joiner card
    await pg.wait_for_selector('[data-testid="tu-joiner-enabled"]', timeout=30000)
    on0 = await pg.locator('[data-testid="tu-joiner-enabled"]').is_checked()
    h0 = await pg.locator('[data-testid="tu-joiner-hour"]').input_value()
    print("joiner initial", on0, h0)
    await pg.locator('[data-testid="tu-joiner-card"]').scroll_into_view_if_needed()
    await pg.screenshot(path=f"{SS}/t598_portal_joiner.jpeg", quality=40)
    # toggle off + hour 11 save
    await pg.locator('[data-testid="tu-joiner-enabled"]').set_checked(not on0)
    opts = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid=\"tu-joiner-hour\"] option')).map(o=>o.value)")
    alt = next((o for o in opts if o != h0), h0)
    await pg.locator('[data-testid="tu-joiner-hour"]').select_option(alt)
    await pg.locator('[data-testid="tu-joiner-save"]').click(); await pg.wait_for_timeout(5000)
    msg = await pg.locator('[data-testid="tu-msg"]').inner_text() if await pg.locator('[data-testid="tu-msg"]').count() else ""
    print("save msg:", msg)
    st = requests.get(f"{BASE_URL}/api/tutorials/admin/joiners", headers={"Authorization": f"Bearer {tok}"}, timeout=60).json()
    sset = st.get("settings") or st
    print("after toggle settings:", {k: sset.get(k) for k in ("enabled", "hour")})
    ok("toggle saved", sset.get("enabled") == (not on0) and str(sset.get("hour")) == str(alt), str({k: sset.get(k) for k in ("enabled", "hour")}))
    await pg.wait_for_selector('[data-testid="tu-joiner-enabled"]', timeout=30000)
    await pg.locator('[data-testid="tu-joiner-enabled"]').set_checked(True)
    ten = next((o for o in opts if o in ("10", "10:00")), "10")
    await pg.locator('[data-testid="tu-joiner-hour"]').select_option(ten)
    await pg.locator('[data-testid="tu-joiner-save"]').click(); await pg.wait_for_timeout(5000)
    st = requests.get(f"{BASE_URL}/api/tutorials/admin/joiners", headers={"Authorization": f"Bearer {tok}"}, timeout=60).json()
    sset = st.get("settings") or st
    ok("restored ON / 10", sset.get("enabled") is True and str(sset.get("hour")) in ("10", "10:00"), str({k: sset.get(k) for k in ("enabled", "hour")}))
    await pg.wait_for_selector('[data-testid="tu-joiner-id"]', timeout=30000)
    await pg.locator('[data-testid="tu-joiner-id"]').fill("9013")
    await pg.locator('[data-testid="tu-joiner-check"]').click(); await pg.wait_for_timeout(6000)
    out = await pg.locator('[data-testid="tu-joiner-out"]').inner_text()
    ok("which guides lists titles", any(t in out for t in ["travel", "Travel", "SOP", "ticket", "Helpdesk"]), out)
    await pg.screenshot(path=f"{SS}/t598_portal_joiner_check.jpeg", quality=40)
    ok("no translate POST", not pg.trans, str(pg.trans))
    print("joiner POSTs:", pg.sends)
    ok("send POSTs all dry_run true", pg.sends and all('"dry_run":true' in (d or "").replace(" ", "") for _, d in pg.sends), str(pg.sends))
    print("page errors:", pg.errs[:5])
    await ctx.close()


async def nonadmin(b, eid):
    ctx, pg, tok = await open_portal(b, eid)
    await pg.screenshot(path=f"{SS}/t598_portal_{eid}.jpeg", quality=40)
    navs = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"nav-\"]')).map(e=>e.getAttribute('data-testid'))")
    print(eid, "navs:", navs[:40])
    ok(f"{eid} nav-manual hidden", "nav-manual" not in navs)
    if navs:
        await pg.evaluate("() => navigate('manual')"); await pg.wait_for_timeout(5000)
        ok(f"{eid} navigate('manual') -> manual-locked", await pg.locator('[data-testid="manual-locked"]').count() == 1)
        await pg.screenshot(path=f"{SS}/t598_portal_locked_{eid}.jpeg", quality=40)
    else:
        print(eid, "cannot open portal (no nav)")
    r = requests.get(f"{BASE_URL}/api/portal-manual.js", headers={"Authorization": f"Bearer {tok}"}, timeout=60)
    ok(f"{eid} portal-manual.js forbidden", r.status_code in (401, 403), str(r.status_code))
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        await admin(b)
        for e in ("9013", "9011"):
            await nonadmin(b, e)
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")

asyncio.run(main())
