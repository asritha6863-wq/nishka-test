"""pt.519 UI (T1): Expo web — B3 profile photo/initial + signature, HR user-detail 054 / 016, E2 payments board calendar tab. Read-only."""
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


async def txt(pg, sel):
    try:
        return await pg.locator(sel).last.inner_text(timeout=8000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"


async def img_loaded(pg, sel):
    # RN-web Image renders a div with background-image + hidden <img>
    for _ in range(20):
        v = await pg.evaluate(f"""(() => {{const r=[...document.querySelectorAll({sel!r})].pop(); if(!r) return null;
            const i=r.tagName==='IMG'?r:r.querySelector('img'); const bg=getComputedStyle(r.querySelector('div')||r).backgroundImage||'';
            return i ? [i.complete, i.naturalWidth, (i.src||'').slice(0,70)] : ['bg', bg.slice(0,70)]}})()""")
        if v and ((v[0] is True and v[1] > 0) or (v[0] == 'bg' and 'url' in v[1])):
            return True, v
        await pg.wait_for_timeout(1000)
    return False, v


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(10000)
        # Profile
        try:
            await pg.goto(BASE_URL + "/profile", wait_until="domcontentloaded"); await pg.wait_for_timeout(9000)
            await pg.locator(T("signature-card")).last.wait_for(state="attached", timeout=30000)
            res("B3 profile signature card", True, await txt(pg, T("signature-card")))
            await pg.locator(T("signature-card")).last.scroll_into_view_if_needed()
            await pg.screenshot(path="/tmp/pt519_expo_profile.jpg", quality=40, type="jpeg")
        except Exception as e:
            res("B3 profile", False, e)
        for eid in ("054", "016"):
            try:
                await pg.goto(f"{BASE_URL}/hr/user-detail?employee_id={eid}", wait_until="domcontentloaded"); await pg.wait_for_timeout(9000)
                await pg.locator(T("user-detail-employee-id")).last.wait_for(state="visible", timeout=30000)
                t = await txt(pg, T("user-detail-employee-id")); res(f"B3 {eid} Employee ID", f"Employee ID {eid}" in t, t)
                if eid == "054":
                    n = await pg.locator(T("user-detail-photo")).count()
                    ok, v = await img_loaded(pg, T("user-detail-photo")) if n else (False, "no photo node")
                    res("B3 054 photo", ok, v)
                    await pg.screenshot(path="/tmp/pt519_expo_054.jpg", quality=40, type="jpeg")
                else:
                    sc = pg.locator(T("user-detail-signature")).last
                    await sc.wait_for(state="attached", timeout=20000); await sc.scroll_into_view_if_needed(); await pg.wait_for_timeout(3000)
                    ok, v = await img_loaded(pg, f"{T('user-detail-signature')} {T('signature-image')}")
                    res("B3 016 signature image", ok, v)
                    nb = await pg.locator(f"{T('user-detail-signature')} {T('signature-draw-btn')}, {T('user-detail-signature')} {T('signature-upload-btn')}").count()
                    res("B3 016 read-only (no Draw/Upload)", nb == 0, nb)
                    await pg.screenshot(path="/tmp/pt519_expo_016.jpg", quality=40, type="jpeg")
            except Exception as e:
                res(f"B3 user-detail {eid}", False, e)
        # E2 Expo board tabs
        try:
            await pg.goto(BASE_URL + "/procurement/payments-board", wait_until="domcontentloaded"); await pg.wait_for_timeout(9000)
            await pg.locator(T("payments-board-tab-calendar")).last.click(force=True)
            await pg.locator(T("payments-calendar")).last.wait_for(state="visible", timeout=30000)
            t = await txt(pg, T("payments-calendar"))
            res("E2 Expo calendar shows PO-2026-0002", "PO-2026-0002" in t and "PO-2026-0004" in t, t[:250])
            await pg.screenshot(path="/tmp/pt519_expo_cal.jpg", quality=40, type="jpeg")
            await pg.locator(T("payments-board-tab-supplier")).last.click(force=True)
            await pg.locator(T("payments-board-totals")).last.wait_for(state="visible", timeout=30000)
            res("E2 Expo supplier tab back", True)
        except Exception as e:
            res("E2 Expo board tabs", False, e)
        res("no page errors", not errs, errs[:3])
        await b.close()
    print("TOTAL", sum(1 for _, o in OUT if o), "/", len(OUT))

asyncio.run(main())
