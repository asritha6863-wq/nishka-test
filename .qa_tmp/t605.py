"""pt.605 — Cash / Card mistakes · count from 27/11 · same IT + Finance mistake counted once · staff WhatsApp + app message (n of 3,
no amounts / 'fine' / period) · Tuesday 10:00 store report (mail + WhatsApp) · fines report · store heads' Monday hold → Tuesday 10:00.
All sends faked; temp tickets / user QA605*; self-cleaning."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

FAILS = []
UAE = timedelta(hours=4)


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


def tk(tid, code, at, inv=""):
    t = {"ticket_id": tid, "type_code": code, "_type": code, "_store": "HAMDAN", "created_at": at, "for_employee": {"employee_id": "QA605S", "name": "QA605 STAFF"}}
    if inv:
        t["payment_correction"] = {"invoice_no": inv}
    return t


async def part_mistakes():
    import routes.mistake_fines as mf
    import routes.ticket_escalation as te
    from routes.ticket_mistakes import mistake_types
    from routes.tickets import get_categories_from_db, type_flags
    types = await mistake_types()
    ok("mistake tickets = current ones + Finance Cash / Card", {"ITH016", "ITH017", "FIN001", "FIN003", "FIN005", "FIN009"} <= set(types), types)
    fin = {t["code"]: t for t in (await get_categories_from_db())["finance"]["types"]}
    ok("Finance FIN009 'Wrong Cash / Card / Tabby entry' exists, staff member required", "FIN009" in fin and "Cash / Card" in fin["FIN009"]["name"] and type_flags(fin["FIN009"])["for_whom_required"])
    ok("FIN005 card swiping needs the staff member", type_flags(fin["FIN005"])["for_whom_required"] and type_flags(fin["FIN005"])["mistake"])
    s = await mf.get_settings()
    ok("settings: count from 27/11/2026, alerts from 27/11, Tuesday 10:00", s["count_from"] == "2026-11-27" and s["alert_from"] == "2026-11-27" and int(s["weekly_hour_uae"]) == 10, s)
    d0 = datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc)
    ts = [tk("T0", "ITH017", d0 - timedelta(days=1)), tk("T1", "ITH017", d0), tk("T2", "FIN009", d0 + timedelta(hours=3)), tk("T3", "FIN005", d0 + timedelta(days=3)),
          tk("T4", "FIN001", d0 + timedelta(days=4)), tk("T5", "ITH016", d0 + timedelta(days=5)), tk("T6", "ITH017", d0 + timedelta(days=8), "INV-9"),
          tk("T7", "FIN009", d0 + timedelta(days=11)), tk("T8", "FIN009", d0 + timedelta(days=20), "X"), tk("T9", "FIN005", d0 + timedelta(days=20, hours=1))]
    ts[7]["payment_correction"] = {"invoice_no": "inv-9"}
    es = {e["ticket_id"]: e for e in mf.classify(ts, {**s, "enabled": True, "free_warnings": 3})}
    ok("26/11 ticket not counted (earlier tickets don't count)", es["T0"]["kind"] == "not_counted", es["T0"])
    ok("27/11 IT Cash/Card = 1st allowed", es["T1"]["kind"] == "warning" and es["T1"]["n"] == 1)
    ok("Finance Cash/Card 3 h later = same mistake, counted once", es["T2"]["kind"] == "same_mistake" and es["T2"]["same_as"] == "T1" and es["T2"]["n"] is None, es["T2"])
    ok("FIN005 / FIN001 = 2nd / 3rd allowed", (es["T3"]["n"], es["T3"]["kind"], es["T4"]["n"], es["T4"]["kind"]) == (2, "warning", 3, "warning"))
    ok("4th = fine AED 50", es["T5"]["kind"] == "fine" and es["T5"]["amount"] == 50, es["T5"])
    ok("same invoice IT + Finance 3 days apart = counted once", es["T7"]["kind"] == "same_mistake" and es["T7"]["same_as"] == "T6", es["T7"])
    ok("two Finance tickets are never merged", es["T8"]["n"] and es["T9"]["n"], (es["T8"], es["T9"]))
    # staff wording
    s3 = {**s, "free_warnings": 3}
    txt = {n: mf.staff_text({"type": "Wrong Cash / Card", "date": "27/11/2026", "ticket_id": "T", "n": n, "kind": "warning" if n <= 3 else "fine"}, s3) for n in (1, 2, 3, 4)}
    ok("1st: '1st of 3 allowed mistakes — 2 left'", "1st of 3 allowed mistakes — 2 left" in txt[1], txt[1])
    ok("2nd: '2nd of 3 … 1 left'", "2nd of 3 allowed mistakes — 1 left" in txt[2], txt[2])
    ok("3rd: used all 3, next adjusted against incentive", "used all 3 allowed mistakes" in txt[3] and "adjusted against your incentive" in txt[3], txt[3])
    ok("4th: already used all 3 → adjusted", "already used all 3" in txt[4] and "adjusted against your incentive" in txt[4], txt[4])
    low = " ".join(txt.values()).lower()
    ok("no amounts / 'fine' / 'charged' / period", not any(w in low for w in ("aed", "fine", "charged", "month", "6-month", "period", "dirham")), low)
    # alerts: staff WhatsApp + app message, the Finance duplicate skipped
    now = datetime.now(timezone.utc)
    await db.users.delete_many({"employee_id": "QA605S"})
    await db.users.insert_one({"employee_id": "QA605S", "name": "QA605 STAFF", "is_active": True, "role": "employee", "branch_id": "HAMDAN", "official_mobile": "0500000605"})
    base = {"status": "resolved", "store_id": "HAMDAN", "for_employee": {"employee_id": "QA605S", "name": "QA605 STAFF", "store_id": "HAMDAN"}, "created_by": "QA605S", "title": "QA605"}
    rows = [{**base, "ticket_id": "QA605-T1", "type_code": "ITH017", "created_at": now - timedelta(hours=5)}, {**base, "ticket_id": "QA605-T2", "type_code": "FIN009", "created_at": now - timedelta(hours=4)},
            {**base, "ticket_id": "QA605-T3", "type_code": "FIN005", "created_at": now - timedelta(hours=3)}, {**base, "ticket_id": "QA605-T4", "type_code": "FIN001", "created_at": now - timedelta(hours=2)},
            {**base, "ticket_id": "QA605-T5", "type_code": "ITH016", "created_at": now - timedelta(hours=1)}]
    await db.tickets.delete_many({"ticket_id": {"$regex": "^QA605-"}})
    await db.tickets.insert_many([dict(r) for r in rows])
    pings, real_gs, real_inc, real_ping = [], mf.get_settings, mf.incentive_of, te._ping
    today = (now + UAE).strftime("%Y-%m-%d")

    async def gs():
        return {**(await real_gs()), "count_from": today, "fines_from": today, "alert_from": today, "free_warnings": 3, "enabled": True, "mode": "increasing", "first_fine": 50.0, "step": 50.0}

    async def fake_ping(eid, title, message, wa, notif_type, ticket_id, whatsapp=True, reference_type="ticket"):
        pings.append({"eid": eid, "title": title, "message": message, "wa": wa, "kind": notif_type, "ref": ticket_id, "rt": reference_type})
        return {"employee_id": eid, "whatsapp": "sent"}

    async def inc(eid, m):
        return 30.0
    mf.get_settings, mf.incentive_of, te._ping = gs, inc, fake_ping
    try:
        r = await mf.run_mistake_alerts(only_ticket="")
        mine = [x for x in r["results"] if str(x["ticket_id"]).startswith("QA605-")]
        st = {x["ticket_id"]: x for x in mine}
        ok("5 tickets handled", len(mine) == 5, mine)
        ok("Finance duplicate skipped as 'same mistake'", st["QA605-T2"]["state"] == "skipped" and "same mistake as QA605-T1" in st["QA605-T2"]["reason"], st.get("QA605-T2"))
        sp = [p for p in pings if p["eid"] == "QA605S"]
        ok("staff got 4 messages (WhatsApp + app) — not for the duplicate", len(sp) == 4 and all(p["wa"] == p["message"] for p in sp), sp)
        ok("staff 1st → '1st of 3 allowed'", sp and "1st of 3 allowed" in sp[0]["wa"], sp[:1])
        ok("staff 4th → adjusted against incentive, no amount", len(sp) == 4 and "adjusted against your incentive" in sp[3]["wa"] and "AED" not in sp[3]["wa"], sp[3:])
        hp = [p for p in pings if p["eid"] == "152"]
        ok("store head (HAMDAN 152) told with the real numbers", len(hp) == 4 and "AED 50" in hp[3]["wa"] and "last 3 months" not in hp[3]["wa"], hp[3:])
        # report
        rep = await mf.report_data({"employee_id": "007", "role": "coo"}, today[:7], today[:7], "")
        me = next((x for x in rep["by_employee"] if x["employee_id"] == "QA605S"), None)
        ok("report employee-wise: 4 mistakes, 1 fine AED 50, AED 30 taken, AED 20 to recover", me and (me["mistakes"], me["fines_count"], me["fines"], me["collected"], me["outstanding"]) == (4, 1, 50.0, 30.0, 20.0), me)
        hb = next((b for b in rep["by_store"] if b["store"] == "HAMDAN"), None)
        ok("report store-wise HAMDAN includes it", hb and hb["fines"] >= 50 and hb["people_fined"] >= 1, hb)
        ok("report detail lists the fine", any(x["ticket_id"] == "QA605-T5" and x["amount"] == 50 for x in rep["detail"]))
        rs = await mf.report_data({"employee_id": "007", "role": "coo"}, today[:7], today[:7], "KARAMA")
        ok("store filter", all(b["store"] == "KARAMA" for b in rs["by_store"]) and not any(x["employee_id"] == "QA605S" for x in rs["by_employee"]))
        from starlette.requests import Request
        req = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})
        req.state.auth_user = {"employee_id": "007", "role": "coo", "name": "JAVEED"}
        resp = await mf.fines_report_xlsx(req, today[:7], today[:7], "HAMDAN")
        body = b"".join([c async for c in resp.body_iterator])
        import io

        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(body))
        ok("Excel: Store-wise / Employee-wise / Every fine", wb.sheetnames == ["Store-wise", "Employee-wise", "Every fine"], wb.sheetnames)
        ok("Excel has the employee row", any(r[0].value == "QA605S" for r in wb["Employee-wise"].iter_rows(min_row=2)))
        bad = await _raises(mf.report_data({"employee_id": "007", "role": "coo"}, "2026-12", "2026-11", ""))
        ok("from after to refused", bad == 400)
        # weekly Tuesday
        pings.clear()
        wk = await mf.run_mistakes_weekly(force=True, dry_run=True, only_store="HAMDAN")
        ok("weekly preview: e-mail + WhatsApp would go", wk["rows"] and wk["rows"][0]["status"] == "would send" and wk["rows"][0]["whatsapp"] == "would send", wk["rows"])
        p = {"store": "HAMDAN", "subject": "[Nishka One] HAMDAN · 2 mistakes last week (23/11/2026–29/11/2026)", "mistakes": 2, "rows": [{"name": "DEHIN K", "employee_id": "1", "week": 2}]}
        ok("weekly WhatsApp text", mf.head_week_text(p) == "📋 Mistakes last week · HAMDAN · 23/11/2026–29/11/2026 | 2 mistakes: Dehin 2. The full report is in your e-mail.", mf.head_week_text(p))
        sx = {**(await real_gs()), "weekly_email": True, "weekly_hour_uae": 10}
        mon = datetime(2026, 11, 30, 7, 0, tzinfo=timezone.utc)   # Monday 11:00 UAE
        tue9 = datetime(2026, 12, 1, 5, 30, tzinfo=timezone.utc)  # Tuesday 09:30 UAE
        tue10 = datetime(2026, 12, 1, 6, 5, tzinfo=timezone.utc)  # Tuesday 10:05 UAE
        r1 = await mf._monday_claim(sx, mon, "weekly_hour_uae", "qa605_week", "QA605-W", weekday=1)
        r2 = await mf._monday_claim(sx, tue9, "weekly_hour_uae", "qa605_week", "QA605-W", weekday=1)
        r3 = await mf._monday_claim(sx, tue10, "weekly_hour_uae", "qa605_week", "QA605-W", weekday=1)
        r4 = await mf._monday_claim(sx, tue10, "weekly_hour_uae", "qa605_week", "QA605-W", weekday=1)
        ok("store report: not on Monday, not before 10:00 Tuesday, once on Tuesday 10:00", r1 and "Tuesday" in r1 and r2 and r3 is None and r4 == "already sent this week", (r1, r2, r3, r4))
        await db[mf.SETTINGS].update_one({"key": "main"}, {"$unset": {"qa605_week": ""}})
    finally:
        mf.get_settings, mf.incentive_of, te._ping = real_gs, real_inc, real_ping
        await db.tickets.delete_many({"ticket_id": {"$regex": "^QA605-"}})
        await db.users.delete_many({"employee_id": "QA605S"})


async def _raises(coro):
    from fastapi import HTTPException
    try:
        await coro
        return 0
    except HTTPException as e:
        return e.status_code


async def part_hold():
    import routes.email_service as es
    import routes.whatsapp_service as ws
    from helpers import store_head_hold as sh
    ok("release time: Monday 30/11 12:00 UAE → Tuesday 01/12 10:00 UAE", sh.release_at(datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc)) == datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc))
    h = await sh.heads(force=True)
    ok("store heads = branch directors, never 007", {"152", "012", "043"} <= h["ids"] and "007" not in h["ids"], h["ids"])
    from routes.procurement_alerts import _contacts
    head = (await _contacts({"employee_id": "152"}))[0]
    other = (await _contacts({"employee_id": "110"}))[0]
    sent, mails = [], []

    async def fake_send(phone, text, config=None):
        sent.append((phone, text))
        return {"success": True}

    async def fake_mail(to, subject, html, cc=None, inline_images=None):
        mails.append((to, subject, html))
        return {"success": True}

    async def fake_att(to, subject, html, attachments, cc=None):
        mails.append((to, subject, html, [a[0] for a in attachments]))
        return {"success": True}
    saved = (ws._send_whatsapp_text, sh.is_monday, es.send_email, es.send_email_with_attachments)
    await db[sh.HOLD].delete_many({"$or": [{"text": {"$regex": "QA605"}}, {"subject": {"$regex": "QA605"}}]})
    try:
        ws._send_whatsapp_text = fake_send
        sh.is_monday = lambda now=None: True
        r = await ws.send_whatsapp_text(head["mobile"], "QA605 hello head", context={"module": "qa605", "kind": "qa605", "employee_id": "152"})
        ok("Monday WhatsApp to a store head is held", r.get("held") and not sent, (r, sent))
        await ws.send_whatsapp_text(head["mobile"], "QA605 hello head", context={"module": "qa605", "kind": "qa605", "employee_id": "152"})
        r = await ws.send_whatsapp_text(other["mobile"], "QA605 hello HR", context={"module": "qa605", "kind": "qa605", "employee_id": "110"})
        ok("Monday WhatsApp to a non store head goes now", not r.get("held") and len(sent) == 1, sent)
        r = await ws.send_whatsapp_text(head["mobile"], "QA605 your sign-in code is 1234", context={"module": "routes.signin_security", "kind": "signin_code", "employee_id": "152"})
        ok("sign-in code to a store head is never held", not r.get("held") and len(sent) == 2, sent)
        r = await ws.send_whatsapp_text(head["mobile"], "QA605 no context head", context={"module": "qa605", "kind": "qa605"})
        ok("held by the number when no employee is given", r.get("held"), r)
        to_now, cc_now, hid = await sh.hold_email("send_email", [head["email"], other["email"]], None, "QA605 subject mixed", "<p>x</p>", "qa605")
        ok("mixed e-mail: head's copy held, HR still gets it now", hid and to_now == [other["email"]], (to_now, hid))
        r = await es.send_email([head["email"]], "QA605 subject head only", "<p>QA605</p>")
        ok("e-mail only to the head → held", r.get("held"), r)
        r = await es.send_email_with_attachments([head["email"]], "QA605 with file", "<p>QA605</p>", [("qa605.txt", b"hello", "text/plain")])
        ok("e-mail with attachment → held", r.get("held"), r)
        to_now, _, hid2 = await sh.hold_email("send_email", [head["email"]], None, "Your Nishka One sign-in code", "<p>1</p>", "routes.otp_auth")
        ok("sign-in e-mail never held", hid2 is None and to_now == [head["email"]])
        n_held = await db[sh.HOLD].count_documents({"status": "held", "$or": [{"text": {"$regex": "QA605"}}, {"subject": {"$regex": "QA605"}}]})
        ok("5 items held (2 same WhatsApp, 1 by number, 3 e-mails)", n_held == 6, n_held)
        ok("tick does nothing on Monday", await sh.tick() is None)
        # Tuesday 10:00
        sh.is_monday = lambda now=None: False
        es.send_email, es.send_email_with_attachments = fake_mail, fake_att
        sent.clear()
        ok("tick waits until Tuesday 10:00", await sh.tick() is None and not sent)
        await db[sh.HOLD].update_many({"status": "held", "$or": [{"text": {"$regex": "QA605"}}, {"subject": {"$regex": "QA605"}}]}, {"$set": {"release_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}})
        res = await sh.tick()
        texts = [t for _, t in sent]
        ok("Tuesday: the held WhatsApp goes once (duplicate dropped)", texts.count("QA605 hello head") == 1 and res["duplicates"] == 1, (texts, res))
        ok("Tuesday: held e-mails go (incl. attachment)", any(m[1] == "QA605 subject head only" for m in mails) and any(m[1] == "QA605 with file" and m[3] == ["qa605.txt"] for m in mails), [m[1] for m in mails])
        copy_mail = [m for m in mails if m[1].startswith("[Nishka One] Your messages from Monday")]
        ok("WhatsApp messages also arrive by e-mail", copy_mail and "QA605 hello head" in copy_mail[0][2] and copy_mail[0][0] == [head["email"]], copy_mail)
        copy_wa = [t for p, t in sent if t.startswith("📧 Nishka One · Monday")]
        ok("e-mails also listed on WhatsApp", copy_wa and "QA605 subject head only" in copy_wa[0] and "QA605 with file" in copy_wa[0], copy_wa)
        left = await db[sh.HOLD].count_documents({"status": "held", "$or": [{"text": {"$regex": "QA605"}}, {"subject": {"$regex": "QA605"}}]})
        ok("nothing left held, attachments cleared", left == 0 and not await db[sh.HOLD].find_one({"subject": "QA605 with file", "attachments.0": {"$exists": True}}))
        ok("second tick sends nothing", await sh.tick() is None)
    finally:
        ws._send_whatsapp_text, sh.is_monday, es.send_email, es.send_email_with_attachments = saved
        await db[sh.HOLD].delete_many({"$or": [{"text": {"$regex": "QA605"}}, {"subject": {"$regex": "QA605|Your messages from Monday"}}]})
        await db.whatsapp_send_log.delete_many({"message": {"$regex": "QA605"}})


async def main():
    await part_mistakes()
    await part_hold()
    print("FAILS:", FAILS)


asyncio.run(main())
