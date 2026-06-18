# ruff: noqa: F403, F405
"""Periodicity breakdown helpers (used by Morning Brief + exports) endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from .core import *  # noqa: F401,F403




# v213.74 — Salesperson DTD/MTD/YTD breakdown for the PDF export. Runs a
# single aggregation that buckets each invoice into one of the three time
# windows so the PDF can render every salesperson's day-vs-month-vs-year
# numbers in one glance. Limited to top 25 by YTD GP to keep the PDF
# compact.
async def _salesperson_periodicity_breakdown(
    year: int, month: int,
    date_from: Optional[str], date_to: Optional[str],
    allowed_branches: Optional[list] = None,
) -> list:
    if not (date_from and date_to):
        return []
    from calendar import monthrange
    mtd_start = f"{year:04d}-{month:02d}-01"
    mtd_end = f"{year:04d}-{month:02d}-{monthrange(year, month)[1]:02d}"
    ytd_start = f"{year:04d}-01-01"
    ytd_end = mtd_end

    excluded_branches = {"HO", "HEAD OFFICE", "HEADOFFICE"}
    excluded_branches.update(await get_inactive_branch_aliases())
    match_filter: dict = {
        "date": {"$gte": ytd_start, "$lte": ytd_end},
        "branch": {"$nin": list(excluded_branches)},
    }
    if allowed_branches is not None:
        # v213.78 — expand each selected branch through known aliases so
        # "KARAMA" / "AL KARAMA" / "KARAMA BRANCH" rows are all matched
        # (consistent with how the rest of the dashboard treats branches).
        try:
            from helpers.branch_aliases import get_all_variants
            expanded: set = set()
            for b in allowed_branches:
                expanded.update([v.upper() for v in get_all_variants(b)])
            if expanded:
                allowed_branches = list(expanded)
        except Exception:
            pass
        match_filter["branch"] = {"$in": allowed_branches, "$nin": list(excluded_branches)}

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "br": "$branch"},
            "ytd_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "ytd_gp":    {"$sum": SAFE_GP_EXPR},
            "mtd_sales": {"$sum": {"$cond": [{"$gte": ["$date", mtd_start]},
                                              {"$ifNull": ["$sales_amount", 0]}, 0]}},
            "mtd_gp":    {"$sum": {"$cond": [{"$gte": ["$date", mtd_start]},
                                              SAFE_GP_EXPR, 0]}},
            "dtd_sales": {"$sum": {"$cond": [{"$and": [
                                                {"$gte": ["$date", date_from]},
                                                {"$lte": ["$date", date_to]}]},
                                              {"$ifNull": ["$sales_amount", 0]}, 0]}},
            "dtd_gp":    {"$sum": {"$cond": [{"$and": [
                                                {"$gte": ["$date", date_from]},
                                                {"$lte": ["$date", date_to]}]},
                                              SAFE_GP_EXPR, 0]}},
        }},
        {"$sort": {"ytd_gp": -1}},
        {"$limit": 25},
    ]
    out: list = []
    raw_rows: list = []
    async for row in db[SALES_COL].aggregate(pipeline):
        sp = (row.get("_id") or {}).get("sp") or ""
        br = (row.get("_id") or {}).get("br") or ""
        if not sp:
            continue
        raw_rows.append((sp, br, row))

    # v213.78 — Per-salesperson targets so the PDF can render achievement %
    # alongside the raw sales/GP figures. Pulls MTD target from the current
    # month's `employee_sales_targets` row, YTD target = sum(Jan..current)
    # of the SAME employee_name+branch.
    sp_keys = {(sp, br) for sp, br, _ in raw_rows}
    targets_by_key: dict = {}
    if sp_keys:
        # Match by employee_name only (no need for branch since name is
        # unique enough across the dataset, and branch tags drift).
        names = list({sp for sp, br, _ in raw_rows if sp})
        cursor = db["employee_sales_targets"].find(
            {
                "year": int(year),
                "month": {"$lte": int(month), "$gte": 1},
                "employee_name": {"$in": names},
            },
            {"_id": 0, "employee_name": 1, "branch": 1, "month": 1,
             "target_amount": 1, "gp_target_amount": 1},
        )
        async for t in cursor:
            nm = (t.get("employee_name") or "").strip()
            br_t = (t.get("branch") or "").strip().upper()
            m_t = int(t.get("month") or 0)
            sales_t = float(t.get("target_amount") or 0)
            gp_t = float(t.get("gp_target_amount") or 0)
            bucket = targets_by_key.setdefault((nm, br_t), {"mtd_sales": 0.0,
                                                              "mtd_gp": 0.0,
                                                              "ytd_sales": 0.0,
                                                              "ytd_gp": 0.0})
            bucket["ytd_sales"] += sales_t
            bucket["ytd_gp"]    += gp_t
            if m_t == int(month):
                bucket["mtd_sales"] = sales_t
                bucket["mtd_gp"]    = gp_t

    for sp, br, row in raw_rows:
        # Lookup target by exact (name, branch) then by (name, any) fallback.
        br_u = (br or "").strip().upper()
        tgt = targets_by_key.get((sp, br_u))
        if not tgt:
            # Fallback: same name, any branch (handles canonicalisation gaps)
            for (nm_t, br_t), v in targets_by_key.items():
                if nm_t == sp:
                    tgt = v
                    break
        tgt = tgt or {"mtd_sales": 0.0, "mtd_gp": 0.0,
                       "ytd_sales": 0.0, "ytd_gp": 0.0}
        out.append({
            "sales_person": sp,
            "branch": br,
            "dtd": {"sales": float(row.get("dtd_sales") or 0),
                     "gp":    float(row.get("dtd_gp") or 0)},
            "mtd": {"sales": float(row.get("mtd_sales") or 0),
                     "gp":    float(row.get("mtd_gp") or 0),
                     "sales_target": tgt["mtd_sales"],
                     "gp_target": tgt["mtd_gp"]},
            "ytd": {"sales": float(row.get("ytd_sales") or 0),
                     "gp":    float(row.get("ytd_gp") or 0),
                     "sales_target": tgt["ytd_sales"],
                     "gp_target": tgt["ytd_gp"]},
        })
    return out


# v213.79 — Bottom-5 slow-pace salespeople (lowest MTD Sales %).
# Surfaced on Page 2 of the PDF right under the Top 5 Performers callout
# so leadership sees both ends of the distribution in one glance.
# Logic: aggregate MTD sales per salesperson, join with the month's
# `employee_sales_targets` row, compute pct = mtd_sales / sales_target,
# return the 5 LOWEST that have BOTH a non-zero target AND at least one
# sale this month. Pure target-misses (no sale, no target) are filtered
# out because they're not a leadership signal — they need HR follow-up
# instead.
async def _salesperson_slow_pace_bottom5(
    year: int, month: int,
    allowed_branches: Optional[list] = None,
) -> list:
    from calendar import monthrange
    mtd_start = f"{year:04d}-{month:02d}-01"
    mtd_end = f"{year:04d}-{month:02d}-{monthrange(year, month)[1]:02d}"

    excluded_branches = {"HO", "HEAD OFFICE", "HEADOFFICE"}
    excluded_branches.update(await get_inactive_branch_aliases())
    match_filter: dict = {
        "date": {"$gte": mtd_start, "$lte": mtd_end},
        "branch": {"$nin": list(excluded_branches)},
    }
    if allowed_branches is not None:
        try:
            from helpers.branch_aliases import get_all_variants
            expanded: set = set()
            for b in allowed_branches:
                expanded.update([v.upper() for v in get_all_variants(b)])
            if expanded:
                allowed_branches = list(expanded)
        except Exception:
            pass
        match_filter["branch"] = {"$in": allowed_branches, "$nin": list(excluded_branches)}

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "br": "$branch"},
            "mtd_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "mtd_gp":    {"$sum": SAFE_GP_EXPR},
        }},
    ]
    actuals: list = []
    async for row in db[SALES_COL].aggregate(pipeline):
        sp = (row.get("_id") or {}).get("sp") or ""
        br = (row.get("_id") or {}).get("br") or ""
        if not sp:
            continue
        actuals.append({
            "sales_person": sp,
            "branch": br,
            "mtd_sales": float(row.get("mtd_sales") or 0),
            "mtd_gp":    float(row.get("mtd_gp") or 0),
        })
    if not actuals:
        return []

    # Pull targets for the current month for all candidate names.
    names = list({a["sales_person"] for a in actuals})
    tgt_cursor = db["employee_sales_targets"].find(
        {"year": int(year), "month": int(month),
          "employee_name": {"$in": names}},
        {"_id": 0, "employee_name": 1, "branch": 1,
         "target_amount": 1, "gp_target_amount": 1},
    )
    targets_map: dict = {}
    async for t in tgt_cursor:
        nm = (t.get("employee_name") or "").strip()
        br_t = (t.get("branch") or "").strip().upper()
        targets_map[(nm, br_t)] = {
            "sales_target": float(t.get("target_amount") or 0),
            "gp_target":    float(t.get("gp_target_amount") or 0),
        }

    scored: list = []
    for a in actuals:
        nm = a["sales_person"]
        br_u = (a["branch"] or "").strip().upper()
        tgt = targets_map.get((nm, br_u))
        if not tgt:
            # Fallback: same name, any branch (canonicalisation gap)
            for (tn, _tb), v in targets_map.items():
                if tn == nm:
                    tgt = v
                    break
        # v213.79.1 — Nishka primarily tracks GP targets (sales targets are
        # typically uploaded as 0). Treat GP as the primary denominator;
        # fall back to sales-target only if GP target is missing entirely.
        gp_t = (tgt or {}).get("gp_target", 0)
        sales_t = (tgt or {}).get("sales_target", 0)
        if not tgt or (gp_t <= 0 and sales_t <= 0):
            continue  # no meaningful denominator — skip
        if a["mtd_sales"] <= 0 and a["mtd_gp"] <= 0:
            continue  # zero activity — HR follow-up, not pace coaching
        gp_pct = (a["mtd_gp"] / gp_t * 100.0) if gp_t > 0 else 0.0
        sales_pct = (a["mtd_sales"] / sales_t * 100.0) if sales_t > 0 else 0.0
        # Rank by GP % when GP target exists, otherwise by sales %.
        primary_pct = gp_pct if gp_t > 0 else sales_pct
        scored.append({
            "sales_person": nm,
            "branch": a["branch"],
            "mtd_sales": a["mtd_sales"],
            "mtd_gp":    a["mtd_gp"],
            "sales_target": sales_t,
            "gp_target":    gp_t,
            "sales_pct": sales_pct,
            "gp_pct":    gp_pct,
            "primary_pct": primary_pct,
        })
    # Lowest primary pct first → bottom 5
    scored.sort(key=lambda x: x["primary_pct"])
    bottom5 = scored[:5]

    # v213.84 — Compute the 4-week GP % trend for these 5 salespeople so
    # the PDF can render the same mini-spark next to each Slow-Pace row.
    # One aggregation over the past 28 days, bucketed into 4 windows.
    if bottom5:
        try:
            from datetime import datetime, timedelta
            # Anchor at MTD-end of the report month (so trends end on the
            # same period the report is for, not "today").
            from calendar import monthrange as _mr_b
            _anchor = datetime(int(year), int(month), _mr_b(int(year), int(month))[1]).date()
            _windows = []
            for w in range(3, -1, -1):
                w_end = _anchor - timedelta(days=7 * w)
                w_start = w_end - timedelta(days=6)
                _windows.append((w_start.isoformat(), w_end.isoformat()))
            _grp: dict = {"_id": "$sales_person"}
            for i, (s, e) in enumerate(_windows):
                _grp[f"gp_w{i}"] = {"$sum": {
                    "$cond": [
                        {"$and": [{"$gte": ["$date", s]}, {"$lte": ["$date", e]}]},
                        SAFE_GP_EXPR, 0,
                    ]
                }}
            target_names = [r["sales_person"] for r in bottom5]
            _pipe = [
                {"$match": {
                    "date": {"$gte": _windows[0][0], "$lte": _windows[-1][1]},
                    "sales_person": {"$in": target_names},
                    "branch": {"$nin": list(excluded_branches)},
                }},
                {"$group": _grp},
            ]
            _trend_by_name: dict = {}
            async for r in db[SALES_COL].aggregate(_pipe):
                nm = (r.get("_id") or "")
                if not nm:
                    continue
                _trend_by_name[nm] = [float(r.get(f"gp_w{i}") or 0) for i in range(len(_windows))]
            # Each salesperson's gp_target_mtd is monthly — divide by 4.33
            # to get a ~weekly target. Then % per week.
            for row in bottom5:
                weekly_gp = _trend_by_name.get(row["sales_person"], [0, 0, 0, 0])
                weekly_target = (row.get("gp_target") or 0) / 4.345
                row["gp_pct_4w"] = [
                    round((g / weekly_target * 100), 2) if weekly_target > 0 else None
                    for g in weekly_gp
                ]
        except Exception:
            for row in bottom5:
                row["gp_pct_4w"] = []

    # v213.232 — show each slow-pace seller under their CURRENT home branch
    # (users.branch_id) so this section matches the rest of the PDF (Employee
    # Rankings, Top Salespeople, Incentive Audit) and Performance Review. The
    # GP-target match above still uses the per-branch target row; only the
    # DISPLAY branch is re-attributed. Falls back to the till branch for
    # sales-only names with no employee record.
    try:
        from helpers.branch_attribution import build_branch_override_map
        from helpers.branch_scope import normalize_branch as _nb_sp
        _hm = await build_branch_override_map(db)
        _hm_norm = {" ".join(k.split()): v for k, v in _hm.items()}
        for row in bottom5:
            _k = (row.get("sales_person") or "").strip().upper()
            _hb = _hm.get(_k) or _hm_norm.get(" ".join(_k.split()))
            if _hb:
                row["branch"] = _nb_sp(_hb)
    except Exception:
        pass
    return bottom5






# v213.83 — 4-week Making % trend per branch.
# Single Mongo aggregation that buckets the past 28 days into 4 weekly
# windows and computes weekly making_pct per branch:
#   making_pct = (collected_making - making_cost) / net_amount * 100
# Returned as { "KARAMA": [w1, w2, w3, w4], ... }  (oldest week first).
# Branches with insufficient data return an empty list (sparkline skips
# rendering).
async def _gmd_making_pct_4w_trend(
    end_date: str = "",
    allowed_branches: Optional[list] = None,
) -> dict:
    from datetime import datetime, timedelta
    # Resolve anchor date.
    try:
        anchor = datetime.strptime(end_date[:10], "%Y-%m-%d").date() if end_date else datetime.utcnow().date()
    except Exception:
        anchor = datetime.utcnow().date()

    # Build 4 weekly windows ending on `anchor`, oldest first.
    windows = []
    for w in range(3, -1, -1):
        w_end = anchor - timedelta(days=7 * w)
        w_start = w_end - timedelta(days=6)
        windows.append((w_start.isoformat(), w_end.isoformat()))

    full_start = windows[0][0]
    full_end = windows[-1][1]

    excluded_branches = {"HO", "HEAD OFFICE", "HEADOFFICE"}
    excluded_branches.update(await get_inactive_branch_aliases())
    match_filter: dict = {
        "date": {"$gte": full_start, "$lte": full_end},
        "branch": {"$nin": list(excluded_branches)},
        "article_type": {"$in": ["GJW", "GCGB"]},
    }
    if allowed_branches is not None:
        try:
            from helpers.branch_aliases import get_all_variants
            expanded: set = set()
            for b in allowed_branches:
                expanded.update([v.upper() for v in get_all_variants(b)])
            if expanded:
                match_filter["branch"] = {"$in": list(expanded), "$nin": list(excluded_branches)}
        except Exception:
            pass

    # Build {week_idx: $sum(...)} expressions for each week.
    grp = {"_id": "$branch"}
    for i, (s, e) in enumerate(windows):
        grp[f"net_w{i}"] = {"$sum": {
            "$cond": [
                {"$and": [{"$gte": ["$date", s]}, {"$lte": ["$date", e]}]},
                {"$ifNull": ["$net_amount", 0]}, 0,
            ]
        }}
        grp[f"prof_w{i}"] = {"$sum": {
            "$cond": [
                {"$and": [{"$gte": ["$date", s]}, {"$lte": ["$date", e]}]},
                {"$subtract": [
                    {"$ifNull": ["$collected_making", 0]},
                    {"$ifNull": ["$making_cost", 0]},
                ]}, 0,
            ]
        }}

    pipeline = [{"$match": match_filter}, {"$group": grp}]
    out: dict = {}
    async for row in db[SALES_COL].aggregate(pipeline):
        branch = (row.get("_id") or "").upper().strip()
        if not branch:
            continue
        weekly = []
        for i in range(len(windows)):
            net = float(row.get(f"net_w{i}") or 0)
            prof = float(row.get(f"prof_w{i}") or 0)
            weekly.append(round((prof / net * 100), 2) if net > 0 else None)
        # Skip branches with all-None trend (no data at all).
        if any(v is not None for v in weekly):
            out[branch] = weekly
    return out




# v213.75 — Category DTD/MTD/YTD breakdown. Same single-aggregation trick
# as the salesperson breakdown but grouped by `article_type` so the PDF
# can show "where did the DTD slip — Gold Jewellery, Diamond, Coins?" at
# a glance, without a second export.
async def _category_periodicity_breakdown(
    year: int, month: int,
    date_from: Optional[str], date_to: Optional[str],
) -> list:
    if not (date_from and date_to):
        return []
    from calendar import monthrange
    mtd_start = f"{year:04d}-{month:02d}-01"
    mtd_end = f"{year:04d}-{month:02d}-{monthrange(year, month)[1]:02d}"
    ytd_start = f"{year:04d}-01-01"
    ytd_end = mtd_end

    excluded_branches = {"HO", "HEAD OFFICE", "HEADOFFICE"}
    excluded_branches.update(await get_inactive_branch_aliases())
    match_filter = {
        "date": {"$gte": ytd_start, "$lte": ytd_end},
        "branch": {"$nin": list(excluded_branches)},
    }

    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"$ifNull": ["$article_type", "OTHER"]},
            "ytd_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "ytd_gp":    {"$sum": SAFE_GP_EXPR},
            "mtd_sales": {"$sum": {"$cond": [{"$gte": ["$date", mtd_start]},
                                              {"$ifNull": ["$sales_amount", 0]}, 0]}},
            "mtd_gp":    {"$sum": {"$cond": [{"$gte": ["$date", mtd_start]},
                                              SAFE_GP_EXPR, 0]}},
            "dtd_sales": {"$sum": {"$cond": [{"$and": [
                                                {"$gte": ["$date", date_from]},
                                                {"$lte": ["$date", date_to]}]},
                                              {"$ifNull": ["$sales_amount", 0]}, 0]}},
            "dtd_gp":    {"$sum": {"$cond": [{"$and": [
                                                {"$gte": ["$date", date_from]},
                                                {"$lte": ["$date", date_to]}]},
                                              SAFE_GP_EXPR, 0]}},
        }},
        {"$sort": {"ytd_sales": -1}},
    ]
    out: list = []
    raw_rows: list = []
    async for row in db[SALES_COL].aggregate(pipeline):
        code = row.get("_id") or "OTHER"
        raw_rows.append((code, row))

    # v213.84 — Prior-year same-period per-category aggregate. Used to
    # weight the YTD achievement % so it's no longer mathematically
    # degenerate. (Prev approach derived share from current YTD actuals
    # which made `actual / (target × share)` collapse to a constant
    # company-wide % for every category — user-reported.)
    # Fallback chain:
    #   1. Try prior year, same period (Jan→current_month of year-1).
    #   2. If that's empty (e.g. Nishka data only started Sept 2025), use
    #      ALL data BEFORE the current YTD start as the baseline.
    #   3. If still nothing, leave shares unset (PDF falls back to
    #      current-YTD share which is degenerate but at least visible).
    prior_year_share: dict = {}
    try:
        py = int(year) - 1
        py_start_a = f"{py:04d}-01-01"
        py_end_month = max(1, min(12, int(month)))
        from calendar import monthrange as _mr_py
        py_end_day = _mr_py(py, py_end_month)[1]
        py_end_a = f"{py:04d}-{py_end_month:02d}-{py_end_day:02d}"

        async def _run_share(window_start: str, window_end: str) -> dict:
            _match = {
                "date": {"$gte": window_start, "$lte": window_end},
                "branch": {"$nin": list(excluded_branches)},
            }
            _pipe = [
                {"$match": _match},
                {"$group": {
                    "_id": {"$ifNull": ["$article_type", "OTHER"]},
                    "sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
                    "gp":    {"$sum": SAFE_GP_EXPR},
                }},
            ]
            rows = []
            async for r in db[SALES_COL].aggregate(_pipe):
                rows.append((r.get("_id") or "OTHER",
                              float(r.get("sales") or 0),
                              float(r.get("gp") or 0)))
            if not rows:
                return {}
            total_s = sum(s for _, s, _ in rows) or 1.0
            total_g = sum(g for _, _, g in rows) or 1.0
            return {
                code: {"sales_share": s / total_s, "gp_share": g / total_g}
                for code, s, g in rows
            }

        # Attempt 1: exact prior-year-same-period
        prior_year_share = await _run_share(py_start_a, py_end_a)
        if not prior_year_share:
            # Attempt 2: ALL pre-current-YTD data (any data before Jan 1 of `year`)
            prior_year_share = await _run_share("2000-01-01", f"{int(year)-1:04d}-12-31")
    except Exception:
        prior_year_share = {}

    for code, row in raw_rows:
        py_sh = prior_year_share.get(code) or {}
        out.append({
            "category": code,
            "label": ARTICLE_LABELS.get(code, code),
            "dtd": {"sales": float(row.get("dtd_sales") or 0),
                     "gp":    float(row.get("dtd_gp") or 0)},
            "mtd": {"sales": float(row.get("mtd_sales") or 0),
                     "gp":    float(row.get("mtd_gp") or 0)},
            "ytd": {"sales": float(row.get("ytd_sales") or 0),
                     "gp":    float(row.get("ytd_gp") or 0)},
            # v213.84 — Prior-year share for honest YTD achievement %.
            "prior_year_sales_share": py_sh.get("sales_share"),
            "prior_year_gp_share":    py_sh.get("gp_share"),
        })
    return out



