"""pt.597 — Expo web UI: Profile → User Manual tutorials (staff 9013 / manager 9011 / admin 9001). Usage: ui597_expo.py staff|manager|admin"""
import asyncio
import os
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
os.makedirs(SS, exist_ok=True)
MODE = sys.argv[1] if len(sys.argv) > 1 else "staff"
R = []
DIALOGS = []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True)
    pg = await ctx.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))

    def on_dialog(d):
        DIALOGS.append(d.message); print("DIALOG:", d.message[:200], flush=True)
        asyncio.ensure_future(d.accept())
    pg.on("dialog", on_dialog)
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=150000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    for _ in range(120):
        await pg.wait_for_timeout(1000)
        if await pg.evaluate("() => Object.keys(localStorage).some(k => /token/i.test(k) && localStorage.getItem(k))") and await pg.locator("input[type=password]").count() == 0:
            break
    await pg.wait_for_timeout(3000)
    print("logged in", eid, pg.url, flush=True)
    return ctx, pg


def tid(t):
    return f'[data-testid="{t}"] >> visible=true'


async def vis(pg, t, timeout=30000):
    try:
        await pg.locator(tid(t)).first.wait_for(state="visible", timeout=timeout); return True
    except Exception:
        return False


async def txt(pg, t):
    loc = pg.locator(tid(t))
    return (await loc.first.inner_text()) if await loc.count() else ""


async def cards(pg):
    return await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tutorial-card-\"]')).map(e => e.getAttribute('data-testid').replace('tutorial-card-',''))")


async def open_list_via_profile(pg):
    await pg.goto(BASE_URL + "/profile", wait_until="domcontentloaded")
    found = await vis(pg, "user-manual-link", 60000)
    ok("profile user-manual-link visible", found)
    if not found:
        return False
    await pg.locator(tid("user-manual-link")).first.scroll_into_view_if_needed()
    n_pages = len(pg.context.pages)
    await pg.locator(tid("user-manual-link")).first.click()
    await pg.wait_for_timeout(3000)
    ok("user manual opens in-app /help/tutorials", "/help/tutorials" in pg.url and len(pg.context.pages) == n_pages, pg.url)
    return await vis(pg, "tutorials-privacy-note", 60000)


async def staff(b, eid, expect):
    ctx, pg = await session(b, eid)
    await pg.evaluate("() => localStorage.removeItem('tutorial_lang')")
    await open_list_via_profile(pg)
    await pg.wait_for_selector('[data-testid^="tutorial-card-"]', timeout=60000)
    ks = await cards(pg)
    ok(f"{eid} list = {expect}", ks == expect, str(ks))
    admins = await pg.locator('[data-testid^="tutorial-admin-"]').count()
    ok(f"{eid} no admin buttons", admins == 0, str(admins))
    ok("privacy note visible", await pg.locator(tid("tutorials-privacy-note")).is_visible())
    await pg.screenshot(path=f"{SS}/t597_{eid}_list_en.jpeg", quality=40)
    if eid != "9013":
        await ctx.close(); return
    en_title = (await txt(pg, "tutorial-card-tickets")).split("\n")
    print("EN card:", en_title[:3])
    titles = {}
    for code in ["ml", "tl", "hi", "en"]:
        await pg.locator(tid(f"tutorial-lang-{code}")).first.click()
        await pg.wait_for_timeout(6000)
        titles[code] = await txt(pg, "tutorial-card-tickets")
        print(code, "->", titles[code].replace("\n", " | ")[:140])
    ok("ml title differs from en", titles["ml"] != titles["en"] and any('\u0d00' <= ch <= '\u0d7f' for ch in titles["ml"]))
    ok("hi title has Devanagari", any('\u0900' <= ch <= '\u097f' for ch in titles["hi"]))
    ok("tl title differs from en", titles["tl"] != titles["en"])
    # remembered
    await pg.locator(tid("tutorial-lang-hi")).first.click(); await pg.wait_for_timeout(4000)
    await pg.goto(BASE_URL + "/help/tutorials", wait_until="domcontentloaded")
    await vis(pg, "tutorial-card-tickets", 60000); await pg.wait_for_timeout(4000)
    t = await txt(pg, "tutorial-card-tickets")
    ok("lang remembered after reopen (hi)", any('\u0900' <= ch <= '\u097f' for ch in t), t[:80])
    await pg.screenshot(path=f"{SS}/t597_9013_list_hi.jpeg", quality=40)
    await pg.locator(tid("tutorial-lang-en")).first.click(); await pg.wait_for_timeout(4000)
    # viewer
    await pg.locator(tid("tutorial-open-tickets")).first.click()
    await pg.wait_for_timeout(3000)
    ok("viewer url", "/help/tutorial/tickets" in pg.url, pg.url)
    ok("viewer step tag", await vis(pg, "tutorial-step-tag", 60000))
    tag = await txt(pg, "tutorial-step-tag")
    ok("STEP 1 OF 11", tag.strip() == "STEP 1 OF 11", tag)
    ok("title/progress/body", bool(await txt(pg, "tutorial-title")) and await pg.locator(tid("tutorial-progress")).count() == 1 and bool(await txt(pg, "tutorial-step-body")))
    bold = await pg.evaluate("() => { const b=document.querySelector('[data-testid=\"tutorial-step-body\"]'); if(!b) return []; return Array.from(b.querySelectorAll('*')).filter(e=>+getComputedStyle(e).fontWeight>=700).map(e=>e.textContent) }")
    print("bold labels step1:", bold)
    async def img_ok():
        await vis(pg, "tutorial-step-image", 30000)
        for _ in range(20):
            r = await pg.evaluate("() => { const w=document.querySelector('[data-testid=\"tutorial-step-image\"]'); if(!w) return null; const i=w.querySelector('img'); if(!i) return {noimg:true, bg: w.innerHTML.slice(0,300)}; return {c:i.complete, w:i.naturalWidth, src:i.src.slice(0,140)} }")
            if r and r.get("w"):
                return r
            await pg.wait_for_timeout(1000)
        return r
    r = await img_ok()
    ok("step 1 image loads", bool(r and r.get("w")), str(r))
    await pg.screenshot(path=f"{SS}/t597_viewer_s1.jpeg", quality=40)
    # watermark + contextmenu
    wm = await pg.evaluate("() => document.body.innerText.includes('9013')")
    ok("watermark employee id on page", wm)
    cm = await pg.evaluate("() => { const e=new MouseEvent('contextmenu',{bubbles:true,cancelable:true}); const t=document.querySelector('[data-testid=\"tutorial-step-body\"]')||document.body; t.dispatchEvent(e); return e.defaultPrevented }")
    ok("right-click prevented", cm)
    s1_title = await txt(pg, "tutorial-step-title")
    await pg.locator(tid("tutorial-next")).first.click(); await pg.wait_for_timeout(1500)
    ok("next -> step 2", (await txt(pg, "tutorial-step-tag")).strip() == "STEP 2 OF 11")
    await pg.locator(tid("tutorial-prev")).first.click(); await pg.wait_for_timeout(1500)
    ok("prev -> step 1", (await txt(pg, "tutorial-step-tag")).strip() == "STEP 1 OF 11" and await txt(pg, "tutorial-step-title") == s1_title)
    # lang in viewer
    await pg.locator(tid("tutorial-lang-ml")).first.click(); await pg.wait_for_timeout(7000)
    ml = await txt(pg, "tutorial-step-title")
    ok("viewer ml changes step text", ml != s1_title and any('\u0d00' <= ch <= '\u0d7f' for ch in ml + await txt(pg, "tutorial-step-body")), ml)
    ok("lang switch keeps step 1", (await txt(pg, "tutorial-step-tag")).strip() == "STEP 1 OF 11")
    await pg.screenshot(path=f"{SS}/t597_viewer_ml.jpeg", quality=40)
    await pg.locator(tid("tutorial-lang-en")).first.click(); await pg.wait_for_timeout(5000)
    broken = []
    for n in range(2, 12):
        await pg.locator(tid("tutorial-next")).first.click(); await pg.wait_for_timeout(1500)
        tg = (await txt(pg, "tutorial-step-tag")).strip()
        mg = await pg.locator(tid("tutorial-step-managers")).count()
        r = await img_ok()
        if not (r and r.get("w")):
            broken.append((n, r))
        print("step", n, tg, "managers" if mg else "", "img", (r or {}).get("w"))
        if n == 8:
            ok("step 8 managers tag", mg > 0)
            await pg.screenshot(path=f"{SS}/t597_viewer_s8.jpeg", quality=40)
    ok("all step images load", not broken, str(broken))
    ok("last step has done", await pg.locator(tid("tutorial-done")).count() == 1 and await pg.locator(tid("tutorial-next")).count() == 0)
    await pg.locator(tid("tutorial-done")).first.click(); await pg.wait_for_timeout(5000)
    ok("done returns to list", "/help/tutorials" in pg.url, pg.url)
    await vis(pg, "tutorial-state-tickets", 60000); await pg.wait_for_timeout(2000)
    st = await txt(pg, "tutorial-state-tickets")
    ok("state pill Finished ✓", "Finished" in st, st)
    await pg.screenshot(path=f"{SS}/t597_list_finished.jpeg", quality=40)
    # FAQ
    await pg.goto(BASE_URL + "/faq", wait_until="domcontentloaded")
    okf = await vis(pg, "faq-tutorials-link", 60000)
    ok("faq-tutorials-link visible", okf)
    if okf:
        await pg.locator(tid("faq-tutorials-link")).first.click(); await pg.wait_for_timeout(4000)
        ok("faq link -> /help/tutorials", "/help/tutorials" in pg.url, pg.url)
    # profile Help Center entry
    await pg.goto(BASE_URL + "/profile", wait_until="domcontentloaded"); await pg.wait_for_timeout(8000)
    hc = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid]')).map(e=>e.getAttribute('data-testid')).filter(t=>/help|faq|manual/i.test(t))")
    print("profile help testids:", hc)
    print("page errors:", pg.errs[:5])
    await ctx.close()


async def admin(b):
    ctx, pg = await session(b, "9001")
    await open_list_via_profile(pg)
    await pg.wait_for_selector('[data-testid^="tutorial-card-"]', timeout=60000)
    ks = await cards(pg)
    print("admin cards", ks)
    missing = [k for k in ks if await pg.locator(tid(f"tutorial-admin-{k}")).count() == 0]
    ok("every card has admin button", not missing and len(ks) == 5, str(missing))
    await pg.locator(tid("tutorial-admin-tickets")).first.click()
    ok("admin sheet opens", await vis(pg, "tutorial-admin-sheet", 20000))
    await pg.wait_for_timeout(3000)
    sheet = pg.locator(tid("tutorial-admin-sheet"))
    ok("sheet lang chips", await sheet.locator('[data-testid^="tutorial-lang-"]').count() == 4)
    await pg.screenshot(path=f"{SS}/t597_admin_sheet.jpeg", quality=40)
    # downloads
    for fmt in ["pdf", "pptx"]:
        n0 = len(ctx.pages); d0 = len(DIALOGS)
        got = None
        try:
            async with pg.expect_download(timeout=60000) as di:
                await pg.locator(tid(f"tutorial-download-{fmt}")).first.click()
            dl = await di.value
            got = f"download {dl.suggested_filename}"
        except Exception as e:
            got = f"no download event ({str(e)[:60]})"
        await pg.wait_for_timeout(2000)
        newp = ctx.pages[n0:] if len(ctx.pages) > n0 else []
        info = got + f" newtabs={[p.url[:120] for p in newp]} dialogs={DIALOGS[d0:]}"
        ok(f"download {fmt} triggers", ("download " in got) or bool(newp), info)
        for p in newp:
            await p.close()
    # send everyone check
    await sheet.locator(tid("tutorial-send-everyone")).click()
    await sheet.locator(tid("tutorial-send-check")).click(); await pg.wait_for_timeout(6000)
    c = await txt(pg, "tutorial-send-check")
    ok("check shows 3 people", "3 people" in c, c)
    # stores
    await sheet.locator(tid("tutorial-send-stores")).click(); await pg.wait_for_timeout(1000)
    stores = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tutorial-store-\"]')).map(e=>e.getAttribute('data-testid'))")
    print("store chips", stores[:20])
    ok("store chips shown", len(stores) > 0)
    dis = await sheet.locator(tid("tutorial-send-btn")).get_attribute("aria-disabled")
    print("send disabled with no store:", dis)
    if stores:
        await pg.locator(tid(stores[0])).first.click(); await pg.wait_for_timeout(500)
        await sheet.locator(tid("tutorial-send-check")).click(); await pg.wait_for_timeout(6000)
        print("store check:", await txt(pg, "tutorial-send-check"))
        await pg.locator(tid(stores[0])).first.click()
    await sheet.locator(tid("tutorial-send-everyone")).click()
    before = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tutorial-sent-\"]')).map(e=>e.getAttribute('data-testid'))")
    await sheet.locator(tid("tutorial-send-note")).fill("TEST_ QA pt597 please ignore")
    d0 = len(DIALOGS)
    await sheet.locator(tid("tutorial-send-btn")).click(); await pg.wait_for_timeout(10000)
    ok("Sent message", any("Sent" in m for m in DIALOGS[d0:]), str(DIALOGS[d0:]))
    after = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tutorial-sent-\"]')).map(e=>e.getAttribute('data-testid'))")
    new = [a for a in after if a not in before]
    ok("new sent row", len(new) == 1, str(new))
    if new:
        sid = new[0].replace("tutorial-sent-", "")
        row = pg.locator(tid(new[0]))
        rt = await row.inner_text()
        ok("row 'x of 3 opened'", " of 3 opened" in rt, rt.replace("\n", " | "))
        await row.locator("div[tabindex], [role=button]").first.click(); await pg.wait_for_timeout(5000)
        rt2 = await row.inner_text()
        ok("tap lists people", rt2.count("·") >= 4 and ("not opened" in rt2 or "step" in rt2 or "finished" in rt2), rt2.replace("\n", " | ")[:400])
        await pg.screenshot(path=f"{SS}/t597_admin_sent.jpeg", quality=40)
        d0 = len(DIALOGS)
        if await pg.locator(tid(f"tutorial-remind-{sid}")).count():
            await pg.locator(tid(f"tutorial-remind-{sid}")).first.click(); await pg.wait_for_timeout(8000)
            ok("remind works", any("Reminder" in m for m in DIALOGS[d0:]) and not any("Could not" in m for m in DIALOGS[d0:]), str(DIALOGS[d0:]))
        else:
            ok("remind button present", False)
        print("SEND_ID", sid)
    await pg.locator(tid("tutorial-admin-close")).first.click(); await pg.wait_for_timeout(1500)
    ok("sheet closes", await pg.locator(tid("tutorial-admin-sheet")).count() == 0)
    print("page errors:", pg.errs[:5])
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        if MODE == "staff":
            await staff(b, "9013", ["tickets", "attendance", "walkins_crm", "incentives"])
        elif MODE == "manager":
            await staff(b, "9011", ["tickets", "attendance", "procurement", "walkins_crm", "incentives"])
        else:
            await admin(b)
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")

asyncio.run(main())
