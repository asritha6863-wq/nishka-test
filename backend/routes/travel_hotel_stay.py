"""pt.512 — after the hotel is booked, for the guests:
· check-out WhatsApp on check-out morning (09:00 UAE): check-out time, what is paid, keep the bill, and a one-tap 1–5 star rating link (one per guest)
· hotel ratings (stars + optional comment) from that link or the trip page → hotel scorecard ("staff liked")
· share card: hotel, address, map pin and dates — safe to forward to family or a driver (no guest name / confirmation number)."""
import html
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from database import db
from routes.travel import REQ, _ctx, _get, _active_lines, _now, _who, _hist, _d, ddmmyyyy, audit, get_settings
from routes.travel_hotels import BOOKED, LAST_HOUR, UAE, stay_info, saved_hotel, _eligible
from routes.travel_quick_confirm import _hash, _base, _page, _ip

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel hotel stay"])

RATINGS = "travel_hotel_ratings"
RTOKENS = "travel_rating_tokens"
RATE_DAYS = 21
DEFAULT_CHECKOUT = "12:00 noon (please confirm at the front desk)"
CHECKOUT_LAST_HOUR = 13   # no 'check-out today' WhatsApp after 13:59 UAE — the guest has usually left


def _check_out(doc: dict) -> Optional[str]:
    return (doc.get("hotel") or {}).get("check_out") or doc.get("return_date")


def _today() -> datetime:
    return datetime.now(timezone.utc) + UAE


def _out_key(doc: dict) -> str:
    bh = (doc.get("booking") or {}).get("hotel") or {}
    return f"{_check_out(doc)}|{(bh.get('name') or '').lower()}|{bh.get('confirmation_no') or ''}"


async def _hotel_key(doc: dict, info: dict) -> str:
    hb = doc.get("hotel_booking") or {}
    em = (hb.get("hotel") or {}).get("email") or ""
    if not em:
        sel = (doc.get("selection") or {}).get("hotel_option_id")
        em = next((o.get("email") for o in (doc.get("options") or {}).get("hotel") or [] if o.get("option_id") == sel and o.get("email")), "") or ""
    return (em or (await saved_hotel("", info["name"])).get("email") or "").lower()


def share_text(info: dict) -> str:
    lines = [f"🏨 {info['name']}"]
    if info["address"]:
        lines.append(f"📍 {info['address']}")
    lines += [f"Map: {info['map_link']}", f"Check-in {ddmmyyyy(info['check_in'])} · Check-out {ddmmyyyy(info['check_out'])}"]
    return "\n".join(lines)


def _paid_line(doc: dict, info: dict) -> str:
    room = "Room + breakfast" if info["breakfast"] == "included" else "Room"
    if doc.get("travel_mode") != "hotel":
        return f"{room} paid by Nishka Jewellery through the travel desk — pay only your own extras (minibar, laundry, room service)"
    pm = (doc.get("hotel_booking") or {}).get("payment_mode") or "prepaid"
    if pm == "pay_at_checkin":
        amt = ((doc.get("booking") or {}).get("hotel") or {}).get("cost")
        return "Nothing paid in advance — please pay the hotel" + (f" (about {doc.get('currency') or 'AED'} {amt:,.2f})" if amt else "") + " and keep the bill to claim it"
    if pm == "bill_after":
        return f"{room} billed to Nishka Jewellery (the hotel invoices Accounts) — pay only your own extras"
    return f"{room} already paid by Nishka Accounts — pay only your own extras (minibar, laundry, room service)"


def _bill_line(doc: dict) -> str:
    pays = doc.get("travel_mode") == "hotel" and (doc.get("hotel_booking") or {}).get("payment_mode") == "pay_at_checkin"
    return "Ask the front desk for the final bill and keep it — " + ("upload it with your claim in Nishka One" if pays else "for your records and any extras you claim")


async def _checkout_time(doc: dict, info: dict) -> str:
    hb = doc.get("hotel_booking") or {}
    rfq = next((h for h in (doc.get("hotel_rfq") or {}).get("hotels") or [] if h.get("rfq_id") and h.get("rfq_id") == (hb.get("hotel") or {}).get("rfq_id")), {})
    return (rfq.get("reply") or {}).get("checkout_time") or (await saved_hotel((hb.get("hotel") or {}).get("email") or "", info["name"])).get("checkout_time") or DEFAULT_CHECKOUT


async def _rating_link(doc: dict, guest: dict, info: dict, hotel_key: str) -> str:
    raw = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    await db[RTOKENS].insert_one({"token_hash": _hash(raw), "trip_id": doc["trip_id"], "number": doc.get("number"), "employee_id": str(guest["employee_id"]), "name": guest.get("name"),
                                  "hotel_email": hotel_key, "hotel_name": info["name"], "created_at": now, "expires_at": now + timedelta(days=RATE_DAYS),
                                  "purge_at": now + timedelta(days=RATE_DAYS + 30)})
    try:
        await db[RTOKENS].create_index("purge_at", expireAfterSeconds=0)
    except Exception:  # noqa: BLE001
        pass
    return f"{_base()}/api/travel/stay-rating/{raw}"


def checkout_text(doc: dict, info: dict, time_txt: str, link: str) -> str:
    from routes.travel_notify import app_link
    return "\n".join([f"🧳 Check-out today · {info['name']}", f"Check-out by: {time_txt}", f"Paid: {_paid_line(doc, info)}", f"Keep the bill: {_bill_line(doc)}",
                      f"⭐ Rate your stay (1 tap): {link}", f"Trip {doc.get('number')} · {app_link(doc['trip_id'])}"])


async def send_checkout(doc: dict, s: dict, by: Optional[dict] = None, dry_run: bool = False) -> dict:
    from routes import travel_notify as tn
    info = await stay_info(doc)
    time_txt = await _checkout_time(doc, info)
    guests = await tn.people([t["employee_id"] for t in _active_lines(doc)])
    if dry_run:
        return {"text": checkout_text(doc, info, time_txt, "<rating link for each guest>"), "to": [{"employee_id": p["employee_id"], "name": p.get("name")} for p in guests]}
    key = await _hotel_key(doc, info)
    rows = []
    for g in guests:   # each guest gets their own rating link
        try:
            text = checkout_text(doc, info, time_txt, await _rating_link(doc, g, info, key))
        except Exception as e:  # noqa: BLE001 — one guest's link failing must not re-message the others next hour
            logger.error("[travel-checkout] %s rating link for %s failed: %s", doc.get("number"), g.get("employee_id"), e)
            continue
        rows += await tn.send_plain(kind="hotel_checkout", people_rows=[g], head=f"🧳 Check-out today · {info['name']}", lead=f"Check-out by {time_txt} · {_paid_line(doc, info)}",
                                    wa_text=text, html="", s=s, notif_type="travel_checkout", ref_type="travel_request", ref_id=doc["trip_id"], email=False,
                                    log={"trip_id": doc["trip_id"], "number": doc.get("number")})
    stamp = {"at": _now(), "by": _who(by) if by else None, "to": [{"name": r.get("name"), "whatsapp": r.get("whatsapp")} for r in rows], "for": _out_key(doc)}
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": {"reminders.checkout": stamp},
                                                           "$push": {"history": _hist(by, "checkout_reminder", f"Check-out WhatsApp + rating link to {', '.join(r.get('name') or '' for r in rows) or 'nobody'}")}})
    return {"text": checkout_text(doc, info, time_txt, "<rating link>"), "sent": rows, "at": stamp["at"]}


async def run_checkout_reminders(s: dict, force: bool = False, dry_run: bool = False) -> dict:
    from routes.email_service import _is_preview_pod
    now = _today()
    if not force and (not s.get("checkout_reminder_enabled", True) or not int(s.get("checkout_reminder_hour") or 9) <= now.hour <= max(CHECKOUT_LAST_HOUR, int(s.get("checkout_reminder_hour") or 9)) or _is_preview_pod()):
        return {"skipped": True}
    today = now.date().isoformat()
    out = {"due": 0, "sent": 0, "numbers": []}
    async for doc in db[REQ].find({"status": {"$in": list(BOOKED)}, "booking.hotel": {"$ne": None}}, {"_id": 0}):
        if not _eligible(doc) or _check_out(doc) != today or ((doc.get("reminders") or {}).get("checkout") or {}).get("for") == _out_key(doc):
            continue
        out["due"] += 1
        out["numbers"].append(doc.get("number"))
        if not dry_run:
            try:
                await send_checkout(doc, s)
                out["sent"] += 1
            except Exception as e:  # noqa: BLE001
                logger.error("[travel-checkout] %s failed: %s", doc.get("number"), e)
    return out


# ─────────────────────────────── ratings ───────────────────────────────
async def save_rating(doc: dict, guest: dict, stars: int, comment: str, hotel_key: str, hotel_name: str, via: str) -> dict:
    if not 1 <= int(stars) <= 5:
        raise ValueError("Pick 1 to 5 stars")
    row = {"trip_id": doc["trip_id"], "number": doc.get("number"), "employee_id": str(guest["employee_id"]), "name": guest.get("name"), "hotel_email": hotel_key,
           "hotel_name": hotel_name, "city": ((doc.get("hotel") or {}).get("city") or doc.get("to_city") or "").upper(), "stars": int(stars),
           "comment": str(comment or "").strip()[:500], "via": via, "at": _now()}
    await db[RATINGS].update_one({"trip_id": doc["trip_id"], "employee_id": row["employee_id"]}, {"$set": row}, upsert=True)
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"history": _hist({"employee_id": row["employee_id"], "name": row["name"]}, "hotel_rated",
                                                                                     f"{hotel_name}: {'★' * row['stars']}{' · ' + row['comment'][:80] if row['comment'] else ''}")}})
    return row


def _can_rate_now(doc: dict) -> bool:
    co = _d(_check_out(doc))
    return _eligible(doc) and bool(co) and _today().date() >= co


class RateIn(BaseModel):
    stars: int
    comment: Optional[str] = ""


@router.post("/requests/{trip_id}/rating")
async def rate_stay(trip_id: str, body: RateIn, request: Request):
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    me = next((t for t in _active_lines(doc) if str(t["employee_id"]) == str(actor["employee_id"])), None)
    if not me:
        raise HTTPException(status_code=403, detail="Only a guest of this stay can rate the hotel")
    if not _can_rate_now(doc):
        raise HTTPException(status_code=400, detail="You can rate the hotel from the check-out day")
    info = await stay_info(doc)
    try:
        row = await save_rating(doc, me, body.stars, body.comment or "", await _hotel_key(doc, info), info["name"], "app")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    await audit(actor, "hotel_rated", doc, f"{info['name']} · {row['stars']}★")
    return {k: v for k, v in row.items() if k != "_id"}


@router.get("/requests/{trip_id}/stay")
async def stay_card(trip_id: str, request: Request):
    """Everything the trip page shows about a booked hotel stay: share card, map, rating, check-out WhatsApp (desk)."""
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _eligible(doc):
        return {"eligible": False}
    info = await stay_info(doc)
    desk = bool(caps["desk"] or caps["admin"])
    guest = any(str(t["employee_id"]) == str(actor["employee_id"]) for t in _active_lines(doc))
    ratings = await db[RATINGS].find({"trip_id": trip_id}, {"_id": 0}).to_list(50)
    co = _d(_check_out(doc))
    out = {"eligible": True, "hotel": {k: info[k] for k in ("name", "address", "map_link", "check_in", "check_out", "breakfast")}, "share_text": share_text(info),
           "checkout_time": await _checkout_time(doc, info), "is_guest": guest, "can_rate": guest and _can_rate_now(doc),
           "my_rating": next((r for r in ratings if r["employee_id"] == str(actor["employee_id"])), None),
           "ratings": ratings if (desk or caps["ops_head"]) else []}
    if desk:
        out["checkout"] = {"enabled": s.get("checkout_reminder_enabled", True), "hour": int(s.get("checkout_reminder_hour") or 9), "due_on": co.isoformat() if co else None,
                           "sent": (doc.get("reminders") or {}).get("checkout"), "can_send": True, **(await send_checkout(doc, s, dry_run=True))}
    return out


@router.post("/requests/{trip_id}/checkout-reminder")
async def checkout_send_now(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk can send the check-out WhatsApp")
    doc = await _get(trip_id, actor, caps, s)
    if not _eligible(doc):
        raise HTTPException(status_code=400, detail="The check-out WhatsApp goes once the hotel is booked")
    res = await send_checkout(doc, s, by=actor)
    await audit(actor, "checkout_reminder", doc, f"{len(res['sent'])} guest(s)")
    return res


# ─────────────────────────────── public 1-tap rating page ───────────────────────────────
STAR_CSS = """<style>.stars{display:flex;flex-direction:row-reverse;justify-content:center;gap:6px;margin:14px 0}.stars input{display:none}
.stars label{font-size:42px;color:#E5E7EB;cursor:pointer;line-height:1}.stars input:checked~label,.stars label:hover,.stars label:hover~label{color:#F59E0B}
textarea{width:100%;box-sizing:border-box;border:1px solid #E5E7EB;border-radius:10px;padding:10px;font:inherit;font-size:14px;min-height:80px}</style>"""


async def _resolve_rating(raw: str):
    rec = await db[RTOKENS].find_one({"token_hash": _hash(raw)})
    if not rec:
        return None, None, "invalid"
    exp = rec["expires_at"] if rec["expires_at"].tzinfo else rec["expires_at"].replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        return rec, None, "expired"
    doc = await db[REQ].find_one({"trip_id": rec["trip_id"]}, {"_id": 0})
    if not doc or not _eligible(doc):
        return rec, doc, "invalid"
    return rec, doc, "ok" if _can_rate_now(doc) else "early"


def _rating_form(rec: dict, prev: Optional[dict], err: str = "") -> str:
    cur = int((prev or {}).get("stars") or 0)
    stars = "".join(f"<input type='radio' id='s{n}' name='stars' value='{n}' {'checked' if n == cur else ''} data-testid='rating-star-{n}'><label for='s{n}' title='{n} star{'s' if n > 1 else ''}'>★</label>"
                    for n in range(5, 0, -1))
    return (STAR_CSS + f"<h1>How was {html.escape(rec.get('hotel_name') or 'the hotel')}?</h1><p>Hi {html.escape((rec.get('name') or '').split(' ')[0])}, one tap on the stars helps the travel desk "
            f"book the right hotels.</p>{f'<p class=bad data-testid=rating-error>{html.escape(err)}</p>' if err else ''}<form method='post' data-testid='rating-form'><div class='stars'>{stars}</div>"
            f"<label for='comment' class='muted'>Anything the desk should know? (optional)</label><textarea id='comment' name='comment' data-testid='rating-comment'>{html.escape((prev or {}).get('comment') or '')}</textarea>"
            "<button type='submit' data-testid='rating-submit'>Send rating</button></form>")


def _closed_rating(state: str, doc: Optional[dict]) -> HTMLResponse:
    if state == "early":
        return _page("Rating link", f"<h1>Rate after your stay</h1><p>This link opens on your check-out day ({html.escape(ddmmyyyy(_check_out(doc)))}).</p>", 425)
    if state == "expired":
        return _page("Rating link", "<h1>This link has expired</h1><p>Rate the hotel from the trip in Nishka One instead.</p>", 410)
    return _page("Rating link", "<h1>Link not valid</h1><p>Please use the latest WhatsApp from Nishka One.</p>", 404)


@router.get("/stay-rating/{token}", response_class=HTMLResponse)
async def rating_page(token: str):
    rec, doc, state = await _resolve_rating(token)
    if state != "ok":
        return _closed_rating(state, doc)
    prev = await db[RATINGS].find_one({"trip_id": rec["trip_id"], "employee_id": rec["employee_id"]}, {"_id": 0})
    return _page(f"Rate {rec.get('hotel_name')}", _rating_form(rec, prev))


@router.post("/stay-rating/{token}", response_class=HTMLResponse)
async def rating_submit(token: str, request: Request):
    rec, doc, state = await _resolve_rating(token)
    if state != "ok":
        return _closed_rating(state, doc)
    form = await request.form()
    try:
        stars = int(str(form.get("stars") or "0"))
        row = await save_rating(doc, {"employee_id": rec["employee_id"], "name": rec.get("name")}, stars, str(form.get("comment") or ""), rec.get("hotel_email") or "",
                                rec.get("hotel_name") or "", "link")
    except ValueError:
        return _page(f"Rate {rec.get('hotel_name')}", _rating_form(rec, {"comment": str(form.get("comment") or "")}, "Tap 1 to 5 stars first"), 400)
    await db[RTOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": datetime.now(timezone.utc), "used_ip": _ip(request)}})
    s = await get_settings()
    return _page("Thank you", f"<h1 class='ok' data-testid='rating-thanks'>Thank you!</h1><p>You gave {html.escape(row['hotel_name'])} <b>{'★' * row['stars']}</b>"
                 f"{' · “' + html.escape(row['comment']) + '”' if row['comment'] else ''}.</p><p class='muted'>You can change it from this link for {RATE_DAYS} days. "
                 f"{html.escape(s.get('desk_contact') or '')}</p>")


async def ratings_by_hotel(since: str) -> dict:
    out: dict = {}
    async for r in db[RATINGS].find({"at": {"$gte": since}}, {"_id": 0}).sort("at", -1):
        k = (r.get("hotel_email") or "").lower() or f"name:{(r.get('hotel_name') or '').lower()}"
        x = out.setdefault(k, {"stars": [], "comments": [], "name": r.get("hotel_name"), "city": r.get("city") or ""})
        x["stars"].append(r["stars"])
        if r.get("comment") and len(x["comments"]) < 3:
            x["comments"].append({"stars": r["stars"], "comment": r["comment"], "name": r.get("name"), "at": r.get("at")})
    return out
