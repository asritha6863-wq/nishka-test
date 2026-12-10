"""pt.636 — (1) Sign-in codes by e-mail only (OTP sign-in, Forgot password, the code after the password); WhatsApp only for people with
no e-mail on their profile. (2) App: 'Don't ask for a code on this device for 1 day' (the password is still asked; the owner's setting).
(3) Reminder limit: after N reminders the request is flagged to HR ('Needs HR decision'); HR chooses keep / stop. (4) The approving
manager's daily list of team requests without their document. (5) Travel dates read from the ticket, warning in the Leave Documents
report when they fall outside the leave; HR can correct / read again. (6) Swap summary with the frequent swappers.
QA only: 9001 Super Admin (HR rights), 9011 manager of HAMDAN, 9012 director, 9013 employee. Contact details are typed for 9011 / 9012 /
9013 for the run and put back; the sign-in and reminder settings are put back; QA leaves (2031) end cancelled; QA swaps DRS-QA636-*
(month 03/2031 + 04/2031) are kept and end parked (status 'qa_parked' — in no list or history); the QA app trust ends revoked. Reminders and lists run in-process for
QA accounts only (`test_only=True`). THE SUITE DELETES NOTHING and writes to no real person. The preview never sends (SAFETY_MODE).
Run:  nohup python3 /app/tests/t636_codes_limits_tickets_swaps.py > /tmp/t636.log 2>&1 &   (~7 min; alone)."""
import asyncio
import io
import json
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t634_leave_docs_my_duty_friday as t4  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok, PW = u.db, u.BASE, u.T, u.FAILS, "/tmp/636_", u.ok, u.PW
API = BASE + "/api"
get, post, put, up, ask, act, detail, PNG, PDF = t4.get, t4.post, t4.put, t4.up, t4.ask, t4.act, t4.detail, t4.PNG, t4.PDF
QA = ["9001", "9011", "9012", "9013"]
START = datetime.now(timezone.utc).replace(tzinfo=None)
STAMP = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
UAE_TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
D = [(UAE_TODAY + timedelta(days=i)).isoformat() for i in range(12)]
CONTACT = ("official_mobile", "mobile_number", "personal_mobile", "work_email", "email", "personal_email")
MOB = "+971500000636"
REPORT, CFG = "/leave/documents-report", "/leave/doc-reminders/settings"
LA, LB, LC = "LV-QA636-A", "LV-QA636-B", "LV-QA636-C"
DEV = "qa636-device-1"
SWAPS = [  # id, branch, requester, colleague, day, status
    ("1", "HAMDAN", "9013", "9011", "2031-03-03", "approved"), ("2", "HAMDAN", "9013", "9011", "2031-03-10", "approved"), ("3", "HAMDAN", "9013", "9011", "2031-03-17", "approved"),
    ("4", "HAMDAN", "9013", "9011", "2031-03-20", "rejected"), ("5", "HAMDAN", "9012", "9013", "2031-03-24", "approved"), ("6", "HAMDAN", "9013", "9011", "2031-03-26", "cancelled"),
    ("7", "HAMDAN", "9012", "9011", "2031-03-27", "pending_manager"), ("8", "QA636 STORE", "9012", "9001", "2031-03-25", "approved"), ("9", "HAMDAN", "9013", "9011", "2031-04-07", "approved")]
WHO = {"9001": "QA-ADMIN (TEST)", "9011": "QA-MANAGER (TEST)", "9012": "QA-DIRECTOR (TEST)", "9013": "QA-STAFF (TEST)"}


def mail(eid):
    from helpers.email_settings import _ALLOWED_DOMAINS
    return f"qa636.{eid}@{sorted(_ALLOWED_DOMAINS)[0]}"


def bells(eid, kind, ref=None):
    q = {"recipient_employee_id": eid, "notification_type": kind, "created_at": {"$gte": START}}
    return db.notifications.count_documents({**q, **({"reference_id": ref} if ref else {})})


def last_bell(eid, kind, ref=None):
    return db.notifications.find_one({"recipient_employee_id": eid, "notification_type": kind, **({"reference_id": ref} if ref else {})}, sort=[("created_at", -1)]) or {}


def contact(eid, **kw):
    db.users.update_one({"employee_id": eid}, {"$set": {**{k: None for k in CONTACT}, **kw}})


def fake_request(path="/api/login"):
    from starlette.requests import Request
    return Request({"type": "http", "method": "POST", "path": path, "raw_path": path.encode(), "query_string": b"", "headers": [(b"user-agent", b"qa636-suite")],
                    "client": ("127.0.0.1", 50636), "server": ("testserver", 80), "scheme": "http"})


def ticket_png(out="04 NOV 2031", back="06 NOV 2031"):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1300, 640), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 30)
    lines = ["ELECTRONIC TICKET RECEIPT                    QA AIR", "Passenger: TEST / QA STAFF MR      Booking ref: QA636X", "Date of issue: 01 JUL 2031",
             "", "FLIGHT   FROM            TO              DATE          TIME", f"QA 532   DXB Dubai       COK Kochi       {out}   03:10"]
    lines += ([f"QA 533   COK Kochi       DXB Dubai       {back}   04:45"] if back else []) + ["", "Baggage 30 KG   Status OK   Fare AED 1,450.00"]
    for i, t in enumerate(lines):
        d.text((40, 40 + i * 60), t, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def send(h, lt, a, b=None, files=None, reason="QA636 test request"):
    ids = [up(h, n, d, c).json()["file_id"] for n, d, c in (files or [])]
    r = ask(h, "9013", lt, a, b, ids=ids or None, reason=reason)
    assert r.status_code == 200, (r.status_code, detail(r))
    return r.json()["leave_id"]


def file_of(leave_id, kind=None):
    return db.leave_files.find_one({"leave_id": leave_id, "removed_at": None, "kind": kind} if kind else {"leave_id": leave_id, "removed_at": None, "kind": {"$ne": "return_ticket"}})


def wait_read(file_id, secs=150):
    t0 = time.time()
    while time.time() - t0 < secs:
        t = (db.leave_files.find_one({"file_id": file_id}) or {}).get("travel") or {}
        if t.get("state") in ("read", "unread", "error"):
            return t
        time.sleep(3)
    return (db.leave_files.find_one({"file_id": file_id}) or {}).get("travel") or {}


def row_of(h, leave_id, **params):
    d = get(REPORT, h, params={"q": leave_id, **params}).json()
    return next((r for r in d.get("rows", []) if r["leave_id"] == leave_id), None)


# ───────────────────────── 1 · codes by e-mail ─────────────────────────
async def codes_part(Ad, Mg):
    from routes import signin_security as S
    both = {"official_mobile": MOB, "work_email": mail("9012")}
    d = [S.code_destinations(both, dict(S.DEFAULTS)), S.code_destinations({"official_mobile": MOB}, dict(S.DEFAULTS)), S.code_destinations(both, {**S.DEFAULTS, "code_email_first": False}),
         S.code_destinations(both, {**S.DEFAULTS, "code_email": False}), S.code_destinations({"personal_mobile": MOB, "personal_email": "qa636@gmail.com"}, dict(S.DEFAULTS)),
         S.code_destinations({}, dict(S.DEFAULTS))]
    ok("the rule: a person with an e-mail gets the code by e-mail only; without an e-mail by WhatsApp; a personal address counts too; 'E-mail first' unticked = both at once (as before); "
       "e-mail switched off = WhatsApp; no contact at all = nowhere",
       d[0]["email"] == both["work_email"] and d[0]["mobile"] == "" and d[1]["email"] == "" and len(d[1]["mobile"]) >= 8 and d[2]["email"] and len(d[2]["mobile"]) >= 8
       and d[3]["email"] == "" and len(d[3]["mobile"]) >= 8 and d[4] == {"mobile": "", "email": "qa636@gmail.com"} and d[5] == {"mobile": "", "email": ""} and S.DEFAULTS["code_email_first"] is True, d)

    sec = get("/signin-security", Ad).json()
    ok("sign-in settings: 'E-mail only' is on to start with, the app's 'No code on this device' lasts 1 day, a trusted computer still 7",
       sec["code_email_first"] is True and sec["app_trust_days"] == 1 and sec["trust_days"] == 7, sec)
    r = requests.post(API + "/auth/otp/request", json={"employee_id": "9013"}, timeout=60)
    ok("OTP sign-in for a person with no e-mail and no mobile: 409 'No e-mail address or mobile number is on file'", r.status_code == 409 and "No e-mail address or mobile number" in detail(r), (r.status_code, detail(r)))

    contact("9012", **both)
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    db.login_otps.update_many({"employee_id": "9012", "purpose": "reset"}, {"$set": {"purpose": "reset-qa-old"}})
    n0 = db.signin_email_log.count_documents({"employee_id": "9012"})
    r = requests.post(API + "/auth/otp/request", json={"employee_id": "9012"}, timeout=60)
    j = r.json()
    row = db.login_otps.find_one({"employee_id": "9012"}, sort=[("created_at", -1)]) or {}
    log = db.signin_email_log.find_one({"employee_id": "9012"}, sort=[("sent_at", -1)]) or {}
    ok("OTP sign-in for a person with an e-mail AND a mobile: the code goes by e-mail only — the answer names the masked address, nothing by WhatsApp",
       r.status_code == 200 and j["channel"] == "email" and j["delivery"] == "email" and j["masked_phone"].startswith("e-mail ") and j["sent_to"] == [j["masked_phone"]]
       and both["work_email"] not in json.dumps(j) and "WhatsApp" not in json.dumps(j) and len(j.get("dev_otp", "")) == 6, j)
    ok("…kept as an e-mail code (no mobile on the code row) and written to the sign-in e-mail log (never the code itself)",
       row.get("delivery_channel") == "email" and row.get("mobile_number") == "" and row.get("email_masked") and db.signin_email_log.count_documents({"employee_id": "9012"}) == n0 + 1
       and log.get("purpose") == "otp_login" and j["dev_otp"] not in json.dumps(log, default=str) and both["work_email"] not in json.dumps(log, default=str), (row.get("delivery_channel"), log))
    r = requests.post(API + "/auth/otp/verify", json={"employee_id": "9012", "code": j["dev_otp"]}, timeout=60)
    ok("…the e-mailed code signs the person in", r.status_code == 200 and bool(r.json().get("access_token")) and r.json()["user"]["employee_id"] == "9012", (r.status_code, detail(r)))

    r = requests.post(API + "/auth/password-reset/request", json={"employee_id": "9012"}, timeout=60)
    j = r.json()
    ok("Forgot password: the reset code goes by e-mail only as well", r.status_code == 200 and j["channel"] == "email" and j["purpose"] == "reset" and j["sent_to"][0].startswith("e-mail "), j)
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})

    contact("9012", official_mobile=MOB)
    r = requests.post(API + "/auth/otp/request", json={"employee_id": "9012"}, timeout=60)
    j = r.json()
    row = db.login_otps.find_one({"employee_id": "9012"}, sort=[("created_at", -1)]) or {}
    ok("no e-mail on the profile: the code goes by WhatsApp to the official mobile (the only case left)",
       r.status_code == 200 and j["channel"] == "whatsapp" and j["delivery"] == "official" and j["sent_to"][0].startswith("WhatsApp ") and len(row.get("mobile_number") or "") >= 8
       and row.get("delivery_channel") == "official" and not row.get("email_masked"), j)
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})

    u13 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "password": 0})
    a = await S.new_challenge({**u13, **both}, "127.0.0.1", "portal")
    db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
    b = await S.new_challenge({**u13, "official_mobile": MOB}, "127.0.0.1", "device")
    db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
    ok("the code after the password (portal + app) and the weekly Face ID check follow the same rule: e-mail only with an address, WhatsApp only without",
       len(a["sent_to"]) == 1 and a["sent_to"][0].startswith("e-mail ") and len(b["sent_to"]) == 1 and b["sent_to"][0].startswith("WhatsApp "), (a["sent_to"], b["sent_to"]))

    # the owner's switch
    r = [put("/signin-security", Mg, {**{k: sec[k] for k in ("code_whatsapp", "code_email", "app_code_scope", "trust_days")}, "code_email_first": False, "app_trust_days": 2}).status_code,
         put("/signin-security", Ad, {**{k: sec[k] for k in ("code_whatsapp", "code_email", "app_code_scope", "trust_days")}, "code_email_first": True, "app_trust_days": 0}).status_code,
         put("/signin-security", Ad, {**{k: sec[k] for k in ("code_whatsapp", "code_email", "app_code_scope", "trust_days")}, "code_email_first": True, "app_trust_days": 31}).status_code]
    r2 = put("/signin-security", Ad, {**{k: sec[k] for k in ("code_whatsapp", "code_email", "app_code_scope", "trust_days")}, "code_email_first": False, "app_trust_days": 2})
    contact("9012", **both)
    r3 = requests.post(API + "/auth/otp/request", json={"employee_id": "9012"}, timeout=60)
    db.login_otps.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
    c = await S.new_challenge({**u13, **both}, "127.0.0.1", "app")
    db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
    back = put("/signin-security", Ad, {k: sec[k] for k in ("code_whatsapp", "code_email", "code_email_first", "app_code_scope", "trust_days", "app_trust_days")})
    ok("only 007 / Super Admin changes the sign-in settings (manager 403); the app's days must be 1–30 (0 and 31 → 400)", r == [403, 400, 400], r)
    ok("'E-mail only' unticked by the owner: the OTP sign-in goes by WhatsApp and the code after the password to both at once (as it was); the app's days follow the setting; put back",
       r2.status_code == 200 and r2.json()["code_email_first"] is False and r2.json()["app_trust_days"] == 2 and r3.json().get("channel") == "whatsapp" and len(c["sent_to"]) == 2
       and c["app_trust_days"] == 2 and back.status_code == 200 and back.json()["code_email_first"] is True and back.json()["app_trust_days"] == 1, (r2.status_code, r3.json(), c["sent_to"]))


# ───────────────────────── 2 · the app: no code on this device for 1 day ─────────────────────────
async def trust_part(St, Mg):
    from routes import auth as A
    from routes import signin_security as S
    contact("9013", work_email=mail("9013"), official_mobile=MOB)
    u13 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "password": 0})
    db.trusted_devices.update_many({"employee_id": {"$in": QA}, "kind": "app", "active": True}, {"$set": {"active": False, "revoked_at": datetime.now(timezone.utc).isoformat(), "revoked_by": "t636"}})
    n0 = db.trusted_devices.count_documents({"employee_id": "9013", "kind": "app"})
    ch = await S.new_challenge(u13, "127.0.0.1", "app")
    r = post("/signin-code/verify", {}, {"challenge_id": ch["challenge_id"], "code": ch["dev_otp"]})
    ok("the code step without the tick signs in as before: no trust is kept",
       r.status_code == 200 and bool(r.json().get("access_token")) and "code_trust" not in r.json() and db.trusted_devices.count_documents({"employee_id": "9013", "kind": "app"}) == n0, (r.status_code, detail(r)))
    ch = await S.new_challenge(u13, "127.0.0.1", "app")
    r = post("/signin-code/verify", {}, {"challenge_id": ch["challenge_id"], "code": ch["dev_otp"], "trust_device": True, "device_id": DEV, "device_name": "QA636 phone", "platform": "web"})
    j = r.json()
    ct = j.get("code_trust") or {}
    rec = db.trusted_devices.find_one({"employee_id": "9013", "device_id": "app:" + DEV}) or {}
    left = (datetime.fromisoformat(ct["trusted_until"]) - datetime.now(timezone.utc)).total_seconds() / 3600 if ct else 0
    ok("ticked 'Don't ask for a code on this device': the sign-in answers with this device's own secret, valid for 1 day",
       r.status_code == 200 and bool(j.get("access_token")) and ct.get("trust_days") == 1 and 23.9 < left <= 24 and len(ct.get("trust_secret", "")) >= 30 and ct.get("device_id") == DEV, (r.status_code, ct, left))
    ok("…kept as an 'app' trust of that person and device (only a hash of the secret is stored)",
       rec.get("kind") == "app" and rec.get("active") is True and rec.get("device_name") == "QA636 phone" and rec.get("trusted_until") == ct.get("trusted_until")
       and ct.get("trust_secret") not in json.dumps(rec, default=str) and bool(rec.get("secret_hash")), {k: rec.get(k) for k in ("kind", "active", "device_name", "trusted_until")})
    t = [await S.app_device_trusted("9013", DEV, ct["trust_secret"]), await S.app_device_trusted("9013", DEV, "x" * 43), await S.app_device_trusted("9013", "another-device", ct["trust_secret"]),
         await S.app_device_trusted("9011", DEV, ct["trust_secret"]), await S.app_device_trusted("9013", DEV, ""), await S.app_device_trusted("9013", "", ct["trust_secret"])]
    ok("the trust holds only for that person on that device with that secret", t == [True, False, False, False, False, False], t)

    real = S.app_code_needed
    S.app_code_needed = lambda user, cfg: user.get("employee_id") == "9013"   # a QA account never needs the code — pretend 9013 is a portal person for these calls
    try:
        cred = lambda **kw: A.UserLogin(employee_id="9013", password=PW, supports_code=True, **kw)   # noqa: E731
        a = await A.login(cred(), fake_request())
        db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        b = await A.login(cred(device_id=DEV, trust_secret=ct["trust_secret"]), fake_request())
        c = await A.login(cred(device_id=DEV, trust_secret="wrong-secret"), fake_request())
        db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        db.trusted_devices.update_one({"_id": rec["_id"]}, {"$set": {"trusted_until": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}})
        d = await A.login(cred(device_id=DEV, trust_secret=ct["trust_secret"]), fake_request())
        db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        db.trusted_devices.update_one({"_id": rec["_id"]}, {"$set": {"trusted_until": ct["trusted_until"]}})
        try:
            bad = await A.login(A.UserLogin(employee_id="9013", password="not-the-password", supports_code=True, device_id=DEV, trust_secret=ct["trust_secret"]), fake_request())
        except Exception as e:  # noqa: BLE001
            bad = getattr(e, "status_code", repr(e))
        db.users.update_one({"employee_id": "9013"}, {"$set": {"failed_login_attempts": 0}})
        ok("password sign-in of a person who needs the code: asked for the code (by e-mail only) on a device that is not ticked",
           a.get("otp_required") is True and len(a["sent_to"]) == 1 and a["sent_to"][0].startswith("e-mail ") and "access_token" not in a, a)
        ok("…on the ticked device the password alone signs in — no code for 1 day", bool(b.get("access_token")) and b.get("code_trusted") is True and "otp_required" not in b, list(b)[:6])
        ok("…a wrong secret, or the day being over, asks for the code again; the password is always checked (a wrong password is refused, tick or not)",
           c.get("otp_required") is True and d.get("otp_required") is True and bad in (401, 423), (list(c)[:3], list(d)[:3], bad))   # 423 = the 3rd wrong password within the hour (earlier runs)
        lst = get("/trusted-devices/list", St, params={"employee_id": "9013"})
        mine = [x for x in (lst.json() if isinstance(lst.json(), list) else lst.json().get("devices") or []) if x.get("device_id") == "app:" + DEV] if lst.status_code == 200 else []
        r1 = post("/trusted-devices/revoke", Mg, {"employee_id": "9013", "device_id": "app:" + DEV})
        r2 = post("/trusted-devices/revoke", St, {"employee_id": "9013", "device_id": "app:" + DEV})
        e = await A.login(cred(device_id=DEV, trust_secret=ct["trust_secret"]), fake_request())
        db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        ok("the person sees the trusted app under Trusted devices and can remove it there (a colleague cannot): after that the code is asked again",
           len(mine) == 1 and mine[0].get("kind") == "app" and r1.status_code == 403 and r2.status_code == 200 and r2.json()["revoked"] == 1 and e.get("otp_required") is True
           and await S.app_device_trusted("9013", DEV, ct["trust_secret"]) is False, (lst.status_code, mine, r1.status_code, r2.status_code))
    finally:
        S.app_code_needed = real
    r = requests.post(API + "/login", json={"employee_id": "9013", "password": PW, "supports_code": True, "device_id": DEV, "trust_secret": "anything"}, timeout=60)
    ok("a person who needs no code signs in as always — the two extra fields of the sign-in change nothing", r.status_code == 200 and bool(r.json().get("access_token")) and "code_trusted" not in r.json())


# ───────────────────────── 3 · reminder limit → 'Needs HR decision' ─────────────────────────
def seed_leave(lid, day, lt, **extra):
    db.leave_requests.replace_one({"leave_id": lid}, {**t4.leave_doc(lid, day, lt), "reason": "QA636 — waiting for its document", "qa": "t636", **extra}, upsert=True)


async def limit_part(Ad, Mg, St):
    from routes import leave_doc_reminder as R
    base = {"limit": 3, "after_limit": "keep", "manager_list": True, "manager_whatsapp": True, "manager_email": True}
    c0 = get(CFG, Ad).json()
    ok("reminder settings to start with: HR is told after 3 reminders, the employee is still reminded after that, the manager's daily list is on (app note + WhatsApp + e-mail), 11:00",
       {k: c0.get(k) for k in base} == base and c0["can_edit"] is True and c0["time"] == "11:00", c0)
    r = [put(CFG, St, {**base, "limit": 2}).status_code, put(CFG, Mg, {**base, "limit": 2}).status_code, get(CFG, St).status_code, put(CFG, Ad, {**base, "limit": 0}).status_code,
         put(CFG, Ad, {**base, "limit": 31}).status_code, put(CFG, Ad, {**base, "after_limit": "sometimes"}).status_code]
    ok("only HR / an administrator changes them (employee and manager 403; the employee cannot even read them); the limit must be 1–30 and the choice 'keep' or 'stop' (400)", r == [403, 403, 403, 400, 400, 400], r)
    r = put(CFG, Ad, {**base, "limit": 2, "manager_email": False})
    hist = (db.leave_settings.find_one({"_id": "reminders"}) or {}).get("history") or [{}]
    ok("HR sets 'tell HR after 2 reminders': saved, and who changed what is kept",
       r.status_code == 200 and r.json()["limit"] == 2 and r.json()["manager_email"] is False and hist[-1].get("by") == "9001" and hist[-1]["to"]["limit"] == 2 and hist[-1]["from"]["limit"] == 3, r.json())

    seed_leave(LA, "2031-07-07", "sick")   # sick fixtures stay before 01/08/2031 (t635 expects no QA sick leave after it)
    seed_leave(LB, "2031-10-08", "annual")
    hr_qa = db.users.distinct("employee_id", {"is_test_account": True, "role": {"$in": ["hr", "superadmin"]}, "is_active": {"$ne": False}, "status": {"$ne": "inactive"}})
    real0 = db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "doc_reminder": {"$exists": True}})
    h0 = {e: bells(e, R.FLAG_KIND) for e in QA}
    r1 = await R.send_reminders(D[1], test_only=True)
    b1 = last_bell("9013", R.KIND, LA)
    ok("1st reminder (below the limit): the employee is reminded, nothing is flagged, HR is not told",
       {x["leave_id"] for x in r1["leaves"]} == {LA, LB} and "flagged" not in r1 and not (db.leave_requests.find_one({"leave_id": LA})["doc_reminder"]).get("flagged_at")
       and "HR has been informed" not in str(b1.get("message")) and {e: bells(e, R.FLAG_KIND) for e in QA} == h0, r1)
    r2 = await R.send_reminders(D[2], test_only=True)
    la, b2, hb = db.leave_requests.find_one({"leave_id": LA}), last_bell("9013", R.KIND, LA), last_bell("9001", R.FLAG_KIND, LA)
    ok("2nd reminder = the limit: the request is flagged to HR once — the employee's reminder says 'HR has been informed that it is still not there'",
       {x["leave_id"] for x in r2["leaves"]} == {LA, LB} and set(r2.get("flagged") or []) == {LA, LB} and la["doc_reminder"]["count"] == 2 and bool(la["doc_reminder"].get("flagged_at"))
       and la["doc_reminder"].get("flagged_after") == 2 and str(b2.get("message")).endswith("HR has been informed that it is still not there."), (r2, b2.get("message")))
    ok("…HR gets one app note per request: 'Leave needs HR decision' — who, which leave, '2 reminders sent and the medical certificate is still missing', where to decide; the manager and the employee do not",
       "9001" in hr_qa and all(bells(e, R.FLAG_KIND) == h0[e] + 2 for e in hr_qa) and all(bells(e, R.FLAG_KIND) == h0[e] for e in QA if e not in hr_qa)
       and hb.get("title") == "Leave needs HR decision" and "QA-STAFF (TEST)'s sick leave 07/07/2031 → 07/07/2031: 2 reminders sent and the medical certificate is still missing" in str(hb.get("message"))
       and "Needs HR decision" in str(hb.get("message")), (hr_qa, hb.get("message")))
    r3 = await R.send_reminders(D[3], test_only=True)
    ok("'still reminded after that' (HR's choice): the 3rd day the employee is reminded again; HR is not told a second time",
       {x["leave_id"] for x in r3["leaves"]} == {LA, LB} and "flagged" not in r3 and db.leave_requests.find_one({"leave_id": LA})["doc_reminder"]["count"] == 3
       and all(bells(e, R.FLAG_KIND) == h0[e] + 2 for e in hr_qa) and "HR has been informed" not in str(last_bell("9013", R.KIND, LA).get("message")), r3)
    rep = get(REPORT, Ad, params={"docs": "flagged"}).json()
    rows = {x["leave_id"]: x for x in rep["rows"]}
    ok("Leave Documents report: 'Needs HR decision' lists exactly these requests (flag, limit, 'still reminded'), counted in the totals; the page gets the reminder settings",
       set(rows) == {LA, LB} and all(x["hr_flag"]["needs_hr"] and not x["hr_flag"]["stopped"] and x["hr_flag"]["limit"] == 2 and x["hr_flag"]["flagged_at"] for x in rows.values())
       and rep["summary"]["needs_hr"] == 2 and rep["reminder_settings"]["limit"] == 2 and rep["reminder_settings"]["can_edit"] is True and rows[LA]["reminders"]["count"] == 3, (list(rows), rep["summary"]))
    put(CFG, Ad, {**base, "limit": 2, "after_limit": "stop"})
    r4 = await R.send_reminders(D[4], test_only=True)
    rep = row_of(Ad, LA)
    ok("'not reminded any more' (HR's other choice): from then on the employee gets no reminder; the report says the reminders stopped",
       r4["reminded"] == 0 and db.leave_requests.find_one({"leave_id": LA})["doc_reminder"]["count"] == 3 and rep["hr_flag"]["needs_hr"] is True and rep["hr_flag"]["stopped"] is True, (r4, rep["hr_flag"]))
    seed_leave(LC, "2031-07-14", "sick", doc_reminder={"count": 4, "day": D[0], "at": datetime.now(timezone.utc).isoformat()})
    r5 = await R.send_reminders(D[5], test_only=True)
    lc = db.leave_requests.find_one({"leave_id": LC})["doc_reminder"]
    ok("HR lowers the limit below what a request already had (4 sent, limit 2, 'stop'): it is flagged at the next run and not reminded",
       r5["reminded"] == 0 and r5.get("flagged") == [LC] and bool(lc.get("flagged_at")) and lc["count"] == 4 and lc.get("flagged_after") == 4
       and "4 reminders sent" in str(last_bell("9001", R.FLAG_KIND, LC).get("message")), (r5, lc))
    r = up(St, "certificate.png", PNG, "image/png", leave_id=LA)
    rep = get(REPORT, Ad, params={"docs": "flagged"}).json()
    ok("the document arrives: the request leaves 'Needs HR decision' on its own", r.status_code == 200 and {x["leave_id"] for x in rep["rows"]} == {LB, LC} and row_of(Ad, LA)["hr_flag"]["needs_hr"] is False,
       (r.status_code, [x["leave_id"] for x in rep["rows"]]))
    wb = requests.get(API + REPORT + "/export.xlsx", headers=Ad, params={"docs": "flagged"}, timeout=180)
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(wb.content)).active
    head = [c.value for c in ws[1]]
    body = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    ok("the Excel list has the new columns 'Ticket dates', 'Ticket check' and 'Needs HR decision' (Yes on the flagged ones)",
       wb.status_code == 200 and head[-3:] == ["Ticket dates", "Ticket check", "Needs HR decision"] and len(body) == 2 and all(row[-1] == "Yes" for row in body), (wb.status_code, head[-4:]))
    ok("the QA runs touched no real person's request and told no real HR person",
       db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "doc_reminder": {"$exists": True}}) == real0
       and not db.notifications.count_documents({"notification_type": {"$in": [R.FLAG_KIND, R.KIND, R.LIST_KIND]}, "created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}}))
    return base


# ───────────────────────── 4 · the approving manager's daily list ─────────────────────────
async def list_part(Ad, base):
    from routes import leave_doc_reminder as R
    db[R.LISTS].update_many({"manager_id": {"$in": QA}, "key": {"$not": {"$regex": "#old"}}}, [{"$set": {"key": {"$concat": ["$key", "#old-", STAMP]}}}])   # earlier runs of this suite (same days)
    put(CFG, Ad, base)
    n0 = bells("9011", R.LIST_KIND)
    r0 = await R.send_manager_lists(D[0], test_only=True)
    ok("a request sent today is not on today's list (the employee has had no time yet): nobody gets a list", r0["managers"] == 0 and bells("9011", R.LIST_KIND) == n0, r0)
    r1 = await R.send_manager_lists(D[6], test_only=True)
    note = last_bell("9011", R.LIST_KIND)
    msg = str(note.get("message"))
    ok("next day the approving manager gets ONE short list of the team's waiting requests without their document — not the one whose document arrived",
       r1["managers"] == 1 and r1["lists"][0]["manager_id"] == "9011" and set(r1["lists"][0]["leaves"]) == {LB, LC} and bells("9011", R.LIST_KIND) == n0 + 1, r1)
    ok("…the words: how many, each person with the leave, what is missing and how many reminders went out ('now with HR for a decision'), and where it is uploaded",
       note.get("title") == "Leave documents missing" and "2 leave requests from your team cannot be approved yet because the document is missing" in msg
       and "1) QA-STAFF (TEST) — sick leave 14/07/2031 → 14/07/2031, medical certificate missing (4 reminders sent, now with HR for a decision)" in msg
       and "2) QA-STAFF (TEST) — annual leave 08/10/2031 → 08/10/2031, ticket or travel document missing (3 reminders sent, now with HR for a decision)" in msg and "My Leaves" in msg, msg)
    ok("…a manager with no mobile and no e-mail on the profile gets the app note only", r1["lists"][0]["channels"] == ["app"], r1["lists"][0]["channels"])
    r2 = await R.send_manager_lists(D[6], test_only=True)
    ok("once per manager per day: a second run the same day sends nothing", r2["managers"] == 0 and bells("9011", R.LIST_KIND) == n0 + 1, r2)
    contact("9011", work_email=mail("9011"), official_mobile=MOB)
    r3 = await R.send_manager_lists(D[7], test_only=True)
    put(CFG, Ad, {**base, "manager_email": False})
    r4 = await R.send_manager_lists(D[8], test_only=True)
    put(CFG, Ad, {**base, "manager_whatsapp": False, "manager_email": False})
    r5 = await R.send_manager_lists(D[9], test_only=True)
    ok("with a mobile and an e-mail on the manager's profile the list goes as app note + WhatsApp + e-mail; HR can switch the e-mail and the WhatsApp off separately",
       r3["lists"][0]["channels"] == ["app", "whatsapp", "email"] and r4["lists"][0]["channels"] == ["app", "whatsapp"] and r5["lists"][0]["channels"] == ["app"], (r3["lists"], r4["lists"], r5["lists"]))
    put(CFG, Ad, {**base, "manager_list": False})
    r6 = await R.send_manager_lists(D[10], test_only=True)
    ok("the daily list switched off by HR: nobody gets one", r6 == {"day": D[10], "managers": 0, "lists": [], "skipped": "switched off"} and bells("9011", R.LIST_KIND) == n0 + 4, r6)
    contact("9011")
    src = open("/app/backend/routes/leave_doc_reminder.py").read()
    ok("the 11:00 run sends the reminders and then the managers' lists; nothing went to a real manager",
       'res["manager_lists"] = await send_manager_lists(day)' in src and not db[R.LISTS].count_documents({"manager_id": {"$nin": QA}, "at": {"$gte": START.isoformat()}})
       and not db.notifications.count_documents({"notification_type": R.LIST_KIND, "created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}}))
    put(CFG, Ad, {**base, "limit": 2})


# ───────────────────────── 5 · travel dates on the ticket ─────────────────────────
async def ticket_part(Ad, Mg, St):
    from routes import leave_ticket_check as TC
    lv = {"leave_type": "annual", "start_date": "2031-08-05", "end_date": "2031-08-20"}
    f = lambda dep, ret, kind=None, state="read": {"file_id": "x", "kind": kind, "travel": {"state": state, "departure": dep, "return": ret}}   # noqa: E731
    c = [TC.check(lv, [f("2031-08-05", "2031-08-20")]), TC.check(lv, [f("2031-08-04", "2031-08-21")]), TC.check(lv, [f("2031-08-02", "2031-08-20")]), TC.check(lv, [f("2031-08-05", "2031-08-25")]),
         TC.check(lv, [f("2031-08-22", None)]), TC.check(lv, [f("2031-08-05", None), f("2031-08-27", None, kind="return_ticket")]), TC.check(lv, []),
         TC.check({**lv, "leave_type": "sick"}, [{"file_id": "s", "kind": None}]), TC.check(lv, [{"file_id": "n", "kind": None}]), TC.check(lv, [f(None, None, state="unread")])]
    ok("the rule: travel inside the leave (one day either side allowed) is fine; a departure earlier than that or after the leave, or a return later than that, is a difference — with the reason in words",
       [x["state"] for x in c[:6]] == ["ok", "ok", "mismatch", "mismatch", "mismatch", "mismatch"] and c[0]["text"] == "Ticket: departs 05/08/2031, returns 20/08/2031"
       and c[2]["reasons"] == ["departure 02/08/2031 is 3 days before the leave starts"] and c[3]["reasons"] == ["return 25/08/2031 is 5 days after the leave ends"]
       and c[4]["reasons"] == ["departure 22/08/2031 is after the leave ends"] and c[5]["reasons"] == ["return 27/08/2031 is 7 days after the leave ends"] and TC.GRACE_DAYS == 1, [x["reasons"] for x in c[:6]])
    ok("…no ticket = nothing to check; a medical certificate is never read; a ticket not read yet says 'Reading…'; one that cannot be read says 'check it by eye'",
       [x["state"] for x in c[6:]] == ["none", "none", "reading", "unread"] and "by eye" in c[9]["text"], [x["state"] for x in c[6:]])

    pic = ticket_png()
    t0 = time.time()
    L1 = send(St, "annual", "2031-11-04", "2031-11-06", [("ticket.png", pic, "image/png")])
    took = time.time() - t0
    L2 = send(St, "annual", "2031-11-18", "2031-11-19", [("ticket.png", pic, "image/png")])
    L3 = send(St, "annual", "2031-11-25", "2031-11-25", [("ticket.pdf", PDF, "application/pdf")])
    L4 = send(St, "sick", "2031-07-21", "2031-07-21", [("certificate.png", pic, "image/png")])
    f1, f2, f3, f4 = file_of(L1)["file_id"], file_of(L2)["file_id"], file_of(L3)["file_id"], file_of(L4)["file_id"]
    t1, t2, t3 = wait_read(f1), wait_read(f2), wait_read(f3)
    ok("a ticket uploaded with an annual leave is read on its own (the upload does not wait for it): outbound 04/11/2031, back 06/11/2031 — the issue date is not taken for a travel date",
       took < 60 and t1.get("state") == "read" and t1.get("departure") == "2031-11-04" and t1.get("return") == "2031-11-06" and t1.get("by") == "ai" and "2031-07-01" not in (t1.get("dates") or []), (took, t1))
    a, b = row_of(Ad, L1), row_of(Ad, L2)
    ok("report: the leave 04/11 → 06/11 with that ticket shows the dates and is fine", a["ticket_check"]["state"] == "ok" and a["ticket_check"]["text"] == "Ticket: departs 04/11/2031, returns 06/11/2031"
       and a["attachments"][0]["travel"]["state"] == "read" and a["attachments"][0]["travel"]["departure"] == "2031-11-04", a["ticket_check"])
    ok("…the same ticket on a leave 18/11 → 19/11 is flagged: 'departure 04/11/2031 is 14 days before the leave starts' and 'return 06/11/2031 is before the leave starts'",
       t2.get("state") == "read" and b["ticket_check"]["state"] == "mismatch"
       and b["ticket_check"]["reasons"] == ["departure 04/11/2031 is 14 days before the leave starts", "return 06/11/2031 is before the leave starts"], (t2, b["ticket_check"]))
    rep = get(REPORT, Ad, params={"docs": "mismatch"}).json()
    ok("…'Ticket dates differ' lists it (not the one that fits) and the totals count it", [x["leave_id"] for x in rep["rows"]] == [L2] and rep["summary"]["ticket_mismatch"] == 1 and rep["grace_days"] == 1,
       [x["leave_id"] for x in rep["rows"]])
    c3, c4 = row_of(Ad, L3), row_of(Ad, L4)
    ok("a file that is not a readable ticket: 'could not be read — please check it by eye' (nothing is blocked); a medical certificate is not read at all",
       t3.get("state") == "unread" and "Nothing readable" in str(t3.get("note")) and c3["ticket_check"]["state"] == "unread" and c4["ticket_check"]["state"] == "none"
       and c4["attachments"][0]["travel"] is None and "travel" not in (db.leave_files.find_one({"file_id": f4}) or {}), (t3, c3["ticket_check"], c4["ticket_check"]))

    url = lambda fid: f"/leave/files/{fid}/travel-dates"   # noqa: E731
    r = [put(url(f2), St, {"departure": "2031-11-18"}).status_code, put(url(f2), Mg, {"departure": "2031-11-18"}).status_code, put(url(f2), Ad, {"departure": "18/11/2031"}).status_code,
         put(url(f2), Ad, {"departure": "2031-11-19", "return_date": "2031-11-18"}).status_code, put(url("LF-NOPE"), Ad, {"departure": "2031-11-18"}).status_code,
         put(url(f4), Ad, {"departure": "2031-12-02"}).status_code, requests.put(API + url(f2), json={"departure": "2031-11-18"}, timeout=60).status_code]
    ok("only HR corrects a reading (employee 403, manager 403, signed out 401); the dates must be real and in order (400); unknown file 404; a medical certificate has no travel dates (400)",
       r == [403, 403, 400, 400, 404, 400, 401], r)
    r = put(url(f2), Ad, {"departure": "2031-11-18", "return_date": "2031-11-19"})
    j, kept = r.json(), (db.leave_files.find_one({"file_id": f2}) or {}).get("travel") or {}
    ok("HR types the dates printed on the ticket: the warning goes, the row says who corrected it, and what was read before is kept",
       r.status_code == 200 and j["ticket_check"]["state"] == "ok" and j["travel"]["by"] == "hr" and j["travel"]["corrected_by_name"] == "QA-ADMIN (TEST)"
       and kept.get("ai") == {"state": "read", "departure": "2031-11-04", "return": "2031-11-06"} and row_of(Ad, L2)["ticket_check"]["state"] == "ok", (r.status_code, j))
    r = put(url(f3), Ad, {"departure": "2031-11-20", "return_date": ""})
    ok("…also on the ticket that could not be read: with the typed date 20/11 for a leave on 25/11 it is flagged",
       r.status_code == 200 and r.json()["ticket_check"]["state"] == "mismatch" and r.json()["ticket_check"]["reasons"] == ["departure 20/11/2031 is 5 days before the leave starts"], r.json())
    r = post(url(f2) + "/read", Ad)
    r2 = [post(url(f2) + "/read", St).status_code, post(url(f2) + "/read", Mg).status_code]
    ok("'Read again' (HR only) reads the ticket afresh: back to the dates on the ticket, flagged again",
       r.status_code == 200 and r.json()["travel"]["by"] == "ai" and r.json()["travel"]["departure"] == "2031-11-04" and r.json()["ticket_check"]["state"] == "mismatch" and r2 == [403, 403], (r.status_code, r.json(), r2))
    rt = t4.post(f"/leave/{L1}/return-ticket", Ad, {"remind": False})
    back = requests.post(f"{API}/leave/files?leave_id={L1}&kind=return_ticket", headers=St, files={"file": ("return.png", ticket_png("12 NOV 2031", None), "image/png")}, timeout=180)
    t5 = wait_read(back.json().get("file_id", "")) if back.status_code == 200 else {}
    c1 = row_of(Ad, L1)
    ok("the return ticket HR asked for is read too: a return on 12/11 for a leave ending 06/11 is flagged ('return 12/11/2031 is 6 days after the leave ends')",
       rt.status_code == 200 and back.status_code == 200 and t5.get("state") == "read" and c1["ticket_check"]["state"] == "mismatch"
       and c1["ticket_check"]["reasons"] == ["return 12/11/2031 is 6 days after the leave ends"], (rt.status_code, back.status_code, t5, c1["ticket_check"]))
    old, fid_old = seed_old_ticket(f1)
    before = (db.leave_files.find_one({"file_id": fid_old}) or {}).get("travel")
    get(REPORT, Ad, params={"q": old})
    t6 = wait_read(fid_old)
    ok("a ticket uploaded before this check existed is read when HR opens the report", before is None and t6.get("state") == "read" and t6.get("departure") == "2031-11-04", (before, t6))
    mine = t4.mine(St, L2) or {}
    ok("the employee is not told and nothing is blocked: the request is still waiting for the manager as usual, with no travel data in the employee's own view",
       mine.get("status") == "pending" and "ticket_check" not in mine and '"travel":' not in json.dumps(mine, default=str), list(mine)[:12])
    return L1, L2, f2


def seed_old_ticket(f1):
    """A ticket as stored before pt.636: on an annual leave, without any travel block (a second row for the same stored picture)."""
    lid, fid = "LV-QA636-OLD", "LF-QA636OLD" + STAMP[-6:]
    db.leave_requests.replace_one({"leave_id": lid}, {**t4.leave_doc(lid, "2031-11-05", "annual"), "reason": "QA636 — ticket uploaded before the date check", "qa": "t636"}, upsert=True)
    src = db.leave_files.find_one({"file_id": f1}, {"_id": 0, "travel": 0})
    db.leave_files.insert_one({**src, "file_id": fid, "leave_id": lid, "qa": "t636"})
    return lid, fid


# ───────────────────────── 6 · swap summary ─────────────────────────
def swap_fixtures():
    for n, branch, a, b, day, st in SWAPS:
        db.duty_roster_swaps.replace_one({"swap_id": f"DRS-QA636-{n}"}, {
            "swap_id": f"DRS-QA636-{n}", "branch": branch, "requester": a, "requester_name": WHO[a], "colleague": b, "colleague_name": WHO[b], "my_date": day, "their_date": day,
            "roster_ids": ["DR-QA636"], "before": {"my_date": {a: "OFF", b: "OFF"}, "their_date": {a: "OFF", b: "OFF"}}, "after": {"my_date": {a: "OFF", b: "OFF"}, "their_date": {a: "OFF", b: "OFF"}},
            "reason": "QA636 summary fixture", "status": st, "requested_at": "2025-02-01T08:00:00+00:00", "trail": [{"step": "requested", "by": a, "name": WHO[a], "at": "2025-02-01T08:00:00+00:00"}], "qa": "t636"}, upsert=True)


async def swap_part(Ad, Mg, Dr, St):
    from routes import duty_roster as R
    swap_fixtures()
    S = "/duty-roster/swap-summary"
    a = get(S, Ad, params={"employee_id": "9001", "month": "2031-03"}).json()
    p = {x["employee_id"]: x for x in a["people"]}
    ok("swap summary of a month, all stores (HR / owner): requests, approved swaps, and each person's count — an approved swap counts for both people, the frequent ones (3 or more) first",
       a["all_stores"] is True and a["totals"] == {"requests": 8, "approved": 5, "people": 4, "frequent": 2} and [x["employee_id"] for x in a["people"]] == ["9013", "9011", "9012", "9001"]
       and a["frequent_from"] == 3 and [p[e]["swaps"] for e in ("9013", "9011", "9012", "9001")] == [4, 3, 2, 1] and [p[e]["frequent"] for e in ("9013", "9011", "9012", "9001")] == [True, True, False, False],
       (a["totals"], [(x["employee_id"], x["swaps"]) for x in a["people"]]))
    ok("…per person also what was asked, not approved, withdrawn, still waiting and the day of the last swap",
       {k: p["9013"][k] for k in ("asked", "not_approved", "withdrawn", "waiting", "last_day")} == {"asked": 5, "not_approved": 1, "withdrawn": 1, "waiting": 0, "last_day": "2031-03-24"}
       and {k: p["9012"][k] for k in ("asked", "waiting")} == {"asked": 3, "waiting": 1} and p["9011"]["asked"] == 0 and p["9001"]["branch"] == "QA636 STORE", (p["9013"], p["9012"]))
    b = get(S, Mg, params={"employee_id": "9011", "month": "2031-03"}).json()
    q = {x["employee_id"]: x for x in b["people"]}
    r = [get(S, Mg, params={"employee_id": "9011", "month": "2031-03", "branch": "QA636 STORE"}).status_code, get(S, St, params={"employee_id": "9013"}).status_code,
         get(S, Mg, params={"employee_id": "9001"}).status_code, requests.get(API + S, params={"employee_id": "9011"}, timeout=60).status_code,
         get(S, Ad, params={"employee_id": "9001", "month": "2031-3"}).status_code, get(S, Ad, params={"employee_id": "9001", "month": "March"}).status_code]
    ok("a store manager sees his own store only: the other store's swap is not counted and cannot be asked for ('Not your store' 403)",
       b["all_stores"] is False and b["stores"] == ["HAMDAN"] and b["totals"] == {"requests": 7, "approved": 4, "people": 3, "frequent": 2} and "9001" not in q and q["9012"]["swaps"] == 1 and r[0] == 403, (b["totals"], r))
    ok("…an employee has no summary (403); nobody reads it as somebody else (403); signed out 401; the month must be YYYY-MM (400)", r[1:] == [403, 403, 401, 400, 400], r)
    c = get(S, Ad, params={"employee_id": "9001", "month": "2031-03", "branch": "QA636 STORE"}).json()
    d = get(S, Ad, params={"employee_id": "9001", "month": "2031-04"}).json()
    e = get(S, Dr, params={"employee_id": "9012", "month": "2031-03"})
    ok("filtered to one store / another month the counts follow (April: one swap, nobody frequent); the Store Director of the store sees it too",
       c["totals"] == {"requests": 1, "approved": 1, "people": 2, "frequent": 0} and d["totals"] == {"requests": 1, "approved": 1, "people": 2, "frequent": 0} and e.status_code == 200
       and "HAMDAN" in e.json()["stores"], (c["totals"], d["totals"], e.status_code))
    real = await R.swap_summary(employee_id="007", month="2031-03", branch=None)
    ok("QA test swaps never count in a real person's summary (the owner, all stores)", real["all_stores"] is True and real["totals"]["requests"] == 0 and real["people"] == [], real["totals"])


# ───────────────────────── 7 · screens ─────────────────────────
async def app_code_screens(b, errs):
    from routes import signin_security as S
    u13 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "password": 0})
    db[S.COL].update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
    ch = await S.new_challenge(u13, "127.0.0.1", "app")
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    sent = []

    async def on_login(route):
        sent.append(route.request.post_data_json or {})
        if len(sent) == 1:   # 9013 is a QA account (never asked for a code) — answer the first sign-in the way the server answers a portal person
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(ch))
        else:
            await route.continue_()
    await ctx.route("**/api/login", on_login)
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("mode-otp"), timeout=120000)
    await pg.click(T("mode-otp"))
    await pg.wait_for_selector(T("otp-hint"), timeout=30000)
    hint, tab, btn = await t4.txt(pg, "otp-hint"), await t4.txt(pg, "mode-otp"), await t4.txt(pg, "otp-send-btn")
    ok("app · sign-in screen: the OTP tab is 'OTP Code' and says the code comes by e-mail (WhatsApp only with no e-mail on file) — no 'WhatsApp OTP' any more",
       "e-mail a 6-digit code" in hint and "WhatsApp instead" in hint and tab.strip() == "OTP Code" and btn.strip() == "Send Code", (hint, tab, btn))
    await pg.click(T("mode-password"))
    await pg.click(T("forgot-password-link"))
    await pg.wait_for_selector(T("forgot-step"), timeout=30000)
    step = await t4.txt(pg, "forgot-step")
    await pg.click(T("forgot-cancel"))
    ok("app · Forgot password says the same", "e-mail a 6-digit code" in step and "WhatsApp if you have no e-mail" in step, step)
    await pg.wait_for_selector("input", timeout=30000)
    await pg.locator("input").nth(0).fill("9013")
    await pg.locator("input").nth(1).fill(PW)
    await pg.keyboard.press("Enter")
    await pg.wait_for_selector(T("code-step"), timeout=60000)
    said, label, val = await t4.txt(pg, "code-step-sent"), await t4.txt(pg, "code-step-trust-label"), await pg.input_value(T("code-step-input"))
    await pg.screenshot(path=SS + "app_code_step.jpg", quality=40, type="jpeg")
    ok("app · the code step says the code went to the e-mail address only, and offers 'Don't ask for a code on this device for 1 day' (not ticked)",
       "sent a 6-digit code to e-mail " in said and "WhatsApp" not in said and label == "Don’t ask for a code on this device for 1 day"
       and await t4.n_of(pg, T("code-step-trust-off")) == 1 and not await t4.n_of(pg, T("code-step-trust-on")) and val == ch["dev_otp"], (said, label, val))
    await pg.click(T("code-step-trust"))
    ticked = await t4.n_of(pg, T("code-step-trust-on")) == 1 and not await t4.n_of(pg, T("code-step-trust-off"))
    async with pg.expect_response(lambda r: "/api/signin-code/verify" in r.url, timeout=60000) as resp:
        await pg.click(T("code-step-verify"))
    body = (await resp.value).request.post_data_json
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    kept = json.loads(await pg.evaluate("() => localStorage.getItem('code_trust_9013')") or "{}")
    rec = db.trusted_devices.find_one({"employee_id": "9013", "device_id": "app:" + str(body.get("device_id"))}) or {}
    ok("app · ticked + Verify: signed in, and this browser keeps its 1-day pass (the server knows the device as an 'app' trust)",
       ticked is True and body.get("trust_device") is True and len(body.get("device_id") or "") > 10 and len(kept.get("s", "")) >= 30 and rec.get("kind") == "app" and rec.get("active") is True
       and await S.app_device_trusted("9013", body["device_id"], kept["s"]) is True, (ticked, {k: body.get(k) for k in ("trust_device", "device_id")}, list(kept), rec.get("kind")))
    await pg.goto(BASE + "/trusted-devices", wait_until="domcontentloaded")
    await pg.wait_for_function("() => document.body.innerText.includes('NO SIGN-IN CODE')", timeout=60000)
    txt = await pg.inner_text("body")
    await pg.screenshot(path=SS + "app_trusted.jpg", quality=40, type="jpeg")
    ok("app · Trusted devices lists it: 'APP · NO SIGN-IN CODE · … until <tomorrow>'", "APP · NO SIGN-IN CODE" in txt and "until " in txt, txt[:300])
    await pg.goto(BASE + "/profile", wait_until="domcontentloaded")
    await pg.get_by_text("Sign Out", exact=True).first.click(timeout=60000)
    await pg.wait_for_selector(T("mode-otp"), timeout=120000)
    after = await pg.evaluate("() => [localStorage.getItem('code_trust_9013'), localStorage.getItem('trusted_device_id')]")
    await pg.locator("input").nth(0).fill("9013")
    await pg.locator("input").nth(1).fill(PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    ok("app · signing out keeps the pass; the next password sign-in sends this device and its secret, so the server can skip the code",
       json.loads(after[0] or "{}").get("s") == kept.get("s") and after[1] == body.get("device_id") and len(sent) == 2 and sent[1].get("device_id") == body.get("device_id")
       and sent[1].get("trust_secret") == kept.get("s") and sent[1].get("supports_code") is True, (after, {k: (v if k != "password" else "…") for k, v in (sent[1] if len(sent) > 1 else {}).items()}))
    await ctx.close()


async def app_swap_screen(b, errs):
    ctx, pg = await u.app(b, "9011", errs)

    async def march(route):
        url = route.request.url
        await route.continue_(url=url.replace("month=" + url.split("month=")[1][:7], "month=2031-03"))
    await ctx.route("**/api/duty-roster/swap-summary**", march)
    await pg.goto(BASE + "/duty-roster", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("swap-summary"), timeout=120000)
    head = await t4.txt(pg, "swap-summary")
    await pg.click(T("swap-summary-toggle"))
    await pg.wait_for_selector(T("swap-summary-row-9013"), timeout=60000)
    await pg.locator(T("swap-summary-row-9013")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app_swap_summary.jpg", quality=40, type="jpeg")
    r13, tot = await t4.txt(pg, "swap-summary-row-9013"), await t4.txt(pg, "swap-summary-totals")
    ok("app · Duty Roster (store manager): 'Swap summary' card with the month's approved swaps and how many are frequent; opened it lists each person, the frequent ones marked",
       "Swap summary" in head and "2 frequent" in head and await t4.txt(pg, "swap-summary-count") == "4" and "QA-STAFF (TEST)" in r13 and "asked 5" in r13 and "1 not approved" in r13
       and await t4.txt(pg, "swap-summary-swaps-9013") == "4" and await t4.n_of(pg, T("swap-summary-frequent-9013")) == 1 and await t4.n_of(pg, T("swap-summary-frequent-9011")) == 1
       and not await t4.n_of(pg, T("swap-summary-frequent-9012")) and "4 approved swaps of 7 asked" in tot and "3 or more" in tot and await t4.n_of(pg, T("swap-summary-prev")) == 1, (head, r13, tot))
    await ctx.close()
    ctx, pg = await u.app(b, "9013", errs)
    await pg.goto(BASE + "/duty-roster", wait_until="domcontentloaded")
    await pg.wait_for_timeout(7000)
    ok("app · an employee has no swap summary", not await t4.n_of(pg, T("swap-summary")))
    await ctx.close()


async def portal_screens(b, errs, Ad, L2, f2):
    from routes import leave_doc_reminder as R
    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_selector(T("nav-leave-documents"), state="attached", timeout=120000)
    await u.go(pg, "leave-documents", T("ld-table"))
    now_txt = await t4.txt(pg, "ld-cfg-now")
    ok("portal · Leave Documents: 'Reminder settings' line says the time, the limit and what happens after it, and the manager's list",
       "every day at 11:00" in now_txt and "HR is told after 2 reminders" in now_txt and "still reminded after that" in now_txt and "daily list on" in now_txt, now_txt)
    chips = [await t4.txt(pg, "ld-sum-flagged"), await t4.txt(pg, "ld-sum-mismatch")]
    flag, tc = await t4.txt(pg, f"ld-flag-{LB}"), await t4.txt(pg, f"ld-tc-{L2}")
    await pg.locator(T(f"ld-row-{L2}")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_report.jpg", quality=40, type="jpeg")
    ok("…the totals count 'need HR decision' and 'ticket dates differ'; a flagged request carries 'Needs HR decision · still reminded daily'",
       chips[0].startswith("2 ") and "need HR decision" in chips[0] and "ticket dates differ" in chips[1] and int(chips[1].split()[0]) >= 2 and "Needs HR decision" in flag and "still reminded daily" in flag, (chips, flag))
    ok("…the leave whose ticket does not fit shows the red warning with the reasons, the ticket's dates and the leave's dates",
       await pg.get_attribute(T(f"ld-tc-{L2}"), "data-state") == "mismatch" and "Ticket dates differ" in tc and "departure 04/11/2031 is 14 days before the leave starts" in tc
       and "departs 04/11/2031" in tc and "leave 18/11/2031 → 19/11/2031" in tc and "departs 04/11/2031 · returns 06/11/2031" in await t4.txt(pg, f"ld-travel-{f2}"), tc)
    await pg.click(T(f"ld-fix-{f2}"))
    await pg.wait_for_selector(T(f"ld-fix-box-{f2}"), timeout=30000)
    pre = [await pg.input_value(T(f"ld-dep-{f2}")), await pg.input_value(T(f"ld-ret-{f2}"))]
    await pg.fill(T(f"ld-dep-{f2}"), "2031-11-18")
    await pg.fill(T(f"ld-ret-{f2}"), "2031-11-19")
    await pg.click(T(f"ld-fix-save-{f2}"))
    await pg.wait_for_function(f"() => (document.querySelector(\"[data-testid='ld-tc-{L2}']\") || {{dataset: {{}}}}).dataset.state === 'ok'", timeout=60000)
    ok("…'Dates' on the ticket opens the two date boxes with what was read; HR types the right dates and saves: the warning turns into 'within the leave', the file says 'corrected by'",
       pre == ["2031-11-04", "2031-11-06"] and "within the leave" in await t4.txt(pg, f"ld-tc-{L2}") and "corrected by QA-ADMIN (TEST)" in await t4.txt(pg, f"ld-travel-{f2}")
       and "Ticket dates saved." in await t4.txt(pg, "ld-msg") and not await t4.n_of(pg, T(f"ld-fix-box-{f2}")), (pre, await t4.txt(pg, f"ld-tc-{L2}")))
    await pg.select_option(T("ld-docs"), "flagged")
    await pg.wait_for_selector(T(f"ld-row-{L2}"), state="detached", timeout=60000)
    rows = await pg.evaluate("() => [...document.querySelectorAll(\"[data-testid^='ld-row-']\")].map(r => r.dataset.testid)")
    ok("…the filter 'Needs HR decision' lists the two flagged requests only", sorted(rows) == sorted([f"ld-row-{LB}", f"ld-row-{LC}"]), rows)
    await pg.click(T("ld-cfg-toggle"))
    await pg.fill(T("ld-cfg-limit"), "4")
    await pg.select_option(T("ld-cfg-after"), "stop")
    await pg.uncheck(T("ld-cfg-mail"))
    await pg.click(T("ld-cfg-save"))
    await pg.wait_for_function("() => document.querySelector(\"[data-testid='ld-msg']\").innerText.includes('Reminder settings saved')", timeout=60000)
    cfg = await R.settings()
    await pg.screenshot(path=SS + "portal_settings.jpg", quality=40, type="jpeg")
    ok("…HR opens 'Reminder settings', sets 4 reminders / 'not reminded any more' / no e-mail to the manager and saves: stored, and the line above says so",
       cfg == {"limit": 4, "after_limit": "stop", "manager_list": True, "manager_whatsapp": True, "manager_email": False} and "HR is told after 4 reminders" in await t4.txt(pg, "ld-cfg-now")
       and "not reminded any more" in await t4.txt(pg, "ld-cfg-now"), cfg)
    put(CFG, Ad, {"limit": 2, "after_limit": "keep", "manager_list": True, "manager_whatsapp": True, "manager_email": True})

    await u.go(pg, "duty-roster", T("dr-tab-swaps"))
    await pg.click(T("dr-tab-swaps"))
    await pg.wait_for_selector(T("dr-sum-month"), timeout=60000)
    await pg.fill(T("dr-sum-month"), "2031-03")
    await pg.wait_for_selector(T("dr-sum-row-9013"), timeout=60000)
    await pg.locator(T("dr-swap-summary")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_swaps.jpg", quality=40, type="jpeg")
    tot, r13 = await t4.txt(pg, "dr-sum-totals"), await t4.txt(pg, "dr-sum-row-9013")
    ids = await pg.evaluate("() => [...document.querySelectorAll(\"[data-testid^='dr-sum-row-']\")].map(r => r.dataset.testid.slice(11))")
    ok("portal · Duty Roster → Shift swaps → 'Swap summary': month and store pickers, totals, and a table with the frequent swappers on top marked 'Frequent'",
       "5 approved swap(s) of 8 asked" in tot and "2 frequent (3 or more in the month)" in tot and ids == ["9013", "9011", "9012", "9001"] and "Frequent" in r13 and "HAMDAN" in r13
       and await t4.n_of(pg, T("dr-sum-frequent-9011")) == 1 and not await t4.n_of(pg, T("dr-sum-frequent-9012")) and "All stores" in await pg.inner_text(T("dr-sum-store")), (tot, ids, r13))
    await pg.select_option(T("dr-sum-store"), "QA636 STORE") if "QA636 STORE" in await pg.inner_text(T("dr-sum-store")) else await pg.select_option(T("dr-sum-store"), "HAMDAN")
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='dr-sum-row-9001']\") || document.querySelectorAll(\"[data-testid^='dr-sum-row-']\").length <= 3", timeout=60000)
    ok("…picking one store narrows the table to that store", "4 approved swap(s) of 7 asked" in await t4.txt(pg, "dr-sum-totals") or "1 approved swap(s) of 1 asked" in await t4.txt(pg, "dr-sum-totals"),
       await t4.txt(pg, "dr-sum-totals"))

    await u.go(pg, "settings", T("signin-security-card"))
    await pg.wait_for_selector(T("ss-mail-first"), timeout=60000)
    await pg.locator(T("ss-app-days")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_signin.jpg", quality=40, type="jpeg")
    card = await t4.txt(pg, "signin-security-card")
    ok("portal · Settings → sign-in codes: 'E-mail only — WhatsApp just for people with no e-mail' is ticked and the app's 'No code on this device' is 1 day (owner can change both)",
       await pg.is_checked(T("ss-mail-first")) and await pg.input_value(T("ss-app-days")) == "1" and "E-mail only — WhatsApp just for people with no e-mail on their profile" in card
       and "the password is still asked" in card and await t4.n_of(pg, T("ss-save")) == 1, card[-400:])
    await pg.wait_for_function("() => !['lockout-fields', 'password-policy-fields', 'session-fields', 'doc-expiry-fields'].some(i => { const e = document.getElementById(i); return e && e.innerText.includes('Loading'); })",
                               timeout=60000)   # the other cards of the Settings page finish loading before the page is left (they paint after their own fetch)
    await pg.wait_for_timeout(1500)
    await u.go(pg, "trusted-devices-admin", T("tda-counts"))
    await pg.wait_for_function("() => document.querySelector(\"[data-testid='tda-counts']\").innerText.includes('App')", timeout=60000)
    await pg.select_option(T("tda-f-kind"), "app")
    await pg.wait_for_timeout(1500)
    lst = await t4.txt(pg, "tda-all")
    ok("portal · Trusted Devices counts the apps ticked 'no code' and can list them on their own", "App “no code”" in await t4.txt(pg, "tda-counts") and "App · no code" in lst and "QA-STAFF" in lst, lst[:300])
    await ctx.close()

    ctx, pg = await u.portal(b, "9011", errs)
    await pg.wait_for_timeout(3000)
    await u.go(pg, "duty-roster", T("dr-tab-swaps"))
    await pg.click(T("dr-tab-swaps"))
    await pg.wait_for_selector(T("dr-sum-month"), timeout=60000)
    await pg.fill(T("dr-sum-month"), "2031-03")
    await pg.wait_for_selector(T("dr-sum-row-9013"), timeout=60000)
    opts = await pg.inner_text(T("dr-sum-store"))
    ok("portal · the store manager's summary holds his store only ('My stores', no other store in the picker, the other store's swap not counted)",
       "My stores" in opts and "QA636 STORE" not in opts and "HAMDAN" in opts and "4 approved swap(s) of 7 asked" in await t4.txt(pg, "dr-sum-totals") and not await t4.n_of(pg, T("dr-sum-row-9001")), opts)
    await ctx.close()


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    from routes import leave_doc_reminder as R
    from routes.otp_auth import _safety_mode
    assert _safety_mode(), "this suite only runs where nothing is really sent (SAFETY_MODE)"
    errs = []
    mgr0 = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "manager_id": 1}).get("manager_id")
    contact0 = {e: {k: (db.users.find_one({"employee_id": e}) or {}).get(k) for k in CONTACT} for e in QA}
    sec0, cfg0 = db.settings.find_one({"setting_type": "signin_security"}), db.leave_settings.find_one({"_id": "reminders"})
    real = lambda: (db.leave_requests.count_documents({"employee_id": {"$nin": QA}}), db.leave_files.count_documents({"employee_id": {"$nin": QA}}),   # noqa: E731
                    db.leave_files.count_documents({"employee_id": {"$nin": QA}, "travel": {"$exists": True}}),
                    db.leave_requests.count_documents({"employee_id": {"$nin": QA}, "doc_reminder": {"$exists": True}}), db.duty_roster_swaps.count_documents({"qa": {"$nin": ["t635", "t636"]}}),
                    db.trusted_devices.count_documents({"employee_id": {"$nin": QA}, "kind": "app"}), db.login_otps.count_documents({"employee_id": {"$nin": QA}, "created_at": {"$gte": START}}),
                    json.dumps(list(db.users.find({"is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1, **{k: 1 for k in CONTACT}}).sort("employee_id", 1)), default=str))
    real0 = real()
    await t4.clean()
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})
    try:
        Ad, Mg, Dr, St = t4.login("9001"), t4.login("9011"), t4.login("9012"), t4.login("9013")
        await codes_part(Ad, Mg)
        await trust_part(St, Mg)
        base = await limit_part(Ad, Mg, St)
        await list_part(Ad, base)
        L1, L2, f2 = await ticket_part(Ad, Mg, St)
        await swap_part(Ad, Mg, Dr, St)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            for part in (lambda: app_code_screens(b, errs), lambda: app_swap_screen(b, errs), lambda: portal_screens(b, errs, Ad, L2, f2)):
                try:
                    await part()
                except Exception as e:  # noqa: BLE001
                    ok("a screen part ran to the end", False, repr(e)[:600])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc).isoformat()
        told = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA},
                                                 "notification_type": {"$in": [R.KIND, R.FLAG_KIND, R.LIST_KIND, "leave_document_added", "leave_return_ticket_asked"]}})
        await t4.clean()
        for e, c in contact0.items():
            db.users.update_one({"employee_id": e}, {"$set": c})
        db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": mgr0, "failed_login_attempts": 0}})
        if sec0:
            db.settings.replace_one({"_id": sec0["_id"]}, sec0)
        else:   # no saved sign-in settings before the run → the standard ones after it
            db.settings.update_one({"setting_type": "signin_security"}, {"$unset": {"config": ""}})
        if cfg0:
            db.leave_settings.replace_one({"_id": "reminders"}, cfg0)
        else:   # no saved settings before the run → the standard ones after it (the history of the QA changes stays)
            db.leave_settings.update_one({"_id": "reminders"}, {"$unset": {k: "" for k in R.CFG_DEFAULT}})
        db.trusted_devices.update_many({"employee_id": {"$in": QA}, "kind": "app", "active": True}, {"$set": {"active": False, "revoked_at": now, "revoked_by": "t636"}})
        db.duty_roster_swaps.update_many({"qa": "t636"}, {"$set": {"status": "qa_parked", "parked_at": now}})   # out of every swap list and history until the next run seeds them again
        db.login_otps.update_many({"employee_id": {"$in": QA}, "used": False}, {"$set": {"used": True}})
        ok("clean-up: the QA leave requests are cancelled, the QA accounts' contact details, 9013's manager, the sign-in settings and the reminder settings are as before, the QA app trust is "
           "revoked and the QA swaps parked; no real person was sent a code, reminded, listed, flagged, trusted or changed",
           not db.leave_requests.count_documents({"employee_id": {"$in": QA}, "status": {"$in": ["pending", "approved"]}})
           and {e: {k: (db.users.find_one({"employee_id": e}) or {}).get(k) for k in CONTACT} for e in QA} == contact0 and db.users.find_one({"employee_id": "9013"})["manager_id"] == mgr0
           and (await R.settings()) == ({k: cfg0.get(k, v) for k, v in R.CFG_DEFAULT.items()} if cfg0 else R.CFG_DEFAULT)
           and ((db.settings.find_one({"setting_type": "signin_security"}) or {}).get("config") or {}) == ((sec0 or {}).get("config") or {})
           and not db.trusted_devices.count_documents({"employee_id": {"$in": QA}, "kind": "app", "active": True})
           and not db.duty_roster_swaps.count_documents({"qa": "t636", "status": {"$ne": "qa_parked"}}) and told == 0 and real() == real0,
           (told, [a == b for a, b in zip(real(), real0)]))
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
