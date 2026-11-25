"""Capture app screens (Expo web, phone size) as a QA account → /app/backend/tutorial_assets/raw/<name>.png
python3 cap.py <employee_id> name=/route [name=/route ...]"""
import asyncio
import os
import re
import sys

from playwright.async_api import async_playwright

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r'QA_ADMIN_PASSWORD="?([^"\n]+)', open("/app/backend/.env").read()).group(1)
OUT = "/app/backend/tutorial_assets/raw"


async def main():
    eid, shots = sys.argv[1], [a.split("=", 1) for a in sys.argv[2:]]
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        pg = await b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        await pg.goto(BASE + "/login")
        await pg.wait_for_timeout(5000)
        await pg.get_by_placeholder("Your ID").fill(eid)
        await pg.get_by_placeholder("Password").fill(PWD)
        await pg.get_by_test_id("login-button").click(force=True)
        await pg.wait_for_timeout(9000)
        for name, route in shots:
            try:
                await pg.goto(BASE + route)
                await pg.wait_for_timeout(9000)
                await pg.screenshot(path=f"{OUT}/{name}.png")
                print("ok", name, route)
            except Exception as e:  # noqa: BLE001
                print("fail", name, e)
        await b.close()


asyncio.run(main())
