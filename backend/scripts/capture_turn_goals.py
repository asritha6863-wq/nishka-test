"""Capture the Stock Turn -> Turn Goals & Targets modal for the In-App Manual.
Logs into the portal headlessly, opens Stock Turn, clicks Turn Goals, and
screenshots the modal (max-height lifted so the whole window is captured).
Saves to static/img/manual-turn-goals.png.
"""
import os, time
from playwright.sync_api import sync_playwright

API = "https://nishka-one-preview-5.preview.emergentagent.com"
IMG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "img")
EMP = os.environ.get("SHOT_EMP", "superadmin")
PWD = os.environ.get("SHOT_PWD", "25101986")
OUT = os.path.join(IMG_DIR, "manual-turn-goals.png")


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path="/pw-browsers/chromium_headless_shell-1208/chrome-linux/headless_shell", args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page()
        page.set_viewport_size({"width": 1400, "height": 1400})
        page.goto(API + "/api/portal", wait_until="load", timeout=90000)
        time.sleep(3)
        page.fill("#login-emp-id", EMP)
        page.fill("#login-emp-id", EMP)
        page.fill("#login-pwd", PWD)
        page.click("#login-btn")
        page.wait_for_function("document.getElementById('login-screen') && document.getElementById('login-screen').style.display==='none'", timeout=40000)
        time.sleep(2)
        page.evaluate("navigate('stock-turn')")
        # wait for the Turn Goals button to appear (data loaded)
        page.wait_for_selector("[data-testid=st-goals-btn]", timeout=45000)
        time.sleep(2)
        page.click("[data-testid=st-goals-btn]")
        page.wait_for_selector("#st-goals-overlay", timeout=15000)
        time.sleep(1.5)
        # Lift the inner modal's max-height/overflow so the whole window renders,
        # then screenshot just the modal card element for a clean crop.
        page.evaluate("""
            const ov = document.getElementById('st-goals-overlay');
            const card = ov && ov.firstElementChild;
            if (card) { card.style.maxHeight='none'; card.style.overflow='visible'; }
            ov.style.alignItems='flex-start';
        """)
        time.sleep(1)
        card = page.query_selector("#st-goals-overlay > div")
        card.screenshot(path=OUT)
        browser.close()
    kb = os.path.getsize(OUT) / 1024
    print("WROTE manual-turn-goals.png (%.0f KB)" % kb)


if __name__ == "__main__":
    run()
