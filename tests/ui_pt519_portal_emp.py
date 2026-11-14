"""pt.519 UI (T1): Admin Portal Employee Management — B1 edit 016 signature/employee code, B2 view superadmin / 054 / 9001. Read-only (never saves)."""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300], flush=True)


async def img_ok(pg, sel):
    try:
        await pg.wait_for_selector(sel, timeout=15000)
        for _ in range(15):
            w = await pg.evaluate(f"(() => {{const i=document.querySelector({sel!r}); return i ? [i.complete, i.naturalWidth, (i.src||'').slice(0,80)] : null}})()")
            if w and w[0] and w[1] > 0:
                return True, w
            await pg.wait_for_timeout(1000)
        return False, w
    except Exception as e:
        return False, e


async def close(pg):
    await pg.evaluate("try{closeEmployeeModal()}catch(e){}")
    await pg.wait_for_timeout(800)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        pg = await (await b.new_context(viewport={"width": 1920, "height": 1080})).new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector("#login-screen", timeout=60000)
        await pg.fill("#login-emp-id", "9001"); await pg.fill("#login-pwd", QA_PWD); await pg.evaluate("portalLogin()")
        await pg.wait_for_timeout(7000)
        await pg.evaluate("navigate('users')")
        await pg.wait_for_selector("#employee-modal-area", state="attached", timeout=60000)
        await pg.wait_for_timeout(3000)
        # B1 edit 016
        await pg.evaluate("editEmployee('016')")
        ok, info = await img_ok(pg, "#edit-sig-preview img"); res("B1 edit 016 signature img loads", ok, info)
        try:
            el = pg.locator("[data-testid=edit-employee-code-display]").first
            await el.wait_for(timeout=10000)
            v = await el.input_value(); bb = await el.bounding_box()
            res("B1 employee code readable", v == "016" and bb and bb["width"] >= 100, f"value={v} box={bb}")
            await el.scroll_into_view_if_needed()
        except Exception as e:
            res("B1 employee code readable", False, e)
        await pg.screenshot(path="/tmp/pt519_edit016.jpg", quality=40, type="jpeg")
        await close(pg)
        # B2 view superadmin
        await pg.evaluate("viewEmployee('superadmin')")
        await pg.wait_for_selector("[data-testid=emp-view-avatar]", timeout=20000)
        ok, info = await img_ok(pg, "[data-testid=emp-view-avatar] img"); res("B2 superadmin avatar photo", ok, info)
        t = await pg.locator("[data-testid=emp-view-id]").first.inner_text(); res("B2 superadmin Employee ID", "Employee ID superadmin" in t, t)
        ok, info = await img_ok(pg, "[data-testid=emp-view-signature] img"); res("B2 superadmin signature loads", ok, info)
        await pg.locator("[data-testid=emp-view-signature]").first.scroll_into_view_if_needed()
        await pg.screenshot(path="/tmp/pt519_view_sa.jpg", quality=40, type="jpeg")
        await close(pg)
        await pg.evaluate("viewEmployee('054')")
        await pg.wait_for_selector("[data-testid=emp-view-avatar]", timeout=20000)
        ok, info = await img_ok(pg, "[data-testid=emp-view-avatar] img"); res("B2 054 avatar photo", ok, info)
        await pg.screenshot(path="/tmp/pt519_view_054.jpg", quality=40, type="jpeg")
        await close(pg)
        await pg.evaluate("viewEmployee('9001')")
        await pg.wait_for_selector("[data-testid=emp-view-avatar]", timeout=20000)
        av = await pg.locator("[data-testid=emp-view-avatar]").first.inner_text()
        has_img = await pg.locator("[data-testid=emp-view-avatar] img").count()
        res("B2 9001 initial avatar", has_img == 0 and len(av.strip()) == 1, av)
        st = await pg.locator("[data-testid=emp-view-signature]").first.inner_text()
        res("B2 9001 'No signature on file'", "No signature on file" in st, st)
        await close(pg)
        # quick card too
        await pg.evaluate("viewEmployeeQuick('054')")
        try:
            await pg.wait_for_selector("[data-testid=emp-quick-avatar]", timeout=15000)
            ok, info = await img_ok(pg, "[data-testid=emp-quick-avatar] img"); res("B2 quick card 054 photo", ok, info)
            res("B2 quick card id", "054" in await pg.locator("[data-testid=emp-quick-id]").inner_text())
        except Exception as e:
            res("B2 quick card", False, e)
        await close(pg)
        res("no page errors", not errs, errs[:3])
        await b.close()
    print("TOTAL", sum(1 for _, o in OUT if o), "/", len(OUT))

asyncio.run(main())
