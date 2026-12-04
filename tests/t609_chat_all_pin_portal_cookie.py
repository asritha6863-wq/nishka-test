"""pt.609 — chat: nothing about who else can read a chat is shown, @all (group admins, channel posters, managers and above in store /
department groups), one pinned message per chat; admin portal: the session lives in an HttpOnly cookie no script can read.
QA accounts 9001 / 9011 / 9012 / 9013 only. Nothing is hard-deleted: the qa608-* fixture chats plus qa609-auto are reused and archived at
the end, messages go through the app's soft delete, QA 9012's password fields are put back exactly (updates only)."""
import re
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import jwt
import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t608_chat_mentions_privacy as t  # noqa: E402
from helpers.auth import default_password_from_dob, hash_password  # noqa: E402
from helpers.session_auth import JWT_ALG, JWT_ISSUER, JWT_SECRET  # noqa: E402

BASE, PW, db, QA, GRP, CH, NAME = t.BASE, t.PW, t.db, t.QA, t.GRP, t.CH, t.NAME
ok, get, post, say, bells, listed = t.ok, t.get, t.post, t.say, t.bells, t.listed
AUTO = "qa609-auto"
PORTAL = {"X-Portal-Session": "1"}
COOKIE = "nishka_portal_session"
PW_FIELDS = ("password", "date_of_birth", "must_change_password", "password_changed_at", "password_last_reset_at", "password_reset_reason", "password_reset_at", "password_reset_by")
DOB, STRONG = "1990-01-15", "Qa#Portal-Cookie-2026x"


def code(r):
    try:
        return r.status_code, (r.json().get("code") or r.json().get("detail"))
    except Exception:  # noqa: BLE001
        return r.status_code, r.text[:120]


def setc(r):
    """Our own Set-Cookie line (the preview's load balancer adds cookies of its own)."""
    return next((c for c in r.raw.headers.getlist("Set-Cookie") if c.startswith(COOKIE + "=")), "")


def auto_fixture(archived):
    now = datetime.now(timezone.utc).isoformat()
    db.chat_rooms.update_one({"room_id": AUTO}, {"$set": {"archived": archived, "updated_at": now, "kind": "auto", "auto_key": "qa609", "name": "QA store team", "members": [] if archived else QA, "pinned": None},
                                                "$setOnInsert": {"created_by": "system", "created_at": now, "last_message_at": now, "last_message": None}}, upsert=True)
    for e in QA:
        db.chat_reads.update_one({"room_id": AUTO, "employee_id": e}, {"$set": {"muted": False, "last_read_at": now}}, upsert=True)
    db.notifications.update_many({"reference_type": "chat", "reference_id": AUTO, "is_read": False}, {"$set": {"is_read": True}})


def read_all(room):
    db.notifications.update_many({"reference_type": "chat", "reference_id": room, "is_read": False}, {"$set": {"is_read": True}})


def nothing_shown():
    d = get(f"/chat/rooms/{GRP}", "9013")
    lst = get("/chat/rooms", "9013")
    ok("chat details carry no 'who can read this' line", d.status_code == 200 and "privacy" not in d.json(), list(d.json()))
    ok("chat list carries no chat rules", "settings" not in lst.json(), list(lst.json()))
    blob = (d.text + lst.text + get(f"/chat/rooms/{GRP}/messages", "9013").text + get(f"/chat/rooms/{CH}", "9013").text).lower()
    ok("staff answers never mention Super Admin / 007 / who can read", not any(w in blob for w in ("super admin", "can read", "can open it")) and not re.search(r"(?<![\w.:-])007(?![\w-])", blob), blob[:200])   # not the 007 inside an id / a time
    ok("staff cannot read the chat rules", get("/chat/settings", "9013").status_code == 403 and get("/chat/settings", "9011").status_code == 403)
    r = get("/chat/settings", "9001")
    ok("Super Admin still sees and keeps the chat rules", r.status_code == 200 and r.json()["can_edit"] is True and r.json()["settings"]["access"] == "management_all", r.text[:200])


def everyone():
    ok("group admin may use @all; a member may not", get(f"/chat/rooms/{GRP}", "9011").json()["can_mention_all"] is True and get(f"/chat/rooms/{GRP}", "9013").json()["can_mention_all"] is False)
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": True}})
    r = say(GRP, "9011", "@all stock count at 6 pm today", mention_all=True)
    m = r.json().get("message") or {}
    ok("@all by the group admin is stored as a mention of everyone", r.status_code == 200 and m.get("mention_all") is True, r.text[:300])
    ok("@all told every other member", r.json().get("told") == 2, r.json().get("told"))
    for e in ("9012", "9013"):
        b = bells(e, GRP)
        ok(f"@all: {e} gets ONE bell 'mentioned everyone'" + (" although the chat is muted" if e == "9012" else ""),
           len(b) == 1 and b[0]["notification_type"] == "chat_mention" and "mentioned everyone in QA mentions group" in b[0]["title"] and "stock count" in b[0]["message"], b)
    ok("@all: the sender gets no bell", not bells("9011", GRP))
    ok("@all: chat list shows '@' for the members, not for the sender", (listed("9013", GRP) or {}).get("mentioned") is True and (listed("9011", GRP) or {}).get("mentioned") is False)
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": False}})
    read_all(GRP)

    r = say(GRP, "9013", "@all lunch?", mention_all=True)
    ok("a member's @all is ordinary text (nobody is called)", r.status_code == 200 and r.json()["message"].get("mention_all") is False, r.text[:300])
    b = bells("9012", GRP)
    ok("a member's @all rings only the ordinary chat bell", len(b) == 1 and b[0]["notification_type"] == "chat_message", b)
    read_all(GRP)
    r = say(GRP, "9011", "see you all tomorrow", mention_all=True)
    ok("the flag without '@all' in the text calls nobody", r.json()["message"].get("mention_all") is False)
    r = say(GRP, "9011", "mail@all.com is not a call", mention_all=True)
    ok("'@all' inside a word is not a call", r.json()["message"].get("mention_all") is False)
    read_all(GRP)

    ok("channel: the poster may use @all, a reader may not", get(f"/chat/rooms/{CH}", "9001").json()["can_mention_all"] is True and get(f"/chat/rooms/{CH}", "9013").json()["can_mention_all"] is False)
    r = say(CH, "9001", "Notice @all — stores close at 9 pm", mention_all=True)
    ok("channel: the poster's @all is stored", r.status_code == 200 and r.json()["message"].get("mention_all") is True, r.text[:300])
    hit = [e for e in ("9011", "9012", "9013") if [x["notification_type"] for x in bells(e, CH)] == ["chat_mention"]]
    ok("channel: every reader gets the 'mentioned everyone' bell", hit == ["9011", "9012", "9013"], hit)
    ok("channel: readers still cannot write", say(CH, "9013", "@all hi", mention_all=True).status_code == 403)
    read_all(CH)

    dm = post("/chat/rooms/dm", "9011", {"colleague_id": "9013"}).json()["room_id"]
    r = say(dm, "9011", "@all hello", mention_all=True)
    ok("one-to-one chat: @all means nothing", r.status_code == 200 and r.json()["message"].get("mention_all") is False and get(f"/chat/rooms/{dm}", "9011").json()["can_mention_all"] is False)
    read_all(dm)

    auto_fixture(False)
    can = {e: get(f"/chat/rooms/{AUTO}", e).json() for e in QA}
    ok("store group: manager, director and admin may use @all and pin; staff may not",
       all(can[e]["can_mention_all"] and can[e]["can_pin"] for e in ("9001", "9011", "9012")) and not can["9013"]["can_mention_all"] and not can["9013"]["can_pin"],
       {e: (c["can_mention_all"], c["can_pin"]) for e, c in can.items()})
    r = say(AUTO, "9011", "@all please update the display by noon", mention_all=True)
    ok("store group: the manager's @all is stored", r.status_code == 200 and r.json()["message"].get("mention_all") is True, r.text[:300])
    hit = [e for e in ("9001", "9012", "9013") if [x["notification_type"] for x in bells(e, AUTO)] == ["chat_mention"]]
    ok("store group: everyone else gets the 'mentioned everyone' bell", hit == ["9001", "9012", "9013"], hit)
    r = say(AUTO, "9013", "@all hi", mention_all=True)
    ok("store group: staff's @all calls nobody", r.status_code == 200 and r.json()["message"].get("mention_all") is False)
    read_all(AUTO)
    from helpers.push import _url_for
    ok("phone alert for @all opens the chat", _url_for("chat", GRP, "chat_mention") == f"/chat/{GRP}")


def pins():
    a = say(GRP, "9013", "Gold rate board must be updated before opening").json()["message"]
    b = say(GRP, "9011", "Staff meeting on Monday 9 am").json()["message"]
    read_all(GRP)
    d = get(f"/chat/rooms/{GRP}", "9011").json()
    ok("group admin may pin; a member may not", d["can_pin"] is True and get(f"/chat/rooms/{GRP}", "9013").json()["can_pin"] is False)
    r = post(f"/chat/messages/{a['message_id']}/pin", "9013", {"pinned": True})
    ok("a member cannot pin", r.status_code == 403 and "group admins" in r.json()["detail"], r.text)
    ok("an outsider cannot pin", post(f"/chat/messages/{a['message_id']}/pin", "9001", {"pinned": True}).status_code == 403)
    r = post(f"/chat/messages/{a['message_id']}/pin", "9011", {"pinned": True})
    p = r.json().get("pinned") or {}
    ok("the group admin pins a colleague's message", r.status_code == 200 and p.get("message_id") == a["message_id"] and p.get("text") == a["text"] and p.get("sender_name") == NAME["9013"] and p.get("by_name") == NAME["9011"], r.text)
    ok("pinned message: only names, text and time are kept", set(p) == {"message_id", "text", "sender_name", "by", "by_name", "at"}, list(p))
    seen = get(f"/chat/rooms/{GRP}/messages", "9012").json()
    ok("every member sees the pin at the top", (seen.get("pinned") or {}).get("message_id") == a["message_id"] and (get(f"/chat/rooms/{GRP}", "9012").json().get("pinned") or {}).get("message_id") == a["message_id"])
    ok("the chat says who pinned", any(x.get("system") and "pinned a message" in x["text"] for x in seen["messages"]))
    ok("pinning rings nobody", not bells("9012", GRP) and not bells("9013", GRP))
    r = post(f"/chat/messages/{b['message_id']}/pin", "9011", {"pinned": True})
    ok("a new pin replaces the old one", r.status_code == 200 and get(f"/chat/rooms/{GRP}", "9013").json()["pinned"]["message_id"] == b["message_id"])
    ok("unpinning a message that is not the pin changes nothing", post(f"/chat/messages/{a['message_id']}/pin", "9011", {"pinned": False}).status_code == 200
       and get(f"/chat/rooms/{GRP}", "9013").json()["pinned"]["message_id"] == b["message_id"])
    ok("a member cannot unpin", post(f"/chat/messages/{b['message_id']}/pin", "9013", {"pinned": False}).status_code == 403)
    r = post(f"/chat/messages/{b['message_id']}/pin", "9011", {"pinned": False})
    ok("the group admin unpins", r.status_code == 200 and get(f"/chat/rooms/{GRP}", "9013").json()["pinned"] is None)
    post(f"/chat/messages/{a['message_id']}/pin", "9011", {"pinned": True})
    post(f"/chat/messages/{a['message_id']}/delete", "9013")
    ok("deleting the pinned message takes the pin away", get(f"/chat/rooms/{GRP}", "9012").json()["pinned"] is None)
    ok("a deleted message cannot be pinned", post(f"/chat/messages/{a['message_id']}/pin", "9011", {"pinned": True}).status_code == 404)

    c = say(CH, "9001", "Eid holiday list is out").json()["message"]
    read_all(CH)
    ok("channel: a reader cannot pin", post(f"/chat/messages/{c['message_id']}/pin", "9013", {"pinned": True}).status_code == 403)
    ok("channel: the poster pins", post(f"/chat/messages/{c['message_id']}/pin", "9001", {"pinned": True}).status_code == 200 and get(f"/chat/rooms/{CH}", "9013").json()["pinned"]["message_id"] == c["message_id"])
    post(f"/chat/messages/{c['message_id']}/pin", "9001", {"pinned": False})

    auto_fixture(False)
    s = say(AUTO, "9013", "Fire drill on Thursday").json()["message"]
    read_all(AUTO)
    r = post(f"/chat/messages/{s['message_id']}/pin", "9013", {"pinned": True})
    ok("store group: staff cannot pin", r.status_code == 403 and "managers" in r.json()["detail"], r.text)
    ok("store group: the manager pins", post(f"/chat/messages/{s['message_id']}/pin", "9011", {"pinned": True}).status_code == 200)
    ok("store group: the director replaces / unpins", post(f"/chat/messages/{s['message_id']}/pin", "9012", {"pinned": False}).status_code == 200 and get(f"/chat/rooms/{AUTO}", "9013").json()["pinned"] is None)
    dm = post("/chat/rooms/dm", "9011", {"colleague_id": "9013"}).json()["room_id"]
    x = say(dm, "9011", "hello").json()["message"]
    read_all(dm)
    ok("one-to-one chat: no pinning", post(f"/chat/messages/{x['message_id']}/pin", "9011", {"pinned": True}).status_code == 403 and get(f"/chat/rooms/{dm}", "9011").json()["can_pin"] is False)


def old_token(eid, minutes):
    u = db.users.find_one({"employee_id": eid}, {"_id": 0, "session_epoch": 1}) or {}
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": eid, "ver": int(u.get("session_epoch") or 0), "sid": "qa609sid", "jti": f"qa609{int(time.time())}", "iss": JWT_ISSUER,
                       "iat": now - timedelta(minutes=minutes), "exp": now + timedelta(hours=1)}, JWT_SECRET, algorithm=JWT_ALG)


def portal_cookie():
    s = requests.Session()
    r = s.post(f"{BASE}/portal-login/start", json={"employee_id": "9001", "password": PW}, headers=PORTAL, timeout=60)
    d = r.json() if r.status_code == 200 else {}
    sc = setc(r)
    ok("portal sign-in: the answer carries NO token for the page to read", r.status_code == 200 and "access_token" not in d and "token_type" not in d and (d.get("user") or {}).get("employee_id") == "9001", (r.status_code, list(d)))
    low = sc.lower()
    ok("portal sign-in: the session is an HttpOnly, Secure cookie for /api only", sc.startswith(COOKIE + "=") and "httponly" in low and "secure" in low and "path=/api" in low, sc[:30] + "…" + sc[-80:])
    r2 = requests.post("http://localhost:8001/api/portal-login/start", json={"employee_id": "9001", "password": PW}, headers={**PORTAL, "Host": "portal.qa.example"}, timeout=60)
    low = setc(r2).lower()   # straight from the app (the preview's proxy rewrites SameSite so the preview pane can embed the site)
    ok("the app itself issues it HttpOnly + Secure + SameSite=Strict", all(w in low for w in ("httponly", "secure", "samesite=strict", "path=/api", "max-age=")) and "access_token" not in r2.json(), low[-90:])
    requests.post("http://localhost:8001/api/auth/logout", headers={**PORTAL, "Host": "portal.qa.example"}, cookies={COOKIE: r2.cookies.get(COOKIE) or ""}, timeout=60)
    tok = s.cookies.get(COOKIE)
    ok("portal calls work with the cookie alone", s.get(f"{BASE}/auth/me", headers=PORTAL, timeout=60).json().get("employee_id") == "9001")
    ok("download links still work (5-minute download token)", s.post(f"{BASE}/auth/download-token", headers=PORTAL, json={"path_prefix": "/api/"}, timeout=60).status_code == 200)
    ok("the cookie is ignored for calls that are not the portal's", code(s.get(f"{BASE}/auth/me", timeout=60)) == (401, "auth_required"))
    for name, hd in (("another website (cross-site)", {"Sec-Fetch-Site": "cross-site"}), ("a sister site (same-site)", {"Sec-Fetch-Site": "same-site"}), ("another origin", {"Origin": "https://evil.example"})):
        r = s.get(f"{BASE}/auth/me", headers={**PORTAL, **hd}, timeout=60)
        ok(f"the cookie is refused for a call from {name}", code(r) == (401, "auth_required") and COOKIE not in setc(r), code(r))
    ok("…and the session is still alive after those refusals", s.get(f"{BASE}/auth/me", headers=PORTAL, timeout=60).status_code == 200)
    ok("the cookie is not accepted as a link token", requests.get(f"{BASE}/auth/me", params={"_tk": tok}, timeout=60).status_code == 401)

    r = requests.post(f"{BASE}/portal-login/start", json={"employee_id": "9001", "password": PW}, timeout=60)
    ok("the mobile app's sign-in is unchanged (token in the answer, no cookie)", r.status_code == 200 and r.json().get("access_token") and COOKIE not in setc(r))
    requests.post(f"{BASE}/auth/logout", headers={"Authorization": f"Bearer {r.json().get('access_token')}"}, timeout=60)
    r = requests.post(f"{BASE}/login", json={"employee_id": "9013", "password": PW}, headers={**PORTAL, "Sec-Fetch-Site": "cross-site"}, timeout=60)
    ok("a sign-in from another website gets no cookie", r.status_code == 200 and COOKIE not in setc(r))
    ok("Bearer sign-in still works for the app", get("/auth/me", "9013").json().get("employee_id") == "9013")

    aged = old_token("9013", 45)
    r = requests.get(f"{BASE}/auth/me", headers=PORTAL, cookies={COOKIE: aged}, timeout=60)
    sc = setc(r)
    ok("an ageing portal session is renewed inside the cookie, never in a header the page can read",
       r.status_code == 200 and sc.startswith(COOKIE + "=") and "httponly" in sc.lower() and not r.headers.get("X-Refreshed-Token"), (r.status_code, sc[:30], r.headers.get("X-Refreshed-Token")))
    r = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {aged}"}, timeout=60)
    ok("the app still gets its renewed token the usual way", r.status_code == 200 and r.headers.get("X-Refreshed-Token") and COOKIE not in setc(r))

    r = s.post(f"{BASE}/auth/logout", headers=PORTAL, timeout=60)
    sc = setc(r).lower()
    ok("sign-out removes the cookie", r.status_code == 200 and sc.startswith(COOKIE + "=") and ("max-age=0" in sc or "1970" in sc), sc)
    ok("…and the old session is dead even if somebody kept the cookie", code(requests.get(f"{BASE}/auth/me", headers=PORTAL, cookies={COOKIE: tok}, timeout=60))[0] == 401)
    r = requests.get(f"{BASE}/auth/me", headers=PORTAL, cookies={COOKIE: tok}, timeout=60)
    ok("a dead session's answer clears the cookie", "max-age=0" in setc(r).lower() or "1970" in setc(r), setc(r))


def forced_change():
    """A portal user still on the date-of-birth password: the whole 'set a new password' step runs on the cookie."""
    orig = db.users.find_one({"employee_id": "9012"}, {"_id": 0, **{k: 1 for k in PW_FIELDS}}) or {}
    dflt = default_password_from_dob(DOB)
    try:
        db.users.update_one({"employee_id": "9012"}, {"$set": {"date_of_birth": DOB, "password": hash_password(dflt), "must_change_password": False}})
        s = requests.Session()
        r = s.post(f"{BASE}/portal-login/start", json={"employee_id": "9012", "password": dflt}, headers=PORTAL, timeout=60)
        d = r.json() if r.status_code == 200 else {}
        ok("default password: portal sign-in asks for a new password, token only in the cookie", d.get("must_change_password") is True and "access_token" not in d and bool(s.cookies.get(COOKIE)), (r.status_code, list(d)))
        r = s.get(f"{BASE}/notifications/9012", headers=PORTAL, timeout=60)
        ok("default password: other calls are blocked but the cookie is kept for the change", code(r) == (401, "password_change_required") and COOKIE not in setc(r), code(r))
        first = s.cookies.get(COOKIE)
        r = s.post(f"{BASE}/password/change", headers=PORTAL, json={"employee_id": "9012", "new_password": STRONG}, timeout=60)
        d = r.json() if r.status_code == 200 else {}
        ok("default password: the new password is set and the fresh session goes into the cookie only",
           r.status_code == 200 and d.get("success") is True and "access_token" not in d and s.cookies.get(COOKIE) not in (None, first), (code(r), list(d)))
        ok("default password: the portal works after the change", s.get(f"{BASE}/auth/me", headers=PORTAL, timeout=60).json().get("employee_id") == "9012")
        s.post(f"{BASE}/auth/logout", headers=PORTAL, timeout=60)
    finally:
        keep = {k: orig[k] for k in PW_FIELDS if k in orig}
        drop = {k: "" for k in PW_FIELDS if k not in orig}
        db.users.update_one({"employee_id": "9012"}, {"$set": keep, **({"$unset": drop} if drop else {})})
        t.TOK.pop("9012", None)
    ok("QA 9012 signs in with its own password again", requests.post(f"{BASE}/login", json={"employee_id": "9012", "password": PW}, timeout=60).status_code == 200)


if __name__ == "__main__":
    before = t.wa()
    t.fixtures(False)
    db.chat_rooms.update_many({"room_id": {"$in": [GRP, CH]}}, {"$set": {"pinned": None}})
    try:
        for fn in (nothing_shown, everyone, pins, portal_cookie, forced_change):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                ok(f"{fn.__name__} ran to the end", False, repr(e))
        ok("nothing went to WhatsApp", t.wa() == before, (before, t.wa()))
    finally:
        for mid, e in t.SENT:
            post(f"/chat/messages/{mid}/delete", e)
        db.chat_rooms.update_many({"room_id": {"$in": [GRP, CH]}}, {"$set": {"pinned": None}})
        t.fixtures(True)
        auto_fixture(True)
        db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": QA}, "is_read": False}, {"$set": {"is_read": True}})
    print(f"\n{'ALL PASSED' if not t.FAILS else str(len(t.FAILS)) + ' FAILED'}")
    for f in t.FAILS:
        print("  -", f)
    sys.exit(1 if t.FAILS else 0)
