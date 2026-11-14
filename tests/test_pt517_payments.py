"""pt.517 — supplier payments: buyer asks → Finance head approves → Accounts pays → supplier + buyer told; balance only after the invoice
is approved; full payment settles the approved invoice. QA PO PO-2099-9516 (issued, raised by QA-MANAGER 9011) from _pt516_po_seed.py.
Real approver / payer (107 / 081) are NEVER contacted for a QA PO — the QA admin 9001 decides / pays on behalf.
Run: RUN_LIVE_DATA=1 python3 -m pytest tests/test_pt517_payments.py -p no:xdist -s   (self-cleaning, PAYRQ counter restored)"""
import ast
import os
import subprocess
import sys
import time

import pymongo
import pytest
from dotenv import dotenv_values

HERE = "/app/backend/tests"
BACK = "/app/backend"
sys.path.insert(0, HERE)
from _qa import BASE_URL, login  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_LIVE_DATA"), reason="live-data test")
API = f"{BASE_URL}/api/procurement"
SEED = os.path.join(HERE, "_pt516_po_seed.py")
ENV = dotenv_values(os.path.join(BACK, ".env"))
DB = pymongo.MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
ST = {}
INV = "qa517-inv"


@pytest.fixture(scope="module", autouse=True)
def seeded():
    out = subprocess.run([sys.executable, SEED], capture_output=True, text=True, timeout=120).stdout.strip().splitlines()
    ST.update(ast.literal_eval(out[-1]))
    ST["ctr"] = (DB.proc_counters.find_one({"key": "PAYRQ-2026"}) or {}).get("seq", 0)
    ST["s"] = {e: login(e) for e in ("9001", "9011", "9012", "9013")}
    yield
    pos = [ST["po_id"], ST["inbox_po_id"]]
    reqs = [r["req_id"] for r in DB.proc_payment_requests.find({"po_id": {"$in": pos}}, {"req_id": 1})]
    DB.approval_links.delete_many({"kind": "payreq", "ref": {"$in": reqs}})
    DB.approval_requests.delete_many({"kind": "payreq", "ref": {"$in": reqs}})
    DB.proc_payment_requests.delete_many({"po_id": {"$in": pos}})
    DB.proc_invoices.delete_many({"inv_id": INV})
    DB.proc_audit.delete_many({"entity_id": INV})
    DB.proc_notify_log.delete_many({"po_id": {"$in": pos}})
    DB.notifications.delete_many({"$or": [{"reference_id": {"$in": pos}}, {"title": {"$regex": "PO-2099-9516|PAYRQ-2026"}, "recipient_employee_id": {"$in": ["9001", "9011", "9012", "9013"]}}]})
    if not DB.proc_payment_requests.find_one({"number": {"$gt": f"PAYRQ-2026-{int(ST['ctr']):04d}"}}):  # never rewind past a real request
        DB.proc_counters.update_one({"key": "PAYRQ-2026"}, {"$set": {"seq": ST["ctr"]}})
    DB.proc_files.delete_many({"name": "qa-slip.png", "uploaded_by.employee_id": "9001"})  # pt.519 QA slips
    subprocess.run([sys.executable, SEED, "--remove"], capture_output=True, text=True, timeout=120)
    print("cleaned", len(reqs), "payment requests")


def S(e):
    return ST["s"][e]


PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8cf000000020001e221bc330000000049454e44ae426082")


def _slip():
    """pt.519 — the payment slip is required to mark a payment paid."""
    r = S("9001").post(f"{API}/attachments", files={"file": ("qa-slip.png", PNG, "image/png")}, timeout=90)
    assert r.status_code == 200, r.text
    return r.json()["file_id"]


def _po(e="9011"):
    r = S(e).get(f"{API}/purchase-orders/{ST['inbox_po_id']}", timeout=90)
    assert r.status_code == 200, r.text
    return r.json()


def _ask(e, body):
    return S(e).post(f"{API}/purchase-orders/{ST['inbox_po_id']}/payment-requests", json=body, timeout=90)


def _act(e, rid, what, body=None):
    return S(e).post(f"{API}/payment-requests/{rid}/{what}", json=body or {}, timeout=90)


def _rec(rid):
    return DB.proc_payment_requests.find_one({"req_id": rid}, {"_id": 0})


def test_01_flags_and_people():
    po = _po()
    p = po["payments"]
    assert po["can_request_payment"] is True and po["can_approve_payment"] is False and po["can_mark_paid"] is False, (po["can_request_payment"], po["can_approve_payment"], po["can_mark_paid"])
    assert p["balance_ready"] is False and p["remaining"] == 315.0
    assert p["approver_names"] == ["Tharique"] and p["payer_names"] == ["Bimal"], (p["approver_names"], p["payer_names"])
    a = _po("9001")
    assert a["can_approve_payment"] is True and a["can_mark_paid"] is True


def test_02_who_may_ask_and_balance_gate():
    assert _ask("9013", {"kind": "advance", "pct": 50}).status_code == 403
    r = _ask("9011", {"kind": "balance"})
    assert r.status_code == 400 and "invoice" in r.text, r.text


def test_03_advance_then_reject():
    r = _ask("9011", {"kind": "advance", "pct": 50, "note": "QA517 advance"})
    assert r.status_code == 200, r.text
    d = r.json()
    rec = d["request"]
    assert rec["status"] == "requested" and rec["amount"] == 157.5 and rec["approver_ids"] == ["107"], rec
    assert "Tharique" in d["message"] and "Bimal" in d["message"], d["message"]
    time.sleep(4)
    assert not DB.approval_requests.find_one({"kind": "payreq", "ref": rec["req_id"], "employee_id": "107"}), "real approver asked for a QA PO"
    assert not DB.notifications.find_one({"recipient_employee_id": {"$in": ["107", "081"]}, "reference_id": ST["inbox_po_id"]})
    assert _act("9011", rec["req_id"], "paid", {"payment_ref": "X"}).status_code == 403
    r = _act("9001", rec["req_id"], "paid", {"payment_ref": "X"})
    assert r.status_code == 400 and "approval" in r.text, r.text
    assert _act("9012", rec["req_id"], "approve").status_code == 403
    assert _act("9001", rec["req_id"], "reject", {"note": "no"}).status_code == 400
    r = _act("9001", rec["req_id"], "reject", {"note": "QA517 wrong amount"})
    assert r.status_code == 200 and "rejected" in r.json()["message"], r.text
    assert _rec(rec["req_id"])["status"] == "rejected"
    assert _po()["payments"]["remaining"] == 315.0


def test_04_advance_approve_pay():
    rec = _ask("9011", {"kind": "advance", "pct": 50}).json()["request"]
    ST["adv"] = rec["req_id"]
    r = _act("9001", rec["req_id"], "approve")
    assert r.status_code == 200 and "Bimal" in r.json()["message"], r.text
    got = _rec(rec["req_id"])
    assert got["status"] == "approved" and "(on behalf)" in got["approved_by"]["name"], got.get("approved_by")
    assert _act("9001", rec["req_id"], "approve").status_code == 400
    assert _act("9001", rec["req_id"], "paid", {"payment_ref": " "}).status_code == 400
    r = _act("9001", rec["req_id"], "paid", {"payment_ref": "QA517-TT1", "note": "QA517"})
    assert r.status_code == 400 and "payment slip" in r.text, r.text
    r = _act("9001", rec["req_id"], "paid", {"payment_ref": "QA517-TT1", "note": "QA517", "file_id": _slip()})
    assert r.status_code == 200, r.text
    assert r.json()["payments"]["paid"] == 157.5 and r.json()["settled_invoices"] == []
    time.sleep(5)
    got = _rec(rec["req_id"])
    assert got["status"] == "paid" and got["payment_ref"] == "QA517-TT1"
    assert got["supplier_notice"]["whatsapp"] == "skipped (QA PO)" and got["supplier_notice"]["email"] == "skipped (QA PO)", got.get("supplier_notice")


def test_05_balance_after_invoice_settles_it():
    po = DB.proc_purchase_orders.find_one({"po_id": ST["inbox_po_id"]}, {"_id": 0})
    DB.proc_invoices.insert_one({"inv_id": INV, "number": "INV-QA517", "supplier_invoice_no": "QA517-SI", "po_id": ST["inbox_po_id"], "po_number": po["number"], "supplier_name": "QA516 Supplier",
                                 "branch": "HAMDAN", "status": "approved", "total": 315.0, "lines": [], "history": [], "created_at": po["created_at"]})
    p = _po()["payments"]
    assert p["balance_ready"] is True and p["remaining"] == 157.5
    r = _ask("9011", {"kind": "balance"})
    assert r.status_code == 200 and r.json()["request"]["amount"] == 157.5, r.text
    rid = r.json()["request"]["req_id"]
    assert _act("9001", rid, "approve").status_code == 200
    r = _act("9001", rid, "paid", {"payment_ref": "QA517-TT2", "file_id": _slip()})
    assert r.status_code == 200 and r.json()["settled_invoices"] == ["INV-QA517"], r.text
    assert DB.proc_invoices.find_one({"inv_id": INV})["status"] == "paid"
    po = _po()
    assert po["payments"]["remaining"] == 0 and po["can_request_payment"] is False
    assert _ask("9011", {"kind": "advance", "pct": 10}).status_code in (400, 403)


def test_06_lists_and_adapter():
    r = S("9001").get(f"{API}/payment-requests?status=all", timeout=60)
    assert r.status_code == 200 and r.json()["can_pay"] is True
    assert S("9013").get(f"{API}/payment-requests", timeout=60).status_code == 403
    inbox = S("9001").get(f"{API}/approvals/inbox", timeout=90).json()
    assert "payments_to_approve" in inbox and "payments_to_pay" in inbox
    code = ("import asyncio,sys,json;sys.path.insert(0,'%s')\n"
            "from dotenv import load_dotenv;load_dotenv('%s/.env')\n"
            "from routes import approval_engine\n"
            "from routes.procurement_po_docs import _chase_text\n"
            "import routes.procurement_payreq as pq, routes.whatsapp_service as ws, routes.email_service as es\n"
            "from routes.procurement import get_settings\n"
            "from database import db\n"
            "cap={}\n"
            "async def fwa(phone,text,context=None):\n  cap['wa']=[phone,text];return {'success':True}\n"
            "async def fmail(to,subj,html,att,cc=None):\n  cap['mail']=[to,subj,len(att),html];return {'success':True}\n"
            "async def notqa(po):\n  return False\n"
            "async def m():\n"
            "  a=approval_engine._adapters()['payreq']\n"
            "  rec=await a.load('%s','')\n"
            "  s=await a.summary(rec,'')\n"
            "  w=await a.waiting(rec,'','107')\n"
            "  ws.send_whatsapp_text=fwa;es.send_email_with_attachments=fmail;pq._is_test=notqa\n"
            "  t=_chase_text({'number':'PO-1','total':10,'supplier_emails':[]},{},2,'x@y.com')\n"
            "  po=await db.proc_purchase_orders.find_one({'po_id':rec['po_id']},{'_id':0})\n"
            "  n=await pq._tell_supplier(po,rec,await get_settings())\n"
            "  print(json.dumps([s['test'],w,s['title'],t,n,cap['wa'],cap['mail'][:3],'QA517-TT1' in cap['mail'][3]]))\n"
            "asyncio.run(m())\n") % (BACK, BACK, ST["adv"])
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, cwd=BACK)
    last = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr[-1500:]
    import json
    test, waiting, title, chase, notice, wa, mail, ref_in_mail = json.loads(last)
    assert test is True and waiting is False and title.startswith("PAYRQ-"), last
    assert "http" not in chase and "x@y.com" in chase and "through the e-mail" in chase, chase
    assert notice["whatsapp"] == "sent" and notice["email"] == "sent", notice
    assert wa[0] == "971500009516" and "50% advance of AED 157.50" in wa[1] and "AED AED" not in wa[1] and "PO-2099-9516" in wa[1] and "QA517-TT1" in wa[1] and "fully paid" in wa[1] and "http" not in wa[1], wa
    assert mail[0] == ["qa516-supplier@example.com"] and "PO-2099-9516" in mail[1] and ref_in_mail, mail
