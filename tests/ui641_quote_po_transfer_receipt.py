"""pt.641 — UI verification of quote → PO flow, Transfer/Loop-in, PaymentCorrection, Setup receipt.
Intercepts every real PO-creating call (convert-to-po, attach with create_po=true). Reads only.

Run: python3 /app/tests/ui641_quote_po_transfer_receipt.py
"""
import asyncio
import json
import sys
import subprocess
from urllib.parse import quote

from dotenv import dotenv_values
from playwright.async_api import async_playwright
from pymongo import MongoClient

env = dotenv_values("/app/backend/.env")
DB = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
PW = env["QA_ADMIN_PASSWORD"]
FAILS = []
RESULTS = []


def ok(name, cond, extra=""):
    status = "PASS" if cond else "FAIL"
    msg = f"{status} {name}"
    if not cond and extra:
        msg += f" | {str(extra)[:400]}"
    print(msg, flush=True)
    RESULTS.append({"name": name, "pass": bool(cond), "extra": str(extra)[:400] if not cond else ""})
    if not cond:
        FAILS.append(name)


def T(i):
    return f"[data-testid='{i}']"


def reseed():
    subprocess.run(["python3", "/app/tests/t641_quote_po_transfer_receipt.py", "--seed"],
                   check=False, capture_output=True, timeout=120)


async def app_login(b, eid, errs):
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


async def portal_login(b, eid, errs):
    ctx = await b.new_context(viewport={"width": 1366, "height": 800})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_selector("#login-emp-id", timeout=120000)
    await pg.fill("#login-emp-id", eid)
    await pg.fill("#login-pwd", PW)
    await pg.click("#login-btn")
    await pg.wait_for_function(
        "() => getComputedStyle(document.getElementById('main-app')).display !== 'none'",
        timeout=120000)
    return ctx, pg


# Guard: intercept any real PO-creating endpoint.
BLOCKED_CALLS = []


async def install_guards(ctx):
    async def handler(route):
        req = route.request
        url = req.url
        if req.method == "POST":
            if "/api/procurement/requisitions/" in url and url.endswith("/convert-to-po"):
                try:
                    body = req.post_data_json or {}
                except Exception:
                    body = {}
                BLOCKED_CALLS.append({"url": url, "body": body})
                await route.fulfill(status=400, content_type="application/json",
                                    body=json.dumps({"detail": "blocked by test"}))
                return
            if "/api/procurement/quote-scan/" in url and url.endswith("/attach"):
                try:
                    body = req.post_data_json or {}
                except Exception:
                    body = {}
                if body.get("create_po") is True:
                    BLOCKED_CALLS.append({"url": url, "body": body})
                    await route.fulfill(status=400, content_type="application/json",
                                        body=json.dumps({"detail": "blocked by test"}))
                    return
        await route.continue_()

    await ctx.route("**/*", handler)


# ---------------- PHONE APP tests ----------------

async def test_phone_9011(b, errs):
    ctx, pg = await app_login(b, "9011", errs)
    await install_guards(ctx)

    # 1) /tickets/TKT-QA641-PO - ticket-proc-action card for 9011
    await pg.goto(BASE + "/tickets/TKT-QA641-PO", wait_until="domcontentloaded")
    try:
        await pg.wait_for_selector(T("ticket-proc-action"), timeout=60000)
        ok("phone/9011 ticket-proc-action present", True)
        label = (await pg.inner_text(T("ticket-proc-action-label"))) if await pg.locator(T("ticket-proc-action-label")).count() else ""
        approved = (await pg.inner_text(T("ticket-proc-action-approved"))) if await pg.locator(T("ticket-proc-action-approved")).count() else ""
        ok("…label mentions PR-QA641-A fully approved",
           "PR-QA641-A" in label and "approv" in label.lower(), label)
        ok("…approved shows AED 1,050.00", "1,050.00" in approved or "1050" in approved, approved)
        # scan button -> /procurement/quote-scan?pr_id=qa641-pr-a
        async with pg.expect_navigation(timeout=30000):
            await pg.click(T("ticket-proc-action-scan"))
        url = pg.url
        ok("…scan button navigates to quote-scan with pr_id",
           "/procurement/quote-scan" in url and "pr_id=qa641-pr-a" in url, url)
        await pg.go_back()
        await pg.wait_for_selector(T("ticket-proc-action"), timeout=30000)
        async with pg.expect_navigation(timeout=30000):
            await pg.click(T("ticket-proc-action-open"))
        url2 = pg.url
        ok("…open button navigates to /procurement/qa641-pr-a",
           "/procurement/qa641-pr-a" in url2, url2)
    except Exception as e:
        ok("phone/9011 ticket-proc-action present", False, str(e))

    # 2) tickets-hub My Tickets tab
    try:
        await pg.goto(BASE + "/modules/tickets-hub", wait_until="domcontentloaded")
        mt = pg.get_by_text("My Tickets", exact=True).first
        await mt.wait_for(timeout=120000)
        await mt.click()
        tag = pg.locator(T("ticket-proc-todo-TKT-QA641-PO")).first
        try:
            await tag.wait_for(timeout=120000)
        except Exception:
            pass
        has_tag = await tag.count()
        tag_text = ""
        if has_tag:
            tag_text = await tag.inner_text()
        ok("phone/9011 tickets-hub has ticket-proc-todo-TKT-QA641-PO tag", has_tag > 0, tag_text)
        ok("…tag text mentions PR-QA641-A approved - raise the purchase order",
           "PR-QA641-A" in tag_text and ("raise" in tag_text.lower() or "purchase" in tag_text.lower()),
           tag_text)
    except Exception as e:
        ok("phone/9011 tickets-hub My Tickets check", False, str(e))

    # 3) /procurement/qa641-pr-a — pr-detail-quote-po & pr-detail-po-ready
    try:
        await pg.goto(BASE + "/procurement/qa641-pr-a", wait_until="domcontentloaded")
        await pg.wait_for_selector(T("pr-detail-quote-po"), timeout=60000)
        ready = ""
        if await pg.locator(T("pr-detail-po-ready")).count():
            ready = await pg.inner_text(T("pr-detail-po-ready"))
        ok("phone/9011 pr-detail-quote-po + po-ready present",
           "approved" in ready.lower() or "1,050" in ready, ready)
        ok("…pr-detail-scan-quote button exists",
           await pg.locator(T("pr-detail-scan-quote")).count() > 0)
        async with pg.expect_navigation(timeout=30000):
            await pg.click(T("pr-detail-scan-quote"))
        ok("…scan-quote navigates to /procurement/quote-scan?pr_id=qa641-pr-a",
           "/procurement/quote-scan" in pg.url and "pr_id=qa641-pr-a" in pg.url, pg.url)
        # title & pending list NOT shown
        title = ""
        if await pg.locator(T("quote-scan-title")).count():
            title = await pg.inner_text(T("quote-scan-title"))
        ok("…quote-scan-title says Quotation for …", "Quotation" in title, title)
        ok("…quote-scan-pending NOT shown in attach mode",
           await pg.locator(T("quote-scan-pending")).count() == 0)
    except Exception as e:
        ok("phone/9011 pr-detail-quote-po flow", False, str(e))

    # 4) quote-scan attach mode with seeded scan
    try:
        await pg.goto(BASE + "/procurement/quote-scan?pr_id=qa641-pr-a&scan_id=qa641-scan-a",
                      wait_until="domcontentloaded")
        await pg.wait_for_selector(T("quote-scan-attach-lines"), timeout=60000)
        l1 = pg.locator(T("quote-scan-attach-price-l1"))
        l2 = pg.locator(T("quote-scan-attach-price-l2"))
        v1 = await l1.input_value()
        v2 = await l2.input_value()
        ok("phone/9011 quote-scan attach l1=330 l2=450",
           v1 in ("330", "330.00", "330.0") and v2 in ("450", "450.00", "450.0"),
           f"l1={v1} l2={v2}")
        unmatched = (await pg.inner_text(T("quote-scan-attach-unmatched"))) if await pg.locator(T("quote-scan-attach-unmatched")).count() else ""
        ok("…unmatched names Extended warranty 3 years",
           "Extended warranty" in unmatched, unmatched)
        total = (await pg.inner_text(T("quote-scan-attach-total"))) if await pg.locator(T("quote-scan-attach-total")).count() else ""
        ok("…total = AED 1,165.50", "1,165.50" in total, total)
        var = (await pg.inner_text(T("quote-scan-attach-variance"))) if await pg.locator(T("quote-scan-attach-variance")).count() else ""
        ok("…variance says 115.50 above approved 1,050.00 and allowed",
           "115.50" in var and "1,050.00" in var and "above" in var.lower() and "allowed" in var.lower(), var)
        # change l1 to 250
        await l1.fill("250")
        await pg.wait_for_timeout(1500)
        total2 = await pg.inner_text(T("quote-scan-attach-total"))
        var2 = await pg.inner_text(T("quote-scan-attach-variance"))
        ok("…after l1=250: total = AED 997.50", "997.50" in total2, total2)
        ok("…variance 'AED 52.50 below the approved'",
           "52.50" in var2 and "below" in var2.lower(), var2)
        await l1.fill("330")
        await pg.wait_for_timeout(1500)
        ok("…attach-actions has create-po and attach buttons",
           await pg.locator(T("quote-scan-attach-create-po")).count() > 0 and
           await pg.locator(T("quote-scan-attach")).count() > 0)
        # press attach (safe - create_po false)
        await pg.click(T("quote-scan-attach"))
        await pg.wait_for_selector(T("quote-scan-result"), timeout=30000)
        rtitle = await pg.inner_text(T("quote-scan-result-title"))
        rvar = await pg.inner_text(T("quote-scan-result-variance")) if await pg.locator(T("quote-scan-result-variance")).count() else ""
        ok("…result title Quotation attached to PR-QA641-A",
           "Quotation attached" in rtitle and "PR-QA641-A" in rtitle, rtitle)
        ok("…result variance above approved allowed",
           "above" in rvar.lower() and "allowed" in rvar.lower(), rvar)
        async with pg.expect_navigation(timeout=30000):
            await pg.click(T("quote-scan-open-pr"))
        ok("…open-pr returns to /procurement/qa641-pr-a", "qa641-pr-a" in pg.url, pg.url)
        # quote row & raise button
        try:
            await pg.locator("[data-testid^='pr-detail-quote-raise-']").first.wait_for(timeout=120000)
        except Exception:
            pass
        rows = await pg.locator("[data-testid^='pr-detail-quote-variance-']").count()
        rvar2 = (await pg.locator("[data-testid^='pr-detail-quote-variance-']").first.inner_text()).replace("\n", " ") if rows else ""
        ok("…quote row rendered on PR detail", rows > 0 and "AED 115.50 (11%) above the approved AED 1,050.00" in rvar2, rvar2)
        raise_btns = await pg.locator("[data-testid^='pr-detail-quote-raise-']").count()
        ok("…pr-detail-quote-raise button present", raise_btns > 0)
        if raise_btns:
            btn = pg.locator("[data-testid^='pr-detail-quote-raise-']").first
            tid = await btn.get_attribute("data-testid")
            quote_id = tid.replace("pr-detail-quote-raise-", "") if tid else ""
            before = len(BLOCKED_CALLS)
            await btn.click()
            await pg.wait_for_timeout(3000)
            after = len(BLOCKED_CALLS)
            matched = [c for c in BLOCKED_CALLS[before:after] if "convert-to-po" in c["url"]]
            ok("…pr-detail-quote-raise triggers convert-to-po with quote_id (intercepted)",
               len(matched) > 0 and matched[0]["body"].get("quote_id") == quote_id,
               {"matched": matched, "quote_id": quote_id})
    except Exception as e:
        ok("phone/9011 quote-scan attach flow", False, str(e))

    # 5) Transfer on TKT-QA641-TR
    reseed()
    try:
        await pg.goto(BASE + "/tickets/TKT-QA641-TR", wait_until="domcontentloaded")
        await pg.wait_for_selector(T("handoff-open"), timeout=60000)
        htxt = await pg.inner_text(T("handoff-open"))
        ok("phone/9011 TKT-QA641-TR handoff-open label",
           "Transfer" in htxt and "loop" in htxt.lower() and "hand" in htxt.lower(), htxt)
        await pg.click(T("handoff-open"))
        await pg.wait_for_selector(T("handoff-modal"), timeout=30000)
        await pg.wait_for_selector(T("handoff-mode-transfer"), timeout=15000)
        await pg.wait_for_timeout(2500)
        # transfer pre-selected (check aria-pressed/selected or via chip highlight)
        ok("…handoff-mode-transfer visible", await pg.locator(T("handoff-mode-transfer")).count() > 0)
        # colleagues: 9012 present, 9011 absent
        ok("…9012 colleague chip present", await pg.locator(T("handoff-colleague-9012")).count() > 0)
        ok("…9011 colleague chip absent (cannot pick self)",
           await pg.locator(T("handoff-colleague-9011")).count() == 0)
        await pg.click(T("handoff-colleague-9012"))
        await pg.fill(T("handoff-note"), "TEST transfer")
        send_text = await pg.inner_text(T("handoff-send"))
        ok("…handoff-send reads 'Transfer to QA-DIRECTOR'",
           "Transfer" in send_text and "QA-DIRECTOR" in send_text, send_text)
        await pg.click(T("handoff-send"))
        await pg.wait_for_timeout(6000)
        t = DB.tickets.find_one({"ticket_id": "TKT-QA641-TR"}, {"_id": 0, "assigned_to": 1, "reassignments": 1, "looped_in": 1})
        body = await pg.inner_text("body")
        ok("…after the transfer the ticket is with 9012 (a transfer, nobody looped in) and the screen shows the new handler",
           t["assigned_to"] == "9012" and t["reassignments"][-1]["kind"] == "transfer" and not t.get("looped_in") and "QA-DIRECTOR" in body, t)
        # re-seed and test loop-in mode shows departments and resets selection
        reseed()
        await pg.goto(BASE + "/tickets/TKT-QA641-TR", wait_until="domcontentloaded")
        await pg.wait_for_selector(T("handoff-open"), timeout=60000)
        await pg.click(T("handoff-open"))
        await pg.wait_for_selector(T("handoff-modal"), timeout=30000)
        await pg.wait_for_selector(T("handoff-mode-loop-in"), timeout=15000)
        await pg.wait_for_timeout(2000)
        if await pg.locator(T("handoff-mode-loop-in")).count():
            await pg.click(T("handoff-mode-loop-in"))
            await pg.wait_for_timeout(1500)
            depts = await pg.locator("[data-testid^='handoff-dept-']").count()
            ok("…switching to loop-in shows departments",
               depts > 0 or await pg.locator("[data-testid*='dept']").count() > 0,
               f"depts={depts}")
        else:
            ok("…handoff-mode-loop-in exists", False, "selector missing")
    except Exception as e:
        ok("phone/9011 transfer TKT-QA641-TR", False, str(e))

    # 6) PaymentCorrection TKT-QA641-PM2
    try:
        await pg.goto(BASE + "/tickets/TKT-QA641-PM2", wait_until="domcontentloaded")
        await pg.wait_for_timeout(3000)
        attempt = ""
        if await pg.locator(T("pm-attempt-0")).count():
            attempt = await pg.inner_text(T("pm-attempt-0"))
        ok("phone/9011 PM2 pm-attempt-0 mentions 'not fixed' and QA641 Cash",
           ("not fixed" in attempt.lower()) and ("QA641" in attempt) and ("Cash" in attempt), attempt)
        panel = ""
        if await pg.locator(T("pm-complete-panel")).count():
            panel = await pg.inner_text(T("pm-complete-panel"))
        ok("…pm-complete-panel title 'Corrected it again in JewelStep?'",
           "Corrected it again" in panel and "JewelStep" in panel, panel)
        ok("…pm-again-hint present", await pg.locator(T("pm-again-hint")).count() > 0)
        hotxt = await pg.inner_text(T("handoff-open")) if await pg.locator(T("handoff-open")).count() else ""
        ok("…handoff-open reads 'Loop in another department'",
           "Loop in" in hotxt and "department" in hotxt.lower(), hotxt)
        await pg.click(T("handoff-open"))
        await pg.wait_for_selector(T("handoff-modal"), timeout=30000)
        await pg.wait_for_selector(T("handoff-mode-transfer"), timeout=15000)
        await pg.wait_for_timeout(2500)
        # transfer disabled with message
        xfer = pg.locator(T("handoff-mode-transfer"))
        disabled = await xfer.get_attribute("disabled") if await xfer.count() else None
        aria_disabled = await xfer.get_attribute("aria-disabled") if await xfer.count() else None
        modal_text = await pg.inner_text(T("handoff-modal"))
        ok("…handoff-mode-transfer disabled with guard message",
           ("Payment-mode" in modal_text and "cannot be transferred" in modal_text) or disabled is not None or aria_disabled == "true",
           {"modal": modal_text[:300], "disabled": disabled, "aria": aria_disabled})
        ok("…loop-in remains available",
           await pg.locator(T("handoff-mode-loop-in")).count() > 0)
    except Exception as e:
        ok("phone/9011 PM2 payment correction", False, str(e))

    await ctx.close()


async def test_phone_9013_receiver(b, errs):
    """Setup ticket TKT-QA641-SETC: 9013 is receiver."""
    ctx, pg = await app_login(b, "9013", errs)
    await install_guards(ctx)
    try:
        await pg.goto(BASE + "/tickets/TKT-QA641-SETC", wait_until="domcontentloaded")
        await pg.wait_for_timeout(4000)
        body = await pg.inner_text("body")
        has_setup = "Setup" in body
        has_handed = "Handed over" in body or "handed over" in body.lower()
        has_received = "Received" in body or "closed" in body.lower()
        has_decision = "IT decision" in body or "Repair or buy" in body
        ok("phone/9013 SETC timeline shows Setup -> Handed over -> Received·closed",
           has_setup and has_handed and has_received, f"setup={has_setup} handed={has_handed} rec={has_received}")
        ok("…no IT decision/Repair or buy step", not has_decision, body[:300] if has_decision else "")
        ok("…handover-card present", await pg.locator(T("handover-card")).count() > 0)
        ok("…handover-confirm button present",
           await pg.locator(T("handover-confirm")).count() > 0)
    except Exception as e:
        ok("phone/9013 SETC receiver", False, str(e))

    # Also check 9013 on TKT-QA641-PO: no ticket-proc-action
    try:
        await pg.goto(BASE + "/tickets/TKT-QA641-PO", wait_until="domcontentloaded")
        await pg.wait_for_timeout(4000)
        has_card = await pg.locator(T("ticket-proc-action")).count()
        ok("phone/9013 TKT-QA641-PO has NO ticket-proc-action card", has_card == 0, f"count={has_card}")
        # tickets-hub: no todo tag
        await pg.goto(BASE + "/modules/tickets-hub", wait_until="domcontentloaded")
        await pg.wait_for_timeout(2500)
        mt = pg.get_by_text("My Tickets", exact=False).first
        if await mt.count():
            await mt.click()
        await pg.wait_for_timeout(2500)
        has_tag = await pg.locator(T("ticket-proc-todo-TKT-QA641-PO")).count()
        ok("phone/9013 tickets-hub has NO proc-todo tag", has_tag == 0, f"count={has_tag}")
    except Exception as e:
        ok("phone/9013 9013 views", False, str(e))

    await ctx.close()


async def test_phone_9012_setup(b, errs):
    """9012 not the receiver on SETC — no generic confirm buttons."""
    ctx, pg = await app_login(b, "9012", errs)
    await install_guards(ctx)
    try:
        await pg.goto(BASE + "/tickets/TKT-QA641-SETC", wait_until="domcontentloaded")
        await pg.wait_for_timeout(4000)
        ok("phone/9012 SETC: no confirm-fixed-btn",
           await pg.locator(T("confirm-fixed-btn")).count() == 0)
        ok("phone/9012 SETC: no confirm-ticket-btn",
           await pg.locator(T("confirm-ticket-btn")).count() == 0)
    except Exception as e:
        ok("phone/9012 SETC guard", False, str(e))
    await ctx.close()


# ---------------- PROCUREMENT SPA tests ----------------

async def in_frame(pg, selector, timeout=60000):
    """Return the procurement-frame locator helper."""
    frame = pg.frame(name="procurement-frame")
    if not frame:
        # try by url
        for f in pg.frames:
            if "procurement_web" in (f.url or "") or "procurement" in (f.url or ""):
                frame = f
                break
    return frame


async def get_proc_frame(pg, timeout=30000):
    """Find procurement SPA frame inside admin portal."""
    await pg.wait_for_selector("iframe[data-testid='procurement-frame'], iframe#proc-frame", timeout=timeout)
    fe = await pg.query_selector("iframe[data-testid='procurement-frame'], iframe#proc-frame")
    return await fe.content_frame() if fe else None


async def test_portal_9001(b, errs):
    reseed()
    ctx, pg = await portal_login(b, "9001", errs)
    await install_guards(ctx)

    # 1) Requisition detail banner
    try:
        await pg.goto(BASE + "/api/portal?page=procurement&route=/requisitions/qa641-pr-a",
                      wait_until="domcontentloaded")
        await pg.wait_for_timeout(5000)
        # get frame
        fr = await get_proc_frame(pg)
        ok("portal/9001 procurement-frame found", fr is not None)
        if fr:
            await fr.wait_for_selector(T("pr-po-ready"), timeout=60000)
            txt = await fr.inner_text(T("pr-po-ready"))
            ok("portal/9001 pr-po-ready banner",
               "approved" in txt.lower() and "raise" in txt.lower(), txt)
            appr = await fr.inner_text(T("pr-po-ready-approved")) if await fr.locator(T("pr-po-ready-approved")).count() else ""
            ok("…pr-po-ready-approved = AED 1,050.00", "1,050.00" in appr, appr)
            ok("…pr-po-ready-scan button",
               await fr.locator(T("pr-po-ready-scan")).count() > 0)
            ok("…pr-po-ready-create button",
               await fr.locator(T("pr-po-ready-create")).count() > 0)
            ok("…header pr-scan-quote-btn",
               await fr.locator(T("pr-scan-quote-btn")).count() > 0)
            ok("…header pr-convert-btn",
               await fr.locator(T("pr-convert-btn")).count() > 0)
    except Exception as e:
        ok("portal/9001 requisition detail banner", False, str(e))

    # 2) /quote-scan?pr_id&scan_id attach
    try:
        await pg.goto(BASE + "/api/portal?page=procurement&route=" + quote("/quote-scan?pr_id=qa641-pr-a&scan_id=qa641-scan-a", safe=""),
                      wait_until="domcontentloaded")
        fr = await get_proc_frame(pg, 90000)
        if fr:
            await fr.wait_for_selector(T("qs-attach-lines-card"), timeout=90000)
            doc_line = (await fr.locator("text=page(s) read").first.inner_text()) if await fr.locator("text=page(s) read").count() else ""
            ok("…document line shows a real confidence (never NaN)", "NaN" not in doc_line and "95%" in doc_line, doc_line)
            title_text = await fr.locator("text=Quotation for PR-QA641-A").count()
            ok("portal/9001 quote-scan title 'Quotation for PR-QA641-A'", title_text > 0)
            l1 = fr.locator(T("qs-attach-price-l1"))
            l2 = fr.locator(T("qs-attach-price-l2"))
            v1 = await l1.input_value()
            v2 = await l2.input_value()
            ok("…qs-attach-price l1=330 l2=450",
               v1 in ("330", "330.00") and v2 in ("450", "450.00"), f"l1={v1} l2={v2}")
            unm = await fr.inner_text(T("qs-attach-unmatched")) if await fr.locator(T("qs-attach-unmatched")).count() else ""
            ok("…qs-attach-unmatched names Extended warranty 3 years",
               "Extended warranty" in unm, unm)
            total = await fr.inner_text(T("qs-attach-total")) if await fr.locator(T("qs-attach-total")).count() else ""
            ok("…qs-attach-total AED 1,165.50", "1,165.50" in total, total)
            var = await fr.inner_text(T("qs-attach-variance")) if await fr.locator(T("qs-attach-variance")).count() else ""
            ok("…qs-attach-variance 115.50 (11%) above approved and allowed",
               "115.50" in var and "11%" in var and "above" in var.lower() and "allowed" in var.lower(), var)
            ok("…qs-attach-subtotal and qs-attach-vat present",
               await fr.locator(T("qs-attach-subtotal")).count() > 0 and await fr.locator(T("qs-attach-vat")).count() > 0)
            ok("…qs-attach-create-po and qs-attach buttons present",
               await fr.locator(T("qs-attach-create-po")).count() > 0 and await fr.locator(T("qs-attach")).count() > 0)
            await fr.click(T("qs-attach"))
            await fr.wait_for_selector(T("qs-result"), timeout=30000)
            atxt = await fr.inner_text(T("qs-attached-text")) if await fr.locator(T("qs-attached-text")).count() else ""
            rvar = await fr.inner_text(T("qs-result-variance")) if await fr.locator(T("qs-result-variance")).count() else ""
            ok("…qs-attached-text + qs-result-variance present",
               len(atxt) > 0 and len(rvar) > 0, {"a": atxt, "v": rvar})
            await fr.click(T("qs-open-pr"))
            await fr.locator(T("quote-variance-row")).first.wait_for(timeout=90000)
            qvar_row = await fr.locator(T("quote-variance-row")).count()
            qvar_any = await fr.locator("[data-testid^='quote-variance-']").count()
            ok("…quote-variance-row and quote-variance-<quote_id> on PR detail",
               qvar_row > 0 and qvar_any > 1, f"row={qvar_row} any={qvar_any}")
    except Exception as e:
        ok("portal/9001 /quote-scan attach flow", False, str(e))

    # 3) convert modal after quote attached
    try:
        await pg.goto(BASE + "/api/portal?page=procurement&route=/requisitions/qa641-pr-a",
                      wait_until="domcontentloaded")
        await pg.wait_for_timeout(4000)
        fr = await get_proc_frame(pg)
        if fr:
            await fr.wait_for_selector(T("pr-convert-btn"), timeout=30000)
            await fr.click(T("pr-convert-btn"))
            await fr.wait_for_selector(T("convert-modal"), timeout=30000)
            ok("portal/9001 convert-modal opens", True)
            try:
                await fr.locator(T("convert-quote")).first.wait_for(timeout=30000)
            except Exception:
                pass
            has_quote_picker = await fr.locator(T("convert-quote")).count()
            ok("…convert-quote picker present for PR with quotation",
               has_quote_picker > 0)
            cvar = await fr.inner_text(T("convert-quote-variance")) if await fr.locator(T("convert-quote-variance")).count() else ""
            ok("…convert-quote-variance shows difference text", len(cvar) > 0, cvar)
            btn = fr.locator(T("convert-confirm"))
            is_disabled = await btn.is_disabled() if await btn.count() else True
            ok("…convert-confirm enabled", not is_disabled)
            before = len(BLOCKED_CALLS)
            await btn.click()
            await fr.wait_for_timeout(2500)
            after = len(BLOCKED_CALLS)
            matched = [c for c in BLOCKED_CALLS[before:after] if "convert-to-po" in c["url"]]
            ok("…convert-confirm POST intercepted with quote_id and supplier_id null",
               len(matched) > 0 and matched[0]["body"].get("quote_id") and matched[0]["body"].get("supplier_id") in (None, ""),
               {"matched": matched})
    except Exception as e:
        ok("portal/9001 convert modal with quote", False, str(e))

    # 4) PR qa641-pr-c (no quote) convert modal shows supplier picker, disabled
    try:
        await pg.goto(BASE + "/api/portal?page=procurement&route=/requisitions/qa641-pr-c",
                      wait_until="domcontentloaded")
        await pg.wait_for_timeout(4000)
        fr = await get_proc_frame(pg)
        if fr:
            await fr.wait_for_selector(T("pr-convert-btn"), timeout=30000)
            await fr.click(T("pr-convert-btn"))
            await fr.wait_for_selector(T("convert-modal"), timeout=30000)
            has_supplier = await fr.locator(T("convert-supplier")).count()
            has_quote = await fr.locator(T("convert-quote")).count()
            ok("portal/9001 pr-c convert modal shows supplier picker (no quote)",
               has_supplier > 0 and has_quote == 0, f"sup={has_supplier} q={has_quote}")
            btn = fr.locator(T("convert-confirm"))
            is_disabled = await btn.is_disabled() if await btn.count() else False
            ok("…convert-confirm disabled until supplier picked", is_disabled)
    except Exception as e:
        ok("portal/9001 pr-c manual convert", False, str(e))

    # 5) regression: /quote-scan without pr_id
    try:
        await pg.goto(BASE + "/api/portal?page=procurement&route=/quote-scan", wait_until="domcontentloaded")
        await pg.wait_for_timeout(4000)
        fr = await get_proc_frame(pg)
        if fr:
            has_drop = await fr.locator(T("qs-dropzone")).count()
            has_pending = await fr.locator(T("qs-pending")).count()
            ok("portal/9001 /quote-scan without pr_id shows qs-dropzone+qs-pending",
               has_drop > 0 and has_pending > 0, f"drop={has_drop} pend={has_pending}")
    except Exception as e:
        ok("portal/9001 /quote-scan without pr_id", False, str(e))

    await ctx.close()


# ---------------- main ----------------

async def main():
    errs = []
    reseed()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", headless=True)
        try:
            await test_phone_9011(b, errs)
            reseed()
            await test_phone_9013_receiver(b, errs)
            await test_phone_9012_setup(b, errs)
            await test_portal_9001(b, errs)
        finally:
            await b.close()
            subprocess.run(["python3", "/app/tests/t641_quote_po_transfer_receipt.py", "--finish"],
                           check=False, capture_output=True, timeout=120)
    ok("no page errors on these screens", not errs, errs[:3])
    if errs:
        print("PAGE ERRORS:", flush=True)
        for e in errs[:10]:
            print(" -", e, flush=True)
    print(f"\nRESULT: {len(RESULTS) - len(FAILS)}/{len(RESULTS)} PASSED, {len(FAILS)} FAILED", flush=True)
    if FAILS:
        print("\nFAILED:", flush=True)
        for f in FAILS:
            print(" -", f, flush=True)
    with open("/tmp/ui641_results.json", "w") as f:
        json.dump({"results": RESULTS, "fails": FAILS, "errs": errs[:20]}, f, indent=2)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(0 if not FAILS else 1)
