"""pt.647 — (1) Guest Relations staff earn on their own target AND can share the store pool: the pool screens list the Guest
Relations staff who are not on their store's pool list; HR adds them and types the % — nobody's share moves before HR saves.
(2) Ticketing Dashboard: the list is fed with EVERY ticket (it used to get the newest 50) in a light shape.
ONLY QA DATA: two test accounts 9024 (Guest Relations, HAMDAN) and 9025 (Guest Relations, store 'QA647' — a store that does not
exist, so no real store's pool list is written), switched off at the end; the 'QA647' pool list is removed again.
Run:  python3 /app/tests/t647_gr_pool_tickets.py   (~1 min)."""
import asyncio
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, login = u.db, u.BASE, t5.login
POOL = BASE + "/api/incentive-pool"
FAILS = []
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
QA_STORE = "QA647"
FIX = {"9024": ("QA647-GR (TEST)", "EXECUTIVE-GUEST RELATIONS", "HAMDAN"), "9025": ("QA647-GR-Q (TEST)", "TRAINEE-GUEST RELATIONS", QA_STORE)}


def ok(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" | {str(info)[:1100]}"), flush=True)
    if not cond:
        FAILS.append(name)


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


def dist():
    return db.incentive_pool_distribution.find_one({"_id": "global"}) or {}


def real_digest():
    """Every real store's pool list and every real person's target flags — the same before and after."""
    lists = {k: v for k, v in (dist().get("store_recipients") or {}).items() if k != QA_STORE}
    flags = [f"{x['employee_id']}|{x.get('always_include_in_targets')}|{x.get('exclude_from_targets')}|{x.get('is_active')}" for x in
             db.users.find({"employee_id": {"$nin": list(FIX)}}, {"_id": 0, "employee_id": 1, "always_include_in_targets": 1, "exclude_from_targets": 1, "is_active": 1}).sort("employee_id", 1)]
    return hashlib.sha1((json.dumps(lists, sort_keys=True, default=str) + "\n".join(flags)).encode()).hexdigest()


def seed():
    finish()
    now = datetime.now(timezone.utc).isoformat()
    for eid, (name, desig, branch) in FIX.items():   # same ids every run — replaced, never removed
        db.users.replace_one({"employee_id": eid}, {
            "employee_id": eid, "name": name, "first_name": name, "last_name": "", "role": "employee", "designation": desig, "department": "RETAIL SALES", "branch": branch, "branch_id": branch,
            "is_active": True, "status": "active", "is_test_account": True, "exclude_from_targets": False, "always_include_in_targets": False, "notifications_opt_out": True, "portal_access": False,
            "created_at": now, "updated_at": now, "qa": "t647"}, upsert=True)


def finish():
    now = datetime.now(timezone.utc).isoformat()
    db.users.update_many({"employee_id": {"$in": list(FIX)}, "qa": "t647"}, {"$set": {"is_active": False, "status": "inactive", "updated_at": now}})
    db.incentive_pool_distribution.update_one({"_id": "global"}, {"$unset": {f"store_recipients.{QA_STORE}": "", f"store_recipients_meta.{QA_STORE}": ""}})   # the QA store's list only
    db.incentive_pool_audit.update_many({"branch": QA_STORE}, {"$set": {"qa": "t647"}})


def missing_of(d, branch):
    return [str(p["employee_id"]) for p in (d.get("guest_relations_missing") or {}).get(branch) or []]


def panel(h, eid):
    d = J(requests.get(f"{POOL}/pool-recipients", params={"year": TODAY.year, "month": TODAY.month, "employee_id": eid}, headers=h, timeout=180))
    return d, {s["branch"]: s for s in d.get("stores") or []}


async def pool_part(Ad, St):
    from routes.incentive_pool import _build_payout_data, _guest_relations_missing
    from routes.sales_dashboard.core import _is_sales_target_eligible as elig
    gr = db.users.find_one({"employee_id": "9024"}, {"_id": 0})
    ok("a Guest Relations colleague in a store is on the target list by herself (own target → own incentive)", elig(gr) and not elig({**gr, "branch": "HO", "branch_id": "HO", "department": "ADMIN"}))
    last = TODAY.replace(day=1) - timedelta(days=1)
    pay = await _build_payout_data(last.year, last.month)
    sellers = {str(e["employee_id"]): e for e in pay["employees"] if e.get("employee_id") and e["direct"] > 0}
    both = [(st["branch"], r["name"], r["amount"], sellers[str(r["employee_id"])]["direct"]) for st in pay["stores"] for r in st["recipients"] if r["amount"] > 0 and str(r["employee_id"]) in sellers]
    if pay["totals"]["gross"] > 0:   # read only — last month's real payout
        ok("the payout pays one person both ways: the direct incentive on their own target AND their share of the store pool", len(both) > 0, pay["totals"])

    r = requests.get(f"{POOL}/config", params={"employee_id": "9001"}, headers=Ad, timeout=120)
    cfg = J(r)
    cand = {str(p["employee_id"]): p for p in (cfg.get("store_candidates") or {}).get("HAMDAN") or []}
    ok("the pool page is told which Guest Relations staff are not on their store's pool list", r.status_code == 200 and "9024" in missing_of(cfg, "HAMDAN") and missing_of(cfg, QA_STORE) == ["9025"]
       and cand.get("9024", {}).get("suggested") is True and "HO" not in (cfg.get("guest_relations_missing") or {}), (r.status_code, cfg.get("guest_relations_missing")))
    lists = dist().get("store_recipients") or {}
    real = await _guest_relations_missing(dist(), False)
    everyone = {str(p["employee_id"]) for v in real.values() for p in v}
    in_pool = {str(x.get("employee_id")) for v in lists.values() for x in v}
    ok("…a real HR user is never shown test accounts, nor anyone who already has a share", not everyone & set(FIX) and not everyone & in_pool, sorted(everyone))
    ellaine = db.users.find_one({"employee_id": "208", "is_active": {"$ne": False}, "designation": {"$regex": "GUEST RELATIONS"}}, {"_id": 0, "branch_id": 1})
    if ellaine and "208" not in in_pool:   # the reported colleague, read only
        ok("…the Guest Relations colleague of Barsha is on that list until HR gives her a share", "208" in everyone, sorted(everyone))

    d, by = panel(Ad, "9001")
    ok("the app's Pool recipients panel (HQ): each store carries its missing Guest Relations staff — also a store with nothing earned yet",
       [str(p["employee_id"]) for p in by.get("HAMDAN", {}).get("missing_guest_relations") or []] == ["9024"] and [str(p["employee_id"]) for p in by.get(QA_STORE, {}).get("missing_guest_relations") or []] == ["9025"]
       and by.get(QA_STORE, {}).get("recipients") == [] and not d.get("scoped"), {k: v.get("missing_guest_relations") for k, v in by.items()})
    d2, by2 = panel(St, "9011")
    ok("…a store manager (his own store only) is not shown the list — the share is HR's decision", d2.get("scoped") is True and not any(s.get("missing_guest_relations") for s in by2.values()) and QA_STORE not in by2, by2.keys())

    before = real_digest()
    row = [{"employee_id": "9025", "name": FIX["9025"][0], "old_pct": None, "pct": 15}]
    no = requests.put(f"{POOL}/store-recipients", params={"employee_id": "9011"}, json={"branch": QA_STORE, "recipients": row}, headers=St, timeout=60)
    over = requests.put(f"{POOL}/store-recipients", params={"employee_id": "9001"}, json={"branch": QA_STORE, "recipients": [{**row[0], "pct": 120}]}, headers=Ad, timeout=60)
    ok("only HR / an admin can give her a share, and never more than 100%", no.status_code == 403 and over.status_code == 400 and QA_STORE not in (dist().get("store_recipients") or {}), (no.status_code, over.status_code))
    r = requests.put(f"{POOL}/store-recipients", params={"employee_id": "9001"}, json={"branch": QA_STORE, "recipients": row}, headers=Ad, timeout=60)
    saved = (dist().get("store_recipients") or {}).get(QA_STORE)
    log = db.incentive_pool_audit.find_one({"branch": QA_STORE}, sort=[("changed_at", -1)]) or {}
    ok("HR adds her with a % → saved for that store only, logged; every other store's shares are untouched",
       r.status_code == 200 and J(r).get("total_pct") == 15 and saved == [{"employee_id": "9025", "pct": 15.0}] and log.get("changes") == [{"employee_id": "9025", "name": FIX["9025"][0], "old_pct": None, "new_pct": 15.0}]
       and real_digest() == before, (r.status_code, J(r), saved, log.get("changes")))
    cfg = J(requests.get(f"{POOL}/config", params={"employee_id": "9001"}, headers=Ad, timeout=120))
    _d, by = panel(Ad, "9001")
    card = by.get(QA_STORE) or {}
    ok("…from then on she is a recipient of her store's pool (her % and amount on the panel) and off the 'not in the pool' list",
       not missing_of(cfg, QA_STORE) and "9024" in missing_of(cfg, "HAMDAN") and not card.get("missing_guest_relations")
       and [(str(x["employee_id"]), x["pct"]) for x in card.get("recipients") or []] == [("9025", 15.0)], (cfg.get("guest_relations_missing"), card))


def tickets_part(Ad):
    from routes.tickets import DASH_FIELDS
    n = db.tickets.count_documents({"is_test": {"$ne": True}})   # test tickets are kept out of every dashboard
    r = requests.get(f"{BASE}/api/tickets", params={"fields": "dash", "limit": 5000}, headers=Ad, timeout=120)
    d = J(r)
    rows = d.get("tickets") or []
    waiting = [t for t in rows if t.get("status") == "pending_approval"]
    ok("the dashboard is fed every ticket (not the newest 50), each with only what its tables show", r.status_code == 200 and len(rows) == n == d.get("total") and (n <= 50 or len(rows) > 50)
       and all(set(t) == set(DASH_FIELDS) for t in rows) and all((t.get("waiting") or {}).get("kind") == "approver" for t in waiting), (r.status_code, len(rows), n, sorted(rows[0]) if rows else None))
    full = J(requests.get(f"{BASE}/api/tickets", headers=Ad, timeout=120)).get("tickets") or []
    ok("…every other screen still gets the full ticket, 50 at a time", len(full) == min(n, 50) and (not full or "description" in full[0]), (len(full), sorted(full[0])[:8] if full else None))


async def main():
    real0 = real_digest()
    seed()
    try:
        Ad, St = login("9001"), login("9011")   # admin · a store manager (HAMDAN)
        await pool_part(Ad, St)
        tickets_part(Ad)
    finally:
        finish()
    left = list(db.users.find({"employee_id": {"$in": list(FIX)}}, {"_id": 0, "employee_id": 1, "is_active": 1}))
    ok("left behind: the test accounts switched off, the QA store's pool list removed; no real store's shares and no real person touched",
       real_digest() == real0 and QA_STORE not in (dist().get("store_recipients") or {}) and all(x.get("is_active") is False for x in left), left)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
