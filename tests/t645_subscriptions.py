"""pt.645 — Subscriptions: an app / service paid every month is listed once (what it is, the company it is paid to, monthly cost,
bill day) and its bill is raised for approval every month — by itself on the bill day, or with one tap after a reminder.
Rules under test: 'Subscription' is never the seller; a subscription without its seller is kept but never billed; one live bill a
month (second tap / second worker refused); the bill is an ordinary Bill request in the name of the person responsible; a
rejected / cancelled bill is never raised again by itself; pause / end; who sees and changes what; a bill ticked 'Repeats
monthly' that is now a subscription is no longer reminded twice.
ONLY QA DATA: subscriptions named 'QA645 …' (ended and re-numbered SUB-QA645-n at the end — nothing is removed), the bills they raise
(cancelled and re-numbered PR-QA645-n), one seeded bill qa645-repeat. The PR and SUB counters are put back. Run:  python3 /app/tests/t645_subscriptions.py   (~1 min)."""
import asyncio
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, login = u.db, u.BASE, t5.login
PROC = BASE + "/api/procurement"
SUBS = PROC + "/subscriptions"
FAILS = []
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
MONTH, YEAR = TODAY.strftime("%Y-%m"), TODAY.year
LABEL = TODAY.strftime("%B %Y")
NEXT = f"{YEAR + (TODAY.month == 12)}-{1 if TODAY.month == 12 else TODAY.month + 1:02d}"
REPEAT = "qa645-repeat"
QA = {"name": {"$regex": "^QA645"}}
LIVE_QA = {**QA, "ended_at": None}


def ok(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" | {str(info)[:900]}"), flush=True)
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


def rows(h, ended=False):
    d = J(requests.get(f"{SUBS}?include_ended={'true' if ended else 'false'}", headers=h, timeout=60))
    return d, {s["name"]: s for s in d.get("subscriptions") or []}


def run_now(h, dry=False):
    """The daily check — for this suite's subscriptions only."""
    ids = [x["sub_id"] for x in db.proc_subscriptions.find(LIVE_QA, {"_id": 0, "sub_id": 1})]
    return requests.post(f"{SUBS}/run-now", json={"dry_run": dry, "sub_ids": ids}, headers=h, timeout=120)


def prs(sub_id, live=False):
    q = {"subscription_id": sub_id, **({"status": {"$nin": ["cancelled", "rejected"]}} if live else {})}
    return list(db.proc_requisitions.find(q, {"_id": 0}).sort("created_at", 1))


def counters():
    return {k: (db.proc_counters.find_one({"key": f"{k}-{datetime.now(timezone.utc).year}"}) or {}).get("seq", 0) for k in ("PR", "SUB")}


def real_digest():
    """Every request and subscription that is not this suite's — the same before and after."""
    r = [f"{p['pr_id']}|{p.get('number')}|{p.get('status')}" for p in db.proc_requisitions.find({"subscription_id": None, "pr_id": {"$ne": REPEAT}}, {"_id": 0, "pr_id": 1, "number": 1, "status": 1}).sort("pr_id", 1)]
    r += [f"{s['sub_id']}|{s.get('updated_at')}" for s in db.proc_subscriptions.find({"name": {"$not": {"$regex": "^QA645"}}}, {"_id": 0, "sub_id": 1, "updated_at": 1}).sort("sub_id", 1)]
    return hashlib.sha1("\n".join(r).encode()).hexdigest()


def seed():
    finish(None)
    last = (TODAY.replace(day=1) - timedelta(days=3)).isoformat() + "T08:00:00+00:00"
    adm = {"employee_id": "9001", "name": "QA-ADMIN (TEST)"}
    db.proc_requisitions.replace_one({"pr_id": REPEAT}, {
        "pr_id": REPEAT, "number": "PR-QA645-R", "branch": "HO", "department": "IT", "request_type": "bill", "type_label": "Bill / expense approval", "category_id": "services",
        "category_name": "Services & Subscriptions", "requested_by": adm, "recurring": "monthly", "status": "bill_cleared", "currency": "AED", "fx_per_aed": 1.0, "est_total": 420.0, "for_department": "",
        "bill": {"supplier_id": None, "supplier_name": "QA645 Radio Spot LLC", "bill_no": "INV-QA645-R", "bill_date": last[:10], "amount_incl_vat": 420.0, "vat_amount": 20.0, "description": "QA645 radio spots"},
        "lines": [], "approvals": [], "history": [], "stages": [], "created_at": last, "updated_at": last, "qa": "t645"}, upsert=True)


def finish(c0):
    now = datetime.now(timezone.utc).isoformat()
    ids = [s["sub_id"] for s in db.proc_subscriptions.find(QA, {"_id": 0, "sub_id": 1})]
    fresh = list(db.proc_subscriptions.find({**QA, "number": {"$not": {"$regex": "^SUB-QA645"}}}, {"_id": 0, "sub_id": 1, "name": 1}).sort("created_at", 1))
    mine = list(db.proc_requisitions.find({"$or": [{"subscription_id": {"$in": ids}}, {"subscription_name": {"$regex": "^QA645"}}], "number": {"$not": {"$regex": "^PR-QA645"}}}, {"_id": 0, "pr_id": 1}).sort("created_at", 1))
    n0 = db.proc_requisitions.count_documents({"number": {"$regex": "^PR-QA645-\\d"}})
    for i, p in enumerate(mine, 1):
        db.proc_requisitions.update_one({"pr_id": p["pr_id"]}, {"$set": {"status": "cancelled", "number": f"PR-QA645-{n0 + i}", "updated_at": now, "qa": "t645"}})
    db.proc_requisitions.update_many({"pr_id": REPEAT}, {"$set": {"status": "cancelled", "recurring": None}})
    m0 = db.proc_subscriptions.count_documents({"number": {"$regex": "^SUB-QA645"}})
    for i, x in enumerate(fresh, 1):   # ended, out of the way of the next run — never removed
        db.proc_subscriptions.update_one({"sub_id": x["sub_id"]}, {"$set": {"ended_at": now, "is_active": False, "number": f"SUB-QA645-{m0 + i}", "name_lc": f"qa645 old {m0 + i}", "updated_at": now, "qa": "t645"}})
    made = {"PR": len(mine), "SUB": len(fresh)}
    if c0:
        for k, seq in counters().items():   # put back only when nobody else took a number meanwhile
            if seq == c0[k] + made[k]:
                db.proc_counters.update_one({"key": f"{k}-{datetime.now(timezone.utc).year}"}, {"$set": {"seq": c0[k]}})


def add_part(Ad, St):
    r = add(Ad, "QA645 Monthly tools", "Subscription")
    ok("'Subscription' as the company it is paid to is refused — the real seller is asked for", r.status_code == 400 and "is not a supplier" in J(r).get("detail", ""), (r.status_code, J(r)))
    r = add(Ad, "QA645 ChatGPT Plus", "", mode="auto")
    gpt = J(r)
    ok("a subscription whose seller is not known yet is still listed — marked 'seller missing', numbered SUB-…", r.status_code == 200 and gpt.get("state") == "seller_missing" and str(gpt.get("number", "")).startswith(f"SUB-{YEAR}-")
       and not gpt.get("can_raise"), (r.status_code, gpt))
    r1 = requests.post(f"{SUBS}/{gpt['sub_id']}/raise", headers=Ad, timeout=60)
    dry = J(run_now(Ad, dry=True))
    mine = [x for x in dry.get("results") or [] if x["sub_id"] == gpt["sub_id"]]
    ok("…but it is never billed without the seller: one tap is refused, the daily check only reminds the person responsible", r1.status_code == 400 and "never raised without the real seller" in J(r1).get("detail", "")
       and len(mine) == 1 and "would_remind" in mine[0] and not prs(gpt["sub_id"]), (r1.status_code, J(r1), mine))
    r = requests.put(f"{SUBS}/{gpt['sub_id']}", json=body("QA645 ChatGPT Plus", "QA645 OpenAI LLC", mode="auto"), headers=Ad, timeout=60)
    ok("the seller is added later → the subscription is live: December's bill is due (bill day 1)", r.status_code == 200 and J(r).get("state") == "due" and J(r).get("supplier_name") == "QA645 OpenAI LLC" and J(r).get("due_date") == f"{MONTH}-01", J(r))
    r0 = add(Ad, "QA645 Canva Pro", "QA645 Canva Pty Ltd", amount=55, owner_id="9013")
    r = add(Ad, "QA645 Canva Pro", "QA645 Canva Pty Ltd", amount=55, owner_id="9011", paid_by="company card 4321")
    canva = J(r)
    ok("a one-tap subscription in a colleague's name (added by Procurement / admin) — only someone who has Procurement", r0.status_code == 400 and "does not have Procurement" in J(r0).get("detail", "") and r.status_code == 200
       and canva.get("owner", {}).get("employee_id") == "9011" and canva.get("mode") == "tap" and canva.get("state") == "due" and canva.get("can_raise"), (r0.status_code, canva))
    auto1, auto2 = J(add(Ad, "QA645 Auto first A", "QA645 First LLC", day=1, first_month=None)), J(add(Ad, "QA645 Auto first B", "QA645 First LLC", day=28, first_month=None))
    want1 = MONTH if TODAY.day <= 1 else NEXT
    ok("first bill left to the app: bill day already passed this month → it starts next month (nothing is billed the moment it is added); still ahead → this month",
       auto1.get("first_month") == want1 and auto1.get("state") == ("due" if want1 == MONTH else "starts_later") and auto2.get("first_month") == (MONTH if TODAY.day <= 28 else NEXT), (auto1.get("first_month"), auto2.get("first_month")))
    for x in (auto1, auto2):
        requests.post(f"{SUBS}/{x['sub_id']}/state", json={"action": "end"}, headers=Ad, timeout=60)
    r = add(Ad, "qa645 canva pro", "QA645 CANVA PTY LTD.", amount=60)
    ok("the same subscription cannot be added twice", r.status_code == 400 and f"already on the Subscriptions list as {canva['number']}" in J(r).get("detail", ""), J(r))
    d, by = rows(Ad)
    t = d.get("totals") or {}
    ok("the list: both rows, what runs every month in AED, how many bills are due now", {"QA645 ChatGPT Plus", "QA645 Canva Pro"} <= set(by) and t.get("monthly_aed", 0) >= 133.75 and t.get("due", 0) >= 2
       and d.get("month") == MONTH and d.get("can_manage_all") is True, t)
    return gpt, canva


def tap_part(Ad, canva):
    r = requests.post(f"{SUBS}/{canva['sub_id']}/raise", headers=Ad, timeout=90)
    d = J(r)
    p = (prs(canva["sub_id"]) or [{}])[0]
    b = p.get("bill") or {}
    ok("one tap → an ordinary Bill request for this month, already in its approval chain", r.status_code == 200 and p.get("request_type") == "bill" and str(p.get("status", "")).startswith("pending_")
       and p.get("number") == d.get("number") and p.get("sub_month") == MONTH and p.get("subscription_number") == canva["number"], (r.status_code, d, p.get("status")))
    ok("…under the real seller, with the monthly amount, bill number SUB-…/month, dated the bill day", b.get("supplier_name") == "QA645 Canva Pty Ltd" and b.get("amount_incl_vat") == 55 and b.get("bill_no") == f"{canva['number']}/{MONTH}"
       and b.get("bill_date") == f"{MONTH}-01" and p.get("est_total") == 55 and b.get("description") == f"QA645 Canva Pro — {LABEL} subscription" and not p.get("recurring"), b)
    h = p.get("history") or [{}]
    ok("…in the name of the person responsible; the history says who tapped", p.get("requested_by", {}).get("employee_id") == "9011" and h[0].get("by", {}).get("employee_id") == "9001"
       and "raised with one tap by QA-ADMIN (TEST)" in h[0].get("note", "") and "paid by company card 4321" in p.get("justification", ""), (p.get("requested_by"), h[0]))
    row = d.get("subscription") or {}
    ok("the row now shows this month's bill and when the next one comes", row.get("state") == "raised" and (row.get("bill") or {}).get("number") == p.get("number") and row.get("next_date") == f"{NEXT}-01" and not row.get("can_raise"), row)
    r2 = requests.post(f"{SUBS}/{canva['sub_id']}/raise", headers=Ad, timeout=60)
    ok("a second tap in the same month is refused", r2.status_code == 409 and f"already raised — {p.get('number')}" in J(r2).get("detail", "") and len(prs(canva["sub_id"])) == 1, (r2.status_code, J(r2)))
    z = J(add(Ad, "QA645 Zoom", "QA645 Zoom Video Inc", amount=40))
    with ThreadPoolExecutor(4) as ex:
        codes = sorted(x.status_code for x in ex.map(lambda _: requests.post(f"{SUBS}/{z['sub_id']}/raise", headers=Ad, timeout=90), range(4)))
    ok("four taps at the same moment → one bill", codes == [200, 409, 409, 409] and len(prs(z["sub_id"])) == 1, (codes, len(prs(z["sub_id"]))))
    g = J(requests.get(f"{PROC}/requisitions/{p['pr_id']}", headers=Ad, timeout=60))
    ok("the bill opens like any request and carries its subscription", g.get("subscription_number") == canva["number"] and g.get("subscription_name") == "QA645 Canva Pro" and g.get("request_type") == "bill", {k: g.get(k) for k in ("subscription_number", "detail")})
    return p, z


def auto_part(Ad, gpt):
    slack = J(add(Ad, "QA645 Slack", "QA645 Slack Technologies LLC", amount=30))   # one tap, due, never tapped → the reminder
    dry = J(run_now(Ad, dry=True))
    res = {x["sub_id"]: x for x in dry.get("results") or []}
    ok("daily check (dry run): the 'by itself' one would be raised, the one-tap one would only be reminded; nothing is written", res.get(gpt["sub_id"], {}).get("would_raise") is True
       and "would_remind" in res.get(slack["sub_id"], {}) and not prs(gpt["sub_id"]) and not (db.proc_subscriptions.find_one({"sub_id": slack["sub_id"]}) or {}).get("reminded_months"), res)
    with ThreadPoolExecutor(2) as ex:   # two workers run the check together
        runs = [J(x) for x in ex.map(lambda _: run_now(Ad), range(2))]
    mine = prs(gpt["sub_id"])
    p = (mine or [{}])[0]
    h = p.get("history") or [{}]
    ok("daily check (two workers at once): the 'by itself' bill is raised once", len(mine) == 1 and sum(sum(1 for x in r.get("results") or [] if x["sub_id"] == gpt["sub_id"] and x.get("raised")) for r in runs) == 1, [r.get("results") for r in runs])
    ok("…by Nishka One, in the owner's name, for the saved amount, straight into approval", h[0].get("by", {}).get("name") == "Nishka One" and "raised by itself on the bill day" in h[0].get("note", "")
       and p.get("requested_by", {}).get("employee_id") == "9001" and (p.get("bill") or {}).get("amount_incl_vat") == 78.75 and (p.get("bill") or {}).get("supplier_name") == "QA645 OpenAI LLC"
       and p.get("sub_raised") == "auto" and str(p.get("status", "")).startswith(("pending_", "approved", "invoice_")), (h[0], p.get("status")))
    s = db.proc_subscriptions.find_one({"sub_id": slack["sub_id"]}) or {}
    sent = sum(sum(1 for x in r.get("results") or [] if x["sub_id"] == slack["sub_id"] and "reminded" in x) for r in runs)
    ok("…and the one-tap subscription gets ONE reminder for the month, no bill", sent == 1 and s.get("reminded_months") == [MONTH] and not prs(slack["sub_id"]), (sent, s.get("reminded_months")))
    again = J(run_now(Ad))
    mineq = [x for x in again.get("results") or [] if x["sub_id"] in (gpt["sub_id"], slack["sub_id"])]
    ok("the next hourly check does nothing more for them", not mineq and len(prs(gpt["sub_id"])) == 1, mineq)
    db.proc_requisitions.update_one({"pr_id": p["pr_id"]}, {"$set": {"status": "rejected"}})
    again = J(run_now(Ad))
    _d, by = rows(Ad)
    row = by.get("QA645 ChatGPT Plus") or {}
    ok("its bill is rejected → never raised again by itself; the row offers 'Raise again'", len(prs(gpt["sub_id"])) == 1 and row.get("state") == "retry" and row.get("can_raise") and (row.get("bill") or {}).get("status") == "rejected", (row.get("state"), again.get("results")))
    r = requests.post(f"{SUBS}/{gpt['sub_id']}/raise", headers=Ad, timeout=90)
    ok("…a person raises it again with one tap", r.status_code == 200 and len(prs(gpt["sub_id"], live=True)) == 1 and len(prs(gpt["sub_id"])) == 2 and J(r)["subscription"]["state"] == "raised", (r.status_code, J(r).get("detail")))
    return slack


def states_part(Ad, slack):
    if TODAY.day < 28:
        late = J(add(Ad, "QA645 Domain", "QA645 GoDaddy LLC", amount=12, day=28, mode="auto"))
        run = J(run_now(Ad))
        ok("bill day still ahead → 'next bill' date, the daily check leaves it alone", late.get("state") == "upcoming" and late.get("next_date") == f"{MONTH}-28" and not prs(late["sub_id"])
           and not [x for x in run.get("results") or [] if x["sub_id"] == late["sub_id"]], (late.get("state"), late.get("next_date")))
        r = requests.post(f"{SUBS}/{late['sub_id']}/raise", headers=Ad, timeout=90)
        ok("…but it can be raised early with 'Raise now' (the invoice came in sooner)", r.status_code == 200 and len(prs(late["sub_id"])) == 1 and (prs(late["sub_id"])[0].get("bill") or {}).get("bill_date") == f"{MONTH}-28", (r.status_code, J(r).get("detail")))
    fut = J(add(Ad, "QA645 Figma", "QA645 Figma Inc", amount=45, first_month=NEXT, mode="auto"))
    r = requests.post(f"{SUBS}/{fut['sub_id']}/raise", headers=Ad, timeout=60)
    ok("a subscription that starts next month: not due, not raised, not billable yet", fut.get("state") == "starts_later" and fut.get("next_date") == f"{NEXT}-01" and r.status_code == 400 and "starts in" in J(r).get("detail", ""), (fut.get("state"), J(r)))
    usd = J(add(Ad, "QA645 Notion", "QA645 Notion Labs Inc", amount=20, currency="USD", day=1))
    r = requests.post(f"{SUBS}/{usd['sub_id']}/raise", headers=Ad, timeout=90)
    p = (prs(usd["sub_id"]) or [{}])[0]
    ok("a USD subscription: counted in AED on the page, billed in USD at the rate of the day, no UAE VAT", 60 < usd.get("amount_aed", 0) < 90 and r.status_code == 200 and p.get("currency") == "USD" and (p.get("bill") or {}).get("vat_amount") == 0
       and 60 < p.get("est_total", 0) < 90, (usd.get("amount_aed"), p.get("currency"), p.get("est_total")))
    sid = slack["sub_id"]
    r = requests.put(f"{SUBS}/{sid}", json=body("QA645 Slack", "QA645 Slack Technologies LLC", amount=36, day=1), headers=Ad, timeout=60)
    a = J(requests.post(f"{SUBS}/{sid}/state", json={"action": "pause"}, headers=Ad, timeout=60))
    r1 = requests.post(f"{SUBS}/{sid}/raise", headers=Ad, timeout=60)
    b = J(requests.post(f"{SUBS}/{sid}/state", json={"action": "resume"}, headers=Ad, timeout=60))
    r2 = requests.post(f"{SUBS}/{sid}/raise", headers=Ad, timeout=90)
    p = (prs(sid) or [{}])[0]
    ok("paused → no bill; resumed → one tap raises it with the amount as edited (36, not 30)", r.status_code == 200 and a.get("state") == "paused" and r1.status_code == 400 and "paused" in J(r1).get("detail", "") and b.get("state") == "due"
       and r2.status_code == 200 and (p.get("bill") or {}).get("amount_incl_vat") == 36, (a.get("state"), r1.status_code, b.get("state"), r2.status_code))
    e = J(requests.post(f"{SUBS}/{fut['sub_id']}/state", json={"action": "end"}, headers=Ad, timeout=60))
    _d, shown = rows(Ad)
    all_ = {x["sub_id"]: x for x in rows(Ad, ended=True)[0].get("subscriptions") or []}
    r3 = requests.post(f"{SUBS}/{fut['sub_id']}/raise", headers=Ad, timeout=60)
    re_ = J(requests.post(f"{SUBS}/{fut['sub_id']}/state", json={"action": "reopen"}, headers=Ad, timeout=60))
    ok("ended → off the list (still there under 'Show ended'), no bill; it can be re-opened", e.get("state") == "ended" and "QA645 Figma" not in shown and all_.get(fut["sub_id"], {}).get("state") == "ended"
       and r3.status_code == 400 and re_.get("state") == "starts_later", (e.get("state"), r3.status_code, re_.get("state")))
    hist = (db.proc_subscriptions.find_one({"sub_id": sid}) or {}).get("history") or []
    ok("each subscription keeps its own history: added, edited, paused, resumed, bill raised", [x["action"] for x in hist] == ["added", "edited", "paused", "resumed", "bill_raised"]
       and "AED 36.00 a month" in hist[1]["note"] and LABEL in hist[4]["note"], [(x["action"], x["note"]) for x in hist])


def people_part(Ad, St, gpt, canva):
    d, by = rows(St)
    ok("a colleague sees only the subscriptions in their name — and may raise / edit those", set(by) == {"QA645 Canva Pro"} and d.get("can_manage_all") is False and by["QA645 Canva Pro"].get("can_edit"), sorted(by))
    codes = [requests.put(f"{SUBS}/{gpt['sub_id']}", json=body("QA645 ChatGPT Plus", "QA645 OpenAI LLC"), headers=St, timeout=60).status_code,
             requests.post(f"{SUBS}/{gpt['sub_id']}/raise", headers=St, timeout=60).status_code, requests.post(f"{SUBS}/{gpt['sub_id']}/state", json={"action": "end"}, headers=St, timeout=60).status_code,
             run_now(St, dry=True).status_code]
    r1 = add(St, "QA645 Grammarly", "QA645 Grammarly Inc", amount=15, branch="HAMDAN", owner_id="9001")
    r2 = add(St, "QA645 Grammarly", "QA645 Grammarly Inc", amount=15, branch="HO")
    r3 = add(St, "QA645 Grammarly", "QA645 Grammarly Inc", amount=15, branch="HAMDAN")
    ok("…not someone else's (edit / raise / end / the daily check → refused); own subscription only in own name, for own store",
       codes == [403, 403, 403, 403] and r1.status_code == 403 and "someone else's name" in J(r1).get("detail", "") and r2.status_code == 403 and r3.status_code == 200
       and J(r3).get("owner", {}).get("employee_id") == "9011", (codes, r1.status_code, r2.status_code, r3.status_code, J(r3).get("detail")))
    pages = [J(requests.get(f"{PROC}/me", headers=h, timeout=60)).get("pages") or [] for h in (Ad, St)]
    ok("the Subscriptions page is open for everyone with Procurement", all("/subscriptions" in p for p in pages), pages)


def repeat_part(Ad):
    d, _by = rows(Ad)
    t = J(requests.get(f"{PROC}/recurring-bills?all=true", headers=Ad, timeout=60))
    had = any(x.get("template_id") == REPEAT for x in d.get("repeating") or []) and any(x.get("template_id") == REPEAT for x in t.get("templates") or [])
    r = add(Ad, "QA645 Radio spots", "QA645 RADIO SPOT L.L.C", amount=420)
    d, _by = rows(Ad)
    t = J(requests.get(f"{PROC}/recurring-bills?all=true", headers=Ad, timeout=60))
    ok("a bill ticked 'Repeats monthly' is offered on the page; once it is a subscription it leaves that card and its 1st-of-month reminder stops",
       had and r.status_code == 200 and not any(x.get("template_id") == REPEAT for x in d.get("repeating") or []) and not any(x.get("template_id") == REPEAT for x in t.get("templates") or []), (had, r.status_code))


async def main():
    c0, real0 = counters(), real_digest()
    seed()
    try:
        Ad, St = login("9001"), login("9011")   # admin · a manager with Procurement but not in the Procurement / Finance team
        gpt, canva = add_part(Ad, St)
        tap_part(Ad, canva)
        slack = auto_part(Ad, gpt)
        states_part(Ad, slack)
        people_part(Ad, St, gpt, canva)
        repeat_part(Ad)
    finally:
        finish(c0)
    ok("left behind: every QA subscription ended, every QA bill cancelled, the PR and SUB counters put back; nothing real touched",
       real_digest() == real0 and counters() == c0 and not db.proc_subscriptions.count_documents(LIVE_QA) and not db.proc_requisitions.count_documents({"subscription_name": {"$regex": "^QA645"}, "status": {"$ne": "cancelled"}}),
       (counters(), c0))
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if FAILS else 0)
