"""pt.590 — payment lock · carry-over · auto-send · service receipt. In-process + HTTP on temp QA docs (self-cleaning)."""
import asyncio, os, sys, requests
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
from routes import procurement as P
from routes import procurement_payreq as PR
from routes import procurement_po_approval as A
from routes import procurement_po_docs as D

B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/"); PW = os.environ["QA_ADMIN_PASSWORD"]
fails = []
def ok(n, c, info=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else str(info)[:300])
    if not c: fails.append(n)

PR_ID, PO_ID = "qa590-pr", "qa590-po"
kicked = []
def fake_kick(coro):
    kicked.append(getattr(coro, "__qualname__", str(coro))); coro.close()

async def main():
    A.alerts.kick = fake_kick; P.alerts.kick = fake_kick
    await db.proc_requisitions.delete_one({"pr_id": PR_ID}); await db.proc_purchase_orders.delete_one({"po_id": PO_ID})
    await db.proc_requisitions.insert_one({"pr_id": PR_ID, "number": "PR-QA590", "request_type": "purchase", "status": "po_created", "branch": "HO", "po_id": PO_ID,
        "requested_by": {"employee_id": "9013", "name": "QA-STAFF (TEST)"}, "supply_kind": "service", "selected_supplier_id": "S590", "approved_est_total": 1050.0, "est_total": 1050.0,
        "approvals": [{"stage": "pending_category_head", "action": "approved", "by": {"employee_id": "9011", "name": "QA-MANAGER"}, "at": "2026-11-21T10:00:00+00:00"},
                      {"stage": "pending_operations", "action": "approved", "by": {"employee_id": "9001", "name": "QA-ADMIN"}, "on_behalf_of": [{"employee_id": "9012", "name": "QA-OPS"}], "at": "2026-11-21T11:00:00+00:00"}],
        "lines": [], "history": [], "created_at": "2026-11-21T09:00:00+00:00"})
    base_po = {"po_id": PO_ID, "number": "PO-QA590", "pr_id": PR_ID, "pr_number": "PR-QA590", "status": "draft", "branch": "HO", "supplier_id": "S590",
               "supplier": {"name": "QA-TEST-590 Supplier", "email": "qa590@example.com"}, "currency": "AED", "total": 1000.0, "total_aed": 1000.0, "subtotal": 952.38,
               "lines": [{"line_id": "L1", "description": "QA insurance policy", "qty": 1, "unit": "pcs", "unit_price": 1000.0, "total": 1000.0, "received_qty": 0}],
               "requested_by": {"employee_id": "9013", "name": "QA-STAFF (TEST)"}, "created_by": {"employee_id": "9001", "name": "QA-ADMIN"}, "history": [], "created_at": "2026-11-21T12:00:00+00:00"}
    await db.proc_purchase_orders.insert_one(dict(base_po))
    # A — payment lock
    po = {**base_po, "status": "issued"}
    ok("locked when not accepted", bool(await PR.payment_lock(po)))
    ok("open when accepted", await PR.payment_lock({**po, "supplier_ack": {"status": "confirmed"}}) is None)
    ok("open for bills", await PR.payment_lock({**po, "is_bill": True}) is None)
    ok("open when released", await PR.payment_lock({**po, "payment_release": {"by": {}}}) is None)
    ok("open when partly received", await PR.payment_lock({**po, "lines": [{"received_qty": 1}]}) is None)
    # B — carry-over
    st = lambda: [{"label": "Checked", "employee_id": "9011", "name": "QA-MANAGER", "state": "waiting"}, {"label": "Approved", "employee_id": "9012", "name": "QA-OPS", "state": "waiting"},
                  {"label": "Owner", "employee_id": "9555", "name": "QA-OWNER", "state": "waiting"}]
    s1 = st(); note = await A._carry_over(base_po, s1)
    ok("carried 2 of 3", [x["state"] for x in s1] == ["approved", "approved", "waiting"] and "Carried over" in note, (note, s1))
    s2 = st(); note = await A._carry_over({**base_po, "supplier_id": "OTHER"}, s2)
    ok("other supplier → asked again", all(x["state"] == "waiting" for x in s2) and "supplier" in note, note)
    s3 = st(); note = await A._carry_over({**base_po, "total_aed": 1100.0}, s3)
    ok("higher total → asked again", all(x["state"] == "waiting" for x in s3) and "higher" in note, note)
    s4 = st(); note = await A._carry_over({**base_po, "total_aed": 1050.9}, s4)
    ok("within AED 1 → carried", s4[0]["state"] == "approved", note)
    # C — start() / decide()
    settings = await P.get_settings()
    orig_chain = A.chain_for
    async def chain_all(po): return [{"label": "Checked", "employee_id": "9011", "name": "QA-MANAGER", "state": "waiting", "at": None, "by": None, "via": None, "note": None},
                                     {"label": "Approved", "employee_id": "9012", "name": "QA-OPS", "state": "waiting", "at": None, "by": None, "via": None, "note": None}]
    A.chain_for = chain_all
    kicked.clear()
    r = await A.start(dict(base_po), {"employee_id": "9001", "name": "QA-ADMIN"}, settings)
    ok("all carried → approved at once", r["approval"]["status"] == "approved" and r["approval"]["current"] is None, r["approval"])
    ok("auto send kicked", any("auto_issue_and_send" in k for k in kicked), kicked)
    async def chain_mid(po): return [{"label": "Checked", "employee_id": "9555", "name": "QA-OWNER", "state": "waiting", "at": None, "by": None, "via": None, "note": None},
                                     {"label": "Approved", "employee_id": "9011", "name": "QA-MANAGER", "state": "waiting", "at": None, "by": None, "via": None, "note": None},
                                     {"label": "Final", "employee_id": "9777", "name": "QA-FINAL", "state": "waiting", "at": None, "by": None, "via": None, "note": None}]
    A.chain_for = chain_mid
    await db.proc_purchase_orders.update_one({"po_id": PO_ID}, {"$unset": {"approval": ""}})
    r = await A.start(dict(base_po), {"employee_id": "9001", "name": "QA-ADMIN"}, settings)
    ok("first waiting = 0, middle carried", r["approval"]["current"] == 0 and r["approval"]["steps"][1]["state"] == "approved", r["approval"])
    po_now = await db.proc_purchase_orders.find_one({"po_id": PO_ID}, {"_id": 0})
    msg = await A.decide(po_now, "9555", "approve")
    po_now = await db.proc_purchase_orders.find_one({"po_id": PO_ID}, {"_id": 0})
    ok("decide skips the carried box", po_now["approval"]["current"] == 2 and po_now["approval"]["status"] == "pending", (msg, po_now["approval"]["current"]))
    kicked.clear()
    msg = await A.decide(po_now, "9777", "approve")
    po_now = await db.proc_purchase_orders.find_one({"po_id": PO_ID}, {"_id": 0})
    ok("last box → approved + auto send", po_now["approval"]["status"] == "approved" and any("auto_issue_and_send" in k for k in kicked), (msg, kicked))
    await db.proc_purchase_orders.update_one({"po_id": PO_ID}, {"$set": {"approval_ever_rejected": True}})
    r = await A.start(await db.proc_purchase_orders.find_one({"po_id": PO_ID}, {"_id": 0}), {"employee_id": "9001", "name": "QA-ADMIN"}, settings)
    ok("after a rejection nothing is carried", all(s["state"] == "waiting" for s in r["approval"]["steps"]), r["approval"]["steps"])
    A.chain_for = orig_chain
    # D — auto issue + send
    await db.proc_purchase_orders.update_one({"po_id": PO_ID}, {"$set": {"approval": {"status": "approved", "steps": [], "current": None, "round": 1}}, "$unset": {"approval_ever_rejected": ""}})
    orig = (D.signature_status, D.check_and_nudge, D.supplier_to, D.send_po_email)
    async def sig_no(po): return {"complete": False, "missing": [{"label": "Approved by", "name": "QA-OPS"}], "signers": []}
    async def sig_yes(po): return {"complete": True, "missing": [], "signers": []}
    async def nudge(po, s, actor=None): return {}
    async def to_none(po): return []
    async def to_yes(po): return ["qa590@example.com"]
    sent = []
    async def fake_send(po, actor, settings, **kw): sent.append(po["status"]); return {"status": "sent (fake)"}
    D.signature_status, D.check_and_nudge, D.supplier_to, D.send_po_email = sig_no, nudge, to_none, fake_send
    D.missing_text = getattr(D, "missing_text")
    try:
        r = await D.auto_issue_and_send(PO_ID); ok("signatures missing → skipped", r and "Signatures missing" in str(r.get("skipped")), r)
        D.signature_status = sig_yes
        r = await D.auto_issue_and_send(PO_ID); ok("no e-mail → skipped", r and "e-mail" in str(r.get("skipped")), r)
        D.supplier_to = to_yes
        r = await D.auto_issue_and_send(PO_ID)
        po_now = await db.proc_purchase_orders.find_one({"po_id": PO_ID}, {"_id": 0})
        ok("issued + sent", po_now["status"] == "issued" and sent == ["issued"] and po_now.get("payment_due_date"), (r, po_now["status"], sent, po_now.get("payment_due_date")))
        ok("history says why skipped", sum(1 for h in po_now["history"] if h.get("action") == "auto_send_skipped") == 2)
    finally:
        D.signature_status, D.check_and_nudge, D.supplier_to, D.send_po_email = orig

    # E/F/G — HTTP: payment lock, release, supply kind, service receipt
    h = {"Authorization": "Bearer " + requests.post(f"{B}/api/login", json={"employee_id": "9001", "password": PW}, timeout=60).json()["access_token"]}
    g = requests.get(f"{B}/api/procurement/purchase-orders/{PO_ID}", headers=h, timeout=60).json()
    ok("GET po: service + locked", g.get("supply_kind") == "service" and g["payment_lock"]["locked"] and not g["payment_lock"]["can_release"], (g.get("supply_kind"), g.get("payment_lock")))
    r = requests.post(f"{B}/api/procurement/purchase-orders/{PO_ID}/payment-requests", headers=h, json={"kind": "advance", "pct": 50}, timeout=60)
    ok("ask for payment → 400 locked", r.status_code == 400 and "not accepted" in r.text, r.text)
    r = requests.post(f"{B}/api/procurement/purchase-orders/{PO_ID}/payment-release", headers=h, json={"reason": "qa test release"}, timeout=60)
    ok("9001 cannot release → 403", r.status_code == 403, r.text)
    r = requests.post(f"{B}/api/procurement/requisitions/{PR_ID}/supply-kind", headers=h, json={"kind": "goods"}, timeout=60)
    ok("switch to goods", r.status_code == 200 and r.json().get("supply_kind") == "goods", r.text[:200])
    r = requests.post(f"{B}/api/procurement/requisitions/{PR_ID}/supply-kind", headers=h, json={"kind": "service"}, timeout=60)
    ok("switch back to service", r.status_code == 200 and r.json().get("supply_kind") == "service" and r.json().get("can_set_supply_kind") is True, r.text[:200])
    r = requests.post(f"{B}/api/procurement/purchase-orders/{PO_ID}/grn", headers=h, json={"lines": [{"line_id": "L1", "received_qty": 1}], "notes": "policy received"}, timeout=90)
    ok("service receipt posted", r.status_code == 200 and r.json().get("service") is True, r.text[:300])
    grn_no = r.json().get("number") if r.ok else None
    mv = await db.proc_stock_movements.count_documents({"ref_number": grn_no}) if grn_no else -1
    ok("no stock movement for a service", mv == 0, mv)
    prd = requests.get(f"{B}/api/procurement/requisitions/{PR_ID}", headers=h, timeout=60).json()
    ok("PR says Service received + cannot switch", prd.get("status_label") == "Service received" and prd.get("can_set_supply_kind") is False, (prd.get("status_label"), prd.get("can_set_supply_kind")))
    g = requests.get(f"{B}/api/procurement/purchase-orders/{PO_ID}", headers=h, timeout=60).json()
    ok("lock opens after receipt", g["payment_lock"]["locked"] is False, g["payment_lock"])
    r = requests.post(f"{B}/api/procurement/requisitions", headers=h, json={"branch": "HO", "request_type": "purchase", "lines": [{"description": "qa", "qty": 1, "est_unit_price": 1}], "submit": True}, timeout=60)
    ok("submit without goods/service → 400", r.status_code == 400 and "goods or a service" in r.text, r.text[:200])
    r = requests.post(f"{B}/api/procurement/requisitions", headers=h, json={"branch": "HO", "request_type": "purchase", "supply_kind": "xyz", "lines": [{"description": "qa", "qty": 1, "est_unit_price": 1}], "submit": True}, timeout=60)
    ok("bad kind → 400", r.status_code == 400 and "Goods or Service" in r.text, r.text[:200])
    # cleanup
    if grn_no:
        await db.proc_grns.delete_one({"number": grn_no})
    await db.proc_purchase_orders.delete_one({"po_id": PO_ID}); await db.proc_requisitions.delete_one({"pr_id": PR_ID})
    print("FAILS:", fails)

asyncio.run(main())
