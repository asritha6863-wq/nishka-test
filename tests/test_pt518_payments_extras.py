"""pt.518 — one-tap company WhatsApp to the supplier, payment reminders (3 working days, Mon–Sat, 09:00–19:00 UAE, buyer copied),
paid vs unpaid board, supplier payment statement (PDF + e-mail + WhatsApp note). QA PO PO-2099-9516 from _pt516_po_seed.py.
Run: RUN_LIVE_DATA=1 python3 -m pytest tests/test_pt518_payments_extras.py -p no:xdist -s   (self-cleaning)"""
import ast
import json
import os
import subprocess
import sys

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


@pytest.fixture(scope="module", autouse=True)
def seeded():
    out = subprocess.run([sys.executable, SEED], capture_output=True, text=True, timeout=120).stdout.strip().splitlines()
    ST.update(ast.literal_eval(out[-1]))
    ST["ctr"] = (DB.proc_counters.find_one({"key": "PAYRQ-2026"}) or {}).get("seq", 0)
    ST["s"] = {e: login(e) for e in ("9001", "9011", "9013")}
    yield
    DB.users.update_many({"employee_id": {"$in": ["9011", "9012", "9001"]}}, {"$set": {"signature": None}})
    pos = [ST["po_id"], ST["inbox_po_id"]]
    reqs = [r["req_id"] for r in DB.proc_payment_requests.find({"po_id": {"$in": pos}}, {"req_id": 1})]
    DB.approval_links.delete_many({"kind": "payreq", "ref": {"$in": reqs}})
    DB.approval_requests.delete_many({"kind": "payreq", "ref": {"$in": reqs}})
    DB.proc_payment_requests.delete_many({"po_id": {"$in": pos}})
    DB.notifications.delete_many({"$or": [{"reference_id": {"$in": pos}}, {"title": {"$regex": "PO-2099-9516|PAYRQ-2026"}, "recipient_employee_id": {"$in": ["9001", "9011", "9012", "9013"]}}]})
    if not DB.proc_payment_requests.find_one({"number": {"$gt": f"PAYRQ-2026-{int(ST['ctr']):04d}"}}):  # never rewind past a real request
        DB.proc_counters.update_one({"key": "PAYRQ-2026"}, {"$set": {"seq": ST["ctr"]}})
    DB.proc_files.delete_many({"name": "qa-slip.png", "uploaded_by.employee_id": "9001"})  # pt.519 QA slips
    subprocess.run([sys.executable, SEED, "--remove"], capture_output=True, text=True, timeout=120)


def S(e):
    return ST["s"][e]


PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8cf000000020001e221bc330000000049454e44ae426082")


def _slip():
    """pt.519 — the payment slip is required to mark a payment paid."""
    r = S("9001").post(f"{API}/attachments", files={"file": ("qa-slip.png", PNG, "image/png")}, timeout=90)
    assert r.status_code == 200, r.text
    return r.json()["file_id"]


def _py(code: str) -> list:
    pre = f"import asyncio,sys,json;sys.path.insert(0,'{BACK}')\nfrom dotenv import load_dotenv;load_dotenv('{BACK}/.env')\n"
    out = subprocess.run([sys.executable, "-c", pre + code], capture_output=True, text=True, timeout=120, cwd=BACK)
    last = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""
    assert last.startswith("["), out.stderr[-2000:]
    return json.loads(last)


def test_01_whatsapp_one_tap_send():
    strokes = {"strokes": [[[10, 10], [40, 30], [80, 20], [120, 40], [160, 25], [200, 45]]], "width": 300, "height": 120}
    for e in ("9011", "9012", "9001"):
        assert S("9001").post(f"{BASE_URL}/api/users/{e}/signature/draw", json=strokes, timeout=60).status_code == 200
    r = S("9011").post(f"{API}/purchase-orders/{ST['inbox_po_id']}/whatsapp-supplier", json={"mode": "send"}, timeout=90)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["mode"] == "send" and d["status"] == "skipped (QA PO)" and d["phone"] == "971500009516", d
    assert "http" not in d["text"] and "confirm the order through the e-mail" in d["text"]
    po = DB.proc_purchase_orders.find_one({"po_id": ST["inbox_po_id"]}, {"supplier_whatsapps": 1})
    assert po["supplier_whatsapps"][-1]["mode"] == "send" and po["supplier_whatsapps"][-1]["status"] == "skipped (QA PO)"


def test_02_statement_needs_a_payment_then_board():
    r = S("9011").post(f"{API}/purchase-orders/{ST['inbox_po_id']}/payment-statement/send", json={}, timeout=90)
    assert r.status_code == 400 and "No payment" in r.text, r.text
    rec = S("9011").post(f"{API}/purchase-orders/{ST['inbox_po_id']}/payment-requests", json={"kind": "advance", "pct": 50}, timeout=90).json()["request"]
    ST["adv"] = rec["req_id"]
    assert S("9001").post(f"{API}/payment-requests/{rec['req_id']}/approve", json={}, timeout=90).status_code == 200
    assert S("9001").post(f"{API}/payment-requests/{rec['req_id']}/paid", json={"payment_ref": "QA518-TT1", "file_id": _slip()}, timeout=90).status_code == 200
    rec2 = S("9011").post(f"{API}/purchase-orders/{ST['inbox_po_id']}/payment-requests", json={"kind": "advance", "amount": 40}, timeout=90).json()["request"]
    ST["open"] = rec2["req_id"]
    assert S("9013").get(f"{API}/payments/board", timeout=60).status_code == 403
    b = S("9001").get(f"{API}/payments/board", timeout=90).json()
    g = next(x for x in b["rows"] if x["supplier"] == "QA516 Supplier")
    p = next(x for x in g["pos"] if x["number"] == "PO-2099-9516")
    assert p["advances_paid"] == 157.5 and p["balance_due"] == 157.5 and p["awaiting_approval"] == 40.0 and p["to_pay"] == 0, p
    assert g["advances_paid"] >= 157.5 and b["totals"]["balance_due"] >= 157.5
    me = S("9001").get(f"{API}/me", timeout=60).json()
    assert me["can_payments_board"] is True
    m13 = S("9013").get(f"{API}/me", timeout=60)
    assert m13.status_code == 403 or m13.json()["can_payments_board"] is False
    assert S("9011").get(f"{API}/purchase-orders/{ST['inbox_po_id']}", timeout=90).json()["can_send_statement"] is True


def test_03_statement_pdf_and_send():
    r = S("9011").get(f"{API}/purchase-orders/{ST['inbox_po_id']}/payment-statement.pdf", timeout=90)
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and "application/pdf" in r.headers["content-type"], r.status_code
    r = S("9013").post(f"{API}/purchase-orders/{ST['inbox_po_id']}/payment-statement/send", json={}, timeout=90)
    assert r.status_code in (403, 404), r.text
    r = S("9011").post(f"{API}/purchase-orders/{ST['inbox_po_id']}/payment-statement/send", json={}, timeout=90)
    assert r.status_code == 200, r.text
    rec = r.json()["record"]
    assert rec["email"] == "skipped (QA PO)" and rec["whatsapp"] == "skipped (QA PO)" and rec["to"] == "qa516-supplier@example.com" and rec["paid"] == 157.5 and rec["balance"] == 157.5, rec
    po = DB.proc_purchase_orders.find_one({"po_id": ST["inbox_po_id"]}, {"payment_statements": 1})
    assert len(po["payment_statements"]) == 1


def test_04_working_days_and_window():
    res = _py("from datetime import datetime,timezone\nfrom routes.procurement_payreq import working_days_since as w, in_remind_window as iw\n"
              "u=lambda s: datetime.fromisoformat(s)\n"
              "print(json.dumps([w('2026-11-16T06:00:00+00:00',u('2026-11-19T06:00:00+00:00')), w('2026-11-14T06:00:00+00:00',u('2026-11-17T06:00:00+00:00')),"
              "w('2026-11-21T06:00:00+00:00',u('2026-11-24T06:00:00+00:00')),"
              "iw(u('2026-11-15T06:00:00+00:00')), iw(u('2026-11-16T04:59:00+00:00')), iw(u('2026-11-16T05:00:00+00:00')), iw(u('2026-11-16T14:59:00+00:00')), iw(u('2026-11-16T15:00:00+00:00')), iw(u('2026-11-21T10:00:00+00:00'))]))\n")
    # Mon→Thu = 3 · Sat→Tue = 2 (Sunday off) · Sat→Tue = 2 · Sunday no · Mon 08:59 no · 09:00 yes · 18:59 yes · 19:00 no · Saturday 14:00 yes
    assert res == [3, 2, 2, False, False, True, True, False, True], res


def test_05_reminders_due_cc_and_repeat():
    DB.proc_payment_requests.update_one({"req_id": ST["open"]}, {"$set": {"approver_ids": ["9012"], "requested_at": "2026-11-16T06:00:00+00:00"}})
    code = ("from datetime import datetime\nimport routes.procurement_payreq as pq, routes.email_service as es\n"
            "cap=[]\n"
            "async def fp(ids, po):\n  return [{'employee_id':str(i),'email':f'{i}@x.test','name':'QA'} for i in ids if i]\n"
            "async def fm(to,subj,html,att,cc=None):\n  cap.append([to,cc,subj]);return {'success':True}\n"
            "pq._people=fp;es.send_email_with_attachments=fm\n"
            f"R=['{ST['open']}']\n"
            "async def m():\n"
            "  u=lambda s: datetime.fromisoformat(s)\n"
            "  early=await pq.run_payment_reminders(dry_run=True, now=u('2026-11-18T06:00:00+00:00'), req_ids=R)\n"
            "  sun=await pq.run_payment_reminders(now=u('2026-11-22T06:00:00+00:00'), req_ids=R)\n"
            "  r1=await pq.run_payment_reminders(now=u('2026-11-19T06:00:00+00:00'), req_ids=R)\n"
            "  again=await pq.run_payment_reminders(now=u('2026-11-20T06:00:00+00:00'), req_ids=R)\n"
            "  r2=await pq.run_payment_reminders(now=u('2026-11-23T06:00:00+00:00'), req_ids=R)\n"
            f"  mine=lambda r: [x for x in r.get('results',[]) if x['req_id']=='{ST['open']}']\n"
            "  print(json.dumps([len(mine(early)), sun.get('skipped',''), mine(r1), len(mine(again)), mine(r2), [c for c in cap if 'PO-2099-9516' in c[2]]]))\n"
            "asyncio.run(m())\n")
    early, sun, r1, again, r2, mails = _py(code)
    assert early == 0, "reminded before 3 working days"
    assert "Sunday" in sun
    assert len(r1) == 1 and r1[0]["stage"] == "requested" and r1[0]["n"] == 1 and r1[0]["to"] == ["9012"] and r1[0]["cc"] == ["9011"], r1
    assert again == 0, "repeated before 3 more working days"
    assert len(r2) == 1 and r2[0]["n"] == 2 and r2[0]["waited_wd"] == 6, r2
    assert mails[0][0] == ["9012@x.test"] and mails[0][1] == ["9011@x.test"] and "Reminder #1" in mails[0][2], mails
    rec = DB.proc_payment_requests.find_one({"req_id": ST["open"]})
    assert len(rec["reminders"]) == 2 and rec["last_reminder"]["requested"]["n"] == 2
    # approved → Accounts (payers) get it, counted from the approval time
    DB.proc_payment_requests.update_one({"req_id": ST["open"]}, {"$set": {"status": "approved", "approved_at": "2026-11-23T06:00:00+00:00"}})
    code2 = code.replace("early=await pq.run_payment_reminders(dry_run=True, now=u('2026-11-18T06:00:00+00:00'), req_ids=R)", "early=await pq.run_payment_reminders(dry_run=True, now=u('2026-11-25T06:00:00+00:00'), req_ids=R)")
    early2 = _py(code2)[0]
    assert early2 == 0
    paid = _py("import routes.procurement_payreq as pq\nfrom datetime import datetime\n"
               "async def fp(ids, po):\n  return [{'employee_id':str(i),'email':f'{i}@x.test'} for i in ids if i]\n"
               "pq._people=fp\n"
               f"async def m():\n  r=await pq.run_payment_reminders(dry_run=True, now=datetime.fromisoformat('2026-11-26T06:00:00+00:00'), req_ids=['{ST['open']}'])\n  print(json.dumps([x for x in r['results'] if x['req_id']=='{ST['open']}']))\n"
               "asyncio.run(m())\n")
    assert len(paid) == 1 and paid[0]["stage"] == "approved" and "081" in paid[0]["to"], paid


def test_06_admin_run_now_is_dry_by_default():
    r = S("9001").post(f"{API}/payment-requests/run-reminders", json={}, timeout=90)
    assert r.status_code == 200 and r.json()["dry_run"] is True, r.text
    assert S("9011").post(f"{API}/payment-requests/run-reminders", json={}, timeout=60).status_code == 403
