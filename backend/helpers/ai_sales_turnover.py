"""pt.409 — Ask Nishka ⇄ Sales & Turnover.

One aggregation that answers everything the Sales & Turnover module shows — turnover (gross / net),
gross profit (same SAFE_GP_EXPR semantics as the dashboard), bills (distinct non-return invoices), returns,
pieces, gold / silver weight, discount, data days and per-day averages, average bill value — for any period
(month / year / custom range / single day), any branch in the asker's scope, optionally filtered to a segment
(gold / studded / silver / coins / a purity / a category…) and optionally broken down by one dimension
(category, purity, article type, branch, salesperson, supplier, collection, gender, metal colour, day, month…).
"""
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from database import db
from helpers.ai_periods import MONTHS, compare_window, growth, resolve_period as _resolve_period
from helpers.branch_attribution import home_branch_stages_from_match
from helpers.branch_scope import normalize_branch
from helpers.gp_expr import SAFE_GP_EXPR

SALES_COL = "sales_invoices"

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
                "metal_color": "metal_color", "sub_category": "sub_category", "product": "product", "salesperson": "sales_person",
                "sub_brand": "sub_brand"}
HISTORY_DAYS = 730  # pt.469 — owner's choice: the assistant may look back up to 24 months


# pt.469 — product TYPE (bangle / chain / necklace …) derived from the product name with the Stock Turn keyword rules,
# so "bangle vs necklace sales" and "stock turn for bangles" use the same buckets as the Stock Turn page.
def _ptype_regex(keywords) -> str:
    return r"(?<![A-Z0-9])(?:" + "|".join(re.escape(k) for k in keywords) + r")S?(?![A-Z0-9])"


def _ptype_switch_expr() -> dict:
    from routes.sales_dashboard.stock_turn import _all_ptypes, _OTHER_PTYPE
    up = {"$toUpper": {"$ifNull": ["$product", ""]}}
    branches = [{"case": {"$regexMatch": {"input": up, "regex": _ptype_regex(k)}}, "then": c} for c, _l, k in _all_ptypes() if k]
    return {"$switch": {"branches": branches, "default": _OTHER_PTYPE}}


def resolve_product_type(text) -> Optional[str]:
    """'bangles' / 'Bangle' / 'KADA' / 'BANGLE' → 'BANGLE' (code); None when nothing matches."""
    from routes.sales_dashboard.stock_turn import _all_ptypes, _product_type
    s = re.sub(r"[^A-Z0-9 ]", " ", str(text or "").upper()).strip()
    if not s:
        return None
    for code, label, kws in _all_ptypes():
        if s in (code, label.upper(), label.upper() + "S") or s.rstrip("S") in (code, label.upper()):
            return code
    code = _product_type(s)
    return code if code and code != "OTHER" else None


def _purity(v) -> Optional[str]:
    s = re.sub(r"\s+", "", str(v or "")).upper().replace("KT", "K").replace("KARAT", "K").replace("CARAT", "K")
    if re.fullmatch(r"\d{2}", s):
        s += "K"
    return s or None


def resolve_period(spec: dict, now: datetime):
    df, dt, label, _kind = _resolve_period(spec, now)
    return df, dt, label


def _group_label(key: str, raw) -> str:
    if raw is None or raw == "":
        return "UNSPECIFIED"
    if key == "article_type":
        return ARTICLE_LABELS.get(str(raw).upper(), str(raw))
    if key == "product_type":
        from routes.sales_dashboard.stock_turn import _ptype_label
        return _ptype_label(str(raw))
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


GROWTH_KEYS = ("turnover_net", "turnover_gross", "gross_profit", "bills", "pieces", "gold_weight_g", "silver_weight_g", "avg_bill_value", "discount")


def _match_for(date_from: str, date_to: str, base_match: dict) -> dict:
    m = dict(base_match)
    m["date"] = {"$gte": date_from, "$lte": date_to}
    return m


async def _totals_and_groups(match: dict, group_by: Optional[str]):
    home = await home_branch_stages_from_match(db, dict(match))
    base = [{"$match": match}, *home]
    total_rows = await db[SALES_COL].aggregate([*base, _group_stage(None)]).to_list(1)
    total_raw = total_rows[0] if total_rows else {}
    rows = []
    if group_by:
        key_expr = _ptype_switch_expr() if group_by == "product_type" else GROUPS[group_by]
        rows = await db[SALES_COL].aggregate([*base, _group_stage(key_expr), {"$sort": {"net_amount": -1}}]).to_list(500)
    return total_raw, rows


async def sales_turnover(spec: dict, now: datetime, allowed: Optional[list]) -> dict:
    date_from, date_to, period_label, kind = _resolve_period(spec, now)
    history_note = today_note = None
    today = now.date().isoformat()
    if kind == "day" and date_from == date_to == today and not await db[SALES_COL].find_one({"date": today}, {"_id": 1}):
        from routes.walk_in_summary import _latest_bill_date  # pt.530 — sales arrive the next morning: 'today' = the last uploaded day
        date_from = date_to = await _latest_bill_date(now - timedelta(days=1))
        period_label = datetime.strptime(date_from, "%Y-%m-%d").strftime("%d/%m/%Y")
        today_note = f"Today's sales are uploaded tomorrow morning — these are the figures for {period_label}, the latest uploaded day."
    floor = (now.date() - timedelta(days=HISTORY_DAYS)).isoformat()
    if date_from < floor:
        if date_to < floor:
            return {"intent": "sales_turnover", "period": period_label, "error": f"The assistant can look back {HISTORY_DAYS // 30} months at most (from {floor[8:10]}/{floor[5:7]}/{floor[:4]}); please ask for a later period or use the Sales Dashboard."}
        date_from = floor
        history_note = f"Window clipped to the last {HISTORY_DAYS // 30} months (from {floor[8:10]}/{floor[5:7]}/{floor[:4]})."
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
    pt_raw = (spec.get("filters") or {}).get("product_type") if isinstance(spec.get("filters"), dict) else None
    if pt_raw:
        code = resolve_product_type(pt_raw)
        if code:
            match["$expr"] = {"$eq": [_ptype_switch_expr(), code]}
            filters_applied["product_type"] = _group_label("product_type", code)
        else:
            filters_applied["product_type"] = f"{pt_raw} (not a known product type — ignored)"

    group_by = (spec.get("group_by") or "").strip().lower() or None
    if group_by in ("sales_person", "employee", "staff", "seller"):
        group_by = "salesperson"
    if group_by in ("article", "type", "segment"):
        group_by = "article_type"
    if group_by in ("ptype", "product_types", "item_type", "jewellery_type"):
        group_by = "product_type"
    if group_by in ("store", "branches"):
        group_by = "branch"
    if group_by in ("date", "daily", "days"):
        group_by = "day"
    if group_by in ("karat", "carat"):
        group_by = "purity"
    if group_by and group_by not in GROUPS and group_by != "product_type":
        group_by = None

    total_raw, rows = await _totals_and_groups(match, group_by)
    data_days = len([d for d in (total_raw.get("dates") or []) if d])
    totals = _finish(total_raw, data_days)
    totals["data_days"] = data_days

    out: dict = {
        "intent": "sales_turnover", "period": period_label, "date_from": date_from, "date_to": date_to,
        "branch": want or ("your stores" if aset is not None else "all stores"),
        "filters": filters_applied or None, "totals": totals,
        "definitions": {"turnover_net": "net sales after discount (AED)", "turnover_gross": "sales before discount (AED)",
                        "gross_profit": "same formula as the Sales Dashboard (gold = making + stone margin; studded/silver = profit column; implausible rows guarded)",
                        "bills": "distinct invoices excluding returns", "pieces": "pieces sold net of returns", "weights": "grams", "avg_bill_value": "turnover_net / bills",
                        "growth_pct": "change vs the comparison period, % (null when the earlier period had nothing)"},
    }
    if history_note:
        out["history_note"] = history_note
    if today_note:
        out["today_note"] = today_note
    if not total_raw or (totals["turnover_net"] == 0 and totals["bills"] == 0):
        out["note"] = f"No sales rows found for {period_label}" + (f" in {want}" if want else "") + (" with those filters." if filters_applied else ".")
        return out

    prev_rows_by_key: Dict[str, dict] = {}
    cw = compare_window(date_from, date_to, kind, spec.get("compare"))
    if cw:
        p_from, p_to, p_label, p_mode = cw
        p_raw, p_rows = await _totals_and_groups(_match_for(p_from, p_to, match), group_by)
        p_days = len([d for d in (p_raw.get("dates") or []) if d])
        p_tot = _finish(p_raw, p_days)
        p_tot["data_days"] = p_days
        out["comparison"] = {"mode": p_mode, "label": p_label, "date_from": p_from, "date_to": p_to, "totals": p_tot,
                             "growth_pct": growth(totals, p_tot, GROWTH_KEYS)}
        prev_rows_by_key = {_group_label(group_by, r.get("_id")): r for r in p_rows} if group_by else {}

    if group_by:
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
            if cw:
                pr = prev_rows_by_key.get(f["key"])
                pf = _finish(pr, 0) if pr else {}
                f["previous_turnover_net"] = pf.get("turnover_net", 0)
                f["previous_bills"] = pf.get("bills", 0)
                f["growth_pct"] = growth(f, pf, ("turnover_net", "gross_profit", "bills", "gold_weight_g"))
            breakdown.append(f)
        if len(rows) > limit:
            rest = rows[limit:]
            breakdown.append({"key": f"OTHERS ({len(rest)})", "turnover_net": round(sum(float(r.get("net_amount") or 0) for r in rest), 2),
                              "bills": len({i for r in rest for i in (r.get("invoices") or [])}),
                              "share_pct": round(sum(float(r.get("net_amount") or 0) for r in rest) / net_total * 100, 2) if net_total else 0})
        out["group_by"] = group_by
        out["breakdown"] = breakdown
    return out
