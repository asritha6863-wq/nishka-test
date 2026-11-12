"""pt.512 Expo web UI (T1): trip stay card + check-out card + ratings, hotels screen stars/best-rated/comment, edit sheet + record sheet checkout time.
Run: python3 /app/tests/ui_pt512_expo.py <BK> <FR>  (after ui_pt512_portal.py so a rating exists)"""
import asyncio, sys, urllib.parse
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD, login  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
BK, FR = sys.argv[1:3]
API = f"{BASE_URL}/api/travel"
A = "qa512-a@example.com"
s = login()
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


async def t(pg, tid):
    loc = pg.locator(f"[data-testid='{tid}']")
    return await loc.first.inner_text() if await loc.count() else None


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE_URL)
        await ctx.add_init_script("window.__opened=[];window.open=function(u){window.__opened.push(String(u));return null;};")
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda dlg: asyncio.ensure_future(dlg.accept()))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(10000)
        try:
            await pg.goto(f"{BASE_URL}/travel/{BK}", wait_until="domcontentloaded")
            await pg.wait_for_selector("[data-testid='stay-card']", timeout=60000)
            await pg.locator("[data-testid='stay-card']").scroll_into_view_if_needed()
            d = await t(pg, "stay-dates")
            res("stay-dates", d and "by 11:00" in d, d)
            res("stay-rate hidden for 9001", await pg.locator("[data-testid='stay-rate']").count() == 0)
            r = await t(pg, "stay-ratings")
            res("stay-ratings", r and "TEST_ Clean rooms" in r, r)
            await pg.screenshot(path="/app/tests/pt512_expo_stay.png", full_page=False)
            await pg.click("[data-testid='stay-map']")
            await pg.wait_for_timeout(800)
            await pg.click("[data-testid='stay-share-whatsapp']")
            await pg.wait_for_timeout(800)
            op = await pg.evaluate("window.__opened")
            res("stay-map opens map link", any("maps.app.goo.gl/qa512" in u for u in op), op)
            wa = next((urllib.parse.unquote(u) for u in op if "wa.me" in u), "")
            res("whatsapp url w/o conf no", wa.startswith("https://wa.me/?text=") and "QA512 Hotel A" in wa and "QA512-SECRET-CONF" not in wa, wa)
            await pg.click("[data-testid='stay-share']")
            await pg.wait_for_timeout(1500)
            try:
                clip = await pg.evaluate("navigator.clipboard.readText()")
            except Exception as e:
                clip = f"ERR {e}"
            res("stay-share copies", "QA512 Hotel A" in clip, clip[:150])
            await pg.locator("[data-testid='checkout-card']").scroll_into_view_if_needed()
            w, x = await t(pg, "checkout-when"), await t(pg, "checkout-text")
            res("checkout-when", w and ("09:00" in w or "Sent" in w), w)
            res("checkout-text", x and "Check-out by: 11:00" in x and "Rate your stay" in x, x)
            await pg.screenshot(path="/app/tests/pt512_expo_checkout.png", full_page=False)
            n0 = len([h for h in s.get(f"{API}/requests/{BK}").json().get("history") or [] if h.get("action") == "checkout_reminder"])
            await pg.click("[data-testid='checkout-send']")
            await pg.wait_for_timeout(5000)
            n1 = len([h for h in s.get(f"{API}/requests/{BK}").json().get("history") or [] if h.get("action") == "checkout_reminder"])
            res("checkout-send from app", n1 == n0 + 1 and "Sent" in (await t(pg, "checkout-when") or ""), f"{n0}->{n1} · {await t(pg, 'checkout-when')}")
        except Exception as e:
            res("trip exception", False, str(e)[:300])
        try:
            await pg.goto(BASE_URL + "/travel/hotels", wait_until="domcontentloaded")
            await pg.wait_for_selector(f"[data-testid='hotel-row-{A}']", timeout=60000)
            st = await t(pg, f"hotel-row-{A}-stars")
            res("row stars", st and "4" in st, st)
            res("best-rated pill", await pg.locator(f"[data-testid='hotel-row-{A}-best-rated']").count() == 1)
            c0 = await t(pg, f"hotel-row-{A}-comment-0")
            res("comment-0", c0 and "TEST_ Clean rooms" in c0, c0)
            await pg.locator(f"[data-testid='hotel-row-{A}']").scroll_into_view_if_needed()
            await pg.screenshot(path="/app/tests/pt512_expo_hotels.png", full_page=False)
            await pg.click(f"[data-testid='hotel-row-{A}-edit']")
            await pg.wait_for_selector("[data-testid='hotel-edit-sheet']", timeout=10000)
            v = await pg.input_value("[data-testid='hotel-edit-checkout-time']")
            res("edit sheet checkout time 11:00", v == "11:00", v)
        except Exception as e:
            res("hotels exception", False, str(e)[:300])
        try:
            rid = s.get(f"{API}/requests/{FR}").json()["hotel_rfq"]["hotels"][0]["rfq_id"]
            await pg.goto(f"{BASE_URL}/travel/{FR}", wait_until="domcontentloaded")
            await pg.wait_for_selector(f"[data-testid='hotel-rfq-{rid}-record']", timeout=60000)
            await pg.click(f"[data-testid='hotel-rfq-{rid}-record']")
            await pg.wait_for_selector("[data-testid='hotel-record-sheet']", timeout=10000)
            res("record sheet hotel-rec-checkout-time", await pg.locator("[data-testid='hotel-rec-checkout-time']").count() == 1)
        except Exception as e:
            res("record sheet exception", False, str(e)[:300])
        print("PAGEERRORS", errs[:5])
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} PASS")

if __name__ == "__main__":
    asyncio.run(main())
