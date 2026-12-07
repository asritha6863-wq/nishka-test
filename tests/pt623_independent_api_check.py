"""pt.623 independent READ-ONLY API checks for the One-Tap / Director Copy feature.

Allowed per HARD CONSTRAINTS in briefing:
  - GET  /api/sales-dashboard/targets/missing-alert/list
  - POST /api/sales-dashboard/targets/missing-alert/hr-run?dry_run=true
  - POST /api/sales-dashboard/targets/missing-alert/hr-run?employee_id=9001&dry_run=false (QA bells only)
  - GET  /api/salesperson-aliases/mismatches
"""
import os, sys, json, requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PW = os.environ["QA_ADMIN_PASSWORD"]

results = []
def rec(name, ok, detail=""):
    tag = "PASS" if ok else "FAIL"
    results.append((tag, name, detail))
    print(f"{tag} {name}" + (f" — {detail}" if detail else ""))

def login(eid):
    r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PW}, timeout=30)
    r.raise_for_status()
    j = r.json()
    tok = j.get("token") or j.get("access_token")
    return tok

tok = {eid: login(eid) for eid in ["9001", "9011", "9012", "9013"]}
def H(eid): return {"Authorization": f"Bearer {tok[eid]}"}

# 1. GET list as 9001: scope all
r = requests.get(f"{BASE}/api/sales-dashboard/targets/missing-alert/list?employee_id=9001", headers=H("9001"), timeout=30)
j = r.json()
rec("9001 list → 200", r.status_code == 200, f"got {r.status_code}")
rec("9001 scope == 'all'", j.get("scope") == "all", f"scope={j.get('scope')}")
rec("9001 has stores w/ missing & reasoned arrays",
    all(isinstance(s.get("missing"), list) and isinstance(s.get("reasoned"), list) for s in j.get("stores", [])),
    f"{len(j.get('stores', []))} stores")
rec("9001 staff_missing & staff_reasoned present",
    "staff_missing" in j and "staff_reasoned" in j)
reasons = j.get("reasons", [])
rec("9001 reasons count == 8", len(reasons) == 8, f"got {len(reasons)}")
keys = [r["key"] for r in reasons]
expected_keys = {"needs_target", "on_annual_leave", "sick_leave", "new_joiner", "transferred", "not_sales", "resigned", "other"}
rec("9001 reasons keys = expected 8",
    set(keys) == expected_keys, f"got {sorted(keys)}")
STAFF_MISSING_9001 = j.get("staff_missing")
MISSING_9001 = {s["branch"]: [p["employee_id"] for p in s["missing"]] for s in j.get("stores", [])}

# 2. GET list as 9012 (HAMDAN Store Director)
r = requests.get(f"{BASE}/api/sales-dashboard/targets/missing-alert/list?employee_id=9012", headers=H("9012"), timeout=30)
j = r.json()
rec("9012 list → 200", r.status_code == 200)
rec("9012 scope == 'stores'", j.get("scope") == "stores", f"scope={j.get('scope')}")
branches = [s["branch"] for s in j.get("stores", [])]
rec("9012 only HAMDAN", branches == ["HAMDAN"] or (len(branches) == 1 and branches[0] == "HAMDAN"), f"branches={branches}")

# 3. GET list as 9011 → scope 'none'
r = requests.get(f"{BASE}/api/sales-dashboard/targets/missing-alert/list?employee_id=9011", headers=H("9011"), timeout=30)
j = r.json()
rec("9011 scope == 'none' & empty list",
    j.get("scope") == "none" and j.get("stores", []) == [],
    f"scope={j.get('scope')} stores={len(j.get('stores',[]))}")

# 4. GET list as 9013 → scope 'none'
r = requests.get(f"{BASE}/api/sales-dashboard/targets/missing-alert/list?employee_id=9013", headers=H("9013"), timeout=30)
j = r.json()
rec("9013 scope == 'none' & empty list",
    j.get("scope") == "none" and j.get("stores", []) == [])

# 5. 9013's token asking for employee_id=9001 → 403
r = requests.get(f"{BASE}/api/sales-dashboard/targets/missing-alert/list?employee_id=9001", headers=H("9013"), timeout=30)
rec("9013 token asking for 9001 → 403", r.status_code == 403, f"got {r.status_code}")

# 6. POST hr-run dry_run=true as 9001
r = requests.post(f"{BASE}/api/sales-dashboard/targets/missing-alert/hr-run?employee_id=9001&dry_run=true", headers=H("9001"), timeout=60)
j = r.json()
rec("hr-run dry → 200", r.status_code == 200, f"got {r.status_code}")
rec("hr-run dry has 'to' / 'directors' / 'reasoned' / 'no_director'",
    all(k in j for k in ("to", "directors", "reasoned", "no_director")),
    f"keys={list(j.keys())}")
directors = j.get("directors", [])
rec("hr-run has at least 2 real directors in dry run",
    len(directors) >= 2, f"{len(directors)} directors")

# Each director text: starts with 'Hi <first name>.', contains ONLY their own stores
other_store_leak = []
hi_bad = []
count_mismatch = []
for d in directors:
    text = d.get("text", "")
    first_expected = "Hi " + (d.get("name", "").split()[0].title() if d.get("name") else "there")
    if not text.startswith(first_expected + "."):
        hi_bad.append((d.get("employee_id"), first_expected, text[:60]))
    my_stores = set((d.get("stores") or {}).keys())
    # Every "• <STORE> n (" line must belong to my_stores. Search all branches in MISSING_9001.
    for br in MISSING_9001:
        token_bullet = f"• {br} "
        if br not in my_stores and token_bullet in text:
            other_store_leak.append((d.get("employee_id"), br))
    # counts: each store in my_stores — number from `stores` dict = len of missing list of that store (per the big missing map)
    for br, cnt in (d.get("stores") or {}).items():
        if len(MISSING_9001.get(br, [])) != cnt:
            count_mismatch.append((d.get("employee_id"), br, cnt, len(MISSING_9001.get(br, []))))

rec("every director's text starts with 'Hi <first>.'", not hi_bad, f"{hi_bad[:3]}")
rec("no director text leaks another store's '• <STORE> n (' line", not other_store_leak, f"{other_store_leak[:5]}")
rec("director counts == missing lists of their stores", not count_mismatch, f"{count_mismatch[:5]}")

# HR text lists every store
hr_text = j.get("text", "")
all_branches = list(MISSING_9001.keys())
missing_in_hr = [b for b in all_branches if f"• {b} " not in hr_text]
rec("HR text lists every store", not missing_in_hr, f"missing in HR text: {missing_in_hr}")

# 7. GET mismatches count (for badge)
r = requests.get(f"{BASE}/api/salesperson-aliases/mismatches", headers=H("9001"), timeout=30)
j = r.json()
rec("mismatches endpoint → 200", r.status_code == 200, f"got {r.status_code}")
rec("mismatches has 'count'", "count" in j, f"keys={list(j.keys())[:6]}")
print(f"\nMISMATCH COUNT = {j.get('count')}")

# Summary
fails = [x for x in results if x[0] == "FAIL"]
print(f"\n{'ALL PASSED' if not fails else 'FAILED'} ({len(fails)} failed / {len(results)} total)")
sys.exit(1 if fails else 0)
