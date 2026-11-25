"""pt.598 checks — scheme report date / direct count / pending-first sort · PO supplier contacts required + bounce pinned on the PO ·
full manual only for signed-in admins · Travel / SOPs / Assessments guides · 3-question quiz (first try kept) · new-joiner pack.
QA data only (temp PO PO-2099-9598 + supplier, temp user QA598J, QA views / joiners); cleans up after itself."""
import asyncio
import copy
import re
import sys
from datetime import datetime, timezone

import httpx

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
QA = ["9001", "9011", "9012", "9013", "QA598J"]
PO_ID, PO_NUM, SUP_ID, BATCH = "QA598-PO", "PO-2099-9598", "QA598-SUP", "QA598-BATCH"
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def login(c, eid):
    return {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD})).json()["access_token"]}


async def clean():
    await db.tutorial_views.delete_many({"employee_id": {"$in": QA}})
    await db.tutorial_joiners.delete_many({"employee_id": {"$in": QA}})
    await db.users.delete_one({"employee_id": "QA598J"})
    await db.proc_purchase_orders.delete_one({"po_id": PO_ID})
    await db.proc_suppliers.delete_one({"supplier_id": SUP_ID})
    await db.scheme_upload_batches.delete_one({"batch_id": BATCH})


async def scheme_part(c, A):
    from routes.scheme_targets import fix_report_dates, report_as_of
    up = datetime(2026, 11, 25, 8, 38, tzinfo=timezone.utc)
    ok("as-of = newest paid date, never later than the day before upload",
       report_as_of(["2026-11-24", "2026-11-25"], up) == "2026-11-24" and report_as_of(["2026-11-20"], up) == "2026-11-20" and report_as_of([], up) == "2026-11-24")
    await db.scheme_upload_batches.insert_one({"batch_id": BATCH, "uploaded_at": up.replace(tzinfo=None), "report_as_of": "2026-11-25", "qa": True})
    await fix_report_dates()
    b = await db.scheme_upload_batches.find_one({"batch_id": BATCH})
    ok("old batch dated the upload day is moved to the day before", b and b["report_as_of"] == "2026-11-24", b and b.get("report_as_of"))
    nums = {}
    for st in ("open", "completed", ""):
        r = await c.get(f"{BASE}/api/scheme-customers?limit=5&sort=due" + (f"&state={st}" if st else ""), headers=A)
        nums[st or "all"] = r.json().get("direct_count")
    ok("'no salesperson' count follows the tab", nums["open"] < nums["all"] and nums["completed"] < nums["all"], nums)
    from routes.scheme_payouts import SORTS
    ok("default sort puts Pending 1st payment first", SORTS["due"][0] == ("crm.list_rank", 1))
    d = await db.scheme_incentives.find_one({"crm.list_rank": {"$exists": True}}, {"_id": 0, "crm": 1})
    ok("list rank stored (pending 0, others rank+1)", d and d["crm"]["list_rank"] == (0 if d["crm"]["state"] == "pending" else d["crm"]["rank"] + 1), d and d["crm"])


async def po_part(c, A):
    from fastapi import HTTPException
    from routes import procurement_inbox as inbox, procurement_po_docs as po_docs
    tpl = await db.proc_purchase_orders.find_one({"status": {"$in": ["issued", "draft"]}}, {"_id": 0})
    po = copy.deepcopy(tpl)
    po.update({"po_id": PO_ID, "number": PO_NUM, "status": "draft", "supplier_id": SUP_ID, "history": [], "supplier_whatsapps": [], "qa": True,
               "supplier": {**(tpl.get("supplier") or {}), "name": "QA598 Supplier", "email": "", "phone": "", "whatsapp": ""},
               "supplier_emails": [{"at": datetime.now(timezone.utc), "to": "wrong.addr@qa598.test", "to_list": ["wrong.addr@qa598.test"], "status": "sent", "by": {"employee_id": "9001", "name": "QA"}}]})
    po.pop("email_problem", None)
    await db.proc_purchase_orders.insert_one(dict(po))
    await db.proc_suppliers.insert_one({"supplier_id": SUP_ID, "name": "QA598 Supplier", "name_lc": "qa598 supplier", "email": "", "phone": "", "qa": True})
    cts = await po_docs.supplier_contacts(po)
    ok("contacts: all three missing", cts["missing"] == ["e-mail", "mobile number", "WhatsApp number"], cts)
    import routes.procurement as proc
    from routes import procurement_po_approval as appr
    saved = (po_docs.require_signatures, appr.require_approved)
    po_docs.require_signatures, appr.require_approved = (lambda *a, **k: None), (lambda *a, **k: None)
    try:
        await proc.issue_core(po, {"employee_id": "9001", "name": "QA"}, {}, proc.ActionIn(payment_due_date="2026-12-01"))
        ok("issue blocked without contacts", False, "issued")
    except HTTPException as e:
        ok("issue blocked without contacts", e.status_code == 400 and "e-mail" in e.detail and "WhatsApp" in e.detail, e.detail)
    finally:
        po_docs.require_signatures, appr.require_approved = saved
    ok("PO still draft", (await db.proc_purchase_orders.find_one({"po_id": PO_ID}))["status"] == "draft")
    r = await c.get(f"{BASE}/api/procurement/purchase-orders/{PO_ID}", headers=A)
    ok("PO page lists the missing contacts", r.status_code == 200 and r.json()["supplier_contacts"]["missing"] == ["e-mail", "mobile number", "WhatsApp number"], r.text[:200])
    r = await c.put(f"{BASE}/api/procurement/purchase-orders/{PO_ID}/supplier-contacts", headers=A, json={"email": "bad email", "phone": "0501234567", "whatsapp": "0501234567"})
    ok("bad e-mail refused", r.status_code == 400, r.text[:150])
    r = await c.put(f"{BASE}/api/procurement/purchase-orders/{PO_ID}/supplier-contacts", headers=A, json={"email": "sales@qa598.test", "phone": "0501234567", "whatsapp": "12"})
    ok("bad WhatsApp refused", r.status_code == 400 and "WhatsApp" in r.json()["detail"], r.text[:150])
    r = await c.put(f"{BASE}/api/procurement/purchase-orders/{PO_ID}/supplier-contacts", headers=A, json={"email": "sales@qa598.test", "phone": "050 123 4567", "whatsapp": "+971 55 765 4321"})
    ok("contacts saved", r.status_code == 200 and r.json()["changed"] and r.json()["po"]["supplier_contacts"]["missing"] == [], r.text[:200])
    sup = await db.proc_suppliers.find_one({"supplier_id": SUP_ID})
    ok("saved on the supplier card too", sup["email"] == "sales@qa598.test" and sup["whatsapp"] == "+971 55 765 4321")
    ok("WhatsApp number is used for WhatsApp", po_docs._supplier_phone(await db.proc_purchase_orders.find_one({"po_id": PO_ID}), sup) == "971557654321")
    ok("bounce detection", inbox.is_bounce("Undeliverable: Purchase Order PO-2099-9598 — Nishka", "postmaster@nishka.ae", "")
       and not inbox.is_bounce("Delivery Status Notification (Delay)", "postmaster@x.com", "")
       and not inbox.is_bounce("RE: Purchase Order PO-2099-9598", "sales@supplier.com", "Confirmed, delivery Monday"))
    told = []

    async def fake_tell(po_, prob, verb):
        told.append((po_["number"], prob["to"], verb))
    saved_tell = po_docs._tell_email_problem
    po_docs._tell_email_problem = fake_tell
    try:
        ndr = ("Your message to wrong.addr@qa598.test couldn't be delivered.\nwrong.addr wasn't found at qa598.test.\n"
               "Remote server returned '550 5.1.10 RESOLVER.ADR.RecipientNotFound'\nOriginal subject: Purchase Order PO-2099-9598")
        r1 = await inbox.handle_mail({"subject": "Undeliverable: Purchase Order PO-2099-9598 — Nishka Jewellery LLC", "sender": "postmaster@nishkajewellery.com",
                                      "sender_name": "Microsoft Outlook", "text": ndr, "received": datetime.now(timezone.utc).isoformat()}, "nishkajewellery.com")
        await asyncio.sleep(0.5)
    finally:
        po_docs._tell_email_problem = saved_tell
    p2 = await db.proc_purchase_orders.find_one({"po_id": PO_ID})
    ok("bounce pinned on the PO", r1["status"] == "bounced" and p2.get("email_problem", {}).get("kind") == "bounced" and p2["email_problem"]["to"] == "wrong.addr@qa598.test"
       and "couldn't be delivered" in p2["email_problem"]["reason"], (r1, p2.get("email_problem")))
    ok("bounce in the PO history + PO people told", any(h.get("action") == "email_failed" for h in p2["history"]) and told == [(PO_NUM, "wrong.addr@qa598.test", "bounced back")], told)
    r = await c.get(f"{BASE}/api/procurement/purchase-orders/{PO_ID}", headers=A)
    ok("PO page shows the problem", r.json().get("email_problem", {}).get("kind") == "bounced")


async def manual_part(c, A, S):
    r = await c.get(f"{BASE}/api/portal-assets/manual.js")
    ok("manual file no longer public", r.status_code == 404, r.status_code)
    r = await c.get(f"{BASE}/api/portal-manual.js")
    ok("locked manual needs sign-in", r.status_code in (401, 403), r.status_code)
    r = await c.get(f"{BASE}/api/portal-manual.js", headers=S)
    ok("staff cannot load the manual", r.status_code == 403, r.status_code)
    r = await c.get(f"{BASE}/api/portal-manual.js", headers=A)
    ok("admin loads the manual", r.status_code == 200 and "function renderManual" in r.text, r.status_code)
    r = await c.get(f"{BASE}/api/portal-assets/tutorials-admin.js")
    ok("other portal files still load", r.status_code == 200)


async def tutorial_part(c, A, M, S):
    import os
    from helpers.tutorial_content import TUTORIALS
    imgs = [s["image"] for t in TUTORIALS for s in t["steps"] if s.get("image")]
    ok("every guide image exists", all(os.path.exists(f"/app/backend/tutorial_assets/{i}") for i in imgs), [i for i in imgs if not os.path.exists(f"/app/backend/tutorial_assets/{i}")])
    ok("8 guides, each with 3 questions", len(TUTORIALS) == 8 and all(len(t["quiz"]) == 3 and all(0 <= q["answer"] < len(q["options"]) for q in t["quiz"]) for t in TUTORIALS))
    r = await c.get(f"{BASE}/api/tutorials", headers=S)
    keys = [t["key"] for t in r.json()["tutorials"]]
    ok("staff 9013 sees Travel, SOPs, Assessments", {"travel", "sops", "assessments"} <= set(keys) and "procurement" not in keys, keys)
    r = await c.get(f"{BASE}/api/tutorials", headers=M)
    keys = [t["key"] for t in r.json()["tutorials"]]
    ok("manager 9011 sees Travel, not SOPs / Assessments", "travel" in keys and "sops" not in keys and "assessments" not in keys, keys)
    r = await c.get(f"{BASE}/api/tutorials/sops", headers=M)
    ok("manager cannot open the SOP guide", r.status_code == 403, r.status_code)
    r = await c.get(f"{BASE}/api/tutorials/travel", headers=S)
    d = r.json()
    ok("travel guide opens with quiz (no answers sent)", r.status_code == 200 and len(d["steps"]) == 10 and len(d["quiz"]) == 3 and "answer" not in d["quiz"][0] and d["my_quiz"] is None, str(d)[:200])
    r = await c.post(f"{BASE}/api/tutorials/travel/quiz", headers=S, json={"answers": [0, 1]})
    ok("quiz needs all answers", r.status_code == 400)
    r = await c.post(f"{BASE}/api/tutorials/travel/quiz", headers=S, json={"answers": [0, 0, 1], "lang": "en"})
    q1 = r.json()
    ok("first try scored + right answers shown", r.status_code == 200 and q1["score"] == 2 and q1["right"] == [True, False, True] and q1["correct"] == [0, 1, 1] and not q1["passed"], q1)
    r = await c.post(f"{BASE}/api/tutorials/travel/quiz", headers=S, json={"answers": [0, 1, 1]})
    q2 = r.json()
    ok("retry is practice — first try kept", q2["passed"] and q2["first"]["score"] == 2 and q2["attempts"] == 2, q2)
    r = await c.get(f"{BASE}/api/tutorials", headers=S)
    row = next(t for t in r.json()["tutorials"] if t["key"] == "travel")
    ok("list shows quiz 2/3", row["quiz"] and row["quiz"]["score"] == 2 and row["quiz_total"] == 3, row)
    r = await c.get(f"{BASE}/api/tutorials/admin/quiz/travel", headers=A)
    d = r.json()
    me = next((p for p in d.get("people", []) if p["employee_id"] == "9013"), None)
    ok("admin quiz results: person + missed question", r.status_code == 200 and me and me["score"] == 2 and me["missed"] == [d["questions"][1]["q"]] and d["questions"][1]["wrong"] >= 1, str(d)[:300])
    r = await c.get(f"{BASE}/api/tutorials/admin/quiz/travel", headers=S)
    ok("staff cannot see quiz results", r.status_code == 403)
    r = await c.get(f"{BASE}/api/tutorials/admin/status", headers=A)
    trow = next(t for t in r.json()["tutorials"] if t["key"] == "travel")
    ok("status counts quiz taken / all right", trow["quiz_taken"] >= 1 and "quiz_full" in trow, trow)


async def joiner_part(c, A):
    from helpers.uae_date import uae_now
    from routes import tutorials as tu
    today = uae_now().strftime("%Y-%m-%d")
    y, m, d = today.split("-")
    ok("first day rules", tu.first_day_today({"date_of_joining": today}, today) and tu.first_day_today({"date_of_joining": f"{d}/{m}/{y}"}, today)
       and not tu.first_day_today({"date_of_joining": "2023-09-23", "created_at": datetime(2026, 3, 1)}, today)
       and tu.first_day_today({"date_of_joining": "2026-01-01", "created_at": datetime.now(timezone.utc).replace(tzinfo=None)}, today)
       and not tu.first_day_today({"date_of_joining": "2099-01-01", "created_at": datetime.now(timezone.utc).replace(tzinfo=None)}, today))
    tpl = await db.users.find_one({"employee_id": "9013"}, {"_id": 0})
    u = {**tpl, "employee_id": "QA598J", "name": "QA598 JOINER", "date_of_joining": today, "is_test_account": False, "created_at": datetime(2026, 1, 1)}
    for k in ("mobile", "phone", "whatsapp_number", "email", "official_email", "personal_email"):
        u.pop(k, None)
    await db.users.insert_one(u)
    due = await tu.due_joiners(today)
    ok("new joiner found on day one", any(x["employee_id"] == "QA598J" for x in due), [x["employee_id"] for x in due])
    pinged = []
    import routes.ticket_escalation as te
    saved = te._ping

    async def fake_ping(eid, title, msg, wa, kind, ref, whatsapp=True, reference_type="ticket"):
        pinged.append((eid, reference_type, wa))
        return {"whatsapp": "fake"}
    te._ping = fake_ping
    try:
        res = await tu.send_joiner_pack(await db.users.find_one({"employee_id": "QA598J"}, {"_id": 0}))
        again = await tu.send_joiner_pack(await db.users.find_one({"employee_id": "QA598J"}, {"_id": 0}))
    finally:
        te._ping = saved
    ok("pack sent with their guides (bell opens the guide list)", res["status"] == "sent" and "travel" in res["keys"] and pinged and pinged[0][1] == "tutorials"
       and "Request business travel" in pinged[0][2], (res, pinged[:1]))
    ok("never sent twice", again["status"] == "already sent" and len(pinged) == 1)
    ok("not due again", not any(x["employee_id"] == "QA598J" for x in await tu.due_joiners(today)))
    r = await c.get(f"{BASE}/api/tutorials/admin/joiners", headers=A)
    j = next((x for x in r.json().get("joiners", []) if x["employee_id"] == "QA598J"), None)
    ok("admin joiner list shows guides + progress", r.status_code == 200 and j and len(j["guides"]) == len(res["keys"]) and "enabled" in r.json()["settings"], str(r.json())[:200])
    r = await c.post(f"{BASE}/api/tutorials/admin/joiners/send", headers=A, json={"employee_id": "9013", "dry_run": True})
    ok("send by hand: preview of guides", r.status_code == 200 and "Request business travel" in r.json()["guides"], r.text[:200])
    before = await tu.joiner_settings()
    r = await c.put(f"{BASE}/api/tutorials/admin/joiners/settings", headers=A, json={"enabled": False, "hour": 9})
    ok("settings saved", r.status_code == 200 and r.json()["settings"] == {"enabled": False, "hour": 9})
    r = await c.put(f"{BASE}/api/tutorials/admin/joiners/settings", headers=A, json={"enabled": True, "hour": 30})
    ok("odd hour refused", r.status_code == 400)
    await c.put(f"{BASE}/api/tutorials/admin/joiners/settings", headers=A, json=before)


async def main():
    await clean()
    try:
        async with httpx.AsyncClient(timeout=180) as c:
            A, M, S = await login(c, "9001"), await login(c, "9011"), await login(c, "9013")
            for part in (scheme_part(c, A), po_part(c, A), manual_part(c, A, S), tutorial_part(c, A, M, S), joiner_part(c, A)):
                try:
                    await part
                except Exception as e:  # noqa: BLE001
                    import traceback
                    traceback.print_exc()
                    ok("part crashed", False, repr(e))
    finally:
        await clean()
    print("FAILS:", FAILS)


asyncio.run(main())
