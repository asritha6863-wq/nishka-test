"""pt.618 — Store Ranking names the head set in Branch Management (Director, else Manager): never ex-staff, never a test account;
test accounts are not counted as store staff. Read only.   Run:  python3 /app/tests/t618_store_ranking.py"""
import sys

sys.path.insert(0, "/app/tests")
import t617_view_as_training_admin as t  # noqa: E402

db, OK = t.db, []


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:400]}"), flush=True)


rows = t.get("/reports/store-ranking", t.login("9001")).json()
masters = {str((m.get("metadata") or {}).get("branch_id") or m["value"]).upper(): m.get("metadata") or {} for m in db.masters.find({"master_type": "branch"}, {"_id": 0})}
users = {u["employee_id"]: u for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1, "is_test_account": 1, "branch_id": 1, "role": 1})}
good = lambda e: bool(e) and e in users and users[e].get("is_active") is not False and not users[e].get("is_test_account")  # noqa: E731
check("every store is listed, Head Office is not", len(rows) >= 5 and all(r["branch_id"] != "HO" for r in rows), [r["branch_id"] for r in rows])
for r in rows:
    meta = masters.get(str(r["branch_id"]).upper()) or {}
    want = next((e for e in (str(meta.get("director_id") or ""), str(meta.get("manager_id") or "")) if good(e)), "")
    check(f"{r['branch_id']}: head is the one in Branch Management ({users.get(want, {}).get('name', '—')})", r["director_id"] == want and (not want or r["director_name"] == users[want]["name"]), r)
    staff = sum(1 for u in users.values() if u.get("branch_id") == r["branch_id"] and good(u["employee_id"]) and u.get("role") != "superadmin")
    check(f"{r['branch_id']}: {staff} staff — no ex-staff, no test account", r["total_employees"] == staff, r["total_employees"])
check("no ex-staff and no test account is named anywhere", all(not r["director_id"] or good(r["director_id"]) for r in rows) and not any("(TEST)" in (r["director_name"] or "") for r in rows))
print(f"\n{sum(OK)}/{len(OK)} passed")
sys.exit(0 if all(OK) else 1)
