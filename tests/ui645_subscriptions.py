"""pt.645 — the Subscriptions page in the portal: the menu entry, the three figures on top, 'seller not added yet', the New
subscription window ('Subscription' refused as the seller, by itself / one tap), one tap → the month's bill and its link, the bill
carrying its subscription, bills so far, pause / resume / end / show ended, a 'Repeats monthly' bill added to the list, and
'It is a monthly subscription' on a not-a-supplier card of the Suppliers page.
ONLY QA DATA (the t645 + t643 fixtures: made here, ended / cancelled at the end, counters put back).
Run:  python3 /app/tests/ui645_subscriptions.py   (~2 min)."""
import asyncio
import sys
from datetime import datetime, timezone

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t643_supplier_one_card as t3  # noqa: E402
import t645_subscriptions as t  # noqa: E402
import ui641_quote_po_transfer_receipt as h  # noqa: E402

db, ok, FAILS, T, MONTH = t.db, t.ok, t.FAILS, h.T, t.MONTH
MON = t.LABEL.split(" ")[0]
SHOT = "/tmp/ui645_"


async def txt(fr, tid):
    return (await fr.locator(T(tid)).first.inner_text()).replace("\n", " ")


async def gone(fr, tid):
    await fr.locator(T(tid)).first.wait_for(state="detached", timeout=30000)


async def run(b, errs, Ad):
    canva = t.J(t.add(Ad, "QA645 Canva Pro", "QA645 Canva Pty Ltd", amount=55, owner_id="9011", paid_by="company card 4321"))
    gpt = t.J(t.add(Ad, "QA645 ChatGPT Plus", "", mode="auto"))
    C, G = canva["sub_id"], gpt["sub_id"]
    ctx, pg = await h.portal_login(b, "9001", errs)
    await pg.goto(h.BASE + "/api/portal?page=procurement&route=" + h.quote("/subscriptions", safe=""), wait_until="domcontentloaded")
    fr = await h.get_proc_frame(pg, 90000)
    await fr.wait_for_selector(T(f"sub-row-{C}"), timeout=90000)
    menu = pg.locator(T("proc-sub-subscriptions"))
    ok("the portal menu has 'Subscriptions' under Procurement", await menu.count() == 1 and (await menu.inner_text()).strip() == "Subscriptions" and await menu.evaluate("e => e.style.display !== 'none'"))
    run_, due, miss = await txt(fr, "subs-stat-running"), await txt(fr, "subs-stat-due"), await txt(fr, "subs-seller-missing")
    ok("on top: how many run, what they cost every month, how many bills are due; a warning for the one without a seller",
       "RUNNING" in run_.upper() and "133.75" in await txt(fr, "subs-stat-monthly") and f"{MON.upper()} BILLS TO RAISE" in due.upper() and "due now" in due and "no seller yet" in miss, (run_, due, miss))
    r_c, r_g = await txt(fr, f"sub-row-{C}"), await txt(fr, f"sub-row-{G}")
    ok("a one-tap row: what it is, who it is paid to, the amount a month, the bill day, whose it is — and 'Raise <month> bill'",
       "QA645 Canva Pro" in r_c and "paid to QA645 Canva Pty Ltd" in r_c and "55.00" in r_c and "a month · bill day 1" in r_c and "QA-MANAGER (TEST)" in r_c and "paid by company card 4321" in r_c
       and "One tap" in r_c and f"{MON} bill due since" in r_c and f"Raise {MON} bill" in r_c, r_c)
    ok("the row without a seller says so and offers 'Add the seller' — no raise button", "Seller not added yet" in r_g and "No bill is raised until the seller is added" in r_g and "Add the seller" in r_g
       and not await fr.locator(T(f"sub-raise-{G}")).count(), r_g)
    await pg.screenshot(path=SHOT + "page.jpg", type="jpeg", quality=45)

    # the seller is added from the row
    await fr.click(T(f"sub-add-seller-{G}"))
    await fr.wait_for_selector(T("sub-modal"), timeout=30000)
    await fr.fill(T("sub-seller"), "Subscription")
    await fr.click(T("sub-save"))
    await fr.wait_for_selector(T("sub-error"), timeout=30000)
    e1 = await txt(fr, "sub-error")
    await fr.fill(T("sub-seller"), "QA645 OpenAI LLC")
    await fr.click(T("sub-name"))
    await fr.click(T("sub-save"))
    await gone(fr, "sub-modal")
    await fr.wait_for_selector(T(f"sub-raise-{G}"), timeout=30000)
    r_g = await txt(fr, f"sub-row-{G}")
    ok("'Add the seller': 'Subscription' is refused with the reason; with the real company the row is live — 'raises by itself at the next hourly check' + 'Raise now'",
       "is not a supplier" in e1 and "paid to QA645 OpenAI LLC" in r_g and "Raised by itself" in r_g and "raises by itself at the next hourly check" in r_g and "Raise now" in r_g, (e1, r_g))

    # New subscription window
    await fr.click(T("new-subscription-btn"))
    await fr.wait_for_selector(T("sub-modal"), timeout=30000)
    await fr.click(T("sub-save"))
    e2 = await txt(fr, "sub-error")
    await fr.fill(T("sub-name"), "QA645 Zoom")
    await fr.fill(T("sub-seller"), "QA645 Zoom Video Inc")
    await fr.click(T("sub-name"))
    await fr.fill(T("sub-amount"), "40")
    await fr.select_option(T("sub-first-month"), MONTH)
    await fr.click(T("sub-mode-auto"))
    await pg.screenshot(path=SHOT + "modal.jpg", type="jpeg", quality=45)
    await fr.click(T("sub-save"))
    await gone(fr, "sub-modal")
    zoom = db.proc_subscriptions.find_one({"name": "QA645 Zoom", "ended_at": None}, {"_id": 0}) or {}
    Z = zoom.get("sub_id")
    await fr.wait_for_selector(T(f"sub-row-{Z}"), timeout=30000)
    ok("New subscription: nothing typed → asked what it is; filled in and 'By itself' chosen → on the list, in my name, for the Services category",
       "What is the subscription" in e2 and zoom.get("mode") == "auto" and zoom.get("amount_incl_vat") == 40 and zoom.get("first_month") == MONTH and zoom.get("owner", {}).get("employee_id") == "9001"
       and zoom.get("category_id") == "services" and "Raised by itself" in await txt(fr, f"sub-mode-pill-{Z}"), (e2, zoom))

    # one tap
    await fr.click(T(f"sub-raise-{C}"))
    await fr.wait_for_selector(T(f"sub-bill-{C}"), timeout=60000)
    pr = (t.prs(C) or [{}])[0]
    st, toast = await txt(fr, f"sub-state-{C}"), await txt(fr, "toast-success")
    ok("one tap on 'Raise <month> bill' → the bill is raised and the row shows it with its status and the next bill date",
       pr.get("number") and f"{MON} bill {pr['number']}" in st and "Next bill" in st and not await fr.locator(T(f"sub-raise-{C}")).count() and f"{pr['number']} raised" in toast, (st, toast))
    await fr.click(T(f"sub-bills-toggle-{C}"))
    bills = await txt(fr, f"sub-bills-{C}")
    await fr.click(T(f"sub-bill-{C}"))
    await fr.wait_for_selector(T("pr-subscription-badge"), timeout=60000)
    badge, kind = await txt(fr, "pr-subscription-badge"), (await txt(fr, "pr-type-badge")).lower()
    await pg.screenshot(path=SHOT + "bill.jpg", type="jpeg", quality=45)
    await fr.click(T("pr-subscription-badge"))
    await fr.wait_for_selector(T(f"sub-row-{C}"), timeout=60000)
    ok("'bills so far' lists it; its number opens the request — a Bill carrying 'QA645 Canva Pro · SUB-…', which leads back to the list",
       t.LABEL in bills and pr["number"] in bills and "55.00" in bills and badge == f"QA645 Canva Pro · {canva['number']}" and kind == "bill / expense approval", (bills, badge, kind))

    # pause / resume / end / show ended
    await fr.click(T(f"sub-pause-{Z}"))
    await fr.wait_for_selector(T(f"sub-resume-{Z}"), timeout=30000)
    paused = await txt(fr, f"sub-state-{Z}")
    await fr.click(T(f"sub-resume-{Z}"))
    await fr.wait_for_selector(T(f"sub-raise-{Z}"), timeout=30000)
    await fr.click(T(f"sub-end-{Z}"))
    await gone(fr, f"sub-row-{Z}")
    await fr.check(T("subs-show-ended"))
    await fr.wait_for_selector(T(f"sub-reopen-{Z}"), timeout=30000)
    ended = await txt(fr, f"sub-state-{Z}")
    await fr.uncheck(T("subs-show-ended"))
    await gone(fr, f"sub-row-{Z}")
    ok("pause → 'Paused — no bill is raised' with Resume; end (after a confirmation) → off the list, under 'Show ended' as 'Ended …' with Re-open",
       "Paused — no bill is raised" in paused and ended.startswith("Ended ") and (db.proc_subscriptions.find_one({"sub_id": Z}) or {}).get("ended_at"), (paused, ended))

    # a bill ticked 'Repeats monthly'
    rep = await txt(fr, f"subs-repeat-row-{t.REPEAT}")
    await fr.click(T(f"subs-repeat-add-{t.REPEAT}"))
    await fr.wait_for_selector(T("sub-modal"), timeout=30000)
    pre = (await fr.input_value(T("sub-name")), await fr.input_value(T("sub-seller")), await fr.input_value(T("sub-amount")))
    await fr.click(T("sub-save"))
    await gone(fr, "sub-modal")
    await gone(fr, f"subs-repeat-row-{t.REPEAT}")
    ok("a bill ticked 'Repeats monthly' is offered below the list; 'Add to Subscriptions' opens the window filled in from it, and it leaves that card once added",
       "QA645 Radio Spot LLC" in rep and "420.00" in rep and pre == ("QA645 radio spots", "QA645 Radio Spot LLC", "420") and db.proc_subscriptions.count_documents({"name": "QA645 radio spots", "ended_at": None}) == 1, (rep, pre))

    # Suppliers → a card that is not a supplier
    await pg.goto(h.BASE + "/api/portal?page=procurement&route=" + h.quote("/suppliers", safe=""), wait_until="domcontentloaded")
    fr = await h.get_proc_frame(pg, 90000)
    await fr.wait_for_selector(T(f"sup-fake-subscription-{t3.C}"), timeout=90000)
    await fr.click(T(f"sup-fake-subscription-{t3.C}"))
    await fr.wait_for_selector(T("sub-modal"), timeout=60000)
    pre = (await fr.input_value(T("sub-name")), await fr.input_value(T("sub-seller")), await fr.input_value(T("sub-amount")), await fr.input_value(T("sub-notes")))
    await fr.click(T("sub-cancel"))
    ok("Suppliers: a card that is not a supplier has 'It is a monthly subscription' → the New subscription window with the PO's amount and where it came from; the seller is left for the real company",
       pre[0] == "" and pre[1] == "" and pre[2] == "105" and "Was on the supplier card “Online Subscription” (SUP-QA643C) — PO-QA643-SUB" in pre[3], pre)
    await ctx.close()


async def main():
    c0, real0 = t.counters(), t.real_digest()
    seq0 = (db.proc_counters.find_one({"key": f"SUP-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0)
    t.seed()
    t3.seed()
    errs = []
    try:
        Ad = t.login("9001")
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await run(b, errs, Ad)
            finally:
                await b.close()
    finally:
        t.finish(c0)
        t3.finish(seq0)
    ok("no page errors on these screens", not errs, errs[:3])
    ok("left behind: every QA subscription ended, every QA bill cancelled, the counters put back; nothing real touched",
       t.real_digest() == real0 and t.counters() == c0 and not db.proc_subscriptions.count_documents(t.LIVE_QA))
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
