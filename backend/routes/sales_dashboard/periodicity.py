# ruff: noqa: F403, F405
"""Periodicity breakdown helpers (used by Morning Brief + exports) endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from .core import *  # noqa: F401,F403
import time as _ptime




# pt.303 — PER-PERSON salesperson tables for the Sales Report PDF.
# Both the "Salespeople — DTD / MTD / YTD Achievement" table and the "Bottom 5
# by GP Target % (Slow-Pace)" table used to be built per (POS spelling, till
# branch) with targets matched by raw employee_name. A seller who rang bills
# at a second till (AJNAS 045: 9 bills at SAFARI MALL on 12–13 Sep, true GP
# −202.65) therefore appeared as a SEPARATE "salesperson" carrying his full
# monthly target (−0.3 % → slow-pace #1) while his KARAMA till (GP 22,872) was
# another row. Performance Review merges every till per person and attaches
# the target by employee_id. These helpers now do the same: one row per
# person (POS spellings → employee via the shared resolver), GP on the SAME
# salesman-incentive basis as Performance Review / Top-5, targets via
# build_target_maps (employee_id → current HR name), display branch = home
# (Employee-Management) branch, report scope applied on that home branch.


_PERSON_TARGET_CACHE: dict = {}  # (year, month) -> (expires_at, maps) — 60 s, shared by both tables


async def _incentive_gp_expr_for(date_from: str, date_to: str):
    from helpers.incentive_exempt import get_exempt_barcodes, get_zero_making_threshold, get_returned_barcodes
    return build_incentive_gp_expr(
        await get_exempt_barcodes(), await get_zero_making_threshold(),
        await get_returned_barcodes(date_from, date_to),
    )


async def _person_target_maps(year: int, month: int) -> dict:
    """{canonical UPPER name: {mtd_sales, mtd_gp, ytd_sales, ytd_gp}} — every
    target row keyed by employee_id → CURRENT HR name (target_canon_keys, the
    same rule as build_target_maps; most-recent row wins per person per month);
    YTD = Σ Jan..month. One projected fetch (the Atlas link streams ~80 KB/s per
    connection, so payload size — not server time — is the cost here)."""
    from helpers.salesperson_match import target_canon_keys
    _ck = (int(year), int(month))
    _hit = _PERSON_TARGET_CACHE.get(_ck)
    if _hit and _hit[0] > _ptime.time():
        return _hit[1]
    rows = await db[EMP_TARGETS_COL].find(
        {"year": int(year), "month": {"$gte": 1, "$lte": int(month)}},
        {"_id": 0, "employee_id": 1, "employee_name": 1, "month": 1,
         "target_amount": 1, "gp_target_amount": 1, "updated_at": 1},
    ).to_list(None)
    keys = await target_canon_keys(db, rows)
    best: dict = {}  # (month, key) -> row
    for r, k in zip(rows, keys):
        if not k:
            continue
        mk = (int(r.get("month") or 0), k)
        if mk not in best or str(r.get("updated_at") or "") >= str(best[mk].get("updated_at") or ""):
            best[mk] = r
    out: dict = {}
    for (m, k), r in best.items():
        b = out.setdefault(k, {"mtd_sales": 0.0, "mtd_gp": 0.0, "ytd_sales": 0.0, "ytd_gp": 0.0})
        st = float(r.get("target_amount") or 0)
        gt = float(r.get("gp_target_amount") or 0)
        b["ytd_sales"] += st
        b["ytd_gp"] += gt
        if m == int(month):
            b["mtd_sales"] = st
            b["mtd_gp"] = gt
    _PERSON_TARGET_CACHE[_ck] = (_ptime.time() + 60.0, out)
    return out


async def _merge_tills_by_person(raw_rows: list, sum_fields: list, allowed_branches: Optional[list]) -> list:
    """raw_rows = [(pos_name, till_branch, row)] → one dict per PERSON:
    {key, sales_person (HR name), code, branch (home), pos_names, <sum_fields>}.
    Scope = the person's HOME branch ∈ allowed_branches (sales-only names with
    no employee record fall back to their primary till)."""
    from helpers.salesperson_match import resolve_salesperson_codes, normalize_person_name
    from helpers.branch_scope import normalize_branch as _nb
    names = list({sp for sp, _, _ in raw_rows})
    codes = await resolve_salesperson_codes(db, names)
    home_map = await build_branch_override_map(db)
    home_norm = {" ".join(k.split()): v for k, v in home_map.items()}
    allowed_norm = {_nb(b) for b in allowed_branches} if allowed_branches is not None else None

    persons: dict = {}
    for sp, br, row in raw_rows:
        info = codes.get(sp) or {}
        key = normalize_person_name(info.get("name") or sp)
        p = persons.get(key)
        if p is None:
            p = persons[key] = {
                "key": key,
                "sales_person": (info.get("name") or sp).strip().upper(),
                "code": info.get("code") or "",
                "pos_names": set(),
                "_tills": {},
                **{f: 0.0 for f in sum_fields},
            }
        p["pos_names"].add(sp)
        for f in sum_fields:
            p[f] += float(row.get(f) or 0)
        t = p["_tills"].setdefault(_nb(br), 0.0)
        p["_tills"][_nb(br)] = t + float(row.get(sum_fields[0]) or 0)

    out: list = []
    for p in persons.values():
        hb = home_map.get(p["key"]) or home_norm.get(" ".join(p["key"].split()))
        if not hb:
            for pn in p["pos_names"]:
                hb = home_map.get(pn.strip().upper()) or home_norm.get(" ".join(pn.upper().split()))
                if hb:
                    break
        tills = p.pop("_tills")
        primary = max(tills.items(), key=lambda kv: kv[1])[0] if tills else ""
        p["branch"] = _nb(hb) if hb else primary
        if allowed_norm is not None and _nb(p["branch"]) not in allowed_norm:
            continue
        p["pos_names"] = sorted(p["pos_names"])
        out.append(p)
    return out


# v213.74 — Salesperson DTD/MTD/YTD breakdown for the PDF export. Runs a
# single aggregation that buckets each invoice into one of the three time
# windows so the PDF can render every salesperson's day-vs-month-vs-year
# numbers in one glance. Limited to top 25 by YTD GP to keep the PDF
# compact. pt.303 — one row per PERSON (see module note above).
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
    if allowed_branches is not None and len(allowed_branches) == 0:
        allowed_branches = None
    match_filter: dict = {
        "date": {"$gte": ytd_start, "$lte": ytd_end},
        "branch": {"$nin": list(excluded_branches)},  # every till; scope applied on HOME branch below
    }
    _gp = await _incentive_gp_expr_for(ytd_start, ytd_end)
    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "br": "$branch"},
            "ytd_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "ytd_gp":    {"$sum": _gp},
            "mtd_sales": {"$sum": {"$cond": [{"$gte": ["$date", mtd_start]},
                                              {"$ifNull": ["$sales_amount", 0]}, 0]}},
            "mtd_gp":    {"$sum": {"$cond": [{"$gte": ["$date", mtd_start]}, _gp, 0]}},
            "dtd_sales": {"$sum": {"$cond": [{"$and": [
                                                {"$gte": ["$date", date_from]},
                                                {"$lte": ["$date", date_to]}]},
                                              {"$ifNull": ["$sales_amount", 0]}, 0]}},
            "dtd_gp":    {"$sum": {"$cond": [{"$and": [
                                                {"$gte": ["$date", date_from]},
                                                {"$lte": ["$date", date_to]}]},
                                              _gp, 0]}},
        }},
    ]
    agg_rows, targets = await asyncio.gather(
        db[SALES_COL].aggregate(pipeline).to_list(None), _person_target_maps(year, month),
    )
    raw_rows = [((row.get("_id") or {}).get("sp") or "", (row.get("_id") or {}).get("br") or "", row)
                for row in agg_rows if (row.get("_id") or {}).get("sp")]
    if not raw_rows:
        return []

    persons = await _merge_tills_by_person(
        raw_rows, ["ytd_gp", "ytd_sales", "mtd_gp", "mtd_sales", "dtd_gp", "dtd_sales"], allowed_branches,
    )
    persons.sort(key=lambda p: -p["ytd_gp"])
    out: list = []
    for p in persons[:25]:
        tgt = targets.get(p["key"]) or {"mtd_sales": 0.0, "mtd_gp": 0.0, "ytd_sales": 0.0, "ytd_gp": 0.0}
        out.append({
            "sales_person": p["sales_person"],
            "code": p["code"],
            "branch": p["branch"],
            "pos_names": p["pos_names"],
            "dtd": {"sales": float(p["dtd_sales"]), "gp": float(p["dtd_gp"])},
            "mtd": {"sales": float(p["mtd_sales"]), "gp": float(p["mtd_gp"]),
                    "sales_target": tgt["mtd_sales"], "gp_target": tgt["mtd_gp"]},
            "ytd": {"sales": float(p["ytd_sales"]), "gp": float(p["ytd_gp"]),
                    "sales_target": tgt["ytd_sales"], "gp_target": tgt["ytd_gp"]},
        })
    return out


# v213.79 — Bottom-5 slow-pace salespeople (lowest MTD GP %).
# Surfaced on Page 2 of the PDF right under the Top 5 Performers callout
# so leadership sees both ends of the distribution in one glance.
# Logic: aggregate MTD per PERSON (all tills merged), join with the month's
# target (employee_id-keyed, same as Performance Review), pct = mtd_gp /
# gp_target, return the 5 LOWEST that have BOTH a non-zero target AND at
# least one sale this month. Pure target-misses (no sale) are filtered out
# because they're not a leadership signal — they need HR follow-up instead.
async def _salesperson_slow_pace_bottom5(
    year: int, month: int,
    allowed_branches: Optional[list] = None,
) -> list:
    from calendar import monthrange
    mtd_start = f"{year:04d}-{month:02d}-01"
    mtd_end = f"{year:04d}-{month:02d}-{monthrange(year, month)[1]:02d}"

    excluded_branches = {"HO", "HEAD OFFICE", "HEADOFFICE"}
    excluded_branches.update(await get_inactive_branch_aliases())
    if allowed_branches is not None and len(allowed_branches) == 0:
        allowed_branches = None
    match_filter: dict = {
        "date": {"$gte": mtd_start, "$lte": mtd_end},
        "branch": {"$nin": list(excluded_branches)},  # every till; scope applied on HOME branch below
    }
    _gp = await _incentive_gp_expr_for(mtd_start, mtd_end)
    pipeline = [
        {"$match": match_filter},
        {"$group": {
            "_id": {"sp": "$sales_person", "br": "$branch"},
            "mtd_sales": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "mtd_gp":    {"$sum": _gp},
        }},
    ]
    agg_rows, targets = await asyncio.gather(
        db[SALES_COL].aggregate(pipeline).to_list(None), _person_target_maps(year, month),
    )
    raw_rows = [((row.get("_id") or {}).get("sp") or "", (row.get("_id") or {}).get("br") or "", row)
                for row in agg_rows if (row.get("_id") or {}).get("sp")]
    if not raw_rows:
        return []

    persons = await _merge_tills_by_person(raw_rows, ["mtd_gp", "mtd_sales"], allowed_branches)

    scored: list = []
    for p in persons:
        tgt = targets.get(p["key"])
        gp_t = (tgt or {}).get("mtd_gp", 0) or 0
        sales_t = (tgt or {}).get("mtd_sales", 0) or 0
        if not tgt or (gp_t <= 0 and sales_t <= 0):
            continue  # no meaningful denominator — skip
        if p["mtd_sales"] <= 0 and p["mtd_gp"] <= 0:
            continue  # zero activity — HR follow-up, not pace coaching
        gp_pct = (p["mtd_gp"] / gp_t * 100.0) if gp_t > 0 else 0.0
        sales_pct = (p["mtd_sales"] / sales_t * 100.0) if sales_t > 0 else 0.0
        primary_pct = gp_pct if gp_t > 0 else sales_pct
        scored.append({
            "sales_person": p["sales_person"],
            "code": p["code"],
            "branch": p["branch"],
            "pos_names": p["pos_names"],
            "mtd_sales": p["mtd_sales"],
            "mtd_gp":    p["mtd_gp"],
            "sales_target": sales_t,
            "gp_target":    gp_t,
            "sales_pct": sales_pct,
            "gp_pct":    gp_pct,
            "primary_pct": primary_pct,
        })
    scored.sort(key=lambda x: x["primary_pct"])
    bottom5 = scored[:5]

    # v213.84 — 4-week GP % trend for these 5 people (every POS spelling of a
    # person summed together). One aggregation over the past 28 days, 4 windows.
    if bottom5:
        try:
            from datetime import datetime, timedelta
            _anchor = datetime(int(year), int(month), monthrange(int(year), int(month))[1]).date()
            _windows = []
            for w in range(3, -1, -1):
                w_end = _anchor - timedelta(days=7 * w)
                w_start = w_end - timedelta(days=6)
                _windows.append((w_start.isoformat(), w_end.isoformat()))
            _trend_gp = await _incentive_gp_expr_for(_windows[0][0], _windows[-1][1])
            _grp: dict = {"_id": "$sales_person"}
            for i, (s, e) in enumerate(_windows):
                _grp[f"gp_w{i}"] = {"$sum": {
                    "$cond": [{"$and": [{"$gte": ["$date", s]}, {"$lte": ["$date", e]}]}, _trend_gp, 0]
                }}
            pos_to_row: dict = {}
            for r in bottom5:
                for pn in r["pos_names"]:
                    pos_to_row[pn] = r
            _pipe = [
                {"$match": {
                    "date": {"$gte": _windows[0][0], "$lte": _windows[-1][1]},
                    "sales_person": {"$in": list(pos_to_row)},
                    "branch": {"$nin": list(excluded_branches)},
                }},
                {"$group": _grp},
            ]
            weekly: dict = {id(r): [0.0] * len(_windows) for r in bottom5}
            async for r in db[SALES_COL].aggregate(_pipe):
                row = pos_to_row.get(r.get("_id") or "")
                if row is None:
                    continue
                for i in range(len(_windows)):
                    weekly[id(row)][i] += float(r.get(f"gp_w{i}") or 0)
            for row in bottom5:
                weekly_target = (row.get("gp_target") or 0) / 4.345
                row["gp_pct_4w"] = [
                    round((g / weekly_target * 100), 2) if weekly_target > 0 else None
                    for g in weekly[id(row)]
                ]
        except Exception:
            for row in bottom5:
                row["gp_pct_4w"] = []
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



