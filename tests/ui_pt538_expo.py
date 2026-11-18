"""pt.538 UI (T1): ticket search, Work started tracker, loop-in / hand-over modal, payment-correction block, Finance cash/card
shortcut, portal eng-pm-inform. Needs `_pt536_ui_seed.py` seed. Mutates only TKT-QA536-UI-01 / UI-05."""
import asyncio, sys, re
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
sys.path.insert(0, "/app/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"


def T(i):
    return f"[data-testid='{i}']"


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg._dlg = []
    pg._errs = []
    pg.on("pageerror", lambda e: pg._errs.append(str(e)))

    async def on_dialog(d):
        pg._dlg.append(d.message)
        await d.accept()
    pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(9000)
    return ctx, pg


async def go(pg, path, sel, t=60000):
    await pg.goto(BASE_URL + path, wait_until="domcontentloaded")
    try:
        await pg.locator(sel).first.wait_for(state="visible", timeout=t); return True
    except Exception:
        return False


async def txt(pg, sel):
    try:
        return await pg.locator(sel).first.inner_text(timeout=5000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"

OUT = []
SS = "/app/tests/pt538_"
ONLY = sys.argv[1].split(",") if len(sys.argv) > 1 else None


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


async def body(pg):
    return await pg.locator("body").inner_text()


async def tab(pg, name):
    await pg.get_by_text(name, exact=True).first.click(); await pg.wait_for_timeout(3500)


async def search(pg, q):
    inp = pg.locator(T("ticket-search-input")).first
    await inp.fill(""); await inp.type(q, delay=20); await pg.wait_for_timeout(1200)


async def visible_cards(pg):
    return await pg.evaluate("""() => [...document.querySelectorAll('[data-testid^="ticket-card-"]')].filter(e => e.offsetParent !== null).map(e => e.getAttribute('data-testid').replace('ticket-card-',''))""")


async def s_search(b):
    ctx, pg = await session(b, "9011")
    ok = await go(pg, "/modules/tickets-hub", "text=My Tickets")
    await tab(pg, "My Tickets")
    res("search box on My Tickets", await pg.locator(T("ticket-search-input")).count() > 0)
    await search(pg, "HAMIVF-260777")
    cards = await visible_cards(pg)
    res("invoice search → only UI-09", cards == ["TKT-QA536-UI-09"], cards)
    res("search count '1 match(es) in this list'", "1 match(es) in this list" in await txt(pg, T("ticket-search-count")), await txt(pg, T("ticket-search-count")))
    res("filter chips hidden while searching", not await pg.locator(T("my-tickets-filter")).first.is_visible() if await pg.locator(T("my-tickets-filter")).count() else True)
    await search(pg, "hamdan")
    cards = await visible_cards(pg)
    qa = [c for c in cards if c.startswith("TKT-QA536-UI")]
    res("'hamdan' matches all 9 QA tickets incl. closed UI-04", len(qa) == 9 and "TKT-QA536-UI-04" in qa, (len(qa), qa))
    await search(pg, "zzzz")
    res("'zzzz' → ticket-search-empty", await pg.locator(T("ticket-search-empty")).first.is_visible(), await txt(pg, T("ticket-search-empty")))
    await pg.locator(T("ticket-search-clear")).first.click(); await pg.wait_for_timeout(1200)
    f = pg.locator(T("my-tickets-filter")).first
    res("clear restores filter chips", await f.is_visible() and await pg.locator(T("ticket-search-input")).first.input_value() == "")
    active_bg = await pg.locator(T("my-tickets-filter-active")).first.evaluate("e => getComputedStyle(e).backgroundColor")
    pend_bg = await pg.locator(T("my-tickets-filter-pending")).first.evaluate("e => getComputedStyle(e).backgroundColor")
    res("'To work on' selected after clear", active_bg != pend_bg, (active_bg, pend_bg))
    await pg.screenshot(path=SS + "search.jpg", quality=40, type="jpeg")
    for name in ("IT Queue", "All Tickets"):
        try:
            await tab(pg, name)
            n = await pg.locator(T("ticket-search-input")).count()
            vis = n and await pg.locator(T("ticket-search-input")).last.is_visible()
            await pg.locator(T("ticket-search-input")).last.fill("HAMIVF-260777"); await pg.wait_for_timeout(1500)
            cards = await visible_cards(pg)
            res(f"search box on {name} finds UI-09", vis and cards == ["TKT-QA536-UI-09"], cards)
        except Exception as e:
            res(f"search box on {name}", False, e)
    await ctx.close()


async def s_handler(b):
    ctx, pg = await session(b, "9011")
    # timeline before / after start
    await go(pg, "/tickets/TKT-QA536-UI-01", T("ticket-timeline"))
    if await pg.locator(T("ticket-timeline-toggle")).count():
        await pg.locator(T("ticket-timeline-toggle")).first.click(); await pg.wait_for_timeout(800)
    st = await txt(pg, T("ticket-timeline-step-started"))
    res("before start: step 'Waiting to start'", "Waiting to start" in st, st)
    await pg.locator(T("start-ticket-btn")).first.click(); await pg.wait_for_timeout(4000)
    print("dialogs", pg._dlg)
    await go(pg, "/tickets/TKT-QA536-UI-01", T("ticket-timeline")); await pg.wait_for_timeout(1500)
    if await pg.locator(T("ticket-timeline-step-started")).count() == 0 or not await pg.locator(T("ticket-timeline-step-started")).first.is_visible():
        await pg.locator(T("ticket-timeline-toggle")).first.click(); await pg.wait_for_timeout(800)
    st = await txt(pg, T("ticket-timeline-step-started"))
    res("after start: 'Work started' + time + 'Working on it'", "Work started" in st and "Working on it" in st and re.search(r"\d{1,2}:\d{2}", st), st)
    sen = await txt(pg, T("ticket-timeline-sentence"))
    res("sentence starts 'Now: Work started'", sen.strip().startswith("Now: Work started"), sen)
    await pg.screenshot(path=SS + "timeline.jpg", quality=40, type="jpeg")
    # loop in 9012
    await pg.locator(T("handoff-open")).first.click()
    await pg.locator(T("handoff-dept-qa_test")).first.wait_for(timeout=20000)
    own = pg.locator(T("handoff-person-qa_test-9011")).first
    res("owner chip '· has it' + disabled", "has it" in await own.inner_text() and (await own.get_attribute("aria-disabled")) == "true", await own.inner_text())
    await pg.locator(T("handoff-person-qa_test-9012")).first.click()
    await pg.locator(T("handoff-note")).first.fill("TEST_ pls check the payment")
    sendt = await txt(pg, T("handoff-send"))
    res("send label 'Loop in QA-DIRECTOR'", "Loop in QA-DIRECTOR" in sendt, sendt)
    await pg.screenshot(path=SS + "loopin_modal.jpg", quality=40, type="jpeg")
    n0 = len(pg._dlg)
    await pg.locator(T("handoff-send")).first.click(); await pg.wait_for_timeout(4000)
    res("alert 'Looped in'", any("Looped in" in d for d in pg._dlg[n0:]), pg._dlg[n0:])
    lst = await txt(pg, T("looped-in-list"))
    res("looped-in-list 'QA-DIRECTOR (QA test team)'", "QA-DIRECTOR" in lst and "QA test team" in lst, lst)
    bt = await body(pg)
    res("still assigned to QA-MANAGER (start btn gone/working)", "QA-MANAGER" in bt, "")
    if await pg.locator(T("handoff-modal")).count() and await pg.locator(T("handoff-modal")).first.is_visible():
        res("modal closed after send", False)
    await pg.locator(T("handoff-open")).first.click()
    await pg.locator(T("handoff-person-qa_test-9012")).first.wait_for(timeout=20000)
    c = pg.locator(T("handoff-person-qa_test-9012")).first
    res("re-open: 9012 '· looped in' + disabled", "looped in" in await c.inner_text() and (await c.get_attribute("aria-disabled")) == "true", await c.inner_text())
    await pg.locator(T("handoff-close")).first.click(); await pg.wait_for_timeout(800)
    # payment correction
    await go(pg, "/tickets/TKT-QA536-UI-09", T("handoff-open"))
    await pg.locator(T("handoff-open")).first.click()
    await pg.locator(T("handoff-mode-hand-over")).first.wait_for(timeout=20000)
    ho = pg.locator(T("handoff-mode-hand-over")).first
    t = await ho.inner_text()
    res("UI-09 hand-over disabled + fixed-owner text", (await ho.get_attribute("aria-disabled")) == "true" and "Payment-mode corrections stay with their fixed IT owner" in t, t)
    await pg.locator(T("handoff-person-qa_test-9012")).first.click(); await pg.wait_for_timeout(300)
    res("UI-09 loop-in still possible", "Loop in QA-DIRECTOR" in await txt(pg, T("handoff-send")))
    await pg.screenshot(path=SS + "pm_modal.jpg", quality=40, type="jpeg")
    await pg.locator(T("handoff-close")).first.click()
    # hand over UI-05
    await go(pg, "/tickets/TKT-QA536-UI-05", T("handoff-open"))
    res("UI-05 start btn visible before hand-over", await pg.locator(T("start-ticket-btn")).count() > 0)
    await pg.locator(T("handoff-open")).first.click()
    await pg.locator(T("handoff-mode-hand-over")).first.wait_for(timeout=20000)
    await pg.locator(T("handoff-mode-hand-over")).first.click()
    await pg.locator(T("handoff-person-qa_test-9012")).first.click(); await pg.wait_for_timeout(300)
    sendt = await txt(pg, T("handoff-send"))
    res("send label 'Hand over to QA-DIRECTOR'", "Hand over to QA-DIRECTOR" in sendt, sendt)
    n0 = len(pg._dlg)
    await pg.locator(T("handoff-send")).first.click(); await pg.wait_for_timeout(4500)
    res("alert 'Handed over'", any("Handed over" in d for d in pg._dlg[n0:]), pg._dlg[n0:])
    await go(pg, "/tickets/TKT-QA536-UI-05", T("handoff-open")); await pg.wait_for_timeout(2000)
    bt = await body(pg)
    res("UI-05 now assigned to QA-DIRECTOR", "QA-DIRECTOR" in bt, re.findall(r".{0,40}QA-DIRECTOR.{0,20}", bt)[:3])
    res("9011 no longer sees Start Work on UI-05", await pg.locator(T("start-ticket-btn")).count() == 0)
    await pg.screenshot(path=SS + "handed.jpg", quality=40, type="jpeg")
    print("errs", pg._errs[:3])
    await ctx.close()


async def s_target(b):
    ctx, pg = await session(b, "9012")
    await go(pg, "/modules/tickets-hub", "text=My Tickets"); await tab(pg, "My Tickets")
    await search(pg, "TKT-QA536-UI-01")
    cards = await visible_cards(pg)
    res("9012 My Tickets lists UI-01 (looped in)", "TKT-QA536-UI-01" in cards, cards)
    await go(pg, "/tickets/TKT-QA536-UI-05", T("start-ticket-btn"), 40000)
    res("9012 sees Start Work on UI-05", await pg.locator(T("start-ticket-btn")).count() > 0)
    await ctx.close()


async def s_store(b):
    ctx, pg = await session(b, "9013")
    await go(pg, "/notifications", "text=Your ticket moved", 40000); await pg.wait_for_timeout(2000)
    bt = await body(pg)
    m = re.findall(r"Your ticket moved · TKT-QA536-UI-05[^\n]*\n?[^\n]*", bt)
    res("store notification 'Your ticket moved · TKT-QA536-UI-05'", bool(m) and "QA-DIRECTOR" in bt, m[:1] + re.findall(r"now with[^\n]*", bt)[:1])
    await go(pg, "/tickets/create", T("category-finance"))
    await pg.locator(T("category-finance")).first.click(); await pg.wait_for_timeout(1500)
    c = pg.locator(T("type-finance-cash-card-difference")).first
    t = await c.inner_text()
    first = await pg.evaluate("""() => { const e=[...document.querySelectorAll('[data-testid^="type-"]')].filter(x=>x.offsetParent!==null); return e.length? e[0].getAttribute('data-testid'):null }""")
    res("finance first card = cash/card difference", first == "type-finance-cash-card-difference" and "Cash / card difference (wrong payment mode)" in t and "Handled by IT in JewelStep · Finance kept informed" in t, (first, t))
    await pg.screenshot(path=SS + "finance_types.jpg", quality=40, type="jpeg")
    await c.click(); await pg.wait_for_timeout(2500)
    bt = await body(pg)
    res("jumps to step 3: IT & Hardware + JewelStep payment-mode correction form", "IT & Hardware" in bt and "JewelStep payment-mode correction" in bt, re.findall(r".{0,30}payment-mode correction.{0,30}", bt)[:2])
    await pg.screenshot(path=SS + "pm_form.jpg", quality=40, type="jpeg")
    await ctx.close()


async def s_portal(b):
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080}); pg = await ctx.new_page()
    pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
    await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_selector("#login-emp-id", timeout=60000)
    await pg.fill("#login-emp-id", "9001"); await pg.fill("#login-pwd", QA_PWD); await pg.evaluate("portalLogin()")
    await pg.wait_for_timeout(8000)
    await pg.get_by_text("Ticket Routing Settings", exact=True).first.click(); await pg.wait_for_timeout(7000)
    inp = pg.locator(T("eng-pm-inform"))
    if await inp.count():
        await inp.first.scroll_into_view_if_needed()
        row = await txt(pg, T("eng-pm-row"))
        v = await inp.first.input_value()
        res("portal eng-pm-inform shows 081 + label", "081" in v and "Kept informed of each one (ids, comma)" in row, (v, row[:200]))
        await pg.screenshot(path=SS + "portal.jpg", quality=40, type="jpeg")
    else:
        res("portal eng-pm-inform present", False, "not found")
        await pg.screenshot(path=SS + "portal_fail.jpg", quality=40, type="jpeg")
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        for name, fn in (("search", s_search), ("handler", s_handler), ("target", s_target), ("store", s_store), ("portal", s_portal)):
            if ONLY and name not in ONLY:
                continue
            try:
                await fn(b)
            except Exception as e:
                res(f"{name} crashed", False, e)
        await b.close()
    print(f"\n{sum(1 for _, o in OUT if o)}/{len(OUT)} passed")

asyncio.run(main())
