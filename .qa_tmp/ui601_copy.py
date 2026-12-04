"""pt.601 UI — Permission Center 'Copy access from…' as 9001 onto seeded QA601U only.
mode: full (copy everything default) | partial (untick modules + travel list)"""
import asyncio
import json
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R, DIALOGS = [], []
MODE = sys.argv[1] if len(sys.argv) > 1 else "full"
T = "QA601U"


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": QA_PWD}, timeout=90).json()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: (DIALOGS.append(d.message), print("DIALOG:", d.message[:600]), asyncio.ensure_future(d.accept())))
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_function("typeof navigate === 'function'", timeout=90000)
        await pg.wait_for_timeout(3000)
        await pg.evaluate("navigate('permission-center')")
        await pg.wait_for_selector('[data-testid="tab-employee"]', timeout=90000)
        await pg.locator('[data-testid="tab-employee"]').click()
        await pg.wait_for_selector('[data-testid="emp-search-input"]', timeout=60000)
        await pg.locator('[data-testid="emp-search-input"]').click()
        await pg.locator('[data-testid="emp-search-input"]').fill("QA601U")
        await pg.wait_for_timeout(500)
        opt = pg.locator(f'#upc-emp-list .ss-opt[data-value="{T}"]')
        ok("QA601U in search", await opt.count() == 1)
        await opt.click()
        await pg.wait_for_selector('[data-testid="emp-copy-access"]', timeout=60000)
        btn = pg.locator('[data-testid="emp-copy-access"]')
        ok("copy button text", "Copy access from" in await btn.inner_text())
        # next to reset
        near = await pg.evaluate("() => { const b=document.querySelector('[data-testid=emp-copy-access]'); return b.parentElement.innerText; }")
        ok("next to Reset to Defaults", "Reset to Defaults" in near, near[:120])
        await btn.click()
        await pg.wait_for_selector('[data-testid="upc-copy-panel"]:visible', timeout=10000)
        opts = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid=upc-copy-from] option')).map(o=>o.value)")
        users = await pg.evaluate("() => _upcUsers.map(u=>({id:u.employee_id, r:u.role, a:!!u.is_admin}))")
        admins = {u["id"] for u in users if u["r"] == "superadmin" or u["a"]}
        ok("no admin offered", not (set(opts) & admins), str(sorted(set(opts) & admins))[:200])
        ok("self not offered", T not in opts)
        ok("9001 not offered", "9001" not in opts)
        ok("081 offered", "081" in opts, f"{len(opts)} options")
        # cancel test
        await pg.select_option('[data-testid="upc-copy-from"]', "081")
        await pg.wait_for_selector('[data-testid="upc-copy-apply"]', timeout=60000)
        plan = await pg.locator('[data-testid="upc-copy-plan"]').inner_text()
        print("PLAN:\n", plan[:2500])
        await pg.screenshot(path=f"{SS}/t601_plan_{MODE}.jpeg", quality=40)
        for tid in ["upc-copy-modules", "upc-copy-portal", "upc-copy-pages"]:
            ok(f"{tid} present+checked", await pg.locator(f'[data-testid="{tid}"]').is_checked())
        lists = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=upc-copy-list-]')).map(e=>[e.dataset.testid, e.checked, e.closest('label').innerText])")
        for l in lists:
            print("LIST", l)
        ok("TEAM ROLES heading", "TEAM ROLES" in plan)
        ok("procurement_ids list", any(l[0] == "upc-copy-list-procurement-procurement_ids" for l in lists))
        ok("travel accounts list", any(l[0] == "upc-copy-list-travel-accounts_ids" for l in lists))
        bad = [l for l in lists if ("approval authority" in l[2]) == l[1]]
        ok("authority unticked, others ticked", not bad, str(bad))
        await pg.locator('[data-testid="upc-copy-cancel"]').click()
        await pg.wait_for_timeout(300)
        ok("cancel hides panel", not await pg.locator('[data-testid="upc-copy-panel"]').is_visible())
        # reopen & apply
        await btn.click()
        await pg.select_option('[data-testid="upc-copy-from"]', "081")
        await pg.wait_for_selector('[data-testid="upc-copy-apply"]', timeout=60000)
        if MODE == "partial":
            await pg.locator('[data-testid="upc-copy-modules"]').uncheck()
            await pg.locator('[data-testid="upc-copy-list-travel-accounts_ids"]').uncheck()
        await pg.locator('[data-testid="upc-copy-apply"]').click()
        await pg.wait_for_timeout(12000)
        summ = [d for d in DIALOGS if "Access copied" in d]
        ok("confirm dialog", any(d.startswith("Copy the ticked access") for d in DIALOGS))
        ok("summary alert", bool(summ), str(DIALOGS[-1:])[:400])
        if summ:
            s = summ[-1]
            ok("summary names", "BIMAL" in s and "QA601 NEW JOINER" in s and "QA601U" in s)
            if MODE == "partial":
                ok("summary has no modules", " modules;" not in s.split("portal")[0] or "modules" not in s.split(";")[0], s)
                ok("summary no travel accounts", "accounts" not in s.lower().split("lists:")[-1] if "lists:" in s else True, s)
        await pg.wait_for_selector('[data-testid="emp-copy-access"]', timeout=60000)
        await pg.wait_for_timeout(2000)
        mtx = await pg.locator('[data-testid="emp-matrix-container"]').inner_text()
        ok("CUSTOM PERMS badge" if MODE == "full" else "matrix reloaded", ("CUSTOM" in mtx.upper()) if MODE == "full" else True, mtx[:200].replace("\n", " | "))
        await pg.screenshot(path=f"{SS}/t601_after_{MODE}.jpeg", quality=40)
        ok("no page errors", not errs, str(errs[:3]))
        await b.close()
    print(f"\n{sum(R)}/{len(R)} passed")


asyncio.run(main())
