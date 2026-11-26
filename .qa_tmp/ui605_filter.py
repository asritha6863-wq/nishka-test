"""pt.605 portal — store filter via injected KARAMA option + wider range repopulation check (read-only)."""
import asyncio, os
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = await (await b.new_context(viewport={"width": 1920, "height": 1080})).new_page()
        t = lambda k: pg.locator(f"[data-testid='{k}']")
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.fill("#login-emp-id", "9001"); await pg.fill("#login-pwd", PWD); await pg.press("#login-pwd", "Enter")
        await pg.wait_for_function("typeof currentUser!=='undefined' && currentUser && currentUser.employee_id", timeout=90000)
        await pg.evaluate("navigate('ticket-dashboard')")
        await t("tk-frep-emp-QA605U").wait_for(timeout=120000)
        await pg.evaluate("(()=>{const s=document.getElementById('tk-frep-store');const o=document.createElement('option');o.value='KARAMA';o.textContent='KARAMA';s.appendChild(o);})()")
        await t("tk-frep-store").select_option("KARAMA"); await pg.wait_for_timeout(6000)
        print("KARAMA: QA605U rows", await t("tk-frep-emp-QA605U").count(), "| empty msg:", await t("tk-frep-empty").inner_text() if await t("tk-frep-empty").count() else None)
        print("KARAMA stat mistakes:", await t("tk-frep-stat-mistakes").inner_text())
        await t("tk-frep-store").select_option(""); await pg.wait_for_timeout(6000)
        print("All stores: QA605U rows", await t("tk-frep-emp-QA605U").count())
        # wider range: does store list get repopulated?
        await t("tk-frep-from").fill("2026-01"); await t("tk-frep-from").dispatch_event("change"); await pg.wait_for_timeout(8000)
        opts = await t("tk-frep-store").locator("option").all_inner_texts()
        stores = await pg.evaluate("fetch(API+'/mistake-fines/report?from_month=2026-01&to_month=2026-11&store=').then(r=>r.json()).then(d=>d.stores)")
        print("2026-01..11 select options:", opts, "| API stores:", stores)
        print("emp rows:", await pg.locator("[data-testid^='tk-frep-emp-']").count(), await t("tk-frep-stat-mistakes").inner_text())
        await b.close()
asyncio.run(main())
