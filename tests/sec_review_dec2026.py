"""Security review 02/12/2026 (P0-01 … P0-05) — API regression checks.
QA accounts 9001 (admin) / 9011 (manager) / 9012 (director) / 9013 (staff) only. Nothing is ever deleted: QA 9012 is put on a
date-of-birth password for the forced-change check and then restored, the QA fixture ticket TKT-QASEC-01 (is_test) is reused on every
run, and the QA task it creates is cancelled."""
import json
import os
import sys
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
sys.path.insert(0, "/app/backend")
from helpers.auth import default_password_from_dob, hash_password  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
PW = os.environ["QA_ADMIN_PASSWORD"]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
QA = ["9001", "9011", "9012", "9013"]
TMP, TKT = "9012", "TKT-QASEC-01"
DOB = "1990-01-15"
STRONG = "Qa#Sec-Review-2026x"
FAILS, TOK = [], {}
START = datetime.now(timezone.utc)
PW_FIELDS = ("password", "date_of_birth", "must_change_password", "password_changed_at", "password_last_reset_at", "password_reset_reason", "password_reset_at", "password_reset_by")
ORIG = {}
PRIVATE = {"passport_number", "iban", "basic_salary", "date_of_birth", "emirates_id", "personal_mobile", "bank_account_number", "password"}


def ok(name, cond, extra=None):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:300]}"))
    if not cond:
        FAILS.append(name)


def login(e, pw=PW):
    return requests.post(f"{BASE}/login", json={"employee_id": e, "password": pw}, timeout=60)


def h(e):
    if e not in TOK:
        TOK[e] = login(e).json()["access_token"]
    return {"Authorization": f"Bearer {TOK[e]}"}


def call(method, path, who, **kw):
    hd = {**h(who), **kw.pop("headers", {})}
    return requests.request(method, f"{BASE}{path}", headers=hd, timeout=90, **kw)


def code(r):
    try:
        return r.status_code, (r.json().get("code") or r.json().get("detail"))
    except Exception:
        return r.status_code, r.text[:120]


def restore():
    """Put QA 9012 back exactly as it was (updates only)."""
    if not ORIG:
        return
    keep = {k: ORIG[k] for k in PW_FIELDS if k in ORIG}
    drop = {k: "" for k in PW_FIELDS if k not in ORIG}
    db.users.update_one({"employee_id": TMP}, {"$set": keep, **({"$unset": drop} if drop else {})})
    TOK.pop(TMP, None)


def seed():
    db.tickets.update_one({"ticket_id": TKT}, {"$set": {
        "ticket_id": TKT, "title": "QA security review ticket", "description": "fixture", "category": "qa_test", "status": "pending_confirmation", "is_test": True,
        "created_by": "9011", "created_by_name": "QA-MANAGER (TEST)", "assigned_to": "9013", "assigned_to_name": "QA-STAFF (TEST)", "resolved_by": "9013",
        "routed_to_department": "QA-NOWHERE", "department": "QA-NOWHERE", "store_id": "HAMDAN", "priority": "low", "attachments": [], "updated_at": START},
        "$setOnInsert": {"created_at": START}}, upsert=True)


def p01():
    body = json.dumps({"employee_id": "9011", "new_password": STRONG, "requested_by": "9001"})
    for who, ct in (("9013", "application/vnd.api+json"), ("9012", "text/plain")):
        r = call("POST", "/admin-reset-password", who, data=body, headers={"Content-Type": ct})
        ok(f"P0-01 admin reset naming an admin under '{ct}' → 403", r.status_code == 403, code(r))
    r = call("POST", "/admin-reset-password", "9013", json={"employee_id": "9011", "new_password": STRONG, "requested_by": "9013"})
    ok("P0-01 staff cannot reset a password as themselves", r.status_code == 403, code(r))
    r = call("POST", "/admin-reset-to-default", "9013", json={"employee_id": "9011", "requested_by": "9013"})
    ok("P0-01 staff cannot reset-to-default", r.status_code == 403, code(r))
    r = call("POST", "/password/change", "9011", json={"employee_id": "9013", "new_password": STRONG})
    ok("P0-01 a manager cannot change a subordinate's password", r.status_code == 403, code(r))
    ok("P0-01 9011 still signs in with the old password", login("9011").status_code == 200)
    ok("P0-01 9013 still signs in with the old password", login("9013").status_code == 200)
    r = call("POST", "/admin-reset-password", "9011", json={"employee_id": "9001", "new_password": STRONG, "requested_by": "9011"})
    ok("P0-01 a manager cannot reset an admin", r.status_code == 403, code(r))


def dob_flow():
    dflt = default_password_from_dob(DOB)
    ORIG.update(db.users.find_one({"employee_id": TMP}, {"_id": 0, **{k: 1 for k in PW_FIELDS}}) or {})
    db.users.update_one({"employee_id": TMP}, {"$set": {"date_of_birth": DOB, "password": hash_password(dflt), "must_change_password": False}})
    TOK.pop(TMP, None)
    r = login(TMP, dflt)
    d = r.json() if r.status_code == 200 else {}
    ok("DOB default: sign-in answers must_change_password", r.status_code == 200 and d.get("must_change_password") is True and d.get("access_token"), code(r))
    hd = {"Authorization": f"Bearer {d.get('access_token')}"}
    r = requests.get(f"{BASE}/notifications/{TMP}", headers=hd, timeout=60)
    ok("DOB default: every other call is blocked until the password is changed", code(r) == (401, "password_change_required"), code(r))
    r = requests.post(f"{BASE}/password/change", headers=hd, json={"employee_id": TMP, "new_password": dflt}, timeout=60)
    ok("DOB default: the date of birth is refused as the new password", r.status_code == 400, code(r))
    r = requests.post(f"{BASE}/password/change", headers=hd, json={"employee_id": "9013", "new_password": STRONG}, timeout=60)
    ok("DOB default: cannot change somebody else's password meanwhile", r.status_code == 403, code(r))
    r = requests.post(f"{BASE}/password/change", headers=hd, json={"employee_id": TMP, "new_password": STRONG}, timeout=60)
    d2 = r.json() if r.status_code == 200 else {}
    ok("DOB default: a strong new password is accepted", r.status_code == 200 and d2.get("access_token"), code(r))
    r = requests.get(f"{BASE}/notifications/{TMP}", headers={"Authorization": f"Bearer {d2.get('access_token')}"}, timeout=60)
    ok("DOB default: the app works again after the change", r.status_code == 200, code(r))
    u = db.users.find_one({"employee_id": TMP}) or {}
    ok("DOB default: flag cleared and change recorded", u.get("must_change_password") is False and u.get("password_changed_at"))
    r = login(TMP, STRONG)
    ok("Changed password: next sign-in is NOT asked again", r.status_code == 200 and r.json().get("must_change_password") is False, code(r))
    ok("Changed password: the old default no longer works", login(TMP, dflt).status_code in (400, 401, 403))
    r = call("POST", "/admin-reset-password", "9001", json={"employee_id": TMP, "new_password": STRONG + "9", "requested_by": "9001"})
    ok("Admin can still reset a staff password", r.status_code == 200, code(r))
    sweep = db.settings.find_one({"setting_type": "default_password_sweep"}) or {}
    ok("One-time sweep ran and is recorded", bool(sweep.get("done_at")), sweep)
    restore()
    ok("QA accounts (changed passwords) were not flagged", db.users.count_documents({"employee_id": {"$in": QA}, "must_change_password": True}) == 0)
    ok("QA 9012 signs in with its usual password again", login(TMP).status_code == 200)


def p02():
    r = call("PUT", "/profile-update-requests/NOPE", "9013", json={"action": "approve", "reviewed_by": "9001"})
    ok("P0-02 staff cannot approve profile changes", r.status_code == 403, code(r))
    r = call("POST", "/payroll/advances", "9013", json={"employee_id": "9013", "amount": 5000, "monthly_installment": 100, "advance_type": "advance", "approved_by": "9001"})
    ok("P0-02 staff cannot record an advance", r.status_code == 403, code(r))
    r = call("POST", "/payroll/advances/payment", "9013", json={"advance_id": "NOPE", "amount": 1, "paid_by": "9001"})
    ok("P0-02 staff cannot record an advance payment", r.status_code == 403, code(r))
    r = call("POST", "/scheme-incentives/payment", "9013", json={"employee_id": "9013", "amount": 999, "payment_date": "2026-12-04", "paid_by": "9001"})
    ok("P0-02 staff cannot record a scheme payment", r.status_code == 403, code(r))
    r = call("PUT", "/scheme-incentives/NOPE", "9013", json={"incentive_paid": True})
    ok("P0-02 staff cannot edit a scheme record", r.status_code == 403, code(r))
    r = call("PUT", "/scheme-incentives/NOPE", "9001", json={"incentive_paid": True, "$where": "1"})
    ok("P0-02 scheme record: unknown fields are dropped (allowlist)", r.status_code == 400, code(r))
    r = call("PUT", "/scheme-incentives/NOPE-QA", "9001", json={"customer_name": "x"})
    ok("P0-02 scheme record: an admin still reaches the update", r.status_code == 404, code(r))
    r = call("POST", "/incentive-settings/seed-defaults?created_by=9001", "9013")
    ok("P0-02 staff cannot seed incentive settings by naming an admin", r.status_code == 403, code(r))
    r = call("POST", "/leave/NOPE/action?action_by=9001", "9013", json={"action": "approve"})
    ok("P0-02 leave decision reaches the lookup, not a client-named approver", r.status_code == 404, code(r))
    # tickets — one seeded ticket, raised by 9011, fixed by 9013
    r = call("POST", f"/tickets/{TKT}/confirm?confirmed_by=9011", "9013")
    ok("P0-02 the engineer cannot confirm their own fix (even naming the requester)", r.status_code == 403, code(r))
    db.tickets.update_one({"ticket_id": TKT}, {"$set": {"status": "in_progress", "created_by": "9013", "assigned_to": "9013"}})
    r = call("POST", f"/tickets/{TKT}/resolve?resolved_by=9011&resolution_notes=x", "9013")
    ok("P0-02 nobody resolves a ticket they raised", r.status_code == 403, code(r))
    db.tickets.update_one({"ticket_id": TKT}, {"$set": {"created_by": "9011", "assigned_to": "9011"}})
    r = call("POST", f"/tickets/{TKT}/start?started_by=9011", "9013")
    ok("P0-02 staff cannot start someone else's ticket", r.status_code in (400, 403), code(r))
    db.tickets.update_one({"ticket_id": TKT}, {"$set": {"status": "approved"}})
    r = call("POST", f"/tickets/{TKT}/assign?assigned_by=9001&assigned_to=9013", "9013")   # QA 9013 holds Helpdesk IT Queue → Assign in Permission Center
    t = db.tickets.find_one({"ticket_id": TKT}) or {}
    ok("P0-02 an assignment is recorded under the signed-in person, not the admin named in the URL", r.status_code == 403 or t.get("assigned_by") == "9013", (code(r), t.get("assigned_by")))
    db.tickets.update_one({"ticket_id": TKT}, {"$set": {"status": "pending_approval", "created_by": "9013", "pending_approval_by": "9011", "pending_approval_by_name": "QA-MANAGER (TEST)"}})
    r = call("POST", f"/tickets/{TKT}/approve?approved_by=9011", "9013")
    ok("P0-02 a requester approving their own ticket gets 403", r.status_code == 403, code(r))
    ok("P0-02 the seeded ticket was never changed by the refused calls", (db.tickets.find_one({"ticket_id": TKT}) or {}).get("status") == "pending_approval")
    db.tickets.update_one({"ticket_id": TKT}, {"$set": {"status": "pending_confirmation", "created_by": "9011", "assigned_to": "9013", "resolved_by": "9013"}, "$unset": {"pending_approval_by": "", "pending_approval_by_name": ""}})
    r = call("POST", f"/tickets/{TKT}/confirm?confirmed_by=9013&feedback=ok", "9011")
    ok("P0-02 the person who raised the ticket can still confirm it", r.status_code == 200, code(r))
    t = db.tickets.find_one({"ticket_id": TKT}) or {}
    ok("P0-02 confirmation is recorded under the signed-in person", t.get("store_confirmed_by") == "9011", t.get("store_confirmed_by"))


def p03():
    for m, path, kw in [("GET", "/email/config", {}), ("PUT", "/email/config", {"json": {"smtp_server": "evil", "smtp_port": 25, "sender_email": "a@b.c", "sender_password": "x"}}),
                        ("GET", "/email/log", {}), ("GET", "/erp/config", {}), ("POST", "/erp/config?created_by=9001", {"json": {"base_url": "https://evil.example"}}),
                        ("POST", "/erp/test-connection", {}), ("PUT", "/settings/sla", {"json": {"x": 1}}), ("POST", "/settings/sla/reset", {}),
                        ("PUT", "/settings/general", {"json": {"company_name": "x"}}), ("PUT", "/settings/score-weights", {"json": {}}),
                        ("PUT", "/settings/document-expiry", {"json": {"x": 1}}), ("PUT", "/settings/gp-thresholds", {"json": {"warn_gp_pct": 1}}),
                        ("PUT", "/settings/admin-tab-access", {"json": {"employee_ids": ["9013"], "actor_employee_id": "007", "actor_role": "superadmin"}}),
                        ("POST", "/whatsapp/test-send", {"json": {"recipient_phone": "+971500000000", "message": "x"}}),
                        ("POST", "/notification-center/dispatch", {"json": {"event_type": "x", "recipients": {}}}),
                        ("POST", "/notifications", {"json": {"recipient_id": "9011", "title": "x", "message": "y", "type": "z"}}),
                        ("POST", "/audit-log", {"json": {"action": "login_failed", "details": "forged"}}),
                        ("POST", "/audit-log", {"json": {"action": "login"}}), ("POST", "/audit-log", {"json": {"action": "account_unlocked"}})]:
        r = call(m, path, "9013", **kw)
        ok(f"P0-03 staff {m} {path.split('?')[0]} → 403", r.status_code == 403, code(r))
    forged = db.audit_log.count_documents({"action": "login_failed", "details": "forged"})
    ok("P0-03 no forged failed-login row was written", forged == 0, forged)
    r = call("POST", "/audit-log", "9013", json={"employee_id": "9013", "action": "qa_sec_probe", "details": "x"})
    row = db.audit_log.find_one({"action": "qa_sec_probe"}, sort=[("timestamp", -1)]) or {}
    ok("P0-03 ordinary app events are still logged, under the signed-in person", r.status_code == 200 and row.get("employee_id") == "9013", (code(r), row.get("employee_id")))
    for path in ("/email/config", "/erp/config", "/audit-log?limit=1", "/audit-log/login-report?days=1", "/notifications-report", "/email/log?limit=1"):
        r = call("GET", path, "9001")
        ok(f"P0-03 admin GET {path.split('?')[0]} → 200", r.status_code == 200, code(r))
    cur = requests.get(f"{BASE}/settings/sla", headers=h("9001"), timeout=60).json()
    r = call("PUT", "/settings/sla", "9001", json=cur)
    ok("P0-03 admin can still save the SLA settings (same values)", r.status_code == 200, code(r))


def p04():
    for path in ("/notifications/9011", "/notifications/summary/9011", "/push-tokens/9011", "/audit-log", "/audit-log/login-report", "/payroll/advances",
                 "/users/my-team/9001", "/users/manager/9011/team", "/users/director/9012/team", "/leave/pending-approvals/9011"):
        r = call("GET", path, "9013")
        ok(f"P0-04 staff GET {path} → 403", r.status_code == 403, code(r))
    r = call("POST", "/notifications/9011/read-all", "9013")
    ok("P0-04 staff cannot mark another person's notifications read", r.status_code == 403, code(r))
    ok("P0-04 own notifications still open", call("GET", "/notifications/9013", "9013").status_code == 200)
    ok("P0-04 admin can open a staff member's notifications", call("GET", "/notifications/9013", "9001").status_code == 200)
    n = db.notifications.find_one({"recipient_employee_id": "9011", "is_read": False}, {"_id": 0, "notification_id": 1})
    if n and n.get("notification_id"):
        r = call("POST", f"/notifications/{n['notification_id']}/read", "9013")
        still = db.notifications.find_one({"notification_id": n["notification_id"]}) or {}
        ok("P0-04 staff cannot mark someone else's single notification read", r.status_code == 404 and still.get("is_read") is False, code(r))
    r = call("GET", "/users/branch/AL QUOZ", "9013")
    rows = r.json() if r.status_code == 200 else []
    leaks = [u.get("employee_id") for u in rows if u.get("employee_id") != "9013" and PRIVATE & set(u)]
    ok("P0-04 branch list: colleagues come without passport / IBAN / salary / date of birth", r.status_code == 200 and len(rows) > 0 and not leaks, (code(r), leaks[:5]))
    ok("P0-04 branch list still carries colleagues' names", any(u.get("employee_id") != "9013" and u.get("name") for u in rows))
    r = call("GET", "/users/branch/AL QUOZ", "9001")
    rows = r.json() if r.status_code == 200 else []
    ok("P0-04 branch list: an admin still gets the full record", any(PRIVATE & set(u) for u in rows), code(r))
    r = call("GET", "/users/my-team/9011", "9011")
    rows = r.json() if r.status_code == 200 else []
    leaks = [u.get("employee_id") for u in rows if PRIVATE & set(u)]
    ok("P0-04 a manager's own team opens, without private fields", r.status_code == 200 and not leaks, (code(r), leaks[:5]))
    r = call("GET", "/profile-update-requests", "9013")
    rows = r.json() if r.status_code == 200 else None
    rows = rows.get("requests", rows) if isinstance(rows, dict) else rows
    ok("P0-04 staff see only their own profile requests", r.status_code == 200 and all(x.get("employee_id") == "9013" for x in (rows or [])), code(r))
    tracked = os.popen("cd /app && git ls-files backend/production_sync_data.json backend/scripts/_backup_production_sync_data.json backend/migration_data.json .qa_tmp/live_users.json").read().split()
    ok("P0-04 staff data exports are gone from the working tree", not any(os.path.exists(os.path.join("/app", f)) for f in tracked), tracked)


def p05():
    r = call("POST", "/tasks", "9011", json={"title": "<img src=x onerror=alert(1)> QA-SEC-TASK", "description": "<script>alert(1)</script>", "assigned_to": "9013", "assigned_by": "9001"})
    d = r.json() if r.status_code == 200 else {}
    ok("P0-05 task created under the signed-in person", r.status_code == 200 and d.get("assigned_by") == "9011", (code(r), d.get("assigned_by")))
    ok("P0-05 task title / description are stored without markup", "<" not in (d.get("title") or "<") and "<" not in (d.get("description") or "<"), d.get("title"))
    if d.get("task_id"):
        call("PUT", f"/tasks/{d['task_id']}/status", "9011", json={"status": "cancelled", "employee_id": "9011", "notes": "QA check finished"})
        r = call("POST", f"/tasks/{d['task_id']}/comments", "9011", json={"employee_id": "9011", "employee_name": "<b>Somebody Else</b>", "text": "<svg onload=alert(1)>"})
        t = db.tasks.find_one({"task_id": d["task_id"]}) or {}
        cm = (t.get("comments") or [{}])[-1]
        ok("P0-05 comment: real name, no markup", r.status_code == 200 and cm.get("employee_name") == "QA-MANAGER (TEST)" and "<" not in (cm.get("text") or "<"), (code(r), cm))
    js = open("/app/backend/static/js/task-management.js").read()
    ok("P0-05 portal task screen escapes titles", "'+tmEsc(t.title)+'" in js and "'+t.title+'" not in js and "'+cm.text+'" not in js)
    png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
    r = call("POST", f"/tickets/{TKT}/attachments?uploaded_by=9011", "9011", files={"file": ("x.html", b"<script>alert(1)</script>", "text/html")})
    ok("P0-05 HTML attachments are refused", r.status_code == 400, code(r))
    r = call("POST", f"/tickets/{TKT}/attachments?uploaded_by=9011", "9011", files={"file": ("shot.png", png, "image/png")})
    att = (r.json().get("attachment") or {}) if r.status_code == 200 else {}
    ok("P0-05 picture attachment still uploads", r.status_code == 200 and att.get("attachment_id"), code(r))
    if att.get("attachment_id"):
        r = call("GET", f"/tickets/{TKT}/attachments/{att['attachment_id']}", "9011")
        ok("P0-05 picture opens inline with nosniff", r.status_code == 200 and r.headers.get("x-content-type-options") == "nosniff" and r.headers.get("content-disposition", "").startswith("inline")
           and r.headers.get("content-type", "").startswith("image/png"), dict(r.headers))
        db.tickets.update_one({"ticket_id": TKT, "attachments.attachment_id": att["attachment_id"]}, {"$set": {"attachments.$.content_type": "text/html"}})
        r = call("GET", f"/tickets/{TKT}/attachments/{att['attachment_id']}", "9011")
        ok("P0-05 any other stored type is forced to download as a plain file", r.status_code == 200 and r.headers.get("content-disposition", "").startswith("attachment")
           and r.headers.get("content-type", "").startswith("application/octet-stream"), dict(r.headers))


if __name__ == "__main__":
    seed()
    try:
        for fn in (p01, dob_flow, p03, p04, p05, p02):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                ok(f"{fn.__name__} ran to the end", False, repr(e))
    finally:
        restore()
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'}")
    for f in FAILS:
        print("  -", f)
    sys.exit(1 if FAILS else 0)
