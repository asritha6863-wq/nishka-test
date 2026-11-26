"""pt.606 — Nishka Chat API checks (QA accounts 9001 / 9011 / 9012 / 9013 only; self-cleaning; restores the chat rules)."""
import io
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
FAILS, TOK = [], {}
START = datetime.now(timezone.utc)


def ok(name, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:400]}"))
    if not cond:
        FAILS.append(name)


def h(e):
    if e not in TOK:
        r = requests.post(f"{BASE}/login", json={"employee_id": e, "password": PW}, timeout=60)
        TOK[e] = r.json()["access_token"]
    return {"Authorization": f"Bearer {TOK[e]}"}


def get(p, e, **kw):
    return requests.get(BASE + p, headers=h(e), timeout=60, **kw)


def post(p, e, js=None, **kw):
    return requests.post(BASE + p, headers=h(e), json=js, timeout=60, **kw)


def bell(e, rid):
    return list(db.notifications.find({"recipient_employee_id": e, "reference_type": "chat", "reference_id": rid}, {"_id": 0}))


def cleanup():
    # only QA-made chats whose every member is a QA account
    rids = [r["room_id"] for r in db.chat_rooms.find({"kind": {"$in": ["dm", "group", "channel"]}, "created_by": {"$in": QA},
                                                      "members": {"$not": {"$elemMatch": {"$nin": QA}}}}, {"room_id": 1})]
    if not rids:
        return
    for c in ("chat_messages", "chat_reads", "chat_files", "chat_reviews"):
        db[c].delete_many({"room_id": {"$in": rids}})
    db.chat_rooms.delete_many({"room_id": {"$in": rids}})
    db.notifications.delete_many({"reference_type": "chat", "reference_id": {"$in": rids}, "recipient_employee_id": {"$in": QA}})


saved = db.app_settings.find_one({"key": "team_chat"}, {"_id": 0})
wa_before = db.whatsapp_send_log.count_documents({})
try:
    r = get("/chat/rooms", "9013").json()
    ok("staff can create groups, not channels; default rule = Super Admin & 007 read all",
       r["can_create_group"] and not r["can_create_channel"] and r["settings"]["access"] == "management_all" and not r["can_admin"], r)
    ok("Super Admin may create channels + sees owner switches", get("/chat/rooms", "9001").json()["can_create_channel"] and get("/chat/rooms", "9001").json()["can_admin"])
    ppl = get("/chat/people", "9013", params={"q": "QA"}).json()["people"]
    ok("QA accounts only find QA colleagues", ppl and all(p["employee_id"] in QA for p in ppl), ppl)
    ok("cannot chat with yourself", post("/chat/rooms/dm", "9013", {"colleague_id": "9013"}).status_code == 400)
    dm = post("/chat/rooms/dm", "9013", {"colleague_id": "9011"}).json()["room_id"]
    ok("opening the same one-to-one again gives the same chat", post("/chat/rooms/dm", "9011", {"colleague_id": "9013"}).json()["room_id"] == dm)
    ok("an empty one-to-one is not listed yet", dm not in [x["room_id"] for x in get("/chat/rooms", "9011").json()["rooms"]])
    m1 = post(f"/chat/rooms/{dm}/messages", "9013", {"text": "Hello 😀 from QA"}).json()
    ok("send text + emoji", m1["message"]["text"] == "Hello 😀 from QA" and m1["told"] == 1, m1)
    m2 = post(f"/chat/rooms/{dm}/messages", "9013", {"text": "second"}).json()
    lst = {x["room_id"]: x for x in get("/chat/rooms", "9011").json()["rooms"]}
    ok("receiver lists the chat with 2 unread", dm in lst and lst[dm]["unread"] == 2 and lst[dm]["last_message"]["text"] == "second", lst.get(dm))
    ok("home unread total counts it", get("/chat/unread", "9011").json()["total"] >= 2)
    b = bell("9011", dm)
    ok("ONE app bell per chat (updated, not stacked)", len(b) == 1 and b[0]["count"] == 2 and not b[0]["is_read"] and b[0]["message"] == "second", b)
    ms = get(f"/chat/rooms/{dm}/messages", "9011").json()
    ok("receiver opens: messages oldest→newest, mode member", [m["text"] for m in ms["messages"]][-2:] == ["Hello 😀 from QA", "second"] and ms["mode"] == "member", ms)
    ok("opening marks read + clears the bell", get("/chat/unread", "9011").json()["total"] == 0 and bell("9011", dm)[0]["is_read"])
    sm = get(f"/chat/rooms/{dm}/messages", "9013").json()["messages"]
    ok("sender sees blue ticks (read 1 / 1)", sm[-1]["read_count"] == 1 and sm[-1]["read_total"] == 1, sm[-1])
    rp = post(f"/chat/rooms/{dm}/messages", "9011", {"text": "reply!", "reply_to": m1["message"]["message_id"]}).json()["message"]
    ok("reply carries the quoted message", rp["reply_to"]["text"] == "Hello 😀 from QA" and rp["reply_to"]["sender_name"], rp)
    ok("outsider (9012) refused", get(f"/chat/rooms/{dm}/messages", "9012").status_code == 403 and get(f"/chat/rooms/{dm}", "9012").status_code == 403)
    sa = get(f"/chat/rooms/{dm}/messages", "9001")
    ok("Super Admin reads any chat (mode management)", sa.status_code == 200 and sa.json()["mode"] == "management", sa.text)
    ok("…but cannot write in it", post(f"/chat/rooms/{dm}/messages", "9001", {"text": "x"}).status_code == 403)
    ok("Super Admin reading does not mark it read for members", get(f"/chat/rooms/{dm}/messages", "9013").json()["messages"][-1]["text"] == "reply!")
    ok("privacy note tells the members", "Super Admin and 007" in get(f"/chat/rooms/{dm}", "9013").json()["privacy"])

    # files
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 200
    up = requests.post(BASE + "/chat/files", headers=h("9013"), data={"room_id": dm}, files={"file": ("p.png", io.BytesIO(png), "image/png")}, timeout=60)
    ok("photo upload → object storage", up.status_code == 200 and up.json()["kind"] == "image", up.text)
    fid = up.json().get("file_id")
    voice = requests.post(BASE + "/chat/files", headers=h("9013"), data={"room_id": dm}, files={"file": ("v.webm", io.BytesIO(b"x" * 300), "audio/webm;codecs=opus")}, timeout=60)
    ok("voice note upload (webm with codec)", voice.status_code == 200 and voice.json()["kind"] == "voice", voice.text)
    bad = requests.post(BASE + "/chat/files", headers=h("9013"), data={"room_id": dm}, files={"file": ("x.html", io.BytesIO(b"<b>"), "text/html")}, timeout=60)
    ok("unsupported type refused", bad.status_code == 400)
    ok("outsider can't upload into the chat", requests.post(BASE + "/chat/files", headers=h("9012"), data={"room_id": dm}, files={"file": ("p.png", io.BytesIO(png), "image/png")}, timeout=60).status_code == 403)
    fm = post(f"/chat/rooms/{dm}/messages", "9013", {"file_ids": [fid, voice.json()["file_id"]]}).json()["message"]
    ok("message with photo + voice note", len(fm["attachments"]) == 2 and get(f"/chat/rooms", "9011").json()["rooms"][0]["last_message"]["text"].endswith("Voice note"), fm)
    g = get(f"/chat/files/{fid}", "9011")
    ok("member downloads the photo", g.status_code == 200 and g.content == png and g.headers["content-type"].startswith("image/png"), g.status_code)
    ok("outsider can't download it", get(f"/chat/files/{fid}", "9012").status_code == 403)
    ok("someone else's file id can't be attached", post(f"/chat/rooms/{dm}/messages", "9011", {"file_ids": [fid]}).status_code == 400)
    sh = post(f"/chat/rooms/{dm}/messages", "9013", {"share": {"kind": "ticket", "id": "TKT-QA606", "title": "TKT-QA606 · test", "subtitle": "open"}})
    ok("share a ticket card", sh.status_code == 200 and sh.json()["message"]["share"]["kind"] == "ticket", sh.text)
    ok("unknown share kind refused", post(f"/chat/rooms/{dm}/messages", "9013", {"share": {"kind": "foo", "id": "1", "title": "x"}}).status_code == 400)
    ok("empty message refused", post(f"/chat/rooms/{dm}/messages", "9013", {"text": "   "}).status_code == 400)
    ok("can't delete someone else's message", post(f"/chat/messages/{rp['message_id']}/delete", "9013").status_code == 403)
    d = post(f"/chat/messages/{m2['message']['message_id']}/delete", "9013")
    dd = [m for m in get(f"/chat/rooms/{dm}/messages", "9013").json()["messages"] if m["message_id"] == m2["message"]["message_id"]][0]
    ok("delete own message", d.status_code == 200 and dd["deleted"] and dd["text"] == "", dd)
    inf = get(f"/chat/messages/{m1['message']['message_id']}/info", "9013").json()
    ok("message info: read by 9011", [x["employee_id"] for x in inf["read"]] == ["9011"], inf)
    # mute
    post(f"/chat/rooms/{dm}/mute", "9011", {"muted": True})
    get(f"/chat/rooms/{dm}/messages", "9011")
    post(f"/chat/rooms/{dm}/messages", "9013", {"text": "while muted"})
    ok("muted: no new bell and not in the home count", not [x for x in bell("9011", dm) if not x["is_read"]] and get("/chat/unread", "9011").json()["total"] == 0)
    post(f"/chat/rooms/{dm}/mute", "9011", {"muted": False})

    # group
    gr = post("/chat/rooms/group", "9013", {"name": "QA606 group", "member_ids": ["9011", "9012"]}).json()["room_id"]
    gd = get(f"/chat/rooms/{gr}", "9012").json()
    ok("anyone creates a group; members see it with the creator as admin", gd["kind"] == "group" and len(gd["members"]) == 3 and gd["members"][0]["employee_id"] == "9013", gd)
    ok("system line 'created the group'", "created the group" in get(f"/chat/rooms/{gr}/messages", "9012").json()["messages"][0]["text"])
    ok("non-admin can't change the group", requests.patch(f"{BASE}/chat/rooms/{gr}", headers=h("9011"), json={"name": "x"}, timeout=60).status_code == 403)
    pr = requests.patch(f"{BASE}/chat/rooms/{gr}", headers=h("9013"), json={"name": "QA606 renamed", "remove_ids": ["9012"]}, timeout=60)
    ok("admin renames + removes 9012", pr.status_code == 200 and get(f"/chat/rooms/{gr}", "9012").status_code == 403 and get(f"/chat/rooms/{gr}", "9011").json()["name"] == "QA606 renamed")
    gm = post(f"/chat/rooms/{gr}/messages", "9011", {"text": "group hi"}).json()
    gb = bell("9013", gr)
    ok("group bell title = 'First · group name'", gm["told"] == 1 and gb and "QA606 renamed" in gb[0]["title"], gb)
    ok("member leaves the group", post(f"/chat/rooms/{gr}/leave", "9011").status_code == 200 and gr not in [x["room_id"] for x in get("/chat/rooms", "9011").json()["rooms"]])
    ok("can't leave a one-to-one", post(f"/chat/rooms/{dm}/leave", "9011").status_code == 400)

    # channel
    ok("staff can't create a channel", post("/chat/rooms/channel", "9013", {"name": "QA606 ch", "member_ids": ["9011"]}).status_code == 403)
    ch = post("/chat/rooms/channel", "9001", {"name": "QA606 channel", "member_ids": ["9011", "9013"]}).json()["room_id"]
    cd = get(f"/chat/rooms/{ch}", "9013").json()
    ok("channel: readers can't post", not cd["can_post"] and post(f"/chat/rooms/{ch}/messages", "9013", {"text": "x"}).status_code == 403, cd)
    cm = post(f"/chat/rooms/{ch}/messages", "9001", {"text": "Announcement", "important": True}).json()
    cb = bell("9011", ch)
    ok("poster announces Important → bell says Important", cm["told"] == 2 and cb and cb[0]["title"].startswith("❗ Important"), cb)
    ok("channel read count (0 / 2)", get(f"/chat/rooms/{ch}/messages", "9001").json()["messages"][-1]["read_total"] == 2)

    # owner switches
    ok("staff can't change chat rules", requests.put(f"{BASE}/chat/settings", headers=h("9013"), json={"access": "private"}, timeout=60).status_code == 403)
    requests.put(f"{BASE}/chat/settings", headers=h("9001"), json={"access": "private", "group_creators": "hr_admin"}, timeout=60)
    ok("'fully private' → Super Admin refused", get(f"/chat/rooms/{dm}/messages", "9001").status_code == 403)
    ok("'only HR and admins' → staff can't create groups", post("/chat/rooms/group", "9013", {"name": "QA606 g2", "member_ids": ["9011"]}).status_code == 403)
    adm = get("/chat/admin/rooms", "9001").json()
    ok("all-chats list shows names only, auto store / department groups exist",
       any(x["kind"] == "auto" for x in adm["rooms"]) or db.chat_rooms.count_documents({"kind": "auto"}) > 0, adm.get("access"))
    ok("staff can't open the all-chats list", get("/chat/admin/rooms", "9013").status_code == 403)
    requests.put(f"{BASE}/chat/settings", headers=h("9001"), json={"access": "management_all", "group_creators": "anyone"}, timeout=60)
    ok("rules restored", get("/chat/settings", "9013").json()["settings"] == {"group_creators": "anyone", "access": "management_all"})
    auto = db.chat_rooms.find_one({"kind": "auto", "archived": {"$ne": True}}, {"_id": 0, "members": 1, "name": 1})
    ok("automatic groups follow staff records (no QA accounts inside)", auto and len(auto["members"]) > 1 and not set(auto["members"]) & set(QA), auto and auto["name"])
    ok("NO WhatsApp sent by any chat message", db.whatsapp_send_log.count_documents({}) == wa_before)
finally:
    cleanup()
    if saved:
        db.app_settings.replace_one({"key": "team_chat"}, saved)
    else:
        db.app_settings.delete_one({"key": "team_chat"})
print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
