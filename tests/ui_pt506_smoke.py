"""pt.506 UI smoke — Expo web: attachments viewer/upload, lost-file row, approval chain buttons, create-flow back button.
Seeds QA-506 tickets (QA accounts only) and removes everything at the end. Run: python3 /app/tests/ui_pt506_smoke.py"""
import asyncio
import base64
import sys

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD, login  # noqa: E402
from dotenv import dotenv_values  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402
from pymongo import MongoClient  # noqa: E402

env = dotenv_values("/app/backend/.env")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
A = BASE_URL + "/api"
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
open("/tmp/qa506.pdf", "wb").write(PDF)
R = {}


def res(k, ok, extra=""):
    R[k] = ok
    print(("PASS " if ok else "FAIL ") + k, extra)


async def signin(p, eid):
    b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.dialogs = []

    async def on_dialog(d):
        pg.dialogs.append(d.message)
        await d.accept()
    pg.on("dialog", on_dialog)
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=90000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(QA_PWD)
    await pg.keyboard.press("Enter")
    for _ in range(60):
        await pg.wait_for_timeout(1000)
        if "login" not in pg.url and await pg.locator("text=/Good (morning|afternoon|evening)|Welcome|Hi,/i").count():
            break
    return b, ctx, pg


async def open_ticket(pg, tid):
    await pg.goto(f"{BASE_URL}/tickets/{tid}", wait_until="domcontentloaded")
    await pg.wait_for_selector(f"text={tid}", timeout=60000)
    await pg.wait_for_timeout(2500)


async def main():
    seq0 = db.ticket_counters.find_one({"key": "TKT-2026"})["seq"]
    made = []
    try:
        staff = login("9013", QA_PWD)
        r = staff.post(f"{A}/tickets?created_by=9013", json={"title": "QA-506 UI printer", "description": "QA-506 UI store flow", "category": "it_hardware", "type_code": "ITH010", "store_id": "HAMDAN"})
        T = r.json()["ticket"]["ticket_id"]
        made.append(T)
        print("seed", T)
        async with async_playwright() as p:
            # ---- 9013 creator: attachments + no approve button
            b, ctx, pg = await signin(p, "9013")
            await open_ticket(pg, T)
            await pg.get_by_test_id("ticket-attachments").scroll_into_view_if_needed()
            res("staff no approve btn", await pg.get_by_test_id("approve-ticket-btn").count() == 0)
            res("attachments section", await pg.get_by_test_id("ticket-attachments").count() == 1)
            async with pg.expect_file_chooser(timeout=15000) as fc:
                await pg.get_by_test_id("ticket-attach-btn").click()
            await (await fc.value).set_files("/tmp/qa506.pdf")
            await pg.wait_for_selector("[data-testid='ticket-attachment-0']", timeout=30000)
            row = await pg.get_by_test_id("ticket-attachment-0").inner_text()
            res("upload refreshes list", "qa506.pdf" in row and "Tap to open" in row, repr(row))
            pg.on("console", lambda m: print("CONSOLE", m.type, m.text[:200]) if m.type in ("error", "warning") else None)
            seen = []
            ctx.on("response", lambda rr: seen.append((rr.url, rr.status, rr.headers.get("content-type"), rr.headers.get("content-disposition"))) if "/attachments/ATT-" in rr.url else None)
            await pg.get_by_test_id("ticket-attachment-0").click()
            await pg.wait_for_timeout(6000)
            print("pages", [x.url[:100] for x in ctx.pages], "dialogs", pg.dialogs, "url", pg.url)
            print("attachment responses", [(u[:110], st, ct, cd) for u, st, ct, cd in seen])
            res("pdf opens inline in new tab", len(ctx.pages) == 2 and any(st == 200 and "pdf" in (ct or "") and (cd or "").startswith("inline") for _, st, ct, cd in seen))
            if len(ctx.pages) > 1:
                await ctx.pages[-1].close()
            await pg.screenshot(path="/tmp/pt506_staff_detail.jpg", quality=40, type="jpeg")
            tl = await pg.locator("body").inner_text()
            res("timeline steps", "Store manager approval" in tl and "Store director approval" in tl)
            await b.close()

            # ---- 9012 director before manager: no approve button
            b, ctx, pg = await signin(p, "9012")
            await open_ticket(pg, T)
            res("director early no approve btn", await pg.get_by_test_id("approve-ticket-btn").count() == 0)
            await b.close()

            # ---- 9011 manager approves
            b, ctx, pg = await signin(p, "9011")
            await open_ticket(pg, T)
            res("manager sees approve btn", await pg.get_by_test_id("approve-ticket-btn").count() == 1)
            await pg.get_by_test_id("approve-ticket-btn").click()
            for _ in range(20):
                await pg.wait_for_timeout(500)
                if pg.dialogs:
                    break
            res("approve message", any("Approved — now waiting for QA-DIRECTOR (TEST) (store director)" in d for d in pg.dialogs), str(pg.dialogs))
            await b.close()

            # ---- 9001 lost file on real TKT-2026-00026 (read-only)
            b, ctx, pg = await signin(p, "9001")
            await open_ticket(pg, "TKT-2026-00026")
            await pg.get_by_test_id("ticket-attachment-0").scroll_into_view_if_needed()
            row = await pg.get_by_test_id("ticket-attachment-0").inner_text()
            res("lost row text", "File lost — attach it again" in row, repr(row))
            pages_before = len(ctx.pages)
            await pg.get_by_test_id("ticket-attachment-0").click()
            await pg.wait_for_timeout(2000)
            res("lost row alert, no tab", len(ctx.pages) == pages_before and any("lost" in d for d in pg.dialogs), str(pg.dialogs))
            await pg.screenshot(path="/tmp/pt506_lost.jpg", quality=40, type="jpeg")
            await b.close()

            # ---- create flow (9013) via hub, one-tap back + View Ticket back
            b, ctx, pg = await signin(p, "9013")
            for variant in ("back", "view"):
                await pg.goto(BASE_URL + "/modules/tickets-hub", wait_until="domcontentloaded")
                await pg.wait_for_timeout(4000)
                hub_url = pg.url
                await pg.locator("text=Support Tickets").first.locator("xpath=following-sibling::*[1]").click()
                await pg.wait_for_timeout(3000)
                if "/tickets/create" not in pg.url:
                    print("hub button did not open create; url", pg.url)
                    await pg.goto(BASE_URL + "/tickets/create")
                    await pg.wait_for_timeout(3000)
                await pg.get_by_text("Marketing", exact=False).first.click()
                await pg.wait_for_timeout(1500)
                await pg.get_by_text("MKT001", exact=True).click()
                await pg.wait_for_timeout(1500)
                await pg.get_by_placeholder("Brief description of the issue").fill(f"QA-506 UI create {variant}")
                await pg.locator("textarea").first.fill("QA-506 UI create flow test")
                await pg.get_by_text("Submit Ticket", exact=True).click()
                await pg.wait_for_selector("text=Ticket Created!", timeout=30000)
                hdr = await pg.locator("body").inner_text()
                tid = next((w for w in hdr.replace("\n", " ").split() if w.startswith("TKT-2026-")), None)
                if tid:
                    made.append(tid.strip(".,"))
                res(f"success screen no step bar ({variant})", "Step 3 of 3" not in hdr and "Ticket Created" in hdr)
                await pg.screenshot(path=f"/tmp/pt506_created_{variant}.jpg", quality=40, type="jpeg")
                if variant == "back":
                    await pg.locator("[data-testid='back-button']:visible").last.click()
                    await pg.wait_for_timeout(2500)
                    res("one tap back leaves create", "/tickets/create" not in pg.url, pg.url + " hub=" + hub_url)
                else:
                    await pg.get_by_text("View Ticket", exact=True).click()
                    await pg.wait_for_timeout(4000)
                    res("view ticket opens detail", "/tickets/TKT-" in pg.url, pg.url)
                    await pg.locator("[data-testid='back-button']:visible").last.click()
                    await pg.wait_for_timeout(2500)
                    res("detail back returns to hub", "/tickets/" not in pg.url, pg.url)
            await b.close()
    finally:
        for t in db.tickets.find({"title": {"$regex": "^QA-506 UI"}, "created_by": "9013"}, {"_id": 0, "ticket_id": 1}):
            made.append(t["ticket_id"])
        made = list(set(made))
        db.tickets.delete_many({"ticket_id": {"$in": made}})
        for c in ("ticket_activity", "ticket_escalation_log", "ticket_comments", "whatsapp_send_log"):
            db[c].delete_many({"ticket_id": {"$in": made}})
        db.notifications.delete_many({"reference_id": {"$in": made}})
        if not db.tickets.count_documents({"ticket_id": {"$gt": f"TKT-2026-{seq0:05d}", "$regex": "^TKT-2026-"}}):
            db.ticket_counters.update_one({"key": "TKT-2026"}, {"$set": {"seq": seq0}})
        print("cleaned", made, "seq", db.ticket_counters.find_one({"key": "TKT-2026"})["seq"])
        print("SUMMARY", sum(R.values()), "/", len(R))


asyncio.run(main())
