"""pt.510 Expo web UI (T1): hotel-only trip as 9001 — progress/prefs, ask, record sheet, options pick w/ prefs, booking card chips, record conf, new-request form fields, desk upload.
Run: python3 /app/tests/ui_pt510_expo.py <trip_fresh> <trip_docs>"""
import asyncio, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD, login  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
T, D = sys.argv[1:3]
API = f"{BASE_URL}/api/travel"
s = login()
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, info, flush=True)


async def tid_list(pg):
    return await pg.evaluate("() => [...document.querySelectorAll('[data-testid]')].map(e => e.dataset.testid).filter(x => /hotel|option|desk-upload|passport|travel-/.test(x))")


async def openp(pg, path, sel):
    await pg.goto(BASE_URL + path, wait_until="domcontentloaded")
    await pg.wait_for_selector(f"[data-testid='{sel}']", timeout=60000)
    await pg.wait_for_timeout(1500)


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
            await openp(pg, f"/travel/{T}", "hotel-progress")
            body = await pg.inner_text("body")
            i = body.lower().find("passport")
            res("E no 'Passport details not yet confirmed' for hotel-only", "Passport details not yet confirmed" not in body, body[max(0, i - 150):i + 150].replace("\n", " | ") if i >= 0 else "no passport text at all")
            pr = pg.locator("[data-testid='hotel-progress-prefs']")
            res("E hotel-progress-prefs", await pr.count() == 1 and "Early check-in please" in await pr.inner_text(), await pr.inner_text() if await pr.count() else "")
            print("TESTIDS", await tid_list(pg))
            await pg.fill("[data-testid='hotel-ask-name-0']", "QA510 Expo H1")
            await pg.fill("[data-testid='hotel-ask-email-0']", "qa510-x1@example.com")
            await pg.click("[data-testid='hotel-ask-send']")
            await pg.wait_for_timeout(5000)
            d = s.get(f"{API}/requests/{T}").json()
            hs = (d.get("hotel_rfq") or {}).get("hotels") or []
            res("E ask hotel via app", len(hs) == 1, d["status"])
            rid = hs[0]["rfq_id"]
            await pg.wait_for_selector(f"[data-testid='hotel-rfq-{rid}-record']", timeout=15000)
            await pg.click(f"[data-testid='hotel-rfq-{rid}-record']")
            await pg.wait_for_selector("[data-testid='hotel-record-sheet']", timeout=10000)
            await pg.fill("[data-testid='hotel-rec-rate']", "350")
            await pg.fill("[data-testid='hotel-rec-accounts-email']", "acc@qa510-x1.example.com")
            await pg.click("[data-testid='hotel-rec-save']")
            await pg.wait_for_timeout(6000)
            d = s.get(f"{API}/requests/{T}").json()
            res("E reply recorded -> options auto-sent", d["status"] == "options_sent", d["status"])
            await openp(pg, f"/travel/{T}", "options-panel")
            print("TESTIDS2", await tid_list(pg))
            oid = d["options"]["hotel"][0]["option_id"]
            opt = pg.locator(f"[data-testid='hotel-option-{oid}']")
            if await opt.count():
                await opt.first.click()
            res("E options-hotel-prefs present", await pg.locator("[data-testid='options-hotel-prefs']").count() == 1)
            await pg.click("[data-testid='options-hotel-breakfast']")
            await pg.fill("[data-testid='options-hotel-requests']", "Late check-out app")
            await pg.click("[data-testid='options-select-btn']")
            await pg.wait_for_timeout(6000)
            d = s.get(f"{API}/requests/{T}").json()
            res("E selected with prefs", d["status"] == "option_selected", f"{d['status']} {(d.get('selection') or {}).get('hotel_prefs')}")
            await openp(pg, f"/travel/{T}", "hotel-booking-card")
            acc = await pg.input_value("[data-testid='hotel-booking-accounts-email']")
            res("E booking accounts e-mail prefilled", acc == "acc@qa510-x1.example.com", acc)
            chips = [await pg.locator(f"[data-testid='hotel-booking-paymode-{m}']").count() for m in ("prepaid", "bill_after", "pay_at_checkin")]
            res("E 3 paymode chips", chips == [1, 1, 1], str(chips))
            await pg.fill("[data-testid='hotel-booking-email']", "frontdesk@qa510-x1.example.com")
            await pg.click("[data-testid='hotel-booking-paymode-pay_at_checkin']")
            await pg.click("[data-testid='hotel-booking-send']")
            await pg.wait_for_timeout(6000)
            d = s.get(f"{API}/requests/{T}").json()
            res("E booking request pay_at_checkin", d["status"] == "hotel_requested" and d["hotel_booking"]["payment_mode"] == "pay_at_checkin" and d["hotel_booking"]["hotel"]["accounts_email"] == "acc@qa510-x1.example.com", d["status"])
            await pg.wait_for_selector("[data-testid='hotel-record-btn']", timeout=15000)
            await pg.click("[data-testid='hotel-record-btn']")
            await pg.wait_for_selector("[data-testid='hotel-rec-conf']", timeout=10000)
            res("E booking-stage conf + amount fields", await pg.locator("[data-testid='hotel-rec-amount']").count() == 1 and await pg.locator("[data-testid='hotel-rec-payment-details']").count() == 0)
            await pg.click("[data-testid='hotel-rec-save']")
            await pg.wait_for_timeout(3000)
            d = s.get(f"{API}/requests/{T}").json()
            res("E save without conf blocked", d["status"] == "hotel_requested", d["status"])
            await pg.fill("[data-testid='hotel-rec-conf']", "QA510-EXPO-1")
            await pg.click("[data-testid='hotel-rec-save']")
            await pg.wait_for_timeout(6000)
            d = s.get(f"{API}/requests/{T}").json()
            res("E booked", d["status"] == "booked", d["status"])
            await pg.wait_for_timeout(1500)
            res("E pay-at-hotel progress note", await pg.locator("[data-testid='hotel-progress-pay-at-hotel']").count() == 1)
            await pg.screenshot(path="/app/tests/pt510_expo_T.png")
        except Exception as e:
            res("E trip flow exception", False, str(e)[:300])
            await pg.screenshot(path="/app/tests/pt510_expo_err.png")
        try:
            await openp(pg, "/travel/new?mode=hotel", "travel-breakfast")
            res("E new form travel-breakfast + travel-hotel-requests", await pg.locator("[data-testid='travel-hotel-requests']").count() == 1)
        except Exception as e:
            res("E new form", False, str(e)[:200])
        try:
            await openp(pg, f"/travel/{D}", "desk-upload-btn")
            await pg.click("[data-testid='desk-upload-btn']")
            await pg.wait_for_selector("[data-testid='desk-upload-pick-file']", timeout=15000)
            print("UPLOAD TESTIDS", await pg.evaluate("() => [...document.querySelectorAll('[data-testid]')].map(e => e.dataset.testid).filter(x => /desk-upload|kind/.test(x))"))
            res("E desk upload buttons", all([await pg.locator(f"[data-testid='desk-upload-{k}']").count() for k in ("pick-file", "photo", "camera")]))
            n0 = len(s.get(f"{API}/requests/{D}").json()["files"])
            async with pg.expect_file_chooser(timeout=15000) as fc:
                await pg.click("[data-testid='desk-upload-pick-file']")
            ch = await fc.value
            await ch.set_files("/tmp/qa510/qa510.pdf")
            await pg.wait_for_timeout(7000)
            fl = s.get(f"{API}/requests/{D}").json()["files"]
            res("E desk upload PDF via chooser", len(fl) == n0 + 1, f"{n0}->{len(fl)} {[x['name'] + ':' + x['kind'] for x in fl]}")
            await pg.screenshot(path="/app/tests/pt510_expo_D.png")
        except Exception as e:
            res("E desk upload", False, str(e)[:300])
            await pg.screenshot(path="/app/tests/pt510_expo_D.png")
        print("pageerrors", errs[:5])
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} PASS")

if __name__ == "__main__":
    asyncio.run(main())
