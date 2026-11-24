# seed / remove QA588 UI ticket (9013 raiser → 9011 approver). usage: seed588ui.py [--remove TID]
import os, sys, json, requests
from pymongo import MongoClient
from dotenv import dotenv_values
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"; PW = os.environ["QA_ADMIN_PASSWORD"]
env = dotenv_values("/app/backend/.env"); db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
def tok(e):
    r = requests.post(f"{B}/login", json={"employee_id": e, "password": PW}, timeout=60); r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
if len(sys.argv) > 2 and sys.argv[1] == "--remove":
    ids = sys.argv[2:]
    r = requests.post(f"{B}/tickets/bulk-delete", headers=tok("9001"), json={"ticket_ids": ids, "confirm": f"DELETE {len(ids)}", "reason": "QA pt588 UI cleanup"}, timeout=120)
    print(r.status_code, r.text[:200]); sys.exit()
r = requests.post(f"{B}/tickets?created_by=9013", headers=tok("9013"), json={"title": "QA588 UI", "description": "qa", "category": "it_hardware", "type_code": "ITH003", "store_id": "HAMDAN"}, timeout=90)
t = r.json(); tid = t.get("ticket_id") or (t.get("ticket") or {}).get("ticket_id")
db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "pending_approval", "pending_approval_by": "9011", "pending_approval_by_name": "QA Manager", "assigned_to": None}})
print(tid)
