"""pt.510 portal follow-up (T1): docs with kind voucher / hotel_reply listed as doc-<id>; copy-link with clipboard permission granted."""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/tests"); sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD, login  # noqa
from ui_pt510_portal import EXE, open_trip, toasts, res, OUT, API, s  # noqa  (argv: A B C)
C = sys.argv[3]
A = sys.argv[4]


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE_URL)
        pg = await ctx.new_page()
        pg.on("pageerror", lambda e: print("PAGEERR", e))
        await pg.goto(f"{BASE_URL}/api/procurement-portal/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(8000)
        f = await open_trip(pg, C)
        res("C default doc-kind", True, await f.input_value("[data-testid='doc-kind']"))
        for kind, fn in (("voucher", "qa510.pdf"), ("hotel_reply", "qa510.jpg"), ("voucher", "qa510.docx")):
            await f.select_option("[data-testid='doc-kind']", kind)
            await f.set_input_files("[data-testid='doc-file-input']", f"/tmp/qa510/{fn}")
            await f.wait_for_timeout(4000)
        d = s.get(f"{API}/requests/{C}").json()
        ids = [x["file_id"] for x in d["files"]]
        shown = sum([await f.locator(f"[data-testid='doc-{i}']").count() for i in ids])
        res("C voucher/hotel_reply files listed in documents-panel", len(ids) == 3 and shown == 3, f"{[x['name'] for x in d['files']]} shown={shown}")
        await pg.screenshot(path="/app/tests/pt510_portal_C2.png")
        # copy link on trip A ? A is booked now; use a fresh seeded trip with RFQ via API
        r = s.post(f"{API}/requests/{A}/hotel/ask", json={"hotels": [{"name": "QA510 Link H", "email": "qa510-l@example.com"}]})
        rid = r.json()["hotel_rfq"]["hotels"][0]["rfq_id"]
        f = await open_trip(pg, A)
        await f.click(f"[data-testid='hotel-rfq-{rid}-link']")
        await f.wait_for_timeout(2000)
        t = await toasts(f)
        clip = await pg.evaluate("navigator.clipboard.readText()")
        res("copy link with clipboard permission", "copied" in t.lower() and "/hotel-reply/" in clip, f"{t[-120:]} | {clip[:90]}")
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} PASS")

asyncio.run(main())
