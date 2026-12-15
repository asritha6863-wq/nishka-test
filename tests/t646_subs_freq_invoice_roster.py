"""pt.646 — (1) Subscriptions billed monthly, every 3 months or yearly, with a renewal reminder a week before; what each one cost
month by month with the year's total; the seller's invoice forwarded by e-mail joins the bill — kept until the bill is raised, or
raising it, as the subscription says — accepted from the person responsible, Procurement and Finance only.
(2) Set Targets: Guest Relations staff in a store carry a target; a store's manager adds a person of their OWN store who is hidden
by the job-title rule, and takes them off again (directors, HR-excluded people, other stores and the manager himself: refused).
ONLY QA DATA: subscriptions named 'QA646 …' (ended and re-numbered SUB-QA646-n at the end — nothing is removed), the bills they raise
(cancelled and re-numbered PR-QA646-n), their invoice files (marked deleted), three test accounts 9021–9023 (switched off at the
end), the QA accounts' work e-mail (set for the run, blank again after). The PR and SUB counters are put back. No e-mail leaves:
the replies are caught in this process. Run:  python3 /app/tests/t646_subs_freq_invoice_roster.py   (~2 min)."""
import asyncio
import hashlib
import sys
from datetime import date, datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, login = u.db, u.BASE, t5.login
PROC = BASE + "/api/procurement"
SUBS = PROC + "/subscriptions"
ROSTER = BASE + "/api/sales-dashboard/targets/hidden-staff"
FAILS = []
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
MONTH, YEAR = TODAY.strftime("%Y-%m"), TODAY.year
LABEL = TODAY.strftime("%B %Y")
QA = {"name": {"$regex": "^QA646"}}
LIVE_QA = {**QA, "ended_at": None}
MAIL = {"9001": "qa646.admin@qa646.test", "9011": "qa646.manager@qa646.test", "9013": "qa646.staff@qa646.test"}
FIX = {"9021": ("QA646-CASHIER (TEST)", "CASHIER", "HAMDAN", False), "9022": ("QA646-CASHIER-K (TEST)", "CASHIER", "KARAMA", False), "9023": ("QA646-EXCLUDED (TEST)", "CASHIER", "HAMDAN", True)}
PDF = b"%PDF-1.4\n" + b"0" * 3000
SENT = []   # the answers the app would have e-mailed: (to, subject, html)


def idx(m):
    return int(m[:4]) * 12 + int(m[5:7]) - 1


def ym(i):
    return f"{i // 12}-{i % 12 + 1:02d}"


def short(m):
    return datetime.strptime(m + "-01", "%Y-%m-%d").strftime("%b %Y")


def long(m):
    return datetime.strptime(m + "-01", "%Y-%m-%d").strftime("%B %Y")


PREV, NEXT = ym(idx(MONTH) - 1), ym(idx(MONTH) + 1)


def ok(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" | {str(info)[:1100]}"), flush=True)
    if not cond:
        FAILS.append(name)


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


def body(name, seller="", amount=78.75, day=1, mode="tap", **kw):
    return {"name": name, "supplier_name": seller, "amount_incl_vat": amount, "bill_day": day, "mode": mode, "category_id": "services", "branch": "HO", "first_month": MONTH, **kw}


def add(h, *a, **kw):
    return requests.post(SUBS, json=body(*a, **kw), headers=h, timeout=60)


def tap(h, sub):
    return requests.post(f"{SUBS}/{sub['sub_id']}/raise", headers=h, timeout=90)


def rows(h):
    d = J(requests.get(SUBS, headers=h, timeout=60))
    return d, {s["name"]: s for s in d.get("subscriptions") or []}


def prs(sub_id):
    return list(db.proc_requisitions.find({"subscription_id": sub_id}, {"_id": 0}).sort("created_at", 1))


def sub_doc(sub):
    return db.proc_subscriptions.find_one({"sub_id": sub["sub_id"]}, {"_id": 0}) or {}


def counters():
    return {k: (db.proc_counters.find_one({"key": f"{k}-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0) for k in ("PR", "SUB")}


def real_digest():
    """Every subscription that is not this suite's, and every real person's place on the target list — the same before and after."""
    r = [f"{s['sub_id']}|{s.get('updated_at')}" for s in db.proc_subscriptions.find({"name": {"$not": {"$regex": "^QA646"}}}, {"_id": 0, "sub_id": 1, "updated_at": 1}).sort("sub_id", 1)]
    r += [f"{x['employee_id']}|{x.get('always_include_in_targets')}|{x.get('exclude_from_targets')}" for x in
          db.users.find({"is_test_account": {"$ne": True}, "employee_id": {"$nin": list(FIX)}}, {"_id": 0, "employee_id": 1, "always_include_in_targets": 1, "exclude_from_targets": 1}).sort("employee_id", 1)]
    return hashlib.sha1("\n".join(r).encode()).hexdigest()


def seed():
    finish(None)
    now = datetime.now(timezone.utc).isoformat()
    for eid, (name, desig, branch, excluded) in FIX.items():   # same ids every run — replaced, never removed
        db.users.replace_one({"employee_id": eid}, {
            "employee_id": eid, "name": name, "first_name": name, "last_name": "", "role": "employee", "designation": desig, "department": "RETAIL SALES", "branch": branch, "branch_id": branch,
            "is_active": True, "status": "active", "is_test_account": True, "exclude_from_targets": excluded, "always_include_in_targets": False, "notifications_opt_out": True, "portal_access": False,
            "created_at": now, "updated_at": now, "qa": "t646"}, upsert=True)
    for eid, mail in MAIL.items():
        db.users.update_one({"employee_id": eid, "is_test_account": True}, {"$set": {"work_email": mail}})


def finish(c0):
    now = datetime.now(timezone.utc).isoformat()
    db.users.update_many({"employee_id": {"$in": list(FIX)}, "qa": "t646"}, {"$set": {"is_active": False, "status": "inactive", "always_include_in_targets": False, "always_include_set_by": None, "updated_at": now}})
    db.users.update_many({"employee_id": {"$in": list(MAIL)}, "is_test_account": True}, {"$set": {"work_email": None}})
    ids = [s["sub_id"] for s in db.proc_subscriptions.find(QA, {"_id": 0, "sub_id": 1})]
    fresh = list(db.proc_subscriptions.find({**QA, "number": {"$not": {"$regex": "^SUB-QA646"}}}, {"_id": 0, "sub_id": 1}).sort("created_at", 1))
    mine = list(db.proc_requisitions.find({"$or": [{"subscription_id": {"$in": ids}}, {"subscription_name": {"$regex": "^QA646"}}], "number": {"$not": {"$regex": "^PR-QA646"}}}, {"_id": 0, "pr_id": 1}).sort("created_at", 1))
    n0 = db.proc_requisitions.count_documents({"number": {"$regex": "^PR-QA646-\\d"}})
    for i, p in enumerate(mine, 1):
        db.proc_requisitions.update_one({"pr_id": p["pr_id"]}, {"$set": {"status": "cancelled", "number": f"PR-QA646-{n0 + i}", "updated_at": now, "qa": "t646"}})
    all_prs = [p["pr_id"] for p in db.proc_requisitions.find({"subscription_id": {"$in": ids}}, {"_id": 0, "pr_id": 1})]
    db.proc_files.update_many({"$or": [{"subscription_id": {"$in": ids}}, {"pr_id": {"$in": all_prs}}]}, {"$set": {"deleted": True, "waiting_for_bill": False, "qa": "t646"}})
    m0 = db.proc_subscriptions.count_documents({"number": {"$regex": "^SUB-QA646"}})
    for i, x in enumerate(fresh, 1):   # ended, out of the way of the next run — never removed
        db.proc_subscriptions.update_one({"sub_id": x["sub_id"]}, {"$set": {"ended_at": now, "is_active": False, "number": f"SUB-QA646-{m0 + i}", "name_lc": f"qa646 old {m0 + i}", "updated_at": now, "qa": "t646"}})
    if c0:
        made = {"PR": len(mine), "SUB": len(fresh)}
        for k, seq in counters().items():   # put back only when nobody else took a number meanwhile
            if seq == c0[k] + made[k]:
                db.proc_counters.update_one({"key": f"{k}-{datetime.now(timezone.utc).year}"}, {"$set": {"seq": c0[k]}})


# ─────────────────────────────── monthly · every 3 months · yearly ───────────────────────────────
def freq_part(Ad):
    r = add(Ad, "QA646 Adobe CC", "QA646 Adobe Systems LLC", amount=300, frequency="quarterly")
    q = J(r)
    ok("a subscription billed every 3 months: the amount is per bill, the page counts a third of it a month", r.status_code == 200 and q.get("frequency") == "quarterly" and q.get("frequency_label") == "Every 3 months"
       and q.get("per") == "every 3 months" and q.get("monthly_aed") == 100 and q.get("amount_aed") == 300 and q.get("state") == "due" and q.get("on_invoice") == "wait", q)
    r = tap(Ad, q)
    p = (prs(q["sub_id"]) or [{}])[0]
    row = J(r).get("subscription") or {}
    period = f"{short(MONTH)} – {short(ym(idx(MONTH) + 2))}"
    ok("its bill says which 3 months it pays for; the next bill comes in 3 months", r.status_code == 200 and (p.get("bill") or {}).get("description") == f"QA646 Adobe CC — quarterly subscription, {period}"
       and p.get("justification", "").startswith(f"Quarterly subscription {q['number']}") and (p.get("bill") or {}).get("amount_incl_vat") == 300 and row.get("state") == "raised"
       and row.get("next_date") == f"{ym(idx(MONTH) + 3)}-01" and row.get("period_label") == period, ((p.get("bill") or {}).get("description"), p.get("justification"), row.get("next_date"), row.get("period_label")))
    old = J(add(Ad, "QA646 Old quarterly", "QA646 Old Co LLC", amount=90, frequency="quarterly", first_month=PREV, mode="auto", on_invoice="raise"))
    r = tap(Ad, old)
    dry = J(requests.post(f"{SUBS}/run-now", json={"dry_run": True, "sub_ids": [old["sub_id"]]}, headers=Ad, timeout=120))
    ok("a month that is not its bill month: nothing is due, one tap is refused with the month of the next bill, the daily check leaves it alone",
       old.get("state") == "upcoming" and not old.get("can_raise") and old.get("next_date") == f"{ym(idx(PREV) + 3)}-01" and r.status_code == 400
       and f"its next bill is in {long(ym(idx(PREV) + 3))}" in J(r).get("detail", "") and not dry.get("results") and not prs(old["sub_id"]), (old.get("state"), old.get("next_date"), J(r), dry.get("results")))
    yr = J(add(Ad, "QA646 Domain", "QA646 GoDaddy LLC", amount=1200, frequency="yearly", first_month=NEXT, day=10))
    bad = add(Ad, "QA646 Weekly", "QA646 Weekly LLC", frequency="weekly")
    bad2 = add(Ad, "QA646 Odd", "QA646 Odd LLC", on_invoice="burn")
    ok("a yearly subscription starting next month: 'a year', a twelfth of it a month; an unknown billing rhythm / invoice rule is refused",
       yr.get("per") == "a year" and yr.get("frequency_label") == "Yearly" and yr.get("monthly_aed") == 100 and yr.get("state") == "starts_later" and yr.get("next_date") == f"{NEXT}-10"
       and bad.status_code == 400 and "how often" in J(bad).get("detail", "") and bad2.status_code == 400 and "forwarded invoice" in J(bad2).get("detail", ""), (yr, J(bad), J(bad2)))
    m = J(add(Ad, "QA646 Slack", "QA646 Slack Technologies LLC", amount=30))
    d, by = rows(Ad)
    t = d.get("totals") or {}
    ok("the list: a month's worth of everything running and the same for a year; an old subscription without a rhythm reads as monthly",
       t.get("monthly_aed", 0) >= 260 and abs(t.get("yearly_aed", 0) - t.get("monthly_aed", 0) * 12) < 0.05 and by["QA646 Slack"].get("frequency") == "monthly" and by["QA646 Slack"].get("per") == "a month"
       and d.get("frequencies") == {"monthly": "Monthly", "quarterly": "Every 3 months", "yearly": "Yearly"}, t)
    r = requests.put(f"{SUBS}/{m['sub_id']}", json=body("QA646 Slack", "QA646 Slack Technologies LLC", amount=30), headers=Ad, timeout=60)
    ok("an edit that does not mention the rhythm keeps it", r.status_code == 200 and J(r).get("frequency") == "monthly" and J(requests.put(f"{SUBS}/{q['sub_id']}", json=body("QA646 Adobe CC", "QA646 Adobe Systems LLC", amount=300),
                                                                                                                     headers=Ad, timeout=60)).get("frequency") == "quarterly", J(r))
    return q, old, yr, m


async def renewal_part(yr, monthly):
    from routes import procurement_subscriptions as S
    on = date(int(NEXT[:4]), int(NEXT[5:7]), 10)
    ids = [yr["sub_id"], monthly["sub_id"]]
    early = await S.run_subscriptions(dry_run=True, only=ids, today=on - timedelta(days=8))
    week = await S.run_subscriptions(dry_run=True, only=ids, today=on - timedelta(days=7))
    hits = [x for x in week["results"] if "would_remind_renewal" in x]
    ok("renewal reminder: 8 days before the bill day nothing; 7 days before the yearly one would be reminded; a monthly one never",
       not [x for x in early["results"] if "would_remind_renewal" in x] and len(hits) == 1 and hits[0]["sub_id"] == yr["sub_id"] and hits[0]["would_remind_renewal"] == on.isoformat()
       and not sub_doc(yr).get("renewal_reminded"), (early["results"], week["results"]))
    one = await S.run_subscriptions(only=[yr["sub_id"]], today=on - timedelta(days=7))
    two = await S.run_subscriptions(only=[yr["sub_id"]], today=on - timedelta(days=3))
    note = db.notifications.find_one({"title": {"$regex": "^Subscription renews in .* QA646 Domain"}}, sort=[("created_at", -1)]) or {}
    ok("…sent once for that renewal (the next checks say nothing more), to the person responsible", one.get("renewals") == 1 and one["results"][0].get("renewal_reminded") == on.isoformat() and not two["results"]
       and sub_doc(yr).get("renewal_reminded") == [NEXT] and note.get("recipient_employee_id") == "9001" and not prs(yr["sub_id"]), (one, two, {k: note.get(k) for k in ("recipient_employee_id", "title")}))


def spend_part(Ad, St, q):
    usd = J(add(Ad, "QA646 Notion USD", "QA646 Notion Global Inc", amount=20, currency="USD"))
    tap(Ad, usd)
    pu = (prs(usd["sub_id"]) or [{}])[0]
    d = J(requests.get(f"{SUBS}/spend?year={YEAR}", headers=Ad, timeout=60))
    by = {r["sub_id"]: r for r in d.get("rows") or []}
    i = TODAY.month - 1
    a, n = by.get(q["sub_id"]) or {}, by.get(usd["sub_id"]) or {}
    ok("spend by month: each subscription's bills in the month they were billed, the months' totals and the total for the year",
       a.get("months", [0] * 12)[i] == 300 and a.get("total") == 300 and sum(a.get("months") or []) == 300 and a.get("frequency_label") == "Every 3 months" and d.get("month_totals", [0] * 12)[i] >= 300 + n.get("total", 0)
       and abs(d.get("total", 0) - sum(d.get("month_totals") or [])) < 0.01 and d.get("months", [""])[0] == "Jan" and len(d.get("months") or []) == 12 and YEAR in (d.get("years") or []) and d.get("year") == YEAR, (a, d.get("month_totals")))
    ok("…a USD subscription counts at its AED value", 60 < n.get("total", 0) < 90 and n.get("total") == round(pu.get("est_total", 0), 2), (n, pu.get("est_total")))
    db.proc_requisitions.update_one({"pr_id": pu["pr_id"]}, {"$set": {"status": "cancelled"}})
    d2 = J(requests.get(f"{SUBS}/spend?year={YEAR}", headers=Ad, timeout=60))
    last = J(requests.get(f"{SUBS}/spend?year={YEAR - 1}", headers=Ad, timeout=60))
    mine = J(requests.get(f"{SUBS}/spend", headers=St, timeout=60))
    ok("…a cancelled bill is not spend; last year shows last year; a colleague sees only the subscriptions in their own name",
       usd["sub_id"] not in {r["sub_id"] for r in d2.get("rows") or []} and abs(d.get("total", 0) - d2.get("total", 0) - n.get("total", 0)) < 0.01 and last.get("year") == YEAR - 1
       and q["sub_id"] not in {r["sub_id"] for r in last.get("rows") or []} and q["sub_id"] not in {r["sub_id"] for r in mine.get("rows") or []} and mine.get("year") == YEAR, (d2.get("total"), last.get("year"), mine.get("rows")))
    requests.post(f"{SUBS}/{usd['sub_id']}/state", json={"action": "end"}, headers=Ad, timeout=60)


# ─────────────────────────────── the seller's invoice, forwarded by e-mail ───────────────────────────────
def files(*items):
    async def fetch():
        return [{"name": n, "content_type": c, "data": d} for n, c, d in items]
    return fetch


INVOICE = ("Invoice-INV-1001.pdf", "application/pdf", PDF)
LOGO = ("image001.png", "image/png", b"\x89PNG" + b"0" * 2000)
PHOTO = ("receipt-photo.jpg", "image/jpeg", b"\xff\xd8" + b"0" * 30000)


async def mail(sender, subject, text="", attach=(INVOICE,)):
    from routes import procurement_subscription_mail as M
    SENT.clear()
    return await M.handle_invoice_mail({"subject": subject, "sender": sender, "sender_name": "QA", "text": text, "has_attachments": bool(attach)}, files(*attach))


async def mail_part(Ad, St, old):
    from routes import email_service
    from routes import procurement_subscription_mail as M

    async def caught(to, subject, html, *a, **k):
        SENT.append((to, subject, html))
        return {"success": True}
    email_service.send_email = caught   # nothing leaves this process
    fwd = "---------- Forwarded message ---------\nFrom: Billing <billing@seller.example>\nYour invoice is attached. Thank you for your payment."

    # (a) the bill exists → the invoice joins it
    canva = J(add(Ad, "QA646 Canva Pro", "QA646 Canva Pty Ltd", amount=55, owner_id="9011"))
    tap(Ad, canva)
    pr = prs(canva["sub_id"])[0]
    r = await mail(MAIL["9011"].upper(), f"Fwd: Your Canva invoice — {canva['number']}", fwd)
    p = prs(canva["sub_id"])[0]
    att, h = (p.get("attachments") or [{}])[-1], (p.get("history") or [{}])[-1]
    f = db.proc_files.find_one({"file_id": att.get("file_id")}, {"_id": 0}) or {}
    ok("the person responsible forwards the seller's invoice with the subscription's number → it is attached to this period's bill as its invoice",
       (r or {}).get("status") == "sub_invoice_attached" and r.get("bill") == pr["number"] and att.get("name") == "Invoice-INV-1001.pdf" and att.get("kind") == "invoice" and h.get("action") == "attachment_added"
       and f"forwarded by e-mail from {MAIL['9011']}" in h.get("note", "") and h.get("by", {}).get("employee_id") == "9011" and f.get("pr_id") == pr["pr_id"] and f.get("kind") == "invoice" and not f.get("waiting_for_bill")
       and f.get("size") == len(PDF) and f.get("storage_path"), (r, att, h, f))
    g = J(requests.get(f"{PROC}/requisitions/{pr['pr_id']}", headers=St, timeout=60))
    dl = requests.get(f"{PROC}/files/{att.get('file_id')}", headers=St, timeout=60)
    ok("…it shows on the bill and opens; the sender gets an answer saying where it went", any(x.get("file_id") == att.get("file_id") for x in g.get("attachments") or []) and dl.status_code == 200 and dl.content == PDF
       and len(SENT) == 1 and SENT[0][0] == [MAIL["9011"]] and f"Invoice attached · QA646 Canva Pro · {pr['number']}" in SENT[0][1] and "is attached to" in SENT[0][2], (dl.status_code, [x[:2] for x in SENT]))
    hist = [x["action"] for x in sub_doc(canva).get("history") or []]
    ok("…and the subscription's own history records it", hist[-1] == "invoice_attached", hist)

    # (b) no bill yet, 'keep it' → waits, then joins the bill by itself
    zoom = J(add(Ad, "QA646 Zoom", "QA646 Zoom Video Inc", amount=40, owner_id="9011"))
    r = await mail(MAIL["9001"], "FW: payment receipt", f"{fwd}\nFor {zoom['number'].replace('-', ' ')}", attach=(INVOICE, LOGO, PHOTO))
    kept = list(db.proc_files.find({"subscription_id": zoom["sub_id"], "deleted": {"$ne": True}}, {"_id": 0}))
    _d, by = rows(St)
    ok("no bill yet and the subscription says 'keep it': Procurement / an admin forwards it (number in the text, logo picture ignored) → it waits on the subscription",
       (r or {}).get("status") == "sub_invoice_kept" and r.get("bill") is None and sorted(x["name"] for x in kept) == ["Invoice-INV-1001.pdf", "receipt-photo.jpg"] and all(x.get("waiting_for_bill") and x.get("pr_id") is None for x in kept)
       and by["QA646 Zoom"].get("invoices_waiting") == 2 and not prs(zoom["sub_id"]) and "Invoice kept · QA646 Zoom" in SENT[0][1] and "joins the bill by itself" in SENT[0][2], (r, [x["name"] for x in kept], [x[:2] for x in SENT]))
    tap(St, zoom)
    p = (prs(zoom["sub_id"]) or [{}])[0]
    _d, by = rows(St)
    ok("…the bill is raised with one tap → the kept invoice is on it, nothing waits any more",
       sorted(x["name"] for x in p.get("attachments") or []) == ["Invoice-INV-1001.pdf", "receipt-photo.jpg"] and all(x.get("kind") == "invoice" for x in p.get("attachments") or [])
       and "received by e-mail before this bill was raised" in (p.get("history") or [{}])[-1].get("note", "") and by["QA646 Zoom"].get("invoices_waiting") == 0
       and db.proc_files.count_documents({"subscription_id": zoom["sub_id"], "pr_id": p.get("pr_id"), "waiting_for_bill": False}) == 2, (p.get("attachments"), (p.get("history") or [{}])[-1]))

    # (c) no number in the mail → found by the seller's name; two fit → asked; 'raise the bill' → raised by the invoice
    notion = J(add(Ad, "QA646 Notion", "QA646 Notion Labs Inc", amount=20, owner_id="9011", on_invoice="raise"))
    ai = J(add(Ad, "QA646 Notion AI", "QA646 Notion Labs Inc", amount=10, owner_id="9011"))
    r = await mail(MAIL["9011"], "Fwd: Receipt from QA646 Notion Labs, Inc.", fwd)
    ok("no number, the seller's name fits two subscriptions → nothing is attached, the sender is asked which one (with their numbers)",
       (r or {}).get("status") == "sub_invoice_unclear" and sorted(r.get("candidates") or []) == sorted([notion["number"], ai["number"]]) and "Which subscription" in SENT[0][1] and notion["number"] in SENT[0][2]
       and not prs(notion["sub_id"]) and not db.proc_files.count_documents({"subscription_id": {"$in": [notion["sub_id"], ai["sub_id"]]}}), (r, [x[:2] for x in SENT]))
    requests.post(f"{SUBS}/{ai['sub_id']}/state", json={"action": "end"}, headers=Ad, timeout=60)
    r = await mail(MAIL["9011"], "Fwd: Receipt from QA646 Notion Labs, Inc.", fwd)
    p = (prs(notion["sub_id"]) or [{}])[0]
    _d, by = rows(St)
    ok("one fits and it says 'raise the bill': the forwarded invoice raises this period's bill for approval, in the owner's name, and is attached to it",
       (r or {}).get("status") == "sub_invoice_raised" and r.get("bill") == p.get("number") and p.get("sub_raised") == "invoice" and str(p.get("status", "")).startswith("pending_") and p.get("sub_month") == MONTH
       and "raised when QA-MANAGER (TEST) forwarded the seller's invoice by e-mail" in (p.get("history") or [{}])[0].get("note", "") and p.get("requested_by", {}).get("employee_id") == "9011"
       and [x["name"] for x in p.get("attachments") or []] == ["Invoice-INV-1001.pdf"] and by["QA646 Notion"].get("state") == "raised" and "raised" in SENT[0][2], (r, p.get("status"), (p.get("history") or [{}])[0], [x[:2] for x in SENT]))
    r = await mail(MAIL["9011"], "Fwd: Receipt from QA646 Notion Labs, Inc. (corrected)", fwd)
    ok("…a second invoice for the same period joins that bill — no second bill", (r or {}).get("status") == "sub_invoice_attached" and len(prs(notion["sub_id"])) == 1 and len(prs(notion["sub_id"])[0].get("attachments") or []) == 2, r)
    r = await mail(MAIL["9001"], f"Invoice for {old['number']}", fwd)
    ok("'raise the bill' in a month that is not its bill month → the invoice is kept and the answer says why", (r or {}).get("status") == "sub_invoice_kept" and not prs(old["sub_id"]) and "could not be raised now" in SENT[0][2]
       and "its next bill is in" in (sub_doc(old).get("history") or [{}])[-1].get("note", ""), (r, [x[:2] for x in SENT]))

    # (d) who may — and what is not an invoice mail
    n_att = len(prs(canva["sub_id"])[0].get("attachments") or [])
    r1 = await mail(MAIL["9013"], f"Fwd: invoice {canva['number']}", fwd)
    a1 = list(SENT)
    r2 = await mail("billing@seller.example", f"Invoice {canva['number']}", fwd)
    a2 = list(SENT)
    ok("a colleague who is not the person responsible, Procurement or Finance is refused (and told who can); a mail from outside the company is not looked at",
       (r1 or {}).get("status") == "sub_invoice_refused" and "Invoice not attached" in a1[0][1] and "QA-MANAGER (TEST), Procurement or Finance" in a1[0][2] and r2 is None and not a2
       and len(prs(canva["sub_id"])[0].get("attachments") or []) == n_att and (sub_doc(canva).get("history") or [{}])[-1].get("action") == "invoice_refused", (r1, a1 and a1[0][:2], r2))
    r1 = await mail(MAIL["9011"], f"Fwd: invoice {canva['number']}", fwd, attach=(LOGO,))
    r2 = await mail(MAIL["9011"], f"Fwd: invoice {canva['number']}", fwd, attach=())
    r3 = await mail(MAIL["9011"], "Fwd: invoice SUB-2019-9999", fwd)
    r4 = await mail(MAIL["9011"], "Fwd: lunch on Friday?", "see the menu attached")
    r5 = await mail(MAIL["9011"], f"Automatic reply: invoice {canva['number']}", fwd)
    ok("only a signature logo / no file → 'no invoice file found'; an unknown number → said so; a mail that is not about a subscription, or an automatic reply → left alone",
       [(x or {}).get("status") for x in (r1, r2, r3)] == ["sub_invoice_no_file", "sub_invoice_no_file", "sub_invoice_unknown"] and r4 is None and r5 is None
       and len(prs(canva["sub_id"])[0].get("attachments") or []) == n_att, (r1, r2, r3, r4, r5))
    r = await mail(MAIL["9001"], "RE: [Nishka One] Subscription bill raised · QA646 Canva Pro", f"Invoice attached for {pr['number']}.", attach=(PHOTO,))
    ok("an answer to the app's own 'bill raised' mail, naming the bill (PR-…) → attached to that bill", (r or {}).get("status") == "sub_invoice_attached" and r.get("bill") == pr["number"]
       and len(prs(canva["sub_id"])[0].get("attachments") or []) == n_att + 1, r)
    db.users.update_one({"employee_id": "9013"}, {"$set": {"work_email": MAIL["9001"]}})   # a shared departmental mailbox: two people, one address
    r = await mail(MAIL["9001"], f"Fwd: invoice {canva['number']}", fwd)
    last = (prs(canva["sub_id"])[0].get("history") or [{}])[-1]
    db.users.update_one({"employee_id": "9013"}, {"$set": {"work_email": MAIL["9013"]}})
    ok("a shared mailbox (two people on one address, one of them Procurement / admin) may forward; the history names the mailbox, not a person",
       (r or {}).get("status") == "sub_invoice_attached" and last.get("by", {}).get("name") == f"{MAIL['9001']} (shared mailbox)", (r, last))
    ctx = await M.context()
    ok("the inbox check picks a mail up only from a staff address that names a subscription or carries a file", M.maybe(ctx, MAIL["9011"], f"x {canva['number']}", "", False)
       and M.maybe(ctx, MAIL["9011"].upper(), "Invoice", "", True) and not M.maybe(ctx, MAIL["9011"], "hello", "", False) and not M.maybe(ctx, "billing@seller.example", canva["number"], "", True)
       and M.numbers(M.SUB_RX, "SUB", "sub 2026/7 and SUB-2026-0007") == ["SUB-2026-0007"], ctx.get("running"))
    db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"status": "closed"}})
    r = await mail(MAIL["9011"], f"Fwd: invoice {canva['number']}", fwd)
    ok("the period's bill is already closed → nothing is added, the sender is told", (r or {}).get("status") == "sub_invoice_closed" and "is closed" in SENT[0][1]
       and len(prs(canva["sub_id"])[0].get("attachments") or []) == n_att + 2, (r, [x[:2] for x in SENT]))


# ─────────────────────────────── Set Targets: who is on the list ───────────────────────────────
def perf(h, eid):
    d = J(requests.get(f"{BASE}/api/sales-dashboard/performance?year={YEAR}&month={TODAY.month}&employee_id={eid}", headers=h, timeout=180))
    return {x.get("sales_person") for x in d.get("salespeople") or []}, {str(w.get("employee_id")) for w in d.get("roster_warnings") or []}


def roster_part(Ad, St):
    from routes.sales_dashboard.core import _is_sales_target_eligible as elig
    store = {"is_active": True, "role": "employee", "department": "RETAIL SALES", "branch": "BARSHA", "branch_id": "BARSHA"}
    ok("Guest Relations staff posted in a store carry a target (whatever the department says) — not in Head Office, not when HR excluded them; a cashier still does not",
       elig({**store, "designation": "JUNIOR EXECUTIVE-GUEST RELATIONS"}) and elig({**store, "department": "OPERATIONS", "designation": "GUEST RELATIONS EXECUTIVE"}) and elig({**store, "department": "", "designation": "GRE"})
       and not elig({**store, "branch": "HO", "branch_id": "HO", "department": "ADMIN", "designation": "GUEST RELATIONS EXECUTIVE"}) and not elig({**store, "designation": "GUEST RELATIONS EXECUTIVE", "exclude_from_targets": True})
       and not elig({**store, "designation": "CASHIER"}) and not elig({**store, "designation": "STORE DIRECTOR"}))
    real = db.users.find_one({"employee_id": "208", "is_active": {"$ne": False}, "designation": {"$regex": "GUEST RELATIONS"}}, {"_id": 0, "name": 1, "branch_id": 1})
    boss = real and db.users.find_one({"role": "manager", "branch_id": real.get("branch_id"), "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1})
    if real and boss:   # the reported case, read only
        names, _w = perf(Ad, boss["employee_id"])
        ok("the reported case: the Guest Relations colleague of the store is on her manager's Set Targets list", real["name"] in names, sorted(names)[:40])
    r = requests.get(ROSTER, headers=St, timeout=60)
    d = J(r)
    by = {x["employee_id"]: x for x in d.get("staff") or []}
    ok("'Someone from your store missing?': a manager sees the people of his OWN store who are off the list by job title — nobody from another store",
       r.status_code == 200 and d.get("stores") == ["HAMDAN"] and {"9021", "9023", "9012", "9011"} <= set(by) and "9022" not in by and {x["branch"] for x in by.values()} == {"HAMDAN"}
       and by["9021"].get("cannot") is None and not by["9021"].get("on_list") and "CASHIER" in by["9021"].get("reason", "").upper(), (r.status_code, d.get("stores"), sorted(by)))
    ok("…with the reason where he cannot add them himself: a director, someone HR excluded, himself", "HR only" in (by["9012"].get("cannot") or "") and "only HR can change that" in (by["9023"].get("cannot") or "")
       and "yourself" in (by["9011"].get("cannot") or ""), [by[k].get("cannot") for k in ("9012", "9023", "9011")])
    Emp = login("9013")
    codes = [requests.get(ROSTER, headers=Emp, timeout=60).status_code, requests.post(f"{ROSTER}/9021", json={"include": True}, headers=Emp, timeout=60).status_code,
             requests.get(ROSTER, timeout=60).status_code]
    ok("someone who does not set targets cannot see or use it (nor can anyone signed out)", codes[:2] == [403, 403] and codes[2] in (401, 403) and not (db.users.find_one({"employee_id": "9021"}) or {}).get("always_include_in_targets"), codes)
    before, _w = perf(St, "9011")
    r = requests.post(f"{ROSTER}/9021", json={"include": True}, headers=St, timeout=60)
    row, doc = J(r), db.users.find_one({"employee_id": "9021"}, {"_id": 0}) or {}
    names, warn = perf(St, "9011")
    ok("the manager adds the cashier of his store → on the target list at once (marked as added by hand, with who did it)", r.status_code == 200 and row.get("on_list") is True and row.get("added_by", {}).get("employee_id") == "9011"
       and doc.get("always_include_in_targets") is True and doc.get("always_include_set_by", {}).get("via") == "set_targets" and FIX["9021"][0] not in before and FIX["9021"][0] in names and "9021" in warn,
       (r.status_code, row, FIX["9021"][0] in names, warn))
    log = db.audit_log.find_one({"action": "always_include_in_targets_changed", "details": {"$regex": "QA646-CASHIER \\(TEST\\) \\(9021\\).*ON.*from Set Targets by QA-MANAGER"}}, sort=[("_id", -1)])
    ok("…the change is in the audit log; a test account never pings real HR", bool(log) and log.get("employee_id") == "9011" and not db.roster_sanity_log.count_documents({"employee_id": "9021"}), log)
    codes = {k: (lambda x: (x.status_code, J(x).get("detail", "")))(requests.post(f"{ROSTER}/{k}", json={"include": True}, headers=St, timeout=60)) for k in ("9022", "9023", "9012", "9011", "0000000")}
    flags = {x["employee_id"]: x.get("always_include_in_targets") for x in db.users.find({"employee_id": {"$in": ["9022", "9023", "9012", "9011"]}}, {"_id": 0, "employee_id": 1, "always_include_in_targets": 1})}
    ok("…but not someone of another store (not found for him), nor an HR-excluded person, a director or himself — nothing changes for them",
       codes["9022"][0] == 404 and codes["0000000"][0] == 404 and [codes[k][0] for k in ("9023", "9012", "9011")] == [403, 403, 403] and "only HR" in codes["9023"][1] and "HR only" in codes["9012"][1]
       and not any(flags.values()), (codes, flags))
    r = requests.post(f"{ROSTER}/9021", json={"include": False}, headers=St, timeout=60)
    names, warn = perf(St, "9011")
    doc = db.users.find_one({"employee_id": "9021"}, {"_id": 0}) or {}
    ok("he takes the person off again → gone from the list", r.status_code == 200 and J(r).get("on_list") is False and doc.get("always_include_in_targets") is False and doc.get("always_include_set_by") is None
       and FIX["9021"][0] not in names and "9021" not in warn, (r.status_code, J(r), FIX["9021"][0] in names))
    all_ = J(requests.get(ROSTER, headers=Ad, timeout=60))
    r = requests.post(f"{ROSTER}/9022", json={"include": True}, headers=Ad, timeout=60)
    r2 = requests.post(f"{ROSTER}/9022", json={"include": False}, headers=Ad, timeout=60)
    ok("an admin / HR / the COO is not tied to one store: every store's people, and may add any of them", all_.get("stores") is None and {"9021", "9022"} <= {x["employee_id"] for x in all_.get("staff") or []}
       and r.status_code == 200 and J(r).get("on_list") is True and r2.status_code == 200 and J(r2).get("on_list") is False, (all_.get("stores"), r.status_code, r2.status_code))


async def main():
    c0, real0 = counters(), real_digest()
    seed()
    try:
        Ad, St = login("9001"), login("9011")   # admin · a store manager (HAMDAN) with Procurement, not in the Procurement / Finance team
        q, old, yr, monthly = freq_part(Ad)
        await renewal_part(yr, monthly)
        spend_part(Ad, St, q)
        await mail_part(Ad, St, old)
        roster_part(Ad, St)
    finally:
        finish(c0)
    left = list(db.users.find({"employee_id": {"$in": list(FIX) + list(MAIL)}}, {"_id": 0, "employee_id": 1, "is_active": 1, "always_include_in_targets": 1, "work_email": 1}))
    ok("left behind: every QA subscription ended, every QA bill cancelled, the invoice files marked deleted, the test accounts off and without e-mail, the counters put back; nothing real touched",
       real_digest() == real0 and counters() == c0 and not db.proc_subscriptions.count_documents(LIVE_QA) and not db.proc_requisitions.count_documents({"subscription_name": {"$regex": "^QA646"}, "status": {"$ne": "cancelled"}})
       and not db.proc_files.count_documents({"qa": "t646", "deleted": {"$ne": True}}) and all(not x.get("work_email") and not x.get("always_include_in_targets") for x in left)
       and all(x.get("is_active") is False for x in left if x["employee_id"] in FIX), (counters(), c0, left))
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
