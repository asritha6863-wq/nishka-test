"""pt.621 — Set Salesperson Targets: the GP box was empty although the target was saved.
(1) the page read the saved targets from /v2/targets by NAME (= the spelling on the bills) instead of from its own roster rows;
(2) an employee name with a doubled space (219 SYAM KUMAR) → the target attached to nobody.
Preview database only (the copy frozen on 22/11 — not the live one). Read-only on November; the December rows of 219 / 148 are
written through the real save as QA 9001 and put back to 0 at the end (nothing is deleted by the test itself). The QA fixture
QA620S gets a doubled space typed into its middle name and is put back.
Run:  nohup python3 /app/tests/t621_target_boxes.py > /tmp/t621.log 2>&1 &   (~4 min; one suite at a time)."""
import asyncio
import sys

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import ui617_view_as as u  # noqa: E402
import t620_head_left_reasons as f620  # noqa: E402

db, BASE, T, FAILS, SS = u.db, u.BASE, u.T, u.FAILS, "/tmp/621_"
API = BASE + "/api"
SYAM, RAHUL = "SYAM KUMAR KANDAMMATTIL SASIKUMAR", "RAHUL PAZHUMINGAL MADHUSOODANAN"
ok = u.ok


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": u.PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def save(h, rows):
    return requests.post(API + "/sales-dashboard/targets/employee/bulk?assigned_by=9001", headers=h, json=rows, timeout=120)


def row(name, **kw):
    return {"employee_name": name, "branch": "KARAMA", "month": 12, "year": 2026, "target_amount": 0, **kw}


def api_part(A):
    # the two names that carried a doubled space are clean, and stay clean
    bad = [x["employee_id"] for x in db.users.find({"$or": [{f: {"$regex": r"\s{2,}|^\s|\s$"}} for f in ("name", "first_name", "middle_name", "last_name")]}, {"_id": 0, "employee_id": 1})]
    ok("no employee name carries a doubled / leading / trailing space any more", not bad and db.users.find_one({"employee_id": "219"})["name"] == SYAM, bad)
    f620.fixtures(True)
    try:
        r = requests.put(API + "/employees/QA620S/full", headers=A, json={"middle_name": "  ab   cd "}, timeout=60)
        d = db.users.find_one({"employee_id": "QA620S"}, {"_id": 0, "name": 1, "middle_name": 1})
        ok("employee edit: a doubled space typed into a name is saved as one", r.status_code == 200 and d["middle_name"] == "AB CD" and d["name"] == "QA620 STAFF AB CD (TEST)", (r.status_code, r.text[:200], d))
        requests.put(API + "/employees/QA620S/full", headers=A, json={"middle_name": ""}, timeout=60)
        ok("…and the fixture's name is back", db.users.find_one({"employee_id": "QA620S"})["name"] == "QA620 STAFF (TEST)")
    finally:
        f620.fixtures(False)

    # November (read-only): every roster row carries exactly the target saved for that person
    perf = requests.get(API + "/sales-dashboard/performance?year=2026&month=11&employee_id=9001", headers=A, timeout=180).json()["salespeople"]
    tva = {i["name"]: i for i in requests.get(API + "/sales-dashboard/v2/targets?employee_id=9001&year=2026&month=11", headers=A, timeout=180).json()["items"] if i["type"] == "salesperson"}
    docs = list(db.employee_sales_targets.find({"year": 2026, "month": 11}, {"_id": 0}))
    ids = {x["name"].upper(): x["employee_id"] for x in db.users.find({}, {"_id": 0, "name": 1, "employee_id": 1}) if x.get("name")}
    by_id, by_name = {}, {}
    for d in sorted(docs, key=lambda x: str(x.get("updated_at") or "")):
        by_name[d["employee_name"]] = d
        if d.get("employee_id"):
            by_id[d["employee_id"]] = d
    wrong, blank_before = [], []
    for s in perf:
        d = by_id.get(ids.get(s["sales_person"].upper())) or by_name.get(s["sales_person"]) or {}
        if abs(float(d.get("gp_target_amount") or 0) - float(s.get("gp_target_amount") or 0)) > 0.01 or abs(float(d.get("target_amount") or 0) - float(s.get("sales_target_amount") or 0)) > 0.01:
            wrong.append((s["sales_person"], d.get("gp_target_amount"), s.get("gp_target_amount")))
        if float(d.get("gp_target_amount") or 0) > 0 and not (tva.get(s["sales_person"]) or {}).get("gp_target"):
            blank_before.append(s["sales_person"])
    ok(f"November: all {len(perf)} roster rows carry the GP + Sales target saved for that person", len(perf) > 80 and not wrong, wrong[:5])
    ok(f"…including the {len(blank_before)} people the old page showed empty (bill spelling differs from the HR name)", len(blank_before) >= 15 and RAHUL in blank_before, blank_before)
    return blank_before


async def ui_part(b, errs, A, blank_before):
    said = []
    ctx = await b.new_context(viewport={"width": 1366, "height": 900})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))

    async def on_dialog(d):
        said.append(d.message)
        await d.accept()
    pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    calls = []
    pg.on("request", lambda r: calls.append(r.url) if "/api/sales-dashboard/" in r.url else None)
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill("9001")
    await pg.locator("input").nth(1).fill(u.PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    await pg.goto(BASE + "/director/employee-sales-targets", wait_until="domcontentloaded")
    box = lambda n: pg.locator(T(f"est-gp-input-{n}")).first  # noqa: E731

    # December — SYAM (the name had a doubled space; saved before the fix under that spelling)
    await box(SYAM).wait_for(state="attached", timeout=180000)
    await pg.wait_for_timeout(1500)
    ok("December · SYAM KUMAR: the GP box shows the saved target (15,000)", await box(SYAM).input_value() == "15000", await box(SYAM).input_value())
    cap = await pg.locator(T(f"est-lastedit-{SYAM}")).first.inner_text()
    ok("…with 'Set by …' under it", "Set by" in cap and "QA-ADMIN" in cap, cap)
    ok("December · RAHUL: the GP box shows 9,000", await box(RAHUL).input_value() == "9000", await box(RAHUL).input_value())
    ok("the page no longer asks /v2/targets for the saved targets", not any("/v2/targets" in c for c in calls) and any("/sales-dashboard/performance" in c for c in calls))

    # change it on the page → Save → the box keeps the new value, one row in the database
    await pg.fill(T("est-search"), "SYAM")
    await pg.wait_for_timeout(800)
    await box(SYAM).fill("16500")
    await pg.locator(T("est-save-btn")).first.click()
    await pg.locator(T("est-receipt")).first.wait_for(timeout=120000)   # pt.622 — the 'Saved' notice is a receipt on the page now
    rec = await pg.locator(T("est-receipt")).first.inner_text()
    await pg.locator(T("est-receipt-done")).first.click()
    await pg.wait_for_timeout(4000)
    ok("type 16,500 → Save Targets → 'Saved' receipt with the amount", "Saved — 1 person" in rec and "GP target AED 16,500" in rec and "December 2026" in rec and not said, (rec, said[-2:]))
    ok("…the box still shows 16,500 after the page reloaded its numbers", await box(SYAM).input_value() == "16500", await box(SYAM).input_value())
    rows = list(db.employee_sales_targets.find({"employee_id": "219", "year": 2026, "month": 12}, {"_id": 0}))
    ok("…and the database holds ONE December row for him, under the clean name", len(rows) == 1 and rows[0]["employee_name"] == SYAM and rows[0]["gp_target_amount"] == 16500.0, rows)
    perf = requests.get(API + "/sales-dashboard/performance?year=2026&month=12&employee_id=9001", headers=A, timeout=180).json()["salespeople"]
    ok("…Performance / incentive screens get the same target", next(s for s in perf if s["sales_person"] == SYAM)["gp_target_amount"] == 16500.0)
    await pg.screenshot(path=SS + "dec_syam.jpg", quality=40, type="jpeg")

    # a Sales target set elsewhere (Seller Sales split) survives a GP save from this page
    save(A, [row(RAHUL, target_amount=70000, gp_target_amount=9000)])
    await pg.reload(wait_until="domcontentloaded")
    await box(RAHUL).wait_for(state="attached", timeout=180000)
    await pg.fill(T("est-search"), "RAHUL")
    await pg.wait_for_timeout(800)
    await box(RAHUL).fill("9500")
    await pg.locator(T("est-save-btn")).first.click()
    await pg.locator(T("est-receipt")).first.wait_for(timeout=120000)
    await pg.locator(T("est-receipt-done")).first.click()
    await pg.wait_for_timeout(3000)
    r = db.employee_sales_targets.find_one({"employee_id": "148", "year": 2026, "month": 12}, {"_id": 0}) or {}
    ok("a GP save from the page keeps the person's Sales target (70,000) and scheme target", r.get("gp_target_amount") == 9500.0 and r.get("target_amount") == 70000.0 and r.get("scheme_target_amount") == 3250.0, r)

    # November — the people whose bill spelling differs from the HR name
    await pg.fill(T("est-search"), "")
    await pg.get_by_text("Nov", exact=True).first.scroll_into_view_if_needed()
    await pg.get_by_text("Nov", exact=True).first.click()
    await box(RAHUL).wait_for(state="attached", timeout=180000)
    for _ in range(60):
        if await box(RAHUL).input_value() == "8000":
            break
        await pg.wait_for_timeout(500)
    ok("November · RAHUL (bills say 'RAHUL MADHUSOODANAN'): the GP box shows 8,000", await box(RAHUL).input_value() == "8000", await box(RAHUL).input_value())
    want = {x["sales_person"]: x["gp_target_amount"] for x in requests.get(API + "/sales-dashboard/performance?year=2026&month=11&employee_id=9001", headers=A, timeout=180).json()["salespeople"]}
    empty = []   # (the roster figures were checked against the database row by row in api_part)
    for nm in blank_before:
        loc = pg.locator(T(f"est-gp-input-{nm}"))
        val = await loc.first.input_value() if await loc.count() else None
        if not want.get(nm) or val != str(round(want[nm])):
            empty.append((nm, val, want.get(nm)))
    ok(f"November · all {len(blank_before)} boxes that were empty now show the saved target", not empty, empty)
    await pg.fill(T("est-search"), "RAHUL")
    await pg.wait_for_timeout(800)
    await pg.screenshot(path=SS + "nov_rahul.jpg", quality=40, type="jpeg")
    await ctx.close()


async def main():
    errs = []
    A = login("9001")
    try:
        r = save(A, [row("SYAM KUMAR  KANDAMMATTIL SASIKUMAR", gp_target_amount=15000), row(RAHUL, gp_target_amount=9000, scheme_target_amount=3250)])
        ok("set-up: December targets saved for 219 and 148 (219 under the old doubled-space spelling)", r.status_code == 200 and r.json().get("updated") == 2, r.text[:200])
        blank_before = api_part(A)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await ui_part(b, errs, A, blank_before)
            except Exception as e:  # noqa: BLE001
                ok("ui_part ran to the end", False, repr(e))
            await b.close()
    finally:
        save(A, [row(SYAM, gp_target_amount=0), row(RAHUL, gp_target_amount=0, scheme_target_amount=0)])   # December back to 'no target'
        left = list(db.employee_sales_targets.find({"year": 2026, "month": 12, "$or": [{"gp_target_amount": {"$gt": 0}}, {"target_amount": {"$gt": 0}}, {"scheme_target_amount": {"$gt": 0}}]}, {"_id": 0, "employee_name": 1}))
        print("cleanup: December targets still above 0 in the preview copy:", left)
    ok("no page errors", not errs, errs[:3])
    print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED", f"({len(FAILS)} failed)")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
