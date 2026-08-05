# ruff: noqa: F403, F405
"""Stock Turn — product- and category-level stock-turn (inventory velocity)
for jewellery, computed branch-wise from live sales weight/pieces against an
admin-uploaded "Average Stock" and "Proposal Stock" (grams + pieces).

Formula (per user):
    stock_turn = ((sales_qty / days_in_range) * 365) / average_stock

Applied on WEIGHT (grams, `gross_wt`) — matching the user's worked example —
and on PIECES (`pcs`). Sales are NET of returns (return lines carry negative
gross_wt / pcs so a plain $sum yields the net figure).

The "Average Stock" and "Proposal Stock" are uploaded via an Excel template at
the branch + category + product level (collection `stock_turn_inventory`).
Category-level figures are a roll-up of that branch/category's products.

Branch scope: a director sees only the branch(es) they lead; HQ/SuperAdmin see
all — enforced via `get_user_allowed_branches` exactly like the drill-downs.
"""
from .core import *  # noqa: F401,F403

STOCK_INV_COL = "stock_turn_inventory"

# Report TTL cache — the all-branches roll-up is a CPU-bound aggregation that
# can cold-start slowly and 502 at the ingress under load. Mirrors the
# /v2/targets cache. Invalidated immediately on upload so a freshly-saved stock
# reflects on the next load.
import time as _st_time  # noqa: E402
_ST_REPORT_CACHE: Dict[str, tuple] = {}
_ST_REPORT_TTL = 120.0


def _clear_stock_turn_cache():
    _ST_REPORT_CACHE.clear()


def _cat_label(article_type: Optional[str]) -> str:
    """Map the reliable `article_type` code to the app's canonical category
    label (uppercased). The raw `category` field is legacy/polluted (holds
    collection/origin values like UAE, KUWAITI, CASTING), so we never group on
    it — we use article_type, matching the Sales Dashboard everywhere else."""
    at = (article_type or "").strip().upper()
    return (ARTICLE_LABELS.get(at) or at or "OTHER").upper()


# pt.105 — Diamond Jewellery is measured in CARATS (stone weight), not grams.
# Only Diamond Jewellery (DJW) switches unit; every other line stays in grams.
# The carat weight counted is `diamond_carat` (diamonds only, per user).
CARAT_CATEGORIES = {"DIAMOND JEWELLERY"}
CARAT_ARTICLE_TYPES = {"DJW"}


def _cat_unit(cat: Optional[str]) -> str:
    return "ct" if (cat or "").strip().upper() in CARAT_CATEGORIES else "g"


# Per-row weight expression for aggregations: DJW contributes diamond carats,
# everything else contributes gross grams. Sums stay NET of returns (return
# lines carry negative values).
_SALES_WT_EXPR = {"$sum": {"$cond": [
    {"$eq": ["$article_type", "DJW"]},
    {"$ifNull": ["$diamond_carat", 0]},
    {"$ifNull": ["$gross_wt", 0]},
]}}


# pt.106 — configurable healthy-turn GOALS per group. Diamonds move slower than
# gold and coins faster, so one fixed target no longer fits all. Admins set
# these in the portal; the mobile app reads them. They drive the on-screen
# velocity colours, the alert bands, and the template's proposal prefill.
_ST_SETTINGS_KEY = "stock_turn_settings"
_ST_SETTINGS_DEFAULTS = {"jewellery_turn": 4.0, "coins_turn": 6.0, "diamond_turn": 2.0}
_ST_SETTINGS_ADMIN_ROLES = {"superadmin", "coo", "chairman", "md", "hr"}


async def _get_turn_settings() -> dict:
    doc = await db.app_settings.find_one({"_id": _ST_SETTINGS_KEY}) or {}
    out = dict(_ST_SETTINGS_DEFAULTS)
    for k in list(out.keys()):
        try:
            v = float(doc.get(k))
            if v > 0:
                out[k] = round(v, 2)
        except (TypeError, ValueError):
            pass
    # pt.106 — optional admin override for the diamond AED/carat valuation.
    # 0 (or unset) means "use the auto-derived rate from sales history".
    try:
        ov = float(doc.get("diamond_aed_per_ct_override") or 0)
        out["diamond_aed_per_ct_override"] = round(ov, 2) if ov > 0 else 0.0
    except (TypeError, ValueError):
        out["diamond_aed_per_ct_override"] = 0.0
    return out


def _turn_goal(category: str, settings: dict) -> float:
    u = (category or "").strip().upper()
    if u == "GOLD COINS & BARS":
        return settings.get("coins_turn", 6.0)
    if u == "DIAMOND JEWELLERY":
        return settings.get("diamond_turn", 2.0)
    return settings.get("jewellery_turn", 4.0)


def _iso_to_ddmmyyyy(iso: str) -> str:
    try:
        y, m, d = str(iso)[:10].split("-")
        return f"{d}/{m}/{y}"
    except Exception:
        return iso or ""


# ---------------------------------------------------------------------------
# Scope helper — mirrors purity_pivot._scoped_branch_filter.
# ---------------------------------------------------------------------------
async def _stock_scope(employee_id: Optional[str], branch: Optional[str]):
    """Resolve the caller's allowed branch set + a Mongo clause for
    `sales_invoices.branch`.

    Returns (final_canon:set|None, mongo_clause:dict|None):
      • final_canon = None → all branches (HQ/management)
      • final_canon = {"KARAMA", ...} → only these
      • mongo_clause = {"$in": [...spelling variants...]} or None (all)
    Raises 403 if `branch` requests something outside scope.
    """
    from helpers.branch_scope import get_user_allowed_branches
    allowed = await get_user_allowed_branches(db, employee_id)
    allowed_norm = {normalize_branch(b) for b in allowed} if allowed is not None else None

    requested = None
    if branch:
        requested = {normalize_branch(b) for b in branch.split(",") if b.strip()}
        if allowed_norm is not None and not requested.issubset(allowed_norm):
            raise HTTPException(status_code=403, detail="Requested branches outside your scope.")

    final = requested if requested is not None else allowed_norm
    if final is None:
        return None, None
    expanded = set()
    for cn in final:
        expanded.update(get_all_variants(cn))
    return final, ({"$in": list(expanded)} if expanded else {"$in": ["__none__"]})


def _parse_range(from_date: str, to_date: str):
    from datetime import date as _date
    try:
        d1 = _date.fromisoformat(str(from_date)[:10])
        d2 = _date.fromisoformat(str(to_date)[:10])
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid from_date / to_date. Expected YYYY-MM-DD.")
    if d2 < d1:
        d1, d2 = d2, d1
    days = (d2 - d1).days + 1
    return d1.isoformat(), d2.isoformat(), days


def _turn(sales_qty: float, days: int, avg_stock: float):
    """((sales/days)*365)/avg_stock — None when avg_stock not set (>0)."""
    if not avg_stock or avg_stock <= 0:
        return None
    annualized = (sales_qty / days) * 365 if days else 0.0
    return round(annualized / avg_stock, 2)


def _annualized(sales_qty: float, days: int):
    return round((sales_qty / days) * 365, 3) if days else 0.0


# ---------------------------------------------------------------------------
# REPORT — the computed stock-turn view (product + category, branch-wise).
# ---------------------------------------------------------------------------
@router.get("/stock-turn/report")
async def get_stock_turn_report(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    from_date: str = Query(..., description="YYYY-MM-DD (inclusive)"),
    to_date: str = Query(..., description="YYYY-MM-DD (inclusive)"),
    branch: Optional[str] = Query(None, description="Optional CSV of branches on top of role scope"),
    category: Optional[str] = Query(None, description="Optional exact category filter"),
):
    final, clause = await _stock_scope(employee_id, branch)
    d_from, d_to, days = _parse_range(from_date, to_date)
    settings = await _get_turn_settings()

    _ck = f"{employee_id}|{d_from}|{d_to}|{branch}|{category}"
    _hit = _ST_REPORT_CACHE.get(_ck)
    if _hit and (_st_time.time() - _hit[0]) < _ST_REPORT_TTL:
        return _hit[1]

    match: Dict = {"date": {"$gte": d_from, "$lte": d_to}}
    if clause:
        match["branch"] = clause
    cat_filter = category.strip().upper() if category else None

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": {"branch": "$branch", "article_type": "$article_type", "purity": "$purity", "product": "$product"},
            "sales_wt": _SALES_WT_EXPR,
            "sales_pcs": {"$sum": {"$ifNull": ["$pcs", 0]}},
        }},
    ]

    # key = (branch_canon, CATEGORY_LABEL, PURITY_UPPER, PRODUCT_UPPER) → aggregate
    sales_map: Dict[tuple, dict] = {}
    async for r in db.sales_invoices.aggregate(pipeline):
        _id = r["_id"]
        b = normalize_branch(_id.get("branch") or "")
        cat = _cat_label(_id.get("article_type"))
        pur = (_id.get("purity") or "").strip().upper() or "—"
        prod = (_id.get("product") or "").strip().upper()
        if not b or not prod:
            continue
        if cat_filter and cat != cat_filter:
            continue
        k = (b, cat, pur, prod)
        cur = sales_map.get(k)
        if cur:
            cur["sales_wt"] = round(cur["sales_wt"] + (r.get("sales_wt") or 0), 3)
            cur["sales_pcs"] += int(r.get("sales_pcs") or 0)
        else:
            sales_map[k] = {
                "sales_wt": round(r.get("sales_wt") or 0, 3),
                "sales_pcs": int(r.get("sales_pcs") or 0),
            }

    # Inventory (avg + proposal stock) in scope.
    inv_q: Dict = {}
    if final is not None:
        inv_q["branch"] = {"$in": [normalize_branch(b) for b in final]}
    if cat_filter:
        inv_q["category"] = cat_filter
    inv_map: Dict[tuple, dict] = {}
    async for d in db[STOCK_INV_COL].find(inv_q, {"_id": 0}):
        key = (normalize_branch(d.get("branch") or ""), (d.get("category") or "").strip().upper(),
               (d.get("purity") or "").strip().upper() or "—", (d.get("product") or "").strip().upper())
        inv_map[key] = d

    # Merge sales + inventory keys (a product with stock but no sales = dead
    # stock, turn 0; a product with sales but no stock = turn unknown/None).
    all_keys = set(sales_map.keys()) | set(inv_map.keys())

    # branch -> category -> purity -> list[product rows]
    grouped: Dict[str, Dict[str, Dict[str, list]]] = {}
    for key in all_keys:
        b, cat, pur, prod = key
        s = sales_map.get(key) or {}
        inv = inv_map.get(key) or {}
        sales_wt = float(s.get("sales_wt") or 0)
        sales_pcs = int(s.get("sales_pcs") or 0)
        avg_wt = float(inv.get("avg_stock_wt") or 0)
        avg_pcs = float(inv.get("avg_stock_pcs") or 0)
        prop_wt = float(inv.get("proposal_stock_wt") or 0)
        prop_pcs = float(inv.get("proposal_stock_pcs") or 0)
        row = {
            "product": prod,
            "purity": pur,
            "unit": _cat_unit(cat),
            "sales_wt": round(sales_wt, 3),
            "sales_pcs": sales_pcs,
            "avg_stock_wt": round(avg_wt, 3),
            "avg_stock_pcs": round(avg_pcs, 2),
            "proposal_stock_wt": round(prop_wt, 3),
            "proposal_stock_pcs": round(prop_pcs, 2),
            "annualized_wt": _annualized(sales_wt, days),
            "annualized_pcs": _annualized(sales_pcs, days),
            "stock_turn_wt": _turn(sales_wt, days, avg_wt),
            "stock_turn_pcs": _turn(sales_pcs, days, avg_pcs),
        }
        grouped.setdefault(b, {}).setdefault(cat, {}).setdefault(pur, []).append(row)

    def _agg(rows):
        return {
            "sales_wt": sum(r["sales_wt"] for r in rows),
            "sales_pcs": sum(r["sales_pcs"] for r in rows),
            "avg_stock_wt": sum(r["avg_stock_wt"] for r in rows),
            "avg_stock_pcs": sum(r["avg_stock_pcs"] for r in rows),
            "proposal_stock_wt": sum(r["proposal_stock_wt"] for r in rows),
            "proposal_stock_pcs": sum(r["proposal_stock_pcs"] for r in rows),
        }

    def _metrics(a):
        return {
            "sales_wt": round(a["sales_wt"], 3),
            "sales_pcs": int(a["sales_pcs"]),
            "avg_stock_wt": round(a["avg_stock_wt"], 3),
            "avg_stock_pcs": round(a["avg_stock_pcs"], 2),
            "proposal_stock_wt": round(a["proposal_stock_wt"], 3),
            "proposal_stock_pcs": round(a["proposal_stock_pcs"], 2),
            "annualized_wt": _annualized(a["sales_wt"], days),
            "annualized_pcs": _annualized(a["sales_pcs"], days),
            "stock_turn_wt": _turn(a["sales_wt"], days, a["avg_stock_wt"]),
            "stock_turn_pcs": _turn(a["sales_pcs"], days, a["avg_stock_pcs"]),
        }

    branches_out = []
    for b in sorted(grouped.keys()):
        cats_out = []
        b_rows: list = []
        for cat in grouped[b]:
            purities_out = []
            cat_rows: list = []
            for pur in grouped[b][cat]:
                prods = grouped[b][cat][pur]
                prods.sort(key=lambda p: p["sales_wt"], reverse=True)
                cat_rows.extend(prods)
                pm = _metrics(_agg(prods))
                pm.update({"purity": pur, "unit": _cat_unit(cat), "product_count": len(prods), "products": prods})
                purities_out.append(pm)
            purities_out.sort(key=lambda x: x["sales_wt"], reverse=True)
            cm = _metrics(_agg(cat_rows))
            cm.update({"category": cat, "unit": _cat_unit(cat), "turn_goal": _turn_goal(cat, settings),
                       "product_count": len(cat_rows),
                       "purity_count": len(purities_out), "purities": purities_out})
            cats_out.append(cm)
            b_rows.extend(cat_rows)
        cats_out.sort(key=lambda c: c["sales_wt"], reverse=True)
        # pt.105 — branch weight totals can't mix grams (metal) with carats
        # (diamonds), so split them; pieces are unit-agnostic. Turn is shown
        # per unit-group (metal vs stone), never as one mixed branch number.
        metal_cats = [c for c in cats_out if c["unit"] == "g"]
        stone_cats = [c for c in cats_out if c["unit"] == "ct"]
        sw_metal = sum(c["sales_wt"] for c in metal_cats)
        sw_stone = sum(c["sales_wt"] for c in stone_cats)
        aw_metal = sum(c["avg_stock_wt"] for c in metal_cats)
        aw_stone = sum(c["avg_stock_wt"] for c in stone_cats)
        pw_metal = sum(c["proposal_stock_wt"] for c in metal_cats)
        pw_stone = sum(c["proposal_stock_wt"] for c in stone_cats)
        tot_pcs = sum(c["sales_pcs"] for c in cats_out)
        tot_avg_pcs = sum(c["avg_stock_pcs"] for c in cats_out)
        bm = {
            "branch": b,
            "categories": cats_out,
            "sales_wt": round(sw_metal, 3),
            "sales_wt_stone": round(sw_stone, 3),
            "sales_pcs": int(tot_pcs),
            "avg_stock_wt": round(aw_metal, 3),
            "avg_stock_wt_stone": round(aw_stone, 3),
            "proposal_stock_wt": round(pw_metal, 3),
            "proposal_stock_wt_stone": round(pw_stone, 3),
            "annualized_wt": _annualized(sw_metal, days),
            "stock_turn_wt": _turn(sw_metal, days, aw_metal),
            "stock_turn_wt_stone": _turn(sw_stone, days, aw_stone),
            "stock_turn_pcs": _turn(tot_pcs, days, tot_avg_pcs),
            "has_metal": bool(metal_cats),
            "has_stone": bool(stone_cats),
        }
        branches_out.append(bm)

    # pt.106 — average realised AED per diamond carat, from Diamond Jewellery
    # sales in this same window/scope, so directors can value diamond stock.
    dia_rate = 0.0
    dia_match = dict(match)
    dia_match["article_type"] = "DJW"
    dia_agg = await db.sales_invoices.aggregate([
        {"$match": dia_match},
        {"$group": {"_id": None,
                    "amt": {"$sum": {"$ifNull": ["$net_amount", 0]}},
                    "ct": {"$sum": {"$ifNull": ["$diamond_carat", 0]}}}},
    ]).to_list(1)
    if dia_agg and dia_agg[0].get("ct"):
        dia_rate = round((dia_agg[0].get("amt") or 0) / dia_agg[0]["ct"], 2)

    # pt.106 — an admin can pin the valuation rate; otherwise use the auto rate.
    dia_override = float(settings.get("diamond_aed_per_ct_override") or 0)
    dia_effective = dia_override if dia_override > 0 else dia_rate

    _payload = {
        "from_date": d_from,
        "to_date": d_to,
        "days": days,
        "scope_branches": (sorted(final) if final is not None else None),
        "has_inventory": bool(inv_map),
        "turn_goals": settings,
        "diamond_aed_per_ct": dia_effective,
        "diamond_aed_per_ct_auto": dia_rate,
        "diamond_aed_per_ct_override": dia_override,
        "branches": branches_out,
    }
    _ST_REPORT_CACHE[_ck] = (_st_time.time(), _payload)
    return _payload


# ---------------------------------------------------------------------------
# SETTINGS — configurable turn goals (admins set; mobile reads).
# ---------------------------------------------------------------------------
@router.get("/stock-turn/settings")
async def get_stock_turn_settings():
    return await _get_turn_settings()


@router.put("/stock-turn/settings")
async def update_stock_turn_settings(
    employee_id: str = Query(...),
    jewellery_turn: Optional[float] = Query(None),
    coins_turn: Optional[float] = Query(None),
    diamond_turn: Optional[float] = Query(None),
    diamond_aed_per_ct: Optional[float] = Query(None),
):
    from datetime import datetime, timezone
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "role": 1})
    if not u or (u.get("role") or "").lower() not in _ST_SETTINGS_ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Only admins can change turn goals.")
    upd: Dict = {}
    for k, v in {"jewellery_turn": jewellery_turn, "coins_turn": coins_turn, "diamond_turn": diamond_turn}.items():
        if v is not None:
            if v <= 0 or v > 100:
                raise HTTPException(status_code=400, detail=f"{k} must be between 0 and 100.")
            upd[k] = round(float(v), 2)
    # pt.106 — diamond valuation override; pass 0 to clear it (revert to auto).
    if diamond_aed_per_ct is not None:
        if diamond_aed_per_ct < 0 or diamond_aed_per_ct > 10_000_000:
            raise HTTPException(status_code=400, detail="diamond_aed_per_ct out of range.")
        upd["diamond_aed_per_ct_override"] = round(float(diamond_aed_per_ct), 2)
    if not upd:
        raise HTTPException(status_code=400, detail="No goals provided.")
    upd["updated_at"] = datetime.now(timezone.utc).isoformat()
    upd["updated_by"] = employee_id
    await db.app_settings.update_one({"_id": _ST_SETTINGS_KEY}, {"$set": upd}, upsert=True)
    _clear_stock_turn_cache()
    return await _get_turn_settings()


# ---------------------------------------------------------------------------
# TEMPLATE — download an Excel to fill in Average + Proposal stock.
# ---------------------------------------------------------------------------
_TEMPLATE_HEADERS = [
    "branch", "category", "purity", "product", "unit",
    "Avg Stock (g / ct)", "Avg Stock (pcs)",
    "Proposal (g / ct)", "Proposal (pcs)",
]


@router.get("/stock-turn/template")
async def download_stock_turn_template(
    employee_id: str = Query(..., description="Caller — drives branch scope"),
    branch: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD — seeds a reference 'sales' column for the range"),
    to_date: Optional[str] = Query(None),
):
    """Excel template listing every branch+category+product that has sold (in
    scope), pre-filled with any already-saved Average/Proposal stock. Edit the
    stock columns and re-upload via `/stock-turn/upload`."""
    final, clause = await _stock_scope(employee_id, branch)

    d_from = d_to = None
    days = 0
    if from_date and to_date:
        d_from, d_to, days = _parse_range(from_date, to_date)

    match: Dict = {"sales_person": {"$ne": None}}
    if clause:
        match["branch"] = clause
    if d_from:
        match["date"] = {"$gte": d_from, "$lte": d_to}

    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": {"branch": "$branch", "article_type": "$article_type", "purity": "$purity", "product": "$product"},
            "sales_wt": _SALES_WT_EXPR,
            "sales_pcs": {"$sum": {"$ifNull": ["$pcs", 0]}},
        }},
    ]
    rows: Dict[tuple, dict] = {}
    async for r in db.sales_invoices.aggregate(pipeline):
        _id = r["_id"]
        b = normalize_branch(_id.get("branch") or "")
        cat = _cat_label(_id.get("article_type"))
        pur = (_id.get("purity") or "").strip().upper() or "—"
        prod = (_id.get("product") or "").strip().upper()
        if not b or not prod:
            continue
        k = (b, cat, pur, prod)
        cur = rows.get(k)
        if cur:
            cur["sales_wt"] = round(cur["sales_wt"] + (r.get("sales_wt") or 0), 3)
            cur["sales_pcs"] += int(r.get("sales_pcs") or 0)
        else:
            rows[k] = {
                "sales_wt": round(r.get("sales_wt") or 0, 3),
                "sales_pcs": int(r.get("sales_pcs") or 0),
            }

    # Existing saved inventory (so admins don't lose prior values on re-download).
    inv_q: Dict = {}
    if final is not None:
        inv_q["branch"] = {"$in": [normalize_branch(b) for b in final]}
    inv_map: Dict[tuple, dict] = {}
    async for d in db[STOCK_INV_COL].find(inv_q, {"_id": 0}):
        key = (normalize_branch(d.get("branch") or ""), (d.get("category") or "").strip().upper(),
               (d.get("purity") or "").strip().upper() or "—", (d.get("product") or "").strip().upper())
        inv_map[key] = d
        if key not in rows:
            rows[key] = {"sales_wt": 0, "sales_pcs": 0}

    wb = Workbook()
    ws = wb.active
    ws.title = "Stock Turn"
    ref = bool(d_from)
    headers = list(_TEMPLATE_HEADERS)
    if ref:
        headers += ["sales_wt_ref", "sales_pcs_ref"]
    ws.append(headers)
    hf = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill("solid", fgColor="C04365")
    for c in ws[1]:
        c.font = hf
        c.fill = hfill
        c.alignment = Alignment(horizontal="center", vertical="center")

    settings = await _get_turn_settings()
    for key in sorted(rows.keys()):
        b, cat, pur, prod = key
        inv = inv_map.get(key) or {}
        r = rows[key]
        prop_wt = float(inv.get("proposal_stock_wt") or 0)
        prop_pcs = float(inv.get("proposal_stock_pcs") or 0)
        # pt.104/106 — Proposal Prefill: when no proposal has been saved yet, seed
        # a SUGGESTION from recent sales = annualised sales ÷ the category's turn
        # goal (jewellery/coins/diamonds are admin-configurable), so branches like
        # Safari Mall aren't left blank. Editable.
        if ref and days and prop_wt == 0 and prop_pcs == 0:
            _tt = _turn_goal(cat, settings)
            _ann_wt = (float(r.get("sales_wt", 0)) / days) * 365
            _ann_pcs = (float(r.get("sales_pcs", 0)) / days) * 365
            if _ann_wt > 0:
                prop_wt = round(_ann_wt / _tt, 2)
            if _ann_pcs > 0:
                prop_pcs = round(_ann_pcs / _tt)
        line = [
            b, cat, pur, prod, _cat_unit(cat),
            float(inv.get("avg_stock_wt") or 0),
            float(inv.get("avg_stock_pcs") or 0),
            prop_wt,
            prop_pcs,
        ]
        if ref:
            line += [r.get("sales_wt", 0), r.get("sales_pcs", 0)]
        ws.append(line)

    ws.freeze_panes = "A2"
    widths = {"A": 16, "B": 22, "C": 9, "D": 34, "E": 7, "F": 16, "G": 14, "H": 18, "I": 18, "J": 16, "K": 14}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    ins = wb.create_sheet("README")
    notes = [
        ["How to use the Stock Turn template"],
        [""],
        ["1. Fill in these four columns per product row:"],
        ["   • Avg Stock (g / ct)   — average stock held, in the row's UNIT (see 'unit' column)"],
        ["   • Avg Stock (pcs)      — average stock held, in PIECES"],
        ["   • Proposal (g / ct)    — proposed / recommended stock, same UNIT"],
        ["   • Proposal (pcs)       — proposed / recommended stock, PIECES"],
        [""],
        ["   UNIT column: 'g' = grams (Gold, Coins & Bars, Platinum, etc.);"],
        ["   'ct' = CARATS. Diamond Jewellery is measured in CARATS (diamond stone weight),"],
        ["   so for Diamond Jewellery rows enter the '(g / ct)' columns in CARATS — NOT grams."],
        [""],
        ["2. branch + category + purity + product form the unique key — re-uploading overwrites."],
        ["3. Do NOT rename or reorder the header row."],
        ["4. Stock Turn = ((sales_qty / days) * 365) / average_stock, computed by the app."],
        ["   Weight turn uses the '(g / ct)' avg stock (in the row's unit); pieces turn uses the '(pcs)' avg stock."],
    ]
    if ref:
        notes.append([f"5. sales_wt_ref / sales_pcs_ref show NET sales for {_iso_to_ddmmyyyy(d_from)} → {_iso_to_ddmmyyyy(d_to)} ({days} days) — reference only, not re-uploaded. Diamond Jewellery is in carats."])
        notes.append(["6. Blank proposal cells are pre-seeded with a SUGGESTED level = annualised sales ÷ target turn (jewellery 4×, coins & bars 6×) so no row is left blank. Overwrite with your own figure any time."])
    for r in notes:
        ins.append(r)
    ins.column_dimensions["A"].width = 92

    try:
        from helpers.excel_branding import brand_workbook
        subtitle = f"Branch: {branch or 'ALL IN SCOPE'}"
        if ref:
            subtitle += f"  ·  Sales ref {_iso_to_ddmmyyyy(d_from)}→{_iso_to_ddmmyyyy(d_to)}"
        brand_workbook(wb, title="Stock Turn Template", subtitle=subtitle, span_cols=len(headers))
    except Exception:
        pass

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    bname = (branch or "all-branches").upper().replace(" ", "-")
    filename = f"stock-turn-template_{bname}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# UPLOAD — parse the filled template, upsert Average + Proposal stock.
# ---------------------------------------------------------------------------
@router.post("/stock-turn/upload")
async def upload_stock_turn_excel(
    file: UploadFile = File(...),
    employee_id: Optional[str] = Form(None),
):
    # pt.107 — Upload is a distinct RBAC capability (the "add" action on the
    # stock_turn module). Directors are view-only by default; only roles/users
    # granted "add" in the Permission Center may upload.
    from helpers.permissions import verify_permission
    if not employee_id:
        raise HTTPException(status_code=403, detail="Sign-in required to upload stock.")
    if not await verify_permission(employee_id, "stock_turn", "add"):
        raise HTTPException(status_code=403, detail="You don't have permission to upload stock. Ask an admin to enable Stock Turn upload for your role.")
    try:
        contents = await file.read()
        wb = load_workbook(io.BytesIO(contents), data_only=True)
        ws = wb.active
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not open Excel: {e}")

    # Locate header row.
    raw_headers = []
    header_row_idx = 1
    for r_idx in range(1, min(15, ws.max_row + 1)):
        vals = [str(c.value or "").strip().lower() for c in ws[r_idx]]
        if "branch" in vals and "category" in vals and "product" in vals:
            raw_headers = vals
            header_row_idx = r_idx
            break
    if not raw_headers:
        raw_headers = [str(c.value or "").strip().lower() for c in ws[1]]
    required = {"branch", "category", "product"}
    missing = required - set(raw_headers)
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing required columns: {sorted(missing)}")
    col = {h: i for i, h in enumerate(raw_headers)}
    # pt.107 — space-insensitive lookup so friendly headers like
    # "Avg Stock (g / ct)" match regardless of internal spacing.
    col_ns = {h.replace(" ", ""): i for h, i in col.items()}

    # Scope guard — a scoped caller can only write their own branches.
    final = None
    if employee_id:
        final, _ = await _stock_scope(employee_id, None)

    def _num(row, *names):
        for name in names:
            i = col.get(name)
            if i is None:
                i = col_ns.get(name.replace(" ", ""))
            if i is None or i >= len(row):
                continue
            v = row[i]
            if v in (None, ""):
                continue
            try:
                return float(v)
            except (TypeError, ValueError):
                continue
        return 0.0

    updated = inserted = skipped_scope = 0
    errors: List[str] = []
    now = datetime.now(timezone.utc)

    for row_idx, row in enumerate(ws.iter_rows(min_row=header_row_idx + 1, values_only=True), start=header_row_idx + 1):
        try:
            b = normalize_branch(str(row[col["branch"]] or "").strip())
            cat = str(row[col["category"]] or "").strip().upper()
            pur = (str(row[col["purity"]] or "").strip().upper() if "purity" in col else "") or "—"
            prod = str(row[col["product"]] or "").strip().upper()
        except Exception as e:
            errors.append(f"Row {row_idx}: parse error — {e}")
            continue
        if not b or not prod:
            continue
        if final is not None and b not in final:
            skipped_scope += 1
            continue

        key = {"branch": b, "category": cat, "purity": pur, "product": prod}
        prev = await db[STOCK_INV_COL].find_one(key, {"_id": 1})
        await db[STOCK_INV_COL].update_one(
            key,
            {"$set": {
                **key,
                "avg_stock_wt": _num(row, "avg_stock_wt", "avg_stock_wt_g", "avg stock (g / ct)", "avg stock (g/ct)", "avg stock"),
                "avg_stock_pcs": _num(row, "avg_stock_pcs", "avg stock (pcs)"),
                "proposal_stock_wt": _num(row, "proposal_stock_wt", "proposal_stock_wt_g", "proposal (g / ct)", "proposal (g/ct)", "proposal stock (g / ct)"),
                "proposal_stock_pcs": _num(row, "proposal_stock_pcs", "proposal (pcs)", "proposal stock (pcs)"),
                "updated_at": now,
                "updated_by": employee_id or "excel-upload",
            }, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        if prev:
            updated += 1
        else:
            inserted += 1

    _clear_stock_turn_cache()  # reflect new stock on the next report load
    return {
        "success": True,
        "rows_processed": updated + inserted,
        "inserted": inserted,
        "updated": updated,
        "skipped_out_of_scope": skipped_scope,
        "errors": errors,
    }

# ---------------------------------------------------------------------------
# EXPORT — the computed report as Excel (Products + Categories sheets).
# ---------------------------------------------------------------------------
@router.get("/stock-turn/report/export")
async def export_stock_turn_report(
    employee_id: str = Query(...),
    from_date: str = Query(...),
    to_date: str = Query(...),
    branch: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
):
    data = await get_stock_turn_report(
        employee_id=employee_id, from_date=from_date, to_date=to_date,
        branch=branch, category=category,
    )
    wb = Workbook()
    hf = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill("solid", fgColor="C04365")

    def _style_header(ws):
        for c in ws[1]:
            c.font = hf
            c.fill = hfill
            c.alignment = Alignment(horizontal="center", vertical="center")

    ws1 = wb.active
    ws1.title = "Products"
    phead = ["Branch", "Category", "Purity", "Product", "Unit", "Sales Wt", "Sales Pcs",
             "Avg Stock", "Proposal Stock", "Annualized Wt",
             "Stock Turn (Wt)", "Avg Stock (pcs)", "Stock Turn (Pcs)", "Stock Value (AED)"]
    ws1.append(phead)
    _style_header(ws1)

    ws2 = wb.create_sheet("Categories")
    chead = ["Branch", "Category", "Unit", "Purities", "Products", "Sales Wt", "Sales Pcs",
             "Avg Stock", "Proposal Stock", "Annualized Wt",
             "Stock Turn (Wt)", "Stock Turn (Pcs)", "Stock Value (AED)"]
    ws2.append(chead)
    _style_header(ws2)

    ws3 = wb.create_sheet("Purities")
    puhead = ["Branch", "Category", "Purity", "Unit", "Products", "Sales Wt", "Sales Pcs",
              "Avg Stock", "Proposal Stock", "Annualized Wt",
              "Stock Turn (Wt)", "Stock Turn (Pcs)", "Stock Value (AED)"]
    ws3.append(puhead)
    _style_header(ws3)

    def _v(x):
        return "" if x is None else x

    _dia_rate = data.get("diamond_aed_per_ct", 0) or 0

    def _stock_value(row):
        # Diamond stock value = avg stock carats × realised AED/carat (diamonds only)
        if row.get("unit") == "ct" and _dia_rate > 0:
            return round((row.get("avg_stock_wt") or 0) * _dia_rate)
        return ""

    for b in data.get("branches", []):
        for c in b.get("categories", []):
            ws2.append([
                b["branch"], c["category"], c.get("unit", "g"), c.get("purity_count", 0), c["product_count"], c["sales_wt"], c["sales_pcs"],
                c["avg_stock_wt"], c["proposal_stock_wt"], c["annualized_wt"],
                _v(c["stock_turn_wt"]), _v(c["stock_turn_pcs"]), _stock_value(c),
            ])
            for pu in c.get("purities", []):
                ws3.append([
                    b["branch"], c["category"], pu["purity"], pu.get("unit", "g"), pu["product_count"], pu["sales_wt"], pu["sales_pcs"],
                    pu["avg_stock_wt"], pu["proposal_stock_wt"], pu["annualized_wt"],
                    _v(pu["stock_turn_wt"]), _v(pu["stock_turn_pcs"]), _stock_value(pu),
                ])
                for p in pu.get("products", []):
                    ws1.append([
                        b["branch"], c["category"], pu["purity"], p["product"], p.get("unit", "g"), p["sales_wt"], p["sales_pcs"],
                        p["avg_stock_wt"], p["proposal_stock_wt"], p["annualized_wt"],
                        _v(p["stock_turn_wt"]), p["avg_stock_pcs"], _v(p["stock_turn_pcs"]), _stock_value(p),
                    ])

    for ws, widths in ((ws1, [16, 22, 9, 34, 7, 14, 10, 14, 16, 16, 14, 14, 14, 16]),
                       (ws2, [16, 22, 7, 10, 10, 14, 10, 14, 16, 16, 14, 14, 16]),
                       (ws3, [16, 22, 9, 7, 10, 14, 10, 14, 16, 16, 14, 14, 16])):
        ws.freeze_panes = "A2"
        for i, w in enumerate(widths, start=1):
            from openpyxl.utils import get_column_letter
            ws.column_dimensions[get_column_letter(i)].width = w

    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title="Stock Turn Report",
                       subtitle=f"{_iso_to_ddmmyyyy(data['from_date'])} → {_iso_to_ddmmyyyy(data['to_date'])}  ·  {data['days']} days",
                       span_cols=len(phead))
    except Exception:
        pass

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    filename = f"stock-turn_{data['from_date']}_to_{data['to_date']}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



# ---------------------------------------------------------------------------
# COMPARE EXPORT — one category's turn side-by-side across branches (matrix).
# ---------------------------------------------------------------------------
_PUR_ORDER = {"24K": 0, "22K": 1, "18K": 2, "14K": 3}


@router.get("/stock-turn/compare/export")
async def export_stock_turn_compare(
    employee_id: str = Query(...),
    from_date: str = Query(...),
    to_date: str = Query(...),
    category: Optional[str] = Query(None, description="Category to compare; defaults to the top category by sales"),
    unit: str = Query("wt", description="wt | pcs"),
):
    data = await get_stock_turn_report(
        employee_id=employee_id, from_date=from_date, to_date=to_date, branch=None, category=None,
    )
    wt = unit != "pcs"
    branches = data.get("branches", [])

    # Category totals to pick the default (top by sales) if none supplied.
    cat_totals: Dict[str, float] = {}
    for b in branches:
        for c in b.get("categories", []):
            cat_totals[c["category"]] = cat_totals.get(c["category"], 0) + c["sales_wt"]
    ordered_cats = sorted(cat_totals, key=lambda k: cat_totals[k], reverse=True)
    active = (category.strip().upper() if category else None)
    if not active or active not in cat_totals:
        active = ordered_cats[0] if ordered_cats else ""

    # Union of purities for the active category, ordered 24K→14K then alpha.
    pur_set = set()
    for b in branches:
        c = next((x for x in b.get("categories", []) if x["category"] == active), None)
        if c:
            for pu in c.get("purities", []):
                pur_set.add(pu["purity"])
    purities = sorted(pur_set, key=lambda p: (_PUR_ORDER.get(p, 90), p))

    wb = Workbook()
    hf = Font(bold=True, color="FFFFFF", size=11)
    hfill = PatternFill("solid", fgColor="0D9488")
    from openpyxl.utils import get_column_letter

    def _matrix(ws, value_getter, is_turn):
        head = ["Branch"] + purities + ["Total"]
        ws.append(head)
        for cell in ws[1]:
            cell.font = hf
            cell.fill = hfill
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for b in branches:
            c = next((x for x in b.get("categories", []) if x["category"] == active), None)
            row = [b["branch"]]
            for pu in purities:
                pr = next((x for x in (c.get("purities", []) if c else []) if x["purity"] == pu), None)
                row.append(value_getter(pr) if pr else "")
            row.append(value_getter(c) if c else "")
            ws.append(row)
        ws.freeze_panes = "B2"
        ws.column_dimensions["A"].width = 18
        for i in range(2, len(head) + 1):
            ws.column_dimensions[get_column_letter(i)].width = 12

    ws1 = wb.active
    ws1.title = "Turn"
    _matrix(ws1, lambda o: (o["stock_turn_wt"] if wt else o["stock_turn_pcs"]) if o else "", True)
    ws2 = wb.create_sheet("Sales")
    _matrix(ws2, lambda o: round(o["sales_wt"] if wt else o["sales_pcs"], 3) if o else "", False)

    try:
        from helpers.excel_branding import brand_workbook
        brand_workbook(wb, title=f"Branch Compare — {active}",
                       subtitle=f"Stock Turn ({'weight (' + _cat_unit(active) + ')' if wt else 'pieces'})  ·  {_iso_to_ddmmyyyy(data['from_date'])} → {_iso_to_ddmmyyyy(data['to_date'])}  ·  {data['days']} days",
                       span_cols=len(purities) + 2)
    except Exception:
        pass

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    safe = (active or "category").replace(" ", "-").replace("/", "-")
    filename = f"stock-turn-compare_{safe}_{data['from_date']}_to_{data['to_date']}.xlsx"
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
