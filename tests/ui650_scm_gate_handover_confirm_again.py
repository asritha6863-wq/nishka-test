"""pt.650 phone app — the three cards on the ticket page: Supply Chain purchase (approve → Procurement → take over → item & price),
item hand-over (record who received it with a photo → that person confirms 'Yes, received' — also on a ticket already waiting),
payment-mode correction sent back ('Already correct — please confirm again').
ONLY QA DATA: the fixtures of t650 (TKT-QA650-*, left closed), one small PNG per hand-over uploaded on a QA ticket. No purchase
request is raised here (the form is opened and closed). Run:  python3 /app/tests/ui650_scm_gate_handover_confirm_again.py   (~4 min; alone)."""
import asyncio
import io
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import t650_scm_gate_handover_confirm_again as t  # noqa: E402

u, db, BASE, FAILS, ok, T, tk = t.u, t.db, t.BASE, t.FAILS, t.ok, t.u.T, t.tk
SS = "/tmp/650_"
G1, H1, H3, P2, P3 = t.G1, t.H1, t.H3, t.P2, t.P3


def png():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (320, 200), "white")
    ImageDraw.Draw(im).rectangle([40, 40, 280, 160], outline=(20, 60, 160), width=6)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


async def txt(pg, tid):
    """The element's text without the lines that are only an icon glyph."""
    lines = [ln.strip() for ln in (await pg.locator(T(tid)).first.inner_text()).splitlines()]
    return "\n".join(ln for ln in lines if ln and not all(0xE000 <= ord(c) <= 0xF8FF for c in ln))


async def n_of(pg, tid):
    return await pg.locator(T(tid)).count()


async def open_ticket(b, eid, tid, wait, errs, said=None):
    ctx, pg = await u.app(b, eid, errs)
    if said is not None:
        pg.on("dialog", lambda d: said.append(d.message))
    await pg.goto(f"{BASE}/tickets/{tid}", wait_until="domcontentloaded")
    await pg.locator(T(wait)).first.wait_for(timeout=180000)
    await pg.wait_for_timeout(2500)
    return ctx, pg


async def gate_ui(b, errs):
    ctx, pg = await open_ticket(b, "9013", G1, "purchase-gate-card", errs)
    ok("purchase · the person who asked reads that it needs the approver's approval — no Approve button, no 'Send to Procurement'",
       "needs QA-DIRECTOR's approval" in await txt(pg, "purchase-gate-waiting") and not await n_of(pg, "purchase-approve-btn") and not await n_of(pg, "send-to-procurement-btn"), await txt(pg, "purchase-gate-card"))
    await ctx.close()

    said = []
    ctx, pg = await open_ticket(b, "9012", G1, "purchase-approve-btn", errs, said)
    await pg.screenshot(path=SS + "gate_approve.jpg", quality=40, type="jpeg")
    await pg.locator(T("purchase-approve-note")).first.fill("QA650 needed for the new counter")
    await pg.locator(T("purchase-approve-btn")).first.click()
    await pg.locator(T("purchase-gate-approved")).first.wait_for(timeout=120000)
    await pg.locator(T("ticket-status-pending_procurement")).first.wait_for(timeout=60000)
    g = tk(G1).get("purchase_gate") or {}
    ok("purchase · the approver taps 'Approve purchase' once (with a note): the card says who approved and who has it in Procurement, the ticket is 'With Procurement' — and the approver gets no further buttons",
       "Approved by QA-DIRECTOR (TEST)" in await txt(pg, "purchase-gate-approved") and "QA650 needed for the new counter" in await txt(pg, "purchase-gate-approved")
       and "QA-MANAGER (TEST) has it" in await txt(pg, "purchase-gate-owner") and not await n_of(pg, "purchase-raise-btn") and not await n_of(pg, "purchase-take-over-btn")
       and (g.get("approved") or {}).get("by") == "9012" and any("with Procurement" in m for m in said), (await txt(pg, "purchase-gate-card"), said))
    await pg.screenshot(path=SS + "gate_approved.jpg", quality=40, type="jpeg")
    await ctx.close()

    ctx, pg = await open_ticket(b, "9001", G1, "purchase-take-over-btn", errs)
    before = (await txt(pg, "purchase-take-over-btn"), await n_of(pg, "purchase-raise-btn"))
    await pg.locator(T("purchase-take-over-btn")).first.click()
    await pg.locator(T("purchase-raise-btn")).first.wait_for(timeout=120000)
    ok("purchase · another Procurement person sees 'Take over from …' (not the form); after the tap it is his: 'Fill in item & price' appears and Take over is gone",
       before == ("Take over from QA-MANAGER", 0) and "QA-ADMIN (TEST) has it (took it over)" in await txt(pg, "purchase-gate-owner") and not await n_of(pg, "purchase-take-over-btn")
       and tk(G1)["purchase_gate"]["owner"]["employee_id"] == "9001", (before, await txt(pg, "purchase-gate-card")))
    await pg.locator(T("purchase-raise-btn")).first.click()
    await pg.locator(T("send-to-procurement-modal")).first.wait_for(timeout=30000)
    modal = await txt(pg, "send-to-procurement-modal")
    ok("purchase · 'Fill in item & price' opens the purchase-request form: it says who approved and starts with the ticket's own title",
       "Raise the purchase request" in modal and "QA-DIRECTOR (TEST) approved this purchase on the ticket" in modal
       and await pg.locator(T("send-to-procurement-desc")).first.input_value() == "QA650 weighing scale 1200 g for SCM", modal[:300])
    await pg.screenshot(path=SS + "gate_form.jpg", quality=40, type="jpeg")
    await pg.locator(T("send-to-procurement-close")).first.click()
    await ctx.close()


async def pick(pg, eid, what, mode, said_wait=None):
    """Fill the hand-over form: what · how it is confirmed · who · the photo."""
    await pg.locator(T("item-handover-open")).first.click()
    form = pg.locator(T("item-handover-form")).first
    await form.wait_for(timeout=30000)
    if what:
        await pg.locator(T("item-handover-note")).first.fill(what)
    if mode:
        await pg.locator(T(f"item-handover-mode-{mode}")).first.click()
    await pg.locator(T("item-handover-to-search")).first.fill("QA-S")
    await pg.locator(T(f"item-handover-to-add-{eid}")).first.wait_for(timeout=60000)
    await pg.locator(T(f"item-handover-to-add-{eid}")).first.click()
    await pg.locator(T(f"item-handover-to-chip-{eid}")).first.wait_for(timeout=30000)
    return form


async def add_photo(pg, form):
    async with pg.expect_file_chooser(timeout=60000) as fc:
        await form.locator(T("comment-add-screenshot")).first.click()
    await (await fc.value).set_files({"name": "qa650.png", "mimeType": "image/png", "buffer": png()})
    await form.locator(T("comment-image-pending-0")).first.wait_for(timeout=60000)


async def handover_ui(b, errs):
    said = []
    ctx, pg = await open_ticket(b, "9011", H1, "item-handover-open", errs, said)
    first = (await txt(pg, "item-handover-open"), await txt(pg, "resolve-ticket-btn"))
    form = await pick(pg, "9013", "QA650 Type-C charger", "receiver")
    modes = [await n_of(pg, f"item-handover-mode-{m}") for m in ("requester", "receiver", "closed")]
    await pg.locator(T("item-handover-save")).first.click()
    await pg.wait_for_timeout(1500)
    ok("hand-over · the engineer's open Head Office ticket: 'Record the hand-over — this finishes the ticket', the Finish button names the person ('Finish & ask QA-DIRECTOR to confirm'), "
       "two choices (the requester received it · someone else did) and no 'close without asking'; without a photo it is not saved ('Add a photo of the hand-over …')",
       first == ("Record the hand-over — this finishes the ticket", "Finish & ask QA-DIRECTOR to confirm") and modes == [1, 1, 0] and any("Add a photo of the hand-over" in m for m in said)
       and not tk(H1).get("item_handover") and tk(H1)["status"] == "in_progress", (first, modes, said))
    await add_photo(pg, form)
    await pg.screenshot(path=SS + "handover_form.jpg", quality=40, type="jpeg")
    await pg.locator(T("item-handover-save")).first.click()
    await pg.locator(T("item-handover-recorded")).first.wait_for(timeout=180000)
    await pg.locator(T("ticket-status-pending_confirmation")).first.wait_for(timeout=60000)
    h = tk(H1).get("item_handover") or {}
    rec = await txt(pg, "item-handover-recorded")
    ok("hand-over · with the photo it is recorded: 'Handed to QA-STAFF (TEST) — QA650 Type-C charger · … photo attached · asked to confirm', the ticket waits for the receiver by name — the engineer has no Confirm button",
       rec.startswith("Handed to QA-STAFF (TEST) — QA650 Type-C charger") and "photo attached" in rec and "asked to confirm" in rec and h.get("to_id") == "9013" and h.get("mode") == "receiver"
       and str((h.get("photo") or {}).get("filename") or "").startswith("HANDOVER-") and "With QA-STAFF (TEST) — day 1 of 3" in await txt(pg, "ticket-confirmation-hint")
       and not await n_of(pg, "confirm-fixed-btn"), (rec, h, await txt(pg, "ticket-confirmation-hint")))
    await pg.screenshot(path=SS + "handover_recorded.jpg", quality=40, type="jpeg")
    await ctx.close()

    ctx, pg = await open_ticket(b, "9013", H1, "confirm-fixed-btn", errs)
    btns = (await txt(pg, "confirm-fixed-btn"), await txt(pg, "reject-resolution-btn"))
    await pg.locator(T("reject-resolution-btn")).first.click()
    await pg.locator(T("reject-resolution-title")).first.wait_for(timeout=30000)
    no_title = await txt(pg, "reject-resolution-title")
    await pg.keyboard.press("Escape")
    await pg.reload(wait_until="domcontentloaded")
    await pg.locator(T("confirm-fixed-btn")).first.wait_for(timeout=180000)
    await pg.locator(T("confirm-fixed-btn")).first.click()
    await pg.locator(T("confirm-close-btn")).first.wait_for(timeout=30000)
    yes_title = await txt(pg, "confirm-modal-title")
    await pg.screenshot(path=SS + "handover_confirm.jpg", quality=40, type="jpeg")
    await pg.locator(T("confirm-close-btn")).first.click()
    await pg.locator(T("ticket-status-closed")).first.wait_for(timeout=120000)
    ok("hand-over · the receiver (not the person who asked) opens the ticket: 'Yes, received' / 'Not received' (pop-ups 'Confirm you received it' / 'Not received'); he confirms and the ticket closes",
       btns == ("Yes, received", "Not received") and (yes_title, no_title) == ("Confirm you received it", "Not received") and tk(H1)["status"] == "closed" and tk(H1).get("store_confirmed_by") == "9013",
       (btns, yes_title, no_title, tk(H1)["status"]))
    await ctx.close()

    said = []
    ctx, pg = await open_ticket(b, "9011", H3, "item-handover-open", errs, said)
    first = (await txt(pg, "item-handover-open"), await txt(pg, "ticket-confirmation-hint"))
    form = await pick(pg, "9013", "", "")
    modes = [await n_of(pg, f"item-handover-mode-{m}") for m in ("requester", "receiver", "closed")]
    await add_photo(pg, form)
    save = await txt(pg, "item-handover-save")
    await pg.locator(T("item-handover-save")).first.click()
    await pg.locator(T("item-handover-recorded")).first.wait_for(timeout=180000)
    await pg.wait_for_timeout(2500)
    rec, hint, t3 = await txt(pg, "item-handover-recorded"), await txt(pg, "ticket-confirmation-hint"), tk(H3)
    ok("hand-over · a ticket already waiting, not confirmed for days and with Mr. Javeed (the phone-charger case): 'Record who received it' — name + photo, 'Record & ask to confirm'; "
       "the ticket now waits for that person by name (day 1 of 3 again) instead of 'only Mr. Javeed can confirm' — it does not close by itself",
       first[0] == "Record who received it" and "did not confirm" in first[1] and modes == [0, 0, 0] and save == "Record & ask to confirm" and "Handed to QA-STAFF (TEST)" in rec
       and "With QA-STAFF (TEST) — day 1 of 3" in hint and t3["status"] == "pending_confirmation" and list(t3["confirm_mail_stages"]) == ["first"] and t3["item_handover"]["to_id"] == "9013"
       and any("asked to confirm" in m for m in said), (first, modes, save, rec, hint, said))
    await pg.screenshot(path=SS + "handover_waiting.jpg", quality=40, type="jpeg")
    await ctx.close()


async def payment_ui(b, errs):
    said = []
    ctx, pg = await open_ticket(b, "9011", P2, "pm-card", errs, said)
    await pg.locator(T("pm-already-panel")).first.wait_for(timeout=60000)
    seen = (await n_of(pg, "pm-sent-back-badge"), await n_of(pg, "pm-corrected-badge"), await txt(pg, "pm-sent-back"), await n_of(pg, "pm-again-hint"))
    await pg.screenshot(path=SS + "pm_sent_back.jpg", quality=40, type="jpeg")
    await pg.locator(T("pm-already-btn")).first.click()
    await pg.wait_for_timeout(1200)
    ok("payment · a correction the store reopened (the reported case — the card only said CORRECTED): it now says 'SENT BACK BY THE STORE' with who reopened it, and offers both answers — "
       "'Corrected in JewelStep' again, or 'Already correct — please confirm again'; that one needs a note",
       seen[0] == 1 and seen[1] == 0 and "QA-STAFF (TEST) reopened the ticket" in seen[2] and seen[3] == 1 and await n_of(pg, "pm-complete-btn") == 1
       and any("why it is already correct" in m for m in said) and tk(P2)["status"] == "in_progress", (seen, said))
    await pg.locator(T("pm-already-note")).first.fill("QA650 checked — it is Card in JewelStep, re-run the day-end report")
    await pg.locator(T("pm-already-btn")).first.click()
    await pg.locator(T("ticket-status-pending_confirmation")).first.wait_for(timeout=180000)
    d = tk(P2)["payment_correction"]
    ok("payment · with the note (no new screenshots) the store is asked to confirm again: the card shows 'Checked again … already correct', the earlier try with the store's reason stays, the answer panel is gone",
       "already correct" in await txt(pg, "pm-corrected") and "QA650 checked" in await txt(pg, "pm-corrected") and "QA650 report still shows Other" in await txt(pg, "pm-attempt-0")
       and not await n_of(pg, "pm-complete-panel") and (d.get("corrected") or {}).get("already_correct") is True and len(d.get("attempts") or []) == 1, (await txt(pg, "pm-card"))[:400])
    await pg.screenshot(path=SS + "pm_asked_again.jpg", quality=40, type="jpeg")
    await pg.goto(f"{BASE}/tickets/{P3}", wait_until="domcontentloaded")
    await pg.locator(T("pm-complete-panel")).first.wait_for(timeout=180000)
    ok("payment · a correction that was never sent back keeps the one button — no 'Already correct' there", not await n_of(pg, "pm-already-panel") and not await n_of(pg, "pm-sent-back-badge"))
    await ctx.close()

    ctx, pg = await open_ticket(b, "9013", P2, "confirm-fixed-btn", errs)
    ok("payment · the store gets its Confirm buttons again on that ticket ('Yes, Issue Fixed' / 'No, Still Broken')",
       (await txt(pg, "confirm-fixed-btn"), await txt(pg, "reject-resolution-btn")) == ("Yes, Issue Fixed", "No, Still Broken"))
    await ctx.close()


async def main():
    t.seed()
    errs = []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            for part in (gate_ui, handover_ui, payment_ui):
                try:
                    await part(b, errs)
                except Exception as e:  # noqa: BLE001
                    ok(f"{part.__name__} ran to the end", False, repr(e)[:400])
            await b.close()
    finally:
        t.finish(None)
    ok("no script error on any page", not errs, errs[:3])
    left = {"open tickets": db.tickets.count_documents({"ticket_id": {"$in": t.TICKETS}, "status": {"$ne": "closed"}}), "open requests": db.proc_requisitions.count_documents({"ticket_id": {"$in": t.TICKETS}, "status": {"$ne": "cancelled"}}),
            "9013 manager": db.users.find_one({"employee_id": "9013"})["manager_id"]}
    ok("left behind: every QA ticket closed, no purchase request raised, 9013's manager put back", left == {"open tickets": 0, "open requests": 0, "9013 manager": "017"}, left)
    print(("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED") + f" ({len(FAILS)} failed)")


if __name__ == "__main__":
    asyncio.run(main())
