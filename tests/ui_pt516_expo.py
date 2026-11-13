"""pt.516 UI (T1): Expo web — PO approval chain (9012 approve, 9001 reject), ticket for-whom (ITH016/ITH018), KYC ITH019, mistakes report RBAC.
Run: python3 /app/tests/ui_pt516_expo.py  (PO-QA516-A must be seeded by backend/tests/_pt516_po_seed.py)"""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
OUT = []
SS = "/app/tests/pt516_expo_"


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


def T(id_):
    return f"[data-testid='{id_}']"


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(10000)
    return ctx, pg, errs


async def go(pg, path, wait_sel=None, t=60000):
    await pg.goto(BASE_URL + path, wait_until="domcontentloaded")
    if wait_sel:
        await pg.locator(wait_sel).last.wait_for(state="visible", timeout=t)
    else:
        await pg.wait_for_timeout(6000)


async def click(pg, sel):
    loc = pg.locator(sel).last
    await loc.scroll_into_view_if_needed()
    await loc.click(force=True)


async def txt(pg, sel):
    try:
        return await pg.locator(sel).last.inner_text(timeout=5000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"


async def open_type(pg, code):
    await go(pg, "/tickets/create", T("category-it_hardware"))
    await click(pg, T("category-it_hardware"))
    await pg.locator(T(f"type-{code}")).last.wait_for(state="visible", timeout=30000)
    await click(pg, T(f"type-{code}"))
    await pg.wait_for_timeout(2500)


async def staff(b):
    ctx, pg, errs = await session(b, "9013")
    # --- ITH016 for-whom enforcement
    try:
        await open_type(pg, "ITH016")
        f = await txt(pg, T("ticket-for-field"))
        res("ITH016 picker label 'Staff member concerned'", "staff member concerned" in f.lower(), f)
        res("ITH016 picker has no clear button", await pg.locator(T("ticket-for-clear")).count() == 0)
        await pg.locator(T("ticket-title-input")).last.fill("QA516 UI mistake ticket")
        await pg.locator(T("ticket-description-input")).last.fill("QA516 test — wrong JewelStep entry (UI test, ignore)")
        if await pg.locator(T("ticket-store-HAMDAN")).count():
            await click(pg, T("ticket-store-HAMDAN"))
        await click(pg, T("ticket-submit-btn")); await pg.wait_for_timeout(1500)
        e = await txt(pg, T("ticket-form-error"))
        res("ITH016 blocked without staff", "Pick the staff member this ticket is for" in e, e)
        await pg.locator(T("ticket-for-search")).last.fill("9013"); await pg.wait_for_timeout(3500)
        if await pg.locator(T("ticket-for-opt-9013")).count():
            await click(pg, T("ticket-for-opt-9013")); how = "opt-9013"
        else:
            await click(pg, T("ticket-for-me")); how = "for-me"
        await pg.wait_for_timeout(800)
        ch = await txt(pg, T("ticket-for-chosen"))
        res("ITH016 staff picked (" + how + ")", "QA" in ch or "9013" in ch, ch)
        await click(pg, T("ticket-submit-btn"))
        await pg.get_by_text("Ticket Created!").first.wait_for(timeout=60000)
        res("ITH016 ticket created", True)
        await pg.screenshot(path=SS + "ith016_ok.jpg", quality=40, type="jpeg")
    except Exception as ex:
        res("ITH016 flow", False, ex); await pg.screenshot(path=SS + "ith016_err.jpg", quality=40, type="jpeg")
    # --- ITH018 label + block (no submit)
    try:
        await open_type(pg, "ITH018")
        f = await txt(pg, T("ticket-for-field"))
        res("ITH018 label 'For whom' + Required", "for whom" in f.lower() and "required" in f.lower(), f)
        if await pg.locator(T("ticket-device-laptop")).count():
            await click(pg, T("ticket-device-laptop"))
        await click(pg, T("ticket-submit-btn")); await pg.wait_for_timeout(1500)
        e = await txt(pg, T("ticket-form-error"))
        res("ITH018 blocked without staff", "Pick the staff member" in e, e)
    except Exception as ex:
        res("ITH018 flow", False, ex); await pg.screenshot(path=SS + "ith018_err.jpg", quality=40, type="jpeg")
    # --- ITH019 KYC
    try:
        await open_type(pg, "ITH019")
        await pg.locator(T("kyc-form")).last.wait_for(timeout=20000)
        fl = await txt(pg, T("kyc-flow"))
        res("KYC flow text", "Keerthi" in fl and "Nithin" in fl and "Mansoor" in fl, fl)
        n_pick, n_title, n_desc = [await pg.locator(T(x)).count() for x in ("ticket-for-field", "ticket-title-input", "ticket-description-input")]
        res("KYC: no picker/title/description", (n_pick, n_title, n_desc) == (0, 0, 0), (n_pick, n_title, n_desc))
        await click(pg, T("ticket-submit-btn")); await pg.wait_for_timeout(1200)
        e = await txt(pg, T("ticket-form-error"))
        res("KYC empty -> Purpose, Customer details needed", "Purpose" in e and "Customer details needed" in e, e)
        await pg.locator(T("kyc-date_from")).last.fill("abc")
        await click(pg, T("ticket-submit-btn")); await pg.wait_for_timeout(1200)
        e = await txt(pg, T("ticket-form-error"))
        res("KYC bad date -> DD/MM/YYYY", "DD/MM/YYYY" in e, e)
        await pg.locator(T("kyc-purpose")).last.fill("QA516 campaign test")
        await click(pg, T("kyc-field-name")); await click(pg, T("kyc-field-mobile"))
        await click(pg, T("kyc-store-HAMDAN"))
        if await pg.locator(T("ticket-store-HAMDAN")).count():
            await click(pg, T("ticket-store-HAMDAN"))
        await pg.locator(T("kyc-date_from")).last.fill("01/10/2026")
        await pg.locator(T("kyc-date_to")).last.fill("31/10/2026")
        await pg.screenshot(path=SS + "kyc_filled.jpg", quality=40, type="jpeg")
        await click(pg, T("ticket-submit-btn"))
        await pg.get_by_text("Ticket Created!").first.wait_for(timeout=60000)
        res("KYC ticket created", True)
    except Exception as ex:
        res("KYC flow", False, f"{ex} | err={await txt(pg, T('ticket-form-error'))}"); await pg.screenshot(path=SS + "kyc_err.jpg", quality=40, type="jpeg")
    # --- mistakes RBAC staff
    try:
        await go(pg, "/modules/tickets-hub"); await pg.wait_for_timeout(4000)
        res("9013 hub hides mistakes entry", await pg.locator(T("mistakes-report-entry")).count() == 0)
        await go(pg, "/tickets/mistakes", T("mistakes-error"))
        res("9013 /tickets/mistakes -> error", True, await txt(pg, T("mistakes-error")))
    except Exception as ex:
        res("9013 mistakes RBAC", False, ex); await pg.screenshot(path=SS + "mist13_err.jpg", quality=40, type="jpeg")
    res("9013 no page errors", not errs, errs[:3])
    await ctx.close()


async def po_tab(pg):
    await go(pg, "/procurement", T("procurement-tab-approvals"))
    await click(pg, T("procurement-tab-approvals"))
    await pg.locator(T("po-approvals")).last.wait_for(timeout=60000)
    await pg.locator(T("po-approve-PO-QA516-A")).last.wait_for(timeout=30000)


async def gone(pg, sel, t=60):
    for _ in range(t):
        if await pg.locator(sel).count() == 0:
            return True
        await pg.wait_for_timeout(1000)
    return False


async def mistakes(pg, who, expect_prefix, check_row):
    await go(pg, "/tickets/mistakes", T("mistakes-scope"))
    sc = await txt(pg, T("mistakes-scope"))
    res(f"{who} scope text '{expect_prefix}'", sc.startswith(expect_prefix), sc)
    if check_row:
        rows = await pg.locator("[data-testid^='mistakes-row-toggle-']").count()
        idx = None
        for i in range(rows):
            if "9013" in await txt(pg, T(f"mistakes-row-{i}")) or "QA-STAFF" in (await txt(pg, T(f"mistakes-row-{i}"))).upper():
                idx = i; break
        res(f"{who} 9013 row present", idx is not None, f"idx={idx} row0={await txt(pg, T('mistakes-row-0'))}")
        if idx is not None:
            cnt = await txt(pg, T(f"mistakes-count-{idx}"))
            res(f"{who} 9013 count >=1 (row {idx})", cnt.strip().isdigit() and int(cnt) >= 1, cnt)
            await click(pg, T(f"mistakes-row-toggle-{idx}")); await pg.wait_for_timeout(1000)
            tk = pg.locator("[data-testid^='mistakes-ticket-']").filter(has_text="QA516")
            n = await tk.count()
            res(f"{who} ticket listed under 9013", n >= 1, n)
            for d in (7, 30, 90, 365):
                await click(pg, T(f"mistakes-days-{d}")); await pg.wait_for_timeout(3500)
                ok = await pg.locator(T("mistakes-error")).count() == 0 and await pg.locator(T("mistakes-scope")).count() > 0
                res(f"{who} days-{d} reload", ok, await txt(pg, T("mistakes-scope")))
            if n:
                await click(pg, T("mistakes-days-30")); await pg.wait_for_timeout(3500)
                await click(pg, T(f"mistakes-row-toggle-{idx}")); await pg.wait_for_timeout(1000)
                tk = pg.locator("[data-testid^='mistakes-ticket-']").filter(has_text="QA516")
                tid = (await tk.first.get_attribute("data-testid")).replace("mistakes-ticket-", "")
                await tk.first.click(force=True); await pg.wait_for_timeout(5000)
                res(f"{who} ticket tap -> /tickets/{tid}", f"/tickets/{tid}" in pg.url, pg.url)


async def director(b):
    ctx, pg, errs = await session(b, "9012")
    try:
        await po_tab(pg)
        card = await txt(pg, T("po-approve-PO-QA516-A"))
        res("9012 PO card content", all(x in card for x in ("Checked and Verified by", "QA516 Supplier", "QA516 Display tray", "315")), card)
        pages_before = len(ctx.pages)
        await click(pg, T("po-pdf-btn-PO-QA516-A")); await pg.wait_for_timeout(6000)
        res("9012 PDF open no page error", not errs, f"pages {pages_before}->{len(ctx.pages)} errs={errs[:2]}")
        for p2 in ctx.pages[1:]:
            await p2.close()
        await pg.screenshot(path=SS + "po_9012.jpg", quality=40, type="jpeg")
        await click(pg, T("po-approve-btn-PO-QA516-A"))
        await pg.locator(T("po-approvals-msg")).last.wait_for(timeout=60000)
        res("9012 approve msg", True, await txt(pg, T("po-approvals-msg")))
        res("9012 PO card disappears", await gone(pg, T("po-approve-PO-QA516-A")))
    except Exception as ex:
        res("9012 PO approve", False, ex); await pg.screenshot(path=SS + "po_9012_err.jpg", quality=40, type="jpeg")
    try:
        await go(pg, "/modules/tickets-hub", T("mistakes-report-entry"))
        res("9012 hub shows mistakes entry", True)
        await click(pg, T("mistakes-report-entry")); await pg.wait_for_timeout(4000)
        res("9012 entry -> /tickets/mistakes", "/tickets/mistakes" in pg.url and await pg.locator(T("mistakes-screen")).count() > 0, pg.url)
        await mistakes(pg, "9012", "Your stores (HAMDAN)", True)
        await pg.screenshot(path=SS + "mist_9012.jpg", quality=40, type="jpeg")
    except Exception as ex:
        res("9012 mistakes", False, ex); await pg.screenshot(path=SS + "mist_9012_err.jpg", quality=40, type="jpeg")
    res("9012 no page errors", not errs, errs[:3])
    await ctx.close()


async def admin(b):
    ctx, pg, errs = await session(b, "9001")
    try:
        await po_tab(pg)
        card = await txt(pg, T("po-approve-PO-QA516-A"))
        res("9001 card shows 'your box: Approved by'", "Approved by" in card, card)
        await click(pg, T("po-reject-btn-PO-QA516-A"))
        await pg.locator(T("po-reject-modal")).last.wait_for(timeout=10000)
        dis = await pg.locator(T("po-reject-confirm")).last.get_attribute("aria-disabled")
        await pg.locator(T("po-reject-note")).last.fill("ab")
        dis2 = await pg.locator(T("po-reject-confirm")).last.get_attribute("aria-disabled")
        res("reject confirm disabled (<3 chars)", dis == "true" and dis2 == "true", (dis, dis2))
        await click(pg, T("po-reject-cancel")); await pg.wait_for_timeout(800)
        res("reject cancel closes modal", await pg.locator(T("po-reject-modal")).count() == 0)
        await click(pg, T("po-reject-btn-PO-QA516-A"))
        await pg.locator(T("po-reject-note")).last.fill("QA516 wrong price"); await pg.wait_for_timeout(300)
        res("reject confirm enabled", await pg.locator(T("po-reject-confirm")).last.get_attribute("aria-disabled") != "true")
        await click(pg, T("po-reject-confirm"))
        await pg.locator(T("po-approvals-msg")).last.wait_for(timeout=60000)
        res("9001 reject msg", True, await txt(pg, T("po-approvals-msg")))
        res("9001 PO leaves list", await gone(pg, T("po-approve-PO-QA516-A")))
    except Exception as ex:
        res("9001 PO reject", False, ex); await pg.screenshot(path=SS + "po_9001_err.jpg", quality=40, type="jpeg")
    try:
        await mistakes(pg, "9001", "All stores", False)
    except Exception as ex:
        res("9001 mistakes", False, ex)
    res("9001 no page errors", not errs, errs[:3])
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        for fn in (staff, director, admin):
            await fn(b)
        await b.close()
    print(f"\nRESULT {sum(ok for _, ok in OUT)}/{len(OUT)} passed")


asyncio.run(main())
