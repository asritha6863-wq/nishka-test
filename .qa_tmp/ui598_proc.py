"""pt.598 — procurement web: issue modal contact gate, bounced e-mail banner + fix, supplier WhatsApp field. Never clicks po-issue-confirm."""
import asyncio
import datetime as dt
import json
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R = []
P = f"{BASE_URL}/api/procurement-portal"


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": QA_PWD}, timeout=90).json()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        pg = await ctx.new_page()
        errs, issue_calls = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: issue_calls.append(f"{r.method} {r.url}") if r.method in ("POST", "PUT") and "/purchase-orders/" in r.url else None)
        async def guard(route):
            r = route.request
            if r.method == "POST" and "QA598-UI-D" in r.url:
                print("BLOCKED", r.url); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/procurement/**", guard)
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        async def go(route):
            await pg.goto(f"{BASE_URL}/api/portal?page=procurement&route={route}", wait_until="domcontentloaded")
            await pg.wait_for_selector("[data-testid='procurement-frame']", timeout=120000)
            for _ in range(120):
                f = next((f for f in pg.frames if "/api/procurement-portal" in f.url), None)
                if f and route in f.url:
                    return f
                await pg.wait_for_timeout(500)
            return f
        # ---- draft PO without contacts
        fr = await go("/purchase-orders/QA598-UI-D")
        await fr.wait_for_selector('[data-testid="po-issue-btn"]', timeout=90000)
        await fr.locator('[data-testid="po-issue-btn"]').click()
        await fr.wait_for_selector('[data-testid="po-issue-modal"]', timeout=20000); await pg.wait_for_timeout(1000)
        warn = await fr.locator('[data-testid="po-issue-contacts-missing"]').inner_text() if await fr.locator('[data-testid="po-issue-contacts-missing"]').count() else ""
        ok("missing-contacts warning", "e-mail" in warn and "mobile" in warn and "WhatsApp" in warn, warn)
        ok("3 contact fields", all([await fr.locator(f'[data-testid="po-issue-contacts-{k}"]').count() == 1 for k in ("email", "phone", "whatsapp")]))
        conf = fr.locator('[data-testid="po-issue-confirm"]')
        ok("confirm disabled initially", await conf.is_disabled())
        await pg.screenshot(path=f"{SS}/t598_issue_modal_empty.jpeg", quality=40)
        await fr.locator('[data-testid="po-issue-contacts-email"]').fill("sales@qa598.test")
        ok("still disabled with only e-mail", await conf.is_disabled())
        await fr.locator('[data-testid="po-issue-contacts-phone"]').fill("050 123 4567")
        ok("still disabled without WhatsApp", await conf.is_disabled())
        same = fr.locator('[data-testid="po-issue-contacts-same"]')
        ok("same-as-mobile link shown", await same.count() == 1)
        await same.click(); await pg.wait_for_timeout(500)
        wa = await fr.locator('[data-testid="po-issue-contacts-whatsapp"]').input_value()
        ok("WhatsApp filled from mobile", wa == "050 123 4567", wa)
        ok("confirm enabled", await conf.is_enabled())
        # due-date note wording
        due = fr.locator('[data-testid="po-issue-due-input"]')
        note = fr.locator('[data-testid="po-issue-due-note"]')
        print("initial due input:", await due.input_value(), "| note:", await note.inner_text())
        today = (dt.datetime.utcnow() + dt.timedelta(hours=4)).date()
        for label, d, expect in [("+10", 10, "1 week before"), ("+5", 5, "3 working days before"), ("+2", 2, "on the due date"), ("today", 0, "reminded today"), ("past", -3, "reminded today")]:
            if await fr.locator('[data-testid="po-issue-due-skip"]').is_checked():
                await fr.locator('[data-testid="po-issue-due-skip"]').uncheck()
            v = (today + dt.timedelta(days=d)).strftime("%d/%m/%Y")
            await due.fill(""); await due.type(v, delay=20); await pg.wait_for_timeout(500)
            t = await note.inner_text()
            ok(f"due note {label}", expect in t, f"{v}: {t}")
            if label == "+2":
                ok("+2 says only 'on the due date'", "3 working days" not in t and "1 week" not in t, t)
        await pg.screenshot(path=f"{SS}/t598_issue_modal_ready.jpeg", quality=40)
        # close without issuing
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(800)
        if await fr.locator('[data-testid="po-issue-modal"]').count():
            await fr.get_by_role("button", name="Back", exact=True).first.click()
        ok("no issue/contacts call made from draft", not any("QA598-UI-D" in c for c in issue_calls), str(issue_calls))
        st = requests.get(f"{BASE_URL}/api/procurement/purchase-orders/QA598-UI-D", headers={"Authorization": f"Bearer {lr['access_token']}"}, timeout=60).json()
        ok("draft still draft", (st.get("po") or st).get("status") == "draft", str((st.get("po") or st).get("status")))
        # ---- bounced PO
        fr = await go("/purchase-orders/QA598-UI-B")
        await fr.wait_for_selector('[data-testid="po-email-problem"]', timeout=90000)
        ban = await fr.locator('[data-testid="po-email-problem"]').inner_text()
        ok("bounce banner text", "wrong.addr@qa598.test" in ban and "bounced back" in ban and "Fix the supplier" in ban, ban)
        await pg.screenshot(path=f"{SS}/t598_bounce_banner.jpeg", quality=40)
        await fr.locator('[data-testid="po-email-problem-fix"]').click()
        await fr.wait_for_selector('[data-testid="po-fix-contacts-modal"]', timeout=20000)
        cur = {k: await fr.locator(f'[data-testid="po-fix-contacts-{k}"]').input_value() for k in ("email", "phone", "whatsapp")}
        print("fix modal seed:", cur)
        await fr.locator('[data-testid="po-fix-contacts-email"]').fill("sales@qa598.test")
        if not cur["phone"]:
            await fr.locator('[data-testid="po-fix-contacts-phone"]').fill("+971 55 765 4321")
        await fr.locator('[data-testid="po-fix-contacts-whatsapp"]').fill("+971 55 765 4321")
        save = fr.locator('[data-testid="po-fix-contacts-save"]')
        print("save label:", await save.inner_text())
        ok("save enabled", await save.is_enabled())
        await save.click()
        toast = ""
        for _ in range(40):
            if await fr.locator('[data-testid^="toast-"]').count() > 1 or (await fr.locator('[data-testid="toast-stack"]').inner_text()).strip():
                toast = await fr.locator('[data-testid="toast-stack"]').inner_text()
                if toast.strip():
                    break
            await pg.wait_for_timeout(300)
        print("toast kinds:", await fr.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"toast-\"]')).map(e=>e.getAttribute('data-testid'))"))
        ok("success toast", "e-mailed again" in toast or "saved" in toast.lower(), toast)
        await pg.screenshot(path=f"{SS}/t598_after_fix.jpeg", quality=40)
        fr = await go("/purchase-orders/QA598-UI-B"); await fr.wait_for_selector('[data-testid="po-supplier-email"]', timeout=90000); await pg.wait_for_timeout(3000)
        ok("banner gone after reload", await fr.locator('[data-testid="po-email-problem"]').count() == 0)
        page_txt = await fr.evaluate("() => document.body.innerText")
        ok("history 'Supplier contacts updated'", "Supplier contacts updated" in page_txt)
        se = await fr.locator('[data-testid="po-supplier-email"]').inner_text() if await fr.locator('[data-testid="po-supplier-email"]').count() else ""
        print("supplier email shown:", se)
        # ---- suppliers modal
        fr = await go("/suppliers")
        await fr.wait_for_selector('[data-testid="new-supplier-btn"]', timeout=90000)
        await fr.locator('[data-testid="new-supplier-btn"]').click(); await pg.wait_for_timeout(1500)
        ok("supplier modal phone + whatsapp", await fr.locator('[data-testid="supplier-phone"]').count() == 1 and await fr.locator('[data-testid="supplier-whatsapp"]').count() == 1)
        bp = await fr.locator('[data-testid="supplier-phone"]').bounding_box(); bw = await fr.locator('[data-testid="supplier-whatsapp"]').bounding_box()
        ok("whatsapp next to mobile", bp and bw and abs(bp["y"] - bw["y"]) < 30, f"{bp} {bw}")
        await pg.screenshot(path=f"{SS}/t598_supplier_modal.jpeg", quality=40)
        await pg.keyboard.press("Escape")
        print("PO write calls:", issue_calls)
        print("page errors:", errs[:5])
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")

asyncio.run(main())
