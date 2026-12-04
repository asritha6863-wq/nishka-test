"""pt.599 — procurement web Suppliers page: 'Suppliers missing contacts' card. Edits ONLY QA599-UI-* rows (needs seed599.py, then --remove)."""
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


async def toast(fr, pg, kind="success", secs=10):
    for _ in range(secs * 4):
        loc = fr.locator(f'[data-testid="toast-{kind}"]')
        if await loc.count():
            return (await loc.last.inner_text()).strip()
        await pg.wait_for_timeout(250)
    return ""


async def main():
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": QA_PWD}, timeout=90).json()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        pg = await ctx.new_page()
        errs, puts = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        async def guard(route):
            r = route.request
            if r.method == "PUT" and "/supplier-contacts/" in r.url:
                puts.append(r.url)
                if "QA599-UI-" not in r.url:
                    print("BLOCKED", r.url); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/procurement/**", guard)
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        await pg.goto(f"{BASE_URL}/api/portal?page=procurement&route=/suppliers", wait_until="domcontentloaded")
        await pg.wait_for_selector("[data-testid='procurement-frame']", timeout=120000)
        fr = None
        for _ in range(120):
            fr = next((f for f in pg.frames if "/api/procurement-portal" in f.url), None)
            if fr and "/suppliers" in fr.url:
                break
            await pg.wait_for_timeout(500)
        print("frame url:", fr.url if fr else None)
        await fr.wait_for_selector('[data-testid="sup-contacts-check"]', timeout=90000)
        ok("card visible", True)
        cnt0 = int((await fr.locator('[data-testid="sup-contacts-count"]').inner_text()).strip())
        summ = await fr.locator('[data-testid="sup-contacts-summary"]').inner_text()
        print("count", cnt0, "| summary:", summ)
        ok("summary wording", f"{cnt0} of " in summ and "active suppliers have no e-mail, mobile or WhatsApp" in summ and "a PO cannot be issued" in summ and "with open POs" in summ, summ)
        ok("collapsed by default", await fr.locator('[data-testid="sup-contacts-filter-all"]').count() == 0 and await fr.locator('[data-testid="sup-contacts-open"]').count() == 1)
        await pg.screenshot(path=f"{SS}/t599_card_collapsed.jpeg", quality=40)
        await fr.locator('[data-testid="sup-contacts-open"]').click()
        await fr.wait_for_selector('[data-testid="sup-contacts-filter-all"]', timeout=10000)
        ok("Fill them opens; button hidden", await fr.locator('[data-testid="sup-contacts-open"]').count() == 0)
        chips = {}
        for k in ["all", "e-mail", "mobile", "whatsapp", "open"]:
            chips[k] = (await fr.locator(f'[data-testid="sup-contacts-filter-{k}"]').inner_text()).strip()
        print("chips", chips)
        ok("all chip count = header count", chips["all"].endswith(f"· {cnt0}"), chips["all"])
        rows_all = await fr.locator('[data-testid^="sup-contacts-row-"]').count()
        ok("rows = count (all)", rows_all == cnt0, f"{rows_all} vs {cnt0}")
        # chip filtering
        for k in ["e-mail", "mobile", "whatsapp", "open"]:
            await fr.locator(f'[data-testid="sup-contacts-filter-{k}"]').click(); await pg.wait_for_timeout(300)
            n = await fr.locator('[data-testid^="sup-contacts-row-"]').count()
            expect = int(chips[k].split("·")[-1].strip())
            has1 = await fr.locator('[data-testid="sup-contacts-row-QA599-UI-1"]').count()
            has2 = await fr.locator('[data-testid="sup-contacts-row-QA599-UI-2"]').count()
            ok(f"filter {k} rows = chip count", n == expect or (n == 0 and await fr.locator('[data-testid="sup-contacts-empty"]').count() == 1 and expect == 0), f"{n} vs {expect}")
            exp1 = True
            exp2 = k == "whatsapp"
            ok(f"filter {k} QA rows", bool(has1) == exp1 and bool(has2) == exp2, f"ui1={has1} ui2={has2}")
        await fr.locator('[data-testid="sup-contacts-filter-all"]').click(); await pg.wait_for_timeout(300)
        await fr.locator('[data-testid="sup-contacts-search"]').fill("QA599"); await pg.wait_for_timeout(400)
        n = await fr.locator('[data-testid^="sup-contacts-row-"]').count()
        ok("search QA599 → 2 rows", n == 2, str(n))
        badge = await fr.locator('[data-testid="sup-contacts-open-QA599-UI-1"]').inner_text() if await fr.locator('[data-testid="sup-contacts-open-QA599-UI-1"]').count() else ""
        ok("UI-1 '1 open PO' badge", badge.strip() == "1 open PO", badge)
        ok("UI-2 has no open badge", await fr.locator('[data-testid="sup-contacts-open-QA599-UI-2"]').count() == 0)
        # amber highlight
        cls = {k: await fr.locator(f'[data-testid="sup-contacts-{k}-QA599-UI-2"]').get_attribute("class") for k in ("email", "phone", "whatsapp")}
        ok("UI-2 only WhatsApp amber", "amber" in cls["whatsapp"] and "amber" not in cls["email"] and "amber" not in cls["phone"], str(cls))
        cls1 = [await fr.locator(f'[data-testid="sup-contacts-{k}-QA599-UI-1"]').get_attribute("class") for k in ("email", "phone", "whatsapp")]
        ok("UI-1 all amber", all("amber" in c for c in cls1))
        ok("save disabled initially (UI-1, UI-2)", await fr.locator('[data-testid="sup-contacts-save-QA599-UI-1"]').is_disabled() and await fr.locator('[data-testid="sup-contacts-save-QA599-UI-2"]').is_disabled())
        await pg.screenshot(path=f"{SS}/t599_card_open.jpeg", quality=40)
        # UI-2 same as mobile
        await fr.locator('[data-testid="sup-contacts-same-QA599-UI-2"]').click(); await pg.wait_for_timeout(300)
        wa = await fr.locator('[data-testid="sup-contacts-whatsapp-QA599-UI-2"]').input_value()
        ok("same as mobile fills WA", wa == "0501234567", wa)
        ok("save enabled after change", await fr.locator('[data-testid="sup-contacts-save-QA599-UI-2"]').is_enabled())
        await fr.locator('[data-testid="sup-contacts-search"]').fill(""); await pg.wait_for_timeout(300)
        await fr.locator('[data-testid="sup-contacts-save-QA599-UI-2"]').click()
        t = await toast(fr, pg)
        ok("UI-2 toast complete", "AAA QA599 Supplier Two" in t and "is complete" in t, t)
        await pg.wait_for_timeout(800)
        ok("UI-2 row gone", await fr.locator('[data-testid="sup-contacts-row-QA599-UI-2"]').count() == 0)
        c1 = int((await fr.locator('[data-testid="sup-contacts-count"]').inner_text()).strip())
        ok("count dropped by 1", c1 == cnt0 - 1, f"{cnt0}->{c1}")
        await pg.wait_for_timeout(5500)
        # UI-1 email only
        await fr.locator('[data-testid="sup-contacts-email-QA599-UI-1"]').fill("one@qa599.test")
        await fr.locator('[data-testid="sup-contacts-save-QA599-UI-1"]').click()
        t = await toast(fr, pg)
        ok("UI-1 toast still missing mobile, WhatsApp", "still missing" in t and "mobile" in t and "WhatsApp" in t, t)
        await pg.wait_for_timeout(800)
        ok("UI-1 row stays", await fr.locator('[data-testid="sup-contacts-row-QA599-UI-1"]').count() == 1)
        cls1 = {k: await fr.locator(f'[data-testid="sup-contacts-{k}-QA599-UI-1"]').get_attribute("class") for k in ("email", "phone", "whatsapp")}
        ok("UI-1 e-mail no longer amber", "amber" not in cls1["email"] and "amber" in cls1["phone"], str(cls1))
        ok("UI-1 save disabled after save", await fr.locator('[data-testid="sup-contacts-save-QA599-UI-1"]').is_disabled())
        c2 = int((await fr.locator('[data-testid="sup-contacts-count"]').inner_text()).strip())
        ok("count unchanged", c2 == c1, f"{c1}->{c2}")
        # bad mobile
        await fr.locator('[data-testid="sup-contacts-phone-QA599-UI-1"]').fill("12")
        await fr.locator('[data-testid="sup-contacts-save-QA599-UI-1"]').click()
        await fr.wait_for_selector('[data-testid="sup-contacts-error-QA599-UI-1"]', timeout=15000)
        et = await fr.locator('[data-testid="sup-contacts-error-QA599-UI-1"]').inner_text()
        ok("error with country code hint", "country" in et.lower() or "+971" in et, et)
        await pg.screenshot(path=f"{SS}/t599_ui1_error.jpeg", quality=40)
        ok("row still there after error", await fr.locator('[data-testid="sup-contacts-row-QA599-UI-1"]').count() == 1)
        await pg.wait_for_timeout(5500)
        await fr.locator('[data-testid="sup-contacts-phone-QA599-UI-1"]').fill("050 123 4567")
        ok("error cleared on typing", await fr.locator('[data-testid="sup-contacts-error-QA599-UI-1"]').count() == 0)
        await fr.locator('[data-testid="sup-contacts-whatsapp-QA599-UI-1"]').fill("+971 55 765 4321")
        await fr.locator('[data-testid="sup-contacts-save-QA599-UI-1"]').click()
        t = await toast(fr, pg)
        ok("UI-1 toast complete (+open PO updated)", "AAA QA599 Supplier One" in t and "is complete" in t, t)
        await pg.wait_for_timeout(1000)
        ok("UI-1 row gone", await fr.locator('[data-testid="sup-contacts-row-QA599-UI-1"]').count() == 0)
        c3 = int((await fr.locator('[data-testid="sup-contacts-count"]').inner_text()).strip()) if await fr.locator('[data-testid="sup-contacts-count"]').count() else 0
        ok("count dropped again", c3 == cnt0 - 2, f"{cnt0}->{c3}")
        # suppliers table contact column
        body = await fr.locator("body").inner_text()
        for nm in ["AAA QA599 Supplier One", "AAA QA599 Supplier Two"]:
            pass
        rows = await fr.evaluate("""() => Array.from(document.querySelectorAll('tr')).filter(t => /AAA QA599 Supplier/.test(t.innerText) && !(t.getAttribute('data-testid')||'').startsWith('sup-contacts-row')).map(t => t.innerText.replace(/\\s+/g,' '))""")
        print("table rows:", rows)
        r1 = next((r for r in rows if "Supplier One" in r), "")
        r2 = next((r for r in rows if "Supplier Two" in r), "")
        ok("table UI-1 shows email+phone", "one@qa599.test" in r1 and ("4567" in r1), r1)
        ok("table UI-2 shows email/phone", "two@qa599.test" in r2 or "4567" in r2, r2)
        await pg.screenshot(path=f"{SS}/t599_after.jpeg", quality=40)
        ok("no blocked PUTs on real suppliers", all("QA599-UI-" in u for u in puts), str(puts))
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")


asyncio.run(main())
