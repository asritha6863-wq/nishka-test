"""pt.516 UI (T1): Procurement SPA — PO approvals card / issue gate / approvals inbox / reject modal / Send to supplier modal.
QA516 seeds only, always removed. Run: python3 /app/tests/ui_pt516_portal.py"""
import ast, asyncio, subprocess, sys
import pymongo
from dotenv import dotenv_values
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD, login  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
E = dotenv_values("/app/backend/.env"); DB = pymongo.MongoClient(E["MONGO_URL"])[E["DB_NAME"]]
SEED = "/app/backend/tests/_pt516_po_seed.py"
API = f"{BASE_URL}/api/procurement"
OUT = []
STROKES = {"strokes": [[[10, 10], [40, 30], [80, 20], [120, 40], [160, 25], [200, 45]]], "width": 300, "height": 120}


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


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
    pg = await ctx.new_page()
    await pg.goto(f"{BASE_URL}/api/procurement-portal/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(6000)
    return ctx, pg


async def main(ids):
    po, twin = ids["po_id"], ids["inbox_po_id"]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        # --- 9011: not requested yet
        ctx, pg = await session(b, "9011")
        try:
            await pg.goto(f"{BASE_URL}/api/procurement-portal/purchase-orders/{po}", wait_until="domcontentloaded")
            f = await frame(pg, "[data-testid='po-approval-card']")
            res("9011 approval card", f is not None)
            st = await f.locator("[data-testid='po-approval-status']").inner_text()
            res("status text", True, st)
            res("step-0/step-1 present", await f.locator("[data-testid='po-approval-step-0']").count() == 1 and await f.locator("[data-testid='po-approval-step-1']").count() == 1,
                (await f.locator("[data-testid='po-approval-step-0']").inner_text()) + " / " + (await f.locator("[data-testid='po-approval-step-1']").inner_text()))
            rq = f.locator("[data-testid='po-approval-request']")
            res("Send for approval btn", await rq.count() == 1 and "approval" in (await rq.inner_text()).lower(), await rq.inner_text() if await rq.count() else "")
            ib = f.locator("[data-testid='po-issue-btn']")
            if await ib.count():
                res("issue btn disabled", await ib.is_disabled(), await ib.get_attribute("title"))
            else:
                res("issue btn present", False)
            body = await f.locator("body").inner_text()
            res("details po-approval-state", await f.locator("[data-testid='po-approval-state']").count() >= 1, "")
            await pg.screenshot(path="/app/tests/pt516_po_9011.jpg", quality=40, type="jpeg")
            import time; t0 = time.time()
            await rq.click()
            for _ in range(40):
                await pg.wait_for_timeout(1000)
                if "Waiting" in await f.locator("[data-testid='po-approval-status']").inner_text():
                    break
            print("request took", round(time.time() - t0, 1), "s")
            st2 = await f.locator("[data-testid='po-approval-status']").inner_text()
            res("after Send for approval -> pending", "9012" in st2 or "QA-DIRECTOR" in st2.upper() or "wait" in st2.lower(), st2)
        except Exception as e:
            res("9011 flow", False, e)
        await ctx.close()
        a = DB.proc_purchase_orders.find_one({"po_id": po}, {"approval": 1})
        if (a.get("approval") or {}).get("status") != "pending":
            login("9011").post(f"{API}/purchase-orders/{po}/approval/request", json={}, timeout=60)
        # --- 9012: approvals inbox + approve button
        ctx, pg = await session(b, "9012")
        try:
            await pg.goto(f"{BASE_URL}/api/procurement-portal/approvals", wait_until="domcontentloaded")
            f = await frame(pg, "[data-testid='inbox-po-approvals']")
            res("9012 inbox-po-approvals card", f is not None and "PO-QA516-A" in await f.locator("[data-testid='inbox-po-approvals']").inner_text())
            await pg.screenshot(path="/app/tests/pt516_inbox_9012.jpg", quality=40, type="jpeg")
            await pg.goto(f"{BASE_URL}/api/procurement-portal/purchase-orders/{po}", wait_until="domcontentloaded")
            f = await frame(pg, "[data-testid='po-approval-approve']")
            res("9012 po-approval-approve", f is not None)
            if f:
                await f.click("[data-testid='po-approval-approve']")
                await pg.wait_for_timeout(4000)
                ap = DB.proc_purchase_orders.find_one({"po_id": po}, {"approval": 1})["approval"]
                res("9012 approve via UI -> current 1", ap.get("current") == 1, ap.get("current"))
        except Exception as e:
            res("9012 flow", False, e)
        await ctx.close()
        # --- 9001: reject modal
        ctx, pg = await session(b, "9001")
        try:
            await pg.goto(f"{BASE_URL}/api/procurement-portal/purchase-orders/{po}", wait_until="domcontentloaded")
            f = await frame(pg, "[data-testid='po-approval-reject']")
            await f.click("[data-testid='po-approval-reject']")
            await f.wait_for_selector("[data-testid='po-approval-reject-modal']", timeout=10000)
            c = f.locator("[data-testid='po-approval-reject-confirm']")
            res("reject confirm disabled when empty", await c.is_disabled())
            await f.fill("[data-testid='po-approval-reject-note']", "ab")
            res("reject confirm disabled with 2 chars", await c.is_disabled())
            await f.fill("[data-testid='po-approval-reject-note']", "QA516 price wrong")
            res("reject confirm enabled with 3+ chars", not await c.is_disabled())
            await pg.screenshot(path="/app/tests/pt516_reject_9001.jpg", quality=40, type="jpeg")
            await c.click(); await pg.wait_for_timeout(4000)
            ap = DB.proc_purchase_orders.find_one({"po_id": po}, {"approval": 1})["approval"]
            res("reject via UI -> rejected", ap.get("status") == "rejected", ap.get("status"))
        except Exception as e:
            res("9001 reject flow", False, e)
        await ctx.close()
        # --- 9011: Send to supplier on the issued twin
        ctx, pg = await session(b, "9011")
        popups = []
        ctx.on("page", lambda np: popups.append(np))
        try:
            await pg.goto(f"{BASE_URL}/api/procurement-portal/purchase-orders/{twin}", wait_until="domcontentloaded")
            f = await frame(pg, "[data-testid='po-send-supplier-btn']")
            res("po-send-supplier-btn", f is not None)
            await f.click("[data-testid='po-send-supplier-btn']")
            await f.wait_for_selector("[data-testid='po-send-modal']", timeout=10000)
            for t in ("po-send-email", "po-send-phone", "po-send-wa-link", "po-send-wa-share"):
                res(f"modal has {t}", await f.locator(f"[data-testid='{t}']").count() >= 1)
            await f.click("[data-testid='po-send-wa-link']")
            await f.wait_for_selector("[data-testid='po-send-result']", timeout=20000)
            txt = await f.locator("[data-testid='po-send-text']").first.inner_text() if await f.locator("[data-testid='po-send-text']").count() else await f.locator("[data-testid='po-send-result']").inner_text()
            if not txt.strip():
                txt = await f.locator("[data-testid='po-send-text']").first.input_value()
            res("po-send-text has PO number + 7 days", "PO-2099-9516" in txt and "7 days" in txt, txt[:200])
            await pg.screenshot(path="/app/tests/pt516_send_9011.jpg", quality=40, type="jpeg")
            rec = DB.proc_purchase_orders.find_one({"po_id": twin}, {"supplier_whatsapps": 1})
            res("send recorded on PO", bool(rec.get("supplier_whatsapps")))
            res("wa.me popup opened", any("wa.me" in (x.url or "") or "whatsapp" in (x.url or "") for x in popups), [x.url[:60] for x in popups])
            for x in popups:
                await x.close()
            # close modal & check chip
            for sel in ("[data-testid='po-send-close']", "[data-testid='po-send-modal-close']"):
                if await f.locator(sel).count():
                    await f.click(sel)
            await pg.keyboard.press("Escape")
            await pg.wait_for_timeout(2500)
            await pg.reload(wait_until="domcontentloaded")
            f = await frame(pg, "[data-testid='po-whatsapp-chip']", tries=25)
            res("po-whatsapp-chip on supplier card", f is not None)
        except Exception as e:
            res("send to supplier flow", False, e)
        await ctx.close()
        await b.close()


if __name__ == "__main__":
    ids = ast.literal_eval(subprocess.run([sys.executable, SEED], capture_output=True, text=True).stdout.strip().splitlines()[-1])
    a = login("9001")
    for e in ("9011", "9012", "9001"):
        a.post(f"{BASE_URL}/api/users/{e}/signature/draw", json=STROKES, timeout=60)
    try:
        asyncio.run(main(ids))
    finally:
        DB.users.update_many({"employee_id": {"$in": ["9011", "9012", "9001"]}}, {"$set": {"signature": None}})
        subprocess.run([sys.executable, SEED, "--remove"])
        print("RESULT", sum(1 for _, o in OUT if o), "/", len(OUT))
