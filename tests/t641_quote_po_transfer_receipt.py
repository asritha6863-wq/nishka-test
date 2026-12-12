"""pt.641 — a scanned quotation on an EXISTING request → PO (difference against the approved amount shown, never blocked) · IT PO
signatures (prepared by who raises the PO → IT Head checks → Operations Head approves) · the approved purchase as work to do on the
ticket of the person who raises the PO · Transfer inside the department (never a payment-mode correction; loop-in keeps the owner) ·
a device setup closes when the receiver confirms · a payment-mode correction the store says is not fixed is corrected and asked again.
ONLY QA DATA: procurement category `qa641_it` (left inactive), suppliers qa641 / qa641b (left inactive), requests PR-QA641-A/-B/-C
(left cancelled), their POs PO-QA641-* (left cancelled — made in-process with the PO number, the alerts and the approval asks faked,
so no real number is used and nobody is asked), scans qa641-scan-* (left discarded), tickets TKT-QA641-* (left closed), assets
QA641-LAP-1/-2 (left retired), accounts 9001 / 9011 / 9012 / 9013. NOTHING IS DELETED. The real IT category / Finance staff are only read.
Run:  nohup python3 /app/tests/t641_quote_po_transfer_receipt.py > /tmp/t641.log 2>&1 &   (~3 min; alone)."""
import asyncio
import itertools
import sys
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, FAILS, ok, login = u.db, u.BASE, u.FAILS, u.ok, t5.login
API = BASE + "/api"
PROC = API + "/procurement"
STAMP = datetime.now(timezone.utc).strftime("%m%d%H%M%S")
START = datetime.now(timezone.utc)
MGR, DIR, ADM, STF = ({"employee_id": i, "name": n} for i, n in (("9011", "QA-MANAGER (TEST)"), ("9012", "QA-DIRECTOR (TEST)"), ("9001", "QA-ADMIN (TEST)"), ("9013", "QA-STAFF (TEST)")))
CAT = "qa641_it"
A, B, C = "qa641-pr-a", "qa641-pr-b", "qa641-pr-c"
PRS = [A, B, C]
SA, SB, SB2 = "qa641-scan-a", "qa641-scan-b", "qa641-scan-b2"
TPO, TTR, TPM, SETA, SETB, SETC, TPM2 = (f"TKT-QA641-{x}" for x in ("PO", "TR", "PM", "SETA", "SETB", "SETC", "PM2"))
TICKETS = [TPO, TTR, TPM, SETA, SETB, SETC, TPM2]
AS1, AS2 = "qa641-asset-1", "qa641-asset-2"


def iso():
    return datetime.now(timezone.utc).isoformat()


def pr_doc(i):
    return db.proc_requisitions.find_one({"pr_id": i}, {"_id": 0})


def tk(i):
    return db.tickets.find_one({"ticket_id": i}, {"_id": 0})


def acts(tid, action):
    return list(db.ticket_activity.find({"ticket_id": tid, "action": action, "created_at": {"$gte": START.replace(tzinfo=None)}}, {"_id": 0}))


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


# ───────────────────────── the QA fixtures (same ids every run — replaced, never removed) ─────────────────────────
def scan_doc(sid, pr_id, ref, lines):
    now = iso()
    return {"scan_id": sid, "file_id": f"{sid}-file", "file": {"file_id": f"{sid}-file", "name": f"{ref}.pdf", "size": 1234, "content_type": "application/pdf"}, "via": "web", "status": "pending",
            "created_by": MGR, "created_at": now, "updated_at": now, "pr_id": None, "pr_number": None, "po_id": None, "po_number": None, "for_pr_id": pr_id, "doc_type": "quotation", "confidence": "high",
            "supplier": {"name": "QA641 Tech Supplies", "contact_person": "QA Seller", "phone": "+971 4 000 0641", "email": "sales-qa641@example.com", "address": "QA641 street, Dubai", "trn": "100000000000641"},
            "supplier_match": {"supplier_id": "qa641", "name": "QA641 Tech Supplies"}, "ref_no": ref, "doc_date": "2026-12-10", "valid_until": None, "currency": "AED", "lines": lines,
            "subtotal": sum(x["total"] for x in lines), "vat_amount": round(sum(x["total"] for x in lines) * 0.05, 2), "total": round(sum(x["total"] for x in lines) * 1.05, 2),
            "payment_terms": "50% advance", "delivery_days": 7, "notes": "", "pages_scanned": 1, "prices_include_vat": False, "category_suggest": None, "qa": "t641"}


def setup_ticket(tid, pr_id, status, done2, **kw):
    now = iso()
    items = [{"item_id": "c1", "label": "Device received & physically checked", "group": None, "done": True, "done_by": "9011", "done_by_name": MGR["name"], "done_at": now},
             {"item_id": "c2", "label": "Windows + Office installed", "group": None, "done": done2, "done_by": "9011" if done2 else None, "done_by_name": MGR["name"] if done2 else None, "done_at": now if done2 else None}]
    return t5.ticket_doc(tid, "QA641 set up & hand over a laptop", status, category="it_hardware", type_code="ITH015", type_name="New device setup & hand-over", routed_to_department="IT Department",
                         department="IT Department", assigned_to="9011", assigned_to_name=MGR["name"], pending_approval_by=None, pending_approval_by_name=None, tags=["setup", "hardware"],
                         setup_checklist=items, setup_for_pr={"pr_id": pr_id, "number": "PR-QA641-S", "kind": "hardware", "kind_label": "Device setup & hand-over"}, qa="t641", **kw)


def asset_doc(aid, tag, pr_id):
    now = iso()
    return {"asset_id": aid, "tag": tag, "type": "laptop", "brand": "QA641", "model": "Test laptop", "serial": "", "imei": "", "sim_number": "", "phone_number": "", "specs": "", "condition": "new",
            "branch": "AL QUOZ", "location": "", "status": "pending_receipt", "assigned_to": None, "assigned_at": None, "acknowledged_at": None, "pending_handover": {"to": STF, "by": MGR, "at": now},
            "purchase": {}, "useful_life_years": None, "depreciation_pct": None, "seats": None, "notes": "QA641 test asset", "ticket_id": None, "pr_id": pr_id, "created_at": now, "updated_at": now,
            "created_by": MGR, "history": [], "qa": "t641"}


def seed():
    now = iso()
    park = f"qa641-old-{STAMP}"   # what earlier runs left: parked under another key, never removed
    db.proc_quotations.update_many({"pr_id": {"$in": PRS}}, {"$set": {"pr_id": park}})
    db.proc_purchase_orders.update_many({"pr_id": {"$in": PRS}}, {"$set": {"pr_id": park, "status": "cancelled"}})
    db.proc_categories.replace_one({"category_id": CAT}, {
        "category_id": CAT, "name": "QA641 IT (test)", "icon": "laptop", "color": "#607D8B", "default_type": "purchase", "keywords": [], "owner_ids": ["9012"], "owner_auto": False, "validator_ids": [],
        "po_issuer_ids": ["9011"], "po_checked_by_id": "", "po_approved_by_id": "", "po_ops_chain": True, "sort": 99, "is_active": True, "created_at": now, "updated_at": now, "qa": "t641"}, upsert=True)
    for sid, name, mail, phone in (("qa641", "QA641 Tech Supplies", "qa641@example.com", ""), ("qa641b", "QA641 Second Vendor", "qa641b@example.com", "971500000641")):
        db.proc_suppliers.replace_one({"supplier_id": sid}, {
            "supplier_id": sid, "code": f"SUP-{sid.upper()}", "name": name, "name_lc": name.lower(), "contact_person": "", "phone": phone, "email": mail, "address": "", "address2": "", "website": "", "trn": "",
            "country": "UAE", "tax_label": "TRN", "currency": "AED", "is_active": True, "categories": [], "payment_terms": "30 days", "created_at": now, "updated_at": now, "qa": "t641"}, upsert=True)
    lines = [{"line_id": "l1", "item_id": None, "description": "QA641 Laptop Dell Latitude 5450", "brand": "Dell", "model": "Latitude 5450", "qty": 2.0, "unit": "pcs", "est_unit_price": 300.0, "est_total": 600.0},
             {"line_id": "l2", "item_id": None, "description": "QA641 Docking station USB-C", "brand": "", "model": "", "qty": 1.0, "unit": "pcs", "est_unit_price": 400.0, "est_total": 400.0}]
    base = {"branch": "QA641 STORE", "category_id": CAT, "category_name": "QA641 IT (test)", "category_owner_ids": ["9012"], "request_type": "purchase", "requested_by": STF, "created_by": STF, "department": "QA",
            "for_department": "", "lines": lines, "est_subtotal": 1000.0, "est_vat": 50.0, "est_total": 1050.0, "currency": "AED", "fx_per_aed": 1.0, "priority": "normal", "justification": "QA641 quotation → PO test",
            "attachments": [], "stages": ["pending_category_head", "pending_finance"], "po_id": None, "po_number": None, "quotations_required": False,
            "history": [{"at": now, "by": STF, "action": "created", "note": ""}], "created_at": now, "updated_at": now, "submitted_at": now, "qa": "t641"}
    done = [{"stage": "pending_category_head", "action": "approved", "by": ADM, "at": now}, {"stage": "pending_finance", "action": "approved", "by": MGR, "at": now}]
    one = [{"line_id": "l1", "item_id": None, "description": "QA641 display tray", "brand": "", "model": "", "qty": 2.0, "unit": "pcs", "est_unit_price": 150.0, "est_total": 300.0}]
    docs = [{**base, "pr_id": A, "number": "PR-QA641-A", "status": "approved", "approved_est_total": 1050.0, "approvals": done, "ticket_id": TPO, "ticket_number": TPO},
            {**base, "pr_id": B, "number": "PR-QA641-B", "status": "pending_category_head", "approvals": []},
            {**base, "pr_id": C, "number": "PR-QA641-C", "status": "approved", "category_id": None, "category_name": "", "requested_by": MGR, "created_by": MGR, "lines": one, "est_subtotal": 300.0,
             "est_vat": 15.0, "est_total": 315.0, "approved_est_total": 315.0, "approvals": done[:1]}]
    for d in docs:
        db.proc_requisitions.replace_one({"pr_id": d["pr_id"]}, d, upsert=True)
    read = [{"line_id": "s1", "description": "USB-C docking station QA641", "brand": "", "model": "", "qty": 1, "unit": "pcs", "unit_price": 450.0, "total": 450.0},
            {"line_id": "s2", "description": "Extended warranty 3 years", "brand": "", "model": "", "qty": 1, "unit": "pcs", "unit_price": 90.0, "total": 90.0},
            {"line_id": "s3", "description": "Dell Latitude 5450 laptop QA641", "brand": "Dell", "model": "Latitude 5450", "qty": 2, "unit": "pcs", "unit_price": 330.0, "total": 660.0}]
    for s in (scan_doc(SA, A, "QA641-Q-001", read), scan_doc(SB, B, "QA641-Q-002", read), scan_doc(SB2, B, "QA641-Q-001", read)):
        db.proc_quote_scans.replace_one({"scan_id": s["scan_id"]}, s, upsert=True)
        db.proc_files.replace_one({"file_id": s["file_id"]}, {**s["file"], "storage_path": "qa641/none/", "pr_id": None, "uploaded_by": MGR, "at": now, "deleted": False, "qa": "t641"}, upsert=True)
    it = {"category": "it_hardware", "routed_to_department": "IT Department", "department": "IT Department", "pending_approval_by": None, "pending_approval_by_name": None, "qa": "t641"}
    pics = [{"attachment_id": f"qa641-{w}", "filename": f"{w}.png", "content_type": "image/png", "size": 10} for w in ("before", "after")]
    pm = {"invoice_no": "QA641-INV", "invoice_date": "2026-12-12", "invoice_date_ddmm": "12/12/2026", "amount": 100.0, "wrong_mode": "Cash", "correct_mode": "Card", "reason": "QA641 test", "age_days": 0,
          "tier": "same_day", "tier_label": "Same day", "approver": DIR, "approval_rule": "QA641", "owner": MGR, "approved_at": now, "approved_by": "9012", "corrected": None, "finance_notified": []}
    sent = {"sent_at": now, "by": "9011", "by_name": MGR["name"], "sealed": False}
    tickets = [
        t5.ticket_doc(TPO, "QA641 two laptops for the store", "pending_procurement", **it, type_code="ITH018", type_name="New device request", assigned_to="9001", assigned_to_name=ADM["name"],
                      linked_pr={"pr_id": A, "number": "PR-QA641-A", "status": "approved", "status_label": "Approved — ready for PO", "est_total": 1050.0, "po_number": None, "note": "", "updated_at": now}),
        t5.ticket_doc(TTR, "QA641 petty cash question", "assigned", category="finance", type_code="FIN001", type_name="Finance query", routed_to_department="Finance Department", department="Finance Department",
                      assigned_to="9011", assigned_to_name=MGR["name"], pending_approval_by=None, pending_approval_by_name=None, qa="t641"),
        t5.ticket_doc(TPM, "QA641 payment-mode correction", "in_progress", **it, type_code="ITH017", type_name="Payment mode correction", assigned_to="9011", assigned_to_name=MGR["name"], fixed_owner=True,
                      payment_correction=pm, attachments=pics, started_at=datetime.now(timezone.utc), started_by="9011"),
        t5.ticket_doc(TPM2, "QA641 payment-mode correction — the store said not fixed", "in_progress", **it, type_code="ITH017", type_name="Payment mode correction", assigned_to="9011", assigned_to_name=MGR["name"],
                      fixed_owner=True, attachments=pics, started_at=datetime.now(timezone.utc), started_by="9011",   # for the screens: one try already answered 'not fixed'
                      payment_correction={**pm, "attempts": [{"by": "9011", "by_name": MGR["name"], "at": now, "at_ddmm": "12/12/2026", "note": "QA641 first try",
                                                              "not_fixed": {"by": "9013", "by_name": STF["name"], "at": now, "reason": "QA641 still shows Cash"}}]}),
        setup_ticket(SETA, "qa641-pr-s1", "in_progress", False),
        setup_ticket(SETB, "qa641-pr-s2", "in_progress", True),
        setup_ticket(SETC, "qa641-pr-s3", "pending_confirmation", True, handover_meta=sent, resolved_by="9011", resolved_by_name=MGR["name"], resolved_at=datetime.now(timezone.utc), resolution_notes="QA641 set up"),
    ]
    for d in tickets:
        db.tickets.replace_one({"ticket_id": d["ticket_id"]}, d, upsert=True)
    for a in (asset_doc(AS1, "QA641-LAP-1", "qa641-pr-s1"), asset_doc(AS2, "QA641-LAP-2", "qa641-pr-s2")):
        db.it_assets.replace_one({"asset_id": a["asset_id"]}, a, upsert=True)


def finish():
    """Everything of this suite is left switched off / cancelled / closed — nothing is removed."""
    now = iso()
    db.proc_requisitions.update_many({"pr_id": {"$in": PRS}}, {"$set": {"status": "cancelled", "updated_at": now}})
    db.proc_purchase_orders.update_many({"pr_id": {"$in": PRS}}, {"$set": {"status": "cancelled", "updated_at": now}})
    db.proc_quote_scans.update_many({"scan_id": {"$in": [SA, SB, SB2]}, "status": "pending"}, {"$set": {"status": "discarded", "updated_at": now}})
    db.proc_categories.update_one({"category_id": CAT}, {"$set": {"is_active": False, "po_issuer_ids": [], "owner_ids": []}})
    db.proc_suppliers.update_many({"supplier_id": {"$in": ["qa641", "qa641b"]}}, {"$set": {"is_active": False}})
    db.tickets.update_many({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "closed"}}, {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc)}})
    db.it_assets.update_many({"asset_id": {"$in": [AS1, AS2]}}, {"$set": {"status": "retired", "pending_handover": None, "updated_at": now}})


# ───────────────────────── 1 · the rules, as plain functions (real data is only read) ─────────────────────────
async def rules_part():
    from helpers import proc_fx as fx
    from routes import procurement as P
    from routes import procurement_quotescan as QS
    from routes import ticket_handoff as H
    from routes import ticket_timeline as TL
    pr = {"approved_est_total": 1050.0}
    v = [P.quote_variance(pr, {"total_aed": x}) for x in (1228.5, 1008.0, 1050.4)]
    usd = P.quote_variance(pr, {"total": 300, "currency": "USD", "fx_per_aed": 0.2723})
    ok("a quotation is compared with the amount the chain approved: higher → 'over' with the difference and the %, lower → 'under', within AED 1 → 'same'; a request still in approval has nothing to compare with",
       v[0]["state"] == "over" and v[0]["diff"] == 178.5 and v[0]["pct"] == 17.0 and v[0]["text"] == "AED 178.50 (17%) above the approved AED 1,050.00"
       and v[1]["state"] == "under" and v[1]["diff"] == -42.0 and v[1]["text"] == "AED 42.00 (4%) below the approved AED 1,050.00" and v[2]["state"] == "same"
       and P.quote_variance({}, {"total_aed": 5}) is None and usd["quote_aed"] == P._r2(fx.to_aed(300, "USD", 0.2723)), (v, usd))
    ok("the IT signature rule is on for 'IT & Electronics' by default, can be switched per category, and never applies to a 4-signature category",
       P.ops_chain_on({"category_id": "it"}) and not P.ops_chain_on({"category_id": "stationery"}) and P.ops_chain_on({"category_id": "x", "po_ops_chain": True})
       and not P.ops_chain_on({"category_id": "it", "po_ops_chain": False}) and not P.ops_chain_on({"category_id": "it", "po_four_signers": True}) and not P.ops_chain_on({"category_id": "marketing"}))
    po = {"po_id": "qa641-none", "pr_id": "qa641-none", "total": 1000, "currency": "AED", "created_by": {"employee_id": "019", "name": "AHAMMED MANZOOR"}, "requested_by": {"employee_id": "150", "name": "A STORE PERSON"}}
    ok("'Prepared by' is the person who raised the PO on an IT PO, the person who raised the request on every other PO (and on an IT PO made by the system)",
       P.po_preparer({**po, "signer_rule": "ops_chain"})["employee_id"] == "019" and P.po_preparer(po)["employee_id"] == "150"
       and P.po_preparer({**po, "signer_rule": "ops_chain", "created_by": {"employee_id": "system"}})["employee_id"] == "150")
    s = await P.get_settings()
    cat = db.proc_categories.find_one({"category_id": "it"}, {"_id": 0}) or {}
    head, ops = (cat.get("owner_ids") or [""])[0], (s.get("operations_ids") or [""])[0]
    plain = {**s, "senior_approval_paused": False, "final_approver_id": None}
    other = {"employee_id": "107", "name": "ANOTHER HEAD"}
    it_pr = {"pr_id": "qa641-none", "category_id": "it", "approvals": [{"stage": "pending_category_head", "action": "approved", "by": other}, {"stage": "pending_finance", "action": "approved", "by": other}]}
    new = [(b["label"], b["employee_id"]) for b in await P._signers_for({**po, "signer_rule": "ops_chain"}, it_pr, plain)]
    live = [(b["label"], b["employee_id"]) for b in await P._signers_for({**po, "signer_rule": "ops_chain"}, it_pr, s)]
    old = [(b["label"], b["employee_id"]) for b in await P._signers_for(po, it_pr, plain)]
    want = [("Prepared by", "019"), ("Checked and Verified by", head), ("Approved by", ops)]
    ok(f"an IT purchase order (the real 'IT & Electronics' category, in memory only): Prepared by = who raised the PO (019) · Checked and Verified by = the IT Head ({head}) · Approved by = the Operations Head ({ops}) — "
       "never the people who happened to approve the request", head == "113" and ops == "007" and new == want and live == want, (new, live))
    ok("…a PO raised before this rule keeps its boxes (the requester prepared it, the request's approvers sign)",
       old == [("Prepared by", "150"), ("Checked and Verified by", "107"), ("Approved by", "107")], old)
    team = await P.po_handler_ids({"category_id": "it"}, s)
    ok("who is expected to raise an IT purchase order: the category's PO owners (Mansoor 019, Shanbacker 113)", set(cat.get("po_issuer_ids") or ["?"]) <= set(team) and {"019", "113"} <= set(team), team)
    m = QS.match_pr_lines([{"line_id": "l1", "description": "QA641 Laptop Dell Latitude 5450", "brand": "Dell", "model": "Latitude 5450"}, {"line_id": "l2", "description": "QA641 Docking station USB-C"}],
                          [{"description": "USB-C docking station"}, {"description": "Extended warranty 3 years"}, {"description": "Dell Latitude 5450 laptop", "brand": "Dell"}])
    m2 = QS.match_pr_lines([{"line_id": "x1", "description": "Item alpha"}], [{"description": "Something else entirely"}])
    ok("the lines read off a quotation are matched to the request's own lines by their words (any order); what is not on the request is left out and named; a single leftover pairs with the single open line",
       m["l1"]["description"].startswith("Dell") and m["l2"]["description"].startswith("USB-C") and [x["description"] for x in m["_unmatched"]] == ["Extended warranty 3 years"]
       and m2["x1"]["description"] == "Something else entirely" and m2["_unmatched"] == [], m)
    ok("transfer rule: a payment-mode correction is never transferred (the reason names its owner); only open tickets are",
       H._transfer_blocked({"fixed_owner": True, "assigned_to_name": "MANSOOR", "status": "in_progress"}) == "Payment-mode corrections stay with MANSOOR — they cannot be transferred"
       and H._transfer_blocked({"status": "closed"}).startswith("Only open tickets can be transferred") and H._transfer_blocked({"status": "pending_confirmation"}) and H._transfer_blocked({"status": "in_progress"}) == "")
    fin = [x["employee_id"] for x in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "department": {"$regex": "^FINANCE", "$options": "i"}}, {"employee_id": 1})]
    real = [r["employee_id"] for r in await H._colleagues({"category": "finance", "routed_to_department": "Finance Department", "assigned_to": fin[0], "_qa": False})]
    qa = [r["employee_id"] for r in await H._colleagues({"category": "finance", "routed_to_department": "Finance Department", "assigned_to": "9011", "_qa": True})]
    tests = {x["employee_id"] for x in db.users.find({"is_test_account": True}, {"employee_id": 1})}
    ok("a Finance ticket can be transferred to anyone in Finance & Accounts — never to the person who already has it, never to a test account; a QA ticket moves between QA accounts only",
       len(fin) >= 3 and set(fin[1:]) <= set(real) and fin[0] not in real and not (set(real) & tests) and qa and set(qa) <= tests and "9011" not in qa, (fin, real, qa))
    base = {"status": "in_progress", "assigned_to": "9011", "created_by_name": "QA-STAFF (TEST)", "setup_checklist": [{"done": True, "done_at": "2026-12-12T08:00:00+00:00"}, {"done": False}]}
    full = {**base, "setup_checklist": [{"done": True, "done_at": "2026-12-12T08:00:00+00:00"}], "handover_meta": {"sent_at": "2026-12-12T09:00:00+00:00", "by_name": "QA-MANAGER (TEST)"}}
    s1, s2 = TL._setup_steps(base), TL._setup_steps({**base, "receipt_confirmed": {"by_name": "QA-STAFF (TEST)", "at": "2026-12-12T10:00:00+00:00"}})
    s3 = TL._setup_steps({**full, "status": "pending_confirmation"})
    s4 = TL._setup_steps({**full, "status": "closed", "closed_at": "2026-12-12T11:00:00+00:00", "store_confirmed_by_name": "QA-STAFF (TEST)"})
    st = lambda rows: [(r["key"], r["state"]) for r in rows]  # noqa: E731
    ok("'Where is my request?' on a setup ticket: Setup → Handed over → Received · closed; it waits for the receiver by name and closes on their confirmation",
       st(s1) == [("setup", "current"), ("handover", "todo"), ("closed", "todo")] and s1[0]["detail"] == "1 of 2 setup steps done" and "already confirmed receipt" in s2[0]["detail"]
       and st(s3) == [("setup", "done"), ("handover", "done"), ("closed", "current")] and s3[2]["detail"] == "Waiting for Qa-Staff to confirm receipt — the ticket closes when they do"
       and st(s4) == [("setup", "done"), ("handover", "done"), ("closed", "done")] and s4[2]["by"] == "QA-STAFF (TEST)" and s4[2]["detail"] == "Receipt confirmed", (s1, s3, s4))


# ───────────────────────── 2 · quotation on an existing request → PO ─────────────────────────
def attach_body(pr_id, prices, create_po=False, ref="QA641-Q-001"):
    return {"pr_id": pr_id, "supplier": {"supplier_id": "qa641", "name": "QA641 Tech Supplies", "contact_person": "QA Seller", "phone": "+971 4 000 0641", "email": "sales-qa641@example.com",
                                         "address": "QA641 street, Dubai", "trn": "100000000000641", "payment_terms": "50% advance"},
            "quote_ref": ref, "quote_date": "2026-12-10", "payment_terms": "50% advance", "delivery_days": 7, "notes": "", "create_po": create_po,
            "lines": [{"line_id": k, "unit_price": p} for k, p in prices.items()]}


def quote_part(Ad, Mg, Di, St):
    a, d, c, s = (requests.get(f"{PROC}/requisitions/{i}", headers=h, timeout=120) for i, h in ((A, Mg), (A, Di), (C, Mg), (A, St)))
    ja, jd, jc = J(a), J(d), J(c)
    ok("an approved request without a PO tells the person who raises its PO (the category's PO owner) and its Category Head 'your turn' with 'Scan quotation'; the requester of another request sees neither; "
       "somebody without Procurement cannot open it",
       a.status_code == 200 and ja.get("can_scan_quote") is True and ja.get("po_ready") is True and ja.get("approved_est_total") == 1050.0 and jd.get("can_scan_quote") is True and jd.get("po_ready") is True
       and c.status_code == 200 and jc.get("can_scan_quote") is False and jc.get("po_ready") is False and s.status_code == 403, (a.status_code, c.status_code, s.status_code, J(s)))
    g = requests.get(f"{PROC}/quote-scan/{SA}?pr_id={A}", headers=Mg, timeout=120)
    att = (J(g).get("attach") or {})
    rows = {r["line_id"]: r for r in att.get("lines") or []}
    ok("the review of a scan made for a request shows the request's own lines, each with the price read off the quotation, the approved amount, and names the quoted line that is not on the request",
       g.status_code == 200 and att.get("number") == "PR-QA641-A" and att.get("approved_total") == 1050.0 and att.get("can_create_po") is True and att.get("vat_pct") == 5.0
       and (rows.get("l1", {}).get("quoted") or {}).get("unit_price") == 330.0 and (rows.get("l2", {}).get("quoted") or {}).get("unit_price") == 450.0
       and [x["description"] for x in att.get("unmatched") or []] == ["Extended warranty 3 years"], (g.status_code, J(g).get("detail"), att))
    no = requests.post(f"{PROC}/quote-scan/{SA}/attach", headers=Mg, json=attach_body(C, {"l1": 100}), timeout=120)
    early = requests.post(f"{PROC}/quote-scan/{SB}/attach", headers=Mg, json=attach_body(B, {"l1": 330, "l2": 450}, True, "QA641-Q-002"), timeout=120)
    empty = requests.post(f"{PROC}/quote-scan/{SA}/attach", headers=Mg, json=attach_body(A, {"l1": 0}), timeout=120)
    ok("refused, nothing saved: a request you do not source (403) · 'create the PO' while the request is still in approval (400) · no price typed (400)",
       no.status_code == 403 and early.status_code == 400 and "only once it is fully approved" in J(early)["detail"] and empty.status_code == 400 and "Type the quoted price" in J(empty)["detail"]
       and db.proc_quote_scans.find_one({"scan_id": SA})["status"] == "pending" and db.proc_quotations.count_documents({"pr_id": {"$in": PRS}}) == 0, (no.status_code, J(no), early.status_code, J(early), empty.status_code))
    r = requests.post(f"{PROC}/quote-scan/{SA}/attach", headers=Mg, json=attach_body(A, {"l1": 330, "l2": 450}), timeout=120)
    j, pa = J(r), pr_doc(A)
    var, sup = j.get("variance") or {}, db.proc_suppliers.find_one({"supplier_id": "qa641"})
    q1 = (j.get("quote") or {}).get("quote_id")
    ok("attach: the quotation goes on the request, is selected and re-prices it — AED 1,165.50 against the approved AED 1,050.00 is ALLOWED and the difference comes back ('over', AED 115.50, 11%)",
       r.status_code == 200 and j.get("mode") == "attached" and j.get("po") is None and var.get("state") == "over" and var.get("diff") == 115.5 and var.get("pct") == 11.0
       and pa["est_total"] == 1165.5 and pa["approved_est_total"] == 1050.0 and pa["status"] == "approved" and pa["selected_quotation_id"] == q1 and pa["selected_supplier_id"] == "qa641", (r.status_code, j.get("detail"), var))
    hist = [h for h in pa["history"] if h["action"] == "quotation_added"]
    scan = db.proc_quote_scans.find_one({"scan_id": SA})
    ok("…the scanned file is attached to the request, the history says by how much it is above the approved amount, and the scan is marked 'attached'",
       [x.get("kind") for x in pa["attachments"]] == ["quote"] and pa["attachments"][0]["file_id"] == f"{SA}-file" and len(hist) == 1 and "AED 115.50 (11%) above the approved AED 1,050.00" in hist[0]["note"]
       and scan["status"] == "created" and scan["mode"] == "attached" and scan["pr_number"] == "PR-QA641-A", (pa["attachments"], hist, scan.get("mode")))
    ok("…the supplier's gaps (phone, TRN, address, contact) are filled from the quotation; what was on file (the e-mail) is not overwritten",
       sup["phone"] == "+971 4 000 0641" and sup["trn"] == "100000000000641" and sup["address"] == "QA641 street, Dubai" and sup["contact_person"] == "QA Seller" and sup["email"] == "qa641@example.com", sup)
    twice = requests.post(f"{PROC}/quote-scan/{SA}/attach", headers=Mg, json=attach_body(A, {"l1": 330, "l2": 450}), timeout=120)
    g2 = J(requests.get(f"{PROC}/quote-scan/{SB2}?pr_id={B}", headers=Mg, timeout=120))
    dup = requests.post(f"{PROC}/quote-scan/{SB2}/attach", headers=Mg, json=attach_body(B, {"l1": 330, "l2": 450}), timeout=120)
    ok("the same scan cannot be attached twice (400), and the same supplier quotation cannot go on a second request (409, names the first)",
       twice.status_code == 400 and "already created" in J(twice)["detail"] and (g2.get("already_used") or {}).get("pr_number") == "PR-QA641-A" and dup.status_code == 409 and "PR-QA641-A" in J(dup)["detail"]
       and db.proc_quotations.count_documents({"pr_id": B}) == 0, (twice.status_code, J(twice), dup.status_code, J(dup)))
    rb = requests.post(f"{PROC}/quote-scan/{SB}/attach", headers=Mg, json=attach_body(B, {"l1": 330, "l2": 450}, False, "QA641-Q-002"), timeout=120)
    jb, pb = J(rb), pr_doc(B)
    ok("a request still in approval takes the quotation too: attached and selected now, re-priced, still in approval, nothing to compare with yet, no PO",
       rb.status_code == 200 and jb.get("mode") == "attached" and jb.get("variance") is None and pb["status"] == "pending_category_head" and pb["est_total"] == 1165.5 and pb.get("approved_est_total") is None
       and not pb.get("po_id"), (rb.status_code, jb.get("detail")))
    man = requests.post(f"{PROC}/requisitions/{A}/quotations", headers=Mg, timeout=120, json={"supplier_id": "qa641b", "quote_ref": "QA641-M-9", "delivery_days": 3, "payment_terms": "30 days",
                                                                                          "lines": [{"line_id": "l1", "unit_price": 290}, {"line_id": "l2", "unit_price": 380}]})
    q2 = J(man).get("quote_id")
    view = J(requests.get(f"{PROC}/requisitions/{A}", headers=Mg, timeout=120))
    cmp_ = J(requests.get(f"{PROC}/requisitions/{A}/quotations/compare", headers=Mg, timeout=120))
    vs = {q["quote_id"]: (q.get("vs_approved") or {}).get("state") for q in view.get("quotations") or []}
    vc = {q["quote_id"]: (q.get("vs_approved") or {}).get("text") for q in cmp_.get("quotes") or []}
    ok("typing a quotation by hand still works; the request and the comparison show every quotation against the approved amount (one above, one below)",
       man.status_code == 200 and vs == {q1: "over", q2: "under"} and vc.get(q2) == "AED 42.00 (4%) below the approved AED 1,050.00" and vc.get(q1) == "AED 115.50 (11%) above the approved AED 1,050.00"
       and pr_doc(A)["selected_quotation_id"] == q1, (man.status_code, J(man).get("detail"), vs, vc))
    sel = requests.post(f"{PROC}/quotations/{q2}/select", headers=Di, json={}, timeout=120)
    back = requests.post(f"{PROC}/quotations/{q1}/select", headers=Mg, json={}, timeout=120)
    stf = requests.post(f"{PROC}/quotations/{q2}/select", headers=St, json={}, timeout=120)
    ok("the Category Head and the PO owner can pick the winning quotation themselves (not only the Procurement team); somebody without Procurement cannot",
       sel.status_code == 200 and back.status_code == 200 and stf.status_code == 403 and pr_doc(A)["selected_quotation_id"] == q1 and pr_doc(A)["est_total"] == 1165.5, (sel.status_code, J(sel), back.status_code, stf.status_code))
    return q1, q2


def ticket_todo_part(Mg, Di, St, waiting):
    """The ticket behind PR-QA641-A, for the person who raises its PO (9011), its Category Head (9012) and its requester (9013)."""
    det = {k: J(requests.get(f"{API}/tickets/{TPO}", headers=h, timeout=120)).get("ticket") or {} for k, h in (("mg", Mg), ("di", Di), ("st", St))}
    mine = {k: {t["ticket_id"]: t for t in J(requests.get(f"{API}/tickets/my-tickets/{e}", headers=h, timeout=120))} for k, e, h in (("mg", "9011", Mg), ("st", "9013", St))}
    cnt = J(requests.get(f"{API}/tickets/tab-counts/9011?role=manager", headers=Mg, timeout=120))
    n = (cnt.get("counts") or cnt).get("my-tickets")
    act = det["mg"].get("proc_action") or {}
    steps = (det["st"].get("timeline") or {}).get("steps") or []
    if waiting:
        ok("the ticket of an approved purchase is WORK TO DO for the person who raises the PO: it is in their My Tickets with 'raise the purchase order' although they neither raised nor hold the ticket, "
           "and the ticket itself says 'your turn' with the approved amount",
           TPO in mine["mg"] and mine["mg"][TPO].get("proc_todo") is True and mine["mg"][TPO]["status"] == "pending_procurement" and act.get("kind") == "create_po" and act.get("pr_id") == A
           and act.get("approved_total") == 1050.0 and "PR-QA641-A is fully approved" in (act.get("label") or ""), (list(mine["mg"])[:5], act))
        ok("…the Category Head has the same action; the requester does not (it stays 'pending' for them) — and the timeline names who raises the PO instead of an 'IT decision'",
           (det["di"].get("proc_action") or {}).get("kind") == "create_po" and det["st"].get("proc_action") is None and TPO in mine["st"] and not mine["st"][TPO].get("proc_todo")
           and not any("IT decision" in (x.get("label") or "") for x in steps)
           and any(x["key"] == "pr_approved" and x["state"] == "current" and x["detail"] == "Waiting for Qa-Manager to raise the purchase order" for x in steps), (det["di"].get("proc_action"), steps))
    else:
        ok("once the PO exists the ticket is no longer work to do for the PO owner: gone from their My Tickets, no 'your turn' on it",
           TPO not in mine["mg"] and det["mg"].get("proc_action") is None and det["di"].get("proc_action") is None and (det["st"].get("linked_pr") or {}).get("status") == "po_created"
           and (det["st"].get("linked_pr") or {}).get("needs_po") is False, (det["mg"].get("proc_action"), det["st"].get("linked_pr")))
    return n


async def po_part(q1, q2):
    """Raising the POs runs in-process: the PO number, the background alerts and the approval asks are faked — no real number, nobody asked."""
    from fastapi import HTTPException
    from routes import procurement as P
    from routes import procurement_alerts as AL
    from routes import procurement_po_approval as PA
    from routes import tickets as TK
    from database import db as adb
    seq = itertools.count(1)
    who = {"now": "9011"}

    async def fake_number(prefix):
        return f"{prefix}-QA641-{STAMP}-{next(seq)}"

    async def fake_ctx(request, watcher_of=None):
        usr = await adb.users.find_one({"employee_id": who["now"]}, {"_id": 0, "password": 0, "password_hash": 0})
        return await P.scoped_actor(dict(usr))
    real = (P.next_number, P._ctx, AL.kick)
    P.next_number, P._ctx, AL.kick = fake_number, fake_ctx, (lambda coro: coro.close())
    try:
        todo = {e: await TK.po_todo_ticket_ids(e) for e in ("9011", "9012", "9013", "019", "113")}
        ok("who has the QA ticket as PO work: the QA PO owner and the QA Category Head — not the requester, not the real IT people (it is not their category)",
           TPO in todo["9011"] and TPO in todo["9012"] and TPO not in todo["9013"] and TPO not in todo["019"] and TPO not in todo["113"], todo)
        try:
            await P.convert_to_po(A, P.ConvertIn(quote_id="qa641-nobody"), None)
            bad = None
        except HTTPException as e:
            bad = (e.status_code, e.detail)
        po = await P.convert_to_po(A, P.ConvertIn(quote_id=q2, expected_delivery="2026-12-20"), None)
        pa = await adb.proc_requisitions.find_one({"pr_id": A}, {"_id": 0})
        full = await adb.proc_purchase_orders.find_one({"po_id": po["po_id"]}, {"_id": 0})
        ok("'Create PO' from a quotation that was NOT the selected one: it becomes the selected one, the request is re-priced from it and the PO carries its supplier and prices (AED 1,008.00); a quotation of another request is refused (404)",
           bad == (404, "That quotation is not on this request") and full["quote_id"] == q2 and full["supplier_id"] == "qa641b" and full["supplier"]["name"] == "QA641 Second Vendor" and full["total"] == 1008.0
           and [l["unit_price"] for l in full["lines"]] == [290.0, 380.0] and full["ref_no"] == "QA641-M-9" and pa["selected_quotation_id"] == q2 and pa["est_total"] == 1008.0 and pa["status"] == "po_created"
           and pa["po_number"] == full["number"] and full["number"].startswith("PO-QA641-"), (bad, full.get("total"), full.get("number")))
        boxes = [(b["label"], b["employee_id"]) for b in await P._signers_for(full, pa)]
        chain = [(x["label"], x["employee_id"]) for x in await PA.chain_for(full)]
        summ = dict((await PA.summary(full))["rows"])
        ops = str(((await P.get_settings()).get("operations_ids") or [""])[0])
        ok(f"the PO of an 'IT rule' category is stamped with it: Prepared by = QA-MANAGER who raised the PO (not QA-STAFF who asked for the laptops) · Checked and Verified by = the Category Head · Approved by = the Operations Head ({ops})",
           full["signer_rule"] == "ops_chain" and full["requested_by"]["employee_id"] == "9013" and full["created_by"]["employee_id"] == "9011" and bool(ops)
           and boxes == [("Prepared by", "9011"), ("Checked and Verified by", "9012"), ("Approved by", ops)] and chain == boxes[1:] and summ.get("Prepared by") == "QA-MANAGER (TEST)", (boxes, chain, summ))
        st = await PA.start(full, MGR, await P.get_settings())   # the asks are faked — nobody is messaged
        full = await adb.proc_purchase_orders.find_one({"po_id": po["po_id"]}, {"_id": 0})
        try:
            await PA.decide(full, "9011", "approve")
            early = None
        except HTTPException as e:
            early = (e.status_code, e.detail)
        m1 = await PA.decide(full, "9012", "approve")
        full = await adb.proc_purchase_orders.find_one({"po_id": po["po_id"]}, {"_id": 0})
        nxt = PA.current_step(full) or {}
        try:
            await PA.decide(full, "9012", "approve")
            final = None
        except HTTPException as e:
            final = e.status_code
        full = await adb.proc_purchase_orders.find_one({"po_id": po["po_id"]}, {"_id": 0})
        ok("the sign-off runs in that order: first the Category Head (the preparer cannot approve his own PO — 403); then it waits for the Operations Head, whose approval is the final one — the Category Head cannot give it (403)",
           st["asked"]["employee_id"] == "9012" and early and early[0] == 403 and "QA-DIRECTOR" in early[1] and "now with" in m1 and (nxt.get("employee_id"), nxt.get("label")) == (ops, "Approved by") and final == 403
           and full["approval"]["status"] == "pending" and [x["state"] for x in full["approval"]["steps"]] == ["approved", "waiting"], (st.get("asked"), early, m1, nxt, final))
        try:
            await P.convert_to_po(A, P.ConvertIn(quote_id=q1), None)
            again = None
        except HTTPException as e:
            again = e.status_code
        who["now"] = "9012"
        po_c = await P.convert_to_po(C, P.ConvertIn(supplier_id="qa641"), None)
        full_c = await adb.proc_purchase_orders.find_one({"po_id": po_c["po_id"]}, {"_id": 0})
        ok("a second PO for the same request is refused; the manual way still works — a request with no quotation becomes a PO from its own prices and the picked supplier, with the usual boxes (the requester prepared it)",
           again in (400, 409) and full_c["quote_id"] is None and full_c["supplier_id"] == "qa641" and full_c["total"] == 315.0 and full_c["signer_rule"] is None
           and P.po_preparer(full_c)["employee_id"] == "9011" and (await adb.proc_requisitions.find_one({"pr_id": C}))["status"] == "po_created", (again, full_c.get("total"), full_c.get("signer_rule")))
    finally:
        P.next_number, P._ctx, AL.kick = real


# ───────────────────────── 3 · transfer · loop in · payment-mode correction ─────────────────────────
def transfer_part(Ad, Mg, Di, St):
    o = J(requests.get(f"{API}/tickets/{TTR}/handoff-options", headers=Mg, timeout=120))
    ids = [c["employee_id"] for c in o.get("colleagues") or []]
    ok("a Finance ticket offers 'Transfer' to colleagues of the department it is with (never the present handler), next to loop in and hand over",
       o.get("can_transfer") is True and o.get("transfer_blocked") == "" and o.get("dept") == "Finance" and "9012" in ids and "9011" not in ids and o.get("can_loop_in") is True, o)
    dep, per = next(((d["category"], p["employee_id"]) for d in o.get("departments") or [] for p in d["people"] if p["employee_id"] not in ("9011", "9012")), (None, None))
    lp = requests.post(f"{API}/tickets/{TTR}/loop-in", headers=Mg, json={"target_id": per, "category": dep, "note": "QA641 please have a look"}, timeout=120)
    t = tk(TTR)
    ok("loop in is NOT a transfer: the looped-in person is on the ticket, the handler stays the handler and nothing is recorded as a reassignment",
       lp.status_code == 200 and t["assigned_to"] == "9011" and t["status"] == "assigned" and [x["employee_id"] for x in t.get("looped_in") or []] == [per] and not t.get("reassignments"), (lp.status_code, J(lp), per))
    out = requests.post(f"{API}/tickets/{TTR}/transfer", headers=Mg, json={"to": "007", "note": ""}, timeout=120)
    stf = requests.post(f"{API}/tickets/{TTR}/transfer", headers=St, json={"to": "9012"}, timeout=120)
    same = requests.post(f"{API}/tickets/{TTR}/transfer", headers=Mg, json={"to": "9011"}, timeout=120)
    ok("refused, nothing moved: somebody outside the department's list (400, says to pick a colleague of the department) · the person who raised the ticket (403) · the present handler (400)",
       out.status_code == 400 and "Pick a colleague from Finance" in J(out)["detail"] and stf.status_code == 403 and same.status_code == 400 and tk(TTR)["assigned_to"] == "9011",
       (out.status_code, J(out), stf.status_code, same.status_code, J(same)))
    tr = requests.post(f"{API}/tickets/{TTR}/transfer", headers=Mg, json={"to": "9012", "note": "QA641 on leave tomorrow"}, timeout=120)
    t = tk(TTR)
    last = (t.get("reassignments") or [{}])[-1]
    log = acts(TTR, "transferred")
    ok("transfer: the colleague becomes the handler ('assigned', the clock of the old handler is cleared), it is written on the ticket as a transfer with who / to whom / why, and the looped-in person stays looped in",
       tr.status_code == 200 and J(tr).get("assigned_to") == "9012" and t["assigned_to"] == "9012" and t["assigned_to_name"] == "QA-DIRECTOR (TEST)" and t["status"] == "assigned" and t.get("started_at") is None
       and (last.get("from"), last.get("to"), last.get("by"), last.get("kind"), last.get("note")) == ("9011", "9012", "9011", "transfer", "QA641 on leave tomorrow")
       and len(log) == 1 and log[0]["details"] == "Transferred from QA-MANAGER (TEST) to QA-DIRECTOR (TEST): QA641 on leave tomorrow" and [x["employee_id"] for x in t.get("looped_in") or []] == [per],
       (tr.status_code, J(tr), last, log))
    old = requests.post(f"{API}/tickets/{TTR}/transfer", headers=Mg, json={"to": "9001"}, timeout=120)
    ok("the person who gave it away can no longer move it (403) — only the new handler, the department's team or an admin", old.status_code == 403 and tk(TTR)["assigned_to"] == "9012", (old.status_code, J(old)))
    db.tickets.update_one({"ticket_id": TTR}, {"$set": {"status": "closed"}})
    shut = requests.post(f"{API}/tickets/{TTR}/transfer", headers=Di, json={"to": "9011"}, timeout=120)
    ok("a closed ticket cannot be transferred (400)", shut.status_code == 400 and "Only open tickets can be transferred" in J(shut)["detail"], (shut.status_code, J(shut)))


def payment_part(Ad, Mg, Di, St):
    o = J(requests.get(f"{API}/tickets/{TPM}/handoff-options", headers=Mg, timeout=120))
    tr = requests.post(f"{API}/tickets/{TPM}/transfer", headers=Mg, json={"to": "9012"}, timeout=120)
    adm = requests.post(f"{API}/tickets/{TPM}/transfer", headers=Ad, json={"to": "9012"}, timeout=120)
    desk = requests.post(f"{API}/ticket-desk/{TPM}/reassign", headers=Ad, json={"to": "9012", "note": ""}, timeout=120)
    ho = requests.post(f"{API}/tickets/{TPM}/hand-over", headers=Mg, json={"target_id": "9012", "category": "finance", "note": ""}, timeout=120)
    ok("a payment-mode correction keeps its fixed owner: no transfer is offered (the reason names the owner), and transfer / reassign / hand over are refused for the owner and for an admin alike — loop in stays possible",
       o.get("can_transfer") is False and o.get("colleagues") == [] and o.get("transfer_blocked") == "Payment-mode corrections stay with QA-MANAGER (TEST) — they cannot be transferred" and o.get("can_hand_over") is False
       and o.get("can_loop_in") is True and tr.status_code == 400 and adm.status_code == 400 and desk.status_code == 400 and ho.status_code == 400 and tk(TPM)["assigned_to"] == "9011" and not tk(TPM).get("reassignments"),
       (o.get("transfer_blocked"), tr.status_code, adm.status_code, desk.status_code, ho.status_code, J(ho)))
    body = {"note": "QA641 first try", "before_photo": "qa641-before", "after_photo": "qa641-after"}
    c1 = requests.post(f"{API}/payment-corrections/{TPM}/complete", headers=Mg, json=body, timeout=180)
    t1 = tk(TPM)
    first1 = (t1.get("confirm_mail_stages") or {}).get("first")
    ok("the owner records 'Corrected in JewelStep' → the ticket waits for the store's confirmation and the store is asked",
       c1.status_code == 200 and t1["status"] == "pending_confirmation" and (t1["payment_correction"]["corrected"] or {}).get("note") == "QA641 first try" and bool(first1) and len(acts(TPM, "confirm_mail_first")) == 1,
       (c1.status_code, J(c1), t1["status"], first1))
    nf = requests.post(f"{API}/tickets/{TPM}/reject-resolution", headers=St, params={"reason": "QA641 still shows Cash"}, timeout=120)
    t2 = tk(TPM)
    tries = t2["payment_correction"].get("attempts") or []
    ok("the store answers 'not fixed' → the ticket is open with its owner again, 'Corrected in JewelStep' is open again, and the first try is kept with who said so and why",
       nf.status_code == 200 and t2["status"] == "in_progress" and t2["assigned_to"] == "9011" and t2["payment_correction"]["corrected"] is None and len(tries) == 1 and tries[0]["note"] == "QA641 first try"
       and tries[0]["not_fixed"]["by"] == "9013" and tries[0]["not_fixed"]["reason"] == "QA641 still shows Cash", (nf.status_code, J(nf), tries))
    c2 = requests.post(f"{API}/payment-corrections/{TPM}/complete", headers=Mg, json={**body, "note": "QA641 second try"}, timeout=180)
    t3 = tk(TPM)
    first2 = (t3.get("confirm_mail_stages") or {}).get("first")
    ok("the owner corrects it again → the store is asked AGAIN with a fresh confirmation request (a new first e-mail, the reminders start over); both tries stay on the ticket",
       c2.status_code == 200 and t3["status"] == "pending_confirmation" and t3["payment_correction"]["corrected"]["note"] == "QA641 second try" and len(t3["payment_correction"]["attempts"]) == 1
       and bool(first2) and first2 > first1 and list(t3["confirm_mail_stages"]) == ["first"] and len(acts(TPM, "confirm_mail_first")) == 2 and len(acts(TPM, "payment_corrected")) == 2,
       (c2.status_code, J(c2), first1, first2))
    cf = requests.post(f"{API}/tickets/{TPM}/confirm", headers=St, timeout=120)
    ok("the store confirms the second try → the ticket closes", cf.status_code == 200 and tk(TPM)["status"] == "closed" and tk(TPM)["store_confirmed_by"] == "9013", (cf.status_code, J(cf)))


# ───────────────────────── 4 · a device setup closes when the receiver confirms ─────────────────────────
def setup_part(Ad, Mg, Di, St):
    r1 = requests.post(f"{API}/assets/{AS1}/confirm-receipt", headers=St, json={"note": ""}, timeout=120)
    a = tk(SETA)
    rc = a.get("receipt_confirmed") or {}
    log = acts(SETA, "receipt_confirmed")
    ok("the receiver confirms the device under My Assets while one setup step is still unticked: the confirmation is kept on the setup ticket, the ticket stays open and its handler is told what is left",
       r1.status_code == 200 and J(r1).get("status") == "assigned" and a["status"] == "in_progress" and rc.get("by") == "9013" and rc.get("what") == "Laptop QA641-LAP-1" and len(log) == 1
       and "1 setup step still unticked" in log[0]["details"], (r1.status_code, J(r1).get("detail"), a["status"], rc))
    g = (J(requests.get(f"{API}/tickets/{SETA}", headers=St, timeout=120)).get("ticket") or {}).get("timeline") or {}
    keys = [(x["key"], x["state"]) for x in g.get("steps") or []]
    ok("…its timeline shows Setup → Handed over → Received · closed (no 'repair or buy' step on a setup ticket) and says the last tick closes it",
       [k for k, _ in keys][-3:] == ["setup", "handover", "closed"] and not any(k == "decision" for k, _ in keys)
       and any(x["key"] == "setup" and "closes with the last tick" in x["detail"] for x in g.get("steps") or []), g.get("steps"))
    tick = requests.post(f"{API}/tickets/{SETA}/setup-checklist/c2", headers=Mg, json={"done": True}, timeout=120)
    a = tk(SETA)
    ok("…the handler ticks the last step → the ticket closes by itself, confirmed by the receiver (not by IT)",
       tick.status_code == 200 and J(tick).get("status") == "closed" and a["status"] == "closed" and a["store_confirmed"] is True and a["store_confirmed_by"] == "9013" and a["store_confirmed_via"] == "assets"
       and a.get("closed_at") and "received by QA-STAFF (TEST)" in (a.get("resolution_notes") or ""), (tick.status_code, J(tick), a["status"], a.get("resolution_notes")))
    r2 = requests.post(f"{API}/assets/{AS2}/confirm-receipt", headers=St, json={"note": ""}, timeout=120)
    b = tk(SETB)
    ok("with every setup step already ticked, the receiver's confirmation under My Assets closes the setup ticket at once",
       r2.status_code == 200 and b["status"] == "closed" and b["store_confirmed_by"] == "9013" and b["store_confirmed_via"] == "assets" and b["receipt_confirmed"]["what"] == "Laptop QA641-LAP-2", (r2.status_code, b["status"]))
    d1 = requests.post(f"{API}/tickets/{SETC}/confirm", headers=Di, timeout=120)
    d2 = requests.post(f"{API}/tickets/{SETC}/confirm", headers=Mg, timeout=120)
    d3 = requests.post(f"{API}/tickets/{SETC}/setup-handover/confirm", headers=Di, timeout=120)
    still = tk(SETC)["status"]
    d4 = requests.post(f"{API}/tickets/{SETC}/setup-handover/confirm", headers=St, timeout=120)
    c = tk(SETC)
    ok("a handed-over setup can be confirmed only by the person who receives it: a store director (403, the receiver is named) and the handler (403) cannot — the receiver's one tap closes it",
       d1.status_code == 403 and "Only QA-STAFF (TEST) can confirm the hand-over" in J(d1)["detail"] and d2.status_code == 403 and d3.status_code == 403 and still == "pending_confirmation"
       and d4.status_code == 200 and c["status"] == "closed" and c["store_confirmed_by"] == "9013" and (c.get("handover_meta") or {}).get("received_at"), (d1.status_code, J(d1), d2.status_code, d3.status_code, d4.status_code, J(d4)))


async def main():
    seed()
    try:
        Ad, Mg, Di, St = (login(e) for e in ("9001", "9011", "9012", "9013"))
        await rules_part()
        q1, q2 = quote_part(Ad, Mg, Di, St)
        n1 = ticket_todo_part(Mg, Di, St, True)
        await po_part(q1, q2)
        n2 = ticket_todo_part(Mg, Di, St, False)
        ok("…and their My Tickets count goes down by that one ticket", isinstance(n1, int) and isinstance(n2, int) and n1 - n2 == 1, (n1, n2))
        transfer_part(Ad, Mg, Di, St)
        payment_part(Ad, Mg, Di, St)
        setup_part(Ad, Mg, Di, St)
    finally:
        finish()
    left = {"requests": db.proc_requisitions.count_documents({"pr_id": {"$in": PRS}, "status": {"$ne": "cancelled"}}), "pos": db.proc_purchase_orders.count_documents({"number": {"$regex": "^PO-QA641-"}, "status": {"$ne": "cancelled"}}),
            "tickets": db.tickets.count_documents({"ticket_id": {"$in": TICKETS}, "status": {"$ne": "closed"}}), "category": db.proc_categories.count_documents({"category_id": CAT, "is_active": True}),
            "real_numbers": db.proc_purchase_orders.count_documents({"pr_id": {"$in": PRS}, "number": {"$not": {"$regex": "^PO-QA641-"}}})}
    ok("left behind: every QA request and PO cancelled, every QA ticket closed, the QA category inactive, no real PO number used", not any(left.values()), left)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)
    for f in FAILS:
        print("  ✗ " + f[:160])


if __name__ == "__main__":
    if "--seed" in sys.argv:      # for the screens: the fixtures at their start, left live — ALWAYS run --finish afterwards
        seed()
        print(f"seeded: requests {PRS} · scans {SA} {SB} · tickets {TICKETS} · assets {AS1} {AS2}")
    elif "--finish" in sys.argv:
        finish()
        print("QA641 fixtures cancelled / closed / inactive")
    else:
        asyncio.run(main())
