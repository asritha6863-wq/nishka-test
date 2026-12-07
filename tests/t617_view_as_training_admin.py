"""pt.617 — View As Staff (Super Admin / 007, view only) · Training Access (Permission Center) · Download Log · Training Status.
QA accounts only: 9001 (Super Admin) views as 9013 (staff) / 9012 (director); 9011 (manager) is the one who may NOT. Real staff are
never viewed, added or messaged. Nothing is deleted: the three fixture tickets TKT-QA617-UP / -PEND / -WAIT (requester 9013) are
re-used and closed at the end, 9013 is taken off the added training list again, the view-as rows stay in the Security Log (audit).
Run:  python3 /app/tests/t617_view_as_training_admin.py   (HTTP + in-process, ~90 s; one suite at a time)."""
import asyncio
import sys
import time
from datetime import datetime, timedelta, timezone

import jwt
import requests
from dotenv import dotenv_values
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")
env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"] + "/api"
PWD = env["QA_ADMIN_PASSWORD"]
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
OK = []
UAE = timedelta(hours=4)
TODAY = (datetime.now(timezone.utc) + UAE).date()
MONTH = TODAY.strftime("%Y-%m")
FAR = "2031-03-15"   # a training day nobody else uses — its reminder is sent in-process for exactly this date
UP, PEND, WAIT = "TKT-QA617-UP", "TKT-QA617-PEND", "TKT-QA617-WAIT"


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:400]}"), flush=True)


def login(eid):
    r = requests.post(f"{BASE}/login", json={"employee_id": eid, "password": PWD}, timeout=30)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def get(path, h, **params):
    return requests.get(BASE + path, headers=h, params=params or None, timeout=90)


def post(path, h, body=None):
    return requests.post(BASE + path, headers=h, json=body or {}, timeout=60)


def js(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"_text": r.text[:200]}


def start(h, eid, surface="app", reason="QA617 automatic test"):   # pt.619 — a view needs a reason
    return post("/view-as/start", h, {"employee_id": eid, "surface": surface, "reason": reason})


# ── fixtures ──────────────────────────────────────────────────────────
def fixture(tid, title, status, plan=None):
    tr = {"planner_id": "9012", "planner_name": "QA-DIRECTOR (TEST)", "planner_department": "Retail Sales", "mode": "keep", "note": "", "escalated_by": "9011",
          "escalated_by_name": "QA-MANAGER (TEST)", "escalated_at": (datetime.now(timezone.utc) - timedelta(days=4)).isoformat(),
          "loop": [{"employee_id": "9013", "name": "QA-STAFF (TEST)", "role": "Raised the ticket"}, {"employee_id": "9011", "name": "QA-MANAGER (TEST)", "role": "Handler"}],
          "loop_ids": ["9013", "9011"]}
    if plan:
        tr.update({"plan": {**plan, "trainer": None, "note": "QA617 status page check", "staff": [{"employee_id": "9013", "name": "QA-STAFF (TEST)"}], "by": "9012", "by_name": "QA-DIRECTOR (TEST)"}, "staff_ids": ["9013"]})
    now = datetime.now(timezone.utc)
    db.tickets.replace_one({"ticket_id": tid}, {"ticket_id": tid, "ticket_number": tid, "title": title, "description": "QA617 fixture", "category": "hr_admin", "type_code": "HR007",
                                                "type_name": "Training request", "status": status, "priority": "medium", "store_id": "AL QUOZ", "store_name": "AL QUOZ", "created_by": "9013",
                                                "created_by_name": "QA-STAFF (TEST)", "assigned_to": "9011", "assigned_to_name": "QA-MANAGER (TEST)", "created_at": now, "updated_at": now, "training": tr}, upsert=True)


def fixtures(on=True):
    if not on:
        db.tickets.update_many({"ticket_id": {"$in": [UP, PEND, WAIT]}}, {"$set": {"status": "closed"}, "$unset": {"training.reminded": "", "training.reminder_log": ""}})
        return
    fixture(UP, "QA617 upcoming training", "in_progress", {"date": FAR, "start": "10:00", "end": "12:00", "place": "QA Room 617", "at": "2031-03-01T08:00:00+00:00"})
    fixture(PEND, "QA617 attendance not marked", "in_progress", {"date": (TODAY - timedelta(days=1)).isoformat(), "start": "09:00", "end": "10:00", "place": "QA Room 617",
                                                                 "at": (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()})
    fixture(WAIT, "QA617 waiting for a plan", "assigned")


# ── in-process pieces ─────────────────────────────────────────────────
async def unit():
    from database import db as adb
    from helpers import db_guard, view_as
    from routes import ticket_training as TT
    from routes import ticket_training_admin as TA
    from routes import whatsapp_service

    # nothing is written and nothing is sent while a request is answered for a viewer
    col = adb["tmp_qa617"]
    await col.update_one({"k": "base"}, {"$set": {"n": 1}}, upsert=True)
    tok = db_guard.VIEW_ONLY.set({"vid": "x", "until": time.monotonic() + 60})
    try:
        r1 = await col.insert_one({"k": "ghost"})
        r2 = await col.update_one({"k": "base"}, {"$set": {"n": 99}})
        r3 = await col.find_one_and_update({"k": "base"}, {"$set": {"n": 98}})
        r4 = await col.delete_one({"k": "base"})   # one QA temp record, and the guard answers "nothing deleted"
        await col.update_many({"k": "base"}, {"$set": {"n": 97}})
        seen = await col.find_one({"k": "base"}, {"_id": 0})
        wa = await whatsapp_service.send_whatsapp_text("+971500000000", "QA617 must never leave")
        check("view only: reads still work", seen == {"k": "base", "n": 1}, seen)
        check("view only: insert writes nothing", r1.inserted_id is None and await col.count_documents({"k": "ghost"}) == 0)
        check("view only: update / delete change nothing", r2.modified_count == 0 and r3 is None and r4.deleted_count == 0)
        check("view only: WhatsApp is not sent", wa.get("suppressed") is True and wa.get("success") is False, wa)
        check("view only: helper says a view is on", view_as.viewing() is not None)
    finally:
        db_guard.VIEW_ONLY.reset(tok)
    check("view only: the record is untouched afterwards", (await col.find_one({"k": "base"}, {"_id": 0})) == {"k": "base", "n": 1})
    tok = db_guard.VIEW_ONLY.set({"vid": "x", "until": time.monotonic() - 1})   # a job left behind is an ordinary job after the time limit
    try:
        await col.update_one({"k": "base"}, {"$set": {"n": 2}})
        check("view only: ends by itself for a job left running", (await col.find_one({"k": "base"}))["n"] == 2 and view_as.viewing() is None)
    finally:
        db_guard.VIEW_ONLY.reset(tok)
    await col.update_one({"k": "base"}, {"$set": {"n": 1}})
    check("ordinary code writes as before", (await col.find_one({"k": "base"}))["n"] == 1)

    # the two day-before reminders of a training, in words
    def at(day, hour, minute=0):   # UAE clock → UTC
        y, m, d = (int(x) for x in day.split("-"))
        return datetime(y, m, d, hour, minute, tzinfo=timezone.utc) - UAE
    tr = {"plan": {"date": "2031-06-10", "at": "2031-06-01T05:00:00+00:00"}, "reminded": []}
    st = lambda now, t=tr: [r["state"] for r in TA.reminders(t, now)]   # noqa: E731
    check("reminders: both still to come two days before", st(at("2031-06-08", 9)) == ["scheduled", "scheduled"], st(at("2031-06-08", 9)))
    check("reminders: 10:00 is going out, 18:00 to come", st(at("2031-06-09", 10, 1)) == ["due", "scheduled"], st(at("2031-06-09", 10, 1)))
    check("reminders: a 10:00 that never went is 'missed' after 18:00", st(at("2031-06-09", 18, 5)) == ["missed", "due"], st(at("2031-06-09", 18, 5)))
    sent = {**tr, "reminded": ["2031-06-10:am"], "reminder_log": {"2031-06-10:am": {"at": "2031-06-09T06:00:30+00:00", "told": 5}}}
    rows = TA.reminders(sent, at("2031-06-09", 12))
    check("reminders: sent — with the time and how many were told", rows[0]["state"] == "sent" and rows[0]["told"] == 5 and rows[0]["sent_at"].startswith("2031-06-09T06:00:30") and rows[1]["state"] == "scheduled", rows)
    old = {**tr, "reminded": ["2031-06-10:pm"]}   # sent before the log existed: still shown as sent, at its slot time
    check("reminders: an older one without a log is still 'sent'", TA.reminders(old, at("2031-06-10", 9))[1]["state"] == "sent" and TA.reminders(old, at("2031-06-10", 9))[1]["told"] is None)
    late = {"plan": {"date": "2031-06-10", "at": at("2031-06-09", 12).isoformat()}, "reminded": []}
    check("reminders: planned after 10:00 the day before → that one is 'skipped'", st(at("2031-06-09", 13), late) == ["skipped", "scheduled"], st(at("2031-06-09", 13), late))

    # the real reminder run writes down when it went and to how many (WhatsApp faked; only the QA fixture is on that day)
    sent_to = []

    async def fake(mobile, text, **kw):
        sent_to.append(mobile)
        return {"success": True}
    real = whatsapp_service.send_whatsapp_text
    whatsapp_service.send_whatsapp_text = fake
    try:
        await adb.tickets.update_one({"ticket_id": UP}, {"$unset": {"training.reminded": "", "training.reminder_log": ""}})
        others = await adb.tickets.count_documents({"training.plan.date": FAR, "ticket_id": {"$ne": UP}})
        check("fixture day is used by nobody else", others == 0, others)
        if others == 0:
            told = await TT.send_reminders(at("2031-03-14", 10, 5))
            t = await adb.tickets.find_one({"ticket_id": UP}, {"_id": 0, "training": 1})
            log = (t["training"].get("reminder_log") or {}).get(f"{FAR}:am") or {}
            check("reminder run: the 10:00 reminder is written on the ticket", t["training"].get("reminded") == [f"{FAR}:am"] and log.get("told") == told == 2 and log.get("at"), (told, t["training"].get("reminded"), log))
            again = await TT.send_reminders(at("2031-03-14", 10, 20))
            check("reminder run: not sent twice", again == 0, again)
    finally:
        whatsapp_service.send_whatsapp_text = real
    check("reminder clock stamp exists on the module", hasattr(TT, "LAST_TICK"))


# ── HTTP ──────────────────────────────────────────────────────────────
def view_as_tests(A, M, S):
    check("access: Super Admin may view as", js(get("/view-as/access", A)).get("allowed") is True)
    check("access: manager / staff may not", js(get("/view-as/access", M)).get("allowed") is False and js(get("/view-as/access", S)).get("allowed") is False)
    ppl = js(get("/view-as/people", A, q="QA")).get("people") or []
    ids = {p["employee_id"] for p in ppl}
    check("people: a QA admin only finds QA accounts, never himself", {"9011", "9012", "9013"} <= ids and "9001" not in ids and all(i.startswith("90") for i in ids), ids)
    check("people: refused for a manager", get("/view-as/people", M, q="QA").status_code == 403)
    check("start: refused for a manager", start(M, "9013").status_code == 403)
    check("start: refused for staff", start(S, "9011").status_code == 403)
    r = start(A, "165")
    check("start: a QA admin cannot view real staff", r.status_code == 400 and "test account" in js(r).get("detail", ""), js(r))
    check("start: not as yourself", start(A, "9001").status_code == 400)
    check("start: unknown person", start(A, "NOBODY-617").status_code == 404)

    notes = db.notifications.count_documents({"recipient_employee_id": "9013"})
    r = start(A, "9013")
    d = js(r)
    check("start: Super Admin gets a 60-minute grant for 9013", r.status_code == 200 and d.get("grant") and d.get("minutes") == 60 and d["user"]["employee_id"] == "9013", d)
    u = d.get("user") or {}
    check("start: the profile carries no password / session fields", not ({"password", "session_epoch", "_id"} & set(u)) and u.get("role") == "employee" and "can_download" in u, sorted(u)[:12])
    ev = db.security_events.find_one({"id": d["vid"]}, {"_id": 0})
    check("security log: the view is written down (who, as whom, where)", ev and ev["type"] == "view_as" and ev["employee_id"] == "9001" and ev["target_id"] == "9013" and ev["surface"] == "app" and ev["ended_at"] is None, ev)
    check("the person viewed gets no message", db.notifications.count_documents({"recipient_employee_id": "9013"}) == notes)
    V = {**A, "X-View-As": d["grant"]}

    me = get("/view-as/me", V)
    check("me: names the person being viewed", me.status_code == 200 and js(me)["user"]["employee_id"] == "9013" and js(me)["by"]["employee_id"] == "9001", js(me))
    own = get("/users/9013", V)
    check("viewing: reads answer as 9013", own.status_code == 200 and js(own).get("employee_id") == "9013")
    rb = js(get("/user-rbac/9013", V))
    real = js(get("/user-rbac/9013", S))
    check("viewing: same permissions as 9013 himself gets", rb.get("effective_permissions") == real.get("effective_permissions") and rb.get("can_download") == real.get("can_download"))
    r = get("/attendance/board", V, employee_id="9001")
    check("viewing: cannot act as the admin inside the view (identity gate)", r.status_code == 403 and js(r).get("code") == "identity_mismatch", js(r))
    check("viewing: admin pages are closed, as for 9013", get("/training-admin/access", V).status_code == 403 and get("/security/view-as", V).status_code == 403 and get("/download-log", V).status_code == 403)
    cal_v, cal_s = get("/tickets/training/access", V), get("/tickets/training/access", S)
    check("viewing: the training calendar answer equals 9013's own", js(cal_v) == js(cal_s), (js(cal_v), js(cal_s)))

    before = db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1, "updated_at": 1})
    w1 = requests.put(f"{BASE}/users/9013/display-name", headers=V, json={"display_name": "QA617 MUST NOT SAVE"}, timeout=30)
    w2 = post("/tickets", V, {"title": "QA617 must not exist", "description": "x"})
    w3 = requests.delete(f"{BASE}/notifications/none", headers=V, timeout=30)
    w4 = requests.patch(f"{BASE}/users/9013", headers=V, json={"name": "x"}, timeout=30)
    check("view only: PUT / POST / PATCH are refused", all(w.status_code == 403 and js(w).get("code") == "view_only" for w in (w1, w2, w4)), [(w.status_code, js(w)) for w in (w1, w2, w4)])
    check("view only: DELETE is refused (by the view, or by the preview safety mode before it)", w3.status_code == 403 and (js(w3).get("code") == "view_only" or js(w3).get("safety_mode")), js(w3))
    check("view only: the refusal says who is being viewed", "QA-STAFF" in js(w1).get("detail", "") and "Nothing was changed" in js(w1).get("detail", ""), js(w1))
    check("view only: nothing changed on the record", db.users.find_one({"employee_id": "9013"}, {"_id": 0, "display_name": 1, "updated_at": 1}) == before and not db.tickets.find_one({"title": "QA617 must not exist"}))

    tut = (js(get("/tutorials", S)).get("tutorials") or js(get("/tutorials", S)).get("items") or [])
    key = (tut[0].get("key") if tut else None)
    if key:
        seen = db.tutorial_views.find_one({"employee_id": "9013", "key": key}, {"_id": 0, "opens": 1, "last_at": 1})
        r = get(f"/tutorials/{key}", V)
        check("view only: opening a page that normally leaves a trace leaves none", r.status_code == 200 and db.tutorial_views.find_one({"employee_id": "9013", "key": key}, {"_id": 0, "opens": 1, "last_at": 1}) == seen, (r.status_code, seen))
    else:
        check("view only: opening a page leaves no trace (no tutorial for 9013 to try)", True)

    tk = post("/auth/download-token", V, {"path_prefix": "/api/"})
    token = js(tk).get("download_token") or ""
    claims = jwt.decode(token, options={"verify_signature": False}) if token else {}
    check("download link while viewing carries the view", tk.status_code == 200 and (claims.get("va") or {}).get("sub") == "9013" and claims.get("sub") == "9001", claims)
    r = requests.get(f"{BASE}/attendance/board/export", params={"employee_id": "9013", "_tk": token}, timeout=90)
    check("download link while viewing is answered as 9013 (downloads are off for him)", r.status_code == 403, r.status_code)

    check("grant: useless to anybody else", get("/users/9013", {**M, "X-View-As": d["grant"]}).status_code == 403)
    A2 = login("9001")
    r = get("/users/9013", {**A2, "X-View-As": d["grant"]})
    check("grant: tied to the sign-in it was started from", r.status_code == 403 and js(r).get("code") == "view_as_ended", js(r))
    forged = jwt.encode({"scope": "view_as", "vid": d["vid"], "by": "9001", "bsid": "x", "sub": "9013", "iss": "nishka-one", "exp": int(time.time()) + 600}, "not-the-secret", algorithm="HS256")
    check("grant: a forged one is refused", get("/users/9013", {**A, "X-View-As": forged}).status_code == 403)
    r = get("/users/9013", {"Authorization": "Bearer " + d["grant"]})
    check("grant: is not a sign-in for the person (401 as a session token)", r.status_code == 401, (r.status_code, js(r)))
    check("own session keeps working beside the view", js(get("/users/9001", A)).get("employee_id") == "9001" and get("/training-admin/access", A).status_code == 200)

    lst = js(get("/security/view-as", A))
    row = next((v for v in lst.get("views") or [] if v["id"] == d["vid"]), None)
    check("security log list: shows the open view with pages opened", row and row["open"] is True and row["target_name"] and row.get("minutes") is not None, row)
    check("security log list: closed to staff", get("/security/view-as", S).status_code == 403)
    check("stop: somebody else cannot end it", js(post("/view-as/stop", M, {"grant": d["grant"]})).get("ended") is False)
    check("stop: the viewer ends it", js(post("/view-as/stop", A, {"grant": d["grant"]})).get("ended") is True)
    r = get("/users/9013", V)
    check("after Exit the grant is dead", r.status_code == 403 and js(r).get("code") == "view_as_ended", js(r))
    ev = db.security_events.find_one({"id": d["vid"]}, {"_id": 0})
    check("security log: the end is written down, with every call counted", bool(ev.get("ended_at")) and ev.get("requests", 0) >= 12, ev.get("requests"))
    row = next((v for v in js(get("/security/view-as", A)).get("views") or [] if v["id"] == d["vid"]), {})
    check("security log list: now 'ended'", row.get("open") is False and row.get("until"))
    check("admin is still signed in after Exit", get("/users/9001", A).status_code == 200)


def training_access_tests(A, M, S):
    for eid in db.helpdesk_engine_settings.find_one({"key": "training"}, {"_id": 0, "qa_viewers": 1}).get("qa_viewers") or []:
        post(f"/training-admin/viewers/{eid}/remove", A)
    real_before = (db.helpdesk_engine_settings.find_one({"key": "training"}, {"_id": 0, "viewers": 1}) or {}).get("viewers") or []
    d = js(get("/training-admin/access", A))
    ids = {p["employee_id"]: p for p in d.get("people") or []}
    check("access list: Super Admin is on it by rule", "9001" in ids and ids["9001"]["why"] == ["Super Admin"] and not ids["9001"]["added"], ids.get("9001"))
    check("access list: a QA admin only sees QA people", d.get("qa") is True and all(i.startswith("90") for i in ids), list(ids))
    check("access list: closed to manager / staff", get("/training-admin/access", M).status_code == 403 and get("/training-admin/access", S).status_code == 403)
    check("before: 9013 has no calendar, no report", js(get("/tickets/training/access", S)).get("calendar") is False and get("/tickets/training/calendar", S).status_code == 403
          and get("/tickets/training/report", S).status_code == 403)
    check("add: refused for a manager", post("/training-admin/viewers", M, {"employee_id": "9013"}).status_code == 403)
    check("add: a QA admin cannot add real staff", post("/training-admin/viewers", A, {"employee_id": "165"}).status_code == 400)
    check("add: unknown person", post("/training-admin/viewers", A, {"employee_id": "NOBODY-617"}).status_code == 400)
    audit = db.permission_audit_log.count_documents({"target_id": "9013"}) if "permission_audit_log" in db.list_collection_names() else None
    r = post("/training-admin/viewers", A, {"employee_id": "9013"})
    d = js(r)
    row = next((p for p in d.get("people") or [] if p["employee_id"] == "9013"), None)
    check("add: 9013 is on the list as 'Added here'", r.status_code == 200 and row and row["added"] and row["why"] == ["Added here"] and not row["plans"], row)
    check("add: the change is in the recent changes", (d.get("log") or [{}])[0].get("employee_id") == "9013" and d["log"][0]["action"] == "added" and d["log"][0]["by"] == "9001", d.get("log"))
    if audit is not None:
        check("add: written to the permission audit log", db.permission_audit_log.count_documents({"target_id": "9013"}) == audit + 1)
    check("add: twice is refused", post("/training-admin/viewers", A, {"employee_id": "9013"}).status_code == 400)
    check("after: 9013 opens the calendar and the report", js(get("/tickets/training/access", S)).get("calendar") is True and get("/tickets/training/calendar", S).status_code == 200
          and get("/tickets/training/report", S).status_code == 200)
    check("after: the report file still follows the download rule", get("/tickets/training/report.xlsx", S).status_code == 403)
    r = post(f"/tickets/{UP}/training/plan", S, {"date": FAR, "plan": "QA617 must not save"})
    check("after: the added person still does not plan", r.status_code == 403, (r.status_code, js(r)))
    r = post("/training-admin/viewers/9013/remove", A)
    check("remove: 9013 is off the list", r.status_code == 200 and not any(p["employee_id"] == "9013" for p in js(r)["people"]) and js(r)["log"][0]["action"] == "removed")
    check("remove: the calendar is closed again", js(get("/tickets/training/access", S)).get("calendar") is False and get("/tickets/training/calendar", S).status_code == 403)
    check("remove: twice is refused", post("/training-admin/viewers/9013/remove", A).status_code == 404)
    check("the real staff list was never touched", ((db.helpdesk_engine_settings.find_one({"key": "training"}, {"_id": 0, "viewers": 1}) or {}).get("viewers") or []) == real_before)


def download_log_tests(A, M, S):
    n = lambda **f: db.download_log.count_documents({"employee_id": "9001", **f})   # noqa: E731
    b0 = n()
    r = get("/attendance/board/export", A, employee_id="9001", date=TODAY.isoformat())
    row = db.download_log.find_one({"employee_id": "9001"}, {"_id": 0}, sort=[("at", -1)])
    check("staff attendance Excel is written down", r.status_code == 200 and n() == b0 + 1 and row["kind"] == "attendance_board" and row["format"] == "Excel" and TODAY.strftime("%d/%m/%Y") in row["what"]
          and "all stores" in row["what"] and row["qa"] is True and row["viewed_as"] is None, (r.status_code, row))
    r = get("/attendance/board", A, employee_id="9001")
    check("looking at the board on screen is not a download", r.status_code == 200 and n() == b0 + 1)
    r = get("/attendance-sheet/export", A, month=MONTH)
    row = db.download_log.find_one({"employee_id": "9001"}, {"_id": 0}, sort=[("at", -1)])
    check("monthly attendance sheet is written down with its month", r.status_code == 200 and n() == b0 + 2 and row["kind"] == "attendance_sheet" and TODAY.strftime("%B %Y") in row["what"] and row["filename"].endswith(".xlsx"), (r.status_code, row))
    r1, r2 = get("/tickets/training/report.xlsx", A, month=MONTH), get("/tickets/training/report.pdf", A, month=MONTH)
    kinds = [x["format"] for x in db.download_log.find({"employee_id": "9001", "kind": "training_report"}, {"_id": 0, "format": 1}).sort("at", -1).limit(2)]
    check("training attendance report: Excel and PDF are written down", r1.status_code == 200 and r2.status_code == 200 and n() == b0 + 4 and sorted(kinds) == ["Excel", "PDF"], (r1.status_code, r2.status_code, kinds))
    tk = js(post("/auth/download-token", A, {"path_prefix": "/api/"}))["download_token"]
    r = requests.get(f"{BASE}/attendance/board/export", params={"employee_id": "9001", "_tk": tk}, timeout=90)
    check("a file opened through a download link is written down for the same person", r.status_code == 200 and n() == b0 + 5)
    s0 = db.download_log.count_documents({"employee_id": "9013"})
    r = get("/attendance/board/export", S, employee_id="9013")
    check("a refused download is not written down", r.status_code == 403 and db.download_log.count_documents({"employee_id": "9013"}) == s0)

    d = js(start(A, "9012", "portal"))   # the director keeps downloads: the file goes out, under the viewer's name
    V = {**A, "X-View-As": d["grant"]}
    tk = js(post("/auth/download-token", V, {"path_prefix": "/api/"}))["download_token"]
    r = requests.get(f"{BASE}/attendance/board/export", params={"employee_id": "9012", "_tk": tk}, timeout=90)
    row = db.download_log.find_one({"employee_id": "9001"}, {"_id": 0}, sort=[("at", -1)])
    check("a file taken while viewing as someone is logged under the viewer, naming the view", r.status_code == 200 and n() == b0 + 6 and (row.get("viewed_as") or {}).get("employee_id") == "9012"
          and db.download_log.count_documents({"employee_id": "9012", "at": {"$gte": row["at"]}}) == 0, (r.status_code, row))
    r = requests.get(f"{BASE}/attendance/board/export", params={"employee_id": "9001", "_tk": tk}, timeout=90)
    check("that link cannot be used as the admin himself", r.status_code == 403, r.status_code)
    ev = db.security_events.find_one({"id": d["vid"]}, {"_id": 0, "surface": 1})
    check("security log: a portal view is marked as portal", ev["surface"] == "portal")
    post("/view-as/stop", A, {"grant": d["grant"]})

    lst = js(get("/download-log", A, days=1))
    check("list: the newest first, with totals per file", lst["total"] >= 6 and lst["rows"][0]["at"] >= lst["rows"][-1]["at"] and lst["by_kind"]["attendance_board"] >= 3 and lst["by_kind"]["training_report"] >= 2
          and set(lst["kinds"]) == {"attendance_board", "attendance_sheet", "training_report", "download_log"}, {k: lst.get(k) for k in ("total", "by_kind")})
    check("list: the row names the view", any((x.get("viewed_as") or {}).get("employee_id") == "9012" for x in lst["rows"]))
    check("list: no internals on a row", all("query" not in x and "qa" not in x and "_id" not in x for x in lst["rows"]))
    only = js(get("/download-log", A, days=1, kind="attendance_sheet"))
    check("list: filter by file", only["total"] >= 1 and all(x["kind"] == "attendance_sheet" for x in only["rows"]))
    check("list: search by name / ID", js(get("/download-log", A, days=1, q="9001"))["total"] >= 6 and js(get("/download-log", A, days=1, q="nobody-617"))["total"] == 0)
    check("list: people who took most files", lst["people"] and lst["people"][0]["employee_id"] == "9001" and lst["people"][0]["files"] >= 6, lst.get("people"))
    check("list: closed to manager / staff", get("/download-log", M).status_code == 403 and get("/download-log", S).status_code == 403)
    check("QA downloads are kept apart from real staff", db.download_log.count_documents({"employee_id": {"$in": ["9001", "9012", "9013"]}, "qa": {"$ne": True}}) == 0)


def training_status_tests(A, M, S):
    check("status: closed to manager / staff", get("/training-admin/status", M).status_code == 403 and get("/training-admin/status", S).status_code == 403)
    d = js(get("/training-admin/status", A))
    check("status: the page has its four lists and the clock", all(k in d for k in ("upcoming", "pending", "waiting", "sent", "summary", "clock")) and d["clock"]["slots"] == ["10:00", "18:00"] and d.get("qa") is True, list(d))
    up = next((x for x in d["upcoming"] if x["ticket_id"] == UP), None)
    check("upcoming: the planned training with place, planner and staff", up and up["date"] == FAR and up["place"] == "QA Room 617" and up["planner_name"] == "QA-DIRECTOR (TEST)" and up["staff"] == 1 and up["time"], up)
    rem = {r["slot"]: r for r in (up or {}).get("reminders") or []}
    check("upcoming: 10:00 reminder sent (when, to how many), 18:00 still to come", rem.get("am", {}).get("state") == "sent" and rem["am"]["told"] == 2 and rem["am"]["sent_at"]
          and rem.get("pm", {}).get("state") == "scheduled" and rem["pm"]["due_at"].startswith("2031-03-14T14:00"), rem)
    pend = next((x for x in d["pending"] if x["ticket_id"] == PEND), None)
    check("attendance still to mark: yesterday's training, one day waiting", pend and pend["days"] == 1 and pend["title"] == "QA617 attendance not marked", pend)
    wait = next((x for x in d["waiting"] if x["ticket_id"] == WAIT), None)
    check("waiting for a plan: the escalated ticket, four days", wait and wait["days"] == 4 and not wait["date"], wait)
    sent = next((x for x in d["sent"] if x["ticket_id"] == UP), None)
    check("reminders sent: lists the one that went out", sent and sent["slot"] == "am" and sent["told"] == 2, sent)
    s = d["summary"]
    check("summary counts match the lists", s["upcoming"] == len(d["upcoming"]) and s["attendance_pending"] == len(d["pending"]) and s["waiting_plan"] == len(d["waiting"]) and s["reminders_sent"] >= 1
          and s["next_reminder"] and s["next_reminder"] <= rem["pm"]["due_at"], s)
    check("only QA trainings are shown to a QA admin", all(x["ticket_id"].startswith("TKT-QA") for x in d["upcoming"] + d["pending"] + d["waiting"] + d["sent"]),
          [x["ticket_id"] for x in d["upcoming"] + d["pending"] + d["waiting"]])
    db.tickets.update_one({"ticket_id": PEND}, {"$set": {"training.attendance": {"at": datetime.now(timezone.utc).isoformat(), "attended": [], "absent": [], "invited": 1}}})
    d2 = js(get("/training-admin/status", A))
    check("once the attendance is saved it leaves the list", not any(x["ticket_id"] == PEND for x in d2["pending"]))
    db.tickets.update_one({"ticket_id": PEND}, {"$unset": {"training.attendance": ""}})
    fixtures(False)
    d3 = js(get("/training-admin/status", A))
    check("closed tickets are off the page", not any(x["ticket_id"] in (UP, PEND, WAIT) for x in d3["upcoming"] + d3["pending"] + d3["waiting"]))


def main():
    fixtures(True)
    try:
        asyncio.run(unit())
        A, M, S = login("9001"), login("9011"), login("9013")
        view_as_tests(A, M, S)
        training_access_tests(A, M, S)
        download_log_tests(A, M, S)
        training_status_tests(A, M, S)
    finally:
        fixtures(False)
        db.security_events.update_many({"type": "view_as", "employee_id": "9001", "ended_at": None}, {"$set": {"ended_at": datetime.now(timezone.utc).isoformat()}})   # a QA view left open by a broken run
        left = (db.helpdesk_engine_settings.find_one({"key": "training"}, {"_id": 0, "qa_viewers": 1}) or {}).get("qa_viewers") or []
        open_views = db.security_events.count_documents({"type": "view_as", "employee_id": "9001", "ended_at": None, "expires_at": {"$gt": datetime.now(timezone.utc).isoformat()}})
        print(f"cleanup: fixtures closed · QA added list {left} · views of 9001 still open {open_views} · real staff ever viewed "
              f"{db.security_events.count_documents({'type': 'view_as', 'target_id': {'$not': {'$regex': '^90'}}})}")
    print(f"\n{sum(OK)}/{len(OK)} passed")
    sys.exit(0 if all(OK) else 1)


if __name__ == "__main__":
    main()
