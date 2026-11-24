"""pt.586/587 — test tickets (TEST- series), bulk delete (max 5), number reuse, on-behalf approval, locked wipe endpoints.
Only QA tickets created here are touched; every created ticket is bulk-deleted and its backup removed at the end
(ids in /tmp/pt586_created.json — run `python3 /app/tests/_pt586_cleanup.py` if a run is interrupted)."""
import json
import os

import pytest
import requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
PW = os.environ["QA_ADMIN_PASSWORD"]
T = 120
_tok = {}
CREATED = []
STATE = {}


def tok(eid):
    if eid not in _tok:
        r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PW}, timeout=60)
        if r.status_code != 200:
            pytest.skip(f"login {eid} failed {r.status_code}")
        _tok[eid] = r.json()["access_token"]
    return _tok[eid]


def H(eid):
    return {"Authorization": f"Bearer {tok(eid)}"}


def _save():
    with open("/tmp/pt586_created.json", "w") as f:
        json.dump(CREATED, f)


def create(eid, is_test, title="QA-TEST-586 ticket"):
    body = {"category": "it_hardware", "type_code": "ITH004", "title": title, "description": "QA pt586 automated check - ignore",
            "priority": "low", "store_id": "HO", "is_test": is_test}
    r = requests.post(f"{BASE}/api/tickets", params={"created_by": eid}, json=body, headers=H(eid), timeout=T)
    assert r.status_code in (200, 201), r.text[:300]
    d = r.json()
    tid = d.get("ticket_id") or (d.get("ticket") or {}).get("ticket_id")
    assert tid
    CREATED.append(tid)
    _save()
    return tid


# --- Test tickets: TEST- series, [TEST] title, only full access
class TestTestTickets:
    def test_create_test_ticket_as_superadmin(self):
        tid = create("9001", True)
        STATE["t1"] = tid
        assert tid.startswith("TEST-2026-"), tid
        r = requests.get(f"{BASE}/api/tickets/{tid}", headers=H("9001"), timeout=T)
        assert r.status_code == 200, r.text[:200]
        t = r.json().get("ticket") or r.json()
        assert t["is_test"] is True
        assert t["title"].startswith("[TEST]")

    def test_second_test_ticket_sequential(self):
        tid = create("9001", True)
        STATE["t2"] = tid
        assert tid.startswith("TEST-2026-")
        assert int(tid.split("-")[-1]) == int(STATE["t1"].split("-")[-1]) + 1

    def test_employee_is_test_ignored(self):
        tid = create("9013", True, title="QA-TEST-586 employee ticket")
        STATE["e1"] = tid
        assert tid.startswith("TKT-2026-"), tid
        r = requests.get(f"{BASE}/api/tickets/{tid}", headers=H("9001"), timeout=T)
        t = r.json().get("ticket") or r.json()
        assert not t.get("is_test")
        assert not t["title"].startswith("[TEST]")

    def test_tickets_test_list(self):
        r = requests.get(f"{BASE}/api/tickets-test", headers=H("9001"), timeout=T)
        assert r.status_code == 200
        ids = [x["ticket_id"] for x in r.json()["tickets"]]
        assert STATE["t1"] in ids and STATE["t2"] in ids
        assert STATE["e1"] not in ids

    def test_tickets_test_forbidden_employee(self):
        r = requests.get(f"{BASE}/api/tickets-test", headers=H("9013"), timeout=T)
        assert r.status_code == 403

    def test_hidden_from_other_viewer_list(self):
        r = requests.get(f"{BASE}/api/tickets", params={"viewer_id": "9013", "limit": 500}, headers=H("9013"), timeout=T)
        assert r.status_code == 200
        ids = [x["ticket_id"] for x in r.json()["tickets"]]
        assert STATE["t1"] not in ids
        assert not any(i.startswith("TEST-") for i in ids)

    def test_visible_to_creator_list(self):
        r = requests.get(f"{BASE}/api/tickets", params={"viewer_id": "9001", "created_by": "9001", "limit": 500}, headers=H("9001"), timeout=T)
        assert r.status_code == 200
        ids = [x["ticket_id"] for x in r.json()["tickets"]]
        assert STATE["t1"] in ids, ids[:10]
        STATE["creator_total"] = r.json().get("total")
        STATE["creator_rows"] = len(ids)

    def test_dashboard_overview_excludes_tests(self):
        r = requests.get(f"{BASE}/api/tickets/dashboard/overview", params={"viewer_id": "9013"}, headers=H("9013"), timeout=T)
        assert r.status_code == 200, r.text[:200]
        assert "TEST-2026" not in r.text


# --- On-behalf approval over HTTP (QA test ticket set to wait for 9011, approved by 9001)
class TestOnBehalf:
    def test_on_behalf_approval(self):
        import asyncio
        from motor.motor_asyncio import AsyncIOMotorClient
        from dotenv import dotenv_values
        env = dotenv_values("/app/backend/.env")
        tid = create("9001", True, title="QA-TEST-586 on behalf")
        STATE["ob"] = tid

        async def park():
            db = AsyncIOMotorClient(env["MONGO_URL"])[env["DB_NAME"]]
            await db.tickets.update_one({"ticket_id": tid, "is_test": True}, {"$set": {"status": "pending_approval", "pending_approval_by": "9011",
                                                                                         "pending_approval_by_name": "QA-MANAGER (TEST)"},
                                                                                "$unset": {"assigned_to": "", "assigned_to_name": ""}})
        asyncio.run(park())
        # visible to the pending approver
        r = requests.get(f"{BASE}/api/tickets", params={"viewer_id": "9011", "pending_approval_by": "9011", "limit": 200}, headers=H("9011"), timeout=T)
        assert tid in [x["ticket_id"] for x in r.json()["tickets"]]
        r = requests.post(f"{BASE}/api/tickets/{tid}/approve", params={"approved_by": "9001"}, headers=H("9001"), timeout=T)
        assert r.status_code == 200, r.text[:300]
        t = requests.get(f"{BASE}/api/tickets/{tid}", headers=H("9001"), timeout=T).json()
        t = t.get("ticket") or t
        assert t.get("approved_on_behalf_of", {}).get("employee_id") == "9011"
        a = requests.get(f"{BASE}/api/tickets/{tid}/activity", headers=H("9001"), timeout=T).json()
        txt = json.dumps(a)
        assert "on behalf of QA-MANAGER (TEST)" in txt


# --- Bulk delete validation, success, restore, number reuse
class TestBulkDelete:
    def test_forbidden_for_employee(self):
        r = requests.post(f"{BASE}/api/tickets/bulk-delete", json={"ticket_ids": [STATE["t1"]], "confirm": "DELETE 1", "reason": "qa test"}, headers=H("9013"), timeout=T)
        assert r.status_code == 403

    def test_more_than_five(self):
        ids = [f"TKT-2099-0000{i}" for i in range(6)]
        r = requests.post(f"{BASE}/api/tickets/bulk-delete", json={"ticket_ids": ids, "confirm": "DELETE 6", "reason": "qa test"}, headers=H("9001"), timeout=T)
        assert r.status_code == 400 and "At most 5" in r.text

    def test_wrong_confirm(self):
        r = requests.post(f"{BASE}/api/tickets/bulk-delete", json={"ticket_ids": [STATE["t1"]], "confirm": "DELETE 2", "reason": "qa test"}, headers=H("9001"), timeout=T)
        assert r.status_code == 400

    def test_short_reason(self):
        r = requests.post(f"{BASE}/api/tickets/bulk-delete", json={"ticket_ids": [STATE["t1"]], "confirm": "DELETE 1", "reason": "x"}, headers=H("9001"), timeout=T)
        assert r.status_code == 400

    def test_delete_and_restore_and_reuse(self):
        e1 = STATE["e1"]
        r = requests.post(f"{BASE}/api/tickets/bulk-delete", json={"ticket_ids": [e1, STATE["t2"]], "confirm": "DELETE 2", "reason": "QA pt586 test"}, headers=H("9001"), timeout=T)
        assert r.status_code == 200, r.text[:300]
        assert set(r.json()["deleted"]) == {e1, STATE["t2"]}
        assert requests.get(f"{BASE}/api/tickets/{e1}", headers=H("9001"), timeout=T).status_code == 404
        dl = requests.get(f"{BASE}/api/tickets-deleted", headers=H("9001"), timeout=T).json()["deleted"]
        assert e1 in [x["ticket_id"] for x in dl]
        # restore the TEST ticket
        r = requests.post(f"{BASE}/api/tickets-deleted/{STATE['t2']}/restore", headers=H("9001"), timeout=T)
        assert r.status_code == 200 and r.json()["ticket_id"] == STATE["t2"], r.text[:300]
        assert requests.get(f"{BASE}/api/tickets/{STATE['t2']}", headers=H("9001"), timeout=T).status_code == 200
        # number reuse: e1's number is freed (if it was the lowest free one, the next normal ticket gets it).
        # Next normal ticket is created by 9001 without is_test
        tid = create("9001", False, title="QA-TEST-586 reuse")
        STATE["reuse"] = tid
        assert tid.startswith("TKT-2026-")
        STATE["reuse_matches"] = tid == e1
        assert int(tid.split("-")[-1]) <= int(e1.split("-")[-1]), f"{tid} should reuse lowest freed (e1={e1})"

    def test_test_numbers_never_pooled(self):
        from motor.motor_asyncio import AsyncIOMotorClient
        from dotenv import dotenv_values
        import asyncio
        env = dotenv_values("/app/backend/.env")

        async def q():
            db = AsyncIOMotorClient(env["MONGO_URL"])[env["DB_NAME"]]
            return await db.ticket_number_pool.count_documents({"number": {"$regex": "^TEST-"}})
        assert asyncio.run(q()) == 0


# --- Locked endpoints: 410
LOCKED = [("post", "/api/crm/contacts/clear", {"confirm": "NO"}), ("post", "/api/admin/clear-forms", None),
          ("post", "/api/admin/test-data/reset", {"dry_run": True}), ("post", "/api/scheme-enrolments/wipe", {"employee_id": "9001", "confirm": ""}),
          ("post", "/api/backup/sync-from-preview?requested_by=9001", None), ("post", "/api/migrate-data", {"secret_key": "x"}),
          ("delete", "/api/customers/admin/clear-all?confirm=NO", None), ("delete", "/api/excel-upload/clear-data?confirm=NO", None)]


@pytest.mark.parametrize("method,path,body", LOCKED)
def test_locked_endpoint_410(method, path, body):
    r = getattr(requests, method)(f"{BASE}{path}", json=body, headers=H("9001"), timeout=T)
    if r.status_code == 403 and "Safety Mode" in r.text:
        pytest.skip("preview Safety Mode answers first — handler checked in-process (/app/.qa_tmp/locked586.py)")
    assert r.status_code == 410, f"{path} → {r.status_code} {r.text[:200]}"
    assert "Switched off for good" in r.text


def test_zz_cleanup():
    """Bulk-delete every ticket this run created (≤5 per call) and drop their backups."""
    from motor.motor_asyncio import AsyncIOMotorClient
    from dotenv import dotenv_values
    import asyncio
    live = [t for t in dict.fromkeys(CREATED) if requests.get(f"{BASE}/api/tickets/{t}", headers=H("9001"), timeout=T).status_code == 200]
    for i in range(0, len(live), 5):
        chunk = live[i:i + 5]
        r = requests.post(f"{BASE}/api/tickets/bulk-delete", json={"ticket_ids": chunk, "confirm": f"DELETE {len(chunk)}", "reason": "QA pt586 test"}, headers=H("9001"), timeout=T)
        assert r.status_code == 200, r.text[:300]
    env = dotenv_values("/app/backend/.env")

    async def rm():
        db = AsyncIOMotorClient(env["MONGO_URL"])[env["DB_NAME"]]
        for t in dict.fromkeys(CREATED):
            await db.tickets_deleted.delete_many({"ticket_id": t, "reason": "QA pt586 test"})
    asyncio.run(rm())
