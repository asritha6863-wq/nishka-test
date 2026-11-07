"""Ask Nishka — natural-language Q&A over live business data (v213.243).

Reliability by design (no hallucinated numbers): the LLM ONLY (1) routes the
user's question into an intent + parameters, and (2) writes a natural-language
answer from REAL figures computed by our own aggregations. Every query is
scoped to the requester's allowed branches so role-based privacy is preserved.

Pipeline:  question --LLM classify--> {intent, params}
                     --our aggregation--> real data (accurate)
                     --LLM summarise--> concise answer

Available to leadership roles only (see AI_SEARCH_ROLES).
"""
import json
import logging
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from database import db, EMERGENT_LLM_KEY, EMERGENT_AVAILABLE, LlmChat, UserMessage
from helpers.uae_date import uae_now
from helpers.branch_scope import normalize_branch, get_user_allowed_branches

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ai-search", tags=["ai-search"])

AI_SEARCH_ROLES = {"superadmin", "coo", "chairman", "md", "director",
                   "cluster_director", "zonal_director", "hr"}
from helpers.ai_models import TEXT_MODEL as AI_MODEL  # pt.460 — Claude Sonnet 5.5
MONTHS = ["", "January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

# Lightweight in-memory per-user throttle (protects the LLM budget).
_RATE: dict = defaultdict(deque)
_RATE_MAX = 15          # max requests ...
_RATE_WINDOW = 60.0     # ... per 60 seconds
_RATE_MIN_GAP = 2.0     # min seconds between two questions


def _check_rate(employee_id: str) -> None:
    now_ts = time.monotonic()
    dq = _RATE[str(employee_id)]
    while dq and now_ts - dq[0] > _RATE_WINDOW:
        dq.popleft()
    if dq and now_ts - dq[-1] < _RATE_MIN_GAP:
        raise HTTPException(429, "You're asking a bit fast — give it a couple of seconds.")
    if len(dq) >= _RATE_MAX:
        raise HTTPException(429, "Too many questions in a short time. Please wait a minute and try again.")
    dq.append(now_ts)


class AskBody(BaseModel):
    employee_id: str
    query: str
    session_id: Optional[str] = None


# --------------------------------------------------------------------------
# Scope + reference data
# --------------------------------------------------------------------------
async def _scope(employee_id: str):
    user = await db.users.find_one({"employee_id": str(employee_id)})
    if not user:
        raise HTTPException(404, "User not found")
    if user.get("role") not in AI_SEARCH_ROLES and not user.get("is_admin"):
        raise HTTPException(403, "Ask Nishka is available to leadership roles only.")
    allowed = await get_user_allowed_branches(db, str(employee_id))  # None = all branches
    return user, allowed


async def _active_branches() -> List[str]:
    out: List[str] = []
    async for b in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = b.get("metadata") or {}
        if meta.get("is_active") is False:
            continue
        canon = normalize_branch(meta.get("branch_name") or b.get("value") or "")
        if canon and canon != "HO" and canon not in out:
            out.append(canon)
    return out


def _allowed_set(allowed):
    return set(normalize_branch(b) for b in allowed) if allowed else None


# --------------------------------------------------------------------------
# Real aggregations (accurate numbers)
# --------------------------------------------------------------------------
async def _perf_rows(year: int, month: int, allowed) -> List[dict]:
    from routes.sales_dashboard.core import aggregate_salespeople_performance, EMP_TARGETS_COL
    sp_map, blocked = await aggregate_salespeople_performance(year, month, employee_id=None)
    best: dict = {}
    async for t in db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        key = (t.get("employee_name") or "").strip().upper()
        if not key:
            continue
        ua = str(t.get("updated_at") or "")
        if key not in best or ua >= str(best[key].get("updated_at") or ""):
            best[key] = t
    aset = _allowed_set(allowed)
    rows: List[dict] = []
    for name, s in sp_map.items():
        key = (name or "").strip().upper()
        if key in blocked:
            continue
        br = normalize_branch(s.get("branch") or "")
        if aset is not None and br not in aset:
            continue
        t = best.get(key) or {}
        sales_t = float(t.get("target_amount") or 0)
        gp_t = float(t.get("gp_target_amount") or 0)
        rows.append({
            "name": name, "branch": br,
            "sales": round(s["total_sales"], 2), "gp": round(s["total_profit"], 2),
            "pieces": s.get("total_pieces", 0), "bills": s.get("total_bills", 0),
            "sales_ach": round(s["total_sales"] / sales_t * 100, 1) if sales_t else None,
            "gp_ach": round(s["total_profit"] / gp_t * 100, 1) if gp_t else None,
            "sales_target": round(sales_t, 2), "gp_target": round(gp_t, 2),
        })
    return rows


async def _top_performers(spec, year, month, allowed) -> dict:
    rows = await _perf_rows(year, month, allowed)
    branch = spec.get("branch")
    if branch:
        bset = {normalize_branch(branch)}
        rows = [r for r in rows if r["branch"] in bset]
    metric = "sales" if spec.get("metric") == "sales" else "gp"
    direction = "bottom" if spec.get("direction") == "bottom" else "top"
    ach_key = "gp_ach" if metric == "gp" else "sales_ach"
    abs_key = "gp" if metric == "gp" else "sales"

    def sort_val(r):
        return r[ach_key] if r.get(ach_key) is not None else -1.0
    rows.sort(key=lambda r: (sort_val(r), r[abs_key]), reverse=(direction == "top"))
    try:
        limit = max(1, min(int(spec.get("limit") or 5), 25))
    except (TypeError, ValueError):
        limit = 5
    slim = [{"name": r["name"], "branch": r["branch"], "gp": r["gp"], "gp_ach": r["gp_ach"],
             "sales": r["sales"], "sales_ach": r["sales_ach"]} for r in rows[:limit]]
    return {"intent": "top_performers", "metric": metric, "direction": direction,
            "branch": branch, "month": MONTHS[month], "year": year, "results": slim,
            "note": None if slim else "No salespeople found for that period/branch."}


async def _branch_performance(spec, year, month, allowed) -> dict:
    rows = await _perf_rows(year, month, allowed)
    agg: dict = {}
    for r in rows:
        b = agg.setdefault(r["branch"], {"branch": r["branch"], "sales": 0.0, "gp": 0.0,
                                         "sales_target": 0.0, "gp_target": 0.0, "people": 0, "bills": 0})
        b["sales"] += r["sales"]
        b["gp"] += r["gp"]
        b["bills"] += int(r.get("bills") or 0)
        b["sales_target"] += r["sales_target"]
        b["gp_target"] += r["gp_target"]
        b["people"] += 1
    out = []
    for b in agg.values():
        b["gp_ach"] = round(b["gp"] / b["gp_target"] * 100, 1) if b["gp_target"] else None
        b["sales_ach"] = round(b["sales"] / b["sales_target"] * 100, 1) if b["sales_target"] else None
        b["sales"] = round(b["sales"], 2)
        b["gp"] = round(b["gp"], 2)
        b.pop("sales_target", None)
        b.pop("gp_target", None)
        out.append(b)
    out.sort(key=lambda x: (x["gp_ach"] if x["gp_ach"] is not None else -1), reverse=True)
    return {"intent": "branch_performance", "month": MONTHS[month], "year": year, "branches": out}


def _resolve_date(spec, now) -> str:
    ref = (spec.get("date_ref") or "").strip().lower()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", ref):
        return ref
    if ref == "yesterday":
        from datetime import timedelta
        return (now - timedelta(days=1)).strftime("%Y-%m-%d")
    return now.strftime("%Y-%m-%d")


async def _daily_sales(spec, now, allowed) -> dict:
    """Sales + GP (+ net bills) per branch for a SINGLE day. Sales files are often
    uploaded a day late, so if the requested day has no rows we fall back to the
    most recent day that does and flag the substitution."""
    from helpers.gp_expr import SAFE_GP_EXPR
    from routes.walk_in_summary import _bills_by_branch, _latest_bill_date
    date_str = _resolve_date(spec, now)
    substituted = None
    if await db.sales_invoices.count_documents({"date": date_str}) == 0:
        latest = await _latest_bill_date(datetime.strptime(date_str, "%Y-%m-%d"))
        if latest != date_str:
            substituted = date_str
            date_str = latest
    aset = _allowed_set(allowed)
    want = normalize_branch(spec["branch"]) if spec.get("branch") else None
    pipeline = [
        {"$match": {"date": date_str}},
        {"$addFields": {"_row_gp": SAFE_GP_EXPR}},
        {"$group": {"_id": "$branch",
                    "sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
                    "gp": {"$sum": "$_row_gp"}}},
    ]
    bills = await _bills_by_branch(date_str)
    per: dict = {}
    for r in await db.sales_invoices.aggregate(pipeline).to_list(1000):
        br = normalize_branch(r.get("_id"))
        if not br or br == "HO":
            continue
        if aset is not None and br not in aset:
            continue
        if want and br != want:
            continue
        e = per.setdefault(br, {"branch": br, "sales": 0.0, "gp": 0.0, "bills": 0})
        e["sales"] += r.get("sales") or 0
        e["gp"] += r.get("gp") or 0
    for br, b in bills.items():
        if br in per:
            per[br]["bills"] = int(b.get("bills", 0) or 0)
    out = sorted(
        ({**e, "sales": round(e["sales"], 2), "gp": round(e["gp"], 2)} for e in per.values()),
        key=lambda x: -x["gp"],
    )
    dd = datetime.strptime(date_str, "%Y-%m-%d").strftime("%d/%m/%Y")
    note = None
    if not out:
        note = "No sales found for that date/branch (daily sales files are often uploaded a day late)."
    elif substituted:
        sub_disp = datetime.strptime(substituted, "%Y-%m-%d").strftime("%d/%m/%Y")
        note = f"Sales for {sub_disp} aren't uploaded yet; showing the latest available day ({dd})."
    return {"intent": "daily_sales", "date": dd, "branch": spec.get("branch"), "results": out,
            "total_sales": round(sum(x["sales"] for x in out), 2),
            "total_gp": round(sum(x["gp"] for x in out), 2), "note": note}


async def _employee_lookup(spec, allowed) -> dict:
    who = (spec.get("employee") or spec.get("branch") or "").strip()
    if not who:
        return {"intent": "employee_lookup", "error": "No name to look up."}
    aset = _allowed_set(allowed)
    docs = await db.users.find(
        {"name": {"$regex": re.escape(who), "$options": "i"}},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "role": 1},
    ).to_list(15)
    res = []
    for d in docs:
        br = normalize_branch(d.get("branch_id") or "")
        if aset is not None and br and br not in aset:
            continue
        res.append({"name": d.get("name"), "id": d.get("employee_id"),
                    "designation": d.get("designation"), "branch": br, "role": d.get("role")})
    return {"intent": "employee_lookup", "matches": res[:10],
            "note": None if res else f"No employees matching '{who}' in your scope."}


async def _run_intent(intent, spec, year, month, now, allowed, requester: Optional[dict] = None) -> dict:
    try:
        if intent == "sales_turnover":
            from helpers.ai_sales_turnover import sales_turnover
            return await sales_turnover(spec, now, allowed)
        if intent == "walk_ins":
            from helpers.ai_walk_ins import walk_ins
            return await walk_ins(spec, now, allowed)
        if intent == "employee_incentive":
            from helpers.ai_incentives import incentive
            return await incentive(spec, now, allowed, requester or {})
        if intent == "incentive_alerts":
            from helpers.ai_incentives import incentive_alerts
            return await incentive_alerts(spec, now, allowed, requester or {})
        if intent == "top_performers":
            return await _top_performers(spec, year, month, allowed)
        if intent == "branch_performance":
            return await _branch_performance(spec, year, month, allowed)
        if intent == "daily_sales":
            return await _daily_sales(spec, now, allowed)
        if intent == "employee_lookup":
            return await _employee_lookup(spec, allowed)
    except Exception as e:
        logger.error(f"[ai-search] intent '{intent}' failed: {e}")
        return {"intent": intent, "error": "Could not compute that just now."}
    return {"intent": "unknown"}


# --------------------------------------------------------------------------
# LLM steps
# --------------------------------------------------------------------------
_CLASSIFY_SYS = """You are the query router for Nishka Jewellery's internal analytics assistant.
Convert the user's question into a STRICT JSON object (no prose, no markdown fences) with EXACTLY these keys:
{
  "intent": one of ["sales_turnover","top_performers","branch_performance","daily_sales","walk_ins","employee_incentive","incentive_alerts","employee_lookup","unknown"],
  "branch": string or null,        // a canonical branch name if the user names one, else null
  "metric": "gp" or "sales",       // default "gp"
  "direction": "top" or "bottom",  // default "top"
  "limit": integer,                // default 5 (for sales_turnover breakdowns default 15)
  "month": integer 1-12 or null,
  "year": integer or null,
  "period": "month" or "year" or "range" or "day" or null,   // sales_turnover: "year" when the question is about a whole year / YTD
  "date_from": "YYYY-MM-DD" or null,  // sales_turnover: explicit range or single day (e.g. "last week", "1 to 15 October", "Q1")
  "date_to": "YYYY-MM-DD" or null,
  "date_ref": "today" or "yesterday" or "YYYY-MM-DD" or null,  // for walk_ins and daily_sales
  "employee": string or null,      // a person's name or id for employee_* intents; "me" when the asker means themselves
  "compare": one of ["last_month","last_year","previous","last_week"] or null,  // sales_turnover / walk_ins: growth vs an earlier period ("vs last month", "YoY", "increase %", "growth", "till-date vs last month")
  "within_pct": number or null,     // incentive_alerts only: how many achievement points count as "close" (default 10)
  "segment": one of ["gold","gold_jewellery","coins","studded","diamond","precious","uncut","platinum","silver","silver_jewellery","silver_coins"] or null,  // sales_turnover product segment filter
  "purity": string or null,        // sales_turnover: "22K", "18K", "24K", "14K", "PT950", "925" when the user names a karat/purity
  "group_by": one of ["category","purity","article_type","branch","salesperson","supplier","collection","gender","metal_color","sub_category","product","product_type","sub_brand","day","month"] or null,  // sales_turnover breakdown dimension; "product_type" = bangle / chain / necklace / ring / earring / pendant / bracelet / set / anklet / coin-bar buckets
  "filters": object or null        // sales_turnover extra text filters, e.g. {"category":"GOLD JEWELLERY"} / {"supplier":"SCM"} / {"collection":"Spark of Diwali"} / {"sub_brand":"..."} / {"salesperson":"..."} / {"product_type":"BANGLE"}
}
Guidance:
- "sales_turnover" (DEFAULT for any sales question): turnover / sales / revenue, gross profit (GP) and GP %, number of bills / invoices, returns, pieces, gold or silver weight (grams), discount, average bill value, per-day averages, data days — for a month, a whole year, a date range or one day; for one branch or all stores; optionally FILTERED to gold / studded / diamond / silver / coins / a purity (22K…) / a category or supplier; optionally BROKEN DOWN by category, purity, article type, branch, salesperson, supplier, collection, gender, metal colour, day or month. Examples: "gold sale in Hamdan in January" → segment gold; "22K turnover this month" → purity 22K; "category wise sales for Karama" → group_by category; "purity wise sales" → group_by purity; "how many bills / avg bill value / profit and bills" → no group_by; "daily sales trend for October" → group_by day; "which salesperson sold most silver" → segment silver, group_by salesperson; "bangle vs necklace sales in Karama" → group_by product_type; "how many bangles sold" → filters {"product_type":"BANGLE"}; "Spark of Diwali collection pieces" → filters {"collection":"Spark of Diwali"}.
- "top_performers": ranking salespeople by TARGET ACHIEVEMENT (best/worst vs target), optionally within a branch.
- "branch_performance": how branches are doing vs TARGET this month (achievement %). Use sales_turnover (group_by branch) when no target/achievement is asked.
- "daily_sales": a quick per-branch sales/GP figure for ONE day when nothing else is asked (sales_turnover with date_ref also works).
- "walk_ins": store footfall — walk-in groups, customers, conversions and conversion %, bill-link (bills and bills/walk-ins %), walk-outs — for a day (date_ref), a month (month/year), a whole year (period "year") or a range (date_from/date_to); one branch or all; group_by "branch" (default for many stores), "day" (date-wise) or "month" (month-wise); compare for "% increase" / "growth" / "till-date vs last month". If no period is mentioned at all use date_ref "today".
- "employee_incentive": incentive of a NAMED person ("what is my incentive" → employee "me"; "Sunand's incentive", "incentive of 152") OR of a whole STORE ("Hamdan store incentive", "store pool for Karama", "how many staff in Barsha are eligible") → set branch and leave employee null. Month/year default to the current month.
- "incentive_alerts": who is JUST BELOW / close to the next incentive slab or the eligibility line, who to push before month-end, "near slab", "almost eligible", "who can still climb a slab" → optional branch; month/year default to the current month; "within_pct": number of achievement points that counts as close (default 10) when the user says e.g. "within 5%".
- "employee_lookup": find a person's branch/designation.
- Growth / comparison words ("vs last month", "compared to last year", "YoY", "MoM", "increase", "growth", "till date") → fill compare: "last_month" | "last_year" | "previous" | "last_week".
- GP = gross profit. "achievement"/"target" => that metric's achievement %.
- If month/year not stated, leave null (the current month is assumed). Map relative dates ("last month", "Q1", "last week", "YTD") with the current date given — for ranges fill date_from/date_to; for "this year"/"YTD" set period "year".
- Match the branch to the closest name in the provided active-branch list.
Return ONLY the JSON object."""

_ANSWER_SYS = """You are Nishka Jewellery's analytics assistant for company leadership.
Answer the user's question in clear, concise British English using ONLY the DATA provided — NEVER invent or estimate numbers.
- Currency is AED; format large numbers with thousands separators. Weights are in grams (g). "bills" = number of invoices net of returns.
- For sales_turnover DATA: answer EXACTLY the figures asked (e.g. only bills and profit if that is what was asked); mention the period and branch once. If a "breakdown" is present, list it as "KEY — turnover AED X (share %) · bills N · GP AED Y" lines, biggest first, max 15 lines. If the user asked for an average bill value use avg_bill_value; for "per day" figures use per_day.
- If DATA has a "comparison": state the earlier period's figure and the growth_pct as "▲ +12.3% vs <comparison.label>" or "▼ −4.0% vs …" (null growth = earlier period had nothing — say so). In breakdowns add the growth per line when present.
- For walk_ins DATA: walk_ins are customer GROUPS; give conversions and conversion_rate (bought / walked in), bills and bill_conversion_rate when asked about bills; list breakdown rows as "KEY — walk-ins N · conv N (x%) · bills N" with growth when present.
- For employee_incentive DATA: "slip" = one person (achievement_pct of target_amount, slab, eligible, gross_incentive, take_home (take_home_share_pct of gross), store/HO pool, special duty, total_payout, components); "store" = whole-branch totals (eligible_count/staff_count, gross_incentive, take_home_total, store_pool, avg_achievement_pct) plus top "staff" lines and "store_pool_distribution" if present. Say clearly when someone is not eligible and why (achievement below the first slab).
- For incentive_alerts DATA: open with the summary (near_next_slab of staff_with_target, about_to_become_eligible, days_left_in_month) then one line per "near" row, closest first: "NAME — BRANCH — at ACH% (CURRENT_SLAB) → NEXT_SLAB at NEXT% · needs AED NEEDED more <sales|GP> (≈ AED PER_DAY/day)". Flag becomes_eligible rows ("not earning yet — crosses the eligibility line"). End with one motivating push for managers. If "near" is empty, say nobody is within the window and mention at_top_tier / further_away counts.
- For ranked lists, give a short readable list: "1. NAME — BRANCH — <key metric>".
- Percentages are achievement of target where shown (gp_ach / sales_ach); gp_pct is gross profit as % of net turnover.
- If DATA has an "error" or "note", explain it politely and, if useful, suggest how to rephrase.
- Keep it tight: 2–6 sentences or a short list. Use DD/MM/YYYY for any dates."""


async def _llm(system: str, text: str, session_id: str) -> str:
    chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=session_id,
                   system_message=system).with_model(*AI_MODEL)
    return await chat.send_message(UserMessage(text=text))


def _parse_json(raw: str) -> dict:
    if not raw:
        return {"intent": "unknown"}
    s = raw.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s).rstrip("`").strip()
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if m:
        s = m.group(0)
    try:
        return json.loads(s)
    except Exception:
        return {"intent": "unknown"}


async def answer_question(employee_id: str, q: str, session_id: Optional[str] = None, *, user: Optional[dict] = None,
                          allowed=None, log: bool = True) -> dict:
    """Classify → aggregate → summarise. Shared by /ask and the 9 am pinned-question brief (pt.410)."""
    if user is None:
        user, allowed = await _scope(employee_id)
    now = uae_now()
    sid = session_id or f"ai-{employee_id}-{uuid.uuid4().hex[:8]}"
    branches = await _active_branches()
    ctx = (f"Current date: {now.strftime('%d/%m/%Y')} (UAE). Current month={now.month}, "
           f"year={now.year}. Active branches: {', '.join(branches)}. The asker is employee {employee_id} ({(user or {}).get('name') or ''}).")
    try:
        spec = _parse_json(await _llm(_CLASSIFY_SYS, f"{ctx}\n\nQuestion: {q}", sid + "-classify"))
    except Exception as e:
        logger.error(f"[ai-search] classify failed: {e}")
        raise HTTPException(502, "AI assistant is busy, please try again.")

    intent = spec.get("intent") or "unknown"
    month = spec.get("month") if isinstance(spec.get("month"), int) and 1 <= spec.get("month") <= 12 else now.month
    year = spec.get("year") if isinstance(spec.get("year"), int) and 2000 < spec.get("year") < 2100 else now.year
    result = await _run_intent(intent, spec, year, month, now, allowed, requester=user)

    try:
        answer = await _llm(_ANSWER_SYS, f"Question: {q}\n\nDATA (JSON):\n{json.dumps(result, default=str)}",
                            sid + "-answer")
    except Exception as e:
        logger.error(f"[ai-search] answer failed: {e}")
        raise HTTPException(502, "AI assistant is busy, please try again.")

    if log:
        try:
            await db.ai_search_log.insert_one({
                "employee_id": employee_id, "session_id": sid, "query": q,
                "intent": intent, "spec": spec, "created_at": datetime.now(timezone.utc).isoformat()})
        except Exception:
            pass

    return {"answer": (answer or "").strip(), "intent": intent, "data": result,
            "session_id": sid, "period": {"month": month, "year": year, "month_name": MONTHS[month]}}


@router.post("/ask")
async def ask(body: AskBody):
    if not (EMERGENT_AVAILABLE and EMERGENT_LLM_KEY):
        raise HTTPException(503, "AI assistant is not configured.")
    user, allowed = await _scope(body.employee_id)  # role gate + branch scope
    _check_rate(body.employee_id)                    # protect the LLM budget
    q = (body.query or "").strip()
    if not q:
        raise HTTPException(400, "Please type a question.")
    return await answer_question(body.employee_id, q, body.session_id, user=user, allowed=allowed)


# --------------------------------------------------------------------------
# pt.410 — Pinned questions → delivered with the 9 am WhatsApp brief
# --------------------------------------------------------------------------
PINS_COL = "ai_search_pins"
MAX_PINS = 5


class PinBody(BaseModel):
    employee_id: str
    query: str


def _pin_view(p: dict) -> dict:
    return {"id": p["id"], "query": p["query"], "created_at": p.get("created_at"), "last_sent_at": p.get("last_sent_at"),
            "last_answer": p.get("last_answer")}


@router.get("/pins")
async def list_pins(employee_id: str):
    await _scope(employee_id)
    pins = await db[PINS_COL].find({"employee_id": str(employee_id), "active": True}, {"_id": 0}).sort("created_at", 1).to_list(MAX_PINS)
    return {"pins": [_pin_view(p) for p in pins], "max": MAX_PINS}


@router.post("/pins")
async def add_pin(body: PinBody):
    await _scope(body.employee_id)
    q = (body.query or "").strip()
    if not q:
        raise HTTPException(400, "Nothing to pin.")
    existing = await db[PINS_COL].find({"employee_id": str(body.employee_id), "active": True}, {"_id": 0}).to_list(MAX_PINS + 1)
    dup = next((p for p in existing if p["query"].strip().lower() == q.lower()), None)
    if dup:
        return {"pinned": True, "pin": _pin_view(dup), "already": True}
    if len(existing) >= MAX_PINS:
        raise HTTPException(409, f"You can pin up to {MAX_PINS} questions — unpin one first.")
    pin = {"id": uuid.uuid4().hex[:12], "employee_id": str(body.employee_id), "query": q, "active": True,
           "created_at": datetime.now(timezone.utc).isoformat(), "last_sent_at": None, "last_sent_date": None, "last_answer": None}
    await db[PINS_COL].insert_one(dict(pin))
    return {"pinned": True, "pin": _pin_view(pin)}


@router.post("/pins/{pin_id}/remove")
async def remove_pin(pin_id: str, body: AskBody):
    await _scope(body.employee_id)
    r = await db[PINS_COL].update_one({"id": pin_id, "employee_id": str(body.employee_id), "active": True}, {"$set": {"active": False, "removed_at": datetime.now(timezone.utc).isoformat()}})
    if not r.matched_count:
        raise HTTPException(404, "Pin not found.")
    return {"removed": True}


def _one_line(s: str, limit: int = 420) -> str:
    s = re.sub(r"\s*\n+\s*", " · ", (s or "").strip()).replace("*", "")
    s = re.sub(r"\s{2,}", " ", s)
    return s if len(s) <= limit else s[:limit - 1].rstrip() + "…"


async def build_pinned_brief(employee_id: str, fire_date: Optional[str] = None) -> Optional[dict]:
    """Answer every active pin of one leader → {text, pins:[...]}; None when nothing is pinned."""
    pins = await db[PINS_COL].find({"employee_id": str(employee_id), "active": True}, {"_id": 0}).sort("created_at", 1).to_list(MAX_PINS)
    if not pins:
        return None
    user, allowed = await _scope(employee_id)
    now = uae_now()
    parts, answered = [], []
    for p in pins:
        try:
            res = await answer_question(employee_id, p["query"], f"pin-{p['id']}-{now.strftime('%Y%m%d')}", user=user, allowed=allowed, log=False)
            ans = res.get("answer") or "No answer."
        except Exception as e:  # noqa: BLE001
            ans = f"Could not answer just now ({e.__class__.__name__})."
        answered.append({"id": p["id"], "query": p["query"], "answer": ans})
        parts.append(f"❓ {_one_line(p['query'], 120)} → {_one_line(ans)}")
        await db[PINS_COL].update_one({"id": p["id"]}, {"$set": {"last_answer": ans[:1500], "last_sent_at": datetime.now(timezone.utc).isoformat(), "last_sent_date": fire_date}})
    first = ((user or {}).get("name") or "").split(" ")[0].title()
    text = f"📌 *Ask Nishka — your pinned questions* ({now.strftime('%d/%m/%Y')}) | Hi {first}: " + " | ".join(parts)
    return {"text": text, "pins": answered}


async def send_pinned_briefs(fire_date: str) -> dict:
    """Called by the morning-brief scheduler right after the 9 am brief: one WhatsApp per leader with pins (once per fire_date)."""
    from helpers.email_settings import normalize_phone_intl
    from routes.otp_auth import _choose_otp_mobile
    from routes.whatsapp_service import send_whatsapp_text
    leaders = await db[PINS_COL].distinct("employee_id", {"active": True})
    sent, skipped, failed = [], [], []
    for eid in leaders:
        if await db[PINS_COL].count_documents({"employee_id": eid, "active": True, "last_sent_date": fire_date}) > 0:
            skipped.append({"employee_id": eid, "reason": "already sent today"})
            continue
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "personal_mobile": 1, "mobile_number": 1, "is_active": 1, "is_test_account": 1})
        if not u or u.get("is_active") is False or u.get("is_test_account"):
            skipped.append({"employee_id": eid, "reason": "inactive or test account"})
            continue
        raw_mobile, _k = _choose_otp_mobile(u)
        mobile = normalize_phone_intl(raw_mobile) if raw_mobile else ""
        if not mobile:
            skipped.append({"employee_id": eid, "reason": "no mobile on file"})
            continue
        try:
            brief = await build_pinned_brief(eid, fire_date)
            if not brief:
                continue
            res = await send_whatsapp_text(mobile, brief["text"], context={"module": "routes.ai_search", "kind": "pinned_brief", "employee_id": eid})
            (sent if res.get("success") else failed).append({"employee_id": eid, "pins": len(brief["pins"]), "error": None if res.get("success") else str(res.get("error"))})
        except Exception as e:  # noqa: BLE001
            logger.warning("[ai-search] pinned brief for %s failed: %s", eid, e)
            failed.append({"employee_id": eid, "error": str(e)})
    return {"sent": sent, "skipped": skipped, "failed": failed}


@router.post("/pins/preview")
async def preview_pins(body: AskBody):
    """Run the leader's pins now and return the exact WhatsApp text (nothing is sent)."""
    await _scope(body.employee_id)
    _check_rate(body.employee_id)
    brief = await build_pinned_brief(body.employee_id, None)
    if not brief:
        raise HTTPException(404, "You have no pinned questions yet.")
    return brief


@router.get("/recent")
async def recent(employee_id: str):
    """Return this leader's last few distinct questions for one-tap re-use."""
    await _scope(employee_id)  # gate + leadership check
    seen: List[str] = []
    lower: set = set()
    cursor = db.ai_search_log.find(
        {"employee_id": str(employee_id)}, {"_id": 0, "query": 1, "created_at": 1}
    ).sort("created_at", -1).limit(40)
    async for d in cursor:
        qv = (d.get("query") or "").strip()
        if qv and qv.lower() not in lower:
            lower.add(qv.lower())
            seen.append(qv)
        if len(seen) >= 6:
            break
    return {"recent": seen}
