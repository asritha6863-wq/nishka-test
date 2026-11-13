"""pt.509 — Hotel booking loop (Travel → "Hotel booking", same approval chain as air travel):
desk asks 2–3 hotels from the Nishka One mailbox → each hotel answers on its own secure link (rooms · rate · taxes · breakfast · cancellation)
→ once every hotel answered the replies go to the requester as options (the desk can send earlier) → requester picks → desk sends the booking
request to that hotel (Accounts copied) → hotel confirms with the amount to pay → Accounts pay (proof e-mailed to the hotel) → the hotel's booking
confirmation + voucher closes the trip. Plain e-mail replies reach the same steps through the inbound-mail hook (`inbound_hotel_reply`)."""
import html
import logging
import re
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from database import db
from routes.travel import (REQ, FILES, STATUSES, CURRENCY_LABEL, _ctx, _get, _save, _public, _can, _active_lines, _now, _r2, _who, _hist, _parse_date,
                           ddmmyyyy, audit, next_number, to_aed, fx_rate_text, get_settings)
from routes.travel_quick_confirm import _hash, _base, _page, _ip, _utc

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel hotel booking"])

TOKENS = "travel_hotel_tokens"
LINK_DAYS = 14
EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
REF_RX = re.compile(r"\bH-([0-9a-f]{6,8})\b", re.I)
RATES_OPEN = ("with_travel_desk", "options_sent")
SYSTEM = {"employee_id": "system", "name": "Nishka One"}
NO_CAPS = {"admin": False, "ops_head": False, "desk": False, "accounts": False, "finance_head": False, "manage": False, "view_all": False, "pii": False}
STAGE_TITLE = {"rates": "Room availability & rate", "booking": "Confirm the booking", "final": "Send the booking confirmation"}
STAGE_KIND = {"rates": "hotel_reply", "booking": "hotel_reply", "final": "voucher"}
KIND_LABEL = {"hotel_reply": "Hotel reply", "voucher": "Hotel voucher", "payment_proof": "Payment proof"}
# pt.510 — the travel desk decides per booking who pays the hotel
PAY_MODES = {"prepaid": "Accounts pay before arrival", "bill_after": "Hotel bills us after the stay", "pay_at_checkin": "Employee pays at check-in"}


# ─────────────────────────────── small helpers ───────────────────────────────
def _email_ok(e: str) -> bool:
    return bool(re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", (e or "").strip()))


def _num(v) -> Optional[float]:
    s = str(v if v is not None else "").replace(",", "").strip()
    try:
        return round(float(s), 2) if s else None
    except ValueError:
        return None


def _txt(f, k: str, n: int = 200) -> str:
    v = f.get(k) if f is not None else None
    return str(v).strip()[:n] if v is not None and not hasattr(v, "read") else ""


def _money(v, cur: str) -> str:
    return f"{cur} {float(v or 0):,.2f}"


def _stay(doc: dict) -> dict:
    return doc.get("hotel") or {}


def _city(doc: dict) -> str:
    return _stay(doc).get("city") or doc.get("to_city") or ""


def _rooms(doc: dict) -> int:
    return 1 if _stay(doc).get("sharing_ok") else max(1, len(_active_lines(doc)))


def _nights(doc: dict) -> int:
    return int(_stay(doc).get("nights") or 1)


def _guests(doc: dict) -> str:
    return ", ".join(t["name"] for t in _active_lines(doc)) or "—"


def _dates(doc: dict) -> str:
    return f"{ddmmyyyy(_stay(doc).get('check_in'))} – {ddmmyyyy(_stay(doc).get('check_out'))}"


def _hotel_actor(name: str) -> dict:
    return {"employee_id": "hotel", "name": (name or "Hotel")[:80]}


def _desk(caps: dict):
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk can do this")


def _rfq_hotel(doc: dict, rfq_id: str) -> Optional[dict]:
    return next((h for h in (doc.get("hotel_rfq") or {}).get("hotels") or [] if h.get("rfq_id") == rfq_id), None)


def _desk_ids(doc: dict, s: dict) -> list:
    h = (doc.get("desk_handler") or {}).get("employee_id")
    return [h] if h else list(s.get("travel_desk_ids") or [])


def _reply_ids(doc: dict, s: dict) -> list:
    """pt.513 — a hotel's reply: the trip's desk people + the 'hotel reply WhatsApp' list (Travel → Settings)."""
    return list(dict.fromkeys(_desk_ids(doc, s) + [str(x) for x in s.get("hotel_reply_alert_ids") or []]))


def _pm(doc: dict) -> str:
    pm = (doc.get("hotel_booking") or {}).get("payment_mode")
    return pm if pm in PAY_MODES else "prepaid"


def _stage_kind(stage: str, doc: dict) -> str:
    """Booking-stage files are the voucher when no payment step follows (bill after the stay / guest pays)."""
    return "voucher" if stage == "booking" and _pm(doc) != "prepaid" else STAGE_KIND[stage]


def _prefs(doc: dict) -> dict:
    """pt.510 — breakfast + special requests: the requester's choice while picking the hotel wins over the request form."""
    h, p = _stay(doc), ((doc.get("selection") or {}).get("hotel_prefs") or {})
    bf = p.get("breakfast") if p.get("breakfast") is not None else (True if h.get("breakfast_needed") else None)
    return {"breakfast": bf, "requests": p.get("requests") or h.get("requests") or ""}


def _guest_rows(doc: dict) -> list:
    p = _prefs(doc)
    rows = [("Breakfast", "required" if p["breakfast"] else "not needed")] if p["breakfast"] is not None else []
    return rows + ([("Guest requests", p["requests"])] if p["requests"] else [])


def _stay_rows(doc: dict) -> list:
    h = _stay(doc)
    rows = [("Reference", doc.get("number") or ""), ("Guest(s)", _guests(doc)), ("City", _city(doc)), ("Check-in", ddmmyyyy(h.get("check_in"))),
            ("Check-out", ddmmyyyy(h.get("check_out"))), ("Nights", str(h.get("nights") or "—")), ("Rooms", f"{_rooms(doc)}" + (" (sharing)" if h.get("sharing_ok") else ""))]
    if h.get("room_type"):
        rows.append(("Room type", h["room_type"]))
    if h.get("area"):
        rows.append(("Near", h["area"]))
    return rows + _guest_rows(doc)


def _sel_hotel(doc: dict) -> Optional[dict]:
    sel = doc.get("selection") or {}
    return next((o for o in (doc.get("options") or {}).get("hotel") or [] if o.get("option_id") == sel.get("hotel_option_id")), None)


async def accounts_emails(s: dict) -> list:
    """Travel → Settings 'Accounts e-mail for hotel bookings' (comma-separated); else the Accounts team's own e-mails."""
    from routes import travel_notify as tn
    raw = [e.strip().lower() for e in re.split(r"[,;\s]+", str(s.get("hotel_accounts_email") or "")) if _email_ok(e)]
    if raw:
        return list(dict.fromkeys(raw))
    return list(dict.fromkeys(p["email"].lower() for p in await tn.people(s.get("accounts_ids") or []) if p.get("email")))


async def _desk_cc(doc: dict, actor: dict) -> list:
    from routes import travel_notify as tn
    ids = [x for x in (str(actor.get("employee_id") or ""), (doc.get("desk_handler") or {}).get("employee_id")) if x and x not in ("system", "hotel")]
    return [p["email"].lower() for p in await tn.people(list(dict.fromkeys(ids))) if p.get("email")]


async def _make_link(doc: dict, stage: str, key: str, hotel: str, keep_old: bool = False) -> str:
    raw = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    if not keep_old:   # pt.514 — a reminder e-mail adds a link; the first e-mail's link keeps working
        await db[TOKENS].update_many({"trip_id": doc["trip_id"], "stage": stage, "rfq_id": key, "used_at": None}, {"$set": {"used_at": now, "superseded": True}})
    await db[TOKENS].insert_one({"token_hash": _hash(raw), "trip_id": doc["trip_id"], "number": doc.get("number"), "stage": stage, "rfq_id": key, "hotel": hotel,
                                 "created_at": now, "expires_at": now + timedelta(days=LINK_DAYS), "purge_at": now + timedelta(days=LINK_DAYS + 60), "used_at": None})
    try:
        await db[TOKENS].create_index("purge_at", expireAfterSeconds=0)
    except Exception:  # noqa: BLE001
        pass
    return f"{_base()}/api/travel/hotel-reply/{raw}"


def _mail_html(title: str, lead: str, rows: list, cta_label: str, cta_url: str, s: dict, after: str = "") -> str:
    trs = "".join(f"<tr><td style='padding:6px 10px;color:#6B7280;font-size:13px;white-space:nowrap'>{html.escape(str(k))}</td>"
                  f"<td style='padding:6px 10px;font-size:13px;font-weight:600;color:#111827'>{html.escape(str(v))}</td></tr>" for k, v in rows)
    btn = (f"<p style='margin:18px 0 6px'><a href='{html.escape(cta_url)}' style='display:inline-block;background:#C04365;color:#fff;text-decoration:none;font-weight:700;"
           f"padding:12px 20px;border-radius:999px;font-size:14px'>{html.escape(cta_label)}</a></p>"
           "<p style='margin:0;font-size:12px;color:#6B7280'>The button opens a short secure form — no login needed. You can also simply reply to this e-mail.</p>") if cta_url else ""
    contact = html.escape(s.get("desk_contact") or "Nishka Jewellery · Travel desk")
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:580px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#C04365;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">Nishka Jewellery · Travel desk</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 8px;font-size:18px">{html.escape(title)}</h2>
      <p style="margin:0 0 14px;font-size:14px;color:#374151;line-height:1.5">{html.escape(lead)}</p>
      <table style="border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:10px">{trs}</table>
      {after}{btn}
      <p style="margin:18px 0 0;font-size:13px;color:#374151">Regards,<br>{contact}</p>
    </div></div></body></html>"""


async def _send(to: str, subject: str, body: str, cc: list, attachment: Optional[tuple] = None) -> str:
    from routes.email_service import send_email, send_email_with_attachment
    cc = [c for c in dict.fromkeys(cc or []) if c and c.lower() != (to or "").lower()]
    try:
        if attachment:
            r = await send_email_with_attachment([to], subject, body, attachment[1], attachment[0], attachment[2] or "application/octet-stream", cc=cc)
        else:
            r = await send_email([to], subject, body, cc=cc)
    except Exception as e:  # noqa: BLE001
        return f"failed: {e}"
    return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"


async def _tell(doc: dict, ids: list, head: str, lead: str, s: dict, kind: str, *, cta: str = "Open request", tone: str = "#0F766E", inapp_only: bool = False):
    from routes import travel_notify as tn
    try:
        await tn.dispatch(kind=kind, doc=doc, people_rows=await tn.people(ids), head=head, lead=lead, link=tn.app_link(doc["trip_id"]), s=s,
                          notif_type="travel_hotel", cta=cta, tone=tone, inapp_only=inapp_only)
    except Exception as e:  # noqa: BLE001
        logger.warning("[travel-hotel] notify %s failed: %s", kind, e)


async def _log_mail(doc: dict, kind: str, rows: list, subject: str):
    from routes import travel_notify as tn
    await db[tn.NOTIFY_LOG].insert_one({"log_id": str(uuid.uuid4()), "trip_id": doc["trip_id"], "number": doc.get("number"), "kind": kind, "at": _now(), "recipients": rows, "message": subject, "subject": subject})


async def _store_uploads(doc: dict, form, kind: str, by: dict, note: str = "") -> list:
    """Every `file` part of a multipart form → travel_files (same storage + type checks as the desk's uploader)."""
    from routes.travel_desk import _store
    out = []
    for up in (form.getlist("file") if form is not None else [])[:4]:
        if not hasattr(up, "read") or not (up.filename or "").strip():
            continue
        fdoc, data = await _store(f"trips/{doc['trip_id']}", up)
        fdoc.update({"trip_id": doc["trip_id"], "employee_id": None, "kind": kind, "label": KIND_LABEL.get(kind, kind), "uploaded_by": by, "note": note[:200]})
        await db[FILES].insert_one(fdoc)
        out.append({**{k: v for k, v in fdoc.items() if k != "_id"}, "_data": data})
    return out


async def _store_mail_files(doc: dict, attachments: list, kind: str, by: dict) -> list:
    from fastapi.concurrency import run_in_threadpool
    from helpers import object_storage
    out = []
    for a in attachments[:5]:
        data = a.get("data") or b""
        if not data:
            continue
        ext = (a.get("name") or "").rsplit(".", 1)[-1].lower() if "." in (a.get("name") or "") else "bin"
        file_id = str(uuid.uuid4())
        path = f"{object_storage.APP_NAME}/travel/trips/{doc['trip_id']}/{file_id}.{ext}"
        stored = await run_in_threadpool(object_storage.put_object, path, data, a.get("content_type") or "application/octet-stream")
        if not stored:
            continue
        fdoc = {"file_id": file_id, "trip_id": doc["trip_id"], "employee_id": None, "kind": kind, "label": KIND_LABEL.get(kind, kind), "name": (a.get("name") or f"reply.{ext}")[:140],
                "size": len(data), "content_type": a.get("content_type") or "application/octet-stream", "storage_path": stored.get("path") or path, "at": _now(), "deleted": False,
                "uploaded_by": by, "note": "received by e-mail"}
        await db[FILES].insert_one(fdoc)
        out.append({k: v for k, v in fdoc.items() if k != "_id"})
    return out


async def _reload(doc: dict) -> dict:
    return await db[REQ].find_one({"trip_id": doc["trip_id"]}, {"_id": 0}) or doc


# ─────────────────────────────── 1) ask hotels for rooms & rates ───────────────────────────────
class AskHotelIn(BaseModel):
    name: str = ""
    email: str = ""


class AskIn(BaseModel):
    hotels: List[AskHotelIn] = []
    note: Optional[str] = ""


@router.post("/requests/{trip_id}/hotel/ask")
async def ask_hotels(trip_id: str, body: AskIn, request: Request):
    from routes.travel_desk import _auto_handler
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    if not _stay(doc).get("required"):
        raise HTTPException(status_code=400, detail="This request has no hotel stay")
    if doc["status"] not in RATES_OPEN:
        raise HTTPException(status_code=400, detail=f"Hotels are asked while the request is with the travel desk (now: {STATUSES.get(doc['status'], doc['status'])})")
    rfq = doc.get("hotel_rfq") or {"hotels": []}
    have = {h["email"] for h in rfq["hotels"]}
    new = []
    for h in body.hotels:
        name, em = h.name.strip()[:120], h.email.strip().lower()[:160]
        if not name and not em:
            continue
        if not name or not _email_ok(em):
            raise HTTPException(status_code=400, detail=f"Each hotel needs a name and a valid reservations e-mail ({name or em})")
        if em in have or em in {x["email"] for x in new}:
            continue
        new.append({"rfq_id": secrets.token_hex(3), "name": name, "email": em})
    if not new:
        raise HTTPException(status_code=400, detail="Add at least one hotel (name + reservations e-mail) that was not asked yet")
    if len(rfq["hotels"]) + len(new) > 6:
        raise HTTPException(status_code=400, detail="Up to 6 hotels can be asked for one stay")
    cc = await _desk_cc(doc, actor)
    note = str(body.note or "").strip()[:500]
    cur = doc.get("currency") or "AED"
    sent = []
    for h in new:
        link = await _make_link(doc, "rates", h["rfq_id"], h["name"])
        subject = f"[Nishka Jewellery] Room availability & rate · {doc['number']} · {_city(doc)} · {_dates(doc)} · Ref H-{h['rfq_id']}"
        lead = (f"Dear {h['name']} reservations team, Nishka Jewellery would like to book the stay below. Please let us know whether rooms are available and your best "
                f"corporate rate in {CURRENCY_LABEL.get(cur, cur)} ({cur}), with taxes, breakfast and the cancellation policy." + (f" Note: {note}" if note else ""))
        h.update({"status": "asked", "asked_at": _now(), "asked_by": _who(actor), "reply": None,
                  "email_status": await _send(h["email"], subject, _mail_html("Room availability & rate", lead, _stay_rows(doc), "Reply with availability & rate", link, s), cc)})
        sent.append({"vendor": h["name"], "email": h["email"], "email_status": h["email_status"]})
    rfq["hotels"] += new
    rfq["note"] = note or rfq.get("note") or ""
    rfq.pop("auto_sent_at", None)
    doc["hotel_rfq"] = rfq
    doc["history"].append(_hist(actor, "hotel_rfq_sent", ", ".join(h["name"] for h in new)))
    _auto_handler(doc, actor, caps)
    await _save(doc)
    await audit(actor, "hotel_rfq_sent", doc, " · ".join(f"{h['name']} {h['email_status']}" for h in new))
    await _log_mail(doc, "hotel_rfq", sent, "Room availability & rate")
    from routes.travel_hotels import remember_hotel   # pt.511 — every asked hotel joins the desk's hotel list
    for h in new:
        await remember_hotel(h["name"], h["email"], city=_city(doc), asked=True)
    return await _public(doc, actor, caps, s)


def read_rates(f, doc: dict) -> dict:
    avail = _txt(f, "available", 5) != "no"
    out = {"available": avail, "note": _txt(f, "note", 500), "contact": _txt(f, "contact", 120)}
    if not avail:
        return out
    acc = _txt(f, "accounts_email", 160).lower()
    if acc and not _email_ok(acc):
        raise ValueError("The accounts e-mail is not valid")
    rate = _num(_txt(f, "rate_per_night", 20))
    if not rate or rate <= 0:
        raise ValueError("Enter the rate per room per night")
    rooms = int(_num(_txt(f, "rooms", 4)) or _rooms(doc))
    nights = _nights(doc)
    taxes = _num(_txt(f, "taxes", 20)) or 0.0
    total = _num(_txt(f, "total", 20)) or _r2(rate * nights * rooms + taxes)
    out.update({"room_type": _txt(f, "room_type", 80) or _stay(doc).get("room_type") or "", "rate_per_night": rate, "rooms": max(1, rooms), "nights": nights, "taxes": taxes, "total": total,
                "breakfast": _txt(f, "breakfast", 5).lower() in ("on", "yes", "true", "1"), "cancellation": _txt(f, "cancellation", 200), "valid_until": _parse_date(_txt(f, "valid_until", 20)),
                "address": _txt(f, "address", 200), "accounts_email": acc, "map_link": _map(_txt(f, "map_link", 500)), "checkout_time": _txt(f, "checkout_time", 30)})
    return out


def _map(v: str) -> str:
    if v and not re.match(r"^https?://\S+$", v, re.I):
        raise ValueError("The map link must start with http:// or https://")
    return v


def _option(h: dict, doc: dict) -> dict:
    r = h.get("reply") or {}
    return {"name": h["name"], "address": r.get("address") or "", "room_type": r.get("room_type") or "", "rate_per_night": r.get("rate_per_night") or 0, "nights": r.get("nights"),
            "rooms": r.get("rooms"), "taxes": r.get("taxes") or 0, "total": r.get("total"), "valid_until": r.get("valid_until"), "note": (r.get("note") or "")[:300],
            "availability": "Available", "email": h["email"], "rfq_id": h["rfq_id"], "breakfast": bool(r.get("breakfast")), "cancellation": r.get("cancellation") or "",
            "accounts_email": r.get("accounts_email") or ""}


def _summary(r: dict, cur: str) -> str:
    if not r.get("available"):
        return "no rooms for these dates"
    return f"rooms available · {_money(r['rate_per_night'], cur)}/night · total {_money(r['total'], cur)}" + (" · breakfast included" if r.get("breakfast") else "")


async def apply_rates(doc: dict, rfq_id: str, r: dict, by: dict, via: str, s: dict, files: list) -> dict:
    """A hotel's answer (link form · desk · read from its e-mail) — atomic on its own row so two hotels answering together never overwrite each other."""
    from routes import travel_notify as tn
    h = _rfq_hotel(doc, rfq_id)
    if not h:
        raise HTTPException(status_code=404, detail="Hotel enquiry not found")
    cur = doc.get("currency") or "AED"
    summary = _summary(r, cur)
    reply = {**{k: v for k, v in r.items()}, "currency": cur}
    hist = _hist(by, "hotel_replied", f"{h['name']}: {summary}" + {"email": " (read from the hotel's e-mail)", "desk": " (recorded by the desk)"}.get(via, ""))
    upd = {"hotel_rfq.hotels.$[h].status": "replied" if r["available"] else "declined", "hotel_rfq.hotels.$[h].reply": reply, "hotel_rfq.hotels.$[h].replied_at": _now(),
           "hotel_rfq.hotels.$[h].via": via, "hotel_rfq.hotels.$[h].recorded_by": _who(by) if via == "desk" else None,
           "hotel_rfq.hotels.$[h].file_ids": [f["file_id"] for f in files], "updated_at": _now()}
    push = {"history": hist}
    if doc.get("travel_mode") != "hotel" and r["available"]:   # air trip + hotel → "Quotes received" in the desk's Options editor
        push["quote_inbox"] = {"$each": [{"inbox_id": str(uuid.uuid4())[:8], "at": _now(), "sender": f"{h['name']} <{h['email']}>", "subject": f"Hotel reply · Ref H-{rfq_id}",
                                          "flight": [], "hotel": [_option({**h, "reply": reply}, doc)], "currency": cur, "currency_differs": False, "confidence": 1,
                                          "note": summary, "files": [{"file_id": f["file_id"], "name": f["name"]} for f in files], "status": "new"}], "$slice": -20}
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": upd, "$push": push}, array_filters=[{"h.rfq_id": rfq_id}])
    await audit(by, "hotel_replied", doc, f"{h['name']} · {summary} · via {via}")
    from routes.travel_hotels import remember_hotel
    await remember_hotel(h["name"], h["email"], city=_city(doc), accounts_email=r.get("accounts_email") or "", address=r.get("address") or "", map_link=r.get("map_link") or "",
                         checkout_time=r.get("checkout_time") or "")
    fresh = await _reload(doc)
    pending = [x["name"] for x in fresh["hotel_rfq"]["hotels"] if x["status"] == "asked"]
    auto = await _maybe_auto_send(fresh, s)
    if auto:
        tail = " Every hotel has answered — the options went to the requester to choose."
    elif pending:
        tail = f" Still waiting for {', '.join(pending)}."
    elif fresh.get("status") == "options_sent" and doc.get("travel_mode") == "hotel":
        tail = " The requester already has options — tap Send options again to include this hotel."
    elif doc.get("travel_mode") == "hotel":
        tail = " All hotels answered — check and send the options to the requester." if any(x["status"] == "replied" for x in fresh["hotel_rfq"]["hotels"]) else " No hotel has rooms — ask other hotels."
    else:
        tail = " The rate is under Options → Quotes received."
    tn.kick(_tell(fresh, _reply_ids(fresh, s) if via in ("email", "link") else _desk_ids(fresh, s), f"🏨 {h['name']} replied · {doc['number']}", f"{summary[0].upper()}{summary[1:]}.{tail}", s, "hotel_replied", cta="Open request"))
    doc.clear()
    doc.update(fresh)
    return h


async def send_hotel_options(doc: dict, hotels: list, actor: dict, s: dict, caps: dict, message: str = "") -> dict:
    from routes.travel_desk import apply_options, OptionsIn, HotelOptionIn
    from routes.travel_hotels import saved_hotel
    hs = sorted(hotels, key=lambda h: _r2((h.get("reply") or {}).get("total")))[:3]
    rows = [_option(h, doc) for h in hs]
    for o in rows:   # pt.511 — the hotel list remembers the accounts e-mail from an earlier booking
        o["accounts_email"] = o["accounts_email"] or (await saved_hotel(o["email"])).get("accounts_email") or ""
    opts = [HotelOptionIn(**o) for o in rows]
    return await apply_options(doc, OptionsIn(mode="single" if len(opts) == 1 else "three", hotel=opts, message=message), actor, s, caps)


async def _maybe_auto_send(doc: dict, s: dict) -> bool:
    """Hotel-only request with every asked hotel answered (by the link or the desk) → the options go to the requester right away."""
    hs = (doc.get("hotel_rfq") or {}).get("hotels") or []
    if doc.get("travel_mode") != "hotel" or doc.get("status") != "with_travel_desk" or not hs or any(h["status"] == "asked" for h in hs):
        return False
    avail = [h for h in hs if h["status"] == "replied"]
    if not avail or any(h.get("via") == "email" for h in avail):   # a rate read from an e-mail waits for the desk's check
        return False
    claim = await db[REQ].update_one({"trip_id": doc["trip_id"], "status": "with_travel_desk", "hotel_rfq.auto_sent_at": {"$exists": False}}, {"$set": {"hotel_rfq.auto_sent_at": _now()}})
    if not claim.modified_count:
        return False
    doc["hotel_rfq"]["auto_sent_at"] = _now()
    await send_hotel_options(doc, avail, SYSTEM, s, NO_CAPS, "Every hotel we asked has answered — pick the one you prefer.")
    return True


class SendOptsIn(BaseModel):
    rfq_ids: List[str] = []
    message: Optional[str] = ""


@router.post("/requests/{trip_id}/hotel/send-options")
async def hotel_send_options(trip_id: str, body: SendOptsIn, request: Request):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    if doc.get("travel_mode") != "hotel":
        raise HTTPException(status_code=400, detail="For trips with flights the hotel rates are under Options → Quotes received")
    if doc["status"] not in RATES_OPEN:
        raise HTTPException(status_code=400, detail=f"Options are sent while the request is with the travel desk (now: {STATUSES.get(doc['status'], doc['status'])})")
    hs = [h for h in (doc.get("hotel_rfq") or {}).get("hotels") or [] if h["status"] == "replied" and (not body.rfq_ids or h["rfq_id"] in body.rfq_ids)]
    if not hs:
        raise HTTPException(status_code=400, detail="No hotel has offered rooms yet — record a reply or ask more hotels")
    await send_hotel_options(doc, hs, actor, s, caps, str(body.message or "").strip()[:500])
    return await _public(doc, actor, caps, s)


# ─────────────────────────────── 2) booking request to the chosen hotel ───────────────────────────────
class BookReqIn(BaseModel):
    email: Optional[str] = ""            # the hotel's front desk / reservations
    accounts_email: Optional[str] = ""   # pt.510 — the hotel's accounts e-mail, copied when known
    payment_mode: Optional[str] = "prepaid"
    note: Optional[str] = ""


def _billing(pm: str, nishka_acc: list) -> str:
    if pm == "bill_after":
        return "Bill to Nishka Jewellery — after check-out please e-mail the invoice to " + (", ".join(nishka_acc) or "our Accounts team")
    if pm == "pay_at_checkin":
        return "The guest pays the hotel directly at check-in / check-out"
    return "Paid by Nishka Jewellery Accounts before arrival"


def _booking_lead(pm: str, hotel: str, acc_em: str, note: str) -> str:
    lead = f"Dear {hotel} reservations team, please book the stay below at the rate you quoted. "
    if pm == "prepaid":
        lead += "Confirm the booking with the amount to pay and your payment details — our Accounts team (copied) pays before arrival, and you then send the booking confirmation."
    elif pm == "bill_after":
        lead += "Please confirm with your booking confirmation number / voucher. The stay is billed to Nishka Jewellery: after check-out send the invoice directly to our Accounts team (copied)."
    else:
        lead += "Please confirm with your booking confirmation number / voucher. The guest settles the bill at the hotel."
    if acc_em:
        lead += f" Your accounts team ({acc_em}) is copied."
    return lead + (f" Note: {note}" if note else "")


REQ_TOLD = {"prepaid": "The hotel confirms with the amount to pay → Accounts pay → you get the booking confirmation here.",
            "bill_after": "The hotel confirms with the booking confirmation; after the stay it sends the bill straight to Accounts.",
            "pay_at_checkin": "The hotel confirms with the booking confirmation. You pay at the hotel — keep the bill and claim it here after the stay."}


@router.post("/requests/{trip_id}/hotel/booking-request")
async def hotel_booking_request(trip_id: str, body: BookReqIn, request: Request):
    from routes.travel_desk import _auto_handler
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["hotel_send"]:
        raise HTTPException(status_code=400, detail=f"The booking request goes to the hotel after the requester picks it (now: {STATUSES.get(doc['status'], doc['status'])})")
    ho = _sel_hotel(doc)
    if not ho:
        raise HTTPException(status_code=400, detail="No hotel option is selected")
    rh = _rfq_hotel(doc, ho.get("rfq_id") or "")
    em = (body.email or "").strip().lower() or ho.get("email") or (rh or {}).get("email") or ""
    if not _email_ok(em):
        raise HTTPException(status_code=400, detail=f"Type {ho['name']}'s front desk / reservations e-mail")
    from routes.travel_hotels import saved_hotel, remember_hotel
    acc_em = (body.accounts_email or "").strip().lower() or ho.get("accounts_email") or (((rh or {}).get("reply") or {}).get("accounts_email")) or (await saved_hotel(em)).get("accounts_email") or ""
    if acc_em and not _email_ok(acc_em):
        raise HTTPException(status_code=400, detail=f"{ho['name']}'s accounts e-mail is not valid")
    pm = body.payment_mode if body.payment_mode in PAY_MODES else "prepaid"
    key = ho.get("rfq_id") or ho["option_id"]
    cur = doc.get("currency") or "AED"
    note = str(body.note or "").strip()[:500]
    link = await _make_link(doc, "booking", key, ho["name"])
    nishka_acc = await accounts_emails(s) if pm != "pay_at_checkin" else []
    cc = ([acc_em] if acc_em and acc_em != em else []) + nishka_acc + await _desk_cc(doc, actor)
    rows = _stay_rows(doc) + [("Room", ho.get("room_type") or "—"), ("Agreed rate", f"{_money(ho.get('rate_per_night'), cur)} per room per night"),
                              ("Total", _money(ho.get("total"), cur) + (" · breakfast included" if ho.get("breakfast") else "")), ("Payment", _billing(pm, nishka_acc))]
    subject = f"[Nishka Jewellery] Booking request · {doc['number']} · {ho['name']} · {_dates(doc)} · Ref H-{key}"
    status = await _send(em, subject, _mail_html("Booking request", _booking_lead(pm, ho["name"], acc_em, note), rows, "Confirm this booking", link, s), cc)
    doc["hotel_booking"] = {"hotel": {"name": ho["name"], "email": em, "accounts_email": acc_em, "rfq_id": key, "option_id": ho["option_id"]}, "payment_mode": pm,
                            "requested_at": _now(), "requested_by": _who(actor), "email_status": status, "cc": cc, "note": note, "confirm": None, "payment": None, "final": None,
                            "declined": None, "inbox": (doc.get("hotel_booking") or {}).get("inbox") or []}
    doc["status"] = "hotel_requested"
    doc["stage_since"] = _now()
    doc["history"].append(_hist(actor, "hotel_booking_requested", f"{ho['name']} <{em}>" + (f" · cc {acc_em}" if acc_em else "") + f" · {PAY_MODES[pm].lower()} · e-mail {status}"))
    _auto_handler(doc, actor, caps)
    await _save(doc)
    await audit(actor, "hotel_booking_requested", doc, f"{ho['name']} · {pm} · {status}")
    await _log_mail(doc, "hotel_booking_request", [{"vendor": ho["name"], "email": em, "email_status": status, "cc": cc}], subject)
    await remember_hotel(ho["name"], em, city=_city(doc), accounts_email=acc_em, address=ho.get("address") or "", booked=True)
    from routes import travel_notify as tn
    tn.kick(_tell(doc, [str(doc["requested_by"]["employee_id"])], f"📨 Booking request sent to {ho['name']} · {doc['number']}", REQ_TOLD[pm], s, "hotel_booking_requested", inapp_only=True))
    return await _public(doc, actor, caps, s)


def read_confirm(f, pm: str = "prepaid") -> dict:
    decision = "decline" if _txt(f, "decision", 10) == "decline" else "confirm"
    out = {"decision": decision, "note": _txt(f, "note", 500), "contact": _txt(f, "contact", 120)}
    if decision == "decline":
        if len(out["note"]) < 3:
            raise ValueError("Tell us why the booking cannot be confirmed")
        return out
    amt = _num(_txt(f, "amount", 20))
    conf = _txt(f, "confirmation_no", 40)
    if pm == "prepaid" and (not amt or amt <= 0):
        raise ValueError("Enter the amount to pay")
    if pm != "prepaid" and not conf:
        raise ValueError("Enter the booking confirmation number")
    out.update({"amount": amt if amt and amt > 0 else None, "confirmation_no": conf, "pay_by": _parse_date(_txt(f, "pay_by", 20)) if pm == "prepaid" else None,
                "payment_details": _txt(f, "payment_details", 1000) if pm == "prepaid" else ""})
    return out


async def apply_confirm(doc: dict, r: dict, by: dict, via: str, s: dict, files: list, caps: Optional[dict] = None):
    from routes import travel_notify as tn
    hb = doc.get("hotel_booking") or {}
    name = (hb.get("hotel") or {}).get("name") or "The hotel"
    cur = doc.get("currency") or "AED"
    num = doc["number"]
    pm = _pm(doc)
    if r["decision"] == "decline":
        hb["declined"] = {**r, "at": _now(), "via": via}
        for o in (doc.get("options") or {}).get("hotel") or []:
            if o.get("option_id") == (hb.get("hotel") or {}).get("option_id"):
                o["availability"] = "Not available"
        doc["selection"] = None
        doc["status"] = "with_travel_desk"
        doc["stage_since"] = _now()
        doc["history"].append(_hist(by, "hotel_declined", f"{name}: {r['note']}"))
        await _save(doc)
        await audit(by, "hotel_declined", doc, r["note"])
        tn.kick(_tell(doc, _desk_ids(doc, s) + [str(doc["requested_by"]["employee_id"])], f"⚠️ {name} could not confirm · {num}",
                      f"{r['note']}. The travel desk will send other options.", s, "hotel_declined", tone="#B45309"))
        return
    hb["confirm"] = {**r, "currency": cur, "at": _now(), "via": via, "recorded_by": _who(by) if via == "desk" else None, "file_ids": [f["file_id"] for f in files]}
    doc["hotel_booking"] = hb
    if pm != "prepaid":   # pt.510 — no payment before the stay: the hotel's confirmation books it
        sel = _sel_hotel(doc) or {}
        await apply_final(doc, {"confirmation_no": r["confirmation_no"], "note": r.get("note") or "", "contact": r.get("contact") or "", "amount": r.get("amount") or sel.get("total")},
                          by, via, s, files, caps)
        if pm == "pay_at_checkin":
            tn.kick(_tell(doc, [t["employee_id"] for t in _active_lines(doc)], f"🏨 Pay at the hotel · {num} · {name}",
                          f"{name} confirmed booking {r['confirmation_no']}. Pay the hotel at check-in / check-out, keep the bill and claim it in Nishka One after the stay.",
                          s, "hotel_pay_at_checkin", cta="Open request"))
        return
    doc["status"] = "hotel_confirmed"
    doc["stage_since"] = _now()
    doc["history"].append(_hist(by, "hotel_confirmed", f"{name} · pay {_money(r['amount'], cur)}" + (f" by {ddmmyyyy(r['pay_by'])}" if r.get("pay_by") else "") + (" (recorded by the desk)" if via == "desk" else "")))
    await _save(doc)
    await audit(by, "hotel_confirmed", doc, f"{name} · {_money(r['amount'], cur)} · via {via}")
    tn.kick(_tell(doc, s.get("accounts_ids") or [], f"💳 Pay the hotel · {num} · {name}",
                  f"{name} confirmed {_guests(doc)} for {_dates(doc)}. Amount to pay {_money(r['amount'], cur)}" + (f" by {ddmmyyyy(r['pay_by'])}" if r.get("pay_by") else "") +
                  ". The payment details are on the request — tap Pay hotel after paying.", s, "hotel_pay", cta="Pay hotel", tone="#7C3AED"))
    tn.kick(_tell(doc, [str(doc["requested_by"]["employee_id"])] + [t["employee_id"] for t in _active_lines(doc)], f"✅ {name} confirmed your stay · {num}",
                  "Accounts are paying the hotel; the booking confirmation follows here.", s, "hotel_confirmed"))
    tn.kick(_tell(doc, _desk_ids(doc, s), f"✅ {name} confirmed · {num}", f"Amount {_money(r['amount'], cur)} — Accounts have been asked to pay.", s, "hotel_confirmed_desk", inapp_only=True))
    tn.kick(_mail_accounts(doc, s, f"Hotel confirmed — please pay · {num} · {name}", "Hotel confirmed — please pay",
                           f"{name} confirmed the booking below. Please pay and record the payment in Nishka One (Travel → the request → Pay hotel).",
                           [("Amount to pay", _money(r["amount"], cur)), ("Pay by", ddmmyyyy(r.get("pay_by")) if r.get("pay_by") else "—"), ("Payment details", r.get("payment_details") or "—")], files))


async def _mail_accounts(doc: dict, s: dict, subject: str, title: str, lead: str, rows: list, files: list):
    """Copy to the shared Accounts mailbox (Travel → Settings) with the hotel's document attached — only when that mailbox is set
    (the Accounts people already get their own alert)."""
    if not str(s.get("hotel_accounts_email") or "").strip():
        return
    att = None
    if files:
        f = files[0]
        data = f.get("_data")
        if data is None:
            from fastapi.concurrency import run_in_threadpool
            from helpers import object_storage
            got = await run_in_threadpool(object_storage.get_object, f["storage_path"]) if f.get("storage_path") else None
            data = got[0] if got else None
        att = (f["name"], data, f.get("content_type")) if data else None
    for em in await accounts_emails(s):
        status = await _send(em, f"[Nishka One] {subject}", _mail_html(title, lead, _stay_rows(doc) + rows, "", "", s), [], att)
        await _log_mail(doc, "hotel_accounts_copy", [{"email": em, "email_status": status}], subject)


# ─────────────────────────────── 3) Accounts pay the hotel ───────────────────────────────
@router.post("/requests/{trip_id}/hotel/pay")
async def hotel_pay(trip_id: str, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["hotel_pay"]:
        raise HTTPException(status_code=403, detail="Accounts pay the hotel once the hotel has confirmed the booking")
    form = await request.form()
    ref = _txt(form, "payment_ref", 80)
    if not ref:
        raise HTTPException(status_code=400, detail="Payment reference is required")
    hb = doc.get("hotel_booking") or {}
    conf = hb.get("confirm") or {}
    amount = _num(_txt(form, "amount", 20)) or _r2(conf.get("amount"))
    if not amount or amount <= 0:
        raise HTTPException(status_code=400, detail="Enter the amount paid")
    paid_on = _parse_date(_txt(form, "paid_on", 20)) or date.today().isoformat()
    note = _txt(form, "note", 500)
    proofs = await _store_uploads(doc, form, "payment_proof", _who(actor), f"ref {ref}")
    cur = doc.get("currency") or "AED"
    name = (hb.get("hotel") or {}).get("name") or "Hotel"
    lines = _active_lines(doc)
    n = max(1, len(lines))
    each = round(amount / n, 2)
    split = [{"employee_id": t["employee_id"], "name": t["name"], "department": t.get("department"), "amount": each} for t in lines]
    if split:
        split[-1]["amount"] = _r2(amount - each * (n - 1))
    sel_total = _r2((doc.get("selection") or {}).get("total"))
    acc = {"by": _who(actor), "at": _now(), "action": "paid", "comment": note, "payment_ref": ref, "paid_on": paid_on}
    doc["bill"] = {"bill_no": (doc.get("bill") or {}).get("bill_no") or await next_number("TB"), "vendor_name": name, "vendor_invoice_no": conf.get("confirmation_no") or "", "invoice_date": None,
                   "currency": cur, "flight_cost": 0.0, "hotel_cost": amount, "other_cost": 0.0, "other_note": "", "penalties": 0.0, "tax_type": "none", "tax_amount": 0.0, "total": amount,
                   "fx_rate_text": fx_rate_text(cur, s), "fx_per_aed": 1.0 if cur == "AED" else float((s.get("fx_per_aed") or {}).get(cur) or 0), "total_aed": to_aed(amount, cur, s),
                   "split": split, "note": note, "submitted_by": _who(actor), "submitted_at": _now(), "status": "paid", "vendor_invoice_file_id": None, "booked_total": sel_total,
                   "variance": _r2(amount - sel_total), "resubmitted": False, "accounts": acc, "advance_total": _r2(doc.get("advance_total")), "per_diem_total": _r2(doc.get("per_diem_total")),
                   "source": "hotel_direct"}
    hb["payment"] = {"amount": amount, "currency": cur, "payment_ref": ref, "paid_on": paid_on, "note": note, "proof_file_id": proofs[0]["file_id"] if proofs else None, "by": _who(actor), "at": _now()}
    key = (hb.get("hotel") or {}).get("rfq_id") or ""
    link = await _make_link(doc, "final", key, name)
    rows = _stay_rows(doc) + [("Amount paid", _money(amount, cur)), ("Payment reference", ref), ("Paid on", ddmmyyyy(paid_on))]
    lead = f"Dear {name} team, we have paid {_money(amount, cur)} (reference {ref}, {ddmmyyyy(paid_on)}) for the booking below. Please send the booking confirmation / voucher."
    subject = f"[Nishka Jewellery] Payment sent · {doc['number']} · {name} · Ref H-{key}"
    att = (proofs[0]["name"], proofs[0]["_data"], proofs[0]["content_type"]) if proofs else None
    hb["payment"]["email_status"] = await _send((hb.get("hotel") or {}).get("email") or "", subject, _mail_html("Payment sent", lead, rows, "Send booking confirmation", link, s),
                                                await accounts_emails(s) + await _desk_cc(doc, actor), att)
    doc["hotel_booking"] = hb
    doc["status"] = "payment_sent"
    doc["stage_since"] = _now()
    doc["history"].append(_hist(actor, "hotel_paid", f"{_money(amount, cur)} · ref {ref} · e-mail {hb['payment']['email_status']}"))
    await _save(doc)
    await audit(actor, "hotel_paid", doc, f"{doc['bill']['bill_no']} · {_money(amount, cur)} · ref {ref}")
    await _log_mail(doc, "hotel_payment_sent", [{"vendor": name, "email": (hb.get("hotel") or {}).get("email"), "email_status": hb["payment"]["email_status"]}], subject)
    tn.kick(_tell(doc, _desk_ids(doc, s) + [str(doc["requested_by"]["employee_id"])], f"💳 Hotel paid · {doc['number']}",
                  f"Accounts paid {name} {_money(amount, cur)} (ref {ref}). Waiting for the hotel's booking confirmation.", s, "hotel_paid", inapp_only=True))
    return await _public(doc, actor, caps, s)


# ─────────────────────────────── 4) the hotel's booking confirmation closes it ───────────────────────────────
def read_final(f) -> dict:
    conf = _txt(f, "confirmation_no", 40)
    if not conf:
        raise ValueError("Enter the booking confirmation number")
    return {"confirmation_no": conf, "note": _txt(f, "note", 500), "contact": _txt(f, "contact", 120)}


async def apply_final(doc: dict, r: dict, by: dict, via: str, s: dict, files: list, caps: Optional[dict] = None):
    from routes.travel_desk import apply_booking, BookIn, HotelBookIn
    hb = doc.get("hotel_booking") or {}
    hb["final"] = {**r, "at": _now(), "via": via, "recorded_by": _who(by) if via == "desk" else None, "file_ids": [f["file_id"] for f in files]}
    doc["hotel_booking"] = hb
    pay = hb.get("payment") or {}
    await apply_booking(doc, BookIn(hotel=HotelBookIn(confirmation_no=r["confirmation_no"], name=(hb.get("hotel") or {}).get("name") or "", cost=pay.get("amount") or r.get("amount")), note=r.get("note") or ""),
                        by, s, caps or NO_CAPS, source="hotel confirmation" + (" (recorded by the desk)" if via == "desk" else " (hotel's link)" if via == "link" else " (e-mail)"))


async def tell_accounts_booked(doc: dict, s: dict):
    """Called by apply_booking once a hotel-only booking is confirmed: Accounts see the confirmation number (+ the voucher in their mailbox)."""
    hb = doc.get("hotel_booking") or {}
    fin, pay = hb.get("final") or {}, hb.get("payment") or {}
    name = (hb.get("hotel") or {}).get("name") or "The hotel"
    cur = doc.get("currency") or "AED"
    conf = fin.get("confirmation_no") or ((doc.get("booking") or {}).get("hotel") or {}).get("confirmation_no") or "—"
    pm = _pm(doc)
    if pm == "pay_at_checkin":   # the guest pays and claims — nothing for Accounts until the claim
        return
    files = await db[FILES].find({"file_id": {"$in": fin.get("file_ids") or []}}, {"_id": 0}).to_list(4)
    if pm == "bill_after":
        amt = fin.get("amount")
        await _tell(doc, s.get("accounts_ids") or [], f"🧾 Hotel bill to follow · {doc['number']} · {name}",
                    f"{name} confirmed booking {conf} for {_guests(doc)} ({_dates(doc)})" + (f", about {_money(amt, cur)}" if amt else "") +
                    ". The hotel e-mails its invoice to Accounts after check-out; the travel desk submits it on the request for payment.", s, "hotel_bill_after_accounts", inapp_only=True)
        await _mail_accounts(doc, s, f"Hotel booked — bill after the stay · {doc['number']} · {name}", "Hotel booked — bill after the stay",
                             f"{name} confirmed the booking below — confirmation {conf}. The hotel will e-mail its invoice to you after check-out.",
                             [("Confirmation", conf), ("Expected amount", _money(amt, cur) if amt else "—")], files)
        return
    await _tell(doc, s.get("accounts_ids") or [], f"✅ Hotel booking confirmed · {doc['number']}",
                f"{name} sent booking confirmation {conf}" + (f" for the {_money(pay.get('amount'), cur)} payment (ref {pay.get('payment_ref')})" if pay else "") + ". The voucher is on the request — trip closed.",
                s, "hotel_booked_accounts", inapp_only=True)
    await _mail_accounts(doc, s, f"Hotel booking confirmed · {doc['number']} · {name}", "Hotel booking confirmed",
                         f"{name} confirmed the booking below — confirmation {conf}. The voucher is attached and on the request in Nishka One.",
                         [("Confirmation", conf), ("Paid", f"{_money(pay.get('amount'), cur)} · ref {pay.get('payment_ref') or '—'}" if pay else "—")], files)


# ─────────────────────────────── desk records a reply that came by phone / e-mail ───────────────────────────────
class LinkIn(BaseModel):
    stage: str = "rates"
    rfq_id: Optional[str] = ""


@router.post("/requests/{trip_id}/hotel/link")
async def hotel_link(trip_id: str, body: LinkIn, request: Request):
    """A fresh reply link the desk can paste into WhatsApp for the hotel (the e-mailed one stops working)."""
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    if body.stage == "rates":
        h = _rfq_hotel(doc, body.rfq_id or "")
        if not h or h.get("status") != "asked" or doc["status"] not in RATES_OPEN:
            raise HTTPException(status_code=400, detail="That hotel has already answered (or the request moved on)")
        key, name = h["rfq_id"], h["name"]
    elif body.stage in ("booking", "final"):
        if doc["status"] != ("hotel_requested" if body.stage == "booking" else "payment_sent"):
            raise HTTPException(status_code=400, detail="Nothing is waiting on the hotel at this step")
        hh = (doc.get("hotel_booking") or {}).get("hotel") or {}
        key, name = hh.get("rfq_id") or "", hh.get("name") or ""
    else:
        raise HTTPException(status_code=400, detail="stage must be rates, booking or final")
    link = await _make_link(doc, body.stage, key, name)
    await audit(actor, "hotel_link_shared", doc, f"{name} · {body.stage}")
    return {"link": link, "hotel": name, "stage": body.stage, "text": f"Nishka Jewellery · {STAGE_TITLE[body.stage]} for {doc['number']} ({_dates(doc)}): {link}"}


@router.post("/requests/{trip_id}/hotel/record")
async def hotel_record(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    _desk(caps)
    doc = await _get(trip_id, actor, caps, s)
    form = await request.form()
    stage = _txt(form, "stage", 10)
    try:
        if stage == "rates":
            rfq_id = _txt(form, "rfq_id", 10)
            if not _rfq_hotel(doc, rfq_id):
                raise HTTPException(status_code=404, detail="Hotel enquiry not found")
            if doc["status"] not in RATES_OPEN:
                raise HTTPException(status_code=400, detail="Hotel rates are recorded while the request is with the travel desk")
            r = read_rates(form, doc)
        elif stage == "booking":
            if doc["status"] != "hotel_requested":
                raise HTTPException(status_code=400, detail="The hotel's confirmation is recorded after the booking request was sent")
            r = read_confirm(form, _pm(doc))
        elif stage == "final":
            if doc["status"] != "payment_sent":
                raise HTTPException(status_code=400, detail="The booking confirmation is recorded after Accounts paid the hotel")
            r = read_final(form)
        else:
            raise HTTPException(status_code=400, detail="stage must be rates, booking or final")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    files = await _store_uploads(doc, form, _stage_kind(stage, doc), _who(actor), "recorded by the desk")
    if stage == "rates":
        await apply_rates(doc, rfq_id, r, actor, "desk", s, files)
    elif stage == "booking":
        await apply_confirm(doc, r, actor, "desk", s, files, caps)
    else:
        await apply_final(doc, r, actor, "desk", s, files, caps)
    return await _public(await _reload(doc), actor, caps, s)


# ─────────────────────────────── public hotel pages (secure link, no login) ───────────────────────────────
def _state(rec: dict, doc: Optional[dict]) -> str:
    if not doc:
        return "gone"
    if rec.get("used_at"):
        return "superseded" if rec.get("superseded") else "used"
    if datetime.now(timezone.utc) > _utc(rec["expires_at"]):
        return "expired"
    st = doc.get("status")
    if rec["stage"] == "rates":
        h = _rfq_hotel(doc, rec["rfq_id"])
        if not h:
            return "gone"
        if h.get("status") != "asked":
            return "used"
        return "ok" if st in RATES_OPEN else "closed"
    if ((doc.get("hotel_booking") or {}).get("hotel") or {}).get("rfq_id") != rec["rfq_id"]:
        return "closed"
    return "ok" if st == ("hotel_requested" if rec["stage"] == "booking" else "payment_sent") else "closed"


async def _resolve(token: str):
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        return None, None, "gone"
    doc = await db[REQ].find_one({"trip_id": rec["trip_id"]}, {"_id": 0})
    return rec, doc, _state(rec, doc)


FORM_CSS = ("<style>form label{display:block;font-size:12.5px;font-weight:700;color:#4B5563;margin:12px 0 4px}form input[type=text],form input[type=date],form textarea,form select"
            "{width:100%;box-sizing:border-box;border:1px solid #D1D5DB;border-radius:10px;padding:10px 12px;font-size:14px;font-family:inherit;background:#fff}"
            "form textarea{min-height:70px}.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}.rad{display:flex;gap:16px;font-size:14px;font-weight:600}.rad label,.chk"
            "{display:flex !important;align-items:center;gap:6px;margin:6px 0 !important;color:#111827 !important;font-size:14px !important}.err{color:#B91C1C;font-weight:700;"
            "background:#FEF2F2;border-radius:8px;padding:8px 10px;font-size:13px;margin:8px 0}.hint{font-size:11.5px;color:#6B7280;margin-top:3px}</style>")


def _v(values: dict, k: str, default: str = "") -> str:
    v = (values or {}).get(k)
    return html.escape(str(v if v not in (None, "") else default))


def _rows_html(rows: list) -> str:
    return "<dl>" + "".join(f"<dt>{html.escape(str(k))}</dt><dd>{html.escape(str(v))}</dd>" for k, v in rows) + "</dl>"


def _input(name: str, label: str, values: dict, default: str = "", kind: str = "text", hint: str = "", ph: str = "", mode: str = "") -> str:
    im = f" inputmode='{mode}'" if mode else ""
    return (f"<label for='{name}'>{html.escape(label)}</label><input type='{kind}' id='{name}' name='{name}' value='{_v(values, name, default)}' placeholder='{html.escape(ph)}'{im} data-testid='hotel-form-{name.replace('_', '-')}'>"
            + (f"<div class='hint'>{html.escape(hint)}</div>" if hint else ""))


def _file_input(label: str) -> str:
    return (f"<label for='file'>{html.escape(label)}</label><input type='file' id='file' name='file' accept='.pdf,.jpg,.jpeg,.png,.webp,.heic,.doc,.docx,.xls,.xlsx,.eml,.msg,.txt' "
            "data-testid='hotel-form-file'><div class='hint'>PDF, photo, Word / Excel or e-mail file · up to 20 MB</div>")


def _form_html(rec: dict, doc: dict, s: dict, error: str = "", values: Optional[dict] = None) -> str:
    values = values or {}
    stage, cur, num = rec["stage"], doc.get("currency") or "AED", html.escape(doc.get("number") or "")
    hb = doc.get("hotel_booking") or {}
    hotel = html.escape(rec.get("hotel") or "")
    err = f"<div class='err' data-testid='hotel-form-error'>{html.escape(error)}</div>" if error else ""
    head = f"<h1 data-testid='hotel-form-title'>{STAGE_TITLE[stage]}</h1><p><b>{hotel}</b> · Nishka Jewellery enquiry <b>{num}</b> · Ref H-{html.escape(rec['rfq_id'])}</p>"
    if stage == "rates":
        note = (doc.get("hotel_rfq") or {}).get("note")
        body = (f"{_rows_html(_stay_rows(doc))}" + (f"<div class='note'>💬 {html.escape(note)}</div>" if note else "") +
                f"<form method='post' enctype='multipart/form-data' data-testid='hotel-form'>{err}"
                "<label>Rooms available for these dates?</label><div class='rad'>"
                f"<label><input type='radio' name='available' value='yes' {'checked' if values.get('available') != 'no' else ''} data-testid='hotel-form-available-yes'> Yes</label>"
                f"<label><input type='radio' name='available' value='no' {'checked' if values.get('available') == 'no' else ''} data-testid='hotel-form-available-no'> No / sold out</label></div>"
                + _input("room_type", "Room type", values, _stay(doc).get("room_type") or "", ph="Deluxe king, twin…")
                + "<div class='two'><div>" + _input("rate_per_night", f"Rate per room per night ({cur}) *", values, mode="decimal") + "</div><div>"
                + _input("rooms", "Rooms", values, str(_rooms(doc)), mode="numeric") + "</div></div>"
                + "<div class='two'><div>" + _input("taxes", f"Taxes & fees, total ({cur})", values, mode="decimal") + "</div><div>"
                + _input("total", f"Total for {_nights(doc)} night(s) ({cur})", values, mode="decimal", hint="Leave blank to calculate") + "</div></div>"
                + f"<label class='chk'><input type='checkbox' name='breakfast' {'checked' if values.get('breakfast') else ''} data-testid='hotel-form-breakfast'> Breakfast included</label>"
                + _input("cancellation", "Cancellation policy", values, ph="Free cancellation until 48 h before check-in")
                + _input("valid_until", "Rate valid until", values, kind="date")
                + _input("address", "Hotel address / area", values)
                + _input("accounts_email", "Your accounts / billing e-mail (optional)", values, hint="If we book with you, your accounts team is copied on the booking", ph="accounts@hotel.com")
                + _input("map_link", "Google Maps link of the hotel (optional)", values, hint="We send it to the guest the day before check-in", ph="https://maps.app.goo.gl/…")
                + _input("checkout_time", "Check-out time", values, ph="12:00")
                + f"<label for='note'>Notes</label><textarea id='note' name='note' data-testid='hotel-form-note'>{_v(values, 'note')}</textarea>"
                + _input("contact", "Your name", values) + _file_input("Attach your quotation (optional)")
                + "<button type='submit' data-testid='hotel-form-submit'>Send reply to Nishka Jewellery</button></form>")
    elif stage == "booking":
        ho = _sel_hotel(doc) or {}
        pm = _pm(doc)
        nishka_acc = [c for c in hb.get("cc") or [] if c != (hb.get("hotel") or {}).get("accounts_email")] if pm == "bill_after" else []
        rows = _stay_rows(doc) + [("Agreed rate", f"{_money(ho.get('rate_per_night'), cur)} per room per night"), ("Total", _money(ho.get("total"), cur)), ("Payment", _billing(pm, nishka_acc[:1]))]
        total = f"{_r2(ho.get('total')):.2f}" if ho.get("total") else ""
        money = (_input("amount", f"Amount to pay ({cur}) *", values, total, mode="decimal")
                 + _input("confirmation_no", "Reservation / confirmation number", values, hint="If you already have one")
                 + _input("pay_by", "Payment needed by", values, kind="date")
                 + f"<label for='payment_details'>Payment details (bank account, IBAN or payment link)</label><textarea id='payment_details' name='payment_details' data-testid='hotel-form-payment-details'>{_v(values, 'payment_details')}</textarea>"
                 ) if pm == "prepaid" else (
                 _input("confirmation_no", "Booking confirmation number *", values)
                 + _input("amount", f"Total for the stay ({cur})", values, total, mode="decimal", hint="Invoice to Nishka Jewellery after check-out" if pm == "bill_after" else "The guest pays this at the hotel"))
        body = (f"{_rows_html(rows)}<form method='post' enctype='multipart/form-data' data-testid='hotel-form'>{err}<div class='rad'>"
                f"<label><input type='radio' name='decision' value='confirm' {'checked' if values.get('decision') != 'decline' else ''} data-testid='hotel-form-decision-confirm'> We confirm the booking</label>"
                f"<label><input type='radio' name='decision' value='decline' {'checked' if values.get('decision') == 'decline' else ''} data-testid='hotel-form-decision-decline'> We cannot confirm</label></div>"
                + money
                + f"<label for='note'>Notes (required if you cannot confirm)</label><textarea id='note' name='note' data-testid='hotel-form-note'>{_v(values, 'note')}</textarea>"
                + _input("contact", "Your name", values) + _file_input("Attach proforma invoice / confirmation (optional)" if pm == "prepaid" else "Attach the booking confirmation / voucher")
                + "<button type='submit' data-testid='hotel-form-submit'>Send to Nishka Jewellery</button></form>")
    else:
        pay = hb.get("payment") or {}
        rows = _stay_rows(doc) + [("Amount paid", _money(pay.get("amount"), cur)), ("Payment reference", pay.get("payment_ref") or "—"), ("Paid on", ddmmyyyy(pay.get("paid_on")))]
        body = (f"{_rows_html(rows)}<form method='post' enctype='multipart/form-data' data-testid='hotel-form'>{err}"
                + _input("confirmation_no", "Booking confirmation number *", values, (hb.get("confirm") or {}).get("confirmation_no") or "")
                + f"<label for='note'>Notes</label><textarea id='note' name='note' data-testid='hotel-form-note'>{_v(values, 'note')}</textarea>"
                + _input("contact", "Your name", values) + _file_input("Attach the booking confirmation / voucher")
                + "<button type='submit' data-testid='hotel-form-submit'>Send booking confirmation</button></form>")
    contact = html.escape(s.get("desk_contact") or "")
    return FORM_CSS + head + body + (f"<p class='muted' style='margin-top:14px'>Questions? {contact}</p>" if contact else "") + "<p class='muted'>Secure link for this booking only · no login needed.</p>"


def _closed(state: str, rec: Optional[dict], doc: Optional[dict]) -> HTMLResponse:
    num = html.escape((rec or {}).get("number") or "")
    if state == "used":
        return _page("Already received", f"<h1 class='ok' data-testid='hotel-page-used'>✓ Thank you — we already have your reply</h1><p>Your answer for <b>{num}</b> reached the Nishka Jewellery travel desk. If something changed, simply reply to our e-mail.</p>", 410)
    if state == "superseded":
        return _page("Newer link sent", f"<h1 class='bad' data-testid='hotel-page-superseded'>A newer link was sent</h1><p>Please use the latest Nishka Jewellery e-mail for <b>{num}</b>.</p>", 410)
    if state == "expired":
        return _page("Link expired", f"<h1 class='bad' data-testid='hotel-page-expired'>This link has expired</h1><p>Please reply to our e-mail for <b>{num}</b> instead.</p>", 410)
    if state == "closed":
        return _page("Request closed", f"<h1 data-testid='hotel-page-closed'>This request has moved on</h1><p>Nothing more is needed on this link for <b>{num}</b> — thank you. If we need anything else, the travel desk will e-mail you.</p>", 410)
    return _page("Link not valid", "<h1 class='bad' data-testid='hotel-page-invalid'>This link is not valid</h1><p>Please reply to the Nishka Jewellery e-mail instead.</p>", 404)


def _thanks(stage: str, r: dict, doc: dict) -> str:
    cur = doc.get("currency") or "AED"
    if stage == "rates":
        what = _summary(r, cur)
    elif stage == "booking":
        what = ("you could not confirm the booking" if r["decision"] != "confirm" else f"booking confirmed · amount to pay {_money(r['amount'], cur)}" if _pm(doc) == "prepaid"
                else f"booking confirmed · confirmation {r['confirmation_no']}")
    else:
        what = f"booking confirmation {r['confirmation_no']}"
    return (f"<h1 class='ok' data-testid='hotel-page-thanks'>✓ Thank you</h1><p>We received your reply for <b>{html.escape(doc.get('number') or '')}</b>: {html.escape(what)}. "
            "The Nishka Jewellery travel desk has been notified.</p>")


@router.get("/hotel-reply/{token}", response_class=HTMLResponse)
async def hotel_reply_page(token: str):
    rec, doc, state = await _resolve(token)
    if state != "ok":
        return _closed(state, rec, doc)
    return _page(f"{STAGE_TITLE[rec['stage']]} · {doc.get('number')}", _form_html(rec, doc, await get_settings()))


@router.post("/hotel-reply/{token}", response_class=HTMLResponse)
async def hotel_reply_submit(token: str, request: Request):
    rec, doc, state = await _resolve(token)
    if state != "ok":
        return _closed(state, rec, doc)
    s = await get_settings()
    form = await request.form()
    stage = rec["stage"]
    try:
        r = read_rates(form, doc) if stage == "rates" else read_confirm(form, _pm(doc)) if stage == "booking" else read_final(form)
    except ValueError as e:
        vals = {k: _txt(form, k, 1000) for k in form.keys() if k != "file"}
        return _page(STAGE_TITLE[stage], _form_html(rec, doc, s, str(e), vals), 400)
    got = await db[TOKENS].find_one_and_update({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": datetime.now(timezone.utc), "used_ip": _ip(request)}})
    if not got:
        return _closed("used", rec, doc)
    by = _hotel_actor(rec.get("hotel"))
    try:
        files = await _store_uploads(doc, form, _stage_kind(stage, doc), by, "sent by the hotel")
        if stage == "rates":
            await apply_rates(doc, rec["rfq_id"], r, by, "link", s, files)
        elif stage == "booking":
            await apply_confirm(doc, r, by, "link", s, files)
        else:
            await apply_final(doc, r, by, "link", s, files)
    except HTTPException as e:
        await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": None, "last_error": str(e.detail)[:200]}})
        vals = {k: _txt(form, k, 1000) for k in form.keys() if k != "file"}
        return _page(STAGE_TITLE[stage], _form_html(rec, doc, s, str(e.detail), vals), 400)
    return _page("Thank you", _thanks(stage, r, doc))


# ─────────────────────────────── inbound e-mail (once the Nishka One mailbox forwards replies) ───────────────────────────────
async def inbound_hotel_reply(doc: dict, mail: dict, txt: str, imgs: list, s: dict, log: dict) -> Optional[dict]:
    """Called by the inbound-mail hook for trips that asked hotels. Booking-stage mails from the booked hotel → attached + the desk records the
    figures; a room-rate reply → the rate is read (same model as the quote reader) and lands as that hotel's answer (the desk checks it before sending)."""
    from routes.travel_desk_tools import _llm_json, _QUOTE_SYS, _trip_ctx, _quote_normalize
    hs = (doc.get("hotel_rfq") or {}).get("hotels") or []
    hb = doc.get("hotel_booking") or {}
    if not hs and not hb:
        return None
    m = REF_RX.search(f"{mail.get('subject') or ''}\n{mail.get('text') or ''}")
    ref = m.group(1).lower() if m else None
    sm = EMAIL_RX.search(mail.get("sender") or "")
    sender = sm.group(0).lower() if sm else ""
    st = doc.get("status")
    booked = hb.get("hotel") or {}
    if booked and st in ("hotel_requested", "payment_sent") and ((ref and ref == booked.get("rfq_id")) or (sender and sender == booked.get("email"))):
        by = _hotel_actor(booked.get("name"))
        files = await _store_mail_files(doc, mail.get("attachments") or [], "hotel_reply" if st == "hotel_requested" else "voucher", by)
        entry = {"at": _now(), "sender": (mail.get("sender") or "")[:160], "subject": (mail.get("subject") or "")[:200], "text": (mail.get("text") or "")[:2000],
                 "files": [{"file_id": f["file_id"], "name": f["name"]} for f in files], "stage": "booking" if st == "hotel_requested" else "final"}
        await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"hotel_booking.inbox": {"$each": [entry], "$slice": -10}, "history": _hist(by, "hotel_email", entry["subject"][:120])},
                                                               "$set": {"updated_at": _now()}})
        await db["travel_inbound_log"].insert_one({**log, "status": "hotel_reply", "stage": entry["stage"]})
        tn_lead = "Record the hotel's confirmation (amount to pay) on the request." if st == "hotel_requested" else "Record the booking confirmation number on the request."
        await _tell(doc, _reply_ids(doc, s), f"📨 {booked.get('name')} replied by e-mail · {doc['number']}", f"{tn_lead} The mail and its attachments are attached there.", s, "hotel_email")
        return {"matched": True, "number": doc.get("number"), "hotel_stage": entry["stage"], "files": len(files)}
    h = next((x for x in hs if (ref and x["rfq_id"] == ref) or (sender and x["email"] == sender)), None)
    if not h:
        return None
    by = _hotel_actor(h["name"])
    files = await _store_mail_files(doc, mail.get("attachments") or [], "hotel_reply", by)
    if h["status"] == "asked" and st in RATES_OPEN:
        try:
            q = _quote_normalize(doc, await _llm_json(_QUOTE_SYS, f"{_trip_ctx(doc)}\n\nHOTEL REPLY (e-mail from {h['name']}):\n{txt or '(see attached image)'}", imgs, "inbound", "quote", doc["trip_id"]))
        except HTTPException:
            q = {"hotel": []}
        ho = (q.get("hotel") or [None])[0]
        if ho and (ho.get("rate_per_night") or ho.get("total")):
            rooms, nights = int(ho.get("rooms") or _rooms(doc)), _nights(doc)
            taxes = _r2(ho.get("taxes"))
            rate = _r2(ho.get("rate_per_night")) or _r2((_r2(ho.get("total")) - taxes) / max(1, rooms * nights))
            r = {"available": True, "room_type": ho.get("room_type") or "", "rate_per_night": rate, "rooms": rooms, "nights": nights, "taxes": taxes,
                 "total": _r2(ho.get("total")) or _r2(rate * rooms * nights + taxes), "breakfast": False, "cancellation": "", "valid_until": ho.get("valid_until"),
                 "address": ho.get("address") or "", "note": ((ho.get("note") or "") + " · read from the hotel's e-mail")[:300].strip(" ·"), "contact": ""}
            await apply_rates(doc, h["rfq_id"], r, by, "email", s, files)
            await db["travel_inbound_log"].insert_one({**log, "status": "hotel_rates", "rfq_id": h["rfq_id"]})
            return {"matched": True, "number": doc.get("number"), "hotel_rates": True, "rfq_id": h["rfq_id"]}
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"history": _hist(by, "hotel_email", (mail.get("subject") or "")[:120])}, "$set": {"updated_at": _now()}})
    await db["travel_inbound_log"].insert_one({**log, "status": "hotel_email", "rfq_id": h["rfq_id"]})
    await _tell(doc, _reply_ids(doc, s), f"📨 {h['name']} replied by e-mail · {doc['number']}", "The mail is attached to the request — record the hotel's answer there.", s, "hotel_email")
    return {"matched": True, "number": doc.get("number"), "hotel_email": True, "files": len(files)}
