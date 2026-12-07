"""pt.622 — Name Mismatch List (bill name ≠ HR name, one tap to link) · Target Save Receipt (on the page, no browser pop-up) ·
Missing Target Check (daily note to HR from the 4th: bell + WhatsApp + e-mail).
QA 9001 (Super Admin) / 9011 (manager) / 9013 (staff). NOTHING IS DELETED and no real name is linked: the link code runs
in-process against an in-memory copy of the links, and in the browser the Link request is caught before it reaches the server.
219 SYAM KUMAR's target of this month is saved through the real save and put back; the scheduler is called in-process with a
made-up clock and EVERY send faked — no real person is messaged; the reminder settings end as they were.
Run:  nohup python3 /app/tests/t622_names_receipt_hr_note.py > /tmp/t622.log 2>&1 &   (~5 min; one suite at a time)."""
import asyncio
import json
import re
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import ui617_view_as as u  # noqa: E402
from helpers.salesperson_match import normalize_person_name as norm  # noqa: E402
from routes.salesperson_aliases import ALIAS_COL, ALIAS_EVENTS_COL  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/622_", u.ok
API = BASE + "/api"
START = datetime.now(timezone.utc).isoformat()
NOW = datetime.now(timezone.utc) + timedelta(hours=4)
Y, M, LABEL = NOW.year, NOW.month, NOW.strftime("%B %Y")
SYAM, SYAM_ID = "SYAM KUMAR KANDAMMATTIL SASIKUMAR", "219"
GUESS = ("token_subset", "first_name")
SET, LOG = "missing_target_alert_settings", "missing_target_alert_log"
ALERT = API + "/sales-dashboard/targets/missing-alert"


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": u.PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def mm(h):
    return requests.get(API + "/salesperson-aliases/mismatches", headers=h, timeout=120)


def link(h, name=None):
    return requests.post(API + "/salesperson-aliases/mismatches/link", headers=h, json={"sales_name": name} if name else {}, timeout=180)


class Mem:
    """In-memory stand-in for one collection — only what the link code uses (find all · upsert · insert)."""
    def __init__(self, rows=()):
        self.rows = [dict(r) for r in rows]

    def find(self, *_a, **_k):
        rows = iter([dict(r) for r in self.rows])

        class Cur:
            def __aiter__(self):
                return self

            async def __anext__(self):
                try:
                    return next(rows)
                except StopIteration:
                    raise StopAsyncIteration from None
        return Cur()

    async def update_one(self, flt, upd, upsert=False):
        hit = next((r for r in self.rows if all(r.get(k) == v for k, v in flt.items())), None)
        if hit is None and upsert:
            hit = dict(flt)
            self.rows.append(hit)
        if hit is not None:
            hit.update(upd.get("$set") or {})

    async def insert_one(self, doc):
        self.rows.append(dict(doc))


class MemDb:
    """The real database for everything that is only read; the links and their history live in memory."""
    def __init__(self, real, mem):
        self._real, self._mem = real, mem

    def __getitem__(self, name):
        return self._mem[name] if name in self._mem else self._real[name]

    def __getattr__(self, name):
        return self[name]


def catch_links(base):
    """Browser: the Link request is answered here (never reaches the server); the list then comes without the linked names."""
    linked, posts = [], []

    async def on_link(route):
        body = json.loads(route.request.post_data or "{}")
        posts.append((route.request.method, body))
        done = [r for r in base["rows"] if r["sales_name"] not in linked and (not body.get("sales_name") or r["sales_name"] == body["sales_name"])]
        linked.extend(r["sales_name"] for r in done)
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"success": True, "count": len(done), "linked": [{k: r[k] for k in ("sales_name", "employee_id", "employee_name")} for r in done]}))

    async def on_list(route):
        rows = [r for r in base["rows"] if r["sales_name"] not in linked]
        await route.fulfill(status=200, content_type="application/json", body=json.dumps({**base, "rows": rows, "count": len(rows), "linked": base["linked"] + len(linked)}))
    return linked, posts, on_link, on_list


LINK_URL, LIST_URL = re.compile(r"/api/salesperson-aliases/mismatches/link"), re.compile(r"/api/salesperson-aliases/mismatches(\?.*)?$")


def save(h, rows, by="9001"):
    return requests.post(API + f"/sales-dashboard/targets/employee/bulk?assigned_by={by}", headers=h, json=rows, timeout=120)


def row(**kw):
    return {"employee_name": SYAM, "branch": "KARAMA", "month": M, "year": Y, "target_amount": 0, **kw}


def target():
    return db.employee_sales_targets.find_one({"employee_id": SYAM_ID, "year": Y, "month": M}, {"_id": 0}) or {}


def hr_run(h, eid, dry):
    return requests.post(ALERT + "/hr-run", headers=h, params={"employee_id": eid, "dry_run": str(dry).lower()}, timeout=180)


def put_set(h, eid, body):
    return requests.put(ALERT + "/settings", headers=h, params={"employee_id": eid}, json=body, timeout=60)


# ───────────────────────── 1 · Name Mismatch List ─────────────────────────
def names_part(A, S):
    d0 = mm(A).json()
    rows0 = d0["rows"]
    ok(f"the list: {d0['count']} bill names matched only by a guess · {d0['linked']} differing names are saved links already", d0["count"] == len(rows0) >= 3 and d0["can_link"] is True and d0["linked"] >= 1, d0)
    users = {x["employee_id"]: x for x in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "is_active": 1})}
    bad = [r for r in rows0 if norm(r["sales_name"]) == norm(r["employee_name"]) or r["rule"] not in GUESS or users.get(r["employee_id"], {}).get("is_active") is False
           or users.get(r["employee_id"], {}).get("name") != r["employee_name"] or db[ALIAS_COL].count_documents({"sales_name_norm": norm(r["sales_name"])}) or not r["stores"]]
    ok("every row: an active employee whose HR name differs, matched by part of the name / first name, no saved link yet", not bad, bad[:3])
    last = rows0[-1]
    n_b = len(db.sales_invoices.distinct("invoice_no", {"sales_person": last["sales_name"], "date": {"$gte": d0["since"]}}))
    ok("…with the bills of the last 6 months, most bills first", n_b == last["bills"] >= 1 and [r["bills"] for r in rows0] == sorted((r["bills"] for r in rows0), reverse=True), (n_b, last))
    s = mm(S)
    ok("a staff account gets no Link button and cannot link (403)", s.status_code == 200 and s.json()["can_link"] is False and link(S, last["sales_name"]).status_code == 403 and link(S).status_code == 403
       and db[ALIAS_COL].count_documents({"updated_at": {"$gte": START}}) == 0)

    ok("…an unknown name → 404; nothing is saved", link(A, "QA622 NOBODY").status_code == 404 and db[ALIAS_COL].count_documents({"updated_at": {"$gte": START}}) == 0)
    return d0


async def link_part(d0):
    """The link code itself, in-process: it reads the real bills / staff, but the links and their history are an in-memory copy."""
    from database import db as adb
    from fastapi import HTTPException
    from helpers.salesperson_match import clear_salesperson_match_cache, resolve_salesperson_codes
    from routes import salesperson_aliases as sa
    rows0, total0 = d0["rows"], db[ALIAS_COL].count_documents({})
    links, history = Mem(db[ALIAS_COL].find({}, {"_id": 0})), Mem()
    mem = MemDb(adb, {ALIAS_COL: links, ALIAS_EVENTS_COL: history})
    real, sa.db = sa.db, mem

    async def code(name):
        clear_salesperson_match_cache()
        return (await resolve_salesperson_codes(mem, [name])).get(name) or {}

    async def refused(name):
        try:
            await sa.link_mismatches("9001", name)
        except HTTPException as e:
            return e.status_code
        return 0
    try:
        clear_salesperson_match_cache()
        m0 = await sa.name_mismatches()
        ok("in-process copy: the same list as the server gives", [r["sales_name"] for r in m0["rows"]] == [r["sales_name"] for r in rows0] and m0["linked"] == d0["linked"], (m0["count"], m0["linked"]))
        last = rows0[-1]
        before = await code(last["sales_name"])
        done = await sa.link_mismatches("9001", last["sales_name"])
        doc = next((r for r in links.rows if r.get("sales_name_norm") == norm(last["sales_name"])), {})
        ok("one tap: the bill name is saved as a link to that employee", [r["sales_name"] for r in done] == [last["sales_name"]] and doc.get("employee_id") == last["employee_id"] and doc.get("sales_name") == last["sales_name"]
           and doc.get("employee_name") == last["employee_name"] and str(doc.get("updated_at", "")) >= START, doc)
        ev = history.rows[-1] if history.rows else {}
        ok("…kept in the link history: who linked it and how it was matched", len(history.rows) == 1 and ev.get("action") == "link" and ev.get("actor") == "9001" and ev.get("actor_name") == "QA-ADMIN (TEST)"
           and ev.get("employee_id") == last["employee_id"] and ev.get("confidence") == last["how"], ev)
        after = await code(last["sales_name"])
        ok("…nothing changes for the bills: the same person, now by the saved link instead of a guess", before.get("code") == after.get("code") == last["employee_id"] and before.get("rule") in GUESS and after.get("rule") not in GUESS, (before, after))
        m1 = await sa.name_mismatches()
        ok("…it leaves the list and counts as linked", m1["count"] == d0["count"] - 1 and last["sales_name"] not in [x["sales_name"] for x in m1["rows"]] and m1["linked"] == d0["linked"] + 1, (m1["count"], m1["linked"]))
        ok("…a second tap / a name that is not on the list → 404, nothing more saved", await refused(last["sales_name"]) == 404 and await refused("QA622 NOBODY") == 404 and len(history.rows) == 1)
        done = await sa.link_mismatches("9001")
        m2 = await sa.name_mismatches()
        ok(f"'Link all' saves the other {d0['count'] - 1}", len(done) == d0["count"] - 1 and m2["count"] == 0 and m2["rows"] == [] and m2["linked"] == d0["linked"] + d0["count"] and len(history.rows) == d0["count"], (len(done), m2["count"], m2["linked"]))
        ok("…and with nothing left it saves nothing", await sa.link_mismatches("9001") == [] and len(history.rows) == d0["count"])
        ok("the real links were not touched by any of this", db[ALIAS_COL].count_documents({}) == total0 and db[ALIAS_COL].count_documents({"updated_at": {"$gte": START}}) == 0
           and db[ALIAS_EVENTS_COL].count_documents({"at": {"$gte": START}}) == 0)
    finally:
        sa.db = real
        clear_salesperson_match_cache()


# ───────────────────────── 2 · Target Save Receipt (the save answer) ─────────────────────────
def receipt_part(A, Mg, t0):
    gp0, sc0, sales0 = float(t0.get("gp_target_amount") or 0), float(t0.get("scheme_target_amount") or 0), float(t0.get("target_amount") or 0)
    if gp0:
        save(A, [row(target_amount=sales0, gp_target_amount=0)])
    r = save(A, [row(target_amount=sales0, gp_target_amount=15000)])
    j = r.json()
    sv = (j.get("saved") or [{}])[0]
    ok("the save answers with the receipt: person, store, the GP amount now saved and what it was", r.status_code == 200 and j.get("updated") == 1 and len(j["saved"]) == 1 and sv.get("employee_name") == SYAM
       and sv.get("employee_id") == SYAM_ID and sv.get("branch") == "KARAMA" and sv.get("gp_target_amount") == 15000 and sv.get("gp_was") == 0 and sv.get("gp_sent") is True and sv.get("scheme_sent") is False
       and str(j.get("saved_at", "")).startswith(str(datetime.now(timezone.utc).year)), j)
    ok("…the amount on the receipt is the amount in the database", target().get("gp_target_amount") == 15000.0)
    sv = save(A, [row(target_amount=sales0, gp_target_amount=16500)]).json()["saved"][0]
    ok("a changed target: the receipt carries the new and the old amount", sv["gp_target_amount"] == 16500 and sv["gp_was"] == 15000, sv)
    sv = save(A, [row(target_amount=sales0, scheme_target_amount=sc0 + 2)]).json()["saved"][0]
    ok("a scheme-only save: the scheme target is on the receipt, the GP target is untouched and not shown as saved", sv["scheme_sent"] is True and sv["scheme_target_amount"] == sc0 + 2 and sv["scheme_was"] == sc0
       and sv["gp_sent"] is False and sv["gp_target_amount"] == 16500 and target().get("gp_target_amount") == 16500.0, sv)
    save(A, [row(target_amount=sales0, scheme_target_amount=sc0)])
    r = save(Mg, [row(gp_target_amount=99999)], by="9011")
    j = r.json()
    ok("a row that is refused (another store's manager) is NOT on the receipt", r.status_code == 200 and j.get("saved") == [] and j.get("updated") == 0 and len(j.get("skipped_locked") or []) == 1
       and target().get("gp_target_amount") == 16500.0, j)


# ───────────────────────── 3 · Missing Target Check — daily note to HR ─────────────────────────
def hr_part(A, S, Mg, t0):
    """Runs while 219 SYAM KUMAR has a GP target (16,500) saved by receipt_part."""
    st = requests.get(ALERT + "/status", headers=A, params={"employee_id": "9001"}, timeout=180).json()
    cfg = st["config"]
    ok("settings: the daily note to HR is on, from the 4th, at the reminder hour", cfg.get("hr_daily") is True and cfg.get("hr_from_day") == 4 and 0 <= cfg.get("hour_uae") <= 23, cfg)
    hr = sorted(x["employee_id"] for x in db.users.find({"role": "hr", "is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1}))
    n_log, n_bell = db[LOG].count_documents({"kind": "hr_daily"}), db.notifications.count_documents({"notification_type": "targets_missing_hr"})
    r = hr_run(A, "9001", True)
    d = r.json()
    title = f"{LABEL}: {d.get('staff_missing')} sales staff still have no GP target"
    ok(f"preview: goes to everyone with the HR role ({', '.join(hr)}), with today's text — nothing is sent", r.status_code == 200 and d.get("dry_run") is True and sorted(p["employee_id"] for p in d["to"]) == hr
       and "110" in hr and d["staff_missing"] == st["staff_missing"] > 0 and d["title"] == title and d["text"].startswith(title) and "/director/target-reminder" in d["text"]
       and db[LOG].count_documents({"kind": "hr_daily"}) == n_log and db.notifications.count_documents({"notification_type": "targets_missing_hr"}) == n_bell, {k: v for k, v in d.items() if k != "missing"})
    miss = d["missing"]
    ok("the note lists every store with its people", sum(len(p) for p in miss.values()) == d["staff_missing"] and all(f"• {b} {len(p)} (" in d["text"] for b, p in miss.items()), d["text"][:300])
    ids = [str(p["employee_id"]) for v in miss.values() for p in v if p.get("employee_id")]
    have = [x["employee_id"] for x in db.employee_sales_targets.find({"year": Y, "month": M, "employee_id": {"$in": ids}, "gp_target_amount": {"$gt": 0}}, {"_id": 0, "employee_id": 1})]
    ok("…nobody on it has a GP target this month, and somebody who has one (219) is not on it", not have and SYAM_ID not in ids and len(ids) > 10, have[:5])
    if not float(t0.get("gp_target_amount") or 0):
        save(A, [row(target_amount=float(t0.get("target_amount") or 0), gp_target_amount=0)])
        d0 = hr_run(A, "9001", True).json()
        ok("…once his target is taken away again he is back on the note (one more)", d0["staff_missing"] == d["staff_missing"] + 1 and SYAM_ID in [str(p["employee_id"]) for p in d0["missing"].get("KARAMA", [])], d0["staff_missing"])
        save(A, [row(target_amount=float(t0.get("target_amount") or 0), gp_target_amount=16500)])
    ok("staff / a store manager can neither run nor change it (403)", hr_run(S, "9013", True).status_code == 403 and hr_run(Mg, "9011", False).status_code == 403 and hr_run(S, "9001", True).status_code == 403
       and put_set(S, "9013", {"hr_daily": False}).status_code == 403 and put_set(Mg, "9011", {"hr_from_day": 9}).status_code == 403)
    r = hr_run(A, "9001", False)
    d = r.json()
    bell = db.notifications.find_one({"notification_type": "targets_missing_hr", "recipient_employee_id": "9001"}, {"_id": 0}, sort=[("created_at", -1)]) or {}
    lg = db[LOG].find_one({"kind": "hr_daily", "at": {"$gte": START}}, {"_id": 0}, sort=[("at", -1)]) or {}
    ok("'send now' from a QA account reaches the QA admin's bell only — no WhatsApp, no e-mail, no real person", r.status_code == 200
       and d.get("told") == [{"employee_id": "9001", "name": "QA-ADMIN (TEST)", "inapp": "sent", "whatsapp": None, "email": None}]
       and bell.get("title") == title and db.notifications.count_documents({"notification_type": "targets_missing_hr", "recipient_employee_id": {"$ne": "9001"}}) == 0
       and lg.get("qa") is True and lg.get("by") == "9001" and (db[SET].find_one({"_id": "settings"}) or {}).get("hr_last") is None, (d.get("told"), bell.get("title"), lg.get("qa")))
    st2 = requests.get(ALERT + "/status", headers=A, params={"employee_id": "9001"}, timeout=180).json()
    ok("…and it does not show up as the last Store Director reminder", (st2.get("last_log") or {}).get("kind") != "hr_daily", st2.get("last_log"))
    a, b, c, e = put_set(A, "9001", {"hr_daily": False}), put_set(A, "9001", {"hr_from_day": 0}), put_set(A, "9001", {"hr_from_day": 29}), put_set(A, "9001", {"hr_from_day": 6})
    ok("the switch and the start day can be changed (1–28 only)", a.status_code == 200 and a.json()["hr_daily"] is False and b.status_code == 400 and c.status_code == 400 and e.status_code == 200
       and e.json()["hr_from_day"] == 6 and e.json()["hr_daily"] is False, (a.status_code, b.status_code, c.status_code, e.text[:200]))
    put_set(A, "9001", {"hr_daily": True, "hr_from_day": 4})


async def clock_part():
    """The scheduler's own rules, with a made-up clock and every send faked (the real loop does not run in the preview)."""
    from database import db as adb
    from helpers import notifications
    from routes import email_service, target_gap_ops as g, whatsapp_service
    real = (notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text, g._uae_now, g.target_gaps)
    sent = {"bell": [], "wa": [], "mail": []}   # HR's own sends only — the Store Directors' copies (pt.623) are checked in t623

    async def bell(**kw):
        if kw.get("notification_type") == "targets_missing_hr":
            sent["bell"].append(kw)
        return {}

    async def mail(to, subject, html, **kw):
        if "sales staff still have no GP target" in subject:
            sent["mail"].append((to, subject, html))
        return {"success": True}

    async def wa(mobile, text, **kw):
        if (kw.get("context") or {}).get("kind") == "missing_gp_targets_hr":
            sent["wa"].append((mobile, text, kw.get("context") or {}))
        return {"success": True}

    clock = {}

    def at(day, hour, minute=0):
        clock["now"] = datetime(Y, M, day, hour, minute, tzinfo=timezone.utc)

    def n_sent():
        return (len(sent["bell"]), len(sent["wa"]), len(sent["mail"]))

    try:
        notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text = bell, mail, wa
        g._uae_now = lambda: clock["now"]
        hour = (await g.get_alert_settings())["hour_uae"]
        hr = await g.hr_people(False)
        missing = await g.missing_targets(Y, M)
        n = sum(len(p) for p in missing.values())
        at(3, 23)
        r1 = await g.run_hr_daily_note()
        at(4, hour - 1, 59) if hour else at(3, 23, 59)
        r2 = await g.run_hr_daily_note()
        ok("before the 4th, and on the 4th before the hour: nothing is sent", r1 == {"skipped": True, "reason": "not note time"} == r2 and n_sent() == (0, 0, 0), (r1, r2, n_sent()))
        at(4, hour)
        r = await g.run_hr_daily_note()
        want = (len(hr), len({p["mobile"] for p in hr if p.get("mobile")}), len({p["email"] for p in hr if p.get("email")}))
        ok(f"on the 4th at {hour:02d}:00 UAE: bell + WhatsApp + e-mail to HR ({', '.join(p['employee_id'] for p in hr)})", r.get("staff_missing") == n > 0 and n_sent() == want and want[1] >= 1 and want[2] >= 1
           and [x["employee_id"] for x in r["told"]] == [p["employee_id"] for p in hr] and all(x["inapp"] == "sent" and x["whatsapp"] == "sent" and x["email"] == "sent" for x in r["told"] if x["employee_id"] == "110"), (r.get("told"), n_sent(), want))
        title = f"{LABEL}: {n} sales staff still have no GP target"
        b0, w0, m0 = sent["bell"][0], sent["wa"][0], sent["mail"][0]
        ok("…bell: the title with the count, the stores and names in the message", b0["title"] == title and b0["notification_type"] == "targets_missing_hr" and b0["recipient_employee_id"] == hr[0]["employee_id"]
           and all(f"{s} {len(p)} (" in b0["message"] for s, p in missing.items()), b0)
        ok("…WhatsApp: title, one line per store, what to do and the link to Target Reminder", w0[1].startswith(title) and all(f"• {s} {len(p)} (" in w0[1] for s, p in missing.items()) and "/director/target-reminder" in w0[1]
           and w0[2].get("kind") == "missing_gp_targets_hr" and len(w0[1]) < 4096, w0[1][:300])
        first = next(iter(missing.values()))[0]
        ok("…e-mail: subject with the count, every store and person in the table, a button to the list", m0[1] == "[Nishka One] " + title and "Open the list" in m0[2] and all(f"{s} · {len(p)}" in m0[2] for s, p in missing.items())
           and (first["name"] or "").replace("&", "&amp;") in m0[2], m0[1])
        last = (await adb[SET].find_one({"_id": "settings"}) or {}).get("hr_last") or {}
        ok("…the day is marked done", last.get("date") == f"{Y}-{M:02d}-04" and last.get("staff_missing") == n and last.get("told") == len(hr), last)
        at(4, 23, 50)
        r = await g.run_hr_daily_note()
        ok("the same day again: not sent twice", r == {"skipped": True, "reason": "already done today"} and n_sent() == want, (r, n_sent()))
        at(5, hour, 5)
        r = await g.run_hr_daily_note()
        ok("the next day: sent again (daily while somebody is missing)", r.get("staff_missing") == n and n_sent() == tuple(2 * x for x in want), n_sent())
        await adb[SET].update_one({"_id": "settings"}, {"$set": {"hr_daily": False}})
        at(6, hour)
        r = await g.run_hr_daily_note()
        ok("switched off: nothing is sent", r == {"skipped": True, "reason": "disabled"} and n_sent() == tuple(2 * x for x in want), r)
        await adb[SET].update_one({"_id": "settings"}, {"$set": {"hr_daily": True}})

        async def nobody(y, m):
            return {}, {}
        g.target_gaps = nobody
        r = await g.run_hr_daily_note()
        last = (await adb[SET].find_one({"_id": "settings"}) or {}).get("hr_last") or {}
        logs = await adb[LOG].count_documents({"kind": "hr_daily", "date": f"{Y}-{M:02d}-06", "at": {"$gte": START}})   # this run's rows only
        ok("everybody has a GP target: it stops by itself — nothing is sent, the day is done", r.get("staff_missing") == 0 and r.get("told") == [] and n_sent() == tuple(2 * x for x in want)
           and last.get("date") == f"{Y}-{M:02d}-06" and last.get("staff_missing") == 0 and logs == 0, (r, last, logs))
        g.target_gaps = real[4]
        r = await g.run_hr_daily_note(force=True, requested_by="9001")
        ok("a QA account in the scheduler path: the QA admin's bell only", [x["employee_id"] for x in r["told"]] == ["9001"] and r["told"][0]["whatsapp"] is None and r["told"][0]["email"] is None
           and n_sent() == (2 * want[0] + 1, 2 * want[1], 2 * want[2]), (r.get("told"), n_sent()))
    finally:
        notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text, g._uae_now, g.target_gaps = real


# ───────────────────────── 4 · the screens ─────────────────────────
async def app_part(b, errs, d0):
    said, rows0 = [], d0["rows"]
    ctx = await b.new_context(viewport={"width": 1366, "height": 900})
    linked, posts, on_link, on_list = catch_links(d0)
    await ctx.route(LINK_URL, on_link)
    await ctx.route(LIST_URL, on_list)
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))

    async def on_dialog(d):
        said.append(d.message)
        await d.accept()
    pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill("9001")
    await pg.locator("input").nth(1).fill(u.PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    await pg.goto(BASE + "/director/employee-sales-targets", wait_until="domcontentloaded")
    box = pg.locator(T(f"est-gp-input-{SYAM}")).first
    await box.wait_for(state="attached", timeout=180000)

    # Name Mismatch card
    n = len(rows0)
    await pg.locator(T("name-mismatch-card")).first.wait_for(timeout=120000)
    card = await pg.locator(T("name-mismatch-card")).first.inner_text()
    ok(f"Set Targets page: the card says {n} bill names are matched by a guess, each with a Link button and 'Link all'", f"{n} bill names matched by guess" in (await pg.locator(T("name-mismatch-title")).first.inner_text())
       and await pg.locator(T("name-mismatch-link-0")).count() == 1 and await pg.locator(T("name-mismatch-link-all")).count() == 1 and rows0[0]["sales_name"] in card and rows0[0]["employee_name"] in card
       and f"({rows0[0]['employee_id']})" in card and rows0[0]["how"] in card, card[:400])
    await pg.screenshot(path=SS + "app_card.jpg", quality=40, type="jpeg")
    i = min(n, 5) - 1
    await pg.locator(T(f"name-mismatch-link-{i}")).first.click()
    await pg.locator(T("name-mismatch-note")).first.wait_for(timeout=120000)
    note = await pg.locator(T("name-mismatch-note")).first.inner_text()
    for _ in range(60):
        if f"{n - 1} bill name" in await pg.locator(T("name-mismatch-title")).first.inner_text():
            break
        await pg.wait_for_timeout(500)
    ok("one tap on Link asks the server to link exactly that name; the page says 'Linked: bill name → HR name (id)' and the row is gone", posts == [("POST", {"sales_name": rows0[i]["sales_name"]})]
       and note == f"Linked: {rows0[i]['sales_name']} → {rows0[i]['employee_name']} ({rows0[i]['employee_id']})" and f"{n - 1} bill name" in await pg.locator(T("name-mismatch-title")).first.inner_text()
       and rows0[i]["sales_name"] + " →" not in (await pg.locator(T("name-mismatch-card")).first.inner_text()).replace(note, "") and not said, (posts, note, said))
    await pg.locator(T("name-mismatch-link-all")).first.click()
    for _ in range(60):
        if "Every bill name is linked" in await pg.locator(T("name-mismatch-title")).first.inner_text():
            break
        await pg.wait_for_timeout(500)
    ok(f"'Link all {n - 1}' asks for every name at once; the card says every bill name is linked", posts[-1] == ("POST", {}) and len(posts) == 2 and "Every bill name is linked" in await pg.locator(T("name-mismatch-title")).first.inner_text()
       and (await pg.locator(T("name-mismatch-note")).first.inner_text()) == f"Linked {n - 1} names" and await pg.locator(T("name-mismatch-link-0")).count() == 0, posts)

    # Save receipt
    await box.wait_for(state="attached", timeout=180000)
    await pg.fill(T("est-search"), "SYAM")
    await pg.wait_for_timeout(800)
    await box.fill("15000")
    await pg.locator(T("est-save-btn")).first.click()
    await pg.locator(T("est-receipt")).first.wait_for(timeout=120000)
    rec = await pg.locator(T("est-receipt")).first.inner_text()
    ok("Save → a receipt ON the page: 'Saved — 1 person', the month, the person, 'GP target AED 15,000' and what it was", (await pg.locator(T("est-receipt-title")).first.inner_text()) == "Saved — 1 person"
       and LABEL in (await pg.locator(T("est-receipt-sub")).first.inner_text()) and (await pg.locator(T(f"est-receipt-gp-{SYAM}")).first.inner_text()) == "GP target AED 15,000"
       and SYAM in rec and "KARAMA" in rec and "was AED 16,500" in rec, rec)
    ok("…no browser pop-up", said == [], said)
    await pg.screenshot(path=SS + "receipt.jpg", quality=40, type="jpeg")
    shown = await box.input_value()   # while the receipt is up and the page is still re-reading its numbers
    await pg.locator(T("est-receipt-done")).first.click()
    await pg.wait_for_timeout(300)
    ok("…the box shows 15,000 at once (the old 16,500 never flashes back), Done closes the receipt, the database holds 15,000", shown == "15000" and await pg.locator(T("est-receipt")).count() == 0
       and await box.input_value() == "15000" and target().get("gp_target_amount") == 15000.0, (shown, await box.input_value(), target().get("gp_target_amount")))
    await pg.wait_for_timeout(6000)
    cap = await pg.locator(T(f"est-lastedit-{SYAM}")).first.inner_text()
    ok("…and still 15,000 after the page has re-read its numbers, with 'Set by …' under it", await box.input_value() == "15000" and "Set by" in cap and "QA-ADMIN" in cap, (await box.input_value(), cap))

    # a refused save → a red receipt, the typed amount stays
    async def refuse(route):
        await route.fulfill(status=400, content_type="application/json", body=json.dumps({"detail": "QA622 — the save was refused"}))
    await pg.route("**/api/sales-dashboard/targets/employee/bulk**", refuse)
    await box.fill("17000")
    await pg.locator(T("est-save-btn")).first.click()
    await pg.locator(T("est-receipt")).first.wait_for(timeout=120000)
    rec = await pg.locator(T("est-receipt")).first.inner_text()
    ok("a save that fails: 'Not saved' with the reason on the page (no pop-up), the typed amount stays in the box", (await pg.locator(T("est-receipt-title")).first.inner_text()) == "Not saved"
       and "QA622 — the save was refused" in rec and "Nothing was changed" in rec and said == [] and target().get("gp_target_amount") == 15000.0, (rec, said))
    await pg.screenshot(path=SS + "receipt_error.jpg", quality=40, type="jpeg")
    await pg.locator(T("est-receipt-done")).first.click()
    await pg.unroute("**/api/sales-dashboard/targets/employee/bulk**")
    ok("…and can be saved again", await box.input_value() == "17000")

    # Target Reminder → the daily note to HR
    await pg.goto(BASE + "/director/target-reminder", wait_until="domcontentloaded")
    await pg.locator(T("hr-note-box")).first.wait_for(timeout=180000)
    txt = await pg.locator(T("hr-note-schedule")).first.inner_text()
    ok("Target Reminder: 'Daily note to HR' — every day from the 4th at the hour, bell + WhatsApp + e-mail", "Every day from the 4th at " in txt and ":00 UAE while somebody has no GP target" in txt and "bell, WhatsApp and e-mail" in txt, txt)
    await pg.locator(T("hr-note-preview")).first.click()
    await pg.locator(T("hr-note-preview-text")).first.wait_for(timeout=180000)
    to, body = await pg.locator(T("hr-note-preview-to")).first.inner_text(), await pg.locator(T("hr-note-preview-text")).first.inner_text()
    ok("…'Preview today's note' shows who gets it and the text", "JIJI SAJITHA (110)" in to and f"{LABEL}: " in body and "sales staff still have no GP target" in body and "• KARAMA " in body, (to, body[:200]))
    await pg.locator(T("hr-note-box")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "hr_note.jpg", quality=40, type="jpeg")
    sw = pg.locator(T("hr-note-toggle")).first
    await sw.click(force=True)
    for _ in range(40):
        if "Switched off" in await pg.locator(T("hr-note-schedule")).first.inner_text():
            break
        await pg.wait_for_timeout(500)
    off = (db[SET].find_one({"_id": "settings"}) or {}).get("hr_daily")
    ok("…the switch turns it off", "Switched off" in await pg.locator(T("hr-note-schedule")).first.inner_text() and off is False, off)
    await sw.click(force=True)
    for _ in range(40):
        if "Every day from" in await pg.locator(T("hr-note-schedule")).first.inner_text():
            break
        await pg.wait_for_timeout(500)
    ok("…and on again", (db[SET].find_one({"_id": "settings"}) or {}).get("hr_daily") is True and said == [], said)
    await ctx.close()


async def portal_part(b, errs, d0):
    rows0, n = d0["rows"], d0["count"]
    ctx, pg = await u.portal(b, "9001", errs)
    linked, posts, on_link, on_list = catch_links(d0)
    await ctx.route(LINK_URL, on_link)
    await ctx.route(LIST_URL, on_list)
    await pg.wait_for_timeout(2500)
    await u.go(pg, "salesperson-linking", T("sp-mismatch-card"))
    info = await pg.inner_text(T("sp-mismatch-info"))
    row0 = await pg.inner_text(T("sp-mismatch-row-0"))
    ok(f"portal · Salesperson Linking: 'Bill name differs from the HR name' lists the {n} guessed names with Link + 'Link all'", await pg.locator("[data-testid^='sp-mismatch-row-']").count() == n
       and f"{n} names are matched only by a guess" in info and f"{d0['linked']} differing names are a saved link already" in info and await pg.locator(T("sp-mismatch-link-all")).count() == 1
       and rows0[0]["sales_name"] in row0 and rows0[0]["employee_name"] in row0 and rows0[0]["how"] in row0 and str(rows0[0]["bills"]) in row0, (info, row0))
    await pg.screenshot(path=SS + "portal_list.jpg", quality=40, type="jpeg")
    await pg.click(T("sp-mismatch-link-0"))
    for _ in range(120):
        if await pg.locator("[data-testid^='sp-mismatch-row-']").count() == n - 1 and "Linked:" in await pg.inner_text(T("sp-mismatch-msg")):
            break
        await pg.wait_for_timeout(500)
    ok("…one click on Link asks the server to link exactly that name; the row leaves the list", posts == [("POST", {"sales_name": rows0[0]["sales_name"]})] and await pg.locator("[data-testid^='sp-mismatch-row-']").count() == n - 1
       and (await pg.inner_text(T("sp-mismatch-msg"))) == f"Linked: {rows0[0]['sales_name']} → {rows0[0]['employee_name']} ({rows0[0]['employee_id']})", (posts, await pg.inner_text(T("sp-mismatch-msg"))))
    await pg.click(T("sp-mismatch-link-all"))
    await pg.wait_for_selector(T("sp-mismatch-none"), timeout=120000)
    for _ in range(20):
        if "Linked" in await pg.inner_text(T("sp-mismatch-msg")):
            break
        await pg.wait_for_timeout(500)
    ok(f"…'Link all {n - 1}' asks for every name at once: 'No bill name is matched by a guess'", posts[-1] == ("POST", {}) and len(posts) == 2 and (await pg.inner_text(T("sp-mismatch-msg"))) == f"Linked {n - 1} names"
       and await pg.locator(T("sp-mismatch-link-all")).count() == 0, (posts, await pg.inner_text(T("sp-mismatch-msg"))))
    await pg.screenshot(path=SS + "portal_done.jpg", quality=40, type="jpeg")
    await ctx.close()


async def main():
    errs = []
    A, Mg, S = login("9001"), login("9011"), login("9013")
    set0, t0, links0 = db[SET].find_one({"_id": "settings"}), target(), db[ALIAS_COL].count_documents({})
    try:
        d0 = names_part(A, S)
        await link_part(d0)
        receipt_part(A, Mg, t0)
        hr_part(A, S, Mg, t0)
        await clock_part()
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            for part in (app_part(b, errs, d0), portal_part(b, errs, d0)):
                try:
                    await part
                except Exception as e:  # noqa: BLE001
                    ok("the screen part ran to the end", False, repr(e))
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        save(A, [row(target_amount=float(t0.get("target_amount") or 0), gp_target_amount=float(t0.get("gp_target_amount") or 0), scheme_target_amount=float(t0.get("scheme_target_amount") or 0))])
        if set0:
            db[SET].replace_one({"_id": "settings"}, set0)
        else:   # there were no saved settings before → the fields are cleared again (= the defaults: on, from the 4th)
            db[SET].update_one({"_id": "settings"}, {"$unset": {"hr_last": "", "hr_daily": "", "hr_from_day": "", "updated_by": "", "updated_at": ""}})
        marked = db[LOG].update_many({"kind": "hr_daily", "at": {"$gte": START}, "qa": {"$ne": True}}, {"$set": {"qa": True, "test": "t622"}}).modified_count
        t1 = target()
        ok("clean-up: no link was saved or removed, 219's target and the reminder settings are as before, no real person was messaged", db[ALIAS_COL].count_documents({}) == links0
           and db[ALIAS_COL].count_documents({"updated_at": {"$gte": START}}) == 0 and db[ALIAS_EVENTS_COL].count_documents({"at": {"$gte": START}}) == 0
           and t1.get("gp_target_amount") == float(t0.get("gp_target_amount") or 0) and t1.get("target_amount") == float(t0.get("target_amount") or 0)
           and ((db[SET].find_one({"_id": "settings"}) or {}).get("hr_last") == (set0 or {}).get("hr_last"))
           and db[LOG].count_documents({"kind": "hr_daily", "qa": {"$ne": True}}) == 0 and db.notifications.count_documents({"notification_type": "targets_missing_hr", "recipient_employee_id": {"$ne": "9001"}}) == 0,
           (db[ALIAS_COL].count_documents({}), links0, t1, db[SET].find_one({"_id": "settings"})))
        print(f"cleanup: saved links {db[ALIAS_COL].count_documents({})} (before {links0}) · faked scheduler rows marked QA {marked}", flush=True)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
