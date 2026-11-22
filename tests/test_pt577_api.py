# pt.576/577 — weekly DB backup status/recheck API + seller sales-split API (preview; never calls /run as admin)
import os
import time
import pytest
import requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PWD = os.environ["QA_ADMIN_PASSWORD"]
T = 180


def _tok(eid):
    r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD}, timeout=T)
    assert r.status_code == 200, r.text[:300]
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def tok():
    return {e: _tok(e) for e in ("9001", "9011", "9013")}


def H(t):
    return {"Authorization": f"Bearer {t}"}


SPLIT = {"branch": "HAMDAN", "year": 2026, "month": 12, "months": 3,
         "sellers": ["JIJIN KADAMBERI", "KYLE AQUINO", "DEHIN HARIDAS", "BELCHMAN JR ONGAYAO GUNDAYA"]}


# Weekly backup: status endpoint + access control
class TestBackupStatus:
    def test_admin_status(self, tok):
        r = requests.get(f"{BASE}/api/backup/weekly", headers=H(tok["9001"]), timeout=T)
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        print({k: d[k] for k in ("schedule", "keep", "next_run_at", "running", "preview", "kept_count", "expired_count")})
        print("recipients:", d["recipients"])
        assert d["schedule"] == "Every Sunday 02:00 UAE"
        assert d["keep"] == 8
        assert d["preview"] is True
        assert d["running"] is False
        from datetime import datetime
        nr = datetime.fromisoformat(d["next_run_at"])
        assert nr.weekday() == 5 and nr.hour == 22 and nr.minute == 0  # Saturday 22:00 UTC == Sunday 02:00 UAE
        ok = [b for b in d["backups"] if b.get("status") == "ok" and b.get("kind") == "manual" and b.get("by") == "9001"]
        fail = [b for b in d["backups"] if b.get("status") == "failed" and b.get("kind") == "scheduled"]
        assert ok and ok[0]["check"]["ok"] is True and ok[0]["documents"] == 13
        assert fail and fail[0]["error"] == "Upload to file storage failed (QA sample row)"
        assert isinstance(d["recipients"], list) and d["recipients"]
        assert all("manifest" not in b and "_id" not in b for b in d["backups"])

    @pytest.mark.parametrize("eid", ["9013", "9011"])
    def test_non_admin_403(self, tok, eid):
        r = requests.get(f"{BASE}/api/backup/weekly", headers=H(tok[eid]), timeout=T)
        assert r.status_code == 403, r.text[:200]

    def test_no_token_401(self):
        r = requests.get(f"{BASE}/api/backup/weekly", timeout=T)
        assert r.status_code == 401, r.text[:200]

    def test_run_as_employee_403(self, tok):
        r = requests.post(f"{BASE}/api/backup/weekly/run", headers=H(tok["9013"]), timeout=T)
        assert r.status_code == 403, r.text[:200]


# Weekly backup: restore check again
class TestBackupRecheck:
    def _ok_row(self, tok):
        d = requests.get(f"{BASE}/api/backup/weekly", headers=H(tok["9001"]), timeout=T).json()
        return next(b for b in d["backups"] if b.get("kind") == "manual" and b.get("by") == "9001" and b.get("path"))

    def test_recheck_ok_row(self, tok):
        row = self._ok_row(tok)
        bid, old_at = row["backup_id"], (row.get("check") or {}).get("at")
        r = requests.post(f"{BASE}/api/backup/weekly/{bid}/check", headers=H(tok["9001"]), timeout=T)
        assert r.status_code == 200, r.text[:300]
        assert r.json().get("accepted") is True
        deadline, row2 = time.time() + 90, None
        while time.time() < deadline:
            time.sleep(4)
            row2 = self._ok_row(tok)
            if row2["status"] == "ok" and (row2.get("check") or {}).get("at") != old_at and not row2["check"].get("running"):
                break
        print("after recheck:", row2["status"], row2.get("check"))
        assert row2["status"] == "ok"
        assert row2["check"]["ok"] is True and row2["check"]["at"] != old_at
        assert row2["check"]["by"] == "9001"

    def test_recheck_unknown_404(self, tok):
        r = requests.post(f"{BASE}/api/backup/weekly/nope000000/check", headers=H(tok["9001"]), timeout=T)
        assert r.status_code == 404, r.text[:200]

    def test_recheck_employee_403(self, tok):
        row = self._ok_row(tok)
        r = requests.post(f"{BASE}/api/backup/weekly/{row['backup_id']}/check", headers=H(tok["9013"]), timeout=T)
        assert r.status_code == 403, r.text[:200]


# Seller sales split (AI)
class TestSalesSplit:
    @pytest.mark.parametrize("months", [3, 6])
    def test_split(self, tok, months):
        t0 = time.time()
        r = requests.post(f"{BASE}/api/sales-dashboard/targets/sales-split", headers=H(tok["9011"]),
                          json={**SPLIT, "months": months}, timeout=T)
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        print(f"months={months} {time.time()-t0:.0f}s source={d['source']} note={d['note']!r} total={d['total']} store={d['store_target']}")
        for s in d["sellers"]:
            print("  ", s["name"], s["suggested"], s["baseline"], s["monthly"], s["reason"])
        assert d["source"] in ("ai", "smart")
        if d["source"] == "smart":
            assert d["note"]
        assert len(d["sellers"]) == 4
        assert sum(s["suggested"] for s in d["sellers"]) == d["total"]
        assert len(d["history_months"]) == months
        assert d["history_months"][-1] == {"year": 2026, "month": 11}
        exp_first = {3: {"year": 2026, "month": 9}, 6: {"year": 2026, "month": 6}}[months]
        assert d["history_months"][0] == exp_first

    def test_months_4_422(self, tok):
        r = requests.post(f"{BASE}/api/sales-dashboard/targets/sales-split", headers=H(tok["9011"]),
                          json={**SPLIT, "months": 4}, timeout=T)
        assert r.status_code == 422
        assert "Input should be 3 or 6" in r.text

    def test_employee_403(self, tok):
        r = requests.post(f"{BASE}/api/sales-dashboard/targets/sales-split", headers=H(tok["9013"]), json=SPLIT, timeout=T)
        assert r.status_code == 403, r.text[:200]

    def test_no_token(self):
        r = requests.post(f"{BASE}/api/sales-dashboard/targets/sales-split", json=SPLIT, timeout=T)
        print("no token:", r.status_code, r.text[:200])
        assert r.status_code in (401, 403)

    def test_other_branch_403(self, tok):
        r = requests.post(f"{BASE}/api/sales-dashboard/targets/sales-split", headers=H(tok["9011"]),
                          json={**SPLIT, "branch": "KARAMA", "ai": False}, timeout=T)
        print("other branch:", r.status_code, r.text[:200])
        assert r.status_code == 403


# Retest (iteration_623): check again sets busy_since=now → running true, second check 409, row back to ok with no error/notified
class TestRecheckBusySince:
    def test_recheck_busy_then_ok(self, tok):
        from concurrent.futures import ThreadPoolExecutor
        h = H(tok["9001"])
        d = requests.get(f"{BASE}/api/backup/weekly", headers=h, timeout=T).json()
        row = next(b for b in d["backups"] if b.get("kind") == "manual" and b.get("by") == "9001" and b.get("path"))
        bid = row["backup_id"]
        assert "error" not in row and "notified" not in row
        r = requests.post(f"{BASE}/api/backup/weekly/{bid}/check", headers=h, timeout=T)
        assert r.status_code == 200, r.text[:200]
        with ThreadPoolExecutor(2) as ex:
            fg = ex.submit(requests.get, f"{BASE}/api/backup/weekly", headers=h, timeout=T)
            fc = ex.submit(requests.post, f"{BASE}/api/backup/weekly/{bid}/check", headers=h, timeout=T)
            g, c = fg.result(), fc.result()
        gd = g.json()
        grow = next(b for b in gd["backups"] if b["backup_id"] == bid)
        print("during:", gd["running"], grow["status"], grow.get("busy_since"), "second check:", c.status_code, c.text[:120])
        deadline = time.time() + 40
        while time.time() < deadline:
            time.sleep(3)
            d2 = requests.get(f"{BASE}/api/backup/weekly", headers=h, timeout=T).json()
            row2 = next(b for b in d2["backups"] if b["backup_id"] == bid)
            if row2["status"] == "ok" and not row2["check"].get("running"):
                break
        print("after:", row2["status"], row2["check"], "running:", d2["running"])
        assert row2["status"] == "ok" and row2["check"]["ok"] is True
        assert "error" not in row2 and "notified" not in row2
        assert d2["running"] is False
        # at least one of the in-flight observations must show the busy state
        assert (gd["running"] is True and grow["status"] == "uploaded") or c.status_code == 409, "busy state never observed"
