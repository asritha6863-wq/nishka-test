"""pt.583 — approvals inbox supplier names, Gold Ornaments category, branch spend sheet, supplier acceptance scoreboard (read-only)."""
import io
import os
import time

import openpyxl
import pytest
import requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PW = os.environ["QA_ADMIN_PASSWORD"]
_tok = {}


def tok(eid):
    if eid not in _tok:
        r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PW}, timeout=60)
        if r.status_code != 200:
            pytest.skip(f"login {eid} failed {r.status_code}")
        _tok[eid] = r.json()["access_token"]
    return _tok[eid]


def get(path, eid="9001", **kw):
    return requests.get(f"{BASE}{path}", headers={"Authorization": f"Bearer {tok(eid)}"}, timeout=120, **kw)


# --- Approvals inbox: supplier_name / supplier_quotes
class TestInboxSuppliers:
    def test_inbox_rows_carry_supplier(self):
        t = time.time()
        r = get("/api/procurement/approvals/inbox?_t=%d" % t)
        el = time.time() - t
        print("inbox elapsed", round(el, 2))
        assert r.status_code == 200
        d = r.json()
        for k in ("requisitions", "to_convert", "lifecycle", "on_behalf"):
            for row in d[k]:
                assert "supplier_name" in row, (k, row.get("number"))
                assert row["supplier_name"] is None or isinstance(row["supplier_name"], str)
                assert isinstance(row["supplier_quotes"], int)
        ob = {x["number"]: x for x in d["on_behalf"]}
        print("on_behalf", {k: (v["supplier_name"], v["supplier_quotes"]) for k, v in ob.items()})
        print("to_convert", [(x["number"], x["supplier_name"]) for x in d["to_convert"]])
        print("lifecycle", [(x["number"], x["supplier_name"]) for x in d["lifecycle"]])
        print("pos_to_approve", [(x.get("number"), (x.get("supplier") or {}).get("name")) for x in d["pos_to_approve"]])
        if "PR-2026-0171" in ob:
            assert ob["PR-2026-0171"]["supplier_name"] == "FLY SCANNER TRAVEL & TOURISM"
        for n in ("PR-2026-0156", "PR-2026-0160"):
            if n in ob:
                assert ob[n]["supplier_name"] is None and ob[n]["supplier_quotes"] == 0

    def test_my_summary_inbox_supplier(self):
        r = get("/api/procurement/my-summary")
        assert r.status_code == 200
        d = r.json()
        inbox = d.get("inbox") or []
        print("my-summary inbox", [(x.get("number"), x.get("supplier_name")) for x in inbox][:10])
        for x in inbox:
            if x.get("pr_id"):
                assert "supplier_name" in x


# --- Gold Ornaments category
class TestGold:
    def test_gold_category(self):
        r = get("/api/procurement/categories?include_inactive=true")
        assert r.status_code == 200
        cats = r.json() if isinstance(r.json(), list) else r.json().get("categories")
        g = next(c for c in cats if c["category_id"] == "gold_stock")
        dm = next(c for c in cats if c["category_id"] == "diamond_stock")
        print({k: g.get(k) for k in ("name", "is_active", "owner_ids", "po_issuer_ids", "po_checked_by_id", "po_approved_by_id")})
        print("diamond", {k: dm.get(k) for k in ("owner_ids", "po_issuer_ids", "po_checked_by_id", "po_approved_by_id")})
        assert g["name"] == "Gold Ornaments"
        assert g["is_active"] is True
        assert g["owner_ids"] == ["006"]
        assert g["po_issuer_ids"] == ["058"]
        assert g["po_checked_by_id"] == "006" == dm.get("po_checked_by_id")
        act = get("/api/procurement/categories").json()
        act = act if isinstance(act, list) else act.get("categories")
        assert any(c["category_id"] == "gold_stock" for c in act)


# --- Branch spend sheet
class TestSpendSheet:
    def test_preview_json(self):
        r = get("/api/procurement/spend/branch-sheet?month=2026-11")
        assert r.status_code == 200
        d = r.json()
        print(d)
        assert d["month"] == "2026-11" and d["label"] == "November 2026"
        assert abs(d["approved"]["total"] - 2322395.33) < 1 and d["approved"]["count"] == 17
        assert abs(d["issued"]["total"] - 2132666.63) < 1 and d["issued"]["count"] == 6
        assert abs(sum(b["value"] for b in d["approved"]["branches"]) - d["approved"]["total"]) < 0.05
        s = get("/api/procurement/spend?month=2026-11").json()
        print("spend total", s.get("total"), list(s.keys())[:15])
        assert abs(float(s.get("total")) - d["approved"]["total"]) < 0.05

    def test_invalid_month(self):
        r = get("/api/procurement/spend/branch-sheet?month=2026-13")
        assert r.status_code == 200
        assert r.json()["month"] == time.strftime("%Y-%m", time.gmtime())

    def test_xlsx(self):
        r = get("/api/procurement/spend/branch-sheet/2026-11.xlsx")
        assert r.status_code == 200, r.text[:300]
        assert "spreadsheetml" in r.headers["content-type"]
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        assert wb.sheetnames == ["Approved spend", "POs issued", "Approved requests", "PO list"]
        ws = wb["Approved spend"]
        rows = list(ws.iter_rows(values_only=True))
        for x in rows:
            print(x)
        assert rows[-1][0] == "Total" and abs(rows[-1][-1] - 2322395.33) < 1
        pos = list(wb["POs issued"].iter_rows(values_only=True))
        for x in pos:
            print(x)
        assert pos[-1][0] == "Total" and abs(pos[-1][-1] - 2132666.63) < 1
        pl = list(wb["PO list"].iter_rows(values_only=True))
        assert "Deliver to" in pl[0]
        imp = [x for x in pl if x[0] == "PO-IMP-2026-0001"]
        print(imp)
        assert imp and abs(imp[0][10] - 1183756.61) < 0.05
        branches = {x[0] for x in rows[4:-1]}
        print("branches", branches)
        assert {"HO", "MEENA BAZAR", "KARAMA"} <= branches

    def test_xlsx_download_token(self):
        r = requests.post(f"{BASE}/api/auth/download-token", json={"path_prefix": "/api/procurement/"},
                          headers={"Authorization": f"Bearer {tok('9001')}"}, timeout=60)
        assert r.status_code == 200
        tk = r.json()["download_token"]
        r2 = requests.get(f"{BASE}/api/procurement/spend/branch-sheet/2026-11.xlsx", params={"_tk": tk}, timeout=120)
        assert r2.status_code == 200 and r2.content[:2] == b"PK"
        r3 = requests.get(f"{BASE}/api/procurement/spend/branch-sheet/2026-11.xlsx", timeout=60)
        assert r3.status_code in (401, 403)

    def test_employee_forbidden(self):
        a = get("/api/procurement/spend?month=2026-11", eid="9013")
        b = get("/api/procurement/spend/branch-sheet?month=2026-11", eid="9013")
        c = get("/api/procurement/spend/branch-sheet/2026-11.xlsx", eid="9013")
        print("9013", a.status_code, b.status_code, c.status_code, b.text[:200])
        assert b.status_code == a.status_code == c.status_code or (a.status_code == 403 and b.status_code == 403)


# --- Supplier acceptance scoreboard
class TestAcceptance:
    def test_scoreboard(self):
        r = get("/api/procurement/suppliers/acceptance")
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["days"] == 180 and "rule" in d
        by = {s["name"]: s for s in d["suppliers"]}
        for s in d["suppliers"]:
            print(s["name"], s["band"], s["sent"], s["accepted"], s["waiting"], s["median_hours"], s["oldest_waiting_hours"], s["speed_text"])
            for k in ("supplier_id", "sent", "accepted", "queried", "waiting", "median_hours", "speed_text", "avg_reminders",
                      "oldest_waiting_hours", "oldest_waiting_text", "waiting_pos", "band"):
                assert k in s
            assert s["band"] in ("fast", "ok", "slow", "new")
            med, acc = s["median_hours"], s["accepted"]
            wl = (s["oldest_waiting_hours"] or 0) > 72
            if not acc:
                exp = "slow" if wl else "new"
            elif wl or med > 72 or acc / s["sent"] < 0.5:
                exp = "slow"
            else:
                exp = "fast" if med <= 24 else "ok"
            assert s["band"] == exp, s["name"]

        def band(prefix):
            return next(v["band"] for k, v in by.items() if k.upper().startswith(prefix.upper()))
        assert band("Red Pencil") == "fast"
        assert band("V B S") == "ok"
        assert band("Voshka") == "slow"

    def test_days_clamped(self):
        assert get("/api/procurement/suppliers/acceptance?days=1").json()["days"] == 7
        assert get("/api/procurement/suppliers/acceptance?days=5000").json()["days"] == 730
