"""pt.628 — (1) Permission Center lines for Team Chat, Training, the three helpdesk boards and Leadership Reports: a tick for a person
shows the screen and opens its data, an untick hides it and closes it (403). (2) Training module: the planner starts a training himself;
every employee sees the trainings they are on. (3) Handler alert status on the ticket. (4) Level 2 / Level 3 get the escalation by
e-mail too. (5) An emergency ticket that goes quiet after the handler's first reply is reminded by e-mail every 24 hours.
(6) 'Reassign to another … person' names the ticket's department.
NOTHING IS DELETED and no real ticket or person is written to: the sending code runs in-process on in-memory collections with every
send faked; over HTTP only QA accounts (9001 / 9011 / 9012 / 9013) and the QA tickets TKT-QA628-* / TKT-QA-TR-* are used.
Run:  nohup python3 /app/tests/t628_training_perms_handler.py > /tmp/t628.log 2>&1 &   (~6 min; alone)."""
import asyncio
import copy
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/628_", u.ok
API = BASE + "/api"
MemCol, MemDb, login = t5.MemCol, t5.MemDb, t5.login
START = datetime.now(timezone.utc).replace(tzinfo=None)
HR, IT, GEN, DONE = "TKT-QA628-HR", "TKT-QA628-IT", "TKT-QA628-GEN", "TKT-QA628-DONE"
TICKETS = [HR, IT, GEN, DONE]
QA = ["9001", "9011", "9012", "9013"]
NAMES = {"110": "JIJI SAJITHA", "019": "AHAMMED MANZOOR", "064": "KEERTHI MOHAN", "007": "JAVEED KERNDOLLY AZEEZ"}
MAILS = {"110": "jiji@example.com", "019": "manzoor@example.com", "064": None, "007": "javeed@example.com"}
OFF = " is not switched on for you — the admin can tick it in the Permission Center"
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
D1, D2, D3 = (TODAY + timedelta(days=n) for n in (40, 41, 42))
DAY1, DAY2 = D1.isoformat(), D2.isoformat()


def due(d):
    return datetime(d.year, d.month, d.day, 17) + timedelta(days=3)
BODIES, MADE = {}, []


def get(path, h, **kw):
    return requests.get(API + path, headers=h, timeout=120, **kw)


def post(path, h, body=None):
    return requests.post(API + path, headers=h, json=body or {}, timeout=120)


def tick(Ad, eid, perms):
    """What the Permission Center saves for one person."""
    return requests.put(f"{API}/user-rbac/{eid}?updated_by=9001", headers=Ad, json={"permissions": perms}, timeout=120)


def seed():
    now = datetime.now(timezone.utc)
    hm = {"to": "9011", "last_at": now - timedelta(hours=2), "n": 0, "log": [{"at": now - timedelta(hours=2), "why": "first", "email": "no email", "whatsapp": "no mobile"}]}
    rows = [(HR, "QA628 payslip not received", "hr_admin", "HR Department", "in_progress", {"handler_mail": hm}), (IT, "QA628 printer offline", "it_hardware", "IT Department", "assigned", {}),
            (GEN, "QA628 stationery", "general", "General Support", "assigned", {}), (DONE, "QA628 finished", "hr_admin", "HR Department", "closed", {})]
    for tid, title, cat, dept, status, more in rows:
        d = t5.ticket_doc(tid, title, status=status, category=cat, type_code="QA628", type_name="QA628 type", routed_to_department=dept, department=dept, assigned_to="9011",
                          assigned_to_name="QA-MANAGER (TEST)", assigned_by="9001", assigned_at=now - timedelta(hours=2), approved_at=now - timedelta(hours=2), escalation_level=1,
                          is_test=True, qa="t628", **more)
        db.tickets.replace_one({"ticket_id": tid}, d, upsert=True)
    db.ticket_activity.update_one({"log_id": "qa628-hr-told"}, {"$set": {"log_id": "qa628-hr-told", "ticket_id": HR, "action": "assignee_notified", "performed_by": "system", "performed_by_name": "Nishka One",
                                  "details": "QA-MANAGER (TEST) notified (WhatsApp no mobile + in-app) · E-mail: No e-mail address on their profile", "created_at": now - timedelta(hours=2)}}, upsert=True)
    db.ticket_activity.update_one({"log_id": "qa628-hr-reply"}, {"$set": {"log_id": "qa628-hr-reply", "ticket_id": HR, "action": "status_changed", "performed_by": "9011", "performed_by_name": "QA-MANAGER (TEST)",
                                  "details": "in progress", "created_at": now - timedelta(hours=1)}}, upsert=True)
    db.notifications.update_one({"notification_id": "qa628-hr-bell"}, {"$set": {"notification_id": "qa628-hr-bell", "recipient_employee_id": "9011", "reference_type": "ticket", "reference_id": HR,
                                "notification_type": "ticket_assigned", "title": f"🎫 New ticket · {HR}", "message": "QA628", "is_read": False, "created_at": now - timedelta(hours=2)}}, upsert=True)


# ───────────────────────── 1 · the Permission Center lines ─────────────────────────
async def lines_part():
    from helpers import module_gate
    from helpers.module_registry import get_module_registry, registry_role_defaults
    from helpers.permissions import SYSTEM_ROLES, verify_permission
    reg = {m["rbac"]: m for m in await get_module_registry()}
    want = {"chat": "Team Chat", "training": "Training", "escalation_board": "Helpdesk — Escalation Board", "mistakes_report": "Helpdesk — Mistakes Report",
            "approval_speed": "Helpdesk — Approval Speed", "leadership_reports": "Leadership Reports"}
    ok("the Permission Center has a line for Team Chat, Training, the three helpdesk boards and Leadership Reports (each: view)",
       {k: (reg.get(k) or {}).get("label") for k in want} == want and all(reg[k]["actions"] == ["view"] for k in want), {k: (reg.get(k) or {}).get("label") for k in want})
    by_role = registry_role_defaults(list(reg.values()))
    ok("by default Team Chat and Training (own trainings) are on for EVERY role; Leadership Reports only for the Super Admin; the boards for no role (their audience is a built-in rule)",
       all(by_role[r].get("chat") == ["view"] and by_role[r].get("training") == ["view"] for r in SYSTEM_ROLES)
       and [r for r in SYSTEM_ROLES if by_role[r].get("leadership_reports")] == ["superadmin"]
       and not [r for r in SYSTEM_ROLES if r != "superadmin" and any(by_role[r].get(k) for k in ("escalation_board", "mistakes_report", "approval_speed"))])
    keys = ("chat", "training", "leadership_reports", "escalation_board", "mistakes_report", "approval_speed")
    got = {e: [k for k in keys if await verify_permission(e, k, "view")] for e in ("020", "014", "017", "012", "110", "007", "superadmin")}
    ok("real staff keep exactly what they had (only read here): Subeesh / a salesman — chat + own trainings; a store manager — + mistakes report and approval speed; a director — + all three boards; "
       "HR — + escalation board and mistakes report; 007 and the Super Admin — everything",
       got == {"020": ["chat", "training"], "014": ["chat", "training"], "017": ["chat", "training", "mistakes_report", "approval_speed"],
               "012": ["chat", "training", "escalation_board", "mistakes_report", "approval_speed"], "110": ["chat", "training", "escalation_board", "mistakes_report"],
               "007": list(keys), "superadmin": list(keys)}, got)
    flag = await db_async().proc_flags.find_one({"_id": module_gate.FLAG}) or {}
    locked = [o["employee_id"] async for o in db_async().user_rbac_overrides.find({"locked": True}, {"employee_id": 1})]
    kept = {r["employee_id"]: r["kept"] for r in flag.get("rows") or []}
    still = [e for e in locked if await verify_permission(e, "chat", "view") and await verify_permission(e, "training", "view")]
    ok("a person locked to 'ticked only' kept Team Chat and their trainings when these lines appeared (done once, at start-up) — a second run changes nothing",
       bool(flag) and still == locked and all("chat" in kept.get(e, []) and "training" in kept.get(e, []) for e in locked)
       and await module_gate.keep_for_locked() == {"skipped": "done before"}, (locked, kept))


def db_async():
    from database import db as adb
    return adb


def perms_http(Ad, Dr, St):
    board = lambda h: get("/tickets/escalation/board", h).status_code   # noqa: E731
    base = lambda h: {"chat": get("/chat/unread", h).status_code, "training": get("/tickets/training/home", h).status_code, "gold": get("/gold-sales/gp", h).status_code,   # noqa: E731
                      "board": board(h), "speed": get("/helpdesk/approval-speed", h).status_code, "mistakes": get("/helpdesk/mistakes-report/access", h).json().get("allowed")}
    b0 = base(St)
    ok("an employee to start with: Team Chat and Training open; Leadership Reports and the boards closed (403)",
       b0 == {"chat": 200, "training": 200, "gold": 403, "board": 403, "speed": 403, "mistakes": False} and get("/helpdesk/boards-access", St).json() == {"escalation_board": False, "mistakes_report": False, "approval_speed": False}, b0)
    ok("nobody signed in: 401 on chat, the Training module and the leadership data", [requests.get(API + p, timeout=60).status_code for p in ("/chat/unread", "/tickets/training/home", "/gold-sales/gp", "/helpdesk/boards-access")] == [401] * 4)
    p0 = (db.user_rbac_overrides.find_one({"employee_id": "9013"}, {"_id": 0}) or {}).get("permissions") or {}
    r = tick(Ad, "9013", {**p0, "chat": [], "training": []})
    c, tr, rooms = get("/chat/unread", St), get("/tickets/training/home", St), get("/chat/rooms", St)
    mods = get("/my-modules/9013", St).json()["modules"]
    ok("the admin unticks Team Chat and Training for that person: at once chat answers 403 'Team Chat is not switched on for you — the admin can tick it in the Permission Center', "
       "the Training module 403, and the Home screen is told to hide both", r.status_code == 200 and c.status_code == 403 and c.json()["detail"] == "Team Chat" + OFF and rooms.status_code == 403
       and tr.status_code == 403 and tr.json()["detail"] == "Training" + OFF and mods.get("chat") is False and mods.get("training") is False, (r.status_code, c.text[:120], tr.text[:120]))
    r = tick(Ad, "9013", {**p0, "leadership_reports": ["view"], "escalation_board": ["view"], "approval_speed": ["view"], "mistakes_report": ["view"]})
    b1 = base(St)
    extra = [get(p, St).status_code for p in ("/gold-sales/net", "/reports/salesperson-discounts", "/gp-alerts")]
    sp = get("/helpdesk/approval-speed", St).json()
    mods = get("/my-modules/9013", St).json()["modules"]
    ok("the admin ticks Leadership Reports and the three boards for that person (and chat / training again): everything opens — gold sales analysis, discount leaderboard, GP alerts, "
       "escalation board, approval speed, mistakes report", r.status_code == 200 and b1 == {"chat": 200, "training": 200, "gold": 200, "board": 200, "speed": 200, "mistakes": True}
       and extra == [200, 200, 200] and get("/helpdesk/boards-access", St).json() == {"escalation_board": True, "mistakes_report": True, "approval_speed": True}
       and all(mods.get(k) for k in ("chat", "training", "leadership_reports", "escalation_board")), (b1, extra))
    ok("…a person ticked for approval speed without stores of their own sees their own store only", (sp.get("scope") or sp).get("stores") == ["AL QUOZ"] or "AL QUOZ" in str(sp.get("scope") or sp.get("stores") or ""), str(sp)[:200])
    r = tick(Ad, "9013", p0)
    b2 = base(St)
    ok("unticked again: back to where it started", r.status_code == 200 and b2 == b0, b2)

    d0 = [board(Dr), get("/helpdesk/boards-access", Dr).json()]
    r = tick(Ad, "9012", {"escalation_board": []})
    d1 = [get("/tickets/escalation/board", Dr), get("/helpdesk/boards-access", Dr).json()]
    r2 = tick(Ad, "9012", {})
    d2 = [board(Dr), get("/helpdesk/boards-access", Dr).json()]
    ok("a director has the boards by the built-in rule; unticking the escalation board for that one person closes it for them (403, the other boards stay) and ticking it again opens it",
       d0 == [200, {"escalation_board": True, "mistakes_report": True, "approval_speed": True}] and r.status_code == 200 and d1[0].status_code == 403 and "Permission Center" in d1[0].json()["detail"]
       and d1[1] == {"escalation_board": False, "mistakes_report": True, "approval_speed": True} and r2.status_code == 200 and d2 == d0 and db.user_rbac_overrides.count_documents({"employee_id": "9012"}) == 0,
       (d0, d1[0].text[:150], d2))


# ───────────────────────── 2 · the Training module ─────────────────────────
def training_part(Ad, Mg, Dr, St):
    seq0 = (db.ticket_counters.find_one({"key": f"TKT-{datetime.now(timezone.utc).year}"}) or {}).get("seq")
    h = {k: get("/tickets/training/home", v).json() for k, v in (("staff", St), ("director", Dr), ("admin", Ad))}
    ok("Training module before a planner is set: everyone sees 'my trainings'; only HR / admins also get the calendar and the report; nobody can start a training",
       [h["staff"]["calendar"], h["director"]["calendar"], h["admin"]["calendar"]] == [False, False, True] and not any(x["start"] for x in h.values()) and "coming" in h["staff"], {k: (v["calendar"], v["start"]) for k, v in h.items()})
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$set": {"qa_planner_id": "9012"}}, upsert=True)
    hd, hs = get("/tickets/training/home", Dr).json(), get("/tickets/training/home", St).json()
    ok("the planner (here the QA stand-in) gets 'Start a training' and the planning tools; an employee does not",
       hd["start"] is True and hd["calendar"] is True and hd["planner_name"] == "QA-DIRECTOR (TEST)" and hs["start"] is False and hs["calendar"] is False, (hd["start"], hd["calendar"], hs["start"]))
    body = {"title": "QA628 Diamond grading basics", "date": DAY1, "start": "10:00", "end": "12:00", "place": "QA628 ROOM", "plan": "The 4 Cs, with stones on the table", "staff": ["9013", "9011"]}
    r = {k: post("/tickets/training/own/start", hh, bb) for k, hh, bb in (
        ("employee", St, body), ("admin", Ad, body), ("no title", Dr, {**body, "title": " "}), ("no staff", Dr, {**body, "staff": []}), ("past", Dr, {**body, "date": "2020-01-01"}),
        ("real staff", Dr, {**body, "staff": ["014"]}), ("end before start", Dr, {**body, "end": "09:00"}), ("no plan", Dr, {**body, "plan": "x"}))}
    ok("who may start: only the planner (an employee and even an admin get 403 naming him). The form is checked: title, at least one member of staff, a day that is not past, "
       "end after start, a short plan; a QA planner can only add QA accounts",
       [r[k].status_code for k in r] == [403, 403, 400, 400, 400, 400, 400, 400] and "Only QA-DIRECTOR (TEST) starts a training here" in r["employee"].json()["detail"]
       and r["no title"].json()["detail"].startswith("Give the training a title") and r["no staff"].json()["detail"].startswith("Add the staff who attend")
       and db.tickets.count_documents({"training.own": True, "created_at": {"$gte": START}}) == 0, {k: (v.status_code, v.text[:80]) for k, v in r.items()})
    r = post("/tickets/training/own/start", Dr, body)
    tid = (r.json() or {}).get("ticket_id") or ""
    MADE.append(tid)
    t = db.tickets.find_one({"ticket_id": tid}, {"_id": 0}) or {}
    tr = t.get("training") or {}
    ok("the planner starts a training himself — no helpdesk request: a training ticket he raises and handles, already planned, with the staff on it",
       r.status_code == 200 and tid.startswith("TKT-QA-TR-") and t.get("status") == "assigned" and t.get("created_by") == "9012" and t.get("assigned_to") == "9012" and t.get("type_code") == "HR007"
       and tr.get("own") is True and tr.get("planner_id") == "9012" and tr["plan"]["date"] == DAY1 and tr["plan"]["start"] == "10:00" and tr["plan"]["place"] == "QA628 ROOM"
       and tr.get("staff_ids") == ["9013", "9011"] and t.get("title") == "QA628 Diamond grading basics" and r.json()["message"].startswith("Training planned for"), (r.status_code, r.text[:200]))
    ok("…a QA test training takes no real ticket number, and it is due three days after the training day (nobody is chased before)",
       (db.ticket_counters.find_one({"key": f"TKT-{datetime.now(timezone.utc).year}"}) or {}).get("seq") == seq0 and t.get("sla_resolution_due") == due(D1), (seq0, t.get("sla_resolution_due")))
    bells = list(db.notifications.find({"reference_id": tid, "created_at": {"$gte": START}}, {"_id": 0, "recipient_employee_id": 1, "notification_type": 1, "title": 1}))
    ok("…the staff are told at once in the app ('🎓 You are on a training'); the ticket's Activity and its first comment carry the plan",
       sorted(b["recipient_employee_id"] for b in bells) == ["9011", "9013"] and all(b["notification_type"] == "ticket_training_invite" and b["title"] == f"🎓 You are on a training · {tid}" for b in bells)
       and [a["action"] for a in db.ticket_activity.find({"ticket_id": tid}).sort("created_at", 1)] == ["created", "training_plan"]
       and db.ticket_comments.count_documents({"ticket_id": tid, "comment": {"$regex": "^🎓 Training planned for"}}) == 1, bells)
    again = post("/tickets/training/own/start", Dr, body)
    ok("the same title on the same day again (a double tap): refused, no second training", again.status_code == 409 and db.tickets.count_documents({"training.own": True, "title": body["title"], "status": "assigned"}) == 1, again.text[:120])
    mine = {k: next((x for x in get("/tickets/training/home", v).json()["coming"] if x["ticket_id"] == tid), None) for k, v in (("staff", St), ("manager", Mg), ("planner", Dr), ("admin", Ad))}
    ok("'My trainings': the staff see it under coming up with the day, time, place and trainer; the planner sees it as the one he holds; someone not on it does not see it",
       mine["staff"] and mine["staff"]["role"] == "staff" and mine["staff"]["state"] == "upcoming" and mine["staff"]["place"] == "QA628 ROOM" and mine["staff"]["trainer_name"] == "QA-DIRECTOR (TEST)"
       and mine["staff"]["time"] and mine["manager"]["role"] == "staff" and mine["planner"]["role"] == "trainer" and mine["planner"]["staff"] == 2 and mine["admin"] is None, mine)
    cal = get("/tickets/training/calendar", Dr).json()
    day = next((d for d in cal["days"] if d["date"] == DAY1), {"items": []})
    ok("it is on the training calendar like every other training", any(i["ticket_id"] == tid and i["state"] == "planned" and i["staff"] == 2 for i in day["items"]), day)
    r = post(f"/tickets/{tid}/training/plan", Dr, {**{k: body[k] for k in ("start", "end", "place", "plan", "staff")}, "date": DAY2})
    t = db.tickets.find_one({"ticket_id": tid}, {"_id": 0})
    ok("the planner moves it to another day with the usual plan form: the due day moves with it", r.status_code == 200 and t["training"]["plan"]["date"] == DAY2 and t["sla_resolution_due"] == due(D2), (r.status_code, r.text[:120]))
    return tid


async def training_rules(tid, Dr, St, Mg):
    from routes import ticket_escalation as te
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"assigned_at": datetime.now(timezone.utc) - timedelta(days=40), "created_at": datetime.now(timezone.utc) - timedelta(days=40)}})
    dry = await te.run_ticket_escalations(force=True, dry_run=True)
    ok("a training the planner started himself is never escalated to Level 2 / 3, however long it is planned ahead (dry run — nothing sent)", tid not in [x["ticket_id"] for x in dry["results"]] and dry["dry_run"] is True)
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date().isoformat()
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"training.plan.date": today}})
    r = post(f"/tickets/{tid}/training/attendance", Dr, {"attended": ["9013"]})
    t = db.tickets.find_one({"ticket_id": tid}, {"_id": 0})
    ok("on the training day the planner ticks who came: that finishes the ticket straight away — there is no requester to confirm it",
       r.status_code == 200 and t["status"] == "resolved" and r.json().get("message") == "Ticket resolved" and len(t["training"]["attendance"]["attended"]) == 1 and len(t["training"]["attendance"]["absent"]) == 1,
       (r.status_code, r.text[:200], t.get("status")))
    rows = {k: next((x for x in get("/tickets/training/home", v).json()["earlier"] if x["ticket_id"] == tid), None) for k, v in (("came", St), ("missed", Mg), ("planner", Dr))}
    ok("'My trainings' afterwards: 'You attended' with 'Tap to rate it' · 'You missed it' · the planner: 'You held it'",
       rows["came"] and rows["came"]["state"] == "attended" and rows["came"]["rate"] is True and rows["missed"]["state"] == "missed" and rows["missed"]["rate"] is False
       and rows["planner"]["state"] == "held", rows)
    f = post(f"/tickets/{tid}/training/feedback", St, {"stars": 5, "comment": "QA628"})
    row = next((x for x in get("/tickets/training/home", St).json()["earlier"] if x["ticket_id"] == tid), {})
    ok("after the rating the 'Tap to rate it' mark is gone", f.status_code == 200 and row.get("rate") is False, (f.status_code, f.text[:120], row))


# ───────────────────────── 3–5 · handler alert status · escalation e-mails · quiet emergency tickets — in memory, every send faked ─────────────────────────
def mt(tid, handler="110", hours=30.0, **kw):
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    return {"ticket_id": tid, "ticket_number": tid, "title": f"{tid} card machine", "description": "The card machine shows the wrong name.", "category": "qa628", "type_code": "HRA999",
            "type_name": "Other HR issue (specify)", "priority": "high", "status": "assigned", "store_id": "KARAMA", "store_name": "KARAMA", "created_by": "034", "created_by_name": "RAISER NAME",
            "assigned_to": handler, "assigned_to_name": NAMES.get(handler), "assigned_at": since, "approved_at": None, "created_at": since - timedelta(hours=2), "emergency": False,
            "emergency_due": None, "escalation_level": 1, **kw}


def act(tid, by, action, hours_ago, **kw):
    return {"log_id": f"{tid}-{action}-{by}-{hours_ago}", "ticket_id": tid, "action": action, "performed_by": by, "performed_by_name": by, "details": action,
            "created_at": datetime.now(timezone.utc) - timedelta(hours=hours_ago), **kw}


def cmt(tid, by, hours_ago):
    return {"ticket_id": tid, "created_by": by, "comment": "QA628", "created_at": datetime.now(timezone.utc) - timedelta(hours=hours_ago)}


async def mail_part():
    from database import db as adb
    from routes import approval_engine as AE, email_service, procurement_alerts as PA, ticket_escalation as te, ticket_handler_mail as HM, whatsapp_service
    tk, acts, cmts, toks, notes, routes, elog = MemCol(), MemCol(), MemCol(), MemCol(), MemCol(), MemCol(), MemCol()
    mem = {"tickets": tk, "ticket_activity": acts, "ticket_comments": cmts, "ticket_handler_tokens": toks, "notifications": notes, "ticket_routing_settings": routes, "ticket_escalation_log": elog}
    real = (te.db, HM.db, te.create_notification, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email, HM.engine_settings, PA._contacts, te.engine_settings, os.environ.get("SAFETY_MODE"))
    te.db, HM.db = MemDb(adb, mem), MemDb(adb, mem)
    sent = {"wa": [], "mail": []}
    routes.rows.append({"category": "qa628", "level_1": {"employee_id": "110", "employee_name": NAMES["110"]}, "level_2": {"employee_id": "019", "employee_name": NAMES["019"], "escalate_after_days": 1},
                        "level_3": {"employee_id": "064", "employee_name": NAMES["064"], "escalate_after_days": 3},
                        "emergency": {"level_2_days": 1, "level_3_days": 3}})

    async def bell(**kw):
        notes.rows.append({**kw, "created_at": datetime.now(timezone.utc), "is_read": False})

    async def contacts(q, active_only=True):
        eid = str(q.get("employee_id"))
        return [{"employee_id": eid, "name": NAMES.get(eid, eid), "role": "hr", "mobile": "+971500000628", "email": MAILS.get(eid)}]

    async def wa(mobile, text, **kw):
        sent["wa"].append((mobile, text))
        return {"success": True}

    async def mail(to, subject, body, **kw):
        sent["mail"].append((to, subject, body))
        return {"success": True}

    async def person(eid):
        return {"employee_id": eid, "name": NAMES.get(eid, eid), "mobile": "+971500000628", "email": MAILS.get(eid), "test": False}

    async def hours():
        return {"work_start": 0, "work_end": 24, "esc_start": 0, "esc_end": 24, "nudge_hours": 4}

    def row(tid):
        return next(r for r in tk.rows if r["ticket_id"] == tid)

    def reset(*docs):
        for c in (tk, acts, cmts, toks, notes, elog):
            c.rows.clear()
        tk.rows.extend(copy.deepcopy(list(docs)))
        sent["wa"].clear()
        sent["mail"].clear()

    def older(tid, h):
        r, d = row(tid), timedelta(hours=h)
        for k in ("assigned_at", "created_at"):
            r[k] -= d
        if r.get("handler_mail"):
            r["handler_mail"]["last_at"] -= d
            for e in r["handler_mail"]["log"]:
                e["at"] -= d
        for c in (acts, cmts, notes):
            for a in c.rows:
                if a.get("ticket_id") == tid or a.get("reference_id") == tid:
                    a["created_at"] -= d

    try:
        whatsapp_service.send_whatsapp_text, email_service.send_email, AE._person, te.create_notification, PA._contacts, HM.engine_settings, te.engine_settings = wa, mail, person, bell, contacts, hours, hours

        # 3 · what the handler was sent
        t1 = mt("TKT-H1", hours=0)
        reset(t1)
        await te.notify_assigned(t1, "110")
        told = await HM.told(row("TKT-H1"))
        p = (told or {"people": [{}]})["people"][0]
        ok("a ticket lands on its handler → the ticket shows 'Jiji was told by WhatsApp, e-mail and the app bell', with one line 'When the ticket reached them': WhatsApp Sent · E-mail Sent · App bell Sent",
           told["kind"] == "handler" and len(told["people"]) == 1 and p["employee_id"] == "110" and p["ok"] is True and p["headline"] == "Jiji was told by WhatsApp, e-mail and the app bell"
           and [(r["what"], r["whatsapp"], r["email"], r["bell"]) for r in p["rows"]] == [("When the ticket reached them", {"ok": True, "text": "Sent"}, {"ok": True, "text": "Sent"}, {"ok": True, "text": "Sent"})]
           and p["bell"]["count"] == 1 and p["bell"]["opened"] is False and p["replied"] is False, p)
        ok("…and says what happens next: 'No reply from Jiji yet — a reminder e-mail goes every 24 hours until they reply (next after dd/mm/yyyy hh:mm GST)'",
           len(p["notes"]) == 1 and re.fullmatch(r"No reply from Jiji yet — a reminder e-mail goes every 24 hours until they reply \(next after \d\d/\d\d/\d{4} \d\d:\d\d GST\)", p["notes"][0]), p.get("notes"))
        older("TKT-H1", 24.1)
        await HM.run_handler_reminders(force=True)
        acts.rows.append(act("TKT-H1", "007", "desk_reminder", 0))
        row("TKT-H1")["desk_reminders"] = [{"at": datetime.now(timezone.utc).isoformat(), "by": "007", "by_name": "JAVEED", "to": NAMES["110"], "kind": "assignee",
                                           "rows": [{"employee_id": "110", "name": NAMES["110"], "whatsapp": "failed: 503 Service Unavailable", "email": "sent"}]}]
        p = (await HM.told(row("TKT-H1")))["people"][0]
        ok("24 hours later the reminder e-mail and an admin's reminder are added to the list, oldest first — a WhatsApp that failed is shown in red with the reason",
           [r["what"] for r in p["rows"]] == ["When the ticket reached them", "No reply yet — reminder e-mail #1", "Reminder from JAVEED"] and p["rows"][1]["whatsapp"] is None and p["rows"][1]["bell"] is None
           and p["rows"][1]["email"] == {"ok": True, "text": "Sent"} and p["rows"][2]["whatsapp"] == {"ok": False, "text": "Failed — WhatsApp service was down for a moment"}
           and p["headline"] == "Jiji was told by WhatsApp, e-mail and the app bell — WhatsApp: failed — WhatsApp service was down for a moment", (p["headline"], [r["what"] for r in p["rows"]]))
        acts.rows.append(act("TKT-H1", "110", "status_changed", 0))
        p = (await HM.told(row("TKT-H1")))["people"][0]
        ok("the handler replies: the block says when ('Jiji replied on …') and that the automatic reminder e-mails have stopped", p["replied"] is True and len(p["notes"]) == 2
           and re.fullmatch(r"Jiji replied on \d\d/\d\d/\d{4} \d\d:\d\d GST", p["notes"][0]) and p["notes"][1] == "The automatic reminder e-mails have stopped", p["notes"])
        t2 = mt("TKT-H2", handler="064", hours=0)
        reset(t2)
        await te.notify_assigned(t2, "064")
        p = (await HM.told(row("TKT-H2")))["people"][0]
        ok("a handler with no e-mail address on the profile: 'Keerthi was told by WhatsApp and the app bell — e-mail: no e-mail address on their profile'",
           p["ok"] is True and p["headline"] == "Keerthi was told by WhatsApp and the app bell — e-mail: no e-mail address on their profile" and p["rows"][0]["email"] == {"ok": False, "text": t5.NO_MAIL}, p["headline"])
        old = mt("TKT-H3", hours=50)
        reset(old)
        acts.rows.append({**act("TKT-H3", "system", "assignee_notified", 50), "details": "JIJI SAJITHA notified (WhatsApp sent + in-app)"})
        p = (await HM.told(row("TKT-H3")))["people"][0]
        ok("a ticket from before the e-mails existed still shows what its Activity kept: WhatsApp Sent, E-mail 'Not sent'",
           [(r["what"], r["whatsapp"]["text"], r["email"]["text"]) for r in p["rows"]] == [("When the ticket reached them", "Sent", "Not sent")], p["rows"])
        reset(mt("TKT-H4", status="pending_confirmation"), mt("TKT-H5", assigned_to=None), mt("TKT-H6", status="closed"))
        ok("the block is only on tickets open with a handler — not on one waiting for the store, unassigned or closed", [await HM.told(row(x)) for x in ("TKT-H4", "TKT-H5", "TKT-H6")] == [None, None, None])

        # 5 · an emergency ticket goes quiet again after the handler's first reply (the owner's case: TKT-2026-00046)
        em = mt("TKT-E1", hours=80, emergency=True, status="in_progress", handler_mail={"to": "110", "last_at": datetime.now(timezone.utc) - timedelta(hours=79.9), "n": 0,
                                                                                    "log": [{"at": datetime.now(timezone.utc) - timedelta(hours=79.9), "why": "first", "email": "sent", "whatsapp": "sent"}]})
        reset(em)
        acts.rows.append(act("TKT-E1", "110", "quick_reply", 78))
        cmts.rows.append(cmt("TKT-E1", "110", 23))
        r = await HM.run_handler_reminders(force=True)
        ok("emergency ticket, the handler replied and wrote again 23 hours ago: not quiet yet — no e-mail", r["sent"] == 0 and r["results"] == [] and sent["mail"] == [], r)
        older("TKT-E1", 7)
        r = await HM.run_handler_reminders(force=True)
        to, subject, body = (sent["mail"] or [(None, "", "")])[0]
        BODIES["silent"] = body
        hm = row("TKT-E1")["handler_mail"]
        ok("…30 hours without anything from the handler: a reminder e-mail — '[Nishka One] ⏳ Reminder · emergency ticket TKT-E1 has gone quiet', 'Reminder 1 · emergency ticket, no update from you for 30 hours'",
           r["sent"] == 1 and to == ["jiji@example.com"] and subject == "[Nishka One] ⏳ Reminder · emergency ticket TKT-E1 has gone quiet" and r["results"][0]["silent"] == ["TKT-E1"]
           and "Reminder 1 · emergency ticket, no update from you for 30 hours" in body and "This emergency ticket is still open and nothing has come from you for 24 hours or more." in body
           and "✓ Checking now" in body, (r, subject))
        wa = (sent["wa"] or [("", "")])[0]
        ok("pt.629 …and a WhatsApp at the same moment: '⏳ Emergency ticket gone quiet · TKT-E1 …' — nothing from you for 30 hours, a reminder every 24 hours, the link to the ticket",
           len(sent["wa"]) == 1 and wa[0] == "+971500000628" and wa[1].startswith("⏳ Emergency ticket gone quiet · TKT-E1 · KARAMA") and "Nothing has come from you on TKT-E1 for 30 hours." in wa[1]
           and "this reminder comes every 24 hours until you do" in wa[1] and wa[1].endswith("/tickets/TKT-E1") and r["results"][0]["whatsapp"] == {"TKT-E1": "sent"}, sent["wa"])
        ok("…kept on the ticket as a 'quiet' reminder and written in its Activity: 'Reminder e-mail 1 to JIJI SAJITHA — emergency ticket, no update for 30 hours · Sent · WhatsApp: Sent'",
           hm["n"] == 1 and [(e["why"], e.get("n")) for e in hm["log"]] == [("first", None), ("silent", 1)] and hm["log"][-1]["whatsapp"] == "sent"
           and [a["details"] for a in acts.rows if a["action"] == "handler_reminder"] == ["Reminder e-mail 1 to JIJI SAJITHA — emergency ticket, no update for 30 hours · Sent · WhatsApp: Sent"], hm)
        p = (await HM.told(row("TKT-E1")))["people"][0]
        ok("…the ticket's handler block lists it ('Quiet again — reminder e-mail #1', WhatsApp Sent · E-mail Sent) and says when the next one goes",
           [r["what"] for r in p["rows"]] == ["When the ticket reached them", "Quiet again — reminder e-mail #1"] and p["notes"][0].startswith("Jiji replied on ") and " · last update " in p["notes"][0]
           and p["rows"][1]["whatsapp"] == {"ok": True, "text": "Sent"} and p["rows"][1]["email"] == {"ok": True, "text": "Sent"}
           and re.fullmatch(r"Emergency ticket — a reminder e-mail and WhatsApp go again when nothing comes from them for 24 hours \(next after \d\d/\d\d/\d{4} \d\d:\d\d GST\)", p["notes"][1]), p["notes"])
        tok = toks.rows[-1]
        ok("…the 'Checking now' button of that e-mail works again (the earlier reply does not answer it); once the handler does something, it says 'Already noted'",
           tok.get("after") is not None and await HM.answered_at(tok, row("TKT-E1")) is None and await HM.answered_at({**tok, "after": None}, row("TKT-E1")) is not None, tok.get("after"))
        r = await HM.run_handler_reminders(force=True)
        ok("the next hourly run: nothing more (one reminder per 24 hours)", r["sent"] == 0 and len(sent["mail"]) == 1 and len(sent["wa"]) == 1, r)
        older("TKT-E1", 24.1)
        r = await HM.run_handler_reminders(force=True)
        ok("still quiet a day later: 'Reminder 2 · emergency ticket, no update from you for 2 days' — and so on every 24 hours until they do something or the ticket closes",
           r["sent"] == 1 and "Reminder 2 · emergency ticket, no update from you for 2 days" in sent["mail"][1][2] and row("TKT-E1")["handler_mail"]["n"] == 2
           and len(sent["wa"]) == 2 and "for 2 days" in sent["wa"][1][1], r)
        cmts.rows.append(cmt("TKT-E1", "110", 0))
        ok("…the handler writes an update: that answers the button, and the reminders stop", await HM.answered_at(toks.rows[-1], row("TKT-E1")) is not None and (await HM.run_handler_reminders(force=True))["sent"] == 0)
        older("TKT-E1", 24.1)
        r = await HM.run_handler_reminders(force=True)
        ok("…and start again when it has been quiet for another 24 hours ('Reminder 3')", r["sent"] == 1 and "Reminder 3 · emergency ticket, no update from you for 24 hours" in sent["mail"][2][2], r)

        base = dict(hours=80, emergency=True, status="in_progress")
        docs = [mt("TKT-Q1", **{**base, "emergency": False}), mt("TKT-Q2", **{**base, "status": "waiting_user"}), mt("TKT-Q3", **{**base, "status": "waiting_user"}),
                mt("TKT-Q4", **{**base, "status": "pending_confirmation"}), mt("TKT-Q5", **{**base, "status": "closed"}), mt("TKT-Q6", **base), mt("TKT-Q7", hours=30), mt("TKT-Q8", **{**base, "created_by": "9013"})]
        reset(*docs)
        acts.rows += [act(x, "110", "quick_reply", 70) for x in ("TKT-Q1", "TKT-Q2", "TKT-Q3", "TKT-Q4", "TKT-Q5", "TKT-Q6", "TKT-Q8")]
        cmts.rows += [cmt("TKT-Q3", "034", 26), cmt("TKT-Q6", "034", 2), cmt("TKT-Q6", "007", 1)]
        dry = await HM.run_handler_reminders(force=True, dry_run=True)
        r = await HM.run_handler_reminders(force=True)
        got = r["results"][0] if r["results"] else {}
        body = (sent["mail"] or [(None, "", "")])[0][2]
        ok("who gets it: an emergency ticket quiet for 24 hours (somebody else's comment does not count as the handler's update); one waiting for the store only once the store has answered "
           "and 24 hours passed. Never: a normal ticket after the first reply, one still waiting for the store's answer, one finished or closed, a QA ticket with a real handler",
           len(r["results"]) == 1 and got.get("tickets") == ["TKT-Q3", "TKT-Q6", "TKT-Q7"] and got.get("silent") == ["TKT-Q3", "TKT-Q6"]
           and dry["results"] == [{"employee_id": "110", "name": "JIJI SAJITHA", "tickets": ["TKT-Q3", "TKT-Q6", "TKT-Q7"], "silent": ["TKT-Q3", "TKT-Q6"], "action": "would_remind"}], r["results"])
        ok("a quiet emergency ticket and a ticket never replied to, same person, same hour: ONE e-mail — 'Reminder · 3 tickets are waiting for you' — each ticket says why "
           "('emergency ticket, no update from you for 26 hours' counts from the store's answer · 'no reply from you for 30 hours')",
           r["sent"] == 1 and len(sent["mail"]) == 1 and sent["mail"][0][1] == "[Nishka One] ⏳ Reminder · 3 tickets are waiting for you" and body.count("✓ Checking now") == 3
           and "Reminder 1 · emergency ticket, no update from you for 26 hours" in body and "Reminder 1 · emergency ticket, no update from you for 2 days" in body
           and "Reminder 1 · no reply from you for 30 hours" in body, sent["mail"][0][1] if sent["mail"] else r)
        ok("pt.629 …the WhatsApp goes for the two quiet emergency tickets only, one message each — the ticket never replied to stays e-mail only",
           sorted(w[1].split(" · ")[1] for w in sent["wa"]) == ["TKT-Q3", "TKT-Q6"] and got.get("whatsapp") == {"TKT-Q3": "sent", "TKT-Q6": "sent"}
           and "whatsapp" not in row("TKT-Q7")["handler_mail"]["log"][-1], [w[1][:60] for w in sent["wa"]])

        # 4 · Level 2 and Level 3 get the escalation by e-mail too
        x1 = mt("TKT-X1", hours=30)
        reset(x1)
        r = await te.run_ticket_escalations(force=True)
        to, subject, body = (sent["mail"] or [(None, "", "")])[0]
        BODIES["escalation"] = body
        hop = (row("TKT-X1").get("escalation_history") or [{}])[-1]
        ok("a ticket open past its Level 2 day: Level 2 gets WhatsApp + app bell as before AND an e-mail — '[Nishka One] ⚠ Ticket escalated to you (Level 2) · TKT-X1'",
           r["escalated"] == 1 and to == ["manzoor@example.com"] and subject == "[Nishka One] ⚠ Ticket escalated to you (Level 2) · TKT-X1" and len(sent["mail"]) == 1 and len(sent["wa"]) == 1
           and row("TKT-X1")["status"] == "escalated" and row("TKT-X1")["escalation_level"] == 2, (r.get("escalated"), subject))
        ok("…the e-mail names the ticket, the store, who raised it, who it is assigned to and why it came up; it has 'Open the ticket' and no 'Checking now' (that button is the handler's)",
           all(x in body for x in ("TKT-X1 card machine", "KARAMA", "RAISER NAME", "Assigned to", "JIJI SAJITHA", "Escalated to Level 2", "Level 2 informed. It is assigned to JIJI SAJITHA — please look into it.",
                                   "Open the ticket", "/tickets/TKT-X1", "you are the next level for this kind of ticket")) and "Checking now" not in body, body[:300])
        ok("…how it went is kept with the escalation and written in the Activity ('… E-mail: Sent.'); the handler and the requester are only told in the app, as before",
           hop.get("level") == 2 and hop["notified"][0]["email"] == "sent" and hop["notified"][0]["whatsapp"] == "sent" and all("email" not in n for n in hop["notified"][1:])
           and [a["details"] for a in acts.rows if a["action"] == "escalated"][0].endswith("Level 2 informed. E-mail: Sent.") and elog.rows[0]["notified"][0]["email"] == "sent", hop)
        board = await te._board_row(row("TKT-X1"), {"qa628": routes.rows[0]}, datetime.now(timezone.utc), await hours())
        ok("…the escalation board shows it went by 'WhatsApp + e-mail + app'", board["informed"][0]["via"].startswith("AHAMMED MANZOOR (WhatsApp + e-mail + app)"), board["informed"])
        r = await te.run_ticket_escalations(force=True)
        ok("the next hourly run: no second e-mail for the same level", r["escalated"] == 0 and len(sent["mail"]) == 1, r.get("escalated"))
        older("TKT-X1", 72)
        r = await te.run_ticket_escalations(force=True)
        hop = row("TKT-X1")["escalation_history"][-1]
        ok("past the Level 3 day: Level 3 is told — here a person with no e-mail address, so WhatsApp + bell go and the Activity says 'E-mail: No e-mail address on their profile.'",
           r["escalated"] == 1 and hop["level"] == 3 and hop["notified"][0]["email"] == "no email" and len(sent["mail"]) == 1 and len(sent["wa"]) == 2
           and [a["details"] for a in acts.rows if a["action"] == "escalated"][-1].endswith("E-mail: No e-mail address on their profile."), hop)
        x2 = mt("TKT-X2", hours=30, emergency=True)
        reset(x2)
        await te.run_ticket_escalations(force=True)
        ok("an emergency ticket says so in the subject", bool(sent["mail"]) and sent["mail"][0][1] == "[Nishka One] ⚠ Ticket escalated to you (Level 2) · TKT-X2 · EMERGENCY" and "HIGH · EMERGENCY" in sent["mail"][0][2],
           sent["mail"][0][1] if sent["mail"] else "")
        x3 = mt("TKT-X3", hours=30, created_by="9013")
        reset(x3)
        await te.run_ticket_escalations(force=True)
        hop = (row("TKT-X3").get("escalation_history") or [{}])[-1]
        ok("a QA account's ticket never reaches a real Level 2: no WhatsApp, no bell, no e-mail", sent["mail"] == [] and sent["wa"] == [] and not [n for n in notes.rows if str(n.get("recipient_employee_id") or n.get("employee_id")) not in QA] and hop["notified"][0]["email"] == "skipped (QA ticket)", hop)
    finally:
        te.db, HM.db, te.create_notification, AE._person, whatsapp_service.send_whatsapp_text, email_service.send_email, HM.engine_settings, PA._contacts, te.engine_settings = real[:9]
        os.environ["SAFETY_MODE"] = real[9] or "true"


# ───────────────────────── 6 · the desk: department wording · handler block over the API ─────────────────────────
def desk_part(Ad, St):
    from routes.ticket_desk import dept_word
    words = {d: dept_word({"routed_to_department": d}) for d in ("HR Department", "IT Department", "Finance Department", "Marketing Department", "Inventory Department", "General Support", "", None)}
    ok("the department a ticket is with, in a word: HR · IT · Finance · Marketing · Inventory · General Support (nothing when unknown)",
       words == {"HR Department": "HR", "IT Department": "IT", "Finance Department": "Finance", "Marketing Department": "Marketing", "Inventory Department": "Inventory", "General Support": "General Support", "": "", None: ""}, words)
    d = {k: get(f"/ticket-desk/{k}", Ad).json() for k in (HR, IT, GEN)}
    hr_ids = {p["employee_id"] for p in d[HR]["it_people"]}
    it_only = set(db.users.distinct("employee_id", {"department": "IT", "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}))
    chain = {str((lv or {}).get("employee_id")) for r in db.ticket_routing_settings.find({"category": "hr_admin"}) for lv in (r.get("level_1"), r.get("level_2"), r.get("level_3"))}
    ok("the ticket desk tells the app which department it is — HR ticket 'HR', IT ticket 'IT', a general one 'General Support' — and offers that department's people to reassign to "
       "(an HR ticket: the HR staff and its Level 1–3, no IT engineers)", [d[HR]["dept"], d[IT]["dept"], d[GEN]["dept"]] == ["HR", "IT", "General Support"] and "110" in hr_ids
       and not (hr_ids & it_only) - chain and d[HR]["actions"]["reassign"]["ok"] is True, (d[HR].get("dept"), sorted(hr_ids)[:12]))
    dn = get(f"/ticket-desk/{DONE}", Ad).json()
    r = post(f"/ticket-desk/{DONE}/reassign", Ad, {"to": "9012"})
    ok("a closed HR ticket: 'Only open tickets with HR can be reassigned' (it used to say IT)", dn["actions"]["reassign"]["why"] == "Only open tickets with HR can be reassigned"
       and r.status_code == 400 and r.json()["detail"] == "Only open tickets with HR can be reassigned", (dn["actions"]["reassign"], r.text[:100]))
    t = get(f"/tickets/{HR}", St).json()["ticket"]
    p = ((t.get("handler_told") or {}).get("people") or [{}])[0]
    ok("over the API the open ticket carries the handler block for whoever opens it: 'Only the app bell reached …' with the reasons, the app-bell count, and that the handler replied",
       t["handler_told"]["kind"] == "handler" and p["employee_id"] == "9011" and p["ok"] is False and p["headline"].startswith("Only the app bell reached ")
       and "WhatsApp: no mobile number on their profile; e-mail: no e-mail address on their profile" in p["headline"] and p["rows"][0]["bell"] == {"ok": True, "text": "Sent"}
       and p["bell"]["count"] == 1 and p["replied"] is True and p["notes"][1] == "The automatic reminder e-mails have stopped" and t.get("approver_told") is None, p)
    ok("…a closed ticket has no handler block", get(f"/tickets/{DONE}", St).json()["ticket"].get("handler_told") is None)
    e = post(f"/ticket-desk/{IT}/escalate", Ad, {"note": "QA628"})
    hop = (db.tickets.find_one({"ticket_id": IT}).get("escalation_history") or [{}])[-1]
    line = db.ticket_activity.find_one({"ticket_id": IT, "action": "escalated", "created_at": {"$gte": START}}, sort=[("created_at", -1)]) or {}
    ok("'Escalate now' in the portal sends the e-mail the same way — on a QA ticket the real Level 2 is not written to at all (kept as 'skipped (QA ticket)')",
       e.status_code == 200 and hop.get("manual") is True and hop["notified"][0].get("email") == "skipped (QA ticket)" and line.get("details", "").endswith("E-mail: skipped (QA ticket).")
       and db.notifications.count_documents({"reference_id": IT, "recipient_employee_id": {"$nin": QA}, "created_at": {"$gte": START}}) == 0, (e.status_code, e.text[:150], hop.get("notified")))


# ───────────────────────── 7 · the screens ─────────────────────────
async def app_open(b, eid, errs, wait="module-helpdesk"):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(u.PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T(wait)).first.wait_for(timeout=120000)
    return ctx, pg


async def screens(b, errs, Ad, tid):
    el = lambda pg, i: pg.locator(T(i))   # noqa: E731
    # the planner
    ctx, pg = await app_open(b, "9012", errs)
    await el(pg, "module-training").first.wait_for(timeout=120000)
    ok("phone app · Home has the Training module (and the chat button)", await el(pg, "chat-home-btn").count() == 1 and await el(pg, "module-leadership-reports").count() == 0)
    await pg.screenshot(path=SS + "home_planner.jpg", quality=40, type="jpeg")
    await el(pg, "module-training").first.click()
    await el(pg, "training-start-btn").first.wait_for(timeout=120000)
    ok("…Training opens: 'Start a training', the calendar, the attendance report and 'My trainings'", await el(pg, "training-home-calendar").count() == 1 and await el(pg, "training-home-report").count() == 1
       and await el(pg, f"training-mine-{tid}").count() == 1)
    await el(pg, "training-start-btn").first.click()
    await el(pg, "training-start-title").first.fill("QA628 Hallmark reading")
    await el(pg, "training-plan-date-input").first.fill(D3.strftime("%d/%m/%Y"))
    await el(pg, "training-plan-time-start").first.click()
    await el(pg, "training-plan-time-h-10").first.click()
    await el(pg, "training-plan-time-len-2").first.click()
    await el(pg, "training-plan-time-done").first.click()
    await el(pg, "training-plan-place").first.fill("QA628 ROOM 2")
    await el(pg, "training-plan-text").first.fill("Reading hallmarks on old stock")
    await el(pg, "training-plan-save").first.click()
    await el(pg, "training-plan-error").first.wait_for(timeout=30000)
    ok("…the form asks for at least one member of staff", (await el(pg, "training-plan-error").first.inner_text()).startswith("Add the staff who attend"))
    await el(pg, "training-plan-staff-search").first.fill("9013")
    await el(pg, "training-plan-staff-add-9013").first.wait_for(timeout=30000)
    await el(pg, "training-plan-staff-add-9013").first.click()
    await pg.screenshot(path=SS + "start_form.jpg", quality=40, type="jpeg", full_page=True)
    await el(pg, "training-plan-save").first.click()
    await el(pg, "training-start-done").first.wait_for(timeout=60000)
    new = db.tickets.find_one({"training.own": True, "title": "QA628 Hallmark reading", "created_at": {"$gte": START}}, {"_id": 0}) or {}
    MADE.append(new.get("ticket_id"))
    msg = await el(pg, "training-start-done").first.inner_text()
    await el(pg, f"training-mine-{new.get('ticket_id')}").first.wait_for(timeout=60000)
    ok("…the planner fills the form and presses 'Start and tell the staff': the training exists, the screen says 'Training planned for … — 1 told' and lists it under My trainings",
       bool(new) and new["training"]["plan"]["date"] == D3.isoformat() and new["training"]["plan"]["start"] == "10:00" and new["training"]["plan"]["end"] == "12:00" and msg.startswith("Training planned for")
       and msg.endswith("1 told") and await el(pg, f"training-mine-{new.get('ticket_id')}").count() == 1, msg)
    await pg.screenshot(path=SS + "training_planner.jpg", quality=40, type="jpeg", full_page=True)
    await el(pg, "training-home-calendar").first.click()
    await el(pg, "training-calendar").first.wait_for(timeout=60000)
    await el(pg, f"training-cal-item-{new.get('ticket_id')}").first.wait_for(timeout=60000)
    ok("…and it is on the training calendar", True)
    await ctx.close()

    # an employee on the training
    ctx, pg = await app_open(b, "9013", errs)
    await el(pg, "module-training").first.click()
    await el(pg, f"training-mine-{new.get('ticket_id')}").first.wait_for(timeout=120000)
    state = await el(pg, f"training-mine-state-{new.get('ticket_id')}").first.inner_text()
    done = await el(pg, f"training-mine-state-{tid}").first.inner_text()
    ok("phone app · an employee opens Training: no 'Start a training', no planning tools — their own trainings: 'Coming up' with the place, and the one they attended",
       await el(pg, "training-start-btn").count() == 0 and await el(pg, "training-tools").count() == 0 and state == "Coming up" and done == "You attended"
       and await el(pg, f"training-mine-place-{new.get('ticket_id')}").first.inner_text() == "QA628 ROOM 2", (state, done))
    await pg.screenshot(path=SS + "training_staff.jpg", quality=40, type="jpeg", full_page=True)
    await pg.goto(f"{BASE}/tickets/{HR}", wait_until="domcontentloaded")
    await el(pg, "handler-told").first.wait_for(timeout=180000)
    head = await el(pg, "handler-told-headline-9011").first.inner_text()
    note = await el(pg, "handler-told-note-9011-1").first.inner_text()
    ok("phone app · the open ticket shows 'Handler alerts · what QA-MANAGER (TEST) was sent' with the headline, the three channels and whether reminders still run",
       head.startswith("Only the app bell reached") and note == "The automatic reminder e-mails have stopped" and await el(pg, "handler-told-wa-9011-0").count() == 1
       and await el(pg, "handler-told-mail-9011-0").count() == 1 and await el(pg, "handler-told-bell-9011-0").count() == 1 and await el(pg, "approver-told").count() == 0, (head, note))
    await el(pg, "handler-told").first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "handler_block.jpg", quality=40, type="jpeg")
    await ctx.close()

    # Team Chat unticked → the Home button goes
    p0 = (db.user_rbac_overrides.find_one({"employee_id": "9013"}, {"_id": 0}) or {}).get("permissions") or {}
    tick(Ad, "9013", {**p0, "chat": [], "training": []})
    ctx, pg = await app_open(b, "9013", errs)
    await el(pg, "module-helpdesk").first.wait_for(timeout=120000)
    await pg.wait_for_timeout(2500)
    gone = (await el(pg, "chat-home-btn").count(), await el(pg, "module-training").count())
    tick(Ad, "9013", p0)
    ok("phone app · Team Chat and Training unticked for a person in the Permission Center: the chat button and the Training tile are gone from their Home screen", gone == (0, 0), gone)
    await pg.screenshot(path=SS + "home_unticked.jpg", quality=40, type="jpeg")
    await ctx.close()

    # the admin: desk wording, leadership hub, helpdesk boards
    ctx, pg = await app_open(b, "9001", errs)
    await el(pg, "module-leadership-reports").first.wait_for(timeout=120000)
    await el(pg, "module-leadership-reports").first.click()
    await el(pg, "leadership-reports").first.wait_for(timeout=60000)
    ok("phone app · the Super Admin has the Leadership Reports tile; it opens the three reports",
       [await el(pg, f"leadership-report-{k}").count() for k in ("gp-alerts", "gold-analysis", "discount-leaderboard")] == [1, 1, 1])
    await pg.goto(f"{BASE}/modules/tickets-hub", wait_until="domcontentloaded")
    await el(pg, "escalation-board-entry").first.wait_for(timeout=120000)
    ok("phone app · Helpdesk lists the boards this person has: escalation board, approval speed, mistakes report",
       await el(pg, "approval-speed-entry").count() == 1 and await el(pg, "mistakes-report-entry").count() == 1)
    for tk, want in ((HR, "Reassign to another HR person"), (GEN, "Reassign to another General Support person")):
        await pg.goto(f"{BASE}/tickets/{tk}", wait_until="domcontentloaded")
        await el(pg, "desk-reassign-btn").first.wait_for(timeout=180000)
        txt = (await el(pg, "desk-reassign-btn").first.inner_text()).split("\n")[-1].strip()   # the first line is the icon glyph
        ok(f"phone app · the desk button on {'an HR' if tk == HR else 'a general'} ticket reads '{want}'", txt == want, txt)
    await el(pg, "desk-reassign-btn").first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "desk_wording.jpg", quality=40, type="jpeg")
    await ctx.close()

    # the portal
    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_timeout(2500)
    await u.go(pg, "permission-center", T("row-chat"))
    rows = {k: await pg.locator(T(f"row-{k}")).count() for k in ("chat", "training", "escalation_board", "mistakes_report", "approval_speed", "leadership_reports")}
    txt = await pg.locator(T("row-escalation_board")).first.inner_text()
    ok("portal · the Permission Center matrix has the six new lines", all(v == 1 for v in rows.values()) and "Helpdesk — Escalation Board" in txt, rows)
    await pg.locator(T("row-chat")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_perms.jpg", quality=40, type="jpeg")
    await u.go(pg, "ticket-dashboard", "#content")
    await pg.evaluate(f"tkOpen('{HR}')") if await pg.evaluate("typeof tkOpen === 'function'") else None
    try:
        await pg.wait_for_selector(T("tk-desk-handler"), timeout=60000)
        head = await pg.inner_text(T("tk-desk-handler-headline-9011"))
        sel = await pg.inner_text(T("tk-desk-to"))
        ok("portal · the ticket desk shows the handler block and the picker reads 'Reassign to another HR person…'", head.startswith("⚠ Only the app bell reached") and "Reassign to another HR person…" in sel, (head, sel[:60]))
        await pg.locator(T("tk-desk-handler")).first.scroll_into_view_if_needed()
        await pg.screenshot(path=SS + "portal_desk.jpg", quality=40, type="jpeg")
    except Exception as e:  # noqa: BLE001
        ok("portal · the ticket desk shows the handler block and the picker reads 'Reassign to another HR person…'", False, repr(e)[:200])
    await ctx.close()


async def main():
    errs = []
    rbac0 = {e: db.user_rbac_overrides.find_one({"employee_id": e}) for e in QA}
    marks0 = db.tickets.count_documents({"ticket_id": {"$nin": TICKETS}, "handler_mail": {"$exists": True}})
    esc0 = db.ticket_escalation_log.count_documents({})
    tok0 = db.ticket_handler_tokens.count_documents({})
    own0 = db.tickets.count_documents({"training.own": True, "created_by": {"$nin": QA}})
    seed()
    tid = ""
    try:
        await lines_part()
        Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
        perms_http(Ad, Dr, St)
        tid = training_part(Ad, Mg, Dr, St)
        await training_rules(tid, Dr, St, Mg)
        await mail_part()
        ok("the in-memory part wrote nothing real: no ticket marked, no escalation logged, no link, no bell", db.tickets.count_documents({"ticket_id": {"$nin": TICKETS}, "handler_mail": {"$exists": True}}) == marks0
           and db.ticket_escalation_log.count_documents({}) == esc0 and db.ticket_handler_tokens.count_documents({}) == tok0
           and db.notifications.count_documents({"reference_id": {"$regex": "^TKT-(H|E|Q|X)[0-9]"}}) == 0)
        desk_part(Ad, St)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await screens(b, errs, Ad, tid)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e)[:300])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc)
        db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": ""}})
        db.tickets.update_many({"$or": [{"ticket_id": {"$in": TICKETS}}, {"training.own": True, "created_by": {"$in": QA}}]}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})
        for e, doc in rbac0.items():   # the QA accounts' own ticks exactly as they were
            if doc:
                db.user_rbac_overrides.replace_one({"employee_id": e}, doc, upsert=True)
        told_real = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}, "$or": [{"reference_id": {"$in": TICKETS}}, {"reference_id": {"$regex": "^TKT-QA-TR-"}}]})
        ok("clean-up: the QA tickets and trainings are closed, the QA planner stand-in is removed, the QA accounts' ticks are as before; no real ticket, person or training was touched",
           db.tickets.count_documents({"ticket_id": {"$in": TICKETS}, "status": "closed"}) == 4 and told_real == 0 and db.tickets.count_documents({"training.own": True, "created_by": {"$in": QA}, "status": {"$ne": "closed"}}) == 0
           and db.tickets.count_documents({"training.own": True, "created_by": {"$nin": QA}}) == own0 and "qa_planner_id" not in (db.helpdesk_engine_settings.find_one({"key": "training"}) or {})
           and {e: (db.user_rbac_overrides.find_one({"employee_id": e}) or {}).get("permissions") for e in QA} == {e: (d or {}).get("permissions") for e, d in rbac0.items()}
           and db.tickets.count_documents({"ticket_id": {"$nin": TICKETS}, "handler_mail": {"$exists": True}}) == marks0, told_real)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
