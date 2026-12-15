"""pt.650 — (1) a Supply Chain purchase: the SCM head approves it on the ticket with one tap → it is with Procurement (the first
person there gets it, the whole team is told, anyone in the team can take it over) → that person raises the purchase request;
nobody else can send an Inventory ticket to Procurement. (2) An item was handed over: IT records who received it when finishing
the ticket, or later on a ticket still waiting — the ticket closes only when that person confirms (never on IT's record alone);
Head Office tickets ask the person by name and then their manager. (3) A payment-mode correction the store sent back: 'Corrected
again' or 'Already correct — please confirm again', also on a ticket reopened after it had closed.
ONLY QA DATA: tickets TKT-QA650-* raised by QA accounts (same ids every run — replaced, left closed, never removed); the QA
stand-ins of the purchase rule in helpdesk_engine_settings {key: 'purchase_gate'} (left empty); the one purchase request the suite
raises is cancelled and re-numbered PR-QA650-n and the PR counter is put back; 9013's manager is put back. Real people are only read.
Run:  python3 /app/tests/t650_scm_gate_handover_confirm_again.py   (~1.5 min; alone)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, FAILS, ok, login = u.db, u.BASE, u.FAILS, u.ok, t5.login
API = BASE + "/api"
START = datetime.now(timezone.utc)
ADM, MGR, DIR, STF = "QA-ADMIN (TEST)", "QA-MANAGER (TEST)", "QA-DIRECTOR (TEST)", "QA-STAFF (TEST)"
G1, G2, H1, H2, H3, H4, H5, H6, P1, P2, P3 = (f"TKT-QA650-{x}" for x in ("G1", "G2", "H1", "H2", "H3", "H4", "H5", "H6", "PM1", "PM2", "PM3"))
TICKETS = [G1, G2, H1, H2, H3, H4, H5, H6, P1, P2, P3]
GATE = {"key": "purchase_gate"}
PIC = {"attachment_id": "qa650-pic", "filename": "HANDOVER-qa650.png", "content_type": "image/png", "size": 10}
PICS = [{"attachment_id": f"qa650-{w}", "filename": f"{w}.png", "content_type": "image/png", "size": 10} for w in ("before", "after")]


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


def tk(i):
    return db.tickets.find_one({"ticket_id": i}, {"_id": 0}) or {}


def acts(tid, action):
    return list(db.ticket_activity.find({"ticket_id": tid, "action": action, "created_at": {"$gte": START.replace(tzinfo=None)}}, {"_id": 0}))


def view(h, tid):
    return (J(requests.get(f"{API}/tickets/{tid}", headers=h, timeout=120)).get("ticket") or {})


def post(h, path, body=None, **params):
    return requests.post(API + path, headers=h, json=body if body is not None else {}, params=params or None, timeout=180)


def pr_counter():
    return (db.proc_counters.find_one({"key": f"PR-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0)


def seed():
    now = datetime.now(timezone.utc)
    was = (db.users.find_one({"employee_id": "9013"}, {"_id": 0, "manager_id": 1}) or {}).get("manager_id")
    if was not in ("017", "9011"):   # the suite puts '017' back — never over a value it does not know
        raise SystemExit(f"9013's manager is {was!r}, not '017' — not touching it; fix the suite first")
    db.helpdesk_engine_settings.update_one(GATE, {"$set": {"qa_approver_id": "9012", "qa_owner_id": "9011", "qa_team_ids": ["9011", "9001"]}}, upsert=True)
    db.tickets.update_many({"ticket_id": {"$in": TICKETS}}, {"$set": {"status": "closed"}})
    db.proc_requisitions.update_many({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "cancelled"}}, {"$set": {"status": "cancelled"}})
    inv = {"category": "inventory_general", "type_code": "INV006", "type_name": "New item requirement", "routed_to_department": "Inventory Department", "department": "Inventory Department",
           "store_id": "HO", "store_name": "HO", "pending_approval_by": None, "pending_approval_by_name": None, "approved_by": "9011", "approved_by_name": MGR, "approved_at": now, "qa": "t650"}
    it = {"category": "it_hardware", "type_code": "ITH001", "type_name": "Accessory request", "routed_to_department": "IT Department", "department": "IT Department", "pending_approval_by": None,
          "pending_approval_by_name": None, "qa": "t650", "created_by": "9012", "created_by_name": DIR, "assigned_to": "9011", "assigned_to_name": MGR, "attachments": [PIC]}
    waited = {"resolved_at": now - timedelta(days=7), "resolved_by": "9011", "resolved_by_name": MGR, "resolution_notes": "QA650 purchased a new charger",
              "confirm_mail_stages": {"first": (now - timedelta(days=7)).isoformat(), "escalate": (now - timedelta(days=1)).isoformat()}, "confirm_nudges": [{"n": 1}, {"n": 2}]}
    pm = {"invoice_no": "QA650-INV", "invoice_date": "2026-12-12", "invoice_date_ddmm": "12/12/2026", "amount": 100.0, "wrong_mode": "Other", "correct_mode": "Card", "reason": "QA650 test", "age_days": 0,
          "tier": "same_day", "tier_label": "Same day", "approver": {"employee_id": "9012", "name": DIR}, "approval_rule": "QA650", "owner": {"employee_id": "9011", "name": MGR}, "approved_at": now.isoformat(),
          "approved_by": "9012", "corrected": None, "finance_notified": []}
    done = {"by": "9011", "by_name": MGR, "at": (now - timedelta(days=2)).isoformat(), "at_ddmm": "13/12/2026 10:00", "note": "QA650 first correction"}
    pmt = {"category": "it_hardware", "type_code": "ITH017", "type_name": "Payment mode correction", "routed_to_department": "IT Department", "department": "IT Department", "pending_approval_by": None,
           "pending_approval_by_name": None, "qa": "t650", "assigned_to": "9011", "assigned_to_name": MGR, "fixed_owner": True, "attachments": PICS,
           "fix_photos": {"before": PICS[0], "after": PICS[1]}, "started_at": now, "started_by": "9011"}
    docs = [
        t5.ticket_doc(G1, "QA650 weighing scale 1200 g for SCM", "assigned", **inv, assigned_to="9012", assigned_to_name=DIR, assigned_at=now),
        t5.ticket_doc(G2, "QA650 stock boxes — raised by the approver", "assigned", **{**inv, "created_by": "9012", "created_by_name": DIR}, assigned_to="9012", assigned_to_name=DIR, assigned_at=now),
        t5.ticket_doc(H1, "QA650 phone charger", "in_progress", **it, store_id="HO", store_name="HO", started_at=now),
        t5.ticket_doc(H2, "QA650 keyboard", "in_progress", **it, started_at=now),
        t5.ticket_doc(H3, "QA650 charger — waited, escalated", "pending_confirmation", **it, **waited, store_id="HO", store_name="HO"),
        t5.ticket_doc(H4, "QA650 mouse — waited, escalated", "pending_confirmation", **it, **waited),
        t5.ticket_doc(H5, "QA650 Head Office request waiting for its requester", "pending_confirmation", **{**it, "created_by": "9013", "created_by_name": STF, "assigned_to": "9001", "assigned_to_name": ADM},
                      store_id="HO", store_name="HO", resolved_at=now - timedelta(hours=2), resolved_by="9001", resolved_by_name=ADM, resolution_notes="QA650 done", confirm_mail_stages={"first": now.isoformat()}),
        t5.ticket_doc(H6, "QA650 store request waiting for the store", "pending_confirmation", **{**it, "created_by": "9013", "created_by_name": STF, "assigned_to": "9001", "assigned_to_name": ADM},
                      resolved_at=now - timedelta(hours=2), resolved_by="9001", resolved_by_name=ADM, resolution_notes="QA650 done", confirm_mail_stages={"first": now.isoformat()}),
        t5.ticket_doc(P1, "QA650 payment-mode correction — closed, then reopened", "closed", **pmt, payment_correction={**pm, "corrected": done}, resolved_at=now - timedelta(days=2), resolved_by="9011",
                      resolved_by_name=MGR, closed_at=now - timedelta(days=1), store_confirmed=True, resolution_notes="Corrected in JewelStep"),
        t5.ticket_doc(P2, "QA650 payment-mode correction — reopened before the fix (as TKT-2026-00039)", "in_progress", **pmt, payment_correction={**pm, "corrected": done}, reopened_at=now - timedelta(hours=3),
                      reopened_by="9013", reopened_by_name=STF, reopen_count=1, reopen_history=[{"at": (now - timedelta(hours=3)).isoformat(), "by": "9013", "by_name": STF, "reason": "QA650 report still shows Other"}]),
        t5.ticket_doc(P3, "QA650 payment-mode correction — new", "in_progress", **pmt, payment_correction=pm),
    ]
    for d in docs:
        db.tickets.replace_one({"ticket_id": d["ticket_id"]}, {**d, "is_test": True}, upsert=True)   # as every ticket a QA account raises: never mails / fines a real person
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "9011"}})


def finish(c0):
    now = datetime.now(timezone.utc)
    db.tickets.update_many({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "closed"}}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})
    for n, pr in enumerate(db.proc_requisitions.find({"ticket_id": {"$in": TICKETS}, "number": {"$not": {"$regex": "^PR-QA650"}}}, {"_id": 0, "pr_id": 1}), 1):
        db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"status": "cancelled", "number": f"PR-QA650-{now.strftime('%m%d%H%M')}-{n}", "updated_at": now.isoformat()}})
    db.proc_requisitions.update_many({"ticket_id": {"$in": TICKETS}}, {"$set": {"status": "cancelled"}})
    if c0 is not None and pr_counter() == c0 + 1:   # put back only when nobody else took a number meanwhile
        db.proc_counters.update_one({"key": f"PR-{now.year}"}, {"$set": {"seq": c0}})
    db.helpdesk_engine_settings.update_one(GATE, {"$set": {"qa_approver_id": "", "qa_owner_id": "", "qa_team_ids": []}})
    db.users.update_one({"employee_id": "9013"}, {"$set": {"manager_id": "017"}})


# ───────────────────────── 1 · Supply Chain purchase: the rule for the real people (read only, made-up tickets) ─────────────────────────
async def gate_rule_part():
    from routes import procurement as P, ticket_purchase_gate as G, tickets as TK
    real = db.users.find_one({"is_test_account": {"$ne": True}, "is_active": {"$ne": False}, "role": "employee", "employee_id": {"$nin": ["006", "007", "019"]}}, {"_id": 0, "employee_id": 1})["employee_id"]
    base = {"ticket_id": "T-MADE-UP", "created_by": real, "status": "assigned", "assigned_to": "006"}
    ppl = await G.people({**base, "category": "inventory_general"})
    ok("the real rule: Vibin (006) approves a Supply Chain purchase — Mr. Javeed (007) on his behalf; it lands with Mansoor (019) first and the Procurement team of the Settings can take it over",
       ppl["approvers"] == ["006", "007"] and ppl["first"] == "019" and ppl["team"].count("019") == 1 and set(ppl["team"]) == ({str(x) for x in (db.proc_settings.find_one({"key": "main"}) or {}).get("procurement_ids") or []}
       - {x["employee_id"] for x in db.users.find({"is_active": False}, {"employee_id": 1})}) | {"019"}, ppl)
    res = {}
    for cat in ("inventory_general", "inventory_gold", "inventory_diamond"):
        t = {**base, "category": cat}
        res[cat] = [await G.can_approve(t, e) for e in ("006", "007", "019", "113", real)] + [await TK.can_send_to_procurement(t, e) for e in ("006", "007", "019")]
    ok("every Inventory ticket (general, gold, diamond): only Vibin / Mr. Javeed can approve the purchase — not Mansoor, not the IT head, not the person who asked; and before the approval NOBODY can "
       "raise the purchase request (not Vibin, not Mr. Javeed, not Mansoor)", all(v == [True, True, False, False, False, False, False, False] for v in res.values()), res)
    own = {**base, "category": "inventory_gold", "created_by": "006"}
    ok("a purchase Vibin asks for himself is not his to approve — Mr. Javeed approves it", await G.can_approve(own, "006") is False and await G.can_approve(own, "007") is True)
    appr = {**base, "category": "inventory_general", "status": "pending_procurement", "assigned_to": "019",
            "purchase_gate": {"approved": {"by": "006", "by_name": "VIBIN", "at": START.isoformat()}, "owner": {"employee_id": "019", "name": "MANSOOR"}}}
    other = next(x for x in ppl["team"] if x != "019")
    st = {e: await G.gate_state(appr, e) for e in ("019", other, "006", real)}
    ok("after the approval: Mansoor (who has it) raises the purchase request; another Procurement person can take it over but not raise it; Vibin and the others can do neither; it cannot be approved twice",
       st["019"]["can_raise"] is True and st["019"]["can_take_over"] is False and st[other]["can_take_over"] is True and st[other]["can_raise"] is False
       and not any(st[e][k] for e in ("006", real) for k in ("can_raise", "can_take_over", "can_approve")) and await TK.can_send_to_procurement(appr, "019") is True
       and await TK.can_send_to_procurement(appr, other) is False and await TK.can_send_to_procurement(appr, "006") is False and await TK.can_send_to_procurement(appr, "007") is False, st)
    with_pr = {**appr, "linked_pr": {"pr_id": "x", "number": "PR-X", "status": "pending_budget"}}
    back = {**appr, "linked_pr": {"pr_id": "x", "number": "PR-X", "status": "cancelled"}}
    ok("once the purchase request is raised nobody raises a second one or takes the ticket over; a cancelled / rejected request frees it for the person who has it",
       await TK.can_send_to_procurement(with_pr, "019") is False and await G.can_take_over(with_pr, other) is False and await TK.can_send_to_procurement(back, "019") is True)
    it = {**base, "category": "it_hardware", "assigned_to": "019", "hardware_decision": {"decision": "buy"}}
    mk = {**base, "category": "marketing", "assigned_to": "064"}
    ok("unchanged elsewhere: IT sends its own tickets to Procurement, Nithin (005) and Mr. Javeed the marketing ones — and those tickets have no purchase card",
       await TK.can_send_to_procurement(it, "019") is True and await TK.can_send_to_procurement(mk, "005") is True and await TK.can_send_to_procurement(mk, "007") is True
       and await TK.can_send_to_procurement(mk, "006") is False and await G.gate_state(it, "019") is None and await G.gate_state(mk, "005") is None)
    settings, heads = await P.get_settings(), {}
    pr = {"request_type": "purchase", "branch": "HO", "requested_by": {"employee_id": real}, "category_owner_ids": ["006"], "est_total": 100, "category_id": "gold_stock",
          "purchase_approved_by": {"employee_id": "006", "name": "VIBIN", "ticket": "TKT-X"}}
    s1, skip1, n1 = P._build_stages(pr, settings, heads)
    s2, _skip2, _n2 = P._build_stages({**pr, "purchase_approved_by": None}, settings, heads)
    ok("the purchase request does not ask Vibin a second time: its Category Head step is skipped with the reason ('… already approved this purchase on Helpdesk …') — without the ticket approval the step stays",
       "pending_category_head" not in s1 and "pending_category_head" in skip1 and any("VIBIN already approved this purchase on Helpdesk TKT-X" in x for x in n1) and "pending_category_head" in s2, (s1, n1, s2))


# ───────────────────────── 2 · Supply Chain purchase over HTTP (QA stand-ins: 9012 approves · 9011 first · 9011 + 9001 the team) ─────────────────────────
def gate_http_part(Ad, Mg, Di, St):
    body = {"description": "QA650 weighing scale 1200 g", "qty": 1, "est_unit_price": 100, "justification": "QA650"}
    v0 = {k: view(h, G1).get("purchase_gate_state") or {} for k, h in (("approver", Di), ("first", Mg), ("raiser", St))}
    ok("an open Inventory ticket shows who decides: the approver has 'Approve purchase', the others read that the purchase needs his approval — and nobody has 'Send to Procurement'",
       v0["approver"].get("can_approve") is True and v0["first"].get("can_approve") is False and v0["raiser"].get("can_approve") is False and v0["first"].get("approver_name") == DIR
       and not any(view(h, G1).get("can_send_to_procurement") for h in (Di, Mg, St, Ad)), v0)
    r = {"first": post(Mg, f"/purchase-gate/{G1}/approve", {"note": ""}), "raiser": post(St, f"/purchase-gate/{G1}/approve", {}), "admin": post(Ad, f"/purchase-gate/{G1}/approve", {}),
         "nobody": requests.post(f"{API}/purchase-gate/{G1}/approve", json={}, timeout=60), "send early": post(Mg, f"/tickets/{G1}/send-to-procurement", body),
         "take early": post(Mg, f"/purchase-gate/{G1}/take-over"), "own": post(Di, f"/purchase-gate/{G2}/approve", {}), "not inventory": post(Di, f"/purchase-gate/{H1}/approve", {})}
    ok("the server refuses everyone else: the Procurement person, the raiser and a Super Admin cannot approve (403), no sign-in (401), the approver's own request (403), a ticket that is not Inventory (400); "
       "before the approval the request cannot be raised ('… has to approve this purchase first') or taken over",
       {k: v.status_code for k, v in r.items()} == {"first": 403, "raiser": 403, "admin": 403, "nobody": 401, "send early": 403, "take early": 400, "own": 403, "not inventory": 400}
       and J(r["first"])["detail"] == f"Only {DIR} can approve a purchase for Supply Chain" and "has to approve this purchase first" in J(r["send early"])["detail"]
       and J(r["own"])["detail"] == "You cannot approve a purchase you asked for yourself" and tk(G1)["status"] == "assigned" and not tk(G1).get("purchase_gate"),
       {k: (v.status_code, J(v).get("detail")) for k, v in r.items()})
    a = post(Di, f"/purchase-gate/{G1}/approve", {"note": "QA650 needed for the new counter"})
    t = tk(G1)
    g = t.get("purchase_gate") or {}
    ok("ONE tap by the approver (with an optional note): the ticket is 'With Procurement', it is with the first Procurement person, the whole Procurement team is told, the raiser is told, and it is written in the activity",
       a.status_code == 200 and t["status"] == "pending_procurement" and g["approved"]["by"] == "9012" and g["approved"]["note"] == "QA650 needed for the new counter" and g["owner"]["employee_id"] == "9011"
       and g["owner"]["how"] == "first" and t["assigned_to"] == "9011" and sorted(x["employee_id"] for x in g.get("told") or []) == ["9001", "9011"] and len(acts(G1, "purchase_approved")) == 1
       and "with QA-MANAGER (TEST) first" in acts(G1, "purchase_approved")[0]["details"]
       and db.notifications.count_documents({"recipient_employee_id": {"$in": ["9011", "9001"]}, "notification_type": "ticket_purchase_approved", "reference_id": G1}) >= 2
       and db.notifications.count_documents({"recipient_employee_id": "9013", "notification_type": "ticket_procurement", "reference_id": G1}) >= 1, (a.status_code, J(a), g))
    again = post(Di, f"/purchase-gate/{G1}/approve", {})
    v1 = {k: view(h, G1) for k, h in (("first", Mg), ("other", Ad), ("approver", Di), ("raiser", St))}
    s1 = {k: v.get("purchase_gate_state") or {} for k, v in v1.items()}
    steps = {s["key"]: s for s in (v1["raiser"].get("timeline") or {}).get("steps") or []}
    ok("it cannot be approved twice (409); the person who has it gets 'Fill in item & price', the other Procurement person gets 'Take over', the approver and the raiser only read it; "
       "'Where is my request?' shows 'Purchase approved' and 'With Procurement' with the name",
       again.status_code == 409 and s1["first"]["can_raise"] is True and v1["first"]["can_send_to_procurement"] is True and s1["first"]["can_take_over"] is False
       and s1["other"]["can_take_over"] is True and s1["other"]["can_raise"] is False and v1["other"]["can_send_to_procurement"] is False
       and not any(s1[k][x] for k in ("approver", "raiser") for x in ("can_raise", "can_take_over", "can_approve"))
       and steps.get("purchase_approval", {}).get("state") == "done" and steps.get("procurement_desk", {}).get("state") == "current" and steps["procurement_desk"]["by"] == MGR, (again.status_code, s1, list(steps)))
    early = post(Ad, f"/tickets/{G1}/send-to-procurement", body)
    over = post(Ad, f"/purchase-gate/{G1}/take-over")
    t2 = tk(G1)
    ok("the other Procurement person cannot raise the request while someone else has the ticket ('… take it over first'); 'Take over' gives it to him and tells the person who had it",
       early.status_code == 403 and J(early)["detail"] == f"{MGR} has this ticket in Procurement — take it over first to raise the purchase request" and over.status_code == 200
       and t2["purchase_gate"]["owner"]["employee_id"] == "9001" and t2["purchase_gate"]["owner"]["how"] == "took_over" and t2["assigned_to"] == "9001" and len(acts(G1, "purchase_taken_over")) == 1
       and [x["employee_id"] for x in J(over).get("notified") or []] == ["9011"], (early.status_code, J(early), over.status_code, J(over)))
    r2 = {"same person": post(Ad, f"/purchase-gate/{G1}/take-over"), "raiser": post(St, f"/purchase-gate/{G1}/take-over"), "approver": post(Di, f"/purchase-gate/{G1}/take-over")}
    back = post(Mg, f"/purchase-gate/{G1}/take-over")
    ok("taking over is for the Procurement team only (the raiser and the approver: 403; twice by the same person: 409) — and it can be taken back",
       {k: v.status_code for k, v in r2.items()} == {"same person": 409, "raiser": 403, "approver": 403} and back.status_code == 200 and tk(G1)["purchase_gate"]["owner"]["employee_id"] == "9011",
       {k: (v.status_code, J(v).get("detail")) for k, v in r2.items()})
    c0 = pr_counter()
    send = post(Mg, f"/tickets/{G1}/send-to-procurement", body)
    pr = db.proc_requisitions.find_one({"ticket_id": G1, "status": {"$ne": "cancelled"}}, {"_id": 0}) or {}
    t3 = tk(G1)
    ok("the person who has it fills in the item and the price: the purchase request is raised for the person who asked, it carries who approved the purchase, and the ticket shows it",
       send.status_code == 200 and pr.get("requested_by", {}).get("employee_id") == "9013" and (pr.get("purchase_approved_by") or {}).get("employee_id") == "9012" and pr["lines"][0]["description"] == "QA650 weighing scale 1200 g"
       and any("approved this purchase on Helpdesk" in (h.get("note") or "") for h in pr.get("history") or []) and t3["status"] == "pending_procurement" and (t3.get("linked_pr") or {}).get("pr_id") == pr.get("pr_id"),
       (send.status_code, J(send), pr.get("status")))
    r3 = {"second request": post(Mg, f"/tickets/{G1}/send-to-procurement", body), "take over": post(Ad, f"/purchase-gate/{G1}/take-over")}
    ok("with the request raised: no second request and no take-over on the ticket (409 both)", {k: v.status_code for k, v in r3.items()} == {"second request": 409, "take over": 409},
       {k: (v.status_code, J(v).get("detail")) for k, v in r3.items()})
    return c0, pr


async def gate_back_part(pr):
    from routes import procurement as P
    if not pr:
        return
    db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"status": "cancelled"}})
    await P._sync_linked_ticket({**pr, "status": "cancelled"}, "cancelled", {"employee_id": "9001", "name": ADM}, "QA650 wrong item")
    t = tk(G1)
    ok("a cancelled request leaves the ticket with Procurement (not back with the approver): the same person can raise it again", t["status"] == "pending_procurement" and t["assigned_to"] == "9011"
       and t["linked_pr"]["status"] == "cancelled" and (view(login("9011"), G1).get("purchase_gate_state") or {}).get("can_raise") is True, (t["status"], t.get("linked_pr")))


# ───────────────────────── 3 · an item was handed over ─────────────────────────
def handover_part(Ad, Mg, Di, St):
    s0 = {k: view(h, H1).get("item_handover_state") for k, h in (("it", Mg), ("raiser", Di), ("other", St))}
    ok("an open ticket: the person handling it can record a hand-over (the requester received it · someone else received it) — the person who asked and a bystander cannot",
       (s0["it"] or {}).get("can_record") is True and s0["it"]["when"] == "finish" and s0["it"]["modes"] == ["requester", "receiver"] and s0["raiser"] is None and s0["other"] is None, s0)
    ok_body = {"to_id": "9013", "mode": "receiver", "photo": "qa650-pic", "note": "QA650 Type-C charger"}
    real = db.users.find_one({"is_test_account": {"$ne": True}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})["employee_id"]
    bad = {"raiser": post(Di, f"/item-handover/{H1}", ok_body), "bystander": post(St, f"/item-handover/{H1}", ok_body), "no photo": post(Mg, f"/item-handover/{H1}", {**ok_body, "photo": ""}),
           "not a picture of this ticket": post(Mg, f"/item-handover/{H1}", {**ok_body, "photo": "qa650-before"}), "to himself": post(Mg, f"/item-handover/{H1}", {**ok_body, "to_id": "9011"}),
           "nobody picked": post(Mg, f"/item-handover/{H1}", {**ok_body, "to_id": ""}), "real person on a test ticket": post(Mg, f"/item-handover/{H1}", {**ok_body, "to_id": real}),
           "what was it": post(Mg, f"/item-handover/{H1}", {**ok_body, "note": ""}), "unknown way": post(Mg, f"/item-handover/{H1}", {**ok_body, "mode": "later"}),
           "close without asking": post(Mg, f"/item-handover/{H1}", {**ok_body, "mode": "closed"}),
           "no sign-in": requests.post(f"{API}/item-handover/{H1}", json=ok_body, timeout=60)}
    ok("refused, nothing saved: the person who asked / a bystander (403), no photo, a picture that is not on this ticket, a hand-over to himself, nobody picked, a real person on a test ticket, no item named, "
       "an unknown way, 'close it without asking anyone' (400), no sign-in (401)", {k: v.status_code for k, v in bad.items()} == {"raiser": 403, "bystander": 403, "no photo": 400, "not a picture of this ticket": 400, "to himself": 400,
       "nobody picked": 400, "real person on a test ticket": 400, "what was it": 400, "unknown way": 400, "close without asking": 400, "no sign-in": 401} and not tk(H1).get("item_handover") and tk(H1)["status"] == "in_progress",
       {k: (v.status_code, J(v).get("detail")) for k, v in bad.items()})
    ppl = J(requests.get(f"{API}/item-handover/people", headers=Mg, params={"q": "QA-"}, timeout=60)).get("people") or []
    ok("the picker offers a test account only test accounts, never the person himself, and only name + ID", {p["employee_id"] for p in ppl} == {"9001", "9012", "9013"} and all(set(p) == {"employee_id", "name"} for p in ppl), ppl)
    rec = post(Mg, f"/item-handover/{H1}", ok_body)
    t = tk(H1)
    h = t.get("item_handover") or {}
    ok("'the receiver confirms': the hand-over (who, what, photo, by whom) is on the ticket, the ticket waits for confirmation, the receiver is told and the confirmation request starts",
       rec.status_code == 200 and t["status"] == "pending_confirmation" and h["to_id"] == "9013" and h["to_name"] == STF and h["mode"] == "receiver" and h["photo"]["attachment_id"] == "qa650-pic" and h["by"] == "9011"
       and t["resolution_notes"] == f"Handed to {STF}: QA650 Type-C charger" and len(acts(H1, "item_handed_over")) == 1 and bool((t.get("confirm_mail_stages") or {}).get("first"))
       and [x["employee_id"] for x in J(rec).get("notified") or []] == ["9013"] and J(rec)["message"] == "Qa-Staff is asked to confirm 'Received' — the ticket closes when they do", (rec.status_code, J(rec), h))
    v = {k: view(hd, H1) for k, hd in (("receiver", St), ("it", Mg), ("raiser", Di))}
    c = v["receiver"].get("confirmation") or {}
    last = ((v["receiver"].get("timeline") or {}).get("steps") or [{}])[-1]
    ok("the ticket names the person instead of 'the store': 'With QA-STAFF (TEST) — day 1 of 3', 'Handed over — awaiting Qa-Staff's confirmation'; the receiver has the Confirm buttons, the engineer never",
       c.get("person_may_confirm") is True and c.get("stage_label") == f"With {STF} — day 1 of 3" and c.get("person_name") == STF and c.get("received") is True and bool(c.get("note"))
       and last.get("label") == "Handed over — awaiting Qa-Staff's confirmation" and (v["it"].get("confirmation") or {}).get("person_may_confirm") is False
       and (v["receiver"].get("rating") or {}).get("prompt") == "confirm_and_rate", (c, last))
    eng = post(Mg, f"/tickets/{H1}/confirm")
    cf = post(St, f"/tickets/{H1}/confirm")
    ok("the engineer cannot confirm his own hand-over (403); the receiver confirms 'Yes, received' → the ticket closes", eng.status_code == 403 and cf.status_code == 200 and tk(H1)["status"] == "closed"
       and tk(H1)["store_confirmed_by"] == "9013", (eng.status_code, cf.status_code, J(cf)))
    # the requester confirms (as before) · then 'Not received'
    rq = post(Mg, f"/item-handover/{H2}", {"mode": "requester", "note": "QA650 keyboard", "to_id": "9013"})
    t2 = tk(H2)
    ok("'the requester confirms' needs no photo and always names the person who asked (whatever was picked)", rq.status_code == 200 and t2["status"] == "pending_confirmation"
       and t2["item_handover"]["to_id"] == "9012" and t2["item_handover"]["photo"] is None and view(Di, H2)["confirmation"].get("received") is True, (rq.status_code, J(rq)))
    nr = post(Di, f"/tickets/{H2}/reject-resolution", reason="QA650 nothing reached me")
    t2 = tk(H2)
    hist = t2.get("item_handover_history") or []
    ok("'Not received' sends it back to the engineer: the record moves to the history with who said so and why, and the hand-over can be recorded again",
       nr.status_code == 200 and t2["status"] == "in_progress" and t2["item_handover"] is None and len(hist) == 1 and hist[0]["not_received"]["by"] == "9012"
       and hist[0]["not_received"]["reason"] == "QA650 nothing reached me" and (view(Mg, H2).get("item_handover_state") or {}).get("can_record") is True, (nr.status_code, hist))
    # a ticket that already waits (escalated, as the charger TKT-2026-00041): closed on the record
    s3 = view(Mg, H3).get("item_handover_state") or {}
    c3 = view(Di, H3).get("confirmation") or {}
    wrong = post(Mg, f"/item-handover/{H3}", {"mode": "requester", "note": ""})
    ok("a ticket that already waits for confirmation (not confirmed for days, with Mr. Javeed): the engineer can still record who received it — that person is asked; asking the requester once more is not offered",
       s3.get("can_record") is True and s3["when"] == "after" and s3["modes"] == ["receiver"] and c3.get("escalated") is True and c3.get("stage") == "escalate" and wrong.status_code == 400
       and "already asked to confirm" in J(wrong)["detail"], (s3, c3.get("stage_label"), wrong.status_code))
    cl = post(Mg, f"/item-handover/{H3}", {"to_id": "9013", "mode": "closed", "photo": "qa650-pic", "note": "QA650 Type-C charger"})
    t3 = tk(H3)
    ok("there is no 'close on IT's record': on a waiting ticket too a hand-over cannot close the ticket by itself (400) — it keeps waiting and nothing is recorded",
       cl.status_code == 400 and J(cl)["detail"] == "Choose how the hand-over is confirmed" and t3["status"] == "pending_confirmation" and not t3.get("item_handover") and not acts(H3, "item_handed_over"),
       (cl.status_code, J(cl), t3["status"]))
    ro = view(St, H1).get("reopen") or {}
    rp = post(St, f"/tickets/{H1}/reopen", {"reason": "QA650 the charger given was the wrong type"})
    t1 = tk(H1)
    ok("after it closed the receiver can still reopen it (not only the person who asked): it is open with the engineer again and the hand-over record is kept in the history with the reason",
       ro.get("allowed") is True and rp.status_code == 200 and t1["status"] == "in_progress" and t1["item_handover"] is None
       and (t1.get("item_handover_history") or [{}])[-1]["not_received"]["reason"] == "QA650 the charger given was the wrong type" and (t1.get("item_handover_history") or [{}])[-1]["to_id"] == "9013",
       (ro, rp.status_code, J(rp)))
    # a ticket that already waits: the receiver is asked — the wait starts over
    before = tk(H4)
    rc = post(Mg, f"/item-handover/{H4}", {"to_id": "9013", "mode": "receiver", "photo": "qa650-pic", "note": ""})
    t4 = tk(H4)
    c4 = view(St, H4).get("confirmation") or {}
    ok("'the receiver confirms' on a waiting ticket: the named receiver is asked now and the wait starts over (a fresh first request, no longer 'only Mr. Javeed can confirm') — he confirms and it closes",
       rc.status_code == 200 and t4["status"] == "pending_confirmation" and list(t4["confirm_mail_stages"]) == ["first"] and t4["resolved_at"] > before["resolved_at"] and t4["confirm_nudges"] == []
       and c4.get("escalated") is False and c4.get("person_may_confirm") is True and post(St, f"/tickets/{H4}/confirm").status_code == 200 and tk(H4)["status"] == "closed", (rc.status_code, J(rc), c4))


def head_office_part(Ad, Mg, Di, St):
    v = {k: view(h, H5) for k, h in (("manager", Mg), ("requester", St))}
    c = v["manager"].get("confirmation") or {}
    last = ((v["requester"].get("timeline") or {}).get("steps") or [{}])[-1]
    ok("a Head Office ticket names the person who asked, not 'the store': 'With QA-STAFF (TEST) — day 1 of 3', then his manager, then Mr. Javeed — and no fine is mentioned",
       c.get("stage_label") == f"With {STF} — day 1 of 3" and c.get("by_person") is True and c.get("received") is False and c.get("note", "").startswith(f"{MGR} (Qa-Staff's manager) is asked from ")
       and "goes to Mr. Javeed" in c["note"] and "fined" not in c["note"] and last.get("label") == "Resolved — awaiting Qa-Staff's confirmation", (c, last))
    s = view(Mg, H6).get("confirmation") or {}
    ok("a store ticket is unchanged: 'With the store — day 1 of 3', and the requester's manager gets no Confirm buttons there",
       s.get("stage_label") == "With the store — day 1 of 3" and not s.get("by_person") and s.get("person_may_confirm") is False and "note" not in s, s)
    r = {"store ticket": post(Mg, f"/tickets/{H6}/confirm"), "head office": post(Mg, f"/tickets/{H5}/confirm")}
    ok("the requester's manager can confirm the Head Office ticket (it closes) — but not a store's ticket (403)", c.get("person_may_confirm") is True
       and {k: x.status_code for k, x in r.items()} == {"store ticket": 403, "head office": 200} and tk(H5)["status"] == "closed" and tk(H5)["store_confirmed_by"] == "9011" and tk(H6)["status"] == "pending_confirmation",
       {k: (x.status_code, J(x).get("detail")) for k, x in r.items()})


async def head_office_rule_part():
    from routes import ticket_item_handover as IH, ticket_store_confirm as SC
    boss = db.users.find_one({"employee_id": "9011"}, {"_id": 0, "employee_id": 1})
    ho = {"ticket_id": H5, "store_id": "HO", "created_by": "9013", "created_by_name": STF, "assigned_to": "9001", "resolved_by": "9001", "resolved_at": datetime.now(timezone.utc)}
    p = await IH.confirm_person(ho)
    eng = await IH.confirm_person({**ho, "assigned_to": "9011"})
    store = await IH.confirm_person({**ho, "store_id": "HAMDAN"})
    ok("who is asked: Head Office → the person who asked, then their manager — never a manager who did the work himself; a store ticket → the store as before",
       bool(boss) and p == {"by_person": True, "named": False, "employee_id": "9013", "name": STF, "manager_id": "9011", "manager_name": MGR} and eng["manager_id"] == "" and store["by_person"] is False, (p, eng, store))
    s = await SC.get_settings()
    info = await SC.ladder_info(ho, {**s, "no_confirm_fine_on": True, "no_confirm_from": "2000-01-01"}, 0)
    info2 = await SC.ladder_info({**ho, "store_id": "HAMDAN"}, {**s, "no_confirm_fine_on": True, "no_confirm_from": "2000-01-01"}, 0)
    ok("nobody is fined for a Head Office ticket (there is no store manager / store head) — a store ticket keeps its fine", info["fine"] == 0.0 and info2["fine"] == float(s["no_confirm_fine"]), (info, info2))
    html_p = SC._mail_html({**ho, "ticket_id": H5}, "https://x", "store", "first", {**info, "n": 1, "of": 3, "head_name": "", "person": STF, "received": True})
    html_s = SC._mail_html({**ho, "ticket_id": H5}, "https://x", "store", "first", {**info2, "n": 1, "of": 3, "head_name": "", "person": "", "received": False})
    ok("the e-mail speaks to the person and says what to confirm ('PLEASE CONFIRM YOU RECEIVED IT') — the store's e-mail is unchanged", f"<b>{STF}:</b>" in html_p and "PLEASE CONFIRM YOU RECEIVED IT" in html_p
       and "<b>Store team:</b>" in html_s and "PLEASE CONFIRM THIS TICKET IS FIXED" in html_s)


# ───────────────────────── 4 · a payment-mode correction the store sent back ─────────────────────────
def payment_part(Ad, Mg, Di, St):
    ro = post(St, f"/tickets/{P1}/reopen", {"reason": "QA650 day-end still shows Other"})
    t = tk(P1)
    tries = t["payment_correction"].get("attempts") or []
    ok("a payment-mode correction reopened AFTER it had closed is open for its owner again: 'Corrected in JewelStep' is cleared and the first try is kept with who reopened it and why",
       ro.status_code == 200 and t["status"] == "in_progress" and t["payment_correction"]["corrected"] is None and len(tries) == 1 and tries[0]["note"] == "QA650 first correction"
       and tries[0]["not_fixed"]["by"] == "9013" and tries[0]["not_fixed"]["reason"] == "QA650 day-end still shows Other", (ro.status_code, J(ro), tries))
    bad = {"the store": post(St, f"/payment-corrections/{P1}/confirm-again", {"note": "QA650 it is right"}), "no note": post(Mg, f"/payment-corrections/{P1}/confirm-again", {"note": " "}),
           "never sent back": post(Mg, f"/payment-corrections/{P3}/confirm-again", {"note": "QA650 it is right"}), "no sign-in": requests.post(f"{API}/payment-corrections/{P1}/confirm-again", json={"note": "QA650 x"}, timeout=60),
           "not a correction": post(Mg, f"/payment-corrections/{H2}/confirm-again", {"note": "QA650 it is right"})}
    ok("'Already correct — please confirm again' is the owner's only (the store: 403; no sign-in: 401), needs a note (400), and is only for a correction the store sent back (a new one: 400; another ticket: 404)",
       {k: v.status_code for k, v in bad.items()} == {"the store": 403, "no note": 400, "never sent back": 400, "no sign-in": 401, "not a correction": 404} and tk(P1)["status"] == "in_progress"
       and tk(P3)["payment_correction"]["corrected"] is None, {k: (v.status_code, J(v).get("detail")) for k, v in bad.items()})
    ca = post(Mg, f"/payment-corrections/{P1}/confirm-again", {"note": "QA650 bill shows Card since 13/12 — re-run the day-end report"})
    t = tk(P1)
    c = t["payment_correction"]["corrected"] or {}
    ok("the owner answers 'Already correct' with a note and NO new screenshots: the store is asked to confirm again (a fresh confirmation request), the earlier screenshots stay, both the try and the answer are kept",
       ca.status_code == 200 and t["status"] == "pending_confirmation" and c.get("already_correct") is True and c["note"].startswith("QA650 bill shows Card") and len(t["payment_correction"]["attempts"]) == 1
       and t["fix_photos"]["before"]["attachment_id"] == "qa650-before" and bool((t.get("confirm_mail_stages") or {}).get("first")) and len(acts(P1, "payment_confirm_again")) == 1
       and "already correct" in t["resolution_notes"] and sorted(x["employee_id"] for x in J(ca).get("notified") or []) == ["9012", "9013"], (ca.status_code, J(ca), c))
    nf = post(St, f"/tickets/{P1}/reject-resolution", reason="QA650 no, the bill itself is wrong")
    c2 = post(Mg, f"/payment-corrections/{P1}/complete", {"note": "QA650 corrected on the bill", "before_photo": "qa650-before", "after_photo": "qa650-after"})
    t = tk(P1)
    ok("the store says 'not fixed' again → the owner corrects it again with new screenshots → the store is asked again; every try stays on the ticket; the store confirms and it closes",
       nf.status_code == 200 and c2.status_code == 200 and t["status"] == "pending_confirmation" and len(t["payment_correction"]["attempts"]) == 2 and t["payment_correction"]["attempts"][1].get("already_correct") is True
       and t["payment_correction"]["corrected"]["note"] == "QA650 corrected on the bill" and post(St, f"/tickets/{P1}/confirm").status_code == 200 and tk(P1)["status"] == "closed", (nf.status_code, c2.status_code, J(c2)))
    # the case of the screenshot: reopened earlier, the card still said CORRECTED and offered nothing
    s2 = post(Mg, f"/payment-corrections/{P2}/confirm-again", {"note": "QA650 checked — it is Card in JewelStep"})
    t2 = tk(P2)
    tr2 = t2["payment_correction"].get("attempts") or []
    ok("a ticket reopened BEFORE this fix (still marked 'corrected' while open — the reported TKT-2026-00039): the owner can answer it now; the old correction becomes a try with who reopened it and why",
       s2.status_code == 200 and t2["status"] == "pending_confirmation" and len(tr2) == 1 and tr2[0]["note"] == "QA650 first correction" and tr2[0]["not_fixed"]["by"] == "9013"
       and tr2[0]["not_fixed"]["reason"] == "QA650 report still shows Other" and t2["payment_correction"]["corrected"]["already_correct"] is True, (s2.status_code, J(s2), tr2))
    post(St, f"/tickets/{P2}/reject-resolution", reason="QA650 still wrong")
    db.tickets.update_one({"ticket_id": P2}, {"$set": {"payment_correction.corrected": {"by": "9011", "by_name": MGR, "at": START.isoformat(), "note": "QA650 stale"}, "payment_correction.attempts": []}})
    c3 = post(Mg, f"/payment-corrections/{P2}/complete", {"note": "QA650 corrected again", "before_photo": "qa650-before", "after_photo": "qa650-after"})
    t2 = tk(P2)
    ok("the same for 'Corrected in JewelStep' on such a ticket: the old correction is kept as a try, the new one is recorded and the store is asked", c3.status_code == 200 and t2["status"] == "pending_confirmation"
       and [a["note"] for a in t2["payment_correction"]["attempts"]] == ["QA650 stale"] and t2["payment_correction"]["corrected"]["note"] == "QA650 corrected again", (c3.status_code, J(c3)))


async def main():
    seed()
    c0, pr = None, None
    try:
        Ad, Mg, Di, St = (login(x) for x in ("9001", "9011", "9012", "9013"))
        await gate_rule_part()
        c0, pr = gate_http_part(Ad, Mg, Di, St)
        await gate_back_part(pr)
        handover_part(Ad, Mg, Di, St)
        head_office_part(Ad, Mg, Di, St)
        await head_office_rule_part()
        payment_part(Ad, Mg, Di, St)
    finally:
        finish(c0)
    left = {"open tickets": db.tickets.count_documents({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "closed"}}), "open requests": db.proc_requisitions.count_documents({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "cancelled"}}),
            "stand-ins": (db.helpdesk_engine_settings.find_one(GATE) or {}).get("qa_approver_id"), "9013 manager": db.users.find_one({"employee_id": "9013"})["manager_id"],
            "real gates": db.tickets.count_documents({"purchase_gate": {"$exists": True}, "ticket_id": {"$nin": TICKETS}}), "real handovers": db.tickets.count_documents({"item_handover": {"$ne": None}, "ticket_id": {"$nin": TICKETS}})}
    ok("left behind: every QA ticket closed, the QA request cancelled and re-numbered, the PR counter put back, the stand-ins emptied, 9013's manager put back; no real ticket was touched",
       left == {"open tickets": 0, "open requests": 0, "stand-ins": "", "9013 manager": "017", "real gates": 0, "real handovers": 0} and (c0 is None or pr_counter() == c0), (left, c0, pr_counter()))
    print(("ALL PASSED" if not FAILS else f"{len(FAILS)} FAILED") + f" ({len(FAILS)} failed)")


if __name__ == "__main__":
    asyncio.run(main())
