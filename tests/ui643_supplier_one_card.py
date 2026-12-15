"""pt.643 — the Suppliers page in the portal: 'Suppliers to tidy up' card (added twice · not a company), Rename, the 'not a supplier' /
'already on the list' / 'looks like … different company?' answers in the New supplier window, the Merge window (preview, swap, merge),
'Different companies — keep both', the row's merge button, 'merged into …' with Show inactive.
ONLY QA DATA (the t643 fixtures: seeded here, switched off / cancelled at the end, SUP counter put back).
Run:  python3 /app/tests/ui643_supplier_one_card.py   (~2 min)."""
import asyncio
import sys
from datetime import datetime, timezone

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t643_supplier_one_card as t  # noqa: E402
import ui641_quote_po_transfer_receipt as h  # noqa: E402

db, ok, FAILS, T = t.db, t.ok, t.FAILS, h.T
A, B, C, D, E = t.A, t.B, t.C, t.D, t.E
SHOT = "/tmp/ui643_"


async def txt(fr, tid):
    return (await fr.locator(T(tid)).first.inner_text()).replace("\n", " ")


async def run(b, errs):
    ctx, pg = await h.portal_login(b, "9001", errs)
    await pg.goto(h.BASE + "/api/portal?page=procurement&route=" + h.quote("/suppliers", safe=""), wait_until="domcontentloaded")
    fr = await h.get_proc_frame(pg, 90000)
    await fr.wait_for_selector(T("sup-dup-card"), timeout=90000)
    grp = fr.locator("[data-testid^='sup-dup-group-']", has=fr.locator(T(f"sup-dup-row-{A}")))
    sis = fr.locator("[data-testid^='sup-dup-group-']", has=fr.locator(T(f"sup-dup-row-{D}")))
    head = await txt(fr, "sup-dup-toggle")
    ok("Suppliers page: the 'Suppliers to tidy up' card counts the companies added twice and the names that are not a company", "added twice" in head and "not a company" in head, head)
    g = (await grp.first.inner_text()).replace("\n", " ")
    ok("…the two spellings sit together as 'One company, added more than once — the same name', the card with the TRN is ticked to be kept, and each row says where it is used",
       "One company, added more than once — the same name" in g and t.NAME_A in g and t.NAME_B in g and await fr.locator(T(f"sup-dup-keep-{A}")).is_checked()
       and "2 POs (1 open) · 1 quotation · 1 bill" in g and "from a scanned quotation" in g and f"Merge into {t.NAME_A}" in g, g)
    fake = await txt(fr, f"sup-fake-row-{C}")
    ok("…and “Online Subscription” is shown as not a supplier, with the PO waiting on it and a Rename button", "“Online Subscription” is not a supplier" in fake and "PO-QA643-SUB (draft)" in fake and "Rename" in fake, fake)
    await pg.screenshot(path=SHOT + "card.jpg", type="jpeg", quality=45)

    # Rename the not-a-company card
    await fr.click(T(f"sup-fake-rename-{C}"))
    await fr.wait_for_selector(T("supplier-modal"), timeout=30000)
    await fr.click(T("supplier-save"))
    await fr.wait_for_selector(T("supplier-error"), timeout=30000)
    e1 = await txt(fr, "supplier-error")
    await fr.fill(T("supplier-name"), "QA643 Canva Pty Ltd")
    await fr.click(T("supplier-save"))
    await fr.locator(T("supplier-modal")).wait_for(state="detached", timeout=30000)
    await fr.locator(T(f"sup-fake-row-{C}")).wait_for(state="detached", timeout=30000)
    ok("Rename: saving it under the same name is refused with the reason; with the real seller's name it is saved and leaves the list",
       "is not a supplier" in e1 and t.sup(C)["name"] == "QA643 Canva Pty Ltd", e1)

    # New supplier window
    await pg.keyboard.press("Home")
    await fr.click(T("new-supplier-btn"))
    await fr.wait_for_selector(T("supplier-modal"), timeout=30000)

    async def try_name(name, phone=""):
        await fr.fill(T("supplier-name"), name)
        await fr.fill(T("supplier-phone"), phone)
        await fr.click(T("supplier-save"))
        await fr.wait_for_function("([n]) => { const e = document.querySelector(\"[data-testid='supplier-error']\"); return e && e.innerText.includes(n); }", arg=[name[:12]], timeout=30000)
        return await txt(fr, "supplier-error"), await fr.locator(T("supplier-different-company")).count()

    m1, m2, m3 = await try_name("Subscription"), await try_name("QA643 PRODYNAMICS TECHNOLOGY"), await try_name(t.COUSIN, "04 000 6439")
    ok("New supplier: 'Subscription' → not a supplier; the other spelling → already on the list (no way round); another name with the same phone → 'looks like …' with 'It is a different company — add it anyway'",
       "is not a supplier" in m1[0] and m1[1] == 0 and "already on the supplier list as QA643 Pro" in m2[0] and m2[1] == 0 and "looks like QA643 Sister Trading FZE" in m3[0] and m3[1] == 1, (m1, m2, m3))
    await fr.click(T("supplier-different-company"))
    await fr.locator(T("supplier-modal")).wait_for(state="detached", timeout=30000)
    new = db.proc_suppliers.find_one({"name": t.COUSIN}, {"_id": 0}) or {}
    ok("…'add it anyway' saves the new supplier as a different company", new.get("not_same_as") == [D], new)

    # Merge window
    await grp.locator("[data-testid^='sup-dup-merge-']").click()
    await fr.wait_for_selector(T(f"merge-preview-{B}"), timeout=30000)
    w1 = (await fr.locator(T("merge-modal")).inner_text()).replace("\n", " ")
    await pg.screenshot(path=SHOT + "merge.jpg", type="jpeg", quality=45)
    await fr.click(T("merge-swap"))
    await fr.wait_for_selector(T(f"merge-preview-{A}"), timeout=30000)
    w2 = (await fr.locator(T("merge-modal")).inner_text()).replace("\n", " ")
    await fr.click(T("merge-swap"))
    await fr.wait_for_selector(T(f"merge-preview-{B}"), timeout=30000)
    ok("Merge window: which card is kept and which is closed, what moves (2 purchase orders · 1 quotations · 1 bills …), what the kept card takes, what is not carried over, 'cannot be undone'; 'Keep the other instead' swaps them",
       f"keep this card {t.NAME_A} (SUP-QA643A)".lower() in w1.lower() and f"moves to the kept card {t.NAME_B} (SUP-QA643B)".lower() in w1.lower() and "2 purchase orders · 1 quotations · 1 bills" in w1
       and "The kept card takes its: website" in w1 and "e-mail fayiz@qa643-pdt.test" in w1 and "cannot be undone" in w1 and f"keep this card {t.NAME_B} (SUP-QA643B)".lower() in w2.lower()
       and "nothing — this card was never used" in w2, (w1, w2))
    await fr.click(T("merge-confirm"))
    await fr.locator(T("merge-modal")).wait_for(state="detached", timeout=30000)
    await fr.locator(T(f"sup-dup-row-{A}")).wait_for(state="detached", timeout=30000)
    await fr.check(T("supplier-show-inactive"))
    await fr.wait_for_selector(T(f"supplier-inactive-{B}"), timeout=30000)
    pill = await txt(fr, f"supplier-inactive-{B}")
    ok("Merge: done from the window — the pair leaves the card, the closed spelling shows 'merged into …' under Show inactive (no edit / merge buttons on it), its POs are under the kept card",
       t.sup(B).get("merged_into") == A and pill == f"merged into {t.NAME_A}" and not await fr.locator(T(f"supplier-edit-{B}")).count() and db.proc_purchase_orders.count_documents({"supplier_id": A, "number": {"$regex": "^PO-QA643"}}) == 2, pill)
    await fr.uncheck(T("supplier-show-inactive"))

    # the row's own merge button → pick the card to keep
    await fr.locator(T(f"supplier-merge-{E}")).scroll_into_view_if_needed()
    await fr.click(T(f"supplier-merge-{E}"))
    await fr.wait_for_selector(T("merge-keep-select"), timeout=30000)
    opts = await fr.locator(T("merge-keep-select") + " option").all_inner_texts()
    await fr.select_option(T("merge-keep-select"), D)
    await fr.wait_for_selector(T(f"merge-preview-{E}"), timeout=30000)
    w3 = (await fr.locator(T("merge-modal")).inner_text()).replace("\n", " ")
    await fr.click(T("merge-cancel"))
    ok("any card has a merge button: the card to keep is picked from the list (never itself, never a closed card), the preview follows, Cancel changes nothing",
       any("QA643 Sister Trading FZE" in o for o in opts) and not any("Brother" in o or t.NAME_B in o for o in opts) and "nothing — this card was never used" in w3 and t.sup(E)["is_active"] is True, (opts[:6], w3))

    # different companies
    await sis.locator("[data-testid^='sup-dup-notsame-']").click()
    await fr.locator(T(f"sup-dup-row-{D}")).wait_for(state="detached", timeout=30000)
    ok("'Different companies — keep both': the pair leaves the card and both stay active", E in (t.sup(D).get("not_same_as") or []) and t.sup(D)["is_active"] and t.sup(E)["is_active"], t.sup(D).get("not_same_as"))
    await ctx.close()


async def main():
    seq0 = (db.proc_counters.find_one({"key": f"SUP-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0)
    real0 = t.real_digest()
    t.seed()
    errs = []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await run(b, errs)
            finally:
                await b.close()
    finally:
        t.finish(seq0)
    ok("no page errors on these screens", not errs, errs[:3])
    ok("left behind: QA cards switched off, QA POs / requests cancelled, the supplier counter put back; nothing real touched",
       t.real_digest() == real0 and not db.proc_suppliers.count_documents({"name": {"$regex": "^QA643"}, "is_active": {"$ne": False}}))
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
