"""pt.511 Expo web UI (T1): /travel link → hotels screen (inbox, months chips, search, rows, add/edit sheet), trip saved chips score, record sheet map/address, check-in card.
Run: python3 /app/tests/ui_pt511_expo.py <booked_trip> <fresh_trip>"""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD, login  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
BK, FR = sys.argv[1:3]
API = f"{BASE_URL}/api/travel"
A, B, M = "qa511ui-a@example.com", "qa511ui-b@example.com", "front@qa5ui-x.example.com"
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
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda dlg: asyncio.ensure_future(dlg.accept()))
        await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(10000)
        try:
            await pg.goto(BASE_URL + "/travel", wait_until="domcontentloaded")
            await pg.wait_for_selector("[data-testid='travel-link-hotels']", timeout=60000)
            await pg.click("[data-testid='travel-link-hotels']")
            await pg.wait_for_selector("[data-testid='travel-hotels']", timeout=30000)
            await pg.wait_for_selector(f"[data-testid='hotel-row-{A}']", timeout=30000)
            res("travel-link-hotels -> hotels screen", True)
            res("inbox state", "not connected" in (await t(pg, "hotel-inbox-state") or await t(pg, "hotel-inbox-card") or "").lower(), await t(pg, "hotel-inbox-card"))
            vals = [await t(pg, f"hotel-row-{A}-{k}") for k in ("reply", "rate", "booked")]
            res("row A reply/rate/booked", all(vals) and "395" in vals[1] and "1" in vals[2], vals)
            res("summary", bool(await t(pg, "hotel-summary")), await t(pg, "hotel-summary"))
            await pg.screenshot(path="/app/tests/pt511_expo_hotels.png", full_page=False)
            for m in ("3", "12", "6"):
                await pg.click(f"[data-testid='hotel-months-{m}']")
                await pg.wait_for_timeout(2000)
            res("months chips clickable", await pg.locator(f"[data-testid='hotel-row-{A}']").count() == 1, await t(pg, "hotel-summary"))
            await pg.fill("[data-testid='hotel-search']", "hotel b")
            await pg.wait_for_timeout(1000)
            res("search filters", await pg.locator(f"[data-testid='hotel-row-{B}']").count() == 1 and await pg.locator(f"[data-testid='hotel-row-{A}']").count() == 0)
            await pg.fill("[data-testid='hotel-search']", "")
            # add via sheet
            await pg.click("[data-testid='hotel-add']")
            await pg.wait_for_selector("[data-testid='hotel-edit-sheet']", timeout=10000)
            for k, v in (("name", "QA5UI Expo"), ("city", "abu dhabi"), ("email", M), ("accounts-email", "acc@qa5ui-x.example.com"), ("map", "https://maps.app.goo.gl/qa5x"), ("address", "Corniche")):
                await pg.fill(f"[data-testid='hotel-edit-{k}']", v)
            await pg.click("[data-testid='hotel-edit-save']")
            await pg.wait_for_timeout(3000)
            h = next((x for x in s.get(f"{API}/hotels").json()["hotels"] if x["email"] == M), None)
            res("add via app sheet", bool(h) and h["city"] == "ABU DHABI", h)
            await pg.wait_for_selector(f"[data-testid='hotel-row-{M}-edit']", timeout=10000)
            await pg.click(f"[data-testid='hotel-row-{M}-edit']")
            await pg.wait_for_selector("[data-testid='hotel-edit-sheet']", timeout=10000)
            res("edit sheet prefilled", await pg.input_value("[data-testid='hotel-edit-name']") == "QA5UI Expo")
            await pg.fill("[data-testid='hotel-edit-name']", "QA5UI Expo Renamed")
            await pg.click("[data-testid='hotel-edit-save']")
            await pg.wait_for_timeout(3000)
            h = next((x for x in s.get(f"{API}/hotels").json()["hotels"] if x["email"] == M), None)
            res("edit via app sheet", bool(h) and h["name"] == "QA5UI Expo Renamed", h and h["name"])
            if h:
                s.delete(f"{API}/hotels/{h['hotel_id']}")
        except Exception as e:
            res("hotels screen exception", False, str(e)[:300])
        try:
            await pg.goto(f"{BASE_URL}/travel/{FR}", wait_until="domcontentloaded")
            await pg.wait_for_selector("[data-testid='hotel-saved-QA511UI Hotel A-score']", timeout=60000)
            sc = await t(pg, "hotel-saved-QA511UI Hotel A-score")
            res("saved chip score", "395" in sc and "booked 1" in sc, sc)
            r = s.post(f"{API}/requests/{FR}/hotel/ask", json={"hotels": [{"name": "QA511UI Hotel B", "email": B}]}, timeout=60).json()
            rid = r["hotel_rfq"]["hotels"][0]["rfq_id"]
            await pg.reload(wait_until="domcontentloaded")
            await pg.wait_for_selector(f"[data-testid='hotel-rfq-{rid}-record']", timeout=60000)
            await pg.click(f"[data-testid='hotel-rfq-{rid}-record']")
            await pg.wait_for_selector("[data-testid='hotel-record-sheet']", timeout=10000)
            res("record sheet address + map", await pg.locator("[data-testid='hotel-rec-address']").count() == 1 and await pg.locator("[data-testid='hotel-rec-map']").count() == 1)
        except Exception as e:
            res("trip fresh exception", False, str(e)[:300])
        try:
            await pg.goto(f"{BASE_URL}/travel/{BK}", wait_until="domcontentloaded")
            await pg.wait_for_selector("[data-testid='checkin-card']", timeout=60000)
            await pg.locator("[data-testid='checkin-card']").scroll_into_view_if_needed()
            w, x = await t(pg, "checkin-when"), await t(pg, "checkin-text")
            res("checkin-when", "10:00" in (w or ""), w)
            res("checkin-text", "QA511UI-CONF" in (x or "") and "Location:" in (x or ""), x)
            await pg.screenshot(path="/app/tests/pt511_expo_checkin.png", full_page=False)
            n0 = len([h for h in s.get(f"{API}/requests/{BK}").json().get("history") or [] if "Check-in WhatsApp" in str(h)])
            await pg.click("[data-testid='checkin-send']")
            await pg.wait_for_timeout(4000)
            n1 = len([h for h in s.get(f"{API}/requests/{BK}").json().get("history") or [] if "Check-in WhatsApp" in str(h)])
            res("checkin-send from app", n1 == n0 + 1, f"{n0}->{n1} · {await t(pg, 'checkin-when')}")
        except Exception as e:
            res("checkin exception", False, str(e)[:300])
        print("PAGEERRORS", errs[:5])
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} PASS")

if __name__ == "__main__":
    asyncio.run(main())
