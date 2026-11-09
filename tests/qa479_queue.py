import asyncio, sys
from playwright.async_api import async_playwright
from qa479_ui_common import new_page, shot, EXPO

RID = sys.argv[3] if len(sys.argv) > 3 else "806148b0-6341-4344-a10b-ddee75197bde"
MODE = sys.argv[1]  # return | approve


async def open_review(pg, who):
    tabbtn = pg.locator('a[href="/assessments"]')
    print(f"[{who}] Assessments tab link count:", await tabbtn.count())
    await tabbtn.first.click()
    await pg.wait_for_timeout(6000)
    body = await pg.inner_text("body")
    print(f"[{who}] url={pg.url} has 'My Forms'={'My Forms' in body} has 'To Review'={'To Review' in body or 'Review' in body}")
    await pg.get_by_text("Pending Review", exact=False).first.click()
    await pg.wait_for_timeout(2500)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        eid = "9001" if MODE == "final" else "9011"
        ctx, pg = await new_page(b, eid, force_role=(sys.argv[2] if len(sys.argv) > 2 else None))
        try:
            await open_review(pg, eid)
            await shot(pg, f"s_{MODE}_queue")
            card = pg.locator(f'[data-testid="route-approval-{RID}"]')
            print("approvals list:", await pg.locator('[data-testid="route-approvals"]').count(), "card:", await card.count())
            if await card.count():
                print("card text:", (await card.inner_text()).replace("\n", " | "))
            if MODE == "return":
                await pg.click(f'[data-testid="route-return-{RID}"]')
                await pg.wait_for_selector(f'[data-testid="route-return-comment-{RID}"]', timeout=5000)
                send = pg.locator(f'[data-testid="route-return-send-{RID}"]')
                dis = await send.evaluate("e => e.getAttribute('aria-disabled') || e.disabled || getComputedStyle(e).opacity")
                print("empty-comment send disabled/opacity:", dis)
                await send.click(force=True)
                await pg.wait_for_timeout(1500)
                print("card still present after empty send:", await card.count())
                await pg.fill(f'[data-testid="route-return-comment-{RID}"]', "Please add target numbers")
                await pg.click(f'[data-testid="route-return-send-{RID}"]')
                await pg.wait_for_timeout(5000)
                print("card after return:", await card.count())
            elif MODE == "approve":
                await pg.click(f'[data-testid="route-approve-{RID}"]')
                await pg.wait_for_timeout(5000)
                print("card after approve:", await card.count())
            elif MODE == "final":
                print("review btn:", await pg.locator(f'[data-testid="route-review-{RID}"]').count())
                await pg.click(f'[data-testid="route-review-{RID}"]')
                await pg.wait_for_timeout(6000)
                print("review url:", pg.url)
                await shot(pg, "s_final_reviewform")
                print("review body:", (await pg.inner_text("body"))[:1500].replace("\n", " | "))
            await shot(pg, f"s_{MODE}_after")
        except Exception as e:
            print("ERROR:", e)
            await shot(pg, f"err_{MODE}")
        await b.close()

asyncio.run(main())
