"""pt.596 checks — several extra approvers (all must approve, one round) · store-confirmation ladder (store → head → fines + Javeed → stays open) · not-confirmed fines in the fines ledger / waive · soft mistake WhatsApp (no AED) + real one to the store head ·
Monday store e-mail (store mailbox + head, 8-week chart) and the 10:00 all-stores e-mail · fines on the incentive slip / payout sheet.
Escalated tickets stay open until Javeed / the picked people / an admin confirm.
QA data only; self-cleaning; settings restored."""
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
X1, X2, C1, C2, SF = "TKT-QA596-X1", "TKT-QA596-X2", "TKT-QA596-C1", "TKT-QA596-C2", "TKT-QA596-SF"
MK = [f"TKT-QA596-M{i}" for i in range(1, 7)]
ALL = [X1, X2, C1, C2, SF] + MK
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def clean():
    for t in ALL:
        for col in ("tickets", "ticket_activity", "ticket_comments", "ticket_confirm_tokens", "ticket_confirm_fines"):
            await db[col].delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
        await db.approval_requests.delete_many({"ref": t})
        await db.ticket_rating_prompts.delete_many({"ticket_id": t})


async def restore(col, prior):
    if prior:
        await db[col].replace_one({"key": "main"}, prior, upsert=True)
    else:
        await db[col].delete_one({"key": "main"})


async def login(c, eid):
    return {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD})).json()["access_token"]}


async def main():
    import routes.mistake_fines as F
    import routes.ticket_store_confirm as SC
    import routes.ticket_escalation as TE
    from routes.ticket_mistakes import mistake_types
    await clean()
    now = datetime.now(timezone.utc)
    prior_sc = await db[SC.SETTINGS].find_one({"key": "main"}, {"_id": 0})
    prior_mf = await db[F.SETTINGS].find_one({"key": "main"}, {"_id": 0})
    base = {"description": "QA596", "category": "it_hardware", "type_code": "ITH001", "type_name": "PRINTER ISSUE", "priority": "medium", "is_test": True, "created_by": "9013",
            "created_by_name": "QA-STAFF (TEST)", "store_id": "BARSHA", "store_name": "BARSHA", "attachments": [], "created_at": now, "updated_at": now}
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            A, M, D, S = await login(c, "9001"), await login(c, "9011"), await login(c, "9012"), await login(c, "9013")
            # ── A. several extra approvers ──
            for tid in (X1, X2):
                await db.tickets.insert_one({**base, "ticket_id": tid, "title": f"QA596 laptop {tid}", "status": "assigned", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)"})
            r = await c.post(f"{BASE}/api/tickets/{X1}/extra-approval", json={"approver_ids": [], "note": "costly laptop"}, headers=A)
            ok("nobody picked → 400", r.status_code == 400, r.status_code)
            r = await c.post(f"{BASE}/api/tickets/{X1}/extra-approval", json={"approver_ids": ["9011", "9013"], "note": "costly laptop"}, headers=A)
            ok("raiser in the list → 400", r.status_code == 400, r.status_code)
            r = await c.post(f"{BASE}/api/tickets/{X1}/extra-approval", json={"approver_ids": ["9011", "9012"], "note": "costly laptop — cluster + director"}, headers=A)
            t = await db.tickets.find_one({"ticket_id": X1}, {"_id": 0})
            ok("asked two → waits for both", r.status_code == 200 and t["status"] == "pending_approval" and t["pending_approval_ids"] == ["9011", "9012"] and len(t["extra_approval"]["approvers"]) == 2, (r.text[:200], t.get("pending_approval_ids")))
            r = await c.get(f"{BASE}/api/tickets?status=pending_approval&pending_approval_by=9012&viewer_id=9012", headers=D)
            ok("second approver sees it in his pending list", any(x["ticket_id"] == X1 for x in r.json().get("tickets") or []), r.status_code)
            from routes.approval_adapters import _t_wait
            ok("one-tap engine: waiting for 9012 too", await _t_wait(t, "", "9012") and await _t_wait(t, "", "9011") and not await _t_wait(t, "", "9013"))
            r = await c.post(f"{BASE}/api/tickets/{X1}/approve?approved_by=9013", headers=S)
            ok("someone else cannot approve", r.status_code == 403, r.status_code)
            r = await c.post(f"{BASE}/api/tickets/{X1}/approve?approved_by=9012", headers=D)
            t = await db.tickets.find_one({"ticket_id": X1}, {"_id": 0})
            ok("1 of 2 → still waiting for 9011", r.status_code == 200 and "still waiting" in r.json().get("message", "") and t["status"] == "pending_approval" and t["pending_approval_ids"] == ["9011"] and t["pending_approval_by"] == "9011", (r.text[:200], t.get("pending_approval_ids")))
            r = await c.post(f"{BASE}/api/tickets/{X1}/approve?approved_by=9012", headers=D)
            ok("cannot approve twice", r.status_code == 403, r.status_code)
            r = await c.get(f"{BASE}/api/tickets/{X1}", headers=A)
            tl = [s for s in r.json()["ticket"]["timeline"]["steps"] if s.get("key") == "extra_approval"]
            ok("timeline: waiting for Qa-Manager (approved: Qa-Director)", tl and tl[0]["state"] == "current" and "approved:" in tl[0]["detail"], tl)
            r = await c.get(f"{BASE}/api/ticket-desk/{X1}", headers=A)
            ok("desk: waiting with 9011, everyone must approve", (r.json().get("waiting") or {}).get("employee_id") == "9011" and "everyone" in r.json()["waiting"]["label"], r.json().get("waiting"))
            r = await c.post(f"{BASE}/api/tickets/{X1}/approve?approved_by=9011", headers=M)
            t = await db.tickets.find_one({"ticket_id": X1}, {"_id": 0})
            ok("2 of 2 → back with IT", r.status_code == 200 and t["status"] == "assigned" and t["assigned_to"] == "9001" and not t.get("pending_approval_ids")
               and [p["state"] for p in t["extra_approvals"][0]["approvers"]] == ["approved", "approved"], (r.text[:200], t["status"]))
            r = await c.get(f"{BASE}/api/tickets/{X1}", headers=A)
            ok("only one round per ticket", r.json()["ticket"].get("can_ask_extra") is False)
            r = await c.post(f"{BASE}/api/tickets/{X1}/extra-approval", json={"approver_ids": ["9012"], "note": "again please"}, headers=A)
            ok("second round refused", r.status_code == 403, r.status_code)
            await c.post(f"{BASE}/api/tickets/{X2}/extra-approval", json={"approver_ids": ["9011", "9012"], "note": "costly repair"}, headers=A)
            await db.approval_requests.insert_one({"key": "qa596-r", "kind": "ticket", "ref": X2, "sub": "", "employee_id": "9011", "open": True})
            r = await c.post(f"{BASE}/api/tickets/{X2}/reject?rejected_by=9012&reason=Too%20costly", headers=D)
            t = await db.tickets.find_one({"ticket_id": X2}, {"_id": 0})
            rq = await db.approval_requests.find_one({"key": "qa596-r"})
            ok("one rejects → rejected; the other's request closed", r.status_code == 200 and t["status"] == "rejected" and t["extra_approvals"][0]["state"] == "rejected" and rq and rq["open"] is False, (r.text[:200], t["status"]))
            # ── B. store confirmation ladder ──
            s = await SC.get_settings()
            ok("ladder 0/24/48 store · 72/96/120 head · 144 escalate",
               [(k, w, h) for k, w, h in SC.ladder(s)] == [("first", "store", 0), ("store2", "store", 24), ("store3", "store", 48), ("head1", "head", 72), ("head2", "head", 96), ("head3", "head", 120), ("escalate", "escalate", 144)], SC.ladder(s))
            await db[SC.SETTINGS].update_one({"key": "main"}, {"$set": {"no_confirm_from": "2026-11-01"}}, upsert=True)
            s = await SC.get_settings()
            for tid, h in ((C1, 50), (C2, 230)):
                await db.tickets.insert_one({**base, "ticket_id": tid, "title": f"QA596 confirm {tid}", "status": "pending_confirmation", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)",
                                             "resolved_at": now - timedelta(hours=h), "resolved_by": "9001", "resolved_by_name": "QA-ADMIN (TEST)", "resolution_notes": "fixed"})
            t = await db.tickets.find_one({"ticket_id": C1}, {"_id": 0})
            rs, rh = await SC.recipients(t, s, "store"), await SC.recipients(t, s, "head")
            ok("store stage: To store mailbox, no store head", [x["email"] for x in rs["to"]] == ["barsha@nishkajewellery.com"] and not any(x["kind"] == "head" for x in rs["cc"]), rs)
            ok("head stage: To the store head, copy the store mailbox", rh["to"] and rh["to"][0]["kind"] == "head" and "barsha@nishkajewellery.com" in [x["email"] for x in rh["cc"]], rh)
            st = await SC.ladder_step(t, 50)
            ok("50 h → store3 reminder (QA: no real mail)", st and st["stage"] == "store3" and "QA" in str(st["mail"]), st)
            ok("same stage never twice", await SC.ladder_step(await db.tickets.find_one({"ticket_id": C1}, {"_id": 0}), 51) is None)
            st = await SC.ladder_step(await db.tickets.find_one({"ticket_id": C1}, {"_id": 0}), 80)
            ok("80 h → head1", st and st["stage"] == "head1" and st["who"] == "head", st)
            from routes.ticket_jobs import confirmation_state
            await db.tickets.update_one({"ticket_id": C1}, {"$set": {"resolved_at": now - timedelta(hours=80)}})
            cs = await confirmation_state(await db.tickets.find_one({"ticket_id": C1}, {"_id": 0}))
            ok("app banner: with the store head — day 1 of 3", cs and cs["stage"] == "head" and cs["stage_label"] == "With the store head — day 1 of 3", cs)
            real_people = SC.confirm_people

            async def qa_people(store):
                return [("9011", "store_manager"), ("9012", "store_head")]
            SC.confirm_people = qa_people
            try:
                st = await SC.ladder_step(await db.tickets.find_one({"ticket_id": C1}, {"_id": 0}), 150)
                again = await SC.record_no_confirm_fines(await db.tickets.find_one({"ticket_id": C1}, {"_id": 0}), s, 151)
            finally:
                SC.confirm_people = real_people
            fines = [d async for d in db[SC.FINES].find({"ticket_id": C1}, {"_id": 0})]
            ok("150 h → escalate: store manager + store head fined AED 50 each", st and st["stage"] == "escalate" and sorted(d["employee_id"] for d in fines) == ["9011", "9012"] and all(d["amount"] == 50 for d in fines), (st, fines))
            ok("fines only once", again == [] and len(fines) == 2)
            mails = (await db.tickets.find_one({"ticket_id": C1}, {"_id": 0, "confirm_mails": 1}))["confirm_mails"]
            ok("escalation mail rows (one per person: Javeed …)", any(m["stage"] == "escalate" for m in mails), [m["stage"] for m in mails])
            r = await c.get(f"{BASE}/api/mistake-fines/me", headers=M)
            d = r.json()
            ok("fine shows in the manager's fines (not a mistake)", d["fines_total"] == 50 and d["mistakes"] == 0 and any(e["kind"] == "no_confirm" for e in d["entries"]) and d["balance"]["due"] == 50, (d.get("fines_total"), d.get("mistakes")))
            fid = f"NCF-{C1}-9011"
            r = await c.post(f"{BASE}/api/mistake-fines/waive/{fid}", json={"reason": "store was closed"}, headers=A)
            d2 = (await c.get(f"{BASE}/api/mistake-fines/me", headers=M)).json()
            ok("waive the not-confirmed fine", r.status_code == 200 and d2["fines_total"] == 0, (r.text[:120], d2["fines_total"]))
            r = await c.post(f"{BASE}/api/mistake-fines/unwaive/{fid}", headers=A)
            d2 = (await c.get(f"{BASE}/api/mistake-fines/me", headers=M)).json()
            ok("unwaive brings it back", r.status_code == 200 and d2["fines_total"] == 50, d2["fines_total"])
            r = await c.get(f"{BASE}/api/mistake-fines/month", headers=A)
            row = next((x for x in r.json().get("rows") or [] if x["employee_id"] == "9012"), None)
            ok("month list shows the store head's not-confirmed fine", row and row["b_due"] == 50 and any(e["kind"] == "no_confirm" for e in row["month_entries"]), row)
            await db.tickets.update_one({"ticket_id": C2}, {"$set": {"confirm_mail_stages": {"first": now.isoformat(), "escalate": now.isoformat()}}})
            t2 = await db.tickets.find_one({"ticket_id": C2}, {"_id": 0})
            st = await SC.ladder_step(t2, 230)
            t2 = await db.tickets.find_one({"ticket_id": C2}, {"_id": 0})
            ok("escalated 230 h → daily reminder to Javeed, stays open", st and st["stage"] == "escalate_r3" and t2["status"] == "pending_confirmation", st)
            ok("one reminder a day", await SC.ladder_step(t2, 231) is None)
            from routes.ticket_jobs import run_confirmation_nudges
            jr = await run_confirmation_nudges(dry_run=True)
            row = next((x for x in jr["results"] if x["ticket_id"] == C2), {})
            ok("hourly job never closes it", row.get("action") == "none" and "auto_closed" not in jr, row)
            lk = (await SC._mint(t2, "store", "", "barsha@nishkajewellery.com")).replace(SC._base(), BASE)
            r = await c.get(lk)
            ok("store's e-mail button refused after escalation", r.status_code == 410 and "Now with Mr. Javeed" in r.text, (r.status_code, r.text[:200]))
            r = await c.post(lk, data={"action": "confirm", "rating": "5", "name": "Arjun"})
            ok("store's e-mail POST refused too", r.status_code == 410 and (await db.tickets.find_one({"ticket_id": C2}))["status"] == "pending_confirmation", r.status_code)
            lk = (await SC._mint(t2, "javeed", "9001", "")).replace(SC._base(), BASE)
            r = await c.get(lk)
            ok("Javeed's button still works", r.status_code == 200 and "tconfirm-form" in r.text and "on the store’s behalf" in r.text, r.status_code)
            r = await c.post(f"{BASE}/api/tickets/{C2}/confirm?confirmed_by=9013&rating=5", headers=S)
            ok("raiser cannot confirm in the app after escalation", r.status_code == 403 and "only" in r.text, (r.status_code, r.text[:160]))
            r = await c.post(f"{BASE}/api/tickets/{C2}/reject-resolution?rejected_by=9013&reason=still%20broken", headers=S)
            ok("raiser cannot send it back either", r.status_code == 403, r.status_code)
            r = await c.get(f"{BASE}/api/tickets/{C2}", headers=S)
            cf = r.json()["ticket"]["confirmation"]
            ok("app banner: escalated, confirmers = Javeed", cf["escalated"] and cf["confirmers"][0]["employee_id"] == "007" and cf["stage"] == "escalate" and "auto_close_ddmm" not in cf, cf)
            r = await c.post(f"{BASE}/api/tickets/{C2}/confirm?confirmed_by=9001&rating=4", headers=A)
            t2 = await db.tickets.find_one({"ticket_id": C2}, {"_id": 0})
            ok("admin confirms → closed (normal reopen rules)", r.status_code == 200 and t2["status"] == "closed" and not t2.get("no_reopen"), (r.status_code, r.text[:160]))
            r = await c.get(f"{BASE}/api/tickets/{C1}", headers=S)
            cf = r.json()["ticket"]["confirmation"]
            ok("C1 (escalated by the ladder) banner", cf["escalated"] is True, cf)
            r = await c.put(f"{BASE}/api/ticket-confirm/settings", json={"store_days": 0}, headers=A)
            ok("settings: store days 0 → 400", r.status_code == 400)
            r = await c.put(f"{BASE}/api/ticket-confirm/settings", json={"escalate_extra_ids": ["99999"]}, headers=A)
            ok("settings: unknown person → 400", r.status_code == 400)
            r = await c.put(f"{BASE}/api/ticket-confirm/settings", json={"store_emails": s["store_emails"], "head_emails": s["head_emails"], "store_days": 2, "head_days": 2,
                                                                            "escalate_extra_ids": ["107"], "no_confirm_fine": 75}, headers=A)
            d = r.json()
            ok("settings save: 2+2 days, Tharique added, AED 75", r.status_code == 200 and (d["store_days"], d["head_days"]) == (2, 2) and [p["employee_id"] for p in d["escalate_people"]] == ["007", "107"] and d["no_confirm_fine"] == 75, str(d)[:300])
            r = await c.put(f"{BASE}/api/ticket-confirm/settings", json={"store_days": 3}, headers=S)
            ok("staff cannot change it", r.status_code == 403)
            # ── C. mistake messages ──
            await restore(SC.SETTINGS, prior_sc)
            await db[F.SETTINGS].update_one({"key": "main"}, {"$set": {"alert_from": "2026-11-01"}}, upsert=True)
            code = sorted(await mistake_types())[0]
            mb = {**base, "type_code": code, "type_name": "QA mistake", "created_by": "9011", "created_by_name": "QA-MANAGER (TEST)", "status": "assigned",
                  "for_employee": {"employee_id": "9013", "name": "QA-STAFF (TEST)", "store_id": "BARSHA"}}
            for i, dt in enumerate([datetime(2026, 8, 1, 8, tzinfo=timezone.utc), datetime(2026, 10, 9, 8, tzinfo=timezone.utc), datetime(2026, 10, 16, 8, tzinfo=timezone.utc)]):
                await db.tickets.insert_one({**mb, "ticket_id": MK[i], "title": f"QA596 old {i}", "status": "closed", "created_at": dt, "mistake_alert": {"state": "old"}})
            await db.tickets.insert_one({**mb, "ticket_id": MK[3], "title": "QA596 new mistake", "created_at": now - timedelta(minutes=10)})
            await db.tickets.insert_one({**mb, "ticket_id": MK[4], "title": "QA596 waiting approval", "status": "pending_approval", "created_at": now - timedelta(minutes=5)})
            sent_wa, sent_head = [], []
            real_wa, real_ping = F._wa, TE._ping

            async def cap_wa(eid, text, tid):
                sent_wa.append((eid, text))
                return "captured"

            async def cap_ping(eid, title, message, wa, kind, tid, **k):
                sent_head.append((eid, wa))
                return {"employee_id": eid, "whatsapp": "captured"}
            F._wa, TE._ping = cap_wa, cap_ping
            try:
                res = await F.run_mistake_alerts(only_ticket=MK[3])
                res_b = await F.run_mistake_alerts(only_ticket=MK[4])
                res2 = await F.run_mistake_alerts(only_ticket=MK[3])
            finally:
                F._wa, TE._ping = real_wa, real_ping
            mine = [r for r in res["results"] + res_b["results"] if r["ticket_id"] in MK]
            ok("only the approved new mistake is messaged", [r["ticket_id"] for r in mine] == [MK[3]], [r["ticket_id"] for r in mine])
            ok("salesperson WhatsApp: no dirham, mistakes in 3 months", sent_wa and sent_wa[0][0] == "9013" and "AED" not in sent_wa[0][1] and "in the last 3 months" in sent_wa[0][1], sent_wa)
            ok("salesperson count = 4 in the last 3 months (Aug one too old; the one waiting approval counts, like the report)", sent_wa and "made 4 mistakes" in sent_wa[0][1], sent_wa)
            ok("store head WhatsApp: the real fine", sent_head and sent_head[0][0] == "170" and "Fine AED 50" in sent_head[0][1] and "Mistake #4" in sent_head[0][1], sent_head)
            ok("never twice", not [r for r in res2["results"] if r["ticket_id"] in MK])
            # ── D. Monday e-mails ──
            pv = await F.weekly_preview(only_store="BARSHA")
            ok("store e-mail → store mailbox + store head", pv and "barsha@nishkajewellery.com" in pv[0]["to_list"] and len(pv[0]["to_list"]) == 2, pv and pv[0]["to_list"])
            ok("8-week chart in the store e-mail", pv and len(pv[0]["trend"]) == 8 and "last 8 weeks" in pv[0]["html"], pv and pv[0]["trend"])
            sm = await F.summary_preview()
            ok("all-stores e-mail → Javeed, Manzoor, Shanbacker, Tharique", sorted(x["employee_id"] for x in sm["to"]) == ["007", "019", "107", "113"] and all(x["email"] for x in sm["to"]), sm["to"])
            ok("all-stores e-mail has every store + overall chart", "All stores" in sm["html"] and "BARSHA" in sm["html"] and "KARAMA" in sm["html"] and sm["html"].count("last 8 weeks") >= 3)
            res = await F.run_mistakes_summary(force=False)
            u = now + timedelta(hours=4)
            ok("not sent outside Monday 10:00", res.get("skipped") if not (u.weekday() == 0 and u.hour >= 10) else True, res)
            r = await c.post(f"{BASE}/api/mistake-fines/weekly/run-now", json={"dry_run": True, "summary": True}, headers=A)
            ok("portal preview of the all-stores e-mail", r.status_code == 200 and len(r.json()["rows"]) == 4 and all(x["status"] == "would send" for x in r.json()["rows"]), r.text[:300])
            r = await c.get(f"{BASE}/api/mistake-fines/weekly/preview/_ALL", headers=A)
            ok("all-stores HTML", r.status_code == 200 and "All stores" in r.text)
            r = await c.put(f"{BASE}/api/mistake-fines/settings", json={"summary_ids": ["007", "nope"]}, headers=A)
            ok("summary people must be employees", r.status_code == 400)
            # ── E. slip + payout ──
            await db.tickets.update_one({"ticket_id": MK[4]}, {"$set": {"status": "rejected"}})
            fb = await F.fine_balances("2026-11", {"9013": 30.0}, {"9013"})
            ok("slip balance: AED 50 fine, AED 30 incentive → 30 taken, 20 carried", fb.get("9013") and (fb["9013"]["deducted"], fb["9013"]["carried_out"]) == (30.0, 20.0), fb)
            from routes.incentive_pool import _apply_fines_to_payout, _build_payout_excel, _build_slip_pdf
            data = {"employees": [{"employee_id": "9013", "name": "QA", "branch": "BARSHA", "total_sales": 1, "total_gp": 1, "achievement_pct": 1, "gross": 140, "direct": 100, "store_pool": 30, "ho_pool": 10}],
                    "totals": {"gross": 140, "direct": 100, "store_pool": 30, "ho_pool": 10, "employees_count": 1}, "stores": [], "split": {"split_direct_pct": 75, "split_store_pool_pct": 20, "split_ho_pool_pct": 5}, "period_label": "November 2026", "ho_pool": {"amount": 10, "recipients": []}}
            await _apply_fines_to_payout(data, 2026, 11)
            e = data["employees"][0]
            ok("payout sheet: fine 50 off 100 → payable 50", (e["mistake_fine"], e["fine_carried"], e["payable_after_fines"]) == (50.0, 0.0, 50.0) and data["totals"]["mistake_fines"] == 50, e)
            try:
                x = _build_payout_excel(data)
                ok("payout Excel builds with the fines columns", len(x) > 3000)
            except Exception as ex:  # noqa: BLE001
                ok("payout Excel builds with the fines columns", False, repr(ex)[:300])
            slip = {"name": "QA", "employee_id": "9013", "branch": "BARSHA", "designation": "", "period_label": "November 2026", "target_metric": "sales", "target_amount": 1, "total_sales": 1, "total_gp": 1,
                    "achievement_pct": 100, "gp_achievement_pct": 100, "components": {"gold": 1, "other_gp": 1, "bills": 1, "pieces": 1}, "gross": 4, "direct": 30, "special_duty_days": 0, "special_duty_aed": 0,
                    "total_payout": 0, "store_pool": 1, "ho_pool": 1, "eligible": True, "split": data["split"], "fines": {"fines": 50, "carried_in": 0, "due": 50, "deducted": 30, "carried_out": 20}}
            try:
                ok("incentive slip PDF builds with the fines line", len(_build_slip_pdf(slip)) > 1500)
            except Exception as ex:  # noqa: BLE001
                ok("incentive slip PDF builds with the fines line", False, repr(ex)[:300])
            # ── F. store chain step closes that approver's reminder ──
            await db.tickets.insert_one({**base, "ticket_id": SF, "title": "QA596 chain", "status": "pending_approval", "pending_approval_by": "9011", "pending_approval_by_name": "QA-MANAGER (TEST)",
                                         "store_flow": {"steps": [{"role": "manager", "label": "Store manager", "employee_id": "9011", "name": "QA-MANAGER (TEST)", "state": "waiting"},
                                                                  {"role": "director", "label": "Store director", "employee_id": "9012", "name": "QA-DIRECTOR (TEST)", "state": "waiting"}], "current": 0, "test": True}})
            await db.approval_requests.insert_one({"key": "qa596-sf", "kind": "ticket", "ref": SF, "sub": "", "employee_id": "9011", "open": True})
            r = await c.post(f"{BASE}/api/tickets/{SF}/approve?approved_by=9011", headers=M)
            rq = await db.approval_requests.find_one({"key": "qa596-sf"})
            t = await db.tickets.find_one({"ticket_id": SF}, {"_id": 0})
            ok("manager approves → director next; manager's reminder closed", r.status_code == 200 and t["pending_approval_by"] == "9012" and rq["open"] is False, (r.text[:160], rq))
    finally:
        await restore(SC.SETTINGS, prior_sc)
        await restore(F.SETTINGS, prior_mf)
        await db.approval_requests.delete_many({"key": {"$in": ["qa596-r", "qa596-sf"]}})
        await clean()
    print("FAILS:", FAILS)


asyncio.run(main())
