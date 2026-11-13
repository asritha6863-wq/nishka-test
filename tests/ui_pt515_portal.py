"""pt.515 UI (T1): portal PO print modal (asset checkboxes, cost center), travel Desk tools best pick + waiting, travel settings reply nudge.
QA515 seeds only. Run: python3 /app/tests/ui_pt515_portal.py   (reads /tmp/ast_ids.txt + TR-QA515-01 trip id from DB)"""
import ast, asyncio, sys
import pymongo
from dotenv import dotenv_values
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
E = dotenv_values("/app/backend/.env"); DB = pymongo.MongoClient(E["MONGO_URL"])[E["DB_NAME"]]
IDS = ast.literal_eval(open("/tmp/ast_ids.txt").read())
TRIP = DB.travel_requests.find_one({"number": "TR-QA515-01"}, {"trip_id": 1})["trip_id"]
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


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


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        top = await ctx.new_page()
        errs = []
        top.on("pageerror", lambda e: errs.append(str(e)))
        await top.goto(f"{BASE_URL}/api/procurement-portal/", wait_until="domcontentloaded")
        await top.wait_for_selector("input", timeout=90000)
        await top.locator("input").nth(0).fill(QA_ID); await top.locator("input").nth(1).fill(QA_PWD); await top.keyboard.press("Enter")
        await top.wait_for_timeout(6000)
        fid, pid = IDS["furniture_po_id"], IDS["packaging_po_id"]
        po = DB.proc_purchase_orders.find_one({"po_id": fid}, {"lines": 1})
        chair = next(l["line_id"] for l in po["lines"] if "chair" in l["description"])
        # Furniture PO
        try:
            await top.goto(f"{BASE_URL}/api/procurement-portal/purchase-orders/{fid}", wait_until="domcontentloaded")
            f = await frame(top, "[data-testid='po-print-details-btn']")
            body = await f.locator("body").inner_text()
            res("PO details shows 'Cost center'", "Cost center" in body)
            await f.click("[data-testid='po-print-details-btn']")
            await f.wait_for_selector("[data-testid='po-print-modal']", timeout=10000)
            n_box = await f.locator("[data-testid^='po-print-asset-']:not([data-testid='po-print-asset-note'])").count()
            res("furniture modal has 2 asset checkboxes", n_box == 2, n_box)
            res("branch select present", await f.locator("[data-testid='po-print-branch']").count() == 1,
                await f.locator("[data-testid='po-print-branch'] option").count())
            res("asset note (furniture)", "furniture" in (await f.locator("[data-testid='po-print-asset-note']").inner_text()).lower())
            await f.check(f"[data-testid='po-print-asset-{chair}']")
            await top.screenshot(path="/app/tests/pt515_po_modal.jpg", quality=40, type="jpeg")
            await f.click("[data-testid='po-print-save']")
            pill = f.locator(f"[data-testid='po-line-asset-{chair}']")
            try:
                await pill.wait_for(timeout=15000)
            except Exception:  # noqa: BLE001
                pass
            txt = await pill.inner_text() if await pill.count() else ""
            res("line pill 'Company asset · tag on receipt'", "Company asset" in txt and "tag on receipt" in txt, txt)
            ln = next(l for l in DB.proc_purchase_orders.find_one({"po_id": fid})["lines"] if l["line_id"] == chair)
            res("DB is_asset true after UI save", ln.get("is_asset") is True, ln.get("is_asset"))
            async with ctx.expect_page(timeout=15000) as np:
                await f.click("[data-testid='po-pdf-btn']")
            newp = await np.value
            await newp.wait_for_timeout(3000)
            res("po-pdf-btn opens a new tab", True, newp.url[:120])
            await newp.close()
            await top.screenshot(path="/app/tests/pt515_po_page.jpg", quality=40, type="jpeg")
        except Exception as e:  # noqa: BLE001
            res("furniture PO flow exception", False, e)
        # Packaging PO
        try:
            await top.goto(f"{BASE_URL}/api/procurement-portal/purchase-orders/{pid}", wait_until="domcontentloaded")
            f = await frame(top, "[data-testid='po-print-details-btn']")
            await f.click("[data-testid='po-print-details-btn']")
            await f.wait_for_selector("[data-testid='po-print-modal']", timeout=10000)
            n_box = await f.locator("[data-testid^='po-print-asset-']:not([data-testid='po-print-asset-note'])").count()
            note = await f.locator("[data-testid='po-print-asset-note']").inner_text()
            res("packaging modal: no asset checkboxes", n_box == 0, n_box)
            res("packaging note: only IT or furniture", "only for IT or furniture" in note, note)
        except Exception as e:  # noqa: BLE001
            res("packaging PO flow exception", False, e)
        # Travel desk tools
        try:
            await top.goto(f"{BASE_URL}/api/procurement-portal/travel/requests/{TRIP}", wait_until="domcontentloaded")
            f = await frame(top, "[data-testid='desk-best-pick']", tries=60)
            if not f:
                res("portal desk-best-pick visible", False, "not found")
            else:
                g = lambda s: f.locator(f"[data-testid='{s}']")  # noqa: E731
                for tid in ("best-flight", "best-flight-title", "best-flight-total", "best-flight-why", "best-flight-cheapest", "best-hotel", "desk-waiting", "desk-waiting-0", "desk-waiting-1"):
                    c = await g(tid).count()
                    res(f"portal {tid}", c > 0, (await g(tid).first.inner_text())[:140] if c else "missing")
                w = await g("desk-waiting").inner_text() if await g("desk-waiting").count() else ""
                h = next(x for x in DB.travel_requests.find_one({"trip_id": TRIP})["hotel_rfq"]["hotels"] if x["name"] == "QA515 Hotel Silent")
                res("portal waiting 'reminded' pill matches the DB", ("reminded" in w.lower()) == bool(h.get("nudged_at")), w)
                await g("desk-best-pick").scroll_into_view_if_needed()
                await top.screenshot(path="/app/tests/pt515_portal_desk.jpg", quality=40, type="jpeg")
        except Exception as e:  # noqa: BLE001
            res("portal desk flow exception", False, e)
        # Travel settings (no Save)
        try:
            await top.goto(f"{BASE_URL}/api/procurement-portal/travel/settings", wait_until="domcontentloaded")
            f = await frame(top, "[data-testid='ts-reply-nudge-hours']")
            res("settings ts-reply-nudge-enabled", bool(f) and await f.locator("[data-testid='ts-reply-nudge-enabled']").count() > 0)
            res("settings ts-reply-nudge-hours", bool(f), (await f.locator("[data-testid='ts-reply-nudge-hours']").input_value()) if f else "")
            if f:
                await f.locator("[data-testid='ts-reply-nudge-hours']").scroll_into_view_if_needed()
                await top.screenshot(path="/app/tests/pt515_portal_settings.jpg", quality=40, type="jpeg")
        except Exception as e:  # noqa: BLE001
            res("settings flow exception", False, e)
        res("portal no page errors", not errs, errs[:3])
        await b.close()
    print(f"{sum(1 for _, ok in OUT if ok)}/{len(OUT)} passed")

asyncio.run(main())
