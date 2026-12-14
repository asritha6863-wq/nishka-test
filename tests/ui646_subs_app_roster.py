"""pt.646 — on screen. PORTAL · Subscriptions: where to forward the seller's invoice, 'forwarded invoice kept' on a row, the New
subscription window with 'How often is it billed?' and what a forwarded invoice does, a yearly row, the Spend by month chart with
the year's total. PHONE APP · Procurement → Subscriptions: the list, the one-tap bill, Spend by month; Set Targets → 'Someone from
your store missing?' (add a cashier of the own store, take them off again).
ONLY QA DATA (the t646 fixtures: made here, ended / cancelled / switched off at the end, counters put back).
Run:  python3 /app/tests/ui646_subs_app_roster.py   (~3 min)."""
import asyncio
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t646_subs_freq_invoice_roster as t  # noqa: E402
import ui641_quote_po_transfer_receipt as h  # noqa: E402

db, ok, FAILS, T, MONTH = t.db, t.ok, t.FAILS, h.T, t.MONTH
MON = t.LABEL.split(" ")[0]
SHOT = "/tmp/ui646_"
CASHIER = t.FIX["9021"][0]


async def txt(fr, tid):
    return (await fr.locator(T(tid)).first.inner_text()).replace("\n", " ")


async def gone(fr, tid):
    await fr.locator(T(tid)).first.wait_for(state="detached", timeout=30000)


async def portal(b, errs, canva):
    C = canva["sub_id"]
    ctx, pg = await h.portal_login(b, "9001", errs)
    await pg.goto(h.BASE + "/api/portal?page=procurement&route=" + h.quote("/subscriptions", safe=""), wait_until="domcontentloaded")
    fr = await h.get_proc_frame(pg, 90000)
    await fr.wait_for_selector(T(f"sub-row-{C}"), timeout=90000)
    hint, wait = await txt(fr, "subs-invoice-hint"), await txt(fr, f"sub-waiting-{C}")
    box = await txt(fr, "subs-invoice-mailbox")
    ok("portal: the page says where to forward the seller's invoice and who may; a row shows the invoice that waits for its bill",
       "@" in box and "Forward it to" in hint and "number in the subject" in hint and "Procurement and Finance" in hint and "1 forwarded invoice kept" in wait, (hint, wait))

    await fr.click(T("new-subscription-btn"))
    await fr.wait_for_selector(T("sub-modal"), timeout=30000)
    modal0 = await txt(fr, "sub-modal")
    await fr.fill(T("sub-name"), "QA646 Domain")
    await fr.fill(T("sub-seller"), "QA646 GoDaddy LLC")
    await fr.click(T("sub-name"))
    await fr.select_option(T("sub-frequency"), "yearly")
    await fr.fill(T("sub-amount"), "1200")
    months = await fr.locator(T("sub-first-month") + " option").count()
    await fr.select_option(T("sub-first-month"), MONTH)
    await fr.click(T("sub-on-invoice-raise"))
    modal1 = await txt(fr, "sub-modal")
    await pg.screenshot(path=SHOT + "modal.jpg", type="jpeg", quality=45)
    await fr.click(T("sub-save"))
    await gone(fr, "sub-modal")
    dom = db.proc_subscriptions.find_one({"name": "QA646 Domain", "ended_at": None}, {"_id": 0}) or {}
    D = dom.get("sub_id")
    await fr.wait_for_selector(T(f"sub-row-{D}"), timeout=30000)
    row = await txt(fr, f"sub-row-{D}")
    ok("portal: New subscription asks how often it is billed (monthly by default; yearly → 'Amount every year', a year of first-bill months, reminded a week before) and what a forwarded invoice does",
       "HOW OFTEN IS IT BILLED?" in modal0.upper() and "AMOUNT EVERY MONTH (INCL. VAT)" in modal0.upper() and "AMOUNT EVERY YEAR (INCL. VAT)" in modal1.upper() and "reminded a week before each renewal" in modal1 and months >= 12
       and "Keep it for the bill" in modal1 and "Raise the bill now" in modal1 and dom.get("frequency") == "yearly" and dom.get("on_invoice") == "raise", (modal1[:600], months, dom.get("frequency"), dom.get("on_invoice")))
    ok("portal: the yearly row says 'a year', carries a 'Yearly' tag and names the 12 months its bill pays for", "a year · bill day 1" in await txt(fr, f"sub-per-{D}") and await txt(fr, f"sub-frequency-pill-{D}") == "Yearly"
       and f"Bill for {t.short(MONTH)} – {t.short(t.ym(t.idx(MONTH) + 11))} due since" in row and not await fr.locator(T(f"sub-frequency-pill-{C}")).count(), row)

    await fr.click(T(f"sub-raise-{C}"))
    await fr.wait_for_selector(T(f"sub-bill-{C}"), timeout=60000)
    await gone(fr, f"sub-waiting-{C}")
    pr = (t.prs(C) or [{}])[0]
    await fr.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && e.innerText.includes('55.00'); }", arg=T("sub-spend-total"), timeout=30000)
    card, srow = await txt(fr, "sub-spend"), await txt(fr, f"sub-spend-row-{C}")
    bars = await fr.locator(T(f"sub-spend-month-{t.TODAY.month}") + " div[title]").count()
    tip = await fr.locator(T(f"sub-spend-month-{t.TODAY.month}") + " div[title]").first.get_attribute("title") if bars else ""
    empty = await fr.locator(T(f"sub-spend-month-{t.TODAY.month % 12 + 1}") + " div[title]").count()
    await fr.locator(T("sub-spend")).scroll_into_view_if_needed()
    await pg.screenshot(path=SHOT + "spend.jpg", type="jpeg", quality=45)
    ok("portal: one tap raises the bill with the waiting invoice on it; 'Spend by month' shows it at once — this month's bar, the subscription's line and the total for the year",
       [x["name"] for x in pr.get("attachments") or []] == ["Invoice-INV-1001.pdf"] and f"SPEND BY MONTH · {t.YEAR}" in card.upper() and "Total for the year" in card and "55.00" in await txt(fr, "sub-spend-total")
       and "QA646 Canva Pro" in srow and "55.00" in srow and "1 bill month" in srow and bars == 1 and tip == f"QA646 Canva Pro · {MON[:3]} {t.YEAR} · AED 55.00" and empty == 0 and "[object" not in await txt(fr, "subs-stat-monthly") and "a year" in await txt(fr, "subs-stat-monthly")
       and await fr.locator(T("sub-spend-year")).input_value() == str(t.YEAR), (card[:160], await txt(fr, "subs-stat-monthly"), await txt(fr, "sub-spend-total"), srow, bars, tip, empty))

    await fr.click(T(f"sub-edit-{D}"))
    await fr.wait_for_selector(T("sub-modal"), timeout=30000)
    pre = (await fr.input_value(T("sub-frequency")), await fr.get_attribute(T("sub-on-invoice-raise"), "aria-pressed"), await fr.get_attribute(T("sub-on-invoice-wait"), "aria-pressed"))
    await fr.click(T("sub-cancel"))
    ok("portal: Edit opens with the saved rhythm and invoice rule", pre == ("yearly", "true", "false"), pre)
    await ctx.close()


async def phone_subscriptions(b, errs, zoom, canva):
    Z, C = zoom["sub_id"], canva["sub_id"]
    ctx, pg = await h.app_login(b, "9011", errs)
    await pg.goto(h.BASE + "/procurement", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("procurement-subscriptions"), timeout=120000)
    note = await txt(pg, "procurement-subscriptions-note")
    await pg.screenshot(path=SHOT + "app_home.jpg", type="jpeg", quality=45)
    await pg.click(T("procurement-subscriptions"))
    await pg.wait_for_selector(T(f"sub-card-{Z}"), timeout=120000)
    card, due0 = await txt(pg, f"sub-card-{Z}"), await txt(pg, "subscriptions-due")
    hint = await txt(pg, "subscriptions-invoice-hint")
    ok("app: Procurement has a Subscriptions card with the bills that wait for a tap; it opens the list — what it is, who it is paid to, the amount, the bill day and 'Raise <month> bill'",
       "1 bill to raise" in note and "QA646 Zoom" in card and "paid to QA646 Zoom Video Inc" in card and "40.00" in card and "a month" in card and "Bill day 1" in card and "One tap" in card
       and f"{MON} bill due since 01/{MONTH[5:7]}/{MONTH[:4]}" in card and f"Raise {MON} bill" in card and due0 == "1" and "Forward it to" in hint, (note, card, due0))
    done = await txt(pg, f"sub-card-{C}")
    ok("app: a subscription whose bill is already raised shows the bill and when the next one comes — no raise button", "raised · next bill 01/" in done and not await pg.locator(T(f"sub-raise-{C}")).count()
       and await pg.locator(T(f"sub-bill-{C}")).count() == 1, done)
    await pg.screenshot(path=SHOT + "app_list.jpg", type="jpeg", quality=45)
    await pg.click(T(f"sub-raise-{Z}"))
    await pg.wait_for_selector(T("subscriptions-msg"), timeout=90000)
    await pg.wait_for_selector(T(f"sub-bill-{Z}"), timeout=60000)
    pr = (t.prs(Z) or [{}])[0]
    msg, st = await txt(pg, "subscriptions-msg"), await txt(pg, f"sub-state-{Z}")
    ok("app: one tap → the bill is raised for approval; the card shows it and the next bill date, nothing is left to raise",
       str(pr.get("status", "")).startswith("pending_") and pr.get("requested_by", {}).get("employee_id") == "9011" and f"{pr.get('number')} raised" in msg and f"{MON} bill raised · next bill 01/" in st
       and pr.get("number") in await txt(pg, f"sub-bill-{Z}") and not await pg.locator(T(f"sub-raise-{Z}")).count() and await txt(pg, "subscriptions-due") == "0" and len(t.prs(Z)) == 1, (msg, st, pr.get("status")))
    await pg.click(T("subscriptions-tab-spend"))
    await pg.wait_for_selector(T("sub-spend-total"), timeout=60000)
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && e.innerText.includes('95.00'); }", arg=T("sub-spend-total"), timeout=30000)
    await pg.click(T(f"sub-spend-month-{t.TODAY.month}"))
    await pg.wait_for_selector(T("sub-spend-month-detail"), timeout=30000)
    det, lines = await txt(pg, "sub-spend-month-detail"), await txt(pg, f"sub-spend-row-{Z}")
    await pg.screenshot(path=SHOT + "app_spend.jpg", type="jpeg", quality=45)
    ok("app: Spend by month — the year's total, a bar a month, a tap on the month lists what was billed, and each subscription's total",
       await txt(pg, "sub-spend-year") == str(t.YEAR) and f"{MON[:3]} {t.YEAR}" in det and "95.00" in det and "QA646 Zoom" in det and "40.00" in det and "QA646 Canva Pro" in det and "55.00" in det
       and "QA646 Zoom" in lines and "40.00" in lines, (det, lines))
    await pg.click(T("subscriptions-tab-list"))
    await pg.click(T(f"sub-bill-{Z}"))
    await pg.wait_for_url(f"**/procurement/{pr.get('pr_id')}", timeout=60000)
    ok("app: the bill's number opens the request", True)
    await ctx.close()


async def phone_roster(b, errs):
    ctx, pg = await h.app_login(b, "9011", errs)
    await pg.goto(h.BASE + "/director/employee-sales-targets", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("add-store-staff-card"), timeout=180000)
    note, count = await txt(pg, "sales-target-eligibility-note"), await txt(pg, "add-store-staff-count")
    await pg.click(T("add-store-staff-toggle"))
    await pg.wait_for_selector(T("add-store-staff-row-9021"), timeout=30000)
    row, boss = await txt(pg, "add-store-staff-row-9021"), await txt(pg, "add-store-staff-row-9012")
    await pg.locator(T("add-store-staff-card")).scroll_into_view_if_needed()
    await pg.screenshot(path=SHOT + "app_roster.jpg", type="jpeg", quality=45)
    ok("app · Set Targets: the note says Guest Relations staff are on the list; 'Someone from your store missing?' lists the people of the own store who are not — with 'Add to targets', or why not",
       "Guest Relations" in note and "not on the list by job title" in count and CASHIER in row and "CASHIER · HAMDAN" in row and "Add to targets" in row and "added by HR only" in boss
       and not await pg.locator(T("add-store-staff-btn-9012")).count() and not await pg.locator(T("add-store-staff-row-9022")).count(), (note, count, row, boss))
    n0 = await pg.get_by_text(CASHIER, exact=False).count()
    await pg.click(T("add-store-staff-btn-9021"))
    await pg.wait_for_selector(T("add-store-staff-msg"), timeout=60000)
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && e.innerText.includes('Take off'); }", arg=T("add-store-staff-btn-9021"), timeout=60000)
    await pg.wait_for_function("(a) => document.querySelector(a[0]) && document.querySelector(a[0]).innerText.includes(a[1])", arg=[T("est-roster-warning-banner"), "9021"], timeout=120000)
    msg, row = await txt(pg, "add-store-staff-msg"), await txt(pg, "add-store-staff-row-9021")
    n1 = await pg.get_by_text(CASHIER, exact=False).count()
    doc = db.users.find_one({"employee_id": "9021"}, {"_id": 0}) or {}
    ok("app · Set Targets: 'Add to targets' → the person is on the grid below at once (and in the 'added by hand' notice); the button becomes 'Take off'",
       "is on the target list" in msg and "Added by hand by QA-MANAGER (TEST)" in row and n1 > n0 and doc.get("always_include_in_targets") is True, (msg, row, n0, n1))
    await pg.click(T("add-store-staff-btn-9021"))
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && e.innerText.includes('Add to targets'); }", arg=T("add-store-staff-btn-9021"), timeout=60000)
    msg = await txt(pg, "add-store-staff-msg")
    doc = db.users.find_one({"employee_id": "9021"}, {"_id": 0}) or {}
    ok("app · Set Targets: 'Take off' → off the list again", "is off the target list" in msg and doc.get("always_include_in_targets") is False, msg)
    await ctx.close()


async def main():
    from routes import email_service

    async def caught(to, subject, html, *a, **k):
        t.SENT.append((to, subject, html))
        return {"success": True}
    email_service.send_email = caught   # nothing leaves this process
    c0, real0 = t.counters(), t.real_digest()
    t.seed()
    errs = []
    try:
        Ad, St = t.login("9001"), t.login("9011")
        canva = t.J(t.add(Ad, "QA646 Canva Pro", "QA646 Canva Pty Ltd", amount=55, owner_id="9011"))
        zoom = t.J(t.add(Ad, "QA646 Zoom", "QA646 Zoom Video Inc", amount=40, owner_id="9011"))
        r = await t.mail(t.MAIL["9011"], f"Fwd: invoice {canva['number']}", "Your invoice is attached.")
        ok("seeded: an invoice forwarded before the bill exists waits on the subscription", (r or {}).get("status") == "sub_invoice_kept", r)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await portal(b, errs, canva)
                await phone_subscriptions(b, errs, zoom, canva)
                await phone_roster(b, errs)
            finally:
                await b.close()
        _ = St
    finally:
        t.finish(c0)
    ok("no page errors on these screens", not errs, errs[:3])
    ok("left behind: every QA subscription ended, every QA bill cancelled, the test accounts off, the counters put back; nothing real touched",
       t.real_digest() == real0 and t.counters() == c0 and not db.proc_subscriptions.count_documents(t.LIVE_QA) and not db.users.count_documents({"employee_id": {"$in": list(t.FIX)}, "is_active": {"$ne": False}}))
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
