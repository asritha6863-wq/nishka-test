"""pt.535 UI (T1): Expo web — approved-week lock, emergency cover (create/accept/choose), sick-note upload, HR restore pay,
HR edit + reason-type modal, Director approves change. Needs `_pt535_ui_seed.py` (ids passed in argv: RID COVER NOTE)."""
import asyncio, sys, struct, zlib
from playwright.async_api import async_playwright
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa
EXE = "/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell"
RID, COVER, NOTE = sys.argv[1], sys.argv[2], sys.argv[3]
ONLY = sys.argv[4].split(",") if len(sys.argv) > 4 else None
OUT = []
SS = "/app/tests/pt535_"


def res(n, ok, info=""):
    OUT.append((n, ok)); print(("PASS " if ok else "FAIL ") + n, str(info)[:300].replace("\n", " | "), flush=True)


def T(i):
    return f"[data-testid='{i}']"


def png_bytes():
    raw = b"\x00\xff\x00\x00"
    def ch(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg._dlg = []
    pg._errs = []
    pg.on("pageerror", lambda e: pg._errs.append(str(e)))

    async def on_dialog(d):
        pg._dlg.append(d.message)
        await d.accept()
    pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    await pg.wait_for_timeout(9000)
    return ctx, pg


async def go(pg, path, sel, t=60000):
    await pg.goto(BASE_URL + path, wait_until="domcontentloaded")
    try:
        await pg.locator(sel).first.wait_for(state="visible", timeout=t); return True
    except Exception:
        return False


async def txt(pg, sel):
    try:
        return await pg.locator(sel).first.inner_text(timeout=5000)
    except Exception as e:
        return f"<none {e.__class__.__name__}>"


async def wait_txt(pg, sel, fn, secs=25):
    t = ""
    for _ in range(secs):
        t = await txt(pg, sel)
        if fn(t):
            return True, t
        await pg.wait_for_timeout(1000)
    return False, t


async def click(pg, sel):
    loc = pg.locator(sel).first
    await loc.scroll_into_view_if_needed(timeout=10000)
    await loc.click(force=True)


async def disabled(pg, sel):
    return await pg.locator(sel).first.get_attribute("aria-disabled") == "true"


def want(k):
    return ONLY is None or k in ONLY


async def manager_lock_and_create(b):
    ctx, pg = await session(b, "9011")
    try:
        ok = await go(pg, f"/duty-roster/{RID}", T("dr-plan-locked-hint"))
        res("A1 lock hint visible", ok and "only today" in (await txt(pg, T("dr-plan-locked-hint"))), await txt(pg, T("dr-plan-locked-hint")))
        res("A2 staff row not tappable (disabled)", await disabled(pg, T("dr-cell-9013")))
        await click(pg, T("dr-day-2027-01-07")); await pg.wait_for_timeout(1500)
        cl = await txt(pg, T("cover-list"))
        res("A3 cover-list Thu", "Emergency cover" in cl and "looking for cover" in cl and "Medical" in cl and "volunteers" in cl, cl)
        res("A4 cancel button present", await pg.locator(T(f"cover-cancel-{COVER}")).count() == 1)
        res("A5 cover button label", "Thu 07/01" in await txt(pg, T("dr-plan-cover")), await txt(pg, T("dr-plan-cover")))
        await pg.screenshot(path=SS + "a_thu.jpg", quality=40, full_page=False)
        # Sat: create pick-mode cover
        await click(pg, T("dr-day-2027-01-09")); await pg.wait_for_timeout(1000)
        await click(pg, T("dr-plan-cover"))
        await pg.locator(T("cover-modal")).first.wait_for(state="visible", timeout=15000)
        res("A6 cover-send disabled initially", await disabled(pg, T("cover-send")))
        await click(pg, T("cover-absent-9012")); await pg.wait_for_timeout(1500)
        await click(pg, T("cover-reason-medical")); await pg.wait_for_timeout(500)
        res("A7 medical sick hint", await pg.locator(T("cover-sick-hint")).count() > 0, await txt(pg, T("cover-sick-hint")))
        await click(pg, T("cover-reason-family_emergency")); await pg.wait_for_timeout(500)
        res("A7b sick hint hidden for family", await pg.locator(T("cover-sick-hint")).count() == 0)
        await click(pg, T("cover-mode-pick")); await pg.wait_for_timeout(1000)
        res("A8 candidates list", await pg.locator(T("cover-candidates")).count() > 0, await txt(pg, T("cover-candidates")))
        await click(pg, T("cover-cand-9536")); await pg.wait_for_timeout(500)
        await click(pg, T("cover-note")); await pg.locator(T("cover-note")).first.fill("TEST_ ui cover")
        res("A9 send enabled when ready", not await disabled(pg, T("cover-send")))
        await pg.screenshot(path=SS + "a_modal.jpg", quality=40, full_page=False)
        n = len(pg._dlg)
        await click(pg, T("cover-send")); await pg.wait_for_timeout(5000)
        res("A10 alert Cover requested", any("Cover requested" in m for m in pg._dlg[n:]), pg._dlg[n:])
        ok, cl = await wait_txt(pg, T("cover-list"), lambda t: "waiting for the colleague" in t)
        res("A11 new cover in list", ok, cl)
        await pg.screenshot(path=SS + "a_sat.jpg", quality=40, full_page=False)
        res("A errors", not pg._errs, pg._errs[:3])
    except Exception as e:
        res("A exception", False, e)
        await pg.screenshot(path=SS + "a_err.jpg", quality=40, full_page=False)
    await ctx.close()


async def staff_a_accept(b):
    ctx, pg = await session(b, "9535")
    try:
        ok = await go(pg, "/attendance/my-roster", T("cover-list"))
        cl = await txt(pg, T("cover-list"))
        res("B1 cover-list on My Duty", ok and "Can you cover a shift?" in cl, cl)
        btn = T(f"cover-accept-{COVER}")
        res("B2 I can cover label", "I can cover" in await txt(pg, btn), await txt(pg, btn))
        n = len(pg._dlg)
        await click(pg, btn)
        ok, cl = await wait_txt(pg, T("cover-list"), lambda t: "you offered" in t)
        print("dialogs", pg._dlg[n:])
        res("B3 you offered + button gone", ok and await pg.locator(btn).count() == 0, cl)
        await pg.screenshot(path=SS + "b.jpg", quality=40, full_page=False)
    except Exception as e:
        res("B exception", False, e)
    await ctx.close()


async def manager_choose(b):
    ctx, pg = await session(b, "9011")
    try:
        ok = await go(pg, "/duty-roster/inbox", T("dr-inbox-covers"))
        sec = await txt(pg, T("dr-inbox-covers"))
        res("C1 inbox covers section", ok and "pick who covers" in sec.lower(), sec)
        btn = T(f"cover-choose-{COVER}-9535")
        res("C2 choose label", "Pick QA535-STAFF-A" in await txt(pg, btn), await txt(pg, btn))
        await pg.screenshot(path=SS + "c_inbox.jpg", quality=40, full_page=False)
        await click(pg, btn); await pg.wait_for_timeout(5000)
        res("C3 cover leaves inbox", await pg.locator(btn).count() == 0)
        await go(pg, f"/duty-roster/{RID}", T("dr-day-2027-01-07"))
        await click(pg, T("dr-day-2027-01-07")); await pg.wait_for_timeout(1500)
        cl = await txt(pg, T("cover-list"))
        res("C4 covered status", "covered" in cl and "QA535-STAFF-A" in cl, cl)
        cell = await txt(pg, T("dr-cell-9535"))
        res("C5 9535 Thu = Morning", "MORNING" in cell.upper(), cell)
        await pg.screenshot(path=SS + "c_thu.jpg", quality=40, full_page=False)
    except Exception as e:
        res("C exception", False, e)
    await ctx.close()


async def staff_b_accept(b):
    ctx, pg = await session(b, "9536")
    try:
        ok = await go(pg, "/attendance/my-roster", T("cover-list"))
        loc = pg.locator("[data-testid^='cover-accept-']")
        cnt = await loc.count()
        res("D1 Sat cover offered to 9536", ok and cnt > 0, await txt(pg, T("cover-list")))
        if cnt:
            res("D2 label Accept", "Accept" in await loc.first.inner_text(), await loc.first.inner_text())
            await loc.first.click(force=True)
            ok, cl = await wait_txt(pg, T("cover-list"), lambda t: "Sat 09/01" not in t or "covered" in t.lower())
            print("dialogs", pg._dlg[-3:])
            res("D3 Sat cover answered (gone from open list / covered)", ok, cl)
            await pg.screenshot(path=SS + "d.jpg", quality=40, full_page=False)
    except Exception as e:
        res("D exception", False, e)
    await ctx.close()


async def staff_sick_upload(b):
    ctx, pg = await session(b, "9013")
    try:
        ok = await go(pg, "/attendance/my-roster", T("sick-notes-card"))
        card = await txt(pg, T("sick-notes-card"))
        res("E1 sick note card", ok and "photo needed" in card and "h left" in card, card)
        cam = pg.locator("[data-testid^='sick-note-camera-']").first
        tid = await cam.get_attribute("data-testid")
        nid = tid.replace("sick-note-camera-", "")
        n = len(pg._dlg)
        async with pg.expect_file_chooser(timeout=15000) as fc:
            await cam.click(force=True)
        await (await fc.value).set_files({"name": "note.png", "mimeType": "image/png", "buffer": png_bytes()})
        for _ in range(20):
            await pg.wait_for_timeout(1000)
            if any("Thank you" in m for m in pg._dlg[n:]):
                break
        res("E2 alert Thank you", any("Thank you" in m for m in pg._dlg[n:]), pg._dlg[n:])
        ok, card = await wait_txt(pg, T("sick-notes-card"), lambda t: "uploaded" in t)
        res("E3 uploaded + view btn", ok and await pg.locator(T(f"sick-note-view-{nid}")).count() > 0, card)
        await pg.screenshot(path=SS + "e.jpg", quality=40, full_page=False)
    except Exception as e:
        res("E exception", False, e)
        await pg.screenshot(path=SS + "e_err.jpg", quality=40, full_page=False)
    await ctx.close()


async def hr_restore_and_edit(b):
    ctx, pg = await session(b, "9537")
    try:
        ok = await go(pg, "/duty-roster/inbox", T("dr-inbox-sick-notes"))
        sec = await txt(pg, T("sick-notes-card"))
        res("F1 HR unpaid sick days", ok and "Sick days marked unpaid" in sec and "QA535-STAFF-B" in sec and "day unpaid" in sec, sec)
        await pg.screenshot(path=SS + "f_inbox.jpg", quality=40, full_page=False)
        await click(pg, T(f"sick-note-restore-{NOTE}"))
        seen = ""
        for _ in range(20):
            if await pg.locator(T(f"sick-note-status-{NOTE}")).count():
                seen = await txt(pg, T(f"sick-note-status-{NOTE}"))
                if "pay restored" in seen: break
            else:
                seen = "<item gone>"; break
            await pg.wait_for_timeout(500)
        res("F2 pay restored shown (or item removed at once)", "pay restored" in seen or seen == "<item gone>", seen)
        await go(pg, "/duty-roster/inbox", T("dr-inbox-roster-approve-x"), t=8000)
        res("F2b gone from inbox on reload", await pg.locator(T(f"sick-note-{NOTE}")).count() == 0)
        # HR edits the roster
        await go(pg, f"/duty-roster/{RID}", T("dr-cell-9536"))
        h = await txt(pg, T("dr-plan-locked-hint"))
        res("F3 HR hint = every change needs reason type (no today-only lock)", "only today" not in h, h)
        await click(pg, T("dr-day-2027-01-08")); await pg.wait_for_timeout(1000)
        res("F4 HR row tappable", not await disabled(pg, T("dr-cell-9536")))
        before = await txt(pg, T("dr-cell-9536"))
        await click(pg, T("dr-cell-9536")); await pg.wait_for_timeout(1000)
        picks = pg.locator("[data-testid^='code-pick-']")
        codes = [await picks.nth(i).get_attribute("data-testid") for i in range(await picks.count())]
        print("codes", codes, "before", before)
        target = "code-pick-SH-AFTERNOON" if "Afternoon" not in before else "code-pick-SH-MORNING"
        await click(pg, T(target)); await pg.wait_for_timeout(1000)
        res("F5 save enabled", not await disabled(pg, T("dr-plan-save")))
        await click(pg, T("dr-plan-save")); await pg.wait_for_timeout(5000)
        print("dialogs after save", pg._dlg[-3:])
        sub = await txt(pg, T("dr-plan-submit"))
        res("F6 submit label", "Send change for approval" in sub, sub)
        await click(pg, T("dr-plan-submit")); await pg.wait_for_timeout(1000)
        res("F7 reason-type modal", await pg.locator(T("reason-type-modal")).count() > 0)
        res("F8 send disabled w/o type", await disabled(pg, T("reason-type-send")))
        await click(pg, T("reason-type-store_need"))
        await pg.locator(T("reason-type-note")).first.fill("TEST_ hr edit")
        res("F9 send enabled", not await disabled(pg, T("reason-type-send")))
        await pg.screenshot(path=SS + "f_reason.jpg", quality=40, full_page=False)
        n = len(pg._dlg)
        await click(pg, T("reason-type-send")); await pg.wait_for_timeout(5000)
        res("F10 alert Sent for approval", any("Sent for approval" in m for m in pg._dlg[n:]), pg._dlg[n:])
        res("F errors", not pg._errs, pg._errs[:3])
    except Exception as e:
        res("F exception", False, e)
        await pg.screenshot(path=SS + "f_err.jpg", quality=40, full_page=False)
    await ctx.close()


async def director_approve(b):
    ctx, pg = await session(b, "9012")
    try:
        btn = T(f"dr-inbox-roster-approve-{RID}")
        ok = await go(pg, "/duty-roster/inbox", btn)
        body = await pg.locator("body").inner_text()
        res("G1 change card text", ok and "Change to the approved week by QA535-HR (TEST)" in body, body[:400])
        res("G2 Approve change label", "Approve change" in await txt(pg, btn), await txt(pg, btn))
        await pg.screenshot(path=SS + "g.jpg", quality=40, full_page=False)
        n = len(pg._dlg)
        await click(pg, btn); await pg.wait_for_timeout(5000)
        print("dialogs", pg._dlg[n:])
        res("G3 approved (card gone)", await pg.locator(btn).count() == 0)
    except Exception as e:
        res("G exception", False, e)
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        for k, f in (("A", manager_lock_and_create), ("B", staff_a_accept), ("C", manager_choose), ("D", staff_b_accept),
                     ("E", staff_sick_upload), ("F", hr_restore_and_edit), ("G", director_approve)):
            if want(k):
                await f(b)
        await b.close()
    print(f"\n{sum(1 for _, o in OUT if o)}/{len(OUT)} passed")

asyncio.run(main())
