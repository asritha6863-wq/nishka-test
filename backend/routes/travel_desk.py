"""pt.353 — Travel desk + Accounts: queue, options (3-option / single quote), selection (+ re-approval over the limit or policy),
booking, documents (e-tickets, vouchers, vendor invoice → object storage), changes / cancellation, the bill to Accounts,
Accounts clearance and the Excel export."""
import io
import logging
import mimetypes
import re
import time as _st_time
import uuid
from datetime import datetime, timezone, date
from typing import Optional, List

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from database import db
from helpers import object_storage
from routes.travel import (REQ, FILES, STATUSES, DESK_ACTIVE, CURRENCIES, CABINS, CABIN_RANK, _ctx, _get, _save, _public, _summary, _can, _active_lines,
                           _now, _r2, _who, _hist, _parse_date, _d, ddmmyyyy, audit, next_number, to_aed, fx_rate_text, _allowed_cabin, _sla, _norm_cur, _file_pub)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel desk"])

FILE_KINDS = {"passport": "Passport copy", "visa": "Visa copy", "id": "ID copy", "attachment": "Attachment", "eticket": "E-ticket", "voucher": "Hotel voucher",
              "vendor_invoice": "Vendor invoice", "other": "Other", "hotel_reply": "Hotel reply", "payment_proof": "Payment proof"}
# pt.509 — hotel replies often come as e-mails / Word files; phone photos can be large
FILE_EXT = {"pdf", "jpg", "jpeg", "png", "webp", "heic", "heif", "eml", "msg", "doc", "docx", "xls", "xlsx", "txt"}
FILE_MAX_MB = 20
MIME_EXT = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic", "image/heif": "heif",
            "message/rfc822": "eml", "application/vnd.ms-outlook": "msg", "application/msword": "doc", "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
            "application/vnd.ms-excel": "xls", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx", "text/plain": "txt"}
DESK_KINDS = ("eticket", "voucher", "vendor_invoice", "other", "hotel_reply")
PII_KINDS = ("passport", "visa", "id")


def _desk_only(caps: dict):
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk can do this")


# pt.368 — desk workload: the first desk member who works a trip (options / booking) becomes its handler unless it was assigned.
def _handler(actor: dict, by: Optional[dict] = None) -> dict:
    return {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or "", "at": _now(), "by": _who(by or actor)}


def _auto_handler(doc: dict, actor: dict, caps: dict):
    if doc.get("desk_handler") or not caps.get("desk"):
        return
    doc["desk_handler"] = _handler(actor)
    doc["history"].append(_hist(actor, "desk_taken", actor.get("name") or ""))


# pt.370 — load alert: one desk member holding more than twice the trips of anyone else → tell the Ops Head (once a day per member).
LOAD_ALERT_MIN = 4
ALERT_LOG = "travel_alert_log"


async def desk_load(s: dict) -> dict:
    from routes.travel import _people
    ids = [str(x) for x in s.get("travel_desk_ids") or []]
    load = {i: {"active": 0, "urgent": 0} for i in ids}
    async for r in db[REQ].find({"status": {"$in": list(DESK_ACTIVE)}, "desk_handler.employee_id": {"$in": ids}}, {"_id": 0, "desk_handler.employee_id": 1, "urgent": 1}):
        e = r["desk_handler"]["employee_id"]
        load[e]["active"] += 1
        load[e]["urgent"] += 1 if r.get("urgent") else 0
    names = {p["employee_id"]: p.get("name") for p in await _people(ids)} if ids else {}
    members = [{"employee_id": i, "name": names.get(i) or i, **load[i]} for i in ids]
    alert = None
    if len(members) >= 2:
        top = max(members, key=lambda m: m["active"])
        others_max = max(m["active"] for m in members if m["employee_id"] != top["employee_id"])
        if top["active"] >= LOAD_ALERT_MIN and top["active"] > 2 * others_max:
            alert = {"employee_id": top["employee_id"], "name": top["name"], "active": top["active"], "others_max": others_max,
                     "note": f"{top['name']} holds {top['active']} active trips — more than twice anyone else ({others_max}). Hand some over from the desk queue, or tap Spread the load."}
    return {"members": members, "alert": alert}


async def check_desk_load(s: dict):
    """Called after every handler change. Notifies the Operations Head(s) at most once per 24 h per overloaded member."""
    try:
        from routes import travel_notify as tn
        info = await desk_load(s)
        a = info.get("alert")
        if not a:
            return
        now_ts = _st_time.time()
        if await db[ALERT_LOG].find_one({"kind": "desk_load", "employee_id": a["employee_id"], "at_ts": {"$gte": now_ts - 86400}}):
            return
        heads = [str(x) for x in s.get("operations_head_ids") or []]
        if not heads:
            return
        await db[ALERT_LOG].insert_one({"kind": "desk_load", "employee_id": a["employee_id"], "active": a["active"], "others_max": a["others_max"], "at_ts": now_ts, "at": _now(), "told": heads})
        head, lead = "⚖️ Travel desk load is uneven", a["note"]
        link = f"{tn.app_url()}/travel/desk"
        rows = [("Desk member", f"{a['name']} ({a['employee_id']})"), ("Active trips", str(a["active"])), ("Next busiest", str(a["others_max"]))] + \
               [(m["name"], f"{m['active']} active · {m['urgent']} urgent") for m in info["members"]]
        tn.kick(tn.send_plain(kind="desk_load", people_rows=await tn.people(heads), head=head, lead=lead, wa_text=f"{head} | {lead} | Desk: {link}",
                              html=tn._html(head, lead, rows, "Open the desk queue", link, "#B45309"), s=s, notif_type="travel_desk_load", ref_type="travel_desk", ref_id=None,
                              log={"employee_id": a["employee_id"]}))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("[desk-load] %s", e)


class AssignIn(BaseModel):
    employee_id: Optional[str] = None   # empty → unassign


@router.post("/requests/{trip_id}/desk-assign")
async def desk_assign(trip_id: str, body: AssignIn, request: Request):
    """Take a trip (desk member) or hand it to a colleague (desk / Ops Head / admin); empty employee_id clears the handler."""
    from routes.travel import _people
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["manage"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk or the Operations Head can assign trips")
    doc = await _get(trip_id, actor, caps, s)
    if doc["status"] not in DESK_ACTIVE:
        raise HTTPException(status_code=400, detail=f"Only trips in the desk queue can be assigned (now: {STATUSES[doc['status']]})")
    target = str(body.employee_id or "").strip()
    me = str(actor.get("employee_id") or "")
    if target:
        if target not in set(s.get("travel_desk_ids") or []):
            raise HTTPException(status_code=400, detail="Pick a travel-desk member (Travel → Settings → Travel desk)")
        if target != me and not (caps["manage"] or caps["admin"] or caps["desk"]):
            raise HTTPException(status_code=403, detail="Only the travel desk or the Operations Head can hand a trip to someone else")
        p = (await _people([target]) or [{}])[0]
        doc["desk_handler"] = _handler({"employee_id": target, "name": p.get("name") or target}, by=actor)
        doc["history"].append(_hist(actor, "desk_taken" if target == me else "desk_assigned", p.get("name") or target))
        await _save(doc)
        await check_desk_load(s)
        if target != me:
            tn.kick(tn.dispatch(kind="desk_assigned", doc=doc, people_rows=await tn.people([target]), head=f"🧳 Trip handed to you · {doc['number']}",
                                lead=f"{actor.get('name')} asked you to handle this trip for the travel desk.", link=tn.app_link(doc["trip_id"]), s=s, notif_type="travel_desk_assigned", inapp_only=True))
    else:
        prev = (doc.get("desk_handler") or {}).get("employee_id")
        if prev and prev != me and not (caps["manage"] or caps["admin"]):
            raise HTTPException(status_code=403, detail="Only the handler or the Operations Head can release this trip")
        doc["desk_handler"] = None
        doc["history"].append(_hist(actor, "desk_released", ""))
        await _save(doc)
    return await _public(doc, actor, caps, s)


# pt.371 — one-tap rebalance: unassigned trips → lightest member; then move not-yet-worked trips (still "to source") from the heaviest
# member to the lightest until nobody holds 2+ more than anyone else. Trips already being worked (options sent / booking) stay put.
MOVABLE = ("with_travel_desk",)


async def _rebalance_plan(s: dict) -> dict:
    from routes.travel import _people
    ids = [str(x) for x in s.get("travel_desk_ids") or []]
    if len(ids) < 2:
        raise HTTPException(status_code=400, detail="Add at least two travel-desk members (Travel → Settings) before rebalancing")
    names = {p["employee_id"]: p.get("name") or p["employee_id"] for p in await _people(ids)}
    trips = await db[REQ].find({"status": {"$in": list(DESK_ACTIVE)}}, {"_id": 0, "trip_id": 1, "number": 1, "status": 1, "urgent": 1, "depart_date": 1, "desk_handler": 1}).to_list(2000)
    holder = {t["trip_id"]: ((t.get("desk_handler") or {}).get("employee_id") if (t.get("desk_handler") or {}).get("employee_id") in ids else None) for t in trips}
    before = {i: sum(1 for v in holder.values() if v == i) for i in ids}
    load = dict(before)
    moves = []

    def lightest():
        return min(ids, key=lambda i: (load[i], ids.index(i)))

    def move(t, to):
        frm = holder[t["trip_id"]]
        holder[t["trip_id"]] = to
        if frm:
            load[frm] -= 1
        load[to] += 1
        moves.append({"trip_id": t["trip_id"], "number": t["number"], "status": t["status"], "urgent": bool(t.get("urgent")), "depart_date": t.get("depart_date"),
                      "from": {"employee_id": frm, "name": names.get(frm)} if frm else None, "to": {"employee_id": to, "name": names.get(to)}})

    # 1) every unassigned active trip goes to whoever is lightest right now
    for t in sorted([t for t in trips if holder[t["trip_id"]] is None], key=lambda t: (0 if t.get("urgent") else 1, t.get("depart_date") or "9999")):
        move(t, lightest())
    # 2) even out: heaviest → lightest while the gap is 2+ and the heaviest still has a movable (not yet worked) trip
    stuck = 0
    while True:
        hi = max(ids, key=lambda i: (load[i], -ids.index(i)))
        lo = lightest()
        if load[hi] - load[lo] < 2:
            break
        cands = [t for t in trips if holder[t["trip_id"]] == hi and t["status"] in MOVABLE and not any(m["trip_id"] == t["trip_id"] for m in moves)]
        if not cands:
            stuck = load[hi] - load[lo]
            break
        # hand over the least pressing one first: non-urgent, travelling latest
        cands.sort(key=lambda t: (1 if t.get("urgent") else 0, t.get("depart_date") or "0000"), reverse=True)
        move(cands[0], lo)
    rows = lambda ld: [{"employee_id": i, "name": names.get(i), "active": ld[i]} for i in ids]  # noqa: E731
    note = (f"{len(moves)} trip{'s' if len(moves) != 1 else ''} moved" if moves else "Already balanced — nothing to move") + \
           (f" · {stuck} trip gap remains: the rest are already being worked (options sent / booking) and were left alone" if stuck else "")
    return {"moves": moves, "before": rows(before), "after": rows(load), "stuck": stuck, "note": note}


@router.post("/desk/rebalance")
async def desk_rebalance(request: Request, dry_run: int = 0):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    if not (caps["manage"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the Operations Head, the travel desk or admins can rebalance the desk")
    plan = await _rebalance_plan(s)
    plan["dry_run"] = bool(dry_run)
    if dry_run or not plan["moves"]:
        return plan
    by_to = {}
    for m in plan["moves"]:
        doc = await db[REQ].find_one({"trip_id": m["trip_id"]}, {"_id": 0})
        if not doc or doc.get("status") not in DESK_ACTIVE:
            continue
        doc["desk_handler"] = {**_handler({"employee_id": m["to"]["employee_id"], "name": m["to"]["name"]}, by=actor), "rebalanced": True}
        doc["history"].append(_hist(actor, "desk_assigned", f"{m['to']['name']} · rebalanced" + (f" (from {m['from']['name']})" if m.get("from") else " (was unassigned)")))
        await _save(doc)
        await audit(actor, "desk_rebalanced", doc, f"→ {m['to']['name']}" + (f" (from {m['from']['name']})" if m.get("from") else ""))
        by_to.setdefault(m["to"]["employee_id"], []).append(doc)
    for eid, docs in by_to.items():
        nums = ", ".join(d["number"] for d in docs)
        tn.kick(tn.send_plain(kind="desk_rebalanced", people_rows=await tn.people([eid]), head=f"🧳 {len(docs)} trip{'s' if len(docs) != 1 else ''} moved to your queue",
                              lead=f"{actor.get('name')} spread the desk load — now yours: {nums}. Work them from the desk queue.", wa_text="", html="", s=s, notif_type="travel_desk_assigned",
                              ref_type="travel_request", ref_id=docs[0]["trip_id"], inapp_only=True, log={"number": f"rebalance-{_now()[:10]}", "trip_ids": [d["trip_id"] for d in docs], "employee_id": eid}))
    await check_desk_load(s)
    return plan


# ─────────────────────────────── queue ───────────────────────────────
@router.get("/desk/queue")
async def desk_queue(request: Request, country: Optional[str] = None, include_closed: int = 0):
    actor, s, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can see the queue")
    filt = {"status": {"$in": list(DESK_ACTIVE) + (["bill_submitted", "paid", "cancelled"] if include_closed else [])}}
    if country:
        filt["requester_country"] = country
    rows = []
    async for r in db[REQ].find(filt, {"_id": 0, "history": 0}):
        row = _summary(r, s)
        row["passport_warnings"] = [f"{t['name']}: {t['passport_warning']}" for t in _active_lines(r) if t.get("passport_warning")]
        row["unconfirmed"] = [t["name"] for t in _active_lines(r) if not t.get("confirmed")]
        row["incomplete"] = [t["name"] for t in _active_lines(r) if t.get("missing")]
        row["days_to_travel"] = (_d(r.get("depart_date")) - date.today()).days if _d(r.get("depart_date")) else None
        rows.append(row)
    rows.sort(key=lambda r: (0 if r.get("urgent") else 1, r.get("depart_date") or "9999", r.get("number") or ""))
    counts = {k: sum(1 for r in rows if r["status"] == k) for k in DESK_ACTIVE}
    pending_approval = await db[REQ].count_documents({"status": {"$in": ["pending_line_manager", "pending_operations_head", "pending_reapproval"]}})
    # pt.368 — desk workload: active trips per desk member (handler) so the team can balance the queue
    from routes.travel import _people
    active = [r for r in rows if r["status"] in DESK_ACTIVE]
    members = []
    for p in await _people(list(s.get("travel_desk_ids") or [])):
        mine = [r for r in active if (r.get("desk_handler") or {}).get("employee_id") == p["employee_id"]]
        members.append({"employee_id": p["employee_id"], "name": p.get("name"), "active": len(mine), "urgent": sum(1 for r in mine if r.get("urgent")),
                        "sla_breached": sum(1 for r in mine if (r.get("sla") or {}).get("breached")), "by_status": {k: sum(1 for r in mine if r["status"] == k) for k in DESK_ACTIVE}})
    desk_ids = {m["employee_id"] for m in members}
    unassigned = sum(1 for r in active if (r.get("desk_handler") or {}).get("employee_id") not in desk_ids)
    workload = {"members": members, "unassigned": unassigned, "me": str(actor.get("employee_id") or ""), "can_assign": bool(caps["desk"] or caps["manage"] or caps["admin"]),
                "can_rebalance": bool((caps["manage"] or caps["admin"]) and len(members) >= 2), "alert": (await desk_load(s)).get("alert")}
    return {"queue": rows, "counts": {**counts, "pending_approval": pending_approval, "sla_breached": sum(1 for r in rows if (r.get("sla") or {}).get("breached"))},
            "sla_desk_hours": s["sla_desk_hours"], "option_mode": s["option_mode"], "workload": workload}


# ─────────────────────────────── options ───────────────────────────────
class FlightOptionIn(BaseModel):
    option_id: Optional[str] = None
    airline: str = ""
    flight_numbers: Optional[str] = ""
    depart_at: Optional[str] = ""
    arrive_at: Optional[str] = ""
    return_depart_at: Optional[str] = ""
    return_arrive_at: Optional[str] = ""
    cabin_class: Optional[str] = "economy"
    fare_per_person: Optional[float] = 0
    taxes: Optional[float] = 0
    baggage: Optional[str] = ""
    rules: Optional[str] = ""
    total: Optional[float] = None
    valid_until: Optional[str] = None
    note: Optional[str] = ""
    recommended: Optional[bool] = False
    itinerary: Optional[str] = ""


class HotelOptionIn(BaseModel):
    option_id: Optional[str] = None
    name: str = ""
    address: Optional[str] = ""
    distance: Optional[str] = ""
    room_type: Optional[str] = ""
    rate_per_night: Optional[float] = 0
    nights: Optional[int] = None
    rooms: Optional[int] = None
    taxes: Optional[float] = 0
    total: Optional[float] = None
    valid_until: Optional[str] = None
    note: Optional[str] = ""
    recommended: Optional[bool] = False
    map_link: Optional[str] = ""        # pt.509 — location pin (Google Maps)
    availability: Optional[str] = ""    # pt.509 — rooms available / sold out / on request
    email: Optional[str] = ""           # pt.509 — hotel reservations e-mail (booking request goes here)
    rfq_id: Optional[str] = None        # pt.509 — the hotel enquiry this option came from (its reply link / e-mail thread)
    breakfast: Optional[bool] = False
    cancellation: Optional[str] = ""
    accounts_email: Optional[str] = ""  # pt.510 — the hotel's own accounts / billing e-mail (copied on the booking)


class OptionsIn(BaseModel):
    mode: Optional[str] = None
    flight: List[FlightOptionIn] = []
    hotel: List[HotelOptionIn] = []
    message: Optional[str] = ""


def _valid_until(v, s) -> str:
    d = _parse_date(v)
    if d:
        return d
    from datetime import timedelta
    return (date.today() + timedelta(days=int(s.get("quote_validity_days") or 3))).isoformat()


@router.put("/requests/{trip_id}/options")
async def put_options(trip_id: str, body: OptionsIn, request: Request):
    actor, s, caps = await _ctx(request)
    _desk_only(caps)
    doc = await _get(trip_id, actor, caps, s)
    await apply_options(doc, body, actor, s, caps)
    return await _public(doc, actor, caps, s)


async def apply_options(doc: dict, body: OptionsIn, actor: dict, s: dict, caps: dict) -> dict:
    """Shared by the desk's Options editor and pt.509 hotel replies (auto-sent once every asked hotel answered). Mutates + saves `doc`."""
    from routes import travel_notify as tn
    if doc["status"] not in ("with_travel_desk", "options_sent", "option_selected"):
        raise HTTPException(status_code=400, detail=f"Options can be sent while the request is with the travel desk (now: {STATUSES[doc['status']]})")
    mode = body.mode if body.mode in ("three", "single") else (doc.get("option_mode") or s["option_mode"])
    limit = 1 if mode == "single" else 3
    n = len(_active_lines(doc))
    if len(body.flight) > limit or len(body.hotel) > limit:
        raise HTTPException(status_code=400, detail=f"{'Single-quote' if mode == 'single' else '3-option'} mode allows up to {limit} flight and {limit} hotel option(s)")
    fl, ho = [], []
    for o in body.flight:
        if not o.airline.strip():
            raise HTTPException(status_code=400, detail="Each flight option needs the airline")
        fare, tax = _r2(o.fare_per_person), _r2(o.taxes)
        total = _r2(o.total) if o.total not in (None, 0) else _r2(fare * n + tax)
        fl.append({"option_id": o.option_id or str(uuid.uuid4())[:8], "airline": o.airline.strip()[:80], "flight_numbers": str(o.flight_numbers or "").strip()[:80], "depart_at": str(o.depart_at or "").strip()[:60],
                   "arrive_at": str(o.arrive_at or "").strip()[:60], "return_depart_at": str(o.return_depart_at or "").strip()[:60], "return_arrive_at": str(o.return_arrive_at or "").strip()[:60],
                   "cabin_class": o.cabin_class if o.cabin_class in CABINS else "economy", "fare_per_person": fare, "taxes": tax, "baggage": str(o.baggage or "").strip()[:120],
                   "rules": str(o.rules or "").strip()[:400], "total": total, "valid_until": _valid_until(o.valid_until, s), "note": str(o.note or "").strip()[:300], "recommended": bool(o.recommended),
                   "itinerary": str(o.itinerary or "").strip()[:800]})
    hn = int((doc.get("hotel") or {}).get("nights") or 0)
    for o in body.hotel:
        if not o.name.strip():
            raise HTTPException(status_code=400, detail="Each hotel option needs the hotel name")
        nights = int(o.nights or hn or 1)
        rooms = int(o.rooms or (1 if (doc.get("hotel") or {}).get("sharing_ok") else n) or 1)
        rate, tax = _r2(o.rate_per_night), _r2(o.taxes)
        total = _r2(o.total) if o.total not in (None, 0) else _r2(rate * nights * rooms + tax)
        ho.append({"option_id": o.option_id or str(uuid.uuid4())[:8], "name": o.name.strip()[:120], "address": str(o.address or "").strip()[:240], "distance": str(o.distance or "").strip()[:120],
                   "room_type": str(o.room_type or "").strip()[:60], "rate_per_night": rate, "nights": nights, "rooms": rooms, "taxes": tax, "total": total,
                   "valid_until": _valid_until(o.valid_until, s), "note": str(o.note or "").strip()[:300], "recommended": bool(o.recommended),
                   "map_link": str(o.map_link or "").strip()[:500], "availability": str(o.availability or "").strip()[:80], "email": str(o.email or "").strip()[:120],
                   "rfq_id": o.rfq_id or None, "breakfast": bool(o.breakfast), "cancellation": str(o.cancellation or "").strip()[:200],
                   "accounts_email": str(o.accounts_email or "").strip().lower()[:120]})
    if not fl and not ho:
        raise HTTPException(status_code=400, detail="Add at least one flight or hotel option")
    doc["options"] = {"flight": fl, "hotel": ho, "sent_by": _who(actor), "sent_at": _now(), "message": str(body.message or "").strip()[:500]}
    doc["option_mode"] = mode
    if fl and (doc.get("flight") or {}).get("status") != "booked":
        doc["flight"]["status"] = "options_sent"
    if ho and (doc.get("hotel") or {}).get("status") != "booked":
        doc["hotel"]["status"] = "options_sent"
    doc["selection"] = None
    doc["status"] = "options_sent"
    doc["stage_since"] = _now()
    doc["reminders"] = {k: v for k, v in (doc.get("reminders") or {}).items() if k.startswith("passport")}
    doc["history"].append(_hist(actor, "options_sent", f"{len(fl)} flight · {len(ho)} hotel · {mode}"))
    _auto_handler(doc, actor, caps)
    # pt.376 — single-quote recommendation → one-tap confirm link for the requester (WhatsApp / e-mail); older links for the trip retire
    from routes.travel_quick_confirm import make_confirm_link
    qc = await make_confirm_link(doc) if mode == "single" and s.get("quick_confirm_enabled", True) else None
    doc["quick_confirm"] = {k: v for k, v in qc.items() if k != "link"} if qc else None
    await _save(doc)
    await check_desk_load(s)
    await audit(actor, "options_sent", doc, f"{len(fl)} flight · {len(ho)} hotel" + (" · one-tap confirm link" if qc else ""))
    tn.kick(tn.on_status(doc, actor, s, "options_sent", body.message or "", extra={"confirm_link": qc["link"]} if qc else None))
    from routes.travel_desk_tools import fare_watch_after_options
    tn.kick(fare_watch_after_options(doc, actor, s))
    return doc


class SelectIn(BaseModel):
    flight_option_id: Optional[str] = None
    hotel_option_id: Optional[str] = None
    on_behalf: Optional[bool] = False
    cheapest: Optional[bool] = False
    comment: Optional[str] = ""
    hotel_breakfast: Optional[bool] = None   # pt.510 — requester's choice while picking the hotel
    hotel_requests: Optional[str] = None


def _policy_check(doc: dict, fo: Optional[dict], ho: Optional[dict], s: dict) -> dict:
    """pt.355 — selection rules from the policy engine: block / ops (re-approval) / flag."""
    from helpers import travel_policy
    return travel_policy.evaluate_select(doc, fo, ho, s)


async def apply_selection(doc: dict, fo: Optional[dict], ho: Optional[dict], actor: dict, s: dict, on_behalf: bool = False, comment: str = "", via: Optional[str] = None,
                          hotel_prefs: Optional[dict] = None) -> dict:
    """Shared by the app / portal Select and the pt.376 WhatsApp quick-confirm link: quote validity + policy → selection written, desk / Ops told."""
    from routes import travel_notify as tn
    opts = doc.get("options") or {}
    fls, hos = opts.get("flight") or [], opts.get("hotel") or []
    if fls and not fo and (doc.get("flight") or {}).get("status") != "booked":
        raise HTTPException(status_code=400, detail="Choose a flight option")
    if hos and not ho and (doc.get("hotel") or {}).get("status") != "booked":
        raise HTTPException(status_code=400, detail="Choose a hotel option")
    today = date.today().isoformat()
    for o in (fo, ho):
        if o and o.get("valid_until") and o["valid_until"] < today:
            raise HTTPException(status_code=400, detail=f"That quote expired on {ddmmyyyy(o['valid_until'])} — ask the desk for fresh options")
    total = _r2((fo or {}).get("total")) + _r2((ho or {}).get("total"))
    pol = _policy_check(doc, fo, ho, s)
    if pol["blocked"]:
        raise HTTPException(status_code=400, detail="Travel policy: " + " · ".join(pol["blocked"]))
    reasons = pol["ops"]
    doc["selection"] = {"flight_option_id": (fo or {}).get("option_id"), "hotel_option_id": (ho or {}).get("option_id"), "total": total, "currency": doc.get("currency"),
                        "total_aed": to_aed(total, doc.get("currency"), s), "by": _who(actor), "at": _now(), "on_behalf": on_behalf, "comment": str(comment or "").strip()[:300],
                        "reapproval_reasons": reasons, "policy_flags": pol["flags"], "via": via, "hotel_prefs": hotel_prefs if ho else None}
    doc["status"] = "pending_reapproval" if reasons else "option_selected"
    doc["stage_since"] = _now()
    doc["history"].append(_hist(actor, "option_selected" + ("_on_behalf" if on_behalf else ""), f"{doc['currency']} {total:,.2f}" + (" · via WhatsApp / e-mail link" if via == "quick_confirm" else "") + (f" · re-approval: {'; '.join(reasons)}" if reasons else "") + (f" · flags: {'; '.join(pol['flags'])}" if pol["flags"] else "")
                                + (f" · hotel: {'breakfast wanted' if (hotel_prefs or {}).get('breakfast') else 'room only' if (hotel_prefs or {}).get('breakfast') is False else ''}{' · ' if (hotel_prefs or {}).get('breakfast') is not None and (hotel_prefs or {}).get('requests') else ''}{(hotel_prefs or {}).get('requests') or ''}" if ho and hotel_prefs else "")))
    await _save(doc)
    await audit(actor, "option_selected", doc, f"{doc['currency']} {total:,.2f}{' (on behalf)' if on_behalf else ''}{' · one-tap confirm link' if via == 'quick_confirm' else ''}")
    if reasons:
        tn.kick(tn.on_status(doc, actor, s, "reapproval_needed", "; ".join(reasons)))
    else:
        tn.kick(tn.on_status(doc, actor, s, "selected", comment or ""))
    if on_behalf:
        tn.kick(tn.on_status(doc, actor, s, "selected_on_behalf", comment or ""))
    return doc


@router.post("/requests/{trip_id}/select")
async def select_option(trip_id: str, body: SelectIn, request: Request):
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    c = _can(doc, actor, caps, s)
    if not c["select"]:
        raise HTTPException(status_code=403, detail="Options can be selected by the requester (or the travel desk on their behalf) once options are sent")
    on_behalf = bool(body.on_behalf or body.cheapest) and (caps["desk"] or caps["admin"])
    opts = doc.get("options") or {}
    fls, hos = opts.get("flight") or [], opts.get("hotel") or []
    if on_behalf and body.cheapest:
        fo = min(fls, key=lambda o: o["total"]) if fls else None
        ho = min(hos, key=lambda o: o["total"]) if hos else None
    else:
        fo = next((o for o in fls if o["option_id"] == body.flight_option_id), None) if body.flight_option_id else None
        ho = next((o for o in hos if o["option_id"] == body.hotel_option_id), None) if body.hotel_option_id else None
    prefs = {"breakfast": body.hotel_breakfast, "requests": str(body.hotel_requests or "").strip()[:300]} if ho and (body.hotel_breakfast is not None or (body.hotel_requests or "").strip()) else None
    await apply_selection(doc, fo, ho, actor, s, on_behalf=on_behalf, comment=body.comment or "", hotel_prefs=prefs)
    return await _public(doc, actor, caps, s)


class NoteIn(BaseModel):
    comment: Optional[str] = ""


@router.post("/requests/{trip_id}/request-alternatives")
async def request_alternatives(trip_id: str, body: NoteIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["request_alternatives"]:
        raise HTTPException(status_code=403, detail="Only the requester can ask for alternatives")
    if len((body.comment or "").strip()) < 3:
        raise HTTPException(status_code=400, detail="Tell the desk what you need instead")
    doc["status"] = "with_travel_desk"
    doc["selection"] = None
    doc["alternatives_requested"] = {"by": _who(actor), "at": _now(), "comment": body.comment.strip()[:500]}
    doc["stage_since"] = _now()
    doc["history"].append(_hist(actor, "alternatives_requested", body.comment))
    await _save(doc)
    await audit(actor, "alternatives_requested", doc, body.comment)
    tn.kick(tn.on_status(doc, actor, s, "alternatives_requested", body.comment))
    return await _public(doc, actor, caps, s)


# ─────────────────────────────── booking ───────────────────────────────
class TicketIn(BaseModel):
    employee_id: str
    ticket_no: Optional[str] = ""
    cost: Optional[float] = 0


class FlightBookIn(BaseModel):
    pnr: Optional[str] = ""
    airline: Optional[str] = ""
    cost: Optional[float] = None
    tickets: List[TicketIn] = []


class HotelBookIn(BaseModel):
    confirmation_no: Optional[str] = ""
    name: Optional[str] = ""
    cost: Optional[float] = None


class BookIn(BaseModel):
    flight: Optional[FlightBookIn] = None
    hotel: Optional[HotelBookIn] = None
    other_cost: Optional[float] = None
    other_note: Optional[str] = ""
    note: Optional[str] = ""


@router.post("/requests/{trip_id}/book")
async def book(trip_id: str, body: BookIn, request: Request):
    actor, s, caps = await _ctx(request)
    _desk_only(caps)
    doc = await _get(trip_id, actor, caps, s)
    await apply_booking(doc, body, actor, s, caps)
    return await _public(doc, actor, caps, s)


async def apply_booking(doc: dict, body: BookIn, actor: dict, s: dict, caps: dict, source: str = "") -> dict:
    """pt.427 — shared by the desk's Book form and the agency e-ticket capture (auto-book / one-tap confirm). Mutates + saves `doc`."""
    from routes import travel_notify as tn
    hotel_mode = doc.get("travel_mode") == "hotel"
    direct = (doc.get("hotel_booking") or {}).get("payment_mode") in ("bill_after", "pay_at_checkin")   # pt.510 — no Accounts payment before the stay
    if doc["status"] not in ((("payment_sent", "booked") + (("hotel_requested",) if direct else ())) if hotel_mode else ("option_selected", "booked", "with_travel_desk", "options_sent")):
        raise HTTPException(status_code=400, detail=f"{'A hotel booking is confirmed after Accounts pay the hotel' if hotel_mode else 'Booking is recorded after an option is selected'} (now: {STATUSES[doc['status']]})")
    if doc["status"] == "pending_reapproval":
        raise HTTPException(status_code=400, detail="Wait for the Operations Head to re-approve the selection")
    incomplete = [t["name"] for t in _active_lines(doc) if t.get("missing")]
    if incomplete and body.flight:
        raise HTTPException(status_code=400, detail=f"Passport details incomplete for {', '.join(incomplete)} — complete them (or ask the traveler to confirm) before ticketing")
    bk = doc.get("booking") or {"by": _who(actor), "at": _now()}
    sel = doc.get("selection") or {}
    fo = next((o for o in (doc.get("options") or {}).get("flight", []) if o.get("option_id") == sel.get("flight_option_id")), None) or {}
    ho = next((o for o in (doc.get("options") or {}).get("hotel", []) if o.get("option_id") == sel.get("hotel_option_id")), None) or {}
    if body.flight is not None:
        f = body.flight
        if not (f.pnr or "").strip():
            raise HTTPException(status_code=400, detail="PNR is required for the flight booking")
        ids = {t["employee_id"] for t in _active_lines(doc)}
        per = {t.employee_id: t for t in f.tickets if t.employee_id in ids}
        for t in _active_lines(doc):
            tk = per.get(t["employee_id"])
            t["ticket"] = {"pnr": f.pnr.strip().upper()[:20], "ticket_no": str((tk.ticket_no if tk else "") or "").strip()[:40], "cost": _r2(tk.cost) if tk and tk.cost else None}
        cost = _r2(f.cost) if f.cost is not None else (_r2(sum(_r2(t.cost) for t in f.tickets)) or _r2(fo.get("total")))
        bk["flight"] = {"pnr": f.pnr.strip().upper()[:20], "airline": (f.airline or fo.get("airline") or "").strip()[:80], "cost": cost, "at": _now(), "by": _who(actor)}
        doc["flight"]["status"] = "booked"
    if body.hotel is not None:
        h = body.hotel
        if not (h.confirmation_no or "").strip():
            raise HTTPException(status_code=400, detail="Hotel confirmation number is required")
        bk["hotel"] = {"confirmation_no": h.confirmation_no.strip()[:40], "name": (h.name or ho.get("name") or "").strip()[:120], "cost": _r2(h.cost) if h.cost is not None else _r2(ho.get("total")), "at": _now(), "by": _who(actor)}
        doc["hotel"]["status"] = "booked"
    if body.other_cost is not None:
        bk["other"] = {"cost": _r2(body.other_cost), "note": str(body.other_note or "").strip()[:200]}
    bk["actual_total"] = _r2(_r2((bk.get("flight") or {}).get("cost")) + _r2((bk.get("hotel") or {}).get("cost")) + _r2((bk.get("other") or {}).get("cost")))
    bk["actual_total_aed"] = to_aed(bk["actual_total"], doc.get("currency"), s)
    bk["note"] = str(body.note or "").strip()[:500]
    doc["booking"] = bk
    parts_done = all((doc.get(p) or {}).get("status") in ("booked", "not_required") for p in ("flight", "hotel"))
    was = doc["status"]
    if parts_done:
        # pt.509 — a hotel booking already paid by Accounts closes on the hotel's confirmation
        doc["status"] = "paid" if hotel_mode and (doc.get("bill") or {}).get("status") == "paid" else "booked"
        doc["stage_since"] = _now()
        if doc["status"] == "paid":
            doc["paid_at"] = doc.get("paid_at") or _now()
    doc["history"].append(_hist(actor, "booked", " · ".join(x for x in [f"flight PNR {bk['flight']['pnr']}" if body.flight else "", f"hotel {bk['hotel']['confirmation_no']}" if body.hotel else "", source] if x)))
    _auto_handler(doc, actor, caps)
    await _save(doc)
    await check_desk_load(s)
    await audit(actor, "booked", doc, f"{doc['currency']} {bk['actual_total']:,.2f}" + (f" · {source}" if source else ""))
    if parts_done and was not in ("booked", "paid"):
        tn.kick(tn.on_status(doc, actor, s, "booked", body.note or ""))
        if hotel_mode:
            from routes.travel_hotel import tell_accounts_booked
            tn.kick(tell_accounts_booked(doc, s))
    return doc


@router.get("/requests/{trip_id}/itinerary")
async def itinerary(trip_id: str, request: Request):
    from routes.travel import itinerary_text
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    return Response(content=itinerary_text(doc, s), media_type="text/plain; charset=utf-8")


# ─────────────────────────────── changes / cancellation ───────────────────────────────
class ChangeIn(BaseModel):
    type: str = "other"
    note: str = ""
    penalty: Optional[float] = 0
    refund: Optional[float] = 0
    traveler: Optional[str] = None  # not `employee_id` — the identity guard would block the desk acting for a colleague


CHANGE_TYPES = {"date_change": "Date change", "name_correction": "Name correction", "cancellation": "Cancellation", "other": "Other"}


@router.post("/requests/{trip_id}/changes")
async def add_change(trip_id: str, body: ChangeIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    c = _can(doc, actor, caps, s)
    desk = caps["desk"] or caps["admin"]
    if not (c["changes"] or c["raise_change"] or (desk and c["cancel"])):
        raise HTTPException(status_code=403, detail="Changes are recorded by the travel desk (travelers can raise one after booking)")
    if body.type not in CHANGE_TYPES:
        raise HTTPException(status_code=400, detail="Unknown change type")
    if len((body.note or "").strip()) < 3:
        raise HTTPException(status_code=400, detail="Describe the change")
    ch = {"change_id": str(uuid.uuid4())[:8], "type": body.type, "label": CHANGE_TYPES[body.type], "note": body.note.strip()[:500], "by": _who(actor), "at": _now(),
          "penalty": _r2(body.penalty) if desk else 0.0, "refund": _r2(body.refund) if desk else 0.0, "currency": doc.get("currency"), "employee_id": body.traveler,
          "status": "recorded" if desk else "requested"}
    doc.setdefault("changes", []).append(ch)
    if body.type == "cancellation" and desk and doc["status"] in DESK_ACTIVE:
        doc["status"] = "cancelled"
        doc["cancelled"] = {"by": _who(actor), "at": _now(), "reason": ch["note"], "penalty": ch["penalty"], "refund": ch["refund"]}
        doc["stage_since"] = _now()
        doc["history"].append(_hist(actor, "cancelled", ch["note"]))
        await _save(doc)
        await audit(actor, "cancelled", doc, ch["note"])
        tn.kick(tn.on_status(doc, actor, s, "cancelled", ch["note"]))
        return await _public(doc, actor, caps, s)
    doc["history"].append(_hist(actor, "change_" + ("recorded" if desk else "requested"), f"{ch['label']} · {ch['note']}"))
    await _save(doc)
    await audit(actor, "change", doc, f"{ch['label']} · {ch['note']}")
    tn.kick(tn.on_status(doc, actor, s, "change", f"{ch['label']}: {ch['note']}"))
    return await _public(doc, actor, caps, s)


# ─────────────────────────────── files ───────────────────────────────
async def _store(path_prefix: str, file: UploadFile) -> tuple:
    ext = (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in FILE_EXT:  # pt.509 — phones often send names without (or with an odd) extension → trust the content type
        ext = MIME_EXT.get((file.content_type or "").split(";")[0].strip().lower(), ext)
    if ext not in FILE_EXT:
        raise HTTPException(status_code=400, detail="Allowed: PDF, photo (JPG / PNG / WEBP / HEIC), e-mail (.eml / .msg), Word, Excel or text file")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > FILE_MAX_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {FILE_MAX_MB} MB")
    file_id = str(uuid.uuid4())
    ctype = file.content_type if file.content_type and file.content_type != "application/octet-stream" else (mimetypes.guess_type(f"file.{ext}")[0] or "application/octet-stream")
    path = f"{object_storage.APP_NAME}/travel/{path_prefix}/{file_id}.{ext}"
    stored = await run_in_threadpool(object_storage.put_object, path, data, ctype)
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable right now — please try again shortly")
    name = file.filename or f"file.{ext}"
    name = name if name.lower().endswith(f".{ext}") or (ext == "jpg" and name.lower().endswith(".jpeg")) else f"{name}.{ext}"
    return {"file_id": file_id, "name": name[-140:], "size": len(data), "content_type": ctype, "storage_path": stored.get("path") or path, "at": _now(), "deleted": False}, data


@router.post("/profile/files")
async def upload_profile_file(request: Request, file: UploadFile = File(...), kind: str = "passport", traveler: Optional[str] = None):
    """Passport / visa / ID copy on the traveler profile (self, or the desk / admin for someone). `traveler` (not `employee_id`) so the
    identity guard lets the desk act for a colleague."""
    from routes.travel import PROFILES, _load_profile, _save_profile
    actor, s, caps = await _ctx(request)
    eid = str(traveler or actor["employee_id"])
    if eid != str(actor["employee_id"]) and not caps["pii"]:
        raise HTTPException(status_code=403, detail="Only the traveler, the travel desk or admins can attach identity documents")
    if kind not in PII_KINDS:
        raise HTTPException(status_code=400, detail="kind must be passport, visa or id")
    doc, _ = await _store(f"profiles/{eid}", file)
    doc.update({"trip_id": None, "employee_id": eid, "kind": kind, "uploaded_by": _who(actor)})
    await db[FILES].insert_one(doc)
    enc, _src = await _load_profile(eid)
    enc[f"{kind}_file_id"] = doc["file_id"]
    await _save_profile(eid, enc, actor)
    return _file_pub({k: v for k, v in doc.items() if k != "_id"})


@router.post("/requests/{trip_id}/files")
async def upload_trip_file(trip_id: str, request: Request, file: UploadFile = File(...), kind: str = "attachment", traveler: Optional[str] = None, note: Optional[str] = None):
    """Trip documents: requester attachments (invitation, agenda…); desk e-tickets (per traveler), hotel voucher (shared), vendor invoice.
    `traveler` = the employee the document belongs to (query key deliberately not `employee_id` — see session_auth identity guard)."""
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    employee_id = traveler
    doc = await _get(trip_id, actor, caps, s)
    c = _can(doc, actor, caps, s)
    if kind not in FILE_KINDS:
        raise HTTPException(status_code=400, detail="Unknown document kind")
    desk = caps["desk"] or caps["admin"]
    if kind in DESK_KINDS and not (desk and c["upload_docs"]):
        raise HTTPException(status_code=403, detail="Only the travel desk uploads tickets, vouchers and vendor invoices")
    if kind == "attachment" and not c["attach"]:
        raise HTTPException(status_code=403, detail="Only the requester or the travel desk can attach files here")
    if kind in PII_KINDS and not (caps["pii"] or employee_id == str(actor["employee_id"])):
        raise HTTPException(status_code=403, detail="Only the traveler or the travel desk can attach identity copies")
    if kind in ("eticket",) + PII_KINDS and not employee_id:
        raise HTTPException(status_code=400, detail="Pick the traveler this document belongs to")
    if employee_id and employee_id not in {t["employee_id"] for t in _active_lines(doc)}:
        raise HTTPException(status_code=400, detail="That person is not a traveler on this trip")
    fdoc, _ = await _store(f"trips/{doc['trip_id']}", file)
    fdoc.update({"trip_id": doc["trip_id"], "employee_id": employee_id, "kind": kind, "label": FILE_KINDS[kind], "uploaded_by": _who(actor), "note": str(note or "").strip()[:200]})
    await db[FILES].insert_one(fdoc)
    if kind == "vendor_invoice" and doc.get("bill"):
        doc["bill"]["vendor_invoice_file_id"] = fdoc["file_id"]
    doc["history"].append(_hist(actor, "file_added", f"{FILE_KINDS[kind]} · {fdoc['name']}" + (f" · {employee_id}" if employee_id else "")))
    await _save(doc)
    await audit(actor, "file_added", doc, f"{FILE_KINDS[kind]} · {fdoc['name']}")
    if kind == "eticket":
        tn.kick(tn.on_documents(doc, kind, [employee_id], actor, s, fdoc["name"]))
    elif kind == "voucher":
        tn.kick(tn.on_documents(doc, kind, [t["employee_id"] for t in _active_lines(doc)], actor, s, fdoc["name"]))
    return await _public(doc, actor, caps, s)


@router.get("/files/{file_id}")
async def get_file(file_id: str, request: Request, download: int = 0):
    actor, s, caps = await _ctx(request)
    f = await db[FILES].find_one({"file_id": file_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    eid = str(actor["employee_id"])
    if f.get("trip_id"):
        doc = await _get(f["trip_id"], actor, caps, s)
        if f.get("kind") in PII_KINDS and not (caps["pii"] or f.get("employee_id") == eid):
            raise HTTPException(status_code=403, detail="Identity documents are visible to the traveler and the travel desk only")
        if f.get("kind") == "eticket" and not (caps["view_all"] or f.get("employee_id") == eid or doc["requested_by"]["employee_id"] == eid):
            raise HTTPException(status_code=403, detail="This e-ticket belongs to another traveler")
        if f.get("kind") == "vendor_invoice" and not (caps["view_all"] or doc["requested_by"]["employee_id"] == eid):
            raise HTTPException(status_code=403, detail="Vendor invoices are visible to the travel desk and Accounts")
        if f.get("kind") == "quote" and not caps["view_all"]:
            raise HTTPException(status_code=403, detail="Agency quotes are visible to the travel desk only")
    elif not (caps["pii"] or f.get("employee_id") == eid):
        raise HTTPException(status_code=403, detail="Identity documents are visible to the traveler and the travel desk only")
    res = await run_in_threadpool(object_storage.get_object, f["storage_path"])
    if not res:
        raise HTTPException(status_code=404, detail="File is not available in storage")
    content, ctype = res
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", f.get("name") or "file")
    return Response(content=content, media_type=f.get("content_type") or ctype, headers={"Content-Disposition": f'{"attachment" if download else "inline"}; filename="{safe}"', "Cache-Control": "private, max-age=600"})


@router.delete("/files/{file_id}")
async def delete_file(file_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    f = await db[FILES].find_one({"file_id": file_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    eid = str(actor["employee_id"])
    if not (caps["desk"] or caps["admin"] or (f.get("uploaded_by") or {}).get("employee_id") == eid):
        raise HTTPException(status_code=403, detail="Only the uploader or the travel desk can remove a file")
    await db[FILES].update_one({"file_id": file_id}, {"$set": {"deleted": True, "deleted_at": _now(), "deleted_by": _who(actor)}})
    if f.get("trip_id"):
        await db[REQ].update_one({"trip_id": f["trip_id"]}, {"$push": {"history": _hist(actor, "file_removed", f.get("name") or "")}})
    return {"ok": True}


# ─────────────────────────────── bill → Accounts ───────────────────────────────
class SplitIn(BaseModel):
    employee_id: str
    amount: float


class BillIn(BaseModel):
    vendor_name: str = ""
    vendor_invoice_no: Optional[str] = ""
    invoice_date: Optional[str] = None
    currency: Optional[str] = None
    flight_cost: Optional[float] = None
    hotel_cost: Optional[float] = None
    other_cost: Optional[float] = None
    other_note: Optional[str] = ""
    tax_type: Optional[str] = "none"
    tax_amount: Optional[float] = 0
    split: Optional[List[SplitIn]] = None
    note: Optional[str] = ""


@router.post("/requests/{trip_id}/bill")
async def submit_bill(trip_id: str, body: BillIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    _desk_only(caps)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["submit_bill"]:
        raise HTTPException(status_code=400, detail=f"The bill is submitted after booking (now: {STATUSES[doc['status']]})")
    if not body.vendor_name.strip():
        raise HTTPException(status_code=400, detail="Vendor / agency name is required")
    bk = doc.get("booking") or {}
    cur = _norm_cur(body.currency or doc.get("currency"))
    flight = _r2(body.flight_cost) if body.flight_cost is not None else _r2((bk.get("flight") or {}).get("cost"))
    hotel = _r2(body.hotel_cost) if body.hotel_cost is not None else _r2((bk.get("hotel") or {}).get("cost"))
    other = _r2(body.other_cost) if body.other_cost is not None else _r2((bk.get("other") or {}).get("cost"))
    penalties = _r2(sum(_r2(c.get("penalty")) - _r2(c.get("refund")) for c in doc.get("changes") or []))
    tax_type = body.tax_type if body.tax_type in ("VAT", "GST", "none") else "none"
    tax = _r2(body.tax_amount) if tax_type != "none" else 0.0
    total = _r2(flight + hotel + other + penalties + tax)
    if total <= 0:
        raise HTTPException(status_code=400, detail="The bill total must be above zero")
    lines = _active_lines(doc)
    if body.split:
        ids = {t["employee_id"] for t in lines}
        split = [{"employee_id": x.employee_id, "name": next((t["name"] for t in lines if t["employee_id"] == x.employee_id), x.employee_id), "amount": _r2(x.amount)} for x in body.split if x.employee_id in ids]
        if abs(sum(x["amount"] for x in split) - total) > 0.05:
            raise HTTPException(status_code=400, detail=f"The cost split ({sum(x['amount'] for x in split):,.2f}) must add up to the total ({total:,.2f})")
    else:
        n = max(1, len(lines))
        each = round(total / n, 2)
        split = [{"employee_id": t["employee_id"], "name": t["name"], "department": t.get("department"), "amount": each} for t in lines]
        if split:
            split[-1]["amount"] = _r2(total - each * (n - 1))
    prev = doc.get("bill") or {}
    bill = {"bill_no": prev.get("bill_no") or await next_number("TB"), "vendor_name": body.vendor_name.strip()[:120], "vendor_invoice_no": str(body.vendor_invoice_no or "").strip()[:60],
            "invoice_date": _parse_date(body.invoice_date), "currency": cur, "flight_cost": flight, "hotel_cost": hotel, "other_cost": other, "other_note": str(body.other_note or "").strip()[:200],
            "penalties": penalties, "tax_type": tax_type, "tax_amount": tax, "total": total, "fx_rate_text": fx_rate_text(cur, s), "fx_per_aed": 1.0 if cur == "AED" else float((s.get("fx_per_aed") or {}).get(cur) or 0),
            "total_aed": to_aed(total, cur, s), "split": split, "note": str(body.note or "").strip()[:500], "submitted_by": _who(actor), "submitted_at": _now(), "status": "submitted",
            "vendor_invoice_file_id": prev.get("vendor_invoice_file_id") or next((f["file_id"] for f in await db[FILES].find({"trip_id": doc["trip_id"], "kind": "vendor_invoice", "deleted": {"$ne": True}}, {"_id": 0, "file_id": 1}).sort("at", -1).to_list(1)), None),
            "booked_total": _r2(bk.get("actual_total")), "variance": _r2(total - _r2(bk.get("actual_total")) - tax - penalties), "resubmitted": bool(prev), "accounts": None,
            "advance_total": _r2(doc.get("advance_total")), "per_diem_total": _r2(doc.get("per_diem_total"))}
    doc["bill"] = bill
    doc["status"] = "bill_submitted"
    doc["stage_since"] = _now()
    doc["history"].append(_hist(actor, "bill_submitted", f"{bill['bill_no']} · {cur} {total:,.2f} · {bill['vendor_name']}"))
    await _save(doc)
    await audit(actor, "bill_submitted", doc, f"{bill['bill_no']} · {cur} {total:,.2f}")
    tn.kick(tn.on_status(doc, actor, s, "bill_submitted", body.note or ""))
    return await _public(doc, actor, caps, s)


class BillDecideIn(BaseModel):
    action: str
    comment: Optional[str] = ""
    payment_ref: Optional[str] = ""
    paid_on: Optional[str] = None


@router.post("/requests/{trip_id}/bill/decide")
async def decide_bill(trip_id: str, body: BillDecideIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not _can(doc, actor, caps, s)["accounts_decide"]:
        raise HTTPException(status_code=403, detail="Only Accounts can clear or return a submitted bill")
    if body.action not in ("paid", "return"):
        raise HTTPException(status_code=400, detail="action must be 'paid' or 'return'")
    bill = doc["bill"]
    rec = {"by": _who(actor), "at": _now(), "action": body.action, "comment": str(body.comment or "").strip()[:500]}
    if body.action == "paid":
        if not (body.payment_ref or "").strip():
            raise HTTPException(status_code=400, detail="Payment reference is required")
        bill.update({"status": "paid", "accounts": {**rec, "payment_ref": body.payment_ref.strip()[:80], "paid_on": _parse_date(body.paid_on) or date.today().isoformat()}})
        doc["status"] = "paid"
        doc["paid_at"] = _now()
        doc["history"].append(_hist(actor, "bill_paid", f"{bill['bill_no']} · ref {body.payment_ref}"))
        ev = "bill_paid"
    else:
        if len(rec["comment"]) < 3:
            raise HTTPException(status_code=400, detail="Tell the travel desk what to correct")
        bill.update({"status": "returned", "accounts": rec})
        doc["status"] = "cancelled" if doc.get("cancelled") else "booked"
        doc["history"].append(_hist(actor, "bill_returned", rec["comment"]))
        ev = "bill_returned"
    doc["stage_since"] = _now()
    await _save(doc)
    await audit(actor, ev, doc, rec["comment"] or body.payment_ref or "")
    tn.kick(tn.on_status(doc, actor, s, ev, rec["comment"]))
    return await _public(doc, actor, caps, s)


@router.get("/accounts/queue")
async def accounts_queue(request: Request, status: str = "all", limit: int = 300):
    actor, s, caps = await _ctx(request)
    if not (caps["accounts"] or caps["admin"] or caps["desk"] or caps["ops_head"]):
        raise HTTPException(status_code=403, detail="Only Accounts, the travel desk or admins can see travel bills")
    filt = {"bill": {"$ne": None}}
    if status == "unpaid":
        filt["status"] = "bill_submitted"
    elif status == "paid":
        filt["status"] = "paid"
    elif status == "returned":
        filt["bill.status"] = "returned"
    rows = []
    async for r in db[REQ].find(filt, {"_id": 0, "history": 0}).sort("bill.submitted_at", -1).limit(max(1, min(limit, 1000))):
        b = r["bill"]
        rows.append({**_summary(r, s), "bill": {k: b.get(k) for k in ("bill_no", "vendor_name", "vendor_invoice_no", "invoice_date", "currency", "total", "total_aed", "status", "submitted_at", "submitted_by", "accounts", "variance", "tax_type", "tax_amount")},
                     "age_days": round((datetime.now(timezone.utc) - datetime.fromisoformat(b["submitted_at"])).total_seconds() / 86400, 1) if r["status"] == "bill_submitted" else None,
                     "approvals": [a for a in r.get("approvals") or [] if a.get("action") == "approve"]})
    totals = {}
    for r in rows:
        if r["status"] == "bill_submitted":
            totals[r["bill"]["currency"]] = _r2(totals.get(r["bill"]["currency"], 0) + _r2(r["bill"]["total"]))
    hotels = []  # pt.509 — hotel-only bookings the hotel confirmed: Accounts pay them straight from the request
    async for r in db[REQ].find({"status": "hotel_confirmed"}, {"_id": 0, "history": 0}).sort("stage_since", 1).limit(200):
        hb = r.get("hotel_booking") or {}
        c = hb.get("confirm") or {}
        hotels.append({**_summary(r, s), "hotel": (hb.get("hotel") or {}).get("name"), "amount": c.get("amount"), "currency": r.get("currency"), "pay_by": c.get("pay_by"), "confirmed_at": c.get("at")})
    return {"bills": rows, "hotels_to_pay": hotels, "unpaid_count": sum(1 for r in rows if r["status"] == "bill_submitted"), "unpaid_totals": totals,
            "unpaid_total_aed": _r2(sum(_r2(r["bill"]["total_aed"]) for r in rows if r["status"] == "bill_submitted")), "fx_text": {c: fx_rate_text(c, s) for c in CURRENCIES}}


@router.get("/accounts/export.xlsx")
async def export_bills(request: Request, status: str = "all"):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    actor, s, caps = await _ctx(request)
    if not (caps["accounts"] or caps["admin"] or caps["desk"] or caps["ops_head"]):
        raise HTTPException(status_code=403, detail="Only Accounts, the travel desk or admins can export travel bills")
    data = await accounts_queue(request, status=status, limit=1000)
    wb = Workbook()
    ws = wb.active
    ws.title = "Travel bills"
    cols = ["Bill no", "Trip", "Status", "Travelers", "Employee IDs", "Departments", "Route", "Depart", "Return", "Reason", "Cost center", "Project", "Line manager approval", "Operations Head approval",
            "Flight", "Hotel", "Other", "Penalties", "Tax type", "Tax", "Total", "Currency", "FX", "Total (AED)", "Vendor", "Vendor invoice no", "Invoice date", "Submitted by", "Submitted on", "Payment ref", "Paid on", "Accounts comment"]
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1D4ED8")
        c.alignment = Alignment(vertical="center")
    for r in data["bills"]:
        full = await db[REQ].find_one({"trip_id": r["trip_id"]}, {"_id": 0, "travelers": 1, "approvals": 1, "bill": 1, "cost_center": 1, "project": 1, "reason_label": 1, "reason": 1})
        b = full.get("bill") or {}
        lines = [t for t in full.get("travelers") or [] if t.get("status") != "removed"]
        lm = [a for a in full.get("approvals") or [] if a.get("stage") == "line_manager" and a.get("action") == "approve"]
        ops = [a for a in full.get("approvals") or [] if a.get("stage") in ("operations_head", "reapproval") and a.get("action") == "approve"]
        acc = b.get("accounts") or {}
        ws.append([b.get("bill_no"), r["number"], STATUSES.get(r["status"], r["status"]), ", ".join(t["name"] for t in lines), ", ".join(t["employee_id"] for t in lines), ", ".join(sorted({t.get("department") or "" for t in lines} - {""})),
                   r.get("route") or f"{r['from_city']} → {r['to_city']}", ddmmyyyy(r.get("depart_date")), ddmmyyyy(r.get("return_date")), f"{full.get('reason_label') or ''} — {full.get('reason') or ''}", full.get("cost_center") or "", full.get("project") or "",
                   "; ".join(f"{a['by']['name']} {ddmmyyyy(a['at'])}" for a in lm) or "—", "; ".join(f"{a['by']['name']} {ddmmyyyy(a['at'])}" for a in ops) or "—",
                   b.get("flight_cost"), b.get("hotel_cost"), b.get("other_cost"), b.get("penalties"), b.get("tax_type"), b.get("tax_amount"), b.get("total"), b.get("currency"), b.get("fx_rate_text"), b.get("total_aed"),
                   b.get("vendor_name"), b.get("vendor_invoice_no"), ddmmyyyy(b.get("invoice_date")), (b.get("submitted_by") or {}).get("name"), ddmmyyyy(b.get("submitted_at")), acc.get("payment_ref") or "", ddmmyyyy(acc.get("paid_on")), acc.get("comment") or ""])
    for i, w in enumerate([14, 14, 18, 30, 16, 22, 26, 12, 12, 40, 14, 16, 28, 28, 12, 12, 10, 10, 8, 10, 14, 8, 18, 14, 22, 16, 12, 20, 12, 16, 12, 30], start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for idx in (15, 16, 17, 18, 20, 21, 24):
            row[idx - 1].number_format = "#,##0.00"
    ws.freeze_panes = "C2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"Travel_Bills_{status}_{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.post("/reminders/run")
async def reminders_run(request: Request, dry_run: int = 0):
    from routes.travel_notify import run_travel_reminders
    actor, s, caps = await _ctx(request)
    if not caps["manage"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head or admins can run the reminders")
    return await run_travel_reminders(force=True, dry_run=bool(dry_run))


@router.post("/approver-digest/run")
async def approver_digest_run(request: Request, dry_run: int = 0):
    """pt.364 — preview (dry_run=1) or send now the 09:00 approver digest (one message per approver with every line waiting on them)."""
    from routes.travel_notify import run_approver_digest
    actor, s, caps = await _ctx(request)
    if not caps["manage"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head or admins can run the approver digest")
    return await run_approver_digest(force=True, dry_run=bool(dry_run))


@router.get("/notify-log")
async def notify_log(request: Request, trip_id: Optional[str] = None, limit: int = 100):
    from routes.travel_notify import NOTIFY_LOG
    actor, s, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can read the notification log")
    filt = {"trip_id": trip_id} if trip_id else {}
    return {"log": await db[NOTIFY_LOG].find(filt, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 500)))}


# ─────────────────────────────── pt.355 — traveler trip pack (PDF) ───────────────────────────────
PACK_STATUSES = ("booked", "bill_submitted", "paid", "cancelled")


@router.get("/requests/{trip_id}/trip-pack.pdf")
async def trip_pack(trip_id: str, request: Request):
    """Cover · itinerary · hotel · travelers (masked passports) · contacts + every e-ticket / voucher / attachment merged behind.
    A traveler gets only their own e-ticket; requester, desk, Ops Head, Accounts and admins get everyone's."""
    from helpers import travel_pack
    from routes.travel import _dec_profile, _people
    from routes.procurement_po_docs import DEFAULT_LOGO
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    if not doc.get("booking"):
        raise HTTPException(status_code=400, detail="The trip pack is available once the travel desk records the booking")
    eid = str(actor["employee_id"])
    reveal_all = caps["view_all"] or eid == doc["requested_by"]["employee_id"]
    lines = [{**t, "profile": _dec_profile(t.get("profile") or {})} for t in _active_lines(doc)]
    doc = {**doc, "status_label": STATUSES.get(doc.get("status"), doc.get("status")), "desk_people": await _people(s["travel_desk_ids"])}
    logo = None
    try:
        with open(DEFAULT_LOGO, "rb") as fh:
            logo = fh.read()
    except OSError:
        pass
    cover = travel_pack.build_cover(doc, s, lines, eid, reveal_all, ddmmyyyy, logo)
    files = await db[FILES].find({"trip_id": doc["trip_id"], "deleted": {"$ne": True}, "kind": {"$in": ["eticket", "voucher", "attachment", "other"]}}, {"_id": 0}).sort("at", 1).to_list(100)
    order = {"eticket": 0, "voucher": 1, "attachment": 2, "other": 3}
    files.sort(key=lambda f: (order.get(f.get("kind"), 9), f.get("at") or ""))
    attachments = []
    for f in files:
        if f.get("kind") == "eticket" and not (reveal_all or f.get("employee_id") == eid):
            continue
        res = await run_in_threadpool(object_storage.get_object, f["storage_path"])
        if not res:
            continue
        content, ctype = res
        owner = next((t["name"] for t in lines if t["employee_id"] == f.get("employee_id")), "")
        attachments.append((f"{FILE_KINDS.get(f.get('kind'), 'Document')}{' · ' + owner if owner else ''} · {f.get('name')}", f.get("content_type") or ctype, content))
    pdf = await run_in_threadpool(travel_pack.merge_pack, cover, attachments)
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"history": _hist(actor, "trip_pack", f"{len(attachments)} attachment(s)")}})
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", f"Trip_pack_{doc.get('number')}.pdf")
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{safe}"', "Cache-Control": "private, no-store"})
