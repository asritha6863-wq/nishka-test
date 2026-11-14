"""pt.517 UI seed — QA PO PO-2099-9516 (issued, raised by QA-MANAGER 9011, from _pt516_po_seed.py) with three payment requests:
A  50% advance  · status requested · approver_ids ['9012']  (QA-DIRECTOR approves in the app / portal Approvals)
B  AED 30       · status approved  · waiting for payment       (QA admin 9001 marks it paid on the portal — payer_ids is NOT touched: real requests exist)
C  AED 20       · status requested · approver_ids ['9012']  (portal Approvals card for 9012)
QA signatures for 9011 / 9012 / 9001 are drawn so "Send to supplier" is unlocked (cleared again on --remove).
Run: python3 tests/_pt517_ui_seed.py   ·   python3 tests/_pt517_ui_seed.py --remove   (ALWAYS — removes QA rows, signatures, rewinds the PAYRQ counter only if no real request came after)"""
import ast
import json
import os
import subprocess
import sys

import pymongo
from dotenv import dotenv_values

sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, login  # noqa: E402

SEED = "/app/backend/tests/_pt516_po_seed.py"
STATE = "/tmp/pt517_ui_state.json"
E = dotenv_values("/app/backend/.env")
DB = pymongo.MongoClient(E["MONGO_URL"])[E["DB_NAME"]]
API = f"{BASE_URL}/api/procurement"


def seed():
    out = subprocess.run([sys.executable, SEED], capture_output=True, text=True, timeout=120).stdout.strip().splitlines()
    ids = ast.literal_eval(out[-1])
    s = DB.proc_settings.find_one({"key": {"$exists": True}}, {"_id": 0, "key": 1, "payer_ids": 1}) or {}
    st = {**ids, "settings_key": s.get("key"), "had_payer_ids": "payer_ids" in s, "payer_ids": s.get("payer_ids"),
          "ctr": (DB.proc_counters.find_one({"key": "PAYRQ-2026"}) or {}).get("seq", 0)}
    json.dump(st, open(STATE, "w"))
    m, a = login("9011"), login("9001")
    strokes = {"strokes": [[[10, 10], [40, 30], [80, 20], [120, 40], [160, 25], [200, 45]]], "width": 300, "height": 120}
    for e in ("9011", "9012", "9001"):
        a.post(f"{BASE_URL}/api/users/{e}/signature/draw", json=strokes, timeout=60)
    po = ids["inbox_po_id"]
    ra = m.post(f"{API}/purchase-orders/{po}/payment-requests", json={"kind": "advance", "pct": 50, "note": "QA517 50% advance as per proforma"}, timeout=90).json()["request"]
    rb = m.post(f"{API}/purchase-orders/{po}/payment-requests", json={"kind": "advance", "amount": 30, "note": "QA517 B"}, timeout=90).json()["request"]
    rc = m.post(f"{API}/purchase-orders/{po}/payment-requests", json={"kind": "advance", "amount": 20, "note": "QA517 C"}, timeout=90).json()["request"]
    DB.proc_payment_requests.update_many({"req_id": {"$in": [ra["req_id"], rc["req_id"]]}}, {"$set": {"approver_ids": ["9012"]}})
    print(a.post(f"{API}/payment-requests/{rb['req_id']}/approve", json={}, timeout=90).json().get("message"))
    print({"po_id": po, "po_number": "PO-2099-9516", "A": ra["number"], "B": rb["number"], "C": rc["number"]})


def remove():
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    pos = [p["po_id"] for p in DB.proc_purchase_orders.find({"number": {"$regex": "^PO-(QA516-|2099-9516$)"}}, {"po_id": 1})]
    reqs = [r["req_id"] for r in DB.proc_payment_requests.find({"po_id": {"$in": pos}}, {"req_id": 1})]
    n = {"links": DB.approval_links.delete_many({"kind": "payreq", "ref": {"$in": reqs}}).deleted_count,
         "asks": DB.approval_requests.delete_many({"kind": "payreq", "ref": {"$in": reqs}}).deleted_count,
         "reqs": DB.proc_payment_requests.delete_many({"po_id": {"$in": pos}}).deleted_count,
         "invoices": DB.proc_invoices.delete_many({"po_id": {"$in": pos}}).deleted_count,
         "files": DB.proc_files.delete_many({"uploaded_by.employee_id": {"$in": ["9001", "9011", "9012"]}, "name": {"$regex": "(?i)qa517"}}).deleted_count,
         "notifications": DB.notifications.delete_many({"recipient_employee_id": {"$in": ["9001", "9011", "9012", "9013"]}, "$or": [{"title": {"$regex": "PAYRQ-2026|PO-2099-9516"}}, {"message": {"$regex": "PAYRQ-2026|PO-2099-9516|QA516"}}]}).deleted_count}
    DB.users.update_many({"employee_id": {"$in": ["9011", "9012", "9001"]}}, {"$set": {"signature": None}})
    if st:
        if not DB.proc_payment_requests.find_one({"number": {"$gt": f"PAYRQ-2026-{int(st['ctr']):04d}"}}):  # never rewind past a real request
            DB.proc_counters.update_one({"key": "PAYRQ-2026"}, {"$set": {"seq": st["ctr"]}})
        os.remove(STATE)
    subprocess.run([sys.executable, SEED, "--remove"], capture_output=True, text=True, timeout=120)
    print("removed", n)


if __name__ == "__main__":
    remove() if "--remove" in sys.argv else seed()
