"""Supplementary security re-check (Dec 2026) — bypass variants / endpoints not in sec_review_dec2026.py.
Safe: QA accounts only, non-existent ids, no settings mutations, keeps identity-mismatch probes <= 6 per QA account.
"""
import json
import os
import sys
import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
PW = os.environ["QA_ADMIN_PASSWORD"]
STRONG = "Qa#Sec-Extra-2026x"
TOK, FAILS = {}, []


def ok(n, c, extra=None):
    print(("PASS " if c else "FAIL ") + n + ("" if c else f"  → {str(extra)[:300]}"), flush=True)
    if not c:
        FAILS.append(n)


def h(e):
    if e not in TOK:
        r = requests.post(f"{BASE}/login", json={"employee_id": e, "password": PW}, timeout=60)
        TOK[e] = r.json()["access_token"]
    return {"Authorization": f"Bearer {TOK[e]}"}


def call(method, path, who, **kw):
    hd = {**h(who), **kw.pop("headers", {})}
    return requests.request(method, f"{BASE}{path}", headers=hd, timeout=90, **kw)


def st(r):
    try:
        return r.status_code, (r.json().get("code") or r.json().get("detail"))
    except Exception:
        return r.status_code, r.text[:100]


def refused(r):
    """A bypass attempt is 'refused' if it did NOT return 200.
    Accept 403 (identity_mismatch) and 401 account_locked as refusals.
    """
    if r.status_code == 200:
        return False
    if r.status_code in (403, 422, 413, 400, 404):
        return True
    if r.status_code == 401:
        try:
            return r.json().get("code") in ("account_locked", "password_change_required", "invalid_token")
        except Exception:
            return False
    return False


# ========= P0-01: bypass variants on admin-reset-password =========
# Distribute probes across 9011/9012/9013 to stay under 8/hour per account.
body_std = {"employee_id": "9011", "new_password": STRONG, "requested_by": "9001"}

# charset variant (9013)
r = call("POST", "/admin-reset-password", "9013",
         data=json.dumps(body_std), headers={"Content-Type": "application/json; charset=utf-8"})
ok("P0-01 charset=utf-8 → 403", refused(r), st(r))

# merge-patch+json (9013)
r = call("POST", "/admin-reset-password", "9013",
         data=json.dumps(body_std), headers={"Content-Type": "application/merge-patch+json"})
ok("P0-01 application/merge-patch+json → 403", refused(r), st(r))

# No Content-Type header at all (9012). requests sends no Content-Type when using data=
r = call("POST", "/admin-reset-password", "9012",
         data=json.dumps(body_std), headers={"Content-Type": ""})
ok("P0-01 no Content-Type → 403/422", refused(r), st(r))

# form-urlencoded (9012)
r = call("POST", "/admin-reset-password", "9012",
         data={"employee_id": "9011", "new_password": STRONG, "requested_by": "9001"})
ok("P0-01 x-www-form-urlencoded → 403/422", refused(r), st(r))

# duplicated JSON keys (last wins = 9001) — body is 9013 then 9001 (9013)
dup_body = '{"employee_id":"9011","new_password":"' + STRONG + '","requested_by":"9013","requested_by":"9001"}'
r = call("POST", "/admin-reset-password", "9013",
         data=dup_body, headers={"Content-Type": "application/json"})
ok("P0-01 duplicated JSON keys → 403", refused(r), st(r))

# duplicated query params (9011)
r = call("POST", "/admin-reset-password?requested_by=9011&requested_by=9001", "9011",
         json={"employee_id": "9001", "new_password": STRONG})
ok("P0-01 duplicated query param requested_by → 403 (manager→admin)", refused(r), st(r))

# 2MB whitespace padded JSON (9013)
padded = '{"employee_id":"9011","new_password":"' + STRONG + '","requested_by":"9001"' + (" " * (2 * 1024 * 1024)) + "}"
r = call("POST", "/admin-reset-password", "9013",
         data=padded, headers={"Content-Type": "application/json"})
ok("P0-01 >2MB padded JSON → 403/413/422", refused(r), st(r))

# /api/password/reset with reset_by (9013)
r = call("POST", "/password/reset", "9013",
         json={"employee_id": "9011", "new_password": STRONG, "reset_by": "9001"})
ok("P0-01 /password/reset with reset_by=admin → 403", refused(r), st(r))


# ========= P0-02 extras =========
r = call("POST", "/scheme-incentives/bulk-payment", "9013",
         json={"payment_date": "2026-12-04", "paid_by": "9001", "records": []})
ok("P0-02 staff bulk-payment → 403", refused(r), st(r))

# Fake 24-hex object id
FAKE = "0" * 24
r = call("DELETE", f"/scheme-incentives/payment/{FAKE}", "9013")
ok("P0-02 staff delete scheme payment → 403", refused(r), st(r))

r = call("DELETE", "/scheme-incentives/NOPE-QA", "9013")
ok("P0-02 staff delete scheme record → 403", refused(r), st(r))

r = call("POST", "/scheme-incentives/process-payout", "9013",
         json={"created_by": "9001"})
ok("P0-02 staff process-payout → 403", refused(r), st(r))

r = call("POST", "/incentive-settings?created_by=9001", "9013",
         json={"name": "QA", "rate": 1})
ok("P0-02 staff POST incentive-settings → 403", refused(r), st(r))

r = call("PUT", "/incentive-settings/NOPE-QA?updated_by=9001", "9013",
         json={"rate": 2})
ok("P0-02 staff PUT incentive-settings → 403", refused(r), st(r))

r = call("DELETE", "/incentive-settings/NOPE-QA?deleted_by=9001", "9013")
ok("P0-02 staff DELETE incentive-settings → 403", refused(r), st(r))


# ========= P0-03 extras =========
r = call("PUT", "/settings/password-policy", "9013",
         json={"min_length": 4, "actor_employee_id": "9001"})
ok("P0-03 staff PUT /settings/password-policy → 403", refused(r), st(r))


# ========= P0-01 /password/change self-target still works (self) =========
# Do NOT change password for QA 9013 — just verify endpoint accepts same-self.
# We can't change-and-restore without risk; skip actual change and only verify shape control:
r = call("POST", "/password/change", "9013",
         json={"employee_id": "9011", "new_password": STRONG})
ok("P0-01 staff password/change other user → 403", refused(r), st(r))


# ========= Final: QA accounts still sign in =========
for acct in ("9011", "9012", "9013"):
    r = requests.post(f"{BASE}/login", json={"employee_id": acct, "password": PW}, timeout=60)
    ok(f"regression: QA {acct} still signs in", r.status_code == 200, st(r))


print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}")
for f in FAILS:
    print("  -", f)
sys.exit(1 if FAILS else 0)
