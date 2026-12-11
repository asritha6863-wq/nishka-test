"""pt.636 — INDEPENDENT verification (testing agent).
Tests the behaviours from outside using the public API, a handful of in-process calls
(signin_security.new_challenge, leave_ticket_check.check, leave_doc_reminder.send_reminders / send_manager_lists
all with test_only=True), and a short portal screen check. QA accounts only (9001/9011/9012/9013).
NEVER deletes anything, NEVER sends without test_only=True, QA contact fields end as None, sign-in settings
end as (code_email_first=True, app_trust_days=1), reminder settings end back to standard, QA636 swaps end
with status 'qa_parked', QA app trusts end revoked.
Run:  python3 /app/tests/_t636_independent.py  (~90 s; run alone — must not overlap with t636)."""
import asyncio
import io
import json
import sys
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t634_leave_docs_my_duty_friday as t4  # noqa: E402
import t636_codes_limits_tickets_swaps as t6  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, ok, PW = u.db, u.BASE, u.T, u.FAILS, u.ok, u.PW
API = BASE + "/api"
QA = ["9001", "9011", "9012", "9013"]
CONTACT = t6.CONTACT
MOB = "+971500000636"
STAMP = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
START = datetime.now(timezone.utc).replace(tzinfo=None)


def mail_of(eid):
    from helpers.email_settings import _ALLOWED_DOMAINS
    return f"qa636ind.{eid}@{sorted(_ALLOWED_DOMAINS)[0]}"


def clear_contacts(eid):
    db.users.update_one({"employee_id": eid}, {"$set": {k: None for k in CONTACT}})


async def api_tests():
    Ad, Mg, Dr, St = t4.t5.login("9001"), t4.t5.login("9011"), t4.t5.login("9012"), t4.t5.login("9013")

    from routes import signin_security as S
    from routes import leave_doc_reminder as R
    from routes import leave_ticket_check as TC

    # 1 · initial sign-in settings
    sec = t4.get("/signin-security", Ad).json()
    ok("GET /signin-security: code_email_first True; app_trust_days 1; trust_days 7",
       sec["code_email_first"] is True and sec["app_trust_days"] == 1 and sec["trust_days"] == 7, sec)

    # 2 · PUT signin-security: manager 403; bad values 400
    body_keep = {k: sec[k] for k in ("code_whatsapp", "code_email", "app_code_scope", "trust_days")}
    codes = [
        t4.put("/signin-security", Mg, {**body_keep, "code_email_first": True, "app_trust_days": 1}).status_code,
        t4.put("/signin-security", Ad, {**body_keep, "code_email_first": True, "app_trust_days": 0}).status_code,
        t4.put("/signin-security", Ad, {**body_keep, "code_email_first": True, "app_trust_days": 31}).status_code,
    ]
    ok("PUT /signin-security: manager 403; app_trust_days 0/31 → 400", codes == [403, 400, 400], codes)

    # 3 · code_destinations rule
    d_email = S.code_destinations({"work_email": mail_of("x"), "official_mobile": MOB}, dict(S.DEFAULTS))
    d_wa = S.code_destinations({"official_mobile": MOB}, dict(S.DEFAULTS))
    d_none = S.code_destinations({}, dict(S.DEFAULTS))
    ok("code_destinations: with e-mail → email only; without e-mail but with mobile → whatsapp only; with neither → empty",
       d_email["email"] and not d_email["mobile"] and not d_wa["email"] and d_wa["mobile"]
       and not d_none["email"] and not d_none["mobile"], (d_email, d_wa, d_none))

    # 4 · OTP request routing
    # 9013 starts with no contacts (QA fixtures): 409
    clear_contacts("9013")
    db.login_otps.update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
    r_no = requests.post(API + "/auth/otp/request", json={"employee_id": "9013"}, timeout=60)
    ok("POST /auth/otp/request without e-mail / mobile → 409",
       r_no.status_code == 409 and "No e-mail address or mobile number" in t4.detail(r_no),
       (r_no.status_code, t4.detail(r_no)))

    # 5 · with email + mobile → email
    db.users.update_one({"employee_id": "9012"},
                        {"$set": {k: None for k in CONTACT} | {"work_email": mail_of("9012"), "official_mobile": MOB}})
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    db.login_otps.update_many({"employee_id": "9012", "purpose": "reset"}, {"$set": {"purpose": "reset-qa-ind-old"}})
    r_em = requests.post(API + "/auth/otp/request", json={"employee_id": "9012"}, timeout=60)
    j_em = r_em.json() if r_em.status_code == 200 else {}
    ok("OTP with e-mail on file: channel=email, sent_to starts with 'e-mail ', dev_otp length 6",
       r_em.status_code == 200 and j_em.get("channel") == "email"
       and (j_em.get("sent_to") or [""])[0].startswith("e-mail ")
       and len(j_em.get("dev_otp", "")) == 6, (r_em.status_code, j_em))

    # verify signs in
    r_ver = requests.post(API + "/auth/otp/verify",
                         json={"employee_id": "9012", "code": j_em.get("dev_otp", "")}, timeout=60)
    ok("OTP verify with the e-mailed code signs in",
       r_ver.status_code == 200 and bool(r_ver.json().get("access_token")), r_ver.status_code)

    # 6 · without email but with mobile → whatsapp
    db.users.update_one({"employee_id": "9012"},
                        {"$set": {k: None for k in CONTACT} | {"official_mobile": MOB}})
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    r_wa = requests.post(API + "/auth/otp/request", json={"employee_id": "9012"}, timeout=60)
    j_wa = r_wa.json() if r_wa.status_code == 200 else {}
    ok("OTP with only a mobile: channel=whatsapp, sent_to starts with 'WhatsApp '",
       r_wa.status_code == 200 and j_wa.get("channel") == "whatsapp"
       and (j_wa.get("sent_to") or [""])[0].startswith("WhatsApp "), (r_wa.status_code, j_wa))

    # same rule on password-reset
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    db.users.update_one({"employee_id": "9012"},
                        {"$set": {k: None for k in CONTACT} | {"work_email": mail_of("9012")}})
    r_pr = requests.post(API + "/auth/password-reset/request", json={"employee_id": "9012"}, timeout=60)
    j_pr = r_pr.json() if r_pr.status_code == 200 else {}
    ok("password-reset request obeys the same rule: e-mail only",
       r_pr.status_code == 200 and j_pr.get("channel") == "email"
       and (j_pr.get("sent_to") or [""])[0].startswith("e-mail "), (r_pr.status_code, j_pr))
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})

    # 7 · reminder settings — permissions and validation
    base = {"limit": 3, "after_limit": "keep", "manager_list": True, "manager_whatsapp": True, "manager_email": True}
    CFG = "/leave/doc-reminders/settings"
    c0 = t4.get(CFG, Ad)
    r_emp = t4.get(CFG, St).status_code           # employee can't read
    perms = [
        t4.put(CFG, Mg, base).status_code,
        t4.put(CFG, St, base).status_code,
        t4.put(CFG, Ad, {**base, "limit": 0}).status_code,
        t4.put(CFG, Ad, {**base, "limit": 31}).status_code,
        t4.put(CFG, Ad, {**base, "after_limit": "whatever"}).status_code,
    ]
    ok("reminder settings: employee GET 403; manager/employee PUT 403; bad limit / after_limit → 400",
       c0.status_code == 200 and r_emp == 403 and perms == [403, 403, 400, 400, 400],
       (c0.status_code, r_emp, perms))

    # 8 · due() rule (11:00–13:59 UAE window)
    due = [R.due(datetime(2031, 3, 4, h, m)) for h, m in [(10, 59), (11, 0), (13, 59), (14, 0)]]
    ok("reminder window: 11:00..13:59 UAE true, before/after false",
       due == [False, True, True, False] and R.REMIND_AT == (11, 0), due)

    # 9 · send_reminders test_only=True no-op on a day with no due QA fixtures
    r_rem = await R.send_reminders("2031-07-04", test_only=True)
    ok("send_reminders(test_only=True) returns a dict with 'day' and 'reminded' fields and touches no real person",
       isinstance(r_rem, dict) and "day" in r_rem and "reminded" in r_rem
       and not db.notifications.count_documents({"notification_type": R.KIND,
                                                 "created_at": {"$gte": START},
                                                 "recipient_employee_id": {"$nin": QA}}),
       {k: r_rem.get(k) for k in ("day", "reminded", "flagged")})

    # 10 · send_manager_lists test_only=True
    r_lst = await R.send_manager_lists("2031-07-04", test_only=True)
    ok("send_manager_lists(test_only=True) returns {day, managers, lists, …} and never writes a real-person list",
       isinstance(r_lst, dict) and "managers" in r_lst and "lists" in r_lst
       and not db[R.LISTS].count_documents({"manager_id": {"$nin": QA}, "at": {"$gte": START.isoformat()}}),
       r_lst)

    # 11 · travel date rule
    lv = {"leave_type": "annual", "start_date": "2031-08-05", "end_date": "2031-08-20"}

    def f(dep, ret, kind=None, state="read"):
        return {"file_id": "x", "kind": kind, "travel": {"state": state, "departure": dep, "return": ret}}

    c = [
        TC.check(lv, [f("2031-08-05", "2031-08-20")]),
        TC.check(lv, [f("2031-08-04", "2031-08-21")]),
        TC.check(lv, [f("2031-08-02", "2031-08-20")]),
        TC.check(lv, [f("2031-08-05", "2031-08-25")]),
        TC.check(lv, []),
        TC.check({**lv, "leave_type": "sick"}, [{"file_id": "s", "kind": None}]),
    ]
    ok("ticket date rule: inside ±1 day OK; outside → mismatch; no ticket / sick leave → none",
       [x["state"] for x in c] == ["ok", "ok", "mismatch", "mismatch", "none", "none"]
       and "departure 02/08/2031 is 3 days before" in c[2]["reasons"][0]
       and "return 25/08/2031 is 5 days after" in c[3]["reasons"][0]
       and TC.GRACE_DAYS == 1, [x["state"] for x in c])

    # 12 · PUT /leave/files/<file>/travel-dates permissions / validation
    url = "/leave/files/LF-NOPE-NOT-A-FILE/travel-dates"
    r403a = t4.put(url, St, {"departure": "2031-11-18"}).status_code
    r403b = t4.put(url, Mg, {"departure": "2031-11-18"}).status_code
    r404 = t4.put(url, Ad, {"departure": "2031-11-18"}).status_code
    r401 = requests.put(API + url, json={"departure": "2031-11-18"}, timeout=60).status_code
    ok("travel-dates: employee / manager → 403; unknown file (as HR) → 404; no token → 401",
       (r403a, r403b, r404, r401) == (403, 403, 404, 401),
       (r403a, r403b, r404, r401))

    # 13 · swap summary — seed t636 fixtures then test permissions / filters
    t6.swap_fixtures()
    S_URL = "/duty-roster/swap-summary"
    r_ad = t4.get(S_URL, Ad, params={"employee_id": "9001", "month": "2031-03"})
    r_mg = t4.get(S_URL, Mg, params={"employee_id": "9011", "month": "2031-03"})
    r_mg_other = t4.get(S_URL, Mg, params={"employee_id": "9011", "month": "2031-03",
                                           "branch": "QA636 STORE"}).status_code
    r_emp = t4.get(S_URL, St, params={"employee_id": "9013", "month": "2031-03"}).status_code
    r_other = t4.get(S_URL, Mg, params={"employee_id": "9001", "month": "2031-03"}).status_code
    r_anon = requests.get(API + S_URL, params={"employee_id": "9001", "month": "2031-03"}, timeout=60).status_code
    r_bad = t4.get(S_URL, Ad, params={"employee_id": "9001", "month": "March"}).status_code
    jA, jM = r_ad.json(), r_mg.json()
    ok("swap-summary: 9001 all_stores True; 9011 all_stores False with HAMDAN only; 9013 403; "
       "someone else's id 403; no token 401; bad month 400; another store as 9011 → 403",
       r_ad.status_code == 200 and jA.get("all_stores") is True
       and r_mg.status_code == 200 and jM.get("all_stores") is False and jM.get("stores") == ["HAMDAN"]
       and r_emp == 403 and r_other == 403 and r_anon == 401 and r_bad == 400 and r_mg_other == 403,
       (r_ad.status_code, jA.get("all_stores"), jM.get("stores"), r_mg_other, r_emp, r_other, r_anon, r_bad))

    # frequent at >=3 and totals shape
    pA = {x["employee_id"]: x for x in jA.get("people", [])}
    ok("swap-summary totals carry requests/approved/people/frequent; frequent flag True from 3+",
       isinstance(jA.get("totals"), dict)
       and set(jA["totals"].keys()) >= {"requests", "approved", "people", "frequent"}
       and jA.get("frequent_from") == 3
       and any(p.get("frequent") is True for p in pA.values()),
       jA.get("totals"))

    # 14 · app trust in-process via new_challenge + /signin-code/verify
    u13_full = {**db.users.find_one({"employee_id": "9013"}, {"_id": 0, "password": 0}),
                "work_email": mail_of("9013")}
    db.trusted_devices.update_many(
        {"employee_id": "9013", "kind": "app", "active": True},
        {"$set": {"active": False, "revoked_at": datetime.now(timezone.utc).isoformat(),
                  "revoked_by": "t636ind"}})
    ch = await S.new_challenge(u13_full, "127.0.0.1", "app")
    DEV = "qa636ind-dev"
    r_tr = t4.post("/signin-code/verify", {}, {
        "challenge_id": ch["challenge_id"], "code": ch["dev_otp"],
        "trust_device": True, "device_id": DEV, "device_name": "QA636IND", "platform": "web",
    })
    ct = r_tr.json().get("code_trust") if r_tr.status_code == 200 else None
    left_h = ((datetime.fromisoformat(ct["trusted_until"]) - datetime.now(timezone.utc)).total_seconds() / 3600
              if ct else 0)
    good = await S.app_device_trusted("9013", DEV, ct["trust_secret"]) if ct else False
    bad_secret = await S.app_device_trusted("9013", DEV, "x" * 43) if ct else True
    ok("signin-code/verify with trust_device=True returns code_trust (trust_days=1, trusted_until ~24h) "
       "and app_device_trusted True only for that person/device/secret",
       r_tr.status_code == 200 and bool(ct) and ct.get("trust_days") == 1
       and 23.0 < left_h <= 24.5 and good is True and bad_secret is False,
       (r_tr.status_code, ct and {k: ct.get(k) for k in ("trust_days", "device_id")}, left_h, good, bad_secret))

    # revoke
    rev = t4.post("/trusted-devices/revoke", St, {"employee_id": "9013", "device_id": "app:" + DEV})
    after = (await S.app_device_trusted("9013", DEV, ct["trust_secret"])) if ct else True
    ok("trusted-devices/revoke by owner succeeds and the trust is no longer accepted",
       rev.status_code == 200 and rev.json().get("revoked") == 1 and after is False,
       (rev.status_code, after))

    # 15 · module registry entries exist for the changed areas (smoke)
    reg = {m["key"]: m for m in t4.get("/modules-registry", Ad).json()["modules"]}
    ok("module registry: leave_documents present (the pt.635 page where reminder settings live)",
       "leave_documents" in reg, list(reg)[:6])


async def portal_check(errs):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        try:
            ctx, pg = await u.portal(b, "9001", errs)
            await pg.wait_for_selector(T("nav-leave-documents"), state="attached", timeout=120000)
            await u.go(pg, "leave-documents", T("ld-table"))
            has_cfg = await pg.locator(T("ld-cfg")).count() == 1
            has_limit = await pg.locator(T("ld-cfg-limit")).count() == 1
            has_after = await pg.locator(T("ld-cfg-after")).count() == 1
            has_save = await pg.locator(T("ld-cfg-save")).count() == 1
            has_sum_flagged = await pg.locator(T("ld-sum-flagged")).count() == 1
            has_sum_mismatch = await pg.locator(T("ld-sum-mismatch")).count() == 1
            ok("portal · leave-documents: Reminder settings card (ld-cfg + limit + after + save) and summary chips",
               has_cfg and has_limit and has_after and has_save and has_sum_flagged and has_sum_mismatch,
               (has_cfg, has_limit, has_after, has_save, has_sum_flagged, has_sum_mismatch))
            await ctx.close()

            # signin-security card on settings
            ctx, pg = await u.portal(b, "9001", errs)
            await u.go(pg, "settings", T("signin-security-card"))
            await pg.wait_for_selector(T("ss-mail-first"), timeout=60000)
            has_mail = await pg.locator(T("ss-mail-first")).count() == 1
            has_days = await pg.locator(T("ss-app-days")).count() == 1
            ok("portal · settings: signin-security-card has ss-mail-first and ss-app-days",
               has_mail and has_days, (has_mail, has_days))
            await ctx.close()
        finally:
            await b.close()


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")

    # snapshot settings
    sec0 = (db.settings.find_one({"setting_type": "signin_security"}, {"_id": 0}) or {}).get("config") or {}
    rem0 = db.leave_settings.find_one({"_id": "reminders"}, {"_id": 0}) or {}
    errs = []
    try:
        await api_tests()
        try:
            await portal_check(errs)
        except Exception as e:  # noqa: BLE001
            ok("portal check ran", False, repr(e)[:400])
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        # Restore QA contact fields to None
        for e in QA:
            clear_contacts(e)
        # Restore sign-in security to standard (code_email_first True, app_trust_days 1)
        from routes import signin_security as S
        standard = {**S.DEFAULTS, **sec0, "code_email_first": True, "app_trust_days": 1}
        # keep only the DEFAULTS keys
        standard = {k: standard[k] for k in S.DEFAULTS if k in standard}
        db.settings.update_one({"setting_type": "signin_security"},
                               {"$set": {"config": standard, "updated_at": datetime.now(timezone.utc)}},
                               upsert=True)
        # Restore reminder settings to standard: limit 3, keep, list/wa/mail True
        base = {"limit": 3, "after_limit": "keep", "manager_list": True, "manager_whatsapp": True, "manager_email": True}
        db.leave_settings.update_one({"_id": "reminders"},
                                     {"$set": {**base, "updated_at": datetime.now(timezone.utc).isoformat()}},
                                     upsert=True)
        # Park QA636 swaps back
        db.duty_roster_swaps.update_many({"qa": "t636"}, {"$set": {"status": "qa_parked"}})
        # Revoke any QA app trusts this run left
        db.trusted_devices.update_many(
            {"employee_id": {"$in": QA}, "kind": "app", "active": True},
            {"$set": {"active": False,
                      "revoked_at": datetime.now(timezone.utc).isoformat(),
                      "revoked_by": "t636ind-teardown"}})
        # Mark any login_otps for this run as used
        db.login_otps.update_many({"employee_id": {"$in": QA}, "used": False}, {"$set": {"used": True}})
        ok("cleanup: contacts cleared, signin-security reset, reminder settings reset, QA swaps parked, app trusts revoked",
           all((db.users.find_one({"employee_id": e}, {k: 1 for k in CONTACT}) or {}).get(k) in (None, "", 0)
               for e in QA for k in CONTACT)
           and db.duty_roster_swaps.count_documents({"qa": "t636", "status": {"$ne": "qa_parked"}}) == 0
           and db.trusted_devices.count_documents({"employee_id": {"$in": QA}, "kind": "app", "active": True}) == 0,
           ())
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
