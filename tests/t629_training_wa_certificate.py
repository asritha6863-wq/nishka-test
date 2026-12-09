"""pt.629 — (1) the staff (and a trainer who is not the planner) of EVERY planned training get a WhatsApp next to the app bell: when
they are put on it, when the day / time / place changes, when they are taken off, and with the day-before reminder.
(2) Certificate of Attendance (PDF) for everyone marked as attended, from My trainings — the topic, what was covered, signed by the
trainer, the Operations Head and the Chairman; the signatures are kept in the portal (Training Planner → Certificate signatures).
(The WhatsApp that goes with the 24-hour 'gone quiet' e-mail of an emergency ticket is in t628.)
NOTHING IS DELETED and no real person is written to: texts are checked in-process on in-memory collections with every send faked; over
HTTP only QA accounts (9001 / 9011 / 9012 / 9013 — none has a mobile number, so a WhatsApp that is tried reads 'no mobile') and QA tickets.
Run:  nohup python3 /app/tests/t629_training_wa_certificate.py > /tmp/t629.log 2>&1 &   (~4 min; alone)."""
import asyncio
import io
import sys
from datetime import datetime, timedelta, timezone

import requests
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import t628_training_perms_handler as t8  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/629_", u.ok
API, get, post, login, MemCol, MemDb = t8.API, t8.get, t8.post, t5.login, t5.MemCol, t5.MemDb
START = datetime.now(timezone.utc).replace(tzinfo=None)
QA = ["9001", "9011", "9012", "9013"]
REQ = "TKT-QA629-REQ"
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
FAR = (TODAY + timedelta(days=40)).isoformat()
SIGNERS = API + "/tickets/training/certificate/signers"
MADE = []


def wa(rows):
    return {r["employee_id"]: r.get("whatsapp") for r in rows}


def png():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (420, 160), "white")
    d = ImageDraw.Draw(im)
    d.line([(20, 120), (90, 30), (150, 130), (230, 40), (300, 120), (400, 60)], fill=(20, 20, 40), width=5)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def pdf_of(r):
    from pypdf import PdfReader
    page = PdfReader(io.BytesIO(r.content)).pages[0]
    return " ".join(page.extract_text().split()), len(page.images), (float(page.mediabox.width), float(page.mediabox.height))


# ───────────────────────── 1 · the texts — in memory, every send faked ─────────────────────────
async def texts_part():
    from database import db as adb
    from routes import procurement_alerts as PA, ticket_escalation as te, ticket_training as TT, whatsapp_service
    tk, notes = MemCol(), MemCol()
    real = (te.db, te.create_notification, PA._contacts, whatsapp_service.send_whatsapp_text)
    te.db = MemDb(adb, {"tickets": tk, "notifications": notes})
    sent = []

    async def bell(**kw):
        notes.rows.append(kw)

    async def contacts(q, active_only=True):
        eid = str(q.get("employee_id"))
        return [{"employee_id": eid, "name": f"NAME {eid}", "role": "employee", "mobile": None if eid == "064" else f"+97150000{eid}", "email": None}]

    async def send(mobile, text, **kw):
        sent.append((mobile, text, (kw.get("context") or {}).get("kind")))
        return {"success": True}

    plan = {"date": "2031-05-20", "start": "10:00", "end": "12:00", "place": "KARAMA", "trainer": {"employee_id": "019", "name": "NAME 019"}, "note": "The 4 Cs, with stones on the table",
            "staff": [{"employee_id": "110", "name": "NAME 110"}, {"employee_id": "064", "name": "NAME 064"}]}
    t = {"ticket_id": "TKT-T1", "title": "Diamond grading basics", "created_by": "034", "created_by_name": "RAISER", "status": "assigned",
         "training": {"planner_id": "020", "planner_name": "SUBEESH RADHAKRISHNAN", "loop_ids": ["034", "017", "020"], "plan": plan}}
    tk.rows.append(t)
    try:
        te.create_notification, PA._contacts, whatsapp_service.send_whatsapp_text = bell, contacts, send
        rows = await TT._bell(t, ["110", "064"], "🎓 You are on a training · TKT-T1", "You are expected at a training on Tue 20/05/2031, 10:00 am – 12:00 pm at KARAMA. Subeesh: The 4 Cs", "ticket_training_invite", wa=True)
        ok("someone put on a training gets the app bell AND a WhatsApp with the same words and the link — '🎓 You are on a training · TKT-T1 | You are expected at a training on "
           "Tue 20/05/2031, 10:00 am – 12:00 pm at KARAMA. … | Open: …/tickets/TKT-T1'; a person without a mobile number gets the bell only ('no mobile')",
           wa(rows) == {"110": "sent", "064": "no mobile"} and len(notes.rows) == 2 and len(sent) == 1 and sent[0][0] == "+97150000110" and sent[0][2] == "ticket_training_invite"
           and sent[0][1].startswith("🎓 You are on a training · TKT-T1 | You are expected at a training on Tue 20/05/2031, 10:00 am – 12:00 pm at KARAMA. Subeesh: The 4 Cs | Open: ")
           and sent[0][1].endswith("/tickets/TKT-T1"), (rows, sent))
        sent.clear()
        notes.rows.clear()
        rows = await TT._bell(t, ["110"], "🎓 Training plan changed · TKT-T1", "The training you attend is on …", "ticket_training_invite")
        ok("…a change of the text alone stays in the app (bell, no WhatsApp)", wa(rows) == {"110": None} and sent == [] and len(notes.rows) == 1, rows)
        notes.rows.clear()
        rows = await TT._remind(t)
        got = {m: txt for m, txt, _ in sent}
        ok("the day-before reminder: the requester (as before), the staff and the trainer get it by WhatsApp too; the others in the loop and the planner in the app only",
           wa(rows) == {"034": "sent", "017": None, "020": None, "110": "sent", "064": "no mobile", "019": "sent"} and len(notes.rows) == 6 and sorted(got) == ["+97150000019", "+97150000034", "+97150000110"]
           and got["+97150000110"].startswith("⏰ Training tomorrow · TKT-T1 | Reminder: you are expected at a training tomorrow, Tue 20/05/2031, 10:00 am – 12:00 pm at KARAMA. The 4 Cs, with stones on the table | Open: ")
           and "Reminder: you hold a training tomorrow" in got["+97150000019"] and "Reminder: your training is tomorrow" in got["+97150000034"], (wa(rows), list(got)))
        sent.clear()
        rows = await TT._tell(t, {"loop": [{"employee_id": "034"}, {"employee_id": "017"}, {"employee_id": "110"}]}, set(), "🎓 Training planned · TKT-T1", "to the requester", "to the others",
                              "ticket_training_plan", requester_whatsapp=True, wa_ids=frozenset({"110"}))
        ok("someone kept in the loop who is also on the staff list gets the plan by WhatsApp with 'You are on the list of staff to attend.'; the rest of the loop in the app only",
           wa(rows) == {"034": "sent", "017": None, "110": "sent"} and [x[1].count("You are on the list of staff to attend.") for x in sent] == [0, 1], (wa(rows), [x[1][-90:] for x in sent]))
    finally:
        te.db, te.create_notification, PA._contacts, whatsapp_service.send_whatsapp_text = real


# ───────────────────────── 2 · who gets the WhatsApp — over the API, QA accounts ─────────────────────────
def whatsapp_part(Ad, Mg, Dr, St):
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$set": {"qa_planner_id": "9012"}}, upsert=True)
    body = {"title": "QA629 Hallmark reading", "date": FAR, "start": "10:00", "end": "12:00", "place": "QA629 ROOM", "plan": "Reading hallmarks on old stock", "staff": ["9013", "9011", "9001"]}
    r = post("/tickets/training/own/start", Dr, body)
    tid = (r.json() or {}).get("ticket_id") or ""
    MADE.append(tid)
    ok("the planner starts a training: every member of staff on it is tried by WhatsApp as well as the bell (QA accounts have no mobile → 'no mobile')",
       r.status_code == 200 and wa(r.json()["notified"]) == {"9013": "no mobile", "9011": "no mobile", "9001": "no mobile"}
       and db.notifications.count_documents({"reference_id": tid, "notification_type": "ticket_training_invite", "created_at": {"$gte": START}}) == 3, (r.status_code, r.text[:300]))
    plan = lambda **kw: post(f"/tickets/{tid}/training/plan", Dr, {**{k: body[k] for k in ("date", "start", "end", "place", "plan", "staff")}, **kw})   # noqa: E731
    r1 = plan(plan="Reading hallmarks on old and new stock")
    r2 = plan(plan="Reading hallmarks on old and new stock", place="QA629 ROOM 2")
    r3 = plan(plan="Reading hallmarks on old and new stock", place="QA629 ROOM 2", date=TODAY.isoformat())
    r4 = plan(plan="Reading hallmarks on old and new stock", place="QA629 ROOM 2", date=TODAY.isoformat(), staff=["9013", "9011"])
    ok("the plan changes: a new text alone → app only; a new place → WhatsApp again; a new day → WhatsApp again; someone taken off the list is told by WhatsApp (the others are not told again)",
       [x.status_code for x in (r1, r2, r3, r4)] == [200] * 4 and wa(r1.json()["notified"]) == {"9013": None, "9011": None, "9001": None}
       and wa(r2.json()["notified"]) == {"9013": "no mobile", "9011": "no mobile", "9001": "no mobile"} and wa(r3.json()["notified"]) == wa(r2.json()["notified"])
       and wa(r4.json()["notified"]) == {"9001": "no mobile"}, [wa(x.json().get("notified") or []) for x in (r1, r2, r3, r4)])

    tr = {"planner_id": "9012", "planner_name": "QA-DIRECTOR (TEST)", "planner_department": "Retail Sales", "mode": "hand_over", "note": "", "escalated_by": "9001", "escalated_by_name": "QA-ADMIN (TEST)",
          "escalated_at": datetime.now(timezone.utc).isoformat(), "loop": [{"employee_id": "9013", "name": "QA-STAFF (TEST)", "role": "Raised the ticket"}, {"employee_id": "9001", "name": "QA-ADMIN (TEST)", "role": "Handler"}],
          "loop_ids": ["9013", "9001", "9012"], "plan": None, "history": []}
    db.tickets.replace_one({"ticket_id": REQ}, t5.ticket_doc(REQ, "QA629 product training request", status="assigned", category="hr_admin", type_code="HR007", type_name="Training request",
                                                             routed_to_department="HR Department", department="HR Department", assigned_to="9012", assigned_to_name="QA-DIRECTOR (TEST)",
                                                             assigned_at=datetime.now(timezone.utc), qa="t629", training=tr), upsert=True)   # not is_test — such tickets are kept out of every list
    req = {"date": FAR, "start": "14:00", "end": "15:00", "place": "QA629 ROOM", "plan": "Product knowledge for the new joiners", "staff": ["9001", "9011", "9013"]}
    a = post(f"/tickets/{REQ}/training/plan", Dr, req)
    b = post(f"/tickets/{REQ}/training/plan", Dr, {**req, "plan": "Product knowledge for the new joiners, part 1"})
    ok("a training planned from a helpdesk request works the same: the requester (as before), the staff — also one who is in the loop — get the WhatsApp; "
       "after a change of the text alone only the requester is written to again",
       a.status_code == 200 and b.status_code == 200 and wa(a.json()["notified"]) == {"9013": "no mobile", "9001": "no mobile", "9011": "no mobile"}
       and wa(b.json()["notified"]) == {"9013": "no mobile", "9001": None, "9011": None}, (a.text[:200], wa(b.json().get("notified") or [])))
    return tid


# ───────────────────────── 3 · the certificate ─────────────────────────
def certificate_part(Ad, Mg, Dr, St, tid):
    url = f"/tickets/{tid}/training/certificate.pdf"
    early = get(url, St)
    r = post(f"/tickets/{tid}/training/attendance", Dr, {"attended": ["9013"]})
    rows = {k: next((x for x in get("/tickets/training/home", h).json()["earlier"] if x["ticket_id"] == tid), {}) for k, h in (("came", St), ("missed", Mg), ("planner", Dr))}
    ok("before the attendance is marked there is no certificate (403); once it is, 'My trainings' offers it to who attended — not to who missed it, not to the trainer",
       early.status_code == 403 and r.status_code == 200 and [rows[k].get("certificate") for k in ("came", "missed", "planner")] == [True, False, False], (early.status_code, r.text[:150], rows))
    c = get(url, St)
    text, images, size = pdf_of(c) if c.status_code == 200 else ("", 0, (0, 0))
    locked = requests.post(API + "/login", json={"employee_id": "9013", "password": u.PW}, timeout=60).json()["user"].get("can_download")
    ok("the person who attended opens it: a PDF, one landscape A4 page — also for an employee whose other downloads are switched off",
       c.status_code == 200 and c.headers["content-type"] == "application/pdf" and c.content[:5] == b"%PDF-" and size[0] > size[1] and locked is False
       and c.headers["content-disposition"] == f'inline; filename="Training_Certificate_{tid}_9013.pdf"', (c.status_code, c.text[:200], locked))
    ok("it says: NISHKA · MOMENTOUS JEWELLERY (the wordmark of the company's own papers) · Certificate of Attendance · the name and employee ID · the topic · the day, time and place · what the training covered",
       "CERTIFICATEOFATTENDANCE" in text.replace(" ", "") and "NISHKAMOMENTOUSJEWELLERY" in text.replace(" ", "") and "This is to certify that QA-STAFF (TEST) Employee ID 9013 attended the training QA629 Hallmark reading" in text
       and f"held on {TODAY.strftime('%A, %d %B %Y')} · 10:00 am – 12:00 pm · QA629 ROOM 2" in text and "Reading hallmarks on old and new stock" in text, text[:600])
    ok("…and carries three signature boxes — the trainer of that training, the Operations Head and the Chairman — and its number",
       "QA-DIRECTOR (TEST) Trainer" in text and "JAVEED KERNDOLLY AZEEZ Operations Head" in text and "Chairman" in text and f"Certificate no. {tid}-9013" in text
       and "attendance recorded by QA-DIRECTOR (TEST) on " in text and "issued through Nishka One" in text, text[-400:])
    no = {k: get(url, h).status_code for k, h in (("missed", Mg), ("trainer", Dr), ("admin", Ad))}
    ok("nobody else gets it: who missed the training, the trainer, an admin → 403; not signed in → 401; no such training / a ticket that is not a training → 404",
       no == {"missed": 403, "trainer": 403, "admin": 403} and requests.get(API + url, timeout=60).status_code == 401
       and get("/tickets/TKT-NONE-629/training/certificate.pdf", St).status_code == 404 and get("/tickets/TKT-QA628-HR/training/certificate.pdf", St).status_code == 404, no)
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"training.plan.date": (TODAY - timedelta(days=400)).isoformat()}})
    old = {k: next((x for x in get("/tickets/training/home", h).json()["earlier"] if x["ticket_id"] == tid), None) for k, h in (("came", St), ("missed", Mg))}
    ok("a training attended more than six months ago stays in 'My trainings' with its certificate; one that was missed drops out as before",
       old["came"] and old["came"]["certificate"] is True and old["missed"] is None and get(url, St).status_code == 200, old)
    return images


def signatures_part(Ad, Dr, St, tid, images):
    real0 = (db.helpdesk_engine_settings.find_one({"key": "training"}) or {}).get("cert_signatures")
    s = get("/tickets/training/certificate/signers", Ad)
    rows = {x["employee_id"]: x for x in (s.json().get("signers") or [])} if s.status_code == 200 else {}
    ok("portal data · who signs: the planner first ('Trainer — plans the trainings'), the Operations Head, the Chairman — none has a certificate signature yet; "
       "the profile signature (purchase orders) is only offered, never taken by itself",
       s.status_code == 200 and s.json()["qa"] is True and list(rows)[0] == "9012" and rows["9012"]["label"] == "Trainer — plans the trainings" and rows["007"]["label"] == "Operations Head"
       and rows["001"]["label"] == "Chairman" and not any(x["has"] for x in rows.values()) and rows["007"]["profile"] is True and rows["9012"]["profile"] is False, s.text[:400])
    ok("only admins: an employee and the planner get 403 on the list, the upload and the sample; not signed in → 401",
       [get("/tickets/training/certificate/signers", h).status_code for h in (St, Dr)] == [403, 403] and requests.get(SIGNERS, timeout=60).status_code == 401
       and requests.post(f"{SIGNERS}/9012/signature", headers=St, files={"file": ("s.png", png(), "image/png")}, timeout=60).status_code == 403
       and get("/tickets/training/certificate/sample.pdf", St).status_code == 403)
    bad = {"not a signer": requests.post(f"{SIGNERS}/9013/signature", headers=Ad, files={"file": ("s.png", png(), "image/png")}, timeout=60),
           "not a picture": requests.post(f"{SIGNERS}/9012/signature", headers=Ad, files={"file": ("s.txt", b"hello", "text/plain")}, timeout=60),
           "unreadable": requests.post(f"{SIGNERS}/9012/signature", headers=Ad, files={"file": ("s.png", b"not a png", "image/png")}, timeout=60),
           "no profile signature": requests.post(f"{SIGNERS}/9012/use-profile", headers=Ad, timeout=60)}
    ok("refused: a person who signs no certificate · a file that is not a picture · a picture that cannot be read · 'use the profile signature' when there is none",
       [x.status_code for x in bad.values()] == [400] * 4 and bad["not a signer"].json()["detail"].startswith("Certificate signatures are kept for the trainers")
       and bad["no profile signature"].json()["detail"] == "QA-DIRECTOR (TEST) has no signature on the profile yet — upload a picture of it instead", {k: (v.status_code, v.text[:90]) for k, v in bad.items()})
    up = requests.post(f"{SIGNERS}/9012/signature", headers=Ad, files={"file": ("s.png", png(), "image/png")}, timeout=120)
    row = next((x for x in (up.json().get("signers") or []) if x["employee_id"] == "9012"), {}) if up.status_code == 200 else {}
    doc = db.helpdesk_engine_settings.find_one({"key": "training"}) or {}
    pic = get("/tickets/training/certificate/signers/9012/signature", Ad)
    ok("the admin uploads a picture of the trainer's signature: kept for certificates (who and when), shown back as a picture; a QA admin only ever changes the test set — the real one is untouched",
       up.status_code == 200 and row.get("has") is True and row.get("source") == "uploaded" and row.get("by_name") and pic.status_code == 200 and pic.headers["content-type"] == "image/png"
       and "9012" in (doc.get("qa_cert_signatures") or {}) and doc.get("cert_signatures") == real0, (up.status_code, up.text[:200]))
    c = get(f"/tickets/{tid}/training/certificate.pdf", St)
    sm = get("/tickets/training/certificate/sample.pdf", Ad)
    ok("the certificate now carries that signature above the trainer's name (one picture more than before); 'Open a sample certificate' shows the same boxes with a made-up name",
       c.status_code == 200 and pdf_of(c)[1] == images + 1 and sm.status_code == 200 and "EMPLOYEE NAME" in pdf_of(sm)[0] and pdf_of(sm)[1] == images + 1 and "QA-DIRECTOR (TEST) Trainer" in pdf_of(sm)[0],
       (c.status_code, sm.status_code))
    rm = requests.post(f"{SIGNERS}/9012/remove", headers=Ad, timeout=60)
    ok("removed again: the box shows the name only", rm.status_code == 200 and not next(x for x in rm.json()["signers"] if x["employee_id"] == "9012")["has"]
       and pdf_of(get(f"/tickets/{tid}/training/certificate.pdf", St))[1] == images and get("/tickets/training/certificate/signers/9012/signature", Ad).status_code == 404, rm.text[:150])


# ───────────────────────── 4 · the screens ─────────────────────────
async def screens(b, errs, tid):
    el = lambda pg, i: pg.locator(T(i))   # noqa: E731
    ctx, pg = await t8.app_open(b, "9013", errs)
    hits = []
    ctx.on("response", lambda r: hits.append((r.url, r.status)) if "training/certificate.pdf" in r.url else None)
    await el(pg, "module-training").first.click()
    await el(pg, f"training-mine-certificate-{tid}").first.wait_for(timeout=120000)
    other = db.tickets.find_one({"ticket_id": REQ}, {"_id": 0, "ticket_id": 1})
    ok("phone app · My trainings: the training attended has a 'Certificate' button; a training still to come has none",
       (await el(pg, f"training-mine-certificate-{tid}").first.inner_text()).strip().endswith("Certificate") and await el(pg, f"training-mine-{other['ticket_id']}").count() == 1
       and await el(pg, f"training-mine-certificate-{other['ticket_id']}").count() == 0)
    await el(pg, f"training-mine-certificate-{tid}").first.scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "my_trainings.jpg", quality=40, type="jpeg")
    await el(pg, f"training-mine-certificate-{tid}").first.click()
    for _ in range(40):
        if hits:
            break
        await pg.wait_for_timeout(500)
    ok("…pressing it opens the certificate (the PDF is fetched, 200) and does not open the ticket", bool(hits) and hits[0][1] == 200 and "/tickets/" not in pg.url, (hits[:1], pg.url))
    await ctx.close()

    ctx, pg = await t8.app_open(b, "9012", errs)
    await el(pg, "module-training").first.click()
    await el(pg, "training-start-btn").first.click()
    await el(pg, "training-plan-save").first.wait_for(timeout=60000)
    card = await el(pg, "training-start-card").first.inner_text()
    ok("phone app · the planner's form says the staff are told and reminded 'in the app and by WhatsApp'", card.count("by WhatsApp") == 2, card[:300])
    await ctx.close()

    ctx, pg = await u.portal(b, "9001", errs)
    await pg.wait_for_timeout(2500)
    await u.go(pg, "training-planner", T("tc-sign-row-9012"))
    txt = await pg.inner_text(T("tc-card"))
    ok("portal · Training Planner has 'Certificate signatures': the trainer, the Operations Head and the Chairman, each 'No signature yet', with 'Upload a signature' and 'Open a sample certificate'",
       "Certificate signatures" in txt and await pg.locator(T("tc-sign-row-007")).count() == 1 and await pg.locator(T("tc-sign-row-001")).count() == 1 and await pg.is_visible(T("tc-sample"))
       and await pg.inner_text(T("tc-sign-status-9012")) == "No signature yet" and await pg.is_visible(T("tc-sign-upload-9012")) and await pg.locator(T("tc-sign-profile-007")).count() == 1
       and await pg.locator(T("tc-sign-profile-9012")).count() == 0, txt[:300])
    await pg.set_input_files(T("tc-sign-file-9012"), {"name": "sign.png", "mimeType": "image/png", "buffer": png()})
    await pg.wait_for_function("document.querySelector('[data-testid=\"tc-msg\"]').textContent.startsWith('Signature saved')", timeout=60000)
    await pg.wait_for_selector(T("tc-sign-img-9012"), timeout=60000)
    await pg.wait_for_function("(document.querySelector('[data-testid=\"tc-sign-img-9012\"]') || {}).naturalWidth > 0", timeout=60000)
    ok("portal · a picture is uploaded for the trainer: 'Signature on file', the picture is shown, the message says it is on every certificate from now on",
       await pg.inner_text(T("tc-sign-status-9012")) == "Signature on file" and (await pg.inner_text(T("tc-msg"))).startswith("Signature saved") and await pg.is_visible(T("tc-sign-remove-9012")))
    await pg.locator(T("tc-card")).scroll_into_view_if_needed()
    await pg.screenshot(path=SS + "portal_signatures.jpg", quality=40, type="jpeg")
    await pg.click(T("tc-sign-remove-9012"))
    await pg.wait_for_function("document.querySelector('[data-testid=\"tc-sign-status-9012\"]').textContent === 'No signature yet'", timeout=60000)
    ok("portal · removed again: 'No signature yet'", (await pg.inner_text(T("tc-msg"))) == "Signature removed." and await pg.locator(T("tc-sign-img-9012")).count() == 0)
    await ctx.close()


async def main():
    errs = []
    s0 = db.helpdesk_engine_settings.find_one({"key": "training"}) or {}
    tid = ""
    try:
        await texts_part()
        ok("the in-memory part wrote nothing real: no bell for TKT-T1", db.notifications.count_documents({"reference_id": "TKT-T1"}) == 0)
        Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
        tid = whatsapp_part(Ad, Mg, Dr, St)
        images = certificate_part(Ad, Mg, Dr, St, tid)
        signatures_part(Ad, Dr, St, tid, images)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await screens(b, errs, tid)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e)[:300])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc)
        db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": "", "qa_cert_signatures.9012": ""}})
        db.tickets.update_many({"$or": [{"ticket_id": REQ}, {"training.own": True, "created_by": {"$in": QA}}]}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})
        s1 = db.helpdesk_engine_settings.find_one({"key": "training"}) or {}
        told_real = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}, "$or": [{"reference_id": REQ}, {"reference_id": {"$regex": "^TKT-QA-TR-"}}]})
        ok("clean-up: the QA trainings are closed, the QA planner stand-in and the test signature are removed; the real certificate signatures, the real planner and every real person are untouched",
           db.tickets.count_documents({"training.own": True, "created_by": {"$in": QA}, "status": {"$ne": "closed"}}) == 0 and db.tickets.find_one({"ticket_id": REQ})["status"] == "closed" and told_real == 0
           and "qa_planner_id" not in s1 and not (s1.get("qa_cert_signatures") or {}).get("9012") and s1.get("cert_signatures") == s0.get("cert_signatures") and s1.get("planner_id") == s0.get("planner_id"), told_real)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
