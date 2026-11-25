"""pt.385 — Scheme CRM backbone.

* Materialised `crm` fields on every POS scheme row (state / rank / streak / days overdue / months missed / amount due),
  recomputed server-side with ONE pipeline update — listings become indexed queries instead of 4,000-row downloads.
* Scheme follow-up desk for the in-charge employee (Permission Center → `scheme_followup`): only customers who need a
  call (pending first payment · due this week · overdue · stopped), call / WhatsApp logging, no incentive or closed lists.
* Automated WhatsApp nudge to customers 1–2 months overdue (policy-gated, default OFF).
* Weekly per-store overdue trend snapshots (overdue count / amount, recovered since last snapshot).
"""
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Body, HTTPException, Query, Request

from database import db
from helpers.branch_scope import normalize_branch
from helpers.email_settings import normalize_phone_intl
from helpers.permissions import verify_permission
from helpers.session_auth import current_actor
from routes.scheme_payouts import COMPLETED, ENDED, NUDGE_LOG, OPEN_STATES, _allowed_for, _iso, _now, load_policy, scheme_upload_recency
from routes.scheme_targets import BATCHES, COL, OVERDUE_GRACE_DAYS, _ddmm, _is_management, _today_uae

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Scheme CRM"])

FOLLOWUPS = "scheme_followups"
TREND = "scheme_trend_snapshots"
CRM_KEY = "scheme_crm_as_of"
RANK = {"overdue": 0, "due_soon": 1, "pending": 2, "lapsed": 3, "active": 4, "transferred": 5, "withdrawn": 6, "completed": 7}  # most recoverable first
CALL_STATES = ["overdue", "due_soon", "pending", "lapsed"]
REMINDED_DAYS = 7
DIRECT_LABEL = "Direct — no salesperson"  # pt.458 — a POS invoice saved with an empty 'Sale Person'
OVERRIDES = "scheme_seller_overrides"  # pt.458 — manager-assigned seller per invoice (survives re-uploads)
_indexed = False


def _aware(dt):
    """Motor returns naive UTC datetimes — make them comparable with _now()."""
    if isinstance(dt, datetime) and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _sig(pol: dict) -> str:
    return f"{pol['lapse_months']}|{pol['full_clawback_below_installments']}|{pol['half_clawback_below_installments']}|v598"


def _crm_pipeline(pol: dict, today: date) -> list:
    t = today.isoformat()
    lapse_days = int(pol["lapse_months"]) * 30
    full_below, half_below = int(pol["full_clawback_below_installments"]), int(pol["half_clawback_below_installments"])
    status = {"$toUpper": {"$trim": {"input": {"$ifNull": ["$pos_status", ""]}}}}
    paid = {"$ifNull": ["$installments_paid", 0]}
    npd = {"$cond": [{"$and": [{"$eq": [{"$type": "$next_payment_date"}, "string"]}, {"$gte": [{"$strLenCP": "$next_payment_date"}, 10]}]}, {"$substrCP": ["$next_payment_date", 0, 10]}, None]}
    npd_date = {"$dateFromString": {"dateString": "$$npd", "onError": None, "onNull": None}}
    today_date = {"$dateFromString": {"dateString": t}}
    ended = {"$or": [{"$in": ["$$st", sorted(ENDED)]}, {"$eq": ["$scheme_status", "Closed"]}]}
    completed = {"$or": [{"$in": ["$$st", sorted(COMPLETED)]}, {"$eq": ["$scheme_status", "Completed"]}]}
    state = {"$switch": {"branches": [
        {"case": {"$eq": ["$$st", "PENDING"]}, "then": "pending"},
        {"case": {"$and": [ended, {"$eq": ["$$st", "FUND TRANSFER"]}]}, "then": "transferred"},
        {"case": ended, "then": "withdrawn"},
        {"case": completed, "then": "completed"},
        {"case": {"$gte": ["$$days", lapse_days]}, "then": "lapsed"},
        {"case": {"$gt": ["$$days", 0]}, "then": "overdue"},
        {"case": {"$and": [{"$ne": ["$$dtd", None]}, {"$gte": ["$$dtd", 0]}, {"$lte": ["$$dtd", 7]}]}, "then": "due_soon"},
    ], "default": "active"}}
    # pt.490 — missed = instalments DUE by today (counted from the joining date) − instalments PAID. The POS column is not reliable:
    # the Overdue-only export puts the due count there, the full Installment Report the paid count. Rows without a joining date: days late.
    jd = {"$dateFromString": {"dateString": {"$substrCP": [{"$ifNull": ["$invoice_date", ""]}, 0, 10]}, "onError": None, "onNull": None}}
    elapsed = {"$subtract": [{"$add": [{"$multiply": [{"$subtract": [{"$year": today_date}, {"$year": "$$jd"}]}, 12]}, {"$subtract": [{"$month": today_date}, {"$month": "$$jd"}]}]},
                             {"$cond": [{"$lt": [{"$dayOfMonth": today_date}, {"$dayOfMonth": "$$jd"}]}, 1, 0]}]}
    total_n = {"$ifNull": ["$installments_total", 0]}
    due_so_far = {"$let": {"vars": {"n": {"$add": [elapsed, 1]}}, "in": {"$cond": [{"$gt": [total_n, 0]}, {"$min": ["$$n", total_n]}, "$$n"]}}}
    months = {"$cond": [{"$gt": ["$$days", 0]}, {"$let": {"vars": {"jd": jd}, "in": {"$cond": [{"$ne": ["$$jd", None]}, {"$max": [1, {"$subtract": [due_so_far, paid]}]},
                                                                                              {"$add": [{"$floor": {"$divide": ["$$days", 30]}}, 1]}]}}}, 0]}
    inst = {"$ifNull": ["$first_installment_amount", 0]}
    bal = {"$ifNull": ["$balance_amount", 0]}
    due_amt = {"$let": {"vars": {"raw": {"$multiply": [inst, "$$months"]}}, "in": {"$cond": [{"$gt": [bal, 0]}, {"$min": ["$$raw", bal]}, "$$raw"]}}}
    streak = {"$cond": [{"$in": ["$$state", ["pending", "withdrawn", "transferred"]]}, 0, {"$cond": [{"$gte": [paid, half_below]}, 6, {"$cond": [{"$gte": [paid, full_below]}, 3, 0]}]}]}
    rank = {"$switch": {"branches": [{"case": {"$eq": ["$$state", k]}, "then": v} for k, v in RANK.items()], "default": 9}}
    crm = {"$let": {"vars": {"st": status, "npd": npd}, "in": {"$let": {"vars": {
        "days": {"$cond": [{"$and": [{"$ne": ["$$npd", None]}, {"$lt": ["$$npd", t]}]}, {"$dateDiff": {"startDate": npd_date, "endDate": today_date, "unit": "day"}}, 0]},
        "dtd": {"$cond": [{"$ne": ["$$npd", None]}, {"$dateDiff": {"startDate": today_date, "endDate": npd_date, "unit": "day"}}, None]},
    }, "in": {"$let": {"vars": {"state": state, "months": months}, "in": {
        "state": "$$state", "rank": rank, "list_rank": {"$cond": [{"$eq": ["$$state", "pending"]}, 0, {"$add": [rank, 1]}]}, "days_overdue": "$$days", "months_missed": "$$months", "amount_due": due_amt, "streak": streak, "as_of": t}}}}}}}
    return [{"$set": {"crm": crm}}]


async def _ensure_indexes():
    global _indexed
    if _indexed:
        return
    try:
        await db[COL].create_index([("source", 1), ("crm.rank", 1), ("crm.days_overdue", -1)], name="scheme_crm_rank")
        await db[COL].create_index([("source", 1), ("crm.list_rank", 1), ("crm.days_overdue", -1)], name="scheme_crm_list_rank")   # pt.598
        await db[COL].create_index([("source", 1), ("store_branch", 1), ("crm.state", 1)], name="scheme_crm_branch_state")
        await db[COL].create_index([("source", 1), ("employee_id", 1)], name="scheme_employee")
        await db[FOLLOWUPS].create_index([("invoice_number", 1), ("at", -1)], name="followup_inv_at")
        await db[TREND].create_index([("as_of", 1), ("branch", 1)], name="trend_asof_branch", unique=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("scheme crm indexes: %s", e)
    _indexed = True


async def refresh_crm(pol: Optional[dict] = None, today: Optional[date] = None) -> int:
    """Recompute crm.* for every POS row with a single server-side pipeline update."""
    pol = pol or await load_policy()
    today = today or _today_uae()
    await _ensure_indexes()
    r = await db[COL].update_many({"source": "pos_report"}, _crm_pipeline(pol, today))
    await db.settings.update_one({"setting_type": CRM_KEY}, {"$set": {"setting_type": CRM_KEY, "as_of": today.isoformat(), "sig": _sig(pol), "at": _now()}}, upsert=True)
    return r.modified_count


async def ensure_crm_fresh(pol: Optional[dict] = None) -> dict:
    """crm.* is valid for one UAE day and one policy threshold set — refresh lazily when either changed."""
    pol = pol or await load_policy()
    t = _today_uae().isoformat()
    s = await db.settings.find_one({"setting_type": CRM_KEY}, {"_id": 0, "as_of": 1, "sig": 1})
    if s and s.get("as_of") == t and s.get("sig") == _sig(pol):
        return pol
    n = await refresh_crm(pol)
    logger.info("[scheme-crm] refreshed %s rows for %s", n, t)
    return pol


# ───────────────────────────── scope ─────────────────────────────
async def followup_scope(me: dict) -> dict:
    """Management → their stores. Follow-up employee (Permission Center `scheme_followup`) → own store, or all with `view_all`.
    pt.395 — a STORE HEAD (view-only customer access) is pinned to their customer store(s), whatever their director scope."""
    eid = str(me.get("employee_id") or "")
    from helpers.customer_access import store_head_branches
    sh = await store_head_branches(eid)
    if sh is not None:
        return {"ok": True, "allowed": sh, "mode": "store_head"}
    if _is_management(me):
        return {"ok": True, "allowed": await _allowed_for(me), "mode": "management"}
    if not await verify_permission(eid, "scheme_followup", "view"):
        return {"ok": False}
    if await verify_permission(eid, "scheme_followup", "view_all"):
        return {"ok": True, "allowed": None, "mode": "followup"}
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "branch_id": 1, "branch": 1}) or {}
    b = normalize_branch(str(u.get("branch_id") or u.get("branch") or ""))
    return {"ok": True, "allowed": {b} if b else set(), "mode": "followup"}


def _branch_filter(allowed: Optional[set], branch: Optional[str]) -> dict:
    q: dict = {}
    if branch:
        b = normalize_branch(branch)
        if allowed is not None and b not in allowed:
            raise HTTPException(status_code=403, detail="That store is outside your scope")
        q["store_branch"] = b
    elif allowed is not None:
        q["store_branch"] = {"$in": sorted(allowed)}
    return q


# ───────────────────────────── follow-up desk ─────────────────────────────
def _wa_text(d: dict, pol: dict, store_phone: str) -> str:
    crm = d.get("crm") or {}
    tpl = pol.get("overdue_nudge_template") or ""
    try:
        return tpl.format(customer=(d.get("customer_name") or "Customer").title(), scheme=(d.get("scheme_type") or "scheme").title(), amount=f"{float(d.get('first_installment_amount') or 0):,.0f}",
                          due=_ddmm(d.get("next_payment_date")) if d.get("next_payment_date") else "—", branch=(d.get("store_branch") or "").title(), seller=(d.get("employee_name") or "").title(),
                          months=int(crm.get("months_missed") or 0), amount_due=f"{float(crm.get('amount_due') or 0):,.0f}", store_phone=store_phone or "the showroom").strip()
    except (KeyError, IndexError, ValueError):
        return tpl


def _row(d: dict, pol: dict, contacts: dict) -> dict:
    crm = d.get("crm") or {}
    fu = d.get("followup") or {}
    mobile = normalize_phone_intl(d.get("mobile")) or ""
    phone = (contacts or {}).get(d.get("store_branch") or "") or ""
    text = _wa_text(d, pol, phone)
    last_at = _aware(fu.get("last_at"))
    reminded = bool(isinstance(last_at, datetime) and (_now() - last_at).days < REMINDED_DAYS)
    return {"invoice_number": d["invoice_number"], "customer": d.get("customer_name"), "mobile": mobile, "scheme_type": d.get("scheme_type"), "inst_amount": float(d.get("first_installment_amount") or 0),
            "paid_n": int(d.get("installments_paid") or 0), "total_n": d.get("installments_total"), "paid_amount": float(d.get("paid_amount") or 0), "balance": float(d.get("balance_amount") or 0),
            "joined": d.get("invoice_date"), "next_payment_date": d.get("next_payment_date"), "last_payment_date": d.get("last_installment_date"), "status": d.get("pos_status"),
            "state": crm.get("state"), "days_overdue": int(crm.get("days_overdue") or 0), "months_missed": int(crm.get("months_missed") or 0), "amount_due": round(float(crm.get("amount_due") or 0), 2),
            "branch": d.get("store_branch"), "seller": d.get("employee_name"), "seller_id": d.get("employee_id"), "store_phone": phone,
            "followup": {**{k: v for k, v in fu.items() if k != "last_at"}, "last_at": last_at.isoformat() if isinstance(last_at, datetime) else last_at, "reminded": reminded} if fu else {"reminded": False, "count": 0},
            "wa_text": text, "wa_link": f"https://wa.me/{mobile.lstrip('+')}?text={quote(text)}" if mobile else None, "tel": f"tel:{mobile}" if mobile else None}


@router.get("/scheme-followup")
async def followup_list(request: Request, bucket: str = Query("to_call"), branch: Optional[str] = Query(None), q: Optional[str] = Query(None),
                        limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    me = current_actor(request)
    scope = await followup_scope(me)
    if not scope["ok"]:
        raise HTTPException(status_code=403, detail="Scheme follow-up is not enabled for you — ask HR to grant it in the Permission Center")
    pol = await ensure_crm_fresh()
    base = {"source": "pos_report", "crm.state": {"$in": CALL_STATES}, **_branch_filter(scope["allowed"], branch)}
    if q:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        base["$or"] = [{"customer_name": rx}, {"mobile": rx}, {"invoice_number": rx}, {"employee_name": rx}]
    since = _now() - timedelta(days=REMINDED_DAYS)
    counts = {"to_call": 0, "due_soon": 0, "overdue": 0, "lapsed": 0, "pending": 0, "reminded": 0, "promised": 0}
    async for g in db[COL].aggregate([{"$match": base}, {"$group": {"_id": "$crm.state", "n": {"$sum": 1}, "reminded": {"$sum": {"$cond": [{"$gte": ["$followup.last_at", since]}, 1, 0]}},
                                                                   "promised": {"$sum": {"$cond": [{"$gte": [{"$ifNull": ["$followup.promised_date", ""]}, _iso(_today_uae())]}, 1, 0]}}}}]):
        counts[g["_id"]] = g["n"]
        counts["reminded"] += g["reminded"]
        counts["promised"] += g["promised"]
        counts["to_call"] += g["n"] - g["reminded"]
    f = dict(base)
    if bucket == "reminded":
        f["followup.last_at"] = {"$gte": since}
    elif bucket == "to_call":
        f["$and"] = [{"$or": [{"followup.last_at": {"$exists": False}}, {"followup.last_at": {"$lt": since}}]}]
    elif bucket == "promised":
        f["followup.promised_date"] = {"$gte": _iso(_today_uae())}
    elif bucket in CALL_STATES:
        f["crm.state"] = bucket
    total = await db[COL].count_documents(f)
    docs = await db[COL].find(f, {"_id": 0, "incentive": 0, "paid_history": 0, "row_hash": 0}).sort([("crm.rank", 1), ("crm.days_overdue", -1), ("next_payment_date", 1)]).skip(offset).limit(limit).to_list(None)
    contacts = pol.get("store_contacts") or {}
    last = await db[BATCHES].find_one({}, {"_id": 0, "uploaded_at": 1, "report_as_of": 1}, sort=[("uploaded_at", -1)])
    if last and isinstance(last.get("uploaded_at"), datetime):
        last["uploaded_at"] = last["uploaded_at"].isoformat()
    branches = sorted(b for b in await db[COL].distinct("store_branch", {"source": "pos_report", **_branch_filter(scope["allowed"], None)}) if b)
    return {"rows": [_row(d, pol, contacts) for d in docs], "total": total, "counts": counts, "bucket": bucket, "mode": scope["mode"], "branches": branches, "report": last,
            "today": _iso(_today_uae()), "can_edit": scope["mode"] in ("management", "store_head") or await verify_permission(str(me.get("employee_id") or ""), "scheme_followup", "edit"),
            "auto_nudge": {"enabled": bool(pol.get("overdue_nudge_enabled")), "max_months": pol.get("overdue_nudge_max_months"), "every_days": pol.get("overdue_nudge_every_days")}}


# ───────────────────────── pt.390 — Scheme Customers module (portal): upload recency ─────────────────────────
@router.get("/scheme-customers/upload-history")
async def scheme_customers_upload_history(request: Request, limit: int = Query(10, ge=1, le=100)):
    me = current_actor(request)
    scope = await followup_scope(me)
    if not scope["ok"]:
        from helpers.customer_access import can_upload_customer_data
        if not await can_upload_customer_data(me):
            raise HTTPException(status_code=403, detail="Scheme Customers is not enabled for you")
    return await scheme_upload_recency(limit)


@router.get("/scheme-customers/sellers")
async def scheme_seller_leaderboard(request: Request, branch: Optional[str] = Query(None),
                                    month: Optional[str] = Query(None, description="pt.456 — YYYY-MM: rank by schemes JOINED in that month")):
    """pt.391 — per-seller leaderboard: running schemes, on-time ratio (up-to-date ÷ (up-to-date + overdue/stopped)), amount due, paid.
    Ranked by on-time ratio, then running count. Store-scoped like the customer list.
    pt.456 — `month=YYYY-MM` switches to the MONTH LEADER: who opened the most new schemes (and value) that month; the
    response always carries `months` (recent months with joiners) so the UI can offer the picker. A blank POS 'Sale Person'
    is named for what it is ("No salesperson on POS invoice", `unknown: true`) instead of a bare dash; a POS name that is not
    linked to an employee is flagged `unlinked: true`."""
    me = current_actor(request)
    my_id = str(me.get("employee_id") or "")
    scope = await followup_scope(me)
    if not scope["ok"]:
        # pt.392 — a salesperson sees the leaderboard of their OWN store (their rank on the shop floor)
        u = await db.users.find_one({"employee_id": my_id}, {"_id": 0, "branch_id": 1, "branch": 1}) or {}
        mine = {normalize_branch(b) for b in await db[COL].distinct("store_branch", {"source": "pos_report", "employee_id": my_id}) if b}
        home = normalize_branch(str(u.get("branch_id") or u.get("branch") or ""))
        allowed = mine | ({home} if home else set())
        if not allowed:
            raise HTTPException(status_code=403, detail="No scheme store found for you")
        scope = {"ok": True, "allowed": allowed, "mode": "seller"}
        branch = None
    await ensure_crm_fresh()
    match = {"source": "pos_report", **_branch_filter(scope["allowed"], branch)}
    # months that have joiners (newest first) — for the month picker
    months = []
    async for g in db[COL].aggregate([{"$match": {**match, "invoice_date": {"$type": "string"}}},
                                      {"$group": {"_id": {"$substr": ["$invoice_date", 0, 7]}, "n": {"$sum": 1}}},
                                      {"$sort": {"_id": -1}}, {"$limit": 12}]):
        if g["_id"] and len(g["_id"]) == 7:
            months.append({"month": g["_id"], "joined": g["n"]})
    month = (month or "").strip()[:7] or None
    if month and not (len(month) == 7 and month[4] == "-" and month[:4].isdigit() and month[5:].isdigit()):
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    if month:
        match = {**match, "invoice_date": {"$gte": f"{month}-01", "$lte": f"{month}-31"}}
    st = {"$ifNull": ["$crm.state", "active"]}
    pipeline = [{"$match": match}, {"$group": {
        "_id": {"id": {"$ifNull": ["$employee_id", ""]}, "name": {"$ifNull": ["$employee_name", "$sales_person_raw"]}},
        "branches": {"$addToSet": "$store_branch"}, "total": {"$sum": 1},
        "running": {"$sum": {"$cond": [{"$in": [st, OPEN_STATES]}, 1, 0]}},
        "on_time": {"$sum": {"$cond": [{"$in": [st, ["active", "due_soon"]]}, 1, 0]}},
        "overdue": {"$sum": {"$cond": [{"$in": [st, ["overdue", "lapsed"]]}, 1, 0]}},
        "pending": {"$sum": {"$cond": [{"$eq": [st, "pending"]}, 1, 0]}},
        "completed": {"$sum": {"$cond": [{"$eq": [st, "completed"]}, 1, 0]}},
        "closed": {"$sum": {"$cond": [{"$in": [st, ["withdrawn", "transferred"]]}, 1, 0]}},
        "amount_due": {"$sum": {"$cond": [{"$in": [st, OPEN_STATES]}, {"$ifNull": ["$crm.amount_due", 0]}, 0]}},
        "paid_amount": {"$sum": {"$ifNull": ["$paid_amount", 0]}},
        "scheme_value": {"$sum": {"$ifNull": ["$total_scheme_value", 0]}},
        "last_joined": {"$max": "$invoice_date"},
    }}]
    rows = []
    async for g in db[COL].aggregate(pipeline):
        denom = g["on_time"] + g["overdue"]
        ratio = round(g["on_time"] / denom * 100, 1) if denom else None
        sid = g["_id"]["id"] or ""
        raw_name = (g["_id"]["name"] or "").strip()
        unknown = not sid and not raw_name
        rows.append({"seller_id": sid, "seller": raw_name if raw_name else DIRECT_LABEL,
                     "unknown": unknown, "unlinked": bool(raw_name) and not sid,
                     "branch": " / ".join(sorted(b for b in g["branches"] if b)), "total": g["total"],
                     "running": g["running"], "on_time": g["on_time"], "overdue": g["overdue"], "pending": g["pending"], "completed": g["completed"], "closed": g["closed"],
                     "on_time_pct": ratio, "amount_due": round(float(g["amount_due"] or 0), 2), "paid_amount": round(float(g["paid_amount"] or 0), 2),
                     "scheme_value": round(float(g["scheme_value"] or 0), 2), "last_joined": g["last_joined"]})
    MIN_RATED = 5
    if month:
        # month leader: most new schemes opened, then value; the unknown / unlinked rows go to the bottom
        rows.sort(key=lambda r: (1 if (r["unknown"] or r["unlinked"]) else 0, -r["total"], -r["scheme_value"], r["seller"]))
    else:
        # sellers with fewer than MIN_RATED rated schemes (up-to-date + overdue) rank below the rest — a 1-for-1 record is not a 100% seller
        rows.sort(key=lambda r: (1 if r["unknown"] else 0, 0 if (r["on_time"] + r["overdue"]) >= MIN_RATED else 1,
                                 -(r["on_time_pct"] if r["on_time_pct"] is not None else -1), -r["running"], r["seller"]))
    for r in rows:
        r["rated"] = r["on_time"] + r["overdue"]
        r["small_sample"] = r["rated"] < MIN_RATED
    my_rank = None
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["is_me"] = bool(my_id) and r["seller_id"] == my_id
        if r["is_me"]:
            my_rank = i
    tot_on, tot_over = sum(r["on_time"] for r in rows), sum(r["overdue"] for r in rows)
    unknown_rows = [r for r in rows if r["unknown"]]
    return {"rows": rows, "total_sellers": len(rows), "min_rated": MIN_RATED, "mode": scope["mode"], "me": my_id, "my_rank": my_rank,
            "month": month, "months": months, "ranking": "joined" if month else "on_time",
            "leader": next(({"seller": r["seller"], "seller_id": r["seller_id"], "joined": r["total"], "scheme_value": r["scheme_value"]}
                            for r in rows if not (r["unknown"] or r["unlinked"])), None) if month else None,
            "unknown_seller": {"total": sum(r["total"] for r in unknown_rows), "branches": unknown_rows[0]["branch"] if unknown_rows else "",
                               "hint": "The POS invoice was saved with the 'Sale Person' field empty, so these schemes count for the store, not a seller. "
                                       "A store manager can assign the salesperson from the customer list (Direct filter → Assign) — the assignment is kept on every future upload."} if unknown_rows else None,
            "stores": sorted(scope["allowed"]) if scope["allowed"] is not None else None,
            "totals": {"running": sum(r["running"] for r in rows), "on_time": tot_on, "overdue": tot_over, "joined": sum(r["total"] for r in rows),
                       "scheme_value": round(sum(r["scheme_value"] for r in rows), 2),
                       "on_time_pct": round(tot_on / (tot_on + tot_over) * 100, 1) if (tot_on + tot_over) else None, "amount_due": round(sum(r["amount_due"] for r in rows), 2)}}


# ── pt.458 — Direct (no salesperson) schemes: a store manager assigns the seller ──
async def _assign_scope(me: dict) -> set | None:
    """Store managers / directors (their stores), store heads (pinned stores) and HO (None = every store) may assign."""
    scope = await followup_scope(me)
    if not scope.get("ok") or scope.get("mode") not in ("management", "store_head"):
        raise HTTPException(status_code=403, detail="Only a store manager, director or head office can assign the salesperson")
    return scope["allowed"]


def _in_scope(allowed: set | None, branch: str) -> bool:
    return allowed is None or normalize_branch(branch or "") in allowed


@router.get("/scheme-customers/assignable-sellers")
async def assignable_sellers(request: Request, branch: str = Query(...)):
    """Active staff of one store (the people a Direct scheme can be credited to)."""
    allowed = await _assign_scope(current_actor(request))
    b = normalize_branch(branch)
    if not _in_scope(allowed, b):
        raise HTTPException(status_code=403, detail="That store is outside your scope")
    rows = []
    async for u in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}},
                                 {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "branch": 1, "salesperson_codes": 1}):
        if normalize_branch(str(u.get("branch_id") or u.get("branch") or "")) != b:
            continue
        rows.append({"employee_id": u["employee_id"], "name": u.get("name", ""), "designation": u.get("designation", ""), "pos_codes": u.get("salesperson_codes") or []})
    rows.sort(key=lambda r: r["name"])
    return {"branch": b, "rows": rows}


@router.post("/scheme-customers/{invoice}/assign-seller")
async def assign_seller(request: Request, invoice: str, body: dict = Body(...)):
    """Credit a scheme to a salesperson (empty employee_id = back to Direct). Stored on the row AND in `scheme_seller_overrides`,
    which the POS import applies on every upload — so the assignment is never lost when the report is re-uploaded."""
    me = current_actor(request)
    allowed = await _assign_scope(me)
    doc = await db[COL].find_one({"invoice_number": invoice, "source": "pos_report"},
                                 {"_id": 0, "invoice_number": 1, "store_branch": 1, "employee_id": 1, "employee_name": 1, "sales_person_raw": 1, "customer_name": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Scheme customer not found")
    if not _in_scope(allowed, doc.get("store_branch") or ""):
        raise HTTPException(status_code=403, detail="That customer's store is outside your scope")
    eid = str((body or {}).get("employee_id") or "").strip()
    now = datetime.now(timezone.utc)
    my_id = str(me.get("employee_id") or "")
    if eid:
        if eid == (doc.get("employee_id") or ""):
            return {"invoice_number": invoice, "seller_id": eid, "seller": doc.get("employee_name"), "direct": False, "assigned": bool(await db[OVERRIDES].find_one({"invoice_number": invoice})), "unchanged": True}
        u = await db.users.find_one({"employee_id": eid, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "branch": 1})
        if not u:
            raise HTTPException(status_code=404, detail="That employee was not found or is not active")
        from helpers.salesperson_match import normalize_person_name
        name = normalize_person_name(u.get("name") or "")
        assigned = {"by": my_id, "by_name": me.get("name"), "at": now, "previous_raw": doc.get("sales_person_raw") or "", "previous_id": doc.get("employee_id") or ""}
        await db[OVERRIDES].update_one({"invoice_number": invoice}, {"$set": {"invoice_number": invoice, "employee_id": eid, "employee_name": name, "store_branch": doc.get("store_branch"),
                                                                             "by": my_id, "by_name": me.get("name"), "at": now}}, upsert=True)
        await db[COL].update_one({"invoice_number": invoice}, {"$set": {"employee_id": eid, "employee_name": name, "seller_assigned": assigned}})
        detail = f"Scheme {invoice} ({doc.get('customer_name') or ''}, {doc.get('store_branch') or ''}) credited to {name} ({eid}) — was {doc.get('employee_name') or 'Direct'}"
    else:
        from helpers.salesperson_match import normalize_person_name, resolve_salesperson_codes
        raw = doc.get("sales_person_raw") or ""
        hit = (await resolve_salesperson_codes(db, [raw]) if raw else {}).get(raw) or {}
        eid_back, name = str(hit.get("code") or ""), normalize_person_name(hit.get("name") or raw)
        await db[OVERRIDES].delete_one({"invoice_number": invoice})
        await db[COL].update_one({"invoice_number": invoice}, {"$set": {"employee_id": eid_back, "employee_name": name}, "$unset": {"seller_assigned": ""}})
        name, eid = name, eid_back
        detail = f"Scheme {invoice} ({doc.get('customer_name') or ''}) set back to {name or 'Direct'} (POS value) — was {doc.get('employee_name') or 'Direct'}"
    from helpers.audit import log_audit
    await log_audit(employee_id=my_id, action="scheme_seller_assigned", details=detail)
    try:
        from routes.sales_dashboard.targets import _PR_CACHE
        _PR_CACHE.clear()
    except Exception:  # noqa: BLE001
        pass
    return {"invoice_number": invoice, "seller_id": eid, "seller": name or DIRECT_LABEL, "direct": not eid and not name, "assigned": bool(eid)}


async def seller_overrides_for(invoices: List[str]) -> Dict[str, dict]:
    """invoice → {employee_id, employee_name} for the POS import (pt.458)."""
    if not invoices:
        return {}
    return {o["invoice_number"]: o async for o in db[OVERRIDES].find({"invoice_number": {"$in": invoices}}, {"_id": 0, "invoice_number": 1, "employee_id": 1, "employee_name": 1, "by": 1, "by_name": 1, "at": 1})}


@router.post("/scheme-followup/{invoice}/log")
async def followup_log(request: Request, invoice: str, body: dict = Body(...)):
    me = current_actor(request)
    scope = await followup_scope(me)
    if not scope["ok"] or not (scope["mode"] in ("management", "store_head") or await verify_permission(str(me.get("employee_id") or ""), "scheme_followup", "edit")):
        raise HTTPException(status_code=403, detail="Not permitted to log follow-ups")
    doc = await db[COL].find_one({"invoice_number": invoice, "source": "pos_report"}, {"_id": 0, "customer_name": 1, "store_branch": 1, "employee_name": 1, "followup": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Scheme not found")
    if scope["allowed"] is not None and normalize_branch(doc.get("store_branch") or "") not in scope["allowed"]:
        raise HTTPException(status_code=403, detail="That customer is outside your store")
    channel = str(body.get("channel") or "call").lower()
    if channel not in ("call", "whatsapp", "visit"):
        raise HTTPException(status_code=400, detail="channel must be call, whatsapp or visit")
    outcome = str(body.get("outcome") or "reached").lower()
    if outcome not in ("reached", "no_answer", "promised", "will_close", "wrong_number", "paid"):
        raise HTTPException(status_code=400, detail="outcome must be reached, no_answer, promised, will_close, wrong_number or paid")
    promised = str(body.get("promised_date") or "").strip()[:10] or None
    if promised:
        try:
            date.fromisoformat(promised)
        except ValueError:
            raise HTTPException(status_code=400, detail="promised_date must be YYYY-MM-DD")
    now = _now()
    entry = {"followup_id": str(uuid.uuid4()), "invoice_number": invoice, "customer": doc.get("customer_name"), "branch": doc.get("store_branch"), "seller": doc.get("employee_name"),
             "channel": channel, "outcome": outcome, "note": str(body.get("note") or "").strip()[:500], "promised_date": promised,
             "by": str(me.get("employee_id") or ""), "by_name": str(me.get("name") or ""), "at": now}
    await db[FOLLOWUPS].insert_one(dict(entry))
    await db[COL].update_one({"invoice_number": invoice}, {"$set": {"followup.last_at": now, "followup.by": entry["by"], "followup.by_name": entry["by_name"], "followup.channel": channel,
                                                                   "followup.outcome": outcome, "followup.note": entry["note"], "followup.promised_date": promised}, "$inc": {"followup.count": 1}})
    entry["at"] = now.isoformat()
    return {"success": True, "followup": entry}


@router.get("/scheme-followup/{invoice}/history")
async def followup_history(request: Request, invoice: str):
    me = current_actor(request)
    scope = await followup_scope(me)
    if not scope["ok"]:
        raise HTTPException(status_code=403, detail="Not permitted")
    d = await db[COL].find_one({"invoice_number": invoice, "source": "pos_report"}, {"_id": 0, "store_branch": 1})
    if not d:
        raise HTTPException(status_code=404, detail="Scheme not found")
    if scope["allowed"] is not None and (d.get("store_branch") or "") not in scope["allowed"]:
        raise HTTPException(status_code=403, detail="That customer is outside your store")
    rows = await db[FOLLOWUPS].find({"invoice_number": invoice}, {"_id": 0}).sort("at", -1).limit(50).to_list(None)
    for r in rows:
        if isinstance(r.get("at"), datetime):
            r["at"] = _aware(r["at"]).isoformat()  # pt.391 — always timezone-aware so clients don't read UTC as local time
    nudges = await db[NUDGE_LOG].find({"invoice_number": invoice}, {"_id": 0, "at": 1, "ok": 1, "kind": 1, "due": 1, "result": 1}).sort("at", -1).limit(20).to_list(None)
    for n in nudges:
        if isinstance(n.get("at"), datetime):
            n["at"] = _aware(n["at"]).isoformat()
    return {"followups": rows, "auto_nudges": nudges}


# ───────────────────────────── automated overdue WhatsApp nudge ─────────────────────────────
async def run_overdue_nudges(dry_run: bool = False, by: str = "scheduler", branches: Optional[set] = None) -> dict:
    """Customers 1–2 months overdue (policy max) get a polite WhatsApp with the amount due + store contact, at most once per `every_days`."""
    pol = await ensure_crm_fresh()
    if not pol.get("overdue_nudge_enabled") and not dry_run:
        return {"skipped": True, "reason": "overdue customer nudges are switched off in the scheme policy"}
    from routes.scheme_auto_reminders import auto_enabled
    if not dry_run and await auto_enabled():  # pt.491 — the automatic reminders replace this nudge
        return {"skipped": True, "reason": "the automatic scheme reminders (Scheme Customers) are on"}
    from routes.whatsapp_service import send_whatsapp_text
    every = int(pol.get("overdue_nudge_every_days") or 14)
    since = _now() - timedelta(days=every)
    q = {"source": "pos_report", "crm.state": "overdue", "crm.days_overdue": {"$gte": int(pol.get("overdue_nudge_from_days") or OVERDUE_GRACE_DAYS)},
         "crm.months_missed": {"$lte": int(pol.get("overdue_nudge_max_months") or 2)}, "mobile": {"$nin": [None, ""]}, **_branch_filter(branches, None)}
    docs = await db[COL].find(q, {"_id": 0, "incentive": 0, "paid_history": 0, "row_hash": 0}).sort([("crm.days_overdue", -1)]).to_list(None)
    recent = {r["invoice_number"] async for r in db[NUDGE_LOG].find({"kind": "overdue", "at": {"$gte": since}}, {"_id": 0, "invoice_number": 1})}
    contacts = pol.get("store_contacts") or {}
    cap = int(pol.get("overdue_nudge_daily_cap") or 0)
    sent, skipped, failed, capped = [], 0, 0, 0
    for d in docs:
        fu_last = _aware((d.get("followup") or {}).get("last_at"))
        if d["invoice_number"] in recent or (isinstance(fu_last, datetime) and fu_last >= since):
            skipped += 1
            continue
        mobile = normalize_phone_intl(d.get("mobile"))
        if not mobile:
            skipped += 1
            continue
        if cap and len(sent) >= cap:
            capped += 1
            continue
        text = _wa_text(d, pol, (contacts or {}).get(d.get("store_branch") or "") or "")
        crm = d.get("crm") or {}
        row = {"invoice_number": d["invoice_number"], "customer": d.get("customer_name"), "mobile": mobile[-4:].rjust(len(mobile), "•"), "branch": d.get("store_branch"), "seller": d.get("employee_name"),
               "days_overdue": int(crm.get("days_overdue") or 0), "months_missed": int(crm.get("months_missed") or 0), "amount_due": round(float(crm.get("amount_due") or 0), 2), "due": d.get("next_payment_date")}
        if not dry_run:
            try:
                r = await send_whatsapp_text(mobile, text, context={"module": "routes.scheme_crm", "kind": "scheme_overdue_nudge", "invoice_number": d["invoice_number"]})
                ok = bool(r.get("success"))
            except Exception as e:  # noqa: BLE001
                ok, r = False, {"error": str(e)}
            row["result"] = "sent" if ok else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            failed += 0 if ok else 1
            await db[NUDGE_LOG].insert_one({**row, "kind": "overdue", "mobile_full": mobile, "text": text, "at": _now(), "by": by, "ok": ok})
            if ok:
                await db[COL].update_one({"invoice_number": d["invoice_number"]}, {"$set": {"followup.last_at": _now(), "followup.by": "auto", "followup.by_name": "WhatsApp (auto)", "followup.channel": "whatsapp_auto",
                                                                                           "followup.outcome": "sent", "followup.note": ""}, "$inc": {"followup.count": 1}})
        sent.append(row)
    res = {"at": _now().isoformat(), "dry_run": dry_run, "candidates": len(docs), "sent": len(sent), "skipped": skipped, "failed": failed, "left_for_next_days": capped, "daily_cap": cap, "rows": sent[:60], "by": by,
           "amount_due": round(sum(x["amount_due"] for x in sent), 2), "sample_text": _wa_text(docs[0], pol, (contacts or {}).get(docs[0].get("store_branch") or "") or "") if docs else None}
    if not dry_run:
        await db.settings.update_one({"setting_type": "scheme_overdue_nudge_last_run"}, {"$set": {"setting_type": "scheme_overdue_nudge_last_run", "run": res}}, upsert=True)
    return res


@router.post("/scheme-overdue-nudges/run")
async def overdue_nudges_run(request: Request, dry_run: bool = Query(True), branch: Optional[str] = Query(None)):
    me = current_actor(request)
    if not _is_management(me):
        raise HTTPException(status_code=403, detail="Not permitted")
    allowed = await _allowed_for(me)
    want = {normalize_branch(branch)} if branch else None
    if allowed is not None:
        want = (want & allowed) if want else allowed
        if not want:
            raise HTTPException(status_code=403, detail="That store is outside your scope")
    return await run_overdue_nudges(dry_run=dry_run, by=str(me.get("employee_id") or ""), branches=want)


# ───────────────────────────── store overdue trend ─────────────────────────────
async def snapshot_trend(as_of: Optional[str] = None) -> List[dict]:
    """One row per store per report date: overdue customers / amount, stopped 3+, due this week, active; recovered vs the previous snapshot."""
    await ensure_crm_fresh()
    as_of = as_of or _iso(_today_uae())
    if as_of > _iso(_today_uae()):
        return []  # QA / future-dated uploads never become trend points
    rows = await db[COL].aggregate([{"$match": {"source": "pos_report"}}, {"$group": {
        "_id": "$store_branch", "customers": {"$sum": 1},
        "overdue": {"$sum": {"$cond": [{"$in": ["$crm.state", ["overdue", "lapsed"]]}, 1, 0]}},
        "overdue_amount": {"$sum": {"$cond": [{"$in": ["$crm.state", ["overdue", "lapsed"]]}, "$crm.amount_due", 0]}},
        "lapsed": {"$sum": {"$cond": [{"$eq": ["$crm.state", "lapsed"]}, 1, 0]}},
        "overdue_1_2": {"$sum": {"$cond": [{"$eq": ["$crm.state", "overdue"]}, 1, 0]}},
        "due_soon": {"$sum": {"$cond": [{"$eq": ["$crm.state", "due_soon"]}, 1, 0]}},
        "active": {"$sum": {"$cond": [{"$in": ["$crm.state", ["active", "due_soon"]]}, 1, 0]}},
        "pending": {"$sum": {"$cond": [{"$eq": ["$crm.state", "pending"]}, 1, 0]}},
        "closed": {"$sum": {"$cond": [{"$in": ["$crm.state", ["transferred", "withdrawn"]]}, 1, 0]}},
        "completed": {"$sum": {"$cond": [{"$eq": ["$crm.state", "completed"]}, 1, 0]}},
        "overdue_invoices": {"$push": {"$cond": [{"$in": ["$crm.state", ["overdue", "lapsed"]]}, {"i": "$invoice_number", "a": "$crm.amount_due"}, "$$REMOVE"]}},
    }}]).to_list(None)
    out = []
    for r in rows:
        branch = r["_id"] or "—"
        prev = await db[TREND].find_one({"branch": branch, "as_of": {"$lt": as_of}}, {"_id": 0, "overdue_invoices": 1, "as_of": 1}, sort=[("as_of", -1)])
        recovered_n = recovered_amt = 0.0
        if prev and prev.get("overdue_invoices"):
            still = {x["i"] for x in r["overdue_invoices"]}
            prev_map = {x["i"]: float(x.get("a") or 0) for x in prev["overdue_invoices"]}
            moved = [i for i in prev_map if i not in still]
            if moved:
                # recovered = previously overdue and now paying / completed (not closed by withdrawal or transfer)
                ok = {d["invoice_number"] async for d in db[COL].find({"invoice_number": {"$in": moved}, "crm.state": {"$in": ["active", "due_soon", "completed"]}}, {"_id": 0, "invoice_number": 1})}
                recovered_n = len(ok)
                recovered_amt = round(sum(prev_map[i] for i in ok), 2)
        snap = {"as_of": as_of, "branch": branch, "customers": r["customers"], "overdue": r["overdue"], "overdue_amount": round(float(r["overdue_amount"] or 0), 2), "lapsed": r["lapsed"],
                "overdue_1_2": r["overdue_1_2"], "due_soon": r["due_soon"], "active": r["active"], "pending": r["pending"], "closed": r["closed"], "completed": r["completed"],
                "recovered": recovered_n, "recovered_amount": recovered_amt, "prev_as_of": (prev or {}).get("as_of"), "overdue_invoices": r["overdue_invoices"], "taken_at": _now()}
        await db[TREND].update_one({"as_of": as_of, "branch": branch}, {"$set": snap}, upsert=True)
        snap.pop("overdue_invoices", None)
        snap["taken_at"] = snap["taken_at"].isoformat()
        out.append(snap)
    return out


@router.get("/scheme-trend")
async def scheme_trend(request: Request, weeks: int = Query(12, ge=1, le=52)):
    me = current_actor(request)
    scope = await followup_scope(me)  # pt.392 — same scope as Scheme Customers (management or follow-up permission)
    if not scope["ok"]:
        raise HTTPException(status_code=403, detail="Not permitted")
    allowed = scope["allowed"]
    if not await db[TREND].count_documents({}, limit=1):
        await snapshot_trend()
    q: dict = {"as_of": {"$gte": _iso(_today_uae() - timedelta(weeks=weeks))}}
    if allowed is not None:
        q["branch"] = {"$in": sorted(allowed)}
    rows = await db[TREND].find(q, {"_id": 0, "overdue_invoices": 0, "taken_at": 0}).sort([("branch", 1), ("as_of", 1)]).to_list(None)
    series: Dict[str, list] = {}
    for r in rows:
        series.setdefault(r["branch"], []).append(r)
    latest = {b: pts[-1] for b, pts in series.items()}
    return {"series": [{"branch": b, "points": pts} for b, pts in sorted(series.items())], "latest": latest, "weeks": weeks,
            "totals": {"overdue": sum(x["overdue"] for x in latest.values()), "overdue_amount": round(sum(x["overdue_amount"] for x in latest.values()), 2),
                       "recovered": sum(x["recovered"] for x in latest.values()), "recovered_amount": round(sum(x["recovered_amount"] for x in latest.values()), 2)}}


@router.post("/scheme-trend/snapshot")
async def scheme_trend_snapshot(request: Request):
    me = current_actor(request)
    if not _is_management(me):
        raise HTTPException(status_code=403, detail="Not permitted")
    return {"success": True, "rows": await snapshot_trend()}
