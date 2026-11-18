import requests, sys, json
sys.path.insert(0, "/app/backend/tests")
from _qa import BASE_URL, QA_PWD
TID = "TKT-QA536-UI-01"
for eid in ("9011", "9013"):
    tok = requests.post(f"{BASE_URL}/api/login", json={"employee_id": eid, "password": QA_PWD}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    r = requests.get(f"{BASE_URL}/api/tickets/{TID}", headers=h)
    d = r.json()
    t = d.get("ticket", d)
    print(eid, r.status_code, "looped_in:", json.dumps(t.get("looped_in"))[:300])
    cm = d.get("comments")
    if cm is None:
        rc = requests.get(f"{BASE_URL}/api/tickets/{TID}/comments", headers=h); cm = rc.json() if rc.ok else rc.text
    print(eid, "comments:", [(c.get("comment"), c.get("is_internal")) for c in (cm if isinstance(cm, list) else cm.get("comments", []))])
