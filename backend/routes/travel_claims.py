"""pt.355 — Expense claims against a trip: per diem (auto-suggested) + out-of-pocket items with receipts, advance deducted →
net payable. Flow: traveler → line manager approve → Accounts settle (payment ref). Visible on the trip, the Accounts portal and the
spend report ("Claims" figure)."""
import uuid
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from pydantic import BaseModel

from database import db
from routes.travel import (REQ, FILES, CURRENCIES, _ctx, _get, _active_lines, _now, _r2, _who, _hist, _parse_date, _d, ddmmyyyy, audit, next_number,
                           to_aed, fx_rate_text, _norm_cur, _file_pub, _line_manager, _can_act_for, _people)

router = APIRouter(prefix="/api/travel", tags=["Travel claims"])
CLAIMS = "travel_claims"
ITEM_TYPES = {"per_diem": "Per diem", "taxi": "Taxi / transport", "meals": "Meals", "visa": "Visa / fees", "hotel": "Hotel / extras", "baggage": "Baggage", "other": "Other"}
CLAIM_STATUSES = {"submitted": "Awaiting line manager", "approved": "Approved — with Accounts", "returned": "Returned to traveler", "rejected": "Rejected", "settled": "Settled · paid", "withdrawn": "Withdrawn"}
OPEN = ("submitted", "approved", "returned")
CLAIMABLE = ("booked", "bill_submitted", "paid")


class ItemIn(BaseModel):
    type: str = "other"
    description: Optional[str] = ""
    date: Optional[str] = None
    amount: float = 0
    item_id: Optional[str] = None


class ClaimIn(BaseModel):
    currency: Optional[str] = None
    items: List[ItemIn] = []
    note: Optional[str] = ""


class DecideIn(BaseModel):
    action: str
    comment: Optional[str] = ""


class SettleIn(BaseModel):
    payment_ref: str
    paid_on: Optional[str] = None
    comment: Optional[str] = ""


def _line_of(doc: dict, eid: str) -> Optional[dict]:
    return next((t for t in _active_lines(doc) if t["employee_id"] == eid), None)


async def _receipts(claim_id: str) -> dict:
    out = {}
    async for f in db[FILES].find({"claim_id": claim_id, "deleted": {"$ne": True}}, {"_id": 0}):
        out.setdefault(f.get("item_id") or "_", []).append(_file_pub(f))
    return out


async def _pub(c: dict, actor: dict, caps: dict, doc: Optional[dict] = None) -> dict:
    eid = str(actor.get("employee_id") or "")
    rec = await _receipts(c["claim_id"])
    out = {**c, "status_label": CLAIM_STATUSES.get(c["status"], c["status"]), "items": [{**i, "type_label": ITEM_TYPES.get(i["type"], i["type"]), "receipts": rec.get(i["item_id"], [])} for i in c.get("items") or []]}
    mine = c["employee_id"] == eid
    approver = _can_act_for(actor, caps, c.get("approver_ids") or [], await _settings()) or caps["ops_head"] or caps["admin"]
    out["can"] = {"edit": mine and c["status"] in ("returned",), "withdraw": mine and c["status"] in ("submitted", "returned"),
                  "decide": c["status"] == "submitted" and approver and not mine, "settle": c["status"] == "approved" and (caps["accounts"] or caps["admin"]),
                  "receipt": mine and c["status"] in ("submitted", "returned")}
    return out


async def _settings() -> dict:
    from routes.travel import get_settings
    return await get_settings()


def _totals(c: dict, s: dict):
    cur = c["currency"]
    total = _r2(sum(_r2(i["amount"]) for i in c["items"]))
    adv = _r2(c.get("advance_deducted") or 0)
    c["total"] = total
    c["net_payable"] = _r2(total - adv)
    c["total_aed"] = to_aed(total, cur, s)
    c["net_aed"] = to_aed(c["net_payable"], cur, s)
    c["fx_rate_text"] = fx_rate_text(cur, s)


def _claimable(doc: dict) -> Optional[str]:
    if doc.get("travel_mode") == "ground":
        # pt.364 — local travel: claim the fares once approved and the travel date has come
        if doc.get("status") not in ("approved", "paid"):
            return "Claims open once the local travel is approved"
    elif doc.get("status") not in CLAIMABLE:
        return "Claims open once the trip is booked"
    dep = _d(doc.get("depart_date"))
    if dep and dep > date.today():
        return f"Claims open after departure ({ddmmyyyy(doc.get('depart_date'))})"
    return None


@router.post("/receipts/read")
async def read_receipt(request: Request, file: UploadFile = File(...)):
    """pt.369 — vision OCR of a snapped receipt (gpt-5.6-terra via the Emergent key) → merchant / date / total / currency
    to pre-fill a claim line. Returns ok:false with a note instead of failing when nothing readable is found."""
    import base64
    import io
    import json
    import re
    import logging
    from database import EMERGENT_LLM_KEY, EMERGENT_AVAILABLE, LlmChat, UserMessage
    await _ctx(request)
    if not EMERGENT_AVAILABLE or not EMERGENT_LLM_KEY:
        raise HTTPException(status_code=503, detail="Receipt reading is not configured on this server")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(raw) > 12 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Photo is too large (max 12 MB)")
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
        im = im.convert("RGB")
        im.thumbnail((1600, 1600))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=82)
        b64 = base64.b64encode(buf.getvalue()).decode()
    except Exception:
        raise HTTPException(status_code=400, detail="That file is not a readable photo (JPEG / PNG / WEBP)")
    from emergentintegrations.llm.chat import ImageContent
    system = ("You read photos of expense receipts (taxi, restaurant, hotel, visa fee, baggage, shop) for an employee expense claim. "
              "Reply with ONE JSON object only, no prose, no code fence: "
              '{"merchant": string|null, "date": "YYYY-MM-DD"|null, "total": number|null, "currency": "AED"|"INR"|"USD"|<ISO code>|null, '
              '"category": "taxi"|"meals"|"hotel"|"visa"|"baggage"|"other", "confidence": 0..1, "note": string}. '
              "total = the final amount paid (after tax / tip). Dirham symbols (د.إ, Dhs, DH, AED) → AED; ₹ / Rs → INR; $ → USD. "
              "If a field is not legible use null and lower the confidence. If the photo is not a receipt, set all fields null and explain in note.")
    chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=f"receipt-{uuid.uuid4()}", system_message=system).with_model("openai", "gpt-5.6-terra")
    try:
        out = await chat.send_message(UserMessage(text="Read this receipt and return the JSON.", file_contents=[ImageContent(image_base64=b64)]))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("[receipt-ocr] %s", e)
        raise HTTPException(status_code=502, detail="Could not read the receipt right now — type the amount instead")
    txt = (out or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```[a-zA-Z]*\n?", "", txt).rstrip("`").strip()
    m = re.search(r"\{.*\}", txt, re.DOTALL)
    try:
        data = json.loads(m.group(0) if m else txt)
    except Exception:
        data = {}
    cur_map = {"DHS": "AED", "DH": "AED", "د.إ": "AED", "AED": "AED", "RS": "INR", "RS.": "INR", "₹": "INR", "INR": "INR", "$": "USD", "US$": "USD", "USD": "USD"}
    cur_raw = str(data.get("currency") or "").strip().upper()
    currency = cur_map.get(cur_raw, cur_raw if re.fullmatch(r"[A-Z]{3}", cur_raw) else None)
    try:
        amount = round(float(str(data.get("total")).replace(",", "")), 2) if data.get("total") not in (None, "") else None
    except (TypeError, ValueError):
        amount = None
    iso = _parse_date(str(data.get("date") or "")) if data.get("date") else None
    cat = data.get("category") if data.get("category") in ("taxi", "meals", "hotel", "visa", "baggage", "other") else None
    try:
        conf = max(0.0, min(1.0, float(data.get("confidence") or 0)))
    except (TypeError, ValueError):
        conf = 0.0
    ok = amount is not None and amount > 0
    return {"ok": ok, "merchant": (str(data.get("merchant") or "").strip()[:120] or None), "date": iso, "date_ddmmyyyy": ddmmyyyy(iso) if iso else None,
            "amount": amount if ok else None, "currency": currency, "type": cat, "confidence": conf,
            "note": str(data.get("note") or "").strip()[:200] or ("Read from the receipt — please check the figures" if ok else "Could not find a total on this photo — type the amount")}


@router.get("/requests/{trip_id}/claims/suggest")
async def suggest(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    eid = str(actor["employee_id"])
    line = _line_of(doc, eid)
    if not line:
        raise HTTPException(status_code=403, detail="Only a traveler on this trip can claim expenses")
    pd = line.get("per_diem") or {}
    adv = line.get("advance") or {}
    cur = pd.get("currency") or adv.get("currency") or doc.get("currency") or "AED"
    items = []
    if _r2(pd.get("total")) > 0:
        items.append({"type": "per_diem", "description": f"Per diem · {float(pd.get('days') or 0):g} day(s) × {_r2(pd.get('rate')):,.2f} per day", "date": doc.get("depart_date"), "amount": _r2(pd.get("total"))})
    if doc.get("travel_mode") == "ground":
        from routes.travel import GROUND_MODES
        items.append({"type": "taxi", "description": f"{GROUND_MODES.get(doc.get('ground_mode'), 'Taxi')} · {doc.get('route') or ''}".strip(" ·"), "date": doc.get("depart_date"), "amount": _r2(doc.get("budget_estimate")) if len(_active_lines(doc)) == 1 else 0})
    open_claim = await db[CLAIMS].find_one({"trip_id": trip_id, "employee_id": eid, "status": {"$in": list(OPEN)}}, {"_id": 0, "claim_id": 1, "number": 1, "status": 1})
    return {"currency": cur, "items": items, "advance": _r2(adv.get("amount")), "advance_currency": adv.get("currency") or cur, "blocked": _claimable(doc), "open_claim": open_claim,
            "item_types": [{"key": k, "label": v} for k, v in ITEM_TYPES.items()], "currencies": list(CURRENCIES), "fx_text": {c: fx_rate_text(c, s) for c in CURRENCIES}}


@router.get("/requests/{trip_id}/claims")
async def list_claims(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    rows = await db[CLAIMS].find({"trip_id": trip_id}, {"_id": 0}).sort("created_at", 1).to_list(50)
    eid = str(actor["employee_id"])
    line = _line_of(doc, eid)
    return {"claims": [await _pub(c, actor, caps, doc) for c in rows], "can_claim": bool(line) and not _claimable(doc) and not any(c["employee_id"] == eid and c["status"] in OPEN for c in rows),
            "blocked": _claimable(doc) if line else None}


def _clean_items(body: ClaimIn) -> list:
    items = []
    for i in body.items:
        amt = _r2(i.amount)
        if amt <= 0:
            continue
        t = i.type if i.type in ITEM_TYPES else "other"
        items.append({"item_id": i.item_id or str(uuid.uuid4()), "type": t, "description": str(i.description or "").strip()[:200] or ITEM_TYPES[t], "date": _parse_date(i.date), "amount": amt})
    if not items:
        raise HTTPException(status_code=400, detail="Add at least one expense line with an amount")
    if len(items) > 40:
        raise HTTPException(status_code=400, detail="Too many lines (max 40)")
    return items


async def _approvers(doc: dict, eid: str, s: dict) -> list:
    line = _line_of(doc, eid) or {}
    ids = [str(a) for a in (line.get("approver_ids") or []) if str(a)]
    if not ids:
        lm = await _line_manager(eid)
        ids = [lm] if lm else list(s["operations_head_ids"])
    if eid in ids:
        ids = list(s["operations_head_ids"])
    return ids


@router.post("/requests/{trip_id}/claims")
async def create_claim(trip_id: str, body: ClaimIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    eid = str(actor["employee_id"])
    line = _line_of(doc, eid)
    if not line:
        raise HTTPException(status_code=403, detail="Only a traveler on this trip can claim expenses")
    why = _claimable(doc)
    if why:
        raise HTTPException(status_code=400, detail=why)
    if await db[CLAIMS].find_one({"trip_id": trip_id, "employee_id": eid, "status": {"$in": list(OPEN)}}, {"_id": 1}):
        raise HTTPException(status_code=400, detail="You already have an open claim on this trip — edit or withdraw it first")
    items = _clean_items(body)
    cur = _norm_cur(body.currency or (line.get("per_diem") or {}).get("currency") or doc.get("currency"))
    adv = line.get("advance") or {}
    adv_amt = _r2(adv.get("amount"))
    if adv_amt and _norm_cur(adv.get("currency")) != cur:
        adv_amt = _r2(to_aed(adv_amt, adv.get("currency"), s) / (to_aed(1, cur, s) or 1))
    c = {"claim_id": str(uuid.uuid4()), "number": await next_number("TC"), "trip_id": trip_id, "trip_number": doc["number"], "employee_id": eid, "name": line["name"], "department": line.get("department"),
         "to_city": doc.get("to_city"), "depart_date": doc.get("depart_date"), "return_date": doc.get("return_date"), "status": "submitted", "currency": cur, "items": items,
         "advance_deducted": adv_amt, "note": str(body.note or "").strip()[:500], "approver_ids": await _approvers(doc, eid, s), "created_at": _now(), "submitted_at": _now(), "stage_since": _now(),
         "history": [_hist(actor, "claim_submitted", "")], "requested_by": doc.get("requested_by")}
    _totals(c, s)
    c["history"][0]["note"] = f"{cur} {c['total']:,.2f} · net {cur} {c['net_payable']:,.2f}"
    await db[CLAIMS].insert_one({**c})
    c.pop("_id", None)
    await db[REQ].update_one({"trip_id": trip_id}, {"$push": {"history": _hist(actor, "claim_submitted", f"{c['number']} · {cur} {c['total']:,.2f}")}})
    await audit(actor, "claim_submitted", doc, f"{c['number']} · {cur} {c['total']:,.2f}")
    tn.kick(tn.on_claim(c, doc, actor, s, "submitted"))
    return await _pub(c, actor, caps, doc)


@router.put("/claims/{claim_id}")
async def edit_claim(claim_id: str, body: ClaimIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    c = await db[CLAIMS].find_one({"claim_id": claim_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Claim not found")
    if c["employee_id"] != str(actor["employee_id"]) or c["status"] != "returned":
        raise HTTPException(status_code=403, detail="Only the traveler can edit a claim that was returned")
    doc = await _get(c["trip_id"], actor, caps, s)
    c["items"] = _clean_items(body)
    c["note"] = str(body.note or c.get("note") or "").strip()[:500]
    if body.currency:
        c["currency"] = _norm_cur(body.currency)
    _totals(c, s)
    c.update({"status": "submitted", "submitted_at": _now(), "stage_since": _now(), "decision": None})
    c["history"].append(_hist(actor, "claim_resubmitted", f"{c['currency']} {c['total']:,.2f}"))
    await db[CLAIMS].replace_one({"claim_id": claim_id}, c)
    tn.kick(tn.on_claim(c, doc, actor, s, "submitted"))
    return await _pub(c, actor, caps, doc)


@router.post("/claims/{claim_id}/withdraw")
async def withdraw_claim(claim_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    c = await db[CLAIMS].find_one({"claim_id": claim_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Claim not found")
    if c["employee_id"] != str(actor["employee_id"]) or c["status"] not in ("submitted", "returned"):
        raise HTTPException(status_code=403, detail="Only the traveler can withdraw a claim that is still open")
    c.update({"status": "withdrawn", "stage_since": _now()})
    c["history"].append(_hist(actor, "claim_withdrawn", ""))
    await db[CLAIMS].replace_one({"claim_id": claim_id}, c)
    return await _pub(c, actor, caps)


@router.post("/claims/{claim_id}/receipt")
async def upload_receipt(claim_id: str, request: Request, file: UploadFile = File(...), item_id: Optional[str] = None):
    from routes.travel_desk import _store
    actor, s, caps = await _ctx(request)
    c = await db[CLAIMS].find_one({"claim_id": claim_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Claim not found")
    if c["employee_id"] != str(actor["employee_id"]) or c["status"] not in ("submitted", "returned"):
        raise HTTPException(status_code=403, detail="Receipts can be added by the traveler while the claim is open")
    if item_id and item_id not in {i["item_id"] for i in c["items"]}:
        raise HTTPException(status_code=400, detail="Unknown expense line")
    fdoc, _ = await _store(f"claims/{claim_id}", file)
    fdoc.update({"trip_id": c["trip_id"], "claim_id": claim_id, "item_id": item_id, "employee_id": c["employee_id"], "kind": "receipt", "label": "Receipt", "uploaded_by": _who(actor), "note": ""})
    await db[FILES].insert_one(fdoc)
    await db[CLAIMS].update_one({"claim_id": claim_id}, {"$push": {"history": _hist(actor, "receipt_added", fdoc["name"])}})
    c["history"].append(_hist(actor, "receipt_added", fdoc["name"]))
    return await _pub(c, actor, caps)


@router.post("/claims/{claim_id}/decide")
async def decide_claim(claim_id: str, body: DecideIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    c = await db[CLAIMS].find_one({"claim_id": claim_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Claim not found")
    if c["status"] != "submitted":
        raise HTTPException(status_code=400, detail="This claim is not awaiting approval")
    allowed = _can_act_for(actor, caps, c.get("approver_ids") or [], s) or caps["ops_head"] or caps["admin"]
    if not allowed or c["employee_id"] == str(actor["employee_id"]):
        raise HTTPException(status_code=403, detail="Only the traveler's line manager (or the Operations Head) can decide this claim")
    if body.action not in ("approve", "reject", "return"):
        raise HTTPException(status_code=400, detail="Action must be approve, reject or return")
    if body.action != "approve" and len((body.comment or "").strip()) < 3:
        raise HTTPException(status_code=400, detail="Please add a comment")
    doc = await _get(c["trip_id"], actor, caps, s)
    c["decision"] = {"action": body.action, "by": _who(actor), "at": _now(), "comment": str(body.comment or "").strip()[:500]}
    c["status"] = {"approve": "approved", "reject": "rejected", "return": "returned"}[body.action]
    c["stage_since"] = _now()
    c["history"].append(_hist(actor, f"claim_{c['status']}", body.comment or ""))
    await db[CLAIMS].replace_one({"claim_id": claim_id}, c)
    await db[REQ].update_one({"trip_id": c["trip_id"]}, {"$push": {"history": _hist(actor, f"claim_{c['status']}", f"{c['number']}" + (f" — {body.comment}" if body.comment else ""))}})
    await audit(actor, f"claim_{c['status']}", doc, c["number"])
    tn.kick(tn.on_claim(c, doc, actor, s, c["status"], body.comment or ""))
    return await _pub(c, actor, caps, doc)


@router.post("/claims/{claim_id}/settle")
async def settle_claim(claim_id: str, body: SettleIn, request: Request):
    from routes import travel_notify as tn
    actor, s, caps = await _ctx(request)
    if not (caps["accounts"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only Accounts can settle claims")
    c = await db[CLAIMS].find_one({"claim_id": claim_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Claim not found")
    if c["status"] != "approved":
        raise HTTPException(status_code=400, detail="Only approved claims can be settled")
    if not (body.payment_ref or "").strip():
        raise HTTPException(status_code=400, detail="Payment reference is required")
    doc = await _get(c["trip_id"], actor, caps, s)
    c["settlement"] = {"by": _who(actor), "at": _now(), "payment_ref": body.payment_ref.strip()[:80], "paid_on": _parse_date(body.paid_on) or date.today().isoformat(), "comment": str(body.comment or "").strip()[:300]}
    c["status"] = "settled"
    c["stage_since"] = _now()
    c["history"].append(_hist(actor, "claim_settled", f"ref {c['settlement']['payment_ref']}"))
    await db[CLAIMS].replace_one({"claim_id": claim_id}, c)
    await db[REQ].update_one({"trip_id": c["trip_id"]}, {"$push": {"history": _hist(actor, "claim_settled", f"{c['number']} · {c['currency']} {c['net_payable']:,.2f} · ref {c['settlement']['payment_ref']}")}})
    if doc.get("travel_mode") == "ground" and doc.get("status") == "approved" and not await db[CLAIMS].find_one({"trip_id": c["trip_id"], "status": {"$in": list(OPEN)}}, {"_id": 1}):
        # pt.364 — local travel closes when Accounts has settled every claim
        await db[REQ].update_one({"trip_id": c["trip_id"]}, {"$set": {"status": "paid", "stage_since": _now(), "updated_at": _now()}, "$push": {"history": _hist(actor, "closed", "all fare claims settled — local travel closed")}})
    await audit(actor, "claim_settled", doc, f"{c['number']} · ref {c['settlement']['payment_ref']}")
    tn.kick(tn.on_claim(c, doc, actor, s, "settled", body.payment_ref))
    return await _pub(c, actor, caps, doc)


@router.get("/claims/my")
async def my_claims(request: Request, queue: Optional[str] = None):
    """Mine + awaiting my approval; `queue=accounts` → approved claims waiting for settlement (Accounts / admin)."""
    actor, s, caps = await _ctx(request)
    eid = str(actor["employee_id"])
    if queue == "accounts":
        if not (caps["accounts"] or caps["admin"]):
            raise HTTPException(status_code=403, detail="Only Accounts can see the settlement queue")
        rows = await db[CLAIMS].find({"status": {"$in": ["approved", "settled"]}}, {"_id": 0}).sort("stage_since", -1).to_list(500)
        out = [await _pub(c, actor, caps) for c in rows]
        return {"claims": out, "totals": {"approved_aed": _r2(sum(c["net_aed"] for c in out if c["status"] == "approved")), "approved_n": sum(1 for c in out if c["status"] == "approved"),
                                           "settled_aed": _r2(sum(c["net_aed"] for c in out if c["status"] == "settled"))}}
    mine = await db[CLAIMS].find({"employee_id": eid}, {"_id": 0}).sort("created_at", -1).to_list(100)
    pending = await db[CLAIMS].find({"status": "submitted", "employee_id": {"$ne": eid}}, {"_id": 0}).sort("submitted_at", 1).to_list(200)
    approvals = [c for c in pending if _can_act_for(actor, caps, c.get("approver_ids") or [], s) or caps["ops_head"] or caps["admin"]]
    return {"mine": [await _pub(c, actor, caps) for c in mine], "approvals": [await _pub(c, actor, caps) for c in approvals]}


async def claims_aed_by_trip(trip_ids: list) -> dict:
    """Spend report helper: approved + settled claim totals in AED per trip."""
    out = {}
    async for c in db[CLAIMS].find({"trip_id": {"$in": trip_ids}, "status": {"$in": ["approved", "settled"]}}, {"_id": 0, "trip_id": 1, "total_aed": 1}):
        out[c["trip_id"]] = _r2(out.get(c["trip_id"], 0) + _r2(c.get("total_aed")))
    return out
