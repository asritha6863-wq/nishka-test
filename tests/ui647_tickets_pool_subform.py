"""pt.647 — on screen.
PORTAL · Ticketing Dashboard: every ticket in the list, counts per store and per employee (tap one → the list shows only those),
search, store / raised-by / handled-by / department filters, sortable columns. · Pool Distribution: 'Guest Relations not in the
store pool' with Add (ticks her in her store — nothing is saved until HR saves).
PHONE APP · Incentive Audit → Pool recipients: HR adds a Guest Relations colleague with a %. · Procurement → Subscriptions:
add one on the phone, edit it, refused without a name / with a placeholder seller.
ONLY QA DATA (the t647 fixtures + subscriptions named 'QA647 …', ended and re-numbered at the end; the SUB counter is put back).
Tickets and real pool lists are only read. Run:  python3 /app/tests/ui647_tickets_pool_subform.py   (~4 min)."""
import asyncio
import re
import sys
from collections import Counter
from datetime import datetime, timezone

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t647_gr_pool_tickets as t  # noqa: E402
import ui617_view_as as u  # noqa: E402
import ui641_quote_po_transfer_receipt as h  # noqa: E402

db, ok, FAILS, T = t.db, t.ok, t.FAILS, h.T
SHOT = "/tmp/ui647_"
QA = {"name": {"$regex": "^QA647"}}


def slug(v):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(v or "")).strip("-") or "none"


def natural(s):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", s)]


def tickets():
    """The dashboard's tickets as the page groups them: store, who raised it, who handles it."""
    rows = list(db.tickets.find({"is_test": {"$ne": True}}, {"_id": 0, "ticket_id": 1, "store_name": 1, "store_id": 1, "created_by": 1, "assigned_to": 1, "status": 1, "pending_approval_by": 1,
                                                            "pending_approval_ids": 1, "department": 1, "routed_to_department": 1, "created_at": 1}))
    for x in rows:
        x["store"] = str(x.get("store_name") or x.get("store_id") or "").strip().upper() or "NO STORE"
        x["dept"] = x.get("department") or x.get("routed_to_department") or "Unassigned"
        hs = [str(x["assigned_to"])] if x.get("assigned_to") else []
        if x.get("status") == "pending_approval":
            hs += [str(i) for i in [x.get("pending_approval_by")] + list(x.get("pending_approval_ids") or []) if i and str(i) not in hs]
        x["handlers"] = list(dict.fromkeys(hs))
    return rows


async def txt(fr, tid):
    return (await fr.locator(T(tid)).first.inner_text()).replace("\n", " ").strip()


async def count_is(pg, text):
    await pg.wait_for_function("(a) => { const e = document.querySelector(a[0]); return e && e.textContent.trim() === a[1]; }", arg=[T("tk-list-count"), text], timeout=20000)


async def shown(pg, prefix):
    return await pg.evaluate("(p) => [...document.querySelectorAll('[data-testid^=\"' + p + '\"]')].map(e => [e.getAttribute('data-testid').slice(p.length), e.textContent.trim()])", prefix)


async def portal_tickets(pg):
    rows = tickets()
    N = len(rows)
    await u.go(pg, "ticket-dashboard", T("tk-all-table"))
    await count_is(pg, f"{N} tickets")
    first = (await shown(pg, "tk-open-"))[0][0]
    newest = max(x["created_at"] for x in rows)
    ok("portal · tickets: the list holds every ticket (it used to stop at the newest 50), newest first, 100 on screen with 'Show 100 more'",
       next(x["created_at"] for x in rows if x["ticket_id"] == first) == newest and len(await shown(pg, "tk-open-")) == min(N, 100) and (N <= 100 or await pg.locator(T("tk-list-more")).count() == 1), (N, first))

    stores = Counter(x["store"] for x in rows)
    S, cS = stores.most_common(1)[0]
    total = await txt(pg, f"tk-store-total-{slug(S)}")
    await pg.click(T(f"tk-store-row-{slug(S)}"))
    await count_is(pg, f"{cS} of {N} tickets")
    cells = await shown(pg, "tk-cell-store-")
    ok("portal · tickets: 'By Store' counts each store's tickets; a tap on a store shows only its tickets in the list (and sets the Store filter)",
       total == str(cS) and len(stores) == await pg.locator(T("tk-store-table") + " tr").count() - 1 and {c[1] for c in cells} == {S} and await pg.input_value(T("tk-list-store")) == S, (total, cS, {c[1] for c in cells}))
    await pg.click(T(f"tk-store-row-{slug(S)}"))
    await count_is(pg, f"{N} tickets")
    ok("…a second tap on the same store shows everything again", await pg.input_value(T("tk-list-store")) == "")

    raised = Counter(str(x["created_by"]) for x in rows if x.get("created_by"))
    P, cP = raised.most_common(1)[0]
    total = await txt(pg, f"tk-raised-total-{slug(P)}")
    await pg.click(T(f"tk-raised-row-{slug(P)}"))
    await count_is(pg, f"{cP} of {N} tickets")
    ids = {i for i, _x in await shown(pg, "tk-open-")}
    mine = {x["ticket_id"] for x in rows if str(x.get("created_by")) == P}
    ok("portal · tickets: 'By Employee · Raised by' counts the tickets each person raised; a tap shows only theirs", total == str(cP) and ids <= mine and len(ids) == min(cP, 100)
       and await pg.input_value(T("tk-list-raised")) == P, (total, cP, len(ids)))
    S2, c2 = Counter(x["store"] for x in rows if str(x.get("created_by")) == P).most_common(1)[0]
    await pg.select_option(T("tk-list-store"), S2)
    await count_is(pg, f"{c2} of {N} tickets")
    ok("…and the filters work together (that person's tickets in one store)", True)
    await pg.click(T("tk-list-clear"))
    await count_is(pg, f"{N} tickets")

    handled = Counter(i for x in rows for i in x["handlers"])
    H, cH = handled.most_common(1)[0]
    total = await txt(pg, f"tk-handler-total-{slug(H)}")
    await pg.select_option(T("tk-list-handler"), H)
    await count_is(pg, f"{cH} of {N} tickets")
    ids = {i for i, _x in await shown(pg, "tk-open-")}
    ok("portal · tickets: 'Handled by' counts and filters by the person it is assigned to — or who must approve it now", total == str(cH) and ids <= {x["ticket_id"] for x in rows if H in x["handlers"]}
       and len(ids) == min(cH, 100) and len(handled) == int(re.search(r"\d+", await txt(pg, "tk-handler-people")).group()), (total, cH, len(handled), await txt(pg, "tk-handler-people")))
    await pg.click(T("tk-list-clear"))
    await pg.fill(T("tk-emp-find"), P)
    await pg.wait_for_function("(sel) => document.querySelectorAll(sel + ' tr').length <= 3", arg=T("tk-raised-table"), timeout=20000)
    found = await pg.locator(T("tk-raised-table") + " tr").count() - 1
    ok("portal · tickets: 'Find an employee' narrows both employee tables to that name or ID", found >= 1 and await pg.locator(T(f"tk-raised-row-{slug(P)}")).count() == 1, found)
    await pg.fill(T("tk-emp-find"), "")

    real = sorted((x["ticket_id"] for x in rows if x["ticket_id"].startswith("TKT-2026-")), key=natural)
    await pg.fill(T("tk-list-search"), "tkt-2026-")
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && / of /.test(e.textContent); }", arg=T("tk-list-count"), timeout=20000)
    got = [i for i, _x in await shown(pg, "tk-open-")]
    focus = await pg.evaluate("document.activeElement && document.activeElement.id")
    await pg.click(T("tk-sort-id"))
    up = [i for i, _x in await shown(pg, "tk-open-")]
    head = await txt(pg, "tk-sort-id")
    await pg.click(T("tk-sort-id"))
    down = [i for i, _x in await shown(pg, "tk-open-")]
    await pg.screenshot(path=SHOT + "tickets_search.jpg", type="jpeg", quality=40)
    ok("portal · tickets: search by ticket number (typing keeps the cursor in the box); a tap on 'Ticket ID' sorts number-wise, a second tap the other way round",
       set(real) <= set(got) and focus == "tk-list-search" and up == sorted(up, key=natural) and down == up[::-1] and len(up) == len(got) and "▲" in head and "▼" in await txt(pg, "tk-sort-id"), (len(real), len(got), up[:4], down[:4], head))
    one = real[-1] if real else rows[0]["ticket_id"]
    await pg.fill(T("tk-list-search"), one[-5:] + " " + next(x["store"] for x in rows if x["ticket_id"] == one).split(" ")[0].lower())
    await pg.wait_for_selector(T(f"tk-open-{one}"), timeout=20000)
    few = len(await shown(pg, "tk-open-"))
    await pg.fill(T("tk-list-search"), "zzqqxx no such ticket")
    await pg.wait_for_selector(T("tk-list-empty"), timeout=20000)
    await count_is(pg, f"0 of {N} tickets")
    ok("…several words narrow it down (number + store); nothing found says so", few >= 1 and few < len(got) + 1)
    await pg.click(T("tk-list-clear"))
    await count_is(pg, f"{N} tickets")
    await pg.click(T("tk-sort-store"))
    a_z = (await shown(pg, "tk-cell-store-"))[0][1]
    D, cD = Counter(x["dept"] for x in rows).most_common(1)[0]
    await pg.click(T(f"tk-dept-row-{slug(D)}"))
    await count_is(pg, f"{cD} of {N} tickets")
    ok("portal · tickets: sort by store (A → Z); a tap on a department in 'By Department' filters the list too", a_z == sorted(stores)[0] and await pg.input_value(T("tk-list-dept")) == D, (a_z, sorted(stores)[0]))
    await pg.locator(T("tk-store-table")).scroll_into_view_if_needed()
    await pg.screenshot(path=SHOT + "tickets_counts.jpg", type="jpeg", quality=40)
    await pg.click(T("tk-list-clear"))


async def portal_pool(pg):
    before = (t.dist().get("store_recipients") or {}).get("HAMDAN")
    await u.go(pg, "incentive-pool", T("pool-gr-missing"))
    note, row = await txt(pg, "pool-gr-missing"), await txt(pg, "pool-gr-row-9024")
    chk = '[data-testid^="pool-chk-store-"][data-testid$="-9024"]'
    was = await pg.is_checked(chk)
    await pg.click(T("pool-gr-add-9024"))
    await pg.wait_for_selector(T("pool-gr-added-9024"), timeout=20000)
    await pg.screenshot(path=SHOT + "pool_portal.jpg", type="jpeg", quality=40)
    ok("portal · Pool Distribution: 'Guest Relations not in the store pool' lists her with her store; Add ticks her in that store and asks for the % — nothing is saved until HR presses Save",
       "Guest Relations not in the store pool" in note and "earn incentive on their own target" in note and t.FIX["9024"][0] in row and "HAMDAN" in row and not was and await pg.is_checked(chk) and await pg.is_visible(chk)
       and "is ticked in HAMDAN" in await txt(pg, "pool-gr-added-9024") and not await pg.locator(T("pool-gr-row-9025")).count() and (t.dist().get("store_recipients") or {}).get("HAMDAN") == before, (note[:200], row, was))


async def phone_pool(b, errs):
    S = t.QA_STORE
    ctx, pg = await h.app_login(b, "9001", errs)
    await pg.goto(h.BASE + "/director/incentive-audit", wait_until="domcontentloaded")
    await pg.locator(T("audit-pool-recipients-btn")).first.wait_for(timeout=180000)
    await pg.click(T("audit-pool-recipients-btn"))
    await pg.wait_for_selector(T(f"audit-pool-missing-{S}-9025"), timeout=120000)
    miss = await txt(pg, f"audit-pool-missing-{S}-9025")
    real_store = await pg.locator(T("audit-pool-missing-HAMDAN-9024")).count()
    await pg.click(T(f"audit-pool-add-{S}-9025"))
    await pg.wait_for_selector(T(f"audit-pool-pct-input-{S}-9025"), timeout=20000)
    new_row, total0 = await txt(pg, f"audit-pool-recip-{S}-9025"), await txt(pg, "audit-pool-edit-total")
    await pg.fill(T(f"audit-pool-pct-input-{S}-9025"), "15")
    total1 = await txt(pg, "audit-pool-edit-total")
    await pg.screenshot(path=SHOT + "pool_app.jpg", type="jpeg", quality=40)
    ok("app · Pool recipients: a store shows its Guest Relations colleague who is 'not in this pool' with Add; Add puts her in the store's list to type her %",
       t.FIX["9025"][0] in miss and "earns on own target, not in this pool" in miss and real_store == 1 and "· new" in new_row and "Total 0.00%" in total0 and "Total 15.00%" in total1
       and t.QA_STORE not in (t.dist().get("store_recipients") or {}), (miss, new_row, total0, total1))
    await pg.click(T(f"audit-pool-save-{S}"))
    await pg.locator(T(f"audit-pool-missing-{S}-9025")).first.wait_for(state="detached", timeout=60000)
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && e.innerText.includes('15%'); }", arg=T(f"audit-pool-recip-{S}-9025"), timeout=60000)
    ok("app · Pool recipients: Save → she is a recipient of that store's pool with her %, and off the 'not in this pool' note",
       (t.dist().get("store_recipients") or {}).get(S) == [{"employee_id": "9025", "pct": 15.0}] and "· new" not in await txt(pg, f"audit-pool-recip-{S}-9025"), (t.dist().get("store_recipients") or {}).get(S))
    await ctx.close()


def sub(name):
    return db.proc_subscriptions.find_one({"name": name, "ended_at": None}, {"_id": 0}) or {}


async def phone_subscription(b, errs):
    ctx, pg = await h.app_login(b, "9011", errs)
    live = db.proc_subscriptions.count_documents({"ended_at": None, "$or": [{"owner.employee_id": "9011"}, {"created_by.employee_id": "9011"}]})
    await pg.goto(h.BASE + "/procurement", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("procurement-subscriptions"), timeout=120000)
    note = await txt(pg, "procurement-subscriptions-note")
    await pg.click(T("procurement-subscriptions"))
    await pg.wait_for_selector(T("subscriptions-add"), timeout=120000)
    await pg.click(T("subscriptions-add"))
    await pg.wait_for_selector(T("sub-form-name"), timeout=120000)
    ok("app: Procurement shows Subscriptions to everyone (with none yet: 'add yours'); the list has an Add button that opens the form", bool(live) or "add yours" in note, note)

    await pg.click(T("sub-form-save"))
    await pg.wait_for_selector(T("sub-form-error"), timeout=20000)
    e1 = await txt(pg, "sub-form-error")
    await pg.fill(T("sub-form-name"), "QA647 Bad")
    await pg.fill(T("sub-form-seller"), "Subscription")
    await pg.fill(T("sub-form-amount"), "10")
    await pg.click(T("sub-form-save"))
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && !e.innerText.includes('What is the subscription'); }", arg=T("sub-form-error"), timeout=30000)
    e2 = await txt(pg, "sub-form-error")
    ok("app · new subscription: no name → asked for it; 'Subscription' as the company it is paid to is refused — nothing is saved", "What is the subscription?" in e1 and len(e2) > 10 and not sub("QA647 Bad"), (e1, e2))

    real = db.proc_suppliers.find_one({"is_active": {"$ne": False}, "name": {"$regex": "^[A-Za-z]{6}"}}, {"_id": 0, "supplier_id": 1, "name": 1}, sort=[("name", 1)])
    hit_ok = True
    if real:   # read only — an existing supplier card is offered while typing
        await pg.fill(T("sub-form-seller"), real["name"][:5].lower())
        await pg.wait_for_selector(T(f"sub-form-seller-hit-{real['supplier_id']}"), timeout=30000)
        await pg.click(T(f"sub-form-seller-hit-{real['supplier_id']}"))
        hit_ok = await pg.input_value(T("sub-form-seller")) == real["name"]
    await pg.fill(T("sub-form-name"), "QA647 Figma")
    await pg.fill(T("sub-form-seller"), "QA647 Figma Inc")
    lab0 = await txt(pg, "sub-form-amount-label")
    await pg.click(T("sub-form-frequency-yearly"))
    lab1 = await txt(pg, "sub-form-amount-label")
    await pg.fill(T("sub-form-amount"), "600")
    await pg.click(T("sub-form-bill-day"))
    await pg.wait_for_timeout(300)
    await pg.click(T("sub-form-bill-day-option-5"), force=True)
    await pg.click(T("sub-form-mode-auto"))
    await pg.click(T("sub-form-on-invoice-raise"))
    await pg.locator(T("sub-form-save")).scroll_into_view_if_needed()
    await pg.screenshot(path=SHOT + "sub_form.jpg", type="jpeg", quality=40)
    await pg.click(T("sub-form-save"))
    await pg.wait_for_function("() => [...document.querySelectorAll('[data-testid^=\"sub-name-\"]')].some(e => e.innerText.includes('QA647 Figma'))", timeout=90000)
    d = sub("QA647 Figma")
    I = d.get("sub_id")
    card = await txt(pg, f"sub-card-{I}")
    ok("app · new subscription: typing offers the supplier cards; a yearly one ('Amount every year'), bill day, raised by itself, forwarded invoice raises the bill → saved in the person's own name and store, and on the list",
       hit_ok and "EVERY MONTH" in lab0.upper() and "EVERY YEAR" in lab1.upper() and d.get("supplier_name") == "QA647 Figma Inc" and d.get("frequency") == "yearly" and d.get("amount_incl_vat") == 600 and d.get("bill_day") == 5
       and d.get("mode") == "auto" and d.get("on_invoice") == "raise" and d.get("branch") == "HAMDAN" and (d.get("owner") or {}).get("employee_id") == "9011" and str(d.get("number", "")).startswith("SUB-")
       and "600.00" in card and "a year" in card and "Yearly" in card and "Bill day 5" in card and "Raised by itself" in card and "Edit" in card, (lab0, lab1, {k: d.get(k) for k in ("frequency", "amount_incl_vat", "bill_day", "mode", "on_invoice", "branch")}, card))

    await pg.click(T(f"sub-edit-{I}"))
    await pg.wait_for_selector(T("sub-form-name"), timeout=120000)
    pre = (await pg.input_value(T("sub-form-name")), await pg.input_value(T("sub-form-seller")), await pg.input_value(T("sub-form-amount")), await txt(pg, "sub-form-amount-label"), await txt(pg, "subscription-form-screen"))
    await pg.fill(T("sub-form-amount"), "650")
    await pg.click(T("sub-form-mode-tap"))
    await pg.click(T("sub-form-save"))
    await pg.wait_for_function("(sel) => { const e = document.querySelector(sel); return e && e.innerText.includes('650.00'); }", arg=T(f"sub-amount-{I}"), timeout=90000)
    d = sub("QA647 Figma")
    card = await txt(pg, f"sub-card-{I}")
    await pg.screenshot(path=SHOT + "sub_list.jpg", type="jpeg", quality=40)
    ok("app · Edit opens the form filled in (its number on top); a new amount and 'One tap' are saved — the rest stays as it was",
       pre[:3] == ("QA647 Figma", "QA647 Figma Inc", "600") and "EVERY YEAR" in pre[3].upper() and "Edit subscription" in pre[4] and d.get("number") in pre[4] and d.get("amount_incl_vat") == 650 and d.get("mode") == "tap"
       and d.get("frequency") == "yearly" and d.get("on_invoice") == "raise" and d.get("bill_day") == 5 and (d.get("history") or [{}])[-1].get("action") == "edited" and "One tap" in card
       and db.proc_subscriptions.count_documents({"name": "QA647 Figma", "ended_at": None}) == 1, (pre[:4], {k: d.get(k) for k in ("amount_incl_vat", "mode", "frequency", "on_invoice")}, card))
    await ctx.close()


def counter():
    return (db.proc_counters.find_one({"key": f"SUB-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0)


def finish_subs(c0):
    now = datetime.now(timezone.utc).isoformat()
    fresh = list(db.proc_subscriptions.find({**QA, "number": {"$not": {"$regex": "^SUB-QA647"}}}, {"_id": 0, "sub_id": 1}).sort("created_at", 1))
    m0 = db.proc_subscriptions.count_documents({"number": {"$regex": "^SUB-QA647"}})
    for i, x in enumerate(fresh, 1):   # ended, out of the way of the next run — never removed
        db.proc_subscriptions.update_one({"sub_id": x["sub_id"]}, {"$set": {"ended_at": now, "is_active": False, "number": f"SUB-QA647-{m0 + i}", "name_lc": f"qa647 old {m0 + i}", "updated_at": now, "qa": "t647"}})
    if c0 is not None and counter() == c0 + len(fresh):   # put back only when nobody else took a number meanwhile
        db.proc_counters.update_one({"key": f"SUB-{datetime.now(timezone.utc).year}"}, {"$set": {"seq": c0}})


async def main():
    real0 = t.real_digest()
    finish_subs(None)
    c0 = counter()
    t.seed()
    errs = []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                ctx, pg = await h.portal_login(b, "9001", errs)
                await pg.wait_for_timeout(2500)
                await portal_tickets(pg)
                await portal_pool(pg)
                await ctx.close()
                await phone_pool(b, errs)
                await phone_subscription(b, errs)
            finally:
                await b.close()
    finally:
        finish_subs(c0)
        t.finish()
    ok("no page errors on these screens", not errs, errs[:3])
    ok("left behind: the QA subscription ended, the test accounts off, the QA store's pool list removed, the counter put back; no ticket, no real pool list, no real person touched",
       t.real_digest() == real0 and counter() == c0 and not db.proc_subscriptions.count_documents({**QA, "ended_at": None}) and t.QA_STORE not in (t.dist().get("store_recipients") or {}))
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
