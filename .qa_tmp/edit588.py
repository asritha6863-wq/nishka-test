"""pt.588 — Edit ticket over HTTP with QA accounts (9013 raiser, 9011 approver, 9001 superadmin). Self-cleaning (bulk-delete as 9001)."""
import os, sys, requests
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PW = os.environ["QA_ADMIN_PASSWORD"]
tok = {}
def H(e):
    if e not in tok:
        r = requests.post(f"{BASE}/api/login", json={"employee_id": e, "password": PW}, timeout=60); r.raise_for_status()
        tok[e] = r.json()["access_token"]
    return {"Authorization": f"Bearer {tok[e]}"}
made, fails = [], []
def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label, extra if not cond else "")
    if not cond: fails.append(label)
def get(e, tid): return requests.get(f"{BASE}/api/tickets/{tid}", headers=H(e), timeout=60).json()["ticket"]
from pymongo import MongoClient
from dotenv import dotenv_values
_env = dotenv_values("/app/backend/.env"); MDB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
def edit(e, tid, body): return requests.post(f"{BASE}/api/tickets/{tid}/edit", json=body, headers=H(e), timeout=90)
try:
    r = requests.post(f"{BASE}/api/tickets?created_by=9013", headers=H("9013"), timeout=90, json={
        "title": "Phone Charger QA588", "description": "Please arrange a Type-C charger for work phone.", "category": "it_hardware", "type_code": "ITH003", "store_id": "HAMDAN"})
    check("create printing-error ticket", r.status_code == 200, r.text[:200]); t = r.json()["ticket"]; tid = t["ticket_id"]; made.append(tid)
    print("  status", t["status"], "approver", t.get("pending_approval_by"), t.get("pending_approval_by_name"))
    MDB.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "pending_approval", "pending_approval_by": "9011", "pending_approval_by_name": "QA-MANAGER (TEST)", "assigned_to": None, "assigned_to_name": None}})
    d = get("9013", tid); check("raiser rights = text + any", d.get("edit_rights") == {"text": True, "type": "any"}, d.get("edit_rights"))
    d11 = get("9011", tid); print("  9011 rights", d11.get("edit_rights"))
    r = edit("9013", tid, {"category": "it_hardware", "type_code": "ITH018", "device_kinds": ["other"], "title": "Phone Charger QA588"})
    check("raiser changes type → device request (other)", r.status_code == 200, r.text[:300])
    if r.ok:
        j = r.json(); nt = j["ticket"]
        check("type + kinds saved", nt["type_code"] == "ITH018" and nt.get("device_kinds") == ["other"], (nt["type_code"], nt.get("device_kinds")))
        check("what = New item — Phone Charger", j["what"].startswith("New item — Phone Charger"), j["what"])
        print("  after re-plan:", nt["status"], nt.get("pending_approval_by"), nt.get("assigned_to"))
        MDB.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "pending_approval", "pending_approval_by": "9011", "pending_approval_by_name": "QA-MANAGER (TEST)", "assigned_to": None, "assigned_to_name": None}})
        check("edits history", len(nt.get("edits") or []) == 1 and nt["edits"][0]["replanned"], nt.get("edits"))
        print("  message:", j["message"])
    r = edit("9013", tid, {})
    check("nothing changed → 400", r.status_code == 400, r.text[:120])
    # someone unrelated
    r = edit("9012", tid, {"type_code": "ITH999", "reason": "qa"}) if True else None
    print("  9012 type change →", r.status_code, r.text[:120])
    # approver: same department only, with reason
    if get("9011", tid).get("edit_rights", {}).get("type"):
        r = edit("9011", tid, {"type_code": "ITH999"}); check("approver without reason → 400", r.status_code == 400, r.text[:150])
        r = edit("9011", tid, {"category": "finance", "type_code": "FIN001", "reason": "qa move"}); check("approver cross-department → 403", r.status_code == 403, r.text[:150])
        r = edit("9011", tid, {"type_code": "ITH018", "device_kinds": ["mobile"], "reason": "It is a mobile accessory"}); check("approver changes item in same type", r.status_code == 200, r.text[:200])
        r = edit("9011", tid, {"title": "Changed by approver"}); check("approver cannot edit title → 403", r.status_code == 403, r.text[:150])
    else:
        print("  (9011 is not the approver of this ticket — approver checks skipped)")
    # approve then raiser edits
    appr = str(get("9001", tid).get("pending_approval_by") or "")
    if appr in ("9011", "9001", "9012"):
        r = requests.post(f"{BASE}/api/tickets/{tid}/approve?approved_by={appr}", headers=H(appr), timeout=90); check("approve", r.status_code == 200, r.text[:200])
        d = get("9013", tid); check("after approval raiser rights = text only", d.get("edit_rights") == {"text": True, "type": None}, d.get("edit_rights"))
        r = edit("9013", tid, {"type_code": "ITH999"}); check("raiser type change after approval → 403", r.status_code == 403, r.text[:150])
        r = edit("9013", tid, {"description": "Type-C charger, 25W please"}); check("raiser text edit after approval", r.status_code == 200, r.text[:200])
    else:
        print("  approver is", appr, "— approval steps skipped")
    # software type
    r = requests.post(f"{BASE}/api/tickets?created_by=9013", headers=H("9013"), timeout=90, json={
        "title": "Kiro Pro subscription", "description": "", "category": "it_hardware", "type_code": "ITH020", "store_id": "HAMDAN", "for_employee": {"employee_id": "9013"}})
    check("create software request", r.status_code == 200, r.text[:300])
    if r.ok:
        s = r.json()["ticket"]; made.append(s["ticket_id"])
        check("software kinds", s.get("device_kinds") == ["software"] and s.get("hardware_decision", {}).get("decision") == "buy", (s.get("device_kinds"), s.get("hardware_decision")))
        print("  software description:", s.get("description"))
finally:
    if made:
        r = requests.post(f"{BASE}/api/tickets/bulk-delete", headers=H("9001"), timeout=120, json={"ticket_ids": made, "confirm": f"DELETE {len(made)}", "reason": "QA pt.588"})
        print("cleanup:", r.status_code, r.json().get("message"), r.json().get("skipped"))
print("FAILS:", fails)
