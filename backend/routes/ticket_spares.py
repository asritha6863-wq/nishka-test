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

KIND_TYPE = {"laptop": "laptop", "mobile": "mobile", "tablet": "tablet", "printer": "printer", "pos": "pos"}
ACTIVE = ("open", "approved", "assigned", "in_progress", "escalated", "waiting_user")
UAE = 4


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
    if kind in KIND_TYPE:
        return KIND_TYPE[kind]
    t = A.detect_type(" ".join(str(ticket.get(k) or "") for k in ("device_name", "title", "description")))
    return None if t == "other" else t


def _ddmm(iso) -> str:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).strftime("%d/%m/%Y") if iso else ""
    except ValueError:
        return str(iso or "")[:10]


def _row(a: dict, store: str) -> dict:
    p = a.get("purchase") or {}
    return {"asset_id": a["asset_id"], "tag": a.get("tag"), "type": a.get("type"), "type_label": A.ASSET_TYPES.get(a.get("type") or "other", A.ASSET_TYPES["other"])["label"],
            "brand": a.get("brand") or "", "model": a.get("model") or "", "serial": a.get("serial") or "", "branch": a.get("branch") or "", "condition": a.get("condition") or "good",
            "purchased_ddmm": _ddmm(p.get("date")), "same_store": (a.get("branch") or "").upper() == store, "specs": a.get("specs") or ""}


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
    dt = device_type(t)
    store = str(t.get("store_id") or "").upper()
    filt = {"status": "in_stock"}
    if dt:
        filt["type"] = dt
    rows = [_row(a, store) for a in await db.it_assets.find(filt, {"_id": 0}).to_list(300)]
    rows.sort(key=lambda r: (not r["same_store"], r["branch"] != "HO", r["branch"], r["tag"] or ""))
    who = await _beneficiary(t)
    return {"device_type": dt, "type_label": A.ASSET_TYPES[dt]["label"] if dt else "device", "store": store, "spares": rows,
            "can_act": t.get("status") in ACTIVE and not (t.get("linked_pr") or {}).get("pr_id"), "beneficiary": who,
            "types": [{"key": k, "label": v["label"]} for k, v in A.ASSET_TYPES.items() if k not in ("license", "sim")],
            "conditions": list(A.CONDITIONS), "handed": t.get("linked_asset_pending") or t.get("linked_asset")}


async def _hand_over(t: dict, a: dict, actor: dict, note: str) -> dict:
    if a.get("status") != "in_stock":
        raise HTTPException(status_code=400, detail=f"{a.get('tag')} is not in stock ({A.STATUSES.get(a.get('status'), a.get('status'))})")
    if t.get("status") not in ACTIVE:
        raise HTTPException(status_code=400, detail=f"A ticket in status '{t.get('status')}' cannot take a spare")
    if (t.get("linked_pr") or {}).get("pr_id") and (t.get("linked_pr") or {}).get("status") not in ("cancelled", "rejected"):
        raise HTTPException(status_code=409, detail=f"This request is already with Procurement ({t['linked_pr'].get('number')}) — hand it back first")
    who = await _beneficiary(t)
    ts = A._now()
    now = datetime.now(timezone.utc)
    label = A.ASSET_TYPES.get(a.get("type") or "other", A.ASSET_TYPES["other"])["label"]
    note = (note or "").strip()
    await db.it_assets.update_one({"asset_id": a["asset_id"]}, {"$set": {"status": "pending_receipt", "ticket_id": t["ticket_id"], "updated_at": ts,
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
