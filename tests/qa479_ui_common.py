"""pt.479 UI helpers (Expo web, mobile viewport)."""
from dotenv import dotenv_values
EXPO = dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/")
PW = "Qa!79dDfLqiSLYGav"
DIALOGS = []


async def new_page(b, eid, force_role=None):
    ctx = await b.new_context(viewport={"width": 430, "height": 900})
    pg = await ctx.new_page()
    if force_role:
        import json as _j
        async def _rw(route):
            resp = await route.fetch()
            try:
                data = await resp.json()
                if isinstance(data, dict) and isinstance(data.get("user"), dict):
                    data["user"]["role"] = force_role
                await route.fulfill(response=resp, body=_j.dumps(data), headers={**resp.headers, "content-type": "application/json"})
            except Exception:
                await route.fulfill(response=resp)
        await pg.route("**/api/login", _rw)

        async def _mods(route):
            resp = await route.fetch()
            try:
                data = await resp.json()
                tgt = data.get("modules") if isinstance(data.get("modules"), dict) else data
                tgt["appraisals"] = True
                await route.fulfill(response=resp, body=_j.dumps(data), headers={**resp.headers, "content-type": "application/json"})
            except Exception:
                await route.fulfill(response=resp)
        await pg.route("**/api/my-modules/**", _mods)

    async def on_dialog(d):
        DIALOGS.append((d.type, d.message))
        print(f"DIALOG[{d.type}]: {d.message}")
        await d.accept()
    pg.on("dialog", lambda d: __import__("asyncio").ensure_future(on_dialog(d)))
    pg.on("pageerror", lambda e: print("PAGEERROR:", str(e)[:200]))
    await pg.goto(EXPO + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    inputs = pg.locator("input")
    await inputs.nth(0).fill(eid)
    await inputs.nth(1).fill(PW)
    await pg.keyboard.press("Enter")
    for _ in range(60):
        await pg.wait_for_timeout(1000)
        if "login" not in pg.url and pg.url.rstrip("/") != EXPO:
            break
    await pg.wait_for_timeout(3000)
    print(f"LOGGED IN {eid}: {pg.url}")
    return ctx, pg


async def shot(pg, name):
    await pg.screenshot(path=f"/app/tests/shots/{name}.jpg", quality=40, type="jpeg")
