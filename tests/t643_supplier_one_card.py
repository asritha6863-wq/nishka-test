"""pt.643 — one company, one supplier card · 'Subscription' is not a supplier · Merge button.
Rules under test: the same company (name without spaces / capitals / LLC, or TRN) is never added twice — manual add, scanned quotation, outside PO,
Excel import; same phone / company e-mail asks 'a different company?'; names that are not a company (Subscription, Online, Cash, Misc …) are
refused for a supplier, a bill, an outside PO, and no PO is raised or issued to such a card; Merge moves POs, quotations, bills and requests to
the kept card (nothing on it is overwritten) and closes the other; 'Different companies' stops the offer.
ONLY QA DATA: suppliers qa643a…g (+ one made through the API), requests qa643-pr / qa643-bill, POs PO-QA643-*, quotation qa643-q, bill qa643-inv,
scan qa643-scan — left inactive / cancelled / rejected, nothing removed; the SUP counter is put back. Real suppliers, POs, quotations and bills are only read.
Run:  python3 /app/tests/t643_supplier_one_card.py   (~40 s)."""
import asyncio
import hashlib
import json
import sys
from datetime import datetime, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, FAILS, ok, login = u.db, u.BASE, u.FAILS, u.ok, t5.login
PROC = BASE + "/api/procurement"
STAMP = datetime.now(timezone.utc).strftime("%m%d%H%M%S")
ADM, STF = {"employee_id": "9001", "name": "QA-ADMIN (TEST)"}, {"employee_id": "9013", "name": "QA-STAFF (TEST)"}
A, B, C, D, E, F, G = (f"qa643{x}" for x in "abcdefg")
IDS = [A, B, C, D, E, F, G]
NAME_A, NAME_B = "QA643 Pro Dynamics Technology LLC", "QA643 Prodynamics Technology L.L.C"
PR, BILL, PO_D, PO_R, PO_S = "qa643-pr", "qa643-bill", "qa643-po-draft", "qa643-po-recd", "qa643-po-sub"
COUSIN = "QA643 Cousin Trading LLC"


def iso():
    return datetime.now(timezone.utc).isoformat()


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


def sup(i):
    return db.proc_suppliers.find_one({"supplier_id": i}, {"_id": 0}) or {}


def real_digest():
    """Everything that is not this suite's — must be the same before and after."""
    rows = [json.dumps(s, sort_keys=True, default=str) for s in db.proc_suppliers.find({"supplier_id": {"$nin": IDS}, "name": {"$not": {"$regex": "^QA643"}}}, {"_id": 0}).sort("supplier_id", 1)]
    rows += [f"{p['po_id']}|{p.get('supplier_id')}|{(p.get('supplier') or {}).get('name')}" for p in db.proc_purchase_orders.find({"number": {"$not": {"$regex": "^PO-QA643"}}}, {"_id": 0, "po_id": 1, "supplier_id": 1, "supplier.name": 1}).sort("po_id", 1)]
    rows += [f"{q['quote_id']}|{q.get('supplier_id')}|{q.get('supplier_name')}" for q in db.proc_quotations.find({"quote_id": {"$ne": "qa643-q"}}, {"_id": 0, "quote_id": 1, "supplier_id": 1, "supplier_name": 1}).sort("quote_id", 1)]
    rows += [f"{i['inv_id']}|{i.get('supplier_id')}|{i.get('supplier_name')}" for i in db.proc_invoices.find({"inv_id": {"$ne": "qa643-inv"}}, {"_id": 0, "inv_id": 1, "supplier_id": 1, "supplier_name": 1}).sort("inv_id", 1)]
    return hashlib.sha1("\n".join(rows).encode()).hexdigest()


def card(sid, name, **kw):
    now = iso()
    return {"supplier_id": sid, "code": f"SUP-{sid.upper()}", "name": name, "name_lc": name.lower(), "contact_person": "", "phone": "", "whatsapp": "", "email": "", "address": "", "address2": "", "website": "",
            "trn": "", "country": "UAE", "tax_label": "TRN", "currency": "AED", "is_active": True, "categories": [], "payment_terms": "30 days", "lead_time_days": 7, "rating": 0, "notes": "",
            "created_at": now, "created_by": ADM, "updated_at": now, "qa": "t643", **kw}


def po_doc(po_id, number, status, s):
    now = iso()
    return {"signer_rule": None, "po_id": po_id, "number": number, "pr_id": PR, "pr_number": "PR-QA643", "quote_id": None, "supplier_id": s["supplier_id"],
            "supplier": {k: s.get(k, "") for k in ("name", "code", "contact_person", "phone", "whatsapp", "email", "address", "address2", "website", "trn", "iec_code", "payment_terms", "country", "tax_label")},
            "branch": "QA643 STORE", "requested_by": STF, "lines": [], "subtotal": 100.0, "vat_pct": 5.0, "vat_amount": 5.0, "discount_total": 0.0, "total": 105.0, "currency": "AED", "fx_per_aed": 1.0,
            "total_aed": 105.0, "payment_terms": "30 days", "payment_condition": "", "with_weights": False, "company_seal": True, "category_name": "", "expected_delivery": None, "notes": "", "status": status,
            "created_at": now, "created_by": ADM, "version": 0, "updated_at": now, "history": [], "qa": "t643"}


def seed():
    now = iso()
    db.proc_suppliers.update_many({"name": {"$regex": "^QA643 Cousin"}}, {"$set": {"name": f"QA643 old {STAMP}", "name_lc": f"qa643 old {STAMP}", "phone": "", "email": "", "is_active": False, "qa": "t643"}})
    cards = [
        card(A, NAME_A, trn="100000000000643", phone="+971 4 000 6430", email="sales@qa643-pdt.test", contact_person="QA Fayiz", address="QA643 street, Dubai"),
        card(B, NAME_B, phone="+97140006430", email="fayiz@qa643-pdt.test", contact_person="Mr QA Fayiz Ali", website="www.qa643-pdt.test", country="", currency=None, source="quote_scan"),
        card(C, "Online Subscription"),
        card(D, "QA643 Sister Trading FZE", phone="+971 4 000 6439", email="info@qa643-sis.test"),
        card(E, "QA643 Brother General Trading", email="sales@qa643-sis.test"),
        card(F, "Misc"),
        card(G, "QA643 India Exports Pvt Ltd", country="India", tax_label="GSTIN", currency="USD", iec_code="QA64300000"),
    ]
    for c in cards:
        db.proc_suppliers.replace_one({"supplier_id": c["supplier_id"]}, c, upsert=True)
    base = {"branch": "QA643 STORE", "category_id": None, "category_name": "", "category_owner_ids": [], "request_type": "purchase", "requested_by": STF, "created_by": STF, "department": "QA", "for_department": "",
            "lines": [{"line_id": "l1", "item_id": None, "description": "QA643 barcode scanner", "brand": "", "model": "", "qty": 1.0, "unit": "pcs", "est_unit_price": 100.0, "est_total": 100.0}],
            "est_subtotal": 100.0, "est_vat": 5.0, "est_total": 105.0, "approved_est_total": 105.0, "currency": "AED", "fx_per_aed": 1.0, "priority": "normal", "justification": "QA643 one supplier card test",
            "attachments": [], "stages": [], "approvals": [], "po_id": None, "po_number": None, "quotations_required": False, "history": [{"at": now, "by": STF, "action": "created", "note": ""}],
            "created_at": now, "updated_at": now, "submitted_at": now, "qa": "t643"}
    db.proc_requisitions.replace_one({"pr_id": PR}, {**base, "pr_id": PR, "number": "PR-QA643", "status": "approved", "selected_supplier_id": B, "selected_supplier_name": NAME_B, "selected_quotation_id": "qa643-q"}, upsert=True)
    db.proc_requisitions.replace_one({"pr_id": BILL}, {**base, "pr_id": BILL, "number": "PR-QA643-BILL", "status": "cancelled", "request_type": "bill",
                                                        "bill": {"supplier_id": B, "supplier_name": NAME_B, "bill_no": "QA643-B1", "amount_incl_vat": 105.0}}, upsert=True)
    cb = cards[1]
    for d in (po_doc(PO_D, "PO-QA643-DRAFT", "draft", cb), po_doc(PO_R, "PO-QA643-RECD", "received", cb), po_doc(PO_S, "PO-QA643-SUB", "draft", cards[2])):
        db.proc_purchase_orders.replace_one({"po_id": d["po_id"]}, d, upsert=True)
    db.proc_quotations.replace_one({"quote_id": "qa643-q"}, {"quote_id": "qa643-q", "pr_id": PR, "pr_number": "PR-QA643", "supplier_id": B, "supplier_name": NAME_B, "quote_ref": "QA643-Q-1", "quote_date": "2026-12-10",
                                                             "valid_until": None, "delivery_days": 7, "payment_terms": "30 days", "notes": "", "lines": [], "subtotal": 100.0, "vat_pct": 5.0, "vat_amount": 5.0, "total": 105.0,
                                                             "discount_total": 0.0, "currency": "AED", "fx_per_aed": 1.0, "total_aed": 105.0, "is_selected": True, "created_at": now, "created_by": ADM, "qa": "t643"}, upsert=True)
    db.proc_invoices.replace_one({"inv_id": "qa643-inv"}, {"inv_id": "qa643-inv", "number": "SINV-QA643", "supplier_invoice_no": "QA643-B1", "supplier_invoice_no_lc": "qa643-b1", "invoice_date": "2026-12-10", "due_date": None,
                                                           "po_id": PO_R, "po_number": "PO-QA643-RECD", "pr_id": PR, "pr_number": "PR-QA643", "supplier_id": B, "supplier_name": NAME_B, "branch": "QA643 STORE", "lines": [],
                                                           "subtotal": 100.0, "vat_amount": 5.0, "total": 105.0, "currency": "AED", "fx_per_aed": 1.0, "total_aed": 105.0, "notes": "", "status": "pending",
                                                           "attachments": [], "requested_by": STF, "created_at": now, "created_by": ADM, "qa": "t643"}, upsert=True)
    db.proc_quote_scans.replace_one({"scan_id": "qa643-scan"}, {"scan_id": "qa643-scan", "file_id": "qa643-scan-file", "file": {"file_id": "qa643-scan-file", "name": "QA643-Q-1.pdf", "size": 10, "content_type": "application/pdf"},
                                                                "via": "web", "status": "created", "mode": "attached", "created_by": ADM, "created_at": now, "updated_at": now, "pr_id": PR, "pr_number": "PR-QA643",
                                                                "supplier": {"name": NAME_B}, "supplier_match": {"supplier_id": B, "name": NAME_B}, "ref_no": "QA643-Q-1", "lines": [], "qa": "t643"}, upsert=True)


def finish(seq0):
    now = iso()
    db.proc_suppliers.update_many({"$or": [{"supplier_id": {"$in": IDS}}, {"name": {"$regex": "^QA643"}}]}, {"$set": {"is_active": False, "qa": "t643", "updated_at": now}})
    db.proc_requisitions.update_many({"pr_id": {"$in": [PR, BILL]}}, {"$set": {"status": "cancelled", "updated_at": now}})
    db.proc_purchase_orders.update_many({"po_id": {"$in": [PO_D, PO_R, PO_S]}}, {"$set": {"status": "cancelled", "updated_at": now}})
    db.proc_invoices.update_many({"inv_id": "qa643-inv"}, {"$set": {"status": "rejected"}})
    db.proc_counters.update_one({"key": f"SUP-{datetime.now(timezone.utc).year}"}, {"$set": {"seq": seq0}})


# ───────────────────────── 1 · the rules, as plain functions ─────────────────────────
def rules_part():
    from helpers import supplier_same as S
    pairs = [("PRO DYNAMICS TECHNOLOGY LLC", "Prodynamics Technology LLC"), ("ALAN Technology L.L.C", "alan technology"), ("Al Futtaim & Sons Co. L. L. C.", "AL-FUTTAIM AND SONS"), ("H P", "HP")]
    ok("one name however it is written: spaces, capitals, dots, '&' and LLC / L.L.C / Co. do not make another company",
       all(S.name_key(a) == S.name_key(b) != "" for a, b in pairs) and S.name_key("ABC Trading LLC") != S.name_key("ABC Technology LLC"), [(S.name_key(a), S.name_key(b)) for a, b in pairs])
    fake = ["SUBSCRIPTION", "Subscriptions", "Online", "Cash", "Petty cash", "Misc.", "Miscellaneous", "Various", "Various suppliers", "N/A", "-", "", "Unknown", "Local market", "Online purchase",
            "Software subscription", "Monthly Subscription", "Credit card", "TBD", "12345", "X"]
    real = ["DU", "HP", "Amazon", "Noon", "Canva", "AFRA", "Red Pencil Advertising LLP", "Software Services LLC", "General Trading", "SUKOON INSURANCE PJSC", "Quick Cart Computer LLC", "App Store"]
    ok("not a company: Subscription, Online, Cash, Misc, Various, N/A, Petty cash, Local market … — real sellers (DU, HP, Amazon, Canva, anything with LLC) pass",
       all(S.is_placeholder(n) for n in fake) and not any(S.is_placeholder(n) for n in real), ([n for n in fake if not S.is_placeholder(n)], [n for n in real if S.is_placeholder(n)]))
    a = S.keys({"name": "PRO DYNAMICS TECHNOLOGY LLC", "trn": "100011686100003", "phone": "+971 4 3522550", "email": "sales@pdtuae.com"})
    b = S.keys({"name": "Prodynamics Technology LLC", "phone": "+97143522550", "email": "fayiz@pdtuae.com"})
    c = S.keys({"name": "Other Name FZE", "phone": "04-3522550 / 51", "email": "x@gmail.com"})
    d = S.keys({"name": "Third Name", "email": "a@gmail.com, b@pdtuae.com"})
    e = S.keys({"name": "Prodynamics Technology", "trn": "100999999900003"})
    ok("the owner's case (SUP-0056 / SUP-0057): the same company for sure; same phone or company e-mail (never gmail) with another name = 'looks like'; same name with two different TRNs = 'looks like'",
       S.why_same(a, b) == ("the same name", True) and S.why_same(a, c) == ("the same phone number", False) and S.why_same(a, d) == ("the same company e-mail (@pdtuae.com)", False)
       and S.why_same(c, d) is None and S.why_same(a, e) == ("the same name", False) and S.why_same(a, {**c, "trn": a["trn"]}) == ("the same TRN", True), (S.why_same(a, b), S.why_same(a, c), S.why_same(a, d), S.why_same(a, e)))


# ───────────────────────── 2 · the Suppliers page card ─────────────────────────
def card_part(Ad, Mg):
    r = requests.get(PROC + "/supplier-duplicates", headers=Ad, timeout=60)
    j = J(r)
    g = next((x for x in j.get("groups", []) if {s["supplier_id"] for s in x["suppliers"]} == {A, B}), None) or {}
    rb = next((s for s in g.get("suppliers", []) if s["supplier_id"] == B), {})
    ok("the card lists the two spellings as ONE company (same name), suggests keeping the card with the TRN, and shows what sits on the other (2 POs · 1 open · 1 quotation · 1 bill)",
       r.status_code == 200 and g.get("sure") is True and "the same name" in g.get("why", []) and g.get("keep_id") == A
       and (rb.get("po_count"), rb.get("open_pos"), rb.get("quotes"), rb.get("bills")) == (2, 1, 1, 1) and rb.get("source") == "quote_scan", (r.status_code, g))
    g2 = next((x for x in j.get("groups", []) if {s["supplier_id"] for s in x["suppliers"]} == {D, E}), None) or {}
    ok("two cards with another name but the same company e-mail are offered as 'looks like one company'", g2.get("sure") is False and g2.get("why") == ["the same company e-mail (@qa643-sis.test)"], g2)
    fake = {s["supplier_id"]: s for s in j.get("placeholders", [])}
    ok("cards whose name is not a company are listed to be renamed, with the PO that is waiting on them",
       {C, F} <= set(fake) and [p["number"] for p in fake[C]["pos"]] == ["PO-QA643-SUB"] and not any(s["supplier_id"] in fake for s in (g.get("suppliers") or [])), list(fake))
    m = J(requests.get(PROC + "/supplier-duplicates", headers=Mg, timeout=60))
    ok("the admin may merge and rename; a manager outside Procurement sees the card but may do neither", j.get("can_merge") is True and j.get("can_edit") is True and m.get("can_merge") is False and m.get("can_edit") is False,
       (j.get("can_merge"), m.get("can_merge"), m.get("can_edit"), m.get("detail")))


# ───────────────────────── 3 · adding a supplier by hand ─────────────────────────
def add_part(Ad, Mg):
    n0 = db.proc_suppliers.count_documents({})
    body = lambda name, **kw: {"name": name, "country": "UAE", **kw}   # noqa: E731
    r = [requests.post(PROC + "/suppliers", headers=Ad, json=body(n), timeout=60) for n in ("Subscription", "CASH", "Online purchase", "N/A")]
    ok("'Subscription', 'Cash', 'Online purchase', 'N/A' are refused as a supplier — the real seller is asked for",
       all(x.status_code == 400 and "is not a supplier" in J(x)["detail"] and "company you are buying from" in J(x)["detail"] for x in r), [(x.status_code, J(x).get("detail")) for x in r])
    r1 = requests.post(PROC + "/suppliers", headers=Ad, json=body("qa643 PRO-DYNAMICS technology"), timeout=60)
    r2 = requests.post(PROC + "/suppliers?different_company=1", headers=Ad, json=body("QA643 ProDynamics Technology Co. LLC"), timeout=60)
    r3 = requests.post(PROC + "/suppliers", headers=Ad, json=body("QA643 Quite Another Name LLC", trn="100000000000643"), timeout=60)
    ok("the same company spelt another way is refused — it names the card already on the list (also with 'different company' ticked) — and so is another name with the same TRN",
       [x.status_code for x in (r1, r2, r3)] == [409, 409, 409] and all(J(x).get("code") == "same_supplier" for x in (r1, r2, r3)) and J(r1)["supplier"]["supplier_id"] in (A, B)
       and "already on the supplier list as QA643 Pro" in J(r1)["detail"] and J(r3)["supplier"]["supplier_id"] == A and "the same TRN" in J(r3)["detail"], [(x.status_code, J(x)) for x in (r1, r2, r3)])
    r4 = requests.post(PROC + "/suppliers", headers=Ad, json=body(COUSIN, phone="04 000 6439"), timeout=60)
    ok("another name with the same phone: stopped with 'looks like … — add a new one only if it really is a different company'",
       r4.status_code == 409 and J(r4).get("code") == "likely_same_supplier" and J(r4)["supplier"]["supplier_id"] == D and "the same phone number" in J(r4)["detail"]
       and db.proc_suppliers.count_documents({}) == n0, (r4.status_code, J(r4)))
    r5 = requests.post(PROC + "/suppliers?different_company=1", headers=Ad, json=body(COUSIN, phone="04 000 6439"), timeout=60)
    new = J(r5)
    ok("…confirmed as a different company: added, and the two are never offered for a merge",
       r5.status_code == 200 and new.get("name") == COUSIN and new.get("not_same_as") == [D] and new["supplier_id"] in (sup(D).get("not_same_as") or []) and db.proc_suppliers.count_documents({}) == n0 + 1
       and not any({s["supplier_id"] for s in g["suppliers"]} >= {D, new["supplier_id"]} for g in J(requests.get(PROC + "/supplier-duplicates", headers=Ad, timeout=60))["groups"]), (r5.status_code, new))
    r6 = requests.post(PROC + "/suppliers", headers=Mg, json=body("QA643 Never Added LLC"), timeout=60)
    ok("someone who may not add suppliers still cannot (403)", r6.status_code == 403, (r6.status_code, J(r6)))


# ───────────────────────── 4 · never a PO, an outside PO or a bill without a real supplier ─────────────────────────
async def po_part(Ad):
    from routes import procurement as P
    r1 = requests.post(f"{PROC}/requisitions/{PR}/convert-to-po", headers=Ad, json={"supplier_id": C}, timeout=60)
    r2 = requests.post(f"{PROC}/purchase-orders/{PO_S}/issue", headers=Ad, json={}, timeout=60)
    ok("no PO is raised for a card called 'Online Subscription' and its draft PO cannot be issued — 'rename this card to the company you are buying from'",
       r1.status_code == 400 and r2.status_code == 400 and all("is not a supplier" in J(x)["detail"] and "rename this card" in J(x)["detail"] for x in (r1, r2))
       and db.proc_purchase_orders.find_one({"po_id": PO_S})["status"] == "draft" and not db.proc_requisitions.find_one({"pr_id": PR}).get("po_id"), [(x.status_code, J(x).get("detail")) for x in (r1, r2)])
    r3 = requests.post(f"{PROC}/requisitions/{PR}/external-po", headers=Ad, data={"po_number": "QA643PO1"}, timeout=60)
    r4 = requests.post(f"{PROC}/requisitions/{PR}/external-po", headers=Ad, data={"po_number": "QA643PO1", "supplier_name": "Subscription"}, timeout=60)
    ok("an outside PO is not recorded without a supplier, nor with 'Subscription' as the supplier",
       r3.status_code == 400 and "Which supplier is this PO for" in J(r3)["detail"] and r4.status_code == 400 and "is not a supplier" in J(r4)["detail"]
       and not db.proc_requisitions.find_one({"pr_id": PR}).get("external_po"), [(x.status_code, J(x).get("detail")) for x in (r3, r4)])
    settings = await P.get_settings()
    out = []
    for nm in ("Subscription", "QA643 Real Courier LLC"):
        try:
            f = await P._request_fields(P.RequisitionIn(branch="QA643 STORE", request_type="bill", bill=P.BillIn(supplier_name=nm, bill_no="QA643-X", amount_incl_vat=10)), ADM, settings)
            out.append(("ok", (f.get("bill") or {}).get("supplier_name")))
        except P.HTTPException as e:
            out.append((e.status_code, e.detail))
    ok("a bill request 'from Subscription' is refused; a bill from a real company passes as before", out[0][0] == 400 and "is not a supplier" in out[0][1] and out[1] == ("ok", "QA643 Real Courier LLC"), out)


# ───────────────────────── 5 · scanned quotation · Excel import ─────────────────────────
async def scan_part():
    from helpers import supplier_same as S
    from routes import procurement_billscan as BS
    from routes import procurement_quotescan as QS
    from routes import procurement_suppliers_import as IMP
    n0 = db.proc_suppliers.count_documents({})
    got = []
    for kw in ({"name": "QA643 PRODYNAMICS TECHNOLOGY"}, {"name": "QA643 Wholly Different Name", "trn": "100000000000643"}):
        s = await QS._supplier_for(QS.CreateSupplier(**kw), ADM, "QA643-Q-9")
        got.append(s["supplier_id"])
    try:
        await QS._supplier_for(QS.CreateSupplier(name="SUBSCRIPTION"), ADM, "QA643-Q-9")
        refused = None
    except QS.HTTPException as e:
        refused = (e.status_code, e.detail)
    ok("a scanned quotation from the same company printed another way (or with the same TRN) goes on the card already there — no new supplier; 'SUBSCRIPTION' as the sender is refused",
       got[0] in (A, B) and got[1] == A and refused and refused[0] == 400 and "is not a supplier" in refused[1] and db.proc_suppliers.count_documents({}) == n0, (got, refused))
    h1 = await S.same_company("QA643 PRO DYNAMICS TECH. L.L.C", "", "04 000 6430", "someone@qa643-pdt.test")
    h2 = await S.same_company("QA643 Nobody Knows", "", "", "x@gmail.com")
    m = await BS._match_supplier("qa643 prodynamics TECHNOLOGY llc")
    ok("on the scan's review screen the existing card is offered by phone / company e-mail even when the printed name differs; an unknown company gets none; a scanned bill finds the card by its name too",
       h1 and h1["supplier_id"] in (A, B) and h1["why"] in ("the same phone number", "the same company e-mail (@qa643-pdt.test)") and h2 is None and (m or {}).get("supplier_id") in (A, B), (h1, h2, m))
    plan = await IMP.plan_import([["Supplier name", "Phone"], ["Subscription", ""], ["QA643 PRODYNAMICS TECHNOLOGY LLC", "+971 4 000 6430"], ["QA643 Never Seen Before LLC", ""]])
    acts = [(p["name"], p["action"], p.get("reason", "")) for p in plan["plan"]]
    ok("Excel import: 'Subscription' is skipped as not a company, the other spelling matches the card already there, only the really new one would be created",
       acts[0][1] == "skipped" and "not a company name" in acts[0][2] and acts[1][1] in ("updated", "unchanged") and acts[2][1] == "created" and plan["counts"]["created"] == 1, acts)


# ───────────────────────── 6 · renaming the 'Subscription' card ─────────────────────────
def rename_part(Ad):
    put = lambda sid, **kw: requests.put(f"{PROC}/suppliers/{sid}", headers=Ad, json={**{k: v for k, v in sup(sid).items() if k in ("name", "country", "trn", "phone", "email", "contact_person", "is_active")}, **kw}, timeout=60)   # noqa: E731
    r1 = put(C, phone="+971 50 643 0001")
    r2 = put(F, is_active=False)
    ok("the card called 'Online Subscription' cannot be saved under that name — but a not-a-company card can be switched off", r1.status_code == 400 and "is not a supplier" in J(r1)["detail"] and r2.status_code == 200
       and sup(F)["is_active"] is False and not sup(C).get("phone"), (r1.status_code, J(r1).get("detail"), r2.status_code))
    r3 = put(C, name="QA643 Canva Pty Ltd")
    po = db.proc_purchase_orders.find_one({"po_id": PO_S}, {"_id": 0})
    ok("renamed to the real seller: saved, and its draft PO carries the new name (with a line in the PO history)",
       r3.status_code == 200 and sup(C)["name"] == "QA643 Canva Pty Ltd" and po["supplier"]["name"] == "QA643 Canva Pty Ltd" and po["history"][-1]["action"] == "supplier_renamed"
       and "Online Subscription → QA643 Canva Pty Ltd" in po["history"][-1]["note"], (r3.status_code, J(r3).get("detail"), po["supplier"]["name"]))
    r4 = requests.post(f"{PROC}/purchase-orders/{PO_S}/issue", headers=Ad, json={}, timeout=60)
    ok("…after the rename the 'not a supplier' stop is gone (the PO now waits for its own steps only)", "is not a supplier" not in str(J(r4).get("detail")), (r4.status_code, J(r4).get("detail")))
    r5 = put(E, name="QA643 Sister Trading")
    ok("a card cannot be renamed into a company that already has a card", r5.status_code == 409 and "already on the supplier list as QA643 Sister Trading FZE" in J(r5)["detail"] and sup(E)["name"] == "QA643 Brother General Trading",
       (r5.status_code, J(r5).get("detail")))


# ───────────────────────── 7 · the merge ─────────────────────────
async def merge_part(Ad, Mg):
    from routes import procurement_quotescan as QS
    M = PROC + "/supplier-duplicates/merge"
    r = [requests.post(M, headers=Mg, json={"keep_id": A, "merge_id": B}, timeout=60), requests.post(M, headers=Ad, json={"keep_id": A, "merge_id": A}, timeout=60),
         requests.post(M, headers=Ad, json={"keep_id": F, "merge_id": B}, timeout=60), requests.post(M, headers=Ad, json={"keep_id": A, "merge_id": G}, timeout=60),
         requests.post(M, headers=Ad, json={"keep_id": A, "merge_id": "qa643-nobody"}, timeout=60)]
    ok("merge is for the Procurement team only (manager 403); not a card with itself, not INTO a not-a-company card, not an AED card with a USD card, not an unknown card",
       [x.status_code for x in r] == [403, 400, 400, 400, 404] and "is not a supplier" in J(r[2])["detail"] and "ordered in AED" in J(r[3])["detail"] and sup(B)["is_active"] is True,
       [(x.status_code, J(x).get("detail")) for x in r])
    before = {k: sup(A).get(k) for k in ("email", "phone", "contact_person", "trn", "address")}
    d = J(requests.post(M, headers=Ad, json={"keep_id": A, "merge_id": B, "dry_run": True}, timeout=60))
    ok("the preview says what moves (2 POs, 1 quotation, 1 bill, the request that chose it, the bill request), what the kept card takes (website) and what is not carried over (the other e-mail and contact) — and changes nothing",
       d.get("dry_run") is True and d["moves"] == {"purchase orders": 2, "quotations": 1, "bills": 1, "requests with this supplier chosen": 1, "bill requests": 1} and d["filled"] == ["website"]
       and d["dropped"] == {"contact person": "Mr QA Fayiz Ali", "mobile": "+97140006430", "e-mail": "fayiz@qa643-pdt.test"} and sup(B)["is_active"] is True and not sup(B).get("merged_into")
       and db.proc_purchase_orders.count_documents({"supplier_id": B}) == 2, d)
    r = requests.post(M, headers=Ad, json={"keep_id": A, "merge_id": B}, timeout=60)
    pd, pr_ = (db.proc_purchase_orders.find_one({"po_id": i}, {"_id": 0}) for i in (PO_D, PO_R))
    ok("merged: both POs are under the kept card and show its name; the DRAFT takes the kept card's contact details, the one already received keeps the e-mail it was sent to; each has a line in its history",
       r.status_code == 200 and pd["supplier_id"] == pr_["supplier_id"] == A and pd["supplier"]["name"] == pr_["supplier"]["name"] == NAME_A and pd["supplier"]["code"] == "SUP-QA643A"
       and pd["supplier"]["email"] == "sales@qa643-pdt.test" and pd["supplier"]["trn"] == "100000000000643" and pr_["supplier"]["email"] == "fayiz@qa643-pdt.test"
       and all(p["history"][-1]["action"] == "supplier_merged" and f"{NAME_B} (SUP-QA643B) → {NAME_A} (SUP-QA643A)" in p["history"][-1]["note"] for p in (pd, pr_)), (r.status_code, J(r), pd["supplier"], pr_["supplier"]))
    q, inv, req, bill, scan = (db.proc_quotations.find_one({"quote_id": "qa643-q"}), db.proc_invoices.find_one({"inv_id": "qa643-inv"}), db.proc_requisitions.find_one({"pr_id": PR}),
                               db.proc_requisitions.find_one({"pr_id": BILL}), db.proc_quote_scans.find_one({"scan_id": "qa643-scan"}))
    ok("…and so are its quotation, its bill, the request that chose it, the bill request and the scan",
       (q["supplier_id"], q["supplier_name"]) == (A, NAME_A) and (inv["supplier_id"], inv["supplier_name"]) == (A, NAME_A) and (req["selected_supplier_id"], req["selected_supplier_name"]) == (A, NAME_A)
       and (bill["bill"]["supplier_id"], bill["bill"]["supplier_name"]) == (A, NAME_A) and scan["supplier_match"] == {"supplier_id": A, "name": NAME_A}, (q["supplier_id"], inv["supplier_id"], req["selected_supplier_id"]))
    a, b = sup(A), sup(B)
    aud = db.proc_audit.find_one({"action": "supplier_merged", "entity_id": A}, {"_id": 0}, sort=[("at", -1)]) or {}
    ok("the kept card: nothing of its own overwritten, the missing website filled, the other spelling remembered; the other card is closed and marked merged; the merge is in the audit trail",
       {k: a.get(k) for k in before} == before and a["website"] == "www.qa643-pdt.test" and a["aliases"] == [NAME_B] and a["is_active"] is True
       and b["is_active"] is False and b["merged_into"] == A and b["merged_by"]["employee_id"] == "9001" and "2 purchase orders · 1 quotations · 1 bills" in aud.get("note", "") and "filled: website" in aud.get("note", ""), (a, b, aud))
    g = J(requests.get(PROC + "/supplier-duplicates", headers=Ad, timeout=60))
    lst = {s["supplier_id"]: s for s in J(requests.get(PROC + "/suppliers?include_inactive=true", headers=Ad, timeout=60))["suppliers"]}
    act = {s["supplier_id"] for s in J(requests.get(PROC + "/suppliers", headers=Ad, timeout=60))["suppliers"]}
    ok("after the merge the pair is no longer offered; the closed card is off the supplier list (shown as merged only with 'Show inactive')",
       not any({A, B} & {s["supplier_id"] for s in x["suppliers"]} for x in g["groups"]) and B not in act and A in act and lst[B].get("merged_into") == A, [x["key"] for x in g["groups"]])
    r1 = requests.post(PROC + "/suppliers", headers=Ad, json={"name": NAME_B, "country": "UAE"}, timeout=60)
    r2 = requests.put(f"{PROC}/suppliers/{B}", headers=Ad, json={"name": NAME_B, "is_active": True}, timeout=60)
    r3 = requests.post(M, headers=Ad, json={"keep_id": D, "merge_id": B}, timeout=60)
    s = await QS._supplier_for(QS.CreateSupplier(name=NAME_B), ADM, "QA643-Q-10")
    ok("the closed spelling can never come back: adding it again names the kept card, the closed card cannot be edited / switched on / merged again, and a new scan under the old name lands on the kept card",
       r1.status_code == 409 and f"already on the supplier list as {NAME_A}" in J(r1)["detail"] and r2.status_code == 400 and f"merged into {NAME_A}" in J(r2)["detail"]
       and r3.status_code == 400 and "already merged" in J(r3)["detail"] and s["supplier_id"] == A, [(x.status_code, J(x).get("detail")) for x in (r1, r2, r3)] + [s["supplier_id"]])


# ───────────────────────── 8 · 'different companies — keep both' ─────────────────────────
def not_same_part(Ad, Mg):
    N = PROC + "/supplier-duplicates/not-same"
    r1 = requests.post(N, headers=Mg, json={"supplier_ids": [D, E]}, timeout=60)
    r2 = requests.post(N, headers=Ad, json={"supplier_ids": [D]}, timeout=60)
    r3 = requests.post(N, headers=Ad, json={"supplier_ids": [D, E]}, timeout=60)
    g = J(requests.get(PROC + "/supplier-duplicates", headers=Ad, timeout=60))
    ok("'Different companies — keep both' (Procurement only, two cards at least): the pair is not offered again, both cards stay as they are",
       [r1.status_code, r2.status_code, r3.status_code] == [403, 400, 200] and not any({D, E} <= {s["supplier_id"] for s in x["suppliers"]} for x in g["groups"])
       and E in sup(D)["not_same_as"] and D in sup(E)["not_same_as"] and sup(D)["is_active"] and sup(E)["is_active"], (r1.status_code, r2.status_code, r3.status_code, [x["why"] for x in g["groups"]]))


async def main():
    seq0 = (db.proc_counters.find_one({"key": f"SUP-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0)
    real0 = real_digest()
    seed()
    try:
        Ad, Mg = login("9001"), login("9011")
        rules_part()
        card_part(Ad, Mg)
        add_part(Ad, Mg)
        await po_part(Ad)
        await scan_part()
        rename_part(Ad)
        await merge_part(Ad, Mg)
        not_same_part(Ad, Mg)
    finally:
        finish(seq0)
    left = {"active QA cards": db.proc_suppliers.count_documents({"$or": [{"supplier_id": {"$in": IDS}}, {"name": {"$regex": "^QA643"}}], "is_active": {"$ne": False}}),
            "live QA POs": db.proc_purchase_orders.count_documents({"number": {"$regex": "^PO-QA643"}, "status": {"$ne": "cancelled"}}),
            "live QA requests": db.proc_requisitions.count_documents({"pr_id": {"$in": [PR, BILL]}, "status": {"$ne": "cancelled"}}),
            "SUP counter moved": (db.proc_counters.find_one({"key": f"SUP-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0) != seq0}
    ok("left behind: every QA card switched off, QA POs / requests cancelled, the supplier number counter put back; no real supplier, PO, quotation or bill was touched", not any(left.values()) and real_digest() == real0, left)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)
    for f in FAILS:
        print("  ✗ " + f[:160])


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
