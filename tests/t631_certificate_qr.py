"""pt.631 — the QR code on every training certificate: scanned by anyone, with no sign-in, it opens a page that says whether the
paper is genuine and shows everything printed on it (the owner's choice), read from the records at that moment.
  • the code is on the attendee's certificate, the trainer's Certificate of Conducting, the copy HR opens from the report, the sample
  • a code the server did not make → 'Not a Nishka certificate', nothing shown · attendance taken back / training cancelled → 'No longer valid'
NOTHING IS DELETED and no real training or person is written to: QA accounts only (9001 / 9011 / 9012 / 9013) and one QA training,
closed at the end. The QR code is really read (zxing-cpp — `pip install zxing-cpp`, a test-only package, NOT in requirements.txt).
The link in the code starts with PUBLIC_BASE_URL (the live api domain); the test opens the same path on this pod.
Run:  nohup python3 /app/tests/t631_certificate_qr.py > /tmp/t631.log 2>&1 &   (~1.5 min; alone)."""
import asyncio
import html
import io
import re
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import dotenv_values, load_dotenv
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import t628_training_perms_handler as t8  # noqa: E402
import t629_training_wa_certificate as t9  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, T, FAILS, SS, ok = u.db, u.BASE, u.T, u.FAILS, "/tmp/631_", u.ok
API, get, post, login, pdf_of = t8.API, t8.get, t8.post, t5.login, t9.pdf_of
PUBLIC = (dotenv_values("/app/backend/.env").get("PUBLIC_BASE_URL") or BASE).rstrip("/")
START = datetime.now(timezone.utc).replace(tzinfo=None)
TODAY = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
QA = ["9001", "9011", "9012", "9013"]
COVERED = "Reading a hallmark & checking purity <on the piece>"   # & < > must come through unharmed
TITLE = "QA631 Hallmark reading"


def link_of(r) -> list:
    """Where a tap on the QR code leads when the certificate is open on a screen."""
    from pypdf import PdfReader
    page = PdfReader(io.BytesIO(r.content)).pages[0]
    return [a.get_object()["/A"]["/URI"] for a in page.get("/Annots") or [] if "/URI" in (a.get_object().get("/A") or {})]


def scan(r, dpi=150) -> list:
    """What a phone camera reads: the page as a picture, the QR code decoded."""
    import fitz
    import zxingcpp
    from PIL import Image
    pix = fitz.open(stream=r.content, filetype="pdf")[0].get_pixmap(dpi=dpi)
    return [x.text for x in zxingcpp.read_barcodes(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))]


def here(url: str) -> str:
    return BASE + url[len(PUBLIC):] if url.startswith(PUBLIC) else url


def seen(r) -> str:
    """The words of a page."""
    body = re.sub(r"<(style|svg)[\s\S]*?</\1>", " ", r.text)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


def result(r) -> str:
    m = re.search(r'data-testid="cert-check-result">([^<]*)', r.text)
    return html.unescape(m.group(1)) if m else ""


def api_part(Ad, Mg, Dr, St):
    from routes import ticket_training_verify as VERIFY
    db.helpdesk_engine_settings.update_one({"key": "training"}, {"$set": {"qa_planner_id": "9012"}}, upsert=True)
    r = post("/tickets/training/own/start", Dr, {"title": TITLE, "date": TODAY.isoformat(), "start": "10:00", "end": "12:00", "place": "QA631 ROOM", "plan": COVERED, "staff": ["9013", "9011"]})
    tid = (r.json() or {}).get("ticket_id") or ""
    a = post(f"/tickets/{tid}/training/attendance", Dr, {"attended": ["9013"]})
    sg = {x["employee_id"]: x for x in get("/tickets/training/certificate/signers", Ad).json()["signers"]}
    shown = lambda *ids: sum(1 for i in ids if sg[i]["shows"])   # noqa: E731
    url = f"/tickets/{tid}/training/certificate.pdf"
    day = TODAY.strftime("%A, %d %B %Y")

    c = get(url, St)
    text, images, size = pdf_of(c) if c.status_code == 200 else ("", 0, (0, 0))
    links = link_of(c) if c.status_code == 200 else []
    mine = links[0] if links else ""
    ok("the certificate of who attended has a QR code in the corner with 'Scan to verify'; it stays one landscape page with the same pictures (the code is drawn, not a picture)",
       r.status_code == 200 and a.status_code == 200 and c.status_code == 200 and "Scan to verify" in text and images == 1 + shown("9012", "007", "001") and size[0] > size[1]
       and f"Certificate no. {tid}-9013" in text, (r.status_code, a.status_code, c.status_code, images, text[-200:]))
    ok("a camera reads the code (page as a picture at 150 and at 110 dpi): the link is <api>/api/cert/<training>/<employee>/<20-letter code> — the same link a tap on the code opens on a screen",
       scan(c) == [mine] == scan(c, 110) and re.fullmatch(re.escape(f"{PUBLIC}/api/cert/{tid}/9013/") + "[0-9a-f]{20}", mine) is not None and len(links) == 1, (scan(c), links))

    p = requests.get(here(mine), timeout=60)
    words = seen(p)
    ok("scanned with NO sign-in: 'Genuine certificate', checked now — and everything printed on the paper: Certificate of Attendance, the name, the employee ID, the training, day · time · place, "
       "what it covered, who signed it, the certificate number and who recorded the attendance",
       p.status_code == 200 and result(p) == "Genuine certificate" and "On record at Nishka Jewellery — checked on " + TODAY.strftime("%d/%m/%Y") in words
       and "Certificate of Attendance This is to certify that QA-STAFF (TEST) Employee ID 9013 attended the training " + TITLE in words
       and f"held on {day} · 10:00 am – 12:00 pm · QA631 ROOM" in words and "staff attended" not in words and "What the training covered " + COVERED in words
       and "Signed by QA-DIRECTOR (TEST) Trainer" in words and " Operations Head" in words and " Chairman" in words
       and f"Certificate no. {tid}-9013 · attendance recorded by QA-DIRECTOR (TEST) on {TODAY.strftime('%d/%m/%Y')} · issued through Nishka One" in words, (p.status_code, words[:900]))
    ok("the page is not kept by browsers or search engines and the '&', '<', '>' of the training text are shown as text",
       "no-store" in p.headers.get("cache-control", "") and "noindex" in p.headers.get("x-robots-tag", "") and p.headers["content-type"].startswith("text/html")
       and "&amp; checking purity &lt;on the piece&gt;" in p.text and "<on the piece>" not in p.text, dict(p.headers))
    on_paper = [x for x in ("QA-STAFF (TEST)", "Employee ID 9013", TITLE, f"held on {day} · 10:00 am – 12:00 pm · QA631 ROOM", f"Certificate no. {tid}-9013 · attendance recorded by QA-DIRECTOR (TEST)") if x in text]
    ok("…the same words as on the PDF itself", len(on_paper) == 5 and all(x in words for x in on_paper), on_paper)

    h = get(url, Dr)
    hl = link_of(h) if h.status_code == 200 else []
    hp = requests.get(here(hl[0]), timeout=60) if hl else None
    hw = seen(hp) if hp is not None else ""
    ok("the trainer's Certificate of Conducting has its own code; scanned: 'Certificate of Conducting … conducted the training … · 1 staff attended', number …-T, signed by the Operations Head "
       "and the Chairman (not by himself)",
       hl == scan(h) and hl[0].startswith(f"{PUBLIC}/api/cert/{tid}/9012/") and hl[0] != mine and hp.status_code == 200 and result(hp) == "Genuine certificate"
       and "Certificate of Conducting This is to certify that QA-DIRECTOR (TEST) Employee ID 9012 conducted the training " + TITLE in hw
       and f"held on {day} · 10:00 am – 12:00 pm · QA631 ROOM · 1 staff attended" in hw and f"Certificate no. {tid}-9012-T" in hw and "Trainer" not in hw.split("Signed by")[1]
       and "Operations Head" in hw and "Chairman" in hw, (hl, hw[:600]))
    hr = get(f"/tickets/{tid}/training/certificates/9013.pdf", Ad)
    ok("the copy HR opens from the attendance report carries the very same code as the employee's own", hr.status_code == 200 and link_of(hr) == [mine] == scan(hr), (hr.status_code, link_of(hr) if hr.status_code == 200 else ""))

    path = here(mine)
    stem, code = path.rsplit("/", 1)
    other = here(hl[0]).rsplit("/", 1)[1]
    bad = {"one letter changed": requests.get(f"{stem}/{code[:-1]}{'0' if code[-1] != '0' else '1'}", timeout=60),
           "the trainer's code on the attendee": requests.get(f"{stem}/{other}", timeout=60),
           "this code on somebody else": requests.get(f"{BASE}/api/cert/{tid}/9011/{code}", timeout=60),
           "this code on another training": requests.get(f"{BASE}/api/cert/TKT-QA631-NONE/9013/{code}", timeout=60),
           "letters that are no code": requests.get(f"{stem}/ø-not-a-code-ø", timeout=60),
           "a very long one": requests.get(f"{stem}/{'a' * 600}", timeout=60)}
    ok("a code the server did not make → 'Not a Nishka certificate' (404) and NOTHING about the person or the training is shown — changed by one letter, another certificate's code, "
       "another person, another training, nonsense",
       all(x.status_code == 404 and result(x) == "Not a Nishka certificate" and "QA-STAFF" not in x.text and "QA631" not in x.text and "9013" not in seen(x) for x in bad.values()),
       {k: (v.status_code, result(v)) for k, v in bad.items()})
    missed = requests.get(f"{BASE}/api/cert/{tid}/9011/{VERIFY.code_for(tid, '9011')}", timeout=60)
    ok("who missed the training has no certificate — even with a code made for them the page says 'No longer valid' (410) and shows no name",
       missed.status_code == 410 and result(missed) == "No longer valid" and "QA-MANAGER" not in missed.text and "QA631" not in missed.text, (missed.status_code, result(missed)))
    need = {"the page without the code": requests.get(stem, timeout=60).status_code, "the PDF without sign-in": requests.get(API + url, timeout=60).status_code,
            "posting to the page": requests.post(path, timeout=60).status_code}
    ok("only that one page is open: without the code there is nothing (404), the certificate PDF itself still needs the sign-in (401), the page takes no input (405)",
       need == {"the page without the code": 404, "the PDF without sign-in": 401, "posting to the page": 405}, need)

    doc = db.tickets.find_one({"ticket_id": tid}, {"_id": 0, "status": 1, "training.attendance": 1})
    att, status = doc["training"]["attendance"], doc["status"]
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"training.attendance.attended": [], "training.attendance.absent": att["attended"] + att["absent"]}})
    gone, kept = requests.get(path, timeout=60), requests.get(here(hl[0]), timeout=60)
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"training.attendance": att}})
    back = requests.get(path, timeout=60)
    ok("the attendance is corrected and the person is taken off: the same code now reads 'No longer valid' (410, no name) while the trainer's stays genuine; put back → genuine again",
       gone.status_code == 410 and result(gone) == "No longer valid" and "QA-STAFF" not in gone.text and kept.status_code == 200 and "staff attended" not in seen(kept)
       and back.status_code == 200 and result(back) == "Genuine certificate", (gone.status_code, kept.status_code, back.status_code))
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "cancelled"}})
    off = [requests.get(x, timeout=60) for x in (path, here(hl[0]))]
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": "closed"}})
    closed = requests.get(path, timeout=60)
    db.tickets.update_one({"ticket_id": tid}, {"$set": {"status": status}})
    ok("the training is cancelled: both certificates read 'No longer valid'; a training that is simply closed afterwards stays genuine",
       [(x.status_code, result(x)) for x in off] == [(410, "No longer valid")] * 2 and closed.status_code == 200 and result(closed) == "Genuine certificate", [(x.status_code, result(x)) for x in off])

    s = get("/tickets/training/certificate/sample.pdf", Ad)
    sl = link_of(s) if s.status_code == 200 else []
    sp = requests.get(here(sl[0]), timeout=60) if sl else None
    ok("the sample certificate of the portal shows the code too; scanned it says 'Sample certificate — … certifies nothing'",
       sl == scan(s) and sl[0].startswith(f"{PUBLIC}/api/cert/SAMPLE/000/") and sp.status_code == 200 and result(sp) == "Sample certificate" and "it certifies nothing" in seen(sp)
       and "Genuine" not in sp.text, (sl, sp.status_code if sp is not None else ""))
    import fitz
    fitz.open(stream=c.content, filetype="pdf")[0].get_pixmap(dpi=110).save(SS + "certificate.jpg")
    return tid, path, f"{stem}/{code[:-1]}{'0' if code[-1] != '0' else '1'}"


async def screens(b, errs, tid, good, wrong):
    ctx = await b.new_context(viewport={"width": 390, "height": 844})   # a phone that has never signed in
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    await pg.goto(good, wait_until="networkidle")
    txt = {k: (await pg.inner_text(T(f"cert-check-{k}"))).strip() for k in ("result", "kind", "name", "employee-id", "title", "when", "covered", "number")}
    signers = " ".join((await pg.inner_text(T("cert-check-signers"))).split())
    logo = await pg.evaluate("document.querySelector('.brand img').naturalWidth")
    fits = await pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    await pg.wait_for_timeout(900)
    await pg.screenshot(path=SS + "check_genuine.jpg", quality=45, type="jpeg", full_page=True)
    ok("on a phone that never signed in the page opens with the Nishka emblem, 'Genuine certificate' and each detail in its own line; nothing runs off the screen",
       txt["result"] == "Genuine certificate" and txt["kind"].upper() == "CERTIFICATE OF ATTENDANCE" and txt["name"] == "QA-STAFF (TEST)" and txt["employee-id"] == "Employee ID 9013"
       and txt["title"] == TITLE and "QA631 ROOM" in txt["when"] and txt["covered"] == COVERED and txt["number"].startswith(f"Certificate no. {tid}-9013")
       and "QA-DIRECTOR (TEST) Trainer" in signers and logo > 0 and fits and "/api/cert/" in pg.url, (txt, signers, logo, fits))
    await pg.goto(wrong, wait_until="networkidle")
    await pg.wait_for_timeout(900)
    await pg.screenshot(path=SS + "check_wrong.jpg", quality=45, type="jpeg")
    ok("…and a made-up code shows 'Not a Nishka certificate' with no details",
       (await pg.inner_text(T("cert-check-result"))).strip() == "Not a Nishka certificate" and await pg.locator(T("cert-check-name")).count() == 0)
    await ctx.close()


async def main():
    errs = []
    s0 = db.helpdesk_engine_settings.find_one({"key": "training"}) or {}
    try:
        Ad, Mg, Dr, St = login("9001"), login("9011"), login("9012"), login("9013")
        tid, good, wrong = api_part(Ad, Mg, Dr, St)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            try:
                await screens(b, errs, tid, good, wrong)
            except Exception as e:  # noqa: BLE001
                ok("the screen part ran to the end", False, repr(e)[:300])
            await b.close()
        ok("no page errors in the browser", not errs, errs[:3])
    finally:
        now = datetime.now(timezone.utc)
        db.helpdesk_engine_settings.update_one({"key": "training"}, {"$unset": {"qa_planner_id": ""}})
        db.tickets.update_many({"training.own": True, "created_by": {"$in": QA}}, {"$set": {"status": "closed", "closed_at": now, "updated_at": now}})
        s1 = db.helpdesk_engine_settings.find_one({"key": "training"}) or {}
        told_real = db.notifications.count_documents({"created_at": {"$gte": START}, "recipient_employee_id": {"$nin": QA}, "reference_id": {"$regex": "^TKT-QA-TR-"}})
        ok("clean-up: the QA training is closed, the planner stand-in is gone, the certificate signatures are as they were; nobody real was written to",
           db.tickets.count_documents({"training.own": True, "created_by": {"$in": QA}, "status": {"$ne": "closed"}}) == 0 and "qa_planner_id" not in s1
           and s1.get("cert_signatures") == s0.get("cert_signatures") and told_real == 0, told_real)
    print("\n" + ("ALL PASSED (0 failed)" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"), flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    load_dotenv("/app/backend/.env")
    asyncio.run(main())
