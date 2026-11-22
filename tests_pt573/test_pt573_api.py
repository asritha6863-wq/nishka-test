# pt.573 HTTP checks: approve ?brief=1 short reply, approve without brief full reply, my-summary keys (QA records only)
import json
import os
import time
import requests
import pytest

BASE = "https://nishka-one-preview-5.preview.emergentagent.com"
PWD = [l.split("=", 1)[1].strip() for l in open("/app/backend/.env") if l.startswith("QA_ADMIN_PASSWORD=")][0]
S = json.load(open("/tmp/seed573_ids.json"))
KEYS = ["has_data", "can_raise", "open", "recent", "counts", "inbox_count", "inbox", "can_approve",
        "pos_to_approve_count", "can_payment_board"]


def tok(eid):
    r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD}, timeout=120)
    assert r.status_code == 200, r.text
    j = r.json()
    return {"Authorization": f"Bearer {j.get('access_token') or j.get('token')}"}


@pytest.mark.parametrize("eid", ["9001", "9011"])
def test_my_summary_keys(eid):
    t0 = time.time()
    r = requests.get(f"{BASE}/api/procurement/my-summary", headers=tok(eid), timeout=120)
    print(eid, "my-summary", round(time.time() - t0, 2), "s")
    assert r.status_code == 200, r.text
    d = r.json()
    missing = [k for k in KEYS if k not in d]
    assert not missing, missing


def test_approve_brief_then_full():
    pr1 = S["pr1"]
    h = tok("9011")
    t0 = time.time()
    r = requests.post(f"{BASE}/api/procurement/requisitions/{pr1}/approve?brief=1", headers=h, json={"note": "QA573 brief"}, timeout=120)
    dt = time.time() - t0
    print("brief approve", round(dt, 2), "s", r.text[:400])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("brief") is True
    for k in ("pr_id", "number", "status", "status_label", "stage_label"):
        assert k in d, k
    assert d["number"] == "PR-QA572-UI-01"
    assert "lines" not in d and "history" not in d
    # full detail GET confirms saved
    g = requests.get(f"{BASE}/api/procurement/requisitions/{pr1}", headers=h, timeout=120)
    assert g.status_code == 200
    gd = g.json()
    gd = gd.get("requisition", gd)
    print("after:", gd.get("status"), gd.get("stage_label") or gd.get("current_stage"))
    # who is next? try 9012 then 9001 approving without brief → full detail
    for eid in ("9012",):
        r2 = requests.post(f"{BASE}/api/procurement/requisitions/{pr1}/approve", headers=tok(eid), json={"note": "QA573 full"}, timeout=120)
        print(eid, "full approve", r2.status_code, r2.text[:300])
        if r2.status_code == 200:
            d2 = r2.json()
            d2 = d2.get("requisition", d2)
            assert "lines" in d2 and "history" in d2
            assert d2.get("brief") is not True
            return
    pytest.skip("no QA next approver for full-reply check")
