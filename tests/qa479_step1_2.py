import asyncio, re
from playwright.async_api import async_playwright
from qa479_ui_common import new_page, shot, EXPO

SEED = "6fb497e7-d3e6-4a1e-ab22-3a08c7f90966"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg = await new_page(b, "9001")
        try:
            await pg.goto(EXPO + "/hr/form-routes", wait_until="domcontentloaded")
            await pg.wait_for_selector('[data-testid="route-new"]', timeout=90000)
            await pg.wait_for_timeout(1500)
            body = await pg.inner_text("body")
            print("S1 header:", "Review routes" in body, "| direct card:", await pg.locator('[data-testid="route-direct"]').count(),
                  "| seeded:", await pg.locator(f'[data-testid="route-card-{SEED}"]').count(),
                  "| summary:", "QA-MANAGER (TEST) → QA admin (final) → HR" in body,
                  "| dept heads:", "Department heads" in body, "not set — tap to pick" in body)
            await shot(pg, "s1_routes")
            await pg.click('[data-testid="route-new"]')
            await pg.wait_for_selector('[data-testid="route-name-input"]', timeout=10000)
            body = await pg.inner_text("body")
            print("S1 sheet:", "The chain" in body, "Add a step" in body,
                  [k for k in ["manager", "director", "dept_head", "hr", "person"] if await pg.locator(f'[data-testid="route-add-{k}"]').count()], "Save route" in body)
            await pg.click('[data-testid="route-add-manager"]')
            await pg.click('[data-testid="route-add-hr"]')
            await pg.fill('[data-testid="route-name-input"]', "QA-ROUTE-UI tmp")
            print("S1 preview summary:", await pg.inner_text('[data-testid="route-summary"]'))
            await shot(pg, "s1_sheet")
            await pg.click('[data-testid="route-save"]')
            await pg.wait_for_timeout(4000)
            card = pg.locator('[data-testid^="route-card-"]', has_text="QA-ROUTE-UI tmp")
            n = await card.count()
            print("S1 new card count:", n)
            if n:
                txt = await card.first.inner_text()
                print("S1 new card text:", txt.replace("\n", " | "))
                tid = await card.first.get_attribute("data-testid")
                rid = tid.replace("route-card-", "")
                print("S1 new route id:", rid)
                # open edit, verify it loads then close
                await pg.click(f'[data-testid="route-edit-{rid}"]')
                await pg.wait_for_selector('[data-testid="route-name-input"]', timeout=10000)
                print("S1 edit name:", await pg.input_value('[data-testid="route-name-input"]'), "| steps:", await pg.locator('[data-testid^="route-step-"]:not([data-testid^="route-step-remove"])').count())
                await pg.click('[data-testid="route-editor-close"]')
                await pg.wait_for_timeout(800)
                await pg.click(f'[data-testid="route-delete-{rid}"]')
                await pg.wait_for_timeout(4000)
                print("S1 after delete card count:", await pg.locator(f'[data-testid="route-card-{rid}"]').count())
                await shot(pg, "s1_after_delete")
            # STEP 2
            await pg.goto(EXPO + "/hr/create-form", wait_until="domcontentloaded")
            await pg.wait_for_selector('[data-testid="route-picker"]', timeout=90000)
            await pg.wait_for_timeout(2000)
            await pg.locator('[data-testid="route-picker"]').scroll_into_view_if_needed()
            opts = await pg.locator('[data-testid^="route-option-"]').evaluate_all("els => els.map(e => e.getAttribute('data-testid') + ' :: ' + e.innerText.replace(/\\n/g,' | '))")
            print("S2 options:", opts)
            await shot(pg, "s2_picker_default")
            await pg.click(f'[data-testid="route-option-{SEED}"]')
            await pg.wait_for_timeout(600)
            await shot(pg, "s2_picker_selected")
            # check radio icon via style border color
            sel = await pg.locator(f'[data-testid="route-option-{SEED}"]').evaluate("e => getComputedStyle(e).borderColor")
            dire = await pg.locator('[data-testid="route-option-direct"]').evaluate("e => getComputedStyle(e).borderColor")
            print("S2 border seeded vs direct:", sel, dire)
            await pg.click('[data-testid="route-manage-link"]')
            await pg.wait_for_timeout(3000)
            print("S2 manage link url:", pg.url)
        except Exception as e:
            print("ERROR:", e)
            await shot(pg, "err_s12")
        await b.close()

asyncio.run(main())
