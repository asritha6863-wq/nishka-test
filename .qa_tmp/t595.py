"""pt.595 checks — mistake fines (warnings, increasing fines, start date, waive, carry-forward, settings, month list, Excel),
the Monday store-head e-mail, IT's "ask one more approval", and the store-head-only approval e-mail. QA data only; self-cleaning."""
import asyncio
import re
import sys
from datetime import datetime, timedelta, timezone

import httpx

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
MK = [f"TKT-QA595-M{i}" for i in range(1, 10)]
EX = "TKT-QA595-X1"
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def clean():
    for t in MK + [EX]:
        for col in ("tickets", "ticket_activity", "ticket_comments", "ticket_confirm_tokens"):
            await db[col].delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
    await db.approval_requests.delete_many({"key": {"$in": ["qa595-a", "qa595-b"]}})


async def main():
    import routes.mistake_fines as F
    from routes.ticket_mistakes import mistake_types
    await clean()
    code = sorted(await mistake_types())[0]
    now = datetime.now(timezone.utc)
    uae = now + timedelta(hours=4)
    last_tue = (uae - timedelta(days=uae.weekday() + 6)).replace(hour=8) - timedelta(hours=4)
    base = {"description": "QA595", "category": "it_hardware", "type_code": code, "type_name": "QA mistake", "priority": "medium", "is_test": True, "created_by": "9011",
            "created_by_name": "QA-MANAGER (TEST)", "store_id": "BARSHA", "store_name": "BARSHA", "status": "closed", "attachments": [],
            "for_employee": {"employee_id": "9013", "name": "QA-STAFF (TEST)", "store_id": "BARSHA"}}
    dates = [datetime(2026, 10, 1, 8, tzinfo=timezone.utc), datetime(2026, 10, 5, 8, tzinfo=timezone.utc), datetime(2026, 10, 10, 8, tzinfo=timezone.utc),
             datetime(2026, 10, 20, 8, tzinfo=timezone.utc), now - timedelta(hours=3), now - timedelta(hours=2), now - timedelta(hours=1), now - timedelta(minutes=30), last_tue]
    for i, d in enumerate(dates):
        extra = {"status": "rejected"} if i == 6 else {"fine_waiver": {"by": "9001", "reason": "QA"}} if i == 7 else {}
        await db.tickets.insert_one({**base, "ticket_id": MK[i], "title": f"QA595 mistake {i + 1}", "created_at": d, "updated_at": d, **extra})
    prior = await db[F.SETTINGS].find_one({"key": "main"}, {"_id": 0})
    await db[F.SETTINGS].delete_many({"key": "main"})
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            A = {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": PWD})).json()["access_token"]}
            S = {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": "9013", "password": PWD})).json()["access_token"]}
            M = {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": "9011", "password": PWD})).json()["access_token"]}
            # ── fines ──
            r = await c.get(f"{BASE}/api/mistake-fines/me", headers=S)
            d = r.json()
            kinds = [(e["ticket_id"], e["kind"], e["amount"]) for e in reversed(d.get("entries") or [])]
            ok("me 200", r.status_code == 200, r.text[:200])
            # order: M1 Oct1, M2 Oct5, M3 Oct10, M4 Oct20, M9 last Tue, M5 -3h, M6 -2h (M7 rejected, M8 waived)
            want = {MK[0]: ("warning", 0), MK[1]: ("warning", 0), MK[2]: ("warning", 0), MK[3]: ("before_fines", 0), MK[8]: ("before_fines", 0), MK[4]: ("fine", 50), MK[5]: ("fine", 100), MK[7]: ("waived", 0)}
            got = {t: (k, a) for t, k, a in kinds}
            ok("warnings → before start → increasing fines → waived", all(got.get(t) == w for t, w in want.items()) and MK[6] not in got, got)
            ok("warnings used 3 / left 0", d["warnings_used"] == 3 and d["warnings_left"] == 0 and d["mistakes"] == 7, d)
            ok("fines total 150 + next fine 150", d["fines_total"] == 150 and d["next_fine"] == 150, (d["fines_total"], d["next_fine"]))
            b = d["balance"]
            ok("balance: no incentive → all carried", b["fines"] == 150 and b["deducted"] == 0 and b["carried_out"] == b["due"], b)
            r = await c.get(f"{BASE}/api/mistake-fines/month", headers=A)
            row = next((x for x in r.json().get("rows") or [] if x["employee_id"] == "9013"), None)
            ok("month list (admin) has the person", r.status_code == 200 and row and row["b_due"] == 150 and row["warnings_left"] == 0, str(r.json())[:300])
            r = await c.get(f"{BASE}/api/mistake-fines/month", headers=S)
            ok("staff cannot open the month list", r.status_code == 403, r.status_code)
            r = await c.get(f"{BASE}/api/mistake-fines/month.xlsx", headers=A)
            ok("Excel", r.status_code == 200 and "spreadsheetml" in r.headers.get("content-type", "") and len(r.content) > 2000, r.status_code)
            r = await c.post(f"{BASE}/api/mistake-fines/waive/{MK[5]}", json={"reason": "wrong person picked"}, headers=S)
            ok("staff cannot waive", r.status_code == 403, r.status_code)
            r = await c.post(f"{BASE}/api/mistake-fines/waive/{MK[5]}", json={"reason": "wrong person picked"}, headers=A)
            d = (await c.get(f"{BASE}/api/mistake-fines/me", headers=S)).json()
            ok("waive removes the fine", r.status_code == 200 and d["fines_total"] == 50 and d["mistakes"] == 6, (r.text[:100], d["fines_total"]))
            r = await c.post(f"{BASE}/api/mistake-fines/unwaive/{MK[5]}", headers=A)
            d = (await c.get(f"{BASE}/api/mistake-fines/me", headers=S)).json()
            ok("unwaive brings it back", r.status_code == 200 and d["fines_total"] == 150, d["fines_total"])
            r = await c.put(f"{BASE}/api/mistake-fines/settings", json={"mode": "flat", "first_fine": 75}, headers=S)
            ok("staff cannot change settings", r.status_code == 403, r.status_code)
            r = await c.put(f"{BASE}/api/mistake-fines/settings", json={"mode": "weird"}, headers=A)
            ok("bad mode 400", r.status_code == 400)
            r = await c.put(f"{BASE}/api/mistake-fines/settings", json={"fines_from": "24/11/2026"}, headers=A)
            ok("bad date 400", r.status_code == 400)
            r = await c.put(f"{BASE}/api/mistake-fines/settings", json={"mode": "flat", "first_fine": 75}, headers=A)
            d = (await c.get(f"{BASE}/api/mistake-fines/me", headers=S)).json()
            ok("flat AED 75 each", r.status_code == 200 and d["fines_total"] == 150 and "AED 75 each" in d["policy"], (d["fines_total"], d["policy"]))
            await c.put(f"{BASE}/api/mistake-fines/settings", json={"mode": "increasing", "first_fine": 50, "fines_from": None}, headers=A)
            d = (await c.get(f"{BASE}/api/mistake-fines/me", headers=S)).json()
            ok("no start date → mistake 4 is fined too", d["fines_total"] == 50 + 100 + 150 + 200 and d["entries"][-4]["kind"] == "fine", d["fines_total"])
            await db[F.SETTINGS].delete_many({"key": "main"})
            fs = await F.fine_status_for({"9013", "185"})
            ok("Mistakes report helper carries warnings / fines", fs.get("9013", {}).get("warnings_left") == 0 and fs["9013"]["fines_total"] == 150 and "185" in fs, fs)
            # carry-forward with a known incentive
            real = F.incentive_of

            async def fake(eid, m):
                return {"2026-11": 100.0, "2026-12": 500.0}.get(m, 0.0)
            F.incentive_of = fake
            try:
                ents = [{"kind": "fine", "month": "2026-11", "amount": 150.0}, {"kind": "fine", "month": "2026-12", "amount": 50.0}]
                nov, dec = await F.balance("x", ents, "2026-11"), await F.balance("x", ents, "2026-12")
            finally:
                F.incentive_of = real
            ok("Nov: 150 due, 100 taken, 50 carried", (nov["deducted"], nov["carried_out"], nov["net"]) == (100.0, 50.0, 0.0), nov)
            ok("Dec: 50 + 50 carried, all taken", (dec["carried_in"], dec["due"], dec["deducted"], dec["carried_out"], dec["net"]) == (50.0, 100.0, 100.0, 0.0, 400.0), dec)
            ok("fine cap", F.fine_for(5, {**F.DEFAULTS, "max_fine": 120}) == 120 and F.fine_for(2, F.DEFAULTS) == 100)
            # ── Monday e-mail ──
            r = await c.post(f"{BASE}/api/mistake-fines/weekly/run-now", json={"dry_run": True}, headers=S)
            ok("staff cannot run the Monday e-mail", r.status_code == 403)
            r = await c.post(f"{BASE}/api/mistake-fines/weekly/run-now", json={"dry_run": True, "store": "BARSHA"}, headers=A)
            d = r.json()
            br = (d.get("rows") or [{}])[0]
            ok("dry run for BARSHA → store head official e-mail, 1 mistake", r.status_code == 200 and br.get("to") == "mazzin.mahmood@nishkajewellery.com" and br.get("mistakes") >= 1 and br["status"] == "would send", d)
            prev = await F.weekly_preview(only_store="BARSHA")
            ok("e-mail lists the staff + warnings left + fine", "QA-STAFF (TEST)" in prev[0]["html"] and "AED 50" in prev[0]["html"] and "Warnings left" in prev[0]["html"], prev[0]["subject"])
            r = await c.get(f"{BASE}/api/mistake-fines/weekly/preview/BARSHA", headers=A)
            ok("preview page", r.status_code == 200 and "BARSHA" in r.text)
            res = await F.run_mistakes_weekly(force=False)
            ok("not sent outside Monday morning", res.get("skipped") and "Monday" in res.get("reason", "") if (now + timedelta(hours=4)).weekday() != 0 else True, res)
            res = await F.run_mistakes_weekly(force=True, only_store="BARSHA", to_override="qa595@example.com", requested_by="qa")
            ok("send (preview suppresses mail)", res["rows"][0]["status"] in ("suppressed", "sent") and res["rows"][0]["to"] == "qa595@example.com", res)
            await db[F.LOG].delete_many({"by": "qa"})
            # ── extra approval ──
            await db.tickets.insert_one({**base, "ticket_id": EX, "type_code": "ITH001", "type_name": "PRINTER ISSUE", "for_employee": None, "title": "QA595 laptop", "status": "assigned",
                                         "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)", "created_by": "9013", "created_by_name": "QA-STAFF (TEST)",
                                         "approved_at": now, "approved_by": "9011", "approved_by_name": "QA-MANAGER (TEST)", "created_at": now, "updated_at": now})
            r = await c.get(f"{BASE}/api/tickets/{EX}/extra-approval/leaders", headers=S)
            ok("requester cannot ask", r.status_code == 403, r.status_code)
            r = await c.get(f"{BASE}/api/tickets/{EX}/extra-approval/leaders", headers=A)
            ls = r.json().get("leaders") or []
            ok("leaders list", r.status_code == 200 and len(ls) > 3 and not any(x["employee_id"] in ("9001", "9013") for x in ls) and any(x["employee_id"] == "007" for x in ls), len(ls))
            r = await c.get(f"{BASE}/api/tickets/{EX}", headers=A)
            ok("ticket says IT may ask", r.json()["ticket"].get("can_ask_extra") is True)
            r = await c.post(f"{BASE}/api/tickets/{EX}/extra-approval", json={"approver_id": "9011", "note": "ok"}, headers=A)
            ok("note needed", r.status_code == 400)
            r = await c.post(f"{BASE}/api/tickets/{EX}/extra-approval", json={"approver_id": "9013", "note": "costly laptop"}, headers=A)
            ok("not the requester", r.status_code == 400)
            r = await c.post(f"{BASE}/api/tickets/{EX}/extra-approval", json={"approver_id": "9011", "note": "costly laptop — cluster head please"}, headers=A)
            t = await db.tickets.find_one({"ticket_id": EX}, {"_id": 0})
            ok("asked → waits for 9011", r.status_code == 200 and t["status"] == "pending_approval" and t["pending_approval_by"] == "9011" and t["extra_approval"]["state"] == "waiting", (r.text[:200], t["status"]))
            r = await c.get(f"{BASE}/api/tickets/{EX}", headers=A)
            tl = [s for s in r.json()["ticket"]["timeline"]["steps"] if s.get("key") == "extra_approval" or "Extra approval" in str(s.get("label"))]
            ok("timeline shows the extra approval (current)", tl and tl[0]["state"] == "current", tl)
            r = await c.get(f"{BASE}/api/ticket-desk/{EX}", headers=A)
            ok("desk: waiting with 9011 for an extra approval", (r.json().get("waiting") or {}).get("employee_id") == "9011" and "extra approval" in r.json()["waiting"]["label"], r.json().get("waiting"))
            r = await c.post(f"{BASE}/api/tickets/{EX}/extra-approval", json={"approver_id": "9011", "note": "again please"}, headers=A)
            ok("cannot ask twice while waiting", r.status_code == 403, r.status_code)
            r = await c.post(f"{BASE}/api/tickets/{EX}/approve?approved_by=9013", headers=S)
            ok("someone else cannot approve it", r.status_code == 403, r.status_code)
            r = await c.post(f"{BASE}/api/tickets/{EX}/approve?approved_by=9011", headers=M)
            t = await db.tickets.find_one({"ticket_id": EX}, {"_id": 0})
            ok("approved → back with the same IT person", r.status_code == 200 and t["status"] == "assigned" and t["assigned_to"] == "9001" and not t.get("pending_approval_by")
               and (t.get("extra_approvals") or [{}])[0].get("state") == "approved", (r.text[:200], t["status"]))
            r = await c.get(f"{BASE}/api/tickets/{EX}", headers=A)
            tl = [s for s in r.json()["ticket"]["timeline"]["steps"] if "Extra approval" in str(s.get("label"))]
            ok("timeline step done", tl and tl[0]["state"] == "done", tl)
            await c.post(f"{BASE}/api/tickets/{EX}/extra-approval", json={"approver_id": "9011", "note": "second check please"}, headers=A)
            r = await c.post(f"{BASE}/api/tickets/{EX}/reject?rejected_by=9011&reason=Too%20costly", headers=M)
            t = await db.tickets.find_one({"ticket_id": EX}, {"_id": 0})
            ok("rejected → ticket closed as rejected", r.status_code == 200 and t["status"] == "rejected" and len(t.get("extra_approvals") or []) == 2 and t["extra_approvals"][1]["state"] == "rejected", (r.text[:200], t["status"]))
            # ── approval e-mail: store head only ──
            import routes.approval_engine as AE
            import routes.ticket_escalation as TE
            seen = []

            async def cap(*a, **k):
                seen.append(k)
                return {"employee_id": a[2]}
            real_req, real_qa = AE.request, TE._qa_to_real

            async def no_guard(*a, **k):
                return False
            AE.request, TE._qa_to_real = cap, no_guard
            try:
                tk = {"ticket_id": EX, "store_id": "BARSHA", "title": "x", "created_by": "9013", "created_by_name": "QA"}
                await TE.notify_approver(tk, "170")
                await TE.notify_approver(tk, "065")
                await db[TE.SETTINGS_COL].update_one({"key": "main"}, {"$set": {"approval_email_scope": "everyone"}})
                await TE.notify_approver(tk, "065")
                await db[TE.SETTINGS_COL].update_one({"key": "main"}, {"$unset": {"approval_email_scope": ""}})
            finally:
                AE.request, TE._qa_to_real = real_req, real_qa
            ok("store head: e-mail, no WhatsApp", seen[0]["email"] is True and seen[0]["whatsapp"] is False, seen[0])
            ok("store manager: WhatsApp, no e-mail", seen[1]["email"] is False and seen[1]["whatsapp"] is True, seen[1])
            ok("setting 'everyone' brings e-mail back", seen[2]["email"] is True, seen[2])
            body = AE._mail("h", "l", {"rows": []}, "https://x/api/approve/abc", approve_label=AE.APPROVE_LABEL["ticket"])
            ok("button says 'Click here to approve the ticket'", "Click here to approve the ticket" in body)
            old = now - timedelta(hours=72)
            await db.tickets.update_one({"ticket_id": EX}, {"$set": {"status": "pending_approval", "pending_approval_by": "9011"}})
            for key, mail in (("qa595-a", False), ("qa595-b", True)):
                await db.approval_requests.insert_one({"key": key, "kind": "ticket", "ref": EX, "sub": "", "employee_id": "9011", "open": True, "mail": mail, "email_at": old, "asked_at": old, "first_at": old, "head": "h", "lead": "l"})
            res = await AE.run_reminders(force=True, dry_run=True)
            keys = {x["key"] for x in res["results"]}
            ok("no e-mail reminders when asked without e-mail", "qa595-a" not in keys and "qa595-b" in keys, keys & {"qa595-a", "qa595-b"})
    finally:
        await db[F.SETTINGS].delete_many({"key": "main"})
        if prior:
            await db[F.SETTINGS].insert_one(prior)
        await clean()
    print("FAILS:", FAILS)


asyncio.run(main())
