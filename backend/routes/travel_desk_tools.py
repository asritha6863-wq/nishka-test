"""pt.372 — Travel desk booking helpers: paste-a-quote (LLM) · e-ticket / voucher reader with passenger-name check · passenger details
+ agency RFQ · live policy context · fare memory · pre-booking checklist · quick search links (Skyscanner, Google Flights, Booking…)."""
import base64
import email
import email.policy
import html as _html
import io
import json
import logging
import mimetypes
import os
import re
import time as _time
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from database import db
from helpers import object_storage
from routes.travel import (REQ, FILES, CABINS, CABIN_RANK, PORTAL_DEFAULTS, portal_catalog, _ctx, _get, _save, _public, _active_lines, _now, _r2, _who, _hist, _parse_date, _d, ddmmyyyy, audit,
                           to_aed, _norm_cur, _dec_profile, _passport_warning, _allowed_cabin, _missing, _people, _selection_total)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel desk tools"])

IATA = {"DUBAI": "DXB", "ABU DHABI": "AUH", "SHARJAH": "SHJ", "RAS AL KHAIMAH": "RKT", "MUMBAI": "BOM", "BOMBAY": "BOM", "DELHI": "DEL", "NEW DELHI": "DEL", "KOCHI": "COK", "COCHIN": "COK",
        "KOZHIKODE": "CCJ", "CALICUT": "CCJ", "THIRUVANANTHAPURAM": "TRV", "TRIVANDRUM": "TRV", "KANNUR": "CNN", "BANGALORE": "BLR", "BENGALURU": "BLR", "CHENNAI": "MAA", "HYDERABAD": "HYD",
        "KOLKATA": "CCU", "MANGALORE": "IXE", "MANGALURU": "IXE", "GOA": "GOI", "AHMEDABAD": "AMD", "PUNE": "PNQ", "COIMBATORE": "CJB", "TRICHY": "TRZ", "MADURAI": "IXM", "JAIPUR": "JAI",
        "LUCKNOW": "LKO", "AMRITSAR": "ATQ", "VISAKHAPATNAM": "VTZ", "RIYADH": "RUH", "JEDDAH": "JED", "DAMMAM": "DMM", "DOHA": "DOH", "MUSCAT": "MCT", "KUWAIT": "KWI", "BAHRAIN": "BAH", "MANAMA": "BAH",
        "LONDON": "LHR", "SINGAPORE": "SIN", "KUALA LUMPUR": "KUL", "BANGKOK": "BKK", "HONG KONG": "HKG", "COLOMBO": "CMB", "KATHMANDU": "KTM", "DHAKA": "DAC", "KARACHI": "KHI", "LAHORE": "LHE",
        "CAIRO": "CAI", "ISTANBUL": "IST", "FRANKFURT": "FRA", "PARIS": "CDG", "NEW YORK": "JFK", "AMSTERDAM": "AMS", "MILAN": "MXP", "GENEVA": "GVA", "ANTWERP": "ANR", "SHENZHEN": "SZX", "GUANGZHOU": "CAN"}
BUILTIN_LINKS = [
    {"key": "skyscanner", "name": "Skyscanner", "kind": "flight", "url": "https://www.skyscanner.net/transport/flights/{from_iata_lc}/{to_iata_lc}/{depart_yymmdd}/{return_yymmdd}/?adults={adults}&cabinclass={cabin}&rtn={rtn}"},
    {"key": "google_flights", "name": "Google Flights", "kind": "flight", "url": "https://www.google.com/travel/flights?q={gf_query}"},
    {"key": "kayak", "name": "Kayak", "kind": "flight", "url": "https://www.kayak.com/flights/{from_iata}-{to_iata}/{depart}{return_slash}/{adults}adults?sort=bestflight_a"},
    {"key": "booking", "name": "Booking.com", "kind": "hotel", "url": "https://www.booking.com/searchresults.html?ss={to_city_q}&checkin={check_in}&checkout={check_out}&group_adults={adults}&no_rooms={rooms}&order=price"},
    {"key": "google_hotels", "name": "Google Hotels", "kind": "hotel", "url": "https://www.google.com/travel/hotels?q=hotels+in+{to_city_q}&checkin={check_in}&checkout={check_out}"},
    {"key": "agoda", "name": "Agoda", "kind": "hotel", "url": "https://www.agoda.com/search?textToSearch={to_city_q}&checkIn={check_in}&los={nights}&rooms={rooms}&adults={adults}"},
]
SUGGESTED_LINKS = PORTAL_DEFAULTS   # kept for callers; the live catalog is settings.portal_catalog (see routes.travel.portal_catalog)
EMAIL_EXT = (".eml", ".msg")
TRIP_RX = re.compile(r"TR-\d{4}-\d{3,6}", re.I)


def inbound_info(reveal: bool = False) -> dict:
    sec = os.environ.get("TRAVEL_INBOUND_SECRET") or ""
    return {"configured": bool(sec), "path": "/api/travel/inbound-quote", "header": "X-Inbound-Secret", "secret": sec if (reveal and sec) else None,
            "accepts": "multipart/form-data (Mailgun / SendGrid Inbound Parse: subject, from, text|body-plain|stripped-text, html, attachments, raw `email`) or JSON {subject, from, text, html, attachments:[{name, content_type, content_base64}], raw_mime_base64}",
            "match": "the trip number (TR-YYYY-NNNN) must appear in the subject or the body — the desk's forwarded reply usually carries it from the RFQ"}


def _desk(caps: dict):
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk can use the booking helpers")


# ───────────────────────── shared LLM reader (same model + meter + cap as receipt OCR) ─────────────────────────
def _html_text(h: str) -> str:
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h or "")
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", h)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", _html.unescape(re.sub(r"<[^>]+>", " ", h)))).strip()


def _pdf_inputs(raw: bytes) -> tuple:
    """(text, [image_b64]) from a PDF — text layer first; scanned → first 3 pages rendered."""
    import fitz
    pdf = fitz.open(stream=raw, filetype="pdf")
    txt = "\n".join(p.get_text() for p in list(pdf)[:6]).strip()
    if len(txt) >= 80:
        return txt, []
    return "", [base64.b64encode(p.get_pixmap(dpi=110).tobytes("png")).decode() for p in list(pdf)[:3]]


def _parse_email_bytes(raw: bytes, name: str) -> dict:
    """.eml (RFC 822) or Outlook .msg → {subject, sender, date, text, attachments:[{name, content_type, data}]}."""
    out = {"subject": "", "sender": "", "date": None, "text": "", "attachments": []}
    if (name or "").lower().endswith(".msg"):
        import extract_msg
        m = extract_msg.openMsg(io.BytesIO(raw))
        try:
            out.update({"subject": m.subject or "", "sender": m.sender or "", "date": str(m.date or "") or None, "text": (m.body or "") or _html_text(getattr(m, "htmlBody", b"") .decode("utf-8", "ignore") if isinstance(getattr(m, "htmlBody", None), bytes) else (getattr(m, "htmlBody", "") or ""))})
            for a in m.attachments or []:
                data = getattr(a, "data", None)
                an = getattr(a, "longFilename", None) or getattr(a, "shortFilename", None) or "attachment"
                if isinstance(data, (bytes, bytearray)) and data:
                    out["attachments"].append({"name": str(an)[:140], "content_type": mimetypes.guess_type(str(an))[0] or "application/octet-stream", "data": bytes(data)})
        finally:
            try:
                m.close()
            except Exception:  # noqa: BLE001
                pass
        return out
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    out.update({"subject": str(msg.get("subject") or ""), "sender": str(msg.get("from") or ""), "date": str(msg.get("date") or "") or None})
    body = msg.get_body(preferencelist=("plain", "html"))
    if body is not None:
        content = body.get_content()
        out["text"] = _html_text(content) if body.get_content_type() == "text/html" else str(content)
    for part in msg.iter_attachments():
        data = part.get_payload(decode=True)
        if not data:
            continue
        an = part.get_filename() or "attachment"
        ct = part.get_content_type() or mimetypes.guess_type(an)[0] or "application/octet-stream"
        if ct == "message/rfc822" or an.lower().endswith(".eml"):      # forwarded as attachment → merge the inner mail
            inner = _parse_email_bytes(data if isinstance(data, bytes) else bytes(str(data), "utf-8"), an)
            out["text"] += "\n\n---- forwarded message ----\n" + inner["text"]
            out["attachments"] += inner["attachments"]
            out["subject"] = out["subject"] or inner["subject"]
            continue
        out["attachments"].append({"name": an[:140], "content_type": ct, "data": data})
    return out


def _email_inputs(parsed: dict) -> tuple:
    """→ (text, [image_b64], readable_attachments) from a parsed e-mail: body + PDF text / scanned pages / images."""
    from routes.travel_claims import _prep_image
    txt = f"Subject: {parsed.get('subject') or ''}\nFrom: {parsed.get('sender') or ''}\n\n{parsed.get('text') or ''}".strip()
    imgs, used = [], []
    for a in parsed.get("attachments") or []:
        ct, an, data = (a.get("content_type") or "").lower(), (a.get("name") or "").lower(), a.get("data") or b""
        if len(data) > 12 * 1024 * 1024:
            continue
        try:
            if ct == "application/pdf" or an.endswith(".pdf"):
                t, im = _pdf_inputs(data)
                txt += f"\n\n[attachment {a.get('name')}]\n{t}" if t else ""
                imgs += im
                used.append(a)
            elif ct.startswith("image/") or an.endswith((".jpg", ".jpeg", ".png", ".webp", ".heic")):
                if len(imgs) < 4:
                    imgs.append(_prep_image(data))
                used.append(a)
        except Exception as e:  # noqa: BLE001
            logger.info("[desk-tools] attachment %s skipped: %s", a.get("name"), e)
    return txt[:20000], imgs[:4], used


async def _extract_inputs(file: Optional[UploadFile], text: Optional[str]):
    """→ (plain_text, [image_b64], meta) from a pasted text and/or an uploaded PDF / image / e-mail (.eml / Outlook .msg)."""
    from routes.travel_claims import _prep_image
    txt, imgs, meta = (text or "").strip(), [], {}
    if file is not None:
        raw = await file.read()
        if len(raw) > 12 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File is too large (max 12 MB)")
        ct = (file.content_type or "").lower()
        fn = (file.filename or "").lower()
        try:
            if fn.endswith(EMAIL_EXT) or ct in ("message/rfc822", "application/vnd.ms-outlook"):
                parsed = _parse_email_bytes(raw, fn)
                etxt, imgs, _used = _email_inputs(parsed)
                txt = (txt + "\n\n" + etxt).strip()
                meta = {"subject": parsed["subject"], "sender": parsed["sender"], "attachments": [a["name"] for a in parsed["attachments"]]}
            elif ct == "application/pdf" or fn.endswith(".pdf"):
                ptxt, imgs = _pdf_inputs(raw)
                txt = (txt + "\n\n" + ptxt).strip()
            else:
                try:
                    imgs.append(_prep_image(raw))
                except ValueError:
                    raise HTTPException(status_code=400, detail="Upload a PDF, a photo / screenshot (JPEG, PNG, WEBP) or the e-mail itself (.eml / .msg)")
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Could not read that file ({e})")
    if not txt and not imgs:
        raise HTTPException(status_code=400, detail="Paste the quote text or upload the quote (PDF / screenshot / e-mail)")
    return txt[:20000], imgs, meta


async def _llm_json(system: str, user_text: str, imgs: list, actor_id: str, source: str, trip_id: str) -> dict:
    from database import EMERGENT_LLM_KEY, EMERGENT_AVAILABLE, LlmChat, UserMessage
    from routes.travel_claims import OCR_MODEL, _ocr_guard, _ocr_log, _settings
    if not EMERGENT_AVAILABLE or not EMERGENT_LLM_KEY:
        raise HTTPException(status_code=503, detail="Document reading is not configured on this server")
    await _ocr_guard(await _settings())
    from emergentintegrations.llm.chat import ImageContent
    chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=f"{source}-{uuid.uuid4()}", system_message=system).with_model(*OCR_MODEL)
    t0 = _time.time()
    try:
        out = await chat.send_message(UserMessage(text=user_text, **({"file_contents": [ImageContent(image_base64=b) for b in imgs]} if imgs else {})))
    except Exception as e:  # noqa: BLE001
        logger.warning("[desk-tools/%s] %s", source, e)
        await _ocr_log(actor_id, source, None, int((_time.time() - t0) * 1000), trip_id, error="model failed")
        raise HTTPException(status_code=502, detail="Could not read the document right now — type the details instead")
    txt = (out or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```[a-zA-Z]*\n?", "", txt).rstrip("`").strip()
    m = re.search(r"\{.*\}", txt, re.DOTALL)
    try:
        data = json.loads(m.group(0) if m else txt)
    except Exception:  # noqa: BLE001
        data = {}
    data = data if isinstance(data, dict) else {}
    await _ocr_log(actor_id, source, {"ok": bool(data), "confidence": data.get("confidence"), "merchant": data.get("airline") or data.get("vendor"), "currency": data.get("currency")},
                   int((_time.time() - t0) * 1000), trip_id)
    return data


def _num(v):
    if v in (None, ""):
        return None
    try:
        return round(float(str(v).replace(",", "").replace("AED", "").replace("INR", "").replace("USD", "").strip()), 2)
    except (TypeError, ValueError):
        return None


def _cabin(v) -> str:
    s = str(v or "").lower()
    if "first" in s:
        return "first"
    if "business" in s or s.startswith("j") or s == "c":
        return "business"
    if "premium" in s:
        return "premium_economy"
    return "economy"


def _trip_ctx(doc: dict) -> str:
    n = len(_active_lines(doc))
    return (f"Trip {doc.get('number')}: {doc.get('from_city')} ({doc.get('from_airport') or '?'}) → {doc.get('to_city')} ({doc.get('to_airport') or '?'}), "
            f"{ddmmyyyy(doc.get('depart_date'))}" + (f" – {ddmmyyyy(doc.get('return_date'))}" if doc.get("return_date") else "") +
            f", {n} traveler(s), trip currency {doc.get('currency')}, hotel nights {((doc.get('hotel') or {}).get('nights') or 0)}.")


# ───────────────────────── 1) paste-a-quote → flight / hotel options ─────────────────────────
_QUOTE_SYS = ("You convert travel-agency quotes (e-mails, PDFs, screenshots) into structured flight and hotel OPTIONS for a corporate travel desk. "
              "Reply with ONE JSON object only, no prose: "
              '{"currency": "AED"|"INR"|"USD"|<ISO>|null, "flight": [{"airline": str, "flight_numbers": str, "depart_at": "DD/MM HH:MM", "arrive_at": "DD/MM HH:MM", '
              '"return_depart_at": str|null, "return_arrive_at": str|null, "duration_min": int|null, "stops": int|null, "cabin_class": "economy"|"premium_economy"|"business"|"first", "fare_per_person": number|null, '
              '"taxes": number|null, "total": number|null, "baggage": str|null, "rules": str|null, "valid_until": "YYYY-MM-DD"|null, "itinerary": str|null, "note": str|null}], '
              '"hotel": [{"name": str, "address": str|null, "distance": str|null, "room_type": str|null, "rate_per_night": number|null, "nights": int|null, "rooms": int|null, '
              '"taxes": number|null, "total": number|null, "valid_until": "YYYY-MM-DD"|null, "note": str|null}], "confidence": 0..1, "note": str}. '
              "Up to 3 flight and 3 hotel options. fare_per_person = base fare for ONE passenger; taxes = taxes/fees for ALL passengers if stated that way; total = quoted total for the party. "
              "If the quote lists a single all-in price per person, put it in fare_per_person and leave taxes null. Dates without a year belong to the trip dates given. "
              "duration_min = the outbound journey time in minutes as stated in the quote (e.g. '3h 25m' → 205), else null; stops = outbound stops (0 = non-stop), else null. "
              "Dirham / Dhs / DH / AED → AED, ₹ / Rs → INR, $ → USD. Missing fields → null. If nothing looks like a quote, return empty lists and explain in note.")


def _quote_normalize(doc: dict, data: dict) -> dict:
    n = max(1, len(_active_lines(doc)))
    cur = _norm_cur(data.get("currency") or doc.get("currency"))
    fl, ho = [], []
    for o in (data.get("flight") or [])[:3]:
        if not isinstance(o, dict) or not str(o.get("airline") or "").strip():
            continue
        fare, taxes, total = _num(o.get("fare_per_person")), _num(o.get("taxes")), _num(o.get("total"))
        if fare is None and total is not None:
            fare = round((total - (taxes or 0)) / n, 2)
        fl.append({"airline": str(o.get("airline")).strip()[:80], "flight_numbers": str(o.get("flight_numbers") or "").strip()[:80], "depart_at": str(o.get("depart_at") or "").strip()[:40],
                   "arrive_at": str(o.get("arrive_at") or "").strip()[:40], "return_depart_at": str(o.get("return_depart_at") or "").strip()[:40], "return_arrive_at": str(o.get("return_arrive_at") or "").strip()[:40],
                   "cabin_class": _cabin(o.get("cabin_class")), "fare_per_person": fare, "taxes": taxes, "total": total, "baggage": str(o.get("baggage") or "").strip()[:80],
                   "rules": str(o.get("rules") or "").strip()[:200], "valid_until": _parse_date(o.get("valid_until")), "itinerary": str(o.get("itinerary") or "").strip()[:600], "note": str(o.get("note") or "").strip()[:200],
                   "duration_min": int(_num(o.get("duration_min")) or 0) or None, "stops": int(_num(o.get("stops"))) if _num(o.get("stops")) is not None else None})   # pt.515 — Best pick
    for o in (data.get("hotel") or [])[:3]:
        if not isinstance(o, dict) or not str(o.get("name") or "").strip():
            continue
        nights = int(_num(o.get("nights")) or 0) or ((doc.get("hotel") or {}).get("nights") or None)
        ho.append({"name": str(o.get("name")).strip()[:120], "address": str(o.get("address") or "").strip()[:160], "distance": str(o.get("distance") or "").strip()[:60], "room_type": str(o.get("room_type") or "").strip()[:80],
                   "rate_per_night": _num(o.get("rate_per_night")), "nights": nights, "rooms": int(_num(o.get("rooms")) or 0) or None, "taxes": _num(o.get("taxes")), "total": _num(o.get("total")),
                   "valid_until": _parse_date(o.get("valid_until")), "note": str(o.get("note") or "").strip()[:200]})
    return {"flight": fl, "hotel": ho, "currency": cur, "currency_differs": cur != doc.get("currency"), "confidence": data.get("confidence"),
            "note": (data.get("note") or "").strip()[:300] or (f"Read {len(fl)} flight and {len(ho)} hotel option(s) — check every figure before sending" if fl or ho else "Nothing that looks like a quote was found")}


@router.post("/requests/{trip_id}/options/parse")
async def parse_quote(trip_id: str, request: Request, text: Optional[str] = Form(None), file: Optional[UploadFile] = File(None)):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    txt, imgs, meta = await _extract_inputs(file, text)
    data = await _llm_json(_QUOTE_SYS, f"{_trip_ctx(doc)}\n\nQUOTE:\n{txt or '(see attached image)'}", imgs, str(actor["employee_id"]), "quote", trip_id)
    return {**_quote_normalize(doc, data), "chars": len(txt), "images": len(imgs), "email": meta or None}


# ───────────────────────── 1b) quote inbox — forwarded agency replies land on the trip ─────────────────────────
async def _store_quote_file(trip_id: str, a: dict, sender: str) -> Optional[dict]:
    data = a.get("data") or b""
    ext = (a.get("name") or "").rsplit(".", 1)[-1].lower() if "." in (a.get("name") or "") else "bin"
    file_id = str(uuid.uuid4())
    path = f"{object_storage.APP_NAME}/travel/trips/{trip_id}/{file_id}.{ext}"
    stored = await run_in_threadpool(object_storage.put_object, path, data, a.get("content_type") or "application/octet-stream")
    if not stored:
        return None
    fdoc = {"file_id": file_id, "trip_id": trip_id, "employee_id": None, "kind": "quote", "label": "Agency quote", "name": (a.get("name") or f"quote.{ext}")[:140], "size": len(data),
            "content_type": a.get("content_type") or "application/octet-stream", "storage_path": stored.get("path") or path, "at": _now(), "deleted": False,
            "uploaded_by": {"employee_id": "inbound", "name": (sender or "agency e-mail")[:80]}, "note": "received by e-mail"}
    await db[FILES].insert_one(fdoc)
    return {k: v for k, v in fdoc.items() if k != "_id"}


async def _inbound_payload(request: Request) -> dict:
    """Normalise Mailgun / SendGrid Inbound Parse / Power-Automate JSON into {subject, sender, text, attachments[{name, content_type, data}]}."""
    ct = (request.headers.get("content-type") or "").lower()
    out = {"subject": "", "sender": "", "text": "", "attachments": []}
    raw_mime = None
    if "multipart/form-data" in ct or "application/x-www-form-urlencoded" in ct:
        form = await request.form()
        get = lambda *ks: next((str(form.get(k)) for k in ks if form.get(k) is not None and not hasattr(form.get(k), "read")), "")  # noqa: E731
        out.update({"subject": get("subject", "Subject"), "sender": get("from", "sender", "From"), "text": get("stripped-text", "body-plain", "text", "TextBody") or _html_text(get("body-html", "html", "HtmlBody"))})
        for k in form.keys():
            for v in form.getlist(k):
                if hasattr(v, "read"):
                    data = await v.read()
                    if k == "email" or (v.filename or "").lower().endswith(".eml"):
                        raw_mime = data
                    elif data:
                        out["attachments"].append({"name": (v.filename or k)[:140], "content_type": v.content_type or mimetypes.guess_type(v.filename or "")[0] or "application/octet-stream", "data": data})
        if not raw_mime and isinstance(form.get("email"), str) and form.get("email"):
            raw_mime = form.get("email").encode("utf-8", "ignore")
    else:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="Send multipart/form-data (Mailgun / SendGrid) or JSON")
        body = body if isinstance(body, dict) else {}
        out.update({"subject": str(body.get("subject") or ""), "sender": str(body.get("from") or body.get("sender") or ""), "text": str(body.get("text") or body.get("body") or "") or _html_text(str(body.get("html") or ""))})
        for a in body.get("attachments") or []:
            if isinstance(a, dict) and a.get("content_base64"):
                try:
                    out["attachments"].append({"name": str(a.get("name") or "attachment")[:140], "content_type": str(a.get("content_type") or mimetypes.guess_type(str(a.get("name") or ""))[0] or "application/octet-stream"), "data": base64.b64decode(a["content_base64"])})
                except Exception:  # noqa: BLE001
                    continue
        if body.get("raw_mime_base64"):
            try:
                raw_mime = base64.b64decode(body["raw_mime_base64"])
            except Exception:  # noqa: BLE001
                raw_mime = None
    if raw_mime:
        parsed = _parse_email_bytes(raw_mime, "message.eml")
        out["subject"], out["sender"] = out["subject"] or parsed["subject"], out["sender"] or parsed["sender"]
        out["text"] = (out["text"] + "\n\n" + parsed["text"]).strip()
        out["attachments"] += parsed["attachments"]
    return out


@router.post("/inbound-quote")
async def inbound_quote(request: Request):
    """Inbound-mail hook (Mailgun / SendGrid Inbound Parse / Power Automate): the desk forwards an agency reply → options land on the trip as a 'quote received'."""
    from routes.travel import get_settings
    secret = os.environ.get("TRAVEL_INBOUND_SECRET") or ""
    given = request.headers.get("x-inbound-secret") or request.query_params.get("secret") or ""
    if not secret or given != secret:
        raise HTTPException(status_code=401, detail="Bad or missing X-Inbound-Secret")
    mail = await _inbound_payload(request)
    return await route_agency_mail(mail, await get_settings())


async def route_agency_mail(mail: dict, s: dict, doc: Optional[dict] = None, log_extra: Optional[dict] = None, from_agency: bool = True, drop_empty: Optional[bool] = None) -> dict:
    """An agency / forwarded travel e-mail → hotel reply, e-ticket or quote on its trip. Shared by the inbound hook and the Nishka One mailbox reader (pt.513).
    from_agency=False → the mail must itself look like a ticket; drop_empty (default: not from_agency) → a mail with no flight / hotel options is not stored."""
    from routes import travel_notify as tn
    from routes.travel_hotel import _reply_ids
    drop_empty = (not from_agency) if drop_empty is None else drop_empty
    m = TRIP_RX.search(mail["subject"] or "") or TRIP_RX.search(mail["text"] or "")
    number = (doc or {}).get("number") or (m.group(0).upper() if m else None)
    doc = doc or (await db[REQ].find_one({"number": number}, {"_id": 0}) if number else None)
    log = {"log_id": str(uuid.uuid4()), "at": _now(), "subject": (mail["subject"] or "")[:200], "sender": (mail["sender"] or "")[:160], "attachments": [a["name"] for a in mail["attachments"]][:10], "number": number, "trip_id": doc["trip_id"] if doc else None, **(log_extra or {})}
    if not doc:
        await db["travel_inbound_log"].insert_one({**log, "status": "unmatched"})
        desk = await tn.people(s.get("travel_desk_ids") or [])
        tn.kick(tn.send_plain(kind="quote_unmatched", people_rows=desk, head="📨 Quote e-mail could not be matched to a trip", lead=f"'{(mail['subject'] or '(no subject)')[:80]}' from {(mail['sender'] or '?')[:60]} — add the TR number to the subject and forward again.",
                              wa_text="", html="", s=s, notif_type="travel_quote_unmatched", ref_type="travel_inbound", ref_id=log["log_id"], inapp_only=True, log={}))
        return {"matched": False, "reason": "no trip number (TR-YYYY-NNNN) in subject or body", "log_id": log["log_id"]}
    if doc.get("status") in ("rejected", "withdrawn", "cancelled", "paid"):
        await db["travel_inbound_log"].insert_one({**log, "status": "closed_trip"})
        return {"matched": True, "number": number, "stored": False, "reason": f"trip is {doc.get('status')}"}
    txt, imgs, used = _email_inputs(mail)
    if doc.get("hotel_rfq") or doc.get("hotel_booking"):  # pt.509 — replies to the hotel room-enquiry / booking / payment mails
        from routes.travel_hotel import inbound_hotel_reply
        res = await inbound_hotel_reply(doc, mail, txt, imgs, s, log)
        if res is not None:
            return res
    if _looks_like_ticket(mail, doc, strict=not from_agency):  # pt.427 — the agency's e-ticket / confirmation reply
        res = await _capture_ticket(doc, mail, txt, imgs, used, s, log)
        if res is not None:
            return res
    data = await _llm_json(_QUOTE_SYS, f"{_trip_ctx(doc)}\n\nQUOTE (forwarded e-mail):\n{txt or '(see attached image)'}", imgs, "inbound", "quote", doc["trip_id"])
    q = _quote_normalize(doc, data)
    if drop_empty and not q["flight"] and not q["hotel"]:
        await db["travel_inbound_log"].insert_one({**log, "status": "no_options"})
        return {"matched": True, "number": number, "stored": False, "reason": "no flight or hotel options in the mail"}
    files = [f for f in [await _store_quote_file(doc["trip_id"], a, mail["sender"]) for a in used[:5]] if f]
    entry = {"inbox_id": str(uuid.uuid4())[:8], "at": _now(), "sender": (mail["sender"] or "")[:160], "subject": (mail["subject"] or "")[:200], "flight": q["flight"], "hotel": q["hotel"], "currency": q["currency"],
             "currency_differs": q["currency_differs"], "confidence": q["confidence"], "note": q["note"], "files": [{"file_id": f["file_id"], "name": f["name"]} for f in files], "status": "new"}
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"quote_inbox": {"$each": [entry], "$slice": -20}, "history": _hist({"employee_id": "inbound", "name": "Agency e-mail"}, "quote_received", f"{len(q['flight'])} flight · {len(q['hotel'])} hotel · {entry['sender'][:40]}")}, "$set": {"updated_at": _now()}})
    await db["travel_inbound_log"].insert_one({**log, "status": "stored", "inbox_id": entry["inbox_id"], "flight": len(q["flight"]), "hotel": len(q["hotel"])})
    people = await tn.people(_reply_ids(doc, s))
    tn.kick(tn.dispatch(kind="quote_received", doc=doc, people_rows=people, head=f"📨 Quote received · {doc['number']}", lead=f"{len(q['flight'])} flight and {len(q['hotel'])} hotel option(s) read from '{(mail['subject'] or 'e-mail')[:60]}'. Open the Options editor → Quotes received → Use.",
                        link=tn.portal_link(doc["trip_id"]), s=s, notif_type="travel_quote_received"))
    return {"matched": True, "number": number, "stored": True, "inbox_id": entry["inbox_id"], "flight": len(q["flight"]), "hotel": len(q["hotel"]), "files": len(files), "note": q["note"]}


class InboxStatusIn(BaseModel):
    status: str = "applied"


@router.get("/requests/{trip_id}/quote-inbox")
async def quote_inbox(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only the travel desk can see received quotes")
    doc = await _get(trip_id, actor, caps, s)
    return {"entries": list(reversed(doc.get("quote_inbox") or [])), "inbound": inbound_info(reveal=False)}


@router.post("/requests/{trip_id}/quote-inbox/{inbox_id}")
async def quote_inbox_status(trip_id: str, inbox_id: str, body: InboxStatusIn, request: Request):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    if body.status not in ("applied", "dismissed", "new"):
        raise HTTPException(status_code=400, detail="status must be applied, dismissed or new")
    if not any(e.get("inbox_id") == inbox_id for e in doc.get("quote_inbox") or []):
        raise HTTPException(status_code=404, detail="Quote not found")
    # atomic positional update — several "applied" marks arrive in parallel after a Compare → Send (pt.376 fix for a lost update)
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": {"quote_inbox.$[e].status": body.status, "quote_inbox.$[e].status_by": _who(actor), "quote_inbox.$[e].status_at": _now(), "updated_at": _now()},
                                                           "$push": {"history": _hist(actor, f"quote_{body.status}", inbox_id)}}, array_filters=[{"e.inbox_id": inbox_id}])
    fresh = await db[REQ].find_one({"trip_id": doc["trip_id"]}, {"_id": 0, "quote_inbox": 1}) or {}
    return {"entries": list(reversed(fresh.get("quote_inbox") or []))}


# ───────────────────────── 2) e-ticket / voucher reader + passenger-name check ─────────────────────────
_TICKET_SYS = ("You read airline e-tickets / itinerary receipts and hotel booking vouchers for a corporate travel desk. Reply with ONE JSON object only: "
               '{"kind": "eticket"|"voucher"|"invoice"|"other", "airline": str|null, "pnr": str|null, "flight_numbers": str|null, '
               '"passengers": [{"name": str, "ticket_no": str|null, "cost": number|null}], "flight_cost": number|null, '
               '"hotel": {"name": str|null, "confirmation_no": str|null, "check_in": "YYYY-MM-DD"|null, "check_out": "YYYY-MM-DD"|null, "cost": number|null}|null, '
               '"currency": "AED"|"INR"|"USD"|<ISO>|null, "confidence": 0..1, "note": str}. '
               "Passenger names exactly as printed (e.g. 'MULLUKANDY/SURESH MR'). Ticket numbers are 13 digits, often written 176-1234567890 — keep the digits and dash. "
               "PNR / booking reference is 6 characters. cost = total paid including taxes when visible. Missing → null.")


def _norm_name(s: str) -> list:
    s = re.sub(r"\b(MR|MRS|MS|MISS|DR|MSTR|MASTER|CHD|INF|ADT)\b", " ", str(s or "").upper())
    return [t for t in re.split(r"[^A-Z]+", s) if len(t) > 1]


def name_match(ticket_name: str, passport_name: str, alt_name: str = "") -> str:
    """exact (same name tokens) · close (shares first + last or ≥ 60 % of tokens) · mismatch."""
    a = set(_norm_name(ticket_name))
    if not a:
        return "mismatch"
    for ref in (passport_name, alt_name):
        b = set(_norm_name(ref))
        if not b:
            continue
        if a == b:
            return "exact"
        inter = len(a & b)
        if inter and (inter / max(len(a), len(b)) >= 0.6 or (inter >= 2)):
            return "close"
    return "mismatch"


def _passport_name(t: dict) -> str:
    p = _dec_profile(t.get("profile") or {})
    full = " ".join(x for x in (p.get("first_name"), p.get("middle_name"), p.get("last_name")) if x)
    return full.strip()


@router.post("/requests/{trip_id}/booking/parse")
async def parse_ticket(trip_id: str, request: Request, file: UploadFile = File(...)):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    txt, imgs, _meta = await _extract_inputs(file, None)
    return await _ticket_parse(doc, txt, imgs, str(actor["employee_id"]))


async def _ticket_parse(doc: dict, txt: str, imgs: list, actor_id: str) -> dict:
    """pt.427 — shared by the desk's ticket reader and the inbound agency e-mail."""
    trip_id = doc["trip_id"]
    data = await _llm_json(_TICKET_SYS, f"{_trip_ctx(doc)}\nTravelers on this trip: " + "; ".join(f"{t['name']} (passport: {_passport_name(t) or 'n/a'})" for t in _active_lines(doc)) +
                           f"\n\nDOCUMENT:\n{txt or '(see attached image)'}", imgs, actor_id, "ticket", trip_id)
    lines = _active_lines(doc)
    matches, unmatched = [], []
    used = set()
    for p in (data.get("passengers") or []):
        if not isinstance(p, dict) or not str(p.get("name") or "").strip():
            continue
        best, best_rank = None, 0
        for t in lines:
            if t["employee_id"] in used:
                continue
            r = {"exact": 3, "close": 2, "mismatch": 0}[name_match(p["name"], _passport_name(t), t.get("name"))]
            if r > best_rank:
                best, best_rank = t, r
        row = {"ticket_name": str(p["name"]).strip()[:120], "ticket_no": re.sub(r"[^0-9\-]", "", str(p.get("ticket_no") or ""))[:16] or None, "cost": _num(p.get("cost"))}
        if best:
            used.add(best["employee_id"])
            pn = _passport_name(best)
            matches.append({**row, "employee_id": best["employee_id"], "name": best["name"], "passport_name": pn or None,
                            "match": "exact" if best_rank == 3 else "close", "warning": None if best_rank == 3 else f"Name on ticket '{row['ticket_name']}' differs from passport '{pn or best['name']}' — check before travel"})
        else:
            unmatched.append(row)
    for t in lines:
        if t["employee_id"] not in used:
            matches.append({"employee_id": t["employee_id"], "name": t["name"], "passport_name": _passport_name(t) or None, "ticket_name": None, "ticket_no": None, "cost": None, "match": "missing",
                            "warning": "Not found on this document"})
    h = data.get("hotel") if isinstance(data.get("hotel"), dict) else None
    return {"kind": data.get("kind") if data.get("kind") in ("eticket", "voucher", "invoice", "other") else "other", "airline": str(data.get("airline") or "").strip()[:80] or None,
            "pnr": re.sub(r"[^A-Z0-9]", "", str(data.get("pnr") or "").upper())[:8] or None, "flight_numbers": str(data.get("flight_numbers") or "").strip()[:80] or None,
            "flight_cost": _num(data.get("flight_cost")), "currency": _norm_cur(data.get("currency") or doc.get("currency")), "currency_differs": _norm_cur(data.get("currency") or doc.get("currency")) != doc.get("currency"),
            "hotel": {"name": str(h.get("name") or "").strip()[:120] or None, "confirmation_no": str(h.get("confirmation_no") or "").strip()[:40] or None, "check_in": _parse_date(h.get("check_in")),
                      "check_out": _parse_date(h.get("check_out")), "cost": _num(h.get("cost"))} if h else None,
            "matches": matches, "unmatched": unmatched, "name_issues": sum(1 for m in matches if m["match"] in ("close", "mismatch")) + len(unmatched), "missing": sum(1 for m in matches if m["match"] == "missing"),
            "confidence": data.get("confidence"), "note": (data.get("note") or "").strip()[:300]}


# ───────────────────────── 3) passenger details + agency RFQ ─────────────────────────
def _pax_rows(doc: dict) -> list:
    rows = []
    for t in _active_lines(doc):
        p = _dec_profile(t.get("profile") or {})
        rows.append({"employee_id": t["employee_id"], "name": t["name"], "passport_name": _passport_name(t) or None, "gender": p.get("gender"), "dob": p.get("dob"), "nationality": p.get("nationality"),
                     "passport_number": p.get("passport_number"), "passport_issue": p.get("passport_issue"), "passport_expiry": p.get("passport_expiry"), "passport_place": p.get("passport_place"),
                     "visa_required": p.get("visa_required"), "visa_type": p.get("visa_type"), "visa_number": p.get("visa_number"), "visa_expiry": p.get("visa_expiry"),
                     "ffn": p.get("ffn"), "meal_pref": p.get("meal_pref"), "seat_pref": p.get("seat_pref"), "mobile": p.get("mobile"), "email": p.get("email"), "missing": _missing(t.get("profile") or {})})
    return rows


def _pax_text(rows: list) -> str:
    out = []
    for i, r in enumerate(rows, 1):
        out.append(f"{i}. {r['passport_name'] or r['name']}" + (f" ({r['gender']})" if r.get("gender") else "") +
                   (f" · DOB {ddmmyyyy(r['dob'])}" if r.get("dob") else "") + (f" · {r['nationality']}" if r.get("nationality") else "") +
                   (f" · Passport {r['passport_number']}" if r.get("passport_number") else " · Passport —") + (f" exp {ddmmyyyy(r['passport_expiry'])}" if r.get("passport_expiry") else "") +
                   (f" · FFN {r['ffn']}" if r.get("ffn") else "") + (f" · meal {r['meal_pref']}" if r.get("meal_pref") else "") + (f" · seat {r['seat_pref']}" if r.get("seat_pref") else "") +
                   (f" · {r['mobile']}" if r.get("mobile") else ""))
    return "\n".join(out)


def _rfq_text(doc: dict, s: dict, rows: list) -> str:
    n = len(rows)
    cabin = _allowed_cabin(_active_lines(doc), s)
    cur = doc.get("currency") or "AED"
    cap = float((s.get("hotel_cap_per_night") or {}).get(cur) or 0)
    fl, ho = doc.get("flight") or {}, doc.get("hotel") or {}
    lines = [f"Request for quotation · {doc.get('number')}",
             f"Route: {doc.get('from_city')} ({doc.get('from_airport') or '—'}) → {doc.get('to_city')} ({doc.get('to_airport') or '—'}) · {'one-way' if doc.get('trip_type') == 'one_way' else 'return' if doc.get('trip_type') == 'return' else 'multi-city'}",
             f"Dates: depart {ddmmyyyy(doc.get('depart_date'))}" + (f" · return {ddmmyyyy(doc.get('return_date'))}" if doc.get("return_date") else "") + (f" · {doc.get('time_window')}" if doc.get("time_window") else ""),
             f"Passengers: {n}"]
    if doc.get("multi_city"):
        lines.append("Legs: " + " | ".join(f"{m.get('from_city')} → {m.get('to_city')} {ddmmyyyy(m.get('date'))}" for m in doc["multi_city"]))
    if fl.get("required", True) and doc.get("travel_mode") != "ground":
        lines.append(f"Flight: {CABINS.get(fl.get('cabin_class') or cabin, 'Economy')} (max {CABINS[cabin]} per policy)" + (f" · preferred {fl['preferred_airline']}" if fl.get("preferred_airline") else "") + (f" · baggage {fl['baggage']}" if fl.get("baggage") else "") + " · please quote up to 3 options with fare rules and validity")
    if ho.get("required"):
        lines.append(f"Hotel: {ho.get('city') or doc.get('to_city')} · check-in {ddmmyyyy(ho.get('check_in'))} · check-out {ddmmyyyy(ho.get('check_out'))} · {ho.get('nights') or '—'} night(s)" +
                     (f" · {ho['room_type']}" if ho.get("room_type") else "") + (" · sharing OK" if ho.get("sharing_ok") else f" · {n} room(s)") + (f" · near {ho['area']}" if ho.get("area") else "") +
                     (f" · budget up to {cur} {cap:,.0f}/night" if cap else ""))
    if (doc.get("other") or {}).get("transfer_needed"):
        lines.append("Airport transfer needed")
    lines += ["", "Passengers (as per passport):", _pax_text(rows), "", f"Please reply with options and total in {cur}. Quote validity please.", f"— {s.get('desk_contact') or 'Nishka Jewellery travel desk'}"]
    return "\n".join(lines)


def _vendor_contact(v: dict) -> dict:
    c = v.get("contact") or ""
    em = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", c)
    return {"name": v.get("name"), "type": v.get("type"), "country": v.get("country"), "contact": c, "email": em.group(0) if em else None,
            "phone": re.sub(r"[^\d+]", "", c.replace(em.group(0), "") if em else c) if re.search(r"\d{7,}", c.replace(em.group(0), "") if em else c) else None}


@router.get("/requests/{trip_id}/passenger-details")
async def passenger_details(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    if not caps["pii"]:
        raise HTTPException(status_code=403, detail="Only the travel desk / Operations Head can see passenger details")
    doc = await _get(trip_id, actor, caps, s)
    rows = _pax_rows(doc)
    vendors = [_vendor_contact(v) for v in (s.get("vendors") or []) if v.get("name")]
    await audit(actor, "passenger_details_viewed", doc, f"{len(rows)} traveler(s)")
    return {"travelers": rows, "clipboard_text": _pax_text(rows), "rfq_text": _rfq_text(doc, s, rows), "vendors": vendors,
            "rfq_sent": doc.get("rfq_sent") or []}


class RfqIn(BaseModel):
    vendors: List[str] = []
    text: Optional[str] = None
    extra_emails: List[str] = []


@router.post("/requests/{trip_id}/rfq")
async def send_rfq(trip_id: str, body: RfqIn, request: Request):
    from routes.email_service import send_email
    from routes.whatsapp_service import send_whatsapp_text
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    text = (body.text or _rfq_text(doc, s, _pax_rows(doc))).strip()[:6000]
    targets = []
    for v in (s.get("vendors") or []):
        if v.get("name") in body.vendors:
            vc = _vendor_contact(v)
            targets.append({"vendor": v["name"], "email": vc["email"], "phone": vc["phone"]})
    for e in body.extra_emails:
        if re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", (e or "").strip()):
            targets.append({"vendor": e.strip(), "email": e.strip(), "phone": None})
    if not targets:
        raise HTTPException(status_code=400, detail="Pick at least one vendor with an e-mail or WhatsApp number (Travel → Settings → Vendors), or add an e-mail")
    html = f"<pre style='font-family:Inter,Arial,sans-serif;font-size:13px;white-space:pre-wrap'>{text}</pre>"
    sent = []
    for t in targets:
        row = {**t, "email_status": None, "whatsapp_status": None}
        if t["email"]:
            try:
                r = await send_email([t["email"]], f"[Nishka Jewellery] RFQ · {doc.get('number')} · {doc.get('from_city')} → {doc.get('to_city')} · {ddmmyyyy(doc.get('depart_date'))}", html)
                row["email_status"] = "sent" if r.get("success") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            except Exception as e:  # noqa: BLE001
                row["email_status"] = f"failed: {e}"
        if t["phone"]:
            try:
                r = await send_whatsapp_text(t["phone"], text[:3500], context={"module": "routes.travel_desk_tools", "kind": "rfq", "sent_by": str(actor["employee_id"]), "trip_id": trip_id})
                row["whatsapp_status"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            except Exception as e:  # noqa: BLE001
                row["whatsapp_status"] = f"failed: {e}"
        sent.append(row)
    stamp = {"at": _now(), "by": _who(actor), "vendors": [t["vendor"] for t in targets], "results": sent}
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"rfq_sent": stamp, "history": _hist(actor, "rfq_sent", ", ".join(t["vendor"] for t in targets))}, "$set": {"updated_at": _now()}})
    await db[tn.NOTIFY_LOG].insert_one({"log_id": str(uuid.uuid4()), "trip_id": doc["trip_id"], "number": doc.get("number"), "kind": "rfq", "at": _now(), "recipients": sent, "message": text[:500], "subject": "RFQ"})
    await audit(actor, "rfq_sent", doc, ", ".join(t["vendor"] for t in targets))
    return {"sent": sent, "text": text}


# ───────────────────────── 4) desk context: policy · links · fare memory · checklist ─────────────────────────
def _links(doc: dict, s: dict) -> list:
    n = max(1, len(_active_lines(doc)))
    dep, ret = _d(doc.get("depart_date")), _d(doc.get("return_date"))
    ho = doc.get("hotel") or {}
    ci, co = _d(ho.get("check_in")) or dep, _d(ho.get("check_out")) or ret or (dep + timedelta(days=1) if dep else None)
    fi = (doc.get("from_airport") or IATA.get(str(doc.get("from_city") or "").strip().upper()) or "").upper()
    ti = (doc.get("to_airport") or IATA.get(str(doc.get("to_city") or "").strip().upper()) or "").upper()
    rtn = bool(ret and doc.get("trip_type") != "one_way")
    cabin = (doc.get("flight") or {}).get("cabin_class") or _allowed_cabin(_active_lines(doc), s)
    sky_cabin = {"economy": "economy", "premium_economy": "premiumeconomy", "business": "business", "first": "first"}.get(cabin, "economy")
    gf = f"Flights from {doc.get('from_city')} to {doc.get('to_city')} on {dep.isoformat() if dep else ''}" + (f" through {ret.isoformat()}" if rtn and ret else " one way")
    vals = {"from_iata": fi, "to_iata": ti, "from_iata_lc": fi.lower(), "to_iata_lc": ti.lower(), "from_city": doc.get("from_city") or "", "to_city": doc.get("to_city") or "", "to_city_q": quote_plus(ho.get("city") or doc.get("to_city") or ""),
            "depart": dep.isoformat() if dep else "", "return": ret.isoformat() if ret else "", "return_slash": f"/{ret.isoformat()}" if rtn and ret else "",
            "depart_yymmdd": dep.strftime("%y%m%d") if dep else "", "return_yymmdd": ret.strftime("%y%m%d") if rtn and ret else "", "adults": n, "rooms": 1 if ho.get("sharing_ok") else n,
            "check_in": ci.isoformat() if ci else "", "check_out": co.isoformat() if co else "", "nights": int(ho.get("nights") or ((co - ci).days if ci and co else 1) or 1), "cabin": sky_cabin, "rtn": 1 if rtn else 0, "gf_query": quote_plus(gf)}
    out = []
    enabled = set(s.get("desk_links_enabled") or [])
    for l in BUILTIN_LINKS + [{**l, "suggested": True} for l in portal_catalog(s) if l["key"] in enabled] + [{"key": f"custom-{i}", "name": v.get("name"), "kind": v.get("kind") or "other", "url": v.get("url"), "custom": True} for i, v in enumerate(s.get("desk_links") or []) if v.get("name") and v.get("url")]:
        if l["kind"] == "flight" and doc.get("travel_mode") in ("ground", "hotel"):
            continue
        if l["kind"] == "hotel" and not ho.get("required"):
            continue
        if l["key"] in ("skyscanner", "kayak") and not (fi and ti):
            continue
        try:
            url = l["url"].format(**vals)
        except (KeyError, IndexError):
            url = l["url"]
        out.append({"key": l["key"], "name": l["name"], "kind": l["kind"], "url": url, "custom": bool(l.get("custom")), "suggested": bool(l.get("suggested"))})
    return out


def _policy(doc: dict, s: dict) -> dict:
    from helpers import travel_policy
    cur = doc.get("currency") or "AED"
    rules = {r["key"]: r for r in travel_policy.rules_of(s) if r.get("enabled")}
    allowed = _allowed_cabin(_active_lines(doc), s)
    return {"currency": cur, "allowed_cabin": allowed, "allowed_cabin_label": CABINS[allowed], "cabin_rank": CABIN_RANK, "hotel_cap_per_night": float((s.get("hotel_cap_per_night") or {}).get(cur) or 0),
            "reapproval_limit": float((s.get("reapproval_limits") or {}).get(cur) or 0), "budget_estimate": _r2(doc.get("budget_estimate")) or None,
            "budget_overrun_pct": float(((rules.get("budget_overrun") or {}).get("params") or {}).get("pct") or 0) if rules.get("budget_overrun") else None,
            "actions": {k: r.get("action") for k, r in rules.items() if k in ("cabin_by_grade", "hotel_cap", "selection_limit", "budget_overrun")}, "travelers": len(_active_lines(doc))}


async def _fare_memory(doc: dict, s: dict) -> dict:
    cur = doc.get("currency") or "AED"
    fc, tc = str(doc.get("from_city") or "").strip(), str(doc.get("to_city") or "").strip()
    fa, ta = (doc.get("from_airport") or "").upper(), (doc.get("to_airport") or "").upper()
    rx = lambda v: {"$regex": f"^{re.escape(v)}$", "$options": "i"}  # noqa: E731
    pairs = [{"from_city": rx(fc), "to_city": rx(tc)}, {"from_city": rx(tc), "to_city": rx(fc)}] if fc and tc else []
    if fa and ta:
        pairs += [{"from_airport": fa, "to_airport": ta}, {"from_airport": ta, "to_airport": fa}]
    flights, hotels = [], []
    if pairs:
        for o in await db[REQ].find({"trip_id": {"$ne": doc.get("trip_id")}, "status": {"$in": ["booked", "bill_submitted", "paid"]}, "booking": {"$ne": None}, "$or": pairs}, {"_id": 0, "history": 0, "travelers.profile": 0}).sort("depart_date", -1).to_list(40):
            sel = o.get("selection") or {}
            fo = next((x for x in (o.get("options") or {}).get("flight", []) if x.get("option_id") == sel.get("flight_option_id")), None) or {}
            bf = (o.get("booking") or {}).get("flight") or {}
            if not (fo or bf.get("pnr")):
                continue
            n = max(1, len(_active_lines(o)))
            fare = _r2(fo.get("fare_per_person")) or (_r2(bf.get("cost")) / n if bf.get("cost") else 0)
            flights.append({"trip_id": o["trip_id"], "number": o["number"], "depart_date": o.get("depart_date"), "route": f"{o.get('from_city')} → {o.get('to_city')}", "airline": fo.get("airline") or bf.get("airline"), "flight_numbers": fo.get("flight_numbers"),
                            "cabin_class": fo.get("cabin_class") or "economy", "fare_per_person": fare, "total": _r2(bf.get("cost")) or _r2(fo.get("total")), "currency": o.get("currency"), "fare_aed": to_aed(fare, o.get("currency"), s),
                            "travelers": n, "baggage": fo.get("baggage"), "depart_at": fo.get("depart_at"), "arrive_at": fo.get("arrive_at"), "return_depart_at": fo.get("return_depart_at"), "return_arrive_at": fo.get("return_arrive_at"), "rules": fo.get("rules")})
    city = (doc.get("hotel") or {}).get("city") or tc
    if city:
        for o in await db[REQ].find({"trip_id": {"$ne": doc.get("trip_id")}, "status": {"$in": ["booked", "bill_submitted", "paid"]}, "booking": {"$ne": None}, "$or": [{"hotel.city": rx(city)}, {"to_city": rx(city)}]}, {"_id": 0, "history": 0, "travelers.profile": 0}).sort("depart_date", -1).to_list(40):
            sel = o.get("selection") or {}
            hq = next((x for x in (o.get("options") or {}).get("hotel", []) if x.get("option_id") == sel.get("hotel_option_id")), None) or {}
            bh = (o.get("booking") or {}).get("hotel") or {}
            if not (hq or bh.get("confirmation_no")):
                continue
            rate = _r2(hq.get("rate_per_night")) or (_r2(bh.get("cost")) / max(1, int((o.get("hotel") or {}).get("nights") or 1)) if bh.get("cost") else 0)
            hotels.append({"trip_id": o["trip_id"], "number": o["number"], "depart_date": o.get("depart_date"), "name": hq.get("name") or bh.get("name"), "address": hq.get("address"), "distance": hq.get("distance"), "room_type": hq.get("room_type"),
                           "rate_per_night": rate, "nights": hq.get("nights") or (o.get("hotel") or {}).get("nights"), "total": _r2(bh.get("cost")) or _r2(hq.get("total")), "currency": o.get("currency"), "rate_aed": to_aed(rate, o.get("currency"), s)})
    rate_1 = to_aed(1, cur, s) or 1
    med = lambda xs: (sorted(xs)[len(xs) // 2] if xs else None)  # noqa: E731
    f_aed = [f["fare_aed"] for f in flights if f["fare_aed"]]
    h_aed = [h["rate_aed"] for h in hotels if h["rate_aed"]]
    by_cabin = {}
    for cab in CABINS:
        rows = [f for f in flights if (f.get("cabin_class") or "economy") == cab and f.get("fare_aed")]
        if not rows:
            continue
        cheapest = min(rows, key=lambda f: f["fare_aed"])
        by_cabin[cab] = {"n": len(rows), "typical": _r2(med([f["fare_aed"] for f in rows]) / rate_1), "last": _r2(rows[0]["fare_aed"] / rate_1), "last_number": rows[0]["number"],
                         "cheapest": {"airline": cheapest["airline"], "flight_numbers": cheapest.get("flight_numbers"), "baggage": cheapest.get("baggage"), "fare_per_person": _r2(cheapest["fare_aed"] / rate_1),
                                      "number": cheapest["number"], "depart_date": cheapest.get("depart_date")}}
    return {"flights": flights[:8], "hotels": hotels[:8], "currency": cur,
            "typical": {"fare_per_person": _r2(med(f_aed) / rate_1) if f_aed else None, "fare_min": _r2(min(f_aed) / rate_1) if f_aed else None, "fare_max": _r2(max(f_aed) / rate_1) if f_aed else None,
                        "rate_per_night": _r2(med(h_aed) / rate_1) if h_aed else None, "flights": len(flights), "hotels": len(hotels)},
            "watch": {"pct": int(s.get("fare_watch_pct") or 0), "by_cabin": by_cabin}}


def fare_watch_hits(doc: dict, fm: dict) -> list:
    """Flight options whose fare/person is more than `pct` % above what we paid last time on this route & cabin."""
    w = (fm or {}).get("watch") or {}
    pct = int(w.get("pct") or 0)
    if not pct:
        return []
    hits = []
    for o in (doc.get("options") or {}).get("flight") or []:
        base = (w.get("by_cabin") or {}).get(o.get("cabin_class") or "economy")
        fare = _r2(o.get("fare_per_person"))
        if base and base.get("typical") and fare > base["typical"] * (1 + pct / 100):
            hits.append({"option_id": o.get("option_id"), "airline": o.get("airline"), "fare_per_person": fare, "typical": base["typical"], "over_pct": round((fare / base["typical"] - 1) * 100),
                         "cheapest": base["cheapest"], "cabin_class": o.get("cabin_class") or "economy"})
    return hits


async def fare_watch_after_options(doc: dict, actor: dict, s: dict):
    """pt.373 — after options are sent: history + Ops Head alert when a flight option crosses the fare-watch line."""
    from routes import travel_notify as tn
    try:
        hits = fare_watch_hits(doc, await _fare_memory(doc, s))
        if not hits:
            return
        cur = doc.get("currency") or "AED"
        lines = "; ".join(f"{h['airline']} {cur} {h['fare_per_person']:,.0f}/person is {h['over_pct']}% above the {cur} {h['typical']:,.0f} we paid last time ({h['cheapest']['airline']} · {h['cheapest']['number']})" for h in hits)
        await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"history": _hist(actor, "fare_watch", lines[:400])}, "$set": {"fare_watch": {"at": _now(), "hits": hits}}})
        ops = await tn.people(s.get("operations_head_ids") or [])
        await tn.dispatch(kind="fare_watch", doc=doc, people_rows=ops, head=f"📈 Fare above watch line · {doc['number']}", lead=f"{actor.get('name')} sent options where {lines[:300]}.", link=tn.portal_link(doc["trip_id"]), s=s,
                          notif_type="travel_fare_watch", tone="#B45309")
    except Exception as e:  # noqa: BLE001
        logger.warning("[fare-watch] %s", e)


async def _checklist(doc: dict, s: dict) -> dict:
    cur = doc.get("currency") or "AED"
    end = _d(doc.get("return_date")) or _d(doc.get("depart_date"))
    files = await db[FILES].find({"trip_id": doc["trip_id"], "deleted": {"$ne": True}, "kind": {"$in": ["passport", "visa"]}}, {"_id": 0, "employee_id": 1, "kind": 1}).to_list(200)
    items = []
    add = lambda key, label, status, detail="", who=None: items.append({"key": key, "label": label, "status": status, "detail": detail, "traveler": who})  # noqa: E731
    stay_only = doc.get("travel_mode") == "hotel"   # pt.510 — a hotel-only stay needs no passport / visa / flight checks
    for t in [] if stay_only else _active_lines(doc):
        p = _dec_profile(t.get("profile") or {})
        who = t["name"]
        miss = _missing(t.get("profile") or {})
        add(f"{t['employee_id']}:details", "Passport details complete", "fail" if miss else "ok", f"missing {', '.join(m.replace('_', ' ') for m in miss)}" if miss else f"{_passport_name(t) or t['name']} · {p.get('passport_number') or '—'}", who)
        if p.get("passport_expiry"):
            w = _passport_warning(p, (end or _d(doc.get("depart_date")) or date.today()).isoformat(), s)
            exp = _d(p["passport_expiry"])
            add(f"{t['employee_id']}:validity", "Passport valid for the trip", "fail" if (exp and end and exp <= end) else "warn" if w else "ok", w or f"expires {ddmmyyyy(p['passport_expiry'])}", who)
        else:
            add(f"{t['employee_id']}:validity", "Passport valid for the trip", "fail", "expiry date not given", who)
        has_copy = p.get("passport_file_id") or any(f.get("employee_id") == t["employee_id"] and f["kind"] == "passport" for f in files)
        add(f"{t['employee_id']}:copy", "Passport copy on file", "ok" if has_copy else "warn", "uploaded" if has_copy else "ask the traveler to upload the passport copy", who)
        if p.get("visa_required") in (True, "yes", "Yes", 1):
            ve = _d(p.get("visa_expiry"))
            st = "fail" if (ve and end and ve <= end) else "ok" if (p.get("visa_number") or ve or p.get("visa_file_id")) else "warn"
            add(f"{t['employee_id']}:visa", "Visa", st, (f"{p.get('visa_type') or 'visa'} {p.get('visa_number') or ''} exp {ddmmyyyy(p['visa_expiry'])}".strip() if ve else "visa required — no visa details yet") if st != "fail" else f"visa expires {ddmmyyyy(p['visa_expiry'])} — before the trip ends", who)
        else:
            add(f"{t['employee_id']}:visa", "Visa", "info", "not marked as required in the profile", who)
        add(f"{t['employee_id']}:confirmed", "Traveler confirmed the details", "ok" if t.get("confirmed") else "warn", "confirmed" if t.get("confirmed") else "not confirmed yet", who)
        prefs = [x for x in (("FFN " + p["ffn"]) if p.get("ffn") else None, ("meal " + p["meal_pref"]) if p.get("meal_pref") else None, ("seat " + p["seat_pref"]) if p.get("seat_pref") else None) if x]
        add(f"{t['employee_id']}:prefs", "Frequent flyer / meal / seat", "info", " · ".join(prefs) if prefs else "none given", who)
    opts = doc.get("options") or {}
    allowed = _allowed_cabin(_active_lines(doc), s)
    cap = float((s.get("hotel_cap_per_night") or {}).get(cur) or 0)
    if opts.get("flight") or opts.get("hotel"):
        over = [o.get("airline") for o in opts.get("flight") or [] if CABIN_RANK.get(o.get("cabin_class"), 0) > CABIN_RANK.get(allowed, 0)]
        if not stay_only:
            add("options:cabin", f"Flight options within {CABINS[allowed]} class", "warn" if over else "ok", f"above class: {', '.join(over)}" if over else "all options within the allowed class")
        if cap and opts.get("hotel"):
            hi = [o.get("name") for o in opts["hotel"] if _r2(o.get("rate_per_night")) > cap]
            add("options:hotel_cap", f"Hotel rates within {cur} {cap:,.0f}/night", "warn" if hi else "ok", f"above cap: {', '.join(hi)}" if hi else "all hotel options within the cap")
        exp = [o.get("airline") or o.get("name") for part in ("flight", "hotel") for o in opts.get(part) or [] if o.get("valid_until") and _d(o["valid_until"]) and _d(o["valid_until"]) < date.today()]
        add("options:validity", "Quotes still valid", "warn" if exp else "ok", f"expired: {', '.join(exp)}" if exp else "no expired quotes")
    else:
        add("options:none", "Options entered", "info", "no options yet")
    if opts.get("flight"):
        hits = fare_watch_hits(doc, await _fare_memory(doc, s))
        if hits:
            add("options:fare_watch", f"Fares within {int(s.get('fare_watch_pct') or 0)}% of what we paid before", "warn", "; ".join(f"{h['airline']} +{h['over_pct']}% vs {cur} {h['typical']:,.0f} ({h['cheapest']['airline']})" for h in hits))
        elif int(s.get("fare_watch_pct") or 0):
            add("options:fare_watch", f"Fares within {int(s.get('fare_watch_pct') or 0)}% of what we paid before", "ok", "no option above the fare-watch line")
    sel_total = _selection_total(doc)
    limit = float((s.get("reapproval_limits") or {}).get(cur) or 0)
    if sel_total:
        add("selection:limit", f"Selection within the {cur} {limit:,.0f} re-approval limit", "warn" if limit and sel_total > limit else "ok", f"selected {cur} {sel_total:,.2f}" + (" — needs the Operations Head" if limit and sel_total > limit else ""))
    ready = (doc.get("desk_checklist") or {}).get("ready")
    return {"items": items, "fails": sum(1 for i in items if i["status"] == "fail"), "warns": sum(1 for i in items if i["status"] == "warn"), "ready": ready}


@router.get("/requests/{trip_id}/desk-context")
async def desk_context(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can see the desk tools")
    doc = await _get(trip_id, actor, caps, s)
    inbox = doc.get("quote_inbox") or []
    score = await agency_scorecard(s)
    by_key = {r["key"]: r for r in score["rows"]}
    vendors = [v for v in (s.get("vendors") or []) if v.get("name")]
    entries = [{**e, "agency": by_key.get(agency_key(e.get("sender"), vendors)[0]) or {"key": agency_key(e.get("sender"), vendors)[0], "name": agency_key(e.get("sender"), vendors)[1], "rank": None, "quotes": 0}} for e in reversed(inbox)][:10]
    from routes.travel_reply_watch import best_picks, waiting_summary
    return {"best_pick": await best_picks(doc, s), "waiting": waiting_summary(doc, s), "reply_nudge_hours": float(s.get("reply_nudge_hours") or 3),   # pt.515
            "policy": _policy(doc, s), "links": _links(doc, s), "fare_memory": await _fare_memory(doc, s), "checklist": await _checklist(doc, s),
            "can_edit": bool(caps["desk"] or caps["admin"]), "vendors": [v["name"] for v in vendors],
            "quote_inbox": {"new": sum(1 for e in inbox if e.get("status") == "new"), "total": len(inbox), "entries": entries}, "agency_scorecard": score}


# ───────────────────────── 5) agency scorecard — who quotes cheapest, who replies fastest ─────────────────────────
GENERIC_MAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com", "icloud.com", "yahoo.co.in", "rediffmail.com"}
SCORE_MONTHS = 12
_EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def agency_key(sender: str, vendors: list) -> tuple:
    """(key, display name) for an inbox sender: a Settings vendor when its contact e-mail / domain matches, else the sender's domain (or the full address for gmail & co)."""
    sender = sender or ""
    em = _EMAIL_RX.search(sender)
    email = em.group(0).lower() if em else ""
    domain = email.split("@")[-1] if email else ""
    for v in vendors:
        ve = (_vendor_contact(v).get("email") or "").lower()
        if ve and (ve == email or (domain and domain not in GENERIC_MAIL and ve.split("@")[-1] == domain)):
            return v["name"], v["name"]
    disp = re.sub(r"<.*?>", "", sender).strip().strip('"').strip() if em else sender.strip()
    if disp.lower() == email:
        disp = ""
    if domain and domain not in GENERIC_MAIL:
        return domain, disp or domain
    key = email or disp.lower() or "agency"
    return key, disp or email or "agency"


def _hours(a: Optional[str], b: Optional[str]) -> Optional[float]:
    try:
        da, db_ = datetime.fromisoformat(str(a).replace("Z", "+00:00")), datetime.fromisoformat(str(b).replace("Z", "+00:00"))
        da = da if da.tzinfo else da.replace(tzinfo=timezone.utc)
        db_ = db_ if db_.tzinfo else db_.replace(tzinfo=timezone.utc)
        return round((db_ - da).total_seconds() / 3600, 1)
    except (TypeError, ValueError):
        return None


def _reply_start(doc: dict, e: dict, name: str) -> Optional[str]:
    """When did we ask this agency? Its RFQ (or the latest RFQ before the reply), else the moment the trip reached the desk, else creation."""
    stamps = [r for r in doc.get("rfq_sent") or [] if r.get("at") and r["at"] < (e.get("at") or "")]
    mine = [r["at"] for r in stamps if name in (r.get("vendors") or [])]
    if mine:
        return max(mine)
    if stamps:
        return max(r["at"] for r in stamps)
    ops = [a.get("at") for a in doc.get("approvals") or [] if a.get("stage") == "operations_head" and a.get("at")]
    return max(ops) if ops else doc.get("created_at")


def _vendor_key(name: str, vendors: list) -> tuple:
    """Key for a booking-order vendor: the Settings vendor by name, an e-mail typed by hand → agency_key, else the name itself."""
    n = (name or "").strip()
    if any(v.get("name") == n for v in vendors):
        return n, n
    if "@" in n:
        return agency_key(n, vendors)
    return n.lower() or "agency", n or "agency"


def _ticket_arrival(doc: dict, order_at: str) -> Optional[str]:
    """When did the e-ticket come back for a booking order? First inbound ticket after the order, else the flight booking stamp."""
    after = sorted(e.get("at") for e in doc.get("ticket_inbox") or [] if (e.get("at") or "") > order_at)
    if after:
        return after[0]
    fl_at = ((doc.get("booking") or {}).get("flight") or {}).get("at")
    return fl_at if fl_at and fl_at > order_at else None


_SCORE_ROW = {"quotes": 0, "flight_quotes": 0, "hotel_quotes": 0, "races": 0, "wins": 0, "used": 0, "orders": 0, "tickets": 0, "booked": 0, "book_races": 0, "book_wins": 0}


async def agency_scorecard(s: dict, months: int = SCORE_MONTHS) -> dict:
    """Per agency (sender of received quotes / vendor of booking orders): quotes, cheapest-in-a-race wins, median reply time, how often the
    desk used its quote — plus (pt.431) booking orders, e-tickets returned and their turnaround, booked fare per person (AED) and how often
    the fare it booked beat every other agency's quote on that trip. Ranked; `fastest` / `cheapest` name the highlight agencies."""
    since = (date.today() - timedelta(days=30 * max(1, min(int(months or SCORE_MONTHS), 36)))).isoformat()
    vendors = [v for v in (s.get("vendors") or []) if v.get("name")]
    agg, trips_n, quotes_n, orders_n = {}, 0, 0, 0

    def _row(key, name):
        return agg.setdefault(key, {**_SCORE_ROW, "key": key, "name": name, "trips": set(), "replies": [], "ticket_hours": [], "booked_fares": [], "last_at": None})

    q = {"$or": [{"quote_inbox.0": {"$exists": True}}, {"booking_orders.0": {"$exists": True}}], "updated_at": {"$gte": since}}
    proj = {"_id": 0, "trip_id": 1, "number": 1, "currency": 1, "travelers": 1, "hotel": 1, "quote_inbox": 1, "rfq_sent": 1, "approvals": 1, "created_at": 1,
            "booking_orders": 1, "ticket_inbox": 1, "booking": 1, "booking_agency": 1}
    async for doc in db[REQ].find(q, proj).sort("updated_at", -1).limit(600):
        trips_n += 1
        pax = max(1, len(_active_lines(doc)))
        nights = int((doc.get("hotel") or {}).get("nights") or 1)
        best = {"flight": {}, "hotel": {}}
        for e in doc.get("quote_inbox") or []:
            key, name = agency_key(e.get("sender"), vendors)
            row = _row(key, name)
            row["quotes"] += 1
            quotes_n += 1
            row["trips"].add(doc["trip_id"])
            row["last_at"] = max(row["last_at"] or "", e.get("at") or "")
            if e.get("status") == "applied":
                row["used"] += 1
            if (e.get("currency") or doc.get("currency")) == doc.get("currency"):
                fl = [_r2(o.get("total")) or _r2(o.get("fare_per_person")) * pax + _r2(o.get("taxes")) for o in e.get("flight") or []]
                ho = [_r2(o.get("total")) or _r2(o.get("rate_per_night")) * int(o.get("nights") or nights) * int(o.get("rooms") or 1) + _r2(o.get("taxes")) for o in e.get("hotel") or []]
                for part, totals in (("flight", fl), ("hotel", ho)):
                    tt = [t for t in totals if t > 0]
                    if tt:
                        row[f"{part}_quotes"] += 1
                        best[part][key] = min(best[part].get(key, 1e18), min(tt))
            start = _reply_start(doc, e, name)
            h = _hours(start, e.get("at")) if start else None
            if h is not None and 0 <= h <= 24 * 14:
                row["replies"].append(h)
        for part in ("flight", "hotel"):
            if len(best[part]) >= 2:   # a race needs at least two agencies quoting the same part in the trip currency
                lo = min(best[part].values())
                for k, v in best[part].items():
                    agg[k]["races"] += 1
                    if v <= lo + 0.005:
                        agg[k]["wins"] += 1
        # pt.431 — booking orders → e-ticket turnaround · booked fare · booked cheaper than every other quote?
        booked_key = None
        for o in doc.get("booking_orders") or []:
            key, name = _vendor_key(o.get("vendor"), vendors)
            row = _row(key, name)
            row["orders"] += 1
            orders_n += 1
            row["trips"].add(doc["trip_id"])
            row["last_at"] = max(row["last_at"] or "", o.get("at") or "")
            got = _ticket_arrival(doc, o.get("at") or "")
            h = _hours(o.get("at"), got) if got else None
            if h is not None and 0 <= h <= 24 * 30:
                row["tickets"] += 1
                row["ticket_hours"].append(h)
            if (doc.get("booking_agency") or "") == (o.get("vendor") or ""):
                booked_key = key
        fl_cost = _r2(((doc.get("booking") or {}).get("flight") or {}).get("cost"))
        if booked_key and fl_cost > 0:
            row = agg[booked_key]
            row["booked"] += 1
            row["booked_fares"].append(to_aed(fl_cost / pax, doc.get("currency"), s))
            others = [v for k, v in best["flight"].items() if k != booked_key]
            if others:
                row["book_races"] += 1
                if fl_cost <= min(others) + 0.005:
                    row["book_wins"] += 1
    rows = []
    for r in agg.values():
        rep, tk, fares = sorted(r.pop("replies")), sorted(r.pop("ticket_hours")), r.pop("booked_fares")
        rows.append({**r, "trips": len(r["trips"]), "win_pct": round(100 * r["wins"] / r["races"]) if r["races"] else None,
                     "reply_hours": rep[len(rep) // 2] if rep else None, "reply_n": len(rep),
                     "ticket_hours": tk[len(tk) // 2] if tk else None,
                     "booked_fare_aed": round(sum(fares) / len(fares)) if fares else None,
                     "book_win_pct": round(100 * r["book_wins"] / r["book_races"]) if r["book_races"] else None})
    for r in rows:
        r["cheap_pct"] = r["book_win_pct"] if r["book_win_pct"] is not None else r["win_pct"]
    rows.sort(key=lambda r: (-(r["cheap_pct"] if r["cheap_pct"] is not None else -1), r["reply_hours"] if r["reply_hours"] is not None else 1e9, -(r["quotes"] + r["orders"])))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    fast = [r for r in rows if r["reply_hours"] is not None]
    cheap = [r for r in rows if r["cheap_pct"] is not None]
    return {"since": since, "months": months, "trips": trips_n, "quotes": quotes_n, "orders": orders_n, "rows": rows[:30],
            "fastest": min(fast, key=lambda r: (r["reply_hours"], -r["reply_n"]))["key"] if fast else None,
            "cheapest": max(cheap, key=lambda r: (r["cheap_pct"], r["book_wins"] + r["wins"]))["key"] if cheap else None}


@router.get("/desk/agency-scorecard")
async def agency_scorecard_api(request: Request, months: int = SCORE_MONTHS):
    actor, s, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can see the agency scorecard")
    return await agency_scorecard(s, months)


class ReadyIn(BaseModel):
    ready: bool = True
    note: Optional[str] = ""


@router.post("/requests/{trip_id}/checklist/ready")
async def checklist_ready(trip_id: str, body: ReadyIn, request: Request):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    if body.ready:
        chk = await _checklist(doc, s)
        doc["desk_checklist"] = {"ready": {"at": _now(), "by": _who(actor), "note": str(body.note or "").strip()[:300], "fails": chk["fails"], "warns": chk["warns"]}}
        doc["history"].append(_hist(actor, "desk_ready", f"ready to book · {chk['fails']} fail · {chk['warns']} warn" + (f" — {body.note}" if body.note else "")))
    else:
        doc["desk_checklist"] = {"ready": None}
        doc["history"].append(_hist(actor, "desk_ready_cleared", body.note or ""))
    await _save(doc)
    return await _checklist(doc, s)


# ───────────────────────── pt.425 — booking order to ONE agency (details in the text, no documents) ─────────────────────────
def _sel_options(doc: dict) -> tuple:
    sel = doc.get("selection") or {}
    opts = doc.get("options") or {}
    fo = next((o for o in opts.get("flight") or [] if o.get("option_id") == sel.get("flight_option_id")), None)
    ho = next((o for o in opts.get("hotel") or [] if o.get("option_id") == sel.get("hotel_option_id")), None)
    return fo, ho


def _booking_text(doc: dict, s: dict, rows: list, vendor: str = "") -> str:
    n = len(rows)
    cur = doc.get("currency") or "AED"
    fo, ho = _sel_options(doc)
    fl, hot = doc.get("flight") or {}, doc.get("hotel") or {}
    lines = [f"Booking request · {doc.get('number')}" + (f" · to {vendor}" if vendor else ""),
             f"Please book and issue the tickets / vouchers below and send the e-tickets to the travel desk. Bill to Nishka Jewellery, {doc.get('number')} on the invoice.", "",
             f"Route: {doc.get('from_city')} ({doc.get('from_airport') or '—'}) → {doc.get('to_city')} ({doc.get('to_airport') or '—'}) · {'one-way' if doc.get('trip_type') == 'one_way' else 'return' if doc.get('trip_type') == 'return' else doc.get('trip_type') or 'return'}",
             f"Dates: depart {ddmmyyyy(doc.get('depart_date'))}" + (f" · return {ddmmyyyy(doc.get('return_date'))}" if doc.get("return_date") else "") + (f" · {doc.get('time_window')}" if doc.get("time_window") else ""),
             f"Passengers: {n}"]
    if doc.get("multi_city"):
        lines.append("Legs: " + " | ".join(f"{m.get('from_city')} → {m.get('to_city')} {ddmmyyyy(m.get('date'))}" for m in doc["multi_city"]))
    if fo:
        lines.append(f"Flight (as quoted): {fo.get('airline')}" + (f" {fo.get('flight_numbers')}" if fo.get("flight_numbers") else "") + f" · {CABINS.get(fo.get('cabin_class'), 'Economy')}"
                     + (f" · dep {fo.get('depart_at')}" if fo.get("depart_at") else "") + (f" · arr {fo.get('arrive_at')}" if fo.get("arrive_at") else "")
                     + (f" · return dep {fo.get('return_depart_at')}" if fo.get("return_depart_at") else "") + (f" · {cur} {float(fo.get('fare_per_person') or 0):,.2f}/person" if fo.get("fare_per_person") else "")
                     + (f" · baggage {fo.get('baggage')}" if fo.get("baggage") else ""))
    elif fl.get("required", True) and doc.get("travel_mode") != "ground":
        lines.append(f"Flight: {CABINS.get(fl.get('cabin_class') or _allowed_cabin(_active_lines(doc), s), 'Economy')}" + (f" · preferred {fl['preferred_airline']}" if fl.get("preferred_airline") else ""))
    if ho:
        lines.append(f"Hotel (as quoted): {ho.get('name')}" + (f" · {ho.get('room_type')}" if ho.get("room_type") else "") + f" · check-in {ddmmyyyy(hot.get('check_in'))} · check-out {ddmmyyyy(hot.get('check_out'))} · {ho.get('nights') or hot.get('nights') or '—'} night(s) · {ho.get('rooms') or 1} room(s)"
                     + (f" · {cur} {float(ho.get('rate_per_night') or 0):,.2f}/night" if ho.get("rate_per_night") else ""))
    elif hot.get("required"):
        lines.append(f"Hotel: {hot.get('city') or doc.get('to_city')} · check-in {ddmmyyyy(hot.get('check_in'))} · check-out {ddmmyyyy(hot.get('check_out'))} · {hot.get('nights') or '—'} night(s)" + (f" · {hot['room_type']}" if hot.get("room_type") else ""))
    if (doc.get("other") or {}).get("transfer_needed"):
        lines.append("Airport transfer needed")
    sel = doc.get("selection") or {}
    if sel.get("total"):
        lines.append(f"Agreed total: {cur} {float(sel['total']):,.2f}")
    lines += ["", "Passengers (as per passport):", _pax_text(rows), "", "Please confirm the booking by reply with the PNR / e-ticket numbers.", f"— {s.get('desk_contact') or 'Nishka Jewellery travel desk'}"]
    return "\n".join(lines)


class BookingOrderIn(BaseModel):
    vendor: str = ""
    text: Optional[str] = None
    extra_email: Optional[str] = ""


@router.get("/requests/{trip_id}/booking-order")
async def booking_order_preview(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    rows = _pax_rows(doc)
    vendors = [_vendor_contact(v) for v in (s.get("vendors") or []) if v.get("name")]
    fo, ho = _sel_options(doc)
    await audit(actor, "passenger_details_viewed", doc, f"booking order preview · {len(rows)} traveler(s)")
    return {"text": _booking_text(doc, s, rows), "vendors": vendors, "sent": doc.get("booking_orders") or [], "has_selection": bool(fo or ho),
            "missing": [{"name": r["name"], "missing": r["missing"]} for r in rows if r.get("missing")]}


@router.post("/requests/{trip_id}/booking-order")
async def send_booking_order(trip_id: str, body: BookingOrderIn, request: Request):
    """Desk picks ONE agency; the e-mail (and WhatsApp when the agency has a number) carries every booking detail in the text.
    Passport copies are never attached (owner's choice) — the desk sends documents separately if the agency asks."""
    from routes.email_service import send_email
    from routes.whatsapp_service import send_whatsapp_text
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    if doc.get("status") in ("draft", "pending_line_manager", "pending_operations_head", "sent_back", "rejected", "cancelled"):
        raise HTTPException(status_code=400, detail="The request must be approved and with the travel desk before an agency can be asked to book")
    vendor = next((v for v in (s.get("vendors") or []) if v.get("name") == (body.vendor or "").strip()), None)
    extra = (body.extra_email or "").strip()
    if not vendor and not re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", extra):
        raise HTTPException(status_code=400, detail="Pick one agency (Travel → Agencies) or type the agency's e-mail")
    vc = _vendor_contact(vendor) if vendor else {"name": extra, "email": extra, "phone": None}
    email_to = vc.get("email") or (extra if re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", extra) else None)
    if not email_to and not vc.get("phone"):
        raise HTTPException(status_code=400, detail=f"{vc.get('name')} has no e-mail or WhatsApp number — add it under Travel → Agencies or type an e-mail")
    text = (body.text or _booking_text(doc, s, _pax_rows(doc), vc.get("name") or "")).strip()[:8000]
    html = f"<pre style='font-family:Inter,Arial,sans-serif;font-size:13px;white-space:pre-wrap'>{_html.escape(text)}</pre>"
    row = {"vendor": vc.get("name"), "email": email_to, "phone": vc.get("phone"), "email_status": None, "whatsapp_status": None}
    if email_to:
        try:
            r = await send_email([email_to], f"[Nishka Jewellery] Booking request · {doc.get('number')} · {doc.get('from_city')} → {doc.get('to_city')} · {ddmmyyyy(doc.get('depart_date'))}", html)
            row["email_status"] = "sent" if r.get("success") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            row["email_status"] = f"failed: {e}"
    if vc.get("phone"):
        try:
            r = await send_whatsapp_text(vc["phone"], text[:3500], context={"module": "routes.travel_desk_tools", "kind": "booking_order", "sent_by": str(actor["employee_id"]), "trip_id": trip_id})
            row["whatsapp_status"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            row["whatsapp_status"] = f"failed: {e}"
    stamp = {"at": _now(), "by": _who(actor), "vendor": vc.get("name"), "result": row}
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"booking_orders": stamp, "history": _hist(actor, "booking_order_sent", f"to {vc.get('name')}")}, "$set": {"updated_at": _now(), "booking_agency": vc.get("name")}})
    await db[tn.NOTIFY_LOG].insert_one({"log_id": str(uuid.uuid4()), "trip_id": doc["trip_id"], "number": doc.get("number"), "kind": "booking_order", "at": _now(), "recipients": [row], "message": text[:500], "subject": "Booking request"})
    await audit(actor, "booking_order_sent", doc, vc.get("name") or "")
    return {"sent": row, "text": text}


class VendorsIn(BaseModel):
    vendors: List[dict]


@router.get("/vendors")
async def list_vendors(request: Request):
    """Agencies / airlines / hotels the desk works with — readable by the desk, Ops Head, Accounts and admins."""
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["admin"] or caps["ops_head"] or caps["accounts"]):
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can see the agency list")
    return {"vendors": [{**v, **{k: _vendor_contact(v)[k] for k in ("email", "phone")}} for v in (s.get("vendors") or []) if v.get("name")],
            "can_edit": bool(caps["desk"] or caps["admin"] or caps["ops_head"])}


@router.put("/vendors")
async def save_vendors(body: VendorsIn, request: Request):
    """pt.425 — the travel desk itself keeps the agency list (admins / Ops Head too)."""
    from routes.travel import SETTINGS_COLL
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["admin"] or caps["ops_head"]):
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head or admins can change the agency list")
    vendors = [{"name": str(v.get("name") or "").strip()[:120], "type": str(v.get("type") or "agency")[:20] if str(v.get("type") or "agency") in ("agency", "airline", "hotel") else "agency",
                "contact": str(v.get("contact") or "").strip()[:160], "country": str(v.get("country") or "")[:10] if str(v.get("country") or "") in ("", "UAE", "India") else ""}
               for v in body.vendors if str(v.get("name") or "").strip()][:100]
    names = [v["name"].lower() for v in vendors]
    if len(names) != len(set(names)):
        raise HTTPException(status_code=400, detail="Two agencies have the same name")
    await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": {"vendors": vendors, "updated_at": _now(), "updated_by": _who(actor)}}, upsert=True)
    await audit(actor, "vendors_updated", {"trip_id": None, "number": "settings"}, f"{len(vendors)} agencies")
    return {"vendors": [{**v, **{k: _vendor_contact(v)[k] for k in ("email", "phone")}} for v in vendors], "can_edit": True}


# ───────────────────────── pt.427 — agency e-ticket reply → attached to the trip, auto-booked or one-tap confirm ─────────────────────────
TICKET_RX = re.compile(r"e-?ticket|ticket(s)?\s+(attached|issued|confirmed)|\bPNR\b|booking\s+(confirmation|confirmed|reference)|itinerary\s+receipt|confirmation\s+(no|number)|\bticketed\b|hotel\s+voucher", re.I)


def _looks_like_ticket(mail: dict, doc: dict, strict: bool = False) -> bool:
    blob = f"{mail.get('subject') or ''}\n{(mail.get('text') or '')[:4000]}\n" + " ".join(a.get("name") or "" for a in mail.get("attachments") or [])
    if TICKET_RX.search(blob):
        return True
    if strict:   # pt.513 — a sender that is not a saved agency must say it is a ticket
        return False
    # we asked this agency to book → treat its reply as a ticket first; the reader falls back to a quote when it is not one
    return bool(doc.get("booking_orders")) and doc.get("status") in ("option_selected", "booked", "with_travel_desk", "options_sent")


def _ticket_complete(doc: dict, parsed: dict) -> bool:
    """Every active traveler has a ticket number, there is a PNR, names match, and a hotel (if required) has its confirmation."""
    if not parsed.get("pnr") or parsed.get("kind") not in ("eticket",):
        return False
    if (parsed.get("confidence") or 0) < 0.75 or parsed.get("missing") or parsed.get("unmatched"):
        return False
    if any(m.get("match") != "exact" or not m.get("ticket_no") for m in parsed.get("matches") or []):
        return False
    hot = doc.get("hotel") or {}
    if hot.get("required") and hot.get("status") != "booked" and not ((parsed.get("hotel") or {}).get("confirmation_no")):
        return False
    return doc.get("status") in ("option_selected", "options_sent", "with_travel_desk") and not any(t.get("missing") for t in _active_lines(doc))


def _inbound_actor() -> dict:
    return {"employee_id": "inbound", "name": "Agency e-mail"}


async def _store_ticket_files(doc: dict, used: list, sender: str) -> list:
    lines = _active_lines(doc)
    files = []
    for a in used[:6]:
        name_l = (a.get("name") or "").lower()
        owner = next((t for t in lines if any(part and part.lower() in name_l for part in (t.get("name") or "").split() if len(part) > 2)), None) if len(lines) > 1 else (lines[0] if lines else None)
        f = await _store_quote_file(doc["trip_id"], a, sender)
        if not f:
            continue
        upd = {"kind": "eticket" if owner else "attachment", "label": "E-ticket (agency e-mail)", "employee_id": owner["employee_id"] if owner else None, "pending_review": True}
        await db[FILES].update_one({"file_id": f["file_id"]}, {"$set": upd})
        files.append({**f, **upd})
    return files


async def _capture_ticket(doc: dict, mail: dict, txt: str, imgs: list, used: list, s: dict, log: dict) -> Optional[dict]:
    from routes import travel_notify as tn
    from routes.travel_hotel import _reply_ids
    parsed = await _ticket_parse(doc, txt, imgs, "inbound")
    if parsed.get("kind") not in ("eticket", "voucher") and not parsed.get("pnr") and not (parsed.get("hotel") or {}).get("confirmation_no"):
        return None  # not a ticket after all → quote path
    keep = [a for a in (mail.get("attachments") or []) if (a.get("content_type") or "").lower() == "application/pdf" or (a.get("name") or "").lower().endswith(".pdf")
            or re.search(r"ticket|itinerary|voucher|confirm|booking|receipt", (a.get("name") or "").lower())
            or ((a.get("content_type") or "").startswith("image/") and len(a.get("data") or b"") >= 15000)]  # skip signature logos
    files = await _store_ticket_files(doc, keep or used, mail.get("sender") or "")
    entry = {"inbox_id": str(uuid.uuid4())[:8], "at": _now(), "sender": (mail.get("sender") or "")[:160], "subject": (mail.get("subject") or "")[:200], "kind": parsed.get("kind"),
             "airline": parsed.get("airline"), "pnr": parsed.get("pnr"), "flight_numbers": parsed.get("flight_numbers"), "flight_cost": parsed.get("flight_cost"), "currency": parsed.get("currency"),
             "hotel": parsed.get("hotel"), "matches": parsed.get("matches") or [], "unmatched": parsed.get("unmatched") or [], "confidence": parsed.get("confidence"), "note": parsed.get("note"),
             "files": [{"file_id": f["file_id"], "name": f["name"], "employee_id": f.get("employee_id")} for f in files], "status": "new"}
    complete = _ticket_complete(doc, parsed)
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"ticket_inbox": {"$each": [entry], "$slice": -10}, "history": _hist(_inbound_actor(), "ticket_received", f"{parsed.get('pnr') or 'no PNR'} · {len(files)} file(s) · from {(mail.get('sender') or '?')[:60]}")}, "$set": {"updated_at": _now()}})
    await db["travel_inbound_log"].insert_one({**log, "status": "ticket_stored", "inbox_id": entry["inbox_id"], "pnr": parsed.get("pnr"), "files": len(files), "complete": complete})
    desk = await tn.people(_reply_ids(doc, s))
    if complete:
        fresh = await db[REQ].find_one({"trip_id": doc["trip_id"]}, {"_id": 0})
        try:
            await _book_from_entry(fresh, entry, _inbound_actor(), s, {"desk": False}, source="auto-booked from the agency e-mail")
            await db[REQ].update_one({"trip_id": doc["trip_id"], "ticket_inbox.inbox_id": entry["inbox_id"]}, {"$set": {"ticket_inbox.$.status": "auto_booked", "ticket_inbox.$.decided_at": _now()}})
            await db[FILES].update_many({"trip_id": doc["trip_id"], "pending_review": True}, {"$unset": {"pending_review": ""}})
            tn.kick(tn.dispatch(kind="ticket_auto_booked", doc=fresh, people_rows=desk, head=f"🎫 Booked from the agency e-mail · {doc['number']}", lead=f"PNR {parsed.get('pnr')} · {len(files)} file(s) attached · every traveler matched — the travelers have been told.",
                                link=tn.portal_link(doc["trip_id"]), s=s, notif_type="travel_ticket_auto_booked"))
            return {"matched": True, "number": doc["number"], "stored": True, "ticket": True, "auto_booked": True, "inbox_id": entry["inbox_id"], "pnr": parsed.get("pnr"), "files": len(files)}
        except Exception as e:  # noqa: BLE001 — fall back to the one-tap review
            logger.warning("[travel-inbound] auto-book failed for %s: %s", doc["number"], e)
    issues = (parsed.get("missing") or 0) + (parsed.get("name_issues") or 0)
    tn.kick(tn.dispatch(kind="ticket_received", doc=doc, people_rows=desk, head=f"🎫 E-ticket received · {doc['number']}", lead=f"PNR {parsed.get('pnr') or '—'} · {len(files)} file(s) attached" + (f" · {issues} name / ticket issue(s)" if issues else "") + " — review and confirm the booking with one tap.",
                        link=tn.portal_link(doc["trip_id"]), s=s, notif_type="travel_ticket_received"))
    return {"matched": True, "number": doc["number"], "stored": True, "ticket": True, "auto_booked": False, "inbox_id": entry["inbox_id"], "pnr": parsed.get("pnr"), "files": len(files), "issues": issues}


async def _book_from_entry(doc: dict, entry: dict, actor: dict, s: dict, caps: dict, source: str, override: Optional[dict] = None) -> dict:
    from routes.travel_desk import apply_booking, BookIn, FlightBookIn, HotelBookIn, TicketIn
    ov = override or {}
    pnr = (ov.get("pnr") or entry.get("pnr") or "").strip()
    tickets = ov.get("tickets") if ov.get("tickets") is not None else [{"employee_id": m["employee_id"], "ticket_no": m.get("ticket_no") or "", "cost": m.get("cost")} for m in entry.get("matches") or [] if m.get("employee_id")]
    flight = FlightBookIn(pnr=pnr, airline=ov.get("airline") or entry.get("airline") or "", cost=ov.get("flight_cost", entry.get("flight_cost")),
                          tickets=[TicketIn(employee_id=t["employee_id"], ticket_no=str(t.get("ticket_no") or ""), cost=t.get("cost") or 0) for t in tickets]) if pnr and (doc.get("flight") or {}).get("status") != "booked" else None
    h = ov.get("hotel") if ov.get("hotel") is not None else (entry.get("hotel") or {})
    hotel = HotelBookIn(confirmation_no=h.get("confirmation_no") or "", name=h.get("name") or "", cost=h.get("cost")) if (h or {}).get("confirmation_no") and (doc.get("hotel") or {}).get("required") and (doc.get("hotel") or {}).get("status") != "booked" else None
    if not flight and not hotel:
        raise HTTPException(status_code=400, detail="Nothing to book from this e-mail — add the PNR or hotel confirmation number")
    return await apply_booking(doc, BookIn(flight=flight, hotel=hotel, note=f"From agency e-mail '{(entry.get('subject') or '')[:80]}'"), actor, s, caps, source=source)


class TicketConfirmIn(BaseModel):
    pnr: Optional[str] = None
    airline: Optional[str] = None
    flight_cost: Optional[float] = None
    tickets: Optional[List[dict]] = None
    hotel: Optional[dict] = None


@router.get("/requests/{trip_id}/ticket-inbox")
async def ticket_inbox(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    return {"entries": list(reversed(doc.get("ticket_inbox") or [])), "inbound": inbound_info(reveal=False)}


@router.post("/requests/{trip_id}/ticket-inbox/{inbox_id}/confirm")
async def ticket_inbox_confirm(trip_id: str, inbox_id: str, body: TicketConfirmIn, request: Request):
    """One tap: the desk accepts the parsed PNR / ticket numbers (optionally corrected) → the trip is booked, files released to the travelers."""
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    entry = next((e for e in doc.get("ticket_inbox") or [] if e.get("inbox_id") == inbox_id), None)
    if not entry:
        raise HTTPException(status_code=404, detail="E-mail not found on this trip")
    if entry.get("status") in ("confirmed", "auto_booked"):
        raise HTTPException(status_code=400, detail="This e-mail was already used to book")
    await _book_from_entry(doc, entry, actor, s, caps, source="confirmed from the agency e-mail", override=body.model_dump(exclude_none=True))
    await db[REQ].update_one({"trip_id": trip_id, "ticket_inbox.inbox_id": inbox_id}, {"$set": {"ticket_inbox.$.status": "confirmed", "ticket_inbox.$.decided_at": _now(), "ticket_inbox.$.decided_by": _who(actor)}})
    await db[FILES].update_many({"trip_id": trip_id, "pending_review": True}, {"$unset": {"pending_review": ""}})
    fresh = await db[REQ].find_one({"trip_id": trip_id}, {"_id": 0})
    return await _public(fresh, actor, caps, s)


@router.post("/requests/{trip_id}/ticket-inbox/{inbox_id}/dismiss")
async def ticket_inbox_dismiss(trip_id: str, inbox_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    entry = next((e for e in doc.get("ticket_inbox") or [] if e.get("inbox_id") == inbox_id), None)
    if not entry:
        raise HTTPException(status_code=404, detail="E-mail not found on this trip")
    await db[REQ].update_one({"trip_id": trip_id, "ticket_inbox.inbox_id": inbox_id}, {"$set": {"ticket_inbox.$.status": "dismissed", "ticket_inbox.$.decided_at": _now(), "ticket_inbox.$.decided_by": _who(actor)}})
    for f in entry.get("files") or []:
        await db[FILES].update_one({"file_id": f["file_id"]}, {"$set": {"kind": "attachment", "label": "Agency e-mail attachment", "employee_id": None}, "$unset": {"pending_review": ""}})
    await audit(actor, "ticket_inbox_dismissed", doc, entry.get("pnr") or inbox_id)
    fresh = await db[REQ].find_one({"trip_id": trip_id}, {"_id": 0})
    return await _public(fresh, actor, caps, s)
