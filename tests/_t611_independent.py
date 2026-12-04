"""Independent angles for pt.611 — seen-by + remind + nudge + repeating notices + saved wordings.
Goes beyond /app/tests/t611_seen_nudge_repeat_templates.py:
  (a) saved-wordings IDOR: channel wording cannot be edited/removed by readers; a 'mine' wording of 9001
      is 404 for 9011 on edit AND remove and never appears in 9011's list; scope in edit body never moves
      a wording to another list; a company wording can be edited by 9001 (admin), not by 9011.
  (b) /nudge on a soft-deleted message → 403; /nudge by the sender on an @all message works and /info
      shows auto_remind only to the sender.
  (c) a repeating notice edited back to repeat '' behaves as a one-off: after due it ends 'sent',
      message_id exactly notice-<schedule_id>, not re-queued.
  (d) a weekly notice whose send_at is 3 weeks in the past posts exactly ONE message; new send_at is in
      the future, same weekday and HH:MM (UTC) as before.
  (e) a daily repeating @all notice rings readers with a chat_mention bell.
  (f) exactly-once for one repeating occurrence under 6 parallel GET /api/chat/rooms.
  (g) reminder gap: after a manual remind, /info remind_again_at − reminded_at == 3600 s and a second
      POST /remind → 429 containing 'one hour'.
  (h) zero new rows in whatsapp_send_log + whatsapp_retry_queue over the whole run.
QA accounts 9001 / 9011 / 9012 / 9013 only; fixture chats qa608-*; everything restored."""
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t608_chat_mentions_privacy as t  # noqa: E402

BASE, PW, db, QA, GRP, CH = t.BASE, t.PW, t.db, t.QA, t.GRP, t.CH
ok, get, post, say, bells, wa = t.ok, t.get, t.post, t.say, t.bells, t.wa
UTC = timezone.utc
PAST = "2026-01-01T00:00:00+00:00"
TPL = []


def ago_iso(**kw):
    return (datetime.now(UTC) - timedelta(**kw)).isoformat()


def tick():
    return get("/chat/rooms", "9013")


def doc(mid):
    return db.chat_messages.find_one({"message_id": mid}, {"_id": 0}) or {}


def sched(sid):
    return db.chat_scheduled.find_one({"schedule_id": sid}, {"_id": 0}) or {}


def due(sid, when=PAST):
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"send_at": when}})
    return tick()


def tpl(e, **kw):
    r = post(f"/chat/rooms/{CH}/templates", e, kw)
    if r.status_code == 200:
        TPL.append(r.json()["template"]["template_id"])
    return r


def listed_ids(e):
    r = get(f"/chat/rooms/{CH}/templates", e)
    if r.status_code != 200:
        return set()
    return {x["template_id"] for x in r.json().get("templates", [])}


def in_channel(text):
    rows = get(f"/chat/rooms/{CH}/messages", "9013", params={"limit": 100}).json()["messages"]
    return [x for x in rows if x["text"] == text]


# ---------- (a) saved-wordings IDOR ----------
def wordings_idor():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001", "9011"]}})
    # Create a 'mine' wording by 9001, a 'channel' wording by 9001, a 'company' wording by 9001 (admin)
    mine1 = tpl("9001", title="MINE 9001 — QA611I", text="private note of 9001")
    chan = tpl("9001", title="CHAN — QA611I", text="channel wording", scope="channel")   # (main agent) the check below needs a real channel wording — it was created without a scope, i.e. as 'mine'
    comp = tpl("9001", title="COMP — QA611I", text="company wording", scope="company")
    ok("fixtures: mine/chan/company wordings all created", mine1.status_code == 200 and chan.status_code == 200 and comp.status_code == 200,
       (mine1.status_code, chan.status_code, comp.status_code))
    if not (mine1.status_code == 200 and chan.status_code == 200 and comp.status_code == 200):
        return
    id_mine, id_chan, id_comp = mine1.json()["template"]["template_id"], chan.json()["template"]["template_id"], comp.json()["template"]["template_id"]

    # Readers (9012, 9013) cannot list, edit, or remove channel/company/mine wordings
    for reader in ("9012", "9013"):
        ok(f"a reader ({reader}) cannot list channel wordings",
           get(f"/chat/rooms/{CH}/templates", reader).status_code == 403)
        for label, i in (("chan", id_chan), ("comp", id_comp), ("mine", id_mine)):
            e = post(f"/chat/templates/{i}", reader, {"title": "x", "text": "y"}).status_code
            r = post(f"/chat/templates/{i}/remove", reader).status_code
            # 403 for channel (visible to posters only); 404 for mine/company (invisible to reader) both are acceptable
            ok(f"reader {reader} blocked from editing {label} wording", e in (403, 404), e)
            ok(f"reader {reader} blocked from removing {label} wording", r in (403, 404), r)

    # 'mine' of 9001 must be invisible AND 404 for 9011 (another poster)
    ids_9011 = listed_ids("9011")
    ok("another poster 9011 does not see 9001's 'mine' wording", id_mine not in ids_9011, ids_9011)
    ok("9011 cannot edit 9001's 'mine' wording (404)",
       post(f"/chat/templates/{id_mine}", "9011", {"title": "x", "text": "y"}).status_code == 404)
    ok("9011 cannot remove 9001's 'mine' wording (404)",
       post(f"/chat/templates/{id_mine}/remove", "9011").status_code == 404)

    # Editing with a different scope in the body should NOT move a wording to another list
    r = post(f"/chat/templates/{id_chan}", "9001", {"title": "CHAN — QA611I v2", "text": "channel v2", "scope": "mine"})
    row = db.chat_templates.find_one({"template_id": id_chan}, {"_id": 0}) or {}
    ok("edit body with scope='mine' does NOT move a channel wording to the mine list",
       r.status_code == 200 and row.get("scope") == "channel", (r.status_code, row.get("scope")))
    r = post(f"/chat/templates/{id_comp}", "9001", {"title": "COMP v2 — QA611I", "text": "co v2", "scope": "channel"})
    row = db.chat_templates.find_one({"template_id": id_comp}, {"_id": 0}) or {}
    ok("edit body with scope='channel' does NOT move a company wording to the channel list",
       r.status_code == 200 and row.get("scope") == "company", (r.status_code, row.get("scope")))

    # Company wording: 9001 (admin) can edit; 9011 (non-admin poster) cannot
    r = post(f"/chat/templates/{id_comp}", "9001", {"title": "COMP v3 — QA611I", "text": "co v3"})
    row = db.chat_templates.find_one({"template_id": id_comp}, {"_id": 0}) or {}
    ok("admin 9001 can edit a company wording", r.status_code == 200 and row.get("text") == "co v3", (r.status_code, row.get("text")))
    r2 = post(f"/chat/templates/{id_comp}", "9011", {"title": "x", "text": "y"})
    ok("non-admin poster 9011 cannot edit a company wording (403)", r2.status_code == 403, r2.status_code)
    r3 = post(f"/chat/templates/{id_comp}/remove", "9011")
    ok("non-admin poster 9011 cannot remove a company wording (403)", r3.status_code == 403, r3.status_code)


# ---------- (b) /nudge on soft-deleted / sender on @all + /info privacy ----------
def nudge_edges():
    # soft-deleted message: /nudge → 403 (non-existent / not the sender's)
    m = say(GRP, "9013", "nudge-then-delete — QA611I", important=True, auto_remind_hours=1).json()["message"]
    post(f"/chat/messages/{m['message_id']}/delete", "9013")
    r = post(f"/chat/messages/{m['message_id']}/nudge", "9013", {"hours": 2})
    ok("/nudge on a soft-deleted message is 403", r.status_code == 403, (r.status_code, r.text[:200]))

    # sender on @all can set a nudge; /info shows auto_remind only to sender
    a = say(GRP, "9011", "@all submit the till tally — QA611I", mention_all=True).json()["message"]
    aid = a["message_id"]
    r = post(f"/chat/messages/{aid}/nudge", "9011", {"hours": 3, "times": 3})
    body = r.json() if r.status_code == 200 else {}
    ok("sender sets a nudge on an @all message",
       r.status_code == 200 and (body.get("auto_remind") or {}).get("hours") == 3
       and (body.get("auto_remind") or {}).get("times") == 3, (r.status_code, r.text[:200]))
    info_sender = get(f"/chat/messages/{aid}/info", "9011").json()
    info_other = get(f"/chat/messages/{aid}/info", "9012").json()
    ok("sender's /info exposes auto_remind; a member's /info keeps it hidden",
       (info_sender.get("auto_remind") or {}).get("hours") == 3 and info_other.get("auto_remind") is None,
       (info_sender.get("auto_remind"), info_other.get("auto_remind")))
    # cleanup: stop + soft-delete
    post(f"/chat/messages/{aid}/nudge", "9011", {"hours": 0})
    post(f"/chat/messages/{aid}/delete", "9011")


# ---------- (c) repeating notice edited back to one-off ----------
def repeat_to_oneoff():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
    T = "edited-to-oneoff — QA611I"
    r = post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": T, "send_at": "2027-02-01T21:00:00+04:00", "repeat": "daily"})
    sid = (r.json() or {}).get("notice", {}).get("schedule_id")
    ok("daily notice created", r.status_code == 200 and sid, r.text[:200])
    if not sid:
        return
    # Edit back to repeat ''
    r2 = post(f"/chat/scheduled/{sid}", "9001", {"text": T, "send_at": "2027-02-02T21:00:00+04:00", "repeat": ""})
    ok("notice edited to repeat='' (one-off)",
       r2.status_code == 200 and (r2.json().get("notice") or {}).get("repeat") == "", r2.text[:200])
    due(sid)
    tick()
    d = sched(sid)
    msgs = in_channel(T)
    ok("one-off: exactly one message posted, status='sent', not re-queued",
       len(msgs) == 1 and d.get("status") == "sent", (len(msgs), d.get("status")))
    ok("one-off: message_id exactly notice-<schedule_id> (no timestamp suffix)",
       msgs and msgs[0]["message_id"] == f"notice-{sid}", msgs[0]["message_id"] if msgs else None)
    # cleanup
    for x in msgs:
        post(f"/chat/messages/{x['message_id']}/delete", "9001")
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"status": "cancelled"}})


# ---------- (d) weekly notice 3 weeks in the past ----------
def weekly_catchup():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
    T = "weekly 3wk past — QA611I"
    # Start well in the future
    r = post(f"/chat/rooms/{CH}/scheduled", "9001", {"text": T, "send_at": "2027-05-04T09:00:00+00:00", "repeat": "weekly"})
    sid = (r.json() or {}).get("notice", {}).get("schedule_id")
    ok("weekly notice created", r.status_code == 200 and sid, r.text[:200])
    if not sid:
        return
    three_weeks = (datetime.now(UTC) - timedelta(days=21, minutes=3)).replace(second=0, microsecond=0)
    due(sid, three_weeks.strftime("%Y-%m-%dT%H:%M:%S+00:00"))
    d = sched(sid)
    msgs = in_channel(T)
    nxt_iso = d.get("send_at") or PAST
    nxt = datetime.fromisoformat(nxt_iso)
    ok("weekly 3 weeks late: exactly ONE message posted (missed runs skipped)",
       len(msgs) == 1, (len(msgs), [x['message_id'] for x in msgs]))
    ok("weekly catch-up: new send_at is in the future, same weekday & HH:MM (UTC)",
       d.get("status") == "waiting" and nxt > datetime.now(UTC)
       and nxt.weekday() == three_weeks.weekday() and (nxt.hour, nxt.minute) == (three_weeks.hour, three_weeks.minute),
       (nxt_iso, three_weeks.isoformat()))
    # cleanup
    for x in msgs:
        post(f"/chat/messages/{x['message_id']}/delete", "9001")
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"status": "cancelled"}})


# ---------- (e) daily repeating @all notice rings chat_mention ----------
def daily_all_bell():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
    T = "daily @all audit — QA611I"
    r = post(f"/chat/rooms/{CH}/scheduled", "9001",
             {"text": T, "send_at": "2027-05-04T09:00:00+00:00", "repeat": "daily", "mention_all": True})
    sid = (r.json() or {}).get("notice", {}).get("schedule_id")
    ok("daily @all notice created", r.status_code == 200 and sid, r.text[:200])
    if not sid:
        return
    # Clear existing bells for QA on CH
    db.notifications.update_many({"reference_type": "chat", "reference_id": CH, "is_read": False}, {"$set": {"is_read": True}})
    due(sid, (datetime.now(UTC) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S+00:00"))
    msgs = in_channel(T)
    ok("daily @all: message posted", len(msgs) == 1, [x['message_id'] for x in msgs])
    mid = msgs[0]["message_id"] if msgs else None
    mdoc = doc(mid) if mid else {}
    ok("posted scheduled @all message carries mention_all=True in storage",
       bool(mdoc.get("mention_all")), (mid, mdoc.get("mention_all"), mdoc.get("sender_id")))
    # A reader who has not opened the channel yet must hold a chat_mention bell (not chat_message).
    # (main agent) 9013 cannot be used here: in_channel() above reads the channel as 9013, which clears 9013's bells.
    b13 = bells("9012", CH)
    types = [x["notification_type"] for x in b13]
    ok("daily @all notice rings readers with chat_mention bell",
       "chat_mention" in types, types)
    # cleanup
    for x in msgs:
        post(f"/chat/messages/{x['message_id']}/delete", "9001")
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"status": "cancelled"}})


# ---------- (f) exactly-once under 6 parallel GET /chat/rooms ----------
def exactly_once_parallel():
    db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
    T = "parallel occurrence — QA611I"
    r = post(f"/chat/rooms/{CH}/scheduled", "9001",
             {"text": T, "send_at": "2027-07-07T07:00:00+00:00", "repeat": "daily"})
    sid = (r.json() or {}).get("notice", {}).get("schedule_id")
    ok("parallel notice created", r.status_code == 200 and sid, r.text[:200])
    if not sid:
        return
    past = (datetime.now(UTC) - timedelta(minutes=4)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"send_at": past, "status": "waiting", "claimed_at": None}})
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda e: get("/chat/rooms", e), ["9011", "9012", "9013", "9001", "9011", "9013"]))
    msgs = in_channel(T)
    ok("6 parallel ticks: exactly ONE message posted for one occurrence",
       len(msgs) == 1, [x['message_id'] for x in msgs])
    d = sched(sid)
    ok("after parallel: schedule back to waiting, next send_at in the future",
       d.get("status") == "waiting" and datetime.fromisoformat(d.get("send_at") or PAST) > datetime.now(UTC),
       (d.get("status"), d.get("send_at")))
    # cleanup
    for x in msgs:
        post(f"/chat/messages/{x['message_id']}/delete", "9001")
    db.chat_scheduled.update_one({"schedule_id": sid}, {"$set": {"status": "cancelled"}})


# ---------- (g) reminder gap (1 hour) + 429 ----------
def remind_cooldown():
    m = say(GRP, "9013", "cooldown check — QA611I", important=True).json()["message"]
    mid = m["message_id"]
    # Make 9011 not seen (default) and 9012 seen so remind=1
    get(f"/chat/rooms/{GRP}/messages", "9012")
    r1 = post(f"/chat/messages/{mid}/remind", "9013")
    ok("first manual remind succeeds", r1.status_code == 200 and r1.json().get("reminded") >= 1, r1.text[:200])
    info1 = get(f"/chat/messages/{mid}/info", "9013").json()
    try:
        gap = (datetime.fromisoformat(info1["remind_again_at"]) - datetime.fromisoformat(info1["reminded_at"])).total_seconds()
    except Exception as e:  # noqa: BLE001
        gap = -1
        ok("/info includes reminded_at + remind_again_at", False, repr(e) + " " + str(info1)[:200])
    ok("remind_again_at − reminded_at == 3600 s (one hour)", gap == 3600, gap)
    r2 = post(f"/chat/messages/{mid}/remind", "9013")
    body = r2.json() if r2.headers.get("content-type", "").startswith("application/json") else {}
    ok("second remind within the hour → 429 and detail mentions 'one hour'",
       r2.status_code == 429 and "one hour" in (body.get("detail") or ""), (r2.status_code, body))
    # cleanup
    post(f"/chat/messages/{mid}/delete", "9013")


if __name__ == "__main__":
    before_wa = wa()
    t.fixtures(False)
    try:
        for fn in (wordings_idor, nudge_edges, repeat_to_oneoff, weekly_catchup, daily_all_bell, exactly_once_parallel, remind_cooldown):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                ok(f"{fn.__name__} ran to the end", False, repr(e))
        ok("(h) nothing new in whatsapp_send_log + whatsapp_retry_queue over the run", wa() == before_wa, (before_wa, wa()))
    finally:
        for mid, e in t.SENT:
            post(f"/chat/messages/{mid}/delete", e)
        now = datetime.now(UTC).isoformat()
        db.chat_scheduled.update_many(
            {"room_id": CH, "status": {"$in": ["waiting", "sending"]}},
            {"$set": {"status": "cancelled", "cancelled_at": now}},
        )
        db.chat_templates.update_many(
            {"template_id": {"$in": TPL}, "deleted": {"$ne": True}},
            {"$set": {"deleted": True, "deleted_at": now, "deleted_by": "qa611i"}},
        )
        db.chat_rooms.update_one({"room_id": CH}, {"$set": {"posters": ["9001"]}})
        t.fixtures(True)
        db.notifications.update_many(
            {"reference_type": "chat", "recipient_employee_id": {"$in": QA}, "is_read": False},
            {"$set": {"is_read": True}},
        )
    print(f"\n{'ALL PASSED' if not t.FAILS else str(len(t.FAILS)) + ' FAILED'} (total {len(t.FAILS)} failed)")
    for f in t.FAILS:
        print("  -", f)
    sys.exit(1 if t.FAILS else 0)
