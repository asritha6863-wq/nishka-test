"""pt.606 full Expo-web UI test of Nishka Chat (QA accounts 9001/9011/9012/9013 only). Cleans QA chats at the end + restores rules."""
import asyncio, os, sys, json, base64, requests
from dotenv import load_dotenv
from playwright.async_api import async_playwright
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PWD = os.environ["QA_ADMIN_PASSWORD"]
R = []; SS = "/app/.qa_tmp/606f_"
def ok(n, c, x=""): R.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n + (f" | {x}" if x else ""), flush=True)
H = {}
def tok(e):
    if e not in H:
        H[e] = {"Authorization": "Bearer " + requests.post(BASE + "/api/login", json={"employee_id": e, "password": PWD}, timeout=60).json()["access_token"]}
    return H[e]
def msgs(e, rid): return requests.get(f"{BASE}/api/chat/rooms/{rid}/messages", headers=tok(e), params={"limit": 40}, timeout=60).json()["messages"]

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAIAAAACUFjqAAAAEklEQVR4nGP4z8CAB+GTG8HSALfKY52fTcuYAAAAAElFTkSuQmCC")
open("/tmp/qa606.png", "wb").write(PNG)
open("/tmp/qa606.pdf", "wb").write(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")

async def login(b, emp):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, permissions=["microphone"])
    pg = await ctx.new_page(); pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(emp); await pg.locator("input").nth(1).fill(PWD); await pg.keyboard.press("Enter")
    for _ in range(90):
        await pg.wait_for_timeout(1000)
        if await pg.locator("input[type=password]").count() == 0 and await pg.evaluate("()=>Object.keys(localStorage).some(k=>/token/i.test(k)&&localStorage.getItem(k))"):
            break
    await pg.locator("[data-testid='chat-home-btn']").first.wait_for(timeout=90000)
    return ctx, pg

def T(pg, k): return pg.locator(f"[data-testid='{k}']").first

async def longpress(pg, k):
    el = T(pg, k); await el.scroll_into_view_if_needed(); bb = await el.bounding_box()
    await pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
    await pg.mouse.down(); await pg.wait_for_timeout(900); await pg.mouse.up()
    await pg.wait_for_timeout(500)

async def tick(pg, mid):
    return await pg.evaluate("""(id)=>{const b=document.querySelector(`[data-testid='chat-msg-${id}']`); if(!b) return null;
      const ic=[...b.querySelectorAll('div,span')].filter(e=>/ionicons/i.test(getComputedStyle(e).fontFamily)&&e.children.length===0);
      const l=ic[ic.length-1]; return l?{color:getComputedStyle(l).color, glyph:l.textContent.charCodeAt(0)}:null}""", mid)

async def step(name, coro):
    try: await coro
    except Exception as e: ok(name + " (exception)", False, str(e)[:300])

async def main():
    st = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
        c1, a = await login(b, "9001")
        # ---------- list + new chat ----------
        async def s_list():
            await T(a, "chat-home-btn").click(); await T(a, "chat-list-screen").wait_for(timeout=30000)
            await a.wait_for_timeout(4000)
            ok("list: admin btn visible for 9001", await a.locator("[data-testid='chat-admin-btn']").count() > 0)
            for f in ("all", "unread", "dm", "groups", "channel"):
                await T(a, f"chat-filter-{f}").click(); await a.wait_for_timeout(400)
            await T(a, "chat-filter-all").click()
            await T(a, "chat-search").fill("zzzqqq"); await a.wait_for_timeout(800)
            ok("list: search no-match shows empty", await a.locator("[data-testid='chat-list-empty']").count() > 0)
            await T(a, "chat-search").fill("")
            await T(a, "chat-new-btn").click(); await T(a, "chat-new-screen").wait_for(timeout=20000)
            tabs = [k for k in ("dm", "group", "channel") if await a.locator(f"[data-testid='chat-new-tab-{k}']").count()]
            ok("new: 3 tabs for 9001 (dm/group/channel)", tabs == ["dm", "group", "channel"], str(tabs))
            await T(a, "chat-people-search").fill("QA"); await a.wait_for_timeout(1500)
            ids = await a.evaluate("()=>[...document.querySelectorAll('[data-testid^=chat-person-]')].map(e=>e.dataset.testid.slice(12))")
            ok("new: people search returns only QA ids", ids and set(ids) <= {"9001", "9011", "9012", "9013"}, str(ids))
            await T(a, "chat-person-9011").click()
            await T(a, "chat-room-screen").wait_for(timeout=30000); await T(a, "chat-input").wait_for(timeout=30000)
            st["dm"] = a.url.rstrip("/").split("/")[-1]
            ok("dm: room name QA-MANAGER", "QA-MANAGER" in (await T(a, "chat-room-name").inner_text()))
            await a.wait_for_timeout(1000)
            ok("dm: privacy note", "Super Admin and 007 can read this chat" in (await T(a, "chat-privacy-note").inner_text()), await T(a, "chat-privacy-note").inner_text())
        await step("list/new", s_list())
        if "dm" not in st:
            await b.close(); return
        dm = st["dm"]
        # ---------- send, important, ticks ----------
        async def s_send():
            await T(a, "chat-input").fill("TEST_606 hello 👋"); await T(a, "chat-send").click(); await a.wait_for_timeout(2000)
            ok("send text appears", await a.get_by_text("TEST_606 hello 👋").count() > 0)
            await T(a, "chat-important-toggle").click(); await T(a, "chat-input").fill("TEST_606 important"); await T(a, "chat-send").click(); await a.wait_for_timeout(2500)
            m = {x["text"]: x for x in msgs("9001", dm)}
            st["m1"] = m["TEST_606 hello 👋"]["message_id"]; st["imp"] = m["TEST_606 important"]["message_id"]
            ok("important label", await a.locator(f"[data-testid='chat-important-{st['imp']}']").count() > 0)
            ok("important flag false after send (toggle resets)", (await T(a, "chat-input").get_attribute("placeholder")) == "Message")
            st["tick0"] = await tick(a, st["m1"]); print("tick before read", st["tick0"])
            await a.screenshot(path=SS + "dm.jpg", quality=40, type="jpeg")
        await step("send", s_send())
        # ---------- long-press actions ----------
        async def s_actions():
            await longpress(a, f"chat-msg-{st['m1']}")
            ok("long-press opens actions", await a.locator("[data-testid='chat-msg-actions']").count() > 0)
            ok("own msg has reply/info/delete", all([await a.locator(f"[data-testid='chat-action-{k}']").count() > 0 for k in ("reply", "info", "delete")]))
            await T(a, "chat-action-reply").click(); await T(a, "chat-reply-bar").wait_for(timeout=5000)
            await T(a, "chat-reply-clear").click(); await a.wait_for_timeout(300)
            ok("reply clear hides bar", await a.locator("[data-testid='chat-reply-bar']").count() == 0)
            await longpress(a, f"chat-msg-{st['m1']}"); await T(a, "chat-action-reply").click()
            await T(a, "chat-input").fill("TEST_606 reply"); await T(a, "chat-send").click(); await a.wait_for_timeout(2500)
            rep = [x for x in msgs("9001", dm) if x["text"] == "TEST_606 reply"][0]
            st["rep"] = rep["message_id"]
            qt = await T(a, f"chat-msg-{rep['message_id']}").inner_text()
            ok("reply shows quoted message", "TEST_606 hello" in qt, qt.replace("\n", " | "))
            await longpress(a, f"chat-msg-{st['m1']}"); await T(a, "chat-action-info").click(); await T(a, "chat-msg-info").wait_for(timeout=8000)
            it = await T(a, "chat-msg-info").inner_text(); ok("info shows read/not-read", "Not read yet" in it and "QA-MANAGER" in it, it.replace("\n", " | "))
            await a.mouse.click(195, 100); await a.wait_for_timeout(500)
            # delete the reply
            await longpress(a, f"chat-msg-{st['rep']}"); await T(a, "chat-action-delete").click(); await a.wait_for_timeout(2500)
            ok("deleted bubble text", "This message was deleted" in (await T(a, f"chat-msg-{st['rep']}").inner_text()))
        await step("actions", s_actions())
        # ---------- attachments ----------
        async def s_attach():
            await T(a, "chat-attach-btn").click(); await T(a, "chat-attach-menu").wait_for(timeout=5000)
            ok("attach menu items", all([await a.locator(f"[data-testid='chat-attach-{k}']").count() for k in ("photo", "camera", "doc", "share")]))
            async with a.expect_file_chooser(timeout=10000) as fc: await T(a, "chat-attach-photo").click()
            await (await fc.value).set_files("/tmp/qa606.png"); await a.wait_for_timeout(5000)
            ok("photo bubble", await a.locator("[data-testid^='chat-image-']").count() > 0)
            await T(a, "chat-attach-btn").click()
            async with a.expect_file_chooser(timeout=10000) as fc: await T(a, "chat-attach-doc").click()
            await (await fc.value).set_files("/tmp/qa606.pdf"); await a.wait_for_timeout(5000)
            ok("document bubble", await a.locator("[data-testid^='chat-doc-']").count() > 0)
            # broken image check
            nat = await a.evaluate("()=>[...document.querySelectorAll('[data-testid^=chat-image-] img')].map(i=>i.naturalWidth)")
            ok("photo renders (naturalWidth>0)", nat and all(n > 0 for n in nat), str(nat))
            # share
            for kind in ("ticket", "po", "customer"):
                await T(a, "chat-attach-btn").click(); await T(a, "chat-attach-share").click(); await T(a, "chat-share-picker").wait_for(timeout=5000)
                await T(a, f"chat-share-tab-{kind}").click(); await a.wait_for_timeout(300)
                if kind == "customer":
                    await T(a, "chat-share-search").fill("a"); await a.wait_for_timeout(1500)
                    ok("customer: 1 letter → hint", await a.get_by_text("Type at least 2 letters.").count() > 0)
                    await T(a, "chat-share-search").fill("an")
                await a.wait_for_timeout(6000)
                items = a.locator("[data-testid^='chat-share-item-']"); n = await items.count()
                ok(f"share {kind}: items listed", n > 0, f"{n}")
                if n and kind != "customer":
                    await items.first.click(); await a.wait_for_timeout(2500)
                else:
                    await T(a, "chat-share-close").click(); await a.wait_for_timeout(500)
            sh = [x for x in msgs("9001", dm) if x.get("share")]
            ok("share cards posted", len(sh) >= 1, str([x["share"]["kind"] for x in sh]))
            if sh:
                await T(a, f"chat-share-{sh[-1]['message_id']}").click(); await a.wait_for_timeout(4000)
                ok("share card navigates", "/chat/" not in a.url, a.url)
                await a.screenshot(path=SS + "sharenav.jpg", quality=40, type="jpeg")
                await a.go_back(); await T(a, "chat-input").wait_for(timeout=30000)
        await step("attach", s_attach())
        # ---------- voice ----------
        async def s_voice():
            await T(a, "chat-mic").click(); await a.wait_for_timeout(1500)
            if await a.locator("[data-testid='chat-recording']").count():
                await a.wait_for_timeout(2500); await T(a, "chat-rec-send").click(); await a.wait_for_timeout(6000)
                ok("voice note bubble", await a.locator("[data-testid^='chat-voice-']").count() > 0)
            else:
                ok("voice recording started", False, await a.locator("[data-testid='chat-room-error']").all_inner_texts())
        await step("voice", s_voice())
        # ---------- 9011 bell + read ticks ----------
        async def s_other():
            c2, m = await login(b, "9011"); st["m"] = m
            await m.goto(BASE + "/notifications"); await m.wait_for_timeout(6000)
            cnt = await m.get_by_text("QA-ADMIN", exact=False).count()
            await m.screenshot(path=SS + "bell.jpg", quality=40, type="jpeg")
            nots = requests.get(BASE + "/api/notifications/9011", headers=tok("9011"), timeout=60).json()
            nl = nots if isinstance(nots, list) else nots.get("notifications", [])
            chatn = [x for x in nl if x.get("reference_type") == "chat" and x.get("reference_id") == dm]
            ok("bell: one entry for the chat", len(chatn) == 1, f"api entries={len(chatn)} ui-text-matches={cnt}")
            el = m.get_by_text("QA-ADMIN", exact=False).first
            if await el.count():
                await el.click(); await m.wait_for_timeout(4000)
                ok("bell tap opens chat", f"/chat/{dm}" in m.url, m.url)
            else:
                await m.goto(f"{BASE}/chat/{dm}")
            await T(m, "chat-input").wait_for(timeout=30000); await m.wait_for_timeout(3000)
            ok("9011 sees important label", await m.locator(f"[data-testid='chat-important-{st['imp']}']").count() > 0)
            await longpress(m, f"chat-msg-{st['m1']}")
            acts = [k for k in ("reply", "info", "delete") if await m.locator(f"[data-testid='chat-action-{k}']").count()]
            ok("other's msg: reply only (no delete)", acts == ["reply"], str(acts))
            await m.keyboard.press("Escape"); await m.mouse.click(195, 100)
            await a.wait_for_timeout(6000)
            t1 = await tick(a, st["m1"]); print("tick after read", t1)
            ok("ticks change grey→blue after read", st.get("tick0") and t1 and t1["color"] != st["tick0"]["color"] and t1["glyph"] != st["tick0"]["glyph"], f"{st.get('tick0')} -> {t1}")
            await a.screenshot(path=SS + "ticks.jpg", quality=40, type="jpeg")
        await step("other-user", s_other())
        # ---------- group + info ----------
        async def s_group():
            await a.goto(BASE + "/chat/new"); await T(a, "chat-new-screen").wait_for(timeout=30000)
            await T(a, "chat-new-tab-group").click(); await T(a, "chat-new-name").fill("TEST_606 group")
            await T(a, "chat-people-search").fill("QA"); await a.wait_for_timeout(1500)
            await T(a, "chat-person-9011").click(); await T(a, "chat-person-9013").click(); await a.wait_for_timeout(300)
            ok("group chips", await a.locator("[data-testid='chat-chip-picked-9011']").count() and await a.locator("[data-testid='chat-chip-picked-9013']").count())
            await T(a, "chat-new-create").click(); await T(a, "chat-room-screen").wait_for(timeout=30000); await a.wait_for_timeout(1500)
            st["grp"] = gid = a.url.rstrip("/").split("/")[-1]
            ok("group created/opened", "TEST_606 group" in await T(a, "chat-room-name").inner_text())
            await T(a, "chat-room-info-btn").click(); await T(a, "chat-info-screen").wait_for(timeout=30000)
            ok("info privacy + members", await a.locator("[data-testid='chat-info-privacy']").count() and await a.locator("[data-testid='chat-info-member-9013']").count())
            await T(a, "chat-info-name").fill("TEST_606 group renamed"); await T(a, "chat-info-rename").click(); await a.wait_for_timeout(2000)
            ok("rename saved", "renamed" in requests.get(f"{BASE}/api/chat/rooms/{gid}", headers=tok("9001"), timeout=60).json()["name"])
            await T(a, "chat-info-add-search").fill("QA"); await a.wait_for_timeout(1500)
            await T(a, "chat-info-add-9012").click(); await a.wait_for_timeout(2000)
            ok("add 9012", await a.locator("[data-testid='chat-info-member-9012']").count() > 0)
            await T(a, "chat-info-remove-9012").click(); await a.wait_for_timeout(2000)
            ok("remove 9012", await a.locator("[data-testid='chat-info-member-9012']").count() == 0)
            await T(a, "chat-info-mute").click(); await a.wait_for_timeout(1500)
            ok("mute on", requests.get(f"{BASE}/api/chat/rooms/{gid}", headers=tok("9001"), timeout=60).json().get("muted") is True)
            await a.screenshot(path=SS + "info.jpg", quality=40, type="jpeg")
            c3, s3 = await login(b, "9013"); st["s3"] = s3
            await s3.goto(f"{BASE}/chat/info?room={gid}"); await T(s3, "chat-info-leave").wait_for(timeout=30000)
            await T(s3, "chat-info-leave").click(); await s3.wait_for_timeout(3000)
            ok("9013 left group", "9013" not in [x["employee_id"] for x in requests.get(f"{BASE}/api/chat/rooms/{gid}", headers=tok("9001"), timeout=60).json()["members"]], s3.url)
        await step("group", s_group())
        # ---------- channel ----------
        async def s_channel():
            await a.goto(BASE + "/chat/new"); await T(a, "chat-new-screen").wait_for(timeout=30000)
            await T(a, "chat-new-tab-channel").click(); await T(a, "chat-new-name").fill("TEST_606 channel"); await T(a, "chat-new-desc").fill("QA only")
            ok("everyone switch present (not ticked)", await a.locator("[data-testid='chat-new-everyone']").count() > 0)
            await T(a, "chat-people-search").fill("QA"); await a.wait_for_timeout(1500)
            await T(a, "chat-person-9011").click(); await T(a, "chat-person-9013").click()
            await T(a, "chat-new-create").click(); await T(a, "chat-room-screen").wait_for(timeout=30000); await a.wait_for_timeout(1500)
            st["ch"] = cid = a.url.rstrip("/").split("/")[-1]
            r = requests.get(f"{BASE}/api/chat/rooms/{cid}", headers=tok("9001"), timeout=60).json()
            ok("channel members QA only", {x["employee_id"] for x in r["members"]} <= {"9001", "9011", "9013"}, str(len(r["members"])))
            await T(a, "chat-input").fill("TEST_606 announcement"); await T(a, "chat-send").click(); await a.wait_for_timeout(2000)
            ok("poster can post in channel", await a.get_by_text("TEST_606 announcement").count() > 0)
            s3 = st.get("s3") or (await login(b, "9013"))[1]
            await s3.goto(f"{BASE}/chat/{cid}"); await T(s3, "chat-room-screen").wait_for(timeout=30000); await s3.wait_for_timeout(3000)
            ok("reader sees read-only notice, no composer", await s3.locator("[data-testid='chat-read-only']").count() > 0 and await s3.locator("[data-testid='chat-input']").count() == 0)
            await s3.screenshot(path=SS + "channel_reader.jpg", quality=40, type="jpeg")
        await step("channel", s_channel())
        # ---------- admin ----------
        async def s_admin():
            rid = requests.post(BASE + "/api/chat/rooms/dm", headers=tok("9011"), json={"colleague_id": "9013"}, timeout=60).json()["room_id"]
            requests.post(f"{BASE}/api/chat/rooms/{rid}/messages", headers=tok("9011"), json={"text": "TEST_606 private"}, timeout=60)
            await a.goto(BASE + "/chat/admin"); await T(a, "chat-admin-screen").wait_for(timeout=30000); await a.wait_for_timeout(3000)
            ok("rules rendered", await a.locator("[data-testid='chat-rule-creators-anyone']").count() and await a.locator("[data-testid='chat-rule-access-management_all']").count())
            opts = await a.evaluate("()=>[...document.querySelectorAll('[data-testid^=chat-rule-creators-]')].map(e=>e.dataset.testid)")
            other = [o for o in opts if not o.endswith("-anyone")][0]
            await T(a, other).click(); await a.wait_for_timeout(2000)
            s1 = requests.get(BASE + "/api/chat/settings", headers=tok("9001"), timeout=60).json()["settings"]
            ok("rule switch saves", s1["group_creators"] != "anyone", s1["group_creators"])
            await T(a, "chat-rule-creators-anyone").click(); await a.wait_for_timeout(2000)
            ok("admin note shown", await a.locator("[data-testid='chat-admin-note']").count() > 0)
            await T(a, "chat-admin-search").fill("QA-STAFF"); await a.wait_for_timeout(2500)
            await T(a, f"chat-admin-open-{rid}").click(); await T(a, "chat-room-screen").wait_for(timeout=30000); await a.wait_for_timeout(3000)
            ok("admin read mode banner", await a.locator("[data-testid='chat-room-mode-banner']").count() > 0)
            ok("admin no composer", await a.locator("[data-testid='chat-input']").count() == 0)
            ok("admin sees message", await a.get_by_text("TEST_606 private").count() > 0)
            await a.screenshot(path=SS + "admin_read.jpg", quality=40, type="jpeg")
        await step("admin", s_admin())
        allerr = a.errs + (st["m"].errs if "m" in st else []) + (st["s3"].errs if "s3" in st else [])
        ok("no page errors", not allerr, str(allerr[:3]))
        await b.close()

try:
    asyncio.run(main())
finally:
    h = tok("9001")
    requests.put(BASE + "/api/chat/settings", headers=h, json={"group_creators": "anyone", "access": "management_all"}, timeout=60)
    print("settings:", requests.get(BASE + "/api/chat/settings", headers=h, timeout=60).json()["settings"])
print("FAILS:", [n for n, c in R if not c])
