"""pt.612 — independent HTTP-angle tests for training escalation + plan.

Covers angles beyond the author suite (/app/backend/tests/_pt612_training.py):
  - parallel escalate: only one succeeds, planner gets exactly one bell
  - plan text > 600 chars is cut at 600
  - date = today (OK), today+366 (OK), today+367 (reject)
  - plan on status 'resolved' allowed; on 'closed' refused
  - requester also store head → listed once in loop
  - requester GET /tickets/{id} hides looped_in/internal notes but shows training
  - training_state for an anonymous unrelated QA user
  - my-tickets for 9012 excludes before escalation, includes after
  - HTTP 401 without a token on both endpoints

Safe: uses QA accounts 9001/9011/9012/9013 and TKT-QA612-IND-* fixture tickets only.
Sets qa_planner_id=9001 and restores (unset) at the end. Closes fixture tickets at end.
"""
import os, sys, asyncio, json, time, uuid
from datetime import datetime, timedelta, timezone
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from database import db  # noqa

BASE = os.environ.get("REACT_APP_BACKEND_URL", "https://nishka-one-preview-5.preview.emergentagent.com").rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
UAE_TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
T0 = datetime.utcnow() - timedelta(seconds=5)
STORE = "9013"
HANDLER = "9011"
PLANNER = "9001"
DIRECTOR = "9012"
P = "TKT-QA612-IND-"

OK = []
LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)

def arun(coro):
    return LOOP.run_until_complete(coro)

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
    return {
        "ticket_id": f"{P}{suffix}", "ticket_number": f"{P}{suffix}",
        "title": f"QA612-IND {suffix}", "description": "qa — ignore",
        "category": "hr_admin", "routed_to_department": "HR Department", "department": "HR Department",
        "type_code": "HR007", "type_name": "Training request",
        "priority": "low", "status": "assigned",
        "store_id": "HAMDAN", "store_name": "HAMDAN",
        "created_by": STORE, "created_by_name": "QA-STAFF (TEST)",
        "assigned_to": HANDLER, "assigned_to_name": "QA-MANAGER (TEST)",
        "assigned_at": now, "created_at": now, "updated_at": now,
        "escalation_level": 1, **extra,
    }


async def seed():
    """Upsert fixtures + set QA planner; capture original setting."""
    before = await db.helpdesk_engine_settings.find_one({"key": "training"}, {"_id": 0}) or {}
    docs = [
        tk("PAR"),                                     # for parallel escalate
        tk("CUT"),                                     # for 600-char plan
        tk("DATE"),                                    # for date bounds
        tk("RES", status="assigned"),                  # will move to resolved
        tk("HEAD", created_by=DIRECTOR, created_by_name="QA-DIRECTOR (TEST)"),  # requester = store head
        tk("VIEW"),                                    # for requester view hiding looped_in
        tk("ANON", status="open"),                     # for anon training_state
        tk("MINE"),                                    # for my-tickets of 9012
    ]
    for d in docs:
        await db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)
    await db.helpdesk_engine_settings.update_one(
        {"key": "training"}, {"$set": {"qa_planner_id": PLANNER}}, upsert=True
    )
    return before, [d["ticket_id"] for d in docs]


async def cleanup(before, tids):
    for tid in tids:
        await db.tickets.update_one(
            {"ticket_id": tid},
            {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}},
        )
    await db.notifications.update_many(
        {"reference_id": {"$in": tids}, "is_read": False},
        {"$set": {"is_read": True}},
    )
    # (main agent) always unset — a QA stand-in left by an earlier run must never be "restored"
    await db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": ""}})


def main():
    before, tids = arun(seed())
    try:
        tok_h = login(HANDLER)
        tok_p = login(PLANNER)
        tok_s = login(STORE)
        tok_d = login(DIRECTOR)
        H = {"Authorization": f"Bearer {tok_h}"}
        PH = {"Authorization": f"Bearer {tok_p}"}
        SH = {"Authorization": f"Bearer {tok_s}"}
        DH = {"Authorization": f"Bearer {tok_d}"}

        # ── 1. 401 without a token on both endpoints ───────────────────────
        r1 = requests.post(f"{BASE}/api/tickets/{P}PAR/training/escalate",
                           json={"mode": "keep"}, timeout=15)
        r2 = requests.post(f"{BASE}/api/tickets/{P}PAR/training/plan",
                           json={"date": day(2), "plan": "no auth"}, timeout=15)
        check("401 without a token on escalate", r1.status_code == 401, r1.status_code)
        check("401 without a token on plan", r2.status_code == 401, r2.status_code)

        # ── 2. training_state for a totally unrelated QA user (director,
        #      not in loop, not handler, not planner) ──────────────────────
        g = requests.get(f"{BASE}/api/tickets/{P}ANON", headers=DH, timeout=15).json()
        ts = (g.get("ticket") or {}).get("training_state", {})
        check("unrelated QA user: no buttons, planner still shown",
              ts.get("can_escalate") is False and ts.get("can_hand_over") is False
              and ts.get("can_plan") is False and (ts.get("planner") or {}).get("employee_id") == PLANNER,
              ts)

        # ── 3. my-tickets for 9012 before escalation (should NOT list MINE)
        before_mt = requests.get(f"{BASE}/api/tickets/my-tickets/{DIRECTOR}",
                                 headers=DH, timeout=20).json()
        before_ids = {x.get("ticket_id") for x in (before_mt if isinstance(before_mt, list) else before_mt.get("tickets", []))}
        check("9012 does NOT see QA612-IND-MINE in my-tickets before escalation",
              f"{P}MINE" not in before_ids)

        # ── 4. Parallel escalate: exactly one succeeds, planner gets ONE bell
        import concurrent.futures as cf
        def do_esc():
            return requests.post(f"{BASE}/api/tickets/{P}PAR/training/escalate",
                                 headers=H, json={"mode": "keep", "note": "parallel"},
                                 timeout=30)
        with cf.ThreadPoolExecutor(max_workers=2) as ex:
            f1, f2 = ex.submit(do_esc), ex.submit(do_esc)
            r1, r2 = f1.result(), f2.result()
        codes = sorted([r1.status_code, r2.status_code])
        check("parallel escalate: exactly one 200 and one 409/403",
              codes[0] == 200 and codes[1] in (403, 409), codes)
        # count planner bells
        async def count_bells():
            return await db.notifications.count_documents({
                "recipient_employee_id": PLANNER, "reference_id": f"{P}PAR",
                "notification_type": "ticket_training", "created_at": {"$gte": T0},
            })
        nb = arun(count_bells())
        check("planner gets exactly one ticket_training bell on parallel race",
              nb == 1, nb)

        # ── 5. Plan text > 600 chars gets cut at 600 ───────────────────────
        requests.post(f"{BASE}/api/tickets/{P}CUT/training/escalate",
                      headers=H, json={"mode": "keep"}, timeout=20)
        long_plan = "X" * 650 + " end"
        r = requests.post(f"{BASE}/api/tickets/{P}CUT/training/plan",
                          headers=PH, json={"date": day(2), "plan": long_plan}, timeout=20)
        check("long plan accepted (200)", r.status_code == 200, (r.status_code, r.text[:200]))
        async def plan_note():
            t = await db.tickets.find_one({"ticket_id": f"{P}CUT"}, {"_id": 0, "training": 1})
            return ((t or {}).get("training") or {}).get("plan", {}).get("note", "")
        note = arun(plan_note())
        check("plan note is cut at 600 characters", len(note) == 600, len(note))

        # ── 6. Date bounds: today OK, today+366 OK, today+367 reject ───────
        requests.post(f"{BASE}/api/tickets/{P}DATE/training/escalate",
                      headers=H, json={"mode": "keep"}, timeout=20)
        r = requests.post(f"{BASE}/api/tickets/{P}DATE/training/plan",
                          headers=PH, json={"date": day(0), "plan": "today is fine"},
                          timeout=15)
        check("today is accepted as training date", r.status_code == 200,
              (r.status_code, r.text[:200]))
        r = requests.post(f"{BASE}/api/tickets/{P}DATE/training/plan",
                          headers=PH, json={"date": day(366), "plan": "edge day 366"},
                          timeout=15)
        check("today+366 days is accepted", r.status_code == 200,
              (r.status_code, r.text[:200]))
        r = requests.post(f"{BASE}/api/tickets/{P}DATE/training/plan",
                          headers=PH, json={"date": day(367), "plan": "too far"},
                          timeout=15)
        check("today+367 days is refused with 400 'year ahead'",
              r.status_code == 400 and "year ahead" in (r.text or ""),
              (r.status_code, r.text[:200]))

        # ── 7. 'resolved' allows plan; 'closed' refuses ────────────────────
        requests.post(f"{BASE}/api/tickets/{P}RES/training/escalate",
                      headers=H, json={"mode": "keep"}, timeout=20)
        arun(db.tickets.update_one({"ticket_id": f"{P}RES"},
                                          {"$set": {"status": "resolved"}}))
        r = requests.post(f"{BASE}/api/tickets/{P}RES/training/plan",
                          headers=PH, json={"date": day(3), "plan": "Resolved still OK"},
                          timeout=15)
        check("plan on 'resolved' ticket is still allowed", r.status_code == 200,
              (r.status_code, r.text[:200]))
        arun(db.tickets.update_one({"ticket_id": f"{P}RES"},
                                          {"$set": {"status": "closed"}}))
        r = requests.post(f"{BASE}/api/tickets/{P}RES/training/plan",
                          headers=PH, json={"date": day(4), "plan": "Closed now"},
                          timeout=15)
        check("plan on 'closed' ticket is refused 400",
              r.status_code == 400 and "closed" in (r.text or ""),
              (r.status_code, r.text[:200]))

        # ── 8. Requester who is also store head → listed once ──────────────
        r = requests.post(f"{BASE}/api/tickets/{P}HEAD/training/escalate",
                          headers=H, json={"mode": "keep"}, timeout=20)
        check("escalate HEAD succeeds", r.status_code == 200,
              (r.status_code, r.text[:200]))
        async def head_loop():
            t = await db.tickets.find_one({"ticket_id": f"{P}HEAD"}, {"_id": 0, "training": 1})
            return (t or {}).get("training", {})
        tr = arun(head_loop())
        loop_ids = [x["employee_id"] for x in tr.get("loop", [])]
        check("requester-also-store-head appears exactly once in loop",
              loop_ids.count(DIRECTOR) == 1, loop_ids)

        # ── 9. Requester view: hides looped_in/internal, shows training ────
        requests.post(f"{BASE}/api/tickets/{P}VIEW/training/escalate",
                      headers=H, json={"mode": "keep", "note": "sensitive"}, timeout=20)
        g = requests.get(f"{BASE}/api/tickets/{P}VIEW", headers=SH, timeout=15).json()
        t_view = g.get("ticket") or {}
        has_training = bool(t_view.get("training"))
        looped = t_view.get("looped_in")
        check("requester sees ticket.training", has_training, bool(has_training))
        check("requester does NOT see looped_in list on ticket",
              looped in (None, [], 0) or looped is None, looped)
        # comments: internal note (if any) must not be visible to requester
        internal_visible = any((c.get("is_internal") is True) for c in (g.get("comments") or []))
        check("requester does not see internal comments",
              not internal_visible, internal_visible)

        # ── 10. my-tickets for 9012 AFTER escalation includes MINE (9012 is store head)
        requests.post(f"{BASE}/api/tickets/{P}MINE/training/escalate",
                      headers=H, json={"mode": "keep"}, timeout=20)
        after_mt = requests.get(f"{BASE}/api/tickets/my-tickets/{DIRECTOR}",
                                headers=DH, timeout=20).json()
        after_ids = {x.get("ticket_id") for x in (after_mt if isinstance(after_mt, list) else after_mt.get("tickets", []))}
        check("9012 sees QA612-IND-MINE in my-tickets AFTER escalation",
              f"{P}MINE" in after_ids, len(after_ids))

    finally:
        arun(cleanup(before, tids))

    print(f"\n{sum(OK)}/{len(OK)} passed", flush=True)
    sys.exit(0 if all(OK) else 1)


if __name__ == "__main__":
    main()
