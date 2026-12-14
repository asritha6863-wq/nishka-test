"""pt.648 — on screen, PORTAL · Ticketing Dashboard:
the period bar ('Tickets created' · All time / This month / Last month · Month · From – To) limits the tiles, By Department,
By Store, By Employee and the list; 'Download Excel' saves the list as it is on screen — after the search, the filters and the
period, in its order, every row (not only the 100 shown).
READ ONLY — tickets are only read, nothing is written.  Run:  python3 /app/tests/ui648_ticket_period_excel.py   (~2 min)."""
import asyncio
import calendar
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

from openpyxl import load_workbook
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import ui617_view_as as u  # noqa: E402
import ui641_quote_po_transfer_receipt as h  # noqa: E402
import ui647_tickets_pool_subform as v  # noqa: E402

ok, FAILS, T, txt, shown, count_is, slug = v.ok, v.FAILS, h.T, v.txt, v.shown, v.count_is, v.slug
UAE = timedelta(hours=4)
SHOT = "/tmp/ui648_"
TODAY = (datetime.now(timezone.utc) + UAE).date()


def day(x):
    return (x["created_at"] + UAE).date().isoformat()


def within(rows, a, b):
    return [x for x in rows if (not a or day(x) >= a) and (not b or day(x) <= b)]


def month_range(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{ym}-01", f"{ym}-{calendar.monthrange(y, m)[1]:02d}"


def dmy(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def back(ym, n):
    i = int(ym[:4]) * 12 + int(ym[5:7]) - 1 - n
    return f"{i // 12}-{i % 12 + 1:02d}"


async def num(pg, tid):
    return int(re.search(r"\d+", await txt(pg, tid)).group())


async def period(pg):
    return [await pg.input_value(T(f"tk-period-{k}")) for k in ("month", "from", "to")] + [k for k in ("all", "this", "last") if await pg.get_attribute(T(f"tk-period-{k}"), "aria-pressed") == "true"]


async def counts_match(pg, rows, N):
    """The tiles, By Store, By Department, By Employee and the list all count exactly `rows`."""
    c = len(rows)
    await count_is(pg, f"{c} of {N} tickets" if c != N else f"{N} tickets")
    stores, depts = Counter(x["store"] for x in rows), Counter(x["dept"] for x in rows)
    got_s = {k: int(n) for k, n in await shown(pg, "tk-store-total-")}
    got_d = {k: int(n) for k, n in await shown(pg, "tk-dept-total-")}
    raised = {k: int(n) for k, n in await shown(pg, "tk-raised-total-")}
    people = Counter(str(x["created_by"]) for x in rows if x.get("created_by"))
    top = dict(people.most_common(1))
    done = sum(1 for x in rows if x.get("status") in ("resolved", "closed"))
    return (await num(pg, "tk-stat-total") == c and await num(pg, "tk-stat-done") == done and got_s == {slug(k): n for k, n in stores.items()} and got_d == {slug(k): n for k, n in depts.items()}
            and all(raised.get(slug(k)) == n for k, n in top.items()) and await num(pg, "tk-raised-people") == len(people)), (c, await num(pg, "tk-stat-total"), got_s, dict(stores))


async def download(pg):
    async with pg.expect_download(timeout=90000) as dl:
        await pg.click(T("tk-list-excel"))
    d = await dl.value
    with open(await d.path(), "rb") as f:   # the saved file has no .xlsx ending
        wb = load_workbook(f)
    return d.suggested_filename, [list(r) for r in wb["Tickets"].iter_rows(values_only=True)], dict((a, b) for a, b in wb["About"].iter_rows(values_only=True))


async def main_flow(pg):
    rows = v.tickets()
    N = len(rows)
    await u.go(pg, "ticket-dashboard", T("tk-all-table"))
    await count_is(pg, f"{N} tickets")
    p0, good = await period(pg), await counts_match(pg, rows, N)
    bar = await txt(pg, "tk-period-bar")
    ok("the dashboard opens on 'All time': a period bar ('Tickets created' · All time · This month · Last month · Month · From · To) above the tiles; every ticket is counted",
       p0 == ["", "", "", "all"] and good[0] and "Tickets created" in bar and "All time" in bar and "This month" in bar and "Last month" in bar and await txt(pg, "tk-period-note") == ""
       and await pg.is_enabled(T("tk-list-excel")) and "Download Excel" in await txt(pg, "tk-list-excel"), (p0, good[1], bar))

    months = Counter(day(x)[:7] for x in rows)
    M = next((m for m, c in months.most_common() if c < N), None)
    a, b = month_range(M)
    in_m = within(rows, a, b)
    await pg.fill(T("tk-period-month"), M)
    good = await counts_match(pg, in_m, N)
    cells = await shown(pg, "tk-cell-created-")
    note, p1 = await txt(pg, "tk-period-note"), await period(pg)
    await pg.screenshot(path=SHOT + "month.jpg", type="jpeg", quality=40)
    ok("pick a month → the tiles, By Department, By Store, By Employee and the list count only the tickets created in that month; From / To show its first and last day",
       good[0] and note == f"{len(in_m)} of {N} tickets created {dmy(a)} – {dmy(b)}" and p1[:3] == [M, a, b] and {c[1][3:] for c in cells} == {f"{M[5:7]}/{M[:4]}"} and len(cells) == min(len(in_m), 100), (good[1], note, p1))

    S, cS = Counter(x["store"] for x in in_m).most_common(1)[0]
    await pg.click(T(f"tk-store-row-{slug(S)}"))
    await count_is(pg, f"{cS} of {N} tickets")
    on_screen = [i for i, _x in await shown(pg, "tk-open-")]
    name, sheet, about = await download(pg)
    want = {x["ticket_id"] for x in in_m if x["store"] == S}
    ids = [r[0] for r in sheet[1:]]
    ok("Download Excel → a file with exactly the tickets of the list (that month, that store), in the order on screen; its About sheet says what the list was narrowed to",
       name == f"tickets-{TODAY.isoformat()}.xlsx" and sheet[0][:6] == ["Ticket ID", "Subject", "Type", "Created by", "Employee ID", "Store"] and set(ids) == want and len(ids) == cS and ids[:len(on_screen)] == on_screen
       and {r[5] for r in sheet[1:]} == {S} and all(r[9][3:10] == f"{M[5:7]}/{M[:4]}" for r in sheet[1:]) and about.get("Tickets in this file") == cS
       and about.get("Shown on the dashboard as") == f"Created {dmy(a)} – {dmy(b)} · Store: {S}", (name, len(ids), cS, about))
    await pg.click(T("tk-list-clear"))
    await count_is(pg, f"{len(in_m)} of {N} tickets")
    ok("'Clear' takes the search and the filters off — the period stays", (await period(pg))[:3] == [M, a, b] and await pg.input_value(T("tk-list-store")) == "")

    await pg.click(T("tk-dash-refresh"))
    await pg.wait_for_timeout(2500)
    await pg.wait_for_selector(T("tk-all-table"), timeout=120000)
    good = await counts_match(pg, in_m, N)
    ok("the period survives a refresh of the dashboard", good[0] and (await period(pg))[:3] == [M, a, b], good[1])

    days = sorted({day(x) for x in rows})
    d1, d2 = days[len(days) // 3], days[min(len(days) - 1, len(days) // 3 + 6)]
    await pg.fill(T("tk-period-from"), d1)
    await pg.fill(T("tk-period-to"), d2)
    rng = within(rows, d1, d2)
    good = await counts_match(pg, rng, N)
    p2, note = await period(pg), await txt(pg, "tk-period-note")
    words = f"created on {dmy(d1)}" if d1 == d2 else f"created {dmy(d1)} – {dmy(d2)}"
    ok("From – To: any range of days (the Month box empties, no quick button is lit)", good[0] and p2 == ["", d1, d2] and note == f"{len(rng)} of {N} tickets {words}", (good[1], p2, note))
    await pg.fill(T("tk-period-from"), d2)
    await pg.fill(T("tk-period-to"), d1)
    good = await counts_match(pg, rng, N)
    ok("…typed the wrong way round (From after To) it still means the days in between", good[0], good[1])
    await pg.fill(T("tk-period-from"), d2)
    await pg.fill(T("tk-period-to"), "")
    since = within(rows, d2, "")
    good = await counts_match(pg, since, N)
    note = await txt(pg, "tk-period-note")
    late = next((x for x in since if x["created_at"].date().isoformat() != day(x)), None)   # created after 20:00 UTC = the next day in the UAE
    if late:
        await pg.fill(T("tk-list-search"), late["ticket_id"])
        await pg.wait_for_selector(T(f"tk-cell-created-{late['ticket_id']}"), timeout=20000)
        late_ok = await txt(pg, f"tk-cell-created-{late['ticket_id']}") == dmy(day(late))
        await pg.click(T("tk-list-clear"))
    else:
        late_ok = True
    ok("only From → everything created from that day on; the Created column shows the UAE day", good[0] and note == f"{len(since)} of {N} tickets created from {dmy(d2)}" and late_ok, (good[1], note, late_ok))

    this = TODAY.isoformat()[:7]
    for key, ym in (("this", this), ("last", back(this, 1))):
        fa, fb = month_range(ym)
        await pg.click(T(f"tk-period-{key}"))
        want = within(rows, fa, fb)
        if want:
            good = await counts_match(pg, want, N)
        else:
            await pg.wait_for_selector(T("tk-list-empty"), timeout=20000)
            good = (await num(pg, "tk-stat-total") == 0, "empty")
        ok(f"'{'This' if key == 'this' else 'Last'} month' → {fa[8:]}/{ym[5:7]} to {fb[8:]}/{ym[5:7]}/{ym[:4]}, the button lit", good[0] and await period(pg) == [ym, fa, fb, key], (good[1], await period(pg)))

    await pg.click(T("tk-period-all"))
    await count_is(pg, f"{N} tickets")
    await pg.click(T("tk-sort-id"))
    on_screen = [i for i, _x in await shown(pg, "tk-open-")]
    _name, sheet, about = await download(pg)
    ids = [r[0] for r in sheet[1:]]
    ok("'All time' → every ticket again; sorted by Ticket ID the file holds all of them in that order — not only the 100 on screen",
       await period(pg) == ["", "", "", "all"] and len(ids) == N and set(ids) == {x["ticket_id"] for x in rows} and ids[:len(on_screen)] == on_screen and (N <= 100 or len(on_screen) == 100)
       and about.get("Shown on the dashboard as") == "All tickets" and about.get("Tickets in this file") == N, (len(ids), N, len(on_screen), about))
    await pg.click(T("tk-sort-created"))

    P, cP = Counter(str(x["created_by"]) for x in in_m if x.get("created_by")).most_common(1)[0]
    await pg.fill(T("tk-period-month"), M)
    await pg.select_option(T("tk-list-raised"), P)
    await pg.fill(T("tk-list-search"), "tkt")
    hits = [x["ticket_id"] for x in in_m if str(x.get("created_by")) == P and "tkt" in x["ticket_id"].lower()]
    await count_is(pg, f"{len(hits)} of {N} tickets")
    _name, sheet, about = await download(pg)
    person = sheet[1][3] if len(sheet) > 1 else ""
    ok("period + 'Raised by' + a search word → the file is that narrow list, and says so",
       {r[0] for r in sheet[1:]} == set(hits) and {r[4] for r in sheet[1:]} == {P} and about.get("Shown on the dashboard as") == f"Created {dmy(a)} – {dmy(b)} · Raised by: {person} · Search: “tkt”", (len(sheet) - 1, len(hits), about))
    await pg.click(T("tk-list-clear"))

    empty = next(m for m in (back(min(months), k) for k in range(1, 30)) if m not in months)
    await pg.fill(T("tk-period-month"), empty)
    await pg.wait_for_selector(T("tk-list-empty"), timeout=20000)
    msg = await txt(pg, "tk-list-empty")
    await pg.screenshot(path=SHOT + "empty.jpg", type="jpeg", quality=40)
    ok("a month without tickets: 0 everywhere, 'No tickets in this period', the list says only that period is looked at, nothing to download",
       await num(pg, "tk-stat-total") == 0 and await pg.locator(T("tk-store-none")).count() == 1 and await pg.locator(T("tk-dept-none")).count() == 1 and await pg.locator(T("tk-raised-empty")).count() == 1
       and "press “All time”" in msg and await pg.is_disabled(T("tk-list-excel")) and await txt(pg, "tk-list-count") == f"0 of {N} tickets", msg)
    await pg.click(T("tk-period-all"))
    await count_is(pg, f"{N} tickets")


async def main():
    before = v.db.tickets.count_documents({}), v.db.tickets.find_one({}, {"_id": 0, "updated_at": 1}, sort=[("updated_at", -1)])
    errs = []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        try:
            ctx, pg = await h.portal_login(b, "9001", errs)
            await pg.wait_for_timeout(2500)
            await main_flow(pg)
            await ctx.close()
        finally:
            await b.close()
    ok("no page errors on the dashboard", not errs, errs[:3])
    ok("nothing was written: the tickets are as they were", (v.db.tickets.count_documents({}), v.db.tickets.find_one({}, {"_id": 0, "updated_at": 1}, sort=[("updated_at", -1)])) == before)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
