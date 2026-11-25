"""pt.599 — Expo web /hr/scheme-incentives Upload tab: check card → Cancel. Never saves (non-preview upload POSTs aborted)."""
import asyncio
import datetime as dt
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
F = "/app/.qa_tmp/QA599_scheme_check.xlsx"
R = []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


def tid(t):
    return f'[data-testid="{t}"] >> visible=true'


async def main():
    today = (dt.datetime.utcnow() + dt.timedelta(hours=4)).date()
    T, Y = today.strftime("%d/%m/%Y"), (today - dt.timedelta(days=1)).strftime("%d/%m/%Y")
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        pg = await ctx.new_page()
        errs, ups, blocked = [], [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: (print("DIALOG:", d.message[:200]), asyncio.ensure_future(d.dismiss())))
        async def guard(route):
            r = route.request
            if r.method == "POST" and "/upload" in r.url:
                ups.append(r.url)
                if "preview=true" not in r.url:
                    blocked.append(r.url); print("BLOCKED", r.url); return await route.abort()
            return await route.continue_()
        await ctx.route("**/api/**", guard)
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=150000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        for _ in range(120):
            await pg.wait_for_timeout(1000)
            if await pg.evaluate("() => Object.keys(localStorage).some(k => /token/i.test(k) && localStorage.getItem(k))") and await pg.locator("input[type=password]").count() == 0:
                break
        await pg.wait_for_timeout(3000)
        await pg.goto(BASE_URL + "/hr/scheme-incentives", wait_until="domcontentloaded")
        await pg.get_by_text("Upload", exact=True).first.wait_for(state="visible", timeout=120000)
        await pg.wait_for_timeout(2000)
        tabs = pg.get_by_text("Upload", exact=True)
        n = await tabs.count()
        for i in range(n):
            if await tabs.nth(i).is_visible():
                await tabs.nth(i).click(); break
        await pg.wait_for_selector("#file-upload", state="attached", timeout=60000)
        ok("Select & Check File label", await pg.get_by_text("Select & Check File").count() >= 1)
        await pg.set_input_files("#file-upload", F)
        await pg.locator(tid("scheme-check")).first.wait_for(state="visible", timeout=90000)
        g = lambda k: pg.locator(tid(k)).first.inner_text()
        newest, asof, prev = await g("scheme-check-newest"), await g("scheme-check-asof"), await g("scheme-check-prev")
        warn = await g("scheme-check-warnings") if await pg.locator(tid("scheme-check-warnings")).count() else ""
        card = await g("scheme-check")
        print("newest:", newest, "| asof:", asof, "| prev:", prev, "| warn:", warn)
        print("CARD:", card.replace("\n", " | "))
        ok("newest = today", T in newest, newest)
        ok("asof = yesterday", Y in asof, asof)
        ok("prev shown", bool(prev.strip()), prev)
        ok("warning about upload day", T in warn and Y in warn, warn)
        ok("save + cancel", await pg.locator(tid("scheme-check-save")).count() >= 1 and await pg.locator(tid("scheme-check-cancel")).count() >= 1)
        ok("button now 'Pick another file'", await pg.get_by_text("Pick another file").count() >= 1)
        await pg.locator(tid("scheme-check")).first.scroll_into_view_if_needed()
        await pg.screenshot(path=f"{SS}/t599_expo_check.jpeg", quality=40)
        await pg.locator(tid("scheme-check-cancel")).first.click(); await pg.wait_for_timeout(800)
        ok("card gone after cancel", await pg.locator(tid("scheme-check")).count() == 0)
        ok("label back to Select & Check File", await pg.get_by_text("Select & Check File").count() >= 1)
        ok("only preview POSTs", not blocked and ups and all("preview=true" in u for u in ups), str(ups))
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")


asyncio.run(main())
