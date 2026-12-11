"""pt.639 — (1) Level 1 can be several people who share the new tickets ('fewest open tickets' or 'strict turns'), one person works as before;
(2) a line's own 'backup after' hours; (3) the same person / backup on several lines at once; (4) away cover (approved leave → backup, else Level 1);
(5) Workload (open tickets per person and issue type) + 'Spread the load'; (6) a WhatsApp voice message is answered like a typed question, the
reply starts with what was heard; (7) the phone app's Task Management card opens the Tasks screen.
ONLY QA DATA: category `qa639_desk` (left inactive), tickets TKT-QA639-* and TEST-… tickets (left closed), leave LV-QA639-AWAY of QA 9012 (left
cancelled, moved to 2031), accounts 9001 / 9011 / 9012 / 9013. 9001 gets a made-up mobile for the voice part and it is put back. NOTHING IS DELETED.
Run:  nohup python3 /app/tests/t639_level1_share_workload_voice.py > /tmp/t639.log 2>&1 &   (~6 min; alone)."""
import asyncio
import io
import os
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/639_", u.ok
API = BASE + "/api"
login, txt = t5.login, t5.txt
UAE = timedelta(hours=4)
CAT = "qa639_desk"
MGR, DIR, ADM, STAFF = "QA-MANAGER (TEST)", "QA-DIRECTOR (TEST)", "QA-ADMIN (TEST)", "QA-STAFF (TEST)"
LINES = [("Q639A", "QA639 plain line", "medium", 24, "", "", None),
         ("Q639B", "QA639 own person and backup", "high", 6, "9012", "9011", 1.5),
         ("Q639C", "QA639 own person only", "medium", 24, "9012", "", None),
         ("Q639D", "QA639 Level 1 and backup", "low", 48, "", "9012", None)]
NAME = {c: n for c, n, *_ in LINES}
S = [f"TKT-QA639-S{i}" for i in range(1, 6)]
W1, N1, F1, P1, U1, HRS, COV, X1, X2 = (f"TKT-QA639-{x}" for x in ("W1", "N1", "F1", "P1", "U1", "HRS", "COV", "X1", "X2"))
TICKETS = S + [W1, N1, F1, P1, U1, HRS, COV, X1, X2]
MADE = []
LEAVE = "LV-QA639-AWAY"
PHONE = "971500000639"
TODAY = (datetime.now(timezone.utc) + UAE).date()
UNTIL = (TODAY + timedelta(days=2)).isoformat()
UNTIL_DMY = f"{UNTIL[8:10]}/{UNTIL[5:7]}/{UNTIL[:4]}"


def types(over=None, ids=True):
    over, out = over or {}, []
    for code, name, pr, sla, h, b, hrs in LINES:
        t = {"code": code, "name": name, "priority": pr, "sla_hours": sla}
        if ids:
            t.update({"handler_id": h, "backup_id": b, "backup_hours": hrs or 0})
        t.update(over.get(code) or {})
        out.append(t)
    return out


def line(code):
    c = db.ticket_categories.find_one({"category_id": CAT}) or {}
    return next((t for t in c.get("types") or [] if t["code"] == code), {})


def routing():
    return db.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0}) or {}


def ddmm(d):
    return (d + UAE).strftime("%d/%m/%Y %H:%M")


def put_routing(H, more=None, share=None, l1="9011", **kw):
    body = {"category": CAT, "level_1": {"employee_id": l1, "escalate_after_days": 0} if l1 else None, "level_2": {"employee_id": "9001", "escalate_after_days": 1}, "level_3": None, **kw}
    if more is not None:
        body["level_1_more"] = more
    if share is not None:
        body["share_by"] = share
    return requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=H, json=body, timeout=120)


def bells(tid, since):
    return sorted((n["recipient_employee_id"], n["notification_type"], n["title"]) for n in db.notifications.find({"reference_id": tid, "created_at": {"$gte": since.replace(tzinfo=None) - timedelta(seconds=5)}}))


def close(ids):
    db.tickets.update_many({"ticket_id": {"$in": list(ids)}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc), "qa": "t639"}})


def doc(tid, title, code="Q639A", to="9011", hours=1.0, status="assigned", **kw):
    at = datetime.now(timezone.utc) - timedelta(hours=hours)
    name = {"9011": MGR, "9012": DIR, "9001": ADM, None: None}[to]
    return t5.ticket_doc(tid, title, status=status, **{
        "category": CAT, "type_code": code, "type_name": NAME[code], "assigned_to": to, "assigned_to_name": name, "assigned_by": "system" if to else None, "assigned_at": at if to else None,
        "created_at": at - timedelta(minutes=5), "type_route": None, "escalation_level": 1 if to else 0, "qa": "t639",   # not `is_test`: test tickets are kept out of every count
        "escalation_history": [{"level": 1, "employee_id": to, "employee_name": name, "assigned_at": at.isoformat()}] if to else [], **kw})


def put(d):
    db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)


def fresh_activity():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    for col in ("ticket_activity", "ticket_comments"):
        db[col].update_many({"ticket_id": {"$in": TICKETS}}, {"$set": {"ticket_id": f"old-t639-{stamp}"}})


# ───────────────────────── 1 · several people in Level 1 ─────────────────────────
def routing_part(Ad, Mg, St):
    body = {"name": "QA639 Desk", "icon": "help-circle-outline", "color": "#607D8B", "description": "QA639 — test category, not for real tickets", "routes_to": "general", "types": types()}
    if db.ticket_categories.find_one({"category_id": CAT}):
        r = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={**body, "is_active": True}, timeout=120)
    else:
        r = requests.post(f"{API}/ticket-categories", headers=Ad, json={**body, "category_id": CAT}, timeout=120)
    db.ticket_routing_settings.update_one({"category": CAT}, {"$unset": {"turn_last": "", "level_1_more": "", "share_by": ""}})
    one = put_routing(Ad)
    was = routing()
    ok("one person in Level 1 works as before: saving without the new fields keeps a single Level 1 person and nothing about sharing",
       r.status_code == 200 and one.status_code == 200 and was["level_1"]["employee_id"] == "9011" and "level_1_more" not in was and "share_by" not in was, (r.status_code, r.text[:200], was))
    two = put_routing(Ad, more=["9012"], share="fewest")
    got = routing()
    api = requests.get(f"{API}/ticket-routing-settings/{CAT}", headers=Ad, timeout=120).json()
    ok("a second Level 1 person can be added: both are kept with their names, in the order entered, with how they share ('fewest open tickets')",
       two.status_code == 200 and got["level_1"]["employee_name"] == MGR and got["level_1_more"] == [{"employee_id": "9012", "employee_name": DIR}] and got["share_by"] == "fewest"
       and api.get("level_1_more") == got["level_1_more"] and api.get("share_by") == "fewest", (two.status_code, two.text[:200], got))
    bad = {"twice": put_routing(Ad, more=["9011"]), "unknown": put_routing(Ad, more=["NOBODY-639"]), "nofirst": put_routing(Ad, more=["9012"], l1=None),
           "many": put_routing(Ad, more=["9012", "9013", "9001", "X1", "X2"]), "share": put_routing(Ad, more=["9012"], share="random")}
    said = {k: (v.status_code, v.json().get("detail")) for k, v in bad.items()}
    ok("refused with a clear reason and nothing saved: the same person twice · someone not on the staff list · more people without a first one · more than five · an unknown way of sharing",
       said == {"twice": (400, "The same person is entered twice in Level 1"), "unknown": (400, "Level 1: employee NOBODY-639 is not on the active staff list"),
                "nofirst": (400, "Pick the first Level 1 person before adding more"), "many": (400, "At most 5 people can share Level 1"),
                "share": (400, "Share the tickets by 'fewest' (fewest open tickets) or 'turns' (one after another)")}
       and routing()["level_1_more"] == got["level_1_more"] and routing()["level_1"]["employee_id"] == "9011", said)
    old = put_routing(Ad)   # an older page still open: it does not send the new fields
    kept = routing()
    no = put_routing(St, more=["9013"], share="turns")
    no2 = put_routing(Mg, more=["9013"], share="turns")
    ok("a page that does not send the new fields changes nothing about them; ordinary staff and a Level 1 person cannot change the routing",
       old.status_code == 200 and kept["level_1_more"] == got["level_1_more"] and kept["share_by"] == "fewest" and no.status_code in (401, 403) and no2.status_code in (401, 403)
       and routing()["level_1_more"] == got["level_1_more"], (old.status_code, no.status_code, no2.status_code))
    dup = put_routing(Ad, more=["9012", " 9012 ", ""], share="turns")
    d = routing()
    back1 = put_routing(Ad, more=[], share="fewest")
    single = routing()
    again = put_routing(Ad, more=["9012"], share="fewest")
    ok("a name entered twice among the extra people counts once; emptying the extra people makes it one person again (and they can be added back)",
       dup.status_code == 200 and d["level_1_more"] == [{"employee_id": "9012", "employee_name": DIR}] and d["share_by"] == "turns" and back1.status_code == 200 and single["level_1_more"] == []
       and again.status_code == 200 and routing()["level_1_more"] == got["level_1_more"], (dup.status_code, d, single))


# ───────────────────────── 2 · a line's own 'backup after' hours ─────────────────────────
async def hours_part(Ad):
    from database import db as adb
    from routes import ticket_type_route as TR
    cats = requests.get(f"{API}/ticket-categories-all", headers=Ad, timeout=120).json()
    mine = {t["code"]: t.get("backup_hours") for t in next(c for c in cats if c["category_id"] == CAT)["types"]}
    ok("'Backup after' hours are kept on the line; a line left empty has none (= its SLA hours)", mine == {"Q639A": None, "Q639B": 1.5, "Q639C": None, "Q639D": None}, mine)
    bad = {k: requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q639B": {"backup_hours": v}})}, timeout=120) for k, v in (("big", 800), ("neg", -1))}
    msg = "Q639B: 'backup after' must be between 0 and 720 hours (empty = the line's SLA hours)"
    keep = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q639A": {"sla_hours": 30}}, ids=False)}, timeout=120)
    ok("hours outside 0–720 are refused with the line named; a page that does not send the hours leaves them as they are",
       all(v.status_code == 400 and v.json()["detail"] == msg for v in bad.values()) and keep.status_code == 200 and line("Q639B").get("backup_hours") == 1.5 and line("Q639A")["sla_hours"] == 30,
       ({k: (v.status_code, v.text[:120]) for k, v in bad.items()}, keep.status_code))
    requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types()}, timeout=120)
    R = await adb.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    L = {t["code"]: t for t in (await adb.ticket_categories.find_one({"category_id": CAT}))["types"]}
    b, bem, d, dem = (await TR.first_person(L["Q639B"], R), await TR.first_person(L["Q639B"], R, emergency=True), await TR.first_person(L["Q639D"], R), await TR.first_person(L["Q639D"], R, emergency=True))
    ok("a new ticket carries the line's own hours (1.5 h) instead of its SLA hours (6 h); a line without them uses its SLA hours (48 h), 24 h at most for an emergency",
       b["employee_id"] == "9012" and b["route"]["after_hours"] == 1.5 and b["route"]["backup_id"] == "9011" and bem["route"]["after_hours"] == 1.5
       and d["route"]["after_hours"] == 48 and dem["route"]["after_hours"] == 24, (b, d["route"], dem["route"]))
    put(doc(HRS, "QA639 keeps its hours", code="Q639B", to="9012", hours=1.0, type_route=b["route"]))
    fresh_activity()
    ch = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q639B": {"backup_hours": 0.5}})}, timeout=120)
    t = db.tickets.find_one({"ticket_id": HRS})
    due = t["assigned_at"].replace(tzinfo=timezone.utc) + timedelta(hours=1.5)
    L2 = {x["code"]: x for x in (await adb.ticket_categories.find_one({"category_id": CAT}))["types"]}
    new = await TR.first_person(L2["Q639B"], R)
    dry = await TR.run_backup_handover(force=True, dry_run=True, only=HRS)
    plan = (requests.get(f"{API}/tickets/{HRS}", headers=Ad, timeout=120).json().get("ticket") or {}).get("escalation_plan") or {}
    step = next((s for s in plan.get("steps") or [] if s["key"] == "backup"), {})
    ok("changing a line's hours touches only new tickets: the open ticket keeps the 1.5 h it was raised with (not yet due after 1 h, though the line now says 0.5 h); a new one gets 0.5 h",
       ch.status_code == 200 and t["type_route"]["after_hours"] == 1.5 and new["route"]["after_hours"] == 0.5 and dry["results"][0]["action"] == "none"
       and dry["results"][0]["due_ddmm"] == ddmm(due) and step.get("on") == ddmm(due), (ch.status_code, new["route"], dry["results"], step))
    zero = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q639B": {"backup_hours": 0}})}, timeout=120)
    gone = "backup_hours" not in line("Q639B")
    requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types()}, timeout=120)
    ok("emptying the hours puts the line back on its SLA hours (and they can be set again)", zero.status_code == 200 and gone and line("Q639B").get("backup_hours") == 1.5, (zero.status_code, line("Q639B")))
    close([HRS])


# ───────────────────────── 3 · open tickets per person ─────────────────────────
def seed_load():
    for i, tid in enumerate(S):   # S1 waits longest; S3 is an emergency
        put(doc(tid, f"QA639 untouched {i + 1}", hours=5 - i, **({"emergency": True, "emergency_due": datetime.now(timezone.utc) + timedelta(hours=20)} if tid == S[2] else {})))
    put(doc(W1, "QA639 being worked on", hours=6, status="in_progress", started_at=datetime.now(timezone.utc) - timedelta(hours=5)))
    put(doc(N1, "QA639 sent to a named person", code="Q639C", hours=6,
            type_route={"type_code": "Q639C", "handler_id": "9011", "handler_name": MGR, "own": True, "backup_id": None, "backup_name": None, "after_hours": 24.0, "backup_at": None}))
    put(doc(F1, "QA639 fixed owner", hours=6, fixed_owner=True))
    put(doc(P1, "QA639 the other person's ticket", to="9012", hours=2))
    put(doc(U1, "QA639 with nobody yet", to=None, hours=2, status="open"))
    fresh_activity()


def dept(H):
    r = requests.get(f"{API}/ticket-workload", headers=H, timeout=120)
    return r, next((d for d in (r.json().get("departments") or []) if d["category"] == CAT), None) if r.status_code == 200 else None


def workload_part(Ad, Mg, Dr, St):
    r, d = dept(Ad)
    P = {p["employee_id"]: p for p in (d or {}).get("people") or []}
    Ln = {t["code"]: t for t in (d or {}).get("types") or []}
    ok("Workload (admin): the department's open tickets per person — how many, how many not started, and split by issue type — with the tickets nobody holds counted apart",
       r.status_code == 200 and r.json()["all_departments"] is True and r.json()["can_manage"] is True and d["open"] == 10 and d["unassigned"] == 1
       and d["level_1"] == [MGR, DIR] and d["share_by"] == "fewest" and d["can_spread"] is True
       and (P["9011"]["open"], P["9011"]["not_started"], P["9011"]["role"], P["9011"]["away_until"]) == (8, 7, "Level 1", None)
       and P["9011"]["types"] == [{"code": "Q639A", "name": NAME["Q639A"], "n": 7}, {"code": "Q639C", "name": NAME["Q639C"], "n": 1}]
       and (P["9012"]["open"], P["9012"]["not_started"], P["9012"]["role"]) == (1, 1, "Level 1") and [p["employee_id"] for p in d["people"]] == ["9011", "9012"], (r.status_code, d))
    ok("…and per issue type: how many are open, who new ones go to, the backup and after how many hours",
       (Ln["Q639A"]["open"], Ln["Q639A"]["goes_to"], Ln["Q639A"]["backup"]) == (8, "Level 1", None)
       and [(h["employee_id"], h["n"]) for h in Ln["Q639A"]["holders"]] == [("9011", 7), ("9012", 1)]
       and (Ln["Q639B"]["open"], Ln["Q639B"]["goes_to"], Ln["Q639B"]["backup"], Ln["Q639B"]["backup_hours"]) == (0, DIR, MGR, 1.5)
       and (Ln["Q639C"]["open"], Ln["Q639C"]["goes_to"], Ln["Q639C"]["backup_hours"]) == (1, DIR, None)
       and (Ln["Q639D"]["goes_to"], Ln["Q639D"]["backup"], Ln["Q639D"]["backup_hours"]) == ("Level 1", DIR, 48), Ln)
    ok("the view carries numbers and names only — no ticket title, text or number", "untouched" not in r.text and "TKT-QA639" not in r.text and "description" not in r.text)
    rm, dm = dept(Mg)
    rd, dd = dept(Dr)
    rs = requests.get(f"{API}/ticket-workload", headers=St, timeout=120)
    ok("who may open it: a department's Level 1 people see their own department only (and cannot spread the load); ordinary staff are refused",
       rm.status_code == 200 and rm.json()["all_departments"] is False and [x["category"] for x in rm.json()["departments"]] == [CAT] and dm["can_spread"] is False and dm["open"] == 10
       and rd.status_code == 200 and [x["category"] for x in rd.json()["departments"]] == [CAT] and rm.json()["can_manage"] is False
       and rs.status_code == 403 and rs.json()["detail"] == "The workload view is for a department's Level 1, 2 and 3 people, HR and admins",
       (rm.status_code, [x["category"] for x in (rm.json().get("departments") or [])], rs.status_code, rs.text[:160]))
    acc = {k: requests.get(f"{API}/helpdesk/boards-access", headers=h, timeout=120).json().get("workload") for k, h in (("9001", Ad), ("9011", Mg), ("9012", Dr), ("9013", St))}
    ok("the phone app is told who gets the Workload entry", acc == {"9001": True, "9011": True, "9012": True, "9013": False}, acc)


# ───────────────────────── 4 · who gets the next ticket ─────────────────────────
async def pick_part():
    from database import db as adb
    from routes import ticket_type_route as TR, tickets as TK
    R = await adb.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    one = await TR.level_1_pick({"category": CAT, "level_1": R["level_1"]})
    few = await TR.level_1_pick(R)
    three = {**R, "level_1_more": R["level_1_more"] + [{"employee_id": "9013", "employee_name": STAFF}]}
    few3 = await TR.level_1_pick(three)
    ok("who gets the next ticket · one person: that person, no note · 'fewest open tickets': the one holding fewest (9012 with 1 against 8); with a third person who holds none, that one",
       one == {"employee_id": "9011", "name": MGR} and few == {"employee_id": "9012", "name": DIR, "note": "Shared between 2 Level 1 people — fewest open tickets (1)"}
       and few3 == {"employee_id": "9013", "name": STAFF, "note": "Shared between 3 Level 1 people — fewest open tickets (0)"}, (one, few, few3))
    tie = await TR.level_1_pick({"category": "qa639-nothing-open", "level_1": R["level_1"], "level_1_more": R["level_1_more"]})
    gone = await TR.level_1_pick({**R, "level_1_more": [{"employee_id": "NOBODY-639", "employee_name": "Left"}]})
    none = await TR.level_1_pick({"category": CAT})
    ok("…equal numbers → the first person entered · someone who has left is not counted · no Level 1 at all → nobody",
       tie["employee_id"] == "9011" and tie["note"] == "Shared between 2 Level 1 people — fewest open tickets (0)" and gone == {"employee_id": "9011", "name": MGR} and none == {}, (tie, gone, none))
    turns = {**three, "share_by": "turns"}
    seq = []
    for last in (None, "9011", "9012", "9013", "SOMEONE-ELSE"):
        seq.append((await TR.level_1_pick({**turns, "turn_last": last}))["employee_id"])
    t1 = await TR.level_1_pick({**turns, "turn_last": "9011"})
    ok("'strict turns': one after another in the order entered, round and round, whatever each one holds (9011 → 9012 → 9013 → 9011); a preview never moves the turn on",
       seq == ["9011", "9012", "9013", "9011", "9011"] and t1["note"] == "Shared between 3 Level 1 people — next in turn" and "turn_last" not in (await adb.ticket_routing_settings.find_one({"category": CAT})), (seq, t1))
    L = {t["code"]: t for t in (await adb.ticket_categories.find_one({"category_id": CAT}))["types"]}
    a, b = await TR.first_person(L["Q639A"], R), await TR.first_person(L["Q639B"], R)
    ok("an issue type with its own person still goes to that person — sharing is only for the lines that go to Level 1",
       a["employee_id"] == "9012" and a["note"] == few["note"] and a["route"] is None and b["employee_id"] == "9012" and "note" not in b and b["route"]["own"] is True, (a, b))
    plans = []
    for _ in range(2):
        p = await TK._create_or_plan(TK.TicketCreate(title="QA639 planned", description="QA639 — planned only, nothing is saved", category=CAT, type_code="Q639A", store_id="HO", is_test=True), "9001", plan_only=True)
        plans.append((p["status"], p["assigned_to"], p["escalation_history"][0].get("reason")))
    ok("raising a ticket (planned only): it goes to the Level 1 person with the fewest open tickets and the reason is kept with the assignment",
       plans == [("assigned", "9012", few["note"])] * 2, plans)


# ───────────────────────── 5 · away cover ─────────────────────────
async def cover_part(Ad):
    from database import db as adb
    from routes import ticket_type_route as TR
    db.leave_requests.replace_one({"leave_id": LEAVE}, {
        "leave_id": LEAVE, "employee_id": "9012", "employee_name": DIR, "branch_id": "HAMDAN", "department": "QA", "leave_type": "annual", "start_date": (TODAY - timedelta(days=1)).isoformat(),
        "end_date": UNTIL, "days_count": 4, "reason": "QA639 — away cover test", "status": "approved", "approver_id": "9001", "approved_by": "9001", "approved_at": datetime.now(timezone.utc),
        "created_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc), "qa": "t639"}, upsert=True)
    R = await adb.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    L = {t["code"]: t for t in (await adb.ticket_categories.find_one({"category_id": CAT}))["types"]}
    away = (await TR.away_until("9012"), await TR.away_until("9011"))
    b, c, a, d = [await TR.first_person(L[x], R) for x in ("Q639B", "Q639C", "Q639A", "Q639D")]
    cov = {"employee_id": "9012", "name": DIR, "until": UNTIL}
    ok("away cover · the line's own person is on approved leave: a new ticket goes straight to the line's backup, and the ticket keeps whose it would have been",
       away == (UNTIL, None) and b["employee_id"] == "9011" and b["note"] == f"{DIR} is on leave until {UNTIL_DMY} — this ticket came to {MGR} instead"
       and b["route"]["cover_for"] == cov and b["route"]["handler_id"] == "9011" and b["route"]["own"] is True and b["route"]["backup_id"] is None and b["route"]["after_hours"] == 1.5, (away, b))
    ok("…a line without a backup: it goes to Level 1 — and among the Level 1 people the one on leave is skipped, whatever the numbers",
       c["employee_id"] == "9011" and c["route"]["cover_for"] == cov and c["route"]["own"] is False
       and c["note"] == f"{DIR} is on leave until {UNTIL_DMY} — this ticket came to {MGR} instead · Shared between 2 Level 1 people — fewest open tickets (8) · {DIR} is on leave until {UNTIL_DMY}"
       and a["employee_id"] == "9011" and a["note"] == f"Shared between 2 Level 1 people — fewest open tickets (8) · {DIR} is on leave until {UNTIL_DMY}" and a["route"] is None, (c, a))
    both = await TR.first_person({**L["Q639B"], "handler": {"employee_id": "9012"}, "backup": {"employee_id": "9012"}}, R)
    turn = await TR.level_1_pick({**R, "share_by": "turns", "turn_last": "9011"})
    alone = await TR.level_1_pick({"category": CAT, "level_1": {"employee_id": "9012", "employee_name": DIR}})
    allaway = await TR.level_1_pick({"category": CAT, "level_1": {"employee_id": "9012", "employee_name": DIR}, "level_1_more": [{"employee_id": "9012", "employee_name": DIR}, {"employee_id": "NOBODY", "employee_name": "x"}]})
    ok("…the backup is away too → Level 1 · in 'strict turns' the person on leave loses the turn · a department with one Level 1 person keeps getting its tickets even while that person is away",
       both["employee_id"] == "9011" and both["route"]["backup_id"] is None and turn["employee_id"] == "9011" and alone == {"employee_id": "9012", "name": DIR} and allaway == {"employee_id": "9012", "name": DIR},
       (both, turn, alone, allaway))
    ok("a backup who is on leave is not handed a waiting ticket either (Level 1 keeps it; Level 2 / 3 follow by their days)",
       d["employee_id"] == "9011" and d["route"]["backup_id"] == "9012" and await TR.backup_due({**doc("TKT-QA639-MEM", "QA639 in memory", code="Q639D", hours=60), "type_route": d["route"]}) is None, d)
    t0 = datetime.now(timezone.utc)
    r = requests.post(f"{API}/tickets", headers=Ad, timeout=120, json={"title": "QA639 raised while the person is away", "description": "QA639 — a test ticket on the QA category", "category": CAT,
                                                                       "type_code": "Q639B", "store_id": "HO", "is_test": True})
    tk = (r.json() if r.status_code == 200 else {}).get("ticket") or {}
    tid = tk.get("ticket_id")
    MADE.append(tid)
    bell = db.notifications.find_one({"reference_id": tid, "recipient_employee_id": "9011", "notification_type": "ticket_assigned"}) or {}
    act = db.ticket_activity.find_one({"ticket_id": tid, "action": "created"}) or {}
    got = (requests.get(f"{API}/tickets/{tid}", headers=Ad, timeout=120).json().get("ticket") or {})
    ok("a ticket raised over the API while the person is away: the backup gets it and is told why; the reason is on the ticket, in its history and in 'what happens next'",
       r.status_code == 200 and str(tid).startswith("TEST-") and tk["assigned_to"] == "9011" and tk["type_route"]["cover_for"] == cov
       and tk["escalation_history"][0]["reason"] == b["note"] and f"{DIR} is on leave until {UNTIL_DMY}, so it came to you." in (bell.get("message") or "")
       and act.get("details", "").endswith(f" · Assigned to {MGR}: {b['note']}") and (got.get("escalation_plan") or {}).get("cover") == f"{DIR} is on leave until {UNTIL_DMY} — {MGR} has it instead."
       and ("9011", "ticket_assigned", f"🎫 New ticket · {tid}") in bells(tid, t0), (r.status_code, r.text[:200], bell.get("message"), act.get("details"), (got.get("escalation_plan") or {}).get("cover")))
    close([tid])
    _, dp = dept(Ad)
    P = {p["employee_id"]: p["away_until"] for p in dp["people"]}
    dry = requests.post(f"{API}/ticket-workload/{CAT}/spread?dry_run=1", headers=Ad, timeout=120)
    ok("Workload marks who is on leave and until when; 'Spread the load' gives nothing to a person on leave",
       P == {"9011": None, "9012": UNTIL_DMY} and dry.status_code == 200 and dry.json()["moves"] == []
       and dry.json()["note"] == f"Already balanced — nothing to move · on leave today, so nothing is moved to them: {DIR}", (P, dry.status_code, dry.text[:300]))
    put(doc(COV, "QA639 covered ticket", code="Q639B", hours=0.2, status="closed", type_route=b["route"]))   # for the phone app; opened later
    back_leave()
    ok("back from leave: the tickets go to the person again", await TR.away_until("9012") is None and (await TR.first_person(L["Q639B"], R))["employee_id"] == "9012")


def back_leave():
    db.leave_requests.update_one({"leave_id": LEAVE}, {"$set": {"status": "cancelled", "start_date": "2031-09-01", "end_date": "2031-09-04", "updated_at": datetime.now(timezone.utc)}})


# ───────────────────────── 6 · 'Spread the load' ─────────────────────────
def spread_part(Ad, Mg, St):
    url = f"{API}/ticket-workload/{CAT}/spread"
    dry = requests.post(url + "?dry_run=1", headers=Ad, timeout=120)
    d = dry.json() if dry.status_code == 200 else {}
    rows = lambda x: [(r["employee_id"], r["open"]) for r in x]  # noqa: E731
    ok("'Spread the load' preview: tickets nobody has started move from the busiest Level 1 person to the lightest until they are within one of each other — the emergency first, "
       "then the ones waiting longest; nothing is written",
       dry.status_code == 200 and d["dry_run"] is True and [(m["ticket_id"], m["from"]["employee_id"], m["to"]["employee_id"]) for m in d["moves"]] == [(S[2], "9011", "9012"), (S[0], "9011", "9012"), (S[1], "9011", "9012")]
       and rows(d["before"]) == [("9011", 8), ("9012", 1)] and rows(d["after"]) == [("9011", 5), ("9012", 4)] and d["note"] == "3 tickets moved" and d["gap"] == 0
       and db.tickets.count_documents({"ticket_id": {"$in": S}, "assigned_to": "9011"}) == 5, (dry.status_code, dry.text[:400]))
    no = {k: requests.post(url, headers=h, timeout=120).status_code for k, h in (("9011", Mg), ("9013", St))}
    one = requests.post(f"{API}/ticket-workload/qa638_desk/spread?dry_run=1", headers=Ad, timeout=120)
    ok("only those who may save Ticket Routing can spread the load (a Level 1 person and ordinary staff are refused); a department with one Level 1 person has nobody to share with",
       no == {"9011": 403, "9013": 403} and one.status_code == 400 and one.json()["detail"] == "Add a second Level 1 person for this department first (Ticket Routing) — there is nobody to share with"
       and db.tickets.count_documents({"ticket_id": {"$in": S}, "assigned_to": "9011"}) == 5, (no, one.status_code, one.text[:200]))
    t0 = datetime.now(timezone.utc)
    run = requests.post(url, headers=Ad, timeout=180)
    r = run.json() if run.status_code == 200 else {}
    moved = {t["ticket_id"]: t for t in db.tickets.find({"ticket_id": {"$in": [S[2], S[0], S[1]]}})}
    why = f"Load spread by {ADM} — {DIR} had fewer open tickets than {MGR}"
    acts = [db.ticket_activity.find_one({"ticket_id": x, "action": "reassigned"}) or {} for x in (S[2], S[0], S[1])]
    ok("spreading for real: the three tickets are with the other person from now, each with the reason in its history and activity; the 'new ticket' e-mail and its reminders follow the new holder",
       run.status_code == 200 and r["dry_run"] is False and [m["ticket_id"] for m in r["moves"]] == [S[2], S[0], S[1]] and rows(r["after"]) == [("9011", 5), ("9012", 4)] and r["note"] == "3 tickets moved"
       and all(t["assigned_to"] == "9012" and t["assigned_to_name"] == DIR and t["status"] == "assigned" and t["assigned_by"] == "9001" and t["escalation_history"][-1]["reason"] == why
               and t["escalation_history"][-1]["employee_id"] == "9012" and (t.get("handler_mail") or {}).get("to") == "9012" for t in moved.values())
       and all(a.get("old_value") == "9011" and a.get("new_value") == "9012" and a.get("details", "").startswith(f"Moved from {MGR} to {DIR} — {why}") for a in acts), (run.status_code, run.text[:400], acts[:1]))
    stay = {x: (db.tickets.find_one({"ticket_id": x}) or {}).get("assigned_to") for x in (S[3], S[4], W1, N1, F1, P1, U1)}
    ok("what never moves: a ticket somebody is working on, one sent to a named person, a fixed owner's ticket, one nobody holds — and no more than needed",
       stay == {S[3]: "9011", S[4]: "9011", W1: "9011", N1: "9011", F1: "9011", P1: "9012", U1: None}, stay)
    told = sorted((n["recipient_employee_id"], n["notification_type"], n["title"]) for n in db.notifications.find({"reference_id": S[2], "created_at": {"$gte": t0.replace(tzinfo=None) - timedelta(seconds=5)}}))
    lead = (db.notifications.find_one({"reference_id": S[2], "recipient_employee_id": "9012", "notification_type": "ticket_assigned"}) or {}).get("message") or ""
    ok("who is told: one note each, not one per ticket — the person who got them (with the ticket numbers) and the person they left",
       told == [("9011", "ticket_load_spread", "3 tickets moved from you"), ("9012", "ticket_assigned", "🎫 3 tickets moved to you")]
       and lead == f"{ADM} spread the open tickets between the Level 1 people — now with you: {S[2]}, {S[0]}, {S[1]}. Nobody had started them yet."
       and all(not bells(x, t0) for x in (S[0], S[1])), (told, lead))
    again = requests.post(url, headers=Ad, timeout=120).json()
    ok("pressing it again changes nothing: already balanced", again["moves"] == [] and again["note"] == "Already balanced — nothing to move" and rows(again["after"]) == [("9011", 5), ("9012", 4)], again)
    db.tickets.update_many({"ticket_id": {"$in": [S[3], S[4]]}}, {"$set": {"status": "in_progress"}})
    put(doc(X1, "QA639 extra 1", to="9012", hours=1, status="in_progress"))
    put(doc(X2, "QA639 extra 2", to="9012", hours=1, status="in_progress"))
    db.tickets.update_many({"ticket_id": {"$in": [S[0], S[1], S[2], P1]}}, {"$set": {"status": "closed"}})
    gap = requests.post(url + "?dry_run=1", headers=Ad, timeout=120).json()   # 9011 holds 5, 9012 holds 2 — but nothing of 9011's is free to move
    ok("when the busy person's tickets are all being worked on (or fixed to them), nothing moves and the remaining gap is explained",
       gap["moves"] == [] and rows(gap["before"]) == [("9011", 5), ("9012", 2)] and gap["gap"] == 3
       and gap["note"] == "Nothing to move · a gap of 3 remains: the other tickets are already being worked on, or were sent to a named person, and stay where they are", gap)
    close([X1, X2])
    db.tickets.update_many({"ticket_id": {"$in": [S[3], S[4]]}}, {"$set": {"status": "assigned"}})


# ───────────────────────── 7 · new tickets over the API ─────────────────────────
def raise_part(Ad):
    def new(n):
        r = requests.post(f"{API}/tickets", headers=Ad, timeout=120, json={"title": f"QA639 shared ticket {n}", "description": "QA639 — a test ticket on the QA category", "category": CAT,
                                                                           "type_code": "Q639A", "store_id": "HO", "is_test": True})
        t = (r.json() if r.status_code == 200 else {}).get("ticket") or {}
        MADE.append(t.get("ticket_id"))
        return t
    db.ticket_routing_settings.update_one({"category": CAT}, {"$unset": {"turn_last": ""}})
    put_routing(Ad, more=["9012"], share="turns")
    got = [new(i) for i in range(1, 4)]
    hist = [(t.get("assigned_to"), (t.get("escalation_history") or [{}])[0].get("reason")) for t in got]
    ok("new tickets in 'strict turns': the first goes to the first person, the next to the second, then the first again — though the first already holds more",
       hist == [("9011", "Shared between 2 Level 1 people — next in turn"), ("9012", "Shared between 2 Level 1 people — next in turn"), ("9011", "Shared between 2 Level 1 people — next in turn")]
       and routing().get("turn_last") == "9011", hist)
    put_routing(Ad, more=["9012"], share="fewest")   # 9011 holds 5 real tickets, 9012 none — test tickets (TEST-…) are never counted as load
    f = [new(4), new(5)]
    ok("new tickets with 'fewest open tickets': they go to the person holding fewer (test tickets themselves are not counted as load, as in every other count)",
       [(t.get("assigned_to"), (t.get("escalation_history") or [{}])[0].get("reason")) for t in f]
       == [("9012", "Shared between 2 Level 1 people — fewest open tickets (0)")] * 2, f)
    act = db.ticket_activity.find_one({"ticket_id": f[0].get("ticket_id"), "action": "created"}) or {}
    ok("why a ticket went to that person is written in its activity", act.get("details") == f"Ticket created: [TEST] QA639 shared ticket 4 · Assigned to {DIR}: Shared between 2 Level 1 people — fewest open tickets (0)", act.get("details"))
    put_routing(Ad, more=[], share="fewest")
    solo = new(6)
    put_routing(Ad, more=["9012"], share="fewest")
    ok("with one person in Level 1 every ticket goes to that person, as before (no sharing note)", solo.get("assigned_to") == "9011" and "reason" not in (solo.get("escalation_history") or [{}])[0], solo.get("escalation_history"))
    close([t for t in MADE if t])


# ───────────────────────── 8 · WhatsApp voice messages ─────────────────────────
def to_ogg(mp3: bytes) -> bytes:
    """A WhatsApp voice note is Ogg / Opus — make one from the spoken test sentence."""
    import av
    out = io.BytesIO()
    with av.open(io.BytesIO(mp3)) as src, av.open(out, "w", format="ogg") as dst:
        st = dst.add_stream("libopus", rate=48000)
        st.layout = "mono"
        res = av.AudioResampler(format=st.format.name, layout="mono", rate=48000)
        for frame in src.decode(audio=0):
            for f in res.resample(frame):
                for pkt in st.encode(f):
                    dst.mux(pkt)
        for f in res.resample(None):
            for pkt in st.encode(f):
                dst.mux(pkt)
        for pkt in st.encode(None):
            dst.mux(pkt)
    return out.getvalue()


async def voice_part(Ad):
    from routes import ai_assistant as AA, ai_voice as AV, whatsapp_inbound as WI
    X = WI.extract_inbound_messages
    meta = X({"entry": [{"changes": [{"value": {"contacts": [{"wa_id": PHONE, "profile": {"name": "Qa"}}], "messages": [
        {"from": PHONE, "id": "wamid.V1", "type": "audio", "audio": {"id": "MEDIA-1", "mime_type": "audio/ogg; codecs=opus", "voice": True}},
        {"from": PHONE, "id": "wamid.T1", "type": "text", "text": {"body": "how many tickets are open?"}},
        {"from": PHONE, "id": "wamid.I1", "type": "image", "image": {"id": "MEDIA-2", "mime_type": "image/jpeg"}}]}}]}]})
    flat = X({"from": PHONE, "type": "voice", "media_url": "https://files.example.com/v.ogg", "messageId": "F1"})
    nested = X({"messages": [{"sender": PHONE, "type": "document", "media": {"url": "https://files.example.com/a.m4a", "mimeType": "audio/mp4"}, "id": "N1"}]})
    doc_ = X({"messages": [{"sender": PHONE, "type": "document", "media": {"url": "https://files.example.com/a.pdf", "mimeType": "application/pdf"}, "id": "N2"}]})
    status = X({"statuses": [{"id": "wamid.S", "status": "delivered", "recipient_id": PHONE}], "status": "delivered", "to": PHONE})
    ok("a provider callback: a voice message is picked up (by its media ID or its link) next to typed questions; pictures, other files and delivery receipts are not",
       meta == [{"from": PHONE, "text": "", "audio": {"url": "", "id": "MEDIA-1", "mime": "audio/ogg; codecs=opus"}, "id": "wamid.V1", "name": ""},
                {"from": PHONE, "text": "how many tickets are open?", "id": "wamid.T1", "name": "Qa"}]
       and flat == [{"from": PHONE, "text": "", "audio": {"url": "https://files.example.com/v.ogg", "id": "", "mime": ""}, "id": "F1", "name": ""}]
       and [m["audio"] for m in nested] == [{"url": "https://files.example.com/a.m4a", "id": "", "mime": "audio/mp4"}] and doc_ == [] and status == [], (meta, flat, nested, doc_, status))
    safe = {x: await WI._public(x) for x in ("https://example.com/a.ogg", "http://example.com/a.ogg", "https://127.0.0.1/a.ogg", "https://10.1.2.3/a.ogg", "https://169.254.169.254/x", "https://localhost/a")}
    ok("a recording is only fetched from a public https address — never from the server's own network",
       list(safe.values()) == [True, False, False, False, False, False] and await WI.fetch_voice({"url": "https://127.0.0.1/a.ogg"}) is None, safe)
    said = "How many open helpdesk tickets are assigned to me right now?"
    mp3 = (await AV._generate(said))["audio"]
    ogg = to_ogg(mp3)
    heard = await WI.hear({"data": ogg, "mime": "audio/ogg"})
    h = (heard.get("text") or "").lower()
    ok("a WhatsApp voice note (Ogg / Opus) is turned into text: what was said comes back", ogg[:4] == b"OggS" and "open" in h and "ticket" in h and "assigned to me" in h, heard)
    probs = (await WI.hear({"data": os.urandom(6000), "mime": "audio/ogg"}), await WI.hear({"data": b"tiny"}), await WI.hear({"url": "", "id": ""}), await WI.hear({"url": "https://127.0.0.1/a.ogg"}))
    ok("a recording that cannot be read or fetched is reported as such (not understood / could not be opened) instead of guessing",
       [p.get("problem") for p in probs] == ["not_heard", "not_heard", "not_opened", "not_opened"] and not any(p.get("text") for p in probs), probs)

    was = db.users.find_one({"employee_id": "9001"}, {"_id": 0, "official_mobile": 1}).get("official_mobile")
    db.users.update_one({"employee_id": "9001"}, {"$set": {"official_mobile": PHONE}})
    asked, real = [], AA.answer_for_user
    try:
        async def fake(user, session_id, question, intents=None, note=""):
            asked.append((user["employee_id"], question))
            return {"answer": "**3** tickets are with you.", "intent": "tickets"}
        AA.answer_for_user = fake
        n0 = db.whatsapp_inbound_log.count_documents({"provider": "qa639"})
        r = await WI.handle_inbound_text(PHONE, "", provider="qa639", send=False, voice={"data": ogg, "mime": "audio/ogg"})
        row = db.whatsapp_inbound_log.find_one({"provider": "qa639"}, sort=[("created_at", -1)]) or {}
        ok("a voice message from a known number is answered like a typed question: the assistant is asked what was said, and the reply starts with what was heard",
           r["outcome"] == "answered" and asked == [("9001", heard["text"])] and r["reply"] == f"🎤 I heard: “{heard['text']}”\n\n*3* tickets are with you." and r["heard"] == heard["text"]
           and row.get("voice") is True and row.get("text") == heard["text"] and row.get("outcome") == "answered" and db.whatsapp_inbound_log.count_documents({"provider": "qa639"}) == n0 + 1, (r, asked))
        bad = await WI.handle_inbound_text(PHONE, "", provider="qa639", send=False, voice={"data": os.urandom(6000), "mime": "audio/ogg"})
        lost = await WI.handle_inbound_text(PHONE, "", provider="qa639", send=False, voice={"id": "", "url": "https://127.0.0.1/a.ogg"})
        ok("a voice message that cannot be understood, or cannot be opened, gets a short 'send it again or type it' reply — the assistant is not asked anything",
           bad["outcome"] == "voice_not_heard" and bad["reply"] == WI.VOICE_NOT_HEARD and lost["outcome"] == "voice_not_opened" and lost["reply"] == WI.VOICE_NOT_OPENED and len(asked) == 1, (bad, lost))
        stranger = await WI.handle_inbound_text("971500009999", "", provider="qa639", send=False, voice={"data": ogg, "mime": "audio/ogg"})
        typed = await WI.handle_inbound_text(PHONE, "how many tickets are with me?", provider="qa639", send=False)
        ok("an unknown number's voice message is not even listened to; a typed question is answered as before, without the 'I heard' line",
           stranger == {"ok": True, "outcome": "unknown_number"} and typed["reply"] == "*3* tickets are with you." and "heard" not in typed and len(asked) == 2, (stranger, typed))
    finally:
        AA.answer_for_user = real
    try:
        sp = requests.post(f"{API}/ai/voice/speak", headers=Ad, json={"text": said}, timeout=180)
        link = BASE + sp.json()["url"]
        sim = requests.post(f"{API}/whatsapp/inbound/simulate", headers=Ad, json={"phone": PHONE, "text": "", "send": False, "audio_url": link}, timeout=280)
        d = sim.json() if sim.status_code == 200 else {}
        ok("end to end through the portal's tester: the link of a recording → the real speech-to-text → the real assistant → a reply that starts with what was heard",
           sim.status_code == 200 and d.get("outcome") == "answered" and d.get("employee_id") == "9001" and "ticket" in (d.get("heard") or "").lower()
           and d["reply"].startswith(f"🎤 I heard: “{d['heard']}”\n\n") and len(d["reply"]) > len(d["heard"]) + 30, (sp.status_code, sim.status_code, sim.text[:400]))
        empty = requests.post(f"{API}/whatsapp/inbound/simulate", headers=Ad, json={"phone": PHONE, "text": " ", "send": False}, timeout=120)
        ok("the tester needs a question or a recording", empty.status_code == 400 and empty.json()["detail"] == "Type the question, or give the link of a recording", (empty.status_code, empty.text[:160]))
    finally:
        db.users.update_one({"employee_id": "9001"}, {"$set": {"official_mobile": was}})


# ───────────────────────── 9 · the screens ─────────────────────────
async def portal_part(b, errs, Ad):
    ctx, pg = await u.portal(b, "9001", errs)
    said = []
    pg.on("dialog", lambda d: said.append(d.message))
    await u.go(pg, "ticket-routing", T(f"route-{CAT}-l1-more"))
    vals = await pg.evaluate(f"() => ['l1', 'l1b', 'l1c', 'share'].map(k => document.getElementById('route-{CAT}-' + k).value)")
    more = await txt(pg, f"route-{CAT}-l1-more")
    ok("portal · Ticket Routing: Level 1 has room for more people under the first one, filled with what is saved, and a choice of how they share the new tickets",
       vals == ["9011", "9012", "", "fewest"] and "More Level 1 people" in more and "Anyone on approved leave is skipped" in more
       and await pg.input_value(f"#route-{CAT}-l1b-search") == f"9012 - {DIR}"
       and await pg.locator(f"#route-{CAT}-share option").all_text_contents() == ["Whoever has the fewest open tickets", "Strict turns, one after another"], (vals, more))
    await pg.fill(f"#route-{CAT}-l1c-search", "9013")
    await pg.click(f"#route-{CAT}-l1c-list .ss-opt[data-value='9013']")
    await pg.select_option(f"#route-{CAT}-share", "turns")
    await pg.click("button:has-text('Save QA639 Desk Routing')")
    for _ in range(100):
        if said:
            break
        await pg.wait_for_timeout(300)
    await pg.wait_for_function(f"() => document.getElementById('route-{CAT}-share') && document.getElementById('route-{CAT}-share').value === 'turns' && document.getElementById('route-{CAT}-l1c').value === '9013'", timeout=60000)
    R = routing()
    ok("portal · adding a third person and choosing 'strict turns' is saved, and the page shows it again",
       said[-1:] == [f"Routing saved for {CAT}"] and [p["employee_id"] for p in R["level_1_more"]] == ["9012", "9013"] and R["share_by"] == "turns" and R["level_1"]["employee_id"] == "9011"
       and R["level_2"]["employee_id"] == "9001", (said[-1:], R))
    put_routing(Ad, more=["9012"], share="fewest")
    put(doc(X1, "QA639 portal extra 1", hours=3))
    put(doc(X2, "QA639 portal extra 2", hours=2))
    fresh_activity()
    _, d0 = dept(Ad)
    n0 = {p["employee_id"]: p["open"] for p in d0["people"]}
    await u.go(pg, "ticket-categories-mgmt", T(f"tcat-edit-{CAT}"))
    await u.go(pg, "ticket-routing", T(f"route-{CAT}-load"))
    load = " ".join((await txt(pg, f"route-{CAT}-load")).split())
    row1 = " ".join((await txt(pg, f"route-{CAT}-load-9011")).split())
    ok("portal · under the routing of a department: the open tickets each person holds now, how many are not started, and the split by issue type",
       load.startswith(f"Open tickets now — {d0['open']} ({d0['unassigned']} with nobody) Spread the load") and row1.startswith(f"{MGR} · Level 1 {n0['9011']} ")
       and f"{NAME['Q639A']} × " in row1 and await pg.locator(T("route-hr_admin-spread")).count() == 0, (load[:200], row1))
    await pg.locator(T(f"route-{CAT}-load")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_routing.jpg", quality=40, type="jpeg")
    plan = requests.post(f"{API}/ticket-workload/{CAT}/spread?dry_run=1", headers=Ad, timeout=120).json()
    await pg.click(T(f"route-{CAT}-spread"))
    await pg.wait_for_function(f"() => /moved|balanced/.test(document.querySelector(\"[data-testid='route-{CAT}-spread-out']\").textContent)", timeout=120000)
    out = " ".join((await txt(pg, f"route-{CAT}-spread-out")).split())
    ask = next((m for m in said if m.startswith("Move ")), "")
    _, d1 = dept(Ad)
    n1 = {p["employee_id"]: p["open"] for p in d1["people"]}
    ok("portal · 'Spread the load': it first shows which tickets would move and the numbers before and after, and only moves them after the confirmation",
       len(plan["moves"]) >= 1 and ask.startswith(f"Move {len(plan['moves'])} ticket(s) that nobody has started yet?") and f"{plan['moves'][0]['ticket_id']}: {MGR} → {DIR}" in ask
       and "Before: " in ask and "After: " in ask and out.startswith(f"{len(plan['moves'])} ticket{'' if len(plan['moves']) == 1 else 's'} moved — now: {MGR} {n1['9011']} · {DIR} {n1['9012']}")
       and n1["9011"] == n0["9011"] - len(plan["moves"]) and n1["9012"] == n0["9012"] + len(plan["moves"]) and abs(n1["9011"] - n1["9012"]) <= 1, (ask, out, n0, n1))

    await u.go(pg, "ticket-categories-mgmt", T(f"tcat-edit-{CAT}"))
    view = [await pg.locator(T(f"tt-view-hours-{c}")).text_content() for c in ("Q639A", "Q639B", "Q639D")]
    ok("portal · Ticket Categories: the list shows after how many hours the backup gets a ticket (the line's own hours, or its SLA hours)", view == ["—", "1.5 h", "48 h (SLA)"], view)
    await pg.click(T(f"tcat-edit-{CAT}"))
    await pg.wait_for_selector(T("tt-row-Q639A"), timeout=60000)
    head = (await txt(pg, "tt-head")).split()
    rule = await txt(pg, "tt-rule")
    hours = [await pg.input_value(T(f"tt-hours-{c}")) for c in ("Q639A", "Q639B")]
    ok("portal · Edit: every line has its own 'Backup after (h)' box (empty = the SLA hours) and the rule explains the hours and the leave cover",
       head == ["Code", "Issue", "Priority", "SLA", "(h)", "Goes", "to", "Backup", "Backup", "after", "(h)"] and hours == ["", "1.5"]
       and "within Backup after hours (empty = the line's SLA hours)" in rule and "While a person is on approved leave, their new tickets go straight to the backup" in rule, (head, hours))
    await pg.click(T("tt-bulk-apply"))
    m0 = await txt(pg, "tt-bulk-msg")
    await pg.check(T("tt-tick-Q639A"))
    await pg.check(T("tt-tick-Q639D"))
    await pg.click(T("tt-bulk-apply"))
    m1 = await txt(pg, "tt-bulk-msg")
    await pg.fill(T("tt-bulk-handler"), f"9012 - {DIR}")
    await pg.fill(T("tt-bulk-backup"), f"9011 - {MGR}")
    await pg.fill(T("tt-bulk-hours"), "3")
    await pg.click(T("tt-bulk-apply"))
    m2 = await txt(pg, "tt-bulk-msg")
    filled = [[await pg.input_value(T(f"tt-{k}-{c}")) for k in ("handler", "backup", "hours")] for c in ("Q639A", "Q639D", "Q639C")]
    ok("portal · several lines at once: tick the lines, fill person / backup / hours once, Apply — the ticked lines are filled, the others are left alone, and nothing is saved before Save",
       m0 == "Tick at least one line first." and m1 == 'Fill "Goes to", "Backup" or "Backup after" first.' and m2 == "Filled 2 lines — press Save to keep it."
       and filled == [[f"9012 - {DIR}", f"9011 - {MGR}", "3"]] * 2 + [[f"9012 - {DIR}", "", ""]] and (line("Q639A").get("handler"), line("Q639D").get("handler")) == (None, None), (m0, m1, m2, filled))
    await pg.locator(T("tt-bulk")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_bulk.jpg", quality=40, type="jpeg")
    await pg.click(T("tcat-save"))
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='tt-row-Q639A']\")", timeout=60000)
    saved = {c: ((line(c).get("handler") or {}).get("employee_id"), (line(c).get("backup") or {}).get("employee_id"), line(c).get("backup_hours")) for c in NAME}
    ok("portal · after Save the ticked lines carry the person, the backup and the hours; the other lines are as they were",
       said[-1] == "Category updated!" and saved == {"Q639A": ("9012", "9011", 3.0), "Q639B": ("9012", "9011", 1.5), "Q639C": ("9012", None, None), "Q639D": ("9012", "9011", 3.0)}, (said[-1:], saved))
    await pg.wait_for_selector(T(f"tcat-edit-{CAT}"), timeout=60000)
    await pg.click(T(f"tcat-edit-{CAT}"))
    await pg.wait_for_selector(T("tt-row-Q639A"), timeout=60000)
    await pg.check(T("tt-tick-all"))
    ticked = await pg.locator("#edit-cat-types .type-tick:checked").count()
    await pg.uncheck(T("tt-tick-Q639B"))
    await pg.uncheck(T("tt-tick-Q639C"))
    await pg.click(T("tt-bulk-clear"))
    m3 = await txt(pg, "tt-bulk-msg")
    await pg.click(T("tcat-save"))
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='tt-row-Q639A']\")", timeout=60000)
    saved2 = {c: ((line(c).get("handler") or {}).get("employee_id"), (line(c).get("backup") or {}).get("employee_id"), line(c).get("backup_hours")) for c in NAME}
    ok("portal · 'tick all' ticks every line; 'Empty the ticked lines' takes the person, the backup and the hours off the ticked lines only",
       ticked == 4 and m3 == "Emptied 2 lines — press Save to keep it." and saved2 == {"Q639A": (None, None, None), "Q639B": ("9012", "9011", 1.5), "Q639C": ("9012", None, None), "Q639D": (None, None, None)},
       (ticked, m3, saved2))
    requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types()}, timeout=120)
    await u.go(pg, "nexus-settings", T("nx-sim-audio"))
    card = await txt(pg, "nx-replies-card")
    await pg.fill(T("nx-sim-phone"), PHONE)
    await pg.click(T("nx-sim-run"))
    await pg.wait_for_timeout(600)
    ok("portal · Messaging Provider: the reply tester takes the link of a voice recording too, and the card says voice messages are answered",
       "typed or as a voice message" in card and "the reply starts with what was heard" in card
       and await txt(pg, "nx-sim-out") == "Enter the sender mobile and a question (or the link of a voice recording).", card[:300])
    await ctx.close()


async def app_part(b, errs):
    db.tickets.update_one({"ticket_id": COV}, {"$set": {"status": "assigned", "closed_at": None, "assigned_at": datetime.now(timezone.utc) - timedelta(minutes=10)}})
    ctx, pg = await u.app(b, "9011", errs)   # a Level 1 person of the QA department
    await pg.goto(f"{BASE}/modules/tickets-hub", wait_until="domcontentloaded")
    await pg.locator(T("workload-entry")).first.wait_for(timeout=180000)
    await pg.locator(T("workload-entry")).first.click()
    await pg.locator(T(f"workload-dept-{CAT}")).first.wait_for(timeout=120000)
    d = (requests.get(f"{API}/ticket-workload", headers=login("9011"), timeout=120).json()["departments"])[0]
    P = {p["employee_id"]: p for p in d["people"]}
    card = " ".join((await pg.locator(T(f"workload-dept-{CAT}")).first.inner_text()).split())
    ok("phone app · a Level 1 person has 'Workload' in the Helpdesk and sees their own department: open tickets per person with the split by issue type, and how the new ones are shared",
       pg.url.endswith("/tickets/workload") and await pg.evaluate("() => [...document.querySelectorAll('[data-testid^=\"workload-dept-\"]')].filter(e => !/-(open|share|unassigned|lines)$/.test(e.dataset.testid)).length") == 1
       and (await txt(pg, f"workload-dept-{CAT}-open")) == f"{d['open']} open" and (await txt(pg, f"workload-{CAT}-9011-open")) == str(P["9011"]["open"])
       and (await txt(pg, f"workload-{CAT}-9012-open")) == str(P["9012"]["open"])
       and (await txt(pg, f"workload-dept-{CAT}-share")) == "2 Level 1 people share the new tickets — whoever has the fewest open tickets"
       and f"{NAME['Q639A']} × " in card and "TKT-QA639" not in card, card[:400])
    await pg.screenshot(path=SS + "app_workload.jpg", quality=40, type="jpeg")
    await ctx.close()

    ctx, pg = await u.app(b, "9013", errs)   # ordinary staff — the person who raised the tickets
    await pg.goto(f"{BASE}/modules/tickets-hub", wait_until="domcontentloaded")
    await pg.wait_for_timeout(8000)
    n_entry = await pg.locator(T("workload-entry")).count()
    await pg.goto(f"{BASE}/tickets/workload", wait_until="domcontentloaded")
    await pg.locator(T("workload-error")).first.wait_for(timeout=120000)
    ok("phone app · ordinary staff have no Workload entry, and the screen itself refuses them",
       n_entry == 0 and (await txt(pg, "workload-error")) == "The workload view is for a department's Level 1, 2 and 3 people, HR and admins", n_entry)
    await pg.goto(f"{BASE}/tickets/{COV}", wait_until="domcontentloaded")
    await pg.locator(T("ticket-escalation-plan-cover")).first.wait_for(timeout=180000)
    ok("phone app · a ticket that came to the cover says so under 'What happens next'", (await txt(pg, "ticket-escalation-plan-cover")) == f"{DIR} is on leave until {UNTIL_DMY} — {MGR} has it instead.")
    await pg.locator(T("ticket-escalation-plan-cover")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app_cover.jpg", quality=40, type="jpeg")
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    card = pg.get_by_text("Task Management", exact=True).first
    await card.wait_for(timeout=120000)
    await card.scroll_into_view_if_needed()
    await card.click()
    await pg.locator(T("filter-all")).first.wait_for(state="visible", timeout=120000)
    tabs = await pg.evaluate("() => [...document.querySelectorAll('[role=tab]')].filter(e => e.offsetParent).map(e => e.innerText.trim().split('\\n').pop().trim())")
    ok("phone app · tapping 'Task Management' on Home opens the Tasks screen (it used to stay on Home), without adding a Tasks button to the bottom bar",
       pg.url.endswith("/tasks") and await pg.get_by_text("tasks assigned to you").first.is_visible() and tabs == ["Home", "Incentives", "SOPs", "Assessments", "Profile"], (pg.url, tabs))
    await pg.screenshot(path=SS + "app_tasks.jpg", quality=40, type="jpeg")
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    await pg.goto(BASE + "/tasks", wait_until="domcontentloaded")
    await pg.locator(T("filter-all")).first.wait_for(state="visible", timeout=120000)
    ok("phone app · the Tasks screen also opens from its link (a notification / a reload)", pg.url.endswith("/tasks"))
    await ctx.close()


async def main():
    errs = []
    real0 = {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
    routes0 = {r["category"]: (r.get("updated_at"), r.get("level_1_more"), r.get("share_by"), r.get("turn_last")) for r in db.ticket_routing_settings.find({"category": {"$ne": CAT}})}
    held0 = {r["_id"]: r["n"] for r in db.tickets.aggregate([{"$match": {"category": {"$ne": CAT}, "status": {"$nin": ["closed", "resolved", "rejected"]}}}, {"$group": {"_id": "$assigned_to", "n": {"$sum": 1}}}])}
    mobile0 = db.users.find_one({"employee_id": "9001"}).get("official_mobile")
    Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
    try:
        routing_part(Ad, Mg, St)
        await hours_part(Ad)
        seed_load()
        workload_part(Ad, Mg, Dr, St)
        await pick_part()
        await cover_part(Ad)
        spread_part(Ad, Mg, St)
        raise_part(Ad)
        await voice_part(Ad)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await portal_part(b, errs, Ad)
                await app_part(b, errs)
            finally:
                await b.close()
        ok("no page error in the portal or the phone app", not errs, errs[:3])
    finally:
        back_leave()
        close(TICKETS + [t for t in MADE if t])
        requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types(), "is_active": False}, timeout=120)
        put_routing(Ad, more=["9012"], share="fewest")
        db.users.update_one({"employee_id": "9001"}, {"$set": {"official_mobile": mobile0}})
    ok("nothing real was touched: every other category and routing line is as it was (no real department shares its Level 1), nobody's real open tickets moved, the QA category is inactive, "
       "the QA tickets are closed, the QA leave is cancelled and the made-up mobile is gone",
       real0 == {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
       and routes0 == {r["category"]: (r.get("updated_at"), r.get("level_1_more"), r.get("share_by"), r.get("turn_last")) for r in db.ticket_routing_settings.find({"category": {"$ne": CAT}})}
       and held0 == {r["_id"]: r["n"] for r in db.tickets.aggregate([{"$match": {"category": {"$ne": CAT}, "status": {"$nin": ["closed", "resolved", "rejected"]}}}, {"$group": {"_id": "$assigned_to", "n": {"$sum": 1}}}])}
       and db.ticket_categories.find_one({"category_id": CAT})["is_active"] is False and db.tickets.count_documents({"ticket_id": {"$in": TICKETS + [t for t in MADE if t]}, "status": {"$ne": "closed"}}) == 0
       and db.leave_requests.find_one({"leave_id": LEAVE})["status"] == "cancelled" and db.users.find_one({"employee_id": "9001"}).get("official_mobile") == mobile0
       and db.leave_requests.count_documents({"employee_id": {"$in": ["9011", "9012", "9013"]}, "status": "approved", "end_date": {"$gte": TODAY.isoformat()}, "start_date": {"$lte": TODAY.isoformat()}}) == 0)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)" + ("" if not FAILS else "\n" + "\n".join(FAILS)), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
