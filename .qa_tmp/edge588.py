# pt.588 edge probes — QA tickets by 9013 only, self-cleaning via bulk-delete as 9001
import os, sys, requests
from pymongo import MongoClient
from dotenv import dotenv_values
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
PW = os.environ["QA_ADMIN_PASSWORD"]
env = dotenv_values("/app/backend/.env")
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
R = []
def tok(e):
    r = requests.post(f"{B}/login", json={"employee_id": e, "password": PW}, timeout=60); r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
def chk(n, c, x=""):
    R.append((n, c)); print("PASS" if c else "FAIL", n, x)
H13, H11, H12, H01 = tok("9013"), tok("9011"), tok("9012"), tok("9001")
ids = []
DESC = os.environ.get("DESC", "qa desc with trailing  \n")
try:
    r = requests.post(f"{B}/tickets?created_by=9013", headers=H13, json={"title": "QA588 EDGE", "description": DESC, "category": "it_hardware", "type_code": "ITH003", "store_id": "HAMDAN"}, timeout=90)
    t = r.json(); tid = t.get("ticket_id") or (t.get("ticket") or {}).get("ticket_id"); ids.append(tid); print("created", r.status_code, tid)
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "pending_approval", "pending_approval_by": "9011", "assigned_to": None}})
    g = requests.get(f"{B}/tickets/{tid}", headers=H11, timeout=60).json()
    tk = g.get("ticket", g); print("stored desc", repr(tk.get("description")), tk.get("edit_rights"))
    # approver type change sending only type (like API clients)
    r = requests.post(f"{B}/tickets/{tid}/edit", headers=H11, json={"type_code": "ITH004", "reason": "qa reason"}, timeout=90)
    chk("approver type change when description has trailing whitespace", r.status_code == 200, f"{r.status_code} {r.text[:200]}")
    # unrelated 9012
    r = requests.post(f"{B}/tickets/{tid}/edit", headers=H12, json={"title": "QA588 EDGE x"}, timeout=60)
    chk("unrelated text edit 403", r.status_code == 403, r.status_code)
    # ITH017 target
    r = requests.post(f"{B}/tickets/{tid}/edit", headers=H11, json={"type_code": "ITH017", "reason": "qa reason"}, timeout=60)
    chk("ITH017 target 400", r.status_code == 400, f"{r.status_code} {r.text[:150]}")
    # raiser to ITH019
    r = requests.post(f"{B}/tickets/{tid}/edit", headers=H13, json={"type_code": "ITH019"}, timeout=60)
    chk("raiser -> ITH019 blocked", r.status_code in (400, 403), f"{r.status_code} {r.text[:150]}")
    # invalid type
    r = requests.post(f"{B}/tickets/{tid}/edit", headers=H11, json={"type_code": "NOPE99", "reason": "qa reason"}, timeout=60)
    chk("invalid type 400", r.status_code == 400, f"{r.status_code} {r.text[:150]}")
    # unauth
    r = requests.post(f"{B}/tickets/{tid}/edit", json={"title": "QA588 EDGE x"}, timeout=60)
    chk("no auth 401", r.status_code == 401, r.status_code)
    # closed
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "closed"}})
    r = requests.post(f"{B}/tickets/{tid}/edit", headers=H13, json={"title": "QA588 EDGE closed"}, timeout=60)
    chk("closed 400", r.status_code == 400, f"{r.status_code} {r.text[:120]}")
    g = requests.get(f"{B}/tickets/{tid}", headers=H13, timeout=60).json(); tk = g.get("ticket", g)
    chk("closed rights none", tk.get("edit_rights") == {"text": False, "type": None}, tk.get("edit_rights"))
    # software create with blank title
    r = requests.post(f"{B}/tickets?created_by=9013", headers=H13, json={"title": "", "description": "", "category": "it_hardware", "type_code": "ITH020", "store_id": "HAMDAN"}, timeout=90)
    t = r.json(); sid = t.get("ticket_id") or (t.get("ticket") or {}).get("ticket_id"); ids.append(sid)
    s = db.tickets.find_one({"ticket_id": sid}, {"_id": 0, "title": 1, "description": 1, "device_kinds": 1, "hardware_decision": 1})
    print("software", r.status_code, r.text[:200], s and {k: s.get(k) for k in ("title", "description", "device_kinds")})
    chk("software blank title default", bool(s) and "New software for" in s["title"] and s["device_kinds"] == ["software"] and (s.get("hardware_decision") or {}).get("decision") == "buy")
    ith = db.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0, "types": 1})
    names = {x["code"]: x["name"] for x in (ith or {}).get("types", [])}
    chk("ITH018 name no SOFTWARE", "SOFTWARE" not in names.get("ITH018", "SOFTWARE"), names.get("ITH018"))
    chk("ITH020 present", names.get("ITH020") == "Request new software / subscription", names.get("ITH020"))
finally:
    ids = [i for i in ids if i]
    if ids:
        r = requests.post(f"{B}/tickets/bulk-delete", headers=H01, json={"ticket_ids": ids, "confirm": f"DELETE {len(ids)}", "reason": "QA pt588 edge cleanup"}, timeout=120)
        print("cleanup", r.status_code, r.text[:120])
print("FAILS:", [n for n, c in R if not c])
