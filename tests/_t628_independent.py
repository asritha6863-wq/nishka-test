"""pt.628 — independent read-only sanity checks over HTTP.
QA accounts 9001 / 9011 / 9012 / 9013 only. No tickets created or modified.
Run alone or after t628 has finished. ~15 s."""
import os
import sys
import json
import requests
from pathlib import Path

# load backend .env
for line in Path("/app/backend/.env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

BASE = Path("/app/frontend/.env").read_text().split("REACT_APP_BACKEND_URL=", 1)[1].splitlines()[0].strip().rstrip("/")
API = BASE + "/api"
PW = os.environ["QA_ADMIN_PASSWORD"]

FAILS = []
PASS = 0


def ok(cond, msg):
    global PASS
    if cond:
        PASS += 1
        print("PASS", msg)
    else:
        FAILS.append(msg)
        print("FAIL", msg)


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": PW}, timeout=60)
    assert r.status_code == 200, (eid, r.status_code, r.text[:200])
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def main():
    h9001 = login("9001")
    h9011 = login("9011")
    h9012 = login("9012")
    h9013 = login("9013")
    unauth = {}

    # -- Permission Center: my-modules for 9013
    r = requests.get(API + "/my-modules/9013", headers=h9013, timeout=30)
    ok(r.status_code == 200, f"GET /my-modules/9013 200 (got {r.status_code})")
    if r.status_code == 200:
        mods = r.json()
        # may be a dict with permissions
        s = json.dumps(mods)
        ok('"chat"' in s and '"training"' in s, "my-modules lists chat and training")
        # chat/training on by default for everyone
        # look for leadership_reports / escalation_board falseness
        ok('"leadership_reports"' in s or "leadership" in s, "my-modules mentions leadership_reports")

    # -- Leadership Reports gate
    for p in ["/gold-sales/gp", "/gold-sales/net", "/reports/salesperson-discounts", "/gp-alerts"]:
        r13 = requests.get(API + p, headers=h9013, timeout=30)
        r01 = requests.get(API + p, headers=h9001, timeout=30)
        ru = requests.get(API + p, timeout=30)
        ok(r13.status_code == 403, f"9013 {p} -> 403 (got {r13.status_code})")
        ok(r01.status_code == 200, f"9001 {p} -> 200 (got {r01.status_code})")
        ok(ru.status_code == 401, f"unauth {p} -> 401 (got {ru.status_code})")

    # -- Helpdesk boards-access
    r = requests.get(API + "/helpdesk/boards-access", headers=h9013, timeout=30)
    ok(r.status_code == 200, f"boards-access 9013 200 (got {r.status_code})")
    if r.status_code == 200:
        d = r.json()
        for k in ("escalation_board", "mistakes_report", "approval_speed"):
            ok(k in d, f"boards-access has key {k}")
            ok(d.get(k) is False, f"9013 boards-access {k}=False (got {d.get(k)})")

    r = requests.get(API + "/helpdesk/boards-access", headers=h9012, timeout=30)
    if r.status_code == 200:
        d = r.json()
        for k in ("escalation_board", "mistakes_report", "approval_speed"):
            ok(d.get(k) is True, f"9012 boards-access {k}=True (got {d.get(k)})")

    # escalation board route
    r13 = requests.get(API + "/tickets/escalation/board", headers=h9013, timeout=30)
    r12 = requests.get(API + "/tickets/escalation/board", headers=h9012, timeout=30)
    ok(r13.status_code == 403, f"9013 escalation/board 403 (got {r13.status_code})")
    ok(r12.status_code == 200, f"9012 escalation/board 200 (got {r12.status_code})")

    # -- Training module
    r = requests.get(API + "/tickets/training/home", headers=h9013, timeout=30)
    ok(r.status_code == 200, f"9013 training/home 200 (got {r.status_code})")
    if r.status_code == 200:
        d = r.json()
        for k in ("calendar", "start", "planner_name", "today", "coming", "earlier"):
            ok(k in d, f"training/home has key {k}")
        ok(d.get("calendar") is False, f"9013 training.calendar=False (got {d.get('calendar')})")
        ok(d.get("start") is False, f"9013 training.start=False (got {d.get('start')})")

    r = requests.get(API + "/tickets/training/home", headers=h9001, timeout=30)
    if r.status_code == 200:
        d = r.json()
        ok(d.get("calendar") is True, f"9001 training.calendar=True (got {d.get('calendar')})")
        ok(d.get("start") is False, f"9001 training.start=False (got {d.get('start')})")

    # POST own/start as 9013 and 9001 => 403 (neither is the planner)
    for eid, h in [("9013", h9013), ("9001", h9001)]:
        r = requests.post(API + "/tickets/training/own/start", headers=h, json={"title": "QA628 test", "description": "x"}, timeout=30)
        ok(r.status_code == 403, f"POST training/own/start {eid} -> 403 (got {r.status_code})")

    # calendar as 9013 -> 403
    r = requests.get(API + "/tickets/training/calendar", headers=h9013, timeout=30)
    ok(r.status_code == 403, f"9013 training/calendar 403 (got {r.status_code})")

    # -- Reassign wording: pick an existing open QA ticket to look at dept
    # just test /ticket-desk endpoint exists on an open qa ticket if any; else skip
    open_qa = None
    r = requests.get(API + "/tickets?limit=100", headers=h9001, timeout=30)
    if r.status_code == 200:
        try:
            lst = r.json() if isinstance(r.json(), list) else r.json().get("tickets", [])
            for t in lst:
                tid = t.get("ticket_id") or t.get("ticket_number")
                if tid and str(tid).startswith("TKT-QA") and t.get("status") in ("open", "in_progress", "assigned"):
                    open_qa = tid
                    break
        except Exception:
            pass

    if open_qa:
        r = requests.get(API + f"/ticket-desk/{open_qa}", headers=h9001, timeout=30)
        ok(r.status_code == 200, f"ticket-desk {open_qa} 200 (got {r.status_code})")
        if r.status_code == 200:
            d = r.json()
            ok("dept" in d, f"ticket-desk has 'dept' key (keys: {list(d.keys())[:10]})")
    else:
        print("INFO no open QA ticket available for reassign-wording check")

    # -- handler_told structure: pick an open assigned QA ticket
    assigned_qa = None
    if r.status_code == 200:
        try:
            lst2 = requests.get(API + "/tickets?limit=100", headers=h9001, timeout=30).json()
            lst2 = lst2 if isinstance(lst2, list) else lst2.get("tickets", [])
            for t in lst2:
                tid = t.get("ticket_id") or t.get("ticket_number")
                if tid and str(tid).startswith("TKT-QA") and t.get("assigned_to") and t.get("status") in ("open", "in_progress", "assigned"):
                    assigned_qa = tid
                    break
        except Exception:
            pass

    if assigned_qa:
        r = requests.get(API + f"/tickets/{assigned_qa}", headers=h9001, timeout=30)
        if r.status_code == 200:
            d = r.json()
            tk = d.get("ticket") or d
            ht = tk.get("handler_told")
            ok(ht is not None, f"{assigned_qa} has handler_told")
            if ht:
                ok(ht.get("kind") == "handler", f"handler_told.kind=handler (got {ht.get('kind')})")
                ok(isinstance(ht.get("people"), list), "handler_told.people is a list")
    else:
        print("INFO no assigned open QA ticket available for handler_told check")

    print(f"\n{PASS} PASS, {len(FAILS)} FAIL")
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
