"""pt.590 SPA UI (9001) — PR-QA590-UI / PO-QA590-UI. Only POST .../qa590ui-po/grn passes the write guard."""
import asyncio, json, os, requests
from playwright.async_api import async_playwright

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
SS = "/app/.screenshots"
os.makedirs(SS, exist_ok=True)
R, SENT, BLOCKED, ERRS = [], [], [], []


def ok(n, c, x=""):
    R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n, str(x)[:300], flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})

        async def guard(route):
            rq = route.request
            url, m = rq.url.split("?")[0], rq.method
            if m in ("POST", "PUT", "PATCH", "DELETE"):
                if url.endswith("/purchase-orders/qa590ui-po/grn"):
                    SENT.append(url); return await route.continue_()
                if any(x in url for x in ("/login", "/token", "/presence", "/heartbeat", "/logs", "/seen", "/views")):
                    return await route.continue_()
                BLOCKED.append(f"{m} {url}"); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/**", guard)
        top = await ctx.new_page()
        top.on("pageerror", lambda e: ERRS.append(str(e)))
        lr = requests.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": PWD}, timeout=120).json()
        await top.goto(f"{BASE}/api/portal", wait_until="domcontentloaded")
        await top.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": top.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await top.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        st = {}

        async def go(route):
            await top.goto(f"{BASE}/api/portal?page=procurement&route={route}", wait_until="domcontentloaded")
            await top.wait_for_selector("[data-testid='procurement-frame']", timeout=120000)
            fr = None
            for _ in range(120):
                fr = next((f for f in top.frames if "/api/procurement-portal" in f.url), None)
                if fr and route in fr.url:
                    break
                await top.wait_for_timeout(500)
            st["fr"] = fr
        t = lambda k: st["fr"].locator(f"[data-testid='{k}']")  # noqa: E731

        async def body():
            return await st["fr"].evaluate("() => document.body.innerText")

        # ---- New requisition
        try:
            await go("/requisitions/new")
            await t("pr-supply-kind").wait_for(timeout=90000)
            ok("new PR: supply picker visible", True)
            txt = await t("pr-supply-kind").inner_text()
            ok("picker label", "Goods or service?" in txt and "*" in txt, txt)
            ok("goods + service chips", await t("pr-supply-goods").count() == 1 and await t("pr-supply-service").count() == 1)
            await top.screenshot(path=f"{SS}/pt590_new_pr.jpeg", quality=40)
            # find submit button
            sub = st["fr"].locator("[data-testid='pr-submit-btn'], [data-testid='pr-form-submit'], [data-testid='pr-submit']")
            if await sub.count() == 0:
                ids = await st["fr"].evaluate("() => Array.from(document.querySelectorAll('[data-testid]')).map(e=>e.dataset.testid).filter(x=>/submit|send/i.test(x))")
                print("submit-ish testids", ids)
                sub = st["fr"].get_by_role("button", name="Submit")
            await t("pr-line-desc-0").fill("QA590 test line (not submitted)")
            await sub.first.click()
            await top.wait_for_timeout(1500)
            e = t("pr-form-error")
            etxt = (await e.inner_text()) if await e.count() else ""
            ok("submit w/o pick → error", "Is this goods or a service?" in etxt, etxt)
            await top.screenshot(path=f"{SS}/pt590_new_pr_err.jpeg", quality=40)
            await t("pr-supply-service").click()
            ok("service chip pressed", await t("pr-supply-service").get_attribute("aria-pressed") == "true")
        except Exception as ex:
            ok("new PR flow", False, ex)

        # ---- Approvals inbox
        try:
            await go("/approvals")
            await top.wait_for_timeout(3000)
            el = t("inbox-life-next-PR-QA590-UI")
            await el.first.wait_for(timeout=90000)
            ok("approvals 'Your step' = Confirm service received", "Confirm service received" in await el.first.inner_text(), await el.first.inner_text())
        except Exception as ex:
            ok("approvals row", False, ex)

        # ---- PR page before
        try:
            await go("/requisitions/qa590ui-pr")
            await t("pr-detail-supply-kind").wait_for(timeout=90000)
            await top.wait_for_timeout(1500)
            sk = await t("pr-detail-supply-kind").inner_text()
            ok("PR supply kind = Service", sk.startswith("Service"), sk)
            ok("PR switch link 'Mark as Goods'", await t("pr-supply-switch").count() == 1 and "Mark as Goods" in await t("pr-supply-switch").inner_text())
            lk = t("pr-pay-locked")
            ok("PR pay locked hint", await lk.count() == 1 and "has not accepted" in await lk.inner_text(), (await lk.inner_text()) if await lk.count() else "")
            bd = await body()
            import re
            print("PR BODY received-lines:", [l for l in bd.split("\n") if re.search("received", l, re.I)][:15])
            ok("PR lifecycle 'Service received' step", "service received" in bd.lower() and "goods received" not in bd.lower())
            await top.screenshot(path=f"{SS}/pt590_pr_before.jpeg", quality=40)
        except Exception as ex:
            ok("PR before", False, ex)

        # ---- PO page
        try:
            await go("/purchase-orders/qa590ui-po")
            await t("po-pay-locked").wait_for(timeout=90000)
            await top.wait_for_timeout(1500)
            lt = await t("po-pay-locked").inner_text()
            ok("PO lock notice", "Payment locked" in lt and "Only Javeed, Tharique, Bimal can open it earlier" in lt, lt)
            ok("no Ask-for-payment btn", await t("po-pay-request-btn").count() == 0)
            ok("no release btn for 9001", await t("po-pay-release-btn").count() == 0)
            gb = await t("po-grn-btn").inner_text()
            ok("receive btn 'Confirm service received'", "Confirm service received" in gb, gb)
            gt = await t("po-grns").inner_text()
            ok("receipts card 'Service confirmations · 0'", "service confirmations · 0" in gt.lower(), gt[:120])
            await top.screenshot(path=f"{SS}/pt590_po_before.jpeg", quality=40)
            await t("po-grn-btn").click()
            await t("grn-modal").wait_for(timeout=30000)
            await top.wait_for_timeout(800)
            mt = await t("grn-modal").inner_text()
            ok("modal title", "Service received / done · PO-QA590-UI" in mt, mt[:200])
            ok("service note", await t("grn-service-note").count() == 1)
            print("MODAL TEXT:", mt[:900].replace("\n", " | "))
            await top.screenshot(path=f"{SS}/pt590_grn_modal.jpeg", quality=40)
            await t("grn-save").click()
            got = ""
            for _ in range(60):
                bd = await body()
                if "Service confirmed as received / done" in bd or "failed" in bd.lower():
                    got = bd; break
                await top.wait_for_timeout(1000)
            ok("toast service confirmed", "Service confirmed as received / done" in got)
            for _ in range(60):
                if await t("po-pay-locked").count() == 0 and await t("po-pay-request-btn").count() > 0:
                    break
                await top.wait_for_timeout(1000)
            ok("lock gone after receipt", await t("po-pay-locked").count() == 0)
            ok("Ask-for-payment btn appears", await t("po-pay-request-btn").count() > 0)
            gt = await t("po-grns").inner_text()
            ok("receipts card 'Service confirmations · 1'", "service confirmations · 1" in gt.lower(), gt[:120])
            await top.screenshot(path=f"{SS}/pt590_po_after.jpeg", quality=40)
        except Exception as ex:
            ok("PO flow", False, ex)

        # ---- PR page after
        try:
            await go("/requisitions/qa590ui-pr")
            await t("pr-detail-supply-kind").wait_for(timeout=90000)
            await top.wait_for_timeout(2000)
            ok("PR switch link gone", await t("pr-supply-switch").count() == 0)
            bd = await body()
            ok("PR status 'Service received'", "Service received" in bd)
            ok("PR lock hint gone", await t("pr-pay-locked").count() == 0)
            await top.screenshot(path=f"{SS}/pt590_pr_after.jpeg", quality=40)
        except Exception as ex:
            ok("PR after", False, ex)
        await b.close()
    print("SENT", SENT); print("BLOCKED", BLOCKED); print("PAGEERRORS", ERRS[:5])
    print("FAILS:", [n for n, c in R if not c])

asyncio.run(main())
