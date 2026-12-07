"""pt.620 staff app + portal — nobody signed in → the sign-in screen (never an empty Home / Profile) · the ready reasons of View As
Staff are edited in the portal (add, reword, remove, standard list) and the staff app offers the same list.
QA only: 9013 signs in to the app, 9001 (Super Admin) edits the list and puts the standard list back; the saved list is restored
as it was at the end (nothing is deleted).
Run:  python3 /app/tests/ui620_signed_out_reasons.py   (~3 min, run with nohup; one suite at a time)."""
import asyncio
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import ui617_view_as as u  # noqa: E402

db, BASE, T, ok, FAILS, SS = u.db, u.BASE, u.T, u.ok, u.FAILS, "/tmp/620_"
KEY = "view_as_reasons"
STD = ["Staff complaint or issue reported", "Helping the person use the app", "Checking access and permissions", "Audit or compliance check", "Training or demonstration"]
CHIPS = "[data-testid^='va-reason-']:not([data-testid='va-reason-box']):not([data-testid='va-reason-own']):not([data-testid^='va-reason-edit-']):not([data-testid^='va-reason-remove-']):not([data-testid='va-reason-add'])"


async def signed_out_part(b, errs):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    for path, label in (("/(tabs)", "Home"), ("/profile", "Profile"), ("/team", "Team"), ("/sales", "Sales")):
        await pg.goto(BASE + path, wait_until="domcontentloaded")
        try:
            await pg.wait_for_url("**/login", timeout=90000)
            await pg.wait_for_selector("input", timeout=60000)
        except Exception:  # noqa: BLE001
            pass
        body = await pg.inner_text("body")
        ok(f"nobody signed in · opening {label} ({path}) goes straight to the sign-in screen", pg.url.rstrip("/").endswith("/login") and await pg.locator("input").count() >= 2
           and "Platform Modules" not in body and "Personal File" not in body, (pg.url, body[:160]))
        if path == "/(tabs)":
            await pg.screenshot(path=SS + "signed_out.jpg", quality=40, type="jpeg")
    # signing in from there works as before, and a signed-in person is never sent back
    await pg.locator("input").nth(0).fill("9013")
    await pg.locator("input").nth(1).fill(u.PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    ok("sign-in from that screen opens Home", "/login" not in pg.url and "Platform Modules" in await pg.inner_text("body"), pg.url)
    await pg.goto(BASE + "/profile", wait_until="domcontentloaded")
    await pg.get_by_text("Personal File").first.wait_for(timeout=120000)
    await pg.wait_for_timeout(2500)
    ok("signed in · reloading on Profile stays on Profile", "/profile" in pg.url and "QA-STAFF" in await pg.inner_text("body"), pg.url)
    await pg.get_by_text("Sign Out", exact=True).first.scroll_into_view_if_needed()
    await pg.get_by_text("Sign Out", exact=True).first.click()
    try:
        await pg.wait_for_url("**/login", timeout=60000)
    except Exception:  # noqa: BLE001
        pass
    ok("Logout ends on the sign-in screen", pg.url.rstrip("/").endswith("/login"), pg.url)
    await pg.goto(BASE + "/(tabs)", wait_until="domcontentloaded")
    try:
        await pg.wait_for_url("**/login", timeout=90000)
    except Exception:  # noqa: BLE001
        pass
    ok("…and Home stays closed after the logout", pg.url.rstrip("/").endswith("/login") and "Platform Modules" not in await pg.inner_text("body"), pg.url)
    await ctx.close()


async def chips(pg):
    return [x.strip() for x in await pg.locator(CHIPS).all_inner_texts()]


async def portal_part(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    await u.go(pg, "view-as", T("va-search"))
    ok("portal · the reason box has 'Edit the ready reasons'", await pg.is_visible(T("va-reasons-edit")) and await chips(pg) == STD, await chips(pg))
    await pg.click(T("va-reasons-edit"))
    await pg.wait_for_selector(T("va-reason-edit-0"), timeout=60000)
    vals = [await pg.input_value(T(f"va-reason-edit-{i}")) for i in range(5)]
    ok("the editor lists every ready reason with Remove, plus Add / Save / Cancel / standard list", vals == STD and await pg.locator("[data-testid^='va-reason-remove-']").count() == 5
       and all([await pg.is_visible(T(x)) for x in ("va-reason-add", "va-reasons-save", "va-reasons-cancel", "va-reasons-standard")]) and not await pg.is_visible(T("va-reasons-edit")), vals)
    await pg.fill(T("va-reason-edit-0"), "QA620 UI reworded reason")
    await pg.click(T("va-reason-remove-2"))
    await pg.click(T("va-reason-add"))
    await pg.fill(T("va-reason-edit-4"), "QA620 UI added reason")
    await pg.screenshot(path=SS + "reasons_editor.jpg", quality=40, type="jpeg")
    await pg.click(T("va-reasons-save"))
    await pg.wait_for_function("() => /ready reasons are saved/i.test(document.querySelector(\"[data-testid='va-msg']\").textContent)", timeout=30000)
    want = ["QA620 UI reworded reason", STD[1], STD[3], STD[4], "QA620 UI added reason"]
    ok("reword one, remove one, add one → Save: the buttons to pick from change at once", await chips(pg) == want and not await pg.is_visible(T("va-reasons-editor")) and await pg.is_visible(T("va-reasons-edit")), await chips(pg))
    ok("…and the list is kept on the server", (db.settings.find_one({"setting_type": KEY}) or {}).get("reasons") == want)
    await pg.click(T("va-reason-4"))
    ok("the added reason can be picked like any other", await pg.get_attribute(T("va-reason-4"), "aria-pressed") == "true")

    await pg.click(T("va-reasons-edit"))
    await pg.wait_for_selector(T("va-reason-edit-0"), timeout=60000)
    ok("the editor says who changed the list last", "Last changed by QA-ADMIN" in await pg.inner_text(T("va-reasons-changed")))
    await pg.click(T("va-reason-add"))
    await pg.fill(T("va-reason-edit-5"), "ok")
    await pg.click(T("va-reasons-save"))
    await pg.wait_for_function("() => /3 to 80/.test(document.querySelector(\"[data-testid='va-reasons-msg']\").textContent)", timeout=30000)
    ok("a reason that is too short is refused with a plain message — the editor stays open, nothing is lost", await pg.input_value(T("va-reason-edit-0")) == want[0] and await pg.input_value(T("va-reason-edit-5")) == "ok")
    await pg.click(T("va-reasons-cancel"))
    ok("Cancel leaves the list as it was", await chips(pg) == want and (db.settings.find_one({"setting_type": KEY}) or {}).get("reasons") == want)

    # the staff app offers the same list
    actx, apg = await u.app(b, "9001", errs)
    await apg.goto(BASE + "/view-as", wait_until="domcontentloaded")
    await apg.locator(T("view-as-search")).first.wait_for(state="visible", timeout=120000)
    await apg.locator(T("view-as-reason-0")).first.wait_for(state="visible", timeout=60000)
    got = [(await apg.locator(T(f"view-as-reason-{i}")).first.inner_text()).strip() for i in range(5)]
    ok("staff app · View As Staff offers the same edited list", got == want and await apg.locator(T("view-as-reason-5")).count() == 0, got)
    await apg.screenshot(path=SS + "app_reasons.jpg", quality=40, type="jpeg")
    await actx.close()

    # an empty list, then the standard list back
    await pg.click(T("va-reasons-edit"))
    await pg.wait_for_selector(T("va-reason-edit-0"), timeout=60000)
    for _ in range(5):
        await pg.click(T("va-reason-remove-0"))
    ok("every reason can be removed — the editor says everyone will type their own", await pg.is_visible(T("va-reasons-edit-empty")))
    await pg.click(T("va-reasons-save"))
    await pg.wait_for_selector(T("va-reasons-none"), timeout=30000)
    ok("with no ready reasons the page says 'type your own' and the box for your own words stays", await chips(pg) == [] and await pg.is_visible(T("va-reason-own")))
    await pg.fill(T("va-search"), "QA")
    await pg.wait_for_selector(T("va-person-9013"), timeout=60000)
    views = db.security_events.count_documents({"type": "view_as", "employee_id": "9001"})
    await pg.click(T("va-open-portal-9013"))
    await pg.wait_for_function("() => /why you are viewing/i.test(document.querySelector(\"[data-testid='va-msg']\").textContent)", timeout=15000)
    ok("…a view still cannot start without a reason", db.security_events.count_documents({"type": "view_as", "employee_id": "9001"}) == views)
    await pg.click(T("va-reasons-edit"))
    await pg.wait_for_selector(T("va-reasons-standard"), timeout=60000)
    await pg.click(T("va-reasons-standard"))
    ok("'Put back the standard list' fills the editor — it is kept only after Save", [await pg.input_value(T(f"va-reason-edit-{i}")) for i in range(5)] == STD and "press Save" in await pg.inner_text(T("va-reasons-msg"))
       and (db.settings.find_one({"setting_type": KEY}) or {}).get("reasons") == [])
    await pg.click(T("va-reasons-save"))
    await pg.wait_for_selector(T("va-reason-4"), timeout=30000)
    ok("…Save: the standard reasons are back", await chips(pg) == STD and (db.settings.find_one({"setting_type": KEY}) or {}).get("reasons") == STD, await chips(pg))
    await pg.screenshot(path=SS + "reasons_back.jpg", quality=40, type="jpeg")

    await ctx.close()


async def main():
    errs, orig = [], db.settings.find_one({"setting_type": KEY})
    if orig and orig.get("reasons") != STD:   # the checks start from the standard list; the owner's own list comes back at the end
        db.settings.update_one({"setting_type": KEY}, {"$unset": {"reasons": ""}})
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            for part in (signed_out_part, portal_part):
                try:
                    await part(b, errs)
                except Exception as e:  # noqa: BLE001
                    ok(f"{part.__name__} ran to the end", False, repr(e))
            await b.close()
    finally:
        if orig:
            db.settings.replace_one({"setting_type": KEY}, orig)
        else:
            db.settings.update_one({"setting_type": KEY}, {"$unset": {"reasons": "", "changed_by": "", "changed_by_name": "", "changed_at": ""}})
    ok("no page errors", not errs, errs[:3])
    print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED", f"({len(FAILS)} failed)")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
