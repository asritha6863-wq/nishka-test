"""pt.593 checks — store confirmation e-mail, confirm page, follow-ups, settings, comment attachments. QA tickets only (seed593)."""
import asyncio
import re
import sys
from datetime import datetime, timedelta, timezone

import httpx

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
import seed593  # noqa: E402

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, x if not c else "", flush=True)
    if not c:
        FAILS.append(n)


def path(link):
    return link.split("/api/", 1)[1]


async def tok(c, eid):
    r = await c.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD})
    return r.json()["access_token"]


async def main():
    from routes.tickets import resolve_ticket, start_ticket
    from routes import ticket_store_confirm as M
    await seed593.seed()
    t1, t2 = seed593.TIDS
    prior = await db[M.SETTINGS].find_one({"key": "main"}, {"_id": 0})
    await db[M.SETTINGS].update_one({"key": "main"}, {"$set": {"head_emails": {"BARSHA": "qa-head593@example.com"}}}, upsert=True)
    async with httpx.AsyncClient(timeout=60) as c:
        # 1 · finishing the work sends the first e-mail (QA ticket → recorded, not sent)
        await start_ticket(t1, started_by="9001")
        await resolve_ticket(t1, resolved_by="9001", resolution_notes="Printer driver reinstalled")
        t = await db.tickets.find_one({"ticket_id": t1}, {"_id": 0})
        m = (t.get("confirm_mails") or [{}])[-1]
        head = {"email": "qa-head593@example.com"}   # store head e-mail typed in the settings (none on the employee record)
        ok("status waiting for the store", t["status"] == "pending_confirmation", t["status"])
        ok("first mail to the store mailbox", m.get("stage") == "first" and m.get("to") == ["barsha@nishkajewellery.com"], m)
        ok("store head copied", m.get("cc") == ([head["email"]] if head and head.get("email") else []), m)
        ok("QA ticket never mails real people", "QA ticket" in (m.get("status") or ""), m.get("status"))
        res = await M.send_confirm_mail(t1, "first")
        link = res["link"]
        # 2 · the page
        r = await c.get(f"{BASE}/api/{path(link)}")
        ok("page opens without login", r.status_code == 200 and f"Is {t1} fixed?" in r.text and "Printer driver reinstalled" in r.text, r.status_code)
        ok("page has 5 stars + name", all(f"tconfirm-star-{n}" in r.text for n in range(1, 6)) and "tconfirm-name" in r.text)
        r = await c.post(f"{BASE}/api/{path(link)}", data={"action": "confirm", "name": "QA Arjun", "rating": ""})
        ok("stars required", r.status_code == 400 and "stars" in r.text, r.status_code)
        r = await c.post(f"{BASE}/api/{path(link)}", data={"action": "confirm", "name": "", "rating": "4"})
        ok("name required on the store link", r.status_code == 400 and "your name" in r.text, r.status_code)
        r = await c.post(f"{BASE}/api/{path(link)}", data={"action": "confirm", "name": "QA Arjun", "rating": "4", "note": "Works now"})
        t = await db.tickets.find_one({"ticket_id": t1}, {"_id": 0})
        ok("confirm closes with stars", r.status_code == 200 and t["status"] == "closed" and t.get("store_rating") == 4 and t.get("store_confirmed_via") == "email", (r.status_code, t["status"], t.get("store_rating")))
        ok("recorded who confirmed", "QA Arjun" in (t.get("store_confirmed_by_name") or "") and t.get("rated_by") == "store:BARSHA", t.get("store_confirmed_by_name"))
        r = await c.get(f"{BASE}/api/{path(link)}")
        ok("link after closing says already confirmed", "Already confirmed" in r.text and "4/5" in r.text)
        r = await c.post(f"{BASE}/api/{path(link)}", data={"action": "confirm", "name": "QA Arjun", "rating": "1"})
        t = await db.tickets.find_one({"ticket_id": t1}, {"_id": 0})
        ok("second press changes nothing", t.get("store_rating") == 4)
        # 3 · not fixed → back to IT; old link dies; new finish → old link 'out of date'
        await start_ticket(t2, started_by="9001")
        await resolve_ticket(t2, resolved_by="9001", resolution_notes="Toner replaced")
        link2 = (await M.send_confirm_mail(t2, "first"))["link"]
        r = await c.post(f"{BASE}/api/{path(link2)}", data={"action": "notfixed", "name": "QA Arjun", "note": ""})
        ok("not fixed needs a reason", r.status_code == 400 and "still wrong" in r.text)
        r = await c.post(f"{BASE}/api/{path(link2)}", data={"action": "notfixed", "name": "QA Arjun", "note": "Still printing blank pages"})
        t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
        ok("not fixed → back to IT", t["status"] == "in_progress" and t.get("resolution_rejection_reason") == "Still printing blank pages", t["status"])
        r = await c.get(f"{BASE}/api/{path(link2)}")
        ok("link while IT works again", "Back with IT" in r.text)
        await asyncio.sleep(1.2)
        await resolve_ticket(t2, resolved_by="9001", resolution_notes="Fuser replaced")
        r = await c.get(f"{BASE}/api/{path(link2)}")
        ok("old e-mail is out of date after a new finish", "out of date" in r.text)
        # 4 · follow-ups: 24 h reminder with Javeed copied, 48 h Javeed only, never twice
        jav = await db.users.find_one({"employee_id": "007"}, {"_id": 0, "email": 1})
        t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
        f = await M.mail_followups(t, 25)
        ok("24 h reminder → store + head, Javeed copied", f and f["stage"] == "remind" and f["to"] == ["barsha@nishkajewellery.com"] and jav["email"] in f["cc"], f)
        t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
        ok("reminder not sent twice", await M.mail_followups(t, 26) is None)
        f = await M.mail_followups(t, 49)
        ok("48 h → Javeed only", f and f["stage"] == "javeed" and f["to"] == [jav["email"]] and f["cc"] == [], f)
        t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
        ok("Javeed mail not sent twice", await M.mail_followups(t, 60) is None)
        r = await c.get(f"{BASE}/api/{path(f['link'])}")
        ok("Javeed's page needs no name", r.status_code == 200 and "tconfirm-name" not in r.text and "store’s behalf" in r.text)
        r = await c.post(f"{BASE}/api/{path(f['link'])}", data={"action": "confirm", "rating": "5"})
        t = await db.tickets.find_one({"ticket_id": t2}, {"_id": 0})
        ok("Javeed confirms on the store's behalf", t["status"] == "closed" and t.get("store_confirmed_by") == "007" and t.get("store_rating") == 5, (t["status"], t.get("store_confirmed_by")))
        r = await c.get(f"{BASE}/api/ticket-confirm/link/not-a-real-token")
        ok("unknown link", r.status_code == 404)
        # 5 · settings
        a, q = await tok(c, "9001"), await tok(c, "9013")
        r = await c.get(f"{BASE}/api/ticket-confirm/settings", headers={"Authorization": f"Bearer {a}"})
        d = r.json()
        ok("settings list the stores", r.status_code == 200 and any(s["branch_id"] == "BARSHA" and s["email"] == "barsha@nishkajewellery.com" for s in d["stores"]) and d["remind_hours"] == 24 and d["javeed_hours"] == 48, r.text[:200])
        ok("settings show the store head e-mail", any(s["branch_id"] == "BARSHA" and s["head_email"] == "qa-head593@example.com" for s in d["stores"]))
        r = await c.put(f"{BASE}/api/ticket-confirm/settings", headers={"Authorization": f"Bearer {a}"}, json={"store_emails": {"BARSHA": "barsha@nishkajewellery.com"}, "head_emails": {"BARSHA": "bad"}, "remind_hours": 24, "javeed_hours": 48})
        ok("bad head e-mail refused", r.status_code == 400 and "store head" in r.text, r.text[:120])
        r = await c.put(f"{BASE}/api/ticket-confirm/settings", headers={"Authorization": f"Bearer {a}"}, json={"store_emails": {"BARSHA": "not-an-email"}, "remind_hours": 24, "javeed_hours": 48})
        ok("bad e-mail refused", r.status_code == 400)
        r = await c.put(f"{BASE}/api/ticket-confirm/settings", headers={"Authorization": f"Bearer {a}"}, json={"store_emails": {"BARSHA": "x@y.com"}, "remind_hours": 50, "javeed_hours": 48})
        ok("reminder must come before Javeed", r.status_code == 400)
        r = await c.put(f"{BASE}/api/ticket-confirm/settings", headers={"Authorization": f"Bearer {q}"}, json={"store_emails": {}, "remind_hours": 24, "javeed_hours": 48})
        ok("non-admin cannot change", r.status_code in (403, 401), r.status_code)
        # 6 · comment attachments: only files on this ticket
        r = await c.post(f"{BASE}/api/tickets/{t1}/attachments/base64?uploaded_by=9001", headers={"Authorization": f"Bearer {a}"},
                         json={"filename": "shot.png", "content_type": "image/png", "base64_data": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="})
        att = r.json().get("attachment") or {}
        r = await c.post(f"{BASE}/api/tickets/{t1}/comments?created_by=9001", headers={"Authorization": f"Bearer {a}"},
                         json={"comment": "see screenshot", "attachments": [att, {"attachment_id": "ATT-FAKE", "filename": "x.png", "content_type": "image/png"}]})
        cm = await db.ticket_comments.find_one({"ticket_id": t1, "comment": "see screenshot"}, {"_id": 0})
        ok("comment keeps only this ticket's screenshot", cm and [x["attachment_id"] for x in cm["attachments"]] == [att.get("attachment_id")], cm and cm.get("attachments"))
    await seed593.remove()
    if prior:
        await db[M.SETTINGS].replace_one({"key": "main"}, prior)
    else:
        await db[M.SETTINGS].delete_one({"key": "main"})
    print("FAILS:", FAILS)

asyncio.run(main())
