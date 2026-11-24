"""pt.334 — Spare device check: on a hardware / device-request ticket IT sees the IT Assets that are in stock for that device
type (same store first), hands one over straight from the ticket (→ awaiting receipt, ticket 'ready for collection', decision
'Reuse spare') or registers a spare on the spot and hands it over in one go."""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from routes import assets as A

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tickets", tags=["Tickets"])

KIND_TYPE = {"laptop": "laptop", "mobile": "mobile", "sim": "sim", "tablet": "tablet", "printer": "printer", "pos": "pos"}
ACTIVE = ("open", "approved", "assigned", "in_progress", "escalated", "waiting_user")
UAE = 4
RESERVE_DAYS = 7  # pt.339 — a spare set aside for a ticket is released after this if never handed over


class HandoverIn(BaseModel):
    note: Optional[str] = ""


class RegisterIn(BaseModel):
    type: str
    brand: Optional[str] = ""
    model: Optional[str] = ""
    serial: Optional[str] = ""
    imei: Optional[str] = ""
    branch: Optional[str] = ""
    condition: Optional[str] = "good"
    note: Optional[str] = ""
    hand_over: Optional[bool] = True


def device_type(ticket: dict) -> Optional[str]:
    kind = str(ticket.get("device_kind") or "").lower()
    if kind == "software":   # pt.584 — licences / subscriptions have no spare to hand over
        return None
    if kind in KIND_TYPE:
        return KIND_TYPE[kind]
    t = A.detect_type(" ".join(str(ticket.get(k) or "") for k in ("device_name", "title", "description")))
    return None if t == "other" else t


def _ddmm(iso) -> str:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).strftime("%d/%m/%Y") if iso else ""
    except ValueError:
        return str(iso or "")[:10]


def _row(a: dict, store: str, ticket_id: str = "") -> dict:
    p = a.get("purchase") or {}
    r = a.get("reservation") or None
    res = None
    if r:
        at = _dt(r.get("at"))
        left = max(0, RESERVE_DAYS - (datetime.now(timezone.utc) - at).days) if at else RESERVE_DAYS
        res = {"ticket_id": r.get("ticket_id"), "ticket_number": r.get("ticket_number") or r.get("ticket_id"), "by_name": r.get("by_name") or "", "at_ddmm": _ddmm(r.get("at")), "days_left": left,
               "mine": r.get("ticket_id") == ticket_id, "note": r.get("note") or ""}
    return {"asset_id": a["asset_id"], "tag": a.get("tag"), "type": a.get("type"), "type_label": A.ASSET_TYPES.get(a.get("type") or "other", A.ASSET_TYPES["other"])["label"],
            "brand": a.get("brand") or "", "model": a.get("model") or "", "serial": a.get("serial") or "", "branch": a.get("branch") or "", "condition": a.get("condition") or "good",
            "purchased_ddmm": _ddmm(p.get("date")), "same_store": (a.get("branch") or "").upper() == store, "specs": a.get("specs") or "", "reserved": res}


def _dt(v) -> Optional[datetime]:
    if not v:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


async def sweep_reservations() -> int:
    """pt.339 — release reservations whose ticket is no longer active (closed / cancelled / with Procurement) or older than RESERVE_DAYS."""
    rows = await db.it_assets.find({"reservation.ticket_id": {"$exists": True}}, {"_id": 0, "asset_id": 1, "tag": 1, "status": 1, "reservation": 1}).to_list(500)
    if not rows:
        return 0
    tids = list({r["reservation"]["ticket_id"] for r in rows})
    tickets = {t["ticket_id"]: t async for t in db.tickets.find({"ticket_id": {"$in": tids}}, {"_id": 0, "ticket_id": 1, "status": 1, "linked_pr": 1})}
    cutoff = datetime.now(timezone.utc) - __import__("datetime").timedelta(days=RESERVE_DAYS)
    n = 0
    for a in rows:
        r = a["reservation"]
        t = tickets.get(r["ticket_id"])
        at = _dt(r.get("at"))
        pr_open = bool(((t or {}).get("linked_pr") or {}).get("pr_id")) and ((t or {}).get("linked_pr") or {}).get("status") not in ("cancelled", "rejected")
        why = None
        if not t:
            why = "ticket no longer exists"
        elif t.get("status") not in ACTIVE or pr_open:
            why = f"ticket {r['ticket_id']} is {t.get('status')}" + (" (with Procurement)" if pr_open else "")
        elif at and at < cutoff:
            why = f"not handed over within {RESERVE_DAYS} days"
        elif a.get("status") != "in_stock":
            why = f"asset is {a.get('status')}"
        if why:
            await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"reservation": None, "updated_at": A._now()},
                                                                        "$push": {"history": {"at": A._now(), "by": {"employee_id": "system", "name": "Nishka One"}, "action": "reservation_released", "note": f"Reservation for {r['ticket_id']} released — {why}"}}})
            if t and t.get("status") in ACTIVE and not pr_open:  # still open → IT should know the spare went back to the pool
                await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": r["ticket_id"], "action": "spare_reservation_released", "old_value": a.get("tag"), "new_value": "",
                                                     "performed_by": "system", "performed_by_name": "Nishka One", "details": f"Reservation of spare {a.get('tag')} released — {why}", "created_at": datetime.now(timezone.utc)})
            n += 1
    return n


def _blocked_by_reservation(a: dict, ticket_id: str) -> Optional[str]:
    r = a.get("reservation") or {}
    if r.get("ticket_id") and r.get("ticket_id") != ticket_id:
        return f"{a.get('tag')} is reserved for {r.get('ticket_number') or r.get('ticket_id')} ({r.get('by_name') or 'IT'}, {_ddmm(r.get('at'))}) — release it from that ticket first"
    return None


async def _ticket(ticket_id: str) -> dict:
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return t


async def _beneficiary(ticket: dict) -> dict:
    eid = str((ticket.get("for_employee") or {}).get("employee_id") or ticket.get("created_by") or "")
    return await A._employee(eid)


@router.get("/{ticket_id}/spares")
async def list_spares(ticket_id: str, request: Request):
    """IT side only: in-stock assets matching the ticket's device type (same store first), plus what IT may do."""
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    await _it_side(t, request)
    await sweep_reservations()
    dt = device_type(t)
    store = str(t.get("store_id") or "").upper()
    filt = {"status": "in_stock"}
    if dt:
        filt["type"] = dt
    rows = [_row(a, store, ticket_id) for a in await db.it_assets.find(filt, {"_id": 0}).to_list(300)]
    rows.sort(key=lambda r: (not (r["reserved"] or {}).get("mine"), bool(r["reserved"]), not r["same_store"], r["branch"] != "HO", r["branch"], r["tag"] or ""))
    who = await _beneficiary(t)
    return {"device_type": dt, "type_label": A.ASSET_TYPES[dt]["label"] if dt else "device", "store": store, "spares": rows,
            "can_act": t.get("status") in ACTIVE and not (t.get("linked_pr") or {}).get("pr_id"), "beneficiary": who,
            "types": [{"key": k, "label": v["label"]} for k, v in A.ASSET_TYPES.items() if k not in ("license", "sim")],
            "conditions": list(A.CONDITIONS), "handed": t.get("linked_asset_pending") or t.get("linked_asset"),
            "reserved": next((r for r in rows if (r["reserved"] or {}).get("mine")), None), "reserve_days": RESERVE_DAYS}


async def _hand_over(t: dict, a: dict, actor: dict, note: str) -> dict:
    if a.get("status") != "in_stock":
        raise HTTPException(status_code=400, detail=f"{a.get('tag')} is not in stock ({A.STATUSES.get(a.get('status'), a.get('status'))})")
    if t.get("status") not in ACTIVE:
        raise HTTPException(status_code=400, detail=f"A ticket in status '{t.get('status')}' cannot take a spare")
    if (t.get("linked_pr") or {}).get("pr_id") and (t.get("linked_pr") or {}).get("status") not in ("cancelled", "rejected"):
        raise HTTPException(status_code=409, detail=f"This request is already with Procurement ({t['linked_pr'].get('number')}) — hand it back first")
    blocked = _blocked_by_reservation(a, t["ticket_id"])
    if blocked:
        raise HTTPException(status_code=409, detail=blocked)
    who = await _beneficiary(t)
    ts = A._now()
    now = datetime.now(timezone.utc)
    label = A.ASSET_TYPES.get(a.get("type") or "other", A.ASSET_TYPES["other"])["label"]
    note = (note or "").strip()
    await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"status": "pending_receipt", "ticket_id": t["ticket_id"], "updated_at": ts, "reservation": None,
                                                                       "pending_handover": {"to": who, "by": A._who(actor), "at": ts, "note": note}},
                                                              "$push": {"history": A._hist(actor, "handed_over", f"Spare for {t['ticket_id']} → {who['name']} — awaiting receipt confirmation" + (f": {note}" if note else ""))}})
    dec = {"decision": "reuse", "label": "Reuse spare", "note": f"Spare {a.get('tag')} handed over from IT stock" + (f" — {note}" if note else ""), "by": str(actor.get("employee_id")), "by_name": actor.get("name") or "", "at": now}
    await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": {"hardware_decision": dec, "status": "ready_for_collection", "ready_at": now, "updated_at": now,
                                                                        "linked_asset_pending": {"asset_id": a["asset_id"], "tag": a.get("tag"), "type_label": label, "to": who, "at": ts}}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": t["ticket_id"], "action": "spare_handed_over", "old_value": t.get("status"), "new_value": "ready_for_collection",
                                         "performed_by": str(actor.get("employee_id") or ""), "performed_by_name": actor.get("name") or "",
                                         "details": f"{label} {a.get('tag')} ({a.get('brand')} {a.get('model')}) handed over from IT stock to {who['name']} — awaiting their receipt confirmation" + (f": {note}" if note else ""), "created_at": now})
    await A._notify(who["employee_id"], f"{label} {a.get('tag')} handed to you", f"{actor.get('name') or 'IT'} handed over {a.get('brand', '')} {a.get('model', '')} ({a.get('tag')}) for {t['ticket_id']}. Please confirm you received it in Nishka One → My Assets.", a["asset_id"])
    try:
        from routes.ticket_escalation import tracker  # pt.336 — arrival = big moment → WhatsApp to the requester
        await tracker(t, f"📦 Your {label.lower()} is ready · {t['ticket_id']}", f"IT ({actor.get('name') or 'IT'}) is handing over a spare {label.lower()} {a.get('tag')} ({a.get('brand')} {a.get('model')}) to {who['name']}. Collect it and tap Received under My Assets — that closes the request.", "ticket_spare_ready", whatsapp=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-spares] tracker failed: %s", e)
    return {"success": True, "asset": _row({**a, "status": "pending_receipt"}, str(t.get("store_id") or "").upper()), "to": who, "ticket_status": "ready_for_collection", "hardware_decision": dec}


@router.post("/{ticket_id}/spares/{asset_id}/handover")
async def handover_spare(ticket_id: str, asset_id: str, body: HandoverIn, request: Request):
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    actor = await _it_side(t, request)
    a = await db.it_assets.find_one({"asset_id": asset_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Asset not found")
    return await _hand_over(t, a, actor, body.note or "")


@router.post("/{ticket_id}/spares/register")
async def register_spare(ticket_id: str, body: RegisterIn, request: Request):
    """IT registers a spare that was never in the register and (by default) hands it over at once."""
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    actor = await _it_side(t, request)
    typ = A._norm_type(body.type)
    if typ in ("license", "sim"):
        raise HTTPException(status_code=400, detail="Register devices here — licences and SIMs go through IT Assets")
    if not (body.brand or "").strip() and not (body.model or "").strip():
        raise HTTPException(status_code=400, detail="Give at least the brand or model so the device can be recognised")
    serial = (body.serial or "").strip()
    if serial and await db.it_assets.find_one({"serial": {"$regex": f"^{__import__('re').escape(serial)}$", "$options": "i"}}, {"_id": 1}):
        raise HTTPException(status_code=409, detail=f"Serial {serial} already exists in IT Assets")
    ts = A._now()
    doc = {"asset_id": str(uuid.uuid4()), "tag": await A.next_tag(typ), "type": typ, "brand": (body.brand or "").strip(), "model": (body.model or "").strip(), "serial": serial, "imei": (body.imei or "").strip(),
           "sim_number": "", "phone_number": "", "specs": "", "condition": body.condition if body.condition in A.CONDITIONS else "good",
           "branch": (body.branch or t.get("store_id") or str(actor.get("branch_id") or "HO")).upper(), "location": "", "status": "in_stock", "assigned_to": None, "assigned_at": None, "acknowledged_at": None,
           "pending_handover": None, "purchase": A._clean_purchase(None), "useful_life_years": None, "depreciation_pct": None, "seats": None,
           "notes": (body.note or "").strip(), "ticket_id": None, "pr_id": None, "created_at": ts, "updated_at": ts, "created_by": A._who(actor),
           "history": [A._hist(actor, "created", f"Registered as a spare from ticket {ticket_id}")]}
    await db.it_assets.insert_one(doc)
    doc.pop("_id", None)
    if body.hand_over:
        return {**await _hand_over(t, doc, actor, body.note or ""), "registered": True}
    return {"success": True, "registered": True, "asset": _row(doc, str(t.get("store_id") or "").upper())}


# ───────────────────────── pt.339 — reserve a spare while it is being prepared ─────────────────────────
@router.post("/{ticket_id}/spares/{asset_id}/reserve")
async def reserve_spare(ticket_id: str, asset_id: str, body: HandoverIn, request: Request):
    """IT sets the spare aside for this ticket: other tickets see it greyed and cannot hand it over. Auto-released when the ticket
    closes / goes to Procurement or after RESERVE_DAYS; IT can release it manually."""
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    actor = await _it_side(t, request)
    await sweep_reservations()
    a = await db.it_assets.find_one({"asset_id": asset_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Asset not found")
    if a.get("status") != "in_stock":
        raise HTTPException(status_code=400, detail=f"{a.get('tag')} is not in stock ({A.STATUSES.get(a.get('status'), a.get('status'))})")
    if t.get("status") not in ACTIVE or ((t.get("linked_pr") or {}).get("pr_id") and (t.get("linked_pr") or {}).get("status") not in ("cancelled", "rejected")):
        raise HTTPException(status_code=400, detail="Only an open ticket that is not with Procurement can reserve a spare")
    blocked = _blocked_by_reservation(a, ticket_id)
    if blocked:
        raise HTTPException(status_code=409, detail=blocked)
    if (a.get("reservation") or {}).get("ticket_id") == ticket_id:
        return {"success": True, "asset": _row(a, str(t.get("store_id") or "").upper(), ticket_id), "already": True}
    other = await db.it_assets.find_one({"reservation.ticket_id": ticket_id, "status": "in_stock"}, {"_id": 0, "tag": 1})
    if other:
        raise HTTPException(status_code=409, detail=f"This ticket already has {other.get('tag')} reserved — release it first")
    ts = A._now()
    now = datetime.now(timezone.utc)
    note = (body.note or "").strip()
    res = {"ticket_id": ticket_id, "ticket_number": t.get("ticket_number") or ticket_id, "by": str(actor.get("employee_id") or ""), "by_name": actor.get("name") or "", "at": ts, "note": note}
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"reservation": res, "updated_at": ts},
                                                           "$push": {"history": A._hist(actor, "reserved", f"Reserved for {ticket_id}" + (f": {note}" if note else "") + f" — released automatically after {RESERVE_DAYS} days if not handed over")}})
    label = A.ASSET_TYPES.get(a.get("type") or "other", A.ASSET_TYPES["other"])["label"]
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "spare_reserved", "old_value": "", "new_value": a.get("tag"),
                                         "performed_by": str(actor.get("employee_id") or ""), "performed_by_name": actor.get("name") or "",
                                         "details": f"{label} {a.get('tag')} ({a.get('brand')} {a.get('model')}) reserved from IT stock" + (f": {note}" if note else ""), "created_at": now})
    try:
        from routes.ticket_escalation import tracker  # quiet hop — in-app only
        await tracker(t, f"🔧 A spare {label.lower()} is being prepared · {ticket_id}", f"IT ({actor.get('name') or 'IT'}) has set aside {label.lower()} {a.get('tag')} ({a.get('brand')} {a.get('model')}) for this request. You will be told when it is ready to collect.", "ticket_spare_reserved", whatsapp=False)
    except Exception as e:  # noqa: BLE001
        logger.warning("[ticket-spares] tracker failed: %s", e)
    a["reservation"] = res
    return {"success": True, "asset": _row(a, str(t.get("store_id") or "").upper(), ticket_id)}


@router.post("/{ticket_id}/spares/{asset_id}/release")
async def release_spare(ticket_id: str, asset_id: str, body: HandoverIn, request: Request):
    from routes.tickets import _it_side
    t = await _ticket(ticket_id)
    actor = await _it_side(t, request)
    a = await db.it_assets.find_one({"asset_id": asset_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Asset not found")
    if (a.get("reservation") or {}).get("ticket_id") != ticket_id:
        raise HTTPException(status_code=400, detail=f"{a.get('tag')} is not reserved for this ticket")
    ts = A._now()
    note = (body.note or "").strip()
    await db.it_assets.update_one({"asset_id": asset_id}, {"$set": {"reservation": None, "updated_at": ts}, "$push": {"history": A._hist(actor, "reservation_released", f"Reservation for {ticket_id} released" + (f": {note}" if note else ""))}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "spare_reservation_released", "old_value": a.get("tag"), "new_value": "",
                                         "performed_by": str(actor.get("employee_id") or ""), "performed_by_name": actor.get("name") or "",
                                         "details": f"Reservation of spare {a.get('tag')} released" + (f": {note}" if note else ""), "created_at": datetime.now(timezone.utc)})
    a["reservation"] = None
    return {"success": True, "asset": _row(a, str(t.get("store_id") or "").upper(), ticket_id)}
