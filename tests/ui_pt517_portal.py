"""pt.517 UI (T1): Procurement SPA — PO payments card (ask / approve / reject / mark paid + slip), payreq table, approvals inbox, settings, send-to-supplier note.
Seed: python3 /app/tests/_pt517_ui_seed.py  (ALWAYS --remove afterwards). Run: python3 /app/tests/ui_pt517_portal.py"""
import asyncio, base64, re, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
PO = "e16786a9-5868-4d42-a4f3-be010c5e108b"
PORTAL = f"{BASE_URL}/api/procurement-portal"
OUT = []
SLIP = "/tmp/qa517-slip.png"
open(SLIP, "wb").write(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))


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
    await pg.goto(f"{PORTAL}/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(6000)
    return ctx, pg


async def txt(f, sel):
    try:
        return await f.locator(sel).first.inner_text(timeout=5000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"


async def wait_txt(f, sel, needle, secs=25):
    t = ""
    for _ in range(secs):
        t = await txt(f, sel)
        if needle.lower() in t.lower():
            return t
        await f.page.wait_for_timeout(1000) if hasattr(f, "page") else await asyncio.sleep(1)
    return t


async def open_po(pg):
    await pg.goto(f"{PORTAL}/purchase-orders/{PO}", wait_until="domcontentloaded")
    return await frame(pg, T("po-pay-row-PAYRQ-2026-0001"))


async def m9011(b):
    ctx, pg = await session(b, "9011")
    try:
        f = await open_po(pg)
        res("9011 payments card", f is not None)
        for n in ("0001", "0002", "0003"):
            res(f"row {n} status", True, await txt(f, T(f"po-pay-status-PAYRQ-2026-{n}")))
        s1, s2, s3 = [await txt(f, T(f"po-pay-status-PAYRQ-2026-{n}")) for n in ("0001", "0002", "0003")]
        res("0001/0003 waiting, 0002 approved", "waiting" in s1.lower() and "waiting" in s3.lower() and "approved" in s2.lower(), f"{s1} / {s2} / {s3}")
        res("flow text", True, await txt(f, T("po-pay-flow")))
        sm = [await txt(f, T(x)) for x in ("po-pay-paid", "po-pay-requested", "po-pay-remaining")]
        res("summary 0/207.50/107.50", "207.50" in sm[1] and "107.50" in sm[2] and re.search(r"\b0(\.00)?\b", sm[0]) is not None, sm)
        na = await f.locator("[data-testid^='po-pay-approve-']").count(); nm = await f.locator("[data-testid^='po-pay-mark-']").count()
        res("9011 no Approve / Mark paid", na == 0 and nm == 0, f"approve={na} mark={nm}")
        await pg.screenshot(path="/app/tests/pt517_portal_9011.jpg", quality=40, type="jpeg")
        btn = f.locator(T("po-pay-request-btn"))
        res("Ask for payment btn", await btn.count() == 1, await txt(f, T("po-pay-request-btn")))
        await btn.click()
        await f.locator(T("po-pay-kind")).wait_for(timeout=10000)
        opts = await f.locator(T("po-pay-kind") + " option").evaluate_all("o => o.map(x => x.value)")
        res("kind has no balance", "balance" not in opts, opts)
        res("balance hint shown", await f.locator(T("po-pay-balance-hint")).count() == 1, await txt(f, T("po-pay-balance-hint")))
        await f.locator(T("po-pay-pct")).fill("10")
        await pg.wait_for_timeout(500)
        pv = await txt(f, T("po-pay-preview"))
        res("preview 31.50", "31.50" in pv, pv)
        await f.locator(T("po-pay-send")).click()
        st = await wait_txt(f, T("po-pay-status-PAYRQ-2026-0004"), "waiting", 30)
        body = await f.locator("body").inner_text()
        res("new row 0004 waiting", "waiting" in st.lower(), st)
        res("toast mentions approval", "approv" in body.lower(), "")
    except Exception as e:
        res("9011 flow", False, e)
    await ctx.close()


async def m9001(b):
    ctx, pg = await session(b, "9001")
    try:
        f = await open_po(pg)
        res("9001 card", f is not None)
        await f.locator(T("po-pay-approve-PAYRQ-2026-0004")).click()
        st = await wait_txt(f, T("po-pay-status-PAYRQ-2026-0004"), "approved", 30)
        row = await txt(f, T("po-pay-row-PAYRQ-2026-0004"))
        res("0004 approved", "approved" in st.lower(), st)
        res("row says on behalf", "on behalf" in row.lower(), row)
        # reject 0003
        await f.locator(T("po-pay-reject-PAYRQ-2026-0003")).click()
        await f.locator(T("po-pay-reject-note")).wait_for(timeout=10000)
        res("reject confirm disabled empty", await f.locator(T("po-pay-reject-confirm")).is_disabled())
        await f.locator(T("po-pay-reject-note")).fill("ab")
        res("reject confirm disabled 2 chars", await f.locator(T("po-pay-reject-confirm")).is_disabled())
        await f.locator(T("po-pay-reject-cancel")).click(); await pg.wait_for_timeout(800)
        res("reject cancel closes", await f.locator(T("po-pay-reject-note")).count() == 0)
        await f.locator(T("po-pay-reject-PAYRQ-2026-0003")).click()
        await f.locator(T("po-pay-reject-note")).fill("QA517 wrong amount")
        res("reject confirm enabled", await f.locator(T("po-pay-reject-confirm")).is_enabled())
        await f.locator(T("po-pay-reject-confirm")).click()
        st3 = await wait_txt(f, T("po-pay-status-PAYRQ-2026-0003"), "reject", 30)
        res("0003 rejected", "reject" in st3.lower(), st3)
        res("0003 reason shown", "QA517 wrong amount" in await txt(f, T("po-pay-reason-PAYRQ-2026-0003")), await txt(f, T("po-pay-reason-PAYRQ-2026-0003")))
        # mark paid 0004
        await f.locator(T("po-pay-mark-PAYRQ-2026-0004")).click()
        await f.locator(T("po-paid-ref")).wait_for(timeout=10000)
        res("paid confirm disabled empty ref", await f.locator(T("po-paid-confirm")).is_disabled())
        await f.locator(T("po-paid-ref")).fill("QA517-TT9")
        await f.locator(T("po-paid-slip-input")).set_input_files(SLIP)
        await pg.wait_for_timeout(800)
        res("slip name shown", "qa517-slip" in await txt(f, T("po-paid-slip-name")), await txt(f, T("po-paid-slip-name")))
        await pg.screenshot(path="/app/tests/pt517_portal_paid_modal.jpg", quality=40, type="jpeg")
        await f.locator(T("po-paid-confirm")).click()
        st4 = await wait_txt(f, T("po-pay-status-PAYRQ-2026-0004"), "paid", 40)
        row4 = await txt(f, T("po-pay-row-PAYRQ-2026-0004"))
        res("0004 paid", "paid" in st4.lower() and "to pay" not in st4.lower(), st4)
        res("ref shown", "QA517-TT9" in row4, row4)
        res("slip link", await f.locator(T("po-pay-slip-PAYRQ-2026-0004")).count() == 1, await f.locator(T("po-pay-slip-PAYRQ-2026-0004")).get_attribute("href") if await f.locator(T("po-pay-slip-PAYRQ-2026-0004")).count() else "")
        await pg.wait_for_timeout(6000)
        f = await open_po(pg)
        sup = await wait_txt(f, T("po-pay-supplier-PAYRQ-2026-0004"), "supplier told", 20)
        res("supplier told skipped (QA PO)", "supplier told" in sup.lower() and "skipped" in sup.lower(), sup)
        await pg.screenshot(path="/app/tests/pt517_portal_9001.jpg", quality=40, type="jpeg")
        sm = [await txt(f, T(x)) for x in ("po-pay-paid", "po-pay-requested", "po-pay-remaining")]
        res("summary after", True, sm)
        # send to supplier
        sb = f.locator(T("po-send-supplier-btn"))
        if await sb.count() == 0:
            res("send-to-supplier btn present", False, "not rendered")
        elif await sb.is_disabled():
            res("SKIP send-to-supplier (disabled)", True, await sb.get_attribute("title"))
        else:
            await sb.click()
            await f.locator(T("po-send-wa-link")).wait_for(timeout=10000)
            res("po-send-pdf-link gone", await f.locator(T("po-send-pdf-link")).count() == 0)
            async with pg.context.expect_page(timeout=15000) as pi:
                await f.locator(T("po-send-wa-link")).click()
            try:
                np = await pi.value; await np.close()
            except Exception:
                pass
            t = await wait_txt(f, T("po-send-text"), "mail", 20)
            res("send text short note", "e-mail" in t.lower() and "confirm" in t.lower() and "http" not in t.lower(), t)
        # payreq table
        await pg.goto(f"{PORTAL}/invoices?tab=payments", wait_until="domcontentloaded")
        f = await frame(pg, T("payreq-table"))
        res("payreq table", f is not None)
        if f:
            ids = await f.locator("[data-testid^='payreq-status-']").evaluate_all("e => e.map(x => x.dataset.testid + ':' + x.innerText)")
            res("payreq status column", len(ids) >= 1, ids)
        # settings
        await pg.goto(f"{PORTAL}/settings", wait_until="domcontentloaded")
        f = await frame(pg, T("settings-pay-approvers"))
        res("settings pay approvers", f is not None, await txt(f, T("settings-pay-approvers")) if f else "")
        res("settings payers", f is not None and await f.locator(T("settings-payers")).count() == 1, await txt(f, T("settings-payers")) if f else "")
    except Exception as e:
        res("9001 flow", False, e)
    await ctx.close()


async def m9012(b):
    ctx, pg = await session(b, "9012")
    try:
        await pg.goto(f"{PORTAL}/approvals", wait_until="domcontentloaded")
        f = await frame(pg, T("inbox-pay-approve"))
        t = await txt(f, T("inbox-pay-approve")) if f else ""
        res("9012 inbox-pay-approve lists 0001", "PAYRQ-2026-0001" in t, t)
        res("0003 gone after reject", "PAYRQ-2026-0003" not in t, "")
        await pg.screenshot(path="/app/tests/pt517_portal_9012.jpg", quality=40, type="jpeg")
    except Exception as e:
        res("9012 flow", False, e)
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        await m9011(b)
        await m9001(b)
        await m9012(b)
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} passed")

asyncio.run(main())
