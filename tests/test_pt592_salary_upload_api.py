# pt.592 — Salary upload (preview / apply / permissions / errors), special allowance + gross, salary sheet export
# Run: cd /app/tests && REACT_APP_BACKEND_URL=... QA_ADMIN_PASSWORD=... python3 -m pytest test_pt592_salary_upload_api.py -p no:xdist -v
# Self-restoring: any salary changed is put back (re-upload of the original file / PUT of the original values).
import io
import os
import openpyxl
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PWD = os.environ.get("QA_ADMIN_PASSWORD")
ORIG = "/app/.qa_tmp/sal/sal.xlsx"
URL = f"{BASE}/api/employees/salary-upload"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _login(eid):
    r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD}, timeout=60)
    if r.status_code != 200:
        pytest.skip(f"login {eid} failed {r.status_code}")
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def admin():
    return _login("9001")


@pytest.fixture(scope="module")
def user():
    return _login("9013")


def _up(s, data, name="sal.xlsx", apply=False):
    return s.post(URL + ("?apply=true" if apply else ""), files={"file": (name, data, XLSX)}, timeout=180)


def _orig():
    with open(ORIG, "rb") as f:
        return f.read()


def _wb_bytes(wb):
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


# --- Preview of the owner's file (no DB writes) ---
class TestPreview:
    def test_preview_original(self, admin):
        r = _up(admin, _orig())
        assert r.status_code == 200, r.text
        d = r.json()
        s = d["summary"]
        print("summary", s, "columns", d["columns"])
        assert d["applied"] is False
        assert s["rows"] == 149
        assert s["change"] == 0
        assert s["same"] == 149
        assert "Special" in d["columns"] and "Gross (check)" in d["columns"]
        ids = [x["employee_id"] for x in d["rows"]]
        assert "001" in ids and all(len(i) >= 3 for i in ids)
        warn = [x for x in d["rows"] if x["issues"]]
        print("warnings", [(x["employee_id"], x["issues"]) for x in warn][:15])

    def test_preview_no_writes(self, admin):
        before = admin.get(f"{BASE}/api/employees/001/full", timeout=60).json()
        wb = openpyxl.load_workbook(ORIG)
        ws = wb.active
        hdr = next(i for i, r in enumerate(ws.iter_rows(values_only=True), 1) if any(str(c or "").strip().lower() == "employee id" for c in r))
        heads = [str(c.value or "").strip().lower() for c in ws[hdr]]
        sp = heads.index("special allowance") + 1
        eidc = heads.index("employee id") + 1
        for row in range(hdr + 1, ws.max_row + 1):
            if str(ws.cell(row, eidc).value).strip() in ("1", "1.0", "001"):
                ws.cell(row, sp).value = (ws.cell(row, sp).value or 0) + 123
        r = _up(admin, _wb_bytes(wb))
        assert r.status_code == 200
        assert r.json()["summary"]["change"] == 1
        after = admin.get(f"{BASE}/api/employees/001/full", timeout=60).json()
        assert after.get("special_allowance") == before.get("special_allowance")
        assert after.get("gross_salary") == before.get("gross_salary")


# --- Edge cases via a synthetic file (unknown id, blank keeps, None vs 0, gross mismatch, csv, duplicate) ---
class TestEdge:
    def test_synthetic_csv(self, admin):
        e = admin.get(f"{BASE}/api/employees/012/full", timeout=60).json()
        basic = e.get("basic_salary") or 0
        food = e.get("food_allowance")
        csv = ("Employee Id,Name,Basic,Food,Gross Pay\n"
               f"12,{e.get('name')},{basic},{0 if not food else food},1\n"
               "99999,Nobody,100,,\n"
               "12,dup,5,,\n"
               "13,,,,\n")
        r = admin.post(URL, files={"file": ("t.csv", csv.encode(), "text/csv")}, timeout=120)
        assert r.status_code == 200, r.text
        d = r.json()
        rows = {(x["employee_id"], x["status"]): x for x in d["rows"]}
        print(d["summary"], [(x["employee_id"], x["status"], x.get("changes"), x["issues"]) for x in d["rows"]])
        r12 = rows[("012", "same")] if ("012", "same") in rows else rows[("012", "change")]
        assert r12["status"] == "same", r12
        assert any("Gross on file" in i for i in r12["issues"])
        assert ("99999", "not_found") in rows
        assert ("012", "skip") in rows
        assert ("013", "same") in rows or ("013", "change") in rows

    def test_bad_number(self, admin):
        csv = "Employee Id,Basic\n12,abc\n"
        r = admin.post(URL, files={"file": ("t.csv", csv.encode(), "text/csv")}, timeout=120)
        assert r.status_code == 200
        row = r.json()["rows"][0]
        assert row["status"] == "error" and "not a number" in row["issues"][-1]


# --- Invalid files → 400 ---
class TestInvalid:
    def test_txt(self, admin):
        r = admin.post(URL, files={"file": ("x.txt", b"hello world", "text/plain")}, timeout=60)
        print(r.status_code, r.text)
        assert r.status_code == 400 and "detail" in r.json()

    def test_xlsx_no_eid(self, admin):
        wb = openpyxl.Workbook()
        wb.active.append(["Name", "Basic"])
        wb.active.append(["X", 100])
        r = _up(admin, _wb_bytes(wb))
        assert r.status_code == 400 and "Employee Id" in r.json()["detail"]

    def test_xlsx_no_money(self, admin):
        wb = openpyxl.Workbook()
        wb.active.append(["Employee Id", "Name"])
        wb.active.append([12, "X"])
        r = _up(admin, _wb_bytes(wb))
        assert r.status_code == 400 and "salary columns" in r.json()["detail"]

    def test_no_auth(self):
        r = requests.post(URL, files={"file": ("sal.xlsx", _orig(), XLSX)}, timeout=60)
        assert r.status_code in (401, 403)


# --- Permission ---
class TestPermission:
    def test_9013_forbidden(self, user):
        r = _up(user, _orig())
        assert r.status_code == 403
        assert r.json()["detail"] == "Only HR, the COO / MD / Chairman, the Finance HOD or the SuperAdmin can upload salaries"

    def test_9013_apply_forbidden(self, user):
        r = _up(user, _orig(), apply=True)
        assert r.status_code == 403


# --- Apply a modified copy, verify DB + history, then restore ---
class TestApply:
    def test_apply_and_restore(self, admin):
        before = admin.get(f"{BASE}/api/employees/001/full", timeout=60).json()
        wb = openpyxl.load_workbook(ORIG)
        ws = wb.active
        hdr = next(i for i, r in enumerate(ws.iter_rows(values_only=True), 1) if any(str(c or "").strip().lower() == "employee id" for c in r))
        heads = [str(c.value or "").strip().lower() for c in ws[hdr]]
        sp, eidc = heads.index("special allowance") + 1, heads.index("employee id") + 1
        for row in range(hdr + 1, ws.max_row + 1):
            if str(ws.cell(row, eidc).value).strip() in ("1", "1.0", "001"):
                ws.cell(row, sp).value = (ws.cell(row, sp).value or 0) + 77
        try:
            r = _up(admin, _wb_bytes(wb), apply=True)
            assert r.status_code == 200, r.text
            d = r.json()
            print(d["message"], d["updated"])
            assert d["applied"] is True and d["updated"] == 1
            after = admin.get(f"{BASE}/api/employees/001/full", timeout=60).json()
            assert after["special_allowance"] == (before.get("special_allowance") or 0) + 77
            parts = sum(float(after.get(f) or 0) for f in ("basic_salary", "housing_allowance", "transport_allowance", "food_allowance",
                                                          "phone_allowance", "other_allowances", "special_allowance"))
            assert abs(after["gross_salary"] - parts) < 0.01
            assert abs(after["gross_salary"] - (before.get("gross_salary") or 0) - 77) < 0.01
        finally:
            rr = _up(admin, _orig(), apply=True)
            print("restore", rr.status_code, rr.json().get("message"))
            assert rr.status_code == 200
            back = admin.get(f"{BASE}/api/employees/001/full", timeout=60).json()
            # note: if 001 had special None and the file has 0, the restore writes 0.0 (equivalent) — reset None manually if needed
            assert (back.get("special_allowance") or 0) == (before.get("special_allowance") or 0)
            assert (back.get("gross_salary") or 0) == (before.get("gross_salary") or 0)
            again = _up(admin, _orig()).json()["summary"]
            assert again["change"] == 0


# --- PUT full update with special_allowance (employee 012), restored ---
class TestEditSpecial:
    def test_put_special(self, admin):
        e = admin.get(f"{BASE}/api/employees/012/full", timeout=60).json()
        orig_sp = e.get("special_allowance")
        orig_gross = e.get("gross_salary")
        print("012", {k: e.get(k) for k in ("basic_salary", "housing_allowance", "transport_allowance", "food_allowance", "phone_allowance",
                                           "other_allowances", "other_allowance", "special_allowance", "gross_salary")})
        try:
            r = admin.put(f"{BASE}/api/employees/012/full", json={"special_allowance": 500}, timeout=60)
            assert r.status_code == 200, r.text
            g = admin.get(f"{BASE}/api/employees/012/full", timeout=60).json()
            assert g["special_allowance"] == 500
            parts = sum(float(g.get(f) or 0) for f in ("basic_salary", "housing_allowance", "transport_allowance", "food_allowance",
                                                      "phone_allowance", "other_allowances", "special_allowance"))
            assert abs(g["gross_salary"] - parts) < 0.01
        finally:
            admin.put(f"{BASE}/api/employees/012/full", json={"special_allowance": orig_sp}, timeout=60)
            g = admin.get(f"{BASE}/api/employees/012/full", timeout=60).json()
            print("restored 012", g.get("special_allowance"), g.get("gross_salary"), "orig", orig_gross)
            assert g.get("special_allowance") == orig_sp


# --- Salary sheet export columns ---
class TestExport:
    def test_salary_sheet_columns(self, admin):
        r = admin.get(f"{BASE}/api/employees/export?sheet=salary&fmt=xlsx", timeout=180)
        assert r.status_code == 200, r.text[:300]
        wb = openpyxl.load_workbook(io.BytesIO(r.content), data_only=True)
        ws = wb.active
        heads = None
        for row in ws.iter_rows(min_row=1, max_row=10, values_only=True):
            if row and "Special Allowance" in [str(c) for c in row]:
                heads = [str(c) for c in row]
                break
        assert heads, "no Special Allowance header"
        print(heads)
        assert "Gross Total" in heads
