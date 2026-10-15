"""pt.355 — Expense claims against a trip: per diem (auto-suggested) + out-of-pocket items with receipts, advance deducted →
net payable. Flow: traveler → line manager approve → Accounts settle (payment ref). Visible on the trip, the Accounts portal and the
spend report ("Claims" figure)."""
import asyncio
import json
import logging
import os
import re
import time as _time
import uuid
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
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
    bill_id: Optional[str] = None   # pt.370 — pre-attached taxi bill (travel_files.file_id)
    confirm_mismatch: Optional[bool] = False   # pt.371 — traveler keeps an amount that differs from the receipt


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
    items = [{**i, "type_label": ITEM_TYPES.get(i["type"], i["type"]), "receipts": rec.get(i["item_id"], []),
              "receipt_check": _receipt_check(i, rec.get(i["item_id"], []), c.get("currency") or "AED")} for i in c.get("items") or []]
    out = {**c, "status_label": CLAIM_STATUSES.get(c["status"], c["status"]), "items": items,
           "mismatches": sum(1 for i in items if i["receipt_check"]["status"] == "mismatch"), "confirmed_mismatches": sum(1 for i in items if i["receipt_check"]["status"] == "confirmed")}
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


# ───────────────────────── pt.369 / pt.370 — receipt OCR (gpt-5.6-terra via the Emergent key) ─────────────────────────
OCR_LOG = "travel_ocr_log"
OCR_MODEL = ("openai", "gpt-5.6-terra")
OCR_EST_COST_USD = float(os.environ.get("OCR_EST_COST_USD", "0.01"))   # shown as an ESTIMATE on the usage meter
_OCR_SYSTEM = ("You read photos of expense receipts (taxi, restaurant, hotel, visa fee, baggage, shop) for an employee expense claim. "
               "Reply with ONE JSON object only, no prose, no code fence: "
               '{"merchant": string|null, "date": "YYYY-MM-DD"|null, "total": number|null, "currency": "AED"|"INR"|"USD"|<ISO code>|null, '
               '"category": "taxi"|"meals"|"hotel"|"visa"|"baggage"|"other", "confidence": 0..1, "note": string}. '
               "total = the final amount paid (after tax / tip). Dirham symbols (د.إ, Dhs, DH, AED) → AED; ₹ / Rs → INR; $ → USD. "
               "If a field is not legible use null and lower the confidence. If the photo is not a receipt, set all fields null and explain in note.")
_CUR_MAP = {"DHS": "AED", "DH": "AED", "د.إ": "AED", "AED": "AED", "RS": "INR", "RS.": "INR", "₹": "INR", "INR": "INR", "$": "USD", "US$": "USD", "USD": "USD"}
_IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/heic", "image/heif")


def _prep_image(raw: bytes) -> str:
    """exif-rotate, RGB, ≤1600 px, JPEG → base64. Raises ValueError for non-images."""
    import base64
    import io
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
        im.thumbnail((1600, 1600))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=82)
        return base64.b64encode(buf.getvalue()).decode()
    except Exception as e:  # noqa: BLE001
        raise ValueError(str(e))


def _normalise_ocr(data: dict) -> dict:
    cur_raw = str(data.get("currency") or "").strip().upper()
    currency = _CUR_MAP.get(cur_raw, cur_raw if re.fullmatch(r"[A-Z]{3}", cur_raw) else None)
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


async def _ocr_bytes(raw: bytes) -> dict:
    """Run the vision model on an image. Raises HTTPException 400 (not an image) / 503 (no key) / 429 (monthly cap) / 502 (model failed)."""
    from database import EMERGENT_LLM_KEY, EMERGENT_AVAILABLE, LlmChat, UserMessage
    if not EMERGENT_AVAILABLE or not EMERGENT_LLM_KEY:
        raise HTTPException(status_code=503, detail="Receipt reading is not configured on this server")
    try:
        b64 = _prep_image(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail="That file is not a readable photo (JPEG / PNG / WEBP)")
    await _ocr_guard(await _settings())
    from emergentintegrations.llm.chat import ImageContent
    chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=f"receipt-{uuid.uuid4()}", system_message=_OCR_SYSTEM).with_model(*OCR_MODEL)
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
    except Exception:  # noqa: BLE001
        data = {}
    return _normalise_ocr(data if isinstance(data, dict) else {})


async def _ocr_log(actor_id: str, source: str, result: Optional[dict], ms: int, trip_id: Optional[str] = None, claim_id: Optional[str] = None,
                   file_id: Optional[str] = None, error: Optional[str] = None):
    """pt.370 — usage meter: one row per model call (source: read · receipt · bill)."""
    await db[OCR_LOG].insert_one({"at": _now(), "month": _now()[:7], "employee_id": actor_id, "source": source, "ok": bool(result and result.get("ok")),
                                  "error": error, "amount": (result or {}).get("amount"), "currency": (result or {}).get("currency"), "merchant": (result or {}).get("merchant"),
                                  "confidence": (result or {}).get("confidence"), "ms": ms, "model": OCR_MODEL[1], "est_cost_usd": OCR_EST_COST_USD if not error else 0,
                                  "trip_id": trip_id, "claim_id": claim_id, "file_id": file_id})
    await _ocr_cap_alerts()


# ───────────────────────── pt.371 — monthly OCR budget cap (Settings `ocr_monthly_cap`, 0 = unlimited) ─────────────────────────
OCR_ALERT_KIND = "ocr_cap"


async def _ocr_cap_state(s: dict, month: Optional[str] = None) -> dict:
    month = month or _now()[:7]
    cap = int(s.get("ocr_monthly_cap") or 0)
    used = await db[OCR_LOG].count_documents({"month": month})
    pct = int(round(100 * used / cap)) if cap else 0
    alerts = {}
    async for a in db["travel_alert_log"].find({"kind": OCR_ALERT_KIND, "month": month}, {"_id": 0, "level": 1, "at": 1}):
        alerts[str(a["level"])] = a["at"]
    return {"cap": cap, "used": used, "pct": pct, "reached": bool(cap and used >= cap), "warned_80": alerts.get("80"), "warned_100": alerts.get("100"),
            "remaining": max(0, cap - used) if cap else None}


async def _ocr_guard(s: dict):
    st = await _ocr_cap_state(s)
    if st["reached"]:
        raise HTTPException(status_code=429, detail=f"Monthly receipt-reading limit reached ({st['used']}/{st['cap']}) — type the amount instead. Admins can raise the cap in Travel → Settings → Receipt OCR usage")


async def _ocr_cap_alerts():
    """After every model call: tell the Operations Head + Finance head once at 80 % and once at 100 % of the month's cap."""
    try:
        s = await _settings()
        st = await _ocr_cap_state(s)
        if not st["cap"]:
            return
        level = 100 if st["used"] >= st["cap"] else 80 if st["used"] >= 0.8 * st["cap"] else None
        if not level or st.get(f"warned_{level}"):
            return
        month = _now()[:7]
        await db["travel_alert_log"].insert_one({"kind": OCR_ALERT_KIND, "month": month, "level": level, "used": st["used"], "cap": st["cap"], "at": _now(), "at_ts": _time.time()})
        from routes import travel_notify as tn
        heads = list(dict.fromkeys([str(x) for x in (s.get("operations_head_ids") or []) + (s.get("finance_head_ids") or [])]))
        if not heads:
            return
        head = "🧾 Receipt OCR cap reached" if level == 100 else "🧾 Receipt OCR at 80 % of the monthly cap"
        lead = (f"{st['used']} of {st['cap']} receipt reads used this month — travelers now type amounts by hand until next month or until the cap is raised (Travel → Settings → Receipt OCR usage)."
                if level == 100 else f"{st['used']} of {st['cap']} receipt reads used this month ({st['pct']} %). Est. cost so far ≈ ${st['used'] * OCR_EST_COST_USD:,.2f}. Raise the cap in Travel → Settings if needed.")
        link = f"{tn._base_url()}/api/portal?page=travel&route=/travel/settings"
        rows = [("Month", month), ("Reads used", f"{st['used']} / {st['cap']}"), ("Model", OCR_MODEL[1]), ("Est. cost", f"${st['used'] * OCR_EST_COST_USD:,.2f}")]
        tn.kick(tn.send_plain(kind="ocr_cap", people_rows=await tn.people(heads), head=head, lead=lead, wa_text=f"{head} | {lead} | Settings: {link}",
                              html=tn._html(head, lead, rows, "Open travel settings", link, "#B45309"), s=s, notif_type="travel_ocr_cap", ref_type="travel_settings", ref_id=None,
                              log={"number": f"ocr-cap-{level}-{month}"}))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("[ocr-cap] %s", e)


async def _ocr_file_later(file_id: str, data: bytes, actor_id: str, source: str, trip_id: str, claim_id: Optional[str] = None):
    """Background OCR for an uploaded receipt / bill → stored on the file doc as `ocr` (feeds the mismatch check)."""
    t0 = _time.time()
    try:
        res = await _ocr_bytes(data)
        await db[FILES].update_one({"file_id": file_id}, {"$set": {"ocr": {**res, "source": "server", "at": _now()}}})
        await _ocr_log(actor_id, source, res, int((_time.time() - t0) * 1000), trip_id, claim_id, file_id)
    except HTTPException as e:
        await db[FILES].update_one({"file_id": file_id}, {"$set": {"ocr": {"ok": False, "note": e.detail, "source": "server", "at": _now()}}})
        if e.status_code != 429:
            await _ocr_log(actor_id, source, None, int((_time.time() - t0) * 1000), trip_id, claim_id, file_id, error=str(e.detail))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("[receipt-ocr/bg] %s", e)


def _client_ocr(ocr_json: Optional[str]) -> Optional[dict]:
    """OCR result the app already obtained from /receipts/read (so the upload does not pay for a second read)."""
    if not ocr_json:
        return None
    try:
        d = json.loads(ocr_json)
        return {**_normalise_ocr({"merchant": d.get("merchant"), "date": d.get("date"), "total": d.get("amount"), "currency": d.get("currency"), "category": d.get("type"),
                                  "confidence": d.get("confidence"), "note": d.get("note")}), "source": "client", "at": _now()}
    except Exception:  # noqa: BLE001
        return None


def _receipt_check(item: dict, receipts: list, claim_cur: str) -> dict:
    """pt.370 — compare the line amount with what the receipt photo(s) say. Only same-currency, readable receipts count.
    pt.371 — a difference the traveler confirmed on submission is reported as `confirmed` (approver still sees both figures)."""
    read = [r.get("ocr") for r in receipts if (r.get("ocr") or {}).get("ok") and (r["ocr"].get("currency") in (None, claim_cur))]
    if not receipts:
        return {"status": "none"}
    if not read:
        return {"status": "unread", "note": "Receipt not readable yet"}
    total = round(sum(float(r.get("amount") or 0) for r in read), 2)
    amt = float(item.get("amount") or 0)
    diff = round(amt - total, 2)
    if abs(diff) <= max(0.5, 0.02 * max(amt, total)):
        return {"status": "match", "receipt_amount": total}
    words = f"Receipt says {claim_cur} {total:,.2f} — line is {claim_cur} {amt:,.2f} ({'over' if diff > 0 else 'under'} by {abs(diff):,.2f})"
    conf = item.get("mismatch_confirmed") or {}
    if conf and round(float(conf.get("receipt_amount") or 0), 2) == total and round(float(conf.get("line_amount") or 0), 2) == round(amt, 2):
        return {"status": "confirmed", "receipt_amount": total, "diff": diff, "currency": claim_cur, "confirmed_at": conf.get("at"),
                "note": f"Traveler confirmed the difference · {words}" + (f" — {conf['reason']}" if conf.get("reason") else "")}
    return {"status": "mismatch", "receipt_amount": total, "diff": diff, "currency": claim_cur, "note": words}


async def _guard_mismatches(c: dict, items: list):
    """pt.371 — Mismatch guard: a line whose amount differs from its receipt (pre-attached bill or receipts already on the line) is
    refused with 409 + the list, unless the traveler sent `confirm_mismatch` for it (then the confirmation is stored on the line)."""
    cur = c.get("currency") or "AED"
    bad = []
    for idx, i in enumerate(items):
        confirm = bool(i.pop("_confirm", False))
        q = {"$or": [{"claim_id": c["claim_id"], "item_id": i["item_id"]}], "deleted": {"$ne": True}}
        if i.get("bill_id"):
            q["$or"].append({"file_id": i["bill_id"], "trip_id": c["trip_id"], "employee_id": c["employee_id"], "from_bill": True, "claim_id": None})
        recs = await db[FILES].find(q, {"_id": 0, "ocr": 1, "file_id": 1}).to_list(20)
        chk = _receipt_check({**i, "mismatch_confirmed": None}, recs, cur)
        if chk["status"] != "mismatch":
            i.pop("mismatch_confirmed", None)
            continue
        if confirm:
            i["mismatch_confirmed"] = {"at": _now(), "line_amount": i["amount"], "receipt_amount": chk["receipt_amount"]}
        else:
            bad.append({"index": idx, "item_id": i["item_id"], "description": i.get("description"), "line_amount": i["amount"], "receipt_amount": chk["receipt_amount"],
                        "diff": chk["diff"], "currency": cur, "note": chk["note"]})
    if bad:
        raise HTTPException(status_code=409, detail={"code": "receipt_mismatch", "mismatches": bad,
                                                     "message": f"{len(bad)} line{'s' if len(bad) > 1 else ''} differ from the receipt — use the receipt amount or confirm your figure"})


@router.post("/receipts/read")
async def read_receipt(request: Request, file: UploadFile = File(...)):
    """pt.369 — vision OCR of a snapped receipt → merchant / date / total / currency to pre-fill a claim line.
    Returns ok:false with a note instead of failing when nothing readable is found."""
    actor, _s, _caps = await _ctx(request)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(raw) > 12 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Photo is too large (max 12 MB)")
    t0 = _time.time()
    try:
        res = await _ocr_bytes(raw)
    except HTTPException as e:
        if e.status_code not in (400, 429):
            await _ocr_log(str(actor["employee_id"]), "read", None, int((_time.time() - t0) * 1000), error=str(e.detail))
        raise
    await _ocr_log(str(actor["employee_id"]), "read", res, int((_time.time() - t0) * 1000))
    return res


@router.get("/ocr/usage")
async def ocr_usage(request: Request, month: Optional[str] = None):
    """pt.370 — admin meter: receipts read this month, by source, with an ESTIMATED LLM cost (OCR_EST_COST_USD per call)."""
    actor, s, caps = await _ctx(request)
    if not (caps["manage"] or caps["admin"] or caps["accounts"]):
        raise HTTPException(status_code=403, detail="Travel admins and Accounts only")
    month = month if month and re.fullmatch(r"\d{4}-\d{2}", month) else _now()[:7]
    rows = await db[OCR_LOG].find({"month": month}, {"_id": 0}).sort("at", -1).to_list(5000)
    by_source, by_day = {}, {}
    for r in rows:
        by_source[r.get("source") or "?"] = by_source.get(r.get("source") or "?", 0) + 1
        by_day[r["at"][:10]] = by_day.get(r["at"][:10], 0) + 1
    ok = sum(1 for r in rows if r.get("ok"))
    failed = sum(1 for r in rows if r.get("error"))
    months = sorted({r["month"] for r in await db[OCR_LOG].find({}, {"_id": 0, "month": 1}).to_list(20000)}, reverse=True)
    names = {p["employee_id"]: p.get("name") for p in await _people(list({r.get("employee_id") for r in rows if r.get("employee_id")}))}
    cap = await _ocr_cap_state(s, month)
    return {"month": month, "months": months or [month], "total": len(rows), "ok": ok, "unreadable": len(rows) - ok - failed, "failed": failed,
            "by_source": by_source, "by_day": [{"day": d, "n": n} for d, n in sorted(by_day.items())],
            "est_cost_usd": round(sum(float(r.get("est_cost_usd") or 0) for r in rows), 2), "per_call_est_usd": OCR_EST_COST_USD, "model": OCR_MODEL[1],
            "avg_ms": int(sum(int(r.get("ms") or 0) for r in rows) / len(rows)) if rows else 0,
            "cap": cap, "can_edit_cap": bool(caps["admin"] or caps["ops_head"]),
            "recent": [{**{k: r.get(k) for k in ("at", "source", "ok", "amount", "currency", "merchant", "confidence", "ms", "error", "employee_id")}, "name": names.get(r.get("employee_id"))} for r in rows[:15]]}


# ───────────────────────── pt.370 — early taxi bills: attach receipts to a local trip before the claim opens ─────────────────────────
def _bill_ok(doc: dict) -> Optional[str]:
    if doc.get("travel_mode") != "ground":
        return "Bills can be attached early on local (taxi) trips only"
    if doc.get("status") not in ("approved", "paid"):
        return "Bills can be attached once the local travel is approved"
    return None


def _bill_pub(f: dict) -> dict:
    return {**_file_pub(f), "used": bool(f.get("claim_id"))}


@router.get("/requests/{trip_id}/bills")
async def list_bills(trip_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    eid = str(actor["employee_id"])
    mine = bool(_line_of(doc, eid))
    q = {"trip_id": trip_id, "from_bill": True, "deleted": {"$ne": True}}
    if not (caps["manage"] or caps["admin"] or caps["accounts"] or caps["desk"]):
        q["employee_id"] = eid
    rows = await db[FILES].find(q, {"_id": 0}).sort("at", 1).to_list(100)
    nud = ((doc.get("reminders") or {}).get("bill_nudges") or {}).get(eid) or {}
    return {"bills": [_bill_pub(f) for f in rows], "can_add": mine and not _bill_ok(doc), "blocked": _bill_ok(doc) if mine else None,
            "claim_opens": _claimable(doc), "unused": sum(1 for f in rows if not f.get("claim_id") and f.get("employee_id") == eid),
            "nudge": {"count": int(nud.get("count") or 0), "last_at": nud.get("at")} if nud else None}


# ───────────────────────── pt.371 — evening bill reminder: bills attached, claim not filed ─────────────────────────
BILL_NUDGE_HOUR_UAE = 18
BILL_NUDGE_MAX = 5


async def run_bill_nudges(s: dict, force: bool = False, dry_run: bool = False) -> dict:
    """Every evening (18:00–20:00 UAE, once a day, max 5 per traveler per trip): a traveler on a local trip whose claim period is open,
    with taxi bills attached but no claim filed yet, gets a WhatsApp + in-app nudge."""
    from routes import travel_notify as tn
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    if not force and now.hour < BILL_NUDGE_HOUR_UAE:
        return {"skipped": f"before {BILL_NUDGE_HOUR_UAE}:00 UAE"}
    today = now.date().isoformat()
    out = {"trips": 0, "nudged": 0, "nudges": []}
    async for doc in db[REQ].find({"travel_mode": "ground", "status": "approved"}, {"_id": 0, "history": 0}):
        if _claimable(doc):
            continue
        out["trips"] += 1
        rem = (doc.get("reminders") or {}).get("bill_nudges") or {}
        upd = {}
        for line in _active_lines(doc):
            eid = line["employee_id"]
            prev = rem.get(eid) or {}
            if prev.get("day") == today or int(prev.get("count") or 0) >= BILL_NUDGE_MAX:
                continue
            bills = await db[FILES].find({"trip_id": doc["trip_id"], "employee_id": eid, "from_bill": True, "claim_id": None, "deleted": {"$ne": True}}, {"_id": 0, "ocr": 1}).to_list(50)
            if not bills:
                continue
            if await db[CLAIMS].find_one({"trip_id": doc["trip_id"], "employee_id": eid, "status": {"$in": list(OPEN)}}, {"_id": 1}):
                continue
            total = _r2(sum(float((b.get("ocr") or {}).get("amount") or 0) for b in bills if (b.get("ocr") or {}).get("ok")))
            cur = next((b["ocr"].get("currency") for b in bills if (b.get("ocr") or {}).get("ok") and b["ocr"].get("currency")), doc.get("currency") or "AED")
            n = int(prev.get("count") or 0) + 1
            head = f"🧾 File your taxi fare claim · {doc['number']}"
            lead = (f"You attached {len(bills)} taxi bill{'s' if len(bills) != 1 else ''}" + (f" ({cur} {total:,.2f})" if total else "") +
                    f" on your {doc.get('to_city') or 'local'} trip but no claim is filed yet. It takes a minute — the lines are pre-filled from your bills." +
                    (f" (reminder {n} of {BILL_NUDGE_MAX})" if n > 1 else ""))
            out["nudges"].append({"trip_id": doc["trip_id"], "number": doc["number"], "employee_id": eid, "name": line.get("name"), "bills": len(bills), "total": total, "currency": cur, "n": n})
            if not dry_run:
                await tn.dispatch(kind="bill_nudge", doc=doc, people_rows=await tn.people([eid]), head=head, lead=lead, link=tn.app_link(doc["trip_id"]), s=s,
                                  notif_type="travel_bill_nudge", cta="File the claim", tone="#B45309")
                upd[f"reminders.bill_nudges.{eid}"] = {"at": _now(), "day": today, "count": n}
            out["nudged"] += 1
        if upd:
            await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": upd})
    return out


@router.post("/bill-reminders/run")
async def bill_reminders_run(request: Request, dry_run: int = 0):
    actor, s, caps = await _ctx(request)
    if not caps["manage"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head or admins can run the bill reminders")
    return await run_bill_nudges(s, force=True, dry_run=bool(dry_run))


@router.post("/requests/{trip_id}/bills")
async def add_bill(trip_id: str, request: Request, file: UploadFile = File(...), ocr_json: Optional[str] = Form(None)):
    """Traveler snaps a taxi bill right after approval; it is read (OCR) and later becomes a claim line / receipt."""
    from routes.travel_desk import _store
    actor, s, caps = await _ctx(request)
    doc = await _get(trip_id, actor, caps, s)
    eid = str(actor["employee_id"])
    if not _line_of(doc, eid):
        raise HTTPException(status_code=403, detail="Only a traveler on this trip can attach bills")
    why = _bill_ok(doc)
    if why:
        raise HTTPException(status_code=400, detail=why)
    fdoc, data = await _store(f"bills/{trip_id}", file)
    fdoc.update({"trip_id": trip_id, "claim_id": None, "item_id": None, "employee_id": eid, "kind": "receipt", "label": "Taxi bill", "from_bill": True, "uploaded_by": _who(actor), "note": ""})
    ocr = _client_ocr(ocr_json)
    if ocr is None and (fdoc.get("content_type") or "") in _IMAGE_TYPES:
        t0 = _time.time()
        try:
            ocr = {**(await _ocr_bytes(data)), "source": "server", "at": _now()}
            await _ocr_log(eid, "bill", ocr, int((_time.time() - t0) * 1000), trip_id, file_id=fdoc["file_id"])
        except HTTPException as e:
            ocr = {"ok": False, "note": e.detail, "source": "server", "at": _now()}
            if e.status_code != 429:
                await _ocr_log(eid, "bill", None, int((_time.time() - t0) * 1000), trip_id, file_id=fdoc["file_id"], error=str(e.detail))
    if ocr:
        fdoc["ocr"] = ocr
    await db[FILES].insert_one(fdoc)
    fdoc.pop("_id", None)
    await db[REQ].update_one({"trip_id": trip_id}, {"$push": {"history": _hist(actor, "bill_attached", f"{fdoc['name']}" + (f" · {ocr['currency'] or ''} {ocr['amount']:,.2f}" if ocr and ocr.get("ok") else ""))}})
    return _bill_pub(fdoc)


@router.delete("/requests/{trip_id}/bills/{file_id}")
async def remove_bill(trip_id: str, file_id: str, request: Request):
    actor, s, caps = await _ctx(request)
    await _get(trip_id, actor, caps, s)
    f = await db[FILES].find_one({"trip_id": trip_id, "file_id": file_id, "from_bill": True, "deleted": {"$ne": True}}, {"_id": 0})
    if not f:
        raise HTTPException(status_code=404, detail="Bill not found")
    if f.get("employee_id") != str(actor["employee_id"]) and not caps["admin"]:
        raise HTTPException(status_code=403, detail="Only the traveler can remove their bill")
    if f.get("claim_id"):
        raise HTTPException(status_code=400, detail="This bill is already part of a claim")
    await db[FILES].update_one({"file_id": file_id}, {"$set": {"deleted": True, "deleted_at": _now(), "deleted_by": _who(actor)}})
    return {"ok": True}


async def _attach_bills(c: dict, actor: dict):
    """Claim lines carrying `bill_id` take over the pre-attached bill as their receipt."""
    for i in c.get("items") or []:
        bid = i.get("bill_id")
        if not bid:
            continue
        r = await db[FILES].update_one({"file_id": bid, "trip_id": c["trip_id"], "employee_id": c["employee_id"], "from_bill": True, "deleted": {"$ne": True}, "claim_id": None},
                                       {"$set": {"claim_id": c["claim_id"], "item_id": i["item_id"], "label": "Receipt"}})
        if r.modified_count:
            c["history"].append(_hist(actor, "receipt_added", "taxi bill attached earlier"))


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
    bills = []
    if doc.get("travel_mode") == "ground":
        from routes.travel import GROUND_MODES
        # pt.370 — taxi bills attached early become their own lines (OCR figures pre-filled); otherwise the estimate line
        bills = await db[FILES].find({"trip_id": trip_id, "employee_id": eid, "from_bill": True, "claim_id": None, "deleted": {"$ne": True}}, {"_id": 0}).sort("at", 1).to_list(50)
        for b in bills:
            o = b.get("ocr") or {}
            items.append({"type": o.get("type") or "taxi", "description": o.get("merchant") or f"{GROUND_MODES.get(doc.get('ground_mode'), 'Taxi')} bill · {b.get('name')}",
                          "date": o.get("date") or doc.get("depart_date"), "amount": _r2(o.get("amount")) if o.get("ok") else 0, "bill_id": b["file_id"], "bill_name": b.get("name"), "bill_ocr": o})
        if not bills:
            items.append({"type": "taxi", "description": f"{GROUND_MODES.get(doc.get('ground_mode'), 'Taxi')} · {doc.get('route') or ''}".strip(" ·"), "date": doc.get("depart_date"), "amount": _r2(doc.get("budget_estimate")) if len(_active_lines(doc)) == 1 else 0})
    open_claim = await db[CLAIMS].find_one({"trip_id": trip_id, "employee_id": eid, "status": {"$in": list(OPEN)}}, {"_id": 0, "claim_id": 1, "number": 1, "status": 1})
    return {"currency": cur, "items": items, "bills": len(bills), "advance": _r2(adv.get("amount")), "advance_currency": adv.get("currency") or cur, "blocked": _claimable(doc), "open_claim": open_claim,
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
        items.append({"item_id": i.item_id or str(uuid.uuid4()), "type": t, "description": str(i.description or "").strip()[:200] or ITEM_TYPES[t], "date": _parse_date(i.date), "amount": amt,
                      **({"bill_id": i.bill_id} if i.bill_id else {}), **({"_confirm": True} if i.confirm_mismatch else {})})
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
    await _guard_mismatches(c, c["items"])
    await _attach_bills(c, actor)
    await db[CLAIMS].insert_one({**c})
    c.pop("_id", None)
    await db[REQ].update_one({"trip_id": trip_id}, {"$push": {"history": _hist(actor, "claim_submitted", f"{c['number']} · {cur} {c['total']:,.2f}")}, "$set": {"updated_at": _now()}})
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
    await _guard_mismatches(c, c["items"])
    c.update({"status": "submitted", "submitted_at": _now(), "stage_since": _now(), "decision": None})
    c["history"].append(_hist(actor, "claim_resubmitted", f"{c['currency']} {c['total']:,.2f}"))
    await _attach_bills(c, actor)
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
async def upload_receipt(claim_id: str, request: Request, file: UploadFile = File(...), item_id: Optional[str] = None, ocr_json: Optional[str] = Form(None)):
    from routes.travel_desk import _store
    actor, s, caps = await _ctx(request)
    c = await db[CLAIMS].find_one({"claim_id": claim_id}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Claim not found")
    if c["employee_id"] != str(actor["employee_id"]) or c["status"] not in ("submitted", "returned"):
        raise HTTPException(status_code=403, detail="Receipts can be added by the traveler while the claim is open")
    if item_id and item_id not in {i["item_id"] for i in c["items"]}:
        raise HTTPException(status_code=400, detail="Unknown expense line")
    fdoc, data = await _store(f"claims/{claim_id}", file)
    fdoc.update({"trip_id": c["trip_id"], "claim_id": claim_id, "item_id": item_id, "employee_id": c["employee_id"], "kind": "receipt", "label": "Receipt", "uploaded_by": _who(actor), "note": ""})
    ocr = _client_ocr(ocr_json)
    if ocr:
        fdoc["ocr"] = ocr
    await db[FILES].insert_one(fdoc)
    if not ocr and (fdoc.get("content_type") or "") in _IMAGE_TYPES:
        # pt.370 — read the receipt in the background so the approver gets the mismatch check
        asyncio.create_task(_ocr_file_later(fdoc["file_id"], data, str(actor["employee_id"]), "receipt", c["trip_id"], claim_id))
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
