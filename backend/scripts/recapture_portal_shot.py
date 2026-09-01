"""Re-capture a portal module screenshot for the In-App Manual.

Logs into the web Admin Portal headlessly and screenshots a module page at
1920x1080 into static/img/<out>. Reusable for any module key.
Usage: python scripts/recapture_portal_shot.py <module_key> <out_filename> [wait_secs]
Example: python scripts/recapture_portal_shot.py crm-admin manual-crm.png 18
"""
import os
import sys
import time
from playwright.sync_api import sync_playwright

API = "https://jewelry-inventory-73.preview.emergentagent.com"
IMG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "img")
EMP = os.environ.get("SHOT_EMP", "superadmin")
PWD = os.environ.get("SHOT_PWD", "25101986")


def capture(module_key, out_name, wait_secs=16):
    out = os.path.join(IMG_DIR, out_name)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path="/pw-browsers/chromium_headless_shell-1208/chrome-linux/headless_shell", args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(API + "/api/portal", wait_until="load", timeout=90000)
        time.sleep(3)
        page.fill("#login-emp-id", EMP)
        page.fill("#login-pwd", PWD)
        page.click("#login-btn")
        # wait for the SPA to leave the login screen
        page.wait_for_function("document.getElementById('login-screen') && document.getElementById('login-screen').style.display==='none'", timeout=40000)
        time.sleep(2)
        page.evaluate("navigate('%s')" % module_key)
        # give the module time to load its data (shared Atlas can be slow)
        deadline = time.time() + wait_secs
        while time.time() < deadline:
            body = page.evaluate("document.body.innerText || ''")
            if "Loading CRM" not in body and "Loading..." not in body:
                # small settle once the loading text is gone
                time.sleep(2.5)
                break
            time.sleep(1.5)
        time.sleep(1.5)
        page.screenshot(path=out, full_page=False)
        browser.close()
    kb = os.path.getsize(out) / 1024
    print("WROTE %s (%.0f KB)" % (out_name, kb))


if __name__ == "__main__":
    mod = sys.argv[1] if len(sys.argv) > 1 else "crm-admin"
    out = sys.argv[2] if len(sys.argv) > 2 else "manual-crm.png"
    secs = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    capture(mod, out, secs)
