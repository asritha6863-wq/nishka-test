"""pt.629 / pt.630 / pt.631 — training certificates (PDF): the Nishka emblem, the topic, what was covered and when — and a QR code
that anyone scans to see whether the paper is genuine (routes/ticket_training_verify.py).
  • everyone marked as attended: 'Certificate of Attendance' — under My trainings, and told by WhatsApp the moment the attendance is saved
  • the trainer: 'Certificate of Conducting' for every training held
  • whoever opens the attendance report (the planner, HR, admins): anybody's certificate of a training, from that report
Signed by the trainer of that training, the Operations Head and the Chairman — with the signature each of them already keeps on the
profile (the one printed on purchase orders). Only when a different one is wanted on certificates does an admin upload it in the portal
(Training Planner → Certificate signatures)."""
import io
import unicodedata
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from database import db
from helpers import object_storage
from helpers.module_gate import gate
from routes import ticket_training as TT, ticket_training_verify as VERIFY

router = APIRouter(prefix="/api/tickets", tags=["Training module"])
EMBLEM = Path(__file__).resolve().parent.parent / "static" / "img" / "nishka_emblem.png"   # the transparent one
FIXED = (("Operations Head", "007"), ("Chairman", "001"))   # who signs every certificate besides the trainer
BACK_DAYS = 183
QR = 62   # points — the side of the QR code in the bottom right corner
_emblem = None


def _key(qa: bool) -> str:
    return "qa_cert_signatures" if qa else "cert_signatures"   # a QA admin only ever changes the test set


async def _store(qa: bool) -> dict:
    s = await db[TT.SETTINGS].find_one({"key": "training"}, {"_id": 0, _key(qa): 1}) or {}
    return s.get(_key(qa)) or {}


async def _fixed() -> list:
    found = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": [e for _, e in FIXED]}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1})}
    return [{"label": label, "employee_id": e, "name": found[e].get("name") or e} for label, e in FIXED if e in found]


async def _profile(ids: list) -> dict:
    """The signature each person keeps on the profile (drawn or uploaded once — the one on purchase orders)."""
    return {u["employee_id"]: u["signature"] async for u in db.users.find({"employee_id": {"$in": ids}, "signature.path": {"$exists": True}}, {"_id": 0, "employee_id": 1, "signature": 1})}


async def signers_of(trainer: dict, qa: bool, own: bool = False) -> list:
    """The signature boxes of one certificate: the trainer of that training (not on his own certificate), then the Operations Head and
    the Chairman — each with the signature uploaded for certificates, else the one on the profile."""
    store = await _store(qa)
    rows = ([] if own else [{"label": "Trainer", "employee_id": trainer["employee_id"], "name": trainer["name"]}]) + [x for x in await _fixed() if x["employee_id"] != trainer["employee_id"]]
    prof = await _profile([r["employee_id"] for r in rows])
    return [{**r, "signature": store.get(r["employee_id"]) or prof.get(r["employee_id"])} for r in rows]


# ── the PDF ───────────────────────────────────────────────────────────
def _txt(s) -> str:
    """The built-in PDF fonts only know Latin letters."""
    return unicodedata.normalize("NFKC", str(s or "")).encode("cp1252", "ignore").decode("cp1252").strip()


def _logo():
    global _emblem
    if _emblem is None and EMBLEM.exists():
        from PIL import Image
        from reportlab.lib.utils import ImageReader
        im = Image.open(EMBLEM).convert("RGBA")
        im.thumbnail((360, 360))
        _emblem = ImageReader(im)
    return _emblem


def when_line(c: dict) -> str:
    when = " · ".join(x for x in (date.fromisoformat(c["date"]).strftime("%A, %d %B %Y"), c.get("time"), c.get("place")) if x)
    return f"held on {when}" + (f" · {c['count']} staff attended" if c.get("kind") == "held" and c.get("count") else "")


def foot_line(c: dict) -> str:
    marked = TT._day(str(c["marked_at"])[:10])[4:] if c.get("marked_at") else ""
    return f"Certificate no. {c['number']} · attendance recorded by {c['marked_by']}" + (f" on {marked}" if marked else "") + " · issued through Nishka One"


def build(c: dict) -> bytes:
    """One landscape A4 page. c = {kind: attended | held, name, employee_id, title, covered, date, time, place, number, count, marked_by,
    marked_at, signers[{label, name, image}], verify: the link behind the QR code}"""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph
    W, H = landscape(A4)
    plum, rose, gold, soft = HexColor("#36121B"), HexColor("#C04365"), HexColor("#B8893A"), HexColor("#6B5560")
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(W, H))
    held = c.get("kind") == "held"   # the trainer's own certificate
    pdf.setTitle(_txt(f"Certificate of {'Conducting' if held else 'Attendance'} - {c['name']}"))
    pdf.setAuthor("Nishka Jewellery")

    def line(text, y, font, size, color, space=0.0, width=W - 150, cx=W / 2):
        """One centred line; the type shrinks until it fits."""
        text = _txt(text)
        wide = lambda s: pdf.stringWidth(text, font, s) + space * max(len(text) - 1, 0)   # noqa: E731
        while size > 6 and wide(size) > width:
            size -= 0.5
        t = pdf.beginText()
        t.setFont(font, size)
        t.setCharSpace(space)
        t.setFillColor(color)
        t.setTextOrigin(cx - wide(size) / 2, y)
        t.textOut(text)
        t.setCharSpace(0)   # the spacing would stay on for everything drawn after it
        pdf.drawText(t)

    def block(text, top, font, size, color, room, width=W - 190) -> float:
        """Centred, wrapped text below `top`; the type shrinks until it fits into `room`. Returns where it ends."""
        while True:
            p = Paragraph(escape(_txt(text)), ParagraphStyle("p", fontName=font, fontSize=size, leading=size * 1.28, alignment=TA_CENTER, textColor=color))
            _, h = p.wrap(width, 1000)
            if h <= room or size <= 7:
                break
            size -= 0.5
        p.drawOn(pdf, (W - width) / 2, top - h)
        return top - h

    pdf.setStrokeColor(plum)
    pdf.setLineWidth(2.4)
    pdf.rect(22, 22, W - 44, H - 44)
    pdf.setStrokeColor(gold)
    pdf.setLineWidth(0.9)
    pdf.rect(30, 30, W - 60, H - 60)
    pdf.setFillColor(gold)
    for x, y in ((30, 30), (W - 30, 30), (30, H - 30), (W - 30, H - 30)):
        pdf.circle(x, y, 4, stroke=0, fill=1)
    logo = _logo()
    if logo:
        pdf.drawImage(logo, W / 2 - 28, H - 104, width=56, height=57, mask="auto", preserveAspectRatio=True)
    line("NISHKA", H - 121, "Times-Bold", 15, plum, space=6)   # the wordmark of the company's own papers (helpers/po_pdf.py)
    line("MOMENTOUS JEWELLERY", H - 132, "Helvetica", 6.5, plum, space=3)
    line("CERTIFICATE OF CONDUCTING" if held else "CERTIFICATE OF ATTENDANCE", H - 169, "Times-Bold", 30, plum, space=1.5)
    pdf.setStrokeColor(gold)
    pdf.setLineWidth(1)
    pdf.line(W / 2 - 70, H - 182, W / 2 + 70, H - 182)
    line("This is to certify that", H - 207, "Times-Italic", 13, soft)
    line(c["name"], H - 241, "Times-Bold", 27, rose)
    line(f"Employee ID {c['employee_id']}", H - 258, "Helvetica", 9, soft)
    line("conducted the training" if held else "attended the training", H - 281, "Times-Italic", 13, soft)
    y = block(c["title"], H - 291, "Times-Bold", 19, plum, 50)
    line(when_line(c), y - 18, "Helvetica", 10.5, plum)
    if _txt(c.get("covered")):
        line("WHAT THE TRAINING COVERED", y - 42, "Helvetica-Bold", 7.5, soft, space=1.5)
        block(c["covered"], y - 48, "Times-Roman", 11.5, plum, y - 48 - 162)
    cols = c["signers"]
    for i, s in enumerate(cols):
        x = W * (i + 1) / (len(cols) + 1)
        if s.get("image"):
            try:
                img = ImageReader(io.BytesIO(s["image"]))
                iw, ih = img.getSize()
                k = min(150 / iw, 44 / ih)
                pdf.drawImage(img, x - iw * k / 2, 112, width=iw * k, height=ih * k, mask="auto")
            except Exception:  # noqa: BLE001 — a picture that cannot be read never stops the certificate
                pass
        pdf.setStrokeColor(plum)
        pdf.setLineWidth(0.7)
        pdf.line(x - 85, 108, x + 85, 108)
        line(s["name"], 96, "Helvetica-Bold", 9.5, plum, width=195, cx=x)
        line(s["label"], 85, "Helvetica", 8.5, soft, width=195, cx=x)
    line(foot_line(c), 46, "Helvetica", 7.5, soft, width=W - 300)
    if c.get("verify"):   # pt.631 — scanned (or tapped on a screen) it opens the check page: genuine or not, and what the paper must say
        from reportlab.graphics import renderPDF
        from reportlab.graphics.barcode.qr import QrCodeWidget
        from reportlab.graphics.shapes import Drawing
        q = QrCodeWidget(c["verify"], barLevel="M", barBorder=2, barFillColor=plum)
        x0, y0, x1, y1 = q.getBounds()
        d = Drawing(QR, QR, transform=[QR / (x1 - x0), 0, 0, QR / (y1 - y0), 0, 0])
        d.add(q)
        qx = W - 40 - QR
        renderPDF.draw(d, pdf, qx, 54)
        pdf.linkURL(c["verify"], (qx, 54, qx + QR, 54 + QR))
        line("Scan to verify", 46, "Helvetica", 6.5, soft, width=QR + 14, cx=qx + QR / 2)
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


async def _with_images(rows: list) -> list:
    out = []
    for r in rows:
        path = (r.get("signature") or {}).get("path")
        got = await run_in_threadpool(object_storage.get_object, path) if path else None
        out.append({"label": r["label"], "name": r["name"], "image": got[0] if got else None})
    return out


def _file(pdf: bytes, name: str) -> Response:
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})


async def _ticket(ticket_id: str) -> dict:
    t = await db.tickets.find_one({"ticket_id": ticket_id, "status": {"$nin": ["rejected", "cancelled"]}}, {"_id": 0, "ticket_id": 1, "title": 1, "created_by": 1, "training": 1})
    if not ((t or {}).get("training") or {}).get("plan"):
        raise HTTPException(404, "Training not found")
    return t


async def cert_for(t: dict, eid: str, images: bool = True) -> Optional[dict]:
    """One person's certificate of one training, once its attendance is saved: marked as attended → Attendance; the trainer →
    Conducting; anybody else → None."""
    tr = t["training"]
    pl, att, who = tr["plan"], tr.get("attendance") or {}, TT.trainer_of(tr)
    held = eid == who["employee_id"]
    person = who if held else next((x for x in att.get("attended") or [] if x["employee_id"] == eid), None)
    if not att.get("at") or not person:
        return None
    signers = await signers_of(who, await TT._qa(str(t.get("created_by") or "")), own=held)
    return {"kind": "held" if held else "attended", "name": person["name"], "employee_id": eid, "title": t.get("title") or "Training", "covered": pl.get("note") or "", "date": pl["date"],
            "time": TT._time(pl), "place": pl.get("place") or "", "number": f"{t['ticket_id']}-{eid}" + ("-T" if held else ""), "count": len(att.get("attended") or []),
            "marked_by": att.get("by_name") or tr["planner_name"], "marked_at": att.get("at"), "signers": await _with_images(signers) if images else signers,
            "verify": VERIFY.check_url(t["ticket_id"], eid)}


@router.get("/{ticket_id}/training/certificate.pdf", dependencies=[Depends(gate("training", "Training"))])
async def certificate(ticket_id: str, request: Request):
    """The signed-in person's own certificate: for a training they attended, or one they held as the trainer."""
    me = TT._actor(request)["employee_id"]
    cert = await cert_for(await _ticket(ticket_id), me)
    if not cert:
        raise HTTPException(403, "The certificate is for the staff who attended this training and for its trainer — it is there once the attendance is marked")
    return _file(await run_in_threadpool(build, cert), f"Training_Certificate_{ticket_id}_{me}")


@router.get("/{ticket_id}/training/certificates/{employee_id}.pdf")
async def certificate_of(ticket_id: str, employee_id: str, request: Request):
    """pt.630 — whoever opens the attendance report (the planner, HR, admins) opens anybody's certificate of that training."""
    actor = TT._actor(request)
    if not await TT.can_calendar(actor):
        raise HTTPException(403, "Other people's certificates are for the training planner, HR and admins")
    t = await _ticket(ticket_id)
    if await TT._qa(str(t.get("created_by") or "")) != await TT._qa(actor["employee_id"]):   # as in the report: QA test trainings only for QA accounts
        raise HTTPException(404, "Training not found")
    cert = await cert_for(t, employee_id)
    if not cert:
        raise HTTPException(404, "No certificate — this person neither attended nor held this training")
    return _file(await run_in_threadpool(build, cert), f"Training_Certificate_{ticket_id}_{employee_id}")


async def tell_certificates(t: dict, tr: dict) -> list:
    """pt.630 — right after the attendance is saved: everyone who attended hears by WhatsApp (and the app bell) that the certificate is
    ready, with the link that opens it. Once per person and training."""
    from routes.ticket_escalation import _app_url, _ping
    who, tid = TT.trainer_of(tr)["employee_id"], t["ticket_id"]
    ids = [x["employee_id"] for x in (tr.get("attendance") or {}).get("attended") or [] if x["employee_id"] != who and x["employee_id"] not in (tr.get("cert_told") or [])]
    if not ids:
        return []
    await db.tickets.update_one({"ticket_id": tid}, {"$addToSet": {"training.cert_told": {"$each": ids}}})
    title = f"🎓 Your certificate · {tid}"
    msg = f"You attended {t.get('title')} on {TT._day(tr['plan']['date'])}. Your Certificate of Attendance is ready — it stays under Training → My trainings."
    return [await _ping(i, title, msg, f"{title} | {msg} | Open: {_app_url()}/training?certificate={tid}", "ticket_training_certificate", tid) for i in ids]


# ── the signatures on it (admin portal → Training Planner) ────────────
def _admin(request: Request) -> dict:
    from helpers.session_auth import actor_rank
    actor = TT._actor(request)
    if actor_rank(actor) < 1000:
        raise HTTPException(403, "Only admins can change the certificate signatures")
    return actor


async def _payload(qa: bool) -> dict:
    """Who signs the certificates: the planner, everyone else who held a training in the last six months, the Operations Head and
    the Chairman — and the signature each certificate carries: `shows` = uploaded (for certificates) | profile | None (name only)."""
    p = await TT.current_planner(qa)
    rows = [{"label": "Trainer — plans the trainings", "employee_id": p["employee_id"], "name": p["name"]}] if p else []
    qa_ids = await db.users.distinct("employee_id", {"is_test_account": True})
    q = {"training.plan.date": {"$gte": (TT._today() - timedelta(days=BACK_DAYS)).isoformat()}, "training.plan.trainer.employee_id": {"$exists": True},
         "created_by": {"$in" if qa else "$nin": qa_ids}, "status": {"$nin": ["rejected", "cancelled"]}}
    rows += [{"label": "Trainer", "employee_id": x["employee_id"], "name": x["name"]} for x in await db.tickets.distinct("training.plan.trainer", q) if x]
    rows += await _fixed()
    rows = [r for i, r in enumerate(rows) if r["employee_id"] not in {x["employee_id"] for x in rows[:i]}]   # each person once — the first line wins
    store = await _store(qa)
    prof = await _profile([r["employee_id"] for r in rows])
    return {"qa": qa, "signers": [{**r, "has": bool(store.get(r["employee_id"])), "profile": r["employee_id"] in prof,
                                   "shows": "uploaded" if store.get(r["employee_id"]) else "profile" if r["employee_id"] in prof else None,
                                   **{k: (store.get(r["employee_id"]) or {}).get(k) for k in ("at", "by_name")}} for r in rows]}


async def _signer(employee_id: str, request: Request) -> tuple:
    actor = _admin(request)
    qa = await TT._qa(actor["employee_id"])
    row = next((r for r in (await _payload(qa))["signers"] if r["employee_id"] == employee_id), None)
    if not row:
        raise HTTPException(400, "Certificate signatures are kept for the trainers, the Operations Head and the Chairman")
    return actor, qa, row


async def _keep(employee_id: str, qa: bool, actor: dict, sig: dict) -> dict:
    entry = {**sig, "at": datetime.now(timezone.utc).isoformat(), "by": actor["employee_id"], "by_name": actor.get("name") or actor["employee_id"]}
    await db[TT.SETTINGS].update_one({"key": "training"}, {"$set": {f"{_key(qa)}.{employee_id}": entry}}, upsert=True)
    return await _payload(qa)


@router.get("/training/certificate/signers")
async def list_signers(request: Request):
    return await _payload(await TT._qa(_admin(request)["employee_id"]))


@router.post("/training/certificate/signers/{employee_id}/signature")
async def upload_signature(employee_id: str, request: Request, file: UploadFile = File(...)):
    """A picture of the handwritten signature (PNG / JPG / WEBP) for certificates only — used instead of the one on the profile."""
    from routes.users import SIGNATURE_MAX_BYTES, _signature_png
    actor, qa, _ = await _signer(employee_id, request)
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(400, "Only image files are allowed (PNG, JPG or WEBP)")
    contents = await file.read()
    if not contents or len(contents) > SIGNATURE_MAX_BYTES:
        raise HTTPException(400, "The picture is empty or larger than 2 MB")
    try:
        png, w, h = await run_in_threadpool(_signature_png, contents)
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Could not read the picture. Please try a PNG or JPG.") from None
    path = f"{object_storage.APP_NAME}/training-certificates/signatures/{employee_id}/{uuid.uuid4().hex}.png"
    stored = await run_in_threadpool(object_storage.put_object, path, png, "image/png")
    if not stored:
        raise HTTPException(503, "File storage is unavailable right now — please try again shortly")
    return await _keep(employee_id, qa, actor, {"path": stored.get("path") or path, "w": w, "h": h, "source": "uploaded"})


@router.post("/training/certificate/signers/{employee_id}/remove")
async def remove_signature(employee_id: str, request: Request):
    qa = await TT._qa(_admin(request)["employee_id"])
    await db[TT.SETTINGS].update_one({"key": "training"}, {"$unset": {f"{_key(qa)}.{employee_id}": ""}})
    return await _payload(qa)


@router.get("/training/certificate/signers/{employee_id}/signature")
async def signature_picture(employee_id: str, request: Request):
    """The signature this person's box carries on a certificate now (the one uploaded for certificates, else the profile one)."""
    sig = (await _store(await TT._qa(_admin(request)["employee_id"]))).get(employee_id) or (await _profile([employee_id])).get(employee_id) or {}
    got = await run_in_threadpool(object_storage.get_object, sig["path"]) if sig.get("path") else None
    if not got:
        raise HTTPException(404, "No signature is kept for this person")
    return Response(got[0], media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/training/certificate/sample.pdf")
async def sample(request: Request):
    """How a certificate looks right now, with the signatures on file — for the admins."""
    qa = await TT._qa(_admin(request)["employee_id"])
    p = await TT.current_planner(qa) or {"employee_id": "", "name": "The trainer"}
    cert = {"kind": "attended", "name": "EMPLOYEE NAME", "employee_id": "000", "title": "Diamond grading basics", "date": TT._today().isoformat(), "time": "10:00 am – 12:00 pm", "place": "Head Office",
            "covered": "The 4 Cs with stones on the table — cut, colour, clarity and carat — and how to explain them to a customer.", "number": "SAMPLE", "marked_by": p["name"],
            "marked_at": None, "signers": await _with_images(await signers_of({"employee_id": p["employee_id"], "name": p["name"]}, qa)), "verify": VERIFY.check_url(*VERIFY.SAMPLE)}
    return _file(await run_in_threadpool(build, cert), "Training_Certificate_Sample")
