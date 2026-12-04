"""pt.611 — 'seen by' + Remind on Important messages (one reminder per hour) · the sender's automatic nudge (once, or up to 3 times an hour
apart) · channel notices that repeat every day / every week · saved wordings (mine · this channel's posters · company list by HR / admins).
QA accounts 9001 / 9011 / 9012 / 9013 only. Nothing is hard-deleted: the fixture chats (qa608-*) are reused and archived again, messages go
through the app's soft delete, notices end as sent / cancelled / failed, saved wordings are removed through the app (hidden, kept)."""
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t608_chat_mentions_privacy as t  # noqa: E402
import t609_chat_all_pin_portal_cookie as t9  # noqa: E402

BASE, PW, db, QA, GRP, CH, NAME = t.BASE, t.PW, t.db, t.QA, t.GRP, t.CH, t.NAME
ok, get, post, say, bells = t.ok, t.get, t.post, t.say, t.bells
read_all = t9.read_all
UTC = timezone.utc
PAST = "2026-01-01T00:00:00+00:00"
TPL = []


def ago(**kw):
    return (datetime.now(UTC) - timedelta(**kw)).isoformat()


def info(mid, e):
    return get(f"/chat/messages/{mid}/info", e).json()


def doc(mid):
    return db.chat_messages.find_one({"message_id": mid}, {"_id": 0}) or {}


def tick():
    return get("/chat/rooms", "9013")


def nudge_due(mid, **more):
    """As if the clock had reached the automatic nudge (and, unless said otherwise, the last reminder were long ago)."""
    db.chat_messages.update_one({"message_id": mid}, {"$set": {"auto_remind.next_at": PAST, "reminded_at": more.get("reminded_at")}})
    return tick()


def seen_important(dm):
    m = say(GRP, "9013", "Vault closes at 8 pm today — QA611", important=True).json()["message"]
    ok("the sender's copy of an Important message starts at 'seen by 0 of 2'", (m.get("seen_count"), m.get("seen_total")) == (0, 2), m)
    plain = say(GRP, "9013", "ordinary message — QA611").json()["message"]
    i = info(m["message_id"], "9012")
    ok("every member can open the seen-by list of an Important message", i["read"] == [] and sorted(r["employee_id"] for r in i["not_read"]) == ["9011", "9012"]
       and i["important"] is True and i["tracked"] is True and i["mention_all"] is False, i)
    ok("the list shows name and employee ID only", all(set(r) == {"employee_id", "name", "read_at"} for r in i["not_read"]))
    can = {e: info(m["message_id"], e)["can_remind"] for e in QA}
    ok("Remind: the sender and the group admin yes · a plain member and an outsider no", can == {"9001": False, "9011": True, "9012": False, "9013": True}, can)
    rows = {x["message_id"]: x for x in get(f"/chat/rooms/{GRP}/messages", "9012").json()["messages"]}
    ok("a member sees 'seen by 1 of 2' on the Important message, nothing on an ordinary one",
       (rows[m["message_id"]].get("seen_count"), rows[m["message_id"]].get("seen_total")) == (1, 2) and "seen_count" not in rows[plain["message_id"]], rows[m["message_id"]])
    ok("an ordinary message cannot be reminded", info(plain["message_id"], "9013")["tracked"] is False and post(f"/chat/messages/{plain['message_id']}/remind", "9013").status_code == 403)
    ok("a plain member cannot send the reminder", post(f"/chat/messages/{m['message_id']}/remind", "9012").status_code == 403)
    read_all(GRP)
    r = post(f"/chat/messages/{m['message_id']}/remind", "9013")
    ok("the sender reminds only the one who has not seen it", r.status_code == 200 and r.json().get("reminded") == 1, r.text)
    b = bells("9011", GRP)
    ok("the reminder is a bell + phone alert '⏰ Reminder · ❗ Important from …'", len(b) == 1 and b[0]["notification_type"] == "chat_reminder"
       and b[0]["title"].startswith("⏰ Reminder · ❗ Important from ") and b[0]["title"].endswith("in QA mentions group") and "Vault closes" in b[0]["message"], b)
    ok("those who have seen it are left alone", not bells("9012", GRP) and not bells("9013", GRP))
    r = post(f"/chat/messages/{m['message_id']}/remind", "9013")
    ok("a second reminder within the hour is refused", r.status_code == 429 and "one hour" in r.json()["detail"], r.text)
    i = info(m["message_id"], "9013")
    gap = (datetime.fromisoformat(i["remind_again_at"]) - datetime.fromisoformat(i["reminded_at"])).total_seconds() if i.get("remind_again_at") else 0
    ok("the list says the next reminder can go one hour later", gap == 3600, i)
    db.chat_messages.update_one({"message_id": m["message_id"]}, {"$set": {"reminded_at": ago(minutes=31)}})
    ok("31 minutes later is still too early (it was 30 minutes before)", post(f"/chat/messages/{m['message_id']}/remind", "9013").status_code == 429)
    db.chat_messages.update_one({"message_id": m["message_id"]}, {"$set": {"reminded_at": ago(minutes=61)}})
    r = post(f"/chat/messages/{m['message_id']}/remind", "9013")
    ok("after one hour the next reminder goes", r.status_code == 200 and r.json().get("reminded") == 1, r.text)
    read_all(GRP)

    a = say(GRP, "9011", "@all submit the cash sheet — QA611", mention_all=True).json()["message"]
    post(f"/chat/messages/{a['message_id']}/remind", "9011")
    ok("an @all reminder keeps its own wording", [b["title"] for b in bells("9012", GRP, "chat_mention")][:1] == ["⏰ Reminder · Qa-Manager mentioned everyone in QA mentions group"], bells("9012", GRP))
    read_all(GRP)

    d = say(dm, "9013", "Please call me before 5 — QA611", important=True).json()["message"]
    ok("one-to-one: an Important message shows 'seen by 0 of 1'", (d.get("seen_count"), d.get("seen_total")) == (0, 1), d)
    read_all(dm)
    r = post(f"/chat/messages/{d['message_id']}/remind", "9013")
    b = bells("9011", dm, "chat_reminder")
    ok("one-to-one: the sender can remind; the alert names no chat", r.status_code == 200 and r.json().get("reminded") == 1 and len(b) == 1 and b[0]["title"] == "⏰ Reminder · ❗ Important from Qa-Staff", (r.text, b))
    ok("one-to-one: the other person cannot remind about it", post(f"/chat/messages/{d['message_id']}/remind", "9011").status_code == 403)
    read_all(dm)


def auto_nudge(dm):
    before = t.wa()
    p = say(GRP, "9011", "ordinary with a nudge asked — QA611", auto_remind_hours=2).json()["message"]
    ok("an ordinary message takes no automatic nudge", "auto_remind" not in p and not doc(p["message_id"]).get("auto_remind"), p)
    ok("more than 24 hours or more than 3 times is refused", say(GRP, "9011", "x", important=True, auto_remind_hours=25).status_code == 422
       and say(GRP, "9011", "x", important=True, auto_remind_hours=2, auto_remind_times=4).status_code == 422)
    m = say(GRP, "9011", "@all stock audit on Sunday 9 am — QA611", mention_all=True, auto_remind_hours=2, auto_remind_times=3).json()["message"]
    mid, ar = m["message_id"], m.get("auto_remind") or {}
    first = datetime.fromisoformat(ar.get("next_at") or PAST) - datetime.now(UTC)
    ok("the sender chooses a nudge after 2 hours, up to 3 times", (ar.get("hours"), ar.get("times"), ar.get("sent")) == (2, 3, 0) and timedelta(minutes=118) < first < timedelta(minutes=121), ar)
    i = info(mid, "9011")
    ok("the sender sees the planned nudge; members do not", i["can_nudge"] is True and (i["auto_remind"] or {}).get("next_at") == ar.get("next_at")
       and info(mid, "9013")["can_nudge"] is False and info(mid, "9013")["auto_remind"] is None and info(mid, "9012")["auto_remind"] is None, i)
    read_all(GRP)
    tick()
    ok("nothing is rung before its time", not bells("9012", GRP) and not bells("9013", GRP) and doc(mid)["auto_remind"]["sent"] == 0)
    get(f"/chat/rooms/{GRP}/messages", "9013")
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": True}})
    nudge_due(mid)
    d = doc(mid)
    b = bells("9012", GRP)
    ok("at its time only the one who has not seen it is rung (muted or not)", len(b) == 1 and b[0]["notification_type"] == "chat_mention" and b[0]["title"].startswith("⏰ Reminder · ")
       and b[0].get("count") == 1 and not bells("9013", GRP) and not bells("9011", GRP), b)
    nxt = datetime.fromisoformat(d["auto_remind"]["next_at"]) - datetime.now(UTC)
    ok("1 of 3 went out; the next one is an hour later", d["auto_remind"]["sent"] == 1 and timedelta(minutes=58) < nxt < timedelta(minutes=61) and d.get("reminded_by") == "auto", d.get("auto_remind"))
    ok("a reminder by hand right after an automatic nudge is refused (one per hour)", post(f"/chat/messages/{mid}/remind", "9011").status_code == 429)
    tick()
    ok("it is not rung again before the hour", bells("9012", GRP)[0].get("count") == 1 and doc(mid)["auto_remind"]["sent"] == 1)
    nudge_due(mid, reminded_at=ago(minutes=20))
    ok("a nudge that falls within an hour of a reminder waits", doc(mid)["auto_remind"]["sent"] == 1 and bells("9012", GRP)[0].get("count") == 1)
    db.chat_messages.update_one({"message_id": mid}, {"$set": {"reminded_at": ago(minutes=61)}})
    tick()
    ok("…and goes once the hour has passed (2 of 3)", doc(mid)["auto_remind"]["sent"] == 2 and bells("9012", GRP)[0].get("count") == 2, doc(mid).get("auto_remind"))
    nudge_due(mid)
    d = doc(mid)
    ok("the third is the last one", d["auto_remind"]["sent"] == 3 and d["auto_remind"]["next_at"] is None and bells("9012", GRP)[0].get("count") == 3, d.get("auto_remind"))
    nudge_due(mid)
    ok("never more than 3", doc(mid)["auto_remind"]["sent"] == 3 and bells("9012", GRP)[0].get("count") == 3)
    ok("the sender's list shows no planned nudge any more", info(mid, "9011")["auto_remind"] is None)
    db.chat_reads.update_one({"room_id": GRP, "employee_id": "9012"}, {"$set": {"muted": False}})
    read_all(GRP)

    o = say(GRP, "9013", "Keys handed to the manager — QA611", important=True, auto_remind_hours=1).json()["message"]
    ok("an Important message from a plain member takes a nudge too (once by default)", (o.get("auto_remind") or {}).get("times") == 1 and (o["auto_remind"] or {}).get("hours") == 1, o)
    read_all(GRP)
    nudge_due(o["message_id"])
    d = doc(o["message_id"])
    ok("'once' rings the two who have not seen it and stops", d["auto_remind"]["sent"] == 1 and d["auto_remind"]["next_at"] is None
       and [len(bells(e, GRP, "chat_reminder")) for e in ("9011", "9012", "9013")] == [1, 1, 0], d.get("auto_remind"))
    read_all(GRP)

    s = say(GRP, "9011", "@all everyone has read this — QA611", mention_all=True, auto_remind_hours=1, auto_remind_times=3).json()["message"]
    get(f"/chat/rooms/{GRP}/messages", "9012"), get(f"/chat/rooms/{GRP}/messages", "9013")
    read_all(GRP)
    nudge_due(s["message_id"])
    d = doc(s["message_id"])
    ok("when everyone has seen it the nudge ends without ringing anybody", d["auto_remind"]["sent"] == 0 and d["auto_remind"]["next_at"] is None and not any(bells(e, GRP) for e in QA), d.get("auto_remind"))

    later = say(GRP, "9013", "Safe count mismatch — QA611", important=True).json()["message"]
    lid = later["message_id"]
    ok("no nudge unless the sender asks for one", "auto_remind" not in later and info(lid, "9013")["auto_remind"] is None and info(lid, "9013")["can_nudge"] is True)
    r = post(f"/chat/messages/{lid}/nudge", "9013", {"hours": 4, "times": 1})
    nxt = datetime.fromisoformat(((r.json() or {}).get("auto_remind") or {}).get("next_at") or PAST) - datetime.now(UTC)
    ok("the sender sets the nudge afterwards from the seen-by list (4 hours from now)", r.status_code == 200 and timedelta(minutes=238) < nxt < timedelta(minutes=241) and info(lid, "9013")["auto_remind"]["hours"] == 4, r.text)
    who = {e: post(f"/chat/messages/{lid}/nudge", e, {"hours": 1}).status_code for e in ("9011", "9012", "9001")}
    ok("only the sender sets it — not the group admin, a member or an outsider", who == {"9011": 403, "9012": 403, "9001": 403} and doc(lid)["auto_remind"]["hours"] == 4, who)
    ok("no nudge on an ordinary message", post(f"/chat/messages/{p['message_id']}/nudge", "9011", {"hours": 1}).status_code == 403)
    ok("hours beyond 24 are refused", post(f"/chat/messages/{lid}/nudge", "9013", {"hours": 25}).status_code == 422)
    r = post(f"/chat/messages/{lid}/nudge", "9013", {"hours": 0})
    ok("the sender stops it", r.status_code == 200 and r.json()["auto_remind"] is None and doc(lid).get("auto_remind") is None and info(lid, "9013")["auto_remind"] is None, r.text)
    read_all(GRP)
    tick()
    ok("a stopped nudge rings nobody", not any(bells(e, GRP) for e in QA))

    x = say(GRP, "9013", "Deleted before its nudge — QA611", important=True, auto_remind_hours=1).json()["message"]
    post(f"/chat/messages/{x['message_id']}/delete", "9013")
    read_all(GRP)
    tick()
    ok("deleting the message ends its nudge", doc(x["message_id"]).get("auto_remind") is None and not any(bells(e, GRP) for e in QA))

    q = say(GRP, "9013", "Six servers at once — QA611", important=True, auto_remind_hours=1, auto_remind_times=3).json()["message"]
    read_all(GRP)
    db.chat_messages.update_one({"message_id": q["message_id"]}, {"$set": {"auto_remind.next_at": PAST}})
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda e: get("/chat/rooms", e), ["9011", "9012", "9013", "9011", "9012", "9013"]))
    b = bells("9011", GRP, "chat_reminder")
    ok("several servers at the same moment still ring once", doc(q["message_id"])["auto_remind"]["sent"] == 1 and len(b) == 1 and b[0].get("count") == 1, (doc(q["message_id"]).get("auto_remind"), b))
    post(f"/chat/messages/{q['message_id']}/nudge", "9013", {"hours": 0})
    read_all(GRP)

    dmsg = say(dm, "9013", "Call the bank today — QA611", important=True, auto_remind_hours=1).json()["message"]
    read_all(dm)
    nudge_due(dmsg["message_id"])
    ok("one-to-one: the automatic nudge reaches the other person", len(bells("9011", dm, "chat_reminder")) == 1 and doc(dmsg["message_id"])["auto_remind"]["next_at"] is None)
    read_all(dm)
    ok("nothing went to WhatsApp", t.wa() == before, (before, t.wa()))


def at(minutes=0, **kw):
    return (datetime.now(timezone(timedelta(hours=4))) + timedelta(minutes=minutes, **kw)).replace(microsecond=0).isoformat()


def sched(sid):
    return db.chat_scheduled.find_one({"schedule_id": sid}, {"_id": 0}) or {}


def due(sid, when=PAST):
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"send_at": when}})
    return tick()


def in_channel(text):
    rows = [x for x in get(f"/chat/rooms/{CH}/messages", "9013", params={"limit": 100}).json()["messages"] if x["text"] == text]
    for x in rows:
        if (x["message_id"], "9001") not in t.SENT:
            t.SENT.append((x["message_id"], x["sender_id"]))
    return rows


def recurring():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001", "9011"]}})
    before = t.wa()
    T = "Send today's cash sheet before 9 pm — QA611"
    ok("only 'every day' or 'every week' repeats", post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": T, "send_at": at(30), "repeat": "monthly"}).status_code == 400)
    ok("a reader cannot set a repeating notice", post(f"/chat/rooms/{CH}/scheduled", "9013", {"text": T, "send_at": at(30), "repeat": "daily"}).status_code == 403)
    r = post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": T, "send_at": "2027-01-05T21:00:00+04:00", "repeat": "daily"})
    n = (r.json() or {}).get("notice") or {}
    sid = n.get("schedule_id")
    ok("a poster sets a notice for every day at 21:00 UAE", r.status_code == 200 and n.get("repeat") == "daily" and n.get("send_at") == "2027-01-05T17:00:00+00:00", r.text)
    once = post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": "One-off — QA611", "send_at": at(30)}).json()["notice"]
    ok("a notice without a repeat stays a one-off", once.get("repeat") == "" and not once.get("runs"), once)
    post(f"/chat/scheduled/{once['schedule_id']}/cancel", "9001")
    read_all(CH)
    yesterday = (datetime.now(UTC) - timedelta(days=1, minutes=5)).replace(second=0, microsecond=0)
    due(sid, yesterday.strftime("%Y-%m-%dT%H:%M:%S+00:00"))
    d, msgs = sched(sid), in_channel(T)
    ok("at its time it is posted once, from the writer", len(msgs) == 1 and msgs[0]["sender_id"] == "9001" and msgs[0]["message_id"] == f"notice-{sid}-{yesterday:%Y%m%dT%H%M}", [x["message_id"] for x in msgs])
    nxt = datetime.fromisoformat(d.get("send_at") or PAST)
    ok("…then it waits again for the same clock time on the next day to come (missed days are skipped, not sent in a burst)",
       d.get("status") == "waiting" and d.get("runs") == 1 and nxt - yesterday == timedelta(days=2) and nxt > datetime.now(UTC) and d.get("last_message_id") == msgs[0]["message_id"], d)
    ok("the writer still sees it waiting, with its repeat; another poster and a reader see nothing",
       [(x["schedule_id"], x["repeat"], x["runs"]) for x in get(f"/chat/rooms/{CH}/scheduled", "9001").json()["scheduled"]] == [(sid, "daily", 1)]
       and get(f"/chat/rooms/{CH}/scheduled", "9011").json()["scheduled"] == [] and get(f"/chat/rooms/{CH}/scheduled", "9013").json()["scheduled"] == [])
    tick()
    ok("it is not posted again before the next day", len(in_channel(T)) == 1)
    hit = [b["notification_type"] for b in bells("9012", CH)]
    ok("the readers are rung like for any notice", hit == ["chat_message"], hit)
    again = (datetime.now(UTC) - timedelta(minutes=3)).replace(second=0, microsecond=0)
    due(sid, again.strftime("%Y-%m-%dT%H:%M:%S+00:00"))
    d = sched(sid)
    ok("the next day it is posted again (second message), and waits for the day after", len(in_channel(T)) == 2 and d.get("runs") == 2
       and datetime.fromisoformat(d["send_at"]) - again == timedelta(days=1), d)
    ok("another poster cannot change or stop it", post(f"/chat/scheduled/{sid}", "9011", {"text": "x", "send_at": at(30), "repeat": "daily"}).status_code == 404
       and post(f"/chat/scheduled/{sid}/cancel", "9011").status_code == 404)

    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"status": "sending", "claimed_at": ago(minutes=6), "send_at": again.strftime("%Y-%m-%dT%H:%M:%S+00:00")}})
    tick()
    d = sched(sid)
    ok("a restart between posting and moving on does not post the same day twice", len(in_channel(T)) == 2 and d.get("status") == "waiting" and datetime.fromisoformat(d["send_at"]) > datetime.now(UTC), d)

    W = "Weekly stock audit tomorrow — QA611"
    r = post(f"/chat/scheduled/{sid}", "9001", {"text": W, "send_at": at(days=3), "repeat": "weekly", "important": True, "auto_remind_hours": 2, "auto_remind_times": 3})
    n = r.json().get("notice") or {}
    ok("the writer changes it to every week, Important, with an automatic nudge", r.status_code == 200 and (n.get("repeat"), n.get("important"), n.get("auto_remind_hours"), n.get("auto_remind_times")) == ("weekly", True, 2, 3), r.text)
    long_ago = (datetime.now(UTC) - timedelta(days=20, minutes=7)).replace(second=0, microsecond=0)
    read_all(CH)
    due(sid, long_ago.strftime("%Y-%m-%dT%H:%M:%S+00:00"))
    d, msgs = sched(sid), in_channel(W)
    nxt = datetime.fromisoformat(d.get("send_at") or PAST)
    ok("weekly: posted once, then the same weekday and time in the coming week", len(msgs) == 1 and d.get("status") == "waiting" and nxt.weekday() == long_ago.weekday()
       and (nxt.hour, nxt.minute) == (long_ago.hour, long_ago.minute) and timedelta(0) < nxt - datetime.now(UTC) <= timedelta(days=7), d)
    ar = (doc(msgs[0]["message_id"]).get("auto_remind") or {}) if msgs else {}
    ok("the posted notice carries the automatic nudge the writer chose", msgs and msgs[0]["important"] is True and (ar.get("hours"), ar.get("times"), ar.get("sent")) == (2, 3, 0), ar)
    if msgs:
        post(f"/chat/messages/{msgs[0]['message_id']}/nudge", "9001", {"hours": 0})
    ok("the writer stops the repeating notice (kept as cancelled)", post(f"/chat/scheduled/{sid}/cancel", "9001").status_code == 200 and sched(sid).get("status") == "cancelled")
    due(sid)
    ok("a stopped notice is never posted again", len(in_channel(W)) == 1 and get(f"/chat/rooms/{CH}/scheduled", "9001").json()["scheduled"] == [])

    F = "Daily notice from a former poster — QA611"
    f = post(f"/chat/rooms/{CH}/scheduled", "9011", {"text": F, "send_at": at(30), "repeat": "daily"}).json()["notice"]["schedule_id"]
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
    read_all(CH)
    due(f)
    b = bells("9011", CH, "chat_notice_failed")
    ok("a repeating notice whose writer is no longer a poster stops; the writer is told", not in_channel(F) and sched(f).get("status") == "failed" and len(b) == 1, (sched(f), b))
    ok("nothing went to WhatsApp", t.wa() == before, (before, t.wa()))
    read_all(CH)


def tpl(e, **kw):
    r = post(f"/chat/rooms/{CH}/templates", e, kw)
    if r.status_code == 200:
        TPL.append(r.json()["template"]["template_id"])
    return r


def listed(e):
    r = get(f"/chat/rooms/{CH}/templates", e)
    return r.json() if r.status_code == 200 else {"templates": [], "status": r.status_code}


def templates():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001", "9011"]}})
    mine_before = {x["template_id"] for x in listed("9001")["templates"]}
    ok("a reader has no saved wordings", get(f"/chat/rooms/{CH}/templates", "9013").status_code == 403 and tpl("9013", title="x", text="y").status_code == 403)
    ok("saved wordings are for channels only", get(f"/chat/rooms/{GRP}/templates", "9011").status_code == 403)
    a = tpl("9001", title="Stock audit — QA611", text="Stock audit tomorrow at 9 am. Count sheets ready by 8:30.", important=True)
    ok("a poster saves a wording for himself (the default)", a.status_code == 200 and a.json()["template"]["scope"] == "mine" and a.json()["template"]["important"] is True, a.text)
    c = tpl("9001", title="Cash sheet — QA611", text="Send today's cash sheet before 9 pm.", scope="channel")
    k = tpl("9001", title="Public holiday — QA611", text="Stores are closed on the public holiday.", scope="company")
    ok("…one for the channel's posters and, as an admin, one on the company list", c.status_code == 200 and k.status_code == 200 and k.json()["template"]["scope"] == "company", (c.text, k.text))
    ida, idc, idk = (x.json()["template"]["template_id"] for x in (a, c, k))
    me = listed("9001")
    new = [x for x in me["templates"] if x["template_id"] not in mine_before]
    ok("the admin poster sees all three, each one his to change", me["can_company"] is True and [(x["scope"], x["can_edit"]) for x in new] == [("mine", True), ("channel", True), ("company", True)], new)
    ok("a wording carries its name, text and Important mark — nothing about people", all(set(x) == {"template_id", "scope", "title", "text", "important", "can_edit"} for x in new))
    other = {x["template_id"]: x for x in listed("9011")["templates"]}
    ok("another poster sees the channel's and the company's — not the first poster's own", ida not in other and other.get(idc, {}).get("can_edit") is True and other.get(idk, {}).get("can_edit") is False
       and listed("9011")["can_company"] is False, list(other.values())[:3])
    own = tpl("9011", title="My opening note — QA611", text="Good morning team.")
    ok("his own wording stays his own", own.status_code == 200 and own.json()["template"]["template_id"] not in {x["template_id"] for x in listed("9001")["templates"]})
    ok("a poster who is not HR / admin cannot add to the company list", tpl("9011", title="x", text="y", scope="company").status_code == 403)
    ok("an unknown list or an empty name is refused", tpl("9011", title="x", text="y", scope="everyone").status_code == 400 and tpl("9011", title="   ", text="y").status_code in (400, 422))
    r = post(f"/chat/templates/{idc}", "9011", {"title": "Cash sheet — QA611", "text": "Send today's cash sheet before 8 pm.", "important": True})
    row = next((x for x in listed("9001")["templates"] if x["template_id"] == idc), {})
    ok("any poster of the channel changes a channel wording — for everybody", r.status_code == 200 and row.get("text", "").endswith("8 pm.") and row.get("important") is True and row.get("scope") == "channel", row)
    codes = [post(f"/chat/templates/{ida}", "9011", {"title": "x", "text": "y"}).status_code, post(f"/chat/templates/{ida}/remove", "9011").status_code,
             post(f"/chat/templates/{idk}", "9011", {"title": "x", "text": "y"}).status_code, post(f"/chat/templates/{idk}/remove", "9011").status_code,
             post(f"/chat/templates/{idc}", "9013", {"title": "x", "text": "y"}).status_code, post(f"/chat/templates/{idc}/remove", "9013").status_code]
    ok("another person's own wording cannot be found; the company list and the channel's are closed to those without the right", codes == [404, 404, 403, 403, 403, 403], codes)
    r = post(f"/chat/templates/{idk}", "9001", {"title": "Public holiday — QA611", "text": "Stores are closed on Thursday.", "scope": "mine"})
    ok("the admin changes a company wording; it stays on the company list", r.status_code == 200 and (db.chat_templates.find_one({"template_id": idk}) or {}).get("scope") == "company"
       and other and next(x for x in listed("9011")["templates"] if x["template_id"] == idk)["text"].endswith("Thursday."))
    r = post(f"/chat/templates/{idc}/remove", "9011")
    kept = db.chat_templates.find_one({"template_id": idc}) or {}
    ok("removing hides the wording for everyone and erases nothing", r.status_code == 200 and idc not in {x["template_id"] for x in listed("9001")["templates"]} and kept.get("deleted") is True and kept.get("text"), kept)
    ok("a removed wording cannot be changed", post(f"/chat/templates/{idc}", "9001", {"title": "x", "text": "y"}).status_code == 404)
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
    ok("someone who is no longer a poster loses the saved wordings", get(f"/chat/rooms/{CH}/templates", "9011").status_code == 403)
    for i, e in ((ida, "9001"), (idk, "9001")):
        post(f"/chat/templates/{i}/remove", e)
    ok("the owner removes his own and the admin the company one", {x["template_id"] for x in listed("9001")["templates"]} == mine_before)


if __name__ == "__main__":
    t.fixtures(False)
    dm = post("/chat/rooms/dm", "9011", {"colleague_id": "9013"}).json()["room_id"]
    read_all(dm)
    try:
        for fn, args in ((seen_important, (dm,)), (auto_nudge, (dm,)), (recurring, ()), (templates, ())):
            try:
                fn(*args)
            except Exception as e:  # noqa: BLE001
                ok(f"{fn.__name__} ran to the end", False, repr(e))
    finally:
        for mid, e in t.SENT:
            post(f"/chat/messages/{mid}/delete", e)
        now = datetime.now(UTC).isoformat()
        db.chat_scheduled.update_many({"room_id": CH, "status": {"$in": ["waiting", "sending"]}}, {"$set": {"status": "cancelled", "cancelled_at": now}})
        db.chat_templates.update_many({"template_id": {"$in": TPL}, "deleted": {"$ne": True}}, {"$set": {"deleted": True, "deleted_at": now, "deleted_by": "qa611"}})
        db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
        t.fixtures(True)
        db.notifications.update_many({"reference_type": "chat", "recipient_employee_id": {"$in": QA}, "is_read": False}, {"$set": {"is_read": True}})
    print(f"\n{'ALL PASSED' if not t.FAILS else str(len(t.FAILS)) + ' FAILED'}")
    for f in t.FAILS:
        print("  -", f)
    sys.exit(1 if t.FAILS else 0)
