"""pt.597 — Static admin portal Tutorials page as QA admin 9001. Presses no tu-lang-* chip (would re-run AI translation)."""
import asyncio
import json
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
R, DIALOGS = [], []
KEYS = ["tickets", "attendance", "procurement", "walkins_crm", "incentives"]


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


async def main():
    lr = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": QA_PWD}, timeout=90).json()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, accept_downloads=True)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: (DIALOGS.append(d.message), print("DIALOG:", d.message), asyncio.ensure_future(d.accept())))
        trans_posts = []
        pg.on("request", lambda r: trans_posts.append(r.url) if "/tutorials/admin/translate" in r.url else None)
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.context.add_cookies([{"name": "nishka_portal_session", "value": lr["access_token"], "domain": pg.url.split("/")[2], "path": "/api", "httpOnly": True, "secure": True, "sameSite": "Strict"}]); await pg.evaluate("(u) => localStorage.setItem('portal_user', u)", json.dumps(lr.get("user") or {}))   # pt.609 — the portal session is an HttpOnly cookie
        await pg.goto(f"{BASE_URL}/api/portal", wait_until="domcontentloaded")
        await pg.wait_for_selector('[data-testid="nav-tutorials"]', timeout=90000)
        nav = await pg.locator('[data-testid="nav-tutorials"]').inner_text()
        ok("nav-tutorials label", "Tutorials (send to team)" in nav, nav)
        await pg.locator('[data-testid="nav-tutorials"]').click()
        await pg.wait_for_selector('[data-testid="tu-table"]', timeout=90000)
        rows = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tu-row-\"]')).map(e=>e.getAttribute('data-testid').slice(7))")
        ok("5 rows", sorted(rows) == sorted(KEYS), str(rows))
        bad = []
        for k in KEYS:
            for l in ["ml", "tl", "hi"]:
                t = (await pg.locator(f'[data-testid="tu-lang-{k}-{l}"]').inner_text()).strip()
                if t != "ready":
                    bad.append(f"{k}-{l}:{t}")
        ok("all lang chips ready", not bad, str(bad))
        await pg.screenshot(path=f"{SS}/t597_portal_table.jpeg", quality=40)
        # preview
        await pg.locator('[data-testid="tu-preview-tickets"]').click()
        await pg.wait_for_selector('[data-testid="tu-preview-step-0"]', timeout=60000)
        await pg.wait_for_timeout(8000)
        n = await pg.locator('[data-testid^="tu-preview-step-"]').count()
        imgs = await pg.evaluate("() => Array.from(document.querySelectorAll('#tu-preview img')).map(i=>[i.complete,i.naturalWidth])")
        ok("preview 11 steps", n == 11, str(n))
        ok("preview images load", imgs and all(w > 0 for _, w in imgs), str(imgs))
        await pg.screenshot(path=f"{SS}/t597_portal_preview.jpeg", quality=40)
        en0 = await pg.locator('[data-testid="tu-preview-step-0"]').inner_text()
        await pg.locator('[data-testid="tu-preview-lang-ml"]').click()
        await pg.wait_for_timeout(8000)
        ml0 = await pg.locator('[data-testid="tu-preview-step-0"]').inner_text()
        ok("preview lang ml switches", ml0 != en0 and any('\u0d00' <= c <= '\u0d7f' for c in ml0), ml0[:80])
        await pg.locator('[data-testid="tu-preview-lang-hi"]').click(); await pg.wait_for_timeout(8000)
        hi0 = await pg.locator('[data-testid="tu-preview-step-0"]').inner_text()
        ok("preview lang hi switches", any('\u0900' <= c <= '\u097f' for c in hi0), hi0[:80])
        await pg.locator('[data-testid="tu-preview-close"]').click()
        # downloads
        for fmt in ["pdf", "pptx"]:
            try:
                async with ctx.expect_page(timeout=60000) as pi:
                    await pg.locator(f'[data-testid="tu-dl-{fmt}-tickets"]').click()
                np_ = await pi.value
                info = np_.url[:120]
                # new tab may become a download; check status via request
                await pg.wait_for_timeout(3000)
                st = await pg.evaluate("async (u) => { const r = await fetch(u); return [r.status, r.headers.get('content-type'), (await r.blob()).size] }", np_.url) if np_.url.startswith("http") else None
                ok(f"portal download {fmt}", st and st[0] == 200 and st[2] > 1000, f"{info} {st}")
                await np_.close()
            except Exception as e:
                ok(f"portal download {fmt}", False, str(e)[:120])
        # send form
        await pg.locator('[data-testid="tu-send-tickets"]').click()
        await pg.wait_for_selector('[data-testid="tu-send-card"] >> visible=true', timeout=20000)
        has = {t: await pg.locator(f'[data-testid="{t}"]').count() for t in ["tu-everyone", "tu-ids", "tu-note", "tu-send-check", "tu-send-go"]}
        stores = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tu-store-\"]')).map(e=>e.getAttribute('data-testid'))")
        roles = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tu-role-\"]')).map(e=>e.getAttribute('data-testid'))")
        ok("send card fields", all(has.values()) and stores and len(roles) == 5, f"{has} stores={len(stores)} roles={roles}")
        await pg.locator('[data-testid="tu-everyone"]').check()
        await pg.locator('[data-testid="tu-send-check"]').click(); await pg.wait_for_timeout(8000)
        out = await pg.locator('[data-testid="tu-send-out"]').inner_text()
        ppl = await pg.locator('[data-testid="tu-send-people"]').inner_text()
        ok("check N people will get it", "3 people will get it" in out, out)
        ok("people names listed", all(x in ppl for x in ["9011", "9012", "9013"]), ppl.replace("\n", " | "))
        # role filter
        await pg.locator('[data-testid="tu-everyone"]').uncheck()
        await pg.locator('[data-testid="tu-role-employee"]').check()
        await pg.locator('[data-testid="tu-send-check"]').click(); await pg.wait_for_timeout(8000)
        print("role=employee check:", await pg.locator('[data-testid="tu-send-out"]').inner_text(), "|", (await pg.locator('[data-testid="tu-send-people"]').inner_text()).replace("\n", " | "))
        await pg.locator('[data-testid="tu-role-employee"]').uncheck()
        await pg.locator('[data-testid="tu-ids"]').fill("9013")
        await pg.locator('[data-testid="tu-send-check"]').click(); await pg.wait_for_timeout(8000)
        print("ids=9013 check:", await pg.locator('[data-testid="tu-send-out"]').inner_text())
        await pg.locator('[data-testid="tu-ids"]').fill("")
        await pg.locator('[data-testid="tu-everyone"]').check()
        await pg.locator('[data-testid="tu-note"]').fill("TEST_ QA pt597 portal please ignore")
        before = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tu-sent-\"]')).map(e=>e.getAttribute('data-testid'))")
        d0 = len(DIALOGS)
        await pg.locator('[data-testid="tu-send-go"]').click(); await pg.wait_for_timeout(15000)
        ok("confirm dialog", any("Send this guide to 3 people" in m for m in DIALOGS[d0:]), str(DIALOGS[d0:]))
        msg = await pg.locator('[data-testid="tu-msg"]').inner_text()
        st = await pg.locator('[data-testid="tu-msg"]').get_attribute("style")
        ok("tu-msg success", bool(msg) and "ECFDF5" in (st or "").upper().replace("#", ""), msg)
        await pg.wait_for_timeout(3000)
        after = await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tu-sent-\"]')).map(e=>e.getAttribute('data-testid'))")
        new = [a for a in after if a not in before]
        ok("new row in tu-sends", len(new) == 1, str(new))
        if new:
            sid = new[0][len("tu-sent-"):]
            print("row:", (await pg.locator(f'[data-testid="{new[0]}"]').inner_text()).replace("\n", " | "))
            await pg.locator(f'[data-testid="tu-people-{sid}"]').click()
            await pg.wait_for_selector(f'[data-testid="tu-people-list-{sid}"]', timeout=30000)
            pl = await pg.locator(f'[data-testid="tu-people-list-{sid}"]').inner_text()
            ok("who opened lists 3", pl.count("—") == 3, pl.replace("\n", " | "))
            await pg.screenshot(path=f"{SS}/t597_portal_sends.jpeg", quality=40)
            d0 = len(DIALOGS)
            if await pg.locator(f'[data-testid="tu-remind-{sid}"]').count():
                await pg.locator(f'[data-testid="tu-remind-{sid}"]').click(); await pg.wait_for_timeout(10000)
                m2 = await pg.locator('[data-testid="tu-msg"]').inner_text()
                ok("remind works", bool(DIALOGS[d0:]) and "ECFDF5" in ((await pg.locator('[data-testid="tu-msg"]').get_attribute("style")) or "").upper().replace("#", ""), m2)
            else:
                ok("remind button present", False)
            print("SEND_ID", sid)
        ok("no translate POST fired", not trans_posts, str(trans_posts))
        print("page errors:", errs[:5])
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")

asyncio.run(main())
