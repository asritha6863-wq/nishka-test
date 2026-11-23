# pt.578 — regression after dependency upgrades (FastAPI/Starlette/pymongo/Pillow/pypdf/pdfplumber/multipart)
import io
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PWD = os.environ.get("QA_ADMIN_PASSWORD")
T = 90


def _login(eid):
    r = requests.post(f"{BASE_URL}/api/login", json={"employee_id": eid, "password": PWD}, timeout=T)
    assert r.status_code == 200, r.text[:300]
    d = r.json()
    assert isinstance(d.get("access_token"), str) and d["access_token"], d.keys()
    return d["access_token"]


@pytest.fixture(scope="module")
def tok():
    return {e: _login(e) for e in ("9001", "9011", "9013")}


def H(t):
    return {"Authorization": f"Bearer {t}"}


# Auth / session
class TestAuth:
    @pytest.mark.parametrize("eid", ["9001", "9011", "9013"])
    def test_me(self, tok, eid):
        r = requests.get(f"{BASE_URL}/api/auth/me", headers=H(tok[eid]), timeout=T)
        assert r.status_code == 200
        assert str(r.json()["employee_id"]) == eid

    def test_me_no_token(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", timeout=T)
        assert r.status_code == 401

    def test_bad_password(self):
        r = requests.post(f"{BASE_URL}/api/login", json={"employee_id": "9013", "password": "wrong-xx"}, timeout=T)
        assert r.status_code in (400, 401)

    def test_cors_preflight(self):
        r = requests.options(f"{BASE_URL}/api/login", headers={
            "Origin": "https://nishkaone.nishkajewellery.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization"}, timeout=T)
        assert r.status_code in (200, 204), r.text[:200]
        assert r.headers.get("access-control-allow-origin")
        assert "POST" in (r.headers.get("access-control-allow-methods") or "") or r.headers.get("access-control-allow-methods") == "*"

    def test_procurement_requires_token(self, tok):
        assert requests.get(f"{BASE_URL}/api/procurement/purchase-orders", timeout=T).status_code == 401
        r = requests.get(f"{BASE_URL}/api/procurement/purchase-orders", headers=H(tok["9001"]), timeout=T)
        assert r.status_code == 200


# File features
class TestFiles:
    def test_multipart_upload_preview_only(self, tok):
        # branch-docs import with apply=false -> parses the xlsx via UploadFile, writes nothing
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active
        ws.append(["Branch ID", "Store name"]); ws.append(["QA578-NOPE", "TEST_x"])
        b = io.BytesIO(); wb.save(b)
        r = requests.post(f"{BASE_URL}/api/branch-docs/import?apply=false", headers=H(tok["9001"]),
                          files={"file": ("qa578.xlsx", b.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, timeout=T)
        assert r.status_code in (200, 400), r.text[:300]
        assert "not an Excel" not in r.text and "Field required" not in r.text, r.text[:300]

    def test_multipart_non_excel_rejected(self, tok):
        r = requests.post(f"{BASE_URL}/api/branch-docs/import?apply=false", headers=H(tok["9001"]),
                          files={"file": ("x.xlsx", b"hello", "application/octet-stream")}, timeout=T)
        assert r.status_code == 400 and "Excel" in r.text

    def test_multipart_missing_file_422(self, tok):
        r = requests.post(f"{BASE_URL}/api/branch-docs/import?apply=false", headers=H(tok["9001"]), timeout=T)
        assert r.status_code == 422

    def test_po_pdf(self, tok):
        r = requests.get(f"{BASE_URL}/api/procurement/purchase-orders", headers=H(tok["9001"]), timeout=T)
        data = r.json()
        items = data if isinstance(data, list) else (data.get("items") or data.get("purchase_orders") or data.get("pos") or [])
        if not items:
            pytest.skip("no PO visible")
        po_id = items[0].get("po_id") or items[0].get("id")
        p = requests.get(f"{BASE_URL}/api/procurement/purchase-orders/{po_id}/pdf", headers=H(tok["9001"]), timeout=T)
        assert p.status_code == 200, p.text[:300]
        assert p.content[:4] == b"%PDF"

    def test_statement_pdf(self, tok):
        p = requests.get(f"{BASE_URL}/api/procurement/statements/pdf?all=true", headers=H(tok["9001"]), timeout=T)
        assert p.status_code in (200, 400, 404), p.text[:300]
        if p.status_code == 200:
            assert p.content[:4] == b"%PDF"

    def test_gp_export_xlsx(self, tok):
        r = requests.get(f"{BASE_URL}/api/sales-dashboard/gp-reconciliation/export?year=2026&month=10&format=xlsx",
                         headers=H(tok["9001"]), timeout=120)
        assert r.status_code == 200, r.text[:300]
        assert r.content[:2] == b"PK"

    def test_gp_export_pdf_422(self, tok):
        r = requests.get(f"{BASE_URL}/api/sales-dashboard/gp-reconciliation/export?year=2026&month=10&format=pdf",
                         headers=H(tok["9001"]), timeout=T)
        assert r.status_code == 422
        assert "pattern" in r.text or "string_pattern_mismatch" in r.text

    def test_sop_pdfplumber_blank_pdf(self, tok):
        # blank PDF -> pdfplumber opens it, finds no text -> 400 (no AI call, nothing saved)
        from reportlab.pdfgen import canvas
        b = io.BytesIO(); c = canvas.Canvas(b); c.showPage(); c.save()
        r = requests.post(f"{BASE_URL}/api/sops/generate-from-pdf", headers=H(tok["9001"]),
                          files={"file": ("qa578.pdf", b.getvalue(), "application/pdf")}, timeout=T)
        assert r.status_code == 400, r.text[:300]
        assert "Could not extract text" in r.text, r.text[:300]

    def test_sop_corrupt_pdf(self, tok):
        r = requests.post(f"{BASE_URL}/api/sops/generate-from-pdf", headers=H(tok["9001"]),
                          files={"file": ("qa578.pdf", b"not a pdf", "application/pdf")}, timeout=T)
        assert r.status_code == 400

    def test_build_info(self):
        r = requests.get(f"{BASE_URL}/api/procurement-portal/build-info", timeout=T)
        assert r.status_code == 200 and r.json().get("stale") is False, r.text[:300]
