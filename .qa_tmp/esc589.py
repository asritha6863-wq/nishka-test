import os, json, requests, sys
sys.path.insert(0, "/app/backend")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PW = os.environ["QA_ADMIN_PASSWORD"]
h = {"Authorization": "Bearer " + requests.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": PW}, timeout=60).json()["access_token"]}
d = requests.get(f"{BASE}/api/tickets/escalation/store-flow/settings", headers=h, timeout=60).json()
orig = d["settings"]; print("before:", json.dumps(orig["escalation"]))
body = json.loads(json.dumps(orig))
body["escalation"][0]["by_category"] = {"it_hardware": ["007"], "finance": []}
try:
    r = requests.put(f"{BASE}/api/tickets/escalation/store-flow/settings", json=body, headers=h, timeout=60)
    print("save:", r.status_code, json.dumps(r.json().get("settings", r.json()).get("escalation") if r.ok else r.json())[:400])
    bad = json.loads(json.dumps(body)); bad["escalation"][0]["by_category"] = {"it_hardware": ["NOPE999"]}
    r2 = requests.put(f"{BASE}/api/tickets/escalation/store-flow/settings", json=bad, headers=h, timeout=60)
    print("bad person:", r2.status_code, r2.json().get("detail"))
    from routes.ticket_store_flow import step_ids
    rule = r.json()["settings"]["escalation"][0]
    print("it_hardware →", step_ids(rule, "it_hardware"), "| finance →", step_ids(rule, "finance"), "| marketing →", step_ids(rule, "marketing"))
finally:
    r = requests.put(f"{BASE}/api/tickets/escalation/store-flow/settings", json=orig, headers=h, timeout=60)
    print("restored:", r.status_code, json.dumps(r.json()["settings"]["escalation"]))
