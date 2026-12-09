"""pt.630 — independent read-only sanity checks over HTTP + a few in-process rule probes.
Focus: 403/401/400 gating of the Move Budget endpoint, the certificate access rules (HR / planner / admin / attendee /
a stranger), the signers 'shows' field, settings validation, and the in-process branches of _budget_free / _budget_people
that the main suite might not have hit (limit 0 behaviour, requester exclusion, deduplication).
Nothing is written. Run alone or after t630 has finished. ~30 s."""
import asyncio
import io
import os
import sys
from pathlib import Path

import requests

for line in Path("/app/backend/.env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

BASE = Path("/app/frontend/.env").read_text().split("REACT_APP_BACKEND_URL=", 1)[1].splitlines()[0].strip().rstrip("/")
API = BASE + "/api"
PW = os.environ["QA_ADMIN_PASSWORD"]
sys.path.insert(0, "/app/backend")

FAILS = []
PASS = 0


def ok(cond, msg):
    global PASS
    if cond:
        PASS += 1
        print("PASS", msg)
    else:
        FAILS.append(msg)
        print("FAIL", msg)


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": PW}, timeout=60)
    assert r.status_code == 200, (eid, r.status_code, r.text[:200])
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def get(path, h):
    return requests.get(API + path, headers=h, timeout=60)


def post(path, h, body):
    return requests.post(API + path, headers=h, json=body, timeout=60)


def main():
    h9001 = login("9001")
    h9011 = login("9011")
    h9012 = login("9012")
    h9013 = login("9013")

    # ── 1. Settings budget_free_upto exists and defaults to 50000; negative refused
    me = get("/procurement/me", h9001)
    ok(me.status_code == 200, f"GET /procurement/me 200 as admin (got {me.status_code})")
    if me.status_code == 200:
        v = me.json().get("settings", {}).get("budget_free_upto")
        ok(isinstance(v, (int, float)) and v >= 0,
           f"settings.budget_free_upto is a non-negative number (got {v!r})")

    bad = requests.put(API + "/procurement/settings", headers=h9001,
                       json={"budget_free_upto": -1}, timeout=60)
    ok(bad.status_code == 400, f"PUT settings budget_free_upto=-1 → 400 (got {bad.status_code})")
    if bad.status_code == 400:
        txt = bad.text.lower()
        ok("0 or more" in txt or "no amount" in txt or "limit" in txt,
           f"the error names the rule (body={bad.text[:140]})")

    # Non-admin cannot read procurement/me at admin privileges (or if allowed, may not change settings)
    bad2 = requests.put(API + "/procurement/settings", headers=h9013,
                        json={"budget_free_upto": 999999}, timeout=60)
    ok(bad2.status_code in (401, 403), f"PUT settings as 9013 refused (got {bad2.status_code})")

    # ── 2. Move Budget endpoint auth gating with made-up pr_id  (never writes: 401/403/404 before DB write)
    r = requests.post(API + "/procurement/requisitions/qa630x-nope/budget",
                      json={"category_id": "it"}, timeout=60)
    ok(r.status_code == 401, f"move-budget unauthenticated → 401 (got {r.status_code})")
    r = post("/procurement/requisitions/qa630x-does-not-exist/budget", h9013, {"category_id": "it"})
    ok(r.status_code in (403, 404), f"move-budget unknown pr_id as 9013 → 403/404 (got {r.status_code})")
    r = post("/procurement/requisitions/qa630x-does-not-exist/budget", h9001, {"category_id": "it"})
    ok(r.status_code == 404, f"move-budget unknown pr_id as admin → 404 (got {r.status_code})")

    # ── 3. Certificate signers 'shows' field vocabulary
    r = get("/tickets/training/certificate/signers", h9001)
    ok(r.status_code == 200, f"signers 200 as admin (got {r.status_code})")
    if r.status_code == 200:
        body = r.json()
        signers = body.get("signers", [])
        shows_values = {s.get("shows") for s in signers}
        ok(shows_values <= {"uploaded", "profile", None},
           f"signers.shows is one of 'uploaded'|'profile'|None (got {shows_values})")
        has_profile_only = [s for s in signers if s.get("shows") == "profile" and not s.get("has")]
        ok(any(s.get("employee_id") == "007" for s in has_profile_only) or len(has_profile_only) >= 1,
           f"at least one signer shows 'profile' with no uploaded signature (count={len(has_profile_only)})")
        for s in signers:
            if s.get("has"):
                ok(s.get("shows") == "uploaded",
                   f"signer {s['employee_id']} has=True → shows='uploaded' (got {s.get('shows')!r})")

    # ── 4. use-profile endpoint is gone (pt.630 made it automatic)
    r = requests.post(API + "/tickets/training/certificate/signers/007/use-profile",
                      headers=h9001, timeout=30)
    ok(r.status_code in (404, 405), f"old use-profile route is gone — 404/405 (got {r.status_code})")

    # ── 5. HR certificate access endpoint gating with a made-up ticket id
    url = "/tickets/TKT-NONE-QA630X/training/certificates/9013.pdf"
    r = requests.get(API + url, timeout=30)
    ok(r.status_code == 401, f"HR cert endpoint unauth → 401 (got {r.status_code})")
    r = get(url, h9013)
    ok(r.status_code == 403, f"HR cert endpoint as ordinary employee 9013 → 403 (got {r.status_code})")
    r = get(url, h9011)
    ok(r.status_code == 403, f"HR cert endpoint as ordinary manager 9011 → 403 (got {r.status_code})")
    r = get(url, h9001)
    ok(r.status_code == 404, f"HR cert endpoint unknown ticket as admin → 404 (got {r.status_code})")

    # ── 6. Self certificate endpoint still refuses admin who did not attend
    r = get("/tickets/TKT-NONE-QA630X/training/certificate.pdf", h9001)
    ok(r.status_code == 404, f"own cert endpoint unknown ticket as admin → 404 (got {r.status_code})")

    # ── 7. Budget move refused for ISSUE request-type (in-process check on can_move)
    async def issue_check():
        sys.path.insert(0, "/app/backend")
        from routes import procurement_budget as BG
        # Fake pr with request_type=issue — should be False regardless of caller
        caps = {"admin": True, "procurement": True}
        pr = {"request_type": "issue", "status": "approved", "stages": ["pending_category_head"],
              "requested_by": {"employee_id": "9013"}}
        return BG.can_move(pr, {"employee_id": "9001"}, caps, {})

    async def _run():
        return await issue_check()
    try:
        from dotenv import load_dotenv
        load_dotenv("/app/backend/.env")
        res = asyncio.run(_run())
        ok(res is False, f"can_move refuses request_type=issue even for admin (got {res!r})")
    except Exception as e:
        ok(False, f"in-process can_move probe failed: {e!r}")

    # ── 8. _budget_free in-process rule edges
    async def rule_edges():
        from routes import procurement as P
        over = {"over": True, "headline": "Over budget — IT & Electronics"}
        within = {"over": False, "headline": "Within budget — IT & Electronics"}
        s50 = {"budget_free_upto": 50000}
        s0 = {"budget_free_upto": 0}
        return (
            P._budget_free({"est_total": 50000, "budget": over}, s50),   # skip by amount
            P._budget_free({"est_total": 50000.01, "budget": within}, s50),  # skip by within
            P._budget_free({"est_total": 50000.01, "budget": over}, s50),  # needed
            P._budget_free({"est_total": 60000, "budget": None}, s50),    # needed, no snapshot
            P._budget_free({"est_total": 1, "budget": over}, s0),           # limit 0: still needed
            P._budget_free({"est_total": 1, "budget": within}, s0),         # limit 0: within still skips
        )

    try:
        r1, r2, r3, r4, r5, r6 = asyncio.run(rule_edges())
        ok(r1 and "50,000" in r1, f"50000 at limit skipped by amount (got {r1!r})")
        ok(r2 and "within budget" in r2.lower(), f"50000.01 within budget skips (got {r2!r})")
        ok(r3 == "", f"50000.01 over → needed '' (got {r3!r})")
        ok(r4 == "", f"no snapshot → needed '' (got {r4!r})")
        ok(r5 == "", f"limit 0 + over → needed (got {r5!r})")
        ok(r6 and "within" in r6.lower(), f"limit 0 + within → skipped (got {r6!r})")
    except Exception as e:
        ok(False, f"in-process _budget_free probe failed: {e!r}")

    # ── 9. _budget_people dedupe + requester-removed
    async def people_probe():
        from routes import procurement as P
        # Build a fake pr with category_id picked to be finance so finance head would dup
        s = {"finance_ids": ["107", "107", "9013"]}  # dup in finance list + has requester
        pr = {
            "pr_id": "sim-people",
            "category_id": "nope-nope",
            "branch": "HO",
            "department": "QA",
            "requested_by": {"employee_id": "9013"},
        }
        return await P._budget_people(pr, s)

    try:
        people = asyncio.run(people_probe())
        ok(isinstance(people, list), f"_budget_people returns a list (got {type(people).__name__})")
        ok("9013" not in people, f"requester 9013 removed from people (got {people})")
        ok(people.count("107") <= 1, f"finance id de-duplicated (got {people})")
    except Exception as e:
        ok(False, f"in-process _budget_people probe failed: {e!r}")

    print(f"\n{PASS} PASS, {len(FAILS)} FAIL")
    for f in FAILS:
        print("  -", f)
    sys.exit(0 if not FAILS else 1)


if __name__ == "__main__":
    main()
