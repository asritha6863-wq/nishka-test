"""pt.372 — Travel desk booking helpers: paste-a-quote (LLM) · e-ticket / voucher reader with passenger-name check · passenger details
+ agency RFQ · live policy context · fare memory · pre-booking checklist · quick search links (Skyscanner, Google Flights, Booking…)."""
import base64
import io
import json
import logging
import re
import time as _time
import uuid
from datetime import date, timedelta
from typing import List, Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from pydantic import BaseModel

from database import db
from routes.travel import (REQ, FILES, CABINS, CABIN_RANK, _ctx, _get, _save, _active_lines, _now, _r2, _who, _hist, _parse_date, _d, ddmmyyyy, audit,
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


def _desk(caps: dict):
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk can use the booking helpers")


# ───────────────────────── shared LLM reader (same model + meter + cap as receipt OCR) ─────────────────────────
async def _extract_inputs(file: Optional[UploadFile], text: Optional[str]):
    """→ (plain_text, [image_b64]) from a pasted text and/or an uploaded PDF / image. Scanned PDFs are rendered to images."""
    from routes.travel_claims import _prep_image
    txt, imgs = (text or "").strip(), []
    if file is not None:
        raw = await file.read()
        if len(raw) > 12 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File is too large (max 12 MB)")
        ct = (file.content_type or "").lower()
        if ct == "application/pdf" or (file.filename or "").lower().endswith(".pdf"):
            try:
                import fitz
                pdf = fitz.open(stream=raw, filetype="pdf")
                pages = [p.get_text() for p in pdf][:6]
                ptxt = "\n".join(pages).strip()
                if len(ptxt) >= 80:
                    txt = (txt + "\n\n" + ptxt).strip()
                else:   # scanned → images of the first 3 pages
                    for p in list(pdf)[:3]:
                        pix = p.get_pixmap(dpi=110)
                        imgs.append(base64.b64encode(pix.tobytes("png")).decode())
            except HTTPException:
                raise
            except Exception as e:  # noqa: BLE001
                raise HTTPException(status_code=400, detail=f"Could not read that PDF ({e})")
        else:
            try:
                imgs.append(_prep_image(raw))
            except ValueError:
                raise HTTPException(status_code=400, detail="Upload a PDF or a photo / screenshot (JPEG, PNG, WEBP)")
    if not txt and not imgs:
        raise HTTPException(status_code=400, detail="Paste the quote text or upload the quote (PDF / screenshot)")
    return txt[:20000], imgs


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
              '"return_depart_at": str|null, "return_arrive_at": str|null, "cabin_class": "economy"|"premium_economy"|"business"|"first", "fare_per_person": number|null, '
              '"taxes": number|null, "total": number|null, "baggage": str|null, "rules": str|null, "valid_until": "YYYY-MM-DD"|null, "itinerary": str|null, "note": str|null}], '
              '"hotel": [{"name": str, "address": str|null, "distance": str|null, "room_type": str|null, "rate_per_night": number|null, "nights": int|null, "rooms": int|null, '
              '"taxes": number|null, "total": number|null, "valid_until": "YYYY-MM-DD"|null, "note": str|null}], "confidence": 0..1, "note": str}. '
              "Up to 3 flight and 3 hotel options. fare_per_person = base fare for ONE passenger; taxes = taxes/fees for ALL passengers if stated that way; total = quoted total for the party. "
              "If the quote lists a single all-in price per person, put it in fare_per_person and leave taxes null. Dates without a year belong to the trip dates given. "
              "Dirham / Dhs / DH / AED → AED, ₹ / Rs → INR, $ → USD. Missing fields → null. If nothing looks like a quote, return empty lists and explain in note.")


@router.post("/requests/{trip_id}/options/parse")
async def parse_quote(trip_id: str, request: Request, text: Optional[str] = Form(None), file: Optional[UploadFile] = File(None)):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    txt, imgs = await _extract_inputs(file, text)
    data = await _llm_json(_QUOTE_SYS, f"{_trip_ctx(doc)}\n\nQUOTE:\n{txt or '(see attached image)'}", imgs, str(actor["employee_id"]), "quote", trip_id)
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
                   "rules": str(o.get("rules") or "").strip()[:200], "valid_until": _parse_date(o.get("valid_until")), "itinerary": str(o.get("itinerary") or "").strip()[:600], "note": str(o.get("note") or "").strip()[:200]})
    for o in (data.get("hotel") or [])[:3]:
        if not isinstance(o, dict) or not str(o.get("name") or "").strip():
            continue
        nights = int(_num(o.get("nights")) or 0) or ((doc.get("hotel") or {}).get("nights") or None)
        ho.append({"name": str(o.get("name")).strip()[:120], "address": str(o.get("address") or "").strip()[:160], "distance": str(o.get("distance") or "").strip()[:60], "room_type": str(o.get("room_type") or "").strip()[:80],
                   "rate_per_night": _num(o.get("rate_per_night")), "nights": nights, "rooms": int(_num(o.get("rooms")) or 0) or None, "taxes": _num(o.get("taxes")), "total": _num(o.get("total")),
                   "valid_until": _parse_date(o.get("valid_until")), "note": str(o.get("note") or "").strip()[:200]})
    return {"flight": fl, "hotel": ho, "currency": cur, "currency_differs": cur != doc.get("currency"), "confidence": data.get("confidence"), "chars": len(txt), "images": len(imgs),
            "note": (data.get("note") or "").strip()[:300] or (f"Read {len(fl)} flight and {len(ho)} hotel option(s) — check every figure before sending" if fl or ho else "Nothing that looks like a quote was found")}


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
    txt, imgs = await _extract_inputs(file, None)
    data = await _llm_json(_TICKET_SYS, f"{_trip_ctx(doc)}\nTravelers on this trip: " + "; ".join(f"{t['name']} (passport: {_passport_name(t) or 'n/a'})" for t in _active_lines(doc)) +
                           f"\n\nDOCUMENT:\n{txt or '(see attached image)'}", imgs, str(actor["employee_id"]), "ticket", trip_id)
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
                r = await send_whatsapp_text(t["phone"], text[:3500], context={"module": "routes.travel_desk_tools", "kind": "rfq", "employee_id": str(actor["employee_id"]), "trip_id": trip_id})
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
    for l in BUILTIN_LINKS + [{"key": f"custom-{i}", "name": v.get("name"), "kind": v.get("kind") or "other", "url": v.get("url"), "custom": True} for i, v in enumerate(s.get("desk_links") or []) if v.get("name") and v.get("url")]:
        if l["kind"] == "flight" and doc.get("travel_mode") == "ground":
            continue
        if l["kind"] == "hotel" and not ho.get("required"):
            continue
        if l["key"] in ("skyscanner", "kayak") and not (fi and ti):
            continue
        try:
            url = l["url"].format(**vals)
        except (KeyError, IndexError):
            url = l["url"]
        out.append({"key": l["key"], "name": l["name"], "kind": l["kind"], "url": url, "custom": bool(l.get("custom"))})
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
    return {"flights": flights[:8], "hotels": hotels[:8], "currency": cur,
            "typical": {"fare_per_person": _r2(med(f_aed) / rate_1) if f_aed else None, "fare_min": _r2(min(f_aed) / rate_1) if f_aed else None, "fare_max": _r2(max(f_aed) / rate_1) if f_aed else None,
                        "rate_per_night": _r2(med(h_aed) / rate_1) if h_aed else None, "flights": len(flights), "hotels": len(hotels)}}


async def _checklist(doc: dict, s: dict) -> dict:
    cur = doc.get("currency") or "AED"
    end = _d(doc.get("return_date")) or _d(doc.get("depart_date"))
    files = await db[FILES].find({"trip_id": doc["trip_id"], "deleted": {"$ne": True}, "kind": {"$in": ["passport", "visa"]}}, {"_id": 0, "employee_id": 1, "kind": 1}).to_list(200)
    items = []
    add = lambda key, label, status, detail="", who=None: items.append({"key": key, "label": label, "status": status, "detail": detail, "traveler": who})  # noqa: E731
    for t in _active_lines(doc):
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
        add("options:cabin", f"Flight options within {CABINS[allowed]} class", "warn" if over else "ok", f"above class: {', '.join(over)}" if over else "all options within the allowed class")
        if cap and opts.get("hotel"):
            hi = [o.get("name") for o in opts["hotel"] if _r2(o.get("rate_per_night")) > cap]
            add("options:hotel_cap", f"Hotel rates within {cur} {cap:,.0f}/night", "warn" if hi else "ok", f"above cap: {', '.join(hi)}" if hi else "all hotel options within the cap")
        exp = [o.get("airline") or o.get("name") for part in ("flight", "hotel") for o in opts.get(part) or [] if o.get("valid_until") and _d(o["valid_until"]) and _d(o["valid_until"]) < date.today()]
        add("options:validity", "Quotes still valid", "warn" if exp else "ok", f"expired: {', '.join(exp)}" if exp else "no expired quotes")
    else:
        add("options:none", "Options entered", "info", "no options yet")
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
    return {"policy": _policy(doc, s), "links": _links(doc, s), "fare_memory": await _fare_memory(doc, s), "checklist": await _checklist(doc, s),
            "can_edit": bool(caps["desk"] or caps["admin"]), "vendors": [v.get("name") for v in (s.get("vendors") or []) if v.get("name")]}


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
