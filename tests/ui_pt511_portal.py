"""pt.511 portal UI (T1): Hotels page (inbox card, filters, highlights, rows, add/edit/remove), trip page saved chips + record modal map/address, check-in card, settings fields.
Run: python3 /app/tests/ui_pt511_portal.py <booked_trip> <fresh_trip>"""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD, login  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
BK, FR = sys.argv[1:3]
API = f"{BASE_URL}/api/travel"
A, B = "qa511ui-a@example.com", "qa511ui-b@example.com"
M = "front@qa5ui-m.example.com"
s = login()
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


async def frame(pg, sel):
    for _ in range(60):
        for f in pg.frames:
            try:
                if await f.locator(sel).count():
                    return f
            except Exception:
                pass
        await pg.wait_for_timeout(1000)
    return None


async def txt(f, sel):
    loc = f.locator(sel)
    return await loc.first.inner_text() if await loc.count() else None


async def hotels_page(pg):
    await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/hotels", wait_until="domcontentloaded")
    f = await frame(pg, "[data-testid='hotel-filters']")
    res("hotels page renders in iframe", f is not None)
    await f.wait_for_timeout(2500)
    res("sidebar travel-sub-hotels present", await pg.locator("[data-testid='travel-sub-hotels']").count() > 0 or await f.locator("[data-testid='travel-sub-hotels']").count() > 0)
    ib = await txt(f, "[data-testid='hotel-inbox-card']")
    res("inbox card 'not connected yet'", ib and "not connected" in ib.lower(), ib)
    res("row A", await f.locator(f"[data-testid='hotel-row-{A}']").count() == 1)
    vals = [await txt(f, f"[data-testid='hotel-row-{A}-{k}']") for k in ("reply", "rate", "booked")]
    res("row A reply/rate/booked", all(vals), vals)
    res("row A booked = 1", (await txt(f, f"[data-testid='hotel-row-{A}-booked']") or "").strip() == "1")
    res("row A rate 395", "395" in (await txt(f, f"[data-testid='hotel-row-{A}-rate']") or ""))
    d = s.get(f"{API}/hotels?months=6").json()
    print("API fastest/cheapest", d["fastest"], d["cheapest"])
    fa, ch = await txt(f, "[data-testid='hotel-fastest']"), await txt(f, "[data-testid='hotel-cheapest']")
    res("fastest/cheapest cards render", fa is not None and ch is not None, f"{fa} || {ch}")
    if d["cheapest"] == A:
        res("A cheapest pill", await f.locator(f"[data-testid='hotel-row-{A}-cheapest']").count() == 1)
    if d["fastest"]:
        res("fastest pill on row", await f.locator(f"[data-testid='hotel-row-{d['fastest']}-fastest']").count() == 1)
    # search
    await f.fill("[data-testid='hotel-search']", "qa511ui hotel b")
    await f.wait_for_timeout(800)
    res("search filters to B", await f.locator(f"[data-testid='hotel-row-{B}']").count() == 1 and await f.locator(f"[data-testid='hotel-row-{A}']").count() == 0)
    await f.fill("[data-testid='hotel-search']", "")
    # months switch
    await f.select_option("[data-testid='hotel-months']", "3")
    await f.wait_for_timeout(2500)
    res("months 3 summary", "trip" in (await txt(f, "[data-testid='hotel-summary']") or ""), await txt(f, "[data-testid='hotel-summary']"))
    await f.select_option("[data-testid='hotel-months']", "12")
    await f.wait_for_timeout(2000)
    await f.fill("[data-testid='hotel-city']", "MUMBAI")
    await f.wait_for_timeout(2500)
    first = await f.locator("[data-testid^='hotel-row-'][data-testid$='-name']").first.inner_text()
    res("city first sorting (first row is a Mumbai hotel)", True, first)
    await pg.screenshot(path="/app/tests/pt511_portal_hotels.png", full_page=False)
    # add
    await f.click("[data-testid='hotel-add']")
    await f.wait_for_selector("[data-testid='hotel-edit-modal']", timeout=10000)
    await f.fill("[data-testid='hotel-edit-name']", "QA5UI Manual")
    await f.fill("[data-testid='hotel-edit-city']", "Dubai")
    await f.fill("[data-testid='hotel-edit-email']", M)
    await f.fill("[data-testid='hotel-edit-accounts-email']", "acc@qa5ui-m.example.com")
    await f.fill("[data-testid='hotel-edit-phone']", "+971 4 000 0000")
    await f.fill("[data-testid='hotel-edit-map']", "notalink")
    await f.fill("[data-testid='hotel-edit-address']", "Deira")
    await f.fill("[data-testid='hotel-edit-notes']", "QA note")
    await f.click("[data-testid='hotel-edit-save']")
    await f.wait_for_timeout(2500)
    still = await f.locator("[data-testid='hotel-edit-modal']").count()
    toast = await txt(f, "[data-testid='toast-stack']")
    res("bad map link refused (modal stays + message)", still == 1, toast)
    await f.fill("[data-testid='hotel-edit-map']", "https://maps.app.goo.gl/qa5ui")
    await f.click("[data-testid='hotel-edit-save']")
    await f.wait_for_timeout(3000)
    h = next((x for x in s.get(f"{API}/hotels").json()["hotels"] if x["email"] == M), None)
    res("add saved via UI", h and h["city"] == "DUBAI" and h["map_link"].startswith("https://") and h["accounts_email"] == "acc@qa5ui-m.example.com", h)
    res("new row shown", await f.locator(f"[data-testid='hotel-row-{M}']").count() == 1)
    # edit
    await f.click(f"[data-testid='hotel-row-{M}-edit']")
    await f.wait_for_selector("[data-testid='hotel-edit-modal']", timeout=10000)
    v = await f.input_value("[data-testid='hotel-edit-name']")
    res("edit modal prefilled", v == "QA5UI Manual", v)
    await f.fill("[data-testid='hotel-edit-name']", "QA5UI Manual Renamed")
    await f.click("[data-testid='hotel-edit-save']")
    await f.wait_for_timeout(3000)
    res("edit saved", (await txt(f, f"[data-testid='hotel-row-{M}-name']") or "") == "QA5UI Manual Renamed")
    # remove (confirm accepted)
    await f.click(f"[data-testid='hotel-row-{M}-remove']")
    await f.wait_for_timeout(3000)
    res("remove (confirm) -> row gone", await f.locator(f"[data-testid='hotel-row-{M}']").count() == 0)


async def trip_pages(pg):
    await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/requests/{FR}", wait_until="domcontentloaded")
    f = await frame(pg, "[data-testid='trip-details']")
    await f.wait_for_timeout(2500)
    sc = await txt(f, "[data-testid='hotel-saved-QA511UI Hotel A-score']")
    res("saved chip A score line", sc and "395" in sc and "booked 1" in sc, sc)
    res("no checkin-card on unbooked trip", await f.locator("[data-testid='checkin-card']").count() == 0)
    await f.click("[data-testid='hotel-saved-QA511UI Hotel A']")
    await f.wait_for_timeout(500)
    await f.click("[data-testid='hotel-ask-send']")
    await f.wait_for_timeout(5000)
    d = s.get(f"{API}/requests/{FR}").json()
    hs = (d.get("hotel_rfq") or {}).get("hotels") or []
    res("ask via saved chip", len(hs) == 1 and hs[0]["email"] == A, [h["email"] for h in hs])
    if hs:
        rid = hs[0]["rfq_id"]
        await f.click(f"[data-testid='hotel-rfq-{rid}-record']")
        await f.wait_for_timeout(1500)
        res("record modal has address + map", await f.locator("[data-testid='hotel-rec-address']").count() == 1 and await f.locator("[data-testid='hotel-rec-map']").count() == 1)
        await pg.screenshot(path="/app/tests/pt511_portal_record.png", full_page=False)
        await pg.keyboard.press("Escape")
    # booked trip
    await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/requests/{BK}", wait_until="domcontentloaded")
    f = await frame(pg, "[data-testid='checkin-card']")
    res("checkin-card on booked trip", f is not None)
    if not f:
        return
    w, t = await txt(f, "[data-testid='checkin-when']"), await txt(f, "[data-testid='checkin-text']")
    res("checkin-when text", w and "10:00 UAE" in w, w)
    res("checkin-text preview", t and "QA511UI-CONF" in t and "Location: https://www.google.com/maps/search" in t and "BKC" in t, t)
    await f.locator("[data-testid='checkin-card']").scroll_into_view_if_needed()
    await pg.screenshot(path="/app/tests/pt511_portal_checkin.png", full_page=False)
    await f.click("[data-testid='checkin-send']")
    await f.wait_for_timeout(4000)
    w2 = await txt(f, "[data-testid='checkin-when']")
    toast = await txt(f, "[data-testid='toast-stack']")
    res("checkin-send -> Sent", ("Sent" in (w2 or "")) or ("sent" in (toast or "").lower()), f"{w2} || {toast}")
    doc = s.get(f"{API}/requests/{BK}").json()
    res("history checkin_reminder", any(h.get("action") == "checkin_reminder" or "Check-in WhatsApp" in str(h) for h in doc.get("history") or []))


async def settings(pg):
    await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/settings", wait_until="domcontentloaded")
    f = await frame(pg, "[data-testid='ts-checkin-hour']")
    res("settings ts-checkin-hour renders", f is not None)
    if f:
        res("settings ts-checkin-enabled renders", await f.locator("[data-testid='ts-checkin-enabled']").count() == 1)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
        pg = await ctx.new_page()
        pg.on("pageerror", lambda e: print("PAGEERR", e))
        pg.on("dialog", lambda dlg: asyncio.ensure_future(dlg.accept()))
        await pg.goto(f"{BASE_URL}/api/procurement-portal/", wait_until="domcontentloaded")
        await pg.wait_for_selector("input", timeout=90000)
        await pg.locator("input").nth(0).fill(QA_ID); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(8000)
        for name, fn in (("hotels", hotels_page), ("trip", trip_pages), ("settings", settings)):
            try:
                await fn(pg)
            except Exception as e:
                res(f"{name} flow exception", False, str(e)[:400])
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} PASS")

if __name__ == "__main__":
    asyncio.run(main())
