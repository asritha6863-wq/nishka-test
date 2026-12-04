"""Security review 02/12/2026, P0-05 — admin portal Task Management: stored markup (older tasks) renders as text, never runs.
Nothing is written: the task list is answered by the test itself (page.route)."""
import asyncio
import json
import os

from dotenv import load_dotenv
from playwright.async_api import async_playwright

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
EVIL = '<img src=x onerror="window.__xss=(window.__xss||0)+1">'
TASK = {"task_id": "TASK-XSSQA", "title": EVIL + "legacy title", "description": "<script>window.__xss=99</script>desc " + EVIL, "priority": "high" + EVIL, "status": "created",
        "assigned_to": "9013", "assigned_by": "9011" + EVIL, "category": "general" + EVIL, "due_date": "2026-12-31" + EVIL, "created_at": "2026-12-01T10:00:00+00:00",
        "comments": [{"employee_id": "9011", "employee_name": "Name" + EVIL, "text": "comment " + EVIL, "created_at": "2026-12-01T10:00:00+00:00"}],
        "subtasks": [{"idx": 0, "title": "sub " + EVIL, "completed": True, "completed_by": "9011" + EVIL}], "dependencies": ["dep" + EVIL],
        "is_recurring": True, "recurrence_pattern": "daily" + EVIL,
        "activity_log": [{"action": "created" + EVIL, "by": "9011" + EVIL, "at": "2026-12-01T10:00:00+00:00", "details": "det " + EVIL}]}
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = await (await b.new_context(viewport={"width": 1600, "height": 1000})).new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.route("**/api/tasks?limit=500", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"tasks": [TASK], "total": 1})))
        await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
        await pg.fill("#login-emp-id", "9001")
        await pg.fill("#login-pwd", PWD)
        await pg.press("#login-pwd", "Enter")
        await pg.wait_for_function("typeof currentUser!=='undefined' && currentUser && currentUser.employee_id", timeout=90000)
        await pg.evaluate("navigate('task-management')")
        await pg.locator("[data-testid='tm-view-list']").wait_for(state="visible", timeout=90000)
        await pg.wait_for_timeout(1200)
        body = await pg.locator("#content").inner_text()
        ok("kanban: the markup is shown as text", "legacy title" in body and "<img src=x" in body, body[:200])
        await pg.locator("[data-testid='tm-view-list']").click()
        await pg.locator("[data-testid='tm-list-table']").wait_for(state="visible", timeout=30000)
        ok("list: the markup is shown as text", "<img src=x" in await pg.locator("[data-testid='tm-list-table']").inner_text())
        await pg.evaluate("tmShowDetail('TASK-XSSQA')")
        await pg.locator("[data-testid='tm-detail-panel']").wait_for(state="visible", timeout=30000)
        det = await pg.locator("[data-testid='tm-detail-panel']").inner_text()
        ok("detail: title, description, comment, subtask and log are text", all(k in det for k in ("legacy title", "desc ", "comment ", "sub ", "<script>")), det[:300])
        await pg.wait_for_timeout(800)
        ok("no injected element exists and no script ran", await pg.evaluate("document.querySelectorAll('img[src=\"x\"]').length") == 0 and await pg.evaluate("window.__xss") is None,
           await pg.evaluate("window.__xss"))
        await pg.screenshot(path="/tmp/sec_tasks.png")
        ok("no page errors", not errs, errs[:3])
        await b.close()
    print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")


asyncio.run(main())
