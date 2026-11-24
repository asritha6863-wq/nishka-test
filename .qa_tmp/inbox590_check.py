import os, requests
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
t = requests.post(f"{B}/api/login", json={"employee_id": "9001", "password": os.environ["QA_ADMIN_PASSWORD"]}, timeout=120).json()["access_token"]
h = {"Authorization": f"Bearer {t}"}
r = requests.get(f"{B}/api/procurement/approvals/inbox", headers=h, timeout=180).json()
print(list(r.keys()) if isinstance(r, dict) else type(r))
for k, v in (r.items() if isinstance(r, dict) else []):
    if isinstance(v, list):
        for x in v:
            if isinstance(x, dict) and "QA590" in str(x.get("number", "")):
                print(k, x.get("number"), x.get("next_action"), x.get("supply_kind"), x.get("status_label"))
po = requests.get(f"{B}/api/procurement/purchase-orders/qa590ui-po", headers=h, timeout=120).json()
print("po", po.get("status"), po.get("supply_kind"), po.get("payment_lock"), po.get("can_receive"))
pr = requests.get(f"{B}/api/procurement/requisitions/qa590ui-pr", headers=h, timeout=120).json()
print("pr", pr.get("status"), pr.get("supply_kind"), pr.get("can_set_supply_kind"), pr.get("status_label"), pr.get("pay_hint") or pr.get("payment_hint"))
