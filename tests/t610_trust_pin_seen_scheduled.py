"""pt.610 — 'trust this computer' secret in an HttpOnly cookie · pin + alert everyone · 'seen by' list of an @all message for every member
with a Remind button for its sender / the chat's leaders · channel notices written now and sent at a chosen time (only the writer sees them).
QA accounts 9001 / 9011 / 9012 / 9013 only. Nothing is hard-deleted: fixture chats (qa608-*, qa609-auto) are reused and archived again,
messages go through the app's soft delete, notices end as sent / cancelled / failed, the QA trusted computer is revoked through the app,
QA 9012 is a code-step account only for the few seconds of the trusted-computer check and is put back (updates only)."""
import sys
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t608_chat_mentions_privacy as t  # noqa: E402
import t609_chat_all_pin_portal_cookie as t9  # noqa: E402
from helpers.session_auth import hash_device_secret  # noqa: E402

BASE, PW, db, QA, GRP, CH, NAME = t.BASE, t.PW, t.db, t.QA, t.GRP, t.CH, t.NAME
ok, get, post, say, bells = t.ok, t.get, t.post, t.say, t.bells
AUTO, PORTAL, SESSION, code, read_all = t9.AUTO, t9.PORTAL, t9.COOKIE, t9.code, t9.read_all
TRUST, PC = "nishka_pc_trust_9012", "qa610-pc"
UTC = timezone.utc


def cookie_line(r, name):
    return next((c for c in r.raw.headers.getlist("Set-Cookie") if c.startswith(name + "=")), "")


def start(s=None, **kw):
    hd = {**PORTAL, **kw.pop("headers", {})}
    return (s or requests).post(f"{BASE}/portal-login/start", json={"employee_id": "9012", "password": PW, "device_id": PC, "device_name": "QA computer", **kw.pop("body", {})}, headers=hd, timeout=60, **kw)


def trusted():
    orig = db.users.find_one({"employee_id": "9012"}, {"_id": 0, "is_test_account": 1, "personal_email": 1}) or {}
    db.users.update_one({"employee_id": "9012"}, {"$set": {"is_test_account": False, "personal_email": "qa.otp610@example.com"}})
    try:
        s = requests.Session()
        d = start(s).json()
        ok("a new computer is asked for the sign-in code", d.get("otp_required") and d.get("dev_otp") and "access_token" not in d, d)
        r = s.post(f"{BASE}/portal-login/verify", json={"challenge_id": d["challenge_id"], "code": d["dev_otp"], "trust_device": True}, headers=PORTAL, timeout=60)
        v = r.json()
        line = cookie_line(r, TRUST).lower()
        ok("code + 'trust this computer' signs in; the answer carries NO trust secret and no token", r.status_code == 200 and (v.get("user") or {}).get("employee_id") == "9012"
           and set(v.get("trust") or {}) == {"device_id", "trusted_until", "trust_days"} and "trust_secret" not in r.text and "access_token" not in v, r.text[:300])
        ok("the trust secret is an HttpOnly, Secure cookie sent only to the sign-in calls", line.startswith(TRUST) and "httponly" in line and "secure" in line and "path=/api/portal-login" in line and "max-age=" in line, line[-120:])
        ok("the session cookie is still issued next to it", bool(cookie_line(r, SESSION)) and s.get(f"{BASE}/auth/me", headers=PORTAL, timeout=60).status_code == 200)
        jar = next((c for c in s.cookies if c.name == TRUST), None)
        ok("the browser keeps it for about 7 days", bool(jar) and jar.path == "/api/portal-login" and 6.9 * 86400 < (jar.expires or 0) - datetime.now(UTC).timestamp() < 7.1 * 86400, jar and (jar.path, jar.expires))
        secret = jar.value if jar else ""
        r2 = requests.post("http://localhost:8001/api/portal-login/start", json={"employee_id": "9012", "password": PW, "device_id": "other-pc"}, headers={**PORTAL, "Host": "portal.qa.example"}, cookies={TRUST: "stale"}, timeout=60)
        ok("the app itself issues / clears that cookie as SameSite=Strict", "samesite=strict" in cookie_line(r2, TRUST).lower(), cookie_line(r2, TRUST))
        s.post(f"{BASE}/auth/logout", headers=PORTAL, timeout=60)

        r = start(s)
        d = r.json()
        ok("next sign-in on this computer: password only, no code", r.status_code == 200 and d.get("trusted_computer") is True and not d.get("otp_required") and (d.get("user") or {}).get("employee_id") == "9012", r.text[:200])
        s.post(f"{BASE}/auth/logout", headers=PORTAL, timeout=60)
        ok("another browser (no cookie) is asked for the code", start().json().get("otp_required") is True)
        ok("the secret sent in the body by a script no longer works", start(body={"trust_secret": "x" + secret}).json().get("otp_required") is True)
        ok("the cookie is ignored for a call from another website", start(cookies={TRUST: secret}, headers={"Sec-Fetch-Site": "cross-site"}).json().get("otp_required") is True)
        r = start(cookies={TRUST: secret}, body={"device_id": "some-other-pc"})
        ok("the cookie does not work for a different computer and is cleared", r.json().get("otp_required") is True and "max-age=0" in cookie_line(r, TRUST).lower(), cookie_line(r, TRUST))
        ok("…while the real computer is still trusted", start(cookies={TRUST: secret}).json().get("trusted_computer") is True)

        until = (db.trusted_devices.find_one({"employee_id": "9012", "device_id": PC}) or {}).get("trusted_until")
        db.trusted_devices.update_one({"employee_id": "9012", "device_id": PC}, {"$set": {"secret_hash": hash_device_secret("kept-in-page-storage-610")}})
        r = start(body={"trust_secret": "kept-in-page-storage-610"})
        d, line = r.json(), cookie_line(r, TRUST)
        moved = line.split(";")[0].split("=", 1)[-1]
        ok("a computer trusted before the change is carried over: straight in, secret moved into the cookie", d.get("trusted_computer") is True and d.get("trust_moved") is True and "httponly" in line.lower()
           and moved not in ("", "kept-in-page-storage-610") and "trust_secret" not in r.text, (d, line[:60]))
        ok("…keeping its original end date", (db.trusted_devices.find_one({"employee_id": "9012", "device_id": PC}) or {}).get("trusted_until") == until)
        ok("…and the old secret the page could read is dead at once", start(body={"trust_secret": "kept-in-page-storage-610"}).json().get("otp_required") is True)
        ok("…the new cookie works", start(cookies={TRUST: moved}).json().get("trusted_computer") is True)

        r = post("/trusted-devices/revoke", "9001", {"employee_id": "9012", "device_id": PC})
        ok("an admin stops trusting the computer", r.status_code == 200 and r.json().get("revoked") == 1, r.text)
        r = start(cookies={TRUST: moved})
        ok("a revoked computer is asked for the code again and loses the cookie", r.json().get("otp_required") is True and "max-age=0" in cookie_line(r, TRUST).lower())
    finally:
        db.trusted_devices.update_many({"employee_id": "9012", "device_id": PC, "active": True}, {"$set": {"active": False, "revoked_at": datetime.now(UTC).isoformat(), "revoked_by": "qa610"}})
        db.portal_login_challenges.update_many({"employee_id": "9012", "used": False}, {"$set": {"used": True}})
        db.users.update_one({"employee_id": "9012"}, {"$set": {"is_test_account": orig.get("is_test_account", True), "personal_email": orig.get("personal_email")}})
        t.TOK.pop("9012", None)
    r = requests.post(f"{BASE}/portal-login/start", json={"employee_id": "9012", "password": PW}, headers=PORTAL, timeout=60)
    ok("QA 9012 is a no-code QA account again", r.status_code == 200 and not r.json().get("otp_required"), r.text[:200])


def pin_alert():
    a = say(GRP, "9013", "Vault key register must be signed every evening").json()["message"]
    read_all(GRP)
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": True}})
    r = post(f"/chat/messages/{a['message_id']}/pin", "9011", {"pinned": True})
    ok("plain pin rings nobody", r.status_code == 200 and r.json().get("told") == 0 and not bells("9012", GRP) and not bells("9013", GRP), r.text)
    r = post(f"/chat/messages/{a['message_id']}/pin", "9011", {"pinned": True, "alert": True})
    ok("pin + alert tells every other member", r.status_code == 200 and r.json().get("told") == 2, r.text)
    for e in ("9012", "9013"):
        b = bells(e, GRP)
        ok(f"pin alert: {e} gets ONE bell with the pinned text" + (" although the chat is muted" if e == "9012" else ""),
           len(b) == 1 and b[0]["notification_type"] == "chat_pin" and "pinned a message in QA mentions group" in b[0]["title"] and "Vault key register" in b[0]["message"], b)
    ok("pin alert: the person pinning gets no bell", not bells("9011", GRP))
    from helpers.push import _url_for
    ok("pin alert: the phone alert opens the chat", _url_for("chat", GRP, "chat_pin") == f"/chat/{GRP}")
    get(f"/chat/rooms/{GRP}/messages", "9013")
    ok("opening the chat clears the pin bell", not bells("9013", GRP))
    r = post(f"/chat/messages/{a['message_id']}/pin", "9013", {"pinned": True, "alert": True})
    ok("a member cannot pin or alert", r.status_code == 403 and not bells("9011", GRP), r.text)
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": False}})
    post(f"/chat/messages/{a['message_id']}/pin", "9011", {"pinned": False})
    read_all(GRP)


def seen_remind():
    m = say(GRP, "9011", "@all submit the day-end cash sheet before 9 pm", mention_all=True).json()["message"]
    ok("the sender's copy of an @all message starts at 'seen by 0 of 2'", (m.get("seen_count"), m.get("seen_total")) == (0, 2), m)
    plain = say(GRP, "9011", "ordinary message").json()["message"]
    mine = next(x for x in get(f"/chat/rooms/{GRP}/messages", "9013").json()["messages"] if x["message_id"] == m["message_id"])
    ok("a member sees the count on the @all message (their own opening counts)", (mine.get("seen_count"), mine.get("seen_total")) == (1, 2), mine)
    other = next(x for x in get(f"/chat/rooms/{GRP}/messages", "9013").json()["messages"] if x["message_id"] == plain["message_id"])
    ok("ordinary messages carry no seen count", "seen_count" not in other)
    i = get(f"/chat/messages/{m['message_id']}/info", "9013").json()
    ok("every member can open the seen-by list", [r["employee_id"] for r in i["read"]] == ["9013"] and [r["employee_id"] for r in i["not_read"]] == ["9012"] and i["mention_all"] is True, i)
    ok("the list shows name and employee ID only", all(set(r) == {"employee_id", "name", "read_at"} for r in i["read"] + i["not_read"]))
    ok("a member has no Remind button; the sender has", i["can_remind"] is False and get(f"/chat/messages/{m['message_id']}/info", "9011").json()["can_remind"] is True)
    ok("Super Admin reading the chat from outside gets no Remind button", get(f"/chat/messages/{m['message_id']}/info", "9001").json().get("can_remind") is False)
    ok("a member cannot send a reminder", post(f"/chat/messages/{m['message_id']}/remind", "9013").status_code == 403)
    ok("an outsider cannot send a reminder", post(f"/chat/messages/{m['message_id']}/remind", "9001").status_code == 403)
    ok("no reminder for a message that is not @all", post(f"/chat/messages/{plain['message_id']}/remind", "9011").status_code == 403)
    read_all(GRP)
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": True}})
    r = post(f"/chat/messages/{m['message_id']}/remind", "9011")
    ok("the sender reminds only the person who has not seen it", r.status_code == 200 and r.json().get("reminded") == 1, r.text)
    b = bells("9012", GRP)
    ok("the reminder is a bell + phone alert 'Reminder · … mentioned everyone', muted or not",
       len(b) == 1 and b[0]["notification_type"] == "chat_mention" and b[0]["title"].startswith("⏰ Reminder · ") and "mentioned everyone in QA mentions group" in b[0]["title"] and "cash sheet" in b[0]["message"], b)
    ok("those who have seen it are left alone", not bells("9013", GRP) and not bells("9011", GRP))
    r = post(f"/chat/messages/{m['message_id']}/remind", "9011")
    ok("a second reminder within the hour is refused", r.status_code == 429 and "one hour" in r.json()["detail"], r.text)   # pt.611 — one hour
    i = get(f"/chat/messages/{m['message_id']}/info", "9011").json()
    ok("the list says when the next reminder can go", bool(i.get("reminded_at")) and bool(i.get("remind_again_at")))
    db.chat_messages.update_one({"message_id": m["message_id"]}, {"$set": {"reminded_at": (datetime.now(UTC) - timedelta(minutes=61)).isoformat()}})
    r = post(f"/chat/messages/{m['message_id']}/remind", "9011")
    ok("after one hour the next reminder goes", r.status_code == 200 and r.json().get("reminded") == 1 and get(f"/chat/messages/{m['message_id']}/info", "9011").json()["remind_again_at"], r.text)
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": False}})
    get(f"/chat/rooms/{GRP}/messages", "9012")
    db.chat_messages.update_one({"message_id": m["message_id"]}, {"$set": {"reminded_at": (datetime.now(UTC) - timedelta(minutes=61)).isoformat()}})
    r = post(f"/chat/messages/{m['message_id']}/remind", "9011")
    i = get(f"/chat/messages/{m['message_id']}/info", "9012").json()
    ok("once everyone has seen it there is nobody to remind", r.status_code == 200 and r.json().get("reminded") == 0 and len(i["read"]) == 2 and not i["not_read"], (r.text, i))

    t9.auto_fixture(False)
    s = say(AUTO, "9011", "@all fire drill at 4 pm", mention_all=True).json()["message"]
    can = {e: get(f"/chat/messages/{s['message_id']}/info", e).json()["can_remind"] for e in ("9011", "9012", "9013")}
    ok("store group: the sender and the director may remind, staff may not", can == {"9011": True, "9012": True, "9013": False}, can)
    read_all(AUTO)
    r = post(f"/chat/messages/{s['message_id']}/remind", "9012")
    ok("store group: a leader who is not the sender reminds the rest (not himself, not the sender)", r.status_code == 200 and r.json().get("reminded") == 2
       and [len(bells(e, AUTO)) for e in QA] == [1, 0, 0, 1], (r.text, [len(bells(e, AUTO)) for e in QA]))
    read_all(AUTO)


def at(minutes=0, **kw):
    return (datetime.now(timezone(timedelta(hours=4))) + timedelta(minutes=minutes, **kw)).replace(microsecond=0).isoformat()


def due(sid):
    """Bring a QA notice's time forward (as if the clock had reached it), then let the app's own sender run."""
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"send_at": "2026-01-01T00:00:00+00:00"}})
    return get("/chat/rooms", "9013")


def texts(e):
    return [x["text"] for x in get(f"/chat/rooms/{CH}/messages", e).json()["messages"]]


def scheduled():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001", "9011"]}})
    T = "Stores open at 9 am on Friday — QA610"
    ok("a reader cannot schedule a notice", post(f"/chat/rooms/{CH}/scheduled", "9013", {"text": T, "send_at": at(30)}).status_code == 403)
    ok("notices are for channels only", post(f"/chat/rooms/{GRP}/scheduled", "9011", {"text": T, "send_at": at(30)}).status_code == 403)
    for name, bad in (("a time already past", at(-5)), ("a time without its zone", "2027-01-05T09:00:00"), ("a time beyond 12 months", at(days=400)), ("no time", "")):
        ok(f"refused: {name}", post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": T, "send_at": bad}).status_code == 400)
    ok("refused: an empty notice", post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": "   ", "send_at": at(30)}).status_code in (400, 422))
    r = post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": T, "send_at": "2027-01-05T09:00:00+04:00", "important": True, "mention_all": False})
    n = (r.json() or {}).get("notice") or {}
    ok("a poster schedules a notice; UAE 09:00 is kept as 05:00 UTC", r.status_code == 200 and n.get("send_at") == "2027-01-05T05:00:00+00:00" and n.get("text") == T and n.get("important") is True, r.text)
    sid = n.get("schedule_id")
    ok("the writer sees it waiting", [x["schedule_id"] for x in get(f"/chat/rooms/{CH}/scheduled", "9001").json()["scheduled"]] == [sid])
    ok("another poster and the readers see nothing waiting", get(f"/chat/rooms/{CH}/scheduled", "9011").json()["scheduled"] == [] and get(f"/chat/rooms/{CH}/scheduled", "9013").json()["scheduled"] == [])
    ok("nothing is in the channel before its time", T not in texts("9013") and T not in get("/chat/rooms", "9013").text)
    ok("another poster cannot change or cancel it", post(f"/chat/scheduled/{sid}", "9011", {"text": "x", "send_at": at(30)}).status_code == 404 and post(f"/chat/scheduled/{sid}/cancel", "9011").status_code == 404)
    T2 = "@all Stores open at 10 am on Friday — QA610"
    r = post(f"/chat/scheduled/{sid}", "9001", {"text": T2, "send_at": at(45), "important": True, "mention_all": True})
    ok("the writer edits the text and the time", r.status_code == 200 and r.json()["notice"]["text"] == T2 and r.json()["notice"]["mention_all"] is True and r.json()["notice"]["send_at"] != n["send_at"], r.text)
    ok("an edit to a past time is refused", post(f"/chat/scheduled/{sid}", "9001", {"text": T2, "send_at": at(-1)}).status_code == 400)

    read_all(CH)
    before = t.wa()
    due(sid)
    msgs = [x for x in get(f"/chat/rooms/{CH}/messages", "9013").json()["messages"] if x["text"] == T2]
    doc = db.chat_scheduled.find_one({"schedule_id": sid}) or {}
    ok("at its time the notice appears in the channel from the writer, once", len(msgs) == 1 and msgs[0]["sender_id"] == "9001" and msgs[0]["sender_name"] == NAME["9001"] and msgs[0]["important"] is True
       and msgs[0]["mention_all"] is True, msgs)
    if msgs:
        t.SENT.append((msgs[0]["message_id"], "9001"))
    ok("it is marked sent and no longer waiting", doc.get("status") == "sent" and doc.get("message_id") == (msgs[0]["message_id"] if msgs else None) and get(f"/chat/rooms/{CH}/scheduled", "9001").json()["scheduled"] == [])
    hit = {e: [b["notification_type"] for b in db.notifications.find({"recipient_employee_id": e, "reference_type": "chat", "reference_id": CH, "created_at": {"$gte": datetime.utcnow() - timedelta(minutes=2)}})] for e in ("9011", "9012")}
    ok("the readers are rung like for any @all notice", all("chat_mention" in v for v in hit.values()), hit)
    due(sid)
    get(f"/chat/rooms/{CH}/scheduled", "9001")
    ok("it is never sent twice", texts("9013").count(T2) == 1)
    ok("a sent notice cannot be edited or cancelled", post(f"/chat/scheduled/{sid}/cancel", "9001").status_code == 404 and post(f"/chat/scheduled/{sid}", "9001", {"text": "x", "send_at": at(30)}).status_code == 404)

    c = post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": "Cancelled notice — QA610", "send_at": at(30)}).json()["notice"]["schedule_id"]
    ok("the writer cancels a waiting notice", post(f"/chat/scheduled/{c}/cancel", "9001").status_code == 200 and (db.chat_scheduled.find_one({"schedule_id": c}) or {}).get("status") == "cancelled")
    due(c)
    ok("a cancelled notice is never sent (and is kept, not erased)", "Cancelled notice — QA610" not in texts("9013") and db.chat_scheduled.count_documents({"schedule_id": c}) == 1)

    f = post(f"/chat/rooms/{CH}/scheduled", "9011", {"text": "Notice from a former poster — QA610", "send_at": at(30)}).json()["notice"]["schedule_id"]
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
    read_all(CH)
    due(f)
    b = bells("9011", CH, "chat_notice_failed")
    ok("a notice whose writer is no longer a poster is not sent; the writer is told", "Notice from a former poster — QA610" not in texts("9013")
       and (db.chat_scheduled.find_one({"schedule_id": f}) or {}).get("status") == "failed" and len(b) == 1 and "not sent" in b[0]["title"], b)

    k = post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": "Notice caught mid-restart — QA610", "send_at": at(30)}).json()["notice"]["schedule_id"]
    db.chat_scheduled.update_one({"schedule_id": k}, {"$set": {"status": "sending", "claimed_at": datetime.now(UTC).isoformat(), "send_at": "2026-01-01T00:00:00+00:00"}})
    get("/chat/rooms", "9013")
    ok("a notice another server is sending right now is left alone", texts("9013").count("Notice caught mid-restart — QA610") == 0)
    db.chat_scheduled.update_one({"schedule_id": k}, {"$set": {"claimed_at": (datetime.now(UTC) - timedelta(minutes=6)).isoformat()}})
    get("/chat/rooms", "9013"), get("/chat/rooms", "9013")
    ok("a notice interrupted by a restart still goes out, once", texts("9013").count("Notice caught mid-restart — QA610") == 1 and (db.chat_scheduled.find_one({"schedule_id": k}) or {}).get("status") == "sent")
    t.SENT.append((f"notice-{k}", "9001"))
    ok("nothing went to WhatsApp", t.wa() == before, (before, t.wa()))
    read_all(CH)


if __name__ == "__main__":
    t.fixtures(False)
    db.chat_rooms.update_many({"room_id": {"$in": [GRP, CH]}}, {"$set": {"pinned": None}})
    try:
        for fn in (trusted, pin_alert, seen_remind, scheduled):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                ok(f"{fn.__name__} ran to the end", False, repr(e))
    finally:
        for mid, e in t.SENT:
            post(f"/chat/messages/{mid}/delete", e)
        db.chat_scheduled.update_many({"room_id": CH, "status": {"$in": ["waiting", "sending"]}}, {"$set": {"status": "cancelled", "cancelled_at": datetime.now(UTC).isoformat()}})
        db.chat_rooms.update_many({"room_id": {"$in": [GRP, CH]}}, {"$set": {"pinned": None}})
        t.fixtures(True)
        t9.auto_fixture(True)
        db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": QA}, "is_read": False}, {"$set": {"is_read": True}})
    print(f"\n{'ALL PASSED' if not t.FAILS else str(len(t.FAILS)) + ' FAILED'}")
    for f in t.FAILS:
        print("  -", f)
    sys.exit(1 if t.FAILS else 0)
