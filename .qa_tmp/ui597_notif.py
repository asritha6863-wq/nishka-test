import asyncio, sys
sys.argv=[sys.argv[0],"x"]
exec(open('ui597_expo.py').read().split("async def main():")[0])
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        ctx, pg = await session(b, "9011")
        await pg.goto(BASE_URL + "/notifications", wait_until="domcontentloaded")
        await pg.wait_for_selector('[data-testid^="notification-"]', timeout=90000); await pg.wait_for_timeout(4000)
        loc = pg.locator('[data-testid^="notification-"] >> visible=true').filter(has_text="guide")
        n = await loc.count(); print("guide notifs", n)
        if not n:
            loc = pg.locator('[data-testid^="notification-"] >> visible=true').filter(has_text="Helpdesk"); n = await loc.count(); print("helpdesk notifs", n)
        if n:
            print("text:", (await loc.first.inner_text()).replace("\n"," | ")[:200])
            await loc.first.click(); await pg.wait_for_timeout(8000)
            ok("notification opens guide in app", "/help/tutorial/" in pg.url, pg.url)
            ok("viewer loaded", await vis(pg, "tutorial-step-tag", 60000))
        await pg.screenshot(path=f"{SS}/t597_notif.jpeg", quality=40)
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")
asyncio.run(main())
