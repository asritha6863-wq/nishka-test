"""pt.624 — "Hand over" a purchase request to another person (the request + its PO move into their name; they get the reminders,
ask for the payment and confirm the goods; the giver keeps following it). Who may: the person it is under, or an admin.
QA only: four seeded requests PR-QA624-A (PO issued) / -B (draft) / -C (cancelled) / -D (waiting for approval) of QA-MANAGER 9011, handed between the QA
accounts 9001 (Super Admin) / 9011 / 9012; 9013 has no Procurement. NOTHING IS DELETED — the seed is put back to its start at
every run and left cancelled at the end. No real request is written to: the owner's own case (PR-2026-0149 → Sinan) is checked
on in-memory copies only, and the rules that protect real requests are checked as plain functions.
Run:  nohup python3 /app/tests/t624_hand_over.py > /tmp/t624.log 2>&1 &   (~2 min)."""
import asyncio
import copy
import sys
import time
from datetime import datetime, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/624_", u.ok
API = BASE + "/api/procurement"
START = datetime.now(timezone.utc).isoformat()
START_DT = datetime.now(timezone.utc).replace(tzinfo=None)   # notifications keep a date, the rest ISO text
A, B, C, D, PO = "qa624-pr-a", "qa624-pr-b", "qa624-pr-c", "qa624-pr-d", "qa624-po-a"
MGR, DIR, ADM = {"employee_id": "9011", "name": "QA-MANAGER (TEST)"}, {"employee_id": "9012", "name": "QA-DIRECTOR (TEST)"}, {"employee_id": "9001", "name": "QA-ADMIN (TEST)"}
REAL_PR = "PR-2026-0149"


def login(eid):
    r = requests.post(BASE + "/api/login", json={"employee_id": eid, "password": u.PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def seed():
    """The four QA requests, back at their start (same ids every run — replaced, never removed)."""
    now = datetime.now(timezone.utc).isoformat()
    line = {"line_id": "qa624l1", "item_id": None, "description": "QA624 display tray", "brand": "", "model": "", "qty": 2.0, "unit": "pcs", "est_unit_price": 150.0, "est_total": 300.0}
    base = {"branch": "QA624 STORE", "category_id": None, "category_name": "", "request_type": "purchase", "requested_by": MGR, "created_by": MGR, "department": "QA", "for_department": "",
            "lines": [line], "est_total": 315.0, "currency": "AED", "priority": "normal", "justification": "QA624 hand-over test", "attachments": [], "stages": [], "approvals": [],
            "history": [{"at": now, "by": MGR, "action": "created", "note": ""}], "created_at": now, "updated_at": now, "qa": "t624"}
    docs = [{**base, "pr_id": A, "number": "PR-QA624-A", "status": "po_created", "po_id": PO, "po_number": "PO-QA624-A",
             "approvals": [{"stage": "pending_category_head", "action": "approved", "by": DIR, "at": now}]},
            {**base, "pr_id": B, "number": "PR-QA624-B", "status": "draft"},
            {**base, "pr_id": C, "number": "PR-QA624-C", "status": "cancelled"},
            {**base, "pr_id": D, "number": "PR-QA624-D", "status": "pending_category_head", "stages": ["pending_category_head", "pending_finance"], "category_owner_ids": ["9012"]}]
    for d in docs:
        db.proc_requisitions.replace_one({"pr_id": d["pr_id"]}, d, upsert=True)
    sup = {"name": "QA624 Supplier", "code": "SUP-QA624", "contact_person": "QA Contact", "phone": "971500009624", "email": "qa624-supplier@example.com", "address": "QA street",
           "website": "", "trn": "", "payment_terms": "30 days"}
    pol = {"line_id": "qa624l1", "item_id": None, "description": "QA624 display tray", "brand": "", "model": "", "qty": 2.0, "unit": "pcs", "unit_price": 150.0, "total": 300.0,
           "received_qty": 0.0, "rejected_qty": 0.0, "invoiced_qty": 0.0}
    db.proc_purchase_orders.replace_one({"po_id": PO}, {
        "po_id": PO, "number": "PO-QA624-A", "pr_id": A, "pr_number": "PR-QA624-A", "supplier_id": "qa624", "supplier": sup, "branch": "QA624 STORE", "requested_by": MGR, "created_by": MGR,
        "issued_by": MGR, "subtotal": 300.0, "vat_pct": 5.0, "vat_amount": 15.0, "total": 315.0, "currency": "AED", "payment_terms": "30 days", "status": "issued", "created_at": now,
        "issued_at": now, "lines": [pol], "history": [], "version": 0, "approval": {"status": "approved", "steps": [], "current": None, "round": 1}, "qa": "t624"}, upsert=True)


def pr_doc(i):
    return db.proc_requisitions.find_one({"pr_id": i}, {"_id": 0})


def get(h, i):
    return requests.get(f"{API}/requisitions/{i}", headers=h, timeout=120)


def hand(h, i, to, note=""):
    return requests.post(f"{API}/requisitions/{i}/hand-over", headers=h, json={"to_id": to, "note": note}, timeout=120)


def bells(eid, kind, ref):
    return list(db.notifications.find({"recipient_employee_id": eid, "notification_type": kind, "reference_id": ref, "created_at": {"$gte": START_DT}}, {"_id": 0}))


# ───────────────────────── 1 · the rules, as plain functions (nothing is written) ─────────────────────────
async def rules_part():
    from routes import procurement as P
    from routes import procurement_handover as H
    from helpers.permissions import verify_permission
    admin, staff = {"admin": True}, {"admin": False}
    pr = {"number": "PR-X", "status": "po_created", "requested_by": {"employee_id": "100", "name": "OWNER"}}
    me, other = {"employee_id": "100", "name": "OWNER"}, {"employee_id": "200", "name": "SOMEONE"}
    tgt = {"employee_id": "300", "name": "TARGET"}

    def r(p=pr, actor=me, caps=staff, target=tgt, prev_test=False, actor_test=False, can_open=True):
        return H.refusal(p, actor, caps, target, prev_test, actor_test, can_open)
    ok("rule: the person it is under may hand it over, and so may an admin; anybody else may not (403)", r() is None and r(actor=other, caps=admin) is None and r(actor=other)[0] == 403
       and H.can_hand_over(pr, me, staff) and H.can_hand_over(pr, other, admin) and not H.can_hand_over(pr, other, staff), (r(), r(actor=other)))
    done = [r(p={**pr, "status": s}, actor=other, caps=admin) for s in ("closed", "cancelled", "rejected", "issued")]
    ok("rule: a closed / cancelled / rejected / issued request cannot be handed over — not even by an admin (400)", all(x and x[0] == 400 and "can no longer be handed over" in x[1] for x in done)
       and not H.can_hand_over({**pr, "status": "closed"}, other, admin) and all(r(p={**pr, "status": s}) is None for s in ("draft", "pending_finance", "approved", "goods_received", "invoice_submitted")), done)
    ok("rule: nobody picked / the same person / somebody without Procurement are refused (400) with the reason", r(target=None) == (400, "Pick an active employee to hand this over to")
       and r(target={"employee_id": "100", "name": "OWNER"}) == (400, "It is already under OWNER")
       and r(can_open=False) == (400, "TARGET does not have Procurement — turn it on for them in Permission Center first"), (r(target=None), r(can_open=False)))
    ok("rule: test and real never mix — a test account cannot move a real request (403, even as admin); a test request goes only to a test account, a real one never to a test account (400)",
       r(actor=other, caps=admin, actor_test=True) == (403, "A test account can only hand over test requests")
       and r(prev_test=True) == (400, "A test request can only go to a test account") and r(target={**tgt, "is_test_account": True}) == (400, "A real request cannot go to a test account")
       and r(prev_test=True, actor_test=True, target={**tgt, "is_test_account": True}) is None, (r(actor=other, caps=admin, actor_test=True), r(prev_test=True)))
    wait = H.refusal({**pr, "status": "pending_finance"}, other, admin, tgt, False, False, True, True)
    ok("rule: while it waits for approval it cannot go to one of its own approvers — not even through an admin (400)",
       wait == (400, "TARGET is one of this request's approvers — it cannot go to them while it is waiting for approval"), wait)
    po = {"number": "PO-9", "status": "issued", "supplier": {"name": "ACME"}}
    steps = {s: H.next_step({"status": s}, None) for s in ("draft", "pending_finance", "approved", "goods_received", "invoice_submitted")}
    ok("the note to the new person says what is next: draft → submit · waiting → which step · PO issued → ask for the payment and confirm the goods · received → send the invoice",
       "submit it for approval" in steps["draft"] and "waiting for approval (" in steps["pending_finance"] and "purchase order comes next" in steps["approved"]
       and H.next_step({"status": "po_created"}, po) == "PO-9 to ACME is issued. From now on you ask Accounts for the payment (open the PO → Ask for payment) and confirm the goods on the request when they arrive."
       and "confirm the service on the request once it is done" in H.next_step({"status": "po_created", "supply_kind": "service"}, po)
       and "once it is issued" in H.next_step({"status": "po_created"}, {**po, "status": "draft"}) and "submit the supplier's invoice" in steps["goods_received"]
       and "with Accounts" in steps["invoice_submitted"], steps)

    # the owner's own case, on copies in memory: PR-2026-0149 raised by 007, to go to Sinan (016) who sees only his own requests
    real, sinan = db.proc_requisitions.find_one({"number": REAL_PR}, {"_id": 0}), db.users.find_one({"employee_id": "016"}, {"_id": 0, "employee_id": 1, "role": 1, "name": 1, "department": 1})
    boss = db.users.find_one({"employee_id": "007"}, {"_id": 0, "employee_id": 1, "role": 1, "name": 1, "department": 1})
    if not (real and sinan and boss and real["requested_by"]["employee_id"] == "007"):
        ok(f"{REAL_PR} (007 → Sinan) is in this copy of the data to check the owner's case", False, real and real.get("requested_by"))
        return
    s_actor, _settings, s_caps = await P.scoped_actor(dict(sinan))
    b_actor, _settings, b_caps = await P.scoped_actor(dict(boss))
    rpo = db.proc_purchase_orders.find_one({"po_id": real["po_id"]}, {"_id": 0, "history": 0})
    sees0, own_only = P._sees_pr(real, s_actor, s_caps, [], None), bool((s_actor.get("_vis") or {}).get("own_only"))
    allowed = H.refusal(real, b_actor, b_caps, {**sinan, "is_test_account": False}, False, False, await verify_permission("016", "procurement", "view"))
    moved, mpo = copy.deepcopy(real), copy.deepcopy(rpo)
    moved["requested_by"] = mpo["requested_by"] = {"employee_id": "016", "name": sinan["name"]}
    moved["watchers"] = [*(moved.get("watchers") or []), "007"]
    step = P._post_approval_caps(moved, s_caps, s_actor)
    ok(f"the owner's case ({REAL_PR}, in memory only): Sinan sees only his own requests and cannot open it today; 007 may hand it to him",
       own_only and not sees0 and allowed is None and H.can_hand_over(real, b_actor, b_caps) and not H.can_hand_over(real, s_actor, s_caps), (own_only, sees0, allowed))
    ok("…once it is under Sinan he can open it, confirm the goods, send the invoice and ask Accounts for the payment on the PO — and can hand it on himself",
       P._sees_pr(moved, s_actor, s_caps, [], None) and step["goods_received"] and step["invoice_submitted"] and await P.can_manage_po(mpo, s_actor, s_caps)
       and H.can_hand_over(moved, s_actor, s_caps), step)
    giver = {"employee_id": "777", "_vis": {"own_only": True, "cats": [], "depts": [], "unowned": [], "grouped": []}}
    ok("…and a giver who sees only their own requests still opens it afterwards (kept as a follower)", P._sees_pr({**moved, "watchers": ["777"]}, giver, s_caps, [], None)
       and not P._sees_pr({**moved, "watchers": []}, giver, s_caps, [], None))
    again = db.proc_requisitions.find_one({"number": REAL_PR}, {"_id": 0})
    ok(f"{REAL_PR} itself is untouched", again == real and again["requested_by"]["employee_id"] == "007" and "handover" not in again)


# ───────────────────────── 2 · over HTTP, QA requests only ─────────────────────────
def http_part(Ad, Mg, Di, St):
    b0, a0 = pr_doc(B), pr_doc(A)
    gm, ga, gd = get(Mg, B), get(Ad, B), get(Di, B)
    ok("before: the request shows 'can hand over' to the person it is under (9011) and to the admin (9001); 9012 cannot even open it",
       gm.status_code == 200 and gm.json()["can_hand_over"] is True and gm.json()["is_owner"] is True and ga.status_code == 200 and ga.json()["can_hand_over"] is True and gd.status_code == 403, (gm.status_code, ga.status_code, gd.status_code))
    da = get(Di, A)
    pay0 = (da.json().get("po_pay") or {}).get("can_request") if da.status_code == 200 else None
    ok("…9012 opens PR-QA624-A only as an approver: no 'hand over', cannot confirm the goods, cannot ask for the payment", da.status_code == 200 and da.json()["can_hand_over"] is False
       and da.json()["post_approval"]["goods_received"] is False and pay0 is False, (da.status_code, pay0))
    pl = requests.get(f"{API}/requisitions/{B}/hand-over/people", headers=Mg, timeout=120)
    ids = [p["employee_id"] for p in pl.json().get("people", [])] if pl.status_code == 200 else []
    real_ids = {x["employee_id"] for x in db.users.find({"is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1})}
    ok("the list to pick from (a test request): test accounts only, without the person it is under", pl.status_code == 200 and {"9001", "9012", "9013"} <= set(ids) and "9011" not in ids
       and not (set(ids) & real_ids) and pl.json()["current"]["employee_id"] == "9011" and requests.get(f"{API}/requisitions/{A}/hand-over/people", headers=Di, timeout=120).status_code == 403, ids[:8])

    no = {"nobody": hand(Mg, B, ""), "himself": hand(Mg, B, "9011"), "unknown": hand(Mg, B, "0000000"), "no procurement": hand(Mg, B, "9013"), "real person": hand(Mg, B, "016"),
          "cancelled": hand(Mg, C, "9012"), "not his": hand(Di, A, "9001"), "no sign-in": requests.post(f"{API}/requisitions/{B}/hand-over", json={"to_id": "9012"}, timeout=60)}
    codes = {k: v.status_code for k, v in no.items()}
    ok("refused with the reason: nobody / himself / unknown / a person without Procurement / a real person (400) · a cancelled request (400) · somebody else's request (403) · not signed in (401)",
       codes == {"nobody": 400, "himself": 400, "unknown": 400, "no procurement": 400, "real person": 400, "cancelled": 400, "not his": 403, "no sign-in": 401}
       and "does not have Procurement" in no["no procurement"].json()["detail"] and "only go to a test account" in no["real person"].json()["detail"]
       and "already under QA-MANAGER (TEST)" in no["himself"].json()["detail"] and "is cancelled" in no["cancelled"].json()["detail"]
       and "Only the person this request is under, or an admin" in no["not his"].json()["detail"], {k: (v.status_code, v.text[:90]) for k, v in no.items()})
    ok("…and nothing changed by any of them", pr_doc(B) == b0 and pr_doc(A) == a0 and db.proc_requisitions.count_documents({"handover": {"$exists": True}}) == 0)

    d0 = pr_doc(D)
    r1, r2 = hand(Mg, D, "9012"), hand(Ad, D, "9012")
    same = pr_doc(D) == d0
    r3 = hand(Mg, D, "9001", "QA624 waiting one")
    doc = pr_doc(D)
    nb = bells("9001", "proc_handed_over", D)
    ok("a request waiting for the Category Head (9012): it cannot be handed to 9012 — by its owner or by the admin (400) — but to somebody else it can, and it keeps waiting at the same step",
       r1.status_code == r2.status_code == 400 and "one of this request's approvers" in r1.json()["detail"] and same and r3.status_code == 200 and doc["requested_by"] == ADM
       and doc["status"] == "pending_category_head" and doc["stages"] == d0["stages"] and doc["category_owner_ids"] == ["9012"] and len(nb) == 1
       and "It is waiting for approval (" in nb[0]["message"], (r1.status_code, r1.text[:120], r3.status_code, r3.text[:120]))

    # the person it is under gives it away
    r = hand(Mg, B, "9012", "  I raised this for you — please take it from here  ")
    d, doc = r.json() if r.status_code == 200 else {}, pr_doc(B)
    h = doc.get("handover") or {}
    ok("9011 hands PR-QA624-B to 9012 with a note: it is under 9012 now, and the hand-over is kept (from, to, by, when, note)", r.status_code == 200 and doc["requested_by"] == DIR
       and (h.get("from"), h.get("to"), h.get("by"), h.get("note")) == (MGR, DIR, MGR, "I raised this for you — please take it from here") and h.get("at", "") >= START
       and doc.get("handovers") == [h] and d.get("requested_by") == DIR and d.get("handover", {}).get("to") == DIR, (r.status_code, r.text[:200]))
    last = doc["history"][-1]
    ok("…the timeline says 'handed over — QA-MANAGER (TEST) → QA-DIRECTOR (TEST) — <note>', the audit trail has it, and the status did not move", last["action"] == "handed_over"
       and last["note"] == "QA-MANAGER (TEST) → QA-DIRECTOR (TEST) — I raised this for you — please take it from here" and last["by"] == MGR and doc["status"] == "draft"
       and len(doc["history"]) == len(b0["history"]) + 1 and db.proc_audit.count_documents({"action": "pr_handed_over", "entity_id": B, "at": {"$gte": START}}) == 1, last)
    g2, g1 = get(Di, B), get(Mg, B)
    ok("…9012 now opens it as its owner and can hand it on; 9011 still opens it (follows it) but is no longer its owner", g2.status_code == 200 and g2.json()["is_owner"] is True
       and g2.json()["can_hand_over"] is True and g1.status_code == 200 and g1.json()["is_owner"] is False and g1.json()["can_hand_over"] is False and d.get("can_hand_over") is False
       and "9011" in doc.get("watchers", []), (g2.status_code, g1.status_code))
    nb = bells("9012", "proc_handed_over", B)
    log = db.proc_notify_log.find_one({"pr_id": B, "kind": "requester_handed_over", "at": {"$gte": START}}, {"_id": 0})
    ok("…9012 is told (app bell; WhatsApp + e-mail tried): 'PR-QA624-B is now yours — handed over by …', what is next and the note; 9011 gets nothing for his own action",
       len(nb) == 1 and nb[0]["title"].startswith("🤝 PR-QA624-B is now yours — handed over by") and "QA-MANAGER (TEST) handed purchase request PR-QA624-B over to you." in nb[0]["message"]
       and "still a draft" in nb[0]["message"] and "Note: I raised this for you" in nb[0]["message"] and "it was under" not in nb[0]["message"] and nb[0].get("reference_type") == "requisition"
       and not bells("9011", "proc_handed_over", B) and log and [(x["employee_id"], x["whatsapp"], x["email"]) for x in log["recipients"]] == [("9012", "no mobile", "no email")]
       and "/api/procurement/open/" + B in log["message"], (nb[:1], log and log["recipients"]))

    # an admin moves a request with an issued PO
    po0 = db.proc_purchase_orders.find_one({"po_id": PO}, {"_id": 0})
    r = hand(Ad, A, "9012")
    doc, po = pr_doc(A), db.proc_purchase_orders.find_one({"po_id": PO}, {"_id": 0})
    ok("the admin (9001) hands PR-QA624-A to 9012: the request AND its PO are under 9012; the PO keeps who created it (9011); 'by' is the admin", r.status_code == 200
       and doc["requested_by"] == DIR and po["requested_by"] == DIR and po["created_by"] == MGR and po["status"] == po0["status"] == "issued" and doc["handover"]["by"] == ADM
       and doc["handover"]["from"] == MGR and po["history"][-1]["action"] == "handed_over" and po["history"][-1]["note"] == "QA-MANAGER (TEST) → QA-DIRECTOR (TEST)"
       and len(po["history"]) == len(po0["history"]) + 1, (r.status_code, r.text[:200]))
    nb, gb = bells("9012", "proc_handed_over", A), bells("9011", "proc_handed_over", A)
    ok("…9012 is told what to do from here (ask Accounts for the payment on PO-QA624-A, confirm the goods) and that it was under 9011; 9011 gets a bell 'now under …, you can still follow it'",
       len(nb) == 1 and "(it was under QA-MANAGER (TEST))" in nb[0]["message"] and "PO-QA624-A to QA624 Supplier is issued. From now on you ask Accounts for the payment" in nb[0]["message"]
       and "confirm the goods on the request when they arrive" in nb[0]["message"] and len(gb) == 1 and gb[0]["title"] == "PR-QA624-A is now under Qa-Director"
       and "QA-ADMIN (TEST) handed PR-QA624-A over to QA-DIRECTOR (TEST). You can still open it and follow it." in gb[0]["message"] and not bells("9001", "proc_handed_over", A), (nb[:1], gb[:1]))
    g = get(Di, A).json()
    ok("…9012 can now confirm the goods and ask for the payment (both were refused to him before)", g["is_owner"] is True and g["post_approval"]["goods_received"] is True
       and (g.get("po_pay") or {}).get("can_request") is True and g["po_pay"]["number"] == "PO-QA624-A", (g.get("post_approval"), g.get("po_pay")))
    r = requests.post(f"{API}/requisitions/{A}/goods-received", headers=Di, data={"note": "QA624 all received"}, timeout=120)
    doc, po = pr_doc(A), db.proc_purchase_orders.find_one({"po_id": PO}, {"_id": 0})
    for _ in range(40):   # the notices of this step go out after the answer
        fb = bells("9011", "proc_goods_received", A)
        if fb:
            break
        time.sleep(0.5)
    ok("…he confirms the goods: the request moves to 'goods received', the PO to 'received' — and 9011, who gave it away, gets the in-app update",
       r.status_code == 200 and doc["status"] == "goods_received" and doc["goods_received"]["by"] == DIR and po["status"] == "received" and len(fb) == 1
       and "PR-QA624-A" in (fb[0]["title"] + fb[0]["message"]), (r.status_code, r.text[:200], fb[:1]))

    # and back again
    r = hand(Di, B, "9011")
    doc = pr_doc(B)
    ok("9012 hands PR-QA624-B back to 9011: under 9011 again, both hand-overs are kept, both follow it", r.status_code == 200 and doc["requested_by"] == MGR and len(doc["handovers"]) == 2
       and [(x["from"]["employee_id"], x["to"]["employee_id"]) for x in doc["handovers"]] == [("9011", "9012"), ("9012", "9011")] and {"9011", "9012"} <= set(doc["watchers"])
       and doc["handover"]["note"] == "" and doc["history"][-1]["note"] == "QA-DIRECTOR (TEST) → QA-MANAGER (TEST)" and get(Di, B).status_code == 200, (r.status_code, r.text[:200]))
    ok("staff without Procurement (9013) cannot use any of it (403)", hand(St, B, "9012").status_code == 403 and requests.get(f"{API}/requisitions/{B}/hand-over/people", headers=St, timeout=60).status_code == 403)


# ───────────────────────── 3 · the request page in the portal ─────────────────────────
async def page_part(b, errs):
    ctx, pg = await u.portal(b, "9001", errs)
    sent = []

    async def guard(route):
        rq = route.request
        if rq.method in ("POST", "PUT", "PATCH", "DELETE") and "/api/procurement/" in rq.url:
            if rq.url.split("?")[0].endswith(f"/requisitions/{B}/hand-over"):
                sent.append(rq.post_data_json)
                return await route.continue_()
            sent.append("BLOCKED " + rq.method + " " + rq.url)
            return await route.abort()
        return await route.continue_()
    await ctx.route("**/api/**", guard)
    st = {}

    async def go(route):
        await pg.goto(f"{BASE}/api/portal?page=procurement&route={route}", wait_until="domcontentloaded")
        await pg.wait_for_selector(T("procurement-frame"), timeout=120000)
        for _ in range(240):
            st["fr"] = next((f for f in pg.frames if "/api/procurement-portal" in f.url and route in f.url), None)
            if st["fr"]:
                break
            await pg.wait_for_timeout(500)

    def t(k):
        return st["fr"].locator(T(k)).first

    async def txt(k):
        return (await t(k).inner_text()).strip()

    await go(f"/requisitions/{C}")
    await t("pr-details").wait_for(timeout=120000)
    ok("page · a cancelled request has no 'Hand over' button", await st["fr"].locator(T("pr-hand-over-btn")).count() == 0 and await st["fr"].locator(T("pr-cancel-btn")).count() == 0)
    await go(f"/requisitions/{B}")
    await t("pr-hand-over-btn").wait_for(timeout=120000)
    box0 = await txt("pr-handover-box")
    ok("page · PR-QA624-B: 'Hand over' is among the buttons; the page says who handed it to whom", (await txt("pr-hand-over-btn")) == "Hand over"
       and "Handed over from QA-DIRECTOR (TEST) to QA-MANAGER (TEST) by QA-DIRECTOR (TEST)" in box0 and "QA-DIRECTOR still follows it" in box0, box0)
    await t("pr-hand-over-btn").click()
    await t("pr-handover-modal").wait_for(timeout=30000)
    for _ in range(60):
        if await t("pr-handover-search").is_enabled():
            break
        await pg.wait_for_timeout(500)
    info = await txt("pr-handover-info")
    ok("page · the box explains it: moves into that person's name — reminders, payment, goods — and the present owner can still follow it; nothing can be sent before a person is picked",
       "PR-QA624-B moves into that person's name" in info and "ask Accounts for the payment and confirm the goods" in info and "QA-MANAGER can still open it and follow it" in info
       and await t("pr-handover-confirm").is_disabled() and "now under qa-manager (test) — hand over to" in (await txt("pr-handover-modal")).lower(), info)
    await t("pr-handover-search").fill("sinan")
    await t("pr-handover-none").wait_for(timeout=15000)
    none = await txt("pr-handover-none")
    await t("pr-handover-search").fill("staff")
    await t("pr-handover-person-9013").wait_for(timeout=15000)
    await t("pr-handover-person-9013").click()
    await t("pr-handover-confirm").click()
    await t("pr-handover-error").wait_for(timeout=60000)
    err = await txt("pr-handover-error")
    ok("page · a real person is not offered for a test request; a person without Procurement is refused inside the box with the reason — the box stays open",
       "Nobody matches" in none and err == "QA-STAFF (TEST) does not have Procurement — turn it on for them in Permission Center first" and pr_doc(B)["requested_by"] == MGR, (none, err))
    await t("pr-handover-search").fill("qa dir")
    await t("pr-handover-person-9012").wait_for(timeout=15000)
    n_found, gone = await st["fr"].locator("[data-testid^='pr-handover-person-']").count(), await st["fr"].locator(T("pr-handover-error")).count() == 0
    await t("pr-handover-person-9012").click()
    picked, btn = await txt("pr-handover-picked"), await txt("pr-handover-confirm")
    await t("pr-handover-note").fill("QA624 from the page")
    await pg.screenshot(path=SS + "box.jpg", quality=40, type="jpeg")
    await t("pr-handover-confirm").click()
    await t("pr-handover-modal").wait_for(state="detached", timeout=120000)
    for _ in range(60):
        if (await txt("pr-detail-requested-by")).startswith("QA-DIRECTOR (TEST)"):
            break
        await pg.wait_for_timeout(500)
    who, box, line = await txt("pr-detail-requested-by"), await txt("pr-handover-box"), await txt("pr-timeline")
    ok("page · type 'qa dir' → pick QA-DIRECTOR (TEST) → note → 'Hand over to QA-DIRECTOR': sent once with the person and the note",
       n_found == 1 and gone and "QA-DIRECTOR (TEST)" in picked and "9012" in picked and btn == "Hand over to QA-DIRECTOR" and sent[-1] == {"to_id": "9012", "note": "QA624 from the page"}
       and [x for x in sent if isinstance(x, dict)] == [{"to_id": "9013", "note": ""}, {"to_id": "9012", "note": "QA624 from the page"}], (picked, btn, sent))
    ok("page · the page then shows it under QA-DIRECTOR (TEST) 'handed over from QA-MANAGER (TEST)', the note in the banner and 'handed over' in the timeline; the button stays for the admin",
       who.startswith("QA-DIRECTOR (TEST)") and "handed over from QA-MANAGER (TEST)" in who and "from QA-MANAGER (TEST) to QA-DIRECTOR (TEST) by QA-ADMIN (TEST)" in box
       and "“QA624 from the page”" in box and "handed over" in line.lower() and "QA-MANAGER (TEST) → QA-DIRECTOR (TEST) — QA624 from the page" in line
       and "New requester told: handed over to them" in await txt("pr-notifications") and await t("pr-hand-over-btn").count() == 1 and pr_doc(B)["requested_by"] == DIR, (who, box))
    await t("pr-handover-box").scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "done.jpg", quality=40, type="jpeg")
    ok("page · nothing else was written from the page", not [x for x in sent if isinstance(x, str)], sent)
    await ctx.close()


async def main():
    errs = []
    real0 = db.proc_requisitions.find_one({"number": REAL_PR}, {"_id": 0})
    n_real = db.proc_requisitions.count_documents({"pr_id": {"$nin": [A, B, C, D]}})
    seed()
    try:
        await rules_part()
        http_part(login("9001"), login("9011"), login("9012"), login("9013"))
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await page_part(b, errs)
            except Exception as e:  # noqa: BLE001
                ok("the page part ran to the end", False, repr(e))
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc).isoformat()
        db.proc_requisitions.update_many({"pr_id": {"$in": [A, B, C, D]}}, {"$set": {"status": "cancelled", "updated_at": now}})
        db.proc_purchase_orders.update_one({"po_id": PO}, {"$set": {"status": "cancelled", "updated_at": now}})
        told = db.notifications.count_documents({"notification_type": {"$in": ["proc_handed_over", "proc_goods_received"]}, "created_at": {"$gte": START_DT},
                                                 "recipient_employee_id": {"$nin": ["9001", "9011", "9012", "9013"]}})
        ok("clean-up: the QA requests are left cancelled; no real request was handed over or changed, and no real person was told",
           db.proc_requisitions.count_documents({"pr_id": {"$nin": [A, B, C, D]}, "handover": {"$exists": True}}) == 0 and db.proc_requisitions.find_one({"number": REAL_PR}, {"_id": 0}) == real0
           and db.proc_requisitions.count_documents({"pr_id": {"$nin": [A, B, C, D]}}) == n_real and told == 0
           and db.proc_requisitions.count_documents({"pr_id": {"$in": [A, B, C, D]}, "status": "cancelled"}) == 4, told)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
