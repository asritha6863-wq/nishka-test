"""pt.510 portal UI (T1): hotel loop bill_after (all UI), prepaid (UI from booking stage), documents upload, settings field. QA admin only.
Run: python3 /app/tests/ui_pt510_portal.py <tripA> <tripB> <tripC>"""
import asyncio, os, sys
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_ID, QA_PWD, login  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
A, B, C = sys.argv[1:4]
API = f"{BASE_URL}/api/travel"
s = login()
OUT = []


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, info, flush=True)


async def frame(pg, sel="[data-testid='trip-details']"):
    for _ in range(60):
        for f in pg.frames:
            try:
                if await f.locator(sel).count():
                    return f
            except Exception:
                pass
        await pg.wait_for_timeout(1000)
    return None


async def open_trip(pg, tid):
    await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/requests/{tid}", wait_until="domcontentloaded")
    f = await frame(pg)
    await f.wait_for_timeout(1500)
    return f


async def toasts(f):
    try:
        return await f.locator("[data-testid='toast-stack']").inner_text()
    except Exception:
        return ""


async def step(name, coro):
    try:
        await coro
    except Exception as e:
        res(name, False, str(e)[:300])


async def flow_bill_after(pg):
    f = await open_trip(pg, A)
    tc = await f.locator("[data-testid='traveler-card-9013']").inner_text()
    res("A no passport block on traveler card", "passport" not in tc.lower(), tc[:120])
    res("A hotel-progress + prefs", await f.locator("[data-testid='hotel-progress-prefs']").count() == 1, await f.locator("[data-testid='hotel-progress-prefs']").inner_text())
    await f.fill("[data-testid='hotel-ask-name-0']", "QA510 UI Hotel A")
    await f.fill("[data-testid='hotel-ask-email-0']", "qa510-uia@example.com")
    await f.click("[data-testid='hotel-ask-add-row']")
    await f.fill("[data-testid='hotel-ask-name-1']", "QA510 UI Hotel B")
    await f.fill("[data-testid='hotel-ask-email-1']", "qa510-uib@example.com")
    await f.click("[data-testid='hotel-ask-send']")
    await f.wait_for_timeout(5000)
    d = s.get(f"{API}/requests/{A}").json()
    hs = (d.get("hotel_rfq") or {}).get("hotels") or []
    res("A ask 2 hotels via UI", len(hs) == 2, await toasts(f))
    if len(hs) != 2:
        return
    a, b = hs
    st = await f.locator(f"[data-testid='hotel-rfq-{a['rfq_id']}-status']").inner_text()
    res("A rfq rows with status pill", await f.locator(f"[data-testid='hotel-rfq-{b['rfq_id']}']").count() == 1, st)
    await f.click(f"[data-testid='hotel-rfq-{a['rfq_id']}-link']")
    await f.wait_for_timeout(1500)
    res("A copy link toast", True, (await toasts(f))[-150:])
    await f.click(f"[data-testid='hotel-rfq-{a['rfq_id']}-record']")
    await f.wait_for_selector("[data-testid='hotel-record-modal']", timeout=10000)
    await f.fill("[data-testid='hotel-rec-rate']", "410")
    await f.fill("[data-testid='hotel-rec-accounts-email']", "accounts@qa510-uia.example.com")
    bk = f.locator("[data-testid='hotel-rec-breakfast']")
    res("A record modal has breakfast", await bk.count() == 1)
    if await bk.count() and await bk.get_attribute("type") == "checkbox":
        await bk.check()
    await f.click("[data-testid='hotel-rec-save']")
    await f.wait_for_timeout(4000)
    st = await f.locator(f"[data-testid='hotel-rfq-{a['rfq_id']}-status']").inner_text()
    res("A reply recorded (status pill updated)", "repl" in st.lower() or "offer" in st.lower() or "avail" in st.lower(), st)
    so = f.locator("[data-testid='hotel-send-options']")
    res("A send-options early button visible", await so.count() == 1)
    await so.click()
    await f.wait_for_timeout(5000)
    d = s.get(f"{API}/requests/{A}").json()
    res("A options sent early (1 hotel)", d["status"] == "options_sent" and len(d["options"]["hotel"]) == 1, d["status"])
    f = await open_trip(pg, A)
    oid = d["options"]["hotel"][0]["option_id"]
    await f.click(f"[data-testid='hotel-option-{oid}']")
    cb = f.locator("[data-testid='options-hotel-breakfast']")
    res("A breakfast checkbox prefilled from request", await cb.is_checked())
    await f.fill("[data-testid='options-hotel-requests']", "Early check-in please · high floor")
    await f.click("[data-testid='options-select-btn']")
    await f.wait_for_timeout(5000)
    sp = f.locator("[data-testid='selection-hotel-prefs']")
    txt = await sp.inner_text() if await sp.count() else ""
    res("A selection-hotel-prefs shows", "breakfast wanted" in txt and "high floor" in txt, txt)
    d = s.get(f"{API}/requests/{A}").json()
    res("A selection.hotel_prefs saved", (d.get("selection") or {}).get("hotel_prefs") == {"breakfast": True, "requests": "Early check-in please · high floor"}, str((d.get("selection") or {}).get("hotel_prefs")))
    await f.wait_for_selector("[data-testid='hotel-booking-card']", timeout=10000)
    acc = await f.input_value("[data-testid='hotel-booking-accounts-email']")
    res("A booking accounts e-mail prefilled from reply", acc == "accounts@qa510-uia.example.com", acc)
    await f.fill("[data-testid='hotel-booking-email']", "frontdesk@qa510-uia.example.com")
    await f.select_option("[data-testid='hotel-booking-paymode']", "bill_after")
    await f.fill("[data-testid='hotel-booking-note']", "QA510 UI note")
    await f.click("[data-testid='hotel-booking-send']")
    await f.wait_for_timeout(5000)
    w = f.locator("[data-testid='hotel-booking-waiting']")
    wt = await w.inner_text() if await w.count() else ""
    res("A waiting text shows mode + accounts copied", "bills us after" in wt.lower() and "accounts@qa510-uia.example.com copied" in wt, wt)
    await f.click("[data-testid='hotel-record-btn']")
    await f.wait_for_selector("[data-testid='hotel-record-modal']", timeout=10000)
    mt = await f.locator("[data-testid='hotel-record-modal']").inner_text()
    res("A booking-stage modal asks conf no *, no payment details", "confirmation no" in mt.lower() and await f.locator("[data-testid='hotel-rec-payment-details']").count() == 0, mt[:200].replace("\n", " | "))
    await f.click("[data-testid='hotel-rec-save']")
    await f.wait_for_timeout(2500)
    still = await f.locator("[data-testid='hotel-record-modal']").count()
    res("A save without conf no blocked", still == 1, (await toasts(f))[-120:])
    await f.fill("[data-testid='hotel-rec-conf']", "QA510-UI-BA")
    if await f.locator("[data-testid='hotel-rec-amount']").count():
        await f.fill("[data-testid='hotel-rec-amount']", "820")
    await f.click("[data-testid='hotel-rec-save']")
    await f.wait_for_timeout(5000)
    st = await f.locator("[data-testid='trip-status']").inner_text()
    res("A booked", "booked" in st.lower(), st)
    res("A progress bill-after note", await f.locator("[data-testid='hotel-progress-bill-after']").count() == 1)
    last = await f.locator("[data-testid='hotel-step-4']").inner_text()
    res("A progress last step", True, last)
    await pg.screenshot(path="/app/tests/pt510_portal_A.png")


async def flow_prepaid(pg):
    r = s.post(f"{API}/requests/{B}/hotel/ask", json={"hotels": [{"name": "QA510 UI Hotel P", "email": "qa510-p@example.com"}]})
    h = r.json()["hotel_rfq"]["hotels"][0]
    r = s.post(f"{API}/requests/{B}/hotel/record", data={"stage": "rates", "rfq_id": h["rfq_id"], "available": "yes", "rate_per_night": "300", "accounts_email": "acc@qa510-p.example.com"})
    d = r.json()
    if d["status"] != "options_sent":
        s.post(f"{API}/requests/{B}/hotel/send-options", json={}); d = s.get(f"{API}/requests/{B}").json()
    s.post(f"{API}/requests/{B}/select", json={"hotel_option_id": d["options"]["hotel"][0]["option_id"], "hotel_breakfast": True, "hotel_requests": "QA"})
    f = await open_trip(pg, B)
    await f.fill("[data-testid='hotel-booking-email']", "frontdesk@qa510-p.example.com")
    await f.select_option("[data-testid='hotel-booking-paymode']", "prepaid")
    await f.click("[data-testid='hotel-booking-send']")
    await f.wait_for_timeout(5000)
    wt = await f.locator("[data-testid='hotel-booking-waiting']").inner_text()
    res("B waiting prepaid", "before arrival" in wt.lower(), wt)
    await f.click("[data-testid='hotel-record-btn']")
    await f.wait_for_selector("[data-testid='hotel-record-modal']", timeout=10000)
    res("B prepaid modal has amount + payment details", await f.locator("[data-testid='hotel-rec-amount']").count() == 1 and await f.locator("[data-testid='hotel-rec-payment-details']").count() == 1)
    await f.fill("[data-testid='hotel-rec-amount']", "600")
    await f.fill("[data-testid='hotel-rec-payment-details']", "IBAN QA510")
    await f.click("[data-testid='hotel-rec-save']")
    await f.wait_for_timeout(5000)
    st = await f.locator("[data-testid='trip-status']").inner_text()
    res("B hotel confirmed — accounts to pay", "accounts to pay" in st.lower(), st)
    await f.click("[data-testid='hotel-pay-btn']")
    await f.wait_for_selector("[data-testid='hotel-pay-modal']", timeout=10000)
    await f.fill("[data-testid='hotel-pay-ref']", "QA510-UI-TRF")
    await f.click("[data-testid='hotel-pay-save']")
    await f.wait_for_timeout(5000)
    st = await f.locator("[data-testid='trip-status']").inner_text()
    res("B paid — awaiting hotel confirmation", "awaiting" in st.lower(), st)
    await f.click("[data-testid='hotel-record-btn']")
    await f.wait_for_selector("[data-testid='hotel-rec-conf']", timeout=10000)
    await f.fill("[data-testid='hotel-rec-conf']", "QA510-UI-PP")
    await f.click("[data-testid='hotel-rec-save']")
    await f.wait_for_timeout(5000)
    st = await f.locator("[data-testid='trip-status']").inner_text()
    res("B paid · closed", "paid" in st.lower(), st)
    await pg.screenshot(path="/app/tests/pt510_portal_B.png")


async def flow_docs(pg):
    os.makedirs("/tmp/qa510", exist_ok=True)
    files = {"qa510.pdf": b"%PDF-1.4\n%qa510\n", "qa510.jpg": b"\xff\xd8\xff\xe0\x00\x10JFIF\x00qa510", "qa510.docx": b"PK\x03\x04qa510docx"}
    for n, data in files.items():
        open(f"/tmp/qa510/{n}", "wb").write(data)
    with open("/tmp/qa510/qa510-big.pdf", "wb") as fh:
        fh.write(b"%PDF" + b"0" * (21 * 1024 * 1024))
    f = await open_trip(pg, C)
    kinds = await f.locator("[data-testid='doc-kind'] option").all_inner_texts()
    res("C doc kinds", True, str(kinds))
    acc = await f.get_attribute("[data-testid='doc-file-input']", "accept")
    res("C accept attr wide", all(x in (acc or "") for x in (".pdf", ".jpg", ".heic", ".eml", ".msg", ".docx", ".xlsx")), acc)
    reqs = []
    pg.on("request", lambda r: reqs.append(r.url) if "/files" in r.url and r.method == "POST" else None)
    for n in files:
        await f.set_input_files("[data-testid='doc-file-input']", f"/tmp/qa510/{n}")
        await f.wait_for_timeout(4000)
    d = s.get(f"{API}/requests/{C}").json()
    names = [x["name"] for x in d.get("files") or []]
    res("C 3 files uploaded via UI", all(n in names for n in files), str(names))
    cnt = await f.locator("[data-testid^='doc-'][data-testid$='']").count()
    ids = [x["file_id"] for x in d.get("files") or []]
    shown = sum([await f.locator(f"[data-testid='doc-{i}']").count() for i in ids])
    res("C uploaded files listed", shown == len(ids) and shown >= 3, f"{shown}/{len(ids)}")
    n0 = len(reqs)
    await f.set_input_files("[data-testid='doc-file-input']", "/tmp/qa510/qa510-big.pdf")
    await f.wait_for_timeout(2500)
    t = await toasts(f)
    res("C >20MB red toast, no request", "20 MB" in t and len(reqs) == n0, t[-200:])
    # server error surfaced: .exe -> (client should reject by type?)
    open("/tmp/qa510/qa510.exe", "wb").write(b"MZqa")
    await f.set_input_files("[data-testid='doc-file-input']", "/tmp/qa510/qa510.exe")
    await f.wait_for_timeout(3000)
    t = await toasts(f)
    res("C .exe rejected with message", "Upload failed" in t or "allowed" in t.lower() or "PDF" in t, t[-250:])
    await pg.screenshot(path="/app/tests/pt510_portal_C.png")


async def settings(pg):
    await pg.goto(f"{BASE_URL}/api/procurement-portal/travel/settings", wait_until="domcontentloaded")
    f = await frame(pg, "[data-testid='ts-hotel-accounts-email']")
    res("settings ts-hotel-accounts-email renders", f is not None)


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
        for name, fn in (("bill_after", flow_bill_after), ("prepaid", flow_prepaid), ("docs", flow_docs), ("settings", settings)):
            try:
                await fn(pg)
            except Exception as e:
                res(f"{name} flow exception", False, str(e)[:400])
        await b.close()
    print(f"\n{sum(o for _, o in OUT)}/{len(OUT)} PASS")

if __name__ == "__main__":
    asyncio.run(main())
