"""pt.576 — split a store's monthly SALES target across its sellers in one tap (Set Targets).

Shares follow each seller's last 3 or 6 months of sales (average over the months they actually sold); a seller with
no sales in that window gets a starter share (60 % of the store's typical seller). Claude then fine-tunes the split
and writes a one-line reason per seller; the numbers always add up to the store target. Incentives stay on GP —
only `target_amount` is suggested here; saving reuses POST /targets/employee/bulk."""
import calendar
import json
import logging
import re
import statistics
import uuid
from typing import List, Literal, Optional

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from helpers.branch_scope import get_user_allowed_branches, normalize_branch
from helpers.salesperson_match import resolve_salesperson_codes
from helpers.session_auth import current_actor
from .core import router, EMP_TARGETS_COL

logger = logging.getLogger(__name__)

STARTER_SHARE = 0.6
SPLIT_ROLES = {"director", "cluster_director", "zonal_director", "manager", "coo", "chairman", "md", "superadmin", "hr"}


class SplitIn(BaseModel):
    branch: str
    year: int = Field(ge=2020, le=2100)
    month: int = Field(ge=1, le=12)
    months: Literal[3, 6] = 3
    sellers: List[str] = Field(min_length=1, max_length=80)
    total: Optional[float] = Field(None, ge=0)
    ai: bool = True


def _window(year: int, month: int, n: int) -> list:
    out, y, m = [], year, month
    for _ in range(n):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append((y, m))
    return sorted(out)


async def store_sales_target(branch: str, year: int, month: int) -> float:
    canon = normalize_branch(branch)
    total = 0.0
    async for t in db.branch_monthly_targets.find({"metric": "sales", "year": year, "month": month, "category": {"$ne": "__rollup__"}},
                                                  {"_id": 0, "branch": 1, "amount": 1}):
        if normalize_branch(t.get("branch") or "") == canon:
            total += float(t.get("amount") or 0)
    return round(total)


def _key(name: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", str(name or "").upper()).split())


async def _history(names: list, months: list) -> dict:
    """{roster name: {(y, m): sales}} from the bills of the window — bill names are matched to the roster by employee
    code first (spellings differ, e.g. 'SEENAPPA .' vs 'SEENAPPA'), else by the cleaned name."""
    first, last = months[0], months[-1]
    match = {"date": {"$gte": f"{first[0]}-{first[1]:02d}-01", "$lte": f"{last[0]}-{last[1]:02d}-{calendar.monthrange(*last)[1]:02d}"},
             "sales_person": {"$nin": [None, ""]}}
    by_bill: dict = {}
    pipe = [{"$match": match}, {"$group": {"_id": {"sp": "$sales_person", "ym": {"$substr": ["$date", 0, 7]}}, "sales": {"$sum": "$net_amount"}}}]
    async for r in db.sales_invoices.aggregate(pipe):
        y, m = (int(x) for x in r["_id"]["ym"].split("-"))
        cell = by_bill.setdefault(str(r["_id"]["sp"]), {})
        cell[(y, m)] = cell.get((y, m), 0.0) + float(r.get("sales") or 0)
    codes = await resolve_salesperson_codes(db, list(by_bill) + names)
    code_of = {n: (codes.get(n) or {}).get("code") for n in list(by_bill) + names}
    by_code: dict = {}
    by_name: dict = {}
    for bill, cells in by_bill.items():
        for bucket in ([by_code.setdefault(code_of[bill], {})] if code_of.get(bill) else []) + [by_name.setdefault(_key(bill), {})]:
            for ym, v in cells.items():
                bucket[ym] = bucket.get(ym, 0.0) + v
    return {n: (by_code.get(code_of.get(n)) if code_of.get(n) in by_code else by_name.get(_key(n), {})) for n in names}


def rebalance(values: list, total: float) -> list:
    """Integers in proportion to `values` that add up to exactly `total` (leftover on the largest)."""
    s = sum(max(0.0, v) for v in values)
    out = [round(max(0.0, v) * total / s) for v in values] if s > 0 else [round(total / max(len(values), 1))] * len(values)
    if out:
        out[max(range(len(out)), key=lambda i: out[i])] += round(total - sum(out))
    return out


def smart_rows(names: list, hist: dict, months: list) -> list:
    rows = []
    for n in names:
        h = hist.get(n) or {}
        monthly = [round(h.get(ym, 0.0)) for ym in months]
        active = sum(1 for v in monthly if v > 0)
        avg = sum(max(v, 0) for v in monthly) / active if active else 0.0
        rows.append({"name": n, "monthly": monthly, "active_months": active, "avg_sales": round(avg), "starter": active == 0})
    typical = statistics.median([r["avg_sales"] for r in rows if not r["starter"]] or [0])
    for r in rows:
        r["weight"] = r["avg_sales"] if not r["starter"] else (typical * STARTER_SHARE if typical > 0 else 1.0)
    return rows


async def _ai_split(branch: str, year: int, month: int, total: float, rows: list, months: list) -> Optional[dict]:
    from helpers.ai_models import text_chat
    from emergentintegrations.llm.chat import UserMessage
    heads = ", ".join(f"{calendar.month_abbr[m]} {y}" for y, m in months)
    roster = "\n".join(
        f"- {r['name']}: monthly sales ({heads}) = {', '.join(f'{v:,}' for v in r['monthly'])}; "
        + ("NO sales in this window (new / returning seller)" if r["starter"] else f"average AED {r['avg_sales']:,} over {r['active_months']} selling month(s)")
        + f"; baseline AED {r['baseline']:,}" for r in rows)
    prompt = f"""Split the store's monthly SALES target across its sellers.

STORE: {branch} · PERIOD: {calendar.month_name[month]} {year}
TOTAL SALES TARGET TO SPLIT: AED {round(total):,}

SELLERS (baseline = split in proportion to recent average sales; sellers without history already have a starter share):
{roster}

Rules:
- Start from each baseline. Move a seller up (rising trend, consistent months) or down (falling trend, patchy months) by at most 20 %.
- Sellers with no history keep roughly their starter share.
- The targets MUST add up to exactly AED {round(total):,}.
- Return ONLY JSON, no markdown: {{"sellers": [{{"name": "<EXACT name>", "target": <integer AED>, "reason": "<= 12 words"}}]}}"""
    chat = text_chat(f"salessplit_{uuid.uuid4().hex[:10]}",
                     "You are a retail sales planning assistant for Nishka Jewellery (UAE). You split a store's monthly sales "
                     "target fairly across its sellers, rewarding steady recent performance while keeping every target realistic.")
    text = (await chat.send_message(UserMessage(text=prompt)) or "").strip()
    start, end = text.find("{"), text.rfind("}")
    got = {str(s.get("name") or "").upper().strip(): s for s in (json.loads(text[start:end + 1]).get("sellers") or [])}
    if not any(r["name"].upper().strip() in got for r in rows):
        return None
    vals, reasons = [], []
    for r in rows:
        s = got.get(r["name"].upper().strip()) or {}
        v = float(s.get("target") or r["baseline"])
        vals.append(min(max(v, r["baseline"] * 0.7), r["baseline"] * 1.3) if r["baseline"] > 0 else v)
        reasons.append(str(s.get("reason") or "")[:80])
    return {"values": vals, "reasons": reasons}


@router.post("/targets/sales-split")
async def suggest_sales_split(body: SplitIn, request: Request):
    me = current_actor(request)
    role = str(me.get("role") or "").lower()
    if role not in SPLIT_ROLES and not me.get("is_admin"):
        raise HTTPException(status_code=403, detail="Only store directors, managers, HR and management can split store targets")
    canon = normalize_branch(body.branch)
    allowed = await get_user_allowed_branches(db, str(me.get("employee_id") or ""))
    if allowed is not None and canon not in {normalize_branch(b) for b in allowed}:
        raise HTTPException(status_code=403, detail=f"{canon} is not one of your stores")
    names = list(dict.fromkeys(n.strip() for n in body.sellers if n and n.strip()))
    store_total = await store_sales_target(canon, body.year, body.month)
    total = float(body.total) if body.total else store_total
    months = _window(body.year, body.month, body.months)
    rows = smart_rows(names, await _history(names, months), months)
    for r, b in zip(rows, rebalance([r["weight"] for r in rows], total)):
        r["baseline"] = b
    source, note, reasons, values = "smart", "", [], [r["baseline"] for r in rows]
    if body.ai and total > 0 and len(rows) > 1:
        try:
            got = await _ai_split(canon, body.year, body.month, total, rows, months)
            if got:
                values, reasons, source = rebalance(got["values"], total), got["reasons"], "ai"
            else:
                note = "AI answer did not match the sellers — used the performance split"
        except Exception as e:  # noqa: BLE001
            logger.warning("sales-split AI failed for %s: %s", canon, e)
            note = "AI was not available — used the performance split"
    current = {}
    async for t in db[EMP_TARGETS_COL].find({"year": body.year, "month": body.month, "employee_name": {"$in": [n.upper() for n in names]}},
                                           {"_id": 0, "employee_name": 1, "target_amount": 1}):
        current[str(t.get("employee_name") or "").upper()] = float(t.get("target_amount") or 0)
    out = []
    for i, (r, v) in enumerate(zip(rows, values)):
        default = "Starter share — no sales in this period" if r["starter"] else f"{r['active_months']} selling month(s), avg AED {r['avg_sales']:,}"
        out.append({"name": r["name"], "monthly": r["monthly"], "avg_sales": r["avg_sales"], "active_months": r["active_months"],
                    "starter": r["starter"], "baseline": r["baseline"], "suggested": v, "share_pct": round(v * 100 / total, 1) if total else 0,
                    "reason": (reasons[i] if i < len(reasons) and reasons[i] else default), "current_target": current.get(r["name"].upper(), 0)})
    return {"branch": canon, "year": body.year, "month": body.month, "months": body.months, "store_target": store_total, "total": total,
            "history_months": [{"year": y, "month": m} for y, m in months], "source": source, "note": note, "sellers": out}
