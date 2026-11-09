"""pt.479 read-only state probe for QA-ROUTE-UI data (as QA admin 9001)."""
import json, requests
from dotenv import dotenv_values
B = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
PW = "Qa!79dDfLqiSLYGav"
t = requests.post(f"{B}/api/login", json={"employee_id": "9001", "password": PW}, timeout=60).json()["access_token"]
H = {"Authorization": f"Bearer {t}"}
for eid in ["9011", "9001"]:
    q = requests.get(f"{B}/api/responses/route-queue/{eid}", headers=H, timeout=120).json()
    print("QUEUE", eid, json.dumps([(x["response_id"], x["form"]["title"] if x.get("form") else None, x["step"]) for x in q]))
a = requests.get(f"{B}/api/forms/assigned/9013", headers=H, timeout=120).json()
print("ASSIGNED9013", json.dumps([{k: x.get(k) for k in ("assignment_id", "title", "status", "returned_comment", "form_id")} for x in a if "QA-ROUTE-UI" in json.dumps(x)], default=str))
r = requests.get(f"{B}/api/form-routes", headers=H, timeout=120).json()
print("ROUTES", json.dumps([(x["route_id"], x["name"], x["summary"]) for x in r.get("routes", [])]))
f = requests.get(f"{B}/api/forms/916cdddf-53ab-47a1-a097-af960418357a", headers=H, timeout=120)
print("FORM", f.status_code, json.dumps((f.json() or {}).get("review_route"), default=str)[:400])
p = requests.get(f"{B}/api/forms/active-progress", headers=H, timeout=120).json()
print("PROGRESS", json.dumps(p, default=str)[:400])
