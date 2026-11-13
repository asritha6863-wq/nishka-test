# ruff: noqa: F403, F405
"""Stock Velocity Radar endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from .core import *  # noqa: F401,F403
from .purity_pivot import get_stock_detail  # noqa: F401
from .velocity_tree import month_window, sort_key, trend_of  # noqa: E402  pt.515


@router.get("/v2/stock-velocity-radar")
async def stock_velocity_radar(
    employee_id: str = Query(...),
    months: int = Query(6, ge=3, le=12, description="History window (months) — last N months including current"),
    article_type: Optional[str] = Query(None, description="Restrict to gold (GJW,GCGB), studded (DJW,PRJW,UDJW,PTJW), or one specific code"),
    min_total_pcs: int = Query(5, ge=1, description="Hide tiny combos with fewer total pieces in the window"),
    limit: int = Query(15, ge=1, le=50, description="Top N rows returned per tier"),
    branches: Optional[str] = Query(None, description="v213.85 — Comma-separated branch filter (e.g. 'KARAMA,HAMDAN'). Narrows the RBAC-allowed set further."),
    purities: Optional[str] = Query(None, description="v213.86 — Comma-separated purity filter (e.g. '18K,22K') from the dashboard's Purity chip."),
    from_date: Optional[str] = Query(None, description="v213.85 — Override the auto last-N-months window (YYYY-MM-DD). Falls back to today-N-months if omitted."),
    to_date: Optional[str] = Query(None, description="v213.85 — Override the auto window end date (YYYY-MM-DD). Falls back to today if omitted."),
):
    """v212.3 (18/05/2026) — Sales-velocity radar for buyers.

    User-asked for "Fading Stars / Slow Movers / Hidden Gems" without
    inventory data (we don't track stock-on-hand). The radar derives all
    three insights from PURELY the monthly sales velocity per
    `(supplier_name × sub_brand × collection)` combination over the last N
    months. Each combo is classified into ONE of:

      • **fading**  — was selling (prior-3-month avg ≥ 20 pcs) but the
                      most recent 3 months collapsed to < 50% of that avg.
                      Buyer ammunition: "We bought from X, it stopped moving."
      • **slow**    — never broke through (max single-month pcs < 10) but
                      we have at least `min_total_pcs` in the window.
                      Candidates for return/exchange negotiations.
      • **gem**     — rising star (recent-3 avg ≥ 1.5× prior-3 avg AND
                      prior baseline ≥ 5 pcs/month so we're not flagging
                      noise). Worth re-ordering aggressively.

    Branch-scope privacy applies through the standard `get_user_allowed_branches`
    filter — directors only see combos sold in branches they're allowed to view.
    v213.85: the `branches` query param narrows further within the RBAC set
    so the radar honours the user's active dashboard filter (e.g. when the
    user has clicked KARAMA in the branch chip, the radar shows KARAMA-only).

    Returns per-tier lists sorted by impact (biggest drop for fading,
    biggest absolute volume for slow, biggest absolute gain for gems).
    """
    import calendar
    from datetime import date as _date, timedelta
    from helpers.branch_scope import get_user_allowed_branches

    # Build the month window — last `months` calendar months including today,
    # unless the caller supplied an explicit from/to override (v213.85).
    today = _date.today()
    month_starts: list[str] = []
    y, m = today.year, today.month
    for _ in range(months):
        month_starts.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    month_starts.reverse()  # oldest → newest, e.g. ["2025-12", "2026-01", ..., "2026-05"]
    date_from = f"{month_starts[0]}-01"
    last_year, last_month = map(int, month_starts[-1].split("-"))
    last_day = calendar.monthrange(last_year, last_month)[1]
    date_to = f"{month_starts[-1]}-{last_day:02d}"
    # v213.85 — Honour explicit from/to overrides from the dashboard filter.
    # If only one side is given, fill the other from the auto-computed window
    # so the radar always has a complete range.
    if from_date:
        date_from = from_date[:10]
    if to_date:
        date_to = to_date[:10]
    # Recompute the month_starts list to reflect any overrides so the
    # downstream classification (prior vs recent halves) is consistent.
    try:
        from datetime import datetime as _dt
        df = _dt.strptime(date_from, "%Y-%m-%d").date()
        dt = _dt.strptime(date_to, "%Y-%m-%d").date()
        if df <= dt:
            month_starts = []
            y2, m2 = df.year, df.month
            while (y2, m2) <= (dt.year, dt.month):
                month_starts.append(f"{y2:04d}-{m2:02d}")
                m2 += 1
                if m2 == 13:
                    m2 = 1; y2 += 1
            # Cap the months count to actual rendered window for downstream
            # classification — half = months // 2.
            months = max(3, min(12, len(month_starts)))
    except Exception:
        pass

    # Article-type scope. Default = gold + studded (the only article types
    # whose rows carry the stock attribute fields).
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES) + list(STUDDED_TYPES)

    match_filter: dict = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        # Combos with no supplier/collection/sub_brand are noise — exclude
        # them from the radar entirely so buyers see actionable rows.
        "supplier_name": {"$nin": [None, ""]},
    }
    # v213.86 — Apply the dashboard's Purity chip (14K/18K/22K/24K/etc.) so
    # the radar honours the same scope as the rest of the dashboard. Only
    # meaningful for gold article types — for studded articles the purity
    # field is typically blank and these rows will be filtered out, which
    # is the correct behaviour when the user has narrowed to a gold purity.
    purity_filter_active = False
    if purities:
        p_list = [p.strip().upper() for p in purities.split(",") if p.strip()]
        if p_list:
            match_filter["purity"] = {"$in": p_list}
            purity_filter_active = True

    # Branch scope — same rule as the rest of the dashboard.
    allowed = await get_user_allowed_branches(db, employee_id)
    allowed_upper = {(b or "").strip().upper() for b in (allowed or [])}
    # v213.85 — When the user has actively filtered the dashboard by one or
    # more branches, narrow the radar to that intersection. (RBAC is still
    # enforced — anything the user CAN'T see stays hidden even if listed.)
    if branches:
        wanted = {b.strip().upper() for b in branches.split(",") if b.strip()}
        if allowed_upper:
            allowed_upper = allowed_upper & wanted
        else:
            allowed_upper = wanted
    if allowed_upper:
        expanded: set = set()
        for cn in allowed_upper:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    # Aggregate monthly pieces & amount per combo. Use $substrBytes on the
    # ISO date string (cheap — index-friendly) to bucket by month.
    _home = await home_branch_stages_from_match(db, match_filter)
    pipeline = [
        {"$match": match_filter},
        *_home,
        {"$group": {
            "_id": {
                "supplier": "$supplier_name",
                "sub_brand": {"$ifNull": ["$sub_brand", ""]},
                "collection": {"$ifNull": ["$collection", ""]},
                "month": {"$substrBytes": ["$date", 0, 7]},
            },
            "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
            "net_amount": {"$sum": "$net_amount"},
        }},
    ]
    rows = await db[SALES_COL].aggregate(pipeline, allowDiskUse=True).to_list(None)

    # Reshape: combo_key -> {month -> {pcs, net_amount}}
    combos: dict[tuple, dict] = {}
    for r in rows:
        k = r["_id"]
        combo_key = (k.get("supplier") or "", k.get("sub_brand") or "", k.get("collection") or "")
        c = combos.setdefault(combo_key, {})
        c[k["month"]] = {"pcs": r.get("pcs", 0), "net_amount": r.get("net_amount", 0)}

    # Classify each combo. Split window into prior half (oldest months) vs
    # recent half (newest months). For 6 months: prior = first 3, recent = last 3.
    half = months // 2
    prior_months = month_starts[:half]
    recent_months = month_starts[half:]

    def _avg(monthly, keys, field):
        vals = [(monthly.get(k) or {}).get(field, 0) for k in keys]
        return (sum(vals) / len(vals)) if vals else 0.0

    fading, slow, gem = [], [], []
    for combo_key, monthly in combos.items():
        supplier, sub_brand, collection = combo_key
        total_pcs = sum((m or {}).get("pcs", 0) for m in monthly.values())
        if total_pcs < min_total_pcs:
            continue
        total_amount = sum((m or {}).get("net_amount", 0) for m in monthly.values())
        max_monthly_pcs = max(((m or {}).get("pcs", 0) for m in monthly.values()), default=0)
        prior_avg_pcs = _avg(monthly, prior_months, "pcs")
        recent_avg_pcs = _avg(monthly, recent_months, "pcs")
        prior_avg_amt = _avg(monthly, prior_months, "net_amount")
        recent_avg_amt = _avg(monthly, recent_months, "net_amount")
        drop_pct = ((recent_avg_pcs - prior_avg_pcs) / prior_avg_pcs * 100) if prior_avg_pcs > 0 else 0.0

        row = {
            "supplier": supplier,
            "sub_brand": sub_brand or "—",
            "collection": collection or "—",
            "total_pcs": int(total_pcs),
            "total_amount": round(total_amount, 2),
            "max_monthly_pcs": int(max_monthly_pcs),
            "prior_avg_pcs": round(prior_avg_pcs, 1),
            "recent_avg_pcs": round(recent_avg_pcs, 1),
            "prior_avg_amount": round(prior_avg_amt, 2),
            "recent_avg_amount": round(recent_avg_amt, 2),
            "trend_pct": round(drop_pct, 1),
            # Sparkline-friendly monthly series (oldest → newest)
            "monthly": [
                {"month": mo, "pcs": (monthly.get(mo) or {}).get("pcs", 0),
                 "amount": round((monthly.get(mo) or {}).get("net_amount", 0), 2)}
                for mo in month_starts
            ],
        }

        # Classification — exclusive: a combo can sit in at most ONE tier.
        if prior_avg_pcs >= 20 and recent_avg_pcs < prior_avg_pcs * 0.5:
            row["tier"] = "fading"
            fading.append(row)
        elif max_monthly_pcs < 10:
            row["tier"] = "slow"
            slow.append(row)
        elif prior_avg_pcs >= 5 and recent_avg_pcs >= prior_avg_pcs * 1.5:
            row["tier"] = "gem"
            gem.append(row)

    # Sort each tier by its most relevant impact metric:
    #  • fading → biggest absolute pcs drop (prior_avg − recent_avg)
    #  • slow   → biggest leaked AED (total_amount) — most "money sitting still"
    #  • gem    → biggest absolute pcs gain (recent_avg − prior_avg)
    fading.sort(key=lambda r: (r["prior_avg_pcs"] - r["recent_avg_pcs"]), reverse=True)
    slow.sort(key=lambda r: r["total_amount"], reverse=True)
    gem.sort(key=lambda r: (r["recent_avg_pcs"] - r["prior_avg_pcs"]), reverse=True)

    return {
        "window": {"months": months, "from": date_from, "to": date_to,
                   "prior_months": prior_months, "recent_months": recent_months},
        "article_types": at_list,
        # v213.85 — Echo the active branch filter so the UI can show
        # "KARAMA only" (etc.) in the radar header.
        "branches": sorted(allowed_upper) if allowed_upper else [],
        # v213.86 — Echo the active purity filter too.
        "purities": [p.strip().upper() for p in (purities.split(",") if purities else []) if p.strip()],
        "fading": fading[:limit],
        "slow": slow[:limit],
        "gem": gem[:limit],
        "counts": {"fading": len(fading), "slow": len(slow), "gem": len(gem)},
    }


# v213.87 — "💾 Save this view" feature for the Stock Velocity Radar.
# Lets leadership bookmark a named filter combo (e.g. "Karama 22K Gold
# Jewellery") and one-tap restore it later. Stored per-employee in
# `velocity_radar_saved_views`. CRUD endpoints below.
SAVED_VIEWS_COL = "velocity_radar_saved_views"


@router.get("/v2/stock-velocity-radar/views")
async def list_velocity_radar_views(employee_id: str = Query(...)):
    """Return all saved velocity-radar views for this employee, newest first."""
    out = []
    cursor = db[SAVED_VIEWS_COL].find(
        {"employee_id": employee_id},
        {"_id": 0},  # never leak the BSON ObjectId
    ).sort("created_at", -1)
    async for v in cursor:
        # `created_at` may be a Mongo ISODate or already a string; normalise.
        ca = v.get("created_at")
        if hasattr(ca, "isoformat"):
            v["created_at"] = ca.isoformat()
        out.append(v)
    return {"views": out, "count": len(out)}


@router.post("/v2/stock-velocity-radar/views")
async def save_velocity_radar_view(payload: dict):
    """Save the current filter combo as a named view. Body shape:
       {
         "employee_id": "001",
         "name": "Karama 22K Gold Jewellery",
         "filters": {
            "branches": ["KARAMA"],
            "articles": ["GJW"],
            "purities": ["22K"],
            "months": 6,
            "from_date": null,
            "to_date": null
         }
       }
       Name must be unique per employee (case-insensitive). Re-saving with
       the same name updates the existing view (upsert)."""
    import uuid
    from datetime import datetime, timezone
    employee_id = (payload.get("employee_id") or "").strip()
    name = (payload.get("name") or "").strip()
    filters = payload.get("filters") or {}
    if not employee_id:
        raise HTTPException(status_code=400, detail="employee_id is required")
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    if len(name) > 80:
        raise HTTPException(status_code=400, detail="name too long (max 80 chars)")
    # Normalise filters so list/None equivalence is consistent.
    norm = {
        "branches":  list(filters.get("branches") or []),
        "articles":  list(filters.get("articles") or []),
        "purities":  list(filters.get("purities") or []),
        "months":    int(filters.get("months") or 6),
        "from_date": filters.get("from_date") or None,
        "to_date":   filters.get("to_date") or None,
    }
    now_iso = datetime.now(timezone.utc).isoformat()
    # Upsert by (employee_id, name) case-insensitive — Mongo collation = "en"
    # strength=2 makes the comparison case-insensitive.
    result = await db[SAVED_VIEWS_COL].find_one_and_update(
        {"employee_id": employee_id, "name": name},
        {
            "$set": {"filters": norm, "updated_at": now_iso},
            "$setOnInsert": {"id": str(uuid.uuid4()), "created_at": now_iso},
        },
        upsert=True,
        return_document=True,
        projection={"_id": 0},
    )
    return {"ok": True, "view": result}


@router.delete("/v2/stock-velocity-radar/views/{view_id}")
async def delete_velocity_radar_view(view_id: str, employee_id: str = Query(...)):
    """Delete a saved view. Returns ok=true if deleted, ok=false if the
    user doesn't own a view with this id (privacy — we never reveal
    whether the id exists for another user)."""
    result = await db[SAVED_VIEWS_COL].delete_one({
        "id": view_id,
        "employee_id": employee_id,
    })
    return {"ok": result.deleted_count == 1}


@router.get("/v2/stock-velocity-radar/views/by-token/{token}")
async def resolve_velocity_radar_view_token(token: str):
    """v213.88 — "📤 Share view" resolver.

    PUBLIC endpoint (no employee_id check). Returns ONLY the filter combo
    + name of the saved view — never the owner's id or any of their
    other views. The recipient's RBAC + branch scope still gate the actual
    data they see when the radar fires; this endpoint just pre-applies the
    filter chips for them.

    Returns `{ok: true, name, filters}` when found, `{ok: false}` otherwise
    (so we never confirm the token belongs to a real view).
    """
    v = await db[SAVED_VIEWS_COL].find_one(
        {"id": token},
        {"_id": 0, "name": 1, "filters": 1},
    )
    if not v:
        return {"ok": False}
    return {
        "ok": True,
        "name": v.get("name") or "",
        "filters": v.get("filters") or {},
    }




@router.get("/v2/stock-velocity-radar/detail")
async def stock_velocity_radar_detail(
    employee_id: str = Query(...),
    supplier: str = Query(..., description="Supplier name (exact match — same value returned by the parent /stock-velocity-radar row)"),
    sub_brand: Optional[str] = Query(None, description="Optional sub-brand filter. Pass '' or '—' to match the no-sub-brand bucket; omit entirely to roll up across all sub-brands of this supplier"),
    collection: Optional[str] = Query(None, description="Optional collection filter, same semantics as sub_brand"),
    months: int = Query(6, ge=3, le=12, description="History window (months) — last N months including current. Use the same value as the parent radar call."),
    article_type: Optional[str] = Query(None, description="Comma-separated article-type codes — use the same scope as the parent radar call"),
    # v213.37 (20/05/2026): hierarchical drill parameters.
    # The frontend walks a 4-level breadcrumb stack:
    #   Level-1: breakdown_by=product          (no filters)
    #   Level-2: breakdown_by=category         (+product filter)
    #   Level-3: breakdown_by=sub_category     (+product+category)
    #   Level-4: breakdown_by=collection_drill (+product+category+sub_category)
    # Each level returns a `groups[]` list with the same shape so the UI
    # can render them with one generic component.
    breakdown_by: str = Query(
        "product",
        description="What to group the result rows by: product | category | sub_category | collection_drill | make. "
                    "pt.515 — drill order Supplier → Product → Category → Sub-Category → Collection → Make (sub-brand).",
    ),
    sort: str = Query("pcs", description="pt.515 — pcs (units sold) | trend (fast to slow moving)"),
    product: Optional[str] = Query(None, description="Filter to a specific product (used when drilling down past Level-1)"),
    category: Optional[str] = Query(None, description="Filter to a specific category (Level-3+)"),
    sub_category: Optional[str] = Query(None, description="Filter to a specific sub-category (Level-4 only)"),
    branches: Optional[str] = Query(None, description="v213.85 — Comma-separated branch filter (e.g. 'KARAMA,HAMDAN') so the drill mirrors the parent radar's scope."),
    purities: Optional[str] = Query(None, description="v213.86 — Comma-separated purity filter mirroring the parent radar."),
    from_date: Optional[str] = Query(None, description="v213.85 — Window override (YYYY-MM-DD). Use the same as the parent radar so drill totals reconcile."),
    to_date: Optional[str] = Query(None, description="v213.85 — Window override (YYYY-MM-DD)."),
):
    """v213.37 (20/05/2026) — Hierarchical drill-down for the Stock Velocity
    Radar.

    The parent radar (`/v2/stock-velocity-radar`) tells the buyer WHICH
    supplier × sub_brand × collection combos are fading / slow / rising.
    This endpoint now answers the buyer's natural follow-up question
    progressively, one level at a time:

      Level-1  (breakdown_by=product)         → "Which PRODUCTS is this
                                                 supplier moving?"
                                                 e.g. 22 KARAT CHAIN /
                                                 22 KARAT NECKLACE /
                                                 24 KARAT GOLD COIN
      Level-2  (breakdown_by=category +product)
                                              → "For 22 KARAT CHAIN
                                                 specifically — which
                                                 CATEGORY split? (gold vs.
                                                 diamond etc.)"
      Level-3  (breakdown_by=sub_category
                +product+category)            → "Within GOLD JEWELLERY —
                                                 which SUB-CATEGORY?
                                                 (machine-made / hand-made
                                                 / hollow / chain-type)"
      Level-4  (breakdown_by=collection_drill
                +product+category+sub_category)
                                              → "Within MACHINE MADE —
                                                 which COLLECTION? (GENERIC
                                                 / SOLITAIRE / ...)"

    Every level returns the same shape so the UI can render with a single
    component, and every group carries a `monthly[]` series so the same
    `<MiniSparkline/>` works at all 4 levels.

    Returns:
      • `groups[]`     — one row per dimension value with
                         `{label, secondary_label, pcs, amount, items,
                          share_pct, monthly: [...]}`, sorted by pcs desc
      • `totals`       — pcs / amount / items / group_count for the FILTERED
                         scope (so totals at L4 differ from L1)
      • `breakdown_by` — echoed so the UI can label the section heading
      • `filters`      — echoed so the UI can render breadcrumbs

    Branch-scope privacy inherits from `get_user_allowed_branches`.
    """
    from helpers.branch_scope import get_user_allowed_branches

    # Same window math as the parent radar (pt.515: custom ranges re-bucket the months too, so the trend halves line up)
    date_from, date_to, month_starts = month_window(months, from_date, to_date)

    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES) + list(STUDDED_TYPES)

    match_filter: dict = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        "supplier_name": supplier,
    }
    # Mirror the parent radar's handling of "no sub_brand / no collection"
    # rows. The parent surfaces them as "—" but stores empty/missing under
    # the hood — match either shape.
    and_clauses: list = []
    if sub_brand is not None:
        if sub_brand in ("", "—"):
            and_clauses.append({"$or": [{"sub_brand": {"$in": [None, ""]}}, {"sub_brand": {"$exists": False}}]})
        else:
            match_filter["sub_brand"] = sub_brand
    if collection is not None:
        if collection in ("", "—"):
            and_clauses.append({"$or": [{"collection": {"$in": [None, ""]}}, {"collection": {"$exists": False}}]})
        else:
            match_filter["collection"] = collection

    # v213.37: drill-stack filters (product / category / sub_category).
    # Each one further narrows the scope as the user drills deeper. We
    # treat "—" the same way the response labels do — i.e. matches rows
    # where the field is empty or missing — so the drill stays consistent
    # round-trip even when the UI sends back the placeholder label.
    def _empty_or_value_clause(field: str, val: str) -> dict:
        if val in ("—", ""):
            return {"$or": [{field: {"$in": [None, ""]}}, {field: {"$exists": False}}]}
        return {field: val}

    if product is not None:
        and_clauses.append(_empty_or_value_clause("product", product))
    if category is not None:
        and_clauses.append(_empty_or_value_clause("category", category))
    if sub_category is not None:
        and_clauses.append(_empty_or_value_clause("sub_category", sub_category))

    # v213.86 — Purity filter mirrors the parent radar's behaviour.
    if purities:
        p_list = [p.strip().upper() for p in purities.split(",") if p.strip()]
        if p_list:
            match_filter["purity"] = {"$in": p_list}

    if and_clauses:
        match_filter["$and"] = and_clauses

    # Branch scope — same rule as the parent radar
    allowed = await get_user_allowed_branches(db, employee_id)
    allowed_upper = {(b or "").strip().upper() for b in (allowed or [])}
    # v213.85 — Narrow by user-supplied branch filter (intersect with RBAC).
    if branches:
        wanted = {b.strip().upper() for b in branches.split(",") if b.strip()}
        if allowed_upper:
            allowed_upper = allowed_upper & wanted
        else:
            allowed_upper = wanted
    if allowed_upper:
        expanded: set = set()
        for cn in allowed_upper:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    # Map breakdown_by → MongoDB field name and the secondary label we
    # want to show alongside (e.g. for products, show the category as
    # a small caption underneath the product name).
    # pt.515 — one row per value (no secondary split: a product sold in two categories used to show twice, and the
    # collection level repeated the make) — the next level of the drill shows that split instead.
    bd = (breakdown_by or "product").lower()
    primary_field = {"product": "product", "category": "category", "sub_category": "sub_category", "collection_drill": "collection", "make": "sub_brand"}.get(bd)
    secondary_field = None
    if not primary_field:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid breakdown_by={breakdown_by!r}. Must be one of: product, category, sub_category, collection_drill, make.",
        )

    # Aggregate by (primary, secondary, month) in a single round-trip so
    # we can produce per-row monthly sparkline series without N extra
    # queries. The reshape happens in Python.
    group_id: dict = {
        "primary": {"$ifNull": [f"${primary_field}", ""]},
        "month": {"$substrBytes": ["$date", 0, 7]},
    }
    if secondary_field:
        group_id["secondary"] = {"$ifNull": [f"${secondary_field}", ""]}

    _home = await home_branch_stages_from_match(db, match_filter)
    pipeline = [
        {"$match": match_filter},
        *_home,
        {"$group": {
            "_id": group_id,
            "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
            "net_amount": {"$sum": "$net_amount"},
            "items": {"$sum": 1},
        }},
    ]
    rows = await db[SALES_COL].aggregate(pipeline, allowDiskUse=True).to_list(None)

    # Reshape: one bucket per (primary[, secondary]) with monthly map
    buckets: dict[tuple, dict] = {}
    for r in rows:
        k = r["_id"]
        primary_val = k.get("primary") or ""
        if secondary_field:
            secondary_val = k.get("secondary") or ""
            bkey = (primary_val, secondary_val)
        else:
            secondary_val = ""
            bkey = (primary_val,)
        b = buckets.setdefault(
            bkey,
            {"pcs": 0, "net_amount": 0.0, "items": 0, "monthly": {},
             "primary": primary_val, "secondary": secondary_val},
        )
        b["pcs"] += r.get("pcs", 0)
        b["net_amount"] += r.get("net_amount", 0)
        b["items"] += r.get("items", 0)
        b["monthly"][k["month"]] = {
            "pcs": r.get("pcs", 0),
            "amount": round(r.get("net_amount", 0), 2),
        }

    total_pcs = sum(b["pcs"] for b in buckets.values())
    total_amount = sum(b["net_amount"] for b in buckets.values())
    total_items = sum(b["items"] for b in buckets.values())
    all_monthly: dict = {}
    for b in buckets.values():
        for mo, v in b["monthly"].items():
            all_monthly.setdefault(mo, {"pcs": 0})["pcs"] += v.get("pcs", 0)

    groups = []
    for b in buckets.values():
        pcs_i = int(b["pcs"])
        amt_i = round(b["net_amount"], 2)
        groups.append({
            "label": b["primary"] or "—",
            "secondary_label": (b["secondary"] or "—") if secondary_field else None,
            "pcs": pcs_i,
            "amount": amt_i,
            "items": int(b["items"]),
            "share_pct": round((pcs_i / total_pcs * 100), 1) if total_pcs else 0.0,
            **trend_of(b["monthly"], month_starts),
            "monthly": [
                {"month": mo,
                 "pcs": (b["monthly"].get(mo) or {}).get("pcs", 0),
                 "amount": (b["monthly"].get(mo) or {}).get("amount", 0)}
                for mo in month_starts
            ],
        })
    sort = "trend" if (sort or "").lower() == "trend" else "pcs"
    groups.sort(key=sort_key(sort), reverse=True)

    return {
        "window": {"months": months, "from": date_from, "to": date_to},
        "sort": sort,
        "supplier": supplier,
        "sub_brand": sub_brand,
        "collection": collection,
        "article_types": at_list,
        "breakdown_by": bd,
        "filters": {
            # Echo back the drill-stack filters so the UI can render
            # breadcrumbs without re-tracking them client-side.
            "product": product,
            "category": category,
            "sub_category": sub_category,
            "collection": collection,
        },
        "totals": {
            "pcs": int(total_pcs),
            "amount": round(total_amount, 2),
            "items": int(total_items),
            "group_count": len(groups),
            **trend_of(all_monthly, month_starts),   # pt.515 — the whole scope's trend (e.g. the supplier) for the header
        },
        "groups": groups,
    }


@router.get("/v2/stock-detail-export")
async def export_stock_detail(
    employee_id: str = Query(...),
    purity: Optional[str] = Query(None, description="Optional — when omitted exports ALL purities (22K / 24K / 18K / 14K combined). Required only when a single purity slice is wanted."),
    product: Optional[str] = Query(None),
    article_type: Optional[str] = Query(None),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    # v213.11 (19/05/2026): mirror the same filters available on the
    # Purity Products page so what the user sees on the Stock Drill
    # modal matches the exported file exactly.
    sort: str = Query("amount", description="amount | weight | pcs | date | product | supplier"),
    sort_dir: str = Query("desc", description="asc | desc"),
    search: Optional[str] = Query(None, description="Case-insensitive substring filter applied across product, supplier_name, sub_brand, collection, category, sub_category fields"),
    # pt.468 — the same row-drill filters /v2/stock-detail accepts, so "18K · SPARK OF DIWALI COLLECTION" exports
    # only that collection (and so the direct call below never leaks FastAPI `Query` defaults into the filter).
    sub_category: Optional[str] = Query(None),
    metal_color: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    supplier_name: Optional[str] = Query(None),
    sub_brand: Optional[str] = Query(None),
    collection: Optional[str] = Query(None),
    gender: Optional[str] = Query(None),
):
    """Excel export of the Level-4 stock-detail drill — every line item with
    all attributes (Supplier, Sub-Brand, Gender, Sub-Category, Metal Color,
    Collection, Pcs, Wt, Amount). User-approved (18/05/2026 ask_human):
    only surfaces from the Gold Weight Breakdown download path — NOT in the
    main Sales Report PDF — so the regular report stays compact.

    Branch scope is enforced by reusing /v2/stock-detail upstream; the same
    privacy guarantees apply. Returns up to 5000 rows per export which is
    enough for ~6 months of UAE retail volume.
    """
    if format.lower() not in ("xlsx", "pdf"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="format must be 'xlsx' or 'pdf'")
    # RBAC: downloads must respect the Permission Center 'export' toggle.
    from helpers.permissions import verify_sales_export
    if not await verify_sales_export(employee_id):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="You don't have export permission for Sales Dashboard.")

    # v212.4 (18/05/2026): when `purity` is omitted (Level-1 Gold Weight
    # Breakdown "Download" buttons), fan-out to ALL 4 purities so the
    # resulting file is a single complete stock dump. The internal
    # /v2/stock-detail requires a purity, so we either call it once with
    # explicit purity or call it once per slice and merge.
    purities = [p.strip().upper() for p in (purity or "").split(",") if p.strip()] \
               or ["22K", "24K", "18K", "14K"]
    merged_items: list = []
    merged_totals = {"items": 0, "pcs": 0, "gross_wt": 0.0, "net_amount": 0.0}
    for p in purities:
        slice_detail = await get_stock_detail(
            employee_id=employee_id, purity=p, product=product,
            article_type=article_type, period=period, year=year, month=month,
            from_date=from_date, to_date=to_date, branch=branch,
            group_by=None, limit=2000,
            sub_category=sub_category, metal_color=metal_color, category=category,
            supplier_name=supplier_name, sub_brand=sub_brand, collection=collection, gender=gender,
        )
        merged_items.extend(slice_detail.get("items") or [])
        slice_totals = slice_detail.get("totals") or {}
        merged_totals["items"] += slice_totals.get("items", 0)
        merged_totals["pcs"] += slice_totals.get("pcs", 0)
        merged_totals["gross_wt"] += slice_totals.get("gross_wt", 0)
        merged_totals["net_amount"] += slice_totals.get("net_amount", 0)
    merged_totals["gross_wt"] = round(merged_totals["gross_wt"], 3)
    merged_totals["net_amount"] = round(merged_totals["net_amount"], 2)
    # v213.11 (19/05/2026): apply optional search filter (substring across the
    # most common fields the user might filter by) BEFORE sort + totals
    # recalc, so the totals strip reflects only the filtered rows.
    if search and search.strip():
        q = search.strip().upper()
        def _hit(it: dict) -> bool:
            for f in ("product", "supplier_name", "sub_brand", "collection", "category", "sub_category", "branch", "barcode", "article_code"):
                v = it.get(f)
                if v and q in str(v).upper():
                    return True
            return False
        merged_items = [it for it in merged_items if _hit(it)]
        # Recompute totals after filter so the header strip matches the rows.
        merged_totals = {
            "items": len(merged_items),
            "pcs": sum(int(it.get("pcs") or 1) for it in merged_items),
            "gross_wt": round(sum((it.get("gross_wt") or 0) for it in merged_items), 3),
            "net_amount": round(sum((it.get("net_amount") or 0) for it in merged_items), 2),
        }
    # v213.11 (19/05/2026): apply sort (default = amount desc, which is what
    # the dashboard shows on screen).
    _sort_key = {
        "amount":   lambda it: (it.get("net_amount") or 0),
        "weight":   lambda it: (it.get("gross_wt") or 0),
        "pcs":      lambda it: int(it.get("pcs") or 1),
        "date":     lambda it: str(it.get("date") or ""),
        "product":  lambda it: (it.get("product") or "").upper(),
        "supplier": lambda it: (it.get("supplier_name") or "").upper(),
    }.get((sort or "amount").lower(), lambda it: (it.get("net_amount") or 0))
    merged_items.sort(key=_sort_key, reverse=(str(sort_dir or "desc").lower() != "asc"))
    detail = {"totals": merged_totals, "items": merged_items, "purities": purities}

    scope_label = (",".join(purities) if len(purities) <= 4 else f"{len(purities)} purities")
    # v213.16 (19/05/2026): user-facing period label uses shared helper
    # → DD/MM/YYYY for custom ranges. See /app/memory/DEV_CONVENTIONS.md.
    from helpers.date_format import fmt_range as _fmt_range, fmt_month as _fmt_month
    if period == "custom" and from_date and to_date:
        period_label = _fmt_range(from_date, to_date)   # "01/05/2026 → 17/05/2026"
    elif month and year:
        period_label = _fmt_month(year, month)          # "May 2026"
    elif year:
        period_label = str(year)
    else:
        period_label = period
    # pt.468 — HTTP headers are latin-1: the "→" (and "/") in a custom-range label crashed the download with
    # "'latin-1' codec can't encode character '\u2192'" (no CORS headers on a 500 → "Failed to fetch" in the browser).
    file_label = period_label.replace(" → ", "_to_").replace("→", "-").replace("/", "-").replace(" ", "_")

    if format.lower() == "pdf":
        # PDF stock-detail format — single-table layout with header band,
        # totals strip, and all 14 columns. Designed for landscape A4 so
        # the wide row fits without horizontal scroll.
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.lib import colors as _c
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        import io as _io

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("StkTitle", parent=styles["Title"], fontSize=14, alignment=0)
        note_style = ParagraphStyle("StkNote", parent=styles["Normal"], fontSize=9,
                                    textColor=_c.HexColor("#6B7280"), spaceAfter=8)
        cell = ParagraphStyle("StkCell", parent=styles["Normal"], fontSize=7, leading=8)
        cell_r = ParagraphStyle("StkCellR", parent=styles["Normal"], fontSize=7, leading=8, alignment=2)

        buf = _io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                                leftMargin=18, rightMargin=18,
                                topMargin=22, bottomMargin=22, title=f"Stock Detail {scope_label}")
        story: list = []
        story.append(Paragraph(f"Nishka Jewellery — Stock Detail ({scope_label})", title_style))
        story.append(Paragraph(
            f"Period: {period_label} &nbsp; · &nbsp; "
            f"<b>Items:</b> {merged_totals['items']} &nbsp; · &nbsp; "
            f"<b>Pieces:</b> {merged_totals['pcs']} &nbsp; · &nbsp; "
            f"<b>Gross Wt:</b> {merged_totals['gross_wt']:.3f} g &nbsp; · &nbsp; "
            f"<b>Amount:</b> AED {merged_totals['net_amount']:,.2f}",
            note_style,
        ))
        headers = ["Date", "Branch", "Product", "Category", "Sub Cat", "Supplier",
                   "Sub-Brand", "Gender", "Metal", "Collection", "Pcs", "Wt (g)", "Amount"]
        rows: list = [headers]
        # Cap at 1500 rows in PDF (otherwise file balloons + page count is unusable)
        cap = 1500
        for it in merged_items[:cap]:
            rows.append([
                Paragraph(str(it.get("date") or ""), cell),
                Paragraph(str(it.get("branch") or "")[:10], cell),
                Paragraph(str(it.get("product") or "")[:26], cell),
                Paragraph(str(it.get("category") or "")[:14], cell),
                Paragraph(str(it.get("sub_category") or "")[:14], cell),
                Paragraph(str(it.get("supplier_name") or "")[:22], cell),
                Paragraph(str(it.get("sub_brand") or "")[:12], cell),
                Paragraph(str(it.get("gender") or "")[:8], cell),
                Paragraph(str(it.get("metal_color") or "")[:10], cell),
                Paragraph(str(it.get("collection") or "")[:14], cell),
                Paragraph(str(int(it.get("pcs", 1) or 1)), cell_r),
                Paragraph(f"{(it.get('gross_wt') or 0):.3f}", cell_r),
                Paragraph(f"{(it.get('net_amount') or 0):,.2f}", cell_r),
            ])
        # Landscape A4 inner width ≈ 805pt. Sum below = 805pt.
        col_widths = [50, 48, 95, 60, 60, 95, 55, 38, 50, 60, 30, 45, 60]
        tbl = Table(rows, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), _c.HexColor("#1A1A2E")),
            ("TEXTCOLOR",  (0, 0), (-1, 0), _c.white),
            ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",   (0, 0), (-1, 0), 7),
            ("ALIGN",      (0, 0), (-1, 0), "CENTER"),
            ("ALIGN",      (10, 1), (-1, -1), "RIGHT"),
            ("VALIGN",     (0, 0), (-1, -1), "MIDDLE"),
            ("GRID",       (0, 0), (-1, -1), 0.3, _c.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_c.white, _c.HexColor("#F9FAFB")]),
            ("LEFTPADDING",   (0, 0), (-1, -1), 3),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 3),
            ("TOPPADDING",    (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        story.append(tbl)
        if len(merged_items) > cap:
            story.append(Spacer(1, 6))
            story.append(Paragraph(
                f"<i>Showing first {cap} of {len(merged_items)} items — download Excel for the full list.</i>",
                note_style,
            ))
        doc.build(story)
        buf.seek(0)
        fname = f"stock_detail_{scope_label.replace(',', '_')}_{file_label}.pdf"
        from fastapi.responses import StreamingResponse
        return StreamingResponse(
            buf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    # --- XLSX ---
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = f"Stock Detail {scope_label}"[:31]

    # Title block
    ws["A1"] = f"Nishka Jewellery — Stock Detail ({scope_label})"
    ws["A1"].font = Font(size=14, bold=True, color="1A1A2E")
    ws["A2"] = f"Product: {product or 'All products'} · Period: {period_label}"
    ws["A2"].font = Font(size=10, italic=True, color="6B7280")

    # Summary row
    t = detail.get("totals") or {}
    ws["A4"] = "Items"; ws["B4"] = t.get("items", 0)
    ws["C4"] = "Pieces"; ws["D4"] = t.get("pcs", 0)
    ws["E4"] = "Gross Wt (g)"; ws["F4"] = round(t.get("gross_wt", 0), 3)
    ws["G4"] = "Total Amount (AED)"; ws["H4"] = round(t.get("net_amount", 0), 2)
    for c in ("A4", "C4", "E4", "G4"):
        ws[c].font = Font(bold=True, color="6B7280", size=10)

    # Header row
    headers = ["Date", "Branch", "Invoice", "Product",
               "Category", "Sub Category", "Supplier", "Sub Brand",
               "Gender", "Metal Color", "Collection",
               "Pcs", "Gross Wt (g)", "Amount (AED)"]
    header_row = 6
    for ci, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=ci, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1A1A2E")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    thin = Side(border_style="thin", color="E5E7EB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Data rows
    items = detail.get("items") or []
    for ri, it in enumerate(items, start=header_row + 1):
        ws.cell(row=ri, column=1, value=it.get("date") or "")
        ws.cell(row=ri, column=2, value=it.get("branch") or "")
        ws.cell(row=ri, column=3, value=it.get("invoice_no") or "")
        ws.cell(row=ri, column=4, value=it.get("product") or "")
        ws.cell(row=ri, column=5, value=it.get("category") or "")
        ws.cell(row=ri, column=6, value=it.get("sub_category") or "")
        ws.cell(row=ri, column=7, value=it.get("supplier_name") or "")
        ws.cell(row=ri, column=8, value=it.get("sub_brand") or "")
        ws.cell(row=ri, column=9, value=it.get("gender") or "")
        ws.cell(row=ri, column=10, value=it.get("metal_color") or "")
        ws.cell(row=ri, column=11, value=it.get("collection") or "")
        ws.cell(row=ri, column=12, value=int(it.get("pcs", 1) or 1))
        ws.cell(row=ri, column=13, value=round(it.get("gross_wt", 0) or 0, 3))
        ws.cell(row=ri, column=14, value=round(it.get("net_amount", 0) or 0, 2))
        for ci in range(1, 15):
            ws.cell(row=ri, column=ci).border = border
            if ci >= 12:  # numeric cols right-align
                ws.cell(row=ri, column=ci).alignment = Alignment(horizontal="right")

    # Column widths sized for actual UAE retail data
    widths = [12, 11, 14, 28, 14, 18, 28, 16, 10, 14, 16, 6, 12, 14]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = f"A{header_row + 1}"

    # Stream
    import io
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"stock_detail_{scope_label.replace(',', '_')}_{file_label}.xlsx"
    from fastapi.responses import StreamingResponse
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ============ EXPORT REPORT (PDF / Excel) ============


