"""pt.539 UI (T1): loop-in 'My part done' (note required) + Finance wrong-category (cash/card) block.
Needs `_pt536_ui_seed.py` seed. Mutates only TKT-QA536-UI-01. Never submits a ticket."""
import asyncio, sys, re
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/tests")
_src = open("/app/tests/ui_pt538_expo.py").read()
_helpers = _src.split("OUT = []")[0] + "\n" + "\n".join(
    _src[_src.index(f"async def {f}("):].split("\n\n\n")[0] for f in ("body", "tab", "search"))
exec(_helpers)  # reuse login/go/txt helpers (pt538 file runs main() at import)
OUT = []
SS = "/app/tests/pt539_"
TID = "TKT-QA536-UI-01"


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


async def hub_line(pg):
    await go(pg, "/modules/tickets-hub", "text=My Tickets"); await tab(pg, "My Tickets")
    await search(pg, TID); await pg.wait_for_timeout(800)
    sel = T(f"ticket-loop-{TID}")
    t = await txt(pg, sel)
    col = None
    if await pg.locator(sel).count():
        col = await pg.locator(sel + " >> div[dir], " + sel + " div").last.evaluate("e => getComputedStyle(e).color")
    return t, col


async def s_setup(b):
    ctx, pg = await session(b, "9011")
    await go(pg, f"/tickets/{TID}", T("handoff-open"))
    await pg.locator(T("handoff-open")).first.click()
    await pg.locator(T("handoff-person-qa_test-9012")).first.wait_for(timeout=20000)
    await pg.locator(T("handoff-person-qa_test-9012")).first.click()
    await pg.locator(T("handoff-note")).first.fill("please check settlement")
    n0 = len(pg._dlg)
    await pg.locator(T("handoff-send")).first.click(); await pg.wait_for_timeout(4000)
    res("setup alert 'Looped in'", any("Looped in" in d for d in pg._dlg[n0:]), pg._dlg[n0:])
    r = await txt(pg, T("looped-in-9012"))
    res("row looped-in-9012 waiting", "QA test team" in r and "waiting for their answer" in r, r)
    res("handler does NOT see 'My part done'", await pg.locator(T("loop-in-done-open")).count() == 0)
    t, col = await hub_line(pg)
    res("hub card line 'QA-DIRECTOR waiting'", "QA-DIRECTOR waiting" in t, (t, col))
    await ctx.close()


async def s_done(b):
    ctx, pg = await session(b, "9012")
    await go(pg, f"/tickets/{TID}", T("looped-in-list"))
    btn = pg.locator(T("loop-in-done-open"))
    res("9012 sees 'My part done'", await btn.count() > 0 and "My part done" in await btn.first.inner_text())
    await btn.first.click(); await pg.wait_for_timeout(600)
    res("note + cancel + send visible", all([await pg.locator(T(x)).count() > 0 for x in ("loop-in-done-note", "loop-in-done-cancel", "loop-in-done-send")]))
    send = pg.locator(T("loop-in-done-send")).first
    res("send disabled when empty", await send.get_attribute("aria-disabled") == "true", await send.get_attribute("aria-disabled"))
    await pg.locator(T("loop-in-done-note")).first.fill("ok"); await pg.wait_for_timeout(300)
    res("send disabled with 2 chars", await send.get_attribute("aria-disabled") == "true")
    await pg.locator(T("loop-in-done-note")).first.fill("   "); await pg.wait_for_timeout(300)
    res("send disabled with spaces only", await send.get_attribute("aria-disabled") == "true")
    # cancel works
    await pg.locator(T("loop-in-done-cancel")).first.click(); await pg.wait_for_timeout(400)
    res("cancel closes box + button back", await pg.locator(T("loop-in-done-note")).count() == 0 and await pg.locator(T("loop-in-done-open")).count() > 0)
    await pg.locator(T("loop-in-done-open")).first.click(); await pg.wait_for_timeout(400)
    await pg.locator(T("loop-in-done-note")).first.fill("settlement checked, no difference"); await pg.wait_for_timeout(300)
    res("send enabled with real note", await send.get_attribute("aria-disabled") != "true")
    await pg.screenshot(path=SS + "done_box.jpg", quality=40, type="jpeg")
    n0 = len(pg._dlg)
    await send.click(); await pg.wait_for_timeout(4000)
    res("alert 'Thank you'", any("Thank you" in d for d in pg._dlg[n0:]), pg._dlg[n0:])
    r = await txt(pg, T("looped-in-9012"))
    res("row reads 'answered: settlement checked, no difference'", "answered: settlement checked, no difference" in r, r)
    res("'My part done' gone", await pg.locator(T("loop-in-done-open")).count() == 0)
    await pg.screenshot(path=SS + "done_after.jpg", quality=40, type="jpeg")
    # reload persists
    await go(pg, f"/tickets/{TID}", T("looped-in-list")); await pg.wait_for_timeout(1500)
    r = await txt(pg, T("looped-in-9012"))
    res("after reload still answered + no button", "answered:" in r and await pg.locator(T("loop-in-done-open")).count() == 0, r)
    print("errs", pg._errs[:3])
    await ctx.close()


async def s_handler(b):
    ctx, pg = await session(b, "9011")
    await go(pg, f"/tickets/{TID}", T("looped-in-list")); await pg.wait_for_timeout(1500)
    r = await txt(pg, T("looped-in-9012"))
    res("handler row shows answer", "answered: settlement checked, no difference" in r, r)
    green = await pg.evaluate("""() => { const r=document.querySelector('[data-testid="looped-in-9012"]'); if(!r) return null; return [...r.querySelectorAll('*')].map(e=>getComputedStyle(e).color).filter((c,i,a)=>a.indexOf(c)===i) }""")
    print("row colors", green)
    bt = await body(pg)
    res("handler sees internal note in conversation", "settlement checked, no difference" in bt.replace(r, ""), re.findall(r".{0,40}settlement checked.{0,30}", bt)[:3])
    t, col = await hub_line(pg)
    res("hub line 'QA-DIRECTOR answered' green", "QA-DIRECTOR answered" in t and col and "4, 120, 87" in col, (t, col))
    await pg.screenshot(path=SS + "hub_answered.jpg", quality=40, type="jpeg")
    await go(pg, "/notifications", "text=answered", 40000); await pg.wait_for_timeout(1500)
    bt = await body(pg)
    res("notification '✅ QA-DIRECTOR answered · TKT-QA536-UI-01'", "✅ QA-DIRECTOR answered · TKT-QA536-UI-01" in bt, re.findall(r".{0,5}QA-DIRECTOR answered[^\n]*", bt)[:2])
    await ctx.close()


async def s_store(b):
    ctx, pg = await session(b, "9013")
    await go(pg, f"/tickets/{TID}", "text=TKT-QA536-UI-01"); await pg.wait_for_timeout(2500)
    bt = await body(pg)
    res("store does NOT see internal note", "settlement checked, no difference" not in bt, re.findall(r".{0,40}settlement checked.{0,30}", bt)[:2])
    # wrong-category block
    await go(pg, "/tickets/create", T("category-finance"))
    await pg.locator(T("category-finance")).first.click(); await pg.wait_for_timeout(1500)
    inv = pg.get_by_text("Invoice editing request", exact=False).first
    await inv.click(); await pg.wait_for_timeout(2000)
    ta = pg.locator(T("ticket-description-input"))
    if not await ta.count():
        ta = pg.locator("textarea")
    print("desc inputs", await ta.count())
    ta = ta.first
    sub = pg.locator(T("ticket-submit-btn")).first

    async def check(text):
        await ta.fill(""); await ta.type(text, delay=10); await pg.wait_for_timeout(500)
        return await pg.locator(T("ticket-pm-blocked")).count() > 0 and await pg.locator(T("ticket-pm-blocked")).first.is_visible(), await sub.get_attribute("aria-disabled")
    blk, dis = await check("Cash card difference on bill 1234")
    res("'Cash card difference' → banner + submit disabled", blk and dis == "true", (blk, dis, await txt(pg, T("ticket-pm-blocked"))))
    await pg.locator(T("ticket-pm-blocked")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "pm_blocked.jpg", quality=40, type="jpeg")
    bt_txt = await txt(pg, T("ticket-pm-blocked"))
    res("banner text 'Cash / card difference? Use the payment-mode form'", "Cash / card difference? Use the payment-mode form" in bt_txt, bt_txt)
    blk, dis = await check("Difference on bill 1234")
    res("removing words → banner gone + submit enabled", not blk and dis != "true", (blk, dis))
    for t, exp in (("payment mode change for bill", True), ("customer paid card to cash", True), ("card swiping machine error", False),
                   ("cash/card mismatch", True), ("Paymode wrong", False), ("cash collected, card ok", False)):
        blk, dis = await check(t)
        res(f"'{t}' → blocked={exp}", blk == exp and ((dis == "true") == exp), (blk, dis))
    await check("Cash card difference on bill 1234")
    await pg.locator(T("ticket-pm-redirect")).first.click(); await pg.wait_for_timeout(2500)
    bt = await body(pg)
    res("redirect → IT & Hardware 'JewelStep payment-mode correction'", "IT & Hardware" in bt and "JewelStep payment-mode correction" in bt, re.findall(r".{0,30}payment-mode correction.{0,30}", bt)[:2])
    res("banner gone after redirect", await pg.locator(T("ticket-pm-blocked")).count() == 0)
    await pg.screenshot(path=SS + "pm_redirect.jpg", quality=40, type="jpeg")
    print("errs", pg._errs[:3])
    await ctx.close()


async def main():
    only = sys.argv[1].split(",") if len(sys.argv) > 1 else None
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        for name, fn in (("setup", s_setup), ("done", s_done), ("handler", s_handler), ("store", s_store)):
            if only and name not in only:
                continue
            try:
                await fn(b)
            except Exception as e:
                res(f"{name} crashed", False, e)
        await b.close()
    print(f"\n{sum(1 for _, o in OUT if o)}/{len(OUT)} passed")

asyncio.run(main())
