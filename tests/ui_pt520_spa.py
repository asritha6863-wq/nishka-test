"""pt.520 UI (T1): Procurement SPA read-only — Settings 'Projects & Furniture' 4-signers (never saved), Approvals + Requisitions render. Run: python3 /app/tests/ui_pt520_spa.py"""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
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
    return pg


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        pg = await (await b.new_context(viewport={"width": 1920, "height": 1080})).new_page()
        errs, writes = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: writes.append(f"{r.method} {r.url}") if r.method in ("PUT", "POST", "DELETE") and "/api/procurement/" in r.url else None)
        await pg.goto(f"{PORTAL}/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill("9001"); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(7000)
        try:
            await pg.goto(f"{PORTAL}/settings", wait_until="domcontentloaded")
            f = await frame(pg, T("settings-category-furniture"))
            row = f.locator(T("settings-category-furniture"))
            await row.wait_for(state="visible", timeout=40000)
            rt = await row.inner_text()
            res("row name 'Projects & Furniture'", "Projects & Furniture" in rt, rt)
            four = f.locator(T("settings-category-four-furniture"))
            res("row 4-sig marker", await four.count() == 1 and (await four.inner_text()).strip() == "4 signatures on the PO: Prepared · Manager · Director · Owner", await four.inner_text() if await four.count() else "missing")
            await row.scroll_into_view_if_needed()
            await f.locator(T("settings-category-edit-furniture")).click()
            box = f.locator(T("settings-category-four-signers"))
            await box.wait_for(state="visible", timeout=10000)
            bt = await box.inner_text()
            res("toggle checked", await f.locator(T("settings-category-four-toggle")).is_checked())
            res("labels Manager/Director/Owner, no 'Line Manager'", all(x in bt for x in ("Manager", "Director", "Owner")) and "Line Manager" not in bt, bt)
            await pg.wait_for_timeout(8000)
            print("DBG", await f.locator(T("settings-category-four-director")).evaluate("e => [e.tagName, e.value, e.options ? e.options.length : -1, e.disabled]"))
            res("director 003 selected", await f.locator(T("settings-category-four-director")).input_value() == "003")
            res("owner 007 selected", await f.locator(T("settings-category-four-owner")).input_value() == "007")
            res("manager automatic", await f.locator(T("settings-category-four-manager")).input_value() == "")
            await box.scroll_into_view_if_needed()
            await pg.screenshot(path="/tmp/pt520_settings_four.jpg", quality=40, type="jpeg")
            await f.locator(T("settings-category-back")).click()
            await pg.wait_for_timeout(1000)
            res("modal closed after Back", await f.locator(T("settings-category-modal")).count() == 0 or not await f.locator(T("settings-category-modal")).is_visible())
        except Exception as e:
            res("settings flow", False, e); await pg.screenshot(path="/tmp/pt520_settings_fail.jpg", quality=40, type="jpeg")
        for path in ("approvals", "requisitions", "requisitions/new"):
            try:
                n = len(errs)
                await pg.goto(f"{PORTAL}/{path}", wait_until="domcontentloaded")
                await pg.wait_for_timeout(8000)
                txt = ""
                for fr in pg.frames:
                    try:
                        txt += await fr.locator("body").inner_text()
                    except Exception:
                        pass
                res(f"/{path} renders, no page errors", len(errs) == n and len(txt) > 50, errs[n:] or txt[:120])
                await pg.screenshot(path=f"/tmp/pt520_{path.replace('/', '_')}.jpg", quality=40, type="jpeg")
            except Exception as e:
                res(f"/{path}", False, e)
        bad = [w for w in writes if "/categories" in w or "/settings" in w]
        res("no category/settings writes", not bad, bad)
        print("writes:", writes)
        print("pageerrors:", errs)
        await b.close()
    print("TOTAL", sum(1 for _, ok in OUT if ok), "/", len(OUT))

asyncio.run(main())
