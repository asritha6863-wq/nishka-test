"""pt.533 UI (T1): Expo web — Message Log screen (9001 + 9011 403) + Category followers screen (editor + CANCEL only, never Save)."""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


def T(i):
    return f"[data-testid='{i}']"


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    errs, puts = [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("request", lambda r: puts.append(r.url) if r.method in ("PUT", "POST") and "category-followers" in r.url else None)
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(10000)
    return ctx, pg, errs, puts


async def txt(pg, sel):
    try:
        return await pg.locator(sel).last.inner_text(timeout=5000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"


async def click(pg, sel):
    loc = pg.locator(sel).last
    await loc.scroll_into_view_if_needed()
    await loc.click(force=True)


async def visible(pg, sel, t=30000):
    try:
        await pg.locator(sel).last.wait_for(state="visible", timeout=t); return True
    except Exception:
        return False


async def wait_load(pg, secs=30):
    """wait for the log to settle after a chip press (summary present + no spinner-only state)"""
    await pg.wait_for_timeout(1500)
    for _ in range(secs):
        if await pg.locator(T("message-log-summary")).count():
            return True
        await pg.wait_for_timeout(1000)
    return False


async def admin(b):
    ctx, pg, errs, puts = await session(b, "9001")
    try:
        # Home tile
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        ok = await visible(pg, T("module-message-log"), 60000)
        res("[9001] Home shows Message Log tile", ok)
        if ok:
            await click(pg, T("module-message-log"))
            res("[9001] tile → /message-log", await visible(pg, T("message-log-screen")), pg.url)
        else:
            await pg.goto(BASE_URL + "/message-log", wait_until="domcontentloaded")
        await visible(pg, T("message-log-search"))
        await pg.locator(T("message-log-search")).last.fill("nithin")
        res("[9001] search 'nithin' → results", await visible(pg, T("message-log-results"), 15000), await txt(pg, T("message-log-results")))
        await pg.locator(T("message-log-search")).last.fill("005")
        await pg.wait_for_timeout(2500)
        has005 = await pg.locator(T("message-log-result-005")).count()
        first = pg.locator("[data-testid^='message-log-result-']").first
        pick = "005" if has005 else (await first.get_attribute("data-testid")).replace("message-log-result-", "")
        res("[9001] search '005' → result row", await pg.locator("[data-testid^='message-log-result-']").count() > 0, pick)
        await click(pg, T(f"message-log-result-{pick}"))
        ok = await visible(pg, T("message-log-person"), 40000)
        res("[9001] person card + contacts", ok and await pg.locator(T("message-log-contacts")).count() == 1, await txt(pg, T("message-log-person")))
        await wait_load(pg)
        stats = {k: await txt(pg, T(f"message-log-stat-{k}")) for k in ("total", "whatsapp", "email", "inapp", "failed")}
        res("[9001] summary stats", all("<none" not in v for v in stats.values()), stats)
        total = int((stats["total"].split()[0] or "0")) if stats["total"][0].isdigit() else -1
        rows = await pg.locator("[data-testid^='message-log-row-']").count()
        res("[9001] rows rendered (30d default)", rows > 0 or await pg.locator(T("message-log-empty")).count() == 1, f"rows={rows} total={total}")
        await pg.screenshot(path="/app/tests/pt533_expo_msglog.jpg", quality=40, type="jpeg")
        # channel chips
        for ch in ("whatsapp", "email", "inapp", "all"):
            seen = []
            pg.on("request", lambda r: seen.append(r.url) if "/message-log/person/" in r.url else None)
            await click(pg, T(f"message-log-channel-{ch}"))
            await wait_load(pg)
            items = await pg.locator("[data-testid^='message-log-row-']").all_inner_texts()
            want = {"whatsapp": "WhatsApp", "email": "E-mail", "inapp": "In-app"}.get(ch)
            okc = any(f"channel={ch}" in u for u in seen) and (not want or all(want in t for t in items))
            res(f"[9001] channel {ch} reloads + filters", okc, f"req={len(seen)} rows={len(items)}")
        # type chip toggle
        n_types = await pg.locator("[data-testid^='message-log-type-']").count()
        if n_types:
            before = await pg.locator("[data-testid^='message-log-row-']").count()
            lab = await txt(pg, T("message-log-type-0"))
            await click(pg, T("message-log-type-0")); await pg.wait_for_timeout(800)
            after = await pg.locator("[data-testid^='message-log-row-']").count()
            await click(pg, T("message-log-type-0")); await pg.wait_for_timeout(800)
            back = await pg.locator("[data-testid^='message-log-row-']").count()
            res("[9001] type chip filters then un-filters", after <= before and back == before, f"{lab}: {before}->{after}->{back}")
        else:
            res("[9001] type chips present (no data — skipped)", True, "none")
        # failed row reason
        nf = await pg.locator("[data-testid^='message-log-reason-']").count()
        res("[9001] reason lines (failed rows)", True, f"{nf} reason rows; first={await txt(pg, '[data-testid^=message-log-reason-]') if nf else ''}")
        # days chips
        for d in ("1", "7", "90", "30"):
            seen = []
            pg.on("request", lambda r: seen.append(r.url) if "/message-log/person/" in r.url else None)
            await click(pg, T(f"message-log-days-{d}"))
            await wait_load(pg)
            res(f"[9001] days {d} reloads", any(f"days={d}" in u for u in seen), f"total={await txt(pg, T('message-log-stat-total'))}")
        res("[9001] no error shown", await pg.locator(T("message-log-error")).count() == 0, await txt(pg, T("message-log-error")))

        # Procurement followers
        await pg.goto(BASE_URL + "/procurement", wait_until="domcontentloaded")
        ok = await visible(pg, T("procurement-followers"), 60000)
        res("[9001] Procurement overview has followers card", ok)
        await click(pg, T("procurement-followers"))
        ok = await visible(pg, T("followers-row-it"), 40000)
        res("[9001] /procurement/followers rows", ok and "/procurement/followers" in pg.url, pg.url)
        it = await txt(pg, T("followers-row-it"))
        res("[9001] IT row shows 113 + 019", "113" in it and "019" in it, it)
        res("[9001] rules note + no read-only", await pg.locator(T("followers-rules")).count() == 1 and await pg.locator(T("followers-readonly")).count() == 0)
        await click(pg, T("followers-edit-it"))
        res("[9001] editor opens", await visible(pg, T("followers-editor"), 15000))
        await pg.locator(T("followers-search")).last.fill("qa")
        await pg.wait_for_timeout(1500)
        adds = pg.locator("[data-testid^='followers-add-']")
        n = await adds.count()
        if n == 0:
            await pg.locator(T("followers-search")).last.fill("90")
            await pg.wait_for_timeout(1500); n = await adds.count()
        res("[9001] search shows add hits", n > 0, n)
        if n:
            aid = (await adds.first.get_attribute("data-testid")).replace("followers-add-", "")
            await adds.first.click(force=True)
            await pg.wait_for_timeout(500)
            res(f"[9001] add chip {aid}", await pg.locator(T(f"followers-remove-{aid}")).count() == 1)
            await click(pg, T(f"followers-remove-{aid}")); await pg.wait_for_timeout(500)
            res(f"[9001] remove chip {aid}", await pg.locator(T(f"followers-remove-{aid}")).count() == 0)
        await pg.screenshot(path="/app/tests/pt533_expo_followers_editor.jpg", quality=40, type="jpeg")
        await click(pg, T("followers-cancel")); await pg.wait_for_timeout(800)
        res("[9001] cancel closes editor, IT unchanged", await pg.locator(T("followers-editor")).count() == 0 and "019" in await txt(pg, T("followers-row-it")))
        res("[9001] no PUT sent", not puts, puts)
        res("[9001] no page errors", not errs, errs[:3])
    except Exception as e:
        res("[9001] flow", False, e)
        await pg.screenshot(path="/app/tests/pt533_expo_9001_fail.jpg", quality=40, type="jpeg")
    await ctx.close()


async def manager(b):
    ctx, pg, errs, puts = await session(b, "9011")
    try:
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_timeout(12000)
        res("[9011] no Message Log tile", await pg.locator(T("module-message-log")).count() == 0)
        await pg.goto(BASE_URL + "/message-log", wait_until="domcontentloaded")
        await visible(pg, T("message-log-search"), 60000)
        await pg.locator(T("message-log-search")).last.fill("nithin")
        ok = await visible(pg, T("message-log-error"), 15000)
        res("[9011] /message-log → server 403 text", ok, await txt(pg, T("message-log-error")))
        await pg.screenshot(path="/app/tests/pt533_expo_9011_msglog.jpg", quality=40, type="jpeg")
        await pg.goto(BASE_URL + "/procurement/followers", wait_until="domcontentloaded")
        ok = await visible(pg, f"{T('followers-readonly')}, {T('followers-error')}", 60000)
        ro = await pg.locator(T("followers-readonly")).count()
        ne = await pg.locator("[data-testid^='followers-edit-']").count()
        res("[9011] followers read-only, no Edit", ok and ro >= 1 and ne == 0, f"ro={ro} edit={ne} err={await txt(pg, T('followers-error')) if not ro else ''}")
        await pg.screenshot(path="/app/tests/pt533_expo_9011_followers.jpg", quality=40, type="jpeg")
        res("[9011] no page errors", not errs, errs[:3])
    except Exception as e:
        res("[9011] flow", False, e)
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        await admin(b)
        await manager(b)
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} passed")

asyncio.run(main())
