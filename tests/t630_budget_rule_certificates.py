"""pt.630 — (1) Budget Controller rule: asked only for a request ABOVE the limit (AED 50,000) that also takes the month over its
budget; given by any one of — the head of the budget that pays, the requester's department head, the Finance head. (2) The approvers
of a request and the Procurement team (never the requester) pay it from another category's budget; the Budget Controller step follows.
(3) Certificates: signed with the signature each signer keeps on the profile (nothing to upload) · told by WhatsApp when the
attendance is saved · 'Certificate of Conducting' for the trainer · HR / the planner / admins open anybody's from the report.
NOTHING IS DELETED and no real request, training or person is written to: the rules run in-process on made-up requests (settings
passed in, never saved) and texts on in-memory collections with every send faked; over HTTP only QA accounts (9001 / 9011 / 9012 /
9013) and the QA fixtures PR-QA630-A / -B / -C and a QA training (cancelled / closed at the end).
Run:  nohup python3 /app/tests/t630_budget_rule_certificates.py > /tmp/t630.log 2>&1 &   (~5 min; alone)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import t628_training_perms_handler as t8  # noqa: E402
import t629_training_wa_certificate as t9  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/630_", u.ok
API, get, post, login, MemCol, MemDb, png, pdf_of = t8.API, t8.get, t8.post, t5.login, t5.MemCol, t5.MemDb, t9.png, t9.pdf_of
START = datetime.now(timezone.utc).replace(tzinfo=None)
NOW = datetime.now(timezone.utc)
TODAY = (NOW + timedelta(hours=4)).date()
QA = ["9001", "9011", "9012", "9013"]
A, B, C = "qa630-pr-a", "qa630-pr-b", "qa630-pr-c"
ST, MG, DR = ({"employee_id": e, "name": n} for e, n in (("9013", "QA-STAFF (TEST)"), ("9011", "QA-MANAGER (TEST)"), ("9012", "QA-DIRECTOR (TEST)")))
SIGNERS = API + "/tickets/training/certificate/signers"
IT, MK = "IT & Electronics", "Marketing & Advertising"
SKIP50 = "Budget Controller step skipped — requests up to AED 50,000 do not need it"


def pr_doc(pr_id, number, by, total, status, stages, **kw):
    ts = NOW.isoformat()
    return {"pr_id": pr_id, "number": number, "branch": "HO", "category_id": "it", "category_name": IT, "request_type": "purchase", "requested_by": by, "created_by": by, "department": "QA",
            "for_department": "", "lines": [{"line_id": "qa630l1", "item_id": None, "description": "QA630 phone for a promotion", "brand": "", "model": "", "qty": 1.0, "unit": "pcs",
                                              "est_unit_price": total, "est_total": total}],
            "est_total": total, "currency": "AED", "priority": "normal", "justification": "QA630 budget rule test", "attachments": [], "stages": stages, "skipped_stages": ["pending_store_head"],
            "approvals": [], "status": status, "stage_entered_at": ts, "history": [{"at": ts, "by": by, "action": "created", "note": ""}], "created_at": ts, "updated_at": ts, "submitted_at": ts,
            "qa": "t630", **kw}


def seed():
    money = ["pending_category_head", "pending_budget", "pending_operations"]
    for d in (pr_doc(A, "PR-QA630-A", ST, 4950.22, "pending_budget", money, category_owner_ids=["9012"], budget_approver_ids=["9012"]),
              pr_doc(B, "PR-QA630-B", ST, 111.11, "approved", ["pending_category_head", "pending_operations"], category_owner_ids=["9012"], approved_at=NOW.isoformat(), approved_est_total=111.11),
              pr_doc(C, "PR-QA630-C", DR, 60000.0, "pending_category_head", money, category_owner_ids=["9011"], budget_approver_ids=["9011"])):
        db.proc_requisitions.replace_one({"pr_id": d["pr_id"]}, d, upsert=True)


# ───────────────────────── 1 · the rule — in-process, made-up requests, nothing saved ─────────────────────────
async def rule_part():
    from routes import procurement as P, procurement_alerts as PA, procurement_budget as BG, procurement_catalog as catalog
    s = {**await P.get_settings(), "budget_free_upto": 50000.0, "finance_ids": ["107"], "category_budgets": {"it": {"amount": 10.0, "branches": {}}, "marketing": {"amount": 10.0 ** 9, "branches": {}}}}
    over, within = {"over": True, "headline": "Over budget — IT & Electronics · company: AED 60,000.00 of AED 10.00 this month"}, {"over": False, "headline": "Within budget — Marketing & Advertising · company: AED 60,000.00"}
    free = lambda total, snap, limit=50000.0: P._budget_free({"est_total": total, "budget": snap}, {**s, "budget_free_upto": limit})   # noqa: E731
    ok("rule · up to AED 50,000 the Budget Controller is not asked — even when the request takes the month over budget (exactly 50,000 still counts)",
       free(4950.22, over) == SKIP50 and free(50000.0, over) == SKIP50 and free(4950.22, None) == SKIP50, (free(4950.22, over), free(50000.0, over)))
    ok("rule · above the limit he is not asked as long as the month stays within the budget; he IS asked when it goes over, or when the budget that pays has no monthly amount",
       free(50000.01, within) == "Budget Controller step skipped — within budget — Marketing & Advertising · company: AED 60,000.00" and free(50000.01, over) == "" and free(60000.0, None) == "",
       (free(50000.01, within), free(50000.01, over)))
    ok("rule · limit 0 in Settings = no amount limit: only 'within budget' skips the step", free(100.0, over, 0) == "" and free(100.0, within, 0).startswith("Budget Controller step skipped — within budget"))

    base = {"pr_id": "sim630", "number": "SIM-630", "request_type": "purchase", "branch": "HO", "department": "QA", "category_id": "it", "category_name": IT, "requested_by": ST,
            "lines": [{"description": "phone", "qty": 1}]}
    mk = {"budget_category_id": "marketing", "budget_category_name": MK}
    run = lambda **kw: P._submit_fields({**base, **kw}, ST, s)   # noqa: E731
    (small, h1), (big, _h2), (moved, h3), (unset, _h) = await run(est_total=4950.22), await run(est_total=60000.0), await run(est_total=60000.0, **mk), await run(est_total=60000.0, category_id="furniture", category_name="Furniture")
    notes = lambda h: [x["note"] for x in h if x["action"] == "stage_skipped"]   # noqa: E731
    ok("a request is sent · AED 4,950.22 (the iPhone): no Budget Controller step although IT is over its budget — the request says why; the over-budget flag stays for the Operations Head",
       "pending_budget" not in small["stages"] and "pending_budget" in small["skipped_stages"] and small["stages"][-1] == "pending_operations" and SKIP50 in notes(h1) and small["budget"]["over"] is True,
       (small["stages"], notes(h1)))
    ok("a request is sent · AED 60,000 over the IT budget: the Budget Controller step is there, before the Operations Head",
       big["stages"][-2:] == ["pending_budget", "pending_operations"] and "pending_budget" not in big["skipped_stages"], big["stages"])
    ok("a request is sent · AED 60,000 paid from a budget with room (Marketing): no Budget Controller step — 'within budget — Marketing & Advertising …'",
       "pending_budget" not in moved["stages"] and any(n.startswith("Budget Controller step skipped — within budget — Marketing & Advertising · company") for n in notes(h3))
       and moved["budget"]["category_id"] == "marketing", (moved["stages"], notes(h3)))
    ok("a request is sent · AED 60,000 in a category with no monthly budget: the Budget Controller step stays (nothing to measure against)", "pending_budget" in unset["stages"] and unset["budget"] is None, unset["stages"])

    it_heads = [str(x) for x in (await catalog.get_category("it") or {}).get("owner_ids") or []]
    mk_heads = [str(x) for x in (await catalog.get_category("marketing") or {}).get("owner_ids") or []]
    head = await PA.requester_dept_head({**base}, s)
    want = lambda heads: [x for x in dict.fromkeys([*heads, str(head or ""), "107"]) if x and x != "9013"]   # noqa: E731
    ok("who gives it · any one of: the head of the budget that pays (IT → the IT head), the requester's department head, the Finance head — each once",
       big["budget_approver_ids"] == want(it_heads) and len(it_heads) >= 1 and "107" in big["budget_approver_ids"], (big["budget_approver_ids"], want(it_heads)))
    ok("who gives it · paid from the Marketing budget → the Marketing head instead of the IT head", moved["budget_approver_ids"] == want(mk_heads) and it_heads[0] not in set(moved["budget_approver_ids"]) - set(mk_heads) - {str(head)},
       (moved["budget_approver_ids"], want(mk_heads)))
    mine = await P._budget_people({**base, "requested_by": {"employee_id": it_heads[0], "name": "IT HEAD"}}, s)
    ok("who gives it · never the person who raised the request (the IT head's own request does not come back to him)", it_heads[0] not in mine and "107" in mine, mine)

    # the budget of a waiting request is changed
    row = lambda status, stages, snap, by=("9012",), skipped=("pending_store_head",): {**base, "est_total": 60000.0, "status": status, "stages": list(stages), "budget": snap,   # noqa: E731
                                                                                      "budget_approver_ids": list(by), "skipped_stages": list(skipped)}
    cat, bud, ops, lm = "pending_category_head", "pending_budget", "pending_operations", "pending_line_manager"
    u1, x1, t1 = await P.rebudget(row(bud, [cat, bud, ops], within), s)
    ok("budget changed · the request waits at the Budget Controller and the new budget has room: the step falls away, the request moves on to the Operations Head, who is told",
       u1.get("status") == ops and u1["stages"] == [cat, ops] and u1["skipped_stages"] == ["pending_store_head", bud] and t1 is True and x1[0]["action"] == "stage_skipped"
       and x1[0]["note"].startswith("Budget Controller step skipped — within budget"), (u1, x1))
    u2, x2, t2 = await P.rebudget(row(cat, [cat, bud, ops], within), s)
    ok("budget changed · the Budget Controller step is still ahead and no longer needed: it is taken out, the request stays where it is, nobody is written to",
       "status" not in u2 and u2["stages"] == [cat, ops] and t2 is False and len(x2) == 1, u2)
    u3, x3, t3 = await P.rebudget(row(lm, [lm, cat, ops], over, skipped=("pending_store_head", bud)), s)
    ok("budget changed · the new budget is exceeded by a request above the limit: the Budget Controller step is put in before the Operations Head",
       u3["stages"] == [lm, cat, bud, ops] and bud not in u3["skipped_stages"] and "status" not in u3 and x3[0]["action"] == "stage_added"
       and x3[0]["note"].startswith("Budget Controller step added — above AED 50,000 and over budget"), (u3, x3))
    u4, x4, t4 = await P.rebudget(row(ops, [cat, ops], over, skipped=("pending_store_head", bud)), s)
    u5 = await P.rebudget(row(ops, [cat, bud, ops], over), s)
    ok("budget changed · the request is already with the Operations Head: no step is added behind his back; a Budget Controller approval already given stays",
       "stages" not in u4 and x4 == [] and t4 is False and u5 == ({}, [], False), (u4, u5))
    people = await P._budget_people(row(bud, [cat, bud, ops], over), s)
    u6, _x, t6 = await P.rebudget(row(bud, [cat, bud, ops], over), s)
    _u, _x, t7 = await P.rebudget(row(bud, [cat, bud, ops], over, by=people), s)
    ok("budget changed · the request waits at the Budget Controller and still needs him: the people of the new budget give the approval and are told; nothing is sent when they are the same people",
       u6["budget_approver_ids"] == people and "status" not in u6 and t6 is True and t7 is False, (u6, t6, t7))

    caps = lambda eid, role="manager", dept="QA": P._caps({"employee_id": eid, "role": role, "department": dept}, {**s, "procurement_ids": ["9990"], "operations_ids": ["007"]})   # noqa: E731
    can = lambda pr, eid, **kw: BG.can_move(pr, {"employee_id": eid}, caps(eid, **kw), {})   # noqa: E731
    wait = {**base, "est_total": 100.0, "status": cat, "stages": [cat, bud, ops], "category_owner_ids": ["9012"], "budget_approver_ids": ["9011"]}
    ok("who may change the budget · the approvers of the request (also of a later or an earlier step), the Operations Head, the Procurement team — not the requester, not anybody else",
       [can(wait, e) for e in ("9012", "9011", "007", "9990", "9013", "8888")] == [True, True, True, True, False, False]
       and can({**wait, "requested_by": {"employee_id": "9990"}}, "9990") is False, [can(wait, e) for e in ("9012", "9011", "007", "9990", "9013", "8888")])
    ok("who may change the budget · from the moment it is sent for approval (also after the final approval) — not on a draft, a rejected or cancelled request, nor on an issue from the HO store",
       [can({**wait, "status": x}, "9012") for x in ("draft", "rejected", "cancelled", "approved", "po_created", "closed")] == [False, False, False, True, True, True]
       and can({**wait, "request_type": "issue"}, "9012") is False)
    rows = dict(PA._pr_rows({**base, "est_total": 100.0, **mk}))
    ok("the approval e-mail of a moved request says 'Paid from: Marketing & Advertising budget' under the category; an unmoved one has no such line",
       rows.get("Paid from") == "Marketing & Advertising budget" and rows.get("Category") == IT and "Paid from" not in dict(PA._pr_rows({**base, "est_total": 100.0})), rows)


# ───────────────────────── 2 · moving the budget — over the API, QA requests ─────────────────────────
def spent(Ad):
    r = get("/procurement/budgets", Ad).json()["rows"]
    return {x["category_id"]: x["spent"] for x in r}


def move_part(Ad, Mg, Dr):
    url = lambda p: f"/procurement/requisitions/{p}"   # noqa: E731
    a0 = get(url(A), Dr).json()
    ok("request PR-QA630-A (AED 4,950.22, IT) waits at the Budget Controller: an approver sees 'paid from the IT & Electronics budget' and may change it — every other category is offered",
       a0.get("status") == "pending_budget" and a0.get("budget_name") == IT and a0.get("can_move_budget") is True and "marketing" in [c["category_id"] for c in a0["budget_choices"]]
       and "it" not in [c["category_id"] for c in a0["budget_choices"]], {k: a0.get(k) for k in ("status", "budget_name", "can_move_budget")})
    c0 = get(url(C), Dr).json()
    no = {"requester": post(url(C) + "/budget", Dr, {"category_id": "marketing"}), "nobody": requests.post(API + url(A) + "/budget", json={"category_id": "marketing"}, timeout=60),
          "unknown": post(url(A) + "/budget", Dr, {"category_id": "qa630-none"}), "same": post(url(A) + "/budget", Dr, {"category_id": "it"})}
    ok("refused: the person who raised the request (403, and no button for them) · not signed in (401) · a budget that does not exist · the budget it is already paid from",
       [x.status_code for x in no.values()] == [403, 401, 400, 400] and c0.get("can_move_budget") is False and c0.get("budget_choices") == []
       and no["requester"].json()["detail"] == "Only the approvers of this request and the Procurement team can change the budget it is paid from"
       and no["same"].json()["detail"] == "PR-QA630-A is already paid from the IT & Electronics budget", {k: (v.status_code, v.text[:120]) for k, v in no.items()})
    r = post(url(A) + "/budget", Dr, {"category_id": "marketing", "note": "QA630 bought for a promotion"})
    a1 = r.json() if r.status_code == 200 else {}
    hist = [(h["action"], h["note"]) for h in a1.get("history") or []][-2:]
    ok("an approver moves it to Marketing: paid from the Marketing & Advertising budget (the item stays IT & Electronics), who moved it and why is kept on the request",
       r.status_code == 200 and a1.get("budget_name") == MK and a1.get("budget_category_id") == "marketing" and a1.get("category_name") == IT and a1["budget"]["category_id"] == "marketing"
       and "Marketing & Advertising · company" in a1["budget"]["headline"] and a1["budget_moved"]["by"]["employee_id"] == "9012" and a1["budget_moved"]["note"] == "QA630 bought for a promotion"
       and hist[0] == ("budget_moved", "Paid from the Marketing & Advertising budget instead of IT & Electronics — QA630 bought for a promotion"), (r.status_code, r.text[:300]))
    ok("…and because it is under AED 50,000 the Budget Controller step falls away at once: the request now waits for the Operations Head",
       a1.get("status") == "pending_operations" and a1.get("stages") == ["pending_category_head", "pending_operations"] and "pending_budget" in a1.get("skipped_stages", [])
       and hist[1] == ("stage_skipped", SKIP50) and [w["employee_id"] for w in a1.get("waiting_on") or []] == ["007"], (a1.get("status"), a1.get("stages"), hist))
    ok("a QA request never reaches a real person: nothing was sent to the Operations Head about PR-QA630-A",
       db.notifications.count_documents({"reference_id": A, "created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}}) == 0)

    r = post(url(C) + "/budget", Mg, {"category_id": "marketing"})
    c1 = r.json() if r.status_code == 200 else {}
    ok("PR-QA630-C (AED 60,000, at the Category Head) moved to Marketing by its approver: above the limit and over that budget → the Budget Controller step stays, the request stays where it is, "
       "and the people of the Marketing budget give that approval (no longer QA-MANAGER alone)",
       r.status_code == 200 and c1.get("status") == "pending_category_head" and c1.get("stages") == ["pending_category_head", "pending_budget", "pending_operations"] and c1.get("budget_name") == MK
       and c1["budget"]["over"] is True and "9011" not in c1["budget_approver_ids"] and "107" in c1["budget_approver_ids"] and [h["action"] for h in c1["history"]][-1] == "budget_moved",
       (r.status_code, r.text[:300]))

    s0 = spent(Ad)
    r = post(url(B) + "/budget", Ad, {"category_id": "marketing"})
    s1 = spent(Ad)
    b1 = r.json() if r.status_code == 200 else {}
    ok("an approved request (PR-QA630-B, AED 111.11) is moved by an admin: its status and chain stay, and this month's spend moves with it — IT 111.11 less, Marketing 111.11 more (Budgets page)",
       r.status_code == 200 and b1.get("status") == "approved" and b1.get("budget_name") == MK and round(s0["it"] - s1["it"], 2) == 111.11 and round(s1["marketing"] - s0["marketing"], 2) == 111.11,
       (r.status_code, s0.get("it"), s1.get("it"), s0.get("marketing"), s1.get("marketing")))
    r = post(url(B) + "/budget", Ad, {"category_id": "it"})
    s2 = spent(Ad)
    doc = db.proc_requisitions.find_one({"pr_id": B})
    ok("…and back to the budget of its own category: the spend is where it was", r.status_code == 200 and r.json().get("budget_name") == IT and doc.get("budget_category_id") is None
       and round(s2["it"], 2) == round(s0["it"], 2) and round(s2["marketing"], 2) == round(s0["marketing"], 2), (r.status_code, s2.get("it"), s0.get("it")))
    me = get("/procurement/me", Ad).json()
    real = db.proc_settings.find_one({"key": "main"}) or {}
    bad = requests.put(API + "/procurement/settings", headers=Ad, json={"budget_free_upto": -1}, timeout=60)
    ok("Settings · the limit is AED 50,000 unless changed there; a negative limit is refused (nothing saved)",
       me["settings"]["budget_free_upto"] == float(real.get("budget_free_upto", 50000.0)) and bad.status_code == 400 and (db.proc_settings.find_one({"key": "main"}) or {}).get("budget_free_upto") == real.get("budget_free_upto"),
       (me["settings"].get("budget_free_upto"), bad.status_code))


# ───────────────────────── 3 · the certificate text — in memory, every send faked ─────────────────────────
async def text_part():
    from database import db as adb
    from routes import procurement_alerts as PA, ticket_escalation as te, ticket_training_cert as CERT, whatsapp_service
    tk, notes, sent = MemCol(), MemCol(), []
    real = (te.db, CERT.db, te.create_notification, PA._contacts, whatsapp_service.send_whatsapp_text)
    te.db = CERT.db = MemDb(adb, {"tickets": tk, "notifications": notes})

    async def bell(**kw):
        notes.rows.append(kw)

    async def contacts(q, active_only=True):
        eid = str(q.get("employee_id"))
        return [{"employee_id": eid, "name": f"NAME {eid}", "role": "employee", "mobile": None if eid == "064" else f"+97150000{eid}", "email": None}]

    async def send(mobile, text, **kw):
        sent.append((mobile, text, (kw.get("context") or {}).get("kind")))
        return {"success": True}

    who = lambda *ids: [{"employee_id": i, "name": f"NAME {i}"} for i in ids]   # noqa: E731
    t = {"ticket_id": "TKT-T2", "title": "Diamond grading basics", "created_by": "034", "status": "assigned"}
    tr = {"planner_id": "020", "planner_name": "SUBEESH RADHAKRISHNAN", "plan": {"date": "2031-05-20", "start": "10:00", "end": "12:00", "place": "KARAMA", "note": "The 4 Cs"},
          "attendance": {"attended": who("110", "064", "020"), "absent": who("017"), "at": "2031-05-20T09:00:00+00:00", "by_name": "SUBEESH RADHAKRISHNAN"}}
    tk.rows.append({**t, "training": tr})
    try:
        te.create_notification, PA._contacts, whatsapp_service.send_whatsapp_text = bell, contacts, send
        rows = await CERT.tell_certificates(t, tr)
        ok("attendance saved · everyone who attended gets a WhatsApp and the app bell — '🎓 Your certificate · TKT-T2 | You attended Diamond grading basics on Tue 20/05/2031. Your Certificate "
           "of Attendance is ready — … | Open: …/training?certificate=TKT-T2'; not the trainer, not who missed it; without a mobile number the bell only",
           t9.wa(rows) == {"110": "sent", "064": "no mobile"} and len(notes.rows) == 2 and len(sent) == 1 and sent[0][2] == "ticket_training_certificate"
           and sent[0][1].startswith("🎓 Your certificate · TKT-T2 | You attended Diamond grading basics on Tue 20/05/2031. Your Certificate of Attendance is ready — it stays under Training → My trainings. | Open: ")
           and sent[0][1].endswith("/training?certificate=TKT-T2"), (rows, sent))
        sent.clear()
        again = await CERT.tell_certificates(t, {**tr, "cert_told": ["110", "064"]})
        ok("…once per person and training: saved again, nobody is written to a second time", again == [] and sent == [])
    finally:
        te.db, CERT.db, te.create_notification, PA._contacts, whatsapp_service.send_whatsapp_text = real


# ───────────────────────── 4 · certificates — over the API, QA accounts ─────────────────────────
def certificate_part(Ad, Mg, Dr, St):
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$set": {"qa_planner_id": "9012"}}, upsert=True)
    r = post("/tickets/training/own/start", Dr, {"title": "QA630 Stone setting basics", "date": TODAY.isoformat(), "start": "10:00", "end": "12:00", "place": "QA630 ROOM",
                                                  "plan": "Prong and bezel settings on sample pieces", "staff": ["9013", "9011"]})
    tid = (r.json() or {}).get("ticket_id") or ""
    a = post(f"/tickets/{tid}/training/attendance", Dr, {"attended": ["9013"]})
    bells = lambda eid: db.notifications.count_documents({"reference_id": tid, "notification_type": "ticket_training_certificate", "recipient_employee_id": eid, "created_at": {"$gte": START}})   # noqa: E731
    told = [x for x in (a.json().get("notified") or []) if x["employee_id"] == "9013"] if a.status_code == 200 else []
    ok("the attendance is saved: who attended is told about the certificate at once (bell; WhatsApp tried — QA accounts have no mobile); not who missed it, not the trainer; kept on the training",
       r.status_code == 200 and a.status_code == 200 and [bells(e) for e in ("9013", "9011", "9012")] == [1, 0, 0] and "no mobile" in [x.get("whatsapp") for x in told]
       and db.tickets.find_one({"ticket_id": tid})["training"].get("cert_told") == ["9013"], (r.status_code, a.status_code, a.text[:200]))
    url = f"/tickets/{tid}/training/certificate.pdf"
    rows = {k: next((x for x in get("/tickets/training/home", h).json()["earlier"] if x["ticket_id"] == tid), {}) for k, h in (("came", St), ("missed", Mg), ("trainer", Dr))}
    ok("My trainings: the certificate is offered to who attended AND to the trainer ('You held it'), not to who missed it",
       [(rows[k].get("state"), rows[k].get("certificate")) for k in ("came", "missed", "trainer")] == [("attended", True), ("missed", False), ("held", True)], rows)
    sg = get("/tickets/training/certificate/signers", Ad).json()
    sign = {x["employee_id"]: x for x in sg["signers"]}
    shown = lambda *ids: sum(1 for i in ids if sign[i]["shows"])   # noqa: E731
    ok("signatures · nothing was uploaded for certificates, yet the Operations Head's box 'uses the profile signature' (the purchase-order one); someone with no profile signature shows the name only",
       sg["qa"] is True and sign["007"]["has"] is False and sign["007"]["profile"] is True and sign["007"]["shows"] == "profile" and sign["9012"]["shows"] is None and sign["9012"]["profile"] is False,
       {k: (v["has"], v["profile"], v["shows"]) for k, v in sign.items()})
    c = get(url, St)
    text, images, _ = pdf_of(c) if c.status_code == 200 else ("", 0, 0)
    ok("the certificate of who attended carries that profile signature without anybody uploading anything (emblem + one picture per signer who has a signature)",
       c.status_code == 200 and "CERTIFICATEOFATTENDANCE" in text.replace(" ", "") and "QA-STAFF (TEST) Employee ID 9013 attended the training QA630 Stone setting basics" in text
       and images == 1 + shown("9012", "007", "001") and shown("007") == 1, (c.status_code, images, text[:200]))
    h = get(url, Dr)
    text, himg, size = pdf_of(h) if h.status_code == 200 else ("", 0, (0, 0))
    ok("the trainer opens a 'Certificate of Conducting': his name, 'conducted the training', the topic, the day / time / place and how many attended; signed by the Operations Head and the Chairman "
       "(he does not sign his own); its own number",
       h.status_code == 200 and "CERTIFICATEOFCONDUCTING" in text.replace(" ", "") and "This is to certify that QA-DIRECTOR (TEST) Employee ID 9012 conducted the training QA630 Stone setting basics" in text
       and f"held on {TODAY.strftime('%A, %d %B %Y')} · 10:00 am – 12:00 pm · QA630 ROOM · 1 staff attended" in text and "Prong and bezel settings on sample pieces" in text
       and "Operations Head" in text and "Chairman" in text and "QA-DIRECTOR (TEST) Trainer" not in text and f"Certificate no. {tid}-9012-T" in text and size[0] > size[1]
       and himg == 1 + shown("007", "001"), (h.status_code, text[:500]))
    no = {"missed": get(url, Mg).status_code, "admin who was not there": get(url, Ad).status_code}
    ok("still nobody else's from My trainings: who missed it and an admin who was not there → 403", no == {"missed": 403, "admin who was not there": 403}, no)

    of = lambda eid, hd: get(f"/tickets/{tid}/training/certificates/{eid}.pdf", hd)   # noqa: E731
    hr, pl, tr = of("9013", Ad), of("9013", Dr), of("9012", Ad)
    ok("from the report · an admin / HR and the planner open any attendee's certificate (the same paper, that person's name and number) and the trainer's Certificate of Conducting",
       [x.status_code for x in (hr, pl, tr)] == [200, 200, 200] and "QA-STAFF (TEST) Employee ID 9013 attended" in pdf_of(hr)[0] and f"Certificate no. {tid}-9013" in pdf_of(pl)[0]
       and "CERTIFICATEOFCONDUCTING" in pdf_of(tr)[0].replace(" ", "") and hr.headers["content-disposition"] == f'inline; filename="Training_Certificate_{tid}_9013.pdf"',
       [x.status_code for x in (hr, pl, tr)])
    no = {"missed → none": of("9011", Ad).status_code, "employee": of("9013", St).status_code, "manager": of("9013", Mg).status_code,
          "not signed in": requests.get(f"{API}/tickets/{tid}/training/certificates/9013.pdf", timeout=60).status_code, "no such training": get("/tickets/TKT-NONE-630/training/certificates/9013.pdf", Ad).status_code}
    ok("from the report · refused: a person who did not attend has none (404) · an employee or manager who does not open the report (403) · not signed in (401) · no such training (404)",
       no == {"missed → none": 404, "employee": 403, "manager": 403, "not signed in": 401, "no such training": 404}, no)
    rep = get(f"/tickets/training/report?month={TODAY.strftime('%Y-%m')}", Ad).json()
    mine = next((x for x in rep.get("trainings") or [] if x["ticket_id"] == tid), {})
    ok("the attendance report carries the trainer's ID next to the name (for the trainer's certificate button)", mine.get("trainer_id") == "9012" and [p["employee_id"] for p in mine.get("attended") or []] == ["9013"], mine)

    real0 = (db.helpdesk_engine_settings.find_one({"key": "training"}) or {}).get("cert_signatures")
    up = requests.post(f"{SIGNERS}/9012/signature", headers=Ad, files={"file": ("s.png", png(), "image/png")}, timeout=120)
    row = next((x for x in (up.json().get("signers") or []) if x["employee_id"] == "9012"), {}) if up.status_code == 200 else {}
    after = pdf_of(get(url, St))[1]
    ok("a different signature for certificates can still be uploaded (QA-DIRECTOR has none on the profile): 'uploaded', one picture more on the certificate; the real set is untouched",
       up.status_code == 200 and row.get("shows") == "uploaded" and row.get("has") is True and after == images + 1
       and (db.helpdesk_engine_settings.find_one({"key": "training"}) or {}).get("cert_signatures") == real0, (up.status_code, row, after, images))
    rm = requests.post(f"{SIGNERS}/9012/remove", headers=Ad, timeout=60)
    pic = get("/tickets/training/certificate/signers/007/signature", Ad)
    ok("removed again → the name only; the picture shown for the Operations Head is the profile one; the old 'use the profile signature' button is gone (it is automatic)",
       rm.status_code == 200 and next(x for x in rm.json()["signers"] if x["employee_id"] == "9012")["shows"] is None and pdf_of(get(url, St))[1] == images
       and pic.status_code == 200 and pic.headers["content-type"] == "image/png" and requests.post(f"{SIGNERS}/007/use-profile", headers=Ad, timeout=60).status_code in (404, 405)
       and get("/tickets/training/certificate/signers/9012/signature", Ad).status_code == 404, (rm.status_code, pic.status_code))
    return tid


# ───────────────────────── 5 · the screens ─────────────────────────
async def screens(b, errs, tid):
    el = lambda pg, i: pg.locator(T(i))   # noqa: E731

    async def fetched(ctx, part):
        hits = []
        ctx.on("response", lambda r: hits.append((r.url, r.status)) if part in r.url else None)
        return hits

    async def waited(pg, hits):
        for _ in range(40):
            if hits:
                break
            await pg.wait_for_timeout(500)
        return bool(hits) and hits[0][1] == 200

    ctx, pg = await t8.app_open(b, "9013", errs)
    hits = await fetched(ctx, "training/certificate.pdf")
    await pg.goto(f"{BASE}/training?certificate={tid}", wait_until="domcontentloaded")
    await el(pg, "training-certificate-ready").first.wait_for(timeout=120000)
    card = await el(pg, "training-certificate-ready").first.inner_text()
    await pg.screenshot(path=SS + "certificate_ready.jpg", quality=40, type="jpeg")
    await el(pg, "training-certificate-open").first.click()
    ok("phone app · the WhatsApp link (/training?certificate=…) opens the Training tile with 'Your certificate is ready' for that training; 'Open' fetches the PDF",
       "Your certificate is ready" in card and "QA630 Stone setting basics" in card and await waited(pg, hits), (card, hits[:1]))
    await ctx.close()

    ctx, pg = await t8.app_open(b, "9012", errs)
    hits = await fetched(ctx, "training/certificate.pdf")
    await el(pg, "module-training").first.click()
    await el(pg, f"training-mine-certificate-{tid}").first.wait_for(timeout=120000)
    state = (await el(pg, f"training-mine-state-{tid}").first.inner_text()).strip()
    title = (await el(pg, "training-mine-earlier-title").first.inner_text()).strip()
    await el(pg, f"training-mine-certificate-{tid}").first.click()
    ok("phone app · the trainer's own row ('You held it') has the Certificate button and it opens his certificate; the list says '…every training you attended or held'",
       state == "You held it" and title.endswith("every training you attended or held") and await waited(pg, hits), (state, title, hits[:1]))
    # the same person approves a purchase request: 'Change budget' on the request
    await pg.goto(f"{BASE}/procurement/{A}", wait_until="domcontentloaded")
    await el(pg, "pr-budget-move").first.wait_for(timeout=120000)
    before = (await el(pg, "pr-budget-paid-from").first.inner_text()).strip()
    by = (await el(pg, "pr-budget-moved-by").first.inner_text()).strip()
    await el(pg, "pr-budget-move-btn").first.click()
    await el(pg, "pr-budget-choice-it").first.click()
    await el(pg, "pr-budget-move-save").first.click()
    await pg.wait_for_function("document.querySelector('[data-testid=\"pr-budget-paid-from\"]').textContent.includes('IT & Electronics')", timeout=60000)
    await el(pg, "pr-budget-move").first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "app_budget.jpg", quality=40, type="jpeg")
    ok("phone app · request PR-QA630-A shows 'Paid from the Marketing & Advertising budget' with who moved it; 'Change budget' → IT & Electronics → 'Use this budget' puts it back, the note about the move is gone",
       before == "Paid from the Marketing & Advertising budget" and by.startswith("Item category IT & Electronics · moved by QA-DIRECTOR (TEST) — “QA630 bought for a promotion”")
       and await el(pg, "pr-budget-moved-by").count() == 0 and await el(pg, "pr-budget-move-btn").count() == 1, (before, by))
    await ctx.close()

    ctx, pg = await t8.app_open(b, "9001", errs)
    hits = await fetched(ctx, "training/certificates/9013.pdf")
    await pg.goto(f"{BASE}/tickets/training-report", wait_until="domcontentloaded")
    await el(pg, f"training-report-cert-{tid}-9013").first.wait_for(timeout=120000)
    line = (await el(pg, f"training-report-attended-{tid}").first.inner_text()).strip()
    trainer = (await el(pg, f"training-report-cert-{tid}-trainer").first.inner_text()).strip().split("\n")[-1]
    await el(pg, f"training-report-cert-{tid}-9013").first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "report.jpg", quality=40, type="jpeg")
    await el(pg, f"training-report-cert-{tid}-9013").first.click()
    ok("phone app · attendance report: every name under 'Attended … · tap a name for the certificate' is a button, plus 'Trainer · …'; a tap fetches that person's certificate and does not open the ticket",
       line == "Attended (1 of 2) · tap a name for the certificate" and trainer == "Trainer · QA-DIRECTOR (TEST)" and await waited(pg, hits) and "/tickets/training-report" in pg.url, (line, trainer, hits[:1], pg.url))
    await ctx.close()

    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_timeout(2500)
    await u.go(pg, "training-planner", T("tc-sign-row-007"))
    txt = await pg.inner_text(T("tc-card"))
    await pg.wait_for_function("(document.querySelector('[data-testid=\"tc-sign-img-007\"]') || {}).naturalWidth > 0", timeout=60000)
    await pg.locator(T("tc-card")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_signatures.jpg", quality=40, type="jpeg")
    ok("portal · Certificate signatures: 'Nothing has to be uploaded here'; the Operations Head 'Uses the profile signature' with the picture shown and 'Upload a different one'; "
       "the old 'Use the one from the profile' button is gone; someone without a profile signature: 'No signature yet' + 'Upload a signature'",
       "Nothing has to be uploaded here" in txt and "the signature each of them already keeps on the profile" in txt and await pg.inner_text(T("tc-sign-status-007")) == "Uses the profile signature"
       and (await pg.inner_text(T("tc-sign-upload-007"))).strip() == "Upload a different one" and await pg.locator("[data-testid^='tc-sign-profile-']").count() == 0
       and await pg.inner_text(T("tc-sign-status-9012")) == "No signature yet" and (await pg.inner_text(T("tc-sign-upload-9012"))).strip() == "Upload a signature"
       and await pg.locator(T("tc-sign-remove-007")).count() == 0, txt[:400])

    route, st = f"/requisitions/{C}", {}
    await pg.goto(f"{BASE}/api/portal?page=procurement&route={route}", wait_until="domcontentloaded")
    await pg.wait_for_selector(T("procurement-frame"), timeout=120000)
    for _ in range(240):
        st["fr"] = next((f for f in pg.frames if "/api/procurement-portal" in f.url and route in f.url), None)
        if st["fr"]:
            break
        await pg.wait_for_timeout(500)
    fr = st["fr"]
    await fr.locator(T("pr-budget-move")).first.wait_for(timeout=120000)
    before = (await fr.locator(T("pr-budget-paid-from")).first.inner_text()).strip()
    await fr.locator(T("pr-budget-move-btn")).first.click()
    await fr.locator(T("pr-budget-move-select")).first.select_option("it")
    await fr.locator(T("pr-budget-move-note")).first.fill("QA630 back to IT")
    await fr.locator(T("pr-budget-move-save")).first.click()
    await fr.wait_for_function("document.querySelector('[data-testid=\"pr-budget-paid-from\"]').textContent.includes('IT & Electronics budget')", timeout=60000)
    after = (await fr.locator(T("pr-budget-paid-from")).first.inner_text()).strip()
    await fr.locator(T("pr-budget-move")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_budget.jpg", quality=40, type="jpeg")
    ok("computer · request PR-QA630-C: 'Paid from the Marketing & Advertising budget · item category IT & Electronics · moved by QA-MANAGER (TEST)…' with 'Change budget'; "
       "picking IT & Electronics in the dialog puts it back",
       before.startswith("Paid from the Marketing & Advertising budget · item category IT & Electronics · moved by QA-MANAGER (TEST)") and after == "Paid from the IT & Electronics budget"
       and db.proc_requisitions.find_one({"pr_id": C}).get("budget_category_id") is None, (before, after))

    route = "/settings"
    await pg.goto(f"{BASE}/api/portal?page=procurement&route={route}", wait_until="domcontentloaded")
    for _ in range(240):
        st["fs"] = next((f for f in pg.frames if "/api/procurement-portal" in f.url and route in f.url), None)
        if st["fs"]:
            break
        await pg.wait_for_timeout(500)
    fs = st["fs"]
    await fs.locator(T("settings-budget-free-upto")).first.wait_for(timeout=120000)
    rule = (await fs.locator(T("settings-budget-rule")).first.inner_text()).strip()
    ok("computer · Procurement Settings: the chain says the Budget Controller is asked 'only for a request above 50,000 that also takes the month over its budget'; the limit is a field there",
       "only for a request above" in rule and "50,000 that also takes the month over its budget" in rule and await fs.locator(T("settings-budget-free-upto")).first.input_value() == "50000", rule)
    await ctx.close()


async def main():
    errs = []
    s0 = db.helpdesk_engine_settings.find_one({"key": "training"}) or {}
    p0 = db.proc_settings.find_one({"key": "main"}) or {}
    prs0 = db.proc_requisitions.count_documents({"pr_id": {"$nin": [A, B, C]}})
    try:
        await rule_part()
        ok("the in-process part saved nothing: no request 'sim630', the settings are as they were",
           db.proc_requisitions.count_documents({"pr_id": "sim630"}) == 0 and (db.proc_settings.find_one({"key": "main"}) or {}) == p0)
        await text_part()
        seed()
        Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
        move_part(Ad, Mg, Dr)
        tid = certificate_part(Ad, Mg, Dr, St)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await screens(b, errs, tid)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e)[:300])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc)
        db.proc_requisitions.update_many({"pr_id": {"$in": [A, B, C]}}, {"$set": {"status": "cancelled", "updated_at": now.isoformat()}})
        db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": "", "qa_cert_signatures.9012": ""}})
        db.tickets.update_many({"training.own": True, "created_by": {"$in": QA}}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})
        s1 = db.helpdesk_engine_settings.find_one({"key": "training"}) or {}
        told_real = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}, "$or": [{"reference_id": {"$in": [A, B, C]}}, {"reference_id": {"$regex": "^TKT-QA-TR-"}}]})
        ok("clean-up: the QA requests are cancelled (out of every budget), the QA training is closed, the planner stand-in and the test signature are gone; no real request, setting or person was touched",
           db.proc_requisitions.count_documents({"pr_id": {"$in": [A, B, C]}, "status": "cancelled"}) == 3 and db.proc_requisitions.count_documents({"pr_id": {"$nin": [A, B, C]}}) == prs0
           and db.tickets.count_documents({"training.own": True, "created_by": {"$in": QA}, "status": {"$ne": "closed"}}) == 0 and told_real == 0 and "qa_planner_id" not in s1
           and not (s1.get("qa_cert_signatures") or {}).get("9012") and s1.get("cert_signatures") == s0.get("cert_signatures") and (db.proc_settings.find_one({"key": "main"}) or {}) == p0, told_real)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
