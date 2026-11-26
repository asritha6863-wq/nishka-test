"""pt.605 portal UI — Fines report card + mistake fines card (QA 9001). Read-only: blocks settings PUT, mail-me, real weekly sends."""
import asyncio, os, json
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
R = []
def ok(n, c, x=""): R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x else ""), flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
        pg = await ctx.new_page()
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        blocked = []
        async def guard(route):
            rq = route.request
            u = rq.url
            bad = (rq.method == "PUT" and "/mistake-fines/settings" in u) or "/mistake-fines/weekly/mail-me" in u or "send-me" in u \
                or ("/mistake-fines/weekly/run-now" in u and '"dry_run": true' not in (rq.post_data or "").replace('":true', '": true')) \
                or (rq.method == "POST" and "/mistake-fines/" in u and ("waive" in u or "summary" in u and "dry" not in (rq.post_data or "")))
            if bad:
                blocked.append((rq.method, u, rq.post_data)); print("BLOCKED", rq.method, u, rq.post_data); return await route.abort()
            await route.continue_()
        await ctx.route("**/api/mistake-fines/**", guard)
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.fill("#login-emp-id", "9001"); await pg.fill("#login-pwd", PWD); await pg.press("#login-pwd", "Enter")
        await pg.wait_for_function("typeof currentUser!=='undefined' && currentUser && currentUser.employee_id", timeout=90000)
        ok("login 9001", True)
        await pg.evaluate("navigate('ticket-dashboard')")
        await t("tk-frep-card").wait_for(state="visible", timeout=120000)
        ok("tk-frep-card visible", True)
        title = await t("tk-frep-card").locator("h3").inner_text()
        ok("title", title.strip() == "Fines report · store-wise and employee-wise", title)
        await t("tk-frep-stat-mistakes").wait_for(timeout=60000)
        fv = await t("tk-frep-from").input_value(); tv = await t("tk-frep-to").input_value()
        print("defaults from/to:", fv, tv)
        if fv != "2026-11" or tv != "2026-11":
            await t("tk-frep-from").fill("2026-11"); await t("tk-frep-to").fill("2026-11")
            await pg.evaluate("tkFineReport()"); await pg.wait_for_timeout(4000)
        ok("from/to = 2026-11", await t("tk-frep-from").input_value() == "2026-11" and await t("tk-frep-to").input_value() == "2026-11")
        opts = await t("tk-frep-store").locator("option").all_inner_texts(); print("store options:", opts)
        ok("store select has All stores + stores", opts and opts[0] == "All stores" and len(opts) > 1)
        stats = {}
        for k in ["mistakes", "count", "fines", "collected", "outstanding"]:
            stats[k] = (await t(f"tk-frep-stat-{k}").inner_text()).replace("\n", " | ")
        print("stats:", stats)
        def num(s): 
            v = s.split("|")[0].replace("AED", "").replace(",", "").strip()
            try: return float(v)
            except: return -1
        ok("stat mistakes >=4", num(stats["mistakes"]) >= 4, stats["mistakes"])
        ok("stat fines count >=1", num(stats["count"]) >= 1, stats["count"])
        ok("stat fines total >=50", num(stats["fines"]) >= 50, stats["fines"])
        ok("stores table", await t("tk-frep-stores").count() == 1)
        h = (await t("tk-frep-store-HAMDAN").inner_text()).split("\t") if await t("tk-frep-store-HAMDAN").count() else []
        hc = await t("tk-frep-store-HAMDAN").locator("td").all_inner_texts() if await t("tk-frep-store-HAMDAN").count() else []
        print("HAMDAN row:", hc)
        ok("HAMDAN staff fined >=1, mistakes >=4, fines total >=50", len(hc) == 8 and int(hc[2]) >= 1 and int(hc[3]) >= 4 and num(hc[5]) >= 50, str(hc))
        tc = await t("tk-frep-store-total").locator("td").all_inner_texts(); print("total row:", tc)
        ok("total row", tc and tc[0] == "Total")
        ec = await t("tk-frep-emp-QA605U").locator("td").all_inner_texts() if await t("tk-frep-emp-QA605U").count() else []
        print("QA605U emp row:", ec)
        ok("emp row QA605U", len(ec) == 9 and "QA605 UI STAFF" in ec[0] and ec[1] == "HAMDAN" and ec[2] == "4" and ec[3] == "3" and ec[4] == "1" and ec[5] == "AED 50" and ec[7] == "AED 50", str(ec))
        await t("tk-frep-card").scroll_into_view_if_needed()
        await pg.screenshot(path="/app/.qa_tmp/605_frep.jpg", quality=40, type="jpeg")
        # store filter
        if "KARAMA" in opts:
            await t("tk-frep-store").select_option("KARAMA"); await pg.wait_for_timeout(5000)
            ok("KARAMA: QA605U gone", await t("tk-frep-emp-QA605U").count() == 0)
            print("KARAMA empty msg:", await t("tk-frep-empty").count(), "emp rows:", await pg.locator("[data-testid^='tk-frep-emp-']").count())
            await t("tk-frep-store").select_option(""); await pg.wait_for_timeout(5000)
            ok("All stores: QA605U back", await t("tk-frep-emp-QA605U").count() == 1)
        else:
            ok("KARAMA option present", False, str(opts))
        # excel
        async with pg.expect_download(timeout=60000) as dl:
            await t("tk-frep-excel").click()
        d = await dl.value
        fn = d.suggested_filename; pth = "/tmp/" + fn; await d.save_as(pth)
        sz = os.path.getsize(pth)
        ok("excel downloaded", fn.startswith("fines-report-2026-11-to-2026-11") and fn.endswith(".xlsx") and sz > 1000, f"{fn} {sz}B")
        try:
            import openpyxl
            wb = openpyxl.load_workbook(pth); print("sheets:", wb.sheetnames)
        except Exception as e: print("xlsx open err", e)
        # mistake fines card
        await t("tk-fine-card").wait_for(state="visible", timeout=60000)
        mv = await t("tk-fine-month").input_value(); print("fine month:", mv)
        if mv != "2026-11":
            await t("tk-fine-month").fill("2026-11"); await pg.evaluate("tkFines()"); await pg.wait_for_timeout(5000)
        row = t("tk-fine-row-QA605U")
        await row.wait_for(timeout=60000)
        rt = await row.inner_text(); print("fine row:", rt.replace("\n", " | "))
        ok("chips T1..T5", all(f"QA605U-T{i}" in rt for i in range(1, 6)))
        cells = await row.locator("td").last.locator("div").all_inner_texts(); print("chips:", cells)
        c2 = next((c for c in cells if c.startswith("QA605U-T2")), "")
        c5 = next((c for c in cells if c.startswith("QA605U-T5")), "")
        ok("T2 same mistake label", "Same mistake — counted once (QA605U-T1)" in c2, c2)
        ok("T5 AED 50", "AED 50" in c5, c5)
        # settings
        await t("tk-fine-settings").locator("summary").click(); await pg.wait_for_timeout(500)
        st = await t("tk-fine-settings").inner_text()
        ok("weekly label", "Tuesday e-mail + WhatsApp to every store head" in st)
        ok("hour label", "Send from (UAE hour, Tuesday)" in st)
        ok("hour = 10", await t("mf-hour").input_value() == "10", await t("mf-hour").input_value())
        ok("count_from 2026-11-27", await t("mf-count-from").input_value() == "2026-11-27", await t("mf-count-from").input_value())
        ok("staff checkbox label", "WhatsApp + app message to the staff member on every mistake (n of the allowed, no amounts)" in st)
        await t("tk-fine-settings").scroll_into_view_if_needed()
        await pg.screenshot(path="/app/.qa_tmp/605_settings.jpg", quality=40, type="jpeg")
        # mail preview
        bt = await t("tk-fine-mail-preview").inner_text()
        ok("preview button text", "Tuesday 10:00 store e-mails — preview" in bt, bt)
        await t("tk-fine-mail-preview").click()
        await t("tk-fine-mail-table").wait_for(timeout=120000)
        hdr = await t("tk-fine-mail-table").locator("th").all_inner_texts(); print("mail headers:", hdr)
        ok("headers E-mail + WhatsApp", "E-mail" in hdr and "WhatsApp" in hdr)
        mt = await t("tk-fine-mail").inner_text()
        ok("note text", "sent Tuesday 10:00 by e-mail + WhatsApp to the head" in mt and "nothing was sent" in mt)
        hr = await t("tk-fine-mail-row-HAMDAN").locator("td").all_inner_texts() if await t("tk-fine-mail-row-HAMDAN").count() else []
        print("HAMDAN mail row:", hr)
        await t("tk-fine-mail-table").scroll_into_view_if_needed()
        await pg.screenshot(path="/app/.qa_tmp/605_mail.jpg", quality=40, type="jpeg")
        ok("no page errors", not errs, str(errs[:3]))
        ok("nothing blocked", not blocked, str(blocked))
        await b.close()
    print(f"\n{sum(1 for _, c in R if c)}/{len(R)} passed")

asyncio.run(main())
