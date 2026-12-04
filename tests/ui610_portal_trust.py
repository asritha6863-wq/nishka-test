"""pt.610 admin portal — 'Trust this computer': after the code + tick, the 7-day secret is an HttpOnly cookie (nothing in page storage, not
in document.cookie); the next sign-in needs the password only; a browser trusted before the change (secret in page storage) is carried over
and the stored secret is deleted. QA 9012 only: it is a code-step account for the minute this runs and is put back; the QA computer is
revoked through an update at the end. Nothing is deleted."""
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from playwright.async_api import async_playwright
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from helpers.session_auth import hash_device_secret  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PW = os.environ["QA_ADMIN_PASSWORD"]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TRUST = "nishka_pc_trust_9012"
FAILS = []
STORES = """() => { const out = {}; for (let i = 0; i < localStorage.length; i += 1) { const k = localStorage.key(i); out[k] = localStorage.getItem(k); } return out; }"""


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:300]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


async def trust_cookie(ctx):
    return next((c for c in await ctx.cookies(BASE + "/api/portal-login/start") if c["name"] == TRUST), None)


async def sign_in(pg):
    await pg.goto(BASE + "/api/portal", wait_until="domcontentloaded")
    await pg.wait_for_selector("#login-emp-id", state="visible", timeout=120000)
    await pg.fill("#login-emp-id", "9012")
    await pg.fill("#login-pwd", PW)
    await pg.click("#login-btn")
    await pg.wait_for_function("() => getComputedStyle(document.getElementById('main-app')).display !== 'none' || getComputedStyle(document.getElementById('login-otp')).display !== 'none'", timeout=120000)
    return "in" if await pg.locator("#main-app").is_visible() else "code"


async def sign_out(pg):
    await pg.evaluate("() => logout()")
    await pg.wait_for_selector("#login-emp-id", state="visible", timeout=60000)
    await pg.wait_for_timeout(2500)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1440, "height": 800})
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))

        ok("a new computer is asked for the code", await sign_in(pg) == "code")
        dev = await pg.inner_text("#login-otp-dev")
        await pg.check("#login-otp-trust")
        await pg.fill("#login-otp-code", re.search(r"(\d{6})", dev).group(1))   # the sixth digit sends the code by itself
        await pg.wait_for_selector("#main-app", state="visible", timeout=120000)
        await pg.wait_for_timeout(2500)
        c = await trust_cookie(ctx)
        ok("code + 'Trust this computer' opens the portal", (await pg.inner_text("#user-name")).strip() != "")
        ok("the trust secret is an HttpOnly + Secure cookie for the sign-in calls only", bool(c) and c["httpOnly"] is True and c["secure"] is True and c["path"] == "/api/portal-login", c and {k: c[k] for k in ("httpOnly", "secure", "path")})
        st = await pg.evaluate(STORES)
        ok("nothing about the trust is kept in page storage", not any(k.startswith("nishka_pc_trust_") for k in st) and not (c and any(c["value"] in str(v) for v in st.values())), list(st))
        ok("a script cannot read it (document.cookie)", "nishka_pc_trust" not in await pg.evaluate("() => document.cookie"))
        ok("it is not sent with ordinary portal calls", TRUST not in [x["name"] for x in await ctx.cookies(BASE + "/api/auth/me")])
        await pg.screenshot(path="/tmp/610_portal_trust.jpg", quality=40, type="jpeg")

        await sign_out(pg)
        ok("Logout keeps the computer trusted", await trust_cookie(ctx) is not None)
        ok("next sign-in: password only, straight in", await sign_in(pg) == "in")
        await sign_out(pg)

        until = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
        db.trusted_devices.update_one({"employee_id": "9012", "kind": "computer", "active": True}, {"$set": {"secret_hash": hash_device_secret("kept-in-page-610")}})
        await ctx.clear_cookies(name=TRUST)
        await pg.evaluate("(v) => localStorage.setItem('nishka_pc_trust_9012', v)", json.dumps({"trust_secret": "kept-in-page-610", "trusted_until": until, "device_id": "x", "trust_days": 7}))
        ok("a browser trusted before the change goes straight in", await sign_in(pg) == "in")
        await pg.wait_for_timeout(1500)
        st, c2 = await pg.evaluate(STORES), await trust_cookie(ctx)
        ok("…its stored secret is deleted from page storage", "nishka_pc_trust_9012" not in st, list(st))
        ok("…and replaced by a fresh HttpOnly cookie", bool(c2) and c2["httpOnly"] is True and c2["value"] != "kept-in-page-610")
        await sign_out(pg)
        ok("…which keeps working", await sign_in(pg) == "in")
        await sign_out(pg)

        await ctx.clear_cookies(name=TRUST)
        ok("without the cookie the code is asked again", await sign_in(pg) == "code")
        ok("no page errors", not errs, errs[:3])
        await b.close()


orig = db.users.find_one({"employee_id": "9012"}, {"_id": 0, "is_test_account": 1, "personal_email": 1}) or {}
db.users.update_one({"employee_id": "9012"}, {"$set": {"is_test_account": False, "personal_email": "qa.otp610@example.com"}})
try:
    asyncio.run(main())
finally:
    db.trusted_devices.update_many({"employee_id": "9012", "kind": "computer", "active": True}, {"$set": {"active": False, "revoked_at": datetime.now(timezone.utc).isoformat(), "revoked_by": "qa610"}})
    db.portal_login_challenges.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    db.users.update_one({"employee_id": "9012"}, {"$set": {"is_test_account": orig.get("is_test_account", True), "personal_email": orig.get("personal_email")}})
print("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
