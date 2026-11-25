"""Capture tutorial screenshots (Expo web, phone size) → /app/backend/tutorial_assets/<name>.png
python3 cap2.py plan.json   ·  plan = {"<employee_id>": [["name", [actions...]], ...]}
actions: ["goto", "/route"] · ["text", "Visible text"] · ["tid", "testID"] · ["scroll", 600] · ["wait", 2000] · ["top"]"""
import asyncio
import json
import os
import re
import sys

from playwright.async_api import async_playwright

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r'QA_ADMIN_PASSWORD="?([^"\n]+)', open("/app/backend/.env").read()).group(1)
OUT = os.environ.get("CAP_OUT", "/app/backend/tutorial_assets")
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
CLEAN = """() => {
  for (const el of document.querySelectorAll('div')) {
    const t = el.innerText || '';
    if (t.startsWith('🛡️ PREVIEW') && t.length < 120) el.style.display = 'none';
    if (t.includes('Unexpected text node') && t.length < 200) el.style.display = 'none';
    const o = getComputedStyle(el).opacity;
    if (o === '0.08' || o === '0.15') el.style.visibility = 'hidden';
  }
}"""


async def scroll(pg, dy):
    await pg.evaluate("""(dy) => {
      const els = [...document.querySelectorAll('div')].filter(e => { const s = getComputedStyle(e); return (s.overflowY === 'auto' || s.overflowY === 'scroll') && e.scrollHeight > e.clientHeight + 20; });
      els.sort((a, b) => b.clientHeight - a.clientHeight);
      if (els[0]) els[0].scrollBy(0, dy); else window.scrollBy(0, dy);
    }""", dy)


async def run_user(p, eid, shots):
    b = await p.chromium.launch(executable_path=EXE)
    pg = await b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    await pg.goto(BASE + "/login")
    await pg.wait_for_timeout(5000)
    await pg.get_by_placeholder("Your ID").fill(eid)
    await pg.get_by_placeholder("Password").fill(PWD)
    await pg.get_by_test_id("login-button").click(force=True)
    await pg.wait_for_timeout(9000)
    for name, actions in shots:
        try:
            for a in actions:
                if a[0] == "goto":
                    await pg.goto(BASE + a[1])
                    await pg.wait_for_timeout(8000)
                elif a[0] == "text":
                    await pg.get_by_text(a[1], exact=a[2] if len(a) > 2 else False).first.click(force=True)
                    await pg.wait_for_timeout(2500)
                elif a[0] == "tid":
                    await pg.get_by_test_id(a[1]).first.click(force=True)
                    await pg.wait_for_timeout(2500)
                elif a[0] == "scroll":
                    await scroll(pg, a[1])
                elif a[0] == "wheel":
                    await pg.mouse.move(195, 560)
                    await pg.mouse.wheel(0, a[1])
                    await pg.wait_for_timeout(1200)
                elif a[0] == "wait":
                    await pg.wait_for_timeout(a[1])
            await pg.evaluate(CLEAN)
            await pg.wait_for_timeout(300)
            await pg.screenshot(path=f"{OUT}/{name}.png")
            print("ok", eid, name, flush=True)
        except Exception as e:  # noqa: BLE001
            print("fail", eid, name, str(e)[:200], flush=True)
    await b.close()


async def main():
    plan = json.load(open(sys.argv[1]))
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        await asyncio.gather(*[run_user(p, eid, shots) for eid, shots in plan.items()])


asyncio.run(main())
