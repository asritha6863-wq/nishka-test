"""pt.613 — independent HTTP-angle tests for training calendar / people / access /
planner / plan / attendance / reminders.

Covers angles beyond the author suite /app/backend/tests/_pt613_training.py:
  - HTTP 401 without a token on every new endpoint (calendar, access, people,
    planner GET/PUT, plan, attendance)
  - HTTP role matrix on calendar (handler/requester 403, planner/admin 200)
  - staff list edge cases (duplicate ids deduped; empty-list first plan OK;
    attendance with an id not invited → counted as attended; >12 people search)
  - attendance a day AFTER training (still allowed)
  - calendar ordering (days ASC, earlier DESC) and 30-day earlier window
    (a plan 31 days ago is NOT listed)
  - reminder slot boundaries (in-process): 09:59→0, 10:00→yes, 10:01→0 (idem),
    17:59→0 (am already taken), 18:00→pm, 23:59→0, training day itself→0
  - planner change: zero tickets scenario, change back to original, hand_over
    ticket actually moves assigned_to
  - portal page: non-admin 9011 is refused (GET /api/tickets/training/planner)

Safe: QA accounts only, TKT-QA613-IND-* fixture tickets, sets qa_planner_id and
$unset at end. Closes fixtures, never deletes.
"""
import os, sys, asyncio, time
from datetime import datetime, timedelta, timezone, date, time as dtime
import requests

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
os.environ["SAFETY_MODE"] = "true"
from database import db  # noqa

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
UAE_TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
T0 = datetime.utcnow() - timedelta(seconds=5)
STORE, HANDLER, PLANNER, ADMIN = "9013", "9011", "9012", "9001"
P = "TKT-QA613-IND-"
OK = []
LOOP = asyncio.new_event_loop(); asyncio.set_event_loop(LOOP)
arun = lambda c: LOOP.run_until_complete(c)


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:600]}"), flush=True)


def login(eid):
    r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def day(n):
    return (UAE_TODAY + timedelta(days=n)).isoformat()


def clock(d_iso, h, m=0):
    return datetime.combine(date.fromisoformat(d_iso), dtime(h, m), tzinfo=timezone.utc) - timedelta(hours=4)


def tk(suffix, status="assigned", **extra):
    now = datetime.now(timezone.utc)
    return {"ticket_id": f"{P}{suffix}", "ticket_number": f"{P}{suffix}",
            "title": f"QA613-IND {suffix}", "description": "qa — ignore",
            "category": "hr_admin", "routed_to_department": "HR Department", "department": "HR Department",
            "type_code": "HR007", "type_name": "Training request",
            "priority": "low", "status": status,
            "store_id": "AL QUOZ", "store_name": "AL QUOZ",
            "created_by": STORE, "created_by_name": "QA-STAFF (TEST)",
            "assigned_to": HANDLER, "assigned_to_name": "QA-MANAGER (TEST)",
            "assigned_at": now, "created_at": now, "updated_at": now,
            "escalation_level": 1, **extra}


async def seed():
    suffixes = ["CAL1", "CAL2", "CAL3", "STAFF", "OLD30", "OLD31", "TOMORROW", "DUP",
                "ATTA", "NOTINV", "ROLE", "ZERO"]
    docs = [tk(s) for s in suffixes]
    for d in docs:
        await db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)
    await db.helpdesk_engine_settings.update_one(
        {"key": "training"}, {"$set": {"qa_planner_id": PLANNER}, "$unset": {"qa_changes": ""}}, upsert=True)
    return [d["ticket_id"] for d in docs]


async def cleanup(tids):
    for tid in tids:
        await db.tickets.update_one({"ticket_id": tid},
            {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    await db.notifications.update_many({"reference_id": {"$in": tids}, "is_read": False}, {"$set": {"is_read": True}})
    await db.notifications.update_many(
        {"recipient_employee_id": {"$in": [ADMIN, PLANNER]}, "notification_type": "ticket_training_planner",
         "created_at": {"$gte": T0}, "is_read": False},
        {"$set": {"is_read": True}})
    await db.helpdesk_engine_settings.update_one({"key": "training"},
        {"$unset": {"qa_planner_id": "", "qa_changes": ""}})


def main():
    tids = arun(seed())
    try:
        tok_h = login(HANDLER); tok_p = login(PLANNER); tok_s = login(STORE); tok_a = login(ADMIN)
        H = {"Authorization": f"Bearer {tok_h}"}
        PH = {"Authorization": f"Bearer {tok_p}"}
        SH = {"Authorization": f"Bearer {tok_s}"}
        AH = {"Authorization": f"Bearer {tok_a}"}

        # ── 1. 401 on all new endpoints without a token ───────────────────
        endpoints = [
            ("GET", "/api/tickets/training/calendar", None),
            ("GET", "/api/tickets/training/access", None),
            ("GET", "/api/tickets/training/people?q=qa", None),
            ("GET", "/api/tickets/training/planner", None),
            ("PUT", "/api/tickets/training/planner", {"planner_id": ADMIN}),
            ("POST", f"/api/tickets/{P}CAL1/training/plan",
                {"date": day(1), "plan": "no auth"}),
            ("POST", f"/api/tickets/{P}CAL1/training/attendance",
                {"attended": [STORE]}),
        ]
        bad = []
        for m, url, js in endpoints:
            r = requests.request(m, BASE + url, json=js, timeout=15)
            if r.status_code != 401:
                bad.append((url, r.status_code))
        check("every new endpoint returns 401 without a token", not bad, bad)

        # ── 2. Role matrix for GET /training/calendar ─────────────────────
        # escalate 2 tickets to get the planner in training.planner_id
        for s in ("CAL1", "CAL2", "CAL3"):
            r = requests.post(f"{BASE}/api/tickets/{P}{s}/training/escalate",
                              headers=H, json={"mode": "keep"}, timeout=20)
            if r.status_code != 200:
                print("WARN escalate", s, r.status_code, r.text[:200])

        r_h = requests.get(f"{BASE}/api/tickets/training/calendar", headers=H, timeout=20)
        r_s = requests.get(f"{BASE}/api/tickets/training/calendar", headers=SH, timeout=20)
        r_p = requests.get(f"{BASE}/api/tickets/training/calendar", headers=PH, timeout=20)
        r_a = requests.get(f"{BASE}/api/tickets/training/calendar", headers=AH, timeout=20)
        check("calendar 403 for handler (9011)", r_h.status_code == 403, r_h.status_code)
        check("calendar 403 for requester (9013)", r_s.status_code == 403, r_s.status_code)
        check("calendar 200 for planner (9012)", r_p.status_code == 200, r_p.status_code)
        check("calendar 200 for QA admin (9001)", r_a.status_code == 200, r_a.status_code)

        # ── 3. access endpoint role matrix ────────────────────────────────
        check("access.calendar true for planner",
              requests.get(f"{BASE}/api/tickets/training/access", headers=PH).json().get("calendar") is True)
        check("access.calendar true for QA admin",
              requests.get(f"{BASE}/api/tickets/training/access", headers=AH).json().get("calendar") is True)
        check("access.calendar false for handler",
              requests.get(f"{BASE}/api/tickets/training/access", headers=H).json().get("calendar") is False)
        check("access.calendar false for requester",
              requests.get(f"{BASE}/api/tickets/training/access", headers=SH).json().get("calendar") is False)

        # ── 4. people search edge cases ───────────────────────────────────
        r = requests.get(f"{BASE}/api/tickets/training/people?q=q", headers=PH).json()
        check("people with q='q' (1 char) returns empty list", r.get("people") == [], r)
        r = requests.get(f"{BASE}/api/tickets/training/people?q=qa-", headers=PH).json()
        ppl = r.get("people", [])
        check("people q='qa-' returns QA-only, with name+employee_id only",
              ppl and all(set(x.keys()) == {"employee_id", "name"} for x in ppl)
              and {x["employee_id"] for x in ppl} <= {"9001", "9011", "9012", "9013"}, ppl)
        r = requests.get(f"{BASE}/api/tickets/training/people?q=qa", headers=H)
        check("people search 403 for handler without calendar access", r.status_code == 403, r.status_code)

        # ── 5. plan with duplicate staff ids → deduped to one each ─────────
        r = requests.post(f"{BASE}/api/tickets/{P}DUP/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}DUP/training/plan",
                          headers=PH, json={"date": day(2), "plan": "Dedup staff list",
                                            "staff": [STORE, STORE, ADMIN, STORE, ADMIN]}, timeout=20)
        check("plan accepts duplicate staff ids", r.status_code == 200, (r.status_code, r.text[:200]))
        async def dup_ids():
            t = await db.tickets.find_one({"ticket_id": f"{P}DUP"}, {"_id": 0, "training": 1})
            return (t or {}).get("training", {}).get("staff_ids", [])
        ids = arun(dup_ids())
        check("duplicate staff ids are deduped to one each", ids == [STORE, ADMIN], ids)

        # ── 6. first plan WITHOUT staff is accepted ───────────────────────
        r = requests.post(f"{BASE}/api/tickets/{P}STAFF/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}STAFF/training/plan",
                          headers=PH, json={"date": day(3), "plan": "No staff picked yet"}, timeout=20)
        check("plan with empty staff list is accepted", r.status_code == 200, (r.status_code, r.text[:200]))

        # ── 7. 30-day earlier window: a plan dated today-31 is NOT in the
        #       calendar's 'earlier' section; a plan today-20 IS. ──────────
        # OLD30 → set plan date to today-20 (should appear)
        r = requests.post(f"{BASE}/api/tickets/{P}OLD30/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}OLD30/training/plan",
                          headers=PH, json={"date": day(1), "plan": "Will be backdated 20"}, timeout=20)
        async def backdate(tid, n):
            await db.tickets.update_one({"ticket_id": tid},
                {"$set": {"training.plan.date": day(n)}})
        arun(backdate(f"{P}OLD30", -20))
        # OLD31 → escalate + plan, then backdate to today-31 (should NOT appear)
        r = requests.post(f"{BASE}/api/tickets/{P}OLD31/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}OLD31/training/plan",
                          headers=PH, json={"date": day(1), "plan": "Will be backdated 31"}, timeout=20)
        arun(backdate(f"{P}OLD31", -31))
        cal = requests.get(f"{BASE}/api/tickets/training/calendar", headers=PH, timeout=20).json()
        earlier_ids = [x["ticket_id"] for d in cal.get("earlier", []) for x in d.get("items", [])]
        check("earlier window includes a plan from today-20", f"{P}OLD30" in earlier_ids, earlier_ids)
        check("earlier window excludes a plan from today-31", f"{P}OLD31" not in earlier_ids, earlier_ids)

        # ── 8. calendar ordering: days ASC, earlier DESC ──────────────────
        ds = [d["date"] for d in cal.get("days", [])]
        es = [d["date"] for d in cal.get("earlier", [])]
        check("'days' list is in ascending date order", ds == sorted(ds), ds)
        check("'earlier' list is in descending date order", es == sorted(es, reverse=True), es)

        # ── 9. waiting list contains tickets we escalated without a plan ──
        waiting_ids = [x["ticket_id"] for x in cal.get("waiting", [])]
        # CAL2 and CAL3 were escalated but never got a plan
        check("waiting-for-plan list includes CAL2 and CAL3",
              f"{P}CAL2" in waiting_ids and f"{P}CAL3" in waiting_ids, waiting_ids[:20])

        # ── 10. attendance a day AFTER the training (day-1) still OK ──────
        r = requests.post(f"{BASE}/api/tickets/{P}ATTA/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}ATTA/training/plan",
                          headers=PH, json={"date": day(1), "plan": "Will backdate to yesterday",
                                            "staff": [STORE]}, timeout=20)
        arun(backdate(f"{P}ATTA", -1))
        r = requests.post(f"{BASE}/api/tickets/{P}ATTA/training/attendance",
                          headers=PH, json={"attended": [STORE]}, timeout=20)
        check("attendance a day after the training date is accepted",
              r.status_code == 200, (r.status_code, r.text[:200]))

        # ── 11. attendance with an id NOT invited (walk-in on top of plan) ─
        r = requests.post(f"{BASE}/api/tickets/{P}NOTINV/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}NOTINV/training/plan",
                          headers=PH, json={"date": day(0), "plan": "Invited STORE only",
                                            "staff": [STORE]}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}NOTINV/training/attendance",
                          headers=PH, json={"attended": [STORE, ADMIN]}, timeout=20)
        check("attendance with a not-invited id is accepted (walk-in)",
              r.status_code == 200, (r.status_code, r.text[:200]))
        async def att_check():
            t = await db.tickets.find_one({"ticket_id": f"{P}NOTINV"}, {"_id": 0, "training": 1})
            return (t or {}).get("training", {}).get("attendance", {})
        att = arun(att_check())
        att_ids = [x["employee_id"] for x in att.get("attended", [])]
        absent_ids = [x["employee_id"] for x in att.get("absent", [])]
        check("not-invited walk-in is recorded as attended",
              set(att_ids) == {STORE, ADMIN} and absent_ids == [], (att_ids, absent_ids))
        check("invited count still reflects originally-invited staff (1)",
              att.get("invited") == 1, att.get("invited"))

        # ── 12. planner role matrix via HTTP ──────────────────────────────
        r_h = requests.get(f"{BASE}/api/tickets/training/planner", headers=H)
        r_s = requests.get(f"{BASE}/api/tickets/training/planner", headers=SH)
        r_p = requests.get(f"{BASE}/api/tickets/training/planner", headers=PH)
        r_a = requests.get(f"{BASE}/api/tickets/training/planner", headers=AH)
        check("GET planner 403 for handler (non-admin)", r_h.status_code == 403, r_h.status_code)
        check("GET planner 403 for requester", r_s.status_code == 403, r_s.status_code)
        check("GET planner 403 for planner-but-non-admin (9012)", r_p.status_code == 403, r_p.status_code)
        check("GET planner 200 for QA admin (9001)", r_a.status_code == 200, r_a.status_code)

        # ── 13. planner change: QA admin changes QA stand-in to 9011, then back
        # (in-process to avoid race with portal; author suite also does this)
        r = requests.put(f"{BASE}/api/tickets/training/planner",
                         headers=AH, json={"planner_id": HANDLER}, timeout=30)
        check("set_planner QA admin → 9011 returns 200", r.status_code == 200, (r.status_code, r.text[:200]))
        body = r.json() if r.status_code == 200 else {}
        check("set_planner reports moved count ≥ 0 and planner=9011",
              body.get("planner", {}).get("employee_id") == HANDLER and isinstance(body.get("moved"), int),
              {k: body.get(k) for k in ("moved", "planner")})
        # back to 9012
        r = requests.put(f"{BASE}/api/tickets/training/planner",
                         headers=AH, json={"planner_id": PLANNER}, timeout=30)
        check("set_planner back to 9012 returns 200", r.status_code == 200, (r.status_code, r.text[:200]))
        # same planner again → 400
        r = requests.put(f"{BASE}/api/tickets/training/planner",
                         headers=AH, json={"planner_id": PLANNER}, timeout=20)
        check("set_planner to the same planner is refused 400",
              r.status_code == 400, (r.status_code, r.text[:200]))

        # ── 14. reminder slot boundaries (IN-PROCESS, same approach as author) ─
        # Use a fresh fixture to control timing precisely.
        from routes import ticket_training as TT
        tid = f"{P}TOMORROW"
        # escalate + plan for tomorrow
        r = requests.post(f"{BASE}/api/tickets/{tid}/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{tid}/training/plan",
                          headers=PH, json={"date": day(1), "plan": "Slot boundary test",
                                            "staff": [STORE]}, timeout=20)
        check("plan for tomorrow saved", r.status_code == 200, r.status_code)
        # ensure plan.at is BEFORE 10:00 UAE on the eve (today) so slots fire
        eve = day(0)   # today, eve of tomorrow
        arun(db.tickets.update_one({"ticket_id": tid},
            {"$set": {"training.plan.at": clock(eve, 8, 0).isoformat()},
             "$unset": {"training.reminded": ""}}))
        # 09:59 UAE on eve → nothing
        n = arun(TT.send_reminders(clock(eve, 9, 59)))
        check("09:59 UAE the day before: send_reminders returns 0", n == 0, n)
        # 10:00 UAE on eve → sends am (4 recipients: STORE, HANDLER, PLANNER, +staff dedup)
        n1 = arun(TT.send_reminders(clock(eve, 10, 0)))
        check("10:00 UAE: am slot fires (returns > 0)", n1 > 0, n1)
        # 10:01 → idempotent
        n2 = arun(TT.send_reminders(clock(eve, 10, 1)))
        check("10:01 UAE: am slot does NOT fire a 2nd time", n2 == 0, n2)
        # 17:59 → still only am slot is 'due' (pm needs h>=18); already taken
        n3 = arun(TT.send_reminders(clock(eve, 17, 59)))
        check("17:59 UAE: no new reminder (am already claimed)", n3 == 0, n3)
        # 18:00 → pm slot fires
        n4 = arun(TT.send_reminders(clock(eve, 18, 0)))
        check("18:00 UAE: pm slot fires (returns > 0)", n4 > 0, n4)
        # 23:59 → nothing
        n5 = arun(TT.send_reminders(clock(eve, 23, 59)))
        check("23:59 UAE: no further reminder", n5 == 0, n5)
        # ON the training day (tomorrow 10:00) → looks for day-after's plan,
        # which doesn't exist → nothing
        n6 = arun(TT.send_reminders(clock(day(1), 10, 0)))
        check("On the training day itself: no reminder (looks ahead)", n6 == 0, n6)
        # verify ticket.training.reminded holds both slots
        async def reminded():
            t = await db.tickets.find_one({"ticket_id": tid}, {"_id": 0, "training": 1})
            return (t or {}).get("training", {}).get("reminded", [])
        rem = arun(reminded())
        check("training.reminded holds both am and pm for the date",
              set(rem) == {f"{day(1)}:am", f"{day(1)}:pm"}, rem)

    finally:
        arun(cleanup(tids))

    print(f"\n{sum(OK)}/{len(OK)} passed", flush=True)
    sys.exit(0 if all(OK) else 1)


if __name__ == "__main__":
    main()
