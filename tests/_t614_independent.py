"""pt.614 — INDEPENDENT second-pair-of-eyes HTTP tests (do NOT re-run author).
Covers: true-overlap edge cases (boundary, place case/space, whole-day, trainer=planner default),
plan validation (missing end, end<=start, place trim), feedback privacy + validation,
report access matrix + file validity + filename, rebook double-tap / role matrix / old-payload compat,
last-name-optional name building in /api/employees/full (dry-run via validation errors, never created).
Safe: QA 9001/9011/9012/9013 only. Fixtures TKT-QA614-IND-*. Closes on exit, never deletes.
"""
import os, sys, io, asyncio, json
from datetime import datetime, timedelta, timezone
import requests

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
os.environ["SAFETY_MODE"] = "true"
from database import db  # noqa

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
UAE_TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
STORE, HANDLER, PLANNER, ADMIN = "9013", "9011", "9012", "9001"
T0 = datetime.utcnow() - timedelta(seconds=5)
P = "TKT-QA614-IND-"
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


def tk(suffix, **extra):
    now = datetime.now(timezone.utc)
    return {"ticket_id": f"{P}{suffix}", "ticket_number": f"{P}{suffix}",
            "title": f"QA614-IND {suffix}", "description": "qa — ignore",
            "category": "hr_admin", "routed_to_department": "HR Department", "department": "HR Department",
            "type_code": "HR007", "type_name": "Training request",
            "priority": "low", "status": "assigned",
            "store_id": "AL QUOZ", "store_name": "AL QUOZ",
            "created_by": STORE, "created_by_name": "QA-STAFF (TEST)",
            "assigned_to": HANDLER, "assigned_to_name": "QA-MANAGER (TEST)",
            "assigned_at": now, "created_at": now, "updated_at": now,
            "escalation_level": 1, **extra}


async def seed():
    suffixes = ["A", "B", "C", "D", "FB", "RB1", "RB2", "FUT", "WD", "OLD"]
    for s in suffixes:
        d = tk(s)
        await db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)
    await db.helpdesk_engine_settings.update_one(
        {"key": "training"}, {"$set": {"qa_planner_id": PLANNER}, "$unset": {"qa_changes": ""}}, upsert=True)
    return [f"{P}{s}" for s in suffixes]


async def cleanup(tids):
    for tid in tids:
        await db.tickets.update_one({"ticket_id": tid},
            {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    # the follow-up trainings opened from these fixtures (TKT-QA-FU-…) are closed too
    await db.tickets.update_many({"ticket_id": {"$regex": "^TKT-QA-FU-"}, "training.follow_up_of": {"$in": tids}, "status": {"$ne": "closed"}},
                                 {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    # Re-key any feedback written against fixtures (like author suite does)
    stamp = datetime.utcnow().isoformat()
    async for fb in db.training_feedback.find({"ticket_id": {"$in": tids}}, {"_id": 1, "ticket_id": 1}):
        await db.training_feedback.update_one({"_id": fb["_id"]},
            {"$set": {"ticket_id": f"{fb['ticket_id']}#old-{stamp}"}})
    # mark QA planner-bell notifications read
    await db.notifications.update_many({"reference_id": {"$in": tids}, "is_read": False},
                                       {"$set": {"is_read": True}})
    await db.helpdesk_engine_settings.update_one({"key": "training"},
        {"$unset": {"qa_planner_id": "", "qa_changes": ""}})


def plan_payload(**kw):
    out = {"date": day(2), "plan": "QA614 independent check", "staff": []}
    out.update(kw)
    return out


def main():
    tids = arun(seed())
    try:
        tok_h, tok_p, tok_s, tok_a = login(HANDLER), login(PLANNER), login(STORE), login(ADMIN)
        H = {"Authorization": f"Bearer {tok_h}"}
        PH = {"Authorization": f"Bearer {tok_p}"}
        SH = {"Authorization": f"Bearer {tok_s}"}
        AH = {"Authorization": f"Bearer {tok_a}"}

        # Escalate A/B/C/D/FUT/WD to get planner=PLANNER
        for s in ("A", "B", "C", "D", "FB", "RB1", "RB2", "FUT", "WD", "OLD"):
            r = requests.post(f"{BASE}/api/tickets/{P}{s}/training/escalate",
                              headers=H, json={"mode": "keep"}, timeout=20)
            if r.status_code != 200:
                print("WARN escalate", s, r.status_code, r.text[:200])

        # ── 1. Plan validation — time/place edge cases ────────────────────
        # only start, no end
        r = requests.post(f"{BASE}/api/tickets/{P}A/training/plan", headers=PH,
                          json=plan_payload(start="10:00"), timeout=20)
        check("plan with only start (no end) refused 400",
              r.status_code == 400, (r.status_code, r.text[:200]))
        # end <= start
        r = requests.post(f"{BASE}/api/tickets/{P}A/training/plan", headers=PH,
                          json=plan_payload(start="10:00", end="10:00"), timeout=20)
        check("plan with end == start refused 400",
              r.status_code == 400, (r.status_code, r.text[:200]))
        r = requests.post(f"{BASE}/api/tickets/{P}A/training/plan", headers=PH,
                          json=plan_payload(start="11:00", end="10:00"), timeout=20)
        check("plan with end < start refused 400",
              r.status_code == 400, (r.status_code, r.text[:200]))
        # place at exactly 80 chars is accepted and preserved
        p80 = "X" * 80
        r = requests.post(f"{BASE}/api/tickets/{P}A/training/plan", headers=PH,
                          json=plan_payload(start="10:00", end="12:00", place=p80,
                                            trainer=PLANNER), timeout=20)
        check("plan with 80-char place accepted",
              r.status_code == 200, (r.status_code, r.text[:200]))
        got = r.json().get("plan", {})
        check("80-char place stored verbatim", got.get("place") == p80, got.get("place"))
        # place > 80 chars trimmed
        r = requests.post(f"{BASE}/api/tickets/{P}A/training/plan", headers=PH,
                          json=plan_payload(start="10:00", end="12:00", place="Y" * 120,
                                            trainer=PLANNER), timeout=20)
        check("plan with >80-char place trimmed to 80",
              r.status_code == 200 and len((r.json().get("plan") or {}).get("place", "")) == 80,
              (r.status_code, r.text[:200]))

        # ── 2. Old-payload compat: date + plan + staff (no time/place) ────
        r = requests.post(f"{BASE}/api/tickets/{P}WD/training/plan", headers=PH,
                          json={"date": day(2), "plan": "Old-style whole-day plan", "staff": [STORE]},
                          timeout=20)
        check("old payload (no time/place/trainer) still accepted",
              r.status_code == 200, (r.status_code, r.text[:200]))
        pl = r.json().get("plan", {})
        check("old payload plan has empty start/end/place",
              pl.get("start") == "" and pl.get("end") == "" and (pl.get("place") or "") == "",
              {k: pl.get(k) for k in ("start", "end", "place")})

        # ── 3. Overlap rule via /training/clashes ─────────────────────────
        # Baseline: plan B at same day as A (day+2), same place, overlapping times
        r = requests.post(f"{BASE}/api/tickets/{P}B/training/plan", headers=PH,
                          json=plan_payload(start="11:00", end="13:00", place="ROOM-ONE",
                                            trainer=PLANNER, date=day(2)), timeout=20)
        check("set up B (11-13, ROOM-ONE)", r.status_code == 200, r.text[:200])

        # (a) Same place + overlap from a draft (10:00-12:00, ROOM-ONE)
        r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=PH,
                         params={"date": day(2), "start": "10:00", "end": "12:00",
                                 "place": "ROOM-ONE", "trainer": ADMIN,
                                 "ticket_id": f"{P}NOTEXIST"}, timeout=20)
        body = r.json() if r.status_code == 200 else {}
        clash = body.get("clashes", [])
        check("same place + overlapping time → clash (why contains 'place')",
              any(c.get("ticket_id") == f"{P}B" and "place" in c.get("why", "") for c in clash),
              clash)

        # (b) Same place + CASE/SPACE variation → still clash
        r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=PH,
                         params={"date": day(2), "start": "10:30", "end": "11:30",
                                 "place": "  room-one  ", "trainer": ADMIN,
                                 "ticket_id": f"{P}NOTEXIST"}, timeout=20)
        clash = r.json().get("clashes", [])
        check("place case/space variation still clashes",
              any(c.get("ticket_id") == f"{P}B" for c in clash), clash)

        # (c) Same trainer + different place + overlap → clash (why 'trainer')
        r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=PH,
                         params={"date": day(2), "start": "11:30", "end": "12:30",
                                 "place": "ROOM-TWO", "trainer": PLANNER,
                                 "ticket_id": f"{P}NOTEXIST"}, timeout=20)
        clash = r.json().get("clashes", [])
        check("same trainer + different place + overlap → clash (why 'trainer')",
              any(c.get("ticket_id") == f"{P}B" and "trainer" in c.get("why", "") for c in clash),
              clash)

        # (d) Different place + different trainer + overlap → NO clash, goes to 'others'
        r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=PH,
                         params={"date": day(2), "start": "11:30", "end": "12:30",
                                 "place": "ROOM-TWO", "trainer": ADMIN,
                                 "ticket_id": f"{P}NOTEXIST"}, timeout=20)
        body = r.json()
        check("different place + different trainer + overlap → NO clash",
              not any(c.get("ticket_id") == f"{P}B" for c in body.get("clashes", [])),
              body.get("clashes", []))
        check("non-clashing same-day sessions counted in 'others' (>=1)",
              body.get("others", 0) >= 1, body.get("others"))

        # (e) Same place + BACK-TO-BACK times (end == next start) → NO clash
        # B is 11:00-13:00 at ROOM-ONE. Draft 13:00-14:00 at ROOM-ONE should NOT clash.
        r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=PH,
                         params={"date": day(2), "start": "13:00", "end": "14:00",
                                 "place": "ROOM-ONE", "trainer": ADMIN,
                                 "ticket_id": f"{P}NOTEXIST"}, timeout=20)
        clash = r.json().get("clashes", [])
        check("back-to-back times (end==next start) at same place → NO clash",
              not any(c.get("ticket_id") == f"{P}B" for c in clash), clash)

        # (f) Whole-day session at same place vs timed session → clash
        # Plan C as whole-day at ROOM-ONE on day+2
        r = requests.post(f"{BASE}/api/tickets/{P}C/training/plan", headers=PH,
                          json={"date": day(2), "plan": "Whole-day at same place",
                                "place": "ROOM-ONE", "staff": []}, timeout=20)
        check("set up C (whole-day, ROOM-ONE)",
              r.status_code == 200, r.text[:200])
        r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=PH,
                         params={"date": day(2), "start": "15:00", "end": "16:00",
                                 "place": "ROOM-ONE", "trainer": ADMIN,
                                 "ticket_id": f"{P}NOTEXIST"}, timeout=20)
        clash = r.json().get("clashes", [])
        check("whole-day session at same place clashes with any timed one",
              any(c.get("ticket_id") == f"{P}C" for c in clash), clash)

        # (g) trainer="" (empty) means planner holds it → compare against PLANNER
        # B's trainer is PLANNER. Draft with empty trainer + different place → clash on trainer
        r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=PH,
                         params={"date": day(2), "start": "11:30", "end": "12:30",
                                 "place": "ROOM-THREE", "trainer": "",
                                 "ticket_id": f"{P}NOTEXIST"}, timeout=20)
        clash = r.json().get("clashes", [])
        check("empty trainer defaults to current user (planner) → trainer clash",
              any(c.get("ticket_id") == f"{P}B" and "trainer" in c.get("why", "") for c in clash),
              clash)

        # ── 4. Clashes endpoint access matrix ─────────────────────────────
        for role, hdr, name, expected in [("handler", H, "handler", 403),
                                          ("requester", SH, "requester", 403)]:
            r = requests.get(f"{BASE}/api/tickets/training/clashes", headers=hdr,
                             params={"date": day(2)}, timeout=15)
            check(f"/clashes {expected} for {name}", r.status_code == expected, r.status_code)
        r = requests.get(f"{BASE}/api/tickets/training/clashes",
                         params={"date": day(2)}, timeout=15)
        check("/clashes 401 without a token", r.status_code == 401, r.status_code)

        # ── 5. Feedback validation + privacy ──────────────────────────────
        # Plan FB for today (+staff=[STORE]), mark attendance for STORE
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/plan", headers=PH,
                          json={"date": day(0), "plan": "FB test session",
                                "start": "10:00", "end": "11:00",
                                "place": "ROOM-ONE", "staff": [STORE]}, timeout=20)
        check("plan FB for today saved", r.status_code == 200, r.text[:300])
        # before attendance: feedback POST → 400
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=SH,
                          json={"stars": 5, "comment": "early"}, timeout=15)
        check("feedback POST before attendance → 400",
              r.status_code == 400, (r.status_code, r.text[:200]))
        # save attendance (STORE attended)
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/attendance", headers=PH,
                          json={"attended": [STORE]}, timeout=20)
        check("attendance saved for FB",
              r.status_code == 200, (r.status_code, r.text[:300]))
        # 401 unauth
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback",
                          json={"stars": 4}, timeout=15)
        check("feedback 401 without a token", r.status_code == 401, r.status_code)
        # stars=0 → 422 (pydantic ge=1) or 400
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=SH,
                          json={"stars": 0}, timeout=15)
        check("feedback stars=0 refused (400/422)",
              r.status_code in (400, 422), (r.status_code, r.text[:200]))
        # stars=6 → 422
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=SH,
                          json={"stars": 6}, timeout=15)
        check("feedback stars=6 refused (400/422)",
              r.status_code in (400, 422), (r.status_code, r.text[:200]))
        # missing stars → 422
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=SH,
                          json={"comment": "x"}, timeout=15)
        check("feedback missing stars refused (400/422)",
              r.status_code in (400, 422), (r.status_code, r.text[:200]))
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=SH,
                          json={"stars": 4, "comment": "A" * 501}, timeout=15)
        check("feedback with a 501-char comment refused (400)",
              r.status_code == 400, (r.status_code, r.text[:200]))
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=SH,
                          json={"stars": 4, "comment": "A" * 500}, timeout=15)
        check("feedback stars=4, 500-char comment accepted",
              r.status_code == 200, (r.status_code, r.text[:200]))
        # non-attendee (HANDLER was not attending this training) → 403
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=H,
                          json={"stars": 5}, timeout=15)
        check("feedback 403 when actor was not an attendee",
              r.status_code == 403, (r.status_code, r.text[:200]))
        # ADMIN was neither invited nor attended → 403
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=AH,
                          json={"stars": 3}, timeout=15)
        check("feedback 403 for unrelated QA admin (not an attendee)",
              r.status_code == 403, (r.status_code, r.text[:200]))
        # attendee can change their answer (upsert, still one row)
        r = requests.post(f"{BASE}/api/tickets/{P}FB/training/feedback", headers=SH,
                          json={"stars": 2, "comment": "Updated"}, timeout=15)
        check("attendee can change their feedback (200)", r.status_code == 200, r.text[:200])

        async def count_feedback():
            return await db.training_feedback.count_documents(
                {"ticket_id": f"{P}FB", "employee_id": STORE})
        n = arun(count_feedback())
        check("feedback stays ONE row per attendee (upsert, not insert)",
              n == 1, n)

        # Feedback privacy on ticket detail: the ordinary unrelated employee (HANDLER
        # is actually in the loop as handler; ADMIN is unrelated for this ticket)
        # — ADMIN HAS calendar access so will see rows (by design). Test: a bystander
        # (we use requester with no calendar = STORE itself is the attendee). Use the
        # ticket detail endpoint to confirm STORE sees only can_give+mine (no rows/avg).
        r = requests.get(f"{BASE}/api/tickets/{P}FB", headers=SH, timeout=15)
        if r.status_code == 200:
            fb = ((r.json() or {}).get("ticket") or {}).get("training_state", {}).get("feedback") or {}
            check("attendee ticket detail: has can_give and mine, no 'rows' leak",
                  "mine" in fb and "rows" not in fb and "average" not in fb, list(fb.keys()))
        else:
            check("attendee can read ticket detail (/{id})", False, r.status_code)
        # planner view should have rows/average/answered/waiting
        r = requests.get(f"{BASE}/api/tickets/{P}FB", headers=PH, timeout=15)
        if r.status_code == 200:
            fb = ((r.json() or {}).get("ticket") or {}).get("training_state", {}).get("feedback") or {}
            check("planner ticket detail: sees rows + average + answered + waiting",
                  all(k in fb for k in ("rows", "average", "answered", "waiting")), list(fb.keys()))

        # ── 6. Report access matrix + 400 bad month ───────────────────────
        r = requests.get(f"{BASE}/api/tickets/training/report", timeout=15)
        check("report JSON 401 without a token", r.status_code == 401, r.status_code)
        r = requests.get(f"{BASE}/api/tickets/training/report", headers=H, timeout=20)
        check("report JSON 403 for handler (no HR/admin)", r.status_code == 403, r.status_code)
        r = requests.get(f"{BASE}/api/tickets/training/report", headers=SH, timeout=20)
        check("report JSON 403 for ordinary employee", r.status_code == 403, r.status_code)
        r = requests.get(f"{BASE}/api/tickets/training/report", headers=PH, timeout=20)
        check("report JSON 200 for planner", r.status_code == 200, r.status_code)
        r = requests.get(f"{BASE}/api/tickets/training/report", headers=AH, timeout=20)
        check("report JSON 200 for QA admin", r.status_code == 200, r.status_code)
        # bad month → 400
        r = requests.get(f"{BASE}/api/tickets/training/report?month=2026-13", headers=AH, timeout=15)
        check("report month=2026-13 → 400", r.status_code == 400, (r.status_code, r.text[:200]))
        r = requests.get(f"{BASE}/api/tickets/training/report?month=junk", headers=AH, timeout=15)
        check("report month=junk → 400", r.status_code == 400, (r.status_code, r.text[:200]))

        # ── 7. Report xlsx/pdf validity + access + empty month ────────────
        r = requests.get(f"{BASE}/api/tickets/training/report.xlsx", headers=AH, timeout=30)
        check("report.xlsx 200 for QA admin", r.status_code == 200, r.status_code)
        check("report.xlsx content-type is openxml spreadsheet",
              "spreadsheetml" in r.headers.get("content-type", ""), r.headers.get("content-type"))
        check("report.xlsx has a filename in Content-Disposition",
              "filename=" in r.headers.get("content-disposition", "").lower(),
              r.headers.get("content-disposition"))
        # openable
        try:
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(r.content))
            sheets = set(wb.sheetnames)
            check("report.xlsx opens with openpyxl and has 3 sheets",
                  {"Attendance", "Trainings", "By employee"} <= sheets, sheets)
        except Exception as e:
            check("report.xlsx opens with openpyxl", False, str(e)[:200])
        r = requests.get(f"{BASE}/api/tickets/training/report.xlsx", headers=H, timeout=15)
        check("report.xlsx 403 for handler", r.status_code == 403, r.status_code)
        r = requests.get(f"{BASE}/api/tickets/training/report.xlsx", timeout=15)
        check("report.xlsx 401 without a token", r.status_code == 401, r.status_code)

        r = requests.get(f"{BASE}/api/tickets/training/report.pdf", headers=AH, timeout=30)
        check("report.pdf 200 for QA admin", r.status_code == 200, r.status_code)
        check("report.pdf content-type application/pdf",
              r.headers.get("content-type", "") == "application/pdf", r.headers.get("content-type"))
        check("report.pdf starts with %PDF header",
              r.content[:4] == b"%PDF", r.content[:10])
        r = requests.get(f"{BASE}/api/tickets/training/report.pdf", headers=SH, timeout=15)
        check("report.pdf 403 for ordinary employee", r.status_code == 403, r.status_code)
        # empty month (far past) still returns valid files
        r = requests.get(f"{BASE}/api/tickets/training/report.xlsx?month=2000-01",
                         headers=AH, timeout=20)
        check("report.xlsx for empty past month still returns valid 200 xlsx",
              r.status_code == 200 and "spreadsheetml" in r.headers.get("content-type", ""),
              (r.status_code, r.headers.get("content-type")))
        r = requests.get(f"{BASE}/api/tickets/training/report.pdf?month=2000-01",
                         headers=AH, timeout=20)
        check("report.pdf for empty past month still returns valid %PDF",
              r.status_code == 200 and r.content[:4] == b"%PDF",
              (r.status_code, r.content[:10]))

        # ── 8. Rebook — role + double-tap + GET/POST ──────────────────────
        # Plan RB1 for today with 2 staff (STORE + HANDLER), attend only STORE
        r = requests.post(f"{BASE}/api/tickets/{P}RB1/training/plan", headers=PH,
                          json={"date": day(0), "plan": "RB1 session",
                                "staff": [STORE, HANDLER]}, timeout=20)
        check("plan RB1 for today with 2 staff", r.status_code == 200, r.text[:300])
        r = requests.post(f"{BASE}/api/tickets/{P}RB1/training/attendance", headers=PH,
                          json={"attended": [STORE]}, timeout=20)
        check("attend RB1 (STORE only; HANDLER missed)",
              r.status_code == 200, (r.status_code, r.text[:200]))

        # rebook GET: 401 unauth
        r = requests.get(f"{BASE}/api/tickets/{P}RB1/training/rebook", timeout=15)
        check("GET /rebook 401 without a token", r.status_code == 401, r.status_code)
        # rebook GET: 403 for requester / handler
        r = requests.get(f"{BASE}/api/tickets/{P}RB1/training/rebook", headers=SH, timeout=15)
        check("GET /rebook 403 for requester",
              r.status_code == 403, (r.status_code, r.text[:200]))
        r = requests.get(f"{BASE}/api/tickets/{P}RB1/training/rebook", headers=H, timeout=15)
        check("GET /rebook 403 for the ticket handler (non-planner)",
              r.status_code == 403, (r.status_code, r.text[:200]))
        # rebook GET: 200 for planner
        r = requests.get(f"{BASE}/api/tickets/{P}RB1/training/rebook", headers=PH, timeout=15)
        check("GET /rebook 200 for planner",
              r.status_code == 200, (r.status_code, r.text[:200]))
        body = r.json() if r.status_code == 200 else {}
        check("GET /rebook returns {missed, sessions}",
              set(body.keys()) >= {"missed", "sessions"} and
              any(x.get("employee_id") == HANDLER for x in body.get("missed", [])),
              body)

        # rebook POST target='new' → opens TKT-QA-FU-xxxxxxxx (QA follow-up id format)
        r = requests.post(f"{BASE}/api/tickets/{P}RB1/training/rebook", headers=PH,
                          json={"target": "new"}, timeout=25)
        check("POST /rebook target='new' 200",
              r.status_code == 200, (r.status_code, r.text[:300]))
        body = r.json() if r.status_code == 200 else {}
        to = body.get("to", "")
        check("Follow-up id is TKT-QA-FU-* for a QA training (not a real number)",
              to.startswith("TKT-QA-FU-"), to)
        # Double-tap: repeat the rebook → 400 (nobody left) or 409
        r = requests.post(f"{BASE}/api/tickets/{P}RB1/training/rebook", headers=PH,
                          json={"target": "new"}, timeout=20)
        check("second identical rebook refused (400/409, no duplicate ticket)",
              r.status_code in (400, 409), (r.status_code, r.text[:200]))

        # rebook POST before attendance → 400
        r = requests.post(f"{BASE}/api/tickets/{P}OLD/training/plan", headers=PH,
                          json={"date": day(1), "plan": "RB2 not finished yet",
                                "staff": [STORE]}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}OLD/training/rebook", headers=PH,
                          json={"target": "new"}, timeout=15)
        check("POST /rebook before attendance saved → 400",
              r.status_code == 400, (r.status_code, r.text[:200]))

        # rebook POST target=<finished-ticket-id> (someone else's / finished) → 400
        r = requests.post(f"{BASE}/api/tickets/{P}RB2/training/plan", headers=PH,
                          json={"date": day(0), "plan": "RB2 for target refuse",
                                "staff": [STORE, HANDLER]}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}RB2/training/attendance", headers=PH,
                          json={"attended": [STORE]}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}RB2/training/rebook", headers=PH,
                          json={"target": f"{P}RB1"}, timeout=20)
        check("POST /rebook into a ticket whose attendance is already saved → 400",
              r.status_code == 400, (r.status_code, r.text[:200]))

        # ── 9. EmployeeCreateFull — last_name is Optional (pydantic validation) ──
        # We DO NOT create an employee (safety). We rely on validation-only:
        #   POST with employee_id that already exists (9013) and NO last_name,
        #   first_name present → should be refused with 'Employee ID already exists'
        #   (meaning name-gap check didn't fire; last_name is NOT required).
        import secrets
        payload = {"employee_id": "9013", "first_name": "QA-STAFF",
                   "date_of_birth": "1990-01-01", "official_mobile": "+971500000013"}
        r = requests.post(f"{BASE}/api/employees/full", headers=AH, json=payload, timeout=20)
        text = (r.text or "").lower()
        check("POST /employees/full without last_name: gap check does not flag last name",
              "last name" not in text,
              (r.status_code, r.text[:300]))
        # Empty-string last_name also fine
        payload2 = {**payload, "last_name": ""}
        r = requests.post(f"{BASE}/api/employees/full", headers=AH, json=payload2, timeout=20)
        check("POST /employees/full with last_name='' : gap check does not flag last name",
              "last name" not in (r.text or "").lower(),
              (r.status_code, r.text[:300]))
        # Missing first_name must still be flagged
        payload3 = {"employee_id": "9999", "last_name": "ONLY",
                    "date_of_birth": "1990-01-01", "official_mobile": "+971500000999"}
        r = requests.post(f"{BASE}/api/employees/full", headers=AH, json=payload3, timeout=20)
        check("POST /employees/full without first_name is still refused (first name flagged)",
              r.status_code in (400, 422) and "first" in (r.text or "").lower().replace("_", " "),
              (r.status_code, r.text[:300]))

        # _required_profile_gaps unit: directly call via in-process to verify no 'Last Name'
        from routes.users import _required_profile_gaps
        gaps_no_last = _required_profile_gaps({"first_name": "A", "date_of_birth": "1990-01-01",
                                               "official_mobile": "+971"})
        check("_required_profile_gaps({first,dob,mobile, no last}) is []",
              gaps_no_last == [], gaps_no_last)
        gaps_no_first = _required_profile_gaps({"last_name": "A", "date_of_birth": "1990-01-01",
                                                "official_mobile": "+971"})
        check("_required_profile_gaps without first_name still flags First Name",
              "First Name" in gaps_no_first and "Last Name" not in gaps_no_first,
              gaps_no_first)

        # Confirm the live record 9013 is untouched: first_name 'QA-STAFF', last_name '(TEST)'
        async def check9013():
            u = await db.users.find_one({"employee_id": "9013"},
                {"_id": 0, "first_name": 1, "last_name": 1, "name": 1})
            return u or {}
        u = arun(check9013())
        check("QA 9013 record untouched: first_name='QA-STAFF', last_name='(TEST)'",
              (u.get("first_name") or "").upper() == "QA-STAFF"
              and "(TEST)" in (u.get("last_name") or "").upper(),
              u)

    finally:
        arun(cleanup(tids))

    print(f"\n{sum(OK)}/{len(OK)} passed", flush=True)
    sys.exit(0 if all(OK) else 1)


if __name__ == "__main__":
    main()
