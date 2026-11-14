"""pt.518 UI (T1): Procurement SPA — one-tap WhatsApp send-to-supplier, payment statement (PDF + send), Paid vs unpaid board.
Seed: python3 /app/tests/_pt517_ui_seed.py (ALWAYS --remove afterwards). Run: python3 /app/tests/ui_pt518_portal.py
Only acts on QA PO PO-2099-9516 — never on real POs/payreqs on the board."""
import asyncio, re, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
PO = "f9027e46-5f00-4363-a9a4-4c2d45d36442"
B = "PAYRQ-2026-0003"
PORTAL = f"{BASE_URL}/api/procurement-portal"
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


def T(i):
    return f"[data-testid='{i}']"


async def frame(pg, sel, tries=40):
    for _ in range(tries):
        for f in pg.frames:
            try:
                if await f.locator(sel).count():
                    return f
            except Exception:
                pass
        await pg.wait_for_timeout(1000)
    return None


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(f"{PORTAL}/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(6000)
    return ctx, pg, errs


async def txt(f, sel):
    try:
        return await f.locator(sel).first.inner_text(timeout=5000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"


async def wait_txt(pg, f, sel, needle, secs=25):
    t = ""
    for _ in range(secs):
        t = await txt(f, sel)
        if needle.lower() in t.lower():
            return t
        await pg.wait_for_timeout(1000)
    return t


async def open_po(pg):
    await pg.goto(f"{PORTAL}/purchase-orders/{PO}", wait_until="domcontentloaded")
    return await frame(pg, T("po-payments"))


async def body_has(pg, needle, secs=20):
    for _ in range(secs):
        for f in pg.frames:
            try:
                if needle.lower() in (await f.locator("body").inner_text()).lower():
                    return True
            except Exception:
                pass
        await pg.wait_for_timeout(1000)
    return False


async def m9011(b):
    ctx, pg, errs = await session(b, "9011")
    try:
        f = await open_po(pg)
        res("9011 PO page (po-payments)", f is not None)
        sb = f.locator(T("po-send-supplier-btn"))
        res("send btn enabled", await sb.count() == 1 and await sb.is_enabled(), await sb.get_attribute("title") if await sb.count() else "")
        await sb.click()
        await f.locator(T("po-send-modal")).wait_for(timeout=10000)
        res("po-send-wa-link gone", await f.locator(T("po-send-wa-link")).count() == 0)
        ph = await f.locator(T("po-send-phone")).input_value()
        res("phone prefilled", ph == "971500009516", ph)
        await f.locator(T("po-send-phone")).fill("")
        await pg.wait_for_timeout(300)
        res("wa-send disabled when phone empty", await f.locator(T("po-send-wa-send")).is_disabled())
        await f.locator(T("po-send-phone")).fill("971500009516")
        await pg.wait_for_timeout(300)
        res("wa-send enabled again", await f.locator(T("po-send-wa-send")).is_enabled(), await txt(f, T("po-send-wa-send")))
        await f.locator(T("po-send-wa-send")).click()
        r = await wait_txt(pg, f, T("po-send-result"), "skipped", 40)
        res("result says WhatsApp skipped (QA PO)", "whatsapp skipped (qa po)" in r.lower(), r)
        t = await txt(f, T("po-send-text"))
        res("note mentions your e-mail + confirm through e-mail, no http",
            "your e-mail" in t.lower() and "confirm the order through the e-mail" in t.lower() and "http" not in t.lower(), t)
        await pg.screenshot(path="/app/tests/pt518_portal_send.jpg", quality=40, type="jpeg")
        res("9011 no page errors", not errs, errs[:2])
    except Exception as e:
        res("9011 send flow", False, e)
    await ctx.close()


async def m9001(b):
    ctx, pg, errs = await session(b, "9001")
    try:
        f = await open_po(pg)
        res("9001 PO page", f is not None)
        res("statement block hidden before any payment", await f.locator(T("po-statement")).count() == 0)
        await f.locator(T(f"po-pay-mark-{B}")).click()
        await f.locator(T("po-paid-ref")).wait_for(timeout=10000)
        await f.locator(T("po-paid-ref")).fill("QA518-TT1")
        await f.locator(T("po-paid-confirm")).click()
        st = await wait_txt(pg, f, T(f"po-pay-status-{B}"), "paid", 40)
        res("B paid", "paid" in st.lower() and "to pay" not in st.lower(), st)
        await pg.wait_for_timeout(3000)
        f = await frame(pg, T("po-statement"), 30)
        res("po-statement block appears", f is not None)
        # PDF in new tab
        perrs = []
        try:
            async with pg.context.expect_page(timeout=20000) as pi:
                await f.locator(T("po-statement-pdf")).click()
            np = await pi.value
            np.on("pageerror", lambda e: perrs.append(str(e)))
            await np.wait_for_load_state(timeout=20000)
            await np.wait_for_timeout(2000)
            res("statement PDF opens new tab", True, np.url[:120])
            await np.close()
        except Exception as e:
            res("statement PDF opens new tab", False, e)
        res("no page error after PDF", not errs and not perrs, (errs + perrs)[:2])
        pg.once("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await f.locator(T("po-statement-send")).click()
        ok = await body_has(pg, "Statement e-mailed to qa516-supplier@example.com", 40)
        res("toast statement e-mailed", ok)
        ok2 = await body_has(pg, "WhatsApp skipped (QA PO)", 5)
        res("toast/whatsapp skipped", ok2)
        f = await frame(pg, T("po-statement-last"), 30)
        last = await txt(f, T("po-statement-last")) if f else "<none>"
        res("po-statement-last skipped both", "e-mail skipped (qa po)" in last.lower() and "whatsapp skipped (qa po)" in last.lower(), last)
        await pg.screenshot(path="/app/tests/pt518_portal_statement.jpg", quality=40, type="jpeg")
        # Board
        nav_found = False
        for fr in pg.frames:
            try:
                if await fr.get_by_role("link", name="Paid vs unpaid").count() or await fr.get_by_text("Paid vs unpaid", exact=True).count():
                    nav_found = True
            except Exception:
                pass
        res("nav link 'Paid vs unpaid' (9001)", nav_found)
        await pg.goto(f"{PORTAL}/payments-board", wait_until="domcontentloaded")
        f = await frame(pg, T("board-table"))
        res("board-table", f is not None)
        sups = await f.locator("[data-testid^='board-supplier-']").evaluate_all("e => e.map(x => [x.dataset.testid, x.innerText])")
        idx = next((s[0].split("-")[-1] for s in sups if s[1].strip() == "QA516 Supplier"), None)
        res("QA516 Supplier row", idx is not None, sups)
        bal = await txt(f, T(f"board-balance_due-{idx}"))
        num = float(re.sub(r"[^\d.]", "", bal) or 0)
        res("balance_due > 0", num > 0, bal)
        for k in ("advances", "paid", "balance", "waiting", "invoices"):
            res(f"board-total-{k}", await f.locator(T(f"board-total-{k}")).count() == 1, await txt(f, T(f"board-total-{k}")))
        res("board-totals footer", await f.locator(T("board-totals")).count() == 1, await txt(f, T("board-totals")))
        await f.locator(T(f"board-row-{idx}")).click()
        await f.locator(T("board-po-PO-2099-9516")).wait_for(timeout=10000)
        res("expands board-po-PO-2099-9516", True, await txt(f, T("board-po-PO-2099-9516")))
        await pg.screenshot(path="/app/tests/pt518_portal_board.jpg", quality=40, type="jpeg")
        await f.locator(T("board-po-PO-2099-9516")).click()
        f2 = await frame(pg, T("po-payments"), 20)
        res("click PO row → PO page", f2 is not None, f2.url if f2 else "")
        await pg.goto(f"{PORTAL}/payments-board", wait_until="domcontentloaded")
        f = await frame(pg, T("board-table"))
        await f.locator(T("board-show-all")).click(); await pg.wait_for_timeout(4000)
        a = await f.locator(T("board-table")).count(); e1 = await f.locator(T("board-error")).count()
        await f.locator(T("board-show-open")).click(); await pg.wait_for_timeout(4000)
        o = await f.locator(T("board-table")).count(); e2 = await f.locator(T("board-error")).count()
        res("toggles all/open reload without error", a == 1 and o == 1 and e1 == 0 and e2 == 0, f"{a}{o}{e1}{e2}")
        res("9001 no page errors", not errs, errs[:2])
    except Exception as e:
        res("9001 flow", False, e)
    await ctx.close()


async def m9011_stmt(b):
    ctx, pg, errs = await session(b, "9011")
    try:
        f = await open_po(pg)
        f = await frame(pg, T("po-statement"), 20)
        res("9011 sees po-statement-send", f is not None and await f.locator(T("po-statement-send")).count() == 1)
    except Exception as e:
        res("9011 statement", False, e)
    await ctx.close()


async def m9012(b):
    ctx, pg, errs = await session(b, "9012")
    try:
        await pg.wait_for_timeout(3000)
        nav = 0
        for fr in pg.frames:
            try:
                nav += await fr.get_by_text("Paid vs unpaid", exact=True).count()
            except Exception:
                pass
        await pg.goto(f"{PORTAL}/payments-board", wait_until="domcontentloaded")
        f = await frame(pg, "[data-testid='board-error'], [data-testid='board-table']", 30)
        err = await txt(f, T("board-error")) if f else "<none>"
        tbl = await f.locator(T("board-table")).count() if f else 0
        res("9012 nav hidden or 403", nav == 0 or "<none" not in err, f"nav={nav} err={err} table={tbl}")
        res("9012 board not shown (no table)", tbl == 0, err)
        await pg.screenshot(path="/app/tests/pt518_portal_9012.jpg", quality=40, type="jpeg")
    except Exception as e:
        res("9012 flow", False, e)
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        await m9011(b)
        await m9001(b)
        await m9011_stmt(b)
        await m9012(b)
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} passed")

asyncio.run(main())
