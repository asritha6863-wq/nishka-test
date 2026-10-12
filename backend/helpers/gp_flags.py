"""Capped sale rows ("profit warnings") — one place that knows which rows the
implausible-GP guard is NOT counting right now, so the staff card, the director
rows, the Incentive Audit, the reconciliation and the alerts all agree.

A row is `capped` when its GP exceeds the auto-cap % of its net sale and it is
neither accepted (`gp_trusted`) nor reclaimed (barcode whitelist)."""
from database import db
from helpers.gp_expr import SILVER_GUARD_EXEMPT, get_gp_plausible_ratio, get_gp_whitelist

SALES_COL = "sales_invoices"


def gp_flag_stages(match_filter, ratio, whitelist):
    """Rows whose GP (gold: making + stone margin · studded: Profit column) exceeds `ratio` of net, each labelled
    `_status` capped | accepted | reclaimed with `_capped` (what reports count) and `_excluded` (primary − counted)."""
    making = {"$add": [
        {"$subtract": [{"$ifNull": ["$collected_making", 0]}, {"$ifNull": ["$making_cost", 0]}]},
        {"$subtract": [{"$ifNull": ["$stone_collected", 0]}, {"$ifNull": ["$stone_cost", 0]}]},
    ]}
    return [
        {"$match": match_filter},
        {"$addFields": {
            "_is_gold": {"$in": ["$article_type", ["GJW", "GCGB"]]},
            "_net": {"$ifNull": ["$net_amount", 0]},
            "_raw": {"$ifNull": ["$profit", 0]},
            "_making": making,
            "_wl": {"$in": [{"$toUpper": {"$ifNull": ["$barcode", ""]}}, whitelist]},
            "_trusted": {"$eq": [{"$ifNull": ["$gp_trusted", False]}, True]},
        }},
        {"$addFields": {
            "_primary": {"$cond": ["$_is_gold", "$_making", "$_raw"]},
            "_alt": {"$cond": ["$_is_gold", "$_raw", "$_making"]},
            "_ceil": {"$multiply": [ratio, "$_net"]},
        }},
        {"$match": {"$expr": {"$and": [
            {"$gt": ["$_net", 0]},
            {"$gt": ["$_primary", "$_ceil"]},
            {"$not": [{"$in": ["$article_type", SILVER_GUARD_EXEMPT]}]},
        ]}}},
        {"$addFields": {
            "_status": {"$cond": ["$_trusted", "accepted", {"$cond": ["$_wl", "reclaimed", "capped"]}]},
            "_capped": {"$cond": [
                {"$or": ["$_trusted", "$_wl"]}, "$_primary",
                {"$cond": [{"$and": [{"$gte": ["$_alt", 0]}, {"$lte": ["$_alt", "$_ceil"]}]}, "$_alt", 0]},
            ]},
        }},
        {"$addFields": {"_excluded": {"$subtract": ["$_primary", "$_capped"]}}},
    ]


_ROW = {"$project": {
    "_id": 0, "row_fingerprint": 1, "branch": 1, "date": 1, "sales_person": 1, "article_type": 1, "upload_batch_id": 1,
    "invoice_no": {"$ifNull": ["$invoice_no", ""]}, "barcode": {"$ifNull": ["$barcode", ""]}, "product": {"$ifNull": ["$product", ""]},
    "net_amount": {"$round": ["$_net", 2]}, "gp_used": {"$round": ["$_primary", 2]},
    "gp_pct": {"$round": [{"$multiply": [{"$divide": ["$_primary", "$_net"]}, 100]}, 1]},
    "excluded_profit": {"$round": ["$_excluded", 2]},
}}


def month_range(year: int, month: int) -> tuple:
    import calendar
    return f"{year}-{month:02d}-01", f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]}"


def ddmm(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if iso and len(iso) >= 10 else (iso or "")


async def open_capped_rows(match_filter: dict, limit: int = 1000) -> list:
    """Still-open capped rows (not accepted, not reclaimed) for `match_filter`, biggest exclusion first."""
    stages = gp_flag_stages(match_filter, get_gp_plausible_ratio(), get_gp_whitelist())
    stages += [{"$match": {"_status": "capped"}}, {"$sort": {"_excluded": -1}}, {"$limit": limit}, _ROW]
    return await db[SALES_COL].aggregate(stages).to_list(limit)


def _key(name) -> str:
    return " ".join(str(name or "").upper().split())


async def under_review_by_salesperson(date_from: str, date_to: str, sales_persons=None, max_bills: int = 20) -> dict:
    """{UPPER salesperson: {count, excluded_gp, bills[]}} of open capped rows in the period."""
    match: dict = {"date": {"$gte": date_from, "$lte": date_to}}
    if sales_persons:
        match["sales_person"] = {"$in": list(sales_persons)}
    out: dict = {}
    for r in await open_capped_rows(match):
        e = out.setdefault(_key(r.get("sales_person")), {"count": 0, "excluded_gp": 0.0, "bills": []})
        e["count"] += 1
        e["excluded_gp"] = round(e["excluded_gp"] + float(r.get("excluded_profit") or 0), 2)
        if len(e["bills"]) < max_bills:
            e["bills"].append({
                "invoice_no": r.get("invoice_no"), "date": r.get("date"), "date_ddmm": ddmm(r.get("date")), "branch": r.get("branch"),
                "product": r.get("product"), "article_type": r.get("article_type"), "net_amount": r.get("net_amount"),
                "gp_pct": r.get("gp_pct"), "excluded_profit": r.get("excluded_profit"), "upload_batch_id": r.get("upload_batch_id"),
            })
    return out


def under_review_for(ur_map: dict, name) -> dict:
    return ur_map.get(_key(name)) or {"count": 0, "excluded_gp": 0.0, "bills": []}
