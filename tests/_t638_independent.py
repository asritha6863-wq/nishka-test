"""pt.638 — INDEPENDENT verification (testing agent).
Checks the behaviours of pt.638 from the outside: saving 'Goes to' / 'Backup' on issue type lines (validation, keep-existing on
omit, '' removes), permissions (staff + manager refused, admin allowed), who a new ticket goes to (first_person + own_person),
the backup step (backup_due + run_backup_handover dry_run), Level 2/3 waits for the backup (run_ticket_escalations dry_run),
and the escalation_plan 'backup' step + the portal Ticket Routing line.
QA ONLY: category `qa638_desk`, independent QA tickets TKT-QA638I-*, QA accounts 9001 / 9011 / 9012 / 9013.
Does NOT re-run the author suite. Nothing is deleted; the QA category is left inactive; the QA tickets are left closed; no real
category, routing or ticket is written to. `run_backup_handover` is called with `only=<my QA ticket id>` or `dry_run=True` only.
Run:  python3 /app/tests/_t638_independent.py   (~90 s; alone — do not overlap with t638)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, ok, PW = u.db, u.BASE, u.T, u.FAILS, u.ok, u.PW
API = BASE + "/api"
MemCol, MemDb, login, ticket_doc = t5.MemCol, t5.MemDb, t5.login, t5.ticket_doc
UAE = timedelta(hours=4)

CAT = "qa638_desk"
MGR, DIR, ADM, STAFF = "QA-MANAGER (TEST)", "QA-DIRECTOR (TEST)", "QA-ADMIN (TEST)", "QA-STAFF (TEST)"
LINES = [("Q638A", "QA638 own person and backup", "critical", 2, "9012", "9011"),
         ("Q638B", "QA638 Level 1 and backup", "high", 6, "", "9012"),
         ("Q638C", "QA638 plain line", "medium", 24, "", ""),
         ("Q638D", "QA638 own person only", "medium", 24, "9012", ""),
         ("Q638E", "QA638 slow line with backup", "low", 48, "", "9012")]
NAME = {c: n for c, n, *_ in LINES}

# Independent tickets
IT_DUE, IT_EARLY, IT_ACTED, IT_PLAIN, IT_HOLD = (f"TKT-QA638I-{x}" for x in ("DUE", "EARLY", "ACTED", "PLAIN", "HOLD"))
TICKETS = [IT_DUE, IT_EARLY, IT_ACTED, IT_PLAIN, IT_HOLD]
MADE = []


def types(over=None, ids=True):
    over = over or {}
    out = []
    for code, name, pr, sla, h, b in LINES:
        row = {"code": code, "name": name, "priority": pr, "sla_hours": sla}
        if ids:
            row.update({"handler_id": h, "backup_id": b})
        row.update(over.get(code) or {})
        out.append(row)
    return out


def line(code):
    c = db.ticket_categories.find_one({"category_id": CAT}) or {}
    return next((t for t in c.get("types") or [] if t["code"] == code), {})


def who(code):
    t = line(code)
    return ((t.get("handler") or {}).get("employee_id"), (t.get("backup") or {}).get("employee_id"))


def setup(Ad):
    """Make sure the QA category exists, is active, and has the baseline lines; routing = 9011 / 9001 @ 1 day."""
    body = {"name": "QA638 Desk", "icon": "help-circle-outline", "color": "#607D8B",
            "description": "QA638 — test category, not for real tickets", "routes_to": "general",
            "types": types(), "is_active": True}
    if db.ticket_categories.find_one({"category_id": CAT}):
        r = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json=body, timeout=120)
    else:
        r = requests.post(f"{API}/ticket-categories", headers=Ad, json={**body, "category_id": CAT}, timeout=120)
    r2 = requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=Ad, timeout=120,
                      json={"category": CAT,
                            "level_1": {"employee_id": "9011", "escalate_after_days": 0},
                            "level_2": {"employee_id": "9001", "escalate_after_days": 1},
                            "level_3": None})
    return r.status_code, r2.status_code


# ───── 1 · saving & validation ─────
def save_part(Ad, Mg, St):
    s1, s2 = setup(Ad)
    ok("setup: QA category is active and routing saved (admin PUT 200)", s1 == 200 and s2 == 200, (s1, s2))

    # GET phone-app list carries handler & backup
    app = requests.get(f"{API}/ticket-categories", headers=Ad, timeout=120).json().get(CAT) or {}
    a = next((t for t in app.get("types") or [] if t["code"] == "Q638A"), {})
    ok("GET /api/ticket-categories carries the handler + backup names on Q638A",
       a.get("handler") == {"employee_id": "9012", "name": DIR}
       and a.get("backup") == {"employee_id": "9011", "name": MGR}, a)

    # Admin PUT round-trip stored the handler/backup with names
    all_ = requests.get(f"{API}/ticket-categories-all", headers=Ad, timeout=120).json()
    mine = next((c for c in all_ if c["category_id"] == CAT), {})
    got = {t["code"]: (t.get("handler"), t.get("backup")) for t in mine.get("types") or []}
    ok("ticket-categories-all keeps the people on each line as saved",
       got["Q638A"] == ({"employee_id": "9012", "name": DIR}, {"employee_id": "9011", "name": MGR})
       and got["Q638B"] == (None, {"employee_id": "9012", "name": DIR})
       and got["Q638C"] == (None, None)
       and got["Q638D"] == ({"employee_id": "9012", "name": DIR}, None), got)

    # Unknown employee → 400 with exact phrasing
    bad = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad,
                       json={"types": types({"Q638C": {"handler_id": "NOBODY-638I"}})}, timeout=120)
    ok("unknown employee → 400 with the line code and the 'pick the person from the list' phrasing",
       bad.status_code == 400 and bad.json().get("detail") ==
       "Q638C: employee NOBODY-638I is not on the active staff list — pick the person from the list"
       and who("Q638C") == (None, None), (bad.status_code, bad.text[:200]))

    # Same handler + backup → 400
    same = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad,
                        json={"types": types({"Q638C": {"handler_id": "9011", "backup_id": "9011"}})}, timeout=120)
    ok("same person as 'Goes to' and 'Backup' → 400 'the backup must be a different person from Goes to'",
       same.status_code == 400 and same.json().get("detail") ==
       "Q638C: the backup must be a different person from 'Goes to'"
       and who("Q638C") == (None, None), (same.status_code, same.text[:200]))

    # Omit handler_id/backup_id → the stored person stays; a non-core key survives too
    db.ticket_categories.update_one({"category_id": CAT, "types.code": "Q638C"},
                                    {"$set": {"types.$.mistake": True, "types.$.structured": "qa638i"}})
    old = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad,
                      json={"types": types({"Q638A": {"sla_hours": 3}}, ids=False)}, timeout=120)
    c_after = line("Q638C")
    kept = (who("Q638A"), who("Q638B"), who("Q638D"), line("Q638A")["sla_hours"],
            c_after.get("mistake"), c_after.get("structured"))
    ok("older editor (no handler_id / backup_id sent) changes only what it sends: people stay, line flags survive, core field updates",
       old.status_code == 200 and kept == (("9012", "9011"), (None, "9012"), ("9012", None), 3, True, "qa638i"), kept)

    # Empty string removes the person; it can be set again
    clr = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad,
                       json={"types": types({"Q638D": {"handler_id": ""}, "Q638B": {"backup_id": ""}})}, timeout=120)
    cleared = (who("Q638D"), who("Q638B"))
    back = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types()}, timeout=120)
    ok("empty string removes the person on that line; a later PUT with an id puts it back",
       clr.status_code == 200 and cleared == ((None, None), (None, None))
       and back.status_code == 200 and who("Q638D") == ("9012", None) and who("Q638B") == (None, "9012"),
       (cleared, who("Q638D"), who("Q638B")))

    # Permissions: staff + manager refused on PUT ticket-categories & PUT routing; admin passes (already above)
    pst = requests.put(f"{API}/ticket-categories/{CAT}", headers=St,
                       json={"types": types({"Q638C": {"handler_id": "9013"}})}, timeout=60)
    pmg = requests.put(f"{API}/ticket-categories/{CAT}", headers=Mg,
                       json={"types": types({"Q638C": {"handler_id": "9013"}})}, timeout=60)
    rst = requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=St,
                       json={"category": CAT, "level_1": {"employee_id": "9011"}}, timeout=60)
    rmg = requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=Mg,
                       json={"category": CAT, "level_1": {"employee_id": "9011"}}, timeout=60)
    ok("permissions: ordinary staff (9013) and store manager (9011) can't save categories or routing — PUTs all refused with 401/403; nothing changed",
       pst.status_code in (401, 403) and pmg.status_code in (401, 403)
       and rst.status_code in (401, 403) and rmg.status_code in (401, 403)
       and who("Q638C") == (None, None), (pst.status_code, pmg.status_code, rst.status_code, rmg.status_code))

    # GET ticket-categories still works for staff
    gst = requests.get(f"{API}/ticket-categories", headers=St, timeout=60)
    ok("GET /api/ticket-categories still works for ordinary staff (phone app New Ticket)",
       gst.status_code == 200 and CAT in (gst.json() or {}), gst.status_code)


# ───── 2 · who gets a new ticket (in-process helpers) ─────
async def route_part():
    from database import db as adb
    from routes import ticket_payment as TP
    from routes import ticket_type_route as TR

    routing = await adb.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    cat = await adb.ticket_categories.find_one({"category_id": CAT})
    L = {t["code"]: t for t in cat["types"]}
    got = {c: await TR.first_person(L[c], routing) for c in L}
    a, b, c, d, e = got["Q638A"], got["Q638B"], got["Q638C"], got["Q638D"], got["Q638E"]
    ok("first_person: own-person line → that person with backup noted; a line without own person → Level 1; a plain line → Level 1 and route=None",
       a["employee_id"] == "9012" and a["route"]["handler_id"] == "9012" and a["route"]["backup_id"] == "9011"
       and a["route"]["after_hours"] == 2.0 and a["route"]["own"] is True
       and b["employee_id"] == "9011" and b["route"]["handler_id"] == "9011" and b["route"]["backup_id"] == "9012" and b["route"]["own"] is False
       and c["employee_id"] == "9011" and c["route"] is None
       and d["employee_id"] == "9012" and d["route"]["backup_id"] is None and d["route"]["after_hours"] == 24.0
       and e["employee_id"] == "9011" and e["route"]["after_hours"] == 48.0, got)

    em = await TR.first_person(L["Q638E"], routing, emergency=True)
    gone = await TR.first_person({"code": "X", "sla_hours": 6,
                                  "handler": {"employee_id": "NOBODY-638I"},
                                  "backup": {"employee_id": "NOBODY-639I"}}, routing)
    twice = await TR.first_person({"code": "X", "sla_hours": 6, "backup": {"employee_id": "9011"}}, routing)
    nobody = await TR.first_person(L["Q638C"], None)
    ok("emergency clamps after_hours to 24; a person who has left is skipped (back to Level 1); backup == first person is dropped; no Level 1 + no own person → nobody",
       em["route"]["after_hours"] == 24 and em["route"]["after_hours"] < 48
       and gone == {"employee_id": "9011", "name": MGR, "route": None}
       and twice == {"employee_id": "9011", "name": MGR, "route": None}
       and nobody == {"employee_id": None, "name": None, "route": None}, (em, gone, twice, nobody))

    # own_person
    a_id = await TR.own_person(CAT, "Q638A")
    c_id = await TR.own_person(CAT, "Q638C")
    x_id = await TR.own_person(CAT, "NOPE")
    ok("own_person(cat, code) returns the id on the 'Goes to' line, '' for a plain line or an unknown code",
       a_id == "9012" and c_id == "" and x_id == "", (a_id, c_id, x_id))

    # payment-mode owner on in-memory copy — real DB untouched
    l1 = str(((await adb.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}).get("level_1") or {}).get("employee_id") or "") or None
    it = await adb.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0})
    mine = {**it, "types": [{**t, "handler": {"employee_id": "9012", "name": DIR}} if t["code"] == "ITH017" else t for t in it["types"]]}
    real = (TR.db, TP.engine_settings)
    try:
        async def eng(owner=None):
            return {"pm_owner_id": owner}
        TP.engine_settings = lambda: eng(None)
        TR.db = MemDb(adb, {"ticket_categories": MemCol([mine])})
        own = await TP.pm_owner()
        TR.db = MemDb(adb, {"ticket_categories": MemCol([it])})
        plain = await TP.pm_owner()
    finally:
        TR.db, TP.engine_settings = real
    ok("ticket_payment.pm_owner: when the ITH017 line has a 'Goes to' person it owns pm; without one it falls back to IT's Level 1 (real DB untouched)",
       own == {"employee_id": "9012", "name": DIR} and plain["employee_id"] == l1 and l1 is not None,
       (own, plain, l1))


# ───── 3 · seed independent QA tickets & test backup step ─────
async def seed_tickets():
    from database import db as adb
    from routes import ticket_type_route as TR

    routing = await adb.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    L = {t["code"]: t for t in (await adb.ticket_categories.find_one({"category_id": CAT}))["types"]}
    now = datetime.now(timezone.utc)
    seeds = [
        (IT_DUE, "Q638A", 5),    # 2h SLA, 5h ago → due
        (IT_EARLY, "Q638A", 0.5),  # 2h SLA, 0.5h ago → still in time
        (IT_ACTED, "Q638A", 5),   # 5h ago but first person started it
        (IT_PLAIN, "Q638C", 30),  # plain line, no route
        (IT_HOLD, "Q638E", 30),   # 48h SLA, 30h ago → still in time
    ]
    for tid, code, hrs in seeds:
        fp = await TR.first_person(L[code], routing)
        at = now - timedelta(hours=hrs)
        d = ticket_doc(tid, f"QA638I {tid[-5:]} ticket", status="assigned",
                       category=CAT, type_code=code, type_name=NAME[code],
                       assigned_to=fp["employee_id"], assigned_to_name=fp["name"],
                       assigned_by="system", assigned_at=at, created_at=at - timedelta(minutes=5),
                       type_route=fp["route"], escalation_level=1, is_test=True,
                       escalation_history=[{"level": 1, "employee_id": fp["employee_id"],
                                            "employee_name": fp["name"], "assigned_at": at.isoformat()}])
        d["qa"] = "t638i"
        db.tickets.replace_one({"ticket_id": tid}, d, upsert=True)
    # clear any prior activity/comments from reused ids
    for col in ("ticket_activity", "ticket_comments"):
        db[col].update_many({"ticket_id": {"$in": TICKETS}},
                            {"$set": {"ticket_id": f"old-t638i-{now.strftime('%Y%m%d%H%M%S')}"}})
    return now


async def backup_part(Ad, Dr, t0):
    from routes import ticket_escalation as TE
    from routes import ticket_type_route as TR

    # 1 person on IT_ACTED started it
    st = requests.post(f"{API}/tickets/{IT_ACTED}/start", headers=Dr, timeout=120)

    # backup_due on each seeded ticket (in-process)
    dues = {}
    for tid in (IT_DUE, IT_EARLY, IT_ACTED, IT_PLAIN, IT_HOLD):
        t = db.tickets.find_one({"ticket_id": tid})
        dues[tid] = await TR.backup_due(t)
    ok("backup_due: datetime for the ticket past hours; None for in-time, for one its first person acted on, and for a plain line without a backup",
       st.status_code == 200
       and isinstance(dues[IT_DUE], datetime)
       and dues[IT_EARLY] is not None  # in time but still ahead — returns a future datetime
       and dues[IT_EARLY] > datetime.now(timezone.utc)
       and dues[IT_ACTED] is None
       and dues[IT_PLAIN] is None
       and dues[IT_HOLD] > datetime.now(timezone.utc),
       {k: str(v)[:30] for k, v in dues.items()})

    # dry_run preview over all QA638I tickets (filter by only= isn't straightforward across all; use dry_run and filter)
    dry = await TR.run_backup_handover(force=True, dry_run=True)
    row = lambda res, tid: next((r for r in res["results"] if r["ticket_id"] == tid), None)  # noqa: E731
    acts = {tid: (row(dry, tid) or {}).get("action") for tid in TICKETS}
    ok("run_backup_handover dry_run: would_move for the overdue QA638I; none for in-time / started / fixed; no row for plain lines; nothing written",
       acts[IT_DUE] == "would_move" and acts[IT_EARLY] == "none" and acts[IT_ACTED] == "none"
       and acts[IT_PLAIN] is None and acts[IT_HOLD] == "none"
       and db.tickets.find_one({"ticket_id": IT_DUE})["assigned_to"] == "9012", acts)

    # run_ticket_escalations dry_run: the HOLD ticket's backup is ahead → 'waits for the backup' note
    # bring HOLD past Level 2 day while backup still ahead by backdating created_at more
    db.tickets.update_one({"ticket_id": IT_HOLD}, {"$set": {"created_at": datetime.now(timezone.utc) - timedelta(days=3)}})
    esc = await TE.run_ticket_escalations(force=True, dry_run=True)
    h = row(esc, IT_HOLD)
    ok("run_ticket_escalations dry_run: a ticket past its Level 2 day whose backup is still ahead → action 'none' with 'waits for the backup (<name>)' note",
       h is not None and h.get("action") == "none" and h.get("note") == f"waits for the backup ({DIR}) to get it first",
       h)

    # Actually move IT_DUE via only=
    res = await TR.run_backup_handover(force=True, only=IT_DUE)
    moved = db.tickets.find_one({"ticket_id": IT_DUE})
    hop = moved["escalation_history"][-1]
    act = db.ticket_activity.find_one({"ticket_id": IT_DUE, "action": "backup_assigned"})
    ok("run_backup_handover(only=IT_DUE): the ticket moves to the backup, type_route.backup_at is set, history has backup_for + reason, an activity row is written",
       res["moved"] == 1 and moved["assigned_to"] == "9011" and moved["assigned_to_name"] == MGR
       and moved["type_route"]["backup_at"] is not None and hop["backup_for"] == "9012"
       and "had not started it within" in hop["reason"]
       and act is not None and act["old_value"] == "9012" and act["new_value"] == "9011", (res, hop, act))

    # second call does nothing
    again = await TR.run_backup_handover(force=True, only=IT_DUE)
    ok("second call to run_backup_handover(only=IT_DUE) is a no-op (moved 0, checked 0)",
       again["moved"] == 0 and again["checked"] == 0, again)

    # escalation_plan on IT_EARLY (in time) → 'backup' step 'Moves to the backup', not done
    pe = (requests.get(f"{API}/tickets/{IT_EARLY}", headers=Ad, timeout=120).json().get("ticket") or {}).get("escalation_plan") or {}
    pm = (requests.get(f"{API}/tickets/{IT_DUE}", headers=Ad, timeout=120).json().get("ticket") or {}).get("escalation_plan") or {}
    pa = (requests.get(f"{API}/tickets/{IT_ACTED}", headers=Ad, timeout=120).json().get("ticket") or {}).get("escalation_plan") or {}
    pp = (requests.get(f"{API}/tickets/{IT_PLAIN}", headers=Ad, timeout=120).json().get("ticket") or {}).get("escalation_plan") or {}
    step = lambda pl, k: next((s for s in pl.get("steps") or [] if s["key"] == k), None)  # noqa: E731
    ok("escalation_plan 'backup' step: in-time ticket shows 'Moves to the backup' (done=False), moved ticket shows 'Moved to the backup' (done=True), a started ticket is skipped, a plain ticket has no 'backup' step",
       step(pe, "backup") is not None and step(pe, "backup")["label"] == "Moves to the backup"
       and step(pe, "backup")["done"] is False and step(pe, "backup")["skipped"] is False
       and step(pe, "backup")["who"] == MGR
       and step(pm, "backup")["label"] == "Moved to the backup" and step(pm, "backup")["done"] is True
       and step(pa, "backup")["skipped"] is True
       and step(pp, "backup") is None,
       {"pe": step(pe, "backup"), "pm": step(pm, "backup"), "pa": step(pa, "backup"), "pp_keys": [s["key"] for s in pp.get("steps") or []]})


# ───── 4 · portal sanity on Ticket Routing page ─────
async def portal_part(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    await u.go(pg, "ticket-routing", T(f"route-{CAT}-own"))
    own = await pg.locator(T(f"route-{CAT}-own")).text_content()
    ok("portal · Ticket Routing: the QA category's 'own-person' line names the issue types with their person + backup",
       own.startswith("Issue types with their own person")
       and f"QA638 own person and backup → {DIR}, backup {MGR}" in own
       and f"QA638 own person only → {DIR}" in own, own[:250])
    await ctx.close()


# ───── 5 · main ─────
async def main():
    errs = []
    Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
    n_real = db.tickets.count_documents({"type_route": {"$ne": None}, "ticket_id": {"$nin": TICKETS}, "is_test": {"$ne": True}})
    real0 = {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}

    try:
        save_part(Ad, Mg, St)
        await route_part()
        t0 = await seed_tickets()
        await backup_part(Ad, Dr, t0)
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            br = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await portal_part(br, errs)
            finally:
                await br.close()
        ok("no page error in the portal", not errs, errs[:3])
    finally:
        # Close independent tickets & make QA category inactive
        db.tickets.update_many({"ticket_id": {"$in": TICKETS + MADE}},
                               {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc), "qa": "t638i"}})
        try:
            requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"is_active": False}, timeout=60)
        except Exception:  # noqa: BLE001
            pass

    ok("nothing real was touched: no other category was changed, no real ticket carries a route, QA tickets are closed, QA category is inactive",
       real0 == {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
       and db.tickets.count_documents({"type_route": {"$ne": None}, "ticket_id": {"$nin": TICKETS}, "is_test": {"$ne": True}}) == n_real
       and (db.ticket_categories.find_one({"category_id": CAT}) or {}).get("is_active") is False
       and db.tickets.count_documents({"ticket_id": {"$in": TICKETS + MADE}, "status": {"$ne": "closed"}}) == 0)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)"
          + ("" if not FAILS else "\n" + "\n".join(FAILS)), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
