"""pt.638 — a person per issue type. Portal → Ticket Categories → every issue type line has 'Goes to' (new tickets of that type go to
this person instead of the category's Level 1) and 'Backup' (gets the ticket when the first person has done nothing on it within the
line's SLA hours); Level 2 / Level 3 follow after the backup. Tickets already open never move when a line is changed.
ONLY QA DATA: the category `qa638_desk` (left inactive at the end), tickets TKT-QA638-* and one TEST-… ticket (left closed), accounts
9001 / 9011 / 9012 / 9013. NOTHING IS DELETED; no real category, routing line, ticket or person is written to.
Run:  nohup python3 /app/tests/t638_issue_type_persons.py > /tmp/t638.log 2>&1 &   (~4 min; alone)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/638_", u.ok
API = BASE + "/api"
MemCol, MemDb, login, txt = t5.MemCol, t5.MemDb, t5.login, t5.txt
UAE = timedelta(hours=4)
CAT = "qa638_desk"
MGR, DIR, ADM, STAFF = "QA-MANAGER (TEST)", "QA-DIRECTOR (TEST)", "QA-ADMIN (TEST)", "QA-STAFF (TEST)"
LINES = [("Q638A", "QA638 own person and backup", "critical", 2, "9012", "9011"),
         ("Q638B", "QA638 Level 1 and backup", "high", 6, "", "9012"),
         ("Q638C", "QA638 plain line", "medium", 24, "", ""),
         ("Q638D", "QA638 own person only", "medium", 24, "9012", ""),
         ("Q638E", "QA638 slow line with backup", "low", 48, "", "9012")]
NAME = {c: n for c, n, *_ in LINES}
MOVE, EARLY, ACTED, TAKEN, FIXED, HOLD, PLAIN, AP = (f"TKT-QA638-{x}" for x in ("MOVE", "EARLY", "ACTED", "TAKEN", "FIXED", "HOLD", "PLAIN", "AP"))
TICKETS = [MOVE, EARLY, ACTED, TAKEN, FIXED, HOLD, PLAIN, AP]
MADE = []


def types(over=None, ids=True):
    over = over or {}
    out = []
    for code, name, pr, sla, h, b in LINES:
        t = {"code": code, "name": name, "priority": pr, "sla_hours": sla}
        if ids:
            t.update({"handler_id": h, "backup_id": b})
        t.update(over.get(code) or {})
        out.append(t)
    return out


def line(code):
    c = db.ticket_categories.find_one({"category_id": CAT}) or {}
    return next((t for t in c.get("types") or [] if t["code"] == code), {})


def who(code):
    t = line(code)
    return ((t.get("handler") or {}).get("employee_id"), (t.get("backup") or {}).get("employee_id"))


def ddmm(d):
    return (d + UAE).strftime("%d/%m/%Y %H:%M")


# ───────────────────────── 1 · saving the lines ─────────────────────────
def setup(Ad):
    body = {"name": "QA638 Desk", "icon": "help-circle-outline", "color": "#607D8B", "description": "QA638 — test category, not for real tickets", "routes_to": "general", "types": types()}
    if db.ticket_categories.find_one({"category_id": CAT}):
        r = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={**body, "is_active": True}, timeout=120)
    else:
        r = requests.post(f"{API}/ticket-categories", headers=Ad, json={**body, "category_id": CAT}, timeout=120)
    r2 = requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=Ad, timeout=120,
                      json={"category": CAT, "level_1": {"employee_id": "9011", "escalate_after_days": 0}, "level_2": {"employee_id": "9001", "escalate_after_days": 1}, "level_3": None})
    return r, r2


def save_part(Ad):
    r, r2 = setup(Ad)
    cats = requests.get(f"{API}/ticket-categories-all", headers=Ad, timeout=120).json()
    mine = next((c for c in cats if c["category_id"] == CAT), {})
    got = {t["code"]: (t.get("handler"), t.get("backup")) for t in mine.get("types") or []}
    ok("saving the lines: 'Goes to' and 'Backup' are kept on each issue type with the person's name; a line left empty has neither",
       r.status_code == 200 and r2.status_code == 200 and got == {
           "Q638A": ({"employee_id": "9012", "name": DIR}, {"employee_id": "9011", "name": MGR}), "Q638B": (None, {"employee_id": "9012", "name": DIR}), "Q638C": (None, None),
           "Q638D": ({"employee_id": "9012", "name": DIR}, None), "Q638E": (None, {"employee_id": "9012", "name": DIR})}, (r.status_code, r.text[:200], got))
    bad = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q638C": {"handler_id": "NOBODY-638"}})}, timeout=120)
    same = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q638C": {"handler_id": "9011", "backup_id": "9011"}})}, timeout=120)
    ok("a person who is not on the active staff list is refused (400, the line is named), and so is a backup that is the same person as 'Goes to' — nothing is saved",
       bad.status_code == 400 and bad.json()["detail"] == "Q638C: employee NOBODY-638 is not on the active staff list — pick the person from the list"
       and same.status_code == 400 and same.json()["detail"] == "Q638C: the backup must be a different person from 'Goes to'" and who("Q638C") == (None, None) and who("Q638A") == ("9012", "9011"),
       (bad.status_code, bad.text[:200], same.status_code, same.text[:200]))
    db.ticket_categories.update_one({"category_id": CAT, "types.code": "Q638C"}, {"$set": {"types.$.mistake": True, "types.$.structured": "qa638"}})
    old = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q638A": {"sla_hours": 3}}, ids=False)}, timeout=120)
    c = line("Q638C")
    ok("an editor that does not send the persons (an older page still open) changes only what it sends: every person stays, and so do a line's own flags",
       old.status_code == 200 and line("Q638A")["sla_hours"] == 3 and [who(x[0]) for x in LINES] == [("9012", "9011"), (None, "9012"), (None, None), ("9012", None), (None, "9012")]
       and c.get("mistake") is True and c.get("structured") == "qa638", (old.status_code, old.text[:200], c))
    clr = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types({"Q638D": {"handler_id": ""}, "Q638B": {"backup_id": ""}})}, timeout=120)
    cleared = (who("Q638D"), who("Q638B"), line("Q638A")["sla_hours"])
    back = requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types()}, timeout=120)
    ok("emptying 'Goes to' / 'Backup' removes the person from the line (and it can be set again)", clr.status_code == 200 and cleared == ((None, None), (None, None), 2)
       and back.status_code == 200 and who("Q638D") == ("9012", None) and who("Q638B") == (None, "9012"), (clr.status_code, cleared))
    app = requests.get(f"{API}/ticket-categories", headers=Ad, timeout=120).json().get(CAT) or {}
    a = next((t for t in app.get("types") or [] if t["code"] == "Q638A"), {})
    ok("the list the phone app loads carries the persons too", a.get("handler") == {"employee_id": "9012", "name": DIR} and a.get("backup") == {"employee_id": "9011", "name": MGR}
       and "for_whom_required" in a, a)


# ───────────────────────── 2 · who gets a new ticket ─────────────────────────
async def route_part():
    from database import db as adb
    from routes import ticket_payment as TP, ticket_type_route as TR, tickets as TK
    routing = await adb.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    L = {t["code"]: t for t in (await adb.ticket_categories.find_one({"category_id": CAT}))["types"]}
    got = {c: await TR.first_person(L[c], routing) for c in L}
    route = lambda code, h, hn, own, b, bn, hrs: {"type_code": code, "handler_id": h, "handler_name": hn, "own": own, "backup_id": b, "backup_name": bn, "after_hours": hrs, "backup_at": None}  # noqa: E731
    ok("who gets a new ticket: the line's own person when one is set, else the category's Level 1 — and the ticket keeps who its backup is and after how many hours",
       got == {"Q638A": {"employee_id": "9012", "name": DIR, "route": route("Q638A", "9012", DIR, True, "9011", MGR, 2.0)},
               "Q638B": {"employee_id": "9011", "name": MGR, "route": route("Q638B", "9011", MGR, False, "9012", DIR, 6.0)},
               "Q638C": {"employee_id": "9011", "name": MGR, "route": None},
               "Q638D": {"employee_id": "9012", "name": DIR, "route": route("Q638D", "9012", DIR, True, None, None, 24.0)},
               "Q638E": {"employee_id": "9011", "name": MGR, "route": route("Q638E", "9011", MGR, False, "9012", DIR, 48.0)}}, got)
    em = await TR.first_person(L["Q638E"], routing, emergency=True)
    gone = await TR.first_person({"code": "X", "sla_hours": 6, "handler": {"employee_id": "NOBODY-638"}, "backup": {"employee_id": "NOBODY-639"}}, routing)
    twice = await TR.first_person({"code": "X", "sla_hours": 6, "backup": {"employee_id": "9011"}}, routing)
    nobody = await TR.first_person(L["Q638C"], None)
    ok("an emergency ticket's backup comes after 24 hours at the latest · a person who has left is skipped (Level 1 gets it) · a backup who is the first person himself is no backup · no Level 1 and no own person → nobody",
       em["route"]["after_hours"] == 24 and gone == {"employee_id": "9011", "name": MGR, "route": None} and twice == {"employee_id": "9011", "name": MGR, "route": None}
       and nobody == {"employee_id": None, "name": None, "route": None}, (em, gone, twice, nobody))
    plans = {}
    for code in ("Q638A", "Q638C"):
        tc = TK.TicketCreate(title=f"QA638 planned {code}", description="QA638 — planned only, nothing is saved", category=CAT, type_code=code, store_id="HO", is_test=True)
        p = await TK._create_or_plan(tc, "9001", plan_only=True)
        plans[code] = (p["status"], p["assigned_to"], p["assigned_to_name"], (p["type_route"] or {}).get("backup_id"), p["escalation_history"][0]["employee_id"])
    ok("raising a ticket (planned only, nothing saved): the own-person line goes straight to that person with its backup noted; a plain line goes to Level 1 as before",
       plans == {"Q638A": ("assigned", "9012", DIR, "9011", "9012"), "Q638C": ("assigned", "9011", MGR, None, "9011")}, plans)
    ok("the person on a line is found by category + code ('' when the line has none)", await TR.own_person(CAT, "Q638A") == "9012" and await TR.own_person(CAT, "Q638C") == ""
       and await TR.own_person(CAT, "NOPE") == "")

    # payment-mode corrections: the fixed owner = the engine setting, else the person on the ITH017 line, else IT Level 1 — on an in-memory copy of the categories
    it = await adb.ticket_categories.find_one({"category_id": "it_hardware"}, {"_id": 0})
    l1 = str(((await adb.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}).get("level_1") or {}).get("employee_id") or "") or None
    mine = {**it, "types": [{**t, "handler": {"employee_id": "9012", "name": DIR}} if t["code"] == "ITH017" else t for t in it["types"]]}
    real = (TR.db, TP.engine_settings)
    try:
        async def eng(owner=None):
            return {"pm_owner_id": owner}
        TP.engine_settings = lambda: eng(None)
        TR.db = MemDb(adb, {"ticket_categories": MemCol([mine])})
        own = await TP.pm_owner()
        TP.engine_settings = lambda: eng("9011")
        fixed = await TP.pm_owner()
        TP.engine_settings = lambda: eng(None)
        TR.db = MemDb(adb, {"ticket_categories": MemCol([it])})
        plain = await TP.pm_owner()
    finally:
        TR.db, TP.engine_settings = real
    ok("payment-mode corrections: their fixed owner is the one chosen in the engine settings, else the person on the ITH017 line, else IT's Level 1",
       own == {"employee_id": "9012", "name": DIR} and fixed["employee_id"] == "9011" and plain["employee_id"] == l1, (own, fixed, plain, l1))


# ───────────────────────── 3 · the backup step ─────────────────────────
async def seed():
    from database import db as adb
    from routes import ticket_type_route as TR
    routing = await adb.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    L = {t["code"]: t for t in (await adb.ticket_categories.find_one({"category_id": CAT}))["types"]}
    now = datetime.now(timezone.utc)
    for tid, code, hours, kw in ((MOVE, "Q638A", 3, {}), (EARLY, "Q638A", 1, {}), (ACTED, "Q638A", 3, {}), (TAKEN, "Q638A", 3, {"assigned_to": "9001", "assigned_to_name": ADM}),
                                 (FIXED, "Q638A", 3, {"fixed_owner": True}), (HOLD, "Q638E", 30, {}), (PLAIN, "Q638C", 30, {})):
        f = await TR.first_person(L[code], routing)
        at = now - timedelta(hours=hours)
        d = t5.ticket_doc(tid, f"QA638 {tid[-5:].strip('-').lower()} ticket", status="assigned", **{
            "category": CAT, "type_code": code, "type_name": NAME[code], "assigned_to": f["employee_id"], "assigned_to_name": f["name"], "assigned_by": "system", "assigned_at": at,
            "created_at": at - timedelta(minutes=5), "type_route": f["route"], "escalation_level": 1, "is_test": True, "qa": "t638",
            "escalation_history": [{"level": 1, "employee_id": f["employee_id"], "employee_name": f["name"], "assigned_at": at.isoformat()}], **kw})
        db.tickets.replace_one({"ticket_id": tid}, d, upsert=True)
    db.tickets.replace_one({"ticket_id": AP}, t5.ticket_doc(AP, "QA638 waits for the store manager", category=CAT, type_code="Q638A", type_name=NAME["Q638A"], created_at=now - timedelta(hours=1),
                                                            is_test=True, qa="t638"), upsert=True)
    for col in ("ticket_activity", "ticket_comments"):
        db[col].update_many({"ticket_id": {"$in": TICKETS}}, {"$set": {"ticket_id": f"old-t638-{now.strftime('%Y%m%d%H%M%S')}"}})
    return now


def bells(tid, since):
    return sorted((n["recipient_employee_id"], n["notification_type"], n["title"]) for n in db.notifications.find({"reference_id": tid, "created_at": {"$gte": since.replace(tzinfo=None) - timedelta(seconds=5)}}))


async def backup_part(Ad, Dr, t0):
    from routes import ticket_escalation as TE, ticket_type_route as TR
    st = requests.post(f"{API}/tickets/{ACTED}/start", headers=Dr, timeout=120)   # the first person starts it — in time or not, it is theirs
    row = lambda res, tid: next((r for r in res["results"] if r["ticket_id"] == tid), None)  # noqa: E731
    dry = await TR.run_backup_handover(force=True, dry_run=True)
    acts = {t: (row(dry, t) or {}).get("action") for t in TICKETS}
    due = db.tickets.find_one({"ticket_id": EARLY})["assigned_at"].replace(tzinfo=timezone.utc) + timedelta(hours=2)
    ok("preview: only the ticket its first person has left untouched past the line's hours would move — not one that is still in time, one they started, one somebody else took, "
       "a payment-mode correction's fixed owner, or a line whose hours are not over; nothing is written",
       st.status_code == 200 and acts == {MOVE: "would_move", EARLY: "none", ACTED: "none", TAKEN: "none", FIXED: "none", HOLD: "none", PLAIN: None, AP: None}
       and row(dry, EARLY)["due_ddmm"] == ddmm(due) and row(dry, ACTED)["due_ddmm"] is None and row(dry, MOVE)["to"] == MGR and row(dry, MOVE)["from"] == DIR
       and dry["moved"] == 0 and db.tickets.find_one({"ticket_id": MOVE})["assigned_to"] == "9012", (st.status_code, acts, row(dry, EARLY)))

    esc = await TE.run_ticket_escalations(force=True, dry_run=True)
    h, p = row(esc, HOLD), row(esc, PLAIN)
    ok("Level 2 waits while a backup is still ahead: a ticket open past the Level 2 day whose line has a backup is not escalated yet; the same ticket on a plain line would be",
       h["action"] == "none" and h["due_level"] == 2 and h["note"] == f"waits for the backup ({DIR}) to get it first"
       and p["action"] == "would_escalate" and p["to"]["employee_id"] == "9001", (h, p))

    res = await TR.run_backup_handover(force=True, only=MOVE)
    t = db.tickets.find_one({"ticket_id": MOVE})
    hop = t["escalation_history"][-1]
    act = db.ticket_activity.find_one({"ticket_id": MOVE, "action": "backup_assigned"})
    got = bells(MOVE, t0)
    ok("the untouched ticket moves to the backup: it is assigned to the backup from now, the move is kept on the ticket and in its activity with the reason",
       res["moved"] == 1 and row(res, MOVE)["action"] == "moved" and t["assigned_to"] == "9011" and t["assigned_to_name"] == MGR and t["assigned_by"] == "system" and t["status"] == "assigned"
       and t["type_route"]["backup_at"] and (datetime.now(timezone.utc) - t["assigned_at"].replace(tzinfo=timezone.utc)).total_seconds() < 120
       and hop["level"] == 1 and hop["employee_id"] == "9011" and hop["backup_for"] == "9012" and hop["reason"] == f"{DIR} had not started it within 2 hours"
       and act and act["old_value"] == "9012" and act["new_value"] == "9011" and act["details"].startswith(f"Moved to {MGR} (backup for this issue type): {DIR} had not started it within 2 hours."),
       (res, hop, act))
    ok("who is told: the backup (the 'new ticket' bell, with why it came), the first person and the person who raised it (app only) — one note each",
       got == [("9011", "ticket_assigned", f"🎫 Moved to you · {MOVE}"), ("9012", "ticket_backup_moved", f"{MOVE} moved to {MGR}"), ("9013", "ticket_backup_moved", f"{MOVE} is now with {MGR}")]
       and [r["employee_id"] for r in row(res, MOVE)["notified"]] == ["9011", "9012", "9013"] and (t.get("handler_mail") or {}).get("to") == "9011"
       and "you are the backup for 'QA638 own person and backup', so it is with you now" in db.notifications.find_one({"reference_id": MOVE, "recipient_employee_id": "9011", "notification_type": "ticket_assigned"})["message"],
       (got, t.get("handler_mail")))
    again = await TR.run_backup_handover(force=True, only=MOVE)
    others = {x: (await TR.run_backup_handover(force=True, only=x)) for x in (EARLY, ACTED, TAKEN, FIXED)}
    ok("it happens once; the tickets that are in time, started, taken by someone else or with a fixed owner stay where they are",
       again["moved"] == 0 and again["checked"] == 0 and all(v["moved"] == 0 for v in others.values())
       and {x: db.tickets.find_one({"ticket_id": x})["assigned_to"] for x in (EARLY, ACTED, TAKEN, FIXED)} == {EARLY: "9012", ACTED: "9012", TAKEN: "9001", FIXED: "9012"}
       and len(bells(MOVE, t0)) == 3, (again, {k: v["results"] for k, v in others.items()}))

    plan = lambda tid: (requests.get(f"{API}/tickets/{tid}", headers=Ad, timeout=120).json().get("ticket") or {}).get("escalation_plan") or {}  # noqa: E731
    step = lambda pl, k: next((s for s in pl.get("steps") or [] if s["key"] == k), None)  # noqa: E731
    hold0 = db.tickets.find_one({"ticket_id": HOLD})["assigned_at"].replace(tzinfo=timezone.utc)
    pe, pm, pa, ph, pp = plan(EARLY), plan(MOVE), plan(ACTED), plan(HOLD), plan(PLAIN)
    ok("'What happens next' on the ticket: when it moves to the backup if not started, with the Level 2 date counted from then; 'Moved to the backup' once it has; struck out when the first person started it; "
       "no such line on a plain ticket",
       step(pe, "backup") == {"key": "backup", "label": "Moves to the backup", "who": MGR, "on": ddmm(due), "done": False, "skipped": False}
       and step(pe, "level_2")["on"] == (due + UAE + timedelta(days=1)).strftime("%d/%m/%Y") and f"moves to {MGR} {ddmm(due)} if not started" in pe["sentence"]
       and step(pm, "backup")["label"] == "Moved to the backup" and step(pm, "backup")["done"] is True and step(pm, "backup")["who"] == MGR and f"moved to {MGR}" in pm["sentence"]
       and step(pa, "backup")["skipped"] is True and "moves to" not in pa["sentence"]
       and step(pa, "level_2")["on"] == (db.tickets.find_one({"ticket_id": ACTED})["assigned_at"] + UAE + timedelta(days=1)).strftime("%d/%m/%Y")
       and step(ph, "backup")["on"] == ddmm(hold0 + timedelta(hours=48)) and step(ph, "level_2")["on"] == (hold0 + UAE + timedelta(hours=48, days=1)).strftime("%d/%m/%Y")
       and step(pp, "backup") is None and step(pp, "level_2") is not None, (pe, pm, pa, ph))

    db.tickets.update_one({"ticket_id": HOLD}, {"$set": {"assigned_at": datetime.now(timezone.utc) - timedelta(hours=50)}})
    rel = await TR.run_backup_handover(force=True, only=HOLD)
    esc2 = await TE.run_ticket_escalations(force=True, dry_run=True)
    th = db.tickets.find_one({"ticket_id": HOLD})
    ok("once the line's hours are over, the Level 1 person's untouched ticket moves to the line's backup too — and Level 2 counts its days from that moment",
       rel["moved"] == 1 and th["assigned_to"] == "9012" and th["type_route"]["own"] is False and row(esc2, HOLD)["action"] == "none" and row(esc2, HOLD)["due_level"] is None
       and row(esc2, HOLD)["days_open"] == 0, (rel, row(esc2, HOLD)))
    log = [x["kind"] for x in db.ticket_escalation_log.find({"ticket_id": {"$in": [MOVE, HOLD]}, "at": {"$gte": t0.isoformat()}})]
    ok("both moves are in the helpdesk's escalation log", log == ["backup", "backup"], log)


# ───────────────────────── 4 · over the API: approval and a new ticket ─────────────────────────
def http_part(Ad, Mg, St):
    r = requests.post(f"{API}/tickets/{AP}/approve", headers=Mg, timeout=120)
    t = db.tickets.find_one({"ticket_id": AP})
    ok("a ticket that waited for approval: on approval it goes to the line's own person (not Level 1), with the backup kept on it",
       r.status_code == 200 and t["status"] == "assigned" and t["assigned_to"] == "9012" and t["assigned_to_name"] == DIR and t["type_route"]["backup_id"] == "9011"
       and t["type_route"]["after_hours"] == 2 and t["escalation_history"][0]["employee_id"] == "9012", (r.status_code, r.text[:200]))
    c = requests.post(f"{API}/tickets", headers=Ad, timeout=120, json={"title": "QA638 raised over the API", "description": "QA638 — a test ticket on the QA category", "category": CAT,
                                                                       "type_code": "Q638B", "store_id": "HO", "is_test": True})
    tk = (c.json() if c.status_code == 200 else {}).get("ticket") or {}
    if tk.get("ticket_id"):
        MADE.append(tk["ticket_id"])
    bk = next((s for s in (tk.get("escalation_plan") or {}).get("steps") or [] if s["key"] == "backup"), {})
    ok("a new test ticket on the 'Level 1 + backup' line: Level 1 gets it, the backup and its hours are on the ticket and in 'what happens next'",
       c.status_code == 200 and str(tk.get("ticket_id") or "").startswith("TEST-") and tk["assigned_to"] == "9011" and tk["type_route"]["backup_id"] == "9012" and tk["type_route"]["after_hours"] == 6
       and bk.get("who") == DIR and bk.get("label") == "Moves to the backup" and bk.get("skipped") is False, (c.status_code, c.text[:300]))
    no = requests.put(f"{API}/ticket-categories/{CAT}", headers=St, json={"types": types({"Q638C": {"handler_id": "9013"}})}, timeout=120)
    ok("the lines of a category are not changed by ordinary staff", no.status_code in (401, 403) and who("Q638C") == (None, None), (no.status_code, no.text[:200]))


# ───────────────────────── 5 · the screens ─────────────────────────
async def portal_part(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    said = []
    pg.on("dialog", lambda d: said.append(d.message))
    await u.go(pg, "ticket-categories-mgmt", T(f"tcat-edit-{CAT}"))
    view = (await pg.locator(T("tt-view-handler-Q638A")).text_content(), await pg.locator(T("tt-view-backup-Q638A")).text_content(),
            await pg.locator(T("tt-view-handler-Q638C")).text_content(), await pg.locator(T("tt-view-backup-Q638C")).text_content())
    ok("portal · Ticket Categories: the list of issue types shows 'Goes to' and 'Backup' for each line ('Level 1' / '—' when empty)", view == (DIR, MGR, "Level 1", "—"), view)
    await pg.click(T(f"tcat-edit-{CAT}"))
    await pg.wait_for_selector(T("tt-row-Q638A"), timeout=60000)
    vals = [await pg.input_value(T(x)) for x in ("tt-handler-Q638A", "tt-backup-Q638A", "tt-handler-Q638C", "tt-backup-Q638C")]
    head, rule = await txt(pg, "tt-head"), await txt(pg, "tt-rule")
    n_people = await pg.locator("#tt-people option").count()
    ok("portal · Edit: every issue type line has a 'Goes to' and a 'Backup' box filled with the saved person, under headings, with the rule spelled out; people are picked from the staff list",
       vals == [f"9012 - {DIR}", f"9011 - {MGR}", "", ""] and head.split() == ["Code", "Issue", "Priority", "SLA", "(h)", "Goes", "to", "Backup", "Backup", "after", "(h)"]
       and "empty = the department's Level 1 in Ticket Routing" in rule and "Level 2 and Level 3 follow after the backup" in rule and "Tickets that are already open stay with whoever has them" in rule
       and await pg.get_attribute(T("tt-handler-Q638C"), "placeholder") == "Level 1" and n_people > 20, (vals, head, n_people))
    await pg.locator(T("tt-rule")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_edit.jpg", quality=40, type="jpeg")
    await pg.fill(T("tt-handler-Q638C"), "Somebody 638")
    await pg.click(T("tcat-save"))
    await pg.wait_for_timeout(1200)
    e1 = said[-1] if said else ""
    await pg.fill(T("tt-handler-Q638C"), f"9012 - {DIR}")
    await pg.fill(T("tt-backup-Q638C"), f"9012 - {DIR}")
    await pg.click(T("tcat-save"))
    await pg.wait_for_timeout(1200)
    e2 = said[-1] if said else ""
    ok("portal · a name that is not picked from the list, or the same person as backup, is refused with the line named — nothing is saved",
       e1 == 'Error: Q638C: pick the "Goes to" person from the list — "Somebody 638" is not on the staff list' and e2 == 'Error: Q638C: the backup must be a different person from "Goes to"'
       and who("Q638C") == (None, None), (e1, e2))
    await pg.fill(T("tt-backup-Q638C"), f"9011 - {MGR}")
    await pg.click(T("tcat-save"))
    await pg.wait_for_function("() => !document.querySelector(\"[data-testid='tt-row-Q638A']\")", timeout=60000)
    await pg.wait_for_selector(T("tt-view-handler-Q638C"), state="attached", timeout=60000)
    ok("portal · picking a person and a backup on a line and saving keeps them (and the other lines as they were)", said[-1] == "Category updated!" and who("Q638C") == ("9012", "9011")
       and who("Q638A") == ("9012", "9011") and who("Q638E") == (None, "9012") and await pg.locator(T("tt-view-handler-Q638C")).text_content() == DIR
       and line("Q638C").get("mistake") is True, (said[-1:], who("Q638C")))
    await u.go(pg, "ticket-routing", T(f"route-{CAT}-own"))
    own, plain = await txt(pg, f"route-{CAT}-own"), await txt(pg, "route-hr_admin-own")
    ok("portal · Ticket Routing: under each category, the issue types that go to their own person (with the backup) — or that every issue type goes to Level 1",
       own.startswith("Issue types with their own person (Ticket Categories → Edit): ") and f"QA638 own person and backup → {DIR}, backup {MGR}" in own
       and f"QA638 Level 1 and backup → Level 1, backup {DIR}" in own and f"QA638 own person only → {DIR}" in own and f"QA638 plain line → {DIR}, backup {MGR}" in own
       and plain.startswith("Every issue type of this category goes to Level 1."), (own, plain))
    await pg.locator(T(f"route-{CAT}-own")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_routing.jpg", quality=40, type="jpeg")
    await ctx.close()


async def app_part(b, errs):
    ctx, pg = await u.app(b, "9013", errs)   # the person who raised them
    await pg.goto(f"{BASE}/tickets/{EARLY}", wait_until="domcontentloaded")
    await pg.locator(T("ticket-escalation-plan-backup")).first.wait_for(timeout=180000)
    due = db.tickets.find_one({"ticket_id": EARLY})["assigned_at"].replace(tzinfo=timezone.utc) + timedelta(hours=2)
    row = " ".join((await txt(pg, "ticket-escalation-plan-backup")).split())
    ok("phone app · the ticket's 'What happens next' says when it moves to the backup if the first person has not started it", row.endswith(f"{ddmm(due)} Moves to the backup · {MGR} (if not started by then)")
       and DIR in await pg.inner_text("body"), row)
    await pg.locator(T("ticket-escalation-plan-backup")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app_plan.jpg", quality=40, type="jpeg")
    await pg.goto(f"{BASE}/tickets/{MOVE}", wait_until="domcontentloaded")
    await pg.locator(T("ticket-escalation-plan-backup")).first.wait_for(timeout=180000)
    row = " ".join((await txt(pg, "ticket-escalation-plan-backup")).split())
    ok("phone app · a ticket that moved shows 'Moved to the backup' with the time, and the backup as the person it is with", row.endswith(f"Moved to the backup · {MGR}")
       and "if not started" not in row, row)
    await pg.screenshot(path=SS + "app_moved.jpg", quality=40, type="jpeg")
    await ctx.close()


async def main():
    errs = []
    real0 = {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
    routes0 = {r["category"]: r.get("updated_at") for r in db.ticket_routing_settings.find({"category": {"$ne": CAT}})}
    n_real = db.tickets.count_documents({"type_route": {"$ne": None}, "ticket_id": {"$nin": TICKETS}, "is_test": {"$ne": True}})
    Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
    try:
        save_part(Ad)
        await route_part()
        t0 = await seed()
        await backup_part(Ad, Dr, t0)
        http_part(Ad, Mg, St)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await portal_part(b, errs)
                await app_part(b, errs)
            finally:
                await b.close()
        ok("no page error in the portal or the phone app", not errs, errs[:3])
    finally:
        db.tickets.update_many({"ticket_id": {"$in": TICKETS + MADE}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc), "qa": "t638"}})
        requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"is_active": False}, timeout=120)
    ok("nothing real was touched: every other category and routing line is as it was, no real ticket carries a line route, the QA category is inactive and the QA tickets are closed",
       real0 == {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
       and routes0 == {r["category"]: r.get("updated_at") for r in db.ticket_routing_settings.find({"category": {"$ne": CAT}})}
       and db.tickets.count_documents({"type_route": {"$ne": None}, "ticket_id": {"$nin": TICKETS}, "is_test": {"$ne": True}}) == n_real
       and db.ticket_categories.find_one({"category_id": CAT})["is_active"] is False
       and db.tickets.count_documents({"ticket_id": {"$in": TICKETS + MADE}, "status": {"$ne": "closed"}}) == 0)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)" + ("" if not FAILS else "\n" + "\n".join(FAILS)), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
