# pt.582 — PO deliver-to store (address / TL), print-details deliver_branch, spend by store, record supplier e-mail reply, PO e-mail WhatsApp nudge
# Run: cd /app/tests && REACT_APP_BACKEND_URL=... QA_ADMIN_PASSWORD=... python3 -m pytest test_pt582_po_api.py -p no:xdist -v
# Created ids → /tmp/pt582_created.json → ALWAYS clean with `python3 /app/tests/_pt582_cleanup.py`
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PW = os.environ.get("QA_ADMIN_PASSWORD")
API = f"{BASE_URL}/api/procurement"
T = 150
CREATED = "/tmp/pt582_created.json"
STATE = {}
PO4 = "2bff3a1e-211e-4041-b0a0-915c73ee7040"     # PO-2026-0004 MEENA BAZAR (REAL, read only)
PO13 = "862ae25a-7dc6-483a-9169-96e95e90f68c"    # PO-2026-0013 Prime Fit (REAL, preview only)
N = os.environ.get("QA582_N", "1")


def _rec(kind, val):
    d = json.load(open(CREATED)) if os.path.exists(CREATED) else {}
    d.setdefault(kind, []).append(val)
    json.dump(d, open(CREATED, "w"))


@pytest.fixture(scope="module")
def h():
    r = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9001", "password": PW}, timeout=T)
    if r.status_code != 200:
        pytest.skip("login failed")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _po(h, pid):
    r = requests.get(f"{API}/purchase-orders/{pid}", headers=h, timeout=T)
    assert r.status_code == 200, r.text[:300]
    j = r.json()
    return j.get("po") or j


def _mongo(js):
    """Small in-process Mongo helper (QA PO only)."""
    return subprocess.run(["python3", "/app/tests/_pt582_db.py", js], capture_output=True, text=True, timeout=120)


# ── deliver-to on real POs (read only) ──
def test_po4_deliver_to(h):
    po = _po(h, PO4)
    dt = po["deliver_to"]
    print(po["number"], po["branch"], dt)
    assert po["number"] == "PO-2026-0004"
    assert dt["branch"] == "MEENA BAZAR"
    assert "SH 01, ALKHOORY BUILDING, AL SUQ AL KABEER" in dt["address"].upper()
    assert dt["email"] == "meenabazaar@nishkajewellery.com"
    assert dt["trade_licence"] == "1566442"


def test_po4_print_preview(h):
    r = requests.get(f"{API}/purchase-orders/{PO4}/print-preview", headers=h, timeout=T)
    assert r.status_code == 200, r.text[:300]
    c = r.json()
    dt, it = c["deliver_to"], c["invoice_to"]
    print(json.dumps({"deliver_to": dt, "invoice_to": it}, default=str))
    assert "ALKHOORY" in dt["address"].upper() and dt["trade_licence"] == "1566442" and dt["email"] == "meenabazaar@nishkajewellery.com"
    assert "MEENA BAZAR" in dt["name"].upper()
    assert it["trade_licence"] == "1155846" and it["trn"] == "104111705000003"
    assert it["address"] and "ALKHOORY" not in it["address"].upper()


def test_po4_pdf(h):
    r = requests.get(f"{API}/purchase-orders/{PO4}/pdf", headers=h, timeout=T)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    open("/tmp/pt582_po4.pdf", "wb").write(r.content)


def test_po1_meenabazar_spelling(h):
    r = requests.get(f"{API}/purchase-orders", headers=h, params={"q": "PO-2026-0001"}, timeout=T)
    rows = r.json() if isinstance(r.json(), list) else (r.json().get("items") or r.json().get("pos") or r.json().get("purchase_orders") or [])
    row = next((x for x in rows if x.get("number") == "PO-2026-0001"), None)
    if not row:
        pytest.skip("PO-2026-0001 not found in list")
    po = _po(h, row["po_id"])
    print(po["branch"], po["status"], po["deliver_to"])
    assert po["deliver_to"]["branch"] == "MEENA BAZAR" and po["deliver_to"]["trade_licence"] == "1566442"


# ── spend split by store ──
def test_spend_by_branch(h):
    r = requests.get(f"{API}/spend", headers=h, params={"month": "2026-11"}, timeout=T)
    assert r.status_code == 200, r.text[:300]
    d = r.json()
    print("by_branch", d["by_branch"])
    assert isinstance(d["by_branch"], list) and d["by_branch"]
    for b in d["by_branch"]:
        assert set(b) >= {"branch", "value", "n"}
    assert abs(sum(b["value"] for b in d["by_branch"]) - d["total"]) < 1
    for c in d["by_category"]:
        assert "branches" in c
        if c["value"]:
            assert abs(sum(x["value"] for x in c["branches"]) - c["value"]) < 0.05, (c["name"], c["value"], c["branches"])


# ── supplier reply preview on the real PO (nothing recorded) ──
def test_reply_preview_real_po13(h):
    before = _po(h, PO13)
    txt = "Thanks for your LPO.. Uniforms will be ready within 2 days ..so plz release payment so I can deliver on 26th .."
    r = requests.post(f"{API}/purchase-orders/{PO13}/supplier-reply", headers=h, json={"preview": True, "text": txt}, timeout=T)
    assert r.status_code == 200, r.text[:300]
    d = r.json()
    print(d)
    assert d["intent"] == "confirm" and d["delivery_date"] == "2026-11-26" and d["how"] == "ai" and d["summary"]
    after = _po(h, PO13)
    assert after.get("supplier_ack") == before.get("supplier_ack")
    assert len(after.get("history") or []) == len(before.get("history") or [])


def test_supplier_inbox_status(h):
    # the preview pod has the Microsoft keys (live Render does not yet); auto stays off on preview pods
    r = requests.get(f"{API}/supplier-inbox", headers=h, timeout=T)
    print(r.status_code, r.text[:200])
    assert r.status_code == 200 and r.json().get("mailbox") and r.json().get("auto") is False


# ── QA PO ──
def test_create_qa_po(h):
    with open("/app/.qa_tmp/error_po.pdf", "rb") as f:
        r = requests.post(f"{API}/quote-scan/upload?via=web", headers=h, files={"file": ("error_po.pdf", f, "application/pdf")}, timeout=240)
    assert r.status_code == 200, r.text[:300]
    sid = r.json()["scan_id"]
    _rec("scans", sid)
    body = {"branch": "HO", "quote_ref": f"QA-TEST-582-{N}", "supplier": {"name": f"QA-TEST-582 Supplier {N}", "phone": "+971500000000", "email": "qa582@example.com"},
            "lines": [{"description": "UPS", "qty": 2, "unit_price": 1260, "line_total": 2520}], "vat_applies": True, "final_amount": 2646}
    r = requests.post(f"{API}/quote-scan/{sid}/create", headers=h, json=body, timeout=240)
    assert r.status_code == 200, r.text[:400]
    d = r.json()
    _rec("prs", d["pr"]["pr_id"]); _rec("pos", d["po"]["po_id"]); _rec("quotes", d["pr"].get("selected_quotation_id")); _rec("suppliers", d["po"].get("supplier_id"))
    STATE["po_id"] = d["po"]["po_id"]
    assert d["po"]["status"] == "draft"
    print(d["po"]["number"], d["po"]["po_id"])


def _print(h, body):
    return requests.put(f"{API}/purchase-orders/{STATE['po_id']}/print-details", headers=h, json=body, timeout=T)


def test_deliver_branch_karama(h):
    r = _print(h, {"deliver_branch": "KARAMA"})
    assert r.status_code == 200, r.text[:300]
    po = _po(h, STATE["po_id"])
    print(po.get("deliver_branch"), po["branch"], po["deliver_to"])
    assert po["deliver_branch"] == "KARAMA" and po["branch"] == "HO"
    assert po["deliver_to"]["branch"] == "KARAMA" and po["deliver_to"]["trade_licence"] == "1434025" and po["deliver_to"]["address"]


def test_deliver_branch_reset(h):
    r = _print(h, {"deliver_branch": ""})
    assert r.status_code == 200
    po = _po(h, STATE["po_id"])
    assert po.get("deliver_branch") is None and po["deliver_to"]["branch"] == "HO"


def test_deliver_branch_unknown(h):
    r = _print(h, {"deliver_branch": "NOWHERE"})
    print(r.status_code, r.text[:200])
    assert r.status_code == 400 and "Unknown store" in r.json()["detail"]


def test_deliver_branch_same_as_cost_center(h):
    _print(h, {"deliver_branch": "KARAMA"})
    r = _print(h, {"deliver_branch": "HO"})
    assert r.status_code == 200
    assert _po(h, STATE["po_id"]).get("deliver_branch") is None


def test_reply_on_draft_400(h):
    r = requests.post(f"{API}/purchase-orders/{STATE['po_id']}/supplier-reply", headers=h, json={"intent": "confirm"}, timeout=T)
    print(r.status_code, r.text[:200])
    assert r.status_code == 400


def test_make_issued():
    p = _mongo(f"issue:{STATE['po_id']}")
    print(p.stdout, p.stderr[-400:])
    assert "ok" in p.stdout


def test_reply_validation(h):
    u = f"{API}/purchase-orders/{STATE['po_id']}/supplier-reply"
    fut = (datetime.now(timezone.utc) + timedelta(hours=4, days=1)).strftime("%Y-%m-%dT%H:%M")
    for body, why in [({}, "intent missing"), ({"intent": "maybe"}, "intent invalid"), ({"intent": "query"}, "query w/o note"),
                      ({"intent": "confirm", "received_at": fut}, "future"), ({"intent": "confirm", "delivery_date": "26/11"}, "bad date"),
                      ({"preview": True, "text": ""}, "preview empty")]:
        r = requests.post(u, headers=h, json=body, timeout=T)
        print(why, r.status_code, r.text[:160])
        assert r.status_code == 400, why
    assert _po(h, STATE["po_id"]).get("supplier_ack") in (None, {})


def test_email_supplier_with_wa_nudge(h):
    r = requests.post(f"{API}/purchase-orders/{STATE['po_id']}/email-supplier", headers=h, json={}, timeout=T)
    print(r.status_code, r.text[:600])
    if r.status_code == 400 and "Signatures missing" in r.text:
        pytest.skip("signatures block the HTTP e-mail on the QA PO — covered in-process")
    assert r.status_code == 200
    wa = r.json()["whatsapp"]
    assert wa and wa["mode"] == "auto" and wa["status"] in ("skipped (QA PO)", "suppressed")
    po = _po(h, STATE["po_id"])
    assert po["supplier_whatsapps"][-1]["status"] == wa["status"]
    assert any("asked to click ACCEPT in the e-mail" in (x.get("note") or x.get("text") or json.dumps(x)) for x in po["history"])
    STATE["wa_n"] = len(po["supplier_whatsapps"])


def test_email_supplier_no_wa(h):
    if "wa_n" not in STATE:
        pytest.skip("first e-mail not sent")
    r = requests.post(f"{API}/purchase-orders/{STATE['po_id']}/email-supplier", headers=h, json={"wa_nudge": False}, timeout=T)
    assert r.status_code == 200 and not r.json().get("whatsapp")
    assert len(_po(h, STATE["po_id"])["supplier_whatsapps"]) == STATE["wa_n"]


def test_record_confirm(h):
    r = requests.post(f"{API}/purchase-orders/{STATE['po_id']}/supplier-reply", headers=h,
                      json={"intent": "confirm", "delivery_date": "2026-11-26", "name": "QA Prime", "received_at": "2026-11-23T12:40"}, timeout=T)
    print(r.status_code, r.text[:300])
    assert r.status_code == 200
    po = _po(h, STATE["po_id"])
    a = po["supplier_ack"]
    print(a)
    assert a["status"] == "confirmed" and a["source"] == "email_recorded" and a["by"]["employee_id"] == "9001"
    assert a["at"].startswith("2026-11-23T08:40") and a["delivery_date"] == "2026-11-26" and a["name"] == "QA Prime"
    assert str(po["expected_delivery"])[:10] == "2026-11-26"
    sc = [x for x in po["history"] if x.get("action") == "supplier_confirmed" or "supplier_confirmed" in json.dumps(x)]
    assert sc and "recorded by" in json.dumps(sc[-1])
    pv = requests.get(f"{API}/purchase-orders/{STATE['po_id']}/print-preview", headers=h, timeout=T).json()
    print(pv.get("acceptance"))
    assert pv["acceptance"]["via"] == "e-mail reply"
