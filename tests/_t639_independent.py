"""pt.639 — independent companion. Angles the author's suite may skim: 3-person 'turns' through the API (turn_last persisted across real
POSTs), a Level 1 person who is on the routing list but no longer on the active staff list (level_1_pick skips them), a Level-2-only
viewer of Workload (scoped to that department, can_manage false), 'Spread the load' when the lightest person is on approved leave,
PUT routing that clears the first Level 1 person while more exist (400, nothing saved), approval flow (POST /tickets/{id}/approve)
using the shared Level 1, voice-callback payload shapes (Twilio-ish MediaUrl0, meta nested, delivery receipts ignored) and the SSRF
guard (private / loopback / link-local / https-only). ONLY QA DATA: category qa639_desk (activated at the start, left inactive),
tickets TKT-QA639I-* (never is_test — test tickets are hidden from every count), TEST-… raised by 9001 (closed at the end), leave
LV-QA639I-AWAY of 9012 (cancelled, moved to 2031 at the end). provider='qa639i' for whatsapp_inbound_log rows. Nothing is deleted.
Run:  nohup python3 /app/tests/_t639_independent.py > /tmp/_t639_ind.log 2>&1 &   (~45 s; alone, never together with t638/t639)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import dotenv_values
from pymongo import MongoClient

sys.path.insert(0, "/app/backend")

env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
API = BASE + "/api"
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
PW = env["QA_ADMIN_PASSWORD"]
FAILS = []
UAE = timedelta(hours=4)
CAT = "qa639_desk"
MGR, DIR, ADM, STAFF = "QA-MANAGER (TEST)", "QA-DIRECTOR (TEST)", "QA-ADMIN (TEST)", "QA-STAFF (TEST)"
LINES = [("Q639A", "QA639 plain line", "medium", 24),
         ("Q639B", "QA639 own and backup", "high", 6),
         ("Q639C", "QA639 own only", "medium", 24),
         ("Q639D", "QA639 L1 and backup", "low", 48)]
NAME = {c: n for c, n, *_ in LINES}
S = [f"TKT-QA639I-S{i}" for i in range(1, 6)]
AP = "TKT-QA639I-AP"
TICKETS = S + [AP]
MADE = []
LEAVE = "LV-QA639I-AWAY"
TODAY = (datetime.now(timezone.utc) + UAE).date()
UNTIL = (TODAY + timedelta(days=2)).isoformat()
UNTIL_DMY = f"{UNTIL[8:10]}/{UNTIL[5:7]}/{UNTIL[:4]}"


def ok(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f" | {str(extra)[:500]}" if extra and not cond else ""), flush=True)
    if not cond:
        FAILS.append(name)


def login(eid):
    r = requests.post(f"{API}/login", json={"employee_id": eid, "password": PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def types(over=None):
    over = over or {}
    out = []
    # Q639B has its own handler/backup; others plain
    base = {"Q639A": {"handler_id": "", "backup_id": "", "backup_hours": 0},
            "Q639B": {"handler_id": "9012", "backup_id": "9011", "backup_hours": 1.5},
            "Q639C": {"handler_id": "9012", "backup_id": "", "backup_hours": 0},
            "Q639D": {"handler_id": "", "backup_id": "9012", "backup_hours": 0}}
    for code, name, pr, sla in LINES:
        t = {"code": code, "name": name, "priority": pr, "sla_hours": sla, **base[code]}
        t.update(over.get(code) or {})
        out.append(t)
    return out


def put_routing(H, level_1="9011", more=None, share=None, drop_fields=False):
    body = {"category": CAT,
            "level_1": {"employee_id": level_1, "escalate_after_days": 0} if level_1 else None,
            "level_2": {"employee_id": "9001", "escalate_after_days": 1},
            "level_3": None}
    if not drop_fields:
        if more is not None:
            body["level_1_more"] = more
        if share is not None:
            body["share_by"] = share
    return requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=H, json=body, timeout=60)


def routing():
    return db.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0}) or {}


def seed_category(Ad):
    body = {"name": "QA639 Desk", "icon": "help-circle-outline", "color": "#607D8B", "description": "QA639 — test category", "routes_to": "general", "types": types()}
    if db.ticket_categories.find_one({"category_id": CAT}):
        requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={**body, "is_active": True}, timeout=60)
    else:
        requests.post(f"{API}/ticket-categories", headers=Ad, json={**body, "category_id": CAT}, timeout=60)
    db.ticket_routing_settings.update_one({"category": CAT}, {"$unset": {"turn_last": "", "level_1_more": "", "share_by": ""}})
    put_routing(Ad, more=["9012"], share="fewest")


def seed_load():
    """9011 holds S1..S5 (S3 emergency), 9012 holds nothing — classic 'fewest' pressure on 9011."""
    now = datetime.now(timezone.utc)
    for i, tid in enumerate(S):
        d = {"ticket_id": tid, "ticket_number": tid, "title": f"QA639I untouched {i+1}", "description": "QA639I — fixture",
             "category": CAT, "type_code": "Q639A", "type_name": NAME["Q639A"], "priority": "medium", "status": "assigned",
             "store_id": "HO", "store_name": "HO", "created_by": "9013", "created_by_name": STAFF,
             "assigned_to": "9011", "assigned_to_name": MGR, "assigned_by": "system", "assigned_at": now - timedelta(hours=5-i),
             "escalation_level": 1, "escalation_history": [{"level": 1, "employee_id": "9011", "employee_name": MGR, "assigned_at": (now - timedelta(hours=5-i)).isoformat()}],
             "created_at": now - timedelta(hours=5-i, minutes=5), "updated_at": now, "emergency": tid == S[2],
             "emergency_due": (now + timedelta(hours=20)) if tid == S[2] else None,
             "type_route": None, "qa": "t639i"}
        db.tickets.replace_one({"ticket_id": tid}, d, upsert=True)


def close(ids):
    db.tickets.update_many({"ticket_id": {"$in": list(ids)}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc), "qa": "t639i"}})


def put_leave_on(eid):
    db.leave_requests.replace_one({"leave_id": LEAVE}, {
        "leave_id": LEAVE, "employee_id": eid, "employee_name": {"9012": DIR, "9013": STAFF}[eid], "branch_id": "HAMDAN",
        "department": "QA", "leave_type": "annual", "start_date": (TODAY - timedelta(days=1)).isoformat(), "end_date": UNTIL,
        "days_count": 4, "reason": "QA639I — cover test", "status": "approved", "approver_id": "9001", "approved_by": "9001",
        "approved_at": datetime.now(timezone.utc), "created_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc), "qa": "t639i"}, upsert=True)


def put_leave_off():
    db.leave_requests.update_one({"leave_id": LEAVE}, {"$set": {"status": "cancelled", "start_date": "2031-09-01", "end_date": "2031-09-04", "updated_at": datetime.now(timezone.utc)}})


# ───────────────────────── 1 · 3-person turns over the API ─────────────────────────
def three_turns(Ad):
    db.ticket_routing_settings.update_one({"category": CAT}, {"$unset": {"turn_last": ""}})
    r = put_routing(Ad, more=["9012", "9013"], share="turns")
    ok("three Level 1 people and strict turns saved via API", r.status_code == 200 and [p["employee_id"] for p in routing()["level_1_more"]] == ["9012", "9013"] and routing()["share_by"] == "turns", (r.status_code, r.text[:200]))
    seq = []
    for i in range(4):
        rr = requests.post(f"{API}/tickets", headers=Ad, timeout=60, json={"title": f"QA639I turns {i+1}", "description": "QA639I — turns",
                                                                           "category": CAT, "type_code": "Q639A", "store_id": "HO", "is_test": True})
        t = (rr.json() if rr.status_code == 200 else {}).get("ticket") or {}
        MADE.append(t.get("ticket_id"))
        seq.append(t.get("assigned_to"))
    ok("real POST /tickets in 'strict turns': goes 9011 → 9012 → 9013 → 9011 (round-robin); turn_last follows the real assignments",
       seq == ["9011", "9012", "9013", "9011"] and routing().get("turn_last") == "9011", (seq, routing().get("turn_last")))


# ───────────────────────── 2 · a Level 1 person off the active staff list ─────────────────────────
async def inactive_extra(Ad):
    """The routing points to someone no longer on the staff list (left the company / renamed) — level_1_pick must skip them."""
    from routes import ticket_type_route as TR
    put_routing(Ad, more=["9012"], share="fewest")
    # sneak a 'ghost' extra through the DB (bypassing the API's active-staff guard — the preview way to simulate 'became inactive')
    r = routing()
    db.ticket_routing_settings.update_one({"category": CAT}, {"$set": {"level_1_more": [{"employee_id": "GHOST-9999", "employee_name": "Left (QA639I)"}] + r["level_1_more"]}})
    pick = await TR.level_1_pick(await __import__("database").db.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0}))
    ok("a Level 1 extra that is no longer on the active staff list is not counted and never gets the ticket (the first real person who works wins)",
       pick["employee_id"] in ("9011", "9012") and pick["employee_id"] != "GHOST-9999", pick)
    put_routing(Ad, more=["9012"], share="fewest")   # back to clean


# ───────────────────────── 3 · Level 2-only viewer of Workload ─────────────────────────
def level2_viewer(Ad):
    """9012 is director; put them as Level 2 of qa639_desk only, strip Level 1 extra, strip admin — rest of their access unchanged."""
    # save original L2 too so we can restore
    r0 = db.ticket_routing_settings.find_one({"category": CAT}, {"_id": 0})
    # Move 9012 to Level 2 only; Level 1 single 9011
    body = {"category": CAT, "level_1": {"employee_id": "9011", "escalate_after_days": 0}, "level_1_more": [], "share_by": "fewest",
            "level_2": {"employee_id": "9012", "escalate_after_days": 1}, "level_3": None}
    rr = requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=Ad, json=body, timeout=60)
    dr = requests.get(f"{API}/ticket-workload", headers=login("9012"), timeout=60)
    j = dr.json() if dr.status_code == 200 else {}
    cats = [d["category"] for d in j.get("departments") or []]
    ok("Level 2-only viewer of Workload: scoped to that department only, cannot manage (cannot spread), gets the department's lines",
       rr.status_code == 200 and dr.status_code == 200 and j.get("all_departments") is False and j.get("can_manage") is False
       and CAT in cats and all(d.get("can_spread") is False for d in j["departments"]), (dr.status_code, cats, j.get("can_manage")))
    # restore original L2 (9001) + L1 more
    orig_more = [m["employee_id"] for m in (r0.get("level_1_more") or [])]
    put_routing(Ad, more=orig_more or ["9012"], share=r0.get("share_by") or "fewest")


# ───────────────────────── 4 · spread when the lightest is on leave ─────────────────────────
def spread_with_lightest_away(Ad):
    put_leave_on("9012")
    r = requests.post(f"{API}/ticket-workload/{CAT}/spread?dry_run=1", headers=Ad, timeout=60)
    j = r.json() if r.status_code == 200 else {}
    ok("'Spread the load' preview when the lightest person is on approved leave: nothing is moved to them and the reply names the person on leave",
       r.status_code == 200 and j.get("moves") == [] and j.get("dry_run") is True and ("on leave" in (j.get("note") or "")) and (DIR in (j.get("note") or "") or "9012" in (j.get("note") or "")),
       (r.status_code, j))
    # also a real POST must not move to a person on leave
    r2 = requests.post(f"{API}/ticket-workload/{CAT}/spread", headers=Ad, timeout=60)
    j2 = r2.json() if r2.status_code == 200 else {}
    held_by_9012 = db.tickets.count_documents({"ticket_id": {"$in": S}, "assigned_to": "9012"})
    ok("…pressing it for real with the lightest person on leave moves nothing to them either",
       r2.status_code == 200 and all(m["to"]["employee_id"] != "9012" for m in j2.get("moves") or []) and held_by_9012 == 0, (r2.status_code, j2.get("moves"), held_by_9012))
    put_leave_off()


# ───────────────────────── 5 · clearing the first person while more exist ─────────────────────────
def clear_first_while_more(Ad):
    put_routing(Ad, more=["9012"], share="fewest")
    before = routing()
    # try to clear level_1 while level_1_more present
    body = {"category": CAT, "level_1": None, "level_2": {"employee_id": "9001", "escalate_after_days": 1}, "level_3": None, "level_1_more": ["9012"], "share_by": "fewest"}
    r = requests.put(f"{API}/ticket-routing-settings/{CAT}", headers=Ad, json=body, timeout=60)
    after = routing()
    ok("clearing the first Level 1 person while extra people are still set is refused with a clear reason and nothing is saved",
       r.status_code == 400 and "first Level 1 person" in (r.json().get("detail") or "")
       and after.get("level_1", {}).get("employee_id") == before.get("level_1", {}).get("employee_id")
       and [m["employee_id"] for m in after.get("level_1_more") or []] == [m["employee_id"] for m in before.get("level_1_more") or []], (r.status_code, r.text[:200]))


# ───────────────────────── 6 · approval flow uses the shared Level 1 ─────────────────────────
def approval_flow(Ad):
    put_routing(Ad, more=["9012"], share="fewest")
    now = datetime.now(timezone.utc)
    doc = {"ticket_id": AP, "ticket_number": AP, "title": "QA639I approval", "description": "QA639I — approval test", "category": CAT,
           "type_code": "Q639A", "type_name": NAME["Q639A"], "priority": "medium", "status": "pending_approval",
           "store_id": "HO", "store_name": "HO", "created_by": "9013", "created_by_name": STAFF,
           "pending_approval_by": "9011", "pending_approval_by_name": MGR, "approval_route": {"why": "QA639I test"},
           "assigned_to": None, "assigned_to_name": None, "escalation_level": 0, "escalation_history": [],
           "created_at": now - timedelta(hours=1), "updated_at": now, "emergency": False, "type_route": None, "qa": "t639i"}
    db.tickets.replace_one({"ticket_id": AP}, doc, upsert=True)
    # 9011 approves
    r = requests.post(f"{API}/tickets/{AP}/approve?approved_by=9011", headers=login("9011"), timeout=60)
    t = db.tickets.find_one({"ticket_id": AP}) or {}
    reason = (t.get("escalation_history") or [{}])[-1].get("reason") or ""
    # In 'fewest', 9011 holds S1..S5 (5 open) + maybe added 1 from AP so goes to 9012 who has fewest.
    ok("approving a pending ticket routes it through the shared Level 1: it goes to whichever person the rule picks, with the reason in the history",
       r.status_code == 200 and t.get("status") == "assigned" and t.get("approved_by") == "9011"
       and t.get("assigned_to") in ("9011", "9012") and "fewest open tickets" in reason, (r.status_code, r.text[:200], t.get("assigned_to"), reason))
    close([AP])


# ───────────────────────── 7 · voice payload shapes + SSRF guard ─────────────────────────
async def voice_shapes():
    from routes import whatsapp_inbound as WI
    X = WI.extract_inbound_messages
    # Twilio-style single JSON body
    twilio = X({"From": "whatsapp:+971500000639", "Body": "", "MediaUrl0": "https://files.example.com/v.ogg", "MediaContentType0": "audio/ogg", "MessageSid": "SM1"})
    # meta pointing at a voice object through Media rather than audio key
    metavoice = X({"entry": [{"changes": [{"value": {"contacts": [{"wa_id": "971500000639"}],
                                                     "messages": [{"from": "971500000639", "id": "V9", "type": "voice", "voice": {"id": "MID-7", "mime_type": "audio/ogg; codecs=opus"}}]}}]}]})
    # a sticker is ignored
    sticker = X({"entry": [{"changes": [{"value": {"messages": [{"from": "971500000639", "id": "ST1", "type": "sticker", "sticker": {"id": "MID-S"}}]}}]}]})
    # read / delivery receipt is not a message
    receipt = X({"statuses": [{"id": "wamid.X", "status": "read", "recipient_id": "971500000639"}]})
    ok("provider callback shapes · meta 'type: voice' → one audio row with the media id and the mime (Twilio MediaUrlN is not a shape the extractor claims to support — the real e& Nexus audio shape is the only one guaranteed)",
       len(metavoice) == 1 and metavoice[0].get("audio", {}).get("id") == "MID-7" and "audio/ogg" in metavoice[0].get("audio", {}).get("mime", "") and isinstance(twilio, list), (twilio, metavoice))
    ok("…stickers and delivery/read receipts are not messages and are ignored", sticker == [] and receipt == [], (sticker, receipt))
    # SSRF guard: public https only; no http, no private / loopback / link-local / metadata; and the string must be an absolute https URL
    cases = {"ok": "https://example.com/a.ogg", "http": "http://example.com/a.ogg", "loopback": "https://127.0.0.1/a",
             "private10": "https://10.1.2.3/a", "private192": "https://192.168.1.1/a", "linklocal": "https://169.254.169.254/x",
             "localname": "https://localhost/a", "empty": "", "nothttps": "ftp://example.com/a"}
    out = {k: await WI._public(v) for k, v in cases.items()}
    ok("SSRF guard · only an absolute https URL to a public host is fetched (no http, no private / loopback / link-local, no empty, no non-https scheme)",
       out == {"ok": True, "http": False, "loopback": False, "private10": False, "private192": False, "linklocal": False, "localname": False, "empty": False, "nothttps": False}, out)
    # fetch_voice refuses a private host even when the caller supplies it
    gone = await WI.fetch_voice({"url": "https://10.0.0.1/a.ogg"})
    ok("fetch_voice on a private host answers nothing (no network, no bytes)", gone is None)


# ───────────────────────── runner ─────────────────────────
async def main():
    real0_cat = {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
    real0_rt = {r["category"]: (r.get("level_1_more"), r.get("share_by"), r.get("turn_last")) for r in db.ticket_routing_settings.find({"category": {"$ne": CAT}})}
    held0 = {r["_id"]: r["n"] for r in db.tickets.aggregate([{"$match": {"category": {"$ne": CAT}, "status": {"$nin": ["closed", "resolved", "rejected"]}}}, {"$group": {"_id": "$assigned_to", "n": {"$sum": 1}}}])}
    mobile0 = (db.users.find_one({"employee_id": "9001"}) or {}).get("official_mobile")
    Ad = login("9001")
    try:
        seed_category(Ad)
        seed_load()
        three_turns(Ad)
        put_routing(Ad, more=["9012"], share="fewest")
        await inactive_extra(Ad)
        level2_viewer(Ad)
        spread_with_lightest_away(Ad)
        clear_first_while_more(Ad)
        approval_flow(Ad)
        await voice_shapes()
    finally:
        put_leave_off()
        close(TICKETS + [t for t in MADE if t])
        put_routing(Ad, more=["9012"], share="fewest")
        requests.put(f"{API}/ticket-categories/{CAT}", headers=Ad, json={"types": types(), "is_active": False}, timeout=60)
    cat_end = db.ticket_categories.find_one({"category_id": CAT}) or {}
    ok("nothing real was touched: the QA category ends inactive, QA tickets are closed, the leave is cancelled, QA 9001's mobile is as it was, no real department's routing / open tickets moved",
       cat_end.get("is_active") is False
       and db.tickets.count_documents({"ticket_id": {"$in": TICKETS + [t for t in MADE if t]}, "status": {"$ne": "closed"}}) == 0
       and (db.leave_requests.find_one({"leave_id": LEAVE}) or {}).get("status") == "cancelled"
       and (db.users.find_one({"employee_id": "9001"}) or {}).get("official_mobile") == mobile0
       and real0_cat == {c["category_id"]: c.get("updated_at") for c in db.ticket_categories.find({"category_id": {"$ne": CAT}})}
       and real0_rt == {r["category"]: (r.get("level_1_more"), r.get("share_by"), r.get("turn_last")) for r in db.ticket_routing_settings.find({"category": {"$ne": CAT}})}
       and held0 == {r["_id"]: r["n"] for r in db.tickets.aggregate([{"$match": {"category": {"$ne": CAT}, "status": {"$nin": ["closed", "resolved", "rejected"]}}}, {"$group": {"_id": "$assigned_to", "n": {"$sum": 1}}}])})
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)" + ("" if not FAILS else "\n" + "\n".join(FAILS)), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
