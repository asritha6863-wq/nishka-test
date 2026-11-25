"""pt.598 — Expo web: new guides (travel/sops/assessments) + quiz as 9013; manager 9011 list. Usage: ui598_expo.py staff|manager"""
import asyncio
import os
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD  # noqa: E402

SS = "/app/.screenshots"
os.makedirs(SS, exist_ok=True)
MODE = sys.argv[1] if len(sys.argv) > 1 else "staff"
R = []


def ok(n, c, x=""):
    R.append(bool(c)); print(("PASS " if c else "FAIL ") + n, x, flush=True)


def tid(t):
    return f'[data-testid="{t}"] >> visible=true'


async def vis(pg, t, timeout=30000):
    try:
        await pg.locator(tid(t)).first.wait_for(state="visible", timeout=timeout); return True
    except Exception:
        return False


async def txt(pg, t):
    loc = pg.locator(tid(t))
    return (await loc.first.inner_text()) if await loc.count() else ""


async def session(b, eid):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.on("dialog", lambda d: (print("DIALOG:", d.message[:200]), asyncio.ensure_future(d.accept())))
    await pg.goto(BASE_URL + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=150000)
    await pg.locator("input").nth(0).fill(eid); await pg.locator("input").nth(1).fill(QA_PWD); await pg.keyboard.press("Enter")
    for _ in range(120):
        await pg.wait_for_timeout(1000)
        if await pg.evaluate("() => Object.keys(localStorage).some(k => /token/i.test(k) && localStorage.getItem(k))") and await pg.locator("input[type=password]").count() == 0:
            break
    await pg.wait_for_timeout(3000)
    return ctx, pg


async def cards(pg):
    return await pg.evaluate("() => Array.from(document.querySelectorAll('[data-testid^=\"tutorial-card-\"]')).map(e => e.getAttribute('data-testid').replace('tutorial-card-',''))")


async def to_list(pg):
    await pg.goto(BASE_URL + "/profile", wait_until="domcontentloaded")
    f = await vis(pg, "user-manual-link", 90000)
    ok("user-manual-link visible", f)
    await pg.locator(tid("user-manual-link")).first.click()
    await pg.wait_for_selector('[data-testid^="tutorial-card-"]', timeout=60000)
    await pg.wait_for_timeout(2000)
    ok("on /help/tutorials", "/help/tutorials" in pg.url, pg.url)


async def img_w(pg):
    if not await pg.locator(tid("tutorial-step-image")).count():
        return None
    for _ in range(15):
        r = await pg.evaluate("() => { const w=[...document.querySelectorAll('[data-testid=\"tutorial-step-image\"]')].find(e=>e.offsetParent); if(!w) return null; const i=w.querySelector('img'); return i ? i.naturalWidth : -1 }")
        if r and r > 0:
            return r
        await pg.wait_for_timeout(1000)
    return r


async def walk(pg, key, expect_imgs):
    await pg.locator(tid(f"tutorial-open-{key}")).first.click()
    await vis(pg, "tutorial-step-tag", 60000); await pg.wait_for_timeout(2500)
    tag = (await txt(pg, "tutorial-step-tag")).strip()
    total = int(tag.split()[-1]) if tag else 0
    print(key, "tag", tag)
    imgs = {}
    for n in range(1, total + 1):
        w = await img_w(pg)
        imgs[n] = w
        if n == 1:
            bold = await pg.evaluate("() => { const b=[...document.querySelectorAll('[data-testid=\"tutorial-step-body\"]')].find(e=>e.offsetParent); if(!b) return []; return Array.from(b.querySelectorAll('*')).filter(e=>+getComputedStyle(e).fontWeight>=700).map(e=>e.textContent) }")
            raw = await txt(pg, "tutorial-step-body")
            ok(f"{key} step1 bold labels, no [[ ]]", "[[" not in raw, f"bold={bold[:5]}")
        if n < total:
            await pg.locator(tid("tutorial-next")).first.click(); await pg.wait_for_timeout(1200)
    with_img = sorted(k for k, v in imgs.items() if v and v > 0)
    ok(f"{key} images on steps {expect_imgs}", all(s in with_img for s in expect_imgs), f"have={with_img} raw={imgs}")
    return total, with_img


async def staff(b):
    ctx, pg = await session(b, "9013")
    await pg.evaluate("() => localStorage.removeItem('tutorial_lang')")
    await to_list(pg)
    ks = await cards(pg)
    need = ["travel", "sops", "assessments", "tickets", "attendance", "walkins_crm", "incentives"]
    ok("9013 list has new guides + old, no procurement", all(k in ks for k in need) and "procurement" not in ks, str(ks))
    await pg.screenshot(path=f"{SS}/t598_9013_list.jpeg", quality=40)
    # TRAVEL
    total, imgs = await walk(pg, "travel", [1, 3, 5, 6])
    ok("travel 10 steps", total == 10, str(total))
    ok("last button is quiz-start (not done)", await pg.locator(tid("tutorial-quiz-start")).count() == 1 and await pg.locator(tid("tutorial-done")).count() == 0)
    print("quiz-start label:", await txt(pg, "tutorial-quiz-start"))
    await pg.locator(tid("tutorial-quiz-start")).first.click()
    ok("quiz screen", await vis(pg, "tutorial-quiz", 20000))
    ok("3 questions", all([await pg.locator(tid(f"tutorial-quiz-q-{n}")).count() == 1 for n in range(3)]) and await pg.locator(tid("tutorial-quiz-q-3")).count() == 0)
    sub = pg.locator(tid("tutorial-quiz-submit")).first

    async def disabled():
        return await sub.evaluate("e => e.getAttribute('aria-disabled') === 'true' || e.disabled === true || getComputedStyle(e).opacity < 0.5")
    ok("submit disabled initially", await disabled())
    await pg.locator(tid("tutorial-quiz-q-0-opt-0")).first.click(); await pg.locator(tid("tutorial-quiz-q-1-opt-0")).first.click()
    await pg.wait_for_timeout(500)
    ok("submit still disabled with 2/3", await disabled())
    await pg.locator(tid("tutorial-quiz-q-2-opt-1")).first.click(); await pg.wait_for_timeout(500)
    ok("submit enabled with 3/3", not await disabled())
    await sub.click(); await pg.wait_for_timeout(5000)
    body = await pg.locator(tid("tutorial-quiz")).first.inner_text()
    ok("heading You got 2 of 3", "You got 2 of 3" in body, body[:300].replace("\n", " | "))
    sc = await txt(pg, "tutorial-quiz-score")
    ok("score says saved first try", "first try" in sc.lower(), sc)
    colors = await pg.evaluate("""() => { const g = id => { const e=[...document.querySelectorAll(`[data-testid="${id}"]`)].find(x=>x.offsetParent); return e ? getComputedStyle(e).borderColor + ' / ' + getComputedStyle(e).backgroundColor : null };
        return {q1o0: g('tutorial-quiz-q-1-opt-0'), q1o1: g('tutorial-quiz-q-1-opt-1'), q0o0: g('tutorial-quiz-q-0-opt-0'), q1o2: g('tutorial-quiz-q-1-opt-2')} }""")
    print("colors:", colors)
    def greenish(s): return s and any(x in s for x in ["22, 163, 74", "16, 185, 129", "5, 150, 105", "34, 197, 94", "21, 128, 61", "4, 120, 87"])
    def reddish(s): return s and any(x in s for x in ["220, 38, 38", "239, 68, 68", "185, 28, 28", "248, 113, 113", "225, 29, 72"])
    ok("right option green / wrong pick red", greenish(colors["q1o1"]) and reddish(colors["q1o0"]), str(colors))
    await pg.screenshot(path=f"{SS}/t598_quiz_result1.jpeg", quality=40)
    ok("retry visible", await vis(pg, "tutorial-quiz-retry", 5000))
    await pg.locator(tid("tutorial-quiz-retry")).first.click(); await pg.wait_for_timeout(1500)
    for q, o in [(0, 0), (1, 1), (2, 1)]:
        await pg.locator(tid(f"tutorial-quiz-q-{q}-opt-{o}")).first.click()
    await pg.wait_for_timeout(500)
    await pg.locator(tid("tutorial-quiz-submit")).first.click(); await pg.wait_for_timeout(5000)
    body = await pg.locator(tid("tutorial-quiz")).first.inner_text()
    ok("All right — well done!", "All right" in body and "well done" in body, body[:200].replace("\n", " | "))
    sc = await txt(pg, "tutorial-quiz-score")
    ok("first try 2 of 3 is what HR sees", "2 of 3" in sc and "HR" in sc, sc)
    ok("no retry after pass", await pg.locator(tid("tutorial-quiz-retry")).count() == 0)
    await pg.screenshot(path=f"{SS}/t598_quiz_result2.jpeg", quality=40)
    await pg.locator(tid("tutorial-quiz-done")).first.click(); await pg.wait_for_timeout(5000)
    ok("done -> list", "/help/tutorials" in pg.url, pg.url)
    await vis(pg, "tutorial-quiz-travel", 30000)
    pill = await txt(pg, "tutorial-quiz-travel")
    ok("pill Quiz 2/3", pill.strip() == "Quiz 2/3", pill)
    print("travel state:", await txt(pg, "tutorial-state-travel"))
    await pg.screenshot(path=f"{SS}/t598_list_after_quiz.jpeg", quality=40)
    # SOPs
    t2, _ = await walk(pg, "sops", [1, 2, 3, 4])
    print("sops steps", t2, "last quiz-start:", await pg.locator(tid("tutorial-quiz-start")).count())
    await pg.screenshot(path=f"{SS}/t598_sops_last.jpeg", quality=40)
    # language switch on sops step
    await pg.locator(tid("tutorial-bar-0")).first.click(); await pg.wait_for_timeout(1500)
    en = await txt(pg, "tutorial-step-title") + await txt(pg, "tutorial-step-body")
    rng = {"ml": ('\u0d00', '\u0d7f'), "hi": ('\u0900', '\u097f')}
    for code in ["ml", "tl", "hi"]:
        await pg.locator(tid(f"tutorial-lang-{code}")).first.click(); await pg.wait_for_timeout(8000)
        t = await txt(pg, "tutorial-step-title") + await txt(pg, "tutorial-step-body")
        tr = await pg.locator(tid("tutorial-translating")).count()
        if code in rng:
            changed = any(rng[code][0] <= c <= rng[code][1] for c in t)
        else:
            changed = t != en
        ok(f"sops lang {code} switches (or translating note)", changed or tr > 0, f"changed={changed} translating={tr} {t[:70]}")
        if code == "ml":
            await pg.screenshot(path=f"{SS}/t598_sops_ml.jpeg", quality=40)
    await pg.locator(tid("tutorial-lang-en")).first.click(); await pg.wait_for_timeout(3000)
    await pg.locator(tid("tutorial-back")).first.click(); await pg.wait_for_timeout(3000)
    if "/help/tutorials" not in pg.url:
        await pg.goto(BASE_URL + "/help/tutorials", wait_until="domcontentloaded")
    await pg.wait_for_selector('[data-testid^="tutorial-card-"] >> visible=true', timeout=60000)
    # Assessments
    t3, _ = await walk(pg, "assessments", [2, 3])
    print("assessments steps", t3)
    await pg.locator(tid("tutorial-bar-1")).first.click(); await pg.wait_for_timeout(2000)
    await pg.screenshot(path=f"{SS}/t598_assess_s2.jpeg", quality=40)
    print("page errors:", pg.errs[:5])
    await ctx.close()


async def assess(b):
    ctx, pg = await session(b, "9013")
    await to_list(pg)
    t3, _ = await walk(pg, "assessments", [2, 3])
    print("assessments steps", t3, "quiz-start:", await pg.locator(tid("tutorial-quiz-start")).count())
    await pg.locator(tid("tutorial-bar-1")).first.click(); await pg.wait_for_timeout(2000)
    await pg.screenshot(path=f"{SS}/t598_assess_s2.jpeg", quality=40)
    await pg.locator(tid("tutorial-lang-hi")).first.click(); await pg.wait_for_timeout(8000)
    t = await txt(pg, "tutorial-step-title")
    ok("assess hi switch", any('\u0900' <= c <= '\u097f' for c in t) or await pg.locator(tid("tutorial-translating")).count() > 0, t)
    await pg.locator(tid("tutorial-lang-en")).first.click(); await pg.wait_for_timeout(3000)
    print("page errors:", pg.errs[:5])
    await ctx.close()


async def manager(b):
    ctx, pg = await session(b, "9011")
    await to_list(pg)
    ks = await cards(pg)
    ok("9011 has travel, not sops/assessments", "travel" in ks and "sops" not in ks and "assessments" not in ks, str(ks))
    await pg.screenshot(path=f"{SS}/t598_9011_list.jpeg", quality=40)
    print("page errors:", pg.errs[:5])
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/pw-browsers/chromium_headless_shell-1248/chrome-headless-shell-linux-arm64/chrome-headless-shell")
        await {"staff": staff, "assess": assess, "manager": manager}[MODE](b)
        await b.close()
    print(f"RESULT {sum(R)}/{len(R)}")

asyncio.run(main())
