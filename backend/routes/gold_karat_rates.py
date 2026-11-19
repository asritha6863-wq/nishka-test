"""pt.550 — the day's gold rates per karat (24K / 22K / 18K / 14K, AED per gram), entered by whoever uploads the sales analysis
(a box after each upload until today's rates are saved; skipping is allowed, the box comes back). 24K also becomes the company
24K rate (Stock Turn). One row per UAE day in gold_karat_rates (+ a change log). Stock value everywhere = grams × that karat's rate.
On a Monday the first save sends the Monday stock report to management (helpers/stock_digest, scheduled-jobs mode)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.ai_stock_value import KARATS, rate_k, rates_of
from helpers.audit import log_audit
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api/gold-rates", tags=["gold-rates"])
UAE = timedelta(hours=4)
RATIO_BAND = (0.93, 1.08)   # a karat rate must sit near 24K × karat/24 (typo guard)


def uae_today():
    return (datetime.now(timezone.utc) + UAE).date()


async def can_enter(actor: dict) -> bool:
    """SuperAdmin / 007, or anyone with the Sales Analysis page (they upload the sales files)."""
    eid = str(actor.get("employee_id") or "")
    if is_full_access(eid, str(actor.get("role") or "")):
        return True
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "portal_access": 1}) or {}
    return "sales-analysis" in (u.get("portal_access") or [])


def check_rates(r: dict) -> dict:
    """{24: x, 22: …} → validated, or 400 with what to fix."""
    for k in KARATS:
        if not 0 < float(r.get(k) or 0) < 2000:
            raise HTTPException(status_code=400, detail=f"Enter the {k}K rate in AED per gram")
    if not r[24] > r[22] > r[18] > r[14]:
        raise HTTPException(status_code=400, detail="The rates must go down from 24K to 22K to 18K to 14K")
    for k in (22, 18, 14):
        exp = r[24] * k / 24
        if not RATIO_BAND[0] * exp <= r[k] <= RATIO_BAND[1] * exp:
            raise HTTPException(status_code=400, detail=f"The {k}K rate looks wrong — about AED {exp:,.2f} is expected (24K × {k}/24). Please check it.")
    return {k: round(float(r[k]), 2) for k in KARATS}


async def save_rates(rates: dict, actor: dict, day: str) -> None:
    from routes.sales_dashboard.stock_turn import _clear_stock_turn_cache
    import uuid
    now = datetime.now(timezone.utc).isoformat()
    eid, name = str(actor.get("employee_id") or ""), actor.get("name") or ""
    doc = await db.app_settings.find_one({"key": "gold_rate"}, {"_id": 0}) or {}
    prev24 = float(doc.get("rate_24k_aed_per_g") or 0)
    kr = {str(k): v for k, v in rates.items()}
    await db.app_settings.update_one({"key": "gold_rate"}, {"$set": {
        "key": "gold_rate", "rate_24k_aed_per_g": rates[24], "updated_at": now, "updated_by": eid, "karat_rates": kr, "karat_rates_date": day,
        "karat_rates_updated_at": now, "karat_rates_updated_by": eid, "karat_rates_updated_by_name": name}}, upsert=True)
    if rates[24] != prev24:
        await db.gold_rate_history.insert_one({"id": str(uuid.uuid4()), "scope": "global", "branch": None, "rate_24k_aed_per_g": rates[24],
                                               "prev_rate_24k_aed_per_g": prev24, "updated_by": eid, "updated_by_name": name, "updated_at": now, "source": "sales_upload"})
    await db.gold_karat_rates.update_one({"date": day}, {"$set": {"date": day, "rates": kr, "updated_at": now, "updated_by": eid, "updated_by_name": name},
                                                         "$setOnInsert": {"created_at": now}, "$push": {"log": {"at": now, "by": eid, "name": name, "rates": kr}}}, upsert=True)
    _clear_stock_turn_cache()


async def status(actor: dict) -> dict:
    from helpers.stock_digest import report_status
    d = uae_today().isoformat()
    row = await db.gold_karat_rates.find_one({"date": d}, {"_id": 0, "log": 0})
    last = row or await db.gold_karat_rates.find_one({}, {"_id": 0, "log": 0}, sort=[("date", -1)])
    doc = await db.app_settings.find_one({"key": "gold_rate"}, {"_id": 0}) or {}
    rates = rates_of(doc)
    prefill = {str(k): round(rate_k(k, rates), 2) for k in KARATS} if rates.get(24) else {}
    return {"date": d, "is_monday": uae_today().weekday() == 0, "entered_today": bool(row), "rates": (row or {}).get("rates") or prefill,
            "last": {"date": last["date"], "by_name": last.get("updated_by_name"), "rates": last.get("rates")} if last else None,
            "can_enter": await can_enter(actor), "monday_report": await report_status(d)}


class RatesIn(BaseModel):
    r24: float
    r22: float
    r18: float
    r14: float


@router.get("/today")
async def get_today(request: Request):
    return await status(current_actor(request))


@router.put("/today")
async def put_today(body: RatesIn, request: Request):
    from helpers.stock_digest import after_rates_saved
    actor = current_actor(request)
    if not await can_enter(actor):
        raise HTTPException(status_code=403, detail="Only the people who upload the sales analysis (or SuperAdmin / 007) can enter the gold rates")
    rates = check_rates({24: body.r24, 22: body.r22, 18: body.r18, 14: body.r14})
    day = uae_today()
    await save_rates(rates, actor, day.isoformat())
    await log_audit(employee_id=actor.get("employee_id"), action="gold_karat_rates", details="Gold rates " + day.strftime("%d/%m/%Y") + ": " + " · ".join(f"{k}K {v:,.2f}" for k, v in rates.items()))
    report = await after_rates_saved(str(actor.get("employee_id") or "")) if day.weekday() == 0 else None
    return {**await status(actor), "report": report}


@router.get("/history")
async def history(request: Request, limit: int = 30):
    current_actor(request)
    return {"rows": [r async for r in db.gold_karat_rates.find({}, {"_id": 0, "log": 0}).sort("date", -1).limit(max(1, min(limit, 120)))]}
