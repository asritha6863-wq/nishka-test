"""pt.511 — hotels the travel desk works with:
· hotel list — every hotel is saved when the desk asks it for rates and updated when it replies / is booked (front desk + accounts e-mail, phone, address, map pin)
· hotel scorecard — last N months of hotel enquiries: reply speed, reply rate, rates, cheapest-on-the-trip, picked / booked
· check-in WhatsApp — 10:00 UAE the day before check-in, to every guest of every trip with a booked hotel (hotel, address, map, confirmation, who pays)."""
import logging
import re
import statistics
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes.travel import REQ, _ctx, _get, _active_lines, _now, _r2, _who, _hist, _d, ddmmyyyy, audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel hotels"])

HOTELS = "travel_hotels"
EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
URL_RX = re.compile(r"^https?://\S+$", re.I)
BOOKED = ("booked", "bill_submitted", "paid")
UAE = timedelta(hours=4)
LAST_HOUR = 21   # no check-in WhatsApp after 21:59 UAE
_indexed = False


def _clean(v, n: int = 200) -> str:
    return str(v or "").strip()[:n]


def map_url(v: str) -> str:
    v = _clean(v, 500)
    return v if URL_RX.match(v) else ""


async def _index():
    global _indexed
    if not _indexed:
        await db[HOTELS].create_index("email", unique=True)
        _indexed = True


async def remember_hotel(name: str, email: str, *, city: str = "", accounts_email: str = "", phone: str = "", address: str = "", map_link: str = "",
                         checkout_time: str = "", asked: bool = False, booked: bool = False):
    """Upsert by front desk e-mail; the desk's own edits (name, city) are kept, new details from replies / bookings fill in."""
    em, name = _clean(email, 160).lower(), _clean(name, 120)
    if not name or not EMAIL_RX.fullmatch(em):
        return
    try:
        await _index()
        now = _now()
        upd = {"updated_at": now, **({"last_asked_at": now} if asked else {}), **({"last_booked_at": now} if booked else {})}
        for k, v in (("accounts_email", _clean(accounts_email, 160).lower()), ("phone", _clean(phone, 40)), ("address", _clean(address)), ("map_link", map_url(map_link)), ("checkout_time", _clean(checkout_time, 30))):
            if v:
                upd[k] = v
        await db[HOTELS].update_one({"email": em}, {"$set": upd, "$setOnInsert": {"hotel_id": uuid.uuid4().hex[:10], "email": em, "name": name, "city": _clean(city, 60).upper(),
                                                                                  "created_at": now, "source": "booked" if booked else "asked"}}, upsert=True)
    except Exception as e:  # noqa: BLE001 — the hotel list is a helper; never break the booking flow
        logger.warning("[travel-hotels] remember %s failed: %s", em, e)


async def saved_hotel(email: str = "", name: str = "") -> dict:
    em = _clean(email, 160).lower()
    h = await db[HOTELS].find_one({"email": em}, {"_id": 0}) if em else None
    if not h and name:
        h = await db[HOTELS].find_one({"name": {"$regex": f"^{re.escape(_clean(name, 120))}$", "$options": "i"}}, {"_id": 0})
    return h or {}


# ─────────────────────────────── scorecard ───────────────────────────────
def _hours(a: Optional[str], b: Optional[str]) -> Optional[float]:
    try:
        return max(0.0, (datetime.fromisoformat(str(b).replace("Z", "+00:00")) - datetime.fromisoformat(str(a).replace("Z", "+00:00"))).total_seconds() / 3600)
    except (TypeError, ValueError):
        return None


async def hotel_scorecard(months: int = 6) -> dict:
    months = max(1, min(24, int(months or 6)))
    since = (datetime.now(timezone.utc) - timedelta(days=30 * months)).isoformat()
    rows: dict = {}
    trips = 0
    async for doc in db[REQ].find({"hotel_rfq.hotels.asked_at": {"$gte": since}}, {"_id": 0, "hotel_rfq": 1, "hotel_booking": 1, "booking": 1, "status": 1, "currency": 1, "hotel": 1, "to_city": 1}):
        trips += 1
        hb = doc.get("hotel_booking") or {}
        picked = (hb.get("hotel") or {}).get("rfq_id")
        booked = doc.get("status") in BOOKED and bool((doc.get("booking") or {}).get("hotel"))
        offered = [h for h in doc["hotel_rfq"].get("hotels") or [] if h.get("status") == "replied" and (h.get("reply") or {}).get("total")]
        cheapest = min(offered, key=lambda h: _r2(h["reply"]["total"]))["rfq_id"] if len(offered) >= 2 else None
        for h in doc["hotel_rfq"].get("hotels") or []:
            if (h.get("asked_at") or "") < since:
                continue
            r = rows.setdefault(h["email"], {"key": h["email"], "name": h["name"], "email": h["email"], "city": ((doc.get("hotel") or {}).get("city") or doc.get("to_city") or "").upper(),
                                             "asked": 0, "answered": 0, "offered": 0, "reply_h": [], "rates": {}, "races": 0, "wins": 0, "picked": 0, "booked": 0,
                                             "booking_declined": 0, "confirm_h": [], "last_asked": None})
            r["asked"] += 1
            r["last_asked"] = max(r["last_asked"] or "", h.get("asked_at") or "")
            if h.get("status") in ("replied", "declined"):
                r["answered"] += 1
                hrs = _hours(h.get("asked_at"), h.get("replied_at"))
                if hrs is not None:
                    r["reply_h"].append(hrs)
            if h.get("status") == "replied" and (h.get("reply") or {}).get("rate_per_night"):
                r["offered"] += 1
                r["rates"].setdefault(doc.get("currency") or "AED", []).append(_r2(h["reply"]["rate_per_night"]))
            if cheapest and h in offered:
                r["races"] += 1
                r["wins"] += 1 if h["rfq_id"] == cheapest else 0
            if picked and h["rfq_id"] == picked:
                r["picked"] += 1
                r["booked"] += 1 if booked else 0
                r["booking_declined"] += 1 if hb.get("declined") else 0
                hrs = _hours(hb.get("requested_at"), (hb.get("confirm") or {}).get("at"))
                if hrs is not None:
                    r["confirm_h"].append(hrs)
    out = []
    for r in rows.values():
        cur = max(r["rates"], key=lambda c: len(r["rates"][c])) if r["rates"] else None
        out.append({**{k: v for k, v in r.items() if k not in ("reply_h", "rates", "confirm_h")},
                    "reply_rate": round(100 * r["answered"] / r["asked"]) if r["asked"] else None,
                    "reply_hours": round(statistics.median(r["reply_h"]), 1) if r["reply_h"] else None, "reply_n": len(r["reply_h"]),
                    "avg_rate": _r2(sum(r["rates"][cur]) / len(r["rates"][cur])) if cur else None, "currency": cur,
                    "win_pct": round(100 * r["wins"] / r["races"]) if r["races"] else None,
                    "confirm_hours": round(statistics.median(r["confirm_h"]), 1) if r["confirm_h"] else None})
    await _add_ratings(out, since)
    out.sort(key=lambda r: (-r["booked"], -(r["win_pct"] or 0), r["reply_hours"] if r["reply_hours"] is not None else 9999, r["name"].lower()))
    timed = [r for r in out if r["reply_hours"] is not None]
    raced = [r for r in out if r["races"]]
    rated = [r for r in out if r["stars_n"] and r["stars_avg"] >= 4]   # favourite only from good ratings, weighted towards more ratings
    return {"months": months, "since": since[:10], "trips": trips, "rows": out,
            "fastest": min(timed, key=lambda r: r["reply_hours"])["key"] if timed else None,
            "cheapest": max(raced, key=lambda r: (r["win_pct"], r["races"]))["key"] if raced else None,
            "best_rated": max(rated, key=lambda r: ((r["stars_avg"] * r["stars_n"] + 8) / (r["stars_n"] + 2), r["stars_n"]))["key"] if rated else None}


async def _add_ratings(out: list, since: str):
    """pt.512 — guests' 1–5 star ratings (+ latest comments) on each hotel row; a rated hotel never asked through the loop gets its own row."""
    from routes.travel_hotel_stay import ratings_by_hotel
    by_key, by_name = {r["key"]: r for r in out}, {r["name"].lower(): r for r in out}
    for r in out:
        r.update({"stars_avg": None, "stars_n": 0, "comments": []})
    for k, x in (await ratings_by_hotel(since)).items():
        row = by_key.get(k) or by_name.get((x["name"] or "").lower())
        if not row:
            if k.startswith("name:"):
                continue
            row = {"key": k, "name": x["name"], "email": k, "city": x["city"], "asked": 0, "answered": 0, "offered": 0, "races": 0, "wins": 0, "picked": 0, "booked": 0,
                   "booking_declined": 0, "last_asked": None, "reply_rate": None, "reply_hours": None, "reply_n": 0, "avg_rate": None, "currency": None, "win_pct": None,
                   "confirm_hours": None, "stars_avg": None, "stars_n": 0, "comments": []}
            out.append(row)
            by_key[k] = row
        allx = row["stars_n"] * (row["stars_avg"] or 0) + sum(x["stars"])
        row["stars_n"] += len(x["stars"])
        row["stars_avg"] = round(allx / row["stars_n"], 1)
        row["comments"] = (row["comments"] + x["comments"])[:3]


def _can_see(caps: dict):
    if not (caps["desk"] or caps["admin"] or caps["ops_head"] or caps["accounts"]):
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can see the hotel list")


def _can_edit(caps: dict):
    if not (caps["desk"] or caps["admin"] or caps["ops_head"]):
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head or admins can change the hotel list")


@router.get("/hotels")
async def list_hotels(request: Request, city: str = "", months: int = 6):
    """Saved hotels (+ hotels from Travel settings → Agencies) with their scorecard; same-city hotels first."""
    from routes.travel_desk_tools import _vendor_contact
    actor, s, caps = await _ctx(request)
    _can_see(caps)
    score = await hotel_scorecard(months)
    by_key = {r["key"]: r for r in score["rows"]}
    saved = await db[HOTELS].find({}, {"_id": 0}).to_list(1000)
    have = {h["email"] for h in saved}
    for v in s.get("vendors") or []:   # hotels kept in the older agency list
        c = _vendor_contact(v)
        if v.get("type") == "hotel" and c.get("email") and c["email"].lower() not in have:
            have.add(c["email"].lower())
            saved.append({"hotel_id": None, "name": v["name"], "email": c["email"].lower(), "phone": c.get("phone") or "", "city": "", "source": "settings"})
    for r in score["rows"]:   # asked before the list existed
        if r["key"] not in have:
            have.add(r["key"])
            saved.append({"hotel_id": None, "name": r["name"], "email": r["key"], "city": r["city"], "source": "history"})
    c = _clean(city, 60).upper()
    hotels = [{"hotel_id": h.get("hotel_id"), "name": h.get("name"), "city": h.get("city") or "", "email": h.get("email"), "accounts_email": h.get("accounts_email") or "",
               "phone": h.get("phone") or "", "address": h.get("address") or "", "map_link": h.get("map_link") or "", "notes": h.get("notes") or "", "source": h.get("source"),
               "checkout_time": h.get("checkout_time") or "",
               "last_asked_at": h.get("last_asked_at"), "last_booked_at": h.get("last_booked_at"), "same_city": bool(c and (h.get("city") or "").upper() == c),
               "score": by_key.get(h.get("email"))} for h in saved]
    hotels.sort(key=lambda h: (not h["same_city"], -((h["score"] or {}).get("booked") or 0), -((h["score"] or {}).get("win_pct") or 0),
                               (h["score"] or {}).get("reply_hours") if (h["score"] or {}).get("reply_hours") is not None else 9999, (h["name"] or "").lower()))
    return {"hotels": hotels, "months": score["months"], "since": score["since"], "trips": score["trips"], "fastest": score["fastest"], "cheapest": score["cheapest"], "best_rated": score["best_rated"],
            "can_edit": bool(caps["desk"] or caps["admin"] or caps["ops_head"])}


class HotelIn(BaseModel):
    name: str = ""
    email: str = ""
    city: Optional[str] = ""
    accounts_email: Optional[str] = ""
    phone: Optional[str] = ""
    address: Optional[str] = ""
    map_link: Optional[str] = ""
    notes: Optional[str] = ""
    checkout_time: Optional[str] = ""


def _fields(body: HotelIn) -> dict:
    em, acc = _clean(body.email, 160).lower(), _clean(body.accounts_email, 160).lower()
    if not _clean(body.name):
        raise HTTPException(status_code=400, detail="Hotel name is required")
    if not EMAIL_RX.fullmatch(em):
        raise HTTPException(status_code=400, detail="A valid front desk / reservations e-mail is required")
    if acc and not EMAIL_RX.fullmatch(acc):
        raise HTTPException(status_code=400, detail="The accounts e-mail is not valid")
    if _clean(body.map_link, 500) and not map_url(body.map_link):
        raise HTTPException(status_code=400, detail="The map link must start with http:// or https://")
    return {"name": _clean(body.name, 120), "email": em, "city": _clean(body.city, 60).upper(), "accounts_email": acc, "phone": _clean(body.phone, 40),
            "address": _clean(body.address), "map_link": map_url(body.map_link), "notes": _clean(body.notes, 300), "checkout_time": _clean(body.checkout_time, 30)}


@router.post("/hotels")
async def add_hotel(body: HotelIn, request: Request):
    actor, s, caps = await _ctx(request)
    _can_edit(caps)
    await _index()
    f = _fields(body)
    if await db[HOTELS].find_one({"email": f["email"]}, {"_id": 1}):
        raise HTTPException(status_code=400, detail=f"{f['email']} is already in the hotel list")
    doc = {**f, "hotel_id": uuid.uuid4().hex[:10], "source": "desk", "created_at": _now(), "updated_at": _now(), "updated_by": _who(actor)}
    await db[HOTELS].insert_one(doc)
    await audit(actor, "hotel_saved", {"trip_id": None, "number": "hotels"}, f["name"])
    return {k: v for k, v in doc.items() if k != "_id"}


@router.put("/hotels/{hotel_id}")
async def edit_hotel(hotel_id: str, body: HotelIn, request: Request):
    actor, s, caps = await _ctx(request)
    _can_edit(caps)
    f = _fields(body)
    clash = await db[HOTELS].find_one({"email": f["email"], "hotel_id": {"$ne": hotel_id}}, {"_id": 1})
    if clash:
        raise HTTPException(status_code=400, detail=f"{f['email']} belongs to another saved hotel")
    r = await db[HOTELS].update_one({"hotel_id": hotel_id}, {"$set": {**f, "updated_at": _now(), "updated_by": _who(actor)}})
    if not r.matched_count:
        raise HTTPException(status_code=404, detail="Hotel not found")
    await audit(actor, "hotel_saved", {"trip_id": None, "number": "hotels"}, f["name"])
    return await db[HOTELS].find_one({"hotel_id": hotel_id}, {"_id": 0})


@router.delete("/hotels/{hotel_id}")
async def delete_hotel(hotel_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    _can_edit(caps)
    h = await db[HOTELS].find_one_and_delete({"hotel_id": hotel_id}, {"_id": 0})
    if not h:
        raise HTTPException(status_code=404, detail="Hotel not found")
    await db[f"{HOTELS}_trash"].insert_one({**h, "deleted_at": _now(), "deleted_by": _who(actor)})
    await audit(actor, "hotel_removed", {"trip_id": None, "number": "hotels"}, h.get("name") or "")
    return {"deleted": hotel_id}


# ─────────────────────────────── check-in WhatsApp (day before, 10:00 UAE) ───────────────────────────────
def _check_in(doc: dict) -> Optional[str]:
    return (doc.get("hotel") or {}).get("check_in") or doc.get("depart_date")


def _who_pays(doc: dict) -> str:
    if doc.get("travel_mode") != "hotel":
        return "Paid by Nishka Jewellery through the travel desk — you pay only your own extras"
    pm = (doc.get("hotel_booking") or {}).get("payment_mode") or "prepaid"
    return {"prepaid": "Already paid by Nishka Accounts — you pay only your own extras",
            "bill_after": "Billed to Nishka Jewellery — nothing to pay; extras at your own cost",
            "pay_at_checkin": "You pay the hotel at check-in / check-out — keep the bill and claim it in Nishka One"}.get(pm, "")


async def stay_info(doc: dict) -> dict:
    bh = (doc.get("booking") or {}).get("hotel") or {}
    hb = doc.get("hotel_booking") or {}
    sel_id = (doc.get("selection") or {}).get("hotel_option_id")
    opt = next((o for o in (doc.get("options") or {}).get("hotel") or [] if o.get("option_id") == sel_id), {})
    rfq = next((h for h in (doc.get("hotel_rfq") or {}).get("hotels") or [] if h.get("rfq_id") and h.get("rfq_id") == (hb.get("hotel") or {}).get("rfq_id")), {})
    reply = rfq.get("reply") or {}
    name = bh.get("name") or (hb.get("hotel") or {}).get("name") or opt.get("name") or ""
    saved = await saved_hotel((hb.get("hotel") or {}).get("email") or opt.get("email") or "", name)
    city = (doc.get("hotel") or {}).get("city") or doc.get("to_city") or ""
    address = bh.get("address") or opt.get("address") or reply.get("address") or saved.get("address") or ""
    link = map_url(reply.get("map_link") or "") or saved.get("map_link") or ""
    if not link and name:
        link = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(", ".join(x for x in (name, address, "" if city.lower() in address.lower() else city) if x))
    h = doc.get("hotel") or {}
    prefs = (doc.get("selection") or {}).get("hotel_prefs") or {}
    breakfast = bool(opt.get("breakfast") or reply.get("breakfast"))
    return {"name": name, "address": address, "city": city, "map_link": link, "phone": saved.get("phone") or "",
            "confirmation_no": bh.get("confirmation_no") or (hb.get("final") or {}).get("confirmation_no") or (hb.get("confirm") or {}).get("confirmation_no") or "",
            "check_in": _check_in(doc), "check_out": h.get("check_out") or doc.get("return_date"), "nights": h.get("nights"),
            "breakfast": "included" if breakfast else ("asked for" if prefs.get("breakfast") or h.get("breakfast_needed") else "not included"), "who_pays": _who_pays(doc)}


def checkin_text(doc: dict, info: dict, s: dict) -> str:
    from routes.travel_notify import app_link
    lines = [f"🏨 Check-in tomorrow · {info['name']}",
             f"{ddmmyyyy(info['check_in'])} → {ddmmyyyy(info['check_out'])}" + (f" · {info['nights']} night{'s' if info['nights'] != 1 else ''}" if info.get("nights") else ""),
             f"Confirmation: {info['confirmation_no'] or 'with the travel desk'}"]
    if info["address"]:
        lines.append(f"Address: {info['address']}")
    lines.append(f"Location: {info['map_link']}")
    if info["phone"]:
        lines.append(f"Hotel phone: {info['phone']}")
    lines += [f"Payment: {info['who_pays']}", f"Breakfast: {info['breakfast']}"]
    if s.get("desk_contact"):
        lines.append(f"Travel desk: {s['desk_contact']}")
    lines.append(f"Trip {doc.get('number')} · {app_link(doc['trip_id'])}")
    return "\n".join(lines)


def _due(doc: dict, s: dict) -> dict:
    ci = _d(_check_in(doc))
    day = ci - timedelta(days=1) if ci else None
    return {"check_in": ci.isoformat() if ci else None, "due_on": day.isoformat() if day else None, "hour": int(s.get("checkin_reminder_hour") or 10)}


def _stay_key(doc: dict) -> str:
    bh = (doc.get("booking") or {}).get("hotel") or {}
    return f"{_check_in(doc)}|{(bh.get('name') or '').lower()}|{bh.get('confirmation_no') or ''}"


def _eligible(doc: dict) -> bool:
    return doc.get("status") in BOOKED and bool((doc.get("booking") or {}).get("hotel")) and (doc.get("hotel") or {}).get("status") != "cancelled"


async def send_checkin(doc: dict, s: dict, by: Optional[dict] = None, dry_run: bool = False) -> dict:
    from routes import travel_notify as tn
    info = await stay_info(doc)
    text = checkin_text(doc, info, s)
    guests = await tn.people([t["employee_id"] for t in _active_lines(doc)])
    if dry_run:
        return {"text": text, "to": [{"employee_id": p["employee_id"], "name": p.get("name"), "mobile": bool(p.get("mobile"))} for p in guests]}
    rows = await tn.send_plain(kind="hotel_checkin", people_rows=guests, head=f"🏨 Check-in tomorrow · {info['name']}", lead=f"{info['name']} · confirmation {info['confirmation_no'] or '—'} · {info['who_pays']}",
                               wa_text=text, html="", s=s, notif_type="travel_checkin", ref_type="travel_request", ref_id=doc["trip_id"], email=False,
                               log={"trip_id": doc["trip_id"], "number": doc.get("number")})
    stamp = {"at": _now(), "by": _who(by) if by else None, "to": [{"name": r.get("name"), "whatsapp": r.get("whatsapp")} for r in rows], "for": _stay_key(doc)}
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": {"reminders.checkin_at": stamp["at"], "reminders.checkin": stamp},
                                                           "$push": {"history": _hist(by, "checkin_reminder", f"Check-in WhatsApp to {', '.join(r.get('name') or '' for r in rows) or 'nobody'}")}})
    return {"text": text, "sent": rows, "at": stamp["at"]}


async def run_checkin_reminders(s: dict, force: bool = False, dry_run: bool = False) -> dict:
    from routes.email_service import _is_preview_pod
    now = datetime.now(timezone.utc) + UAE
    if not force and (not s.get("checkin_reminder_enabled", True) or not int(s.get("checkin_reminder_hour") or 10) <= now.hour <= LAST_HOUR or _is_preview_pod()):
        return {"skipped": True}
    # tomorrow's check-ins; a stay booked after yesterday's cut-off for today still gets it this morning · re-sent when the hotel / date changed
    days = {(now.date() + timedelta(days=1)).isoformat(), now.date().isoformat()}
    out = {"due": 0, "sent": 0, "numbers": []}
    async for doc in db[REQ].find({"status": {"$in": list(BOOKED)}, "booking.hotel": {"$ne": None}}, {"_id": 0}):
        if not _eligible(doc) or _check_in(doc) not in days or ((doc.get("reminders") or {}).get("checkin") or {}).get("for") == _stay_key(doc):
            continue
        if (doc.get("reminders") or {}).get("checkin_at") and not ((doc.get("reminders") or {}).get("checkin") or {}).get("for"):
            continue
        out["due"] += 1
        out["numbers"].append(doc.get("number"))
        if not dry_run:
            try:
                await send_checkin(doc, s)
                out["sent"] += 1
            except Exception as e:  # noqa: BLE001
                logger.error("[travel-checkin] %s failed: %s", doc.get("number"), e)
    return out


@router.get("/requests/{trip_id}/checkin-reminder")
async def checkin_status(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _eligible(doc):
        return {"eligible": False}
    due = _due(doc, s)
    prev = await send_checkin(doc, s, dry_run=True) if (caps["desk"] or caps["admin"]) else {}
    return {"eligible": True, "enabled": s.get("checkin_reminder_enabled", True), **due, "sent": (doc.get("reminders") or {}).get("checkin"), **prev,
            "can_send": bool(caps["desk"] or caps["admin"])}


@router.post("/requests/{trip_id}/checkin-reminder")
async def checkin_send_now(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk can send the check-in WhatsApp")
    doc = await _get(trip_id, actor, caps, s)
    if not _eligible(doc):
        raise HTTPException(status_code=400, detail="The check-in WhatsApp goes once the hotel is booked")
    res = await send_checkin(doc, s, by=actor)
    await audit(actor, "checkin_reminder", doc, f"{len(res['sent'])} guest(s)")
    return res
