"""pt.623 — One-Tap Target (tap a name in Target Reminder → GP target) · Director Copy of the daily note (+ the reasons given,
shown to HR; three more ready reasons) · All Notices On Page (Set Targets) · Mismatch Count Badge (portal menu).
QA 9001 (Super Admin) / 9011 (manager) / 9012 (director, HAMDAN) / 9013 (staff). NOTHING IS DELETED, no real person gets a
reason and no real name is linked: reasons run in-process against an in-memory copy, and in the browser the reason / link
requests are caught before they reach the server. 219 SYAM KUMAR's target of this month is saved through the real save and put
back; the note is sent in-process with a made-up clock and EVERY send faked; the reminder settings end as they were.
Run:  nohup python3 /app/tests/t623_one_tap_director_copy.py > /tmp/t623.log 2>&1 &   (~6 min; one suite at a time)."""
import asyncio
import json
import re
import sys
from datetime import date, datetime, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
import t622_names_receipt_hr_note as t  # noqa: E402

u, db, BASE, T, FAILS, SS, ok = t.u, t.db, t.BASE, t.T, t.FAILS, "/tmp/623_", t.ok
API, ALERT, START, Y, M, LABEL, SYAM, SYAM_ID, SET, LOG = t.API, t.ALERT, t.START, t.Y, t.M, t.LABEL, t.SYAM, t.SYAM_ID, t.SET, t.LOG
REASONS = {"on_annual_leave": "On annual leave", "sick_leave": "Sick / medical leave", "new_joiner": "New joiner", "transferred": "Transferred to another store",
           "not_sales": "Not in a sales role", "resigned": "Resigned", "other": "Other"}
BULK = API + "/sales-dashboard/targets/employee/bulk?assigned_by=9001"
NOTE_DAY = next(d for d in range(4, 20) if date(Y, M, d).weekday() != 0)    # a day the note goes out in full
MONDAY = next(d for d in range(4, 29) if date(Y, M, d).weekday() == 0)      # store heads get nothing on a Monday


def gap_list(h, eid):
    return requests.get(ALERT + "/list", headers=h, params={"employee_id": eid}, timeout=180)


def nice(name):
    return (name or "").strip(" .").title()


# ───────────────────────── 1 · the list behind the note + one-tap save (HTTP) ─────────────────────────
def list_part(A, Mg, D, S, t0):
    r = gap_list(A, "9001")
    d = r.json()
    dry = t.hr_run(A, "9001", True).json()
    ok("the list behind the note: HR / owner see every store, the same people as today's note", r.status_code == 200 and d["scope"] == "all" and d["staff_missing"] == dry["staff_missing"] > 0
       and {x["branch"]: [p["employee_id"] for p in x["missing"]] for x in d["stores"] if x["missing"]} == {b: [p["employee_id"] for p in v] for b, v in dry["missing"].items()}, (d.get("scope"), d.get("staff_missing")))
    ok("…with the seven ready reasons (annual leave, sick / medical, new joiner, transferred, not in sales, resigned, other)", {x["key"]: x["label"] for x in d["reasons"] if x["key"] != "needs_target"} == REASONS, d["reasons"])
    dd = gap_list(D, "9012").json()
    ham = next((x for x in d["stores"] if x["branch"] == "HAMDAN"), {"missing": []})
    ok("a Store Director (QA 9012, HAMDAN) sees only their own store", dd["scope"] == "stores" and [x["branch"] for x in dd["stores"]] == ["HAMDAN"]
       and [p["employee_id"] for p in dd["stores"][0]["missing"]] == [p["employee_id"] for p in ham["missing"]] and dd["staff_missing"] == len(ham["missing"]) > 0, dd.get("scope"))
    ds, dm, other = gap_list(S, "9013").json(), gap_list(Mg, "9011").json(), gap_list(S, "9001")
    ok("staff / a store manager get no list — and not somebody else's by naming them (403)", ds["scope"] == "none" and ds["stores"] == [] and ds["staff_missing"] == 0 and dm["scope"] == "none" and dm["stores"] == []
       and other.status_code == 403, (ds, dm.get("scope"), other.status_code))
    r = requests.post(API + "/sales-dashboard/targets/reminder/tag-reason?tagged_by=9001", headers=A, timeout=60,
                      json={"employee_id": SYAM_ID, "sales_person_name": SYAM, "year": Y, "month": M, "reason": "holiday"})
    ok("a reason that is not on the list is refused (400)", r.status_code == 400 and db.staff_target_reasons.count_documents({"updated_at": {"$gte": START}}) == 0, r.text[:200])
    body = {"sales_person_name": SYAM, "year": Y, "month": M, "reason": "on_annual_leave"}
    r1 = requests.post(API + "/sales-dashboard/targets/reminder/tag-reason?tagged_by=9001", headers=S, timeout=60, json=body)
    r2 = requests.post(API + "/sales-dashboard/targets/reminder/tag-reason?tagged_by=9013", headers=S, timeout=60, json=body)
    r3 = requests.post(API + "/sales-dashboard/targets/reminder/tag-reason?tagged_by=9001", headers=Mg, timeout=60, json={**body, "reason": "holiday"})
    ok("staff cannot give a reason — in their own name or in somebody else's (403, nothing saved); a manager gets as far as the reason check (400)", r1.status_code == 403 and r2.status_code == 403
       and r3.status_code == 400 and db.staff_target_reasons.count_documents({"updated_at": {"$gte": START}}) == 0, (r1.status_code, r1.text[:120], r2.status_code, r3.status_code))

    # one tap: a GP target without a Sales figure keeps the Sales target
    sales0 = float(t0.get("target_amount") or 0)
    t.save(A, [t.row(target_amount=50000, gp_target_amount=0)])
    me = next(p for p in next(x for x in gap_list(A, "9001").json()["stores"] if x["branch"] == "KARAMA")["missing"] if p["employee_id"] == SYAM_ID)
    r = requests.post(BULK, headers=A, timeout=120, json=[{"employee_name": me["sales_person"], "branch": me["branch"], "month": M, "year": Y, "gp_target_amount": 12000}])
    sv, doc = (r.json().get("saved") or [{}])[0], t.target()
    ok("one tap: the GP target is saved with what the list gives for the person — the Sales target (50,000) stays", r.status_code == 200 and sv.get("employee_id") == SYAM_ID and sv.get("gp_target_amount") == 12000
       and sv.get("gp_was") == 0 and doc.get("gp_target_amount") == 12000.0 and doc.get("target_amount") == 50000.0, (r.text[:300], doc))
    d2 = gap_list(A, "9001").json()
    ok("…and the person leaves the list (one fewer)", d2["staff_missing"] == d["staff_missing"] - 1 and SYAM_ID not in [p["employee_id"] for x in d2["stores"] for p in x["missing"]], d2["staff_missing"])
    t.save(A, [t.row(target_amount=sales0, gp_target_amount=0)])
    return d


# ───────────────────────── 2 · reasons — in-process, in-memory (no real person gets a reason) ─────────────────────────
async def reasons_part(d0):
    from database import db as adb
    from fastapi import HTTPException
    from routes import target_gap_ops as g
    from routes.sales_dashboard import targets as tg
    n_real = db.staff_target_reasons.count_documents({})
    mem = t.Mem(db.staff_target_reasons.find({"year": Y, "month": M}, {"_id": 0}))
    n_mem = len(mem.rows)
    real = (g.db, tg.db)
    g.db = tg.db = t.MemDb(adb, {"staff_target_reasons": mem})
    try:
        m0, r0 = await g.target_gaps(Y, M)
        n0 = sum(len(v) for v in m0.values())
        ok("in-process copy: the same people as the server's list", n0 == d0["staff_missing"] and sum(len(v) for v in r0.values()) == d0["staff_reasoned"], (n0, d0["staff_missing"]))
        p = m0["KARAMA"][0]
        key = {"employee_id": p["employee_id"], "sales_person_name": p["name"], "year": Y, "month": M}
        res = await tg.tag_target_reason({**key, "reason": "sick_leave", "note": "back on the 15th"}, tagged_by="9001")
        m1, r1 = await g.target_gaps(Y, M)
        got = next((x for x in r1.get("KARAMA", []) if x["employee_id"] == p["employee_id"]), {})
        ok("a reason given (Sick / medical leave + note): the person leaves the missing list and is kept under 'reason given' with who gave it", res == {"success": True, "reason": "sick_leave", "reason_label": "Sick / medical leave"}
           and sum(len(v) for v in m1.values()) == n0 - 1 and p["employee_id"] not in [x["employee_id"] for x in m1["KARAMA"]]
           and got.get("reason_label") == "Sick / medical leave" and got.get("note") == "back on the 15th" and got.get("by") == "QA-ADMIN (TEST)", got)
        line = f"• KARAMA: {nice(p['name'])} — Sick / medical leave (back on the 15th)"
        tx = g.note_texts(Y, M, m1, r1, no_director=["QA STORE"])
        ok("HR's note: 'Reason given — no target expected (1)' with the person, the reason and the note", tx["title"] == f"{LABEL}: {n0 - 1} sales staff still have no GP target"
           and "Reason given — no target expected (1):\n" + line in tx["wa"] and "Reason given: 1" in tx["message"] and "Reason given — no target expected (1)" in tx["html"]
           and "Sick / medical leave — back on the 15th" in tx["html"] and "QA-ADMIN (TEST)" in tx["html"] and nice(p["name"]) not in tx["wa"].split("Reason given")[0], tx["wa"][-500:])
        ok("…and which stores have no Store Director named", "No Store Director is named for QA STORE — nobody at the store was told." in tx["wa"] and "No Store Director is named for QA STORE" in tx["html"])
        other = next(b for b in m1 if b != "KARAMA")
        dx = g.note_texts(Y, M, {"KARAMA": m1["KARAMA"]}, {"KARAMA": r1["KARAMA"]}, first="Shinoj")
        ok("a Store Director's copy: 'Hi <name>', only their own store, the reasons of their store, the link to Target Reminder", dx["title"] == f"{LABEL}: {len(m1['KARAMA'])} of your staff still have no GP target"
           and dx["wa"].startswith(f"Hi Shinoj. {dx['title']}\n• KARAMA {len(m1['KARAMA'])} (") and f"• {other} " not in dx["wa"] and line in dx["wa"] and dx["wa"].rstrip().endswith("/director/target-reminder")
           and "No Store Director" not in dx["wa"] and dx["subject"] == "[Nishka One] " + dx["title"] and "Hi Shinoj. " in dx["html"], dx["wa"][:300])
        q = m1["KARAMA"][0]
        ok("…in the e-mail every name is a link that opens that person's box (…/director/target-reminder?set=<id>)", f"/director/target-reminder?set={q['employee_id']}'" in dx["html"]
           and f"/director/target-reminder?set={m1[other][0]['employee_id']}'" not in dx["html"] and f"?set={m1[other][0]['employee_id']}'" in tx["html"])
        seen = []
        for k, label in REASONS.items():
            res = await tg.tag_target_reason({**key, "reason": k, "note": ""}, tagged_by="9001")
            now = next((x for x in (await g.target_gaps(Y, M))[1].get("KARAMA", []) if x["employee_id"] == p["employee_id"]), {})
            seen.append(res.get("reason_label") == label and now.get("reason") == k and now.get("reason_label") == label)
        ok("each of the seven reasons can be given", all(seen) and len(seen) == 7, seen)

        class Req:   # the request of a signed-in person, as the session middleware leaves it
            def __init__(self, eid):
                self.state = type("S", (), {"auth_user": db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "role": 1, "is_admin": 1, "name": 1})})()
        await tg.tag_target_reason({**key, "reason": "new_joiner"}, request=Req("9012"), tagged_by="9001")
        row = next((x for x in mem.rows if x.get("employee_id") == p["employee_id"]), {})
        try:
            await tg.tag_target_reason({**key, "reason": "resigned"}, request=Req("9013"), tagged_by="9001")
            code = 0
        except HTTPException as e:
            code = e.status_code
        ok("the reason is recorded under the signed-in person (9012), not the id named in the address (9001); staff are refused (403) and change nothing",
           row.get("tagged_by") == "9012" and row.get("tagged_by_name") == db.users.find_one({"employee_id": "9012"})["name"] and row.get("reason") == "new_joiner" and code == 403, (row, code))
        try:
            await tg.tag_target_reason({**key, "reason": "holiday"}, tagged_by="9001")
            code = 0
        except HTTPException as e:
            code = e.status_code
        res = await tg.tag_target_reason({**key, "reason": "needs_target"}, tagged_by="9001")
        m2, r2 = await g.target_gaps(Y, M)
        row = next((x for x in mem.rows if x.get("employee_id") == p["employee_id"]), {})
        ok("the reason taken back ('Needs target'): the person is on the missing list again; the row is kept, not removed", code == 400 and res == {"success": True, "cleared": True}
           and sum(len(v) for v in m2.values()) == n0 and len(mem.rows) == n_mem + 1 and row.get("reason") == "needs_target" and row.get("tagged_by") == "9001", row)
        ok("no real reason was written or removed by any of this", db.staff_target_reasons.count_documents({}) == n_real and db.staff_target_reasons.count_documents({"updated_at": {"$gte": START}}) == 0)
    finally:
        g.db, tg.db = real


# ───────────────────────── 3 · Director Copy — made-up clock, every send faked ─────────────────────────
async def director_part(A):
    from database import db as adb
    from helpers import notifications, store_head_hold
    from routes import email_service, target_gap_ops as g, whatsapp_service
    from routes.sales_dashboard import targets as tg
    real = (notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text, g._uae_now)
    sent = {"bell": [], "wa": [], "mail": []}

    async def bell(**kw):
        sent["bell"].append(kw)
        return {}

    async def mail(to, subject, html, **kw):
        sent["mail"].append((to, subject, html))
        return {"success": True}

    async def wa(mobile, text, **kw):
        sent["wa"].append((mobile, text, kw.get("context") or {}))
        return {"success": True}
    clock = {}
    try:
        notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text = bell, mail, wa
        g._uae_now = lambda: clock["now"]
        hour = (await g.get_alert_settings())["hour_uae"]
        missing, reasoned = await g.target_gaps(Y, M)
        hr = [p["employee_id"] for p in await g.hr_people(False)]
        want = {}   # {director: {store: n}} — worked out here: Store Directors of the stores with somebody missing; active, real, not HR
        for b, ids in (await tg.directors_by_branch()).items():
            for d in ids:
                usr = db.users.find_one({"employee_id": d}, {"_id": 0, "is_active": 1, "is_test_account": 1, "employment_status": 1, "name": 1}) or {}
                if b in missing and usr.get("is_active") is not False and not usr.get("is_test_account") and usr.get("employment_status") not in ("RESIGNED", "TERMINATED") and d not in hr:
                    want.setdefault(d, {})[b] = len(missing[b])
        no_dir = [b for b in missing if not any(b in v for v in want.values())]
        clock["now"] = datetime(Y, M, NOTE_DAY, hour, 0, tzinfo=timezone.utc)
        r = await g.run_hr_daily_note()
        told = {x["employee_id"]: x for x in r.get("directors_told") or []}
        ok(f"the daily note also goes to each Store Director ({', '.join(sorted(want))}) — own store(s) only", len(want) >= 3 and {k: v["stores"] for k, v in told.items()} == want
           and all(v["inapp"] == "sent" and v["whatsapp"] in ("sent", None) and v["email"] in ("sent", None) for v in told.values()) and "9012" not in told, ({k: v["stores"] for k, v in told.items()}, want))
        bad = []
        for d, stores in want.items():
            n = sum(stores.values())
            first = nice(db.users.find_one({"employee_id": d})["name"]).split()[0]
            title = f"{LABEL}: {n} of your staff still have no GP target"
            b = [x for x in sent["bell"] if x["recipient_employee_id"] == d]
            w = [x for x in sent["wa"] if x[2].get("employee_id") == d]
            m = [x for x in sent["mail"] if x[1] == "[Nishka One] " + title and f"Hi {first}. " in x[2]]
            others = [s for s in missing if s not in stores]
            if not (len(b) == 1 and b[0]["title"] == title and b[0]["notification_type"] == "targets_missing_dir" and b[0]["reference_type"] == "targets"
                    and len(w) == (1 if told[d]["whatsapp"] else 0) and len(m) >= (1 if told[d]["email"] else 0)
                    and all(x[1].startswith(f"Hi {first}. {title}\n") and all(f"• {s} {c} (" in x[1] for s, c in stores.items()) and not any(f"• {s} " in x[1] for s in others)
                            and "/director/target-reminder" in x[1] and x[2].get("kind") == "missing_gp_targets_dir" for x in w)
                    and all(all(f"{s} · {c}" in x[2] for s, c in stores.items()) and not any(f">{s} · " in x[2] for s in others) for x in m)):
                bad.append((d, len(b), len(w), len(m), (w or [[0, ""]])[0][1][:160]))
        ok("…each one: bell + WhatsApp + e-mail — 'Hi <first name>', '<N> of your staff', only their store(s), the link to Target Reminder", not bad and any(v["whatsapp"] == "sent" for v in told.values())
           and any(v["email"] == "sent" for v in told.values()), bad[:2])
        hw = next(x for x in sent["wa"] if x[2].get("kind") == "missing_gp_targets_hr")
        ok("HR still gets every store" + (f", and is told that {', '.join(no_dir)} has no Store Director named" if no_dir else ""), r["no_director"] == no_dir and all(f"• {s} {len(p)} (" in hw[1] for s, p in missing.items())
           and (not no_dir or f"No Store Director is named for {', '.join(no_dir)}" in hw[1]) and [x["employee_id"] for x in r["told"]] == hr, (r["no_director"], no_dir))
        last = (await adb[SET].find_one({"_id": "settings"}) or {}).get("hr_last") or {}
        ok("…the day's record counts HR and the Store Directors", last.get("told") == len(hr) and last.get("directors") == len(want), last)
        n1 = (len(sent["bell"]), len(sent["wa"]), len(sent["mail"]))
        r = await g.run_hr_daily_note()
        ok("the same day again: nobody gets it twice", r == {"skipped": True, "reason": "already done today"} and (len(sent["bell"]), len(sent["wa"]), len(sent["mail"])) == n1, r)
        clock["now"] = datetime(Y, M, MONDAY, hour, 0, tzinfo=timezone.utc)
        w0, m0 = len(sent["wa"]), len(sent["mail"])
        r = await g.run_hr_daily_note()
        ok(f"a Monday ({MONDAY:02d}/{M:02d}; store heads get nothing on Mondays): Store Directors get the bell only, HR the full note", await store_head_hold.enabled() and len(r["directors_told"]) == len(want)
           and all(x["inapp"] == "sent" and x["whatsapp"] is None and x["email"] is None for x in r["directors_told"]) and all(x["whatsapp"] == "sent" for x in r["told"] if x["employee_id"] == "110")
           and len(sent["wa"]) - w0 == len([x for x in r["told"] if x["whatsapp"]]) and len(sent["mail"]) - m0 == len([x for x in r["told"] if x["email"]]), r.get("directors_told"))
        b1, w1, m1 = len(sent["bell"]), len(sent["wa"]), len(sent["mail"])
        r = await g.run_hr_daily_note(force=True, requested_by="9001")
        qd = r.get("directors_told") or []
        ok("a QA account: only QA bells — the QA admin (as HR) and the QA director 9012 (own store HAMDAN); no WhatsApp, no e-mail", [x["employee_id"] for x in r["told"]] == ["9001"]
           and [x["employee_id"] for x in qd] == ["9012"] and qd[0]["stores"] == {"HAMDAN": len(missing["HAMDAN"])} and qd[0]["whatsapp"] is None and qd[0]["email"] is None
           and len(sent["bell"]) - b1 == 2 and len(sent["wa"]) == w1 and len(sent["mail"]) == m1, (r.get("told"), qd))
        # the Duty Roster spells two stores differently ('AL QUOZ', 'MEENABAZAR') from the sales roster ('QUOZ', 'MEENA BAZAR')
        real_dbb = tg.directors_by_branch

        async def spelt(*_a):
            return {"AL QUOZ": ["9012"], "MEENABAZAR": ["9012"], "KARAMA": []}
        tg.directors_by_branch = spelt
        try:
            per = await g._director_stores(missing, True)
        finally:
            tg.directors_by_branch = real_dbb
        ok("a Store Director named in the Duty Roster under 'AL QUOZ' / 'MEENABAZAR' gets the people of QUOZ / MEENA BAZAR (one store, two spellings)", "QUOZ" in missing and "MEENA BAZAR" in missing
           and {k: [p["employee_id"] for p in v] for k, v in per.get("9012", {}).items()} == {b: [p["employee_id"] for p in missing[b]] for b in ("MEENA BAZAR", "QUOZ")} and list(per) == ["9012"], {k: list(v) for k, v in per.items()})
    finally:
        notifications.create_notification, email_service.send_email, whatsapp_service.send_whatsapp_text, g._uae_now = real


def http_note_part(A):
    d = t.hr_run(A, "9001", True).json()
    dirs = d.get("directors") or []
    ok("'Preview today's note' also lists the Store Directors with their stores and the text each would get (QA accounts are not on it)", len(dirs) >= 3 and "9012" not in [x["employee_id"] for x in dirs]
       and all(x["text"].startswith("Hi ") and sum(x["stores"].values()) > 0 and "of your staff still have no GP target" in x["text"] for x in dirs) and "reasoned" in d and "no_director" in d, [x["employee_id"] for x in dirs])
    r = t.hr_run(A, "9001", False).json()
    ok("'send now' from a QA account over HTTP: bells of QA accounts only (9001, director 9012) — no real director, no WhatsApp, no e-mail", [x["employee_id"] for x in r["told"]] == ["9001"]
       and [(x["employee_id"], x["whatsapp"], x["email"]) for x in r["directors_told"]] == [("9012", None, None)]
       and db.notifications.count_documents({"notification_type": "targets_missing_dir", "recipient_employee_id": {"$ne": "9012"}}) == 0
       and db.notifications.count_documents({"notification_type": "targets_missing_hr", "recipient_employee_id": {"$ne": "9001"}}) == 0, r)


# ───────────────────────── 4 · the screens ─────────────────────────
async def sign_in(b, eid, errs, said, w=1366, h=900):
    ctx = await b.new_context(viewport={"width": w, "height": h})
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))

    async def on_dialog(d):
        said.append(d.message)
        await d.accept()
    pg.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    await pg.goto(BASE + "/", wait_until="domcontentloaded")
    await pg.wait_for_selector("input", timeout=120000)
    await pg.locator("input").nth(0).fill(eid)
    await pg.locator("input").nth(1).fill(u.PW)
    await pg.keyboard.press("Enter")
    await pg.locator(T("chat-home-btn")).first.wait_for(timeout=120000)
    return ctx, pg


async def txt(pg, tid):
    return (await pg.locator(T(tid)).first.inner_text()).strip()


async def reminder_part(b, errs, A, d0):
    said = []
    ctx, pg = await sign_in(b, "9001", errs, said)
    n = d0["staff_missing"]
    karama = next(x for x in d0["stores"] if x["branch"] == "KARAMA")
    await pg.goto(BASE + "/director/target-reminder", wait_until="domcontentloaded")
    await pg.locator(T("mt-list")).first.wait_for(timeout=180000)
    ok(f"Target Reminder (HR / owner): the note's list — {n} with no GP target, every store, each name tappable", await txt(pg, "mt-count") == str(n) and "every store" in await txt(pg, "mt-summary")
       and await pg.locator("[data-testid^='mt-store-']").count() == len(d0["stores"]) and f"KARAMA · {len(karama['missing'])} need a target" in await txt(pg, "mt-store-KARAMA")
       and await pg.locator("[data-testid^='mt-name-']").count() == n + d0["staff_reasoned"] and await pg.locator(T("reminder-all-set")).count() == 0 and await pg.locator(T("reminder-summary")).count() == 0,
       (await txt(pg, "mt-count"), await pg.locator("[data-testid^='mt-name-']").count()))
    await pg.locator(T(f"mt-name-{SYAM_ID}")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "list.jpg", quality=40, type="jpeg")
    await pg.locator(T(f"mt-name-{SYAM_ID}")).first.click()
    await pg.locator(T("mt-set-box")).first.wait_for(timeout=30000)
    title = await txt(pg, "mt-set-title")
    await pg.locator(T("mt-save")).first.click()
    await pg.locator(T("mt-error")).first.wait_for(timeout=15000)
    ok("a tap on a name opens 'GP target — <name>'; saving without an amount is refused on the spot", title == f"GP target — {SYAM}" and await txt(pg, "mt-error") == "Type an amount above 0." and t.target().get("gp_target_amount") == 0.0, title)
    await pg.locator(T("mt-amount")).first.fill("12000")
    ok("…typing an amount clears the message", await pg.locator(T("mt-error")).count() == 0)
    await pg.screenshot(path=SS + "set_box.jpg", quality=40, type="jpeg")
    await pg.locator(T("mt-save")).first.click()
    await pg.locator(T("est-receipt")).first.wait_for(timeout=120000)
    rec = await txt(pg, "est-receipt")
    ok("type 12,000 → Save target → the receipt on the page: 'Saved — 1 person', 'GP target AED 12,000', the month", await txt(pg, "est-receipt-title") == "Saved — 1 person" and await txt(pg, f"est-receipt-gp-{SYAM}") == "GP target AED 12,000"
       and LABEL in await txt(pg, "est-receipt-sub") and "KARAMA" in rec and t.target().get("gp_target_amount") == 12000.0 and said == [], (rec, said))
    await pg.screenshot(path=SS + "saved.jpg", quality=40, type="jpeg")
    await pg.locator(T("est-receipt-done")).first.click()
    for _ in range(80):
        if await pg.locator(T(f"mt-row-{SYAM_ID}")).count() == 0 and await txt(pg, "mt-count") == str(n - 1):
            break
        await pg.wait_for_timeout(500)
    ok("…and the person is off the list (one fewer)", await pg.locator(T(f"mt-row-{SYAM_ID}")).count() == 0 and await txt(pg, "mt-count") == str(n - 1), await txt(pg, "mt-count"))
    requests.post(BULK, headers=A, timeout=120, json=[{"employee_name": SYAM, "branch": "KARAMA", "month": M, "year": Y, "gp_target_amount": 0}])

    # a name tapped in the e-mail
    await pg.goto(BASE + f"/director/target-reminder?set={SYAM_ID}", wait_until="domcontentloaded")
    await pg.locator(T("mt-set-box")).first.wait_for(timeout=180000)
    ok("a name tapped in the e-mail (…?set=<id>) opens that person's box straight away", await txt(pg, "mt-set-title") == f"GP target — {SYAM}")
    await pg.locator(T("mt-cancel")).first.click()

    # give a reason — the request is caught here (no real person gets a reason); the list then comes back with the reason
    p, posts, state = karama["missing"][0], [], {"done": False}

    async def on_tag(route):
        posts.append((route.request.method, route.request.url.split("?")[1], json.loads(route.request.post_data or "{}")))
        state["done"] = True
        await route.fulfill(status=200, content_type="application/json", body=json.dumps({"success": True, "reason": "sick_leave", "reason_label": "Sick / medical leave"}))

    async def on_list(route):
        d = json.loads(json.dumps(d0))
        if state["done"]:
            st = next(x for x in d["stores"] if x["branch"] == "KARAMA")
            st["missing"] = [x for x in st["missing"] if x["employee_id"] != p["employee_id"]]
            st["reasoned"] = [{**p, "reason": "sick_leave", "reason_label": "Sick / medical leave", "note": "back on the 15th", "by": "QA-ADMIN (TEST)"}]
            d.update(staff_missing=d0["staff_missing"] - 1, staff_reasoned=d0["staff_reasoned"] + 1)
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(d))
    await ctx.route(re.compile(r"/api/sales-dashboard/targets/reminder/tag-reason"), on_tag)
    await ctx.route(re.compile(r"/api/sales-dashboard/targets/missing-alert/list"), on_list)
    await pg.goto(BASE + "/director/target-reminder", wait_until="domcontentloaded")
    await pg.locator(T(f"mt-reason-{p['employee_id']}")).first.wait_for(timeout=180000)
    await pg.locator(T(f"mt-reason-{p['employee_id']}")).first.click()
    await pg.locator(T("reminder-reason-modal")).first.wait_for(timeout=30000)
    opts = [k for k in list(REASONS) + ["needs_target"] if await pg.locator(T(f"reminder-reason-opt-{k}")).count() == 1]
    await pg.locator(T("reminder-reason-note")).first.fill("back on the 15th")
    await pg.screenshot(path=SS + "reasons.jpg", quality=40, type="jpeg")
    await pg.locator(T("reminder-reason-opt-sick_leave")).first.click()
    await pg.locator(T(f"mt-reasoned-{p['employee_id']}")).first.wait_for(timeout=120000)
    row = await txt(pg, f"mt-reasoned-{p['employee_id']}")
    ok("'Give reason' offers the seven reasons; picking 'Sick / medical leave' with a note sends exactly that for the person", len(opts) == 8 and len(posts) == 1 and posts[0][0] == "POST" and "tagged_by=9001" in posts[0][1]
       and posts[0][2] == {"employee_id": p["employee_id"], "sales_person_name": p["name"], "year": Y, "month": M, "reason": "sick_leave", "note": "back on the 15th"}, (opts, posts))
    ok("…the person moves under 'reason given' with the reason, the note and who gave it; the count drops", "Sick / medical leave — back on the 15th · by QA-ADMIN (TEST)" in row and "Change reason" in row
       and await txt(pg, "mt-reasoned-count") == "1 reason given" and await txt(pg, "mt-count") == str(n - 1) and await pg.locator(T(f"mt-row-{p['employee_id']}")).count() == 0, row)
    await pg.screenshot(path=SS + "reason_given.jpg", quality=40, type="jpeg")
    await ctx.unroute(re.compile(r"/api/sales-dashboard/targets/reminder/tag-reason"))
    await ctx.unroute(re.compile(r"/api/sales-dashboard/targets/missing-alert/list"))

    # the bell opens the list
    nid = (db.notifications.find_one({"notification_type": "targets_missing_hr", "recipient_employee_id": "9001"}, {"_id": 0, "notification_id": 1}, sort=[("created_at", -1)]) or {}).get("notification_id")
    await pg.goto(BASE + "/notifications", wait_until="domcontentloaded")
    await pg.locator(T(f"notification-{nid}")).first.wait_for(timeout=120000)
    await pg.locator(T(f"notification-{nid}")).first.click()
    await pg.wait_for_url(re.compile(r"/director/target-reminder"), timeout=60000)
    await pg.locator(T("mt-list")).first.wait_for(timeout=180000)
    ok("a tap on the bell's note opens Target Reminder with the list", "/director/target-reminder" in pg.url and said == [], pg.url)
    await ctx.close()

    # a Store Director: own store only
    ctx, pg = await sign_in(b, "9012", errs, said, 390, 844)
    await pg.goto(BASE + "/director/target-reminder", wait_until="domcontentloaded")
    await pg.locator(T("mt-list")).first.wait_for(timeout=180000)
    ham = next(x for x in d0["stores"] if x["branch"] == "HAMDAN")
    ok("a Store Director (QA 9012) opens the same screen with only HAMDAN's people", await pg.locator("[data-testid^='mt-store-']").count() == 1 and await pg.locator(T("mt-store-HAMDAN")).count() == 1
       and await txt(pg, "mt-count") == str(len(ham["missing"])) and "every store" not in await txt(pg, "mt-summary") and await pg.locator("[data-testid^='mt-name-']").count() == len(ham["missing"]) + len(ham["reasoned"]),
       await txt(pg, "mt-summary"))
    await pg.screenshot(path=SS + "director.jpg", quality=40, type="jpeg")
    await ctx.close()
    ctx, pg = await sign_in(b, "9013", errs, said, 390, 844)
    await pg.goto(BASE + "/director/target-reminder", wait_until="domcontentloaded")
    await pg.locator(T("reminder-summary")).first.wait_for(timeout=180000)
    ok("staff (9013): no list of other people — the screen is as before", await pg.locator(T("mt-list")).count() == 0 and await pg.locator("[data-testid^='mt-name-']").count() == 0)
    await ctx.close()


async def notices_part(b, errs):
    said = []
    ctx, pg = await sign_in(b, "9001", errs, said)
    await pg.goto(BASE + "/director/employee-sales-targets", wait_until="domcontentloaded")
    await pg.locator(T(f"est-gp-input-{SYAM}")).first.wait_for(state="attached", timeout=180000)
    await pg.wait_for_timeout(2500)
    seen = []
    for tid in ("scheme-bulk-suggest-fab", "bulk-suggest-fab", "est-apply-all-btn"):   # all three only fill the boxes — nothing is saved
        if await pg.locator(T(tid)).count() == 0:
            seen.append((tid, "button not on the page", "", ""))
            continue
        await pg.locator(T(tid)).first.click(force=True)
        try:
            await pg.locator(T("est-receipt")).first.wait_for(timeout=20000)
            seen.append((tid, await txt(pg, "est-receipt-title"), await txt(pg, "est-receipt-message") if await pg.locator(T("est-receipt-message")).count() else "", await txt(pg, "est-receipt-done")))
            if tid == "bulk-suggest-fab":
                await pg.screenshot(path=SS + "notice.jpg", quality=40, type="jpeg")
            await pg.locator(T("est-receipt-done")).first.click()
            await pg.wait_for_timeout(600)
        except Exception as e:  # noqa: BLE001
            seen.append((tid, "NO NOTICE ON THE PAGE", repr(e)[:80], ""))
    by = {x[0]: x for x in seen}
    ok("Set Targets · 'Schemes — auto-fill': the notice is on the page ('Scheme targets suggested …'), no browser pop-up", by["scheme-bulk-suggest-fab"][1] == "Scheme targets suggested" and "Filled " in by["scheme-bulk-suggest-fab"][2] and said == [], (seen, said))
    ok("…'Auto-fill' (smart suggestions): 'Auto-filled Suggestions' with what was filled, on the page", by["bulk-suggest-fab"][1] == "Auto-filled Suggestions" and "GP target" in by["bulk-suggest-fab"][2]
       and "Tap Save Targets to commit." in by["bulk-suggest-fab"][2] and by["bulk-suggest-fab"][3] == "Done", by["bulk-suggest-fab"])
    ok("…'Apply All': 'Auto-Filled' / 'Already Filled' on the page", by["est-apply-all-btn"][1] in ("Auto-Filled", "Already Filled") and by["est-apply-all-btn"][2] != "", by["est-apply-all-btn"])
    src = open("/app/frontend/app/director/employee-sales-targets.tsx").read()
    ok("…no notice or question of this page can open a browser pop-up any more (Assigned, Copied, Error … use the same box)", "window.alert" not in src and "window.confirm" not in src
       and "Alert.alert" not in src and src.count("notify(") >= 12 and said == [], said)
    await ctx.close()   # the filled boxes were never saved


async def asks_part(b, errs):
    """'Copy last mo.' and 'Claim' ask on the page; the copy / assign requests are caught here — nothing is copied, nobody is assigned."""
    said, posts = [], []
    ctx, pg = await sign_in(b, "9001", errs, said)
    who = "QA UNASSIGNED (TEST)"

    async def on_uns(route):
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"count": 1, "can_assign": True, "salespeople": [{"name": who, "branch": "HAMDAN", "designation": "TRAINEE-SALES", "employee_id": "9013"}]}))

    async def on_copy(route):
        posts.append(("copy", route.request.url.split("?")[1], None))
        await route.fulfill(status=200, content_type="application/json", body=json.dumps({"copied": 3, "message": "Copied 3 target(s) from last month."}))

    async def on_assign(route):
        posts.append(("assign", route.request.url.split("?")[1], json.loads(route.request.post_data or "{}")))
        await route.fulfill(status=200, content_type="application/json", body=json.dumps({"modified": 1}))
    await ctx.route(re.compile(r"/api/sales-dashboard/targets/unassigned-salespeople"), on_uns)
    await ctx.route(re.compile(r"/api/sales-dashboard/targets/copy-previous"), on_copy)
    await ctx.route(re.compile(r"/api/sales-dashboard/targets/assign-director"), on_assign)
    await pg.goto(BASE + "/director/employee-sales-targets", wait_until="domcontentloaded")
    await pg.locator(T(f"est-gp-input-{SYAM}")).first.wait_for(state="attached", timeout=180000)
    await pg.wait_for_timeout(2500)
    pm, py = (M - 1, Y) if M > 1 else (12, Y - 1)

    await pg.locator(T("est-copy-last-month-btn")).first.click(force=True)
    await pg.locator(T("est-ask-yes")).first.wait_for(timeout=20000)
    q = (await txt(pg, "est-receipt-title"), await txt(pg, "est-receipt-message"), await txt(pg, "est-ask-yes"), await txt(pg, "est-ask-cancel"))
    await pg.screenshot(path=SS + "ask_copy.jpg", quality=40, type="jpeg")
    await pg.locator(T("est-ask-cancel")).first.click()
    await pg.wait_for_timeout(1200)
    ok("'Copy last mo.' asks on the page ('Copy 11/2026 targets into 12/2026 …?' · Cancel / Copy targets); Cancel copies nothing", q[0].startswith(f"Copy {pm:02d}/{py} targets into {M:02d}/{Y}") and q[0].endswith("?")
       and "existing targets are left untouched" in q[1] and q[2:] == ("Copy targets", "Cancel") and posts == [] and await pg.locator(T("est-receipt")).count() == 0 and said == [], (q, posts, said))
    await pg.locator(T("est-copy-last-month-btn")).first.click(force=True)
    await pg.locator(T("est-ask-yes")).first.click()
    await pg.locator(T("est-receipt-done")).first.wait_for(timeout=180000)
    ok("…'Copy targets' → the copy is sent once for the month and 'Copied' with the result shows on the page", await txt(pg, "est-receipt-title") == "Copied" and await txt(pg, "est-receipt-message") == "Copied 3 target(s) from last month."
       and len(posts) == 1 and posts[0][0] == "copy" and f"year={Y}&month={M}&" in posts[0][1] and "overwrite=false" in posts[0][1] and "employee_id=9001" in posts[0][1] and said == [], (posts, said))
    await pg.locator(T("est-receipt-done")).first.click()
    await pg.wait_for_timeout(800)

    await pg.locator(T("est-unassigned-toggle")).first.click(force=True)
    await pg.locator(T(f"est-claim-{who}")).first.wait_for(timeout=30000)
    await pg.locator(T(f"est-claim-{who}")).first.click(force=True)
    await pg.locator(T("est-ask-yes")).first.wait_for(timeout=20000)
    q = (await txt(pg, "est-receipt-title"), await txt(pg, "est-receipt-message"), await txt(pg, "est-ask-yes"))
    await pg.locator(T("est-ask-cancel")).first.click()
    await pg.wait_for_timeout(1200)
    ok("'Claim' asks on the page ('Claim <name>?' · Cancel / Assign to me); Cancel assigns nobody", q == (f"Claim {who}?", "This sets you as the primary director for 1 salesperson(s).", "Assign to me")
       and len(posts) == 1 and said == [], (q, posts, said))
    await pg.locator(T(f"est-claim-{who}")).first.click(force=True)
    await pg.locator(T("est-ask-yes")).first.click()
    await pg.locator(T("est-receipt-done")).first.wait_for(timeout=180000)
    ok("…'Assign to me' → sent once for that person and 'Assigned — 1 salesperson(s) now report to you.' shows on the page", await txt(pg, "est-receipt-title") == "Assigned"
       and await txt(pg, "est-receipt-message") == "1 salesperson(s) now report to you." and len(posts) == 2 and posts[1][0] == "assign" and "assigned_by=9001" in posts[1][1]
       and posts[1][2] == {"employee_ids": ["9013"], "employee_names": [who], "director_employee_id": "9001"} and said == [], (posts, said))
    await pg.screenshot(path=SS + "assigned.jpg", quality=40, type="jpeg")
    await ctx.close()


async def badge_part(b, errs, mm):
    n = mm["count"]
    ctx, pg = await u.portal(b, "9001", errs)
    linked, posts, on_link, on_list = t.catch_links(mm)
    await ctx.route(t.LINK_URL, on_link)
    await ctx.route(t.LIST_URL, on_list)
    await pg.reload(wait_until="domcontentloaded")
    await pg.wait_for_function(u.SHOWN, timeout=120000)
    await pg.locator(T("sp-linking-nav-badge")).first.wait_for(timeout=120000)
    inside = await pg.locator(T("nav-salesperson-linking")).locator(T("sp-linking-nav-badge")).count()
    ok(f"portal menu: 'Salesperson Linking' carries the number of guessed names waiting ({n})", await txt(pg, "sp-linking-nav-badge") == str(n) and inside == 1
       and "matched only by a guess" in (await pg.locator(T("sp-linking-nav-badge")).first.get_attribute("title")), await txt(pg, "sp-linking-nav-badge"))
    await pg.locator(T("nav-salesperson-linking")).first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "badge.jpg", quality=40, type="jpeg")
    await u.go(pg, "salesperson-linking", T("sp-mismatch-card"))
    await pg.click(T("sp-mismatch-link-0"))
    for _ in range(120):
        if await pg.locator(T("sp-linking-nav-badge")).count() and await txt(pg, "sp-linking-nav-badge") == str(n - 1):
            break
        await pg.wait_for_timeout(500)
    ok("…one name linked → the number drops by one", await txt(pg, "sp-linking-nav-badge") == str(n - 1) and len(posts) == 1, posts)
    await pg.click(T("sp-mismatch-link-all"))
    await pg.wait_for_selector(T("sp-mismatch-none"), timeout=120000)
    await pg.wait_for_timeout(1500)
    ok("…all linked → the number is gone", await pg.locator(T("sp-linking-nav-badge")).count() == 0 and len(posts) == 2, posts)
    await ctx.close()
    ctx, pg = await u.portal(b, "9011", errs)
    await pg.wait_for_timeout(6000)
    ok("a store manager (cannot link) gets no number", await pg.locator(T("sp-linking-nav-badge")).count() == 0)
    await ctx.close()


async def main():
    errs = []
    A, Mg, D, S = t.login("9001"), t.login("9011"), t.login("9012"), t.login("9013")
    set0, t0, links0, reasons0 = db[SET].find_one({"_id": "settings"}), t.target(), db[t.ALIAS_COL].count_documents({}), db.staff_target_reasons.count_documents({})
    try:
        if float(t0.get("gp_target_amount") or 0):
            t.save(A, [t.row(target_amount=float(t0.get("target_amount") or 0), gp_target_amount=0)])
        d0 = list_part(A, Mg, D, S, t0)
        await reasons_part(d0)
        await director_part(A)
        http_note_part(A)
        mm = t.mm(A).json()
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            for part in (reminder_part(b, errs, A, d0), notices_part(b, errs), asks_part(b, errs), badge_part(b, errs, mm)):
                try:
                    await part
                except Exception as e:  # noqa: BLE001
                    ok("the screen part ran to the end", False, repr(e))
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        t.save(A, [t.row(target_amount=float(t0.get("target_amount") or 0), gp_target_amount=float(t0.get("gp_target_amount") or 0))])
        if set0:
            db[SET].replace_one({"_id": "settings"}, set0)
        else:
            db[SET].update_one({"_id": "settings"}, {"$unset": {"hr_last": "", "hr_daily": "", "hr_from_day": "", "updated_by": "", "updated_at": ""}})
        marked = db[LOG].update_many({"kind": "hr_daily", "at": {"$gte": START}, "qa": {"$ne": True}}, {"$set": {"qa": True, "test": "t623"}}).modified_count
        t1 = t.target()
        ok("clean-up: no reason and no link was saved or removed, 219's targets and the reminder settings are as before, no real person was messaged",
           db.staff_target_reasons.count_documents({}) == reasons0 and db.staff_target_reasons.count_documents({"updated_at": {"$gte": START}}) == 0 and db[t.ALIAS_COL].count_documents({}) == links0
           and t1.get("gp_target_amount") == float(t0.get("gp_target_amount") or 0) and t1.get("target_amount") == float(t0.get("target_amount") or 0)
           and ((db[SET].find_one({"_id": "settings"}) or {}).get("hr_last") == (set0 or {}).get("hr_last")) and db[LOG].count_documents({"kind": "hr_daily", "qa": {"$ne": True}}) == 0
           and db.notifications.count_documents({"notification_type": {"$in": ["targets_missing_hr", "targets_missing_dir"]}, "recipient_employee_id": {"$nin": ["9001", "9012"]}}) == 0,
           (t1, db[SET].find_one({"_id": "settings"}), db.staff_target_reasons.count_documents({}), reasons0))
        print(f"cleanup: reasons {db.staff_target_reasons.count_documents({})} (before {reasons0}) · links {db[t.ALIAS_COL].count_documents({})} (before {links0}) · faked scheduler rows marked QA {marked}", flush=True)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
