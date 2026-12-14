"""pt.644 — a request edited while it waits for approval keeps its approver and takes the steps of what it is NOW
(owner: PR-2026-0196, a store issue turned into a bill at the 'Administration Dept Head' step — the department head fell off the
step, the chain still went to the HO store, the phone card kept the old type / amount / 'No supplier yet').
ONLY QA DATA: department QA644 (head 9012), category qa644_svc, requests PR-QA644-*. Left cancelled / switched off at the end.
Run:  python3 /app/tests/t644_edit_keeps_route.py   (~1 min)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402

db, login, BASE = t5.db, t5.login, t5.BASE
PROC = BASE + "/api/procurement"
FAILS = []
DEPT, CAT, CAT_IT = "QA644", "qa644_svc", "qa644_it"
A, B, C, D = "qa644-pr-a", "qa644-pr-b", "qa644-pr-c", "qa644-pr-d"
PRS = [A, B, C, D]
MGR, DIR, ADM, STF = ({"employee_id": i, "name": n} for i, n in (("9011", "QA-MANAGER (TEST)"), ("9012", "QA-DIRECTOR (TEST)"), ("9001", "QA-ADMIN (TEST)"), ("9013", "QA-STAFF (TEST)")))
ISSUE_CHAIN = ["pending_line_manager", "pending_category_head", "pending_issue"]
LINE = {"description": "QA644 CSP service fee — incumbency certificate", "qty": 1, "unit": "pcs", "est_unit_price": 2260}


def ok(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" | {str(info)[:900]}"), flush=True)
    if not cond:
        FAILS.append(name)


def iso(mins=0):
    return (datetime.now(timezone.utc) + timedelta(minutes=mins)).isoformat()


def pr(i):
    return db.proc_requisitions.find_one({"pr_id": i}, {"_id": 0}) or {}


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


def pr_seed(pid, number, **kw):
    """A store issue for department QA644, raised by QA-STAFF, Line Manager (QA-MANAGER) approved, waiting at the QA644 Dept Head."""
    sub = iso(-60)
    return {"pr_id": pid, "number": number, "branch": "HO", "department": "RETAIL SALES", "request_type": "issue", "type_label": "Issue from HO store", "category_id": CAT,
            "category_name": "QA644 Services (test)", "category_owner_ids": ["9012"], "dept_head_id": "9012", "category_head_label": "Qa644 Dept Head", "for_department": DEPT,
            "requested_by": STF, "created_by": STF, "line_manager_ids": ["9011"], "tech_validator_ids": [], "budget_approver_ids": [], "cluster_head_ids": [], "issuer_ids": ["9012"],
            "lines": [{"line_id": "l1", "item_id": None, "brand": "", "model": "", **LINE, "qty": 1.0, "est_total": 2260.0}], "est_subtotal": 2260.0, "est_vat": 0.0, "est_total": 2260.0,
            "currency": "AED", "fx_per_aed": 1.0, "vat_applies": False, "priority": "urgent", "justification": "QA644 — raised as a store issue by mistake", "attachments": [], "bill": None,
            "stages": list(ISSUE_CHAIN), "skipped_stages": ["pending_store_head"], "status": "pending_category_head",
            "approvals": [{"stage": "pending_line_manager", "stage_label": "Line Manager / HOD approval", "action": "approved", "by": MGR, "at": iso(-50), "note": ""}],
            "history": [{"at": sub, "by": STF, "action": "submitted", "note": ""}], "created_at": sub, "updated_at": iso(-50), "submitted_at": sub, "stage_entered_at": iso(-50), "qa": "t644", **kw}


def bill_body(**kw):
    return {"branch": "HO", "request_type": "bill", "category_id": CAT, "for_department": DEPT, "priority": "urgent", "justification": "QA644 — it is a bill, not a store issue",
            "lines": [LINE], "bill": {"supplier_name": "QA644 Legacy Partners", "bill_no": "INV-QA644-1", "bill_date": "2026-12-27", "amount_incl_vat": 3200, "vat_amount": 160}, **kw}


def seed():
    now = iso()
    db.masters.update_one({"master_type": "department", "value": DEPT}, {"$set": {"metadata": {"department_id": "qa644-dept", "hod_id": "9012", "is_active": True, "created_by": "t644"}, "updated_at": now},
                                                                         "$setOnInsert": {"item_id": "qa644-dept", "created_at": now}}, upsert=True)
    for cid, name, owners, validators in ((CAT, "QA644 Services (test)", [], []), (CAT_IT, "QA644 IT (test)", ["9011"], [])):
        db.proc_categories.replace_one({"category_id": cid}, {
            "category_id": cid, "name": name, "icon": "receipt", "color": "#607D8B", "default_type": "purchase", "keywords": [], "owner_ids": owners, "owner_auto": False, "validator_ids": validators,
            "po_issuer_ids": [], "sort": 99, "is_active": True, "created_at": now, "updated_at": now, "qa": "t644"}, upsert=True)
    db.proc_invoices.update_many({"pr_id": {"$in": PRS}}, {"$set": {"pr_id": "qa644-old", "status": "cancelled"}})
    db.proc_purchase_orders.update_many({"pr_id": {"$in": PRS}}, {"$set": {"pr_id": "qa644-old", "status": "cancelled"}})
    for d in (pr_seed(A, "PR-QA644-A"), pr_seed(B, "PR-QA644-B"), pr_seed(C, "PR-QA644-C"), pr_seed(D, "PR-QA644-D")):
        db.proc_requisitions.replace_one({"pr_id": d["pr_id"]}, d, upsert=True)


def broken_c():
    """What the edit left behind before this fix (the owner's PR-2026-0196): a bill, still on the store-issue chain, nobody on its step."""
    return pr_seed(C, "PR-QA644-C", request_type="bill", type_label="Bill / expense approval", category_owner_ids=[], est_total=3200.0,
                   bill={"supplier_name": "QA644 Legacy Partners", "bill_no": "INV-QA644-3", "bill_date": "2026-12-27", "amount_incl_vat": 3200.0, "vat_amount": 160.0, "description": ""})


def finish():
    now = iso()
    db.proc_requisitions.update_many({"pr_id": {"$in": PRS}}, {"$set": {"status": "cancelled", "updated_at": now}})
    db.proc_invoices.update_many({"pr_id": {"$in": PRS}}, {"$set": {"status": "cancelled"}})
    db.proc_purchase_orders.update_many({"pr_id": {"$in": PRS}}, {"$set": {"status": "cancelled", "updated_at": now}})
    db.proc_categories.update_many({"category_id": {"$in": [CAT, CAT_IT]}}, {"$set": {"is_active": False, "owner_ids": []}})
    db.masters.update_one({"master_type": "department", "value": DEPT}, {"$set": {"metadata.hod_id": None, "metadata.is_active": False}})


def inbox_row(h, number):
    d = J(requests.get(PROC + "/my-summary?limit=20", headers=h, timeout=60))
    return next((r for r in d.get("inbox") or [] if r.get("number") == number), None)


def edit_part(Ad, Di):
    r0 = inbox_row(Di, "PR-QA644-A") or {}
    ok("before: the QA644 Dept Head has the store issue on his phone card (Issue · AED 2,260 · no supplier)", r0.get("request_type") == "issue" and r0.get("est_total") == 2260 and not r0.get("supplier_name"), r0)
    r = requests.put(f"{PROC}/requisitions/{A}", json=bill_body(), headers=Ad, timeout=90)
    d, p = J(r), pr(A)
    ok("an admin turns it into a bill (supplier + amount) while it waits: saved", r.status_code == 200 and p.get("request_type") == "bill" and p.get("est_total") == 3200, (r.status_code, d.get("detail")))
    ok("…the department head is STILL the approver of the step (he was dropped before)", p.get("category_owner_ids") == ["9012"] and p.get("dept_head_id") == "9012" and p.get("status") == "pending_category_head",
       {k: p.get(k) for k in ("category_owner_ids", "dept_head_id", "status")})
    ok("…the chain is a bill's chain now: no HO-store step, the money steps follow, the Line Manager's approval stands",
       "pending_issue" not in p.get("stages", []) and p.get("stages", [])[:2] == ISSUE_CHAIN[:2] and p["stages"][-1] in ("pending_finance", "pending_operations", "pending_md") and not p.get("issuer_ids")
       and [a["stage"] for a in p.get("approvals") or []] == ["pending_line_manager"], p.get("stages"))
    ok("…the history says the route was re-built", any(h.get("action") == "approval_steps_updated" and "HO store" not in (h.get("note") or "") for h in p.get("history") or []), [h for h in p.get("history") or [] if h.get("action") != "submitted"])
    ok("the admin sees who it waits on by name, and the step by its own name", [w.get("employee_id") for w in d.get("waiting_on") or []] == ["9012"] and d.get("acting_on_behalf") is True
       and d.get("stage_label") == "Qa644 Dept Head approval", (d.get("waiting_on"), d.get("acting_on_behalf"), d.get("stage_label")))
    hs = d.get("head_step") or {}
    ok("…and where that person is set: the head of QA644 (Masters → Departments); the category has no Category Head", hs.get("department") == DEPT and (hs.get("dept_head") or {}).get("employee_id") == "9012"
       and hs.get("category_heads") == [] and "Departments" in (hs.get("where") or ""), hs)
    mine = J(requests.get(f"{PROC}/requisitions/{A}", headers=Di, timeout=60))
    ok("the department head opens it: it is HIS step (not 'on behalf')", mine.get("can_act") is True and not mine.get("acting_on_behalf"), (mine.get("can_act"), mine.get("acting_on_behalf")))
    r1 = inbox_row(Di, "PR-QA644-A") or {}
    ok("his phone card now reads Bill · AED 3,200 · the supplier · 'Qa644 Dept Head'", r1.get("request_type") == "bill" and r1.get("est_total") == 3200 and r1.get("supplier_name") == "QA644 Legacy Partners"
       and r1.get("stage_label") == "Qa644 Dept Head approval", {k: r1.get(k) for k in ("request_type", "est_total", "supplier_name", "stage_label")})
    # a plain edit (wording only) changes nothing on the route
    before = pr(A)
    r = requests.put(f"{PROC}/requisitions/{A}", json=bill_body(justification="QA644 — wording only"), headers=Ad, timeout=90)
    after = pr(A)
    ok("a wording-only edit leaves the route alone (same steps, same people, no second 're-built' line)", r.status_code == 200 and all(before.get(k) == after.get(k) for k in ("stages", "status", "category_owner_ids", "line_manager_ids", "stage_entered_at"))
       and sum(1 for h in after.get("history") or [] if h.get("action") == "approval_steps_updated") == 1, r.status_code)


LM_OK = {"stage": "pending_line_manager", "action": "approved", "by": MGR, "at": iso(-50), "note": ""}
HEAD_OK = {"stage": "pending_category_head", "action": "approved", "by": DIR, "at": iso(-40), "note": ""}
BILL = {"supplier_name": "QA644 Legacy Partners", "bill_no": "INV-QA644-9", "bill_date": "2026-12-27", "amount_incl_vat": 3200.0, "vat_amount": 160.0, "description": ""}
MONEY = ("pending_budget", "pending_operations", "pending_finance", "pending_md")


async def rules_part():
    """The rule itself, as a plain function on requests that are not in the database (settings / categories / people are only read)."""
    import routes.procurement as P
    st = await P.get_settings()
    # 1 · a store issue already waiting for the HO store → bill
    was = pr_seed("x1", "PR-QA644-X1", status="pending_issue", approvals=[LM_OK, HEAD_OK])
    upd, rows, tell = await P._reroute({**was, "request_type": "bill", "est_total": 3200.0, "bill": BILL}, was, ADM, st)
    ok("rule: a store issue already waiting for the HO store is turned into a bill → it leaves the HO store for the first money step; the two approvals given stand; those people are told",
       "pending_issue" not in upd["stages"] and upd.get("status") == upd["stages"][2] and upd["status"] in MONEY and upd["issuer_ids"] == [] and tell and len(rows) == 1 and upd.get("stage_entered_at"), (upd.get("stages"), upd.get("status"), tell))
    # 2 · a bill at the money steps → store issue
    was = pr_seed("x2", "PR-QA644-X2", request_type="bill", bill=BILL, est_total=3200.0, stages=ISSUE_CHAIN[:2] + ["pending_operations", "pending_finance"], status="pending_operations", approvals=[LM_OK, HEAD_OK], issuer_ids=[])
    upd, rows, tell = await P._reroute({**was, "request_type": "issue", "bill": None}, was, ADM, st)
    ok("rule: a bill waiting at Operations is turned into a store issue → it goes to the HO store, no money steps", upd["stages"] == ISSUE_CHAIN and upd.get("status") == "pending_issue" and "9012" in upd["issuer_ids"] and tell, (upd.get("stages"), upd.get("status")))
    # 3 · the category now has its own Category Head
    was = pr_seed("x3", "PR-QA644-X3")
    upd, rows, tell = await P._reroute({**was, "category_id": CAT_IT, "category_name": "QA644 IT (test)"}, was, ADM, st)
    ok("rule: moved to a category with its own Category Head → that head AND the department head give the step ('Category & Dept Heads'); it stays at that step and the new person is told",
       upd["category_owner_ids"] == ["9011", "9012"] and upd["category_head_label"] == "Category & Dept Heads" and "status" not in upd and tell and "QA-MANAGER" in rows[0]["note"], (upd.get("category_owner_ids"), upd.get("category_head_label"), tell, rows))
    # 4 · the department is taken off
    upd, rows, tell = await P._reroute({**was, "for_department": ""}, was, ADM, st)
    ok("rule: the department is taken off (the category has no head) → no Dept Head step any more; it moves on to the next step", "pending_category_head" not in upd["stages"] and upd.get("status") == "pending_issue"
       and upd["dept_head_id"] is None and upd["category_owner_ids"] == [] and "pending_category_head" not in upd["skipped_stages"], (upd.get("stages"), upd.get("status")))
    # 5 · only the amount: above the Managing Director limit
    st_md = {**st, "md_ids": ["9001"], "md_threshold": 3000, "senior_approval_paused": False}
    was = pr_seed("x5", "PR-QA644-X5", request_type="bill", bill={**BILL, "amount_incl_vat": 2000.0, "vat_amount": 95.24}, est_total=2000.0, issuer_ids=[],
                  stages=(await P._reroute(pr_seed("x5", "PR-QA644-X5", request_type="bill", bill=BILL, est_total=2000.0), pr_seed("x5", "PR-QA644-X5"), ADM, st_md))[0]["stages"])
    upd, rows, tell = await P._reroute({**was, "est_total": 3200.0, "bill": BILL}, was, ADM, st_md)
    ok("rule: the amount goes above the Managing Director limit → the MD step is added at the end; nobody is told again (same step, same people)",
       "pending_md" not in was["stages"] and upd["stages"] == was["stages"] + ["pending_md"] and "status" not in upd and not tell and len(rows) == 1 and "Managing Director" in rows[0]["note"], (was["stages"], upd.get("stages"), tell, rows))
    same = pr_seed("x6", "PR-QA644-X6", for_department=None, est_total=2260)
    ok("rule: what counts as a change of route — type, category, department, store, amount; nothing else",
       not P._route_changed(same, {"request_type": "issue", "category_id": CAT, "for_department": "", "est_total": 2260.0, "justification": "new words", "priority": "low", "category_owner_ids": []})
       and all(P._route_changed(same, {k: v}) for k, v in (("request_type", "bill"), ("category_id", CAT_IT), ("for_department", DEPT), ("branch", "HAMDAN"), ("est_total", 2260.01))))


async def repair_part(Ad):
    """What the edit left behind BEFORE this fix (request C = the owner's PR-2026-0196) is put right once, when the server starts."""
    import routes.procurement as P
    told, real = [], P.alerts.notify_stage

    async def fake(p, stage, actor, settings, reason="submitted"):
        told.append((p.get("number"), stage))
        return []
    db.proc_requisitions.replace_one({"pr_id": C}, broken_c(), upsert=True)   # put there now: a server start in between would already have put it right
    before_d = pr(D)
    P.alerts.notify_stage = fake
    try:
        fixed = await P.repair_routes()
        await asyncio.sleep(1)
        again = await P.repair_routes()
    finally:
        P.alerts.notify_stage = real
    c = pr(C)
    ok("repair: the bill left on the store-issue chain with nobody on its step is found — and only that one", fixed == ["PR-QA644-C"], fixed)
    ok("…it gets the department head back, a bill's chain, and stays at the Dept Head step; the history says why", c.get("category_owner_ids") == ["9012"] and "pending_issue" not in c.get("stages", []) and c.get("status") == "pending_category_head"
       and any(h.get("action") == "approval_steps_updated" and h["note"].startswith("This request was changed while it waited — approval steps now: Line Manager → Qa644 Dept Head → ") for h in c.get("history") or []),
       (c.get("category_owner_ids"), c.get("stages"), c.get("status"), (c.get("history") or [])[-1]))
    ok("…the approver is told once; a second start finds nothing; a healthy waiting request is not touched", told == [("PR-QA644-C", "pending_category_head")] and again == [] and pr(D) == before_d, (told, again))
    d = J(requests.get(f"{PROC}/requisitions/{C}", headers=Ad, timeout=60))
    ok("…the admin now reads 'waiting on QA-DIRECTOR (TEST)' instead of 'the named approver'", [w.get("name") for w in d.get("waiting_on") or []] == ["QA-DIRECTOR (TEST)"], d.get("waiting_on"))


def approve_part(Di):
    """The department head approves the bill: it goes on along the bill's chain — never to the HO store."""
    r = requests.post(f"{PROC}/requisitions/{A}/approve", json={"note": "QA644 ok"}, headers=Di, timeout=90)
    p = pr(A)
    ok("the department head approves: the bill moves to the money steps (not to the HO store, not 'issued')", r.status_code == 200 and p.get("status") in MONEY and p["status"] == p["stages"][2]
       and [a["stage"] for a in p.get("approvals") or []][-1] == "pending_category_head", (r.status_code, J(r).get("detail"), p.get("status")))


async def main():
    seed()
    try:
        Ad, Di = login("9001"), login("9012")
        edit_part(Ad, Di)
        approve_part(Di)
        await rules_part()
        await repair_part(Ad)
    finally:
        finish()
    left = {"requests": db.proc_requisitions.count_documents({"pr_id": {"$in": PRS}, "status": {"$ne": "cancelled"}}), "invoices": db.proc_invoices.count_documents({"pr_id": {"$in": PRS}, "status": {"$ne": "cancelled"}}),
            "categories": db.proc_categories.count_documents({"category_id": {"$in": [CAT, CAT_IT]}, "is_active": True}), "dept_head": db.masters.count_documents({"master_type": "department", "value": DEPT, "metadata.hod_id": {"$ne": None}})}
    ok("left behind: every QA request cancelled, the QA categories and the QA department switched off", not any(left.values()), left)
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
