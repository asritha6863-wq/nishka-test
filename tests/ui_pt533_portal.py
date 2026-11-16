"""pt.533 UI (T1): Procurement SPA Settings → Category followers card. Opens editor + CANCEL only (never Save)."""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
PORTAL = f"{BASE_URL}/api/procurement-portal"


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
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        saves = []
        for eid in ("9001", "9011"):
            ctx, pg = await session(b, eid)
            pg.on("request", lambda r: saves.append(r.url) if r.method == "PUT" and "category-followers" in r.url else None)
            await pg.goto(f"{PORTAL}/settings", wait_until="domcontentloaded")
            f = await frame(pg, f'{T("settings-followers-row-it")}, {T("settings-limited")}', tries=60)
            if f and eid == "9011" and await f.locator(T("settings-limited")).count():
                res("[9011] settings 403 → limited view (no followers card; expected — no procurement settings access)", await f.locator(T("settings-followers")).count() == 0, await f.locator(T("settings-limited")).inner_text())
                await ctx.close(); continue
            res(f"[{eid}] followers card rendered", f is not None)
            if not f:
                await pg.screenshot(path=f"/app/tests/pt533_portal_{eid}_fail.jpg", quality=40, type="jpeg"); await ctx.close(); continue
            it = await f.locator(T("settings-followers-list-it")).inner_text()
            res(f"[{eid}] IT list shows 113 + 019", "113" in it and "019" in it, it)
            gold = await f.locator(T("settings-followers-list-gold_stock")).inner_text() if await f.locator(T("settings-followers-list-gold_stock")).count() else ""
            res(f"[{eid}] Gold list shows 006/114/058", all(x in gold for x in ("006", "114", "058")), gold)
            n_edit = await f.locator("[data-testid^='settings-followers-edit-']").count()
            ro = await f.locator(T("settings-followers-readonly")).count()
            if eid == "9001":
                res("[9001] edit buttons visible, no read-only note", n_edit > 0 and ro == 0, (n_edit, ro))
                await f.locator(T("settings-followers-row-it")).scroll_into_view_if_needed()
                await f.locator(T("settings-followers-edit-it")).click()
                ed = f.locator(T("settings-followers-editor"))
                await ed.wait_for(timeout=10000)
                chips = await f.locator("[data-testid^='settings-followers-chip-']").count()
                res("[9001] editor opens with 2 chips (113, 019)", chips == 2 and await f.locator(T("settings-followers-chip-113")).count() == 1, chips)
                await f.locator(T("settings-followers-remove-019")).click()
                res("[9001] remove chip 019 (local)", await f.locator(T("settings-followers-chip-019")).count() == 0)
                add = f.locator(T("settings-followers-add"))
                res("[9001] Add disabled when nothing picked", await add.is_disabled())
                sel = f.locator(f"{T('settings-followers-select')}, {T('settings-followers-select')} select").last
                tag = await sel.evaluate("e => e.tagName")
                if tag != "SELECT":
                    sel = f.locator(T("settings-followers-select")).locator("select")
                opts = await sel.locator("option").evaluate_all("os => os.map(o => o.value)")
                has019 = "019" in opts
                await sel.select_option("019")
                await add.click()
                res("[9001] re-add 019 via select + Add", has019 and await f.locator(T("settings-followers-chip-019")).count() == 1, len(opts))
                await pg.screenshot(path="/app/tests/pt533_portal_editor.jpg", quality=40, type="jpeg")
                await f.locator(T("settings-followers-cancel")).click()
                await pg.wait_for_timeout(800)
                res("[9001] Cancel closes editor, list unchanged", await f.locator(T("settings-followers-editor")).count() == 0 and "019" in await f.locator(T("settings-followers-list-it")).inner_text())
            else:
                res("[9011] read-only note, no Edit buttons", ro == 1 and n_edit == 0, (n_edit, ro))
                await pg.screenshot(path="/app/tests/pt533_portal_9011.jpg", quality=40, type="jpeg")
            await ctx.close()
        res("no followers PUT was sent", not saves, saves)
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} passed")

asyncio.run(main())
