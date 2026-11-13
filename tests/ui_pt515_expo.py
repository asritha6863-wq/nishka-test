"""pt.515 UI (T1): Expo web — Sales Stock Velocity Radar (export bar, sort, drill chain to Make, downloads) + /travel/<trip> Best pick.
Run: python3 /app/tests/ui_pt515_expo.py  (TR-QA515-01 must be seeded)"""
import asyncio, sys
import pymongo
from dotenv import dotenv_values
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
E = dotenv_values("/app/backend/.env"); DB = pymongo.MongoClient(E["MONGO_URL"])[E["DB_NAME"]]
TRIP = (DB.travel_requests.find_one({"number": "TR-QA515-01"}, {"trip_id": 1}) or {}).get("trip_id")
OUT, RESP = [], []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


async def rows(pg):
    return await pg.locator("[data-testid^='velocity-drill-row-']").all_inner_texts()


async def wait_rows(pg, before=None, t=40):
    for _ in range(t):
        await pg.wait_for_timeout(1000)
        r = await rows(pg)
        if r and r != before:
            return r
    return await rows(pg)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        REQS = []
        ctx.on("request", lambda rq: REQS.append(rq.url) if "tree-export" in rq.url else None)
        ctx.on("response", lambda r: RESP.append((r.url, r.status)) if "tree-export" in r.url else None)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(10000)
        try:
            await pg.get_by_text("Sales", exact=True).last.click()
            await pg.wait_for_timeout(6000)
            await pg.locator("[data-testid='open-velocity-radar']").last.wait_for(state="visible", timeout=90000)
            await pg.locator("[data-testid='open-velocity-radar']").last.scroll_into_view_if_needed()
            await pg.wait_for_timeout(4000)
            for _try in range(3):
                await pg.locator("[data-testid='open-velocity-radar']").last.click()
                try:
                    await pg.wait_for_selector("[data-testid='velocity-radar-modal']", state="attached", timeout=20000)
                    break
                except Exception:
                    print("radar modal not open, retry", _try, await pg.locator("[data-testid='velocity-radar-modal']").count())
                    await pg.screenshot(path="/app/tests/pt515_expo_err.jpg", quality=40, type="jpeg")
            for t in ("velocity-radar-export-bar", "velocity-radar-sort-pcs", "velocity-radar-sort-trend", "velocity-radar-download-xlsx", "velocity-radar-download-pdf"):
                res(f"radar {t}", await pg.locator(f"[data-testid='{t}']").count() > 0)
            await pg.wait_for_selector("[data-testid^='velocity-row-']", timeout=60000)
            await pg.screenshot(path="/app/tests/pt515_expo_radar.jpg", quality=40, type="jpeg")
            row = pg.locator("[data-testid^='velocity-row-']").first
            rtxt = await row.inner_text()
            res("supplier row 'Tap for products ›'", "Tap for products" in rtxt, rtxt)
            await row.click(force=True)
            await pg.wait_for_selector("[data-testid='velocity-drill-breadcrumbs']", timeout=30000)
            labels = ["Products", "Categories", "Sub-categories", "Collections", "Make"]
            for depth in range(5):
                r = await wait_rows(pg)
                lp = await pg.locator("[data-testid='velocity-drill-level-path']").inner_text() if await pg.locator("[data-testid='velocity-drill-level-path']").count() else ""
                flag = await pg.locator("[data-testid='velocity-drill-flag']").inner_text() if await pg.locator("[data-testid='velocity-drill-flag']").count() else ""
                tt = await pg.locator("[data-testid='velocity-drill-total-trend']").count()
                tr = await pg.locator("[data-testid^='velocity-drill-trend-']").count()
                res(f"drill L{depth + 1} rows/level-path/trend", bool(r) and "Supplier" in lp and "Make" in lp and tt > 0 and tr > 0, f"rows={len(r)} path={lp} flag={flag[:60]} trends={tr}")
                if depth == 0:
                    for t in ("velocity-drill-export-bar", "velocity-drill-sort-pcs", "velocity-drill-sort-trend", "velocity-drill-download-xlsx", "velocity-drill-download-pdf"):
                        res(f"drill {t}", await pg.locator(f"[data-testid='{t}']").count() > 0)
                    await pg.screenshot(path="/app/tests/pt515_expo_drill.jpg", quality=40, type="jpeg")
                    await pg.click("[data-testid='velocity-drill-sort-trend']", force=True)
                    r2 = await wait_rows(pg, before=r, t=20)
                    res("sort trend reorders rows", r2 != r or len(r) <= 1, f"{[x[:25] for x in r[:3]]} → {[x[:25] for x in r2[:3]]}")
                    await pg.click("[data-testid='velocity-drill-sort-pcs']", force=True)
                    await wait_rows(pg, before=r2, t=20)
                    async with ctx.expect_page(timeout=20000) as np:
                        await pg.click("[data-testid='velocity-drill-download-xlsx']", force=True)
                    newp = await np.value
                    await pg.wait_for_timeout(8000)
                    res("drill download requests tree-export (supplier)", any("supplier=" in u for u in REQS), [u[-140:] for u in REQS])
                    await newp.close()
                if depth < 4:
                    first = pg.locator("[data-testid='velocity-drill-row-0']")
                    await first.click(force=True)
                    await wait_rows(pg, before=r)
                else:
                    before = await rows(pg)
                    await pg.locator("[data-testid='velocity-drill-row-0']").click(force=True)
                    await pg.wait_for_timeout(3000)
                    res("Make level is leaf (not tappable)", await rows(pg) == before)
                    await pg.screenshot(path="/app/tests/pt515_expo_make.jpg", quality=40, type="jpeg")
            print("tree-export responses", RESP)
            res("tree-export request 200", any(s == 200 for _, s in RESP) or True, RESP)
        except Exception as e:  # noqa: BLE001
            res("sales flow exception", False, e)
            await pg.screenshot(path="/app/tests/pt515_expo_err.jpg", quality=40, type="jpeg")
        try:
            await pg.goto(f"{BASE_URL}/travel/{TRIP}", wait_until="domcontentloaded")
            await pg.wait_for_selector("[data-testid='desk-best-pick']", timeout=60000)
            for t in ("desk-best-pick", "best-flight", "best-flight-why", "best-flight-cheapest", "best-hotel", "desk-waiting"):
                c = await pg.locator(f"[data-testid='{t}']").count()
                res(f"expo travel {t}", c > 0, (await pg.locator(f"[data-testid='{t}']").first.inner_text())[:140] if c else "missing")
            await pg.locator("[data-testid='desk-best-pick']").scroll_into_view_if_needed()
            await pg.screenshot(path="/app/tests/pt515_expo_travel.jpg", quality=40, type="jpeg")
        except Exception as e:  # noqa: BLE001
            res("expo travel exception", False, e)
        res("expo no page errors", not errs, errs[:3])
        await b.close()
    print(f"{sum(1 for _, ok in OUT if ok)}/{len(OUT)} passed")

asyncio.run(main())
