"""pt.410 — Ask Nishka ⇄ Walk-ins. Groups logged at the door (`walk_in_live_entries`: one row = one group,
category purchase | scheme), conversions (purchase groups), bill-link (distinct non-return invoices from
`sales_invoices`), walk-outs — for a day / month / year / range, per branch, broken down by branch, day or
month, with growth vs last month / last year / the previous period."""
from datetime import datetime
from typing import Dict, List, Optional

from database import db
from helpers.ai_periods import MONTHS, compare_window, growth, resolve_period
from helpers.branch_scope import normalize_branch

GROWTH_KEYS = ("walk_ins", "customers", "conversions", "conversion_rate", "bills", "bill_conversion_rate", "walk_outs")


def _key_expr(group_by: Optional[str]):
    return {"branch": "$branch", "day": "$date", "month": {"$substr": ["$date", 0, 7]}}.get(group_by or "", None)


def _label(group_by: Optional[str], raw) -> str:
    if group_by == "branch":
        return normalize_branch(raw) or "UNKNOWN"
    if group_by == "day":
        try:
            return datetime.strptime(str(raw), "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            return str(raw)
    if group_by == "month":
        try:
            y, m = str(raw).split("-")
            return f"{MONTHS[int(m)]} {y}"
        except (ValueError, IndexError):
            return str(raw)
    return str(raw)


def _stats(e: dict) -> dict:
    wi = int(e.get("walk_ins") or 0)
    conv = int(e.get("conversions") or 0)
    bills = int(e.get("bills") or 0)
    return {
        "walk_ins": wi, "customers": int(e.get("customers") or 0), "conversions": conv,
        "conversion_rate": round(conv / wi * 100, 1) if wi else 0,
        "bills": bills, "bill_conversion_rate": round(bills / wi * 100, 1) if wi else 0,
        "walk_outs": int(e.get("walk_outs") or 0), "days_logged": len(e.get("dates") or []),
    }


async def _collect(date_from: str, date_to: str, branches: Optional[List[str]], group_by: Optional[str]) -> Dict[str, dict]:
    """-> {group_key: {walk_ins, customers, conversions, bills, walk_outs, dates}} ('' = total when group_by is None)."""
    date_q = {"$gte": date_from, "$lte": date_to}
    key = _key_expr(group_by)
    buckets: Dict[str, dict] = {}

    def _b(raw_key):
        k = _label(group_by, raw_key) if group_by else ""
        b = buckets.setdefault(k, {"walk_ins": 0, "customers": 0, "conversions": 0, "bills": 0, "walk_outs": 0, "dates": set()})
        b.setdefault("_sort", str(raw_key or ""))
        return b

    def _in_scope(br) -> bool:
        return branches is None or normalize_branch(br) in branches

    async for r in db.walk_in_live_entries.aggregate([
        {"$match": {"date": date_q}},
        {"$group": {"_id": {"k": key, "branch": "$branch"}, "n": {"$sum": 1}, "cust": {"$sum": {"$ifNull": ["$group_size", 0]}},
                    "conv": {"$sum": {"$cond": [{"$eq": ["$category", "purchase"]}, 1, 0]}}, "dates": {"$addToSet": "$date"}}},
    ]):
        if not _in_scope(r["_id"].get("branch")):
            continue
        b = _b(r["_id"].get("k") if group_by != "branch" else r["_id"].get("branch"))
        b["walk_ins"] += int(r.get("n") or 0)
        b["customers"] += int(r.get("cust") or 0)
        b["conversions"] += int(r.get("conv") or 0)
        b["dates"] |= set(r.get("dates") or [])
    async for r in db.sales_invoices.aggregate([
        {"$match": {"date": date_q, "is_return": {"$ne": True}}},
        {"$group": {"_id": {"k": key, "branch": "$branch"}, "inv": {"$addToSet": "$invoice_no"}}},
    ]):
        if not _in_scope(r["_id"].get("branch")):
            continue
        b = _b(r["_id"].get("k") if group_by != "branch" else r["_id"].get("branch"))
        b["bills"] += len(r.get("inv") or [])
    async for r in db.walk_outs.aggregate([
        {"$match": {"date": date_q}},
        {"$group": {"_id": {"k": key, "branch": "$branch"}, "n": {"$sum": 1}}},
    ]):
        if not _in_scope(r["_id"].get("branch")):
            continue
        b = _b(r["_id"].get("k") if group_by != "branch" else r["_id"].get("branch"))
        b["walk_outs"] += int(r.get("n") or 0)
    return buckets


async def walk_ins(spec: dict, now: datetime, allowed: Optional[list]) -> dict:
    if not any(spec.get(k) for k in ("month", "year", "period", "date_from", "date_ref")):
        spec = {**spec, "date_ref": "today"}
    date_from, date_to, period_label, kind = resolve_period(spec, now)
    aset = sorted(set(normalize_branch(b) for b in allowed)) if allowed else None
    want = normalize_branch(spec["branch"]) if spec.get("branch") else None
    if want and aset is not None and want not in aset:
        return {"intent": "walk_ins", "error": f"{want} is outside your branch scope."}
    branches = [want] if want else aset
    group_by = (spec.get("group_by") or "").strip().lower() or None
    group_by = {"store": "branch", "branches": "branch", "date": "day", "daily": "day", "days": "day", "monthly": "month"}.get(group_by, group_by)
    if group_by not in ("branch", "day", "month"):
        group_by = None if want or kind == "day" else ("branch" if not want else None)
    if group_by == "branch" and want:
        group_by = None

    cur = await _collect(date_from, date_to, branches, group_by)
    total = _stats(_merge(cur.values()))
    out: dict = {"intent": "walk_ins", "period": period_label, "date_from": date_from, "date_to": date_to,
                 "branch": want or ("your stores" if aset is not None else "all stores"), "totals": total,
                 "definitions": {"walk_ins": "customer groups logged at the door", "customers": "people in those groups",
                                 "conversions": "groups that bought (category = purchase)", "conversion_rate": "conversions / walk_ins %",
                                 "bills": "distinct invoices excluding returns (sales files are uploaded a day late)",
                                 "bill_conversion_rate": "bills / walk_ins %", "walk_outs": "lost-sale captures"}}
    if total["walk_ins"] == 0 and total["bills"] == 0:
        out["note"] = f"No walk-in entries found for {period_label}" + (f" in {want}" if want else "") + "."
        return out
    cw = compare_window(date_from, date_to, kind, spec.get("compare"))
    prev: Dict[str, dict] = {}
    if cw:
        p_from, p_to, p_label, p_mode = cw
        prev = await _collect(p_from, p_to, branches, group_by)
        p_tot = _stats(_merge(prev.values()))
        out["comparison"] = {"mode": p_mode, "label": p_label, "date_from": p_from, "date_to": p_to, "totals": p_tot,
                             "growth_pct": growth(total, p_tot, GROWTH_KEYS)}
    if group_by:
        rows = []
        for k, e in cur.items():
            s = _stats(e)
            s["key"] = k
            if cw:
                ps = _stats(prev.get(k) or {})
                s["previous_walk_ins"] = ps["walk_ins"]
                s["growth_pct"] = growth(s, ps, ("walk_ins", "conversions", "bills"))
            rows.append((e.get("_sort") or "", s))
        if group_by in ("day", "month"):
            rows.sort(key=lambda t: t[0])  # chronological (raw YYYY-MM[-DD] key)
        else:
            rows.sort(key=lambda t: -t[1]["walk_ins"])
        out["group_by"] = group_by
        out["breakdown"] = [s for _k, s in rows][:62]
    return out


def _merge(parts) -> dict:
    tot = {"walk_ins": 0, "customers": 0, "conversions": 0, "bills": 0, "walk_outs": 0, "dates": set()}
    for e in parts:
        for k in ("walk_ins", "customers", "conversions", "bills", "walk_outs"):
            tot[k] += int(e.get(k) or 0)
        tot["dates"] |= set(e.get("dates") or [])
    return tot
