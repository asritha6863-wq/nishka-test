"""pt.642 — several people share one official mail ID (accounts@, scm@ …): every code e-mail names whose code it is —
full name + Employee ID in the subject and in the message (code after the password, OTP sign-in, Forgot password, account unlock).
Where the code goes is NOT changed. ONLY QA DATA: accounts 9011 / 9013; 9013's contact fields and 'not_me_hold' are put back;
QA codes left used. Nothing is ever sent (SAFETY_MODE) — the e-mail is caught in-process and read.
Run:  python3 /app/tests/t642_code_mail_names_owner.py   (~20 s)."""
import asyncio
import sys

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import ui617_view_as as u  # noqa: E402

db, BASE, FAILS, ok = u.db, u.BASE, u.FAILS, u.ok
API = BASE + "/api"
CONTACT = ("official_mobile", "personal_mobile", "mobile_number", "work_email", "email", "personal_email")
MAILS = []


async def caught(to, subject, body, cc=None, inline_images=None):
    MAILS.append({"to": list(to), "subject": subject, "body": body})
    return {"success": False, "suppressed": True, "reason": "safety_mode_preview"}


def last(n=1):
    return MAILS[-n:]


async def main():
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    from helpers.email_settings import _ALLOWED_DOMAINS
    from routes import account_unlock as AU
    from routes import email_service as ES
    from routes import message_log as ML
    from routes import otp_auth as O
    from routes import password_reset as PR
    from routes import signin_security as S
    assert O._safety_mode(), "this suite only runs where nothing is really sent (SAFETY_MODE)"
    shared = f"qa642.shared@{sorted(_ALLOWED_DOMAINS)[0]}"
    u11, u13 = (db.users.find_one({"employee_id": e}, {"_id": 0, "password": 0}) for e in ("9011", "9013"))
    n11, n13 = u11["name"], u13["name"]
    before13 = {k: u13.get(k) for k in CONTACT}
    real0 = (db[S.EMAIL_LOG].count_documents({"employee_id": {"$nin": ["9011", "9013"]}}), db.login_otps.count_documents({"employee_id": {"$nin": ["9011", "9013"]}}))
    ES.send_email = caught
    try:
        # 1 · the code after the password — two people, one mail ID
        both = {"work_email": shared, "email": None, "personal_email": None}
        a = await S.new_challenge({**u11, **both}, "127.0.0.1", "portal")
        b = await S.new_challenge({**u13, **both}, "127.0.0.1", "portal")
        db[S.COL].update_many({"employee_id": {"$in": ["9011", "9013"]}, "used": False}, {"$set": {"used": True}})
        ma, mb = last(2)
        ok("two people with the same official mail ID: both codes go to that one address (where the code goes is not changed)",
           ma["to"] == [shared] and mb["to"] == [shared] and len(a["sent_to"]) == 1 and a["sent_to"][0].startswith("e-mail "), (ma["to"], mb["to"], a["sent_to"]))
        ok("the subject names whose code it is — full name + Employee ID — so the two e-mails are told apart in the mailbox",
           ma["subject"] == f"[Nishka One] Sign-in code for {n11} (Employee ID 9011)" and mb["subject"] == f"[Nishka One] Sign-in code for {n13} (Employee ID 9013)", (ma["subject"], mb["subject"]))
        ok("the message says 'This code is for <full name> (Employee ID …)' above the code, and each e-mail carries its own person's code",
           f"This code is for <b>{n11} (Employee ID 9011)</b>" in ma["body"] and f"This code is for <b>{n13} (Employee ID 9013)</b>" in mb["body"]
           and a["dev_otp"] in ma["body"] and b["dev_otp"] in mb["body"] and a["dev_otp"] not in mb["subject"] and b["dev_otp"] not in mb["subject"], (ma["body"][:300], mb["body"][:300]))

        # 2 · OTP sign-in and Forgot password (the profile itself carries the shared address for the moment)
        db.users.update_one({"employee_id": "9013"}, {"$set": {"work_email": shared, "email": None, "personal_email": None}})
        db.login_otps.update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        r = await O.request_otp(O.OtpRequest(employee_id="9013"), None)
        db.login_otps.update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        m = last()[0]
        ok("OTP sign-in: 'One-time code for <full name> (Employee ID …)' — in the subject and in the message, with the code",
           r["channel"] == "email" and m["to"] == [shared] and m["subject"] == f"[Nishka One] One-time code for {n13} (Employee ID 9013)"
           and f"This code is for <b>{n13} (Employee ID 9013)</b>" in m["body"] and r["dev_otp"] in m["body"], (r, m["subject"]))
        r = await PR.request_reset(PR.ResetRequest(employee_id="9013"), None)
        db.login_otps.update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        m = last()[0]
        ok("Forgot password: the code e-mail names the person the same way",
           r["purpose"] == "reset" and m["subject"] == f"[Nishka One] One-time code for {n13} (Employee ID 9013)" and f"This code is for <b>{n13} (Employee ID 9013)</b>" in m["body"], (r, m["subject"]))

        # 3 · account unlock code
        db.users.update_one({"employee_id": "9013"}, {"$set": {"not_me_hold": True}})
        try:
            r = await AU.request_unlock_code(AU.UnlockRequest(employee_id="9013", channel="email"), None)
        finally:
            db.users.update_one({"employee_id": "9013"}, {"$unset": {"not_me_hold": ""}})
            db.login_otps.update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        m = last()[0]
        ok("account unlock: 'Account unlock code for <full name> (Employee ID …)' — in the subject and in the message, with the code",
           r["channel"] == "email" and m["to"] == [shared] and m["subject"] == f"[Nishka One] Account unlock code for {n13} (Employee ID 9013)"
           and f"This code is for <b>{n13} (Employee ID 9013)</b>" in m["body"] and r["dev_otp"] in m["body"], (r, m["subject"]))

        # 4 · the Message Log still files these e-mails under 'Sign-in code'
        ok("the Message Log keeps showing the three kinds of code e-mail as 'Sign-in code' — now with the person's name in the title",
           all(ML._type_of(x["subject"].replace("[Nishka One]", "").strip(), ML.EMAIL_TYPES, "E-mail") == "Sign-in code" for x in MAILS), [x["subject"] for x in MAILS])

        # 5 · through the running server (hot-reloaded code): the send is written to the sign-in e-mail log, never the code
        n0 = db[S.EMAIL_LOG].count_documents({"employee_id": "9013", "purpose": "otp_login"})
        r = requests.post(API + "/auth/otp/request", json={"employee_id": "9013"}, timeout=60)
        j = r.json()
        db.login_otps.update_many({"employee_id": "9013", "used": False}, {"$set": {"used": True}})
        row = db[S.EMAIL_LOG].find_one({"employee_id": "9013", "purpose": "otp_login"}, {"_id": 0}, sort=[("sent_at", -1)]) or {}
        ok("the running server sends the OTP sign-in code by e-mail as before (200, one more line in the sign-in e-mail log, the code is not in it)",
           r.status_code == 200 and j.get("channel") == "email" and db[S.EMAIL_LOG].count_documents({"employee_id": "9013", "purpose": "otp_login"}) == n0 + 1
           and j.get("dev_otp") and j["dev_otp"] not in str(row), (r.status_code, j, row))
    finally:
        db.users.update_one({"employee_id": "9013"}, {"$set": before13, "$unset": {"not_me_hold": ""}})
        db.login_otps.update_many({"employee_id": {"$in": ["9011", "9013"]}, "used": False}, {"$set": {"used": True}})
        db[S.COL].update_many({"employee_id": {"$in": ["9011", "9013"]}, "used": False}, {"$set": {"used": True}})
    after13 = db.users.find_one({"employee_id": "9013"}, {"_id": 0})
    real1 = (db[S.EMAIL_LOG].count_documents({"employee_id": {"$nin": ["9011", "9013"]}}), db.login_otps.count_documents({"employee_id": {"$nin": ["9011", "9013"]}}))
    ok("left behind: 9013's contact fields are back, no hold on the account, no open QA code; no real person got a code or a line in the log",
       {k: after13.get(k) for k in CONTACT} == before13 and "not_me_hold" not in after13 and real0 == real1
       and not db.login_otps.count_documents({"employee_id": {"$in": ["9011", "9013"]}, "used": False}), (before13, real0, real1))
    print("\nALL PASSED (0 failed)" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
