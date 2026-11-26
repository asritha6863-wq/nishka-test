import asyncio, os
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = await (await b.new_context(viewport={"width":1920,"height":1080})).new_page()
        await pg.goto(BASE + "/api/portal"); await pg.fill("#login-emp-id","9001"); await pg.fill("#login-pwd",PWD); await pg.press("#login-pwd","Enter")
        await pg.wait_for_function("typeof currentUser!=='undefined' && currentUser && currentUser.employee_id", timeout=90000)
        await pg.evaluate("navigate('users')"); await pg.locator("tr.user-row").first.wait_for(timeout=90000)
        for e in ["QA604UA","QA604UB"]:
            r = pg.locator(f"tr.user-row[data-eid='{e}']")
            print(e, await r.count(), await r.first.get_attribute("data-status") if await r.count() else None, (await r.first.inner_text()).replace("\n"," | ")[:200] if await r.count() else "")
        btns = await pg.locator("button, [onclick]").filter(has_text="nactive").all_inner_texts(); print("inactive filters:", btns[:5])
        await b.close()
asyncio.run(main())
