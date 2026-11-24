"""pt.594 checks — before/after photos, store-director copy, resend, confirm-page photos, desk actions, leaderboard, refused-approval log.
QA tickets only (TKT-QA594-0N, is_test) + one temp non-test ticket/user for the leaderboard; everything removed at the end."""
import asyncio
import base64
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
TIDS = ["TKT-QA594-01", "TKT-QA594-02", "TKT-QA594-03"]
LB_T, LB_U = "TKT-QA594-LB1", "QA594X"
PNG = base64.b64encode(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")).decode()
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def remove():
    for t in TIDS + [LB_T]:
        for col in ("tickets", "ticket_activity", "ticket_comments", "ticket_confirm_tokens"):
            await db[col].delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
    await db.users.delete_many({"employee_id": LB_U})


async def seed():
    await remove()
    now = datetime.now(timezone.utc)
    base = {"description": "QA test ticket for pt.594.", "category": "it_hardware", "type_code": "ITH001", "type_name": "PRINTER ISSUE", "priority": "medium", "is_test": True,
            "created_by": "9013", "created_by_name": "QA-STAFF (TEST)", "routed_to_department": "IT", "department": "IT", "store_id": "BARSHA", "store_name": "BARSHA",
            "created_at": now, "updated_at": now, "attachments": []}
    await db.tickets.insert_one({**base, "ticket_id": TIDS[0], "title": "QA594 finish with photos", "status": "assigned", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)", "assigned_at": now})
    await db.tickets.insert_one({**base, "ticket_id": TIDS[1], "title": "QA594 desk remind/escalate/reassign", "status": "assigned", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)", "assigned_at": now, "escalation_level": 1})
    await db.tickets.insert_one({**base, "ticket_id": TIDS[2], "title": "QA594 approve on behalf", "status": "pending_approval", "pending_approval_by": "9011", "pending_approval_by_name": "QA-MANAGER (TEST)"})


async def tok(c, eid):
    r = await c.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def upload(c, h, tid, name, ctype, data):
    r = await c.post(f"{BASE}/api/tickets/{tid}/attachments/base64?uploaded_by=9001", json={"filename": name, "content_type": ctype, "base64_data": data}, headers=h)
    return (r.json().get("attachment") or {}).get("attachment_id")


async def main():
    from routes import ticket_store_confirm as M
    await seed()
    prior = await db[M.SETTINGS].find_one({"key": "main"}, {"_id": 0})
    await db[M.SETTINGS].update_one({"key": "main"}, {"$unset": {"head_emails.BARSHA": ""}}, upsert=True)
    t1, t2, t3 = TIDS
    try:
        async with httpx.AsyncClient(timeout=90) as c:
            A, S = await tok(c, "9001"), await tok(c, "9013")
            # 1 · finishing needs BEFORE + AFTER
            await c.post(f"{BASE}/api/tickets/{t1}/start?started_by=9001", headers=A)
            b = await upload(c, A, t1, "before.png", "image/png", PNG)
            a = await upload(c, A, t1, "after.png", "image/png", PNG)
            txt = await upload(c, A, t1, "notes.txt", "text/plain", base64.b64encode(b"hello").decode())
            q = f"{BASE}/api/tickets/{t1}/resolve?resolved_by=9001&resolution_notes=Driver%20reinstalled"
            r = await c.post(q, headers=A)
            ok("finish without photos refused", r.status_code == 400 and "BEFORE" in r.text, (r.status_code, r.text[:120]))
            r = await c.post(q + f"&before_photo={b}&after_photo={b}", headers=A)
            ok("same picture twice refused", r.status_code == 400 and "different" in r.text, r.text[:120])
            r = await c.post(q + f"&before_photo={b}&after_photo={txt}", headers=A)
            ok("non-image refused", r.status_code == 400, r.text[:120])
            t = await db.tickets.find_one({"ticket_id": t1}, {"_id": 0, "status": 1})
            ok("refusals left the ticket untouched", t["status"] == "in_progress", t["status"])
            r = await c.post(q + f"&before_photo={b}&after_photo={a}", headers=A)
            t = await db.tickets.find_one({"ticket_id": t1}, {"_id": 0})
            ok("finish with both photos", r.status_code == 200 and t["status"] == "pending_confirmation", (r.status_code, r.text[:150]))
            ok("photos stored on the ticket", (t.get("fix_photos") or {}).get("before", {}).get("attachment_id") == b and t["fix_photos"]["after"]["attachment_id"] == a, t.get("fix_photos"))
            m = (t.get("confirm_mails") or [{}])[-1]
            ok("first mail to store mailbox", m.get("to") == ["barsha@nishkajewellery.com"], m)
            ok("store director (official e-mail) copied", "mazzin.mahmood@nishkajewellery.com" in (m.get("cc") or []), m.get("cc"))
            ok("QA ticket not mailed", "QA ticket" in str(m.get("status")), m.get("status"))
            pics = await M.fix_photo_bytes(t)
            ok("photo bytes for the mail", [p[0] for p in pics] == ["fix-before", "fix-after"] and all(len(p[1]) > 20 for p in pics), [p[0] for p in pics])
            # inline images really go into the MIME message
            import routes.email_service as E
            sent = {}

            class FakeSMTP:
                def __init__(self, *a, **k): pass
                def __enter__(self): return self
                def __exit__(self, *a): return False
                def starttls(self, **k): pass
                def login(self, *a): pass
                def sendmail(self, f, to, body): sent["body"] = body
            real_prev, real_smtp, real_cfg = E._is_preview_pod, E.smtplib.SMTP, E.get_email_config
            E._is_preview_pod, E.smtplib.SMTP = (lambda: False), FakeSMTP

            async def cfg():
                return {"is_configured": True, "sender_email": "qa@example.com", "sender_password": "x", "smtp_server": "x", "smtp_port": 587}
            E.get_email_config = cfg
            try:
                await E.send_email(["qa594@example.com"], "QA594 inline", M._mail_html(t, "https://x", "first", "01/12", 0, photos=True), inline_images=pics)
            finally:
                E._is_preview_pod, E.smtplib.SMTP, E.get_email_config = real_prev, real_smtp, real_cfg
            import email as _em
            msg = _em.message_from_string(sent.get("body") or "")
            parts = list(msg.walk())
            html_part = next((x.get_payload(decode=True).decode() for x in parts if x.get_content_type() == "text/html"), "")
            cids = [x.get("Content-ID") for x in parts if x.get_content_maintype() == "image"]
            ok("mail carries the 2 inline pictures", msg.get_content_type() == "multipart/related" and cids == ["<fix-before>", "<fix-after>"] and "cid:fix-before" in html_part and "cid:fix-after" in html_part, (msg.get_content_type(), cids))
            # confirm page shows them
            link = (await M.send_confirm_mail(t1, "first"))["link"]
            p = link.split("/api/", 1)[1]
            r = await c.get(f"{BASE}/api/{p}")
            tokn = p.split("/")[2]
            ok("confirm page shows BEFORE / AFTER", "BEFORE" in r.text and f"/api/ticket-confirm/link/{tokn}/photo/after" in r.text, r.status_code)
            r = await c.get(f"{BASE}/api/ticket-confirm/link/{tokn}/photo/before")
            ok("photo opens from the link", r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"), r.status_code)
            r = await c.get(f"{BASE}/api/ticket-confirm/link/{tokn}/photo/side")
            ok("bad photo name 404", r.status_code == 404)
            r = await c.get(f"{BASE}/api/ticket-confirm/link/not-a-token/photo/before")
            ok("bad token no photo", r.status_code in (404, 410), r.status_code)
            # 2 · resend
            r = await c.post(f"{BASE}/api/ticket-confirm/{t1}/resend", headers=S)
            ok("requester cannot resend", r.status_code == 403, r.status_code)
            r = await c.post(f"{BASE}/api/ticket-confirm/{t1}/resend", headers=A)
            ok("IT resends", r.status_code == 200 and "re-sent" in r.json().get("message", ""), r.text[:150])
            r = await c.post(f"{BASE}/api/ticket-confirm/{t1}/resend", headers=A)
            ok("resend 10-min gap", r.status_code == 429, r.status_code)
            act = await db.ticket_activity.find_one({"ticket_id": t1, "action": "confirm_mail_resend"}, {"_id": 0})
            ok("resend logged under the presser", act and act.get("performed_by") == "9001", act)
            r = await c.post(f"{BASE}/api/ticket-confirm/{t2}/resend", headers=A)
            ok("resend only while waiting for store", r.status_code == 400, r.status_code)
            # 3 · desk
            r = await c.get(f"{BASE}/api/tickets?created_by=9013&viewer_id=9013&limit=100", headers=S)
            row = next((x for x in r.json().get("tickets", []) if x["ticket_id"] == t3), None)
            ok("list carries who it waits with", row and (row.get("waiting") or {}).get("employee_id") == "9011" and row["waiting"]["kind"] == "approver", row and row.get("waiting"))
            r = await c.get(f"{BASE}/api/ticket-desk/{t2}", headers=A)
            d = r.json()
            ok("desk state", r.status_code == 200 and d["can_act"] and d["waiting"]["employee_id"] == "9001" and d["actions"]["remind"]["ok"] and d["actions"]["escalate"]["ok"] and d["actions"]["reassign"]["ok"] and not d["actions"]["approve"]["ok"], d)
            ok("escalate shows next level", d["actions"]["escalate"].get("level") == 2, d["actions"]["escalate"])
            ok("reassign list has IT people", len(d.get("it_people") or []) > 0)
            r = await c.get(f"{BASE}/api/ticket-desk/{t2}", headers=S)
            ok("staff cannot open the desk", r.status_code == 403, r.status_code)
            r = await c.post(f"{BASE}/api/ticket-desk/{t2}/remind", json={"note": "please"}, headers=S)
            ok("staff cannot remind", r.status_code == 403, r.status_code)
            r = await c.post(f"{BASE}/api/ticket-desk/{t2}/remind", json={"note": "please update"}, headers=A)
            t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
            ok("remind the assignee", r.status_code == 200 and len(t.get("desk_reminders") or []) == 1 and t["desk_reminders"][0]["note"] == "please update", r.text[:150])
            r = await c.post(f"{BASE}/api/ticket-desk/{t2}/remind", json={}, headers=A)
            ok("remind 10-min gap", r.status_code == 429, r.status_code)
            r = await c.post(f"{BASE}/api/ticket-desk/{t2}/escalate", json={"note": "store waiting"}, headers=A)
            t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
            h = (t.get("escalation_history") or [{}])[-1]
            ok("escalate now", r.status_code == 200 and t["status"] == "escalated" and t["escalation_level"] == 2 and h.get("manual") and "store waiting" in h.get("reason", ""), (r.status_code, r.text[:150]))
            ok("QA escalation never pinged a real person", all("QA" in str(x.get("whatsapp") or "") or x.get("employee_id", "").startswith("9") for x in h.get("notified") or []), h.get("notified"))
            r = await c.post(f"{BASE}/api/ticket-desk/{t2}/reassign", json={"to": "9001"}, headers=A)
            ok("reassign to same person refused", r.status_code == 400, r.status_code)
            r = await c.post(f"{BASE}/api/ticket-desk/{t2}/reassign", json={"to": "9011", "note": "closer to the store"}, headers=A)
            t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
            ok("reassign", r.status_code == 200 and t["assigned_to"] == "9011" and t["status"] == "assigned" and not t.get("started_at") and (t.get("reassignments") or [{}])[-1].get("from") == "9001", (r.status_code, r.text[:150]))
            # 4 · approve on behalf + refused approval is logged
            r = await c.post(f"{BASE}/api/tickets/{t3}/approve?approved_by=9013", headers=S)
            ref = await db.ticket_activity.find_one({"ticket_id": t3, "action": "approve_refused"}, {"_id": 0})
            ok("refused approval is logged", r.status_code in (400, 403) and ref and ref.get("performed_by") == "9013", (r.status_code, ref))
            r = await c.get(f"{BASE}/api/ticket-desk/{t3}", headers=A)
            d = r.json()
            ok("desk: approve allowed, escalate explains", d["actions"]["approve"]["ok"] and not d["actions"]["escalate"]["ok"] and "approval" in d["actions"]["escalate"]["why"], d["actions"])
            r = await c.post(f"{BASE}/api/ticket-desk/{t3}/approve", json={"note": "manager on leave"}, headers=A)
            t = await db.tickets.find_one({"ticket_id": t3}, {"_id": 0})
            obo = await db.ticket_activity.find_one({"ticket_id": t3, "action": "approved_on_behalf"}, {"_id": 0})
            ok("approve on behalf", r.status_code == 200 and t["status"] != "pending_approval" and obo and "manager on leave" in obo["details"], (r.status_code, r.text[:200], t["status"]))
            r = await c.post(f"{BASE}/api/ticket-desk/{t3}/approve", json={}, headers=A)
            ok("second approve refused", r.status_code == 400, r.status_code)
            # 5 · leaderboard
            now = datetime.now(timezone.utc)
            await db.users.insert_one({"employee_id": LB_U, "name": "QA594 TEMP IT", "role": "it_engineer", "is_active": True})
            await db.tickets.insert_one({"ticket_id": LB_T, "title": "QA594 leaderboard", "status": "closed", "store_rating": 4, "rated_at": now, "store_confirmed_at": now,
                                         "resolved_by": LB_U, "resolved_by_name": "QA594 TEMP IT", "assigned_to": LB_U, "created_at": now})
            r = await c.get(f"{BASE}/api/tickets/escalation/rating-leaderboard", headers=A)
            d = r.json()
            me = next((x for x in d.get("rows") or [] if x["employee_id"] == LB_U), None)
            ok("admin sees the whole board", r.status_code == 200 and d["full"] and me and me["avg"] == 4 and me["rated"] == 1, d)
            ok("ranks in order", [x["rank"] for x in d["rows"]] == sorted(x["rank"] for x in d["rows"]) and all(d["rows"][i]["avg"] >= d["rows"][i + 1]["avg"] for i in range(len(d["rows"]) - 1)))
            r = await c.get(f"{BASE}/api/tickets/escalation/rating-leaderboard", headers=S)
            d = r.json()
            ok("staff sees no one else", r.status_code == 200 and not d["full"] and d["rows"] == [], d)
            r = await c.get(f"{BASE}/api/tickets/escalation/rating-leaderboard?month=2026-13", headers=A)
            ok("bad month 400", r.status_code == 400, r.status_code)
            r = await c.get(f"{BASE}/api/tickets/escalation/rating-leaderboard?month=2020-01", headers=A)
            ok("old month empty", r.status_code == 200 and r.json()["rows"] == [] and r.json()["month"] == "2020-01")
            import helpers.session_auth as SA
            from routes.ticket_rating import rating_leaderboard
            real = SA.current_actor
            SA.current_actor = lambda req: {"employee_id": LB_U, "role": "it_engineer", "name": "QA594 TEMP IT"}
            try:
                d = await rating_leaderboard(None, "")
            finally:
                SA.current_actor = real
            ok("IT person sees only own rank", not d["full"] and len(d["rows"]) == 1 and d["rows"][0]["employee_id"] == LB_U and d["mine"]["rank"] >= 1 and d["of"] >= 1, d)
    finally:
        if prior is not None:
            await db[M.SETTINGS].replace_one({"key": "main"}, prior, upsert=True)
        await remove()
    print("FAILS:", FAILS)


asyncio.run(main())
