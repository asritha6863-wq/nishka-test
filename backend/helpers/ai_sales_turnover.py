"""pt.409 — Ask Nishka ⇄ Sales & Turnover.

One aggregation that answers everything the Sales & Turnover module shows — turnover (gross / net),
gross profit (same SAFE_GP_EXPR semantics as the dashboard), bills (distinct non-return invoices), returns,
pieces, gold / silver weight, discount, data days and per-day averages, average bill value — for any period
(month / year / custom range / single day), any branch in the asker's scope, optionally filtered to a segment
(gold / studded / silver / coins / a purity / a category…) and optionally broken down by one dimension
(category, purity, article type, branch, salesperson, supplier, collection, gender, metal colour, day, month…).
"""
import calendar
import re
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from database import db
from helpers.branch_attribution import home_branch_stages_from_match
from helpers.branch_scope import normalize_branch
from helpers.gp_expr import SAFE_GP_EXPR

SALES_COL = "sales_invoices"
MONTHS = ["", "January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

GOLD = ["GJW", "GCGB"]
STUDDED = ["DJW", "PRJW", "UDJW", "PTJW"]
SILVER = ["SJW", "SCSB"]
SEGMENTS: Dict[str, List[str]] = {
    "gold": GOLD, "gold_jewellery": ["GJW"], "coins": ["GCGB"], "studded": STUDDED, "diamond": ["DJW"],
    "precious": ["PRJW"], "uncut": ["UDJW"], "platinum": ["PTJW"], "silver": SILVER, "silver_jewellery": ["SJW"],
    "silver_coins": ["SCSB"],
}
ARTICLE_LABELS = {"GJW": "Gold Jewellery", "GCGB": "Gold Coins & Bars", "DJW": "Diamond Jewellery",
                  "PRJW": "Precious Stone Jewellery", "UDJW": "Uncut Diamond Jewellery", "PTJW": "Platinum Jewellery",
                  "SJW": "Silver Jewellery", "SCSB": "Silver Coins & Bars"}
GROUPS: Dict[str, object] = {
    "category": "$category", "purity": "$purity", "article_type": "$article_type", "branch": "$branch",
    "salesperson": "$sales_person", "supplier": "$supplier_name", "collection": "$collection", "gender": "$gender",
    "metal_color": "$metal_color", "sub_category": "$sub_category", "product": "$product", "sub_brand": "$sub_brand",
    "day": "$date", "month": {"$substr": ["$date", 0, 7]},
}
TEXT_FILTERS = {"category": "category", "supplier": "supplier_name", "collection": "collection", "gender": "gender",
                "metal_color": "metal_color", "sub_category": "sub_category", "product": "product", "salesperson": "sales_person"}


def _purity(v) -> Optional[str]:
    s = re.sub(r"\s+", "", str(v or "")).upper().replace("KT", "K").replace("KARAT", "K").replace("CARAT", "K")
    if re.fullmatch(r"\d{2}", s):
        s += "K"
    return s or None


def resolve_period(spec: dict, now: datetime) -> Tuple[str, str, str]:
    """-> (date_from, date_to, label). Honours explicit from/to, a single day, a month or a whole year."""
    df, dt = spec.get("date_from"), spec.get("date_to")
    if isinstance(df, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", df):
        dt = dt if isinstance(dt, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", dt) else df
        if dt < df:
            df, dt = dt, df
        lab = datetime.strptime(df, "%Y-%m-%d").strftime("%d/%m/%Y")
        if dt != df:
            lab += " – " + datetime.strptime(dt, "%Y-%m-%d").strftime("%d/%m/%Y")
        return df, dt, lab
    ref = (spec.get("date_ref") or "").strip().lower()
    if ref in ("today", "yesterday"):
        d = now.date() - timedelta(days=1 if ref == "yesterday" else 0)
        return d.isoformat(), d.isoformat(), d.strftime("%d/%m/%Y")
    year = spec.get("year") if isinstance(spec.get("year"), int) and 2000 < spec.get("year") < 2100 else now.year
    if (spec.get("period") or "").lower() == "year" and not spec.get("month"):
        return f"{year}-01-01", f"{year}-12-31", f"year {year}"
    month = spec.get("month") if isinstance(spec.get("month"), int) and 1 <= spec.get("month") <= 12 else now.month
    last = calendar.monthrange(year, month)[1]
    return f"{year}-{month:02d}-01", f"{year}-{month:02d}-{last:02d}", f"{MONTHS[month]} {year}"


def _group_label(key: str, raw) -> str:
    if raw is None or raw == "":
        return "UNSPECIFIED"
    if key == "article_type":
        return ARTICLE_LABELS.get(str(raw).upper(), str(raw))
    if key == "day":
        try:
            return datetime.strptime(str(raw), "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            return str(raw)
    if key == "month":
        try:
            y, m = str(raw).split("-")
            return f"{MONTHS[int(m)]} {y}"
        except (ValueError, IndexError):
            return str(raw)
    return str(raw)


def _finish(r: dict, data_days: int) -> dict:
    net = float(r.get("net_amount") or 0)
    bills = len(r.get("invoices") or [])
    gp = float(r.get("gp") or 0)
    gold_wt = float(r.get("gold_wt") or 0)
    out = {
        "turnover_gross": round(float(r.get("sales_amount") or 0), 2),
        "turnover_net": round(net, 2),
        "gross_profit": round(gp, 2),
        "gp_pct": round(gp / net * 100, 2) if net > 0 else 0,
        "bills": bills,
        "returns": len(r.get("return_invoices") or []),
        "pieces": int(r.get("pcs") or 0),
        "gold_weight_g": round(gold_wt, 3),
        "silver_weight_g": round(float(r.get("silver_wt") or 0), 3),
        "gross_weight_g": round(float(r.get("gross_wt") or 0), 3),
        "discount": round(float(r.get("discount") or 0), 2),
        "avg_bill_value": round(net / bills, 2) if bills else 0,
        "avg_pieces_per_bill": round(int(r.get("pcs") or 0) / bills, 2) if bills else 0,
        "avg_gold_g_per_bill": round(gold_wt / bills, 3) if bills else 0,
    }
    if data_days:
        out["per_day"] = {"turnover_net": round(net / data_days, 2), "bills": round(bills / data_days, 1),
                          "gold_weight_g": round(gold_wt / data_days, 3), "gross_profit": round(gp / data_days, 2)}
    return out


def _group_stage(key_expr) -> dict:
    return {"$group": {
        "_id": key_expr,
        "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
        "return_invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$invoice_no", "$$REMOVE"]}},
        "dates": {"$addToSet": "$date"},
        "sales_amount": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
        "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
        "gp": {"$sum": SAFE_GP_EXPR},
        "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
        "gross_wt": {"$sum": {"$ifNull": ["$gross_wt", 0]}},
        "gold_wt": {"$sum": {"$cond": [{"$in": ["$article_type", GOLD]}, {"$ifNull": ["$gross_wt", 0]}, 0]}},
        "silver_wt": {"$sum": {"$cond": [{"$in": ["$article_type", SILVER]}, {"$ifNull": ["$gross_wt", 0]}, 0]}},
        "discount": {"$sum": {"$ifNull": ["$discount", 0]}},
    }}


async def sales_turnover(spec: dict, now: datetime, allowed: Optional[list]) -> dict:
    date_from, date_to, period_label = resolve_period(spec, now)
    match: dict = {"date": {"$gte": date_from, "$lte": date_to}}

    # --- branch scope: requested branch ∩ asker's allowed set (None = all stores) ---------------------------
    aset = set(normalize_branch(b) for b in allowed) if allowed else None
    want = normalize_branch(spec["branch"]) if spec.get("branch") else None
    if want and aset is not None and want not in aset:
        return {"intent": "sales_turnover", "error": f"{want} is outside your branch scope."}
    if want:
        match["branch"] = want
    elif aset is not None:
        match["branch"] = {"$in": sorted(aset)}
    else:
        match["branch"] = {"$nin": ["HO", "", None]}

    # --- filters -----------------------------------------------------------------------------------------
    filters_applied: Dict[str, str] = {}
    seg = (spec.get("segment") or "").strip().lower().replace(" ", "_").replace("-", "_") or None
    if seg and seg in SEGMENTS:
        match["article_type"] = {"$in": SEGMENTS[seg]}
        filters_applied["segment"] = seg
    pur = _purity(spec.get("purity")) if spec.get("purity") else None
    if pur:
        match["purity"] = pur
        filters_applied["purity"] = pur
    for k, field in TEXT_FILTERS.items():
        v = (spec.get("filters") or {}).get(k) if isinstance(spec.get("filters"), dict) else None
        if v:
            match[field] = {"$regex": re.escape(str(v).strip()), "$options": "i"}
            filters_applied[k] = str(v).strip()

    group_by = (spec.get("group_by") or "").strip().lower() or None
    if group_by in ("sales_person", "employee", "staff", "seller"):
        group_by = "salesperson"
    if group_by in ("article", "type", "segment"):
        group_by = "article_type"
    if group_by in ("store", "branches"):
        group_by = "branch"
    if group_by in ("date", "daily", "days"):
        group_by = "day"
    if group_by in ("karat", "carat"):
        group_by = "purity"
    if group_by and group_by not in GROUPS:
        group_by = None

    home = await home_branch_stages_from_match(db, match)
    base = [{"$match": match}, *home]
    total_rows = await db[SALES_COL].aggregate([*base, _group_stage(None)]).to_list(1)
    total_raw = total_rows[0] if total_rows else {}
    data_days = len([d for d in (total_raw.get("dates") or []) if d])
    totals = _finish(total_raw, data_days)
    totals["data_days"] = data_days

    out: dict = {
        "intent": "sales_turnover", "period": period_label, "date_from": date_from, "date_to": date_to,
        "branch": want or ("your stores" if aset is not None else "all stores"),
        "filters": filters_applied or None, "totals": totals,
        "definitions": {"turnover_net": "net sales after discount (AED)", "turnover_gross": "sales before discount (AED)",
                        "gross_profit": "same formula as the Sales Dashboard (gold = making + stone margin; studded/silver = profit column; implausible rows guarded)",
                        "bills": "distinct invoices excluding returns", "weights": "grams", "avg_bill_value": "turnover_net / bills"},
    }
    if not total_raw or (totals["turnover_net"] == 0 and totals["bills"] == 0):
        out["note"] = f"No sales rows found for {period_label}" + (f" in {want}" if want else "") + (" with those filters." if filters_applied else ".")
        return out

    if group_by:
        rows = await db[SALES_COL].aggregate([*base, _group_stage(GROUPS[group_by]), {"$sort": {"net_amount": -1}}]).to_list(500)
        net_total = sum(float(r.get("net_amount") or 0) for r in rows) or 0
        try:
            limit = max(1, min(int(spec.get("limit") or 15), 60))
        except (TypeError, ValueError):
            limit = 15
        if group_by in ("day", "month"):
            rows.sort(key=lambda r: str(r.get("_id") or ""))
            limit = max(limit, 31 if group_by == "day" else 12)
        breakdown = []
        for r in rows[:limit]:
            f = _finish(r, 0)
            f.pop("per_day", None)
            f["key"] = _group_label(group_by, r.get("_id"))
            f["share_pct"] = round(float(r.get("net_amount") or 0) / net_total * 100, 2) if net_total else 0
            breakdown.append(f)
        if len(rows) > limit:
            rest = rows[limit:]
            breakdown.append({"key": f"OTHERS ({len(rest)})", "turnover_net": round(sum(float(r.get("net_amount") or 0) for r in rest), 2),
                              "bills": len({i for r in rest for i in (r.get("invoices") or [])}),
                              "share_pct": round(sum(float(r.get("net_amount") or 0) for r in rest) / net_total * 100, 2) if net_total else 0})
        out["group_by"] = group_by
        out["breakdown"] = breakdown
    return out
