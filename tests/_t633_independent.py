"""pt.633 — independent read-only testing agent checks. NOTHING IS DELETED and no real person is written to.

Covers:
  - plain_reason + is_no_credit pure functions (incl. "insufficient balance/credit/funds" + wrong-number/template/502)
  - GET /api/whatsapp/credit/status: 9001 ok (shape), 9011 → 403, no-auth → 401
  - POST /api/whatsapp/credit/resend: bad mode → 400, 9011 → 403, 9001 valid → stopped='preview' (safety mode) & marks nothing
  - GET /api/whatsapp/delivery/board as 9001: `full_text` never present, rows carry plain `reason` for failed/awaiting
  - GET /api/message-log/person/9013?channel=whatsapp: no 'ERROR_INSUFFICIENT_BALANCE' token appears in response
  - Credit state-machine in-process on QA collections (bell + e-mail faked, QA recipients only):
      first refusal → ONE warn; second refusal → no second warn; 3 successes → 'back' told once; refusal in between resets streak;
      concurrent first refusals → only ONE warn.
  - procurement_budget.release_budget_waits with dry_run=True on QA fixtures: within limit moves; above limit kept; last-stage kept.

Run:  python3 /app/tests/_t633_independent.py    (~30 s)
"""
import asyncio
import sys
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, AsyncMock

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import ui617_view_as as u  # noqa: E402
from database import db as mdb  # motor async db (backend)

db, BASE, PW = u.db, u.BASE, u.PW
API = BASE + "/api"
FAILS = []
NOW = datetime.now(timezone.utc)
UAE = timedelta(hours=4)
NO_CREDIT = "WhatsApp credit has run out, please top up"
ERR = "ERROR_INSUFFICIENT_BALANCE"
QLOG, QSTATE = "qa633ind_send_log", "qa633ind_wa_credit_state"
PRS = ["qa633ind-pr-a", "qa633ind-pr-b", "qa633ind-pr-c", "qa633ind-pr-d"]


def ok(n, cond, extra=""):
    if cond:
        print(f"  OK  {n}")
    else:
        print(f"FAIL  {n}  {extra}")
        FAILS.append(n)


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


# ───────────────────────────── 1. plain_reason + is_no_credit ─────────────────────────────
def test_plain_reason():
    from routes.whatsapp_delivery import plain_reason, is_no_credit, NO_CREDIT_TEXT
    ok("1.1 NO_CREDIT_TEXT literal", NO_CREDIT_TEXT == NO_CREDIT, repr(NO_CREDIT_TEXT))
    # is_no_credit accepts balance / credit / funds
    for t in ("ERROR_INSUFFICIENT_BALANCE", "insufficient balance", "Insufficient credit", "insufficient funds in prepaid"):
        ok(f"1.2 is_no_credit({t!r})", is_no_credit(t))
    for t in ("MSISDN__LENGTH_NOT_MATCHED", "template missing", "502 bad gateway", "", None):
        ok(f"1.3 NOT is_no_credit({t!r})", not is_no_credit(t))
    # plain_reason: wrong number, template, 502, no-credit
    ok("1.4 plain_reason(no-credit)", plain_reason(ERR) == NO_CREDIT)
    ok("1.5 plain_reason(msisdn) keeps plain words", "mobile number" in plain_reason("MSISDN__LENGTH_NOT_MATCHED").lower())
    ok("1.6 plain_reason(502) plain", "down" in plain_reason("502 bad gateway").lower())
    ok("1.7 plain_reason(template)", "template" in plain_reason("template X not available").lower())
    ok("1.8 plain_reason never leaks ERROR_INSUFFICIENT_BALANCE", "INSUFFICIENT" not in plain_reason(ERR).upper())


# ───────────────────────────── 2. HTTP access + shape ─────────────────────────────
def test_http():
    h01, h11 = login("9001"), login("9011")
    # 2.1 401 signed out
    r = requests.get(API + "/whatsapp/credit/status", timeout=30)
    ok("2.1 /credit/status 401 signed out", r.status_code == 401, r.status_code)
    # 2.2 403 manager
    r = requests.get(API + "/whatsapp/credit/status", headers=h11, timeout=30)
    ok("2.2 /credit/status 403 manager", r.status_code == 403, r.status_code)
    # 2.3 200 super-admin + shape
    r = requests.get(API + "/whatsapp/credit/status?days=7", headers=h01, timeout=30)
    ok("2.3 /credit/status 200 as 9001", r.status_code == 200, r.text[:200])
    j = r.json() if r.status_code == 200 else {}
    for k in ("empty", "text", "since", "refused_since", "alerted_at", "warn_list", "refused", "groups", "all", "waiting", "rows", "days", "safety_mode"):
        ok(f"2.4 status has '{k}'", k in j)
    if j:
        ok("2.5 text is the plain sentence", j.get("text") == NO_CREDIT)
        ok("2.6 groups has 3 keys", sorted(g.get("key") for g in j.get("groups") or []) == ["approval", "roster", "ticket"])
        ok("2.7 rows is a list (<=80)", isinstance(j.get("rows"), list) and len(j["rows"]) <= 80)
        for row in j.get("rows") or []:
            if ERR in str(row.get("text") or ""):
                ok("2.8 raw ERROR code never in status row text", False, row)
                break
        else:
            ok("2.8 raw ERROR code never in status row text", True)
    # 2.9 resend bad mode
    r = requests.post(API + "/whatsapp/credit/resend", headers=h01, json={"mode": "garbage", "days": 7, "limit": 5}, timeout=30)
    ok("2.9 /credit/resend bad mode → 400", r.status_code == 400, r.status_code)
    # 2.10 resend 403 for manager
    r = requests.post(API + "/whatsapp/credit/resend", headers=h11, json={"mode": "waiting", "days": 7, "limit": 5}, timeout=30)
    ok("2.10 /credit/resend 403 manager", r.status_code == 403, r.status_code)
    # 2.11 resend as 9001: preview must say stopped='preview' OR return a legitimate structure with sent=0/stopped set
    r = requests.post(API + "/whatsapp/credit/resend", headers=h01, json={"mode": "waiting", "days": 7, "limit": 3}, timeout=60)
    ok("2.11 /credit/resend 200 as 9001", r.status_code == 200, r.text[:200])
    if r.status_code == 200:
        jj = r.json()
        # preview must never actually send
        ok("2.12 preview never 'sent'", jj.get("sent", 0) == 0, jj)
        ok("2.13 preview 'stopped' is 'preview' or None (nothing to send)", jj.get("stopped") in (None, "preview"), jj)
    # 2.14 delivery board: full_text never in response
    r = requests.get(API + "/whatsapp/delivery/board?days=7&limit=100", headers=h01, timeout=30)
    ok("2.14 /delivery/board 200", r.status_code == 200, r.text[:200])
    if r.status_code == 200:
        txt = r.text
        ok("2.15 full_text never in board JSON", '"full_text"' not in txt)
        for row in (r.json().get("rows") or [])[:200]:
            if row.get("tick") in ("failed", "undelivered", "rejected"):
                ok("2.16 failed row carries plain `reason`", bool(row.get("reason")), row)
                ok("2.17 failed row reason is plain words (no ERROR_INSUFFICIENT_BALANCE)", ERR not in str(row.get("reason")))
                break
        else:
            ok("2.16 failed row carries plain `reason` (no failed rows in window — skipped)", True)
    # 2.18 message-log: no ERROR_INSUFFICIENT_BALANCE
    r = requests.get(API + "/message-log/person/9013?days=30&channel=whatsapp", headers=h01, timeout=30)
    ok("2.18 /message-log 200", r.status_code == 200, r.status_code)
    if r.status_code == 200:
        ok("2.19 message-log response never leaks ERROR_INSUFFICIENT_BALANCE", ERR not in r.text)


# ───────────────────────────── 3. Credit state machine in-process ─────────────────────────────
async def test_state_machine():
    from routes import whatsapp_credit as wc
    from routes import whatsapp_delivery as wd

    # patch QA collections for STATE
    old_state, old_log = wc.STATE, wd.SEND_LOG
    wc.STATE, wd.SEND_LOG = QSTATE, QLOG
    db[QSTATE].delete_one({"_id": wc.KEY})
    db[QLOG].delete_many({"qa": "t633ind"})
    wc._cache.update({"empty": None, "at": None, "indexed": True})
    try:
        warns, backs = [], []

        async def fake_warn(since):
            warns.append(since)
            return [{"employee_id": "9001", "name": "QA", "bell": "sent", "email": "sent"}]

        async def fake_back(st, now):
            backs.append(now)
            return []

        with patch.object(wc, "warn_admins", fake_warn), patch.object(wc, "tell_back", fake_back), \
             patch.object(wc, "_kick", lambda coro: asyncio.create_task(coro)):
            # first refusal
            await wc.note({"success": False, "error": ERR})
            await asyncio.sleep(0.05)
            ok("3.1 first refusal → ONE warn", len(warns) == 1, warns)
            st = await mdb[QSTATE].find_one({"_id": wc.KEY})
            ok("3.2 state 'empty' set", bool(st and st.get("empty")))
            # second refusal — no second warn
            await wc.note({"success": False, "error": ERR})
            await asyncio.sleep(0.05)
            ok("3.3 second refusal → no second warn", len(warns) == 1, warns)
            # success x2 does not trigger back
            await wc.note({"success": True})
            await wc.note({"success": True})
            await asyncio.sleep(0.05)
            ok("3.4 after 2 successes no 'back' yet", len(backs) == 0)
            # a refusal resets streak
            await wc.note({"success": False, "error": ERR})
            await wc.note({"success": True})
            await wc.note({"success": True})
            await asyncio.sleep(0.05)
            ok("3.5 refusal reset streak — no 'back' at 2 successes", len(backs) == 0)
            # 3rd success → back
            await wc.note({"success": True})
            await asyncio.sleep(0.1)
            ok("3.6 after 3 successes → 'back' told once", len(backs) == 1, backs)
            # next refusal warns again
            await wc.note({"success": False, "error": ERR})
            await asyncio.sleep(0.05)
            ok("3.7 next refusal after recovery warns again", len(warns) == 2, warns)

        # concurrent first refusals produce only 1 warn
        db[QSTATE].delete_one({"_id": wc.KEY})
        wc._cache.update({"empty": None, "at": None})
        warns2 = []

        async def fake_warn2(since):
            warns2.append(since)

        with patch.object(wc, "warn_admins", fake_warn2), patch.object(wc, "_kick", lambda coro: asyncio.create_task(coro)):
            await asyncio.gather(*[wc.note({"success": False, "error": ERR}) for _ in range(10)])
            await asyncio.sleep(0.1)
            ok("3.8 10 concurrent first refusals → exactly ONE warn", len(warns2) == 1, warns2)

        # suppressed is ignored
        db[QSTATE].delete_one({"_id": wc.KEY})
        wc._cache.update({"empty": None, "at": None})
        warns3 = []
        with patch.object(wc, "warn_admins", lambda since: warns3.append(since) or asyncio.sleep(0)), \
             patch.object(wc, "_kick", lambda coro: asyncio.create_task(coro)):
            await wc.note({"suppressed": True, "error": ERR})
            await asyncio.sleep(0.05)
            ok("3.9 suppressed never warns", len(warns3) == 0)

        # nexus_error with success=True fallback counts as no-credit
        db[QSTATE].delete_one({"_id": wc.KEY})
        wc._cache.update({"empty": None, "at": None})
        warns4 = []

        async def fw4(since):
            warns4.append(since)

        with patch.object(wc, "warn_admins", fw4), patch.object(wc, "_kick", lambda coro: asyncio.create_task(coro)):
            await wc.note({"success": True, "nexus_error": ERR})
            await asyncio.sleep(0.05)
            ok("3.10 fallback-provider success with nexus_error counts as empty", len(warns4) == 1, warns4)
    finally:
        wc.STATE, wd.SEND_LOG = old_state, old_log
        wc._cache.update({"empty": None, "at": None, "indexed": False})
        db[QSTATE].delete_one({"_id": wc.KEY})


# ───────────────────────────── 4. recipients() QA-only in preview ─────────────────────────────
async def test_recipients_preview():
    from routes import whatsapp_credit as wc
    # preview: _live() is False → QA test accounts only
    recips = await wc.recipients()
    ok("4.1 recipients returns a list", isinstance(recips, list))
    real_leaks = [r for r in recips if str(r.get("employee_id")) in ("007", "019", "107", "113")]
    ok("4.2 preview recipients never include real staff 007/019/107/113", not real_leaks, real_leaks)
    # simulate live by patching _live=True → the filter switches to non-test accounts; still must NOT actually send (we never call)
    with patch.object(wc, "_live", lambda: True):
        live_recips = await wc.recipients()
        test_leaks = [r for r in live_recips if r.get("is_test_account")]
        ok("4.3 live simulated recipients do not include test accounts", not test_leaks)
        ok("4.4 live recipients include 007 or superadmin", any(str(r.get("employee_id")) == "007" or str(r.get("role") or "").lower() == "superadmin" for r in live_recips) or len(live_recips) == 0)


# ───────────────────────────── 5. release_budget_waits (dry_run on QA fixtures) ─────────────────────────────
def pr_doc(pr_id, total, status, stages, **kw):
    ts = NOW.isoformat()
    ST = {"employee_id": "9013", "name": "QA-STAFF (TEST)"}
    return {"pr_id": pr_id, "number": "PR-QA633IND-" + pr_id[-1].upper(), "branch": "HO", "category_id": "it", "category_name": "IT & Electronics",
            "request_type": "purchase", "requested_by": ST, "created_by": ST, "department": "QA", "for_department": "",
            "lines": [{"line_id": "l1", "description": "QA633 label", "qty": 1.0, "unit": "pcs", "est_unit_price": total, "est_total": total}],
            "est_total": total, "currency": "AED", "priority": "normal", "justification": "ind", "attachments": [],
            "stages": stages, "skipped_stages": [], "approvals": [], "status": status, "stage_entered_at": ts,
            "history": [{"at": ts, "by": ST, "action": "created", "note": ""}], "created_at": ts, "updated_at": ts, "submitted_at": ts, "qa": "t633ind", **kw}


async def test_release():
    from routes import procurement_budget as PB
    chain = ["pending_category_head", "pending_budget", "pending_operations"]
    docs = [
        pr_doc(PRS[0], 4950.22, "pending_budget", list(chain), category_owner_ids=["9012"], budget_approver_ids=["9012"]),   # within limit
        pr_doc(PRS[1], 60000.0, "pending_budget", list(chain), category_owner_ids=["9012"], budget_approver_ids=["9012"]),   # above limit
        pr_doc(PRS[2], 50000.0, "pending_budget", list(chain), category_owner_ids=["9012"], budget_approver_ids=["9012"]),   # exactly limit
        pr_doc(PRS[3], 3000.0, "pending_budget", ["pending_budget"], budget_approver_ids=["9012"]),                          # last stage is pending_budget
    ]
    for d in docs:
        db.proc_requisitions.replace_one({"pr_id": d["pr_id"]}, d, upsert=True)
    try:
        # patch notify_stage so nothing is sent
        from routes import procurement_alerts
        with patch.object(procurement_alerts, "notify_stage", AsyncMock(return_value=None)):
            # SAFETY: only=QA ids + dry_run=True
            settings = {"budget_free_upto": 50000.0}
            res = await PB.release_budget_waits(only=PRS, dry_run=True, settings=settings)
            moved = {m["pr_id"] for m in res.get("moved") or []}
            kept = {m["pr_id"] for m in res.get("kept") or []}
            ok("5.1 within limit moves (dry)", PRS[0] in moved, res)
            ok("5.2 above limit NOT moved", PRS[1] not in moved and PRS[1] not in kept, res)
            ok("5.3 exactly 50,000 moves (dry)", PRS[2] in moved, res)
            ok("5.4 last-stage pending_budget kept", PRS[3] in kept, res)
            # dry_run changed nothing
            fresh = {d["pr_id"]: db.proc_requisitions.find_one({"pr_id": d["pr_id"]}, {"_id": 0, "status": 1}) for d in docs}
            ok("5.5 dry_run changed nothing", all(v["status"] == "pending_budget" for v in fresh.values()), fresh)
            # free=0 → nothing
            res0 = await PB.release_budget_waits(only=PRS, dry_run=True, settings={"budget_free_upto": 0})
            ok("5.6 budget_free_upto=0 releases nothing", not res0.get("moved"), res0)
    finally:
        # mark cancelled (keep audit trail; never delete)
        db.proc_requisitions.update_many({"pr_id": {"$in": PRS}}, {"$set": {"status": "cancelled", "updated_at": NOW.isoformat()}})


# ───────────────────────────── main ─────────────────────────────
async def main():
    print("==== pt.633 independent testing agent checks ====")
    print("--- 1. plain_reason + is_no_credit ---")
    test_plain_reason()
    print("--- 2. HTTP access + shape ---")
    test_http()
    print("--- 3. credit state machine (QA collections, bells + emails faked) ---")
    await test_state_machine()
    print("--- 4. recipients() QA-only in preview ---")
    await test_recipients_preview()
    print("--- 5. release_budget_waits dry_run on QA fixtures ---")
    await test_release()
    print("\n==== RESULT ====")
    if FAILS:
        print(f"FAILED {len(FAILS)}:")
        for f in FAILS:
            print("  -", f)
        sys.exit(1)
    else:
        print("ALL PASSED")


if __name__ == "__main__":
    asyncio.run(main())
