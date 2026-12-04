"""pt.608 — Nishka Chat: @mentions in groups / channels (own bell + phone alert, even when muted) and name + employee-ID-only identity.
QA accounts 9001 / 9011 / 9012 / 9013 only. Nothing is hard-deleted: two fixture chats (qa608-*) are reused on every run and archived
at the end, the messages are removed through the app's own soft delete, QA bells are marked read."""
import os
import sys
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
PW = os.environ["QA_ADMIN_PASSWORD"]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
QA = ["9001", "9011", "9012", "9013"]
GRP, CH = "qa608-group", "qa608-channel"
FAILS, TOK, SENT = [], {}, []
NAME = {u["employee_id"]: u["name"] for u in db.users.find({"employee_id": {"$in": QA}}, {"_id": 0, "employee_id": 1, "name": 1})}


def ok(name, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:300]}"), flush=True)
    if not cond:
        FAILS.append(name)


def h(e):
    if e not in TOK:
        TOK[e] = requests.post(f"{BASE}/login", json={"employee_id": e, "password": PW}, timeout=60).json()["access_token"]
    return {"Authorization": f"Bearer {TOK[e]}"}


def get(p, e, **kw):
    return requests.get(BASE + p, headers=h(e), timeout=60, **kw)


def post(p, e, js=None):
    return requests.post(BASE + p, headers=h(e), json=js, timeout=60)


def say(room, e, text, ids=None, **kw):
    r = post(f"/chat/rooms/{room}/messages", e, {"text": text, "mention_ids": ids or [], **kw})
    if r.status_code == 200:
        SENT.append((r.json()["message"]["message_id"], e))
    return r


def bells(e, room, kind=None, unread=True):
    q = {"recipient_employee_id": e, "reference_type": "chat", "reference_id": room}
    if kind:
        q["notification_type"] = kind
    if unread:
        q["is_read"] = False
    return list(db.notifications.find(q, {"_id": 0}))


def listed(e, room):
    return next((x for x in get("/chat/rooms", e).json()["rooms"] if x["room_id"] == room), None)


def wa():
    return db.whatsapp_send_log.count_documents({}) + db.whatsapp_retry_queue.count_documents({})


def fixtures(archived):
    now = datetime.now(timezone.utc).isoformat()
    base = {"archived": archived, "updated_at": now}
    db.chat_rooms.update_one({"room_id": GRP}, {"$set": {**base, "kind": "group", "name": "QA mentions group", "members": ["9011", "9012", "9013"], "admins": ["9011"]},
                                               "$setOnInsert": {"created_by": "9011", "created_at": now, "last_message_at": now, "last_message": None}}, upsert=True)
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {**base, "kind": "channel", "name": "QA announcements", "members": QA, "posters": ["9001"], "extra_members": QA},
                                              "$setOnInsert": {"created_by": "9001", "created_at": now, "last_message_at": now, "last_message": None}}, upsert=True)
    for room in (GRP, CH):
        for e in QA:
            db.chat_reads.update_one({"room_id": room, "employee_id": e}, {"$set": {"muted": False, "last_read_at": now}}, upsert=True)
    db.notifications.update_many({"reference_type": "chat", "reference_id": {"$in": [GRP, CH]}, "is_read": False}, {"$set": {"is_read": True}})


def privacy(dm):
    ppl = get("/chat/people", "9013", params={"q": "QA"}).json()["people"]
    ok("people list: name and employee ID only", ppl and all(set(p) == {"employee_id", "name"} for p in ppl), ppl[:2])
    me = db.users.find_one({"employee_id": "9011"}, {"_id": 0, "branch_id": 1, "designation": 1, "department": 1}) or {}
    for field in ("branch_id", "designation", "department"):
        val = str(me.get(field) or "").strip()
        if val and val.lower() not in NAME["9011"].lower():
            hit = [p["employee_id"] for p in get("/chat/people", "9013", params={"q": val}).json()["people"]]
            ok(f"people search by {field} finds nobody through it", "9011" not in hit, hit)
    ok("people search by employee ID still works", [p["employee_id"] for p in get("/chat/people", "9013", params={"q": "9011"}).json()["people"]] == ["9011"])
    d = get(f"/chat/rooms/{GRP}", "9013").json()
    ok("group members: name, employee ID and the admin mark only", d["members"] and all(set(m) == {"employee_id", "name", "admin"} for m in d["members"]), d["members"][:2])
    d = get(f"/chat/rooms/{dm}", "9013").json()
    ok("one-to-one header shows the employee ID, not a job title", d["subtitle"] == "#9011" and d["name"] == NAME["9011"], (d["name"], d["subtitle"]))
    blob = get(f"/chat/rooms/{GRP}", "9013").text + get("/chat/rooms", "9013").text + get("/chat/people", "9013").text
    ok("no designation / branch / department keys anywhere in the chat answers", not any(k in blob for k in ('"designation"', '"branch_id"', '"branch"', '"department"')))


def mentions(dm):
    tag = lambda e: f"@{NAME[e]}"  # noqa: E731
    r = say(GRP, "9011", f"{tag('9013')} please check the stock count", ["9013"])
    m = r.json().get("message") or {}
    ok("mention is stored with the member's ID and name", r.status_code == 200 and m.get("mentions") == [{"employee_id": "9013", "name": NAME["9013"]}], r.text)
    ok("both colleagues were told (one mention, one ordinary)", r.json().get("told") == 2, r.json().get("told"))
    b = bells("9013", GRP)
    ok("mentioned person: ONE bell, 'mentioned you', not the ordinary chat bell",
       len(b) == 1 and b[0]["notification_type"] == "chat_mention" and "mentioned you in QA mentions group" in b[0]["title"] and "stock count" in b[0]["message"], b)
    b = bells("9012", GRP)
    ok("the others get the ordinary chat bell only", len(b) == 1 and b[0]["notification_type"] == "chat_message", b)
    ok("chat list marks the chat '@' for the mentioned person only", (listed("9013", GRP) or {}).get("mentioned") is True and (listed("9012", GRP) or {}).get("mentioned") is False)
    seen = [x for x in get(f"/chat/rooms/{GRP}/messages", "9012").json()["messages"] if x["message_id"] == m.get("message_id")]
    ok("everyone in the chat sees who was mentioned", seen and seen[0]["mentions"][0]["employee_id"] == "9013", seen)

    post(f"/chat/rooms/{GRP}/mute", "9013", {"muted": True})
    say(GRP, "9011", "ordinary message while muted")
    ok("muted chat: an ordinary message rings nobody who muted it", len(bells("9013", GRP, "chat_message")) == 0)
    say(GRP, "9011", f"urgent {tag('9013')}", ["9013"], important=True)
    b = bells("9013", GRP, "chat_mention")
    ok("muted chat: a mention still rings (same bell, counted, marked Important)", len(b) == 1 and b[0]["count"] == 2 and b[0]["title"].startswith("❗ Important"), b)
    get(f"/chat/rooms/{GRP}/messages", "9013")
    ok("opening the chat clears the mention bell and the '@' mark", not bells("9013", GRP) and (listed("9013", GRP) or {}).get("mentioned") is False)
    post(f"/chat/rooms/{GRP}/mute", "9013", {"muted": False})

    for label, text, ids in [("someone outside the chat", f"{tag('9001')} hello", ["9001"]), ("a name that is not in the text", "hello team", ["9013"]),
                             ("yourself", f"{tag('9011')} note to self", ["9011"]), ("an unknown ID", "@nobody hi", ["zzz"])]:
        r = say(GRP, "9011", text, ids)
        ok(f"mention of {label} is ignored", r.status_code == 200 and r.json()["message"]["mentions"] == [], r.text)
    ok("…and none of them produced a mention bell", not bells("9013", GRP, "chat_mention") and not bells("9001", GRP))
    r = say(GRP, "9011", f"{tag('9012')} and {tag('9013')} — both of you", ["9012", "9013", "9012"])
    ok("two people in one message, each once", [x["employee_id"] for x in r.json()["message"]["mentions"]] == ["9012", "9013"]
       and len(bells("9012", GRP, "chat_mention")) == 1 and len(bells("9013", GRP, "chat_mention")) == 1, r.text)
    mid = r.json()["message"]["message_id"]
    post(f"/chat/messages/{mid}/delete", "9011")
    ok("deleting the message removes its mentions", (db.chat_messages.find_one({"message_id": mid}) or {}).get("mentions") == []
       and not any(x.get("mentions") for x in get(f"/chat/rooms/{GRP}/messages", "9012").json()["messages"] if x["message_id"] == mid))

    r = say(dm, "9011", f"{tag('9013')} one-to-one", ["9013"])
    ok("one-to-one chats have no mentions (ordinary bell)", r.status_code == 200 and r.json()["message"]["mentions"] == [] and not bells("9013", dm, "chat_mention")
       and len(bells("9013", dm, "chat_message")) == 1, r.text)
    r = say(CH, "9001", f"{tag('9013')} please read the new policy", ["9013"])
    b = bells("9013", CH)
    ok("channel: a poster's mention rings the reader", r.status_code == 200 and len(b) == 1 and b[0]["notification_type"] == "chat_mention" and "QA announcements" in b[0]["title"], (r.text, b))
    ok("channel: readers still cannot write (so cannot mention)", say(CH, "9013", f"{tag('9001')} hi", ["9001"]).status_code == 403)
    ok("an outsider cannot post or mention in the group", say(GRP, "9001", f"{tag('9013')} hi", ["9013"]).status_code == 403)
    sys.path.insert(0, "/app/backend")
    from helpers.push import _url_for
    ok("phone alert for a mention opens the chat", _url_for("chat", GRP, "chat_mention") == f"/chat/{GRP}")


if __name__ == "__main__":
    before = wa()
    fixtures(False)
    try:
        dm = post("/chat/rooms/dm", "9011", {"colleague_id": "9013"}).json()["room_id"]
        db.notifications.update_many({"reference_type": "chat", "reference_id": dm, "is_read": False}, {"$set": {"is_read": True}})
        for fn in (privacy, mentions):
            try:
                fn(dm)
            except Exception as e:  # noqa: BLE001
                ok(f"{fn.__name__} ran to the end", False, repr(e))
        ok("nothing went to WhatsApp", wa() == before, (before, wa()))
    finally:
        for mid, e in SENT:
            post(f"/chat/messages/{mid}/delete", e)
        fixtures(True)
        db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": QA}, "is_read": False}, {"$set": {"is_read": True}})
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}")
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)
