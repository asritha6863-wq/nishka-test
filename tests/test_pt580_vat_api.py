# pt.580 — procurement amounts incl. VAT, scanned quotation total check, line discounts, AFRA/Voshka data fix
# Run: cd /app/tests && REACT_APP_BACKEND_URL=... QA_ADMIN_PASSWORD=... python3 -m pytest test_pt580_vat_api.py -p no:xdist -v
# Created ids are written to /tmp/pt580_created.json → clean with `python3 /app/tests/_pt580_cleanup.py`
import json
import os

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PW = os.environ.get("QA_ADMIN_PASSWORD")
API = f"{BASE_URL}/api/procurement"
T = 120
CREATED = "/tmp/pt580_created.json"
STATE = {}


def _rec(kind, val):
    d = json.load(open(CREATED)) if os.path.exists(CREATED) else {}
    d.setdefault(kind, []).append(val)
    json.dump(d, open(CREATED, "w"))


def _login(eid):
    r = requests.post(f"{BASE_URL}/api/login", json={"employee_id": eid, "password": PW}, timeout=T)
    if r.status_code != 200:
        pytest.skip(f"login {eid} failed {r.status_code}")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def h():
    return _login("9001")


def _upload(h, path):
    with open(path, "rb") as f:
        r = requests.post(f"{API}/quote-scan/upload?via=web", headers=h, files={"file": (os.path.basename(path), f, "application/pdf")}, timeout=240)
    assert r.status_code == 200, r.text[:400]
    s = r.json()
    _rec("scans", s["scan_id"])
    return s


# ── scan read ──
def test_scan_afra(h):
    s = _upload(h, "/app/.qa_tmp/afra.pdf")
    STATE["afra"] = s
    print(json.dumps({k: s.get(k) for k in ("lines", "check", "vat_amount", "total", "subtotal")}, default=str)[:1500])
    assert len(s["lines"]) == 1
    ln = s["lines"][0]
    assert ln["list_price"] == pytest.approx(45508)
    assert ln["discount"] == pytest.approx(6508)
    assert ln["total"] == pytest.approx(39000)
    c = s["check"]
    assert c["ok"] is True
    assert c["vat_amount"] == pytest.approx(1950)
    assert c["total_incl_vat"] == pytest.approx(40950)
    assert c["doc_final"] == pytest.approx(40950)
    assert s["total"] == pytest.approx(40950)


def test_scan_error_po(h):
    s = _upload(h, "/app/.qa_tmp/error_po.pdf")
    STATE["err"] = s
    print(json.dumps({k: s.get(k) for k in ("lines", "check")}, default=str)[:1200])
    ln = s["lines"][0]
    assert ln["qty"] == 2 and ln["list_price"] == pytest.approx(1260) and ln["total"] == pytest.approx(2520)
    assert s["check"]["ok"] is True and s["check"]["vat_amount"] == pytest.approx(126) and s["check"]["total_incl_vat"] == pytest.approx(2646)


def _body(n, lines, **kw):
    return {"branch": "HO", "supplier": {"name": f"QA-TEST-580 Supplier {n}"}, "quote_ref": f"QA-TEST-580-{n}", "lines": lines, **kw}


def _ultra_line(**kw):
    return {"description": "QA-TEST-580 line", "qty": 2, "unit_price": 1260, "line_total": 2520, **kw}


# ── create blocked ──
def test_block_mismatch(h):
    sid = STATE["err"]["scan_id"]
    r = requests.post(f"{API}/quote-scan/{sid}/create", headers=h, json=_body(1, [_ultra_line(unit_price=1000, line_total=2000)]), timeout=T)
    assert r.status_code == 400, r.text
    assert "The lines add up to" in r.json()["detail"] and "final amount is" in r.json()["detail"]


def test_block_line_math(h):
    sid = STATE["err"]["scan_id"]
    r = requests.post(f"{API}/quote-scan/{sid}/create", headers=h, json=_body(2, [_ultra_line(list_price=1260, discount=100)]), timeout=T)
    assert r.status_code == 400, r.text
    assert "does not equal the line amount" in r.json()["detail"]


def test_block_vat_off(h):
    sid = STATE["err"]["scan_id"]
    r = requests.post(f"{API}/quote-scan/{sid}/create", headers=h, json=_body(3, [_ultra_line()], vat_applies=False), timeout=T)
    assert r.status_code == 400, r.text
    assert "2,646.00" in r.json()["detail"]


def test_block_wrong_final(h):
    sid = STATE["err"]["scan_id"]
    r = requests.post(f"{API}/quote-scan/{sid}/create", headers=h, json=_body(4, [_ultra_line()], final_amount=2648.0), timeout=T)
    assert r.status_code == 400, r.text


def test_scan_still_pending(h):
    r = requests.get(f"{API}/quote-scan/{STATE['err']['scan_id']}", headers=h, timeout=T)
    assert r.status_code == 200 and r.json()["status"] == "pending"


# ── create success (AFRA, final within 1.00) ──
def test_create_success(h):
    sid = STATE["afra"]["scan_id"]
    line = {"description": "QA-TEST-580 AFRA line", "qty": 1, "unit_price": 39000, "line_total": 39000, "list_price": 45508, "discount": 6508}
    r = requests.post(f"{API}/quote-scan/{sid}/create", headers=h, json=_body(5, [line], vat_applies=True, final_amount=40950.9), timeout=240)
    assert r.status_code == 200, r.text[:500]
    d = r.json()
    _rec("prs", d["pr"]["pr_id"])
    assert d["mode"] == "po_created"
    po, pr = d["po"], d["pr"]
    _rec("pos", po["po_id"])
    _rec("quotes", pr.get("selected_quotation_id"))
    _rec("suppliers", po.get("supplier_id"))
    STATE["po"] = po
    print(json.dumps({"po": {k: po.get(k) for k in ("number", "subtotal", "vat_pct", "vat_amount", "total", "discount_total", "lines")},
                      "pr": {k: pr.get(k) for k in ("number", "est_subtotal", "est_vat", "est_total", "approved_est_total", "est_vat_pct")}}, default=str)[:2000])
    pl = po["lines"][0]
    assert pl["list_price"] == pytest.approx(45508) and pl["discount"] == pytest.approx(6508)
    assert po["subtotal"] == pytest.approx(39000) and po["vat_amount"] == pytest.approx(1950)
    assert po["total"] == pytest.approx(40950) and po["discount_total"] == pytest.approx(6508)
    assert pr["est_subtotal"] == pytest.approx(39000) and pr["est_vat"] == pytest.approx(1950)
    assert pr["est_total"] == pytest.approx(40950) and pr["approved_est_total"] == pytest.approx(40950)


def test_po_get_and_pdf(h):
    po_id = STATE["po"]["po_id"]
    r = requests.get(f"{API}/purchase-orders/{po_id}", headers=h, timeout=T)
    assert r.status_code == 200
    g = r.json().get("po") or r.json()
    assert g["total"] == pytest.approx(40950) and g["status"] == "draft"
    p = requests.get(f"{API}/purchase-orders/{po_id}/pdf", headers=h, timeout=T)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    open("/tmp/pt580_po.pdf", "wb").write(p.content)


def test_scan_reuse_blocked(h):
    r = requests.post(f"{API}/quote-scan/{STATE['afra']['scan_id']}/create", headers=h, json=_body(6, [_ultra_line()]), timeout=T)
    assert r.status_code == 400 and "already" in r.json()["detail"]


def test_discard_error_scan(h):
    r = requests.post(f"{API}/quote-scan/{STATE['err']['scan_id']}/discard", headers=h, timeout=T)
    assert r.status_code == 200 and r.json()["status"] == "discarded"


# ── normal requests incl. VAT ──
def _req(h, vat, cur="AED"):
    body = {"branch": "HO", "justification": "QA-TEST-580 request", "request_type": "purchase", "currency": cur,
            **({} if vat is None else {"vat_applies": vat}),
            "lines": [{"description": "QA-TEST-580 item", "qty": 2, "unit": "pcs", "est_unit_price": 100}]}
    r = requests.post(f"{API}/requisitions", headers=h, json=body, timeout=T)
    assert r.status_code == 200, r.text[:400]
    d = r.json()
    _rec("prs", d["pr_id"])
    print({k: d.get(k) for k in ("number", "currency", "est_subtotal", "est_vat", "est_vat_pct", "est_total", "est_total_fc", "status")})
    return d


def test_request_vat_on(h):
    d = _req(h, True)
    assert d["est_subtotal"] == pytest.approx(200) and d["est_vat"] == pytest.approx(10) and d["est_total"] == pytest.approx(210) and d["est_vat_pct"] == 5


def test_request_vat_off(h):
    d = _req(h, False)
    assert d["est_total"] == pytest.approx(200)


def test_request_usd(h):
    d = _req(h, None, "USD")   # default: no VAT on a foreign-currency request
    assert d["est_total_fc"] == pytest.approx(200)
    assert d["est_total"] > 600  # AED value


# ── data fix (read only) ──
def test_afra_po_fixed(h):
    r = requests.get(f"{API}/purchase-orders/fd85995b-d7de-45c9-ac1a-4811199f218f", headers=h, timeout=T)
    assert r.status_code == 200
    po = r.json().get("po") or r.json()
    ln = po["lines"][0]
    assert po["number"] == "PO-2026-0018"
    assert ln["list_price"] == pytest.approx(45508) and ln["discount"] == pytest.approx(6508) and ln["unit_price"] == pytest.approx(39000)
    assert po["subtotal"] == pytest.approx(39000) and po["vat_amount"] == pytest.approx(1950) and po["total"] == pytest.approx(40950) and po["discount_total"] == pytest.approx(6508)
    assert any(x.get("action") == "vat_corrected" for x in po.get("history") or [])
    pr = requests.get(f"{API}/requisitions/65294d19-b340-43a2-a879-20ccdc0bf2a6", headers=h, timeout=T).json()
    pr = pr.get("pr") or pr
    assert pr["est_total"] == pytest.approx(40950) and pr["approved_est_total"] == pytest.approx(40950) and pr["est_vat"] == pytest.approx(1950)


def test_voshka_po_fixed(h):
    r = requests.get(f"{API}/purchase-orders/2bff3a1e-211e-4041-b0a0-915c73ee7040", headers=h, timeout=T)
    po = r.json().get("po") or r.json()
    assert po["vat_pct"] == 0 and po["vat_amount"] == 0 and po["subtotal"] == pytest.approx(14000) and po["total"] == pytest.approx(14000)
    assert sorted(round(l.get("discount") or 0) for l in po["lines"]) == [5, 105, 770, 1975]
    pr = requests.get(f"{API}/requisitions/{po['pr_id']}", headers=h, timeout=T).json()
    pr = pr.get("pr") or pr
    assert pr["number"] == "PR-2026-0158" and pr["vat_applies"] is False and pr["est_total"] == pytest.approx(14000)
