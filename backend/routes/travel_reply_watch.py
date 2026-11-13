"""pt.515 — Travel replies: the "Best pick" on the desk tools (flights: shortest journey, then first reply · hotels: cheapest,
then best guest rating, then fastest reply) and the reply watch — a hotel or agency silent for N office hours (09:00–19:00 UAE,
Sundays off) → one WhatsApp to the desk (Bushara, Amina + the handler) and one polite reminder e-mail to each silent vendor."""
import html
import logging
import re
from datetime import datetime, time, timedelta, timezone
from typing import Optional

from database import db
from routes.travel import REQ, _active_lines, _hist, _now, _r2, ddmmyyyy, to_aed
from routes.travel_desk_tools import _hours, _pax_rows, _reply_start, _rfq_text, _vendor_key, agency_key

logger = logging.getLogger(__name__)
UAE = timedelta(hours=4)
OPEN_H, CLOSE_H = 9, 19
HOTEL_REPLY_SUBJ = "Hotel reply · Ref H-"   # hotel enquiry answers copied into the quote inbox (they come from hotel_rfq instead)


def _utc(v) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _local(d: datetime) -> datetime:
    return (d.astimezone(timezone.utc) + UAE).replace(tzinfo=None)


def in_office(now: datetime) -> bool:
    t = _local(now)
    return t.weekday() != 6 and OPEN_H <= t.hour < CLOSE_H


def office_hours(start_iso, end: datetime) -> float:
    """Office hours (09:00–19:00 UAE, Monday–Saturday) between an ISO time and `end`."""
    s0 = _utc(start_iso)
    if not s0 or s0 >= end:
        return 0.0
    a, b, total = _local(s0), _local(end), 0.0
    day = a.date()
    while day <= b.date():
        if day.weekday() != 6:
            lo, hi = max(a, datetime.combine(day, time(OPEN_H))), min(b, datetime.combine(day, time(CLOSE_H)))
            if hi > lo:
                total += (hi - lo).total_seconds() / 3600
        day += timedelta(days=1)
    return round(total, 2)


# ───────────────────────────── Best pick ─────────────────────────────
_DT = re.compile(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?\D{0,6}?(\d{1,2}):(\d{2})")


def _when(v: str, year: int) -> Optional[datetime]:
    m = _DT.search(v or "")
    if not m:
        return None
    d, mo, y, hh, mi = m.groups()
    y = int(y) + (2000 if y and len(y) == 2 else 0) if y else year
    try:
        return datetime(y, int(mo), int(d), int(hh), int(mi))
    except ValueError:
        return None


def journey_min(o: dict, doc: dict) -> tuple:
    """(minutes, approx) — the agency's stated journey time, else departure → arrival in local times (fine for ranking one route)."""
    if o.get("duration_min"):
        return int(o["duration_min"]), False
    year = (_utc(f"{doc.get('depart_date')}T00:00:00") or datetime.now(timezone.utc)).year
    a, b = _when(o.get("depart_at"), year), _when(o.get("arrive_at"), year)
    if a and b and b < a and b.month < a.month:
        b = b.replace(year=b.year + 1)
    if a and b and 0 < (b - a).total_seconds() <= 48 * 3600:
        return int((b - a).total_seconds() // 60), True
    return None, False


def _dur_txt(m: Optional[int], approx: bool) -> str:
    return f"{'≈' if approx else ''}{m // 60}h {m % 60:02d}m" if m else ""


async def best_picks(doc: dict, s: dict) -> dict:
    from routes.travel_hotel_stay import ratings_by_hotel
    vendors = [v for v in (s.get("vendors") or []) if v.get("name")]
    cur = doc.get("currency") or "AED"
    pax = max(1, len(_active_lines(doc)))
    nights = int((doc.get("hotel") or {}).get("nights") or 1)
    flights, hotels = [], []
    for e in doc.get("quote_inbox") or []:
        if e.get("status") == "dismissed":
            continue
        _, name = agency_key(e.get("sender"), vendors)
        start = _reply_start(doc, e, name)
        rh = _hours(start, e.get("at")) if start else None
        ecur = e.get("currency") or cur
        for o in e.get("flight") or []:
            total = _r2(o.get("total")) or _r2(_r2(o.get("fare_per_person")) * pax + _r2(o.get("taxes")))
            dm, approx = journey_min(o, doc)
            flights.append({"title": " ".join(x for x in [o.get("airline"), o.get("flight_numbers")] if x), "sub": " → ".join(x for x in [o.get("depart_at"), o.get("arrive_at")] if x),
                            "total": total, "currency": ecur, "aed": to_aed(total, ecur, s), "source": name, "at": e.get("at"), "reply_hours": rh, "duration_min": dm,
                            "duration_approx": approx, "duration": _dur_txt(dm, approx), "stops": o.get("stops"), "inbox_id": e.get("inbox_id")})
        if str(e.get("subject") or "").startswith(HOTEL_REPLY_SUBJ):
            continue
        for o in e.get("hotel") or []:
            total = _r2(o.get("total")) or _r2(_r2(o.get("rate_per_night")) * int(o.get("nights") or nights) * int(o.get("rooms") or 1) + _r2(o.get("taxes")))
            hotels.append({"title": o.get("name") or "Hotel", "sub": o.get("room_type") or "", "total": total, "currency": ecur, "aed": to_aed(total, ecur, s), "source": name,
                           "email": "", "at": e.get("at"), "reply_hours": rh, "breakfast": bool(o.get("breakfast")), "inbox_id": e.get("inbox_id")})
    for h in (doc.get("hotel_rfq") or {}).get("hotels") or []:
        r = h.get("reply") or {}
        if h.get("status") == "replied" and _r2(r.get("total")) > 0:
            hcur = r.get("currency") or cur
            hotels.append({"title": h.get("name") or "Hotel", "sub": r.get("room_type") or "", "total": _r2(r["total"]), "currency": hcur, "aed": to_aed(_r2(r["total"]), hcur, s),
                           "source": "hotel direct", "email": (h.get("email") or "").lower(), "at": h.get("replied_at"), "reply_hours": _hours(h.get("asked_at"), h.get("replied_at")),
                           "breakfast": bool(r.get("breakfast")), "rfq_id": h.get("rfq_id")})
    out = {"flight": None, "hotel": None}
    flights = [f for f in flights if f["total"] > 0 or f["duration_min"]]
    if flights:
        timed = [f for f in flights if f["duration_min"]]
        first_at = min((f["at"] or "~") for f in flights)
        best = min(flights, key=lambda f: (f["duration_min"] or 10 ** 9, f["at"] or "~", f["aed"] or 10 ** 12))
        why = ([f"shortest journey ({best['duration']})"] if timed else ["no journey times in the quotes"]) + (["first reply"] if best["at"] == first_at else [])
        priced = [f for f in flights if f["aed"] > 0]
        cheap = min(priced, key=lambda f: (f["aed"], f["at"] or "~")) if priced else None
        out["flight"] = {"best": {**best, "why": " · ".join(why)}, "cheapest": cheap if cheap and cheap is not best else None, "count": len(flights)}
    hotels = [h for h in hotels if h["aed"] > 0]
    if hotels:
        stars = await ratings_by_hotel((datetime.now(timezone.utc) - timedelta(days=730)).isoformat())
        for h in hotels:
            x = stars.get(h["email"]) or stars.get(f"name:{h['title'].lower()}") or {}
            h["stars_avg"] = round(sum(x["stars"]) / len(x["stars"]), 1) if x.get("stars") else None
            h["stars_n"] = len(x.get("stars") or [])
        lo = min(h["aed"] for h in hotels)
        near = [h for h in hotels if h["aed"] <= lo * 1.02]   # within 2 % of the cheapest → better rating, then faster reply wins
        best = min(near, key=lambda h: (-(h["stars_avg"] or 0), h["reply_hours"] if h["reply_hours"] is not None else 10 ** 6, h["aed"]))
        why = ["cheapest" if best["aed"] == lo else "within 2% of the cheapest"]
        if best["stars_avg"]:
            why.append(f"★ {best['stars_avg']:g} from {best['stars_n']} stay(s)")
        if best["reply_hours"] is not None:
            why.append(f"replied in {best['reply_hours']:g} h")
        out["hotel"] = {"best": {**best, "why": " · ".join(why)}, "count": len(hotels)}
    return out


# ───────────────────────────── Reply watch ─────────────────────────────
def _sent_ok(r: dict) -> bool:
    return any(v and not str(v).startswith("failed") for v in (r.get("email_status"), r.get("whatsapp_status")))


def waiting_agencies(doc: dict, vendors: list) -> list:
    """Agencies asked by RFQ (latest RFQ per agency) with no quote / ticket back since."""
    latest: dict = {}
    for st in doc.get("rfq_sent") or []:
        for r in st.get("results") or []:
            if r.get("vendor") and _sent_ok(r):
                latest[r["vendor"]] = {"vendor": r["vendor"], "rfq_at": st.get("at"), "email": r.get("email"), "phone": r.get("phone")}
    back = [(agency_key(e.get("sender"), vendors)[0], e.get("at") or "") for e in (doc.get("quote_inbox") or []) + (doc.get("ticket_inbox") or [])]
    return [w for w in latest.values() if not any(k == _vendor_key(w["vendor"], vendors)[0] and at > (w["rfq_at"] or "") for k, at in back)]


async def _remind_hotel(doc: dict, h: dict, s: dict, cc: list) -> str:
    from routes.travel_hotel import _city, _dates, _mail_html, _make_link, _send, _stay_rows
    link = await _make_link(doc, "rates", h["rfq_id"], h["name"], keep_old=True)
    subject = f"[Nishka Jewellery] Reminder · Room availability & rate · {doc['number']} · {_city(doc)} · {_dates(doc)} · Ref H-{h['rfq_id']}"
    lead = (f"Dear {h['name']} reservations team, a gentle reminder — we have not yet received your reply to our room enquiry below. "
            "Please let us know the availability and your best corporate rate when you can.")
    return await _send(h["email"], subject, _mail_html("Reminder · room availability & rate", lead, _stay_rows(doc), "Reply with availability & rate", link, s), cc)


async def _remind_agency(doc: dict, w: dict, s: dict) -> str:
    from routes.email_service import send_email
    if not w.get("email"):
        return "no e-mail"
    text = "Gentle reminder — we are still waiting for your quote for the request below. Please reply when you can.\n\n" + _rfq_text(doc, s, _pax_rows(doc))
    try:
        r = await send_email([w["email"]], f"[Nishka Jewellery] Reminder · RFQ · {doc.get('number')} · {doc.get('from_city')} → {doc.get('to_city')} · {ddmmyyyy(doc.get('depart_date'))}",
                             f"<pre style='font-family:Inter,Arial,sans-serif;font-size:13px;white-space:pre-wrap'>{html.escape(text)}</pre>")
    except Exception as e:  # noqa: BLE001
        return f"failed: {e}"
    return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"


def _ask_time(iso: str) -> str:
    d = _utc(iso)
    return _local(d).strftime("%d/%m %H:%M") if d else "—"


async def run_reply_nudges(s: dict, *, dry_run: bool = False, only_trip: Optional[str] = None, now: Optional[datetime] = None) -> dict:
    """Hourly (and from the mailbox poller): every hotel / agency silent for `reply_nudge_hours` office hours → reminded once."""
    from routes import travel_notify as tn
    from routes.email_service import _is_preview_pod
    from routes.travel_hotel import _desk_cc, _reply_ids
    from routes.travel_hotel import SYSTEM as HSYS
    now = now or datetime.now(timezone.utc)
    if not s.get("reply_nudge_enabled", True):
        return {"skipped": "reply reminders are off"}
    if not only_trip and _is_preview_pod():   # the preview shares the live database — never chase real hotels / agencies from it
        return {"skipped": "preview"}
    if not in_office(now):
        return {"skipped": "outside office hours"}
    need = float(s.get("reply_nudge_hours") or 3)
    vendors = [v for v in (s.get("vendors") or []) if v.get("name")]
    q = {"status": {"$in": ["with_travel_desk", "options_sent"]}, "$or": [{"hotel_rfq.hotels.status": "asked"}, {"rfq_sent.0": {"$exists": True}}]}
    if only_trip:
        q["trip_id"] = only_trip
    out = {"trips": 0, "hotels": 0, "agencies": 0, "messages": []}
    async for doc in db[REQ].find(q, {"_id": 0}):
        hotels = [h for h in (doc.get("hotel_rfq") or {}).get("hotels") or []
                  if h.get("status") == "asked" and not h.get("nudged_at") and office_hours(h.get("asked_at"), now) >= need]
        done = {(x.get("vendor"), x.get("rfq_at")) for x in doc.get("rfq_nudges") or []}
        agencies = [w for w in waiting_agencies(doc, vendors) if doc["status"] == "with_travel_desk" and (w["vendor"], w["rfq_at"]) not in done
                    and office_hours(w["rfq_at"], now) >= need] if doc.get("rfq_sent") else []
        if not hotels and not agencies:
            continue
        out["trips"] += 1
        names = [f"{h['name']} (asked {_ask_time(h.get('asked_at'))})" for h in hotels] + [f"{w['vendor']} (RFQ {_ask_time(w['rfq_at'])})" for w in agencies]
        out["messages"].append({"trip_id": doc["trip_id"], "number": doc.get("number"), "waiting": names})
        if dry_run:
            out["hotels"] += len(hotels)
            out["agencies"] += len(agencies)
            continue
        cc = await _desk_cc(doc, HSYS)
        for h in hotels:
            claim = await db[REQ].update_one({"trip_id": doc["trip_id"], "hotel_rfq.hotels": {"$elemMatch": {"rfq_id": h["rfq_id"], "status": "asked", "nudged_at": None}}},
                                             {"$set": {"hotel_rfq.hotels.$.nudged_at": _now()}})
            if not claim.modified_count:
                continue
            st = await _remind_hotel(doc, h, s, cc)
            await db[REQ].update_one({"trip_id": doc["trip_id"], "hotel_rfq.hotels.rfq_id": h["rfq_id"]},
                                     {"$set": {"hotel_rfq.hotels.$.nudge_email": st}, "$push": {"history": _hist(HSYS, "hotel_reminded", f"{h['name']}: no reply after {need:g} office hours · reminder e-mail {st}")}})
            out["hotels"] += 1
        for w in agencies:
            claim = await db[REQ].update_one({"trip_id": doc["trip_id"], "rfq_nudges": {"$not": {"$elemMatch": {"vendor": w["vendor"], "rfq_at": w["rfq_at"]}}}},
                                             {"$push": {"rfq_nudges": {"vendor": w["vendor"], "rfq_at": w["rfq_at"], "at": _now()}}})
            if not claim.modified_count:
                continue
            st = await _remind_agency(doc, w, s)
            await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"history": _hist(HSYS, "agency_reminded", f"{w['vendor']}: no quote after {need:g} office hours · reminder e-mail {st}")}})
            out["agencies"] += 1
        await tn.dispatch(kind="reply_nudge", doc=doc, people_rows=await tn.people(_reply_ids(doc, s)), head=f"⏰ No reply after {need:g} office hours · {doc['number']}",
                          lead=f"Still waiting: {'; '.join(names)}. A polite reminder e-mail went to each — call them or ask another hotel / agency.",
                          link=tn.portal_link(doc["trip_id"]), s=s, notif_type="travel_reminder", cta="Open request", tone="#B45309")
    if not dry_run and not only_trip:
        await db["travel_settings"].update_one({"key": "main"}, {"$set": {"reply_nudge_last": {"at": _now(), "trips": out["trips"], "hotels": out["hotels"], "agencies": out["agencies"]}}})
    return out


def waiting_summary(doc: dict, s: dict, now: Optional[datetime] = None) -> list:
    """Desk view: who we are still waiting for, how many office hours so far, reminded or not."""
    now = now or datetime.now(timezone.utc)
    vendors = [v for v in (s.get("vendors") or []) if v.get("name")]
    rows = [{"kind": "hotel", "name": h["name"], "asked_at": h.get("asked_at"), "office_hours": office_hours(h.get("asked_at"), now), "reminded_at": h.get("nudged_at")}
            for h in (doc.get("hotel_rfq") or {}).get("hotels") or [] if h.get("status") == "asked"]
    if doc.get("status") == "with_travel_desk":
        done = {(x.get("vendor"), x.get("rfq_at")): x.get("at") for x in doc.get("rfq_nudges") or []}
        rows += [{"kind": "agency", "name": w["vendor"], "asked_at": w["rfq_at"], "office_hours": office_hours(w["rfq_at"], now), "reminded_at": done.get((w["vendor"], w["rfq_at"]))}
                 for w in waiting_agencies(doc, vendors)]
    return rows

